"""Small intent router for focused repository analysis prompts."""

WORKFLOWS = {
    "bug_review": ("Bug review", "Look for concrete correctness defects in the retrieved code. Explain triggering conditions and impact; label hypotheses as unverified."),
    "architecture": ("Architecture analysis", "Explain components and data flow across the retrieved files. Distinguish direct code evidence from inferred relationships."),
    "documentation": ("Technical documentation", "Draft concise technical documentation based only on retrieved implementations, with file and symbol references."),
    "test_design": ("Test design", "Suggest focused unit tests for the evidenced functions, including inputs, expected outcomes, and edge cases. Do not claim tests exist."),
    "technical_debt": ("Technical debt analysis", "Identify maintainability problems visible in the evidence. Explain their cost and propose specific improvements. Label suggestions as suggestions."),
    "dependencies": ("Dependency explanation", "Explain the observed imports and dependencies, their roles, and the connections visible in the supplied files."),
    "explanation": ("Code explanation", "Explain the relevant implementation in clear steps, naming the source symbols and their observed relationships."),
}


def route_workflow(question: str) -> tuple[str, str]:
    text = question.lower()
    if any(word in text for word in ("technical debt", "maintainability", "code quality", "refactor")):
        key = "technical_debt"
    elif any(word in text for word in ("dependency", "dependencies", "technology stack")):
        key = "dependencies"
    elif any(word in text for word in ("bug", "buggy", "defect", "code review", "review this")):
        key = "bug_review"
    elif any(word in text for word in ("architecture", "request flow", "request lifecycle", "interact", "relationship")):
        key = "architecture"
    elif any(word in text for word in ("document", "documentation", "api docs")):
        key = "documentation"
    elif any(word in text for word in ("unit test", "test cases", "suggest tests", "write tests")):
        key = "test_design"
    else:
        key = "explanation"
    return key, WORKFLOWS[key][1]
