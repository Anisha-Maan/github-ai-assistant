"""HTTP endpoint for repository analysis."""
import asyncio
import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse
import httpx
from pydantic import BaseModel, Field

from app.core.config import ASYNC_INDEX_IN_PROCESS, BACKGROUND_INDEXING, MAX_FILES
from app.models.repository import RepositoryAnalysisResponse, RepositoryErrorResponse
from app.services.ai_summary import generate_ai_insights
from app.services.github_client import GitHubClient, GitHubRateLimitError
from app.services.health_scorer import calculate_health_score
from app.services.repository_analyzer import (
    build_file_tree,
    calculate_statistics,
    enrich_technology_stack,
)
from app.services.repository_indexer import index_repository
from app.services.repository_url import parse_repository_url

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/repository", tags=["Repository"])


class AnalyzeRequest(BaseModel):
    repository_url: str = Field(min_length=1, max_length=2048)


def error_response(status: int, code: str, message: str, suggestion: str | None = None):
    error = {"code": code, "message": message}
    if suggestion:
        error["suggestion"] = suggestion
    return JSONResponse(status_code=status, content={"status": "error", "error": error})


@router.post(
    "/analyze",
    response_model=RepositoryAnalysisResponse,
    responses={
        400: {"model": RepositoryErrorResponse},
        403: {"model": RepositoryErrorResponse},
        500: {"model": RepositoryErrorResponse},
    },
)
async def analyze_repository(request: AnalyzeRequest):
    github = GitHubClient()
    try:
        owner, repository = parse_repository_url(request.repository_url)
        metadata = await github.get_repository(owner, repository)
        branch = metadata["default_branch"]
        commit = (await github.get_latest_commit(owner, repository, branch))["sha"]
        languages, tree_response, readme = await asyncio.gather(
            github.get_languages(owner, repository),
            github.get_tree(owner, repository, commit),
            github.get_readme(owner, repository),
        )
        full_tree = tree_response.get("tree", [])
        tree = full_tree[:MAX_FILES]
        partial = len(full_tree) > MAX_FILES or bool(tree_response.get("truncated"))

        statistics = calculate_statistics(tree)
        statistics.languages = languages
        stack, mentions = await enrich_technology_stack(
            tree=tree,
            readme=readme,
            github=github,
            owner=owner,
            repository=repository,
            branch=branch,
            github_languages=languages,
        )
        if BACKGROUND_INDEXING:
            from redis import Redis
            from app.core.config import REDIS_URL
            from app.worker import active_job_key, celery_app, index_job

            repo_id = f"{owner.lower()}/{repository.lower()}"
            existing_job_id = None
            try:
                client = Redis.from_url(REDIS_URL)
                try:
                    raw = client.get(active_job_key(repo_id))
                    if raw:
                        candidate = raw.decode() if isinstance(raw, bytes) else str(raw)
                        state = celery_app.AsyncResult(candidate).state
                        if state in {"PENDING", "STARTED", "PROGRESS", "RETRY"}:
                            existing_job_id = candidate
                finally:
                    client.close()
            except Exception:
                logger.warning("Could not check active index job for %s", repo_id)

            if existing_job_id:
                indexing = {
                    "status": "queued",
                    "job_id": existing_job_id,
                    "duplicate": True,
                    "indexed_files": 0,
                    "indexed_chunks": 0,
                }
            else:
                job = index_job.delay(owner, repository, commit, tree, not partial, {
                    "description": metadata.get("description"), "readme": readme, "stack": stack.model_dump(),
                })
                try:
                    client = Redis.from_url(REDIS_URL)
                    try:
                        client.set(active_job_key(repo_id), job.id, ex=3600, nx=True)
                    finally:
                        client.close()
                except Exception:
                    logger.warning("Could not record active index job for %s", repo_id)
                indexing = {"status": "queued", "job_id": job.id, "indexed_files": 0, "indexed_chunks": 0}
            graph = {"nodes": [], "edges": [], "routes": [], "models": []}
            summary, architecture = None, None
        elif ASYNC_INDEX_IN_PROCESS:
            from app.services.inprocess_jobs import enqueue_index_job

            job_id, duplicate = enqueue_index_job(
                owner,
                repository,
                commit,
                tree,
                not partial,
                {"description": metadata.get("description"), "readme": readme, "stack": stack.model_dump()},
            )
            indexing = {
                "status": "queued",
                "job_id": job_id,
                "indexed_files": 0,
                "indexed_chunks": 0,
                **({"duplicate": True} if duplicate else {}),
            }
            graph = {"nodes": [], "edges": [], "routes": [], "models": []}
            summary, architecture = None, None
        else:
            indexing, graph = await index_repository(
                github, owner, repository, commit, tree, complete_tree=not partial, commit=commit
            )
            summary, architecture = await generate_ai_insights(
                name=repository, description=metadata.get("description"), readme=readme,
                tree=tree, stack=stack, code_graph=graph,
            )

        return RepositoryAnalysisResponse(
            status="partial" if partial else "success",
            warning="GitHub or the analysis limit returned a partial tree." if partial else None,
            analyzed_files=len(tree) if partial else None,
            total_files=len(full_tree) if partial else None,
            repository={
                "owner": owner,
                "name": metadata["name"],
                "description": metadata.get("description"),
                "stars": metadata.get("stargazers_count", 0),
                "forks": metadata.get("forks_count", 0),
                "language": metadata.get("language"),
                "default_branch": branch,
                "url": metadata["html_url"],
            },
            readme=readme,
            technology_stack=stack,
            readme_mentions=mentions,
            ai_summary=summary,
            ai_architecture=architecture,
            health=calculate_health_score(tree, readme, stack=stack, code_graph=graph, is_partial=partial),
            statistics=statistics,
            file_tree=build_file_tree(tree),
            indexing=indexing,
            code_graph=graph,
        )
    except ValueError as exc:
        return error_response(400, "INVALID_URL", str(exc), "Provide a valid GitHub repository URL.")
    except GitHubRateLimitError as exc:
        return error_response(403, "GITHUB_RATE_LIMIT", str(exc), "Configure GITHUB_TOKEN or try again later.")
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code
        logger.warning("GitHub API error during repository analysis: status=%s url=%s", status, exc.request.url)
        if status == 401:
            return error_response(
                401,
                "GITHUB_AUTH_ERROR",
                "GitHub authentication failed (401 Unauthorized).",
                "Update or remove GITHUB_TOKEN in backend/.env.",
            )
        if status == 404:
            return error_response(
                404,
                "REPOSITORY_NOT_FOUND",
                "Repository not found on GitHub.",
                "Verify the URL, or configure a valid GITHUB_TOKEN for private repositories.",
            )
        if status == 403:
            return error_response(
                403,
                "GITHUB_FORBIDDEN",
                "GitHub denied access to this repository.",
                "Check repository visibility and GITHUB_TOKEN permissions.",
            )
        return error_response(502, "GITHUB_API_ERROR", f"GitHub API returned status {status}.")
    except Exception:
        logger.exception("Repository analysis failed")
        return error_response(500, "INTERNAL_ERROR", "Repository analysis failed.")
    finally:
        await github.close()
