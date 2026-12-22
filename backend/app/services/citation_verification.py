"""Check that cited lines fall within the evidence supplied to the model."""
import re

CITATION = re.compile(r"\[([^\]\n]+?):(\d+)(?:-(\d+))?\]")


def _normalize_path(path: str) -> str:
    return path.strip().replace("\\", "/").lstrip("./")


def verify_citations(answer: str, evidence: list[dict]) -> tuple[str, dict[str, int]]:
    counts = {"valid": 0, "invalid": 0}
    normalized = [
        {**item, "_norm_path": _normalize_path(str(item.get("path", "")))}
        for item in evidence
    ]

    def replace(match):
        path = _normalize_path(match.group(1))
        first = int(match.group(2))
        last = int(match.group(3) or match.group(2))
        valid = first <= last and any(
            item["_norm_path"] == path
            and item["start_line"] <= first
            and last <= item["end_line"]
            for item in normalized
        )
        counts["valid" if valid else "invalid"] += 1
        return match.group(0) if valid else "(unverified citation removed)"

    return CITATION.sub(replace, answer), counts
