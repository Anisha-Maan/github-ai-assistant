import json
import logging
import re
from typing import Any, Tuple

from app.core.config import GEMINI_API_KEY, LLM_PROVIDER, OPENAI_API_KEY
from app.models.repository import TechnologyStack
from app.services.llm import generate_text

logger = logging.getLogger(__name__)

_MERMAID_HEADERS = re.compile(
    r"^\s*(flowchart|graph|sequenceDiagram|classDiagram|stateDiagram|stateDiagram-v2|erDiagram)\b",
    re.I,
)


def _clean_mermaid(value: str | None) -> str | None:
    if not value or not value.strip():
        return None
    cleaned = value.strip()
    fence = re.match(r"^```(?:mermaid)?\s*(.*?)\s*```$", cleaned, re.S | re.I)
    if fence:
        cleaned = fence.group(1).strip()
    if not _MERMAID_HEADERS.match(cleaned):
        return None
    return cleaned


async def generate_ai_insights(
    name: str,
    description: str | None,
    readme: str | None,
    tree: list[dict[str, Any]],
    stack: TechnologyStack,
    code_graph: dict[str, Any],
) -> Tuple[str | None, str | None]:
    if (LLM_PROVIDER == "openai" and not OPENAI_API_KEY) or (LLM_PROVIDER != "openai" and not GEMINI_API_KEY):
        return None, None

    try:
        safe_tree = tree[:200]
        tree_paths = [node.get("path") for node in safe_tree if node.get("path")]

        prompt = f"""
You are an expert software architect. Analyze the provided repository metadata and static code graph.
You must return a valid JSON object with EXACTLY two string fields:
1. "summary": A 1-2 paragraph executive summary covering major modules, dependencies, execution flow, and how components communicate based only on the evidence below.
2. "mermaid": A valid Mermaid.js graph string (starting with "flowchart TD" or "graph TD") illustrating the architecture derived from the observed relationships. Quote node labels containing parentheses or brackets. DO NOT wrap the mermaid string in markdown code fences.

Repository Name: {name}
Description: {description or "None provided"}
Technology Stack: {json.dumps(stack.model_dump(), indent=2)}

Top Files/Directories:
{chr(10).join(tree_paths)}

README Snippet:
{(readme or "")[:1500]}

Static source relationships (partial, imports/calls/http):
{json.dumps(code_graph.get("edges", [])[:120])}
Observed route decorators: {json.dumps(code_graph.get("routes", [])[:50])}
Observed model classes: {json.dumps(code_graph.get("models", [])[:50])}

Base the diagram on observed source relationships. Label inferred relationships as inferred. Do not invent modules not listed above.
"""
        response_text = await generate_text(prompt, json_mode=True)
        cleaned = response_text.strip()
        fence = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, re.S | re.I)
        if fence:
            cleaned = fence.group(1).strip()
        data = json.loads(cleaned)
        summary = data.get("summary")
        mermaid = _clean_mermaid(data.get("mermaid"))
        return (summary.strip() if isinstance(summary, str) and summary.strip() else None), mermaid
    except Exception:
        logger.exception("Error generating repository insights")
        return None, None
