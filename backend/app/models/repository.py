from typing import Any, List, Optional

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


class HealthFinding(BaseModel):
    category: str
    severity: str  # critical, high, medium, low, info
    kind: str  # issue or recommendation
    message: str
    explanation: str
    recommendation: str
    evidence: Optional[str] = None
    deduction: int = 0


class RepositoryHealth(BaseModel):
    score: int
    grade: str
    categories: HealthCategoryBreakdown
    issues: List[str]
    recommendations: List[str]
    repository_type: str = "generic"
    repository_types: List[str] = []
    category_max: dict[str, int] = {
        "documentation": 20,
        "organization": 30,
        "testing": 20,
        "dependencies": 10,
        "ci_cd": 20,
    }
    score_explanations: dict[str, str] = {}
    findings: List[HealthFinding] = []
    optional_recommendations: List[str] = []
    is_partial_analysis: bool = False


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
    indexing: dict[str, Any] = {}
    code_graph: dict[str, list] = {}


class ErrorDetail(BaseModel):
    code: str
    message: str
    suggestion: Optional[str] = None


class RepositoryErrorResponse(BaseModel):
    status: str
    error: ErrorDetail
