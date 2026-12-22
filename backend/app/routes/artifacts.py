import logging
import asyncio
from uuid import UUID

from fastapi import APIRouter, HTTPException

from app.models.artifacts import ArtifactRequest, ArtifactResponse
from app.services.artifact_service import generate_artifact
from app.services.change_intelligence import get_changes, review_pull_request
from app.services.repository_url import parse_repository_url
from app.core.config import ASYNC_INDEX_IN_PROCESS, BACKGROUND_INDEXING, REDIS_URL
from app.services.source_snapshot import load_graph
from app.services.impact_analysis import impacted_symbols, compare_graphs
from app.services.evaluation_store import compare_evaluations, list_answer_evaluations, list_evaluations

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/repository", tags=["Developer workflows"])


@router.get("/evaluations")
async def evaluations():
    runs, answers = await asyncio.gather(asyncio.to_thread(list_evaluations), asyncio.to_thread(list_answer_evaluations))
    return {"runs": runs, "answers": answers}


@router.get("/evaluations/compare")
async def evaluations_compare(baseline_index: int = 1, candidate_index: int = 0):
    runs = await asyncio.to_thread(list_evaluations)
    if len(runs) < 2:
        raise HTTPException(status_code=404, detail="At least two benchmark runs are required for comparison.")
    if baseline_index < 0 or candidate_index < 0 or baseline_index >= len(runs) or candidate_index >= len(runs):
        raise HTTPException(status_code=400, detail="Run indices are out of range.")
    return compare_evaluations(runs[baseline_index], runs[candidate_index])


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
        if ASYNC_INDEX_IN_PROCESS:
            from app.services.inprocess_jobs import get_inprocess_job
            state = get_inprocess_job(str(job_id))
            if state is None:
                return {"state": "error", "error": "Indexing job not found (the server may have restarted)."}
            return state
        raise HTTPException(status_code=404, detail="Background indexing is disabled.")
    from app.worker import celery_app
    result = celery_app.AsyncResult(str(job_id))
    if result.state == "SUCCESS":
        payload = result.result if isinstance(result.result, dict) else {}
        inner_status = payload.get("status")
        if inner_status == "cancelled":
            return {"state": "cancelled", "result": payload}
        if inner_status == "busy":
            return {"state": "busy", "result": payload, "error": "An indexing job is already running for this repository."}
        if inner_status == "error":
            return {"state": "error", "result": payload, "error": payload.get("error") or "Indexing failed."}
        return {"state": "complete", "result": payload}
    if result.state == "FAILURE":
        return {"state": "error", "error": str(result.info) if result.info else "Background indexing failed."}
    if result.state == "REVOKED":
        return {"state": "cancelled"}
    return {
        "state": result.state.lower(),
        "progress": result.info if result.state == "PROGRESS" and isinstance(result.info, dict) else None,
    }


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(job_id: UUID):
    if not BACKGROUND_INDEXING:
        if ASYNC_INDEX_IN_PROCESS:
            from app.services.inprocess_jobs import cancel_inprocess_job
            if not cancel_inprocess_job(str(job_id)):
                raise HTTPException(status_code=404, detail="Indexing job not found.")
            return {"status": "cancellation_requested"}
        raise HTTPException(status_code=404, detail="Background indexing is disabled.")
    from redis import Redis
    from app.worker import cancellation_key, celery_app
    client = Redis.from_url(REDIS_URL)
    try:
        client.set(cancellation_key(str(job_id)), "1", ex=86400)
        celery_app.control.revoke(str(job_id), terminate=False)
    except Exception as exc:
        logger.warning("Could not cancel job %s: %s", job_id, exc)
        raise HTTPException(status_code=503, detail="Could not reach job queue to cancel indexing.") from exc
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
