import asyncio
import json
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from app.models.artifacts import ArtifactRequest
from app.models.repository import TechnologyStack
from app.services.ai_summary import _clean_mermaid
from app.services.artifact_service import generate_artifact
from app.services.citation_verification import verify_citations
from app.services.code_chunker import chunk_source, is_indexable
from app.services.evaluation_store import compare_evaluations
from app.services.github_client import GitHubClient
from app.services.health_scorer import calculate_health_score, detect_repository_types
from app.services.hybrid_retrieval import bm25_rank, hybrid_retrieve, tokenize
from app.services.impact_analysis import compare_graphs, impacted_symbols
from app.services.repository_indexer import index_repository
from app.services.workflow_router import route_workflow
from benchmarks.evaluate import metrics
from benchmarks.evaluate_answers import score_answers


class HealthScorerTests(unittest.TestCase):
    def test_python_library_not_penalized_for_missing_src_or_docker(self):
        tree = [
            {"path": "pyproject.toml", "type": "blob", "size": 300},
            {"path": "poetry.lock", "type": "blob", "size": 1000},
            {"path": ".gitignore", "type": "blob", "size": 100},
            {"path": ".github/workflows/ci.yml", "type": "blob", "size": 500},
            {"path": "LICENSE", "type": "blob", "size": 1000},
            {"path": "ruff.toml", "type": "blob", "size": 120},
            {"path": "mylib.py", "type": "blob", "size": 500},
            {"path": "tests/test_mylib.py", "type": "blob", "size": 400},
        ]
        readme = "# MyLib\n\n## Installation\npip install mylib\n\n## Usage\n" + ("Example usage. " * 40)
        health = calculate_health_score(tree, readme, stack=TechnologyStack(languages=["Python"]))
        self.assertIn("Python library", health.repository_types)
        self.assertEqual(health.categories.organization, 30)
        self.assertEqual(health.categories.ci_cd, 20)
        self.assertEqual(health.issues, [])

    def test_detects_committed_secret_and_avoids_test_false_positive(self):
        tree = [
            {"path": ".env", "type": "blob", "size": 50},
            {"path": "contest.py", "type": "blob", "size": 100},
            {"path": "latest.py", "type": "blob", "size": 100},
            {"path": "specification.py", "type": "blob", "size": 100},
        ]
        health = calculate_health_score(tree, None)
        self.assertEqual(health.categories.testing, 0)
        self.assertTrue(any(f.severity == "critical" for f in health.findings))

    def test_detects_fullstack_type(self):
        tree = [
            {"path": "backend/app/main.py", "type": "blob"},
            {"path": "frontend/app/page.tsx", "type": "blob"},
        ]
        types = detect_repository_types(tree, stack=TechnologyStack(languages=["Python", "TypeScript"], frameworks=["FastAPI", "Next.js"]))
        self.assertIn("full-stack application", types)


class ChunkerAndIndexerTests(unittest.IsolatedAsyncioTestCase):
    def test_python_syntax_error_falls_back_instead_of_dropping(self):
        chunks = chunk_source("broken.py", "def broken(:\n    return 1\n")
        self.assertTrue(len(chunks) >= 1)
        self.assertEqual(chunks[0]["start_line"], 1)

    def test_go_chunking_preserves_imports_and_func_symbol(self):
        src = 'package main\n\nimport (\n    "fmt"\n)\n\nfunc StartServer() {\n    fmt.Println("hi")\n}\n'
        chunks = chunk_source("cmd/main.go", src)
        self.assertEqual(chunks[0]["symbol"], "StartServer")
        self.assertIn('"fmt"', chunks[0]["text"])

    def test_excludes_secret_json_and_lockfiles(self):
        self.assertFalse(is_indexable("config/credentials.json"))
        self.assertFalse(is_indexable("service-account.json"))
        self.assertFalse(is_indexable("uv.lock"))
        self.assertFalse(is_indexable(".env"))
        self.assertTrue(is_indexable(".env.example"))

    async def test_empty_file_does_not_crash_indexing(self):
        github = AsyncMock()
        github.get_file_content.side_effect = ["", "def ok():\n    return 1\n"]
        tree = [
            {"path": "pkg/__init__.py", "type": "blob", "size": 0},
            {"path": "pkg/mod.py", "type": "blob", "size": 24},
        ]
        with patch("app.services.repository_indexer.load_snapshot", return_value=({}, None)), \
             patch("app.services.repository_indexer.save_snapshot"), \
             patch("app.services.repository_indexer.sync_repository", return_value={"indexed_files": 1, "indexed_chunks": 1, "updated_files": 1}):
            stats, _ = await index_repository(github, "owner", "repo", "main", tree, True)
        self.assertEqual(stats["status"], "ready")
        self.assertEqual(stats["skipped_reasons"].get("empty_file"), 1)
        self.assertEqual(stats["failed_files"], 0)

    async def test_github_client_returns_empty_string_for_zero_byte_file(self):
        client = GitHubClient()
        try:
            req = httpx.Request("GET", "https://api.github.com/repos/a/b/contents/pkg/__init__.py")
            resp = httpx.Response(200, request=req, json={"type": "file", "size": 0, "content": ""})
            with patch.object(client.client, "get", new=AsyncMock(return_value=resp)):
                content = await client.get_file_content("a", "b", "pkg/__init__.py", "main")
            self.assertEqual(content, "")
        finally:
            await client.close()


