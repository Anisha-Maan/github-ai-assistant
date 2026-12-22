const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL ||
  "/api"
).replace(/\/+$/, "");

async function parseJsonSafe(response: Response): Promise<Record<string, unknown> | null> {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text) as Record<string, unknown>;
  } catch {
    return null;
  }
}

function extractError(data: Record<string, unknown> | null, fallback: string): string {
  const errObj = data?.error;
  if (errObj && typeof errObj === "object" && "message" in errObj && typeof errObj.message === "string") {
    return errObj.message;
  }
  if (typeof data?.detail === "string") {
    return data.detail;
  }
  return fallback;
}

export function buildGitHubFileUrl(
  repositoryUrl: string,
  path: string,
  startLine?: number,
  endLine?: number
): string | null {
  try {
    const parsed = new URL(repositoryUrl);
    const parts = parsed.pathname.split("/").filter(Boolean);
    if (parts.length < 2) return null;
    const owner = encodeURIComponent(parts[0]);
    const repo = encodeURIComponent(parts[1].replace(/\.git$/i, ""));
    const encodedPath = path.split("/").map((seg) => encodeURIComponent(seg)).join("/");
    let anchor = "";
    if (typeof startLine === "number" && startLine > 0) {
      anchor = typeof endLine === "number" && endLine > startLine
        ? `#L${startLine}-L${endLine}`
        : `#L${startLine}`;
    }
    return `https://github.com/${owner}/${repo}/blob/HEAD/${encodedPath}${anchor}`;
  } catch {
    return null;
  }
}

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

export interface HealthFinding {
  category: string;
  severity: "critical" | "high" | "medium" | "low" | "info" | string;
  kind: "issue" | "recommendation" | string;
  message: string;
  explanation: string;
  recommendation: string;
  evidence?: string | null;
  deduction: number;
}

export interface RepositoryHealth {
  score: number;
  grade: string;
  categories: HealthCategoryBreakdown;
  issues: string[];
  recommendations: string[];
  repository_type?: string;
  repository_types?: string[];
  category_max?: Record<string, number>;
  score_explanations?: Record<string, string>;
  findings?: HealthFinding[];
  optional_recommendations?: string[];
  is_partial_analysis?: boolean;
}

export interface IndexingInfo {
  status: string;
  indexed_files: number;
  indexed_chunks: number;
  total_files?: number;
  indexable_files?: number;
  unchanged_files?: number;
  updated_files?: number;
  removed_files?: number;
  failed_files?: number;
  skipped_files?: number;
  failed_paths?: string[];
  skipped_reasons?: Record<string, number>;
  job_id?: string;
  duplicate?: boolean;
  error?: string;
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
  indexing: IndexingInfo;
  code_graph: {
    nodes: string[];
    edges: Array<{ source: string; target: string; kind: string; detail: string }>;
    routes: Array<{ file: string; line: number; symbol: string; method: string; route: string }>;
    models: Array<{ file: string; line: number; symbol: string }>;
    complexity?: Array<{ file: string; symbol: string; line: number; lines: number; complexity: number; branches?: number }>;
    database?: Array<{ file: string; line: number; call: string }>;
    symbols?: Array<{ file: string; name: string; kind: string; line: number; end_line: number; branches: number }>;
    symbol_calls?: Array<{ source_file: string; source_symbol: string; target_file: string; target_symbol: string; line: number }>;
    data_flow?: Array<{ file: string; scope: string; target: string; inputs: string[]; line: number }>;
    coverage?: Array<{ file: string; percent?: number; line_rate?: number }>;
  };
}

