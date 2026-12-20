"""Extract source symbols and local flow facts using language parsers."""
import ast
from functools import lru_cache
from typing import Any

from tree_sitter import Language, Parser
import tree_sitter_java
import tree_sitter_javascript
import tree_sitter_typescript


@lru_cache(maxsize=4)
def language_for_parser(language: str) -> Language:
    grammars = {
        "js": tree_sitter_javascript.language,
        "ts": tree_sitter_typescript.language_typescript,
        "tsx": tree_sitter_typescript.language_tsx,
        "java": tree_sitter_java.language,
    }
    return Language(grammars[language]())


def language_for(path: str) -> str | None:
    suffix = path.rsplit(".", 1)[-1].lower()
    return {"js": "js", "jsx": "js", "mjs": "js", "cjs": "js", "ts": "ts", "tsx": "tsx", "java": "java"}.get(suffix)


def _walk(node):
    yield node
    for child in node.named_children:
        yield from _walk(child)


def analyze_syntax(path: str, source: str) -> dict[str, list[dict[str, Any]]]:
    facts = {"symbols": [], "calls": [], "data_flow": []}
    if path.endswith((".py", ".pyi")):
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return facts

        def visit(node, scope=""):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name = f"{scope}.{node.name}" if scope else node.name
                facts["symbols"].append({"file": path, "name": name, "kind": "class" if isinstance(node, ast.ClassDef) else "function",
                                         "line": node.lineno, "end_line": node.end_lineno or node.lineno,
                                         "branches": sum(isinstance(n, (ast.If, ast.For, ast.While, ast.Try, ast.Match)) for n in ast.walk(node))})
                for child in ast.iter_child_nodes(node):
                    visit(child, name)
                return
            if isinstance(node, ast.Call):
                facts["calls"].append({"file": path, "scope": scope or "<module>", "name": ast.unparse(node.func), "line": node.lineno})
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                inputs = sorted({n.id for n in ast.walk(node.value) if isinstance(n, ast.Name)})
                for target in targets:
                    facts["data_flow"].append({"file": path, "scope": scope or "<module>", "target": ast.unparse(target), "inputs": inputs, "line": node.lineno})
            for child in ast.iter_child_nodes(node):
                visit(child, scope)

        visit(tree)
        return facts

    language = language_for(path)
    if not language:
        return facts
    data = source.encode("utf-8")
    root = Parser(language_for_parser(language)).parse(data).root_node

    def text(node):
        return data[node.start_byte:node.end_byte].decode("utf-8", errors="replace") if node else ""

    definitions = {"function_declaration", "generator_function_declaration", "class_declaration", "interface_declaration",
                   "method_definition", "method_declaration", "constructor_declaration", "enum_declaration"}
    branch_types = {"if_statement", "for_statement", "for_in_statement", "enhanced_for_statement", "while_statement",
                    "switch_case", "switch_label", "catch_clause", "conditional_expression"}

    def visit(node, scope=""):
        name_node = node.child_by_field_name("name") if node.type in definitions else None
        kind = "class" if node.type in {"class_declaration", "interface_declaration", "enum_declaration"} else "function"
        if node.type == "variable_declarator":
            value = node.child_by_field_name("value")
            if value and value.type in {"arrow_function", "function_expression", "generator_function"}:
                name_node = node.child_by_field_name("name")
        if name_node:
            name = f"{scope}.{text(name_node)}" if scope else text(name_node)
            facts["symbols"].append({"file": path, "name": name, "kind": kind, "line": node.start_point.row + 1,
                                     "end_line": node.end_point.row + 1,
                                     "branches": sum(child.type in branch_types for child in _walk(node))})
            scope = name
        if node.type in {"call_expression", "method_invocation", "new_expression", "object_creation_expression"}:
            target = node.child_by_field_name("function") or node.child_by_field_name("name") or node.child_by_field_name("constructor") or node.child_by_field_name("type")
            receiver = node.child_by_field_name("object")
            call_name = f"{text(receiver)}.{text(target)}" if receiver else text(target)
            if call_name:
                facts["calls"].append({"file": path, "scope": scope or "<module>", "name": call_name, "line": node.start_point.row + 1})
        if node.type in {"variable_declarator", "assignment_expression"}:
            target = node.child_by_field_name("name") or node.child_by_field_name("left")
            value = node.child_by_field_name("value") or node.child_by_field_name("right")
            if target and value:
                inputs = sorted({text(child) for child in _walk(value) if child.type == "identifier"})
                facts["data_flow"].append({"file": path, "scope": scope or "<module>", "target": text(target), "inputs": inputs, "line": node.start_point.row + 1})
        for child in node.named_children:
            visit(child, scope)

    visit(root)
    return facts


def resolve_symbol_calls(facts: dict[str, dict], imports: dict[str, set[str]]) -> list[dict]:
    """Resolve calls within a file or a directly imported file when unambiguous."""
    symbols = {}
    for path, file_facts in facts.items():
        for symbol in file_facts["symbols"]:
            symbols.setdefault((path, symbol["name"].split(".")[-1]), []).append(symbol)
    edges = []
    for path, file_facts in facts.items():
        for call in file_facts["calls"]:
            name = call["name"].split(".")[-1]
            local = symbols.get((path, name), [])
            matches = local or [symbol for target in imports.get(path, set()) for symbol in symbols.get((target, name), [])]
            if len(matches) == 1:
                target = matches[0]
                edges.append({"source_file": path, "source_symbol": call["scope"], "target_file": target["file"],
                              "target_symbol": target["name"], "line": call["line"]})
    return edges
