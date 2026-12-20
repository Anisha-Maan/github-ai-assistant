"""Check that cited lines fall within the evidence supplied to the model."""
import re

CITATION = re.compile(r"\[([^\]\n]+?):(\d+)(?:-(\d+))?\]")


def verify_citations(answer: str, evidence: list[dict]) -> tuple[str, dict[str, int]]:
    counts = {"valid": 0, "invalid": 0}

    def replace(match):
        path, first, last = match.group(1), int(match.group(2)), int(match.group(3) or match.group(2))
        valid = first <= last and any(item["path"] == path and item["start_line"] <= first
                                     and last <= item["end_line"] for item in evidence)
        counts["valid" if valid else "invalid"] += 1
        return match.group(0) if valid else "(unverified citation removed)"

    return CITATION.sub(replace, answer), counts
