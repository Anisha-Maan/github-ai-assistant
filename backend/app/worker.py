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
from app.services.repository_indexer import index_repository

celery_app = Celery("repository", broker=REDIS_URL, backend=REDIS_URL)
celery_app.conf.update(task_track_started=True, task_time_limit=3600, result_expires=86400)
logger = logging.getLogger(__name__)


class IndexCancelled(Exception):
    pass


def cancellation_key(job_id: str) -> str:
    return f"repository:index:cancel:{job_id}"


@celery_app.task(bind=True, name="repository.index")
def index_job(self, owner: str, repo: str, commit: str, tree: list, complete: bool, details: dict):
    redis = Redis.from_url(REDIS_URL)
    lock = redis.lock(f"repository:index:lock:{owner.lower()}/{repo.lower()}", timeout=3600)
    acquired = False

    def progress(done: int, total: int):
        if redis.exists(cancellation_key(self.request.id)):
            raise IndexCancelled()
        self.update_state(state="PROGRESS", meta={"done": done, "total": total})

    async def run():
        github = GitHubClient()
        try:
            stats, graph = await index_repository(github, owner, repo, commit, tree, complete, commit, progress)
            if redis.exists(cancellation_key(self.request.id)):
                return {"status": "cancelled"}
            if stats["status"] == "error":
                raise self.retry(countdown=30 * (self.request.retries + 1), max_retries=2)
            summary, architecture = await generate_ai_insights(
                repo, details.get("description"), details.get("readme"), tree,
                TechnologyStack.model_validate(details["stack"]), graph,
            )
            return {"status": stats["status"], "indexing": stats, "code_graph": graph,
                    "ai_summary": summary, "ai_architecture": architecture}
        finally:
            await github.close()

    try:
        acquired = lock.acquire(blocking=False)
        if not acquired:
            return {"status": "busy", "indexing": {"status": "busy", "indexed_files": 0, "indexed_chunks": 0}}
        return asyncio.run(run())
    finally:
        if acquired:
            try:
                lock.release()
            except LockError:
                logger.warning("Index job lock expired before release for %s/%s", owner, repo)
        redis.close()
