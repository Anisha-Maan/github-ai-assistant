from typing import List, Optional

from pydantic import BaseModel


class RepositoryInfo(BaseModel):
    owner: str
    name: str
    description: Optional[str] = None
    stars: int = 0
    forks: int = 0
    language: Optional[str] = None
    default_branch: str
    url: str


class TechnologyStack(BaseModel):
    languages: List[str] = []
    frameworks: List[str] = []
    libraries: List[str] = []
    tools: List[str] = []
    databases: List[str] = []


class TechnologyMentions(BaseModel):
    languages: List[str] = []
    frameworks: List[str] = []
    libraries: List[str] = []
    tools: List[str] = []
    databases: List[str] = []


class RepositoryStatistics(BaseModel):
    total_files: int
    total_directories: int
    languages: dict[str, int]


class HealthCategoryBreakdown(BaseModel):
    documentation: int
    organization: int
    testing: int
    dependencies: int
    ci_cd: int


class RepositoryHealth(BaseModel):
    score: int
    grade: str
    categories: HealthCategoryBreakdown
    issues: List[str]
    recommendations: List[str]


class FileTreeNode(BaseModel):
    name: str
    path: str
    type: str
    children: List["FileTreeNode"] = []


class RepositoryAnalysisResponse(BaseModel):
    status: str
    warning: Optional[str] = None
    analyzed_files: Optional[int] = None
    total_files: Optional[int] = None

    repository: RepositoryInfo

    readme: Optional[str] = None

    technology_stack: TechnologyStack

    readme_mentions: TechnologyMentions
    
    ai_summary: str | None = None
    ai_architecture: str | None = None
    
    health: RepositoryHealth

    statistics: RepositoryStatistics

    file_tree: List[FileTreeNode]
    indexing: dict[str, int | str] = {}
    code_graph: dict[str, list] = {}


class ErrorDetail(BaseModel):
    code: str
    message: str
    suggestion: Optional[str] = None


class RepositoryErrorResponse(BaseModel):
    status: str
    error: ErrorDetail
