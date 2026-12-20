"""Compare saved graphs and follow observed reverse symbol dependencies."""
from collections import deque


def impacted_symbols(graph: dict, file_path: str, symbol: str, max_depth: int = 3) -> list[dict]:
    reverse = {}
    for edge in graph.get("symbol_calls", []):
        target = (edge["target_file"], edge["target_symbol"])
        reverse.setdefault(target, []).append((edge["source_file"], edge["source_symbol"], edge["line"]))
    queue = deque([(file_path, symbol, 0)])
    seen = {(file_path, symbol)}
    result = []
    while queue:
        path, name, depth = queue.popleft()
        if depth >= max_depth:
            continue
        for caller, caller_symbol, line in reverse.get((path, name), []):
            key = (caller, caller_symbol)
            if key in seen:
                continue
            seen.add(key)
            result.append({"file": caller, "symbol": caller_symbol, "line": line, "depth": depth + 1})
            queue.append((caller, caller_symbol, depth + 1))
    return result


def compare_graphs(before: dict, after: dict) -> dict:
    def links(graph):
        return {(e["source"], e["target"], e["kind"], e["detail"]) for e in graph.get("edges", [])}
    old, new = links(before), links(after)
    def describe(values):
        return [{"source": a, "target": b, "kind": kind, "detail": detail} for a, b, kind, detail in sorted(values)]
    return {"added": describe(new - old), "removed": describe(old - new)}
