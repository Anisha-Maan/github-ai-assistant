"""Read and record retrieval benchmark runs in the application data directory."""
import json
from pathlib import Path

from app.core.config import CHROMA_PERSIST_DIRECTORY


def evaluation_path() -> Path:
    return Path(CHROMA_PERSIST_DIRECTORY) / "evaluations.jsonl"


def record_evaluation(result: dict, path: Path | None = None) -> None:
    destination = path or evaluation_path()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(result, ensure_ascii=False) + "\n")


def _read_runs(filename: str, local_name: str) -> list[dict]:
    results = []
    bundled = Path(__file__).resolve().parents[2] / "benchmarks" / filename
    for path in dict.fromkeys((bundled, Path(CHROMA_PERSIST_DIRECTORY) / local_name)):
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                result = json.loads(line)
                if isinstance(result, dict):
                    results.append(result)
            except json.JSONDecodeError:
                continue
    return sorted(results, key=lambda item: item.get("timestamp", ""), reverse=True)[:50]


def list_evaluations() -> list[dict]:
    return _read_runs("results.jsonl", "evaluations.jsonl")


def list_answer_evaluations() -> list[dict]:
    return _read_runs("answer-results.jsonl", "answer-evaluations.jsonl")
