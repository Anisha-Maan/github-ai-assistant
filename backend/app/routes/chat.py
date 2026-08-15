from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from app.models.chat import ChatRequest, ChatResponse
from app.services.github_client import GitHubClient
from app.services.chat_rag import generate_chat_response
from app.routes.repository import parse_repository_url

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

    github_client = GitHubClient()
    
    # Generate response
    answer, cited_files = generate_chat_response(
        repo_url=request.repository_url,
        query=request.query,
        history=request.history,
        github_client=github_client,
        owner=owner,
        repo=repository
    )

    return ChatResponse(
        answer=answer,
        cited_files=cited_files
    )
