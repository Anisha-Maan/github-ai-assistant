import json
import unittest
from unittest.mock import AsyncMock, patch

from app.models.artifacts import ArtifactRequest
from app.services.artifact_service import generate_artifact


class ArtifactTests(unittest.IsolatedAsyncioTestCase):
    async def test_refactor_produces_diff_without_writing(self):
        github = AsyncMock()
        github.get_repository.return_value = {"default_branch": "main"}
        github.get_file_content.return_value = "def value():\n    return 1\n"
        generated = json.dumps({"explanation": "Changes the return value", "content": "def value():\n    return 2\n"})
        request = ArtifactRequest(repository_url="https://github.com/a/b", kind="refactor", file_path="value.py")
        with patch("app.services.artifact_service.GitHubClient", return_value=github), \
             patch("app.services.artifact_service.hybrid_retrieve", return_value=[]), \
             patch("app.services.artifact_service.generate_text", new=AsyncMock(return_value=generated)):
            result = await generate_artifact(request, "a", "b")
        self.assertIn("-    return 1", result.diff)
        self.assertIn("+    return 2", result.diff)
        self.assertEqual(result.target_path, "value.py")
        github.close.assert_awaited_once()

    async def test_review_discards_unmatched_evidence(self):
        github = AsyncMock()
        github.get_repository.return_value = {"default_branch": "main"}
        github.get_file_content.return_value = "def value():\n    return 1\n"
        generated = json.dumps({"explanation": "Review", "findings": [{"severity": "high", "line": 1,
            "evidence": "missing code", "explanation": "Issue", "suggestion": "Change"}]})
        request = ArtifactRequest(repository_url="https://github.com/a/b", kind="review", file_path="value.py")
        with patch("app.services.artifact_service.GitHubClient", return_value=github), \
             patch("app.services.artifact_service.hybrid_retrieve", return_value=[]), \
             patch("app.services.artifact_service.generate_text", new=AsyncMock(return_value=generated)):
            result = await generate_artifact(request, "a", "b")
        self.assertEqual(result.findings, [])


if __name__ == "__main__":
    unittest.main()
