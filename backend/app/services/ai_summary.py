import json
from typing import Any, Tuple
import logging

from app.core.config import GEMINI_API_KEY, LLM_PROVIDER, OPENAI_API_KEY
from app.services.llm import generate_text
from app.models.repository import TechnologyStack

logger = logging.getLogger(__name__)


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
        # Limit tree size to prevent token limits
        safe_tree = tree[:200]
        tree_paths = [node.get("path") for node in safe_tree if node.get("path")]

        prompt = f"""
You are an expert software architect. Analyze the provided repository metadata.
You must return a valid JSON object with EXACTLY two string fields:
1. "summary": A 1-2 paragraph professional executive summary of the architecture and project.
2. "mermaid": A valid Mermaid.js graph string (e.g. starting with "graph TD") illustrating the architecture. Focus on directories, key components, and data flow based on the tech stack. DO NOT wrap the mermaid string in markdown code blocks inside the JSON string value. Just the raw mermaid syntax.

Repository Name: {name}
Description: {description or "None provided"}
Technology Stack: {json.dumps(stack.dict(), indent=2)}

Top Files/Directories:
{chr(10).join(tree_paths)}

README Snippet:
{(readme or "")[:1500]}

Static source relationships (partial, imports and calls):
{json.dumps(code_graph.get("edges", [])[:100])}
Observed route decorators: {json.dumps(code_graph.get("routes", [])[:50])}
Observed model classes: {json.dumps(code_graph.get("models", [])[:50])}

Base the diagram on observed source relationships. Label inferred relationships as inferred.
"""
        response_text = await generate_text(prompt, json_mode=True)
        data = json.loads(response_text)
        return data.get("summary"), data.get("mermaid")
    except Exception as e:
        logger.exception("Error generating repository insights")
        return None, None
