from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ArtifactRequest(BaseModel):
    repository_url: str = Field(min_length=1, max_length=2048)
    kind: Literal["review", "tests", "refactor", "documentation"]
    file_path: str = Field(min_length=1, max_length=500)
    instruction: str = Field(default="", max_length=2000)
    test_framework: Literal["pytest", "vitest", "jest"] = "pytest"


class ReviewFinding(BaseModel):
    severity: Literal["low", "medium", "high", "critical"]
    line: int = Field(ge=1)
    evidence: str = Field(min_length=1, max_length=500)
    explanation: str
    suggestion: str
    category: str = "quality"

    @field_validator("severity", mode="before")
    @classmethod
    def _normalize_severity(cls, value):
        return value.strip().lower() if isinstance(value, str) else value


class GeneratedArtifact(BaseModel):
    explanation: str
    content: str = ""
    findings: list[ReviewFinding] = Field(default_factory=list)


class ArtifactResponse(BaseModel):
    kind: str
    file_path: str
    explanation: str
    content: str
    diff: str | None = None
    target_path: str | None = None
    findings: list[ReviewFinding] = Field(default_factory=list)
    finding_type: Literal["ai_suggestion"] = "ai_suggestion"
