import json
from typing import Any

from app.models.repository import (
    TechnologyMentions,
    TechnologyStack,
)


PYTHON_FRAMEWORKS = {
    "fastapi": "FastAPI",
    "django": "Django",
    "flask": "Flask",
}


PYTHON_LIBRARIES = {
    "pydantic": "Pydantic",
    "sqlalchemy": "SQLAlchemy",
    "langchain": "LangChain",
    "numpy": "NumPy",
    "pandas": "Pandas",
}


PYTHON_DATABASES = {
    "redis": "Redis",
    "redis-py": "Redis",
    "pymongo": "MongoDB",
    "motor": "MongoDB",
    "psycopg": "PostgreSQL",
    "psycopg2": "PostgreSQL",
    "asyncpg": "PostgreSQL",
}


NODE_FRAMEWORKS = {
    "next": "Next.js",
    "react": "React",
    "express": "Express",
}


NODE_LIBRARIES = {
    "axios": "Axios",
    "tailwindcss": "Tailwind CSS",
    "zod": "Zod",
}


README_TECHNOLOGIES = {
    "next.js": ("frameworks", "Next.js"),
    "nextjs": ("frameworks", "Next.js"),
    "react": ("frameworks", "React"),

    "fastapi": ("frameworks", "FastAPI"),
    "django": ("frameworks", "Django"),
    "flask": ("frameworks", "Flask"),

    "typescript": ("languages", "TypeScript"),
    "javascript": ("languages", "JavaScript"),
    "python": ("languages", "Python"),

    "postgresql": ("databases", "PostgreSQL"),
    "postgres": ("databases", "PostgreSQL"),
    "mongodb": ("databases", "MongoDB"),
    "redis": ("databases", "Redis"),
    "chromadb": ("databases", "ChromaDB"),

    "docker": ("tools", "Docker"),
    "docker compose": ("tools", "Docker Compose"),

    "gemini": ("libraries", "Gemini API"),
    "langchain": ("libraries", "LangChain"),
    "tailwind": ("libraries", "Tailwind CSS"),
}


def add_unique(
    collection: list[str],
    value: str,
) -> None:

    if value not in collection:
        collection.append(value)


def parse_requirements(
    content: str,
) -> list[str]:

    dependencies = []

    for line in content.splitlines():

        line = line.strip()

        if not line:
            continue

        if line.startswith("#"):
            continue

        if line.startswith("-r"):
            continue

        package = line

        for separator in [
            "==",
            ">=",
            "<=",
            "~=",
            ">",
            "<",
            "!=",
            "[",
        ]:

            if separator in package:

                package = package.split(
                    separator,
                    1,
                )[0]

        package = package.strip()

        if package:
            dependencies.append(package)

    return dependencies


def parse_package_json(
    content: str,
) -> list[str]:

    try:

        data = json.loads(content)

    except json.JSONDecodeError:

        return []

    dependencies = {}

    dependencies.update(
        data.get(
            "dependencies",
            {},
        )
    )

    dependencies.update(
        data.get(
            "devDependencies",
            {},
        )
    )

    return list(
        dependencies.keys()
    )


def detect_python_dependencies(
    dependencies: list[str],
    stack: TechnologyStack,
) -> None:

    normalized = {
        dependency.lower()
        .replace("_", "-")
        for dependency in dependencies
    }

    for package, technology in (
        PYTHON_FRAMEWORKS.items()
    ):

        if package in normalized:

            add_unique(
                stack.frameworks,
                technology,
            )

    for package, technology in (
        PYTHON_LIBRARIES.items()
    ):

        if package in normalized:

            add_unique(
                stack.libraries,
                technology,
            )

    for package, technology in (
        PYTHON_DATABASES.items()
    ):

        if package in normalized:

            add_unique(
                stack.databases,
                technology,
            )


def detect_node_dependencies(
    dependencies: list[str],
    stack: TechnologyStack,
) -> None:

    normalized = {
        dependency.lower()
        for dependency in dependencies
    }

    for package, technology in (
        NODE_FRAMEWORKS.items()
    ):

        if package in normalized:

            add_unique(
                stack.frameworks,
                technology,
            )

    for package, technology in (
        NODE_LIBRARIES.items()
    ):

        if package in normalized:

            add_unique(
                stack.libraries,
                technology,
            )


def detect_github_actions(
    tree: list[dict[str, Any]],
    stack: TechnologyStack,
) -> None:

    for item in tree:

        path = item.get(
            "path",
            "",
        )

        if path.startswith(
            ".github/workflows/"
        ):

            add_unique(
                stack.tools,
                "GitHub Actions",
            )

            break


def detect_docker(
    tree: list[dict[str, Any]],
    stack: TechnologyStack,
) -> None:

    for item in tree:

        path = item.get(
            "path",
            "",
        )

        filename = (
            path
            .split("/")[-1]
            .lower()
        )

        if filename == "dockerfile":

            add_unique(
                stack.tools,
                "Docker",
            )

        elif filename in {
            "docker-compose.yml",
            "docker-compose.yaml",
        }:

            add_unique(
                stack.tools,
                "Docker Compose",
            )


def detect_readme_mentions(
    readme: str | None,
) -> TechnologyMentions:

    mentions = TechnologyMentions()

    if not readme:
        return mentions

    text = readme.lower()

    for keyword, (
        category,
        technology,
    ) in README_TECHNOLOGIES.items():

        if keyword not in text:
            continue

        collection = getattr(
            mentions,
            category,
        )

        add_unique(
            collection,
            technology,
        )

    return mentions