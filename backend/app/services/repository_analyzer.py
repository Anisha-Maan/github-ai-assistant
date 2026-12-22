import asyncio
from typing import Any

import httpx

from app.models.repository import (
    FileTreeNode,
    RepositoryStatistics,
    TechnologyStack,
)

from app.services.technology_detector import (
    detect_docker,
    detect_github_actions,
    detect_node_dependencies,
    detect_python_dependencies,
    detect_readme_mentions,
    parse_package_json,
    parse_requirements,
)


from app.core.config import IGNORED_DIRECTORIES


def should_ignore(path: str) -> bool:
    """
    Return True if the path contains a directory
    that should not be included in repository analysis.
    """

    parts = path.split("/")

    return any(
        part in IGNORED_DIRECTORIES
        for part in parts
    )


def build_file_tree(
    tree: list[dict[str, Any]],
) -> list[FileTreeNode]:
    """
    Convert GitHub's flat Git tree response into
    a nested file/directory tree.
    """

    root: dict[str, Any] = {}

    for item in tree:

        path = item.get(
            "path",
            "",
        )

        if not path:
            continue

        if should_ignore(path):
            continue

        item_type = item.get(
            "type",
            "",
        )

        parts = path.split("/")

        current = root

        for index, part in enumerate(parts):

            is_last = (
                index == len(parts) - 1
            )

            if part not in current:

                if is_last:

                    node_type = (
                        "directory"
                        if item_type
                        in {"tree", "dir"}
                        else "file"
                    )

                else:

                    node_type = "directory"

                current[part] = {
                    "_type": node_type,
                    "_path": "/".join(
                        parts[: index + 1]
                    ),
                    "_children": {},
                }

            current = current[part][
                "_children"
            ]

    def convert(
        node: dict[str, Any],
    ) -> list[FileTreeNode]:

        result: list[FileTreeNode] = []

        sorted_items = sorted(
            node.items(),
            key=lambda item: (
                item[1]["_type"] != "directory",
                item[0].lower(),
            ),
        )

        for name, value in sorted_items:

            children = convert(
                value["_children"]
            )

            result.append(
                FileTreeNode(
                    name=name,
                    path=value["_path"],
                    type=value["_type"],
                    children=children,
                )
            )

        return result

    return convert(root)


def calculate_statistics(
    tree: list[dict[str, Any]],
) -> RepositoryStatistics:
    """
    Calculate repository file and directory statistics.
    """

    files = 0
    directories = 0

    for item in tree:

        path = item.get(
            "path",
            "",
        )

        if not path:
            continue

        if should_ignore(path):
            continue

        item_type = item.get(
            "type",
            "",
        )

        if item_type in {
            "blob",
            "file",
        }:

            files += 1

        elif item_type in {
            "tree",
            "dir",
        }:

            directories += 1

    return RepositoryStatistics(
        total_files=files,
        total_directories=directories,
        languages={},
    )


async def enrich_technology_stack(
    tree: list[dict[str, Any]],
    readme: str | None,
    github,
    owner: str,
    repository: str,
    branch: str,
    github_languages: dict[str, int],
):
    """
    Detect technologies from:
    - GitHub language statistics
    - package.json
    - requirements.txt
    - pyproject.toml
    - Docker files
    - GitHub Actions
    """

    stack = TechnologyStack()

    # -----------------------------------
    # Languages
    # -----------------------------------

    stack.languages = sorted(
        github_languages.keys()
    )

    # -----------------------------------
    # README mentions
    # -----------------------------------

    readme_mentions = (
        detect_readme_mentions(
            readme
        )
    )

    # -----------------------------------
    # GitHub Actions
    # -----------------------------------

    detect_github_actions(
        tree,
        stack,
    )

    # -----------------------------------
    # Docker
    # -----------------------------------

    detect_docker(
        tree,
        stack,
    )

    # -----------------------------------
    # Find configuration files
    # -----------------------------------

    config_files: list[str] = []

    for item in tree:

        if item.get("type") not in {
            "blob",
            "file",
        }:
            continue

        path = item.get(
            "path",
            "",
        )

        if should_ignore(path):
            continue

        filename = (
            path
            .split("/")[-1]
            .lower()
        )

        if filename in {
            "package.json",
            "requirements.txt",
            "pyproject.toml",
        }:

            config_files.append(path)

    # -----------------------------------
    # Read configuration files
    # -----------------------------------

    # Bound the number of requests made before returning the analysis response.
    # Prefer root manifests when a repository contains many packages.
    config_files.sort(key=lambda path: (path.count("/"), path))
    semaphore = asyncio.Semaphore(4)

    async def read_manifest(path: str) -> str | None:
        async with semaphore:
            try:
                return await asyncio.wait_for(
                    github.get_file_content(owner, repository, path, branch), timeout=8
                )
            except (TimeoutError, httpx.HTTPError):
                return None

    contents = await asyncio.gather(*(read_manifest(path) for path in config_files[:12]))
    for path, content in zip(config_files, contents):

        if not content:
            continue

        filename = (
            path
            .split("/")[-1]
            .lower()
        )

        # -----------------------------------
        # Node / JavaScript / TypeScript
        # -----------------------------------

        if filename == "package.json":

            dependencies = (
                parse_package_json(
                    content
                )
            )

            detect_node_dependencies(
                dependencies,
                stack,
            )

        # -----------------------------------
        # Python requirements.txt
        # -----------------------------------

        elif filename == "requirements.txt":

            dependencies = (
                parse_requirements(
                    content
                )
            )

            detect_python_dependencies(
                dependencies,
                stack,
            )

        # -----------------------------------
        # Python pyproject.toml
        # -----------------------------------

        elif filename == "pyproject.toml":

            dependencies: list[str] = []

            content_lower = (
                content.lower()
            )

            known_packages = {
                "fastapi",
                "django",
                "flask",
                "pydantic",
                "sqlalchemy",
                "langchain",
                "redis",
                "pymongo",
                "psycopg",
                "psycopg2",
                "asyncpg",
                "pandas",
                "numpy",
            }

            for package in known_packages:

                if package in content_lower:

                    dependencies.append(
                        package
                    )

            detect_python_dependencies(
                dependencies,
                stack,
            )

    # -----------------------------------
    # Remove duplicates
    # -----------------------------------

    stack.languages = sorted(
        set(stack.languages)
    )

    stack.frameworks = sorted(
        set(stack.frameworks)
    )

    stack.libraries = sorted(
        set(stack.libraries)
    )

    stack.tools = sorted(
        set(stack.tools)
    )

    stack.databases = sorted(
        set(stack.databases)
    )

    return (
        stack,
        readme_mentions,
    )
