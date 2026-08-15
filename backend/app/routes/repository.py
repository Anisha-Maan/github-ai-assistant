from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from pydantic import BaseModel

from app.core.config import MAX_FILES
from app.models.repository import (
    RepositoryAnalysisResponse,
    RepositoryErrorResponse,
)
from app.services.github_client import (
    GitHubClient,
    GitHubRateLimitError,
)
from app.services.health_scorer import calculate_health_score
from app.services.ai_summary import generate_ai_insights
from app.services.repository_analyzer import (
    build_file_tree,
    calculate_statistics,
    enrich_technology_stack,
)


router = APIRouter(
    prefix="/repository",
    tags=["Repository"],
)


class AnalyzeRequest(BaseModel):
    repository_url: str


def parse_repository_url(
    repository_url: str,
) -> tuple[str, str]:

    url = repository_url.rstrip("/")
    parts = url.split("/")

    if len(parts) < 2:
        raise ValueError("Invalid GitHub repository URL")

    owner = parts[-2]
    repository = parts[-1]

    if not owner or not repository:
        raise ValueError("Invalid GitHub repository URL")

    return owner, repository


@router.post(
    "/analyze",
    responses={
        200: {"model": RepositoryAnalysisResponse},
        400: {"model": RepositoryErrorResponse},
        403: {"model": RepositoryErrorResponse},
        500: {"model": RepositoryErrorResponse},
    }
)
async def analyze_repository(
    request: AnalyzeRequest,
):

    github = GitHubClient()

    try:
        owner, repository = parse_repository_url(request.repository_url)

        # -----------------------------
        # Repository metadata
        # -----------------------------
        repository_data = await github.get_repository(owner, repository)
        default_branch = repository_data["default_branch"]

        # -----------------------------
        # Languages
        # -----------------------------
        languages = await github.get_languages(owner, repository)

        # -----------------------------
        # Tree
        # -----------------------------
        tree_response = await github.get_tree(owner, repository, default_branch)
        raw_tree = tree_response.get("tree", [])

        # File limit handling
        total_files = len(raw_tree)
        warning_msg = None
        status = "success"

        if total_files > MAX_FILES:
            raw_tree = raw_tree[:MAX_FILES]
            warning_msg = "Repository contains more files than the analysis limit."
            status = "partial"

        # -----------------------------
        # README
        # -----------------------------
        readme = await github.get_readme(owner, repository)

        # -----------------------------
        # File tree
        # -----------------------------
        file_tree = build_file_tree(raw_tree)

        # -----------------------------
        # Statistics
        # -----------------------------
        statistics = calculate_statistics(raw_tree)
        statistics.languages = languages

        # -----------------------------
        # Technologies
        # -----------------------------
        (
            technology_stack,
            readme_mentions,
        ) = await enrich_technology_stack(
            tree=raw_tree,
            readme=readme,
            github=github,
            owner=owner,
            repository=repository,
            branch=default_branch,
            github_languages=languages,
        )

        # -----------------------------
        # Health Score
        # -----------------------------
        health = calculate_health_score(raw_tree, readme)

        # -----------------------------
        # AI Insights (Summary & Architecture)
        # -----------------------------
        ai_summary, ai_architecture = generate_ai_insights(
            name=repository,
            description=repo_info.get("description"),
            readme=readme,
            tree=raw_tree,
            stack=technology_stack
        )

        # -----------------------------
        # Response
        # -----------------------------
        return RepositoryAnalysisResponse(
            status=status,
            warning=warning_msg,
            analyzed_files=len(raw_tree) if status == "partial" else None,
            total_files=total_files if status == "partial" else None,
            repository={
                "owner": owner,
                "name": repository_data["name"],
                "description": repository_data.get("description"),
                "stars": repository_data.get("stargazers_count", 0),
                "forks": repository_data.get("forks_count", 0),
                "language": repository_data.get("language"),
                "default_branch": default_branch,
                "url": repository_data["html_url"],
            },
            readme=readme,
            technology_stack=technology_stack,
            readme_mentions=readme_mentions,
            ai_summary=ai_summary,
            ai_architecture=ai_architecture,
            health=health,
            statistics=statistics,
            file_tree=file_tree,
        )

    except ValueError as exc:
        return JSONResponse(
            status_code=400,
            content={
                "status": "error",
                "error": {
                    "code": "INVALID_URL",
                    "message": str(exc),
                    "suggestion": "Please provide a valid GitHub repository URL."
                }
            }
        )

    except GitHubRateLimitError as exc:
        return JSONResponse(
            status_code=403,
            content={
                "status": "error",
                "error": {
                    "code": "GITHUB_RATE_LIMIT",
                    "message": str(exc),
                    "suggestion": "Configure GITHUB_TOKEN in backend/.env or try again later."
                }
            }
        )

    except Exception as exc:
        return JSONResponse(
            status_code=500,
            content={
                "status": "error",
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": f"Repository analysis failed: {str(exc)}",
                }
            }
        )

    finally:
        await github.close()