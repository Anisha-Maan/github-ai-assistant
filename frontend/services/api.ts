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
  indexing: { status: string; indexed_files: number; indexed_chunks: number; updated_files?: number; job_id?: string };
  code_graph: {
    nodes: string[];
    edges: Array<{ source: string; target: string; kind: string; detail: string }>;
    routes: Array<{ file: string; line: number; symbol: string; method: string; route: string }>;
    models: Array<{ file: string; line: number; symbol: string }>;
    complexity?: Array<{ file: string; symbol: string; line: number; lines: number; complexity: number }>;
    database?: Array<{ file: string; line: number; call: string }>;
    symbols?: Array<{ file: string; name: string; kind: string; line: number; end_line: number; branches: number }>;
    symbol_calls?: Array<{ source_file: string; source_symbol: string; target_file: string; target_symbol: string; line: number }>;
    data_flow?: Array<{ file: string; scope: string; target: string; inputs: string[]; line: number }>;
    coverage?: Array<{ file: string; percent: number }>;
  };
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
  citation_check?: { valid: number; invalid: number };
  agent_steps?: Array<{ tool: string; status: string }>;
  citations: Array<{ path: string; symbol: string; start_line: number; end_line: number; language: string; score: number }>;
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

export interface SearchResult {
  text: string;
  path: string;
  symbol: string;
  start_line: number;
  end_line: number;
  language: string;
  score: number;
}

export async function searchRepository(repositoryUrl: string, query: string, language?: string): Promise<SearchResult[]> {
  const response = await fetch(`${API_BASE_URL}/repository/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ repository_url: repositoryUrl, query, language: language || undefined }),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data?.detail || "Semantic search failed.");
  return data.results;
}

export type ArtifactKind = "review" | "tests" | "refactor" | "documentation";
export interface ArtifactResult {
  kind: ArtifactKind;
  file_path: string;
  explanation: string;
  content: string;
  diff: string | null;
  target_path: string | null;
  finding_type: "ai_suggestion";
  findings: Array<{ severity: "low" | "medium" | "high"; line: number; evidence: string; explanation: string; suggestion: string }>;
}

export async function generateArtifact(request: {
  repository_url: string; kind: ArtifactKind; file_path: string;
  instruction: string; test_framework: "pytest" | "vitest" | "jest";
}): Promise<ArtifactResult> {
  const response = await fetch(`${API_BASE_URL}/repository/artifacts`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(request),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Artifact generation failed.");
  return data;
}

export interface ChangeReport {
  status: "not_indexed" | "current" | "updates_available";
  base?: string;
  head?: string;
  files: Array<{ path: string; status: string; previous_path: string | null }>;
  commits: Array<{ sha: string; message: string }>;
  affected_modules: string[];
  comparison_may_be_truncated?: boolean;
}

export async function getChanges(repositoryUrl: string): Promise<ChangeReport> {
  const response = await fetch(`${API_BASE_URL}/repository/changes?repository_url=${encodeURIComponent(repositoryUrl)}`);
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || "Could not compare revisions.");
  return data;
}

export async function getImpact(repositoryUrl: string, file: string, symbol: string): Promise<Array<{ file: string; symbol: string; line: number; depth: number }>> {
  const params = new URLSearchParams({ repository_url: repositoryUrl, file_path: file, symbol });
  const response = await fetch(`${API_BASE_URL}/repository/impact?${params}`);
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || "Impact analysis failed.");
  return data.impacted;
}

export interface EvaluationRun {
  timestamp: string;
  mode: "vector" | "hybrid";
  embedding_model: string;
  rerank_enabled: boolean;
  questions: number;
  k: number;
  corpus_files: number;
  precision_at_k: number;
  recall_at_k: number;
  mrr_at_k: number;
  mean_latency_seconds: number;
}

export interface AnswerEvaluation {
  timestamp: string;
  provider: string;
  model: string;
  answers: number;
  citation_accuracy: number | null;
  faithfulness: number | null;
  hallucination_rate: number | null;
  answer_relevance: number | null;
  mean_latency_seconds: number | null;
  mean_input_tokens: number | null;
  mean_output_tokens: number | null;
  mean_estimated_cost: number | null;
}

export async function getEvaluations(): Promise<{ runs: EvaluationRun[]; answers: AnswerEvaluation[] }> {
  const response = await fetch(`${API_BASE_URL}/repository/evaluations`, { cache: "no-store" });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || "Could not load evaluations.");
  return data;
}

export async function getArchitectureChanges(repositoryUrl: string, base: string, head: string) {
  const params = new URLSearchParams({ repository_url: repositoryUrl, base, head });
  const response = await fetch(`${API_BASE_URL}/repository/architecture-changes?${params}`);
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || "Could not compare saved graphs.");
  return data as { added: RepositoryAnalysis["code_graph"]["edges"]; removed: RepositoryAnalysis["code_graph"]["edges"] };
}

export async function reviewPullRequest(repositoryUrl: string, number: number): Promise<{ review: string | null; files: string[]; warning?: string }> {
  const response = await fetch(`${API_BASE_URL}/repository/pull-requests/${number}/review?repository_url=${encodeURIComponent(repositoryUrl)}`, { method: "POST" });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || "Pull request review failed.");
  return data;
}

export interface IndexJob {
  state: string;
  progress?: { done: number; total: number } | null;
  result?: Partial<RepositoryAnalysis> & { status: string };
}

export async function getIndexJob(id: string): Promise<IndexJob> {
  const response = await fetch(`${API_BASE_URL}/repository/jobs/${id}`, { cache: "no-store" });
  if (!response.ok) throw new Error("Could not read indexing progress.");
  return response.json();
}

export async function cancelIndexJob(id: string): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/repository/jobs/${id}/cancel`, { method: "POST" });
  if (!response.ok) throw new Error("Could not cancel indexing.");
}
