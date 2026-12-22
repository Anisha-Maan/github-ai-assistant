"""Context-aware repository health evaluation."""
from __future__ import annotations

import re
from typing import Any

from app.core.config import IGNORED_DIRECTORIES
from app.models.repository import (
    HealthCategoryBreakdown,
    HealthFinding,
    RepositoryHealth,
    TechnologyStack,
)

DEPENDENCY_FILES = {
    "package.json", "requirements.txt", "pyproject.toml", "setup.py", "setup.cfg",
    "pipfile", "environment.yml", "environment.yaml", "go.mod", "cargo.toml",
    "pom.xml", "build.gradle", "build.gradle.kts", "gemfile", "composer.json",
    "package.swift", "mix.exs", "pubspec.yaml", "deno.json", "deno.jsonc",
    "build.sbt",
}

LOCK_FILES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "bun.lockb",
    "poetry.lock", "uv.lock", "pipfile.lock", "cargo.lock", "go.sum",
    "gemfile.lock", "composer.lock", "pubspec.lock", "mix.lock", "gradle.lockfile",
}

SOURCE_DIRS = {
    "src", "app", "lib", "pkg", "cmd", "internal", "backend", "frontend",
    "server", "client", "web", "api", "services", "packages", "modules",
    "core", "source", "include", "components", "pages",
}

LINT_CONFIGS = {
    ".eslintrc", ".eslintrc.js", ".eslintrc.cjs", ".eslintrc.json", ".eslintrc.yml",
    "eslint.config.js", "eslint.config.mjs", "eslint.config.ts",
    ".prettierrc", ".prettierrc.json", "prettier.config.js", "biome.json",
    ".flake8", "ruff.toml", ".ruff.toml", "mypy.ini", ".mypy.ini",
    "tsconfig.json", "tsconfig.base.json", ".editorconfig",
    ".golangci.yml", ".golangci.yaml", "checkstyle.xml", "rustfmt.toml",
    "clippy.toml", ".pylintrc",
}

CI_FILENAMES = {
    ".gitlab-ci.yml", ".travis.yml", "jenkinsfile", "azure-pipelines.yml",
    "bitbucket-pipelines.yml", ".drone.yml", "tox.ini",
}

DOCKER_FILES = {"dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml", "containerfile"}

SECRET_FILE_PATTERNS = (
    re.compile(r"(^|/)\.env(\.(?!example|sample|template|dist)[^/]+)?$", re.I),
    re.compile(r"(^|/)[^/]*\.(pem|key|p12|pfx|keystore)$", re.I),
    re.compile(r"(^|/)(id_rsa|id_ed25519|id_dsa)$", re.I),
    re.compile(r"(^|/)(credentials|service[-_]?account|secrets)\.json$", re.I),
)

SOURCE_EXTENSIONS = {
    ".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs",
    ".go", ".rs", ".java", ".kt", ".kts", ".scala", ".rb", ".php",
    ".cs", ".c", ".cpp", ".h", ".hpp", ".swift", ".dart", ".ex", ".exs",
    ".vue", ".svelte", ".astro",
}

TEST_DIR_NAMES = {"test", "tests", "__tests__", "spec", "specs", "e2e", "integration_tests"}
TEST_FILE_PATTERN = re.compile(
    r"(^|/)(test_[^/]+\.(py|go|rb|sh)|[^/]+_test\.(py|go|rs|js|ts|tsx|jsx|java|kt|cs|rb|cpp|c)|"
    r"[^/]+\.(test|spec)\.(js|jsx|ts|tsx|mjs|cjs)|[^/]*Tests?\.(java|kt|cs|scala))$",
    re.I,
)

README_SECTIONS = {
    "installation": re.compile(r"^#{1,3}\s+.*(install|setup|getting started|quick\s*start)", re.I | re.M),
    "usage": re.compile(r"^#{1,3}\s+.*(usage|example|how to|run|running|api)", re.I | re.M),
    "testing": re.compile(r"^#{1,3}\s+.*(test|verification|check)", re.I | re.M),
}

IGNORED_LOWER = {name.lower() for name in IGNORED_DIRECTORIES}


def _is_ignored(path: str) -> bool:
    parts = [p.lower() for p in path.split("/") if p]
    return any(part in IGNORED_LOWER for part in parts[:-1])


