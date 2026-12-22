import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
import httpx

from app.main import app
from app.services.github_client import GitHubClient


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()

    def test_root(self):
        self.assertEqual(self.client.get("/").json()["status"], "ok")

    def test_cors_preflight_allows_configured_origin(self):
        response = self.client.options(
            "/repository/analyze",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("access-control-allow-origin"), "http://localhost:3000")

    def test_rejects_non_github_repository(self):
        response = self.client.post("/repository/analyze", json={"repository_url": "https://example.com/owner/repo"})
        self.assertEqual(response.status_code, 400)

    def test_search_validates_query(self):
        response = self.client.post("/repository/search", json={"repository_url": "https://github.com/owner/repo", "query": "x"})
        self.assertEqual(response.status_code, 422)

    def test_evaluation_dashboard_response(self):
        with patch("app.routes.artifacts.list_evaluations", return_value=[{"mode": "hybrid"}]), \
             patch("app.routes.artifacts.list_answer_evaluations", return_value=[]):
            response = self.client.get("/repository/evaluations")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"runs": [{"mode": "hybrid"}], "answers": []})

    def test_impact_requires_saved_graph(self):
        with patch("app.routes.artifacts.load_graph", return_value=None):
            response = self.client.get("/repository/impact", params={
                "repository_url": "https://github.com/owner/repo", "file_path": "a.py", "symbol": "load",
            })
        self.assertEqual(response.status_code, 404)

    def test_analyze_maps_github_404_error(self):
        request = httpx.Request("GET", "https://api.github.com/repos/owner/missing")
        error = httpx.HTTPStatusError("Not Found", request=request, response=httpx.Response(404, request=request))
        with patch("app.routes.repository.GitHubClient.get_repository", new=AsyncMock(side_effect=error)):
            response = self.client.post("/repository/analyze", json={"repository_url": "https://github.com/owner/missing"})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "REPOSITORY_NOT_FOUND")

    def test_github_client_retries_unauthenticated_after_401(self):
        import asyncio

        async def run():
            req = httpx.Request("GET", "https://api.github.com/repos/octocat/Hello-World")
            client = GitHubClient()
            try:
                client.headers["Authorization"] = "Bearer invalid-token"
                client.client.headers["Authorization"] = "Bearer invalid-token"
                responses = [
                    httpx.Response(401, request=req),
                    httpx.Response(200, request=req, json={"name": "Hello-World"}),
                ]
                with patch.object(client.client, "get", new=AsyncMock(side_effect=responses)) as mock_get:
                    data = await client.get_repository("octocat", "Hello-World")
                self.assertEqual(data["name"], "Hello-World")
                self.assertEqual(mock_get.await_count, 2)
                self.assertNotIn("Authorization", client.client.headers)
                self.assertNotIn("Authorization", client.headers)
            finally:
                await client.close()

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
