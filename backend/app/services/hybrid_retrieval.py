"""Combine semantic search, BM25, graph neighbors, and optional reranking."""
import logging
import math
import re
from collections import Counter, defaultdict
from functools import lru_cache
from typing import Any

from app.core.config import RERANK_ENABLED, RERANK_MODEL, RETRIEVAL_CANDIDATES
from app.services.vector_store import list_chunks, retrieve

logger = logging.getLogger(__name__)


def tokenize(text: str) -> list[str]:
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    return re.findall(r"[a-z0-9]+", text.lower())


def bm25_rank(query: str, chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rank code with BM25 using identifiers, paths, and source text."""
    terms = set(tokenize(query))
    if not terms or not chunks:
        return []
    documents = [Counter(tokenize(f"{c['path']} {c['symbol']} {c['text']}")) for c in chunks]
    lengths = [sum(doc.values()) for doc in documents]
    average = sum(lengths) / len(lengths) or 1
    frequencies = {term: sum(term in doc for doc in documents) for term in terms}
    ranked = []
    for chunk, document, length in zip(chunks, documents, lengths):
        score = 0.0
        for term in terms:
            count = document[term]
            if count:
                frequency = frequencies[term]
                inverse = math.log(1 + (len(chunks) - frequency + 0.5) / (frequency + 0.5))
                score += inverse * count * 2.2 / (count + 1.2 * (0.25 + 0.75 * length / average))
        if score > 0:
            ranked.append({**chunk, "bm25_score": score})
    return sorted(ranked, key=lambda item: (-item["bm25_score"], item["id"]))


def reciprocal_rank_fusion(*rankings: list[dict[str, Any]], k: int = 60) -> list[dict[str, Any]]:
    scores: dict[str, float] = defaultdict(float)
    records = {}
    for ranking in rankings:
        seen = set()
        for rank, item in enumerate(ranking, 1):
            id_ = item["id"]
            if id_ in seen:
                continue
            seen.add(id_)
            scores[id_] += 1 / (k + rank)
            records[id_] = {**records.get(id_, {}), **item}
    return [{**records[id_], "fusion_score": score} for id_, score in sorted(scores.items(), key=lambda x: (-x[1], x[0]))]


def expand_queries(query: str, history_hint: str = "") -> list[str]:
    """Produce bounded, deterministic variants without requiring an LLM call."""
    tokens = tokenize(query)
    stop = {"how", "does", "what", "where", "the", "a", "an", "is", "in", "of", "to", "and", "work"}
    keywords = [word for word in tokens if word not in stop]
    variants = [query.strip()]
    if keywords:
        variants.append(" ".join(keywords))
    if history_hint:
        variants.append(f"{query.strip()} {history_hint[:300]}")
    return list(dict.fromkeys(value for value in variants if value))[:3]


def compress_context(item: dict[str, Any], query: str, max_lines: int = 35) -> dict[str, Any]:
    """Select a contiguous source window and preserve its actual line range."""
    text = item["text"]
    marker = f"Symbol: {item['symbol']}\n"
    body = text.split(marker, 1)[-1].split("\nStatic relationships:\n", 1)[0] if marker in text else text
    lines = body.splitlines()
    expected = item["end_line"] - item["start_line"] + 1
    if len(lines) != expected or len(lines) <= max_lines:
        return item
    terms = set(tokenize(query))
    scores = [len(terms.intersection(tokenize(line))) for line in lines]
    start = max(range(len(lines) - max_lines + 1), key=lambda i: sum(scores[i:i + max_lines]))
    return {**item, "text": "\n".join(lines[start:start + max_lines]),
            "start_line": item["start_line"] + start, "end_line": item["start_line"] + start + max_lines - 1}


@lru_cache(maxsize=1)
def _cross_encoder():
    from sentence_transformers import CrossEncoder
    return CrossEncoder(RERANK_MODEL, max_length=512)


def rerank(query: str, candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not RERANK_ENABLED or not candidates:
        return candidates
    try:
        scores = _cross_encoder().predict([(query, item["text"][:4000]) for item in candidates])
        ranked = [{**item, "rerank_score": float(score)} for item, score in zip(candidates, scores)]
        return sorted(ranked, key=lambda item: -item["rerank_score"])
    except Exception:
        logger.exception("Cross encoder unavailable, using fused ranking")
        return candidates


def hybrid_retrieve(repo_id: str, query: str, limit: int, filters: dict[str, str] | None = None,
                    history_hint: str = "") -> list[dict[str, Any]]:
    candidates = max(limit, RETRIEVAL_CANDIDATES)
    corpus = list_chunks(repo_id, filters)
    if not corpus:
        return []
    variants = expand_queries(query, history_hint)
    semantic_rankings = [retrieve(repo_id, variant, candidates, filters) for variant in variants]
    all_lexical = bm25_rank(query, corpus)
    lexical = all_lexical[:candidates]
    fused = reciprocal_rank_fusion(*semantic_rankings, lexical)

    # Add a representative chunk from directly related modules when available.
    lexical_by_path = {}
    for item in all_lexical + corpus:
        lexical_by_path.setdefault(item["path"], item)
    seen_ids = {item["id"] for item in fused}
    neighbors = []
    for item in fused[:limit]:
        for path in item.get("related_paths", []):
            related = lexical_by_path.get(path)
            if related and related["id"] not in seen_ids:
                neighbors.append({**related, "related_to": item["path"]})
                seen_ids.add(related["id"])
        parent = item.get("parent_symbol")
        if parent:
            for related in corpus:
                if related["path"] == item["path"] and related["symbol"] == parent and related["id"] not in seen_ids:
                    neighbors.append({**related, "related_to": item["path"]})
                    seen_ids.add(related["id"])
                    break
    reserve = min(len(neighbors), max(1, candidates // 5))
    ranked = rerank(query, (fused[:candidates - reserve] + neighbors[:reserve])[:candidates])
    results = []
    for item in ranked:
        if any(
            item["path"] == old["path"]
            and max(item["start_line"], old["start_line"]) <= min(item["end_line"], old["end_line"])
            for old in results
        ):
            continue
        overlap = len(set(tokenize(query)).intersection(tokenize(f"{item['path']} {item['symbol']} {item['text']}")))
        confidence = min(1.0, 0.5 * min(1, overlap / max(1, len(set(tokenize(query)))))
                         + 0.5 * min(1, item.get("fusion_score", 0) * 20))
        results.append(compress_context({**item, "score": item.get("rerank_score", item.get("fusion_score", 0.0)),
                                         "confidence": round(confidence, 3)}, query))
        if len(results) == limit:
            break
    return results
