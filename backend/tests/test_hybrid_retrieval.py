import unittest
from unittest.mock import patch

from app.services.hybrid_retrieval import bm25_rank, hybrid_retrieve, reciprocal_rank_fusion, tokenize


def chunk(id_, path, text, related=None):
    return {"id": id_, "path": path, "text": text, "symbol": path,
            "start_line": 1, "end_line": 4, "language": "py", "related_paths": related or []}


class HybridRetrievalTests(unittest.TestCase):
    def test_identifier_tokenization_and_bm25(self):
        self.assertEqual(tokenize("getUser_byId"), ["get", "user", "by", "id"])
        records = [chunk("a", "store.py", "save invoice"), chunk("b", "login.py", "validate user session")]
        self.assertEqual(bm25_rank("user session", records)[0]["id"], "b")

    def test_fusion_rewards_agreement_and_deduplicates(self):
        a, b = chunk("a", "a.py", "a"), chunk("b", "b.py", "b")
        fused = reciprocal_rank_fusion([a, b, b], [b])
        self.assertEqual([item["id"] for item in fused], ["b", "a"])

    def test_graph_neighbors_and_filters_are_used(self):
        a = chunk("a", "api.py", "create item", ["service.py"])
        b = chunk("b", "service.py", "persist object")
        with patch("app.services.hybrid_retrieval.list_chunks", return_value=[a, b]) as corpus, \
             patch("app.services.hybrid_retrieval.retrieve", return_value=[a]), \
             patch("app.services.hybrid_retrieval.rerank", side_effect=lambda _, items: items):
            results = hybrid_retrieve("owner/repo", "create item", 2, {"language": "py"})
        corpus.assert_called_once_with("owner/repo", {"language": "py"})
        self.assertEqual([item["id"] for item in results], ["a", "b"])


if __name__ == "__main__":
    unittest.main()
