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

_STOP_WORDS = {"how", "does", "what", "where", "the", "a", "an", "is", "in", "of", "to", "and", "work", "for", "with", "this", "that"}


def tokenize(text: str) -> list[str]:
    text = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", text)
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    return re.findall(r"[a-z0-9]+", text.lower())


def bm25_rank(query: str, chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Rank code with BM25 using identifiers, paths, and source text."""
    query_tokens = Counter(tokenize(query))
    if not query_tokens or not chunks:
        return []
    documents = [Counter(tokenize(f"{c['path']} {c['symbol']} {c['text']}")) for c in chunks]
    lengths = [sum(doc.values()) for doc in documents]
    average = sum(lengths) / len(lengths) or 1
    frequencies = {term: sum(term in doc for doc in documents) for term in query_tokens}
    ranked = []
    for chunk, document, length in zip(chunks, documents, lengths):
        score = 0.0
        matched_terms = []
        for term, qtf in query_tokens.items():
            count = document[term]
            if count:
                matched_terms.append(term)
                frequency = frequencies[term]
                inverse = math.log(1 + (len(chunks) - frequency + 0.5) / (frequency + 0.5))
                score += inverse * (count * 2.2 / (count + 1.2 * (0.25 + 0.75 * length / average))) * (1 + 0.1 * (qtf - 1))
        if score > 0:
            ranked.append({**chunk, "bm25_score": round(score, 4), "matched_terms": sorted(matched_terms)})
    return sorted(ranked, key=lambda item: (-item["bm25_score"], item["id"]))


def reciprocal_rank_fusion(*rankings: list[dict[str, Any]], k: int = 60) -> list[dict[str, Any]]:
    scores: dict[str, float] = defaultdict(float)
    records: dict[str, dict[str, Any]] = {}
    for ranking in rankings:
        seen = set()
        for rank, item in enumerate(ranking, 1):
            id_ = item["id"]
            if id_ in seen:
                continue
            seen.add(id_)
            scores[id_] += 1 / (k + rank)
            merged = {**records.get(id_, {}), **item}
            for preserve_key in ("vector_score", "bm25_score", "matched_terms"):
                if preserve_key in records.get(id_, {}) and preserve_key not in item:
                    merged[preserve_key] = records[id_][preserve_key]
            records[id_] = merged
    return [{**records[id_], "fusion_score": round(score, 6)} for id_, score in sorted(scores.items(), key=lambda x: (-x[1], x[0]))]


def expand_queries(query: str, history_hint: str = "") -> list[str]:
    """Produce bounded, deterministic variants without requiring an LLM call."""
    tokens = tokenize(query)
    keywords = [word for word in tokens if word not in _STOP_WORDS]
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
        ranked = [{**item, "rerank_score": round(float(score), 4)} for item, score in zip(candidates, scores)]
        return sorted(ranked, key=lambda item: -item["rerank_score"])
    except Exception:
        logger.exception("Cross encoder unavailable, using fused ranking")
        return [{**item, "rerank_fallback": True} for item in candidates]


def _build_match_reasons(item: dict[str, Any], query_terms: set[str]) -> list[str]:
    reasons: list[str] = []
    symbol = str(item.get("symbol") or "")
    path = str(item.get("path") or "")
    if symbol and symbol != "module":
        sym_tokens = set(tokenize(symbol))
        overlap = sorted(query_terms & sym_tokens)
        if overlap:
            reasons.append(f"Symbol match: {symbol} ({', '.join(overlap[:3])})")
    path_tokens = set(tokenize(path))
    path_overlap = sorted(query_terms & path_tokens)
    if path_overlap:
        reasons.append(f"Path match: {', '.join(path_overlap[:3])}")
    matched_terms = item.get("matched_terms") or []
    if item.get("bm25_score") and matched_terms:
        reasons.append(f"Keyword match: {', '.join(matched_terms[:4])}")
    if item.get("vector_score") is not None:
        reasons.append(f"Semantic similarity ({float(item['vector_score']):.2f})")
    if item.get("related_to"):
        reasons.append(f"Related to {item['related_to']}")
    if item.get("rerank_score") is not None:
        reasons.append(f"Reranked score ({float(item['rerank_score']):.2f})")
    if not reasons:
        reasons.append("Relevant code context")
    return reasons


def _sigmoid(value: float) -> float:
    return 1.0 / (1.0 + math.exp(-max(-10.0, min(10.0, value))))


def hybrid_retrieve(
    repo_id: str,
    query: str,
    limit: int,
    filters: dict[str, str] | None = None,
    history_hint: str = "",
) -> list[dict[str, Any]]:
    candidates = max(limit, RETRIEVAL_CANDIDATES)
    corpus = list_chunks(repo_id, filters)
    if not corpus:
        return []
    variants = expand_queries(query, history_hint)
    semantic_rankings = [retrieve(repo_id, variant, candidates, filters) for variant in variants]
    all_lexical = bm25_rank(query, corpus)
    lexical_rankings = [all_lexical[:candidates]]
    if len(variants) > 1 and variants[1] != query.strip():
        lexical_rankings.append(bm25_rank(variants[1], corpus)[:candidates])
    fused = reciprocal_rank_fusion(*semantic_rankings, *lexical_rankings)

    # Add a representative chunk from directly related modules when available.
    lexical_by_path: dict[str, dict[str, Any]] = {}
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

    query_terms = set(tokenize(query))
    results = []
    for item in ranked:
        # Skip exact duplicate or fully contained chunk already included, but allow specific methods over broad classes.
        overlaps_existing = any(
            item["path"] == old["path"]
            and (
                (item["start_line"] >= old["start_line"] and item["end_line"] <= old["end_line"])
                or (old["start_line"] >= item["start_line"] and old["end_line"] <= item["end_line"] and item.get("chunk_type") == "module")
                or (
                    max(item["start_line"], old["start_line"]) <= min(item["end_line"], old["end_line"])
                    and item.get("symbol") == old.get("symbol")
                )
            )
            for old in results
        )
        if overlaps_existing:
            continue
        item_terms = set(tokenize(f"{item['path']} {item['symbol']} {item['text']}"))
        overlap_ratio = len(query_terms & item_terms) / max(1, len(query_terms))
        if item.get("rerank_score") is not None:
            confidence = 0.65 * _sigmoid(float(item["rerank_score"])) + 0.35 * overlap_ratio
        else:
            fusion_norm = min(1.0, float(item.get("fusion_score", 0)) * 20)
            confidence = 0.5 * overlap_ratio + 0.5 * fusion_norm
        score_value = item.get("rerank_score", item.get("fusion_score", 0.0))
        score_kind = "rerank" if "rerank_score" in item else ("graph" if item.get("related_to") and not item.get("fusion_score") else "hybrid")
        enriched = {
            **item,
            "score": round(float(score_value), 4),
            "score_kind": score_kind,
            "confidence": round(min(1.0, max(0.0, confidence)), 3),
            "match_reasons": _build_match_reasons(item, query_terms),
        }
        results.append(compress_context(enriched, query))
        if len(results) == limit:
            break
    return results
