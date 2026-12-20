import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from app.services.agent_workflow import gather_evidence
from app.services.citation_verification import verify_citations
from app.services.code_graph import build_code_graph
from app.services.hybrid_retrieval import compress_context, expand_queries
from app.services.impact_analysis import compare_graphs, impacted_symbols
from app.services.syntax_analysis import analyze_syntax
from app.services.evaluation_store import list_evaluations, record_evaluation
from app.services.chat_rag import generate_chat_response
from benchmarks.evaluate import metrics


class CodeIntelligenceTests(unittest.TestCase):
    def test_language_symbols_and_flow(self):
        examples = {
            "a.py": "def load(x):\n    y = x + 1\n    return y\n",
            "a.ts": "export function load(x: number) { const y = x + 1; return y; }",
            "a.js": "const load = x => { const y = x + 1; return y; };",
            "A.java": "class A { int load(int x) { int y = x + 1; return y; } }",
        }
        for path, source in examples.items():
            with self.subTest(path=path):
                facts = analyze_syntax(path, source)
                self.assertTrue(any("load" in s["name"] for s in facts["symbols"]))
                self.assertTrue(any(flow["target"] == "y" for flow in facts["data_flow"]) or path.endswith(".java"))
        self.assertEqual(analyze_syntax("broken.py", "def (")["symbols"], [])

    def test_cross_file_impact_and_revision_comparison(self):
        graph = build_code_graph({
            "pkg/service.py": "def load():\n    return 1\n",
            "pkg/api.py": "from pkg.service import load\ndef endpoint():\n    return load()\n",
        })
        impacted = impacted_symbols(graph, "pkg/service.py", "load")
        self.assertEqual(impacted[0]["symbol"], "endpoint")
        self.assertTrue(compare_graphs({"edges": []}, graph)["added"])
        self.assertTrue(compare_graphs(graph, {"edges": []})["removed"])

    def test_citations_and_context_window(self):
        evidence = [{"path": "a.py", "start_line": 10, "end_line": 15}]
        answer, counts = verify_citations("See [a.py:11-13] and [b.py:1] and [a.py:16].", evidence)
        self.assertEqual(counts, {"valid": 1, "invalid": 2})
        self.assertNotIn("[b.py:1]", answer)
        item = {"text": "Symbol: f\none\ntwo\nneedle\nfour", "symbol": "f", "start_line": 10, "end_line": 13}
        compressed = compress_context(item, "needle", 2)
        self.assertIn("needle", compressed["text"])
        self.assertEqual(compressed["end_line"] - compressed["start_line"], 1)
        self.assertLessEqual(len(expand_queries("How does it work?", "previous question")), 3)

    def test_workflow_records_empty_search(self):
        with patch("app.services.agent_workflow.hybrid_retrieve", return_value=[]):
            state = asyncio.run(gather_evidence("a/b", "Explain architecture"))
        self.assertEqual(state.steps[-1]["status"], "insufficient")

    def test_workflow_retries_empty_search_with_history(self):
        evidence = [{"path": "a.py", "symbol": "load", "start_line": 1, "end_line": 3}]
        with patch("app.services.agent_workflow.hybrid_retrieve", side_effect=[[], evidence]):
            state = asyncio.run(gather_evidence("a/b", "And that?", "load function"))
        self.assertEqual(state.evidence, evidence)
        self.assertIn({"tool": "search_retry", "status": "found"}, state.steps)

    def test_missing_provider_key_returns_configuration_message(self):
        with patch("app.services.chat_rag.LLM_PROVIDER", "gemini"), \
             patch("app.services.chat_rag.GEMINI_API_KEY", None), \
             patch("app.services.chat_rag.generate_text", new=AsyncMock()) as generate:
            answer, evidence, steps = asyncio.run(generate_chat_response("a/b", "Explain", []))
        self.assertIn("not configured", answer)
        self.assertEqual((evidence, steps), ([], []))
        generate.assert_not_awaited()

    def test_bounded_graph_on_larger_source_set(self):
        sources = {f"pkg/file{i}.py": f"def function{i}():\n    return {i}\n" for i in range(250)}
        graph = build_code_graph(sources)
        self.assertEqual(len(graph["nodes"]), 250)
        self.assertEqual(len(graph["symbols"]), 250)

    def test_metrics_and_recorded_runs(self):
        result = metrics({"a", "b"}, [{"path": "a"}, {"path": "a"}, {"path": "b"}], 3)
        self.assertAlmostEqual(result["precision_at_k"], 2 / 3)
        self.assertEqual(result["recall_at_k"], 1)
        self.assertEqual(result["mrr_at_k"], 1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "evaluations.jsonl"
            record_evaluation(result, path)
            with patch("app.services.evaluation_store.CHROMA_PERSIST_DIRECTORY", directory):
                self.assertIn(result, list_evaluations())
