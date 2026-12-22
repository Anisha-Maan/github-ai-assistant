import asyncio
import logging
from fastapi import APIRouter, HTTPException
from app.models.chat import ChatRequest, ChatResponse, SearchRequest
from app.services.chat_rag import generate_chat_response
from app.services.repository_url import parse_repository_url
from app.services.vector_store import repository_stats, retrieve
from app.services.hybrid_retrieval import hybrid_retrieve
from app.services.citation_verification import verify_citations

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/repository",
    tags=["Chat"],
)

@router.post(
    "/chat",
    response_model=ChatResponse,
)
async def chat_with_repository(request: ChatRequest):
    try:
        owner, repository = parse_repository_url(request.repository_url)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    repo_id = f"{owner.lower()}/{repository.lower()}"
    try:
        answer, citations, steps = await generate_chat_response(repo_id, request.query, request.history)
        answer, check = verify_citations(answer, citations)
        sources = [
            {
                key: item[key]
                for key in ("path", "symbol", "start_line", "end_line", "language", "score", "score_kind", "confidence", "match_reasons")
                if key in item
            }
            for item in citations
        ]
        return ChatResponse(answer=answer, cited_files=list(dict.fromkeys(item["path"] for item in citations)), citations=sources, citation_check=check, agent_steps=steps)
    except Exception as exc:
        logger.exception("Repository chat failed for %s", repo_id)
        raise HTTPException(status_code=502, detail="The repository assistant could not generate an answer. Check the backend provider configuration and logs.") from exc


@router.get("/index-status")
async def get_index_status(repository_url: str):
    try:
        owner, repository = parse_repository_url(repository_url)
        repo_id = f"{owner.lower()}/{repository.lower()}"
        stats = await asyncio.to_thread(repository_stats, repo_id)
        status = "ready" if stats["indexed_chunks"] else "not_indexed"
        job_id = None
        from app.core.config import ASYNC_INDEX_IN_PROCESS, BACKGROUND_INDEXING, REDIS_URL
        if BACKGROUND_INDEXING:
            try:
                from redis import Redis
                from app.worker import active_job_key, celery_app
                client = Redis.from_url(REDIS_URL)
                try:
                    raw = client.get(active_job_key(repo_id))
                    if raw:
                        candidate = raw.decode() if isinstance(raw, bytes) else str(raw)
                        state = celery_app.AsyncResult(candidate).state
                        if state in {"PENDING", "STARTED", "PROGRESS", "RETRY"}:
                            job_id = candidate
                            status = "indexing" if state in {"STARTED", "PROGRESS"} else "queued"
                finally:
                    client.close()
            except Exception:
                logger.warning("Could not read active job status for %s", repo_id)
        elif ASYNC_INDEX_IN_PROCESS:
            from app.services.inprocess_jobs import get_active_job_for_repo, get_inprocess_job
            active = get_active_job_for_repo(repo_id)
            if active:
                job_id = active
                info = get_inprocess_job(active)
                status = "indexing" if info and info["state"] in {"started", "progress"} else "queued"
        payload = {"status": status, **stats}
        if job_id:
            payload["job_id"] = job_id
        return payload
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Could not read repository index status")
        raise HTTPException(status_code=503, detail="Semantic index is unavailable") from exc


@router.post("/search")
async def semantic_search(request: SearchRequest):
    try:
        owner, repository = parse_repository_url(request.repository_url)
        filters = {key: value for key, value in {"file_path": request.file_path, "language": request.language, "chunk_type": request.chunk_type}.items() if value}
        matches = await asyncio.to_thread(hybrid_retrieve, f"{owner.lower()}/{repository.lower()}", request.query, request.top_k, filters)
        return {"results": matches}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Repository semantic search failed")
        raise HTTPException(status_code=503, detail="Semantic retrieval is unavailable") from exc