export async function analyzeRepository(
  repositoryUrl: string,
  signal?: AbortSignal
): Promise<RepositoryAnalysis> {
  let response: Response;
  try {
    const combinedSignal = signal
      ? AbortSignal.any([signal, AbortSignal.timeout(120000)])
      : AbortSignal.timeout(120000);
    response = await fetch(`${API_BASE_URL}/repository/analyze`, {
      method: "POST",
      signal: combinedSignal,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ repository_url: repositoryUrl }),
    });
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") {
      throw error;
    }
    if (error instanceof Error && error.name === "TimeoutError") {
      throw new Error("Analysis did not receive a response within 120 seconds. Check the API deployment and backend logs.");
    }
    throw new Error("Cannot reach the backend. Check that the API is running and try again.");
  }

  const data = await parseJsonSafe(response);
  if (!response.ok) {
    throw new Error(extractError(data, `Failed to analyze repository (HTTP ${response.status}).`));
  }
  if (!data) {
    throw new Error("Received an empty response from the backend.");
  }
  return data as unknown as RepositoryAnalysis;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

export interface ChatCitation {
  path: string;
  symbol: string;
  start_line: number;
  end_line: number;
  language: string;
  score: number;
  score_kind?: string;
  confidence?: number;
  match_reasons?: string[];
}

export interface ChatResponse {
  answer: string;
  cited_files: string[];
  citation_check?: { valid: number; invalid: number };
  agent_steps?: Array<{ tool: string; status: string }>;
  citations: ChatCitation[];
}

export async function sendChatMessage(
  repositoryUrl: string,
  query: string,
  history: ChatMessage[]
): Promise<ChatResponse> {
  const response = await fetch(`${API_BASE_URL}/repository/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ repository_url: repositoryUrl, query, history }),
  });

  const data = await parseJsonSafe(response);
  if (!response.ok) {
    throw new Error(extractError(data, "Failed to get chat response."));
  }
  return data as unknown as ChatResponse;
}

export interface SearchResult {
  text: string;
  path: string;
  symbol: string;
  start_line: number;
  end_line: number;
  language: string;
  score: number;
  score_kind?: string;
  confidence?: number;
  vector_score?: number;
  bm25_score?: number;
  rerank_score?: number;
  match_reasons?: string[];
  related_to?: string;
  chunk_type?: string;
}

export async function searchRepository(
  repositoryUrl: string,
  query: string,
  language?: string,
  topK?: number
): Promise<SearchResult[]> {
  const cleanedLang = language?.trim().replace(/^\./, "").toLowerCase();
  const response = await fetch(`${API_BASE_URL}/repository/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      repository_url: repositoryUrl,
      query,
      language: cleanedLang || undefined,
      top_k: topK || undefined,
    }),
  });
  const data = await parseJsonSafe(response);
  if (!response.ok) throw new Error(extractError(data, "Semantic search failed."));
  return (Array.isArray(data?.results) ? data.results : []) as SearchResult[];
}

export type ArtifactKind = "review" | "tests" | "refactor" | "documentation";
export interface ArtifactFinding {
  severity: "critical" | "high" | "medium" | "low";
  category?: string;
  line: number;
  evidence: string;
  explanation: string;
  suggestion: string;
}

export interface ArtifactResult {
  kind: ArtifactKind;
  file_path: string;
  explanation: string;
  content: string;
  diff: string | null;
  target_path: string | null;
  finding_type: "ai_suggestion";
  findings: ArtifactFinding[];
}

export async function generateArtifact(request: {
  repository_url: string;
  kind: ArtifactKind;
  file_path: string;
  instruction: string;
  test_framework: "pytest" | "vitest" | "jest";
}): Promise<ArtifactResult> {
  const response = await fetch(`${API_BASE_URL}/repository/artifacts`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });
  const data = await parseJsonSafe(response);
  if (!response.ok) throw new Error(extractError(data, "Artifact generation failed."));
  return data as unknown as ArtifactResult;
}

export interface ChangeReport {
  status: "not_indexed" | "current" | "updates_available";
  base?: string;
  head?: string;
  files: Array<{ path: string; status: string; previous_path: string | null }>;
  commits: Array<{ sha: string; message: string; author?: string | null; date?: string | null }>;
  affected_modules: string[];
  comparison_may_be_truncated?: boolean;
}

export async function getChanges(repositoryUrl: string): Promise<ChangeReport> {
  const response = await fetch(`${API_BASE_URL}/repository/changes?repository_url=${encodeURIComponent(repositoryUrl)}`);
  const data = await parseJsonSafe(response);
  if (!response.ok) throw new Error(extractError(data, "Could not compare revisions."));
  return data as unknown as ChangeReport;
}

