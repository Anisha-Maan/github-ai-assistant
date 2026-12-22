"""Persistent source snapshots used to avoid refetching unchanged Git blobs."""
import sqlite3
import json
from contextlib import closing
from pathlib import Path

from app.core.config import CHROMA_PERSIST_DIRECTORY


def _connect():
    directory = Path(CHROMA_PERSIST_DIRECTORY)
    directory.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(directory / "source_snapshots.sqlite3", timeout=30)
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA busy_timeout=15000")
    connection.execute("CREATE TABLE IF NOT EXISTS sources (repo TEXT, path TEXT, sha TEXT, content TEXT, PRIMARY KEY(repo, path))")
    connection.execute("CREATE TABLE IF NOT EXISTS revisions (repo TEXT PRIMARY KEY, commit_sha TEXT)")
    connection.execute("CREATE TABLE IF NOT EXISTS graphs (repo TEXT, commit_sha TEXT, graph TEXT, PRIMARY KEY(repo, commit_sha))")
    return connection


def load_snapshot(repo: str) -> tuple[dict[str, tuple[str, str]], str | None]:
    with closing(_connect()) as connection:
        rows = connection.execute("SELECT path, sha, content FROM sources WHERE repo = ?", (repo,)).fetchall()
        revision = connection.execute("SELECT commit_sha FROM revisions WHERE repo = ?", (repo,)).fetchone()
    return {path: (sha, content) for path, sha, content in rows}, revision[0] if revision else None


def save_snapshot(repo: str, files: dict[str, tuple[str, str]], commit: str, complete: bool, graph: dict | None = None):
    with closing(_connect()) as connection, connection:
        if complete:
            connection.execute("DELETE FROM sources WHERE repo = ?", (repo,))
        connection.executemany("INSERT OR REPLACE INTO sources VALUES (?, ?, ?, ?)",
                               [(repo, path, sha, content) for path, (sha, content) in files.items()])
        if complete and commit:
            connection.execute("INSERT OR REPLACE INTO revisions VALUES (?, ?)", (repo, commit))
            if graph is not None:
                connection.execute("INSERT OR REPLACE INTO graphs VALUES (?, ?, ?)", (repo, commit, json.dumps(graph)))


def load_graph(repo: str, commit: str | None = None) -> dict | None:
    with closing(_connect()) as connection:
        if commit is None:
            row = connection.execute("SELECT commit_sha FROM revisions WHERE repo = ?", (repo,)).fetchone()
            if not row:
                return None
            commit = row[0]
        row = connection.execute("SELECT graph FROM graphs WHERE repo = ? AND commit_sha = ?", (repo, commit)).fetchone()
    return json.loads(row[0]) if row else None
