import unittest
from unittest.mock import AsyncMock, patch

from app.services.repository_indexer import index_repository


class RepositoryIndexerTests(unittest.IsolatedAsyncioTestCase):
    async def test_indexes_source_and_reports_partial_snapshots(self):
        github = AsyncMock()
        github.get_file_content.return_value = "def greet():\n    return 'hello'\n"
        tree = [{"path": "app.py", "type": "blob", "size": 32}]
        with patch("app.services.repository_indexer.load_snapshot", return_value=({}, None)), \
             patch("app.services.repository_indexer.save_snapshot"), \
             patch("app.services.repository_indexer.sync_repository") as sync:
            sync.return_value = {"indexed_files": 1, "indexed_chunks": 1, "updated_files": 1}
            stats, graph = await index_repository(github, "Owner", "Repo", "main", tree, False)
        self.assertEqual(stats["status"], "partial")
        self.assertEqual(graph["nodes"], ["app.py"])
        self.assertEqual(sync.call_args.args[0], "owner/repo")
        self.assertFalse(sync.call_args.args[2])
        self.assertEqual(sync.call_args.args[1][0]["symbol"], "greet")

    async def test_failed_fetch_does_not_replace_index(self):
        github = AsyncMock()
        github.get_file_content.return_value = None
        tree = [{"path": "app.py", "type": "blob"}]
        with patch("app.services.repository_indexer.load_snapshot", return_value=({}, None)), \
             patch("app.services.repository_indexer.sync_repository") as sync:
            stats, _ = await index_repository(github, "owner", "repo", "main", tree, True)
        self.assertEqual(stats["status"], "error")
        sync.assert_not_called()

    async def test_reuses_unchanged_git_blob(self):
        github = AsyncMock()
        tree = [{"path": "app.py", "type": "blob", "sha": "same"}]
        cached = {"app.py": ("same", "def greet():\n    return 1\n")}
        with patch("app.services.repository_indexer.load_snapshot", return_value=(cached, "old")), \
             patch("app.services.repository_indexer.save_snapshot"), \
             patch("app.services.repository_indexer.sync_repository", return_value={"indexed_files": 1}):
            stats, graph = await index_repository(github, "owner", "repo", "new", tree, True, "new")
        github.get_file_content.assert_not_awaited()
        self.assertEqual(stats["status"], "ready")
        self.assertEqual(graph["nodes"], ["app.py"])


if __name__ == "__main__":
    unittest.main()