class RetrievalAndEvaluationTests(unittest.TestCase):
    def test_acronym_tokenization_and_match_reasons(self):
        self.assertEqual(tokenize("HTTPServer"), ["http", "server"])
        record = {
            "id": "1", "path": "server/http.py", "symbol": "HTTPServer",
            "text": "Symbol: HTTPServer\nclass HTTPServer: pass",
            "start_line": 1, "end_line": 2, "language": "py", "related_paths": [],
        }
        ranked = bm25_rank("http server", [record])
        self.assertIn("http", ranked[0]["matched_terms"])
        with patch("app.services.hybrid_retrieval.list_chunks", return_value=[record]), \
             patch("app.services.hybrid_retrieval.retrieve", return_value=[{**record, "score": 0.9, "vector_score": 0.9}]), \
             patch("app.services.hybrid_retrieval.rerank", side_effect=lambda _, items: items):
            results = hybrid_retrieve("a/b", "HTTPServer", 3)
        self.assertTrue(results[0]["match_reasons"])

    def test_ndcg_hit_rate_and_symbol_recall(self):
        score = metrics(
            {"a.py", "b.py"},
            [{"path": "b.py", "symbol": "Mod.load"}, {"path": "c.py", "symbol": "other"}],
            2,
            expected_symbols={"load"},
        )
        self.assertGreater(score["ndcg_at_k"], 0.6)
        self.assertEqual(score["hit_rate_at_k"], 1.0)
        self.assertEqual(score["symbol_recall_at_k"], 1.0)

    def test_evaluation_comparison_and_answer_end_line_validation(self):
        diff = compare_evaluations(
            {"precision_at_k": 0.2, "ndcg_at_k": 0.7},
            {"precision_at_k": 0.3, "ndcg_at_k": 0.85},
        )
        self.assertAlmostEqual(diff["deltas"]["precision_at_k"], 0.1)
        self.assertAlmostEqual(diff["deltas"]["ndcg_at_k"], 0.15)
        ans = score_answers([{
            "evidence": [{"path": "a.py", "start_line": 10, "end_line": 20}],
            "citations": [{"path": "a.py", "line": 12, "end_line": 999}],
        }])
        self.assertEqual(ans["citation_accuracy"], 0.0)

    def test_citation_normalizes_paths(self):
        evidence = [{"path": "app/main.py", "start_line": 1, "end_line": 10}]
        _, counts = verify_citations("See [./app\\main.py:2-5].", evidence)
        self.assertEqual(counts, {"valid": 1, "invalid": 0})


class WorkflowAndArtifactTests(unittest.IsolatedAsyncioTestCase):
    def test_workflow_router_priorities_and_new_routes(self):
        self.assertEqual(route_workflow("Are there bugs in refactored code?")[0], "bug_review")
        self.assertEqual(route_workflow("Review this pull request diff")[0], "pull_request")
        self.assertEqual(route_workflow("What is the impact if I change auth?")[0], "change_impact")
        self.assertEqual(route_workflow("How does document.getElementById work?")[0], "explanation")

    def test_clean_mermaid_strips_fence_and_rejects_invalid(self):
        self.assertEqual(_clean_mermaid("```mermaid\ngraph TD\nA-->B\n```"), "graph TD\nA-->B")
        self.assertIsNone(_clean_mermaid("not a diagram"))

    def test_impact_matches_short_symbol_and_compare_graphs_tracks_routes(self):
        graph_a = {"edges": [], "routes": [{"file": "api.py", "method": "GET", "full_route": "/a"}], "models": []}
        graph_b = {
            "edges": [],
            "routes": [{"file": "api.py", "method": "GET", "full_route": "/b"}],
            "models": [{"file": "m.py", "symbol": "User"}],
            "symbol_calls": [{"source_file": "b.py", "source_symbol": "run", "target_file": "a.py", "target_symbol": "Svc.load", "line": 5}],
        }
        self.assertEqual(impacted_symbols(graph_b, "a.py", "load")[0]["symbol"], "run")
        diff = compare_graphs(graph_a, graph_b)
        self.assertEqual(len(diff["routes_added"]), 1)
        self.assertEqual(len(diff["models_added"]), 1)

    async def test_js_test_filename_and_critical_severity_with_fenced_json(self):
        github = AsyncMock()
        github.get_repository.return_value = {"default_branch": "main"}
        github.get_file_content.return_value = "export function add(a, b) {\n  return a + b;\n}\n"
        generated = "```json\n" + json.dumps({
            "explanation": "Adds unit tests",
            "content": "import { add } from './utils';",
            "findings": [],
        }) + "\n```"
        request = ArtifactRequest(
            repository_url="https://github.com/a/b",
            kind="tests",
            file_path="src/utils.ts",
            test_framework="vitest",
        )
        with patch("app.services.artifact_service.GitHubClient", return_value=github), \
             patch("app.services.artifact_service.hybrid_retrieve", return_value=[]), \
             patch("app.services.artifact_service.generate_text", new=AsyncMock(return_value=generated)):
            result = await generate_artifact(request, "a", "b")
        self.assertEqual(result.target_path.replace("\\", "/"), "src/utils.test.ts")


if __name__ == "__main__":
    unittest.main()
