"""Build and refresh the semantic index from a GitHub tree."""
import asyncio
import hashlib
import json
import logging
from typing import Any, Callable

from app.core.config import MAX_FILE_SIZE, MAX_INDEX_FILES
from app.services.code_chunker import chunk_source, is_indexable
from app.services.code_graph import build_code_graph
from app.services.coverage_report import parse_coverage
from app.services.github_client import GitHubClient
from app.services.source_snapshot import load_snapshot, save_snapshot
from app.services.vector_store import sync_repository

logger = logging.getLogger(__name__)


async def index_repository(
    github: GitHubClient,
    owner: str,
    repository: str,
    branch: str,
    tree: list[dict[str, Any]],
    complete_tree: bool,
    commit: str = "",
    progress: Callable[[int, int], None] | None = None,
) -> tuple[dict[str, int | str], dict[str, Any]]:
    """Fetch source files, enrich chunks with relationships, and save vectors."""
    empty_graph = {"nodes": [], "edges": [], "routes": [], "models": []}
    paths = sorted(
        item["path"]
        for item in tree
        if item.get("type") in {"blob", "file"}
        and item.get("path")
        and is_indexable(item["path"])
        and item.get("size", 0) <= MAX_FILE_SIZE
    )
    sources: dict[str, str] = {}
    try:
        repo_id = f"{owner.lower()}/{repository.lower()}"
        cached, _ = await asyncio.to_thread(load_snapshot, repo_id)
        hashes = {item["path"]: item.get("sha", "") for item in tree if item.get("path")}
        selected = paths[:MAX_INDEX_FILES]
        for index, path in enumerate(selected):
            if progress:
                progress(index, len(selected))
            sha = hashes.get(path, "")
            previous = cached.get(path)
            if sha and previous and previous[0] == sha:
                content = previous[1]
            else:
                content = await github.get_file_content(owner, repository, path, branch)
            if content is None:
                raise RuntimeError(f"Could not read {path}")
            if content and len(content.encode("utf-8")) <= MAX_FILE_SIZE:
                sources[path] = content

        graph = build_code_graph(sources)
        graph["coverage"] = []
        for item in tree:
            path = item.get("path", "")
            if path.split("/")[-1] not in {"coverage.json", "coverage.xml", "coverage-summary.json"} or item.get("size", 0) > MAX_FILE_SIZE:
                continue
            try:
                content = await github.get_file_content(owner, repository, path, branch)
                report = parse_coverage(path, content) if content else None
                if report:
                    graph["coverage"].append(report)
            except Exception:
                logger.warning("Could not read coverage report %s", path)
        if progress:
            progress(len(selected), len(selected))
        relationships: dict[str, list[str]] = {}
        neighbors: dict[str, set[str]] = {}
        for edge in graph["edges"]:
            description = f"{edge['kind']} {edge['target']} ({edge['detail']})"
            relationships.setdefault(edge["source"], []).append(description)
            neighbors.setdefault(edge["source"], set()).add(edge["target"])
            neighbors.setdefault(edge["target"], set()).add(edge["source"])

        chunks = []
        for path, source in sources.items():
            links = relationships.get(path, [])[:12]
            for chunk in chunk_source(path, source):
                chunk["related_paths"] = json.dumps(sorted(neighbors.get(path, set())))
                if links:
                    link_text = "\n".join(links)
                    chunk["text"] += "\nStatic relationships:\n" + link_text
                # Include the index format and relationships in the change fingerprint.
                fingerprint = f"v3:{chunk['file_hash']}:{chunk['related_paths']}:{links}"
                digest = hashlib.sha256(fingerprint.encode()).hexdigest()
                chunk["file_hash"] = digest
                chunk["id"] = hashlib.sha256(f"{chunk['id']}:{digest}".encode()).hexdigest()
                chunks.append(chunk)

        complete = complete_tree and len(paths) <= MAX_INDEX_FILES
        stats = await asyncio.to_thread(sync_repository, repo_id, chunks, complete)
        snapshot = {path: (hashes.get(path, ""), source) for path, source in sources.items()}
        await asyncio.to_thread(save_snapshot, repo_id, snapshot, commit, complete, graph)
        return {**stats, "status": "ready" if complete else "partial"}, graph
    except Exception:
        logger.exception("Could not update the index for %s/%s", owner, repository)
        return {"status": "error", "indexed_files": 0, "indexed_chunks": 0}, empty_graph
