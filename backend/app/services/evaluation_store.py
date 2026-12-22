"""Read, record, and compare retrieval benchmark runs in the application data directory."""
import json
from pathlib import Path
from typing import Any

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
    seen: set[str] = set()
    bundled = Path(__file__).resolve().parents[2] / "benchmarks" / filename
    for path in dict.fromkeys((bundled, Path(CHROMA_PERSIST_DIRECTORY) / local_name)):
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                result = json.loads(line)
                if not isinstance(result, dict):
                    continue
                fingerprint = json.dumps(result, sort_keys=True)
                if fingerprint not in seen:
                    seen.add(fingerprint)
                    results.append(result)
            except json.JSONDecodeError:
                continue
    return sorted(results, key=lambda item: item.get("timestamp", ""), reverse=True)[:50]


def list_evaluations() -> list[dict]:
    return _read_runs("results.jsonl", "evaluations.jsonl")


def list_answer_evaluations() -> list[dict]:
    return _read_runs("answer-results.jsonl", "answer-evaluations.jsonl")


def compare_evaluations(baseline: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    """Return metric deltas (candidate - baseline) for two benchmark runs."""
    metric_keys = (
        "precision_at_k",
        "recall_at_k",
        "mrr_at_k",
        "ndcg_at_k",
        "hit_rate_at_k",
        "symbol_recall_at_k",
        "mean_latency_seconds",
    )
    deltas: dict[str, float | None] = {}
    for key in metric_keys:
        base_val = baseline.get(key)
        cand_val = candidate.get(key)
        if isinstance(base_val, (int, float)) and isinstance(cand_val, (int, float)):
            deltas[key] = round(cand_val - base_val, 4)
        else:
            deltas[key] = None
    return {
        "baseline": baseline,
        "candidate": candidate,
        "deltas": deltas,
    }
