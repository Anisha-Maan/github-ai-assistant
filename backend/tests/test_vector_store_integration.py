"""Opt-in integration test using the real local embedding model and Chroma."""
import os
import tempfile
import unittest
from unittest.mock import patch

from app.services.code_chunker import chunk_source
from app.services import vector_store


@unittest.skipUnless(os.getenv("RUN_RAG_INTEGRATION") == "1", "Set RUN_RAG_INTEGRATION=1 to run real embedding tests")
class VectorStoreIntegrationTests(unittest.TestCase):
    def test_index_search_isolation_and_incremental_updates(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
            with patch.object(vector_store, "CHROMA_PERSIST_DIRECTORY", directory):
                vector_store._collection.cache_clear()
                try:
                    auth = chunk_source("auth.py", "def authenticate(token):\n    return validate_user_token(token)\n")
                    billing = chunk_source("billing.py", "def calculate_invoice(amount):\n    return amount * 1.2\n")
                    stats = vector_store.sync_repository("owner/one", auth + billing)
                    self.assertEqual(stats["indexed_files"], 2)
                    vector_store.sync_repository("owner/two", auth)
                    matches = vector_store.retrieve("owner/one", "validate a user authentication token", 2)
                    self.assertEqual(matches[0]["path"], "auth.py")
                    updated = chunk_source("auth.py", "def authenticate(token):\n    return verify_session(token)\n")
                    stats = vector_store.sync_repository("owner/one", updated)
                    self.assertEqual(stats["indexed_files"], 1)
                    self.assertEqual(stats["updated_files"], 1)
                    self.assertEqual(vector_store.repository_stats("owner/two")["indexed_files"], 1)
                    self.assertIn("verify_session", vector_store.retrieve("owner/one", "authenticate session", 1)[0]["text"])
                    vector_store.sync_repository("owner/one", billing, remove_missing=False)
                    self.assertEqual(vector_store.repository_stats("owner/one")["indexed_files"], 2)
                finally:
                    vector_store._collection.cache_clear()


if __name__ == "__main__":
    unittest.main()
