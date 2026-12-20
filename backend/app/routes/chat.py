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
        sources = [{key: item[key] for key in ("path", "symbol", "start_line", "end_line", "language", "score")} for item in citations]
        return ChatResponse(answer=answer, cited_files=list(dict.fromkeys(item["path"] for item in citations)), citations=sources, citation_check=check, agent_steps=steps)
    except Exception as exc:
        logger.exception("Repository chat failed for %s", repo_id)
        raise HTTPException(status_code=502, detail="The repository assistant could not generate an answer. Check the backend provider configuration and logs.") from exc


@router.get("/index-status")
async def get_index_status(repository_url: str):
    try:
        owner, repository = parse_repository_url(repository_url)
        stats = await asyncio.to_thread(repository_stats, f"{owner.lower()}/{repository.lower()}")
        return {"status": "ready" if stats["indexed_chunks"] else "not_indexed", **stats}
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
