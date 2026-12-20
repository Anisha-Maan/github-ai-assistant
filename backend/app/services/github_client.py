import base64
from typing import Any, Optional

import httpx

from app.core.config import GITHUB_TOKEN


class GitHubRateLimitError(Exception):
    pass


class GitHubClient:

    BASE_URL = "https://api.github.com"

    def __init__(self):
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "AI-GitHub-Repository-Assistant",
        }

        if GITHUB_TOKEN:
            headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"

        self.headers = headers

        self.client = httpx.AsyncClient(
            headers=headers,
            follow_redirects=True,
            timeout=30.0,
        )

    async def close(self):
        await self.client.aclose()

    async def _get(
        self,
        url: str,
        **kwargs,
    ) -> Any:
        response = await self.client.get(
            url,
            **kwargs,
        )

        if response.status_code == 403:
            remaining = response.headers.get("X-RateLimit-Remaining")
            if remaining == "0":
                raise GitHubRateLimitError(
                    "GitHub API rate limit exceeded."
                )

        response.raise_for_status()

        return response.json()

    async def get_repository(
        self,
        owner: str,
        repository: str,
    ) -> dict:
        url = f"{self.BASE_URL}/repos/{owner}/{repository}"
        return await self._get(url)

    async def get_latest_commit(self, owner: str, repository: str, branch: str) -> dict:
        return await self._get(f"{self.BASE_URL}/repos/{owner}/{repository}/commits/{branch}")

    async def compare_commits(self, owner: str, repository: str, base: str, head: str) -> dict:
        return await self._get(f"{self.BASE_URL}/repos/{owner}/{repository}/compare/{base}...{head}")

    async def get_pull_files(self, owner: str, repository: str, number: int) -> list[dict]:
        return await self._get(f"{self.BASE_URL}/repos/{owner}/{repository}/pulls/{number}/files", params={"per_page": 100})

    async def get_languages(
        self,
        owner: str,
        repository: str,
    ) -> dict[str, int]:
        url = f"{self.BASE_URL}/repos/{owner}/{repository}/languages"
        return await self._get(url)

    async def get_tree(
        self,
        owner: str,
        repository: str,
        branch: str,
    ) -> dict:
        url = f"{self.BASE_URL}/repos/{owner}/{repository}/git/trees/{branch}"
        return await self._get(
            url,
            params={"recursive": "1"},
        )

    async def get_readme(
        self,
        owner: str,
        repository: str,
    ) -> Optional[str]:
        url = f"{self.BASE_URL}/repos/{owner}/{repository}/readme"
        
        response = await self.client.get(url)
        
        if response.status_code == 404:
            return None
            
        if response.status_code == 403:
            remaining = response.headers.get("X-RateLimit-Remaining")
            if remaining == "0":
                raise GitHubRateLimitError(
                    "GitHub API rate limit exceeded."
                )

        response.raise_for_status()

        data = response.json()
        encoded_content = data.get("content")

        if not encoded_content:
            return None

        encoded_content = encoded_content.replace("\n", "")
        decoded = base64.b64decode(encoded_content)

        return decoded.decode("utf-8", errors="replace")

    async def get_file_content(
        self,
        owner: str,
        repository: str,
        path: str,
        branch: str,
    ) -> Optional[str]:
        url = f"{self.BASE_URL}/repos/{owner}/{repository}/contents/{path}"
        
        response = await self.client.get(
            url,
            params={"ref": branch},
        )

        if response.status_code == 404:
            return None
            
        if response.status_code == 403:
            remaining = response.headers.get("X-RateLimit-Remaining")
            if remaining == "0":
                raise GitHubRateLimitError(
                    "GitHub API rate limit exceeded."
                )

        response.raise_for_status()

        data = response.json()

        if isinstance(data, list):
            return None

        encoded_content = data.get("content")

        if not encoded_content:
            return None

        encoded_content = encoded_content.replace("\n", "")
        decoded = base64.b64decode(encoded_content)

        return decoded.decode("utf-8", errors="replace")
