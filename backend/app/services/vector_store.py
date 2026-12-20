"""Store and retrieve code embeddings in a persistent Chroma collection."""
import hashlib
import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any

import chromadb

from app.core.config import CHROMA_HOST, CHROMA_PORT, CHROMA_PERSIST_DIRECTORY, EMBEDDING_MODEL
from app.services.embedding_service import create_embedding_function

BATCH_SIZE = 128


@lru_cache(maxsize=1)
def _collection():
    client = (chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT) if CHROMA_HOST
              else chromadb.PersistentClient(path=str(Path(CHROMA_PERSIST_DIRECTORY))))
    # Different embedding models must never share a collection.
    model_id = hashlib.sha256(EMBEDDING_MODEL.encode()).hexdigest()[:12]
    return client.get_or_create_collection(
        f"repository_code_{model_id}",
        embedding_function=create_embedding_function(),
        metadata={"hnsw:space": "cosine"},
    )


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


def sync_repository(
    repo_id: str, chunks: list[dict[str, Any]], remove_missing: bool = True
) -> dict[str, int]:
    """Replace changed files and optionally remove files absent from the snapshot."""
    collection = _collection()
    existing = collection.get(where={"repo_id": repo_id}, include=["metadatas"])
    old_hashes: dict[str, set[str]] = defaultdict(set)
    new_hashes: dict[str, set[str]] = defaultdict(set)
    for metadata in existing.get("metadatas") or []:
        old_hashes[metadata["file_path"]].add(metadata["file_hash"])
    for chunk in chunks:
        new_hashes[chunk["path"]].add(chunk["file_hash"])

    changed = {path for path, hashes in new_hashes.items() if old_hashes.get(path) != hashes}
    removed = set(old_hashes) - set(new_hashes) if remove_missing else set()
    delete_ids = []
    for path in changed | removed:
        records = collection.get(
            where={"$and": [{"repo_id": repo_id}, {"file_path": path}]}, include=[]
        )
        delete_ids.extend(records.get("ids") or [])
    if delete_ids:
        collection.delete(ids=delete_ids)

    updates = [chunk for chunk in chunks if chunk["path"] in changed]
    for start in range(0, len(updates), BATCH_SIZE):
        batch = updates[start:start + BATCH_SIZE]
        collection.upsert(
            ids=[hashlib.sha256(f"{repo_id}:{chunk['id']}".encode()).hexdigest() for chunk in batch],
            documents=[str(chunk["text"]) for chunk in batch],
            metadatas=[_metadata(chunk, repo_id) for chunk in batch],
        )
    return {**repository_stats(repo_id), "updated_files": len(changed)}


def _filter(repo_id: str, filters: dict[str, str] | None = None) -> dict:
    conditions = [{"repo_id": repo_id}]
    for key, value in (filters or {}).items():
        if key in {"file_path", "language", "chunk_type"} and value:
            conditions.append({key: value})
    return conditions[0] if len(conditions) == 1 else {"$and": conditions}


def list_chunks(repo_id: str, filters: dict[str, str] | None = None) -> list[dict[str, Any]]:
    records = _collection().get(where=_filter(repo_id, filters), include=["documents", "metadatas"])
    return [_result(id_, doc, meta) for id_, doc, meta in zip(
        records["ids"], records["documents"] or [], records["metadatas"] or []
    )]


def _result(id_: str, document: str, metadata: dict) -> dict[str, Any]:
    return {
        "id": id_, "text": document, "path": metadata["file_path"],
        "symbol": metadata["symbol"], "start_line": metadata["start_line"],
        "end_line": metadata["end_line"], "language": metadata["language"],
        "chunk_type": metadata.get("chunk_type", "module"),
        "related_paths": json.loads(metadata.get("related_paths", "[]")),
        "parent_symbol": metadata.get("parent_symbol", ""),
    }


def retrieve(repo_id: str, query: str, limit: int = 8, filters: dict[str, str] | None = None) -> list[dict[str, Any]]:
    collection = _collection()
    stats = repository_stats(repo_id)
    if not stats["indexed_chunks"]:
        return []
    result = collection.query(
        query_texts=[query],
        n_results=min(limit, stats["indexed_chunks"]),
        where=_filter(repo_id, filters),
        include=["documents", "metadatas", "distances"],
    )
    return [
        {
            **_result(id_, document, metadata),
            "score": round(1 - float(distance), 4),
        }
        for id_, document, metadata, distance in zip(
            result["ids"][0], result["documents"][0], result["metadatas"][0], result["distances"][0]
        )
    ]


def repository_stats(repo_id: str) -> dict[str, int]:
    result = _collection().get(where={"repo_id": repo_id}, include=["metadatas"])
    metadata = result.get("metadatas") or []
    return {
        "indexed_files": len({item["file_path"] for item in metadata}),
        "indexed_chunks": len(metadata),
    }