def _is_test_file(path: str) -> bool:
    lower = path.lower()
    parts = lower.split("/")
    filename = parts[-1]
    if any(part in TEST_DIR_NAMES for part in parts[:-1]):
        return any(filename.endswith(ext) for ext in SOURCE_EXTENSIONS)
    return bool(TEST_FILE_PATTERN.search(path))


def _is_docker_file(filename: str) -> bool:
    return filename in DOCKER_FILES or filename.startswith("dockerfile.")


def _is_ci_file(path_lower: str, filename: str) -> bool:
    return (
        path_lower.startswith(".github/workflows/") and (path_lower.endswith(".yml") or path_lower.endswith(".yaml"))
        or path_lower.startswith(".circleci/")
        or path_lower.startswith(".buildkite/")
        or filename in CI_FILENAMES
    )


def detect_repository_types(
    tree: list[dict[str, Any]],
    stack: TechnologyStack | None = None,
    readme: str | None = None,
) -> list[str]:
    """Identify one or more repository archetypes from files and stack."""
    files = [
        item for item in tree
        if item.get("type", "blob") in {"blob", "file"}
        and item.get("path")
        and not _is_ignored(item["path"])
    ]
    paths = [item["path"].lower() for item in files]
    filenames = {path.split("/")[-1] for path in paths}
    top_dirs = {path.split("/")[0] for path in paths if "/" in path}

    langs = {lang.lower() for lang in (stack.languages if stack else [])}
    frameworks = {fw.lower() for fw in (stack.frameworks if stack else [])}

    has_frontend = bool(
        frameworks & {"react", "next.js", "nextjs", "vue", "vue.js", "nuxt", "angular", "svelte", "sveltekit", "astro", "vite"}
        or any(p.endswith((".tsx", ".jsx", ".vue", ".svelte")) for p in paths)
        or ({"frontend", "client", "web"} & top_dirs)
    )
    has_backend = bool(
        frameworks & {"fastapi", "flask", "django", "express", "nestjs", "nest.js", "spring", "spring boot", "gin", "fiber", "echo", "actix", "axum", "rails", "laravel", "asp.net"}
        or ({"backend", "server", "api"} & top_dirs)
        or any("routes/" in p or "controllers/" in p for p in paths)
    )
    has_python = "python" in langs or any(p.endswith(".py") for p in paths)
    has_python_pkg = bool({"pyproject.toml", "setup.py", "setup.cfg"} & filenames)
    has_go = "go" in langs or "go.mod" in filenames
    has_rust = "rust" in langs or "cargo.toml" in filenames
    has_java = "java" in langs or bool({"pom.xml", "build.gradle", "build.gradle.kts"} & filenames)
    has_cli = bool(
        any(p.startswith("cmd/") for p in paths)
        or "cli.py" in filenames
        or "__main__.py" in filenames
        or (readme and re.search(r"\b(cli|command[- ]line tool|command[- ]line interface)\b", readme, re.I))
    )
    has_docs_only = bool(paths) and all(p.endswith((".md", ".mdx", ".rst", ".txt", ".png", ".jpg", ".svg", ".yml", ".yaml", ".json")) for p in paths)

    types: list[str] = []
    if has_docs_only:
        return ["documentation"]
    if has_frontend and has_backend:
        types.append("full-stack application")
    elif has_frontend:
        types.append("frontend application")
    elif has_backend:
        types.append("backend application")

    if has_cli:
        types.append("CLI tool")
    if has_python and has_python_pkg and not has_backend and not has_frontend:
        types.append("Python library")
    elif (has_go or has_rust or has_java) and not has_backend and not has_frontend and not has_cli:
        lang_label = "Go" if has_go else ("Rust" if has_rust else "Java")
        types.append(f"{lang_label} library")
    elif not types and has_python:
        types.append("Python project")

    return types or ["generic"]


def _is_docker_relevant(repo_types: list[str], has_docker: bool) -> bool:
    if has_docker:
        return True
    service_types = {"backend application", "full-stack application"}
    return any(t in service_types for t in repo_types)


