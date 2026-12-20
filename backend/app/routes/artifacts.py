import logging
import asyncio
from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.models.artifacts import ArtifactRequest, ArtifactResponse
from app.services.artifact_service import generate_artifact
from app.services.change_intelligence import get_changes, review_pull_request
from app.services.repository_url import parse_repository_url
from app.core.config import BACKGROUND_INDEXING, REDIS_URL
from app.services.source_snapshot import load_graph
from app.services.impact_analysis import impacted_symbols, compare_graphs
from app.services.evaluation_store import list_answer_evaluations, list_evaluations

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/repository", tags=["Developer workflows"])


@router.get("/evaluations")
async def evaluations():
    runs, answers = await asyncio.gather(asyncio.to_thread(list_evaluations), asyncio.to_thread(list_answer_evaluations))
    return {"runs": runs, "answers": answers}


@router.get("/impact")
async def impact(repository_url: str, file_path: str, symbol: str):
    try:
        owner, repo = parse_repository_url(repository_url)
        graph = await asyncio.to_thread(load_graph, f"{owner.lower()}/{repo.lower()}")
        if graph is None:
            raise HTTPException(status_code=404, detail="Reanalyze the repository to save its source graph.")
        return {"impacted": impacted_symbols(graph, file_path, symbol)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/architecture-changes")
async def architecture_changes(repository_url: str, base: str, head: str):
    try:
        owner, repo = parse_repository_url(repository_url)
        repo_id = f"{owner.lower()}/{repo.lower()}"
        before, after = await asyncio.gather(asyncio.to_thread(load_graph, repo_id, base), asyncio.to_thread(load_graph, repo_id, head))
        if before is None or after is None:
            raise HTTPException(status_code=404, detail="Both revisions must have been indexed completely.")
        return compare_graphs(before, after)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/pull-requests/{number}/review")
async def review_pr(number: int, repository_url: str):
    if number < 1:
        raise HTTPException(status_code=400, detail="Pull request number must be positive.")
    try:
        owner, repo = parse_repository_url(repository_url)
        return await review_pull_request(owner, repo, number)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Pull request review failed")
        raise HTTPException(status_code=502, detail="Could not review this pull request.") from exc


@router.get("/jobs/{job_id}")
async def job_status(job_id: UUID):
    if not BACKGROUND_INDEXING:
        raise HTTPException(status_code=404, detail="Background indexing is disabled.")
    from app.worker import celery_app
    result = celery_app.AsyncResult(str(job_id))
    if result.state == "SUCCESS":
        return {"state": "complete", "result": result.result}
    if result.state == "FAILURE":
        return {"state": "error"}
    return {"state": result.state.lower(), "progress": result.info if result.state == "PROGRESS" else None}


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(job_id: UUID):
    if not BACKGROUND_INDEXING:
        raise HTTPException(status_code=404, detail="Background indexing is disabled.")
    from redis import Redis
    from app.worker import cancellation_key
    client = Redis.from_url(REDIS_URL)
    try:
        client.set(cancellation_key(str(job_id)), "1", ex=86400)
    finally:
        client.close()
    return {"status": "cancellation_requested"}


@router.get("/changes")
async def repository_changes(repository_url: str):
    try:
        owner, repo = parse_repository_url(repository_url)
        return await get_changes(owner, repo)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Repository comparison failed")
        raise HTTPException(status_code=502, detail="Could not compare repository revisions.") from exc


@router.post("/artifacts", response_model=ArtifactResponse)
async def create_artifact(request: ArtifactRequest):
    try:
        owner, repo = parse_repository_url(request.repository_url)
        return await generate_artifact(request, owner, repo)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Developer artifact generation failed")
        raise HTTPException(status_code=502, detail="Could not generate the requested artifact.") from exc
