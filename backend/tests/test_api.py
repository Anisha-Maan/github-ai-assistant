import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()

    def test_root(self):
        self.assertEqual(self.client.get("/").json()["status"], "ok")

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


if __name__ == "__main__":
    unittest.main()
