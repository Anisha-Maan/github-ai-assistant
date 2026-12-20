from pydantic import BaseModel, Field
from typing import List, Literal

class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str

class ChatRequest(BaseModel):
    repository_url: str = Field(min_length=1, max_length=2048)
    query: str = Field(min_length=1, max_length=4000)
    history: List[ChatMessage] = Field(default_factory=list, max_length=30)

class ChatResponse(BaseModel):
    answer: str
    cited_files: List[str]
    citations: List[dict[str, str | int | float]] = Field(default_factory=list)
    citation_check: dict[str, int] = Field(default_factory=dict)
    agent_steps: list[dict[str, str]] = Field(default_factory=list)


class SearchRequest(BaseModel):
    repository_url: str = Field(min_length=1, max_length=2048)
    query: str = Field(min_length=2, max_length=1000)
    top_k: int = Field(default=10, ge=1, le=30)
    file_path: str | None = None
    language: str | None = None
    chunk_type: Literal["symbol", "module"] | None = None