export async function getImpact(
  repositoryUrl: string,
  file: string,
  symbol: string
): Promise<Array<{ file: string; symbol: string; line: number; depth: number }>> {
  const params = new URLSearchParams({ repository_url: repositoryUrl, file_path: file, symbol });
  const response = await fetch(`${API_BASE_URL}/repository/impact?${params}`);
  const data = await parseJsonSafe(response);
  if (!response.ok) throw new Error(extractError(data, "Impact analysis failed."));
  return (Array.isArray(data?.impacted) ? data.impacted : []) as Array<{ file: string; symbol: string; line: number; depth: number }>;
}

export interface EvaluationRun {
  timestamp: string;
  mode: "vector" | "hybrid";
  embedding_model: string;
  rerank_enabled: boolean;
  questions: number;
  k: number;
  corpus_files: number;
  corpus_chunks?: number;
  precision_at_k: number;
  recall_at_k: number;
  mrr_at_k: number;
  ndcg_at_k?: number | null;
  hit_rate_at_k?: number | null;
  symbol_recall_at_k?: number | null;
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
  const data = await parseJsonSafe(response);
  if (!response.ok) throw new Error(extractError(data, "Could not load evaluations."));
  return data as unknown as { runs: EvaluationRun[]; answers: AnswerEvaluation[] };
}

export interface ArchitectureChanges {
  added: RepositoryAnalysis["code_graph"]["edges"];
  removed: RepositoryAnalysis["code_graph"]["edges"];
  routes_added?: Array<{ file: string; method: string; route: string }>;
  routes_removed?: Array<{ file: string; method: string; route: string }>;
  models_added?: Array<{ file: string; symbol: string }>;
  models_removed?: Array<{ file: string; symbol: string }>;
}

export async function getArchitectureChanges(
  repositoryUrl: string,
  base: string,
  head: string
): Promise<ArchitectureChanges> {
  const params = new URLSearchParams({ repository_url: repositoryUrl, base, head });
  const response = await fetch(`${API_BASE_URL}/repository/architecture-changes?${params}`);
  const data = await parseJsonSafe(response);
  if (!response.ok) throw new Error(extractError(data, "Could not compare saved graphs."));
  return data as unknown as ArchitectureChanges;
}

export async function reviewPullRequest(
  repositoryUrl: string,
  number: number
): Promise<{ review: string | null; files: string[]; dependent_modules?: string[]; warning?: string | null }> {
  const response = await fetch(
    `${API_BASE_URL}/repository/pull-requests/${encodeURIComponent(String(number))}/review?repository_url=${encodeURIComponent(repositoryUrl)}`,
    { method: "POST" }
  );
  const data = await parseJsonSafe(response);
  if (!response.ok) throw new Error(extractError(data, "Pull request review failed."));
  return data as unknown as { review: string | null; files: string[]; dependent_modules?: string[]; warning?: string | null };
}

export interface IndexJob {
  state: string;
  error?: string;
  progress?: {
    done: number;
    total: number;
    phase?: string;
    failed_files?: number;
    skipped_files?: number;
    current_file?: string;
  } | null;
  result?: Partial<RepositoryAnalysis> & { status: string; error?: string };
}

export async function getIndexJob(id: string): Promise<IndexJob> {
  const response = await fetch(`${API_BASE_URL}/repository/jobs/${encodeURIComponent(id)}`, { cache: "no-store" });
  const data = await parseJsonSafe(response);
  if (!response.ok) throw new Error(extractError(data, "Could not read indexing progress."));
  return data as unknown as IndexJob;
}

export async function cancelIndexJob(id: string): Promise<void> {
  const response = await fetch(`${API_BASE_URL}/repository/jobs/${encodeURIComponent(id)}/cancel`, { method: "POST" });
  if (!response.ok) {
    const data = await parseJsonSafe(response);
    throw new Error(extractError(data, "Could not cancel indexing."));
  }
}
