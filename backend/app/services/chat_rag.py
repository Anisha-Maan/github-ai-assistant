import json
import google.generativeai as genai
from typing import List, Tuple
from app.core.config import GEMINI_API_KEY
from app.models.chat import ChatMessage
from app.services.github_client import GitHubClient

def generate_chat_response(
    repo_url: str,
    query: str,
    history: List[ChatMessage],
    github_client: GitHubClient,
    owner: str,
    repo: str
) -> Tuple[str, List[str]]:
    if not GEMINI_API_KEY:
        return "AI features are not configured (Missing API Key).", []

    genai.configure(api_key=GEMINI_API_KEY)
    model = genai.GenerativeModel('gemini-1.5-flash')

    # Step 1: Extract Search Keywords
    keyword_prompt = f"""
Given the following user question about a codebase, extract 1 to 3 search keywords that would be useful to search the GitHub repository for relevant files.
User Question: {query}
Return ONLY a valid JSON array of strings. Example: ["auth", "login"]
"""
    try:
        keyword_resp = model.generate_content(
            keyword_prompt,
            generation_config={"response_mime_type": "application/json"}
        )
        keywords = json.loads(keyword_resp.text)
    except Exception as e:
        print(f"Error extracting keywords: {e}")
        keywords = []

    # Step 2: GitHub Search & Fetch Context
    cited_files = []
    context_text = ""
    
    if keywords:
        search_query = " ".join(keywords) + f" repo:{owner}/{repo}"
        try:
            # We construct a simple search request
            # Note: GitHub Search API has a secondary rate limit, so we keep it simple
            headers = github_client.headers
            search_url = f"https://api.github.com/search/code?q={search_query}&per_page=3"
            
            import httpx
            with httpx.Client() as client:
                res = client.get(search_url, headers=headers)
                if res.status_code == 200:
                    items = res.json().get("items", [])
                    for item in items:
                        path = item.get("path")
                        if path:
                            # Fetch file content
                            content_res = client.get(
                                f"https://api.github.com/repos/{owner}/{repo}/contents/{path}",
                                headers=headers
                            )
                            if content_res.status_code == 200:
                                import base64
                                file_data = content_res.json()
                                if file_data.get("encoding") == "base64":
                                    content = base64.b64decode(file_data["content"]).decode('utf-8', errors='ignore')
                                    cited_files.append(path)
                                    context_text += f"\n--- File: {path} ---\n{content[:2000]}\n"
        except Exception as e:
            print(f"Error during GitHub search: {e}")

    # Step 3: Generate Answer
    formatted_history = ""
    for msg in history[-5:]: # Keep last 5 messages for context
        formatted_history += f"{msg.role.upper()}: {msg.content}\n"

    final_prompt = f"""
You are an expert developer assistant helping a user understand their GitHub repository ({owner}/{repo}).
Answer the user's question based on the conversation history and the fetched file context.
If the context is insufficient, rely on your general knowledge but clearly state that you couldn't find the specific files.

Context Files:
{context_text if context_text else "No specific files retrieved."}

Conversation History:
{formatted_history}

User Question: {query}
"""
    
    try:
        answer_resp = model.generate_content(final_prompt)
        return answer_resp.text.strip(), cited_files
    except Exception as e:
        print(f"Error generating chat answer: {e}")
        return "I'm sorry, I encountered an error while generating the answer.", cited_files
