"""Compare saved graphs and follow observed reverse symbol dependencies."""
from collections import deque


def impacted_symbols(graph: dict, file_path: str, symbol: str, max_depth: int = 3) -> list[dict]:
    reverse: dict[tuple[str, str], list[tuple[str, str, int]]] = {}
    for edge in graph.get("symbol_calls", []):
        target_file = edge["target_file"]
        target_symbol = edge["target_symbol"]
        caller = (edge["source_file"], edge["source_symbol"], edge["line"])
        reverse.setdefault((target_file, target_symbol), []).append(caller)
        short = target_symbol.rsplit(".", 1)[-1]
        if short != target_symbol:
            reverse.setdefault((target_file, short), []).append(caller)

    queue = deque([(file_path, symbol, 0)])
    seen = {(file_path, symbol)}
    result = []
    while queue:
        path, name, depth = queue.popleft()
        if depth >= max_depth:
            continue
        candidates = list(reverse.get((path, name), []))
        short_name = name.rsplit(".", 1)[-1]
        if short_name != name:
            candidates.extend(reverse.get((path, short_name), []))
        for caller, caller_symbol, line in candidates:
            key = (caller, caller_symbol)
            if key in seen:
                continue
            seen.add(key)
            result.append({"file": caller, "symbol": caller_symbol, "line": line, "depth": depth + 1})
            queue.append((caller, caller_symbol, depth + 1))
    return result


def compare_graphs(before: dict, after: dict) -> dict:
    def links(graph: dict) -> set[tuple[str, str, str, str]]:
        return {(e["source"], e["target"], e["kind"], e["detail"]) for e in graph.get("edges", [])}

    def describe_edges(values: set[tuple[str, str, str, str]]) -> list[dict]:
        return [{"source": a, "target": b, "kind": kind, "detail": detail} for a, b, kind, detail in sorted(values)]

    def route_keys(graph: dict) -> set[tuple[str, str, str]]:
        return {(r.get("file", ""), r.get("method", ""), r.get("full_route") or r.get("route", "")) for r in graph.get("routes", [])}

    def model_keys(graph: dict) -> set[tuple[str, str]]:
        return {(m.get("file", ""), m.get("symbol", "")) for m in graph.get("models", [])}

    old_edges, new_edges = links(before), links(after)
    old_routes, new_routes = route_keys(before), route_keys(after)
    old_models, new_models = model_keys(before), model_keys(after)

    return {
        "added": describe_edges(new_edges - old_edges),
        "removed": describe_edges(old_edges - new_edges),
        "routes_added": [{"file": f, "method": m, "route": r} for f, m, r in sorted(new_routes - old_routes)],
        "routes_removed": [{"file": f, "method": m, "route": r} for f, m, r in sorted(old_routes - new_routes)],
        "models_added": [{"file": f, "symbol": s} for f, s in sorted(new_models - old_models)],
        "models_removed": [{"file": f, "symbol": s} for f, s in sorted(old_models - new_models)],
    }
