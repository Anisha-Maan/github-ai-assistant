const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ||
  "http://127.0.0.1:8000";


export interface RepositoryInfo {
  owner: string;
  name: string;
  description: string | null;
  stars: number;
  forks: number;
  language: string | null;
  default_branch: string;
  url: string;
}


export interface TechnologyStack {
  languages: string[];
  frameworks: string[];
  libraries: string[];
  tools: string[];
  databases: string[];
}


export interface RepositoryStatistics {
  total_files: number;
  total_directories: number;
  languages: Record<string, number>;
}


export interface FileTreeNode {
  name: string;
  path: string;
  type: "file" | "directory";
  children: FileTreeNode[];
}


export interface HealthCategoryBreakdown {
  documentation: number;
  organization: number;
  testing: number;
  dependencies: number;
  ci_cd: number;
}


export interface RepositoryHealth {
  score: number;
  grade: string;
  categories: HealthCategoryBreakdown;
  issues: string[];
  recommendations: string[];
}


export interface RepositoryAnalysis {
  status: string;
  warning?: string | null;
  analyzed_files?: number | null;
  total_files?: number | null;
  repository: RepositoryInfo;
  readme: string | null;
  ai_summary: string | null;
  ai_architecture: string | null;
  technology_stack: TechnologyStack;
  health: RepositoryHealth;
  statistics: RepositoryStatistics;
  file_tree: FileTreeNode[];
}


export async function analyzeRepository(
  repositoryUrl: string
): Promise<RepositoryAnalysis> {

  const response = await fetch(
    `${API_BASE_URL}/repository/analyze`,
    {
      method: "POST",

      headers: {
        "Content-Type": "application/json",
      },

      body: JSON.stringify({
        repository_url: repositoryUrl,
      }),
    }
  );


  const data = await response.json();


  if (!response.ok) {
    if (data?.error?.message) {
      throw new Error(data.error.message);
    }
    throw new Error(
      data?.detail ||
      "Failed to analyze repository."
    );
  }

  return data;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

export interface ChatResponse {
  answer: string;
  cited_files: string[];
}

export async function sendChatMessage(
  repositoryUrl: string,
  query: string,
  history: ChatMessage[]
): Promise<ChatResponse> {
  const response = await fetch(
    `${API_BASE_URL}/repository/chat`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        repository_url: repositoryUrl,
        query,
        history,
      }),
    }
  );

  const data = await response.json();

  if (!response.ok) {
    throw new Error(data?.detail || "Failed to get chat response.");
  }

  return data;
}