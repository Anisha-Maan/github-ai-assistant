from pydantic import BaseModel
from typing import List, Dict

class ChatMessage(BaseModel):
    role: str # "user" or "assistant"
    content: str

class ChatRequest(BaseModel):
    repository_url: str
    query: str
    history: List[ChatMessage]

class ChatResponse(BaseModel):
    answer: str
    cited_files: List[str]
