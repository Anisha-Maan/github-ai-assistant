"""Build and refresh the semantic index from a GitHub tree."""
from __future__ import annotations

import asyncio
import hashlib
import inspect
import json
import logging
from typing import Any, Callable

from app.core.config import INDEX_CONCURRENCY, MAX_FILE_SIZE, MAX_INDEX_FILES
from app.services.code_chunker import chunk_source, is_indexable
from app.services.code_graph import build_code_graph
from app.services.coverage_report import parse_coverage
from app.services.github_client import GitHubClient, GitHubRateLimitError
from app.services.source_snapshot import load_snapshot, save_snapshot
from app.services.vector_store import sync_repository

logger = logging.getLogger(__name__)

_CODE_PRIORITY_SUFFIXES = {
    ".py", ".pyi", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs",
    ".go", ".rs", ".java", ".kt", ".kts", ".scala", ".rb", ".php",
    ".cs", ".c", ".cpp", ".h", ".hpp", ".swift", ".dart", ".ex", ".exs",
    ".vue", ".svelte", ".astro",
}
_CONFIG_PRIORITY_SUFFIXES = {".sql", ".graphql", ".gql", ".proto", ".tf", ".yaml", ".yml", ".toml", ".json"}
_DOC_PRIORITY_SUFFIXES = {".md", ".mdx", ".rst", ".txt"}


class IndexCancelledError(BaseException):
    """Raised to abort indexing cooperatively without being swallowed by generic error handlers."""


def _path_priority(path: str) -> tuple[int, int, str]:
    lower = path.lower()
    depth = lower.count("/")
    if any(part in {"test", "tests", "__tests__", "spec"} for part in lower.split("/")[:-1]):
        tier = 2
    elif any(lower.endswith(ext) for ext in _CODE_PRIORITY_SUFFIXES):
        tier = 0
    elif any(lower.endswith(ext) for ext in _CONFIG_PRIORITY_SUFFIXES):
        tier = 1
    elif any(lower.endswith(ext) for ext in _DOC_PRIORITY_SUFFIXES):
        tier = 3
    else:
        tier = 2
    return (tier, depth, path)


def _emit_progress(
    progress: Callable[..., None] | None,
    done: int,
    total: int,
    phase: str = "fetching",
    *,
    failed_files: int = 0,
    skipped_files: int = 0,
    current_file: str | None = None,
) -> None:
    if not progress:
        return
    try:
        sig = inspect.signature(progress)
        params = list(sig.parameters.values())
        accepts_kwargs = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params)
        if accepts_kwargs or len(params) >= 3:
            progress(done, total, phase=phase, failed_files=failed_files, skipped_files=skipped_files, current_file=current_file)
        else:
            progress(done, total)
    except (ValueError, TypeError):
        progress(done, total)


async def index_repository(
    github: GitHubClient,
    owner: str,
    repository: str,
    branch: str,
    tree: list[dict[str, Any]],
    complete_tree: bool,
    commit: str = "",
    progress: Callable[..., None] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Fetch source files, enrich chunks with relationships, and save vectors."""
    empty_graph: dict[str, list] = {"nodes": [], "edges": [], "routes": [], "models": []}
    blob_items = [
        item for item in tree
        if item.get("type") in {"blob", "file"} and item.get("path")
    ]
    total_files = len(blob_items)
    skipped_reasons: dict[str, int] = {}

    def skip(reason: str) -> None:
        skipped_reasons[reason] = skipped_reasons.get(reason, 0) + 1

    indexable_paths: list[str] = []
    for item in blob_items:
        path = item["path"]
        size = int(item.get("size") or 0)
        if not is_indexable(path):
            skip("unsupported_or_ignored")
            continue
        if size > MAX_FILE_SIZE:
            skip("file_too_large")
            continue
        indexable_paths.append(path)

    paths = sorted(indexable_paths, key=_path_priority)
    selected = paths[:MAX_INDEX_FILES]
    if len(paths) > MAX_INDEX_FILES:
        skipped_reasons["max_index_files_limit"] = len(paths) - MAX_INDEX_FILES

    sources: dict[str, str] = {}
    failed_paths: list[str] = []
    unchanged_files = 0
    done_count = 0

    try:
        repo_id = f"{owner.lower()}/{repository.lower()}"
        cached, _ = await asyncio.to_thread(load_snapshot, repo_id)
        hashes = {item["path"]: item.get("sha", "") for item in blob_items}
        semaphore = asyncio.Semaphore(max(1, INDEX_CONCURRENCY))

        async def fetch_one(path: str) -> tuple[str, str | None, bool, str | None]:
            sha = hashes.get(path, "")
            previous = cached.get(path)
            if sha and previous and previous[0] == sha:
                return path, previous[1], True, None
            async with semaphore:
                try:
                    content = await github.get_file_content(owner, repository, path, branch)
                except GitHubRateLimitError:
                    raise
                except Exception as exc:
                    logger.warning("Failed to fetch %s/%s:%s: %s", owner, repository, path, exc)
                    return path, None, False, str(exc)
            if content is None:
                return path, None, False, "file_unavailable"
            return path, content, False, None

        if not selected:
            _emit_progress(progress, 0, 0, phase="analyzing", failed_files=0, skipped_files=sum(skipped_reasons.values()))
        else:
            tasks = [asyncio.create_task(fetch_one(path)) for path in selected]
            try:
                for future in asyncio.as_completed(tasks):
                    path, content, from_cache, err = await future
                    done_count += 1
                    if err is not None or content is None:
                        failed_paths.append(path)
                    elif from_cache:
                        unchanged_files += 1
                        if content and len(content.encode("utf-8")) <= MAX_FILE_SIZE:
                            sources[path] = content
                        elif content == "":
                            skip("empty_file")
                        else:
                            skip("file_too_large")
                    elif content == "":
                        skip("empty_file")
                    elif len(content.encode("utf-8")) <= MAX_FILE_SIZE:
                        sources[path] = content
                    else:
                        skip("file_too_large")
                    _emit_progress(
                        progress,
                        done_count,
                        len(selected),
                        phase="fetching",
                        failed_files=len(failed_paths),
                        skipped_files=sum(skipped_reasons.values()),
                        current_file=path,
                    )
            except BaseException:
                for task in tasks:
                    if not task.done():
                        task.cancel()
                raise

        if selected and len(failed_paths) == len(selected):
            error_msg = f"Could not read any of the {len(selected)} selected source files."
            logger.error("%s (%s/%s)", error_msg, owner, repository)
            return {
                "status": "error",
                "error": error_msg,
                "total_files": total_files,
                "indexable_files": len(paths),
                "indexed_files": 0,
                "indexed_chunks": 0,
                "unchanged_files": 0,
                "updated_files": 0,
                "failed_files": len(failed_paths),
                "skipped_files": sum(skipped_reasons.values()),
                "failed_paths": failed_paths[:20],
                "skipped_reasons": skipped_reasons,
            }, empty_graph

        _emit_progress(progress, len(selected), len(selected), phase="analyzing", failed_files=len(failed_paths), skipped_files=sum(skipped_reasons.values()))
        graph = await asyncio.to_thread(build_code_graph, sources)
        graph["coverage"] = []
        for item in blob_items:
            path = item.get("path", "")
            filename = path.split("/")[-1].lower()
            if filename not in {"coverage.json", "coverage.xml", "coverage-summary.json"} or int(item.get("size") or 0) > MAX_FILE_SIZE:
                continue
            try:
                sha = hashes.get(path, "")
                previous = cached.get(path)
                if sha and previous and previous[0] == sha:
                    cov_content = previous[1]
                else:
                    cov_content = await github.get_file_content(owner, repository, path, branch)
                report = parse_coverage(path, cov_content) if cov_content else None
                if report:
                    graph["coverage"].append(report)
            except Exception:
                logger.warning("Could not read coverage report %s", path)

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
            rel_json = json.dumps(sorted(neighbors.get(path, set())))
            for chunk in chunk_source(path, source):
                chunk["related_paths"] = rel_json
                if links:
                    chunk["text"] += "\nStatic relationships:\n" + "\n".join(links)
                # Include index format and relationships in the change fingerprint.
                fingerprint = f"v4:{chunk['file_hash']}:{rel_json}:{links}"
                digest = hashlib.sha256(fingerprint.encode()).hexdigest()
                chunk["file_hash"] = digest
                chunk["id"] = hashlib.sha256(f"{chunk['id']}:{digest}".encode()).hexdigest()
                chunks.append(chunk)

        _emit_progress(progress, len(selected), len(selected), phase="embedding", failed_files=len(failed_paths), skipped_files=sum(skipped_reasons.values()))
        complete = complete_tree and len(paths) <= MAX_INDEX_FILES and len(failed_paths) == 0
        stats = await asyncio.to_thread(sync_repository, repo_id, chunks, complete)

        _emit_progress(progress, len(selected), len(selected), phase="saving", failed_files=len(failed_paths), skipped_files=sum(skipped_reasons.values()))
        snapshot = {path: (hashes.get(path, ""), source) for path, source in sources.items()}
        await asyncio.to_thread(save_snapshot, repo_id, snapshot, commit, complete, graph)

        result_stats: dict[str, Any] = {
            **stats,
            "status": "ready" if complete else "partial",
            "total_files": total_files,
            "indexable_files": len(paths),
            "unchanged_files": unchanged_files,
            "failed_files": len(failed_paths),
            "skipped_files": sum(skipped_reasons.values()),
            "failed_paths": failed_paths[:20],
            "skipped_reasons": skipped_reasons,
        }
        return result_stats, graph
    except IndexCancelledError:
        raise
    except GitHubRateLimitError as exc:
        logger.warning("GitHub rate limit during indexing for %s/%s: %s", owner, repository, exc)
        return {
            "status": "error",
            "error": str(exc),
            "retryable": False,
            "total_files": total_files,
            "indexable_files": len(paths),
            "indexed_files": 0,
            "indexed_chunks": 0,
            "failed_files": len(failed_paths),
            "skipped_files": sum(skipped_reasons.values()),
            "failed_paths": failed_paths[:20],
            "skipped_reasons": skipped_reasons,
        }, empty_graph
    except Exception as exc:
        logger.exception("Could not update the index for %s/%s", owner, repository)
        return {
            "status": "error",
            "error": str(exc) or "Unexpected indexing error.",
            "retryable": True,
            "total_files": total_files,
            "indexable_files": len(paths),
            "indexed_files": 0,
            "indexed_chunks": 0,
            "failed_files": len(failed_paths),
            "skipped_files": sum(skipped_reasons.values()),
            "failed_paths": failed_paths[:20],
            "skipped_reasons": skipped_reasons,
        }, empty_graph
