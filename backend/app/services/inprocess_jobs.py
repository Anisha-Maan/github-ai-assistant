"""Lightweight in-process background indexing for single-instance hosts (e.g. Render Free)."""
from __future__ import annotations

import asyncio
import gc
import logging
import time
from typing import Any
from uuid import uuid4

from app.models.repository import TechnologyStack
from app.services.ai_summary import generate_ai_insights
from app.services.github_client import GitHubClient
from app.services.repository_indexer import IndexCancelledError, index_repository

logger = logging.getLogger(__name__)

_MAX_STORED_JOBS = 50
_jobs: dict[str, dict[str, Any]] = {}
_active_by_repo: dict[str, str] = {}
_cancelled: set[str] = set()
_tasks: set[asyncio.Task[None]] = set()
_index_lock: asyncio.Lock | None = None


def _get_lock() -> asyncio.Lock:
    global _index_lock
    if _index_lock is None:
        _index_lock = asyncio.Lock()
    return _index_lock


def _prune_old_jobs() -> None:
    if len(_jobs) <= _MAX_STORED_JOBS:
        return
    terminal = [
        (job_id, info.get("updated_at", 0.0))
        for job_id, info in _jobs.items()
        if info.get("state") in {"complete", "error", "cancelled", "busy"}
    ]
    terminal.sort(key=lambda item: item[1])
    for job_id, _ in terminal[: max(0, len(_jobs) - _MAX_STORED_JOBS)]:
        _jobs.pop(job_id, None)
        _cancelled.discard(job_id)


def get_active_job_for_repo(repo_id: str) -> str | None:
    job_id = _active_by_repo.get(repo_id.lower())
    if not job_id:
        return None
    job = _jobs.get(job_id)
    if job and job.get("state") in {"pending", "started", "progress"}:
        return job_id
    _active_by_repo.pop(repo_id.lower(), None)
    return None


def get_inprocess_job(job_id: str) -> dict[str, Any] | None:
    job = _jobs.get(job_id)
    if not job:
        return None
    return {
        "state": job["state"],
        "progress": job.get("progress"),
        "result": job.get("result"),
        "error": job.get("error"),
    }


def cancel_inprocess_job(job_id: str) -> bool:
    if job_id not in _jobs:
        return False
    _cancelled.add(job_id)
    return True


def enqueue_index_job(
    owner: str,
    repository: str,
    commit: str,
    tree: list[dict[str, Any]],
    complete: bool,
    details: dict[str, Any],
) -> tuple[str, bool]:
    """Start an in-process indexing task; returns (job_id, is_duplicate)."""
    repo_id = f"{owner.lower()}/{repository.lower()}"
    existing = get_active_job_for_repo(repo_id)
    if existing:
        return existing, True

    job_id = str(uuid4())
    _jobs[job_id] = {
        "state": "pending",
        "progress": None,
        "result": None,
        "error": None,
        "repo_id": repo_id,
        "updated_at": time.time(),
    }
    _active_by_repo[repo_id] = job_id
    _prune_old_jobs()

    async def run() -> None:
        job = _jobs[job_id]

        def progress(
            done: int,
            total: int,
            phase: str = "fetching",
            failed_files: int = 0,
            skipped_files: int = 0,
            current_file: str | None = None,
        ) -> None:
            if job_id in _cancelled:
                raise IndexCancelledError()
            meta: dict[str, Any] = {
                "done": done,
                "total": total,
                "phase": phase,
                "failed_files": failed_files,
                "skipped_files": skipped_files,
            }
            if current_file:
                meta["current_file"] = current_file
            job["state"] = "progress"
            job["progress"] = meta
            job["updated_at"] = time.time()

        # Serialize indexing across repos so constrained hosts (512 MB RAM) do not OOM.
        async with _get_lock():
            if job_id in _cancelled:
                job["state"] = "cancelled"
                job["result"] = {"status": "cancelled", "indexing": {"status": "cancelled", "indexed_files": 0, "indexed_chunks": 0}}
                job["updated_at"] = time.time()
                return

            job["state"] = "started"
            job["updated_at"] = time.time()
            github = GitHubClient()
            try:
                stats, graph = await index_repository(
                    github, owner, repository, commit, tree, complete, commit, progress
                )
                if job_id in _cancelled:
                    job["state"] = "cancelled"
                    job["result"] = {"status": "cancelled", "indexing": {"status": "cancelled", "indexed_files": 0, "indexed_chunks": 0}}
                    return
                if stats["status"] == "error":
                    job["state"] = "error"
                    job["error"] = stats.get("error") or "Indexing failed."
                    job["result"] = {"status": "error", "error": job["error"], "indexing": stats, "code_graph": graph}
                    return
                job["state"] = "progress"
                job["progress"] = {"done": 1, "total": 1, "phase": "insights"}
                job["updated_at"] = time.time()
                stack = TechnologyStack.model_validate(details.get("stack") or {})
                summary, architecture = await generate_ai_insights(
                    repository, details.get("description"), details.get("readme"), tree, stack, graph
                )
                job["state"] = "complete"
                job["result"] = {
                    "status": stats["status"],
                    "indexing": stats,
                    "code_graph": graph,
                    "ai_summary": summary,
                    "ai_architecture": architecture,
                }
            except IndexCancelledError:
                job["state"] = "cancelled"
                job["result"] = {"status": "cancelled", "indexing": {"status": "cancelled", "indexed_files": 0, "indexed_chunks": 0}}
            except Exception as exc:
                logger.exception("In-process index job failed for %s", repo_id)
                job["state"] = "error"
                job["error"] = str(exc) or "Indexing failed."
                job["result"] = {
                    "status": "error",
                    "error": job["error"],
                    "indexing": {"status": "error", "indexed_files": 0, "indexed_chunks": 0},
                }
            finally:
                await github.close()
                job["updated_at"] = time.time()
                if _active_by_repo.get(repo_id) == job_id:
                    _active_by_repo.pop(repo_id, None)
                _cancelled.discard(job_id)
                gc.collect()

    task = asyncio.create_task(run())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return job_id, False
