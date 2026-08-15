from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, HttpUrl
from urllib.parse import urlparse

from app.services.github_service import GitHubService
from app.services.repository_analyzer import (
    build_file_tree,
    calculate_statistics,
    detect_technologies,
)


router = APIRouter(
    prefix="/repository",
    tags=["Repository"]
)


class RepositoryRequest(BaseModel):
    repository_url: HttpUrl


def parse_github_url(repository_url: str):

    parsed = urlparse(str(repository_url))

    if parsed.netloc.lower() != "github.com":
        raise ValueError(
            "Only GitHub repository URLs are supported."
        )

    parts = [
        part
        for part in parsed.path.strip("/").split("/")
        if part
    ]

    if len(parts) < 2:
        raise ValueError(
            "Invalid GitHub repository URL."
        )

    owner = parts[0]
    repository = parts[1]

    if repository.endswith(".git"):
        repository = repository[:-4]

    return owner, repository


@router.post("/analyze")
async def analyze_repository(
    request: RepositoryRequest
):

    try:

        owner, repository = parse_github_url(
            str(request.repository_url)
        )

        github = GitHubService()

        # -----------------------------------
        # 1. Repository metadata
        # -----------------------------------

        repository_data = await github.get_repository(
            owner,
            repository
        )

        default_branch = repository_data.get(
            "default_branch",
            "main"
        )

        # -----------------------------------
        # 2. Repository tree
        # -----------------------------------

        tree_data = await github.get_repository_tree(
            owner,
            repository,
            default_branch
        )

        raw_tree = tree_data.get("tree", [])

        # -----------------------------------
        # 3. README
        # -----------------------------------

        readme = await github.get_readme(
            owner,
            repository
        )

        # -----------------------------------
        # 4. Languages
        # -----------------------------------

        languages = await github.get_languages(
            owner,
            repository
        )

        # -----------------------------------
        # 5. Technology detection
        # -----------------------------------

        technology_stack = detect_technologies(
            raw_tree
        )

        # -----------------------------------
        # 6. Statistics
        # -----------------------------------

        statistics_data = calculate_statistics(
            raw_tree,
            languages
        )

        # -----------------------------------
        # 7. Hierarchical file tree
        # -----------------------------------

        file_tree = build_file_tree(
            raw_tree
        )

        return {
            "status": "success",

            "repository": {
                "owner": owner,
                "name": repository_data.get(
                    "name",
                    repository
                ),
                "description": repository_data.get(
                    "description"
                ),
                "stars": repository_data.get(
                    "stargazers_count",
                    0
                ),
                "forks": repository_data.get(
                    "forks_count",
                    0
                ),
                "language": repository_data.get(
                    "language"
                ),
                "default_branch": default_branch,
                "url": repository_data.get(
                    "html_url",
                    str(request.repository_url)
                ),
            },

            "readme": readme,

            "technology_stack": technology_stack.model_dump(),

            "statistics": statistics_data,

            "file_tree": [
                node.model_dump()
                for node in file_tree
            ],
        }

    except ValueError as error:

        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=f"Repository analysis failed: {str(error)}"
        )