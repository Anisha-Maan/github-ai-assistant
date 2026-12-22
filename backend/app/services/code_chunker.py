"""Language-aware, source-preserving code chunking for repository indexing."""
import ast
import hashlib
import re
from pathlib import PurePosixPath

from app.core.config import MAX_CHUNK_CHARS
from app.services.syntax_analysis import analyze_syntax, language_for

IGNORED_SUFFIXES = {
    ".lock", ".min.js", ".min.css", ".bundle.js", ".map", ".snap",
    ".pb.go", ".generated.ts", ".generated.js", ".d.ts.map",
}
IGNORED_FILENAMES = {
    "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml",
    "poetry.lock", "pdm.lock", "cargo.lock", "composer.lock", "uv.lock",
    "pipfile.lock", "gemfile.lock", "go.sum", "pubspec.lock", "mix.lock",
    "bun.lock", "bun.lockb", "flake.lock", "gradle.lockfile",
    "credentials.json", "service-account.json", "service_account.json", "secrets.json",
}
SOURCE_SUFFIXES = {
    ".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".java",
    ".go", ".rs", ".rb", ".php", ".cs", ".cpp", ".c", ".h", ".hpp",
    ".swift", ".kt", ".kts", ".scala", ".sql", ".sh", ".bash", ".zsh",
    ".yaml", ".yml", ".toml", ".json", ".md", ".mdx", ".rst", ".txt",
    ".html", ".css", ".scss", ".less", ".sass",
    ".vue", ".svelte", ".astro", ".graphql", ".gql", ".proto",
    ".tf", ".tfvars", ".hcl", ".prisma", ".sol", ".dart", ".lua",
    ".ex", ".exs", ".erl", ".r", ".ini", ".cfg", ".conf", ".properties",
}
SPECIAL_FILENAMES = {"dockerfile", "containerfile", "makefile", "jenkinsfile", "procfile"}
IGNORED_PARTS = {
    ".git", "node_modules", "vendor", "dist", "build", "out", "coverage", ".next",
    ".nuxt", ".svelte-kit", ".turbo", "__pycache__", "venv", ".venv", "target",
    ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".eggs", "site-packages",
    "bower_components", "pods", "deriveddata", ".gradle", "storybook-static", "__snapshots__",
}

_IMPORT_RE = re.compile(
    r"^\s*(?:"
    r"import\s+|from\s+.+\s+import\s+|"
    r"(?:const|let|var)\s+.+=\s*require\(|"
    r"use\s+[\w:\\]+|"
    r"#include\s*[<\"][^>\"]+[>\"]|"
    r"using\s+[\w.]+;|"
    r"require(?:_relative)?\s+['\"]|"
    r"package\s+[\w.]+"
    r")"
)
_SYMBOL_RE = re.compile(
    r"^\s*(?:export\s+)?(?:default\s+)?(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?"
    r"(?:function|class|def|interface|type|const|func|fn|struct|impl|trait|enum|module)\s+"
    r"(?:\([^)]*\)\s*)?([\w$]+)"
)
_SQL_SYMBOL_RE = re.compile(
    r"^\s*create\s+(?:or\s+replace\s+)?(?:table|view|function|procedure|index)\s+(?:if\s+not\s+exists\s+)?([\w.\"`]+)",
    re.I,
)


def is_indexable(path: str) -> bool:
    file = PurePosixPath(path)
    name = file.name.lower()
    if name in IGNORED_FILENAMES:
        return False
    if name.startswith(".env") and not name.endswith((".example", ".sample", ".template")):
        return False
    if any(part.lower() in IGNORED_PARTS for part in file.parts):
        return False
    lower = path.lower()
    if any(lower.endswith(suffix) for suffix in IGNORED_SUFFIXES):
        return False
    return (
        file.suffix.lower() in SOURCE_SUFFIXES
        or name in SPECIAL_FILENAMES
        or name.startswith("dockerfile.")
        or name in {".env.example", ".env.sample", ".env.template"}
    )


def _normalize_language(path: str) -> str:
    file = PurePosixPath(path)
    name = file.name.lower()
    if name == "dockerfile" or name.startswith("dockerfile.") or name == "containerfile":
        return "dockerfile"
    if name == "makefile":
        return "makefile"
    return file.suffix.lower().lstrip(".") or "text"


def _split_lines_budgeted(
    lines: list[str],
    start_idx: int,
    end_idx: int,
    header: str,
    symbol: str,
) -> list[tuple[str, str, int, int]]:
    budget = max(1, MAX_CHUNK_CHARS - len(header))
    parts: list[tuple[str, str, int, int]] = []
    cursor = start_idx
    while cursor < end_idx:
        stop = cursor
        size = 0
        while stop < end_idx and size + len(lines[stop]) + 1 <= budget:
            size += len(lines[stop]) + 1
            stop += 1
        if stop == cursor:
            stop += 1
        code = "\n".join(lines[cursor:stop])[:budget]
        if code.strip():
            parts.append((symbol, header + code, cursor + 1, stop))
        cursor = stop
    return parts


def _generic_chunks(path: str, source: str) -> list[tuple[str, str, int, int]]:
    lines = source.splitlines()
    if not lines or not source.strip():
        return []
    imports: list[str] = []
    in_go_import = False
    for line in lines:
        stripped = line.strip()
        if in_go_import:
            imports.append(line)
            if ")" in stripped:
                in_go_import = False
        elif stripped.startswith("import ("):
            imports.append(line)
            in_go_import = ")" not in stripped
        elif _IMPORT_RE.match(line):
            imports.append(line)
        if len(imports) >= 40:
            break
    import_context = "\n".join(imports)[: MAX_CHUNK_CHARS // 3]
    parts: list[tuple[str, str, int, int]] = []
    start = 0
    ext = PurePosixPath(path).suffix.lower()
    while start < len(lines):
        header_preview = f"File: {path}\nImports:\n{import_context}\nSymbol: module\n"
        budget = max(256, MAX_CHUNK_CHARS - len(header_preview) - 64)
        end = start
        size = 0
        while end < len(lines) and size + len(lines[end]) + 1 <= budget:
            size += len(lines[end]) + 1
            end += 1
        if end == start:
            end += 1
        block_lines = lines[start:end]
        block = "\n".join(block_lines)
        symbol = "module"
        for line in block_lines:
            match = _SQL_SYMBOL_RE.match(line) if ext == ".sql" else _SYMBOL_RE.match(line)
            if match:
                symbol = match.group(1).strip('"`')
                break
        header = f"File: {path}\nImports:\n{import_context}\nSymbol: {symbol}\n"
        parts.append((symbol, (header + block)[:MAX_CHUNK_CHARS], start + 1, end))
        start = end
    return parts


def _python_chunks(path: str, source: str) -> list[tuple[str, str, int, int]]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        # Fall back to line-based chunking instead of silently dropping broken Python files.
        return _generic_chunks(path, source)
    imports = [
        ast.get_source_segment(source, node)
        for node in tree.body
        if isinstance(node, (ast.Import, ast.ImportFrom))
    ]
    context = "\n".join(x for x in imports if x)[: MAX_CHUNK_CHARS // 3]
    lines = source.splitlines()
    nodes = [
        node for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    ]
    if not nodes:
        if not source.strip():
            return []
        header = f"File: {path}\nImports:\n{context}\nSymbol: module\n"
        return _split_lines_budgeted(lines, 0, len(lines), header, "module")

    parent_map: dict[ast.AST, ast.AST] = {}
    for candidate in ast.walk(tree):
        for child in ast.iter_child_nodes(candidate):
            parent_map[child] = candidate

    def qualified_name(node: ast.AST) -> str:
        names = [getattr(node, "name", "")]
        current = parent_map.get(node)
        while current is not None:
            if isinstance(current, ast.ClassDef):
                names.append(current.name)
            current = parent_map.get(current)
        return ".".join(reversed(names))

    chunks: list[tuple[str, str, int, int]] = []
    for node in nodes:
        start = min([node.lineno, *(decorator.lineno for decorator in node.decorator_list)])
        end = min(len(lines), getattr(node, "end_lineno", node.lineno))
        name = qualified_name(node)
        header = f"File: {path}\nImports:\n{context}\nSymbol: {name}\n"[: MAX_CHUNK_CHARS // 2]
        chunks.extend(_split_lines_budgeted(lines, start - 1, end, header, name))

    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        start = node.lineno
        end = min(len(lines), getattr(node, "end_lineno", node.lineno))
        header = f"File: {path}\nImports:\n{context}\nModule context:\n"[: MAX_CHUNK_CHARS // 2]
        chunks.extend(_split_lines_budgeted(lines, start - 1, end, header, "module"))
    return chunks


def _tree_sitter_chunks(path: str, source: str) -> list[tuple[str, str, int, int]]:
    lines = source.splitlines()
    symbols = analyze_syntax(path, source)["symbols"]
    imports = [
        line for line in lines
        if line.lstrip().startswith(("import ", "from ", "package ")) or "require(" in line
    ][:40]
    context = "\n".join(imports)[: MAX_CHUNK_CHARS // 3]
    parts: list[tuple[str, str, int, int]] = []
    for symbol in symbols:
        header = f"File: {path}\nImports:\n{context}\nSymbol: {symbol['name']}\n"[: MAX_CHUNK_CHARS // 2]
        start = max(0, symbol["line"] - 1)
        end = min(symbol["end_line"], len(lines))
        parts.extend(_split_lines_budgeted(lines, start, end, header, symbol["name"]))

    # Group contiguous uncovered non-empty lines into module chunks instead of 1-line chunks.
    covered = {line for symbol in symbols for line in range(symbol["line"], symbol["end_line"] + 1)}
    run_start: int | None = None
    run_lines: list[str] = []

    def flush_run(end_line_num: int) -> None:
        nonlocal run_start, run_lines
        if run_start is None or not any(item.strip() for item in run_lines):
            run_start = None
            run_lines = []
            return
        header = f"File: {path}\nSymbol: module\n"
        budget = max(256, MAX_CHUNK_CHARS - len(header))
        cursor = 0
        while cursor < len(run_lines):
            stop = cursor
            size = 0
            while stop < len(run_lines) and size + len(run_lines[stop]) + 1 <= budget:
                size += len(run_lines[stop]) + 1
                stop += 1
            if stop == cursor:
                stop += 1
            text = "\n".join(run_lines[cursor:stop])
            if text.strip():
                parts.append(("module", header + text[:budget], run_start + cursor, run_start + stop - 1))
            cursor = stop
        run_start = None
        run_lines = []

    for index, line in enumerate(lines, 1):
        if index not in covered:
            if run_start is None:
                run_start = index
            run_lines.append(line)
        else:
            flush_run(index - 1)
    flush_run(len(lines))
    return parts


def chunk_source(path: str, source: str) -> list[dict[str, object]]:
    """Return bounded chunks carrying stable source and symbol metadata."""
    ext = PurePosixPath(path).suffix.lower()
    if ext in {".py", ".pyi"}:
        parts = _python_chunks(path, source)
    elif language_for(path):
        parts = _tree_sitter_chunks(path, source)
        if not parts:
            parts = _generic_chunks(path, source)
    else:
        parts = _generic_chunks(path, source)
    digest = hashlib.sha256(source.encode("utf-8", errors="replace")).hexdigest()
    language = _normalize_language(path)
    return [
        {
            "id": hashlib.sha256(f"{path}:{digest}:{index}".encode()).hexdigest(),
            "text": text,
            "path": path,
            "symbol": symbol,
            "start_line": start,
            "end_line": end,
            "file_hash": digest,
            "language": language,
            "chunk_type": "symbol" if symbol != "module" else "module",
            "parent_symbol": symbol.rsplit(".", 1)[0] if "." in symbol else "",
        }
        for index, (symbol, text, start, end) in enumerate(parts)
    ]
