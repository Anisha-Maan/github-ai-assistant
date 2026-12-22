"""Small intent router for focused repository analysis prompts."""
import re

WORKFLOWS = {
    "bug_review": ("Bug review", "Look for concrete correctness defects, security flaws, and performance problems in the retrieved code. Assign severity (Critical, High, Medium, Low), cite exact file paths and lines, explain triggering conditions, and propose actionable fixes. Label hypotheses as unverified."),
    "architecture": ("Architecture analysis", "Explain major modules, dependencies, execution flow, and component communication across the retrieved files. Distinguish direct code evidence from inferred relationships."),
    "pull_request": ("Pull request review", "Focus on regressions, breaking changes, missing tests, and security concerns in the evidenced code and changes. Prioritize actionable findings by severity."),
    "change_impact": ("Change impact analysis", "Identify dependent functions, classes, modules, and APIs affected by modifying the target component. Provide concrete repository evidence for every claimed dependency."),
    "documentation": ("Technical documentation", "Draft concise technical documentation based only on retrieved implementations, with file and symbol references."),
    "test_design": ("Test design", "Suggest focused unit tests for the evidenced functions, including inputs, expected outcomes, and edge cases. Do not claim tests exist."),
    "technical_debt": ("Technical debt analysis", "Identify maintainability problems visible in the evidence. Explain their cost and propose specific improvements. Label suggestions as suggestions."),
    "dependencies": ("Dependency explanation", "Explain the observed imports and dependencies, their roles, and the connections visible in the supplied files."),
    "explanation": ("Code explanation", "Explain the relevant implementation in clear steps, naming the source symbols and their observed relationships."),
}


def route_workflow(question: str) -> tuple[str, str]:
    text = question.lower()
    if any(word in text for word in ("pull request", "pr review", "diff review", "breaking change")):
        key = "pull_request"
    elif any(word in text for word in ("impact", "what breaks", "dependents", "callers of", "who calls", "affected by")):
        key = "change_impact"
    elif any(word in text for word in ("bug", "buggy", "defect", "vulnerability", "security", "code review", "review this")):
        key = "bug_review"
    elif any(word in text for word in ("technical debt", "maintainability", "code quality", "refactor")):
        key = "technical_debt"
    elif any(word in text for word in ("dependency", "dependencies", "technology stack")):
        key = "dependencies"
    elif any(word in text for word in ("architecture", "request flow", "request lifecycle", "how components")):
        key = "architecture"
    elif re.search(r"\b(documentation|api docs|write docs|generate docs|document the|document this)\b", text):
        key = "documentation"
    elif any(word in text for word in ("unit test", "test cases", "suggest tests", "write tests")):
        key = "test_design"
    else:
        key = "explanation"
    return key, WORKFLOWS[key][1]
