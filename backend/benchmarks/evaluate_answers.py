"""Score recorded answers using retrieved evidence and human claim annotations.

Each JSONL row has answer, evidence [{path,start_line,end_line}],
citations [{path,line,end_line?}], relevance (0..1), claims [{supported: bool}],
and optional latency_seconds, input_tokens, output_tokens, estimated_cost.
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


def score_answers(rows: list[dict]) -> dict:
    citations = [citation for row in rows for citation in row.get("citations", [])]
    valid = 0
    for row in rows:
        evidence = row.get("evidence", [])
        for c in row.get("citations", []):
            start = c["line"]
            end = c.get("end_line", start)
            if start <= end and any(
                c["path"] == e["path"] and e["start_line"] <= start and end <= e["end_line"]
                for e in evidence
            ):
                valid += 1
    claims = [claim for row in rows for claim in row.get("claims", [])]
    supported = sum(bool(claim["supported"]) for claim in claims)

    def average(key):
        values = [row[key] for row in rows if isinstance(row.get(key), (int, float))]
        return sum(values) / len(values) if values else None

    return {
        "answers": len(rows),
        "answer_relevance": average("relevance"),
        "faithfulness": supported / len(claims) if claims else None,
        "hallucination_rate": (len(claims) - supported) / len(claims) if claims else None,
        "citation_accuracy": valid / len(citations) if citations else None,
        "mean_latency_seconds": average("latency_seconds"),
        "mean_input_tokens": average("input_tokens"),
        "mean_output_tokens": average("output_tokens"),
        "mean_estimated_cost": average("estimated_cost"),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("records", type=Path)
    parser.add_argument("--output", type=Path, help="Append a summary for the dashboard")
    parser.add_argument("--provider", default="unspecified")
    parser.add_argument("--model", default="unspecified")
    args = parser.parse_args()
    rows = []
    for line in args.records.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            parsed = json.loads(line)
            if isinstance(parsed, dict):
                rows.append(parsed)
        except json.JSONDecodeError:
            continue
    result = score_answers(rows)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        result.update({"timestamp": datetime.now(timezone.utc).isoformat(), "provider": args.provider, "model": args.model})
        with args.output.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(result, ensure_ascii=False) + "\n")
    print(json.dumps(result, indent=2))
