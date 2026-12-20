"""Parse the GitHub repository URLs accepted by the API."""
from urllib.parse import urlparse


def parse_repository_url(url: str) -> tuple[str, str]:
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"} or parsed.netloc.lower() not in {"github.com", "www.github.com"}:
        raise ValueError("Invalid GitHub repository URL")
    parts = [part for part in parsed.path.strip("/").split("/") if part]
    if len(parts) < 2:
        raise ValueError("Invalid GitHub repository URL")
    owner, repository = parts[:2]
    repository = repository.removesuffix(".git")
    if not owner or not repository:
        raise ValueError("Invalid GitHub repository URL")
    return owner, repository
