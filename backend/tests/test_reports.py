import tempfile
import unittest
from unittest.mock import patch

from app.services.coverage_report import parse_coverage
from app.services.source_snapshot import load_snapshot, save_snapshot


class ReportTests(unittest.TestCase):
    def test_coverage_formats(self):
        self.assertEqual(parse_coverage("coverage.xml", '<coverage line-rate="0.75"/>')["percent"], 75)
        self.assertEqual(parse_coverage("coverage-summary.json", '{"total":{"lines":{"pct":88}}}')["percent"], 88)
        self.assertIsNone(parse_coverage("coverage.json", "invalid"))

    def test_snapshot_replaces_only_complete_revisions(self):
        with tempfile.TemporaryDirectory() as directory, patch("app.services.source_snapshot.CHROMA_PERSIST_DIRECTORY", directory):
            save_snapshot("a/b", {"one.py": ("sha1", "one")}, "commit1", True)
            save_snapshot("a/b", {"two.py": ("sha2", "two")}, "commit2", False)
            files, commit = load_snapshot("a/b")
            self.assertEqual(commit, "commit1")
            self.assertEqual(set(files), {"one.py", "two.py"})
            save_snapshot("a/b", {"two.py": ("sha2", "two")}, "commit2", True)
            self.assertEqual(set(load_snapshot("a/b")[0]), {"two.py"})