def calculate_health_score(
    tree: list[dict[str, Any]],
    readme: str | None,
    *,
    stack: TechnologyStack | None = None,
    code_graph: dict[str, Any] | None = None,
    is_partial: bool = False,
) -> RepositoryHealth:
    """Calculate context-aware repository health with explanations and severity."""
    filtered_tree = [
        item for item in tree
        if item.get("path") and not _is_ignored(item["path"])
    ]
    files = [item for item in filtered_tree if item.get("type", "blob") in {"blob", "file"}]
    dirs = [item for item in filtered_tree if item.get("type") == "tree"]

    repo_types = detect_repository_types(filtered_tree, stack=stack, readme=readme)
    primary_type = repo_types[0]

    # Collect repository signals
    has_root_gitignore = False
    has_any_gitignore = False
    has_license = False
    has_contributing = False
    has_security_md = False
    has_dependabot = False
    has_env_example = False
    committed_secrets: list[str] = []
    source_files: list[str] = []
    test_files: list[str] = []
    dep_files: list[str] = []
    lock_files: list[str] = []
    ci_files: list[str] = []
    docker_files: list[str] = []
    lint_files: list[str] = []
    source_dirs_found: set[str] = set()
    docs_files: list[str] = []
    large_files: list[tuple[str, int]] = []

    for item in dirs:
        dpath = item["path"].lower()
        name = dpath.split("/")[-1]
        if "/" not in dpath and name in SOURCE_DIRS:
            source_dirs_found.add(name)

    for item in files:
        path = item["path"]
        lower = path.lower()
        parts = lower.split("/")
        filename = parts[-1]
        size = int(item.get("size") or 0)

        if "/" in lower and parts[0] in SOURCE_DIRS:
            source_dirs_found.add(parts[0])

        if filename == ".gitignore":
            has_any_gitignore = True
            if "/" not in lower:
                has_root_gitignore = True
        if filename.startswith("license") or filename.startswith("copying"):
            has_license = True
        if filename in {"contributing.md", "contributing.rst"}:
            has_contributing = True
        if filename == "security.md":
            has_security_md = True
        if lower in {".github/dependabot.yml", ".github/dependabot.yaml", "renovate.json", ".github/renovate.json"}:
            has_dependabot = True
        if filename in {".env.example", ".env.sample", ".env.template"}:
            has_env_example = True
        if any(pattern.search(path) for pattern in SECRET_FILE_PATTERNS):
            committed_secrets.append(path)
        if lower.startswith("docs/") or (lower.endswith((".md", ".rst")) and filename != "readme.md"):
            docs_files.append(path)
        if filename in DEPENDENCY_FILES or filename.endswith(".csproj"):
            dep_files.append(path)
        if filename in LOCK_FILES:
            lock_files.append(path)
        if _is_ci_file(lower, filename):
            ci_files.append(path)
        if _is_docker_file(filename):
            docker_files.append(path)
        if filename in LINT_CONFIGS:
            lint_files.append(path)

        is_source = any(lower.endswith(ext) for ext in SOURCE_EXTENSIONS)
        if _is_test_file(path):
            test_files.append(path)
        elif is_source:
            source_files.append(path)
            if size > 100_000:
                large_files.append((path, size))

    docker_relevant = _is_docker_relevant(repo_types, bool(docker_files))
    is_docs_repo = primary_type == "documentation"

    findings: list[HealthFinding] = []
    explanations: dict[str, str] = {}

    def add_finding(
        category: str,
        severity: str,
        kind: str,
        message: str,
        explanation: str,
        recommendation: str,
        evidence: str | None = None,
        deduction: int = 0,
    ) -> None:
        findings.append(HealthFinding(
            category=category,
            severity=severity,
            kind=kind,
            message=message,
            explanation=explanation,
            recommendation=recommendation,
            evidence=evidence,
            deduction=deduction,
        ))

    # 1. Documentation (20 points)
    doc_score = 0
    doc_reasons: list[str] = []
    if readme and readme.strip():
        doc_score += 8
        doc_reasons.append("README present (+8)")
        length = len(readme.strip())
        if length >= 500:
            doc_score += 4
            doc_reasons.append("README has substantive length (+4)")
        else:
            add_finding(
                "documentation", "low", "issue",
                "README is brief.",
                f"README has {length} characters; shorter READMEs often omit setup or usage details.",
                "Expand README with project purpose, installation, usage, and verification instructions.",
                evidence=f"{length} chars",
                deduction=4,
            )
        sections_found = [name for name, pattern in README_SECTIONS.items() if pattern.search(readme)]
        if sections_found:
            pts = min(4, len(sections_found) * 2)
            doc_score += pts
            doc_reasons.append(f"README includes {', '.join(sections_found)} sections (+{pts})")
        else:
            add_finding(
                "documentation", "info", "recommendation",
                "README could be structured with setup and usage sections.",
                "No standard headings (Installation/Setup, Usage/Examples, Testing) were detected.",
                "Add clear Installation, Usage, and Testing headings to improve onboarding.",
                deduction=4,
            )
    else:
        add_finding(
            "documentation", "high", "issue",
            "Missing README.",
            "A README is the primary entry point explaining what a repository does and how to run it.",
            "Add a README.md covering overview, setup, usage, and tests.",
            deduction=16,
        )

    if has_license:
        doc_score += 2
        doc_reasons.append("LICENSE file present (+2)")
    else:
        add_finding(
            "documentation", "info", "recommendation",
            "No LICENSE file detected.",
            "Without a license file, reuse and contribution terms are ambiguous.",
            "Add a LICENSE file matching your intended open-source or proprietary terms.",
            deduction=2,
        )

    if docs_files or has_contributing:
        doc_score += 2
        doc_reasons.append("Additional docs/contributing guides present (+2)")
    elif not is_partial:
        add_finding(
            "documentation", "info", "recommendation",
            "No supplementary docs/ or CONTRIBUTING.md found.",
            "Optional for small projects, helpful for growing repositories.",
            "Consider adding docs/ or CONTRIBUTING.md if multiple contributors work on the repo.",
            deduction=2,
        )
    doc_score = min(20, doc_score)
    explanations["documentation"] = "; ".join(doc_reasons) or "No README or documentation files detected."

    # 2. Organization, Maintainability & Security (30 points)
    org_score = 0
    org_reasons: list[str] = []

    if has_root_gitignore or has_any_gitignore:
        org_score += 10
        org_reasons.append(".gitignore present (+10)")
    elif not is_partial:
        add_finding(
            "organization", "medium", "issue",
            "Missing .gitignore file.",
            "Without .gitignore, build artifacts, caches, and local secrets are easily committed.",
            "Add a .gitignore appropriate for the repository's languages and tools.",
            deduction=10,
        )

    # Context-aware layout evaluation: NEVER penalize projects simply for lacking src/ or app/
    max_depth = max((item["path"].count("/") for item in files), default=0)
    flat_small_project = len(source_files) <= 10 and max_depth <= 1
    well_structured = bool(source_dirs_found) or flat_small_project or is_docs_repo or (len(source_files) > 0 and max_depth >= 1)
    if well_structured:
        org_score += 10
        if source_dirs_found:
            org_reasons.append(f"Organized directories ({', '.join(sorted(source_dirs_found)[:4])}) (+10)")
        elif flat_small_project:
            org_reasons.append("Compact layout suits project size; src/ directory not required (+10)")
        else:
            org_reasons.append("Structured multi-directory layout (+10)")
    else:
        add_finding(
            "organization", "low", "recommendation",
            "Many source files live at the repository root.",
            f"Found {len(source_files)} source files with minimal directory grouping. Standard layouts like src/ or app/ are optional, but grouping related modules helps navigation.",
            "Group related modules into logical directories by feature or layer.",
            evidence=f"{len(source_files)} source files",
            deduction=10,
        )

    # Maintainability / lint / typecheck tooling (5 pts)
    if lint_files or is_docs_repo:
        org_score += 5
        org_reasons.append(
            f"Code quality config detected ({', '.join(f.split('/')[-1] for f in lint_files[:3])}) (+5)"
            if lint_files else "Documentation repo does not require linter config (+5)"
        )
    else:
        add_finding(
            "organization", "info", "recommendation",
            "No linter, formatter, or type-checker configuration detected.",
            "Automated lint/type checks catch bugs and style drift early.",
            "Add a tool suited to your stack (e.g., Ruff/mypy, ESLint/TypeScript, golangci-lint, Clippy).",
            deduction=5,
        )

    # Security hygiene (5 pts)
    security_pts = 5
    if committed_secrets:
        deduction = min(5, 5)
        security_pts -= deduction
        add_finding(
            "organization", "critical", "issue",
            f"Potential secret or environment file committed ({len(committed_secrets)} file(s)).",
            "Committed .env files, private keys, or credential JSON files can expose secrets in Git history.",
            "Remove sensitive files from Git tracking, rotate exposed credentials, and add patterns to .gitignore.",
            evidence=", ".join(committed_secrets[:5]),
            deduction=deduction,
        )
    else:
        org_reasons.append("No committed secret/env files detected (+5)")
    if not has_env_example and any(".env" in f.lower() for f in committed_secrets):
        add_finding(
            "organization", "low", "recommendation",
            "Add an .env.example template instead of committing .env.",
            "A committed template documents required environment variables safely.",
            "Commit .env.example with placeholder values only.",
        )
    if not has_security_md:
        add_finding(
            "organization", "info", "recommendation",
            "No SECURITY.md vulnerability reporting policy found.",
            "Optional; useful for public repositories to document responsible disclosure.",
            "Consider adding SECURITY.md if accepting external reports.",
        )
    if large_files:
        add_finding(
            "organization", "medium", "issue",
            f"{len(large_files)} oversized source file(s) (>100KB) detected.",
            "Very large source files are harder to review, maintain, and index accurately.",
            "Consider splitting large modules or moving generated assets out of source directories.",
            evidence=", ".join(f"{path} ({size // 1024}KB)" for path, size in large_files[:3]),
        )

    # Complexity insights from code graph when available
    if code_graph:
        complex_items = [
            item for item in (code_graph.get("complexity") or [])
            if int(item.get("branches") or 0) >= 15
        ]
        if complex_items:
            add_finding(
                "organization", "medium", "issue",
                f"{len(complex_items)} high-complexity function(s) detected (>=15 branches).",
                "Functions with high cyclomatic branching are harder to reason about and thoroughly test.",
                "Refactor deeply nested logic into smaller, well-named helper functions with unit tests.",
                evidence=", ".join(f"{item['file']}:{item['line']} {item['symbol']} ({item['branches']} branches)" for item in complex_items[:3]),
            )

    org_score = max(0, min(30, org_score + security_pts))
    explanations["organization"] = "; ".join(org_reasons)

    # 3. Testing (20 points)
    test_score = 0
    test_reasons: list[str] = []
    if is_docs_repo:
        test_score = 20
        test_reasons.append("Documentation repository: automated code tests not required (+20)")
    elif test_files:
        test_score += 15
        ratio = len(test_files) / max(1, len(source_files))
        test_reasons.append(f"{len(test_files)} test file(s) detected (+15)")
        if ratio >= 0.1 or len(test_files) >= 3:
            test_score += 5
            test_reasons.append(f"Solid test presence ({len(test_files)} test vs {len(source_files)} source files) (+5)")
        else:
            add_finding(
                "testing", "low", "recommendation",
                "Limited test suite relative to source size.",
                f"Detected {len(test_files)} test file(s) for {len(source_files)} source file(s).",
                "Add focused unit and integration tests for critical workflows and edge cases.",
                evidence=f"{len(test_files)} tests / {len(source_files)} sources",
                deduction=5,
            )
    elif not is_partial:
        add_finding(
            "testing", "high", "issue",
            "No automated tests detected.",
            "No test files matching standard conventions were found in the repository.",
            "Add unit or integration tests covering core logic, error paths, and public interfaces.",
            deduction=20,
        )
    else:
        test_score = 10
        test_reasons.append("Partial tree analyzed; test detection may be incomplete (+10)")
        add_finding(
            "testing", "info", "recommendation",
            "No tests seen within the analyzed tree slice.",
            "The repository exceeded the file analysis limit, so tests may exist outside the sampled tree.",
            "Verify test coverage directly in the repository or increase MAX_FILES.",
        )

    if code_graph and (code_graph.get("coverage") or []):
        cov = code_graph["coverage"][0]
        pct = cov.get("line_rate")
        if pct is not None:
            test_reasons.append(f"Reported line coverage: {pct}%")

    test_score = min(20, test_score)
    explanations["testing"] = "; ".join(test_reasons) or "No automated tests detected."

    # 4. Dependencies (10 points)
    dep_score = 0
    dep_reasons: list[str] = []
    if is_docs_repo:
        dep_score = 10
        dep_reasons.append("Documentation repository: package manager optional (+10)")
    elif dep_files:
        dep_score += 7
        dep_reasons.append(f"Dependency manifest found ({', '.join(f.split('/')[-1] for f in dep_files[:3])}) (+7)")
        if lock_files or has_dependabot:
            dep_score += 3
            parts_note = []
            if lock_files:
                parts_note.append("lockfile")
            if has_dependabot:
                parts_note.append("dependency updates")
            dep_reasons.append(f"Reproducibility/maintenance via {' & '.join(parts_note)} (+3)")
        else:
            add_finding(
                "dependencies", "info", "recommendation",
                "No lockfile or automated dependency-update config found.",
                "Lockfiles ensure reproducible builds; Dependabot/Renovate helps keep dependencies patched.",
                "Commit a lockfile where appropriate or enable Dependabot/Renovate.",
                deduction=3,
            )
    elif not is_partial:
        add_finding(
            "dependencies", "medium", "issue",
            "No dependency manifest found.",
            "No package manager file (e.g., package.json, pyproject.toml, requirements.txt, go.mod, Cargo.toml) was detected.",
            "Use a standard dependency manifest to declare and pin project dependencies.",
            deduction=10,
        )
    dep_score = min(10, dep_score)
    explanations["dependencies"] = "; ".join(dep_reasons) or "No dependency manifest detected."

    # 5. CI/CD & Containers (20 points) — Docker is optional when irrelevant
    cicd_score = 0
    cicd_reasons: list[str] = []
    if ci_files:
        pts = 20 if not docker_relevant else 12
        cicd_score += pts
        cicd_reasons.append(f"CI/CD pipeline found ({', '.join(f.split('/')[-1] for f in ci_files[:2])}) (+{pts})")
    elif not is_partial:
        deduction = 12 if docker_relevant else 20
        add_finding(
            "ci_cd", "medium", "issue",
            "No CI/CD pipeline detected.",
            "Automated CI catches regressions, lint errors, and broken builds on every pull request.",
            "Add a CI workflow (e.g., GitHub Actions) to run linting, type checks, and tests.",
            deduction=deduction,
        )

    if docker_relevant:
        if docker_files:
            cicd_score += 8
            cicd_reasons.append(f"Container config found ({', '.join(f.split('/')[-1] for f in docker_files[:2])}) (+8)")
        else:
            add_finding(
                "ci_cd", "info", "recommendation",
                "No Dockerfile or container configuration found.",
                f"Detected {primary_type}; containerization helps ensure consistent deployments but is optional.",
                "Consider adding a Dockerfile or docker-compose.yml if deploying as a containerized service.",
                deduction=8,
            )
    else:
        cicd_reasons.append(f"Docker treated as optional for {primary_type}")

    cicd_score = min(20, cicd_score)
    explanations["ci_cd"] = "; ".join(cicd_reasons) or "No CI/CD configuration detected."

    if is_partial:
        add_finding(
            "organization", "info", "recommendation",
            "Health analysis is based on a partial repository tree.",
            "The repository exceeded the tree fetch limit; missing-file deductions may not reflect the full repo.",
            "Keep this context in mind when reviewing missing file warnings.",
        )

    score = max(0, min(100, doc_score + org_score + test_score + dep_score + cicd_score))
    if score >= 90:
        grade = "A+"
    elif score >= 80:
        grade = "A"
    elif score >= 70:
        grade = "B"
    elif score >= 60:
        grade = "C"
    elif score >= 50:
        grade = "D"
    else:
        grade = "F"

    severity_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
    findings.sort(key=lambda f: (0 if f.kind == "issue" else 1, severity_rank.get(f.severity, 5)))

    issues = [f.message for f in findings if f.kind == "issue"]
    recommendations = [f.recommendation for f in findings if f.kind == "issue"]
    optional_recommendations = [f.recommendation for f in findings if f.kind == "recommendation"]

    return RepositoryHealth(
        score=score,
        grade=grade,
        categories=HealthCategoryBreakdown(
            documentation=doc_score,
            organization=org_score,
            testing=test_score,
            dependencies=dep_score,
            ci_cd=cicd_score,
        ),
        issues=issues,
        recommendations=recommendations,
        repository_type=primary_type,
        repository_types=repo_types,
        category_max={
            "documentation": 20,
            "organization": 30,
            "testing": 20,
            "dependencies": 10,
            "ci_cd": 20,
        },
        score_explanations=explanations,
        findings=findings,
        optional_recommendations=optional_recommendations,
        is_partial_analysis=is_partial,
    )
