"""Store and retrieve code embeddings in a persistent Chroma collection."""
import gc
import hashlib
import json
import logging
from collections import defaultdict
from pathlib import Path
from typing import Any

import chromadb

from app.core import config
from app.services.embedding_service import create_embedding_function

logger = logging.getLogger(__name__)

_collection_cache: dict[tuple[str, int, str, str], Any] = {}


def _collection():
    cache_key = (
        config.CHROMA_HOST,
        config.CHROMA_PORT,
        config.CHROMA_PERSIST_DIRECTORY,
        config.EMBEDDING_MODEL,
    )
    cached = _collection_cache.get(cache_key)
    if cached is not None:
        return cached
    client = (
        chromadb.HttpClient(host=config.CHROMA_HOST, port=config.CHROMA_PORT)
        if config.CHROMA_HOST
        else chromadb.PersistentClient(path=str(Path(config.CHROMA_PERSIST_DIRECTORY)))
    )
    # Different embedding models must never share a collection.
    model_id = hashlib.sha256(config.EMBEDDING_MODEL.encode()).hexdigest()[:12]
    collection = client.get_or_create_collection(
        f"repository_code_{model_id}",
        embedding_function=create_embedding_function(),
        metadata={"hnsw:space": "cosine"},
    )
    _collection_cache[cache_key] = collection
    return collection


def reset_collection_cache() -> None:
    """Clear cached Chroma collection handles (useful after config changes or reconnects)."""
    _collection_cache.clear()


def _metadata(chunk: dict[str, Any], repo_id: str) -> dict[str, Any]:
    return {
        "repo_id": repo_id,
        "file_path": chunk["path"],
        "symbol": chunk["symbol"],
        "start_line": chunk["start_line"],
        "end_line": chunk["end_line"],
        "file_hash": chunk["file_hash"],
        "language": chunk["language"],
        "chunk_type": chunk["chunk_type"],
        "related_paths": chunk.get("related_paths", "[]"),
        "parent_symbol": chunk.get("parent_symbol", ""),
    }


def _chunk_vector_id(repo_id: str, chunk_id: str) -> str:
    return hashlib.sha256(f"{repo_id}:{chunk_id}".encode()).hexdigest()


def sync_repository(
    repo_id: str, chunks: list[dict[str, Any]], remove_missing: bool = True
) -> dict[str, int]:
    """Upsert changed chunks before deleting obsolete ones to avoid losing index on failure."""
    collection = _collection()
    existing = collection.get(where={"repo_id": repo_id}, include=["metadatas"])
    existing_ids = existing.get("ids") or []
    existing_metadatas = existing.get("metadatas") or []

    old_hashes: dict[str, set[str]] = defaultdict(set)
    ids_by_path: dict[str, list[str]] = defaultdict(list)
    for id_, metadata in zip(existing_ids, existing_metadatas):
        if not metadata:
            continue
        file_path = metadata["file_path"]
        old_hashes[file_path].add(metadata["file_hash"])
        ids_by_path[file_path].append(id_)

    new_hashes: dict[str, set[str]] = defaultdict(set)
    for chunk in chunks:
        new_hashes[chunk["path"]].add(chunk["file_hash"])

    changed = {path for path, hashes in new_hashes.items() if old_hashes.get(path) != hashes}
    removed = set(old_hashes) - set(new_hashes) if remove_missing else set()

    # Upsert new/changed chunks first so a mid-sync failure preserves previous vectors.
    batch_size = max(1, config.CHROMA_BATCH_SIZE)
    updates = [chunk for chunk in chunks if chunk["path"] in changed]
    new_ids_set: set[str] = set()
    for start in range(0, len(updates), batch_size):
        batch = updates[start:start + batch_size]
        batch_ids = [_chunk_vector_id(repo_id, chunk["id"]) for chunk in batch]
        new_ids_set.update(batch_ids)
        collection.upsert(
            ids=batch_ids,
            documents=[str(chunk["text"]) for chunk in batch],
            metadatas=[_metadata(chunk, repo_id) for chunk in batch],
        )

    # Delete obsolete IDs from changed and removed files only after upsert succeeded.
    delete_ids = [
        id_
        for path in (changed | removed)
        for id_ in ids_by_path.get(path, [])
        if id_ not in new_ids_set
    ]
    for start in range(0, len(delete_ids), batch_size):
        collection.delete(ids=delete_ids[start:start + batch_size])
    if updates:
        gc.collect()

    return {
        **repository_stats(repo_id),
        "updated_files": len(changed),
        "removed_files": len(removed),
    }


def _filter(repo_id: str, filters: dict[str, str] | None = None) -> dict:
    conditions = [{"repo_id": repo_id}]
    for key, value in (filters or {}).items():
        if key in {"file_path", "language", "chunk_type"} and value:
            conditions.append({key: value})
    return conditions[0] if len(conditions) == 1 else {"$and": conditions}


def list_chunks(repo_id: str, filters: dict[str, str] | None = None) -> list[dict[str, Any]]:
    records = _collection().get(where=_filter(repo_id, filters), include=["documents", "metadatas"])
    return [
        _result(id_, doc, meta)
        for id_, doc, meta in zip(
            records.get("ids") or [],
            records.get("documents") or [],
            records.get("metadatas") or [],
        )
    ]


def list_chunks_by_paths(repo_id: str, paths: list[str]) -> list[dict[str, Any]]:
    """Fetch indexed chunks limited to specific file paths."""
    unique_paths = [p for p in dict.fromkeys(paths) if p]
    if not unique_paths:
        return []
    where = {"$and": [{"repo_id": repo_id}, {"file_path": {"$in": unique_paths}}]}
    records = _collection().get(where=where, include=["documents", "metadatas"])
    return [
        _result(id_, doc, meta)
        for id_, doc, meta in zip(
            records.get("ids") or [],
            records.get("documents") or [],
            records.get("metadatas") or [],
        )
    ]


def _result(id_: str, document: str, metadata: dict) -> dict[str, Any]:
    try:
        related = json.loads(metadata.get("related_paths", "[]"))
    except (TypeError, ValueError):
        related = []
    return {
        "id": id_, "text": document, "path": metadata["file_path"],
        "symbol": metadata["symbol"], "start_line": metadata["start_line"],
        "end_line": metadata["end_line"], "language": metadata["language"],
        "chunk_type": metadata.get("chunk_type", "module"),
        "related_paths": related,
        "parent_symbol": metadata.get("parent_symbol", ""),
    }


def retrieve(repo_id: str, query: str, limit: int = 8, filters: dict[str, str] | None = None) -> list[dict[str, Any]]:
    collection = _collection()
    where = _filter(repo_id, filters)
    matching = collection.get(where=where, include=[])
    available = len(matching.get("ids") or [])
    if not available:
        return []
    result = collection.query(
        query_texts=[query],
        n_results=min(limit, available),
        where=where,
        include=["documents", "metadatas", "distances"],
    )
    return [
        {
            **_result(id_, document, metadata),
            "score": round(1 - float(distance), 4),
            "vector_score": round(1 - float(distance), 4),
        }
        for id_, document, metadata, distance in zip(
            result["ids"][0], result["documents"][0], result["metadatas"][0], result["distances"][0]
        )
    ]


def repository_stats(repo_id: str) -> dict[str, int]:
    result = _collection().get(where={"repo_id": repo_id}, include=["metadatas"])
    metadata = result.get("metadatas") or []
    return {
        "indexed_files": len({item["file_path"] for item in metadata if item}),
        "indexed_chunks": len(metadata),
    }
