import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from app.worker import index_job


class WorkerTests(unittest.TestCase):
    def test_concurrent_index_job_reports_busy(self):
        redis = MagicMock()
        redis.lock.return_value.acquire.return_value = False
        with patch("app.worker.Redis.from_url", return_value=redis), \
             patch("app.worker.index_repository", new=AsyncMock()) as index:
            result = index_job.run("Owner", "Repo", "sha", [], True, {})
        self.assertEqual(result["status"], "busy")
        index.assert_not_awaited()
        redis.lock.assert_called_once_with("repository:index:lock:owner/repo", timeout=3600)
        redis.close.assert_called_once()

    def test_job_returns_index_and_insights(self):
        redis = MagicMock()
        redis.exists.return_value = False
        details = {"stack": {"languages": ["Python"]}, "description": None, "readme": None}
        with patch("app.worker.Redis.from_url", return_value=redis), \
             patch("app.worker.GitHubClient", return_value=AsyncMock()), \
             patch("app.worker.index_repository", new=AsyncMock(return_value=({"status": "ready", "indexed_files": 1}, {"nodes": ["a.py"]}))), \
             patch("app.worker.generate_ai_insights", new=AsyncMock(return_value=("Summary", "graph TD"))):
            result = index_job.run("owner", "repo", "sha", [], True, details)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["ai_summary"], "Summary")
        redis.close.assert_called_once()

    def test_cancelled_job_does_not_generate_summary(self):
        redis = MagicMock()
        redis.exists.return_value = True
        with patch("app.worker.Redis.from_url", return_value=redis), \
             patch("app.worker.GitHubClient", return_value=AsyncMock()), \
             patch("app.worker.index_repository", new=AsyncMock(return_value=({"status": "error"}, {}))), \
             patch("app.worker.generate_ai_insights", new=AsyncMock()) as summary:
            result = index_job.run("owner", "repo", "sha", [], True, {"stack": {}})
        self.assertEqual(result["status"], "cancelled")
        summary.assert_not_awaited()
