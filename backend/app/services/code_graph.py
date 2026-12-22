"""Extract a bounded, static module graph from indexed source files."""
import ast
import posixpath
import re
from typing import Any

from app.services.syntax_analysis import analyze_syntax, resolve_symbol_calls


def build_code_graph(sources: dict[str, str]) -> dict[str, Any]:
    modules: dict[str, list[str]] = {}
    for path in sources:
        if not path.endswith(".py"):
            continue
        module = path[:-3].replace("/", ".").removesuffix(".__init__")
        parts = module.split(".")
        for i in range(len(parts)):
            modules.setdefault(".".join(parts[i:]), []).append(path)

    def resolve(module: str) -> str | None:
        matches = modules.get(module, [])
        return matches[0] if len(matches) == 1 else None

    edges: set[tuple[str, str, str, str]] = set()
    routes: list[dict[str, str | int]] = []
    models: list[dict[str, str | int]] = []
    complexity: list[dict[str, str | int]] = []
    database: list[dict[str, str | int]] = []
    frontend_calls: list[tuple[str, str, str]] = []
    facts = {path: analyze_syntax(path, source) for path, source in sources.items()}
    for path, source in sources.items():
        if path.endswith(".py"):
            try:
                tree = ast.parse(source)
            except SyntaxError:
                continue
            prefixes = {}
            for assignment in (node for node in ast.walk(tree) if isinstance(node, ast.Assign)):
                call = assignment.value
                if isinstance(call, ast.Call) and ast.unparse(call.func).split(".")[-1] == "APIRouter":
                    prefix = next((kw.value.value for kw in call.keywords if kw.arg == "prefix" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str)), "")
                    for target in assignment.targets:
                        if isinstance(target, ast.Name):
                            prefixes[target.id] = prefix
            imported: dict[str, str] = {}
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    branches = sum(isinstance(child, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp, ast.Match))
                                   for child in ast.walk(node))
                    branches += sum(len(child.values) - 1 for child in ast.walk(node) if isinstance(child, ast.BoolOp))
                    complexity.append({"file": path, "symbol": node.name, "line": node.lineno,
                                       "lines": (node.end_lineno or node.lineno) - node.lineno + 1,
                                       "complexity": 1 + branches})
                    for decorator in node.decorator_list:
                        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr in {"get", "post", "put", "patch", "delete", "route"} and decorator.args and isinstance(decorator.args[0], ast.Constant) and isinstance(decorator.args[0].value, str):
                            route = decorator.args[0].value
                            prefix = prefixes.get(ast.unparse(decorator.func.value), "")
                            routes.append({"file": path, "line": node.lineno, "symbol": node.name, "method": decorator.func.attr.upper(), "route": route, "full_route": prefix + route})
                if isinstance(node, ast.ClassDef) and any(ast.unparse(base).split(".")[-1] in {"Base", "BaseModel", "Model", "DeclarativeBase", "SQLModel"} for base in node.bases):
                    models.append({"file": path, "line": node.lineno, "symbol": node.name})
                if isinstance(node, ast.Call):
                    call_name = ast.unparse(node.func)
                    database_call = call_name.split(".")[-1] in {"query", "execute", "commit", "add"} and any(
                        word in call_name.lower() for word in ("session", "db.", "database", "cursor", "connection")
                    )
                    if database_call or call_name.split(".")[-1] in {"ForeignKey", "relationship"}:
                        database.append({"file": path, "line": node.lineno, "call": call_name})
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        target = resolve(alias.name)
                        if target and target != path:
                            edges.add((path, target, "imports", alias.name))
                            imported[alias.asname or alias.name.split(".")[0]] = target
                elif isinstance(node, ast.ImportFrom):
                    module = node.module or ""
                    if node.level:
                        parent = path.removesuffix(".py").split("/")[:-node.level]
                        module = ".".join([*parent, *([module] if module else [])])
                    target = resolve(module)
                    for alias in node.names:
                        resolved = target or resolve(f"{module}.{alias.name}".strip("."))
                        if resolved and resolved != path:
                            edges.add((path, resolved, "imports", f"{module}.{alias.name}"))
                            imported[alias.asname or alias.name] = resolved
            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    base = node.func
                    while isinstance(base, ast.Attribute):
                        base = base.value
                    if isinstance(base, ast.Name) and base.id in imported:
                        name = ast.unparse(node.func)
                        edges.add((path, imported[base.id], "calls", name))
        elif path.endswith((".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")):
            for match in re.finditer(r"fetch\s*\(\s*[`'\"](?:\$\{[^}]+\})?(/[^`'\"\s]+)[`'\"]([^)]{0,300})", source):
                method = re.search(r"method\s*:\s*['\"](\w+)['\"]", match.group(2))
                frontend_calls.append((path, match.group(1), method.group(1).upper() if method else "GET"))
            for match in re.finditer(r"(?:from\s*|import\s*|require\s*\(\s*)['\"](\.[^'\"]+)['\"]", source):
                base = posixpath.normpath(posixpath.join(posixpath.dirname(path), match.group(1)))
                candidates = [base, *(base + ext for ext in (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")), *(base + "/index" + ext for ext in (".ts", ".tsx", ".js", ".jsx"))]
                target = next((candidate for candidate in candidates if candidate in sources), None)
                if target and target != path:
                    edges.add((path, target, "imports", match.group(1)))
        elif path.endswith(".java"):
            for match in re.finditer(r"\bimport\s+(?:static\s+)?([\w.]+)\s*;", source):
                class_name = match.group(1).split(".")[-1]
                matches = [candidate for candidate in sources if candidate.endswith(f"/{class_name}.java") or candidate == f"{class_name}.java"]
                if len(matches) == 1 and matches[0] != path:
                    edges.add((path, matches[0], "imports", match.group(1)))
        elif path.endswith(".go"):
            for match in re.finditer(r'"([\w./-]+)"', "\n".join(re.findall(r"import\s+(?:\([^)]*\)|\"[^\"]+\")", source, re.S))):
                pkg = match.group(1).rsplit("/", 1)[-1]
                matches = [candidate for candidate in sources if candidate.endswith(".go") and posixpath.dirname(candidate).endswith(pkg)]
                for target in matches[:3]:
                    if target != path:
                        edges.add((path, target, "imports", match.group(1)))
    def _norm_route(value: str) -> str:
        clean = value.split("?", 1)[0]
        clean = re.sub(r"\$\{[^}]+\}", "{param}", clean)
        return re.sub(r"\{[^}]+\}", "{param}", clean)

    for source, url, method in frontend_calls:
        norm_url = _norm_route(url)
        for route in routes:
            if _norm_route(str(route["full_route"])) == norm_url and route["method"] == method and route["file"] != source:
                edges.add((source, str(route["file"]), "http", f"{method} {url}"))
    imports: dict[str, set[str]] = {}
    for source, target, kind, _ in edges:
        if kind == "imports":
            imports.setdefault(source, set()).add(target)
    symbol_calls = resolve_symbol_calls(facts, imports)
    for call in symbol_calls:
        if call["source_file"] != call["target_file"]:
            edges.add((call["source_file"], call["target_file"], "calls", call["target_symbol"]))
    symbols = [symbol for file in facts.values() for symbol in file["symbols"]]
    data_flow = [flow for file in facts.values() for flow in file["data_flow"]]
    return {"nodes": sorted(sources), "edges": [{"source": a, "target": b, "kind": k, "detail": d} for a, b, k, d in sorted(edges)[:1000]], "routes": routes[:300], "models": models[:300], "database": database[:300],
            "symbols": symbols[:1500], "symbol_calls": symbol_calls[:2000], "data_flow": data_flow[:1500],
            "complexity": sorted(complexity, key=lambda item: (-int(item["complexity"]), -int(item["lines"])))[:300]}
