import asyncio
import unittest
from unittest.mock import AsyncMock, patch

from app.services import inprocess_jobs


class InProcessJobsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        inprocess_jobs._jobs.clear()
        inprocess_jobs._active_by_repo.clear()
        inprocess_jobs._cancelled.clear()
        inprocess_jobs._index_lock = None

    async def test_enqueue_deduplicates_and_completes(self):
        gate = asyncio.Event()

        async def fake_index(*args, **kwargs):
            await gate.wait()
            return {"status": "ready", "indexed_files": 2, "indexed_chunks": 5}, {"nodes": ["a.py"]}

        with patch("app.services.inprocess_jobs.GitHubClient", return_value=AsyncMock()), \
             patch("app.services.inprocess_jobs.index_repository", new=fake_index), \
             patch("app.services.inprocess_jobs.generate_ai_insights", new=AsyncMock(return_value=("Sum", "graph TD"))):
            job_id, dup1 = inprocess_jobs.enqueue_index_job("Owner", "Repo", "abc", [], True, {"stack": {}})
            job_id2, dup2 = inprocess_jobs.enqueue_index_job("owner", "repo", "abc", [], True, {"stack": {}})
            self.assertFalse(dup1)
            self.assertTrue(dup2)
            self.assertEqual(job_id, job_id2)
            await asyncio.sleep(0.05)
            gate.set()
            for _ in range(50):
                state = inprocess_jobs.get_inprocess_job(job_id)
                if state and state["state"] == "complete":
                    break
                await asyncio.sleep(0.02)

        final = inprocess_jobs.get_inprocess_job(job_id)
        self.assertEqual(final["state"], "complete")
        self.assertEqual(final["result"]["ai_summary"], "Sum")
        self.assertIsNone(inprocess_jobs.get_active_job_for_repo("owner/repo"))

    async def test_cancel_stops_pending_job(self):
        async def fake_index(*args, **kwargs):
            await asyncio.sleep(0.05)
            return {"status": "ready", "indexed_files": 1, "indexed_chunks": 1}, {"nodes": []}

        with patch("app.services.inprocess_jobs.GitHubClient", return_value=AsyncMock()), \
             patch("app.services.inprocess_jobs.index_repository", new=fake_index), \
             patch("app.services.inprocess_jobs.generate_ai_insights", new=AsyncMock()) as insights:
            job_id, _ = inprocess_jobs.enqueue_index_job("o", "r", "sha", [], True, {"stack": {}})
            self.assertTrue(inprocess_jobs.cancel_inprocess_job(job_id))
            await asyncio.sleep(0.1)

        final = inprocess_jobs.get_inprocess_job(job_id)
        self.assertEqual(final["state"], "cancelled")
        insights.assert_not_awaited()
