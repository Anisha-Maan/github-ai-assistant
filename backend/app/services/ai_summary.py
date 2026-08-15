import json
from typing import Any, Tuple
import google.generativeai as genai

from app.core.config import GEMINI_API_KEY
from app.models.repository import TechnologyStack

def generate_ai_insights(
    name: str,
    description: str | None,
    readme: str | None,
    tree: list[dict[str, Any]],
    stack: TechnologyStack,
) -> Tuple[str | None, str | None]:
    if not GEMINI_API_KEY:
        return None, None

    try:
        genai.configure(api_key=GEMINI_API_KEY)
        model = genai.GenerativeModel('gemini-1.5-flash')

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
"""
        response = model.generate_content(
            prompt,
            generation_config={"response_mime_type": "application/json"}
        )
        data = json.loads(response.text)
        return data.get("summary"), data.get("mermaid")
    except Exception as e:
        print(f"Error generating AI insights: {e}")
        return None, None
