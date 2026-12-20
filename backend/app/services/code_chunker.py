"""Language-aware, source-preserving code chunking for repository indexing."""
import ast
import hashlib
import re
from pathlib import PurePosixPath

from app.core.config import MAX_CHUNK_CHARS
from app.services.syntax_analysis import analyze_syntax, language_for

IGNORED_SUFFIXES = {".lock", ".min.js", ".map"}
SOURCE_SUFFIXES = {
    ".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".java",
    ".go", ".rs", ".rb", ".php", ".cs", ".cpp", ".c", ".h", ".hpp",
    ".swift", ".kt", ".kts", ".scala", ".sql", ".sh", ".yaml", ".yml",
    ".toml", ".json", ".md", ".mdx", ".html", ".css", ".scss",
}
IGNORED_PARTS = {
    ".git", "node_modules", "vendor", "dist", "build", "coverage", ".next",
    "__pycache__", "venv", ".venv", "target",
}
LOCK_FILES = {
    "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml",
    "poetry.lock", "pdm.lock", "cargo.lock", "composer.lock",
}


def is_indexable(path: str) -> bool:
    file = PurePosixPath(path)
    if file.name.lower() in LOCK_FILES:
        return False
    if any(part.lower() in IGNORED_PARTS for part in file.parts):
        return False
    if any(path.lower().endswith(suffix) for suffix in IGNORED_SUFFIXES):
        return False
    return file.suffix.lower() in SOURCE_SUFFIXES or file.name.lower() == "dockerfile"


def _python_chunks(path: str, source: str) -> list[tuple[str, str, int, int]]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    imports = [ast.get_source_segment(source, node) for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
    context = "\n".join(x for x in imports if x)
    nodes = [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    if not nodes:
        return [("module", source[:MAX_CHUNK_CHARS], 1, max(1, len(source.splitlines())))] if source.strip() else []
    chunks = []
    lines = source.splitlines()
    for node in nodes:
        start = min([node.lineno, *(decorator.lineno for decorator in node.decorator_list)])
        end = getattr(node, "end_lineno", node.lineno)
        name = node.name
        parent = next((candidate for candidate in ast.walk(tree) if isinstance(candidate, ast.ClassDef) and node in candidate.body), None)
        if parent is not None and parent is not node:
            name = f"{parent.name}.{name}"
        header = f"File: {path}\nImports:\n{context}\nSymbol: {name}\n"[:MAX_CHUNK_CHARS // 2]
        budget = max(1, MAX_CHUNK_CHARS - len(header))
        cursor = start - 1
        while cursor < end:
            stop, size = cursor, 0
            while stop < end and size + len(lines[stop]) + 1 <= budget:
                size += len(lines[stop]) + 1
                stop += 1
            if stop == cursor:
                stop += 1
            code = "\n".join(lines[cursor:stop])[:budget]
            chunks.append((name, header + code, cursor + 1, stop))
            cursor = stop
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        start, end = node.lineno, getattr(node, "end_lineno", node.lineno)
        code = "\n".join(lines[start - 1:end])
        if code.strip():
            chunks.append(("module", (f"File: {path}\nImports:\n{context}\nModule context:\n{code}")[:MAX_CHUNK_CHARS], start, end))
    return chunks


def chunk_source(path: str, source: str) -> list[dict[str, object]]:
    """Return bounded chunks carrying stable source and symbol metadata."""
    ext = PurePosixPath(path).suffix.lower()
    if ext in {".py", ".pyi"}:
        parts = _python_chunks(path, source)
    elif language_for(path):
        parts = _tree_sitter_chunks(path, source)
        if not parts:
            parts = [("module", f"File: {path}\n{source[start:start + MAX_CHUNK_CHARS]}", 1, max(1, len(source.splitlines())))
                     for start in range(0, len(source), MAX_CHUNK_CHARS) if source[start:start + MAX_CHUNK_CHARS].strip()]
    else:
        # Keep complete manageable files; split large files on line boundaries.
        lines = source.splitlines()
        imports = [line for line in lines if re.match(r"\s*(?:import\s|from\s.+\simport\s|const\s+.+\s=\s*require\()", line)][:40]
        import_context = "\n".join(imports)
        parts = []
        start = 0
        while start < len(lines):
            end = start
            size = 0
            while end < len(lines) and size + len(lines[end]) + 1 <= MAX_CHUNK_CHARS:
                size += len(lines[end]) + 1
                end += 1
            if end == start:
                end += 1
            block = "\n".join(lines[start:end])
            # Preserve a useful symbol hint when a declaration starts the block.
            symbol = "module"
            for line in lines[start:end]:
                match = re.match(r"\s*(?:export\s+)?(?:async\s+)?(?:function|class|def|interface|type|const)\s+([\w$]+)", line)
                if match:
                    symbol = match.group(1)
                    break
            parts.append((symbol, f"File: {path}\nImports:\n{import_context}\nSymbol: {symbol}\n{block}", start + 1, end))
            start = end
    digest = hashlib.sha256(source.encode("utf-8", errors="replace")).hexdigest()
    return [
        {
            "id": hashlib.sha256(f"{path}:{digest}:{index}".encode()).hexdigest(),
            "text": text,
            "path": path,
            "symbol": symbol,
            "start_line": start,
            "end_line": end,
            "file_hash": digest,
            "language": ext.lstrip(".") or "text",
            "chunk_type": "symbol" if symbol != "module" else "module",
            "parent_symbol": symbol.rsplit(".", 1)[0] if "." in symbol else "",
        }
        for index, (symbol, text, start, end) in enumerate(parts)
    ]


def _tree_sitter_chunks(path: str, source: str) -> list[tuple[str, str, int, int]]:
    lines = source.splitlines()
    symbols = analyze_syntax(path, source)["symbols"]
    imports = [line for line in lines if line.lstrip().startswith(("import ", "from ", "package "))][:40]
    context = "\n".join(imports)[:MAX_CHUNK_CHARS // 3]
    parts = []
    for symbol in symbols:
        header = f"File: {path}\nImports:\n{context}\nSymbol: {symbol['name']}\n"
        budget = max(1, MAX_CHUNK_CHARS - len(header))
        start, end = symbol["line"] - 1, min(symbol["end_line"], len(lines))
        while start < end:
            stop, size = start, 0
            while stop < end and size + len(lines[stop]) + 1 <= budget:
                size += len(lines[stop]) + 1
                stop += 1
            stop = max(start + 1, stop)
            parts.append((symbol["name"], header + "\n".join(lines[start:stop])[:budget], start + 1, stop))
            start = stop
    # Retain imports and top-level declarations outside symbol ranges.
    covered = {line for symbol in symbols for line in range(symbol["line"], symbol["end_line"] + 1)}
    for index, line in enumerate(lines, 1):
        if index not in covered and line.strip():
            parts.append(("module", f"File: {path}\n{line[:MAX_CHUNK_CHARS // 2]}", index, index))
    return parts
