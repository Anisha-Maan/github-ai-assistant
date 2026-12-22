import asyncio
import base64
import logging
from typing import Any, Optional
from urllib.parse import quote

import httpx

from app.core.config import GITHUB_TOKEN

logger = logging.getLogger(__name__)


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

        token = GITHUB_TOKEN.strip() if GITHUB_TOKEN else ""
        if token:
            headers["Authorization"] = f"Bearer {token}"

        self.headers = headers

        self.client = httpx.AsyncClient(
            headers=headers,
            follow_redirects=True,
            timeout=30.0,
        )

    async def close(self):
        await self.client.aclose()

    async def _request(
        self,
        url: str,
        **kwargs,
    ) -> httpx.Response:
        max_attempts = 3
        response: httpx.Response | None = None
        for attempt in range(max_attempts):
            try:
                response = await self.client.get(url, **kwargs)
            except (httpx.TimeoutException, httpx.ConnectError, httpx.ReadError):
                if attempt + 1 >= max_attempts:
                    raise
                await asyncio.sleep(0.5 * (2 ** attempt))
                continue

            if response.status_code == 401 and "Authorization" in self.client.headers:
                logger.warning(
                    "Configured GITHUB_TOKEN was rejected by GitHub (401); retrying without authentication."
                )
                self.headers.pop("Authorization", None)
                self.client.headers.pop("Authorization", None)
                response = await self.client.get(url, **kwargs)

            if response.status_code == 403:
                remaining = response.headers.get("X-RateLimit-Remaining")
                retry_after = response.headers.get("Retry-After")
                if remaining == "0":
                    raise GitHubRateLimitError("GitHub API rate limit exceeded.")
                if retry_after is not None:
                    raise GitHubRateLimitError("GitHub secondary rate limit exceeded. Try again shortly.")

            if response.status_code == 429:
                if attempt + 1 >= max_attempts:
                    raise GitHubRateLimitError("GitHub API rate limit exceeded (429).")
                await asyncio.sleep(min(float(response.headers.get("Retry-After", "1") or 1), 5.0))
                continue

            if response.status_code in {500, 502, 503, 504} and attempt + 1 < max_attempts:
                await asyncio.sleep(0.5 * (2 ** attempt))
                continue

            return response

        assert response is not None
        return response

    async def _get(
        self,
        url: str,
        **kwargs,
    ) -> Any:
        response = await self._request(
            url,
            **kwargs,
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

    async def get_pull_files(self, owner: str, repository: str, number: int, max_pages: int = 3) -> list[dict]:
        files: list[dict] = []
        for page in range(1, max_pages + 1):
            batch = await self._get(
                f"{self.BASE_URL}/repos/{owner}/{repository}/pulls/{number}/files",
                params={"per_page": 100, "page": page},
            )
            if not batch:
                break
            files.extend(batch)
            if len(batch) < 100:
                break
        return files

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

        response = await self._request(url)

        if response.status_code == 404:
            return None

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
        encoded_path = quote(path, safe="/")
        url = f"{self.BASE_URL}/repos/{owner}/{repository}/contents/{encoded_path}"

        response = await self._request(
            url,
            params={"ref": branch},
        )

        if response.status_code == 404:
            return None

        response.raise_for_status()

        data = response.json()

        if isinstance(data, list):
            return None

        if data.get("type") == "file" and data.get("size") == 0:
            return ""

        encoded_content = data.get("content")
        if encoded_content is None:
            return None
        if encoded_content == "":
            return ""

        encoded_content = encoded_content.replace("\n", "")
        decoded = base64.b64decode(encoded_content)

        return decoded.decode("utf-8", errors="replace")
