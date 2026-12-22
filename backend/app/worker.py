"""Celery worker for repository indexing. Cancellation is cooperative."""
import asyncio
import logging

from celery import Celery
from redis import Redis
from redis.exceptions import LockError

from app.core.config import REDIS_URL
from app.models.repository import TechnologyStack
from app.services.ai_summary import generate_ai_insights
from app.services.github_client import GitHubClient
from app.services.repository_indexer import IndexCancelledError, index_repository

celery_app = Celery("repository", broker=REDIS_URL, backend=REDIS_URL)
celery_app.conf.update(
    task_track_started=True,
    task_time_limit=3600,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    result_expires=86400,
)
logger = logging.getLogger(__name__)


class IndexCancelled(IndexCancelledError):
    pass


def cancellation_key(job_id: str) -> str:
    return f"repository:index:cancel:{job_id}"


def active_job_key(repo_id: str) -> str:
    return f"repository:index:active:{repo_id.lower()}"


@celery_app.task(bind=True, name="repository.index")
def index_job(self, owner: str, repo: str, commit: str, tree: list, complete: bool, details: dict):
    repo_id = f"{owner.lower()}/{repo.lower()}"
    redis = Redis.from_url(REDIS_URL)
    lock = redis.lock(f"repository:index:lock:{repo_id}", timeout=3600)
    acquired = False

    def progress(
        done: int,
        total: int,
        phase: str = "fetching",
        failed_files: int = 0,
        skipped_files: int = 0,
        current_file: str | None = None,
    ):
        if redis.exists(cancellation_key(self.request.id)):
            raise IndexCancelled()
        meta = {
            "done": done,
            "total": total,
            "phase": phase,
            "failed_files": failed_files,
            "skipped_files": skipped_files,
        }
        if current_file:
            meta["current_file"] = current_file
        self.update_state(state="PROGRESS", meta=meta)

    async def run():
        github = GitHubClient()
        try:
            stats, graph = await index_repository(github, owner, repo, commit, tree, complete, commit, progress)
            if redis.exists(cancellation_key(self.request.id)):
                return {"status": "cancelled", "indexing": {"status": "cancelled", "indexed_files": 0, "indexed_chunks": 0}}
            if stats["status"] == "error":
                if stats.get("retryable", True) and self.request.retries < 2:
                    raise self.retry(countdown=30 * (self.request.retries + 1), max_retries=2)
                return {
                    "status": "error",
                    "error": stats.get("error", "Indexing failed."),
                    "indexing": stats,
                    "code_graph": graph,
                }
            if self.request.id:
                self.update_state(state="PROGRESS", meta={"done": 1, "total": 1, "phase": "insights"})
            stack = TechnologyStack.model_validate(details.get("stack") or {})
            summary, architecture = await generate_ai_insights(
                repo, details.get("description"), details.get("readme"), tree, stack, graph,
            )
            return {
                "status": stats["status"],
                "indexing": stats,
                "code_graph": graph,
                "ai_summary": summary,
                "ai_architecture": architecture,
            }
        finally:
            await github.close()

    try:
        acquired = lock.acquire(blocking=False)
        if not acquired:
            return {"status": "busy", "indexing": {"status": "busy", "indexed_files": 0, "indexed_chunks": 0}}
        if self.request.id:
            redis.set(active_job_key(repo_id), self.request.id, ex=3600)
        try:
            return asyncio.run(run())
        except IndexCancelled:
            return {"status": "cancelled", "indexing": {"status": "cancelled", "indexed_files": 0, "indexed_chunks": 0}}
    finally:
        if acquired:
            try:
                redis.delete(active_job_key(repo_id))
            except Exception:
                logger.warning("Could not clear active job key for %s", repo_id)
            try:
                lock.release()
            except LockError:
                logger.warning("Index job lock expired before release for %s/%s", owner, repo)
        redis.close()
