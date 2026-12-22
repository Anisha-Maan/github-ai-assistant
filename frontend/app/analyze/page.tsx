"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import ReactMarkdown from "react-markdown";
import RepositoryTree from "../../components/RepositoryTree";
import MermaidDiagram from "../../components/MermaidDiagram";
import ChatInterface from "../../components/ChatInterface";
import SemanticSearch from "../../components/SemanticSearch";
import DependencyGraph from "../../components/DependencyGraph";
import DeveloperWorkflows from "../../components/DeveloperWorkflows";
import RepositoryChanges from "../../components/RepositoryChanges";
import IndexProgress from "../../components/IndexProgress";
import SymbolExplorer from "../../components/SymbolExplorer";
import EvaluationDashboard from "../../components/EvaluationDashboard";
import { analyzeRepository, HealthFinding, RepositoryAnalysis } from "../../services/api";

function scoreColor(score: number): string {
  if (score >= 80) return "hsl(142, 71%, 52%)";
  if (score >= 60) return "hsl(35, 92%, 55%)";
  return "hsl(0, 84%, 62%)";
}

function severityPill(severity: string): string {
  if (severity === "critical" || severity === "high") return "status-pill danger";
  if (severity === "medium") return "status-pill warn";
  return "status-pill info";
}

function indexStatusPill(status?: string): string {
  if (status === "ready" || status === "complete") return "status-pill ok";
  if (status === "error") return "status-pill danger";
  if (status === "partial" || status === "cancelled" || status === "busy") return "status-pill warn";
  return "status-pill info";
}

export default function AnalyzePage() {
  const [analysis, setAnalysis] = useState<RepositoryAnalysis | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [repositoryUrl, setRepositoryUrl] = useState("");
  const [refreshTick, setRefreshTick] = useState(0);

  const updateIndex = useCallback((result: Partial<RepositoryAnalysis>) => {
    setAnalysis((previous) =>
      previous
        ? {
            ...previous,
            indexing: result.indexing ?? previous.indexing,
            code_graph: result.code_graph && result.code_graph.nodes?.length ? result.code_graph : previous.code_graph,
            ai_summary: result.ai_summary ?? previous.ai_summary,
            ai_architecture: result.ai_architecture ?? previous.ai_architecture,
          }
        : previous
    );
  }, []);

  const triggerReanalyze = useCallback(() => {
    setRefreshTick((t) => t + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    async function loadRepository() {
      const params = new URLSearchParams(window.location.search);
      const queryUrl = params.get("url");
      const storedUrl = queryUrl || sessionStorage.getItem("repositoryUrl");
      if (!storedUrl) {
        setError("No repository URL was provided. Return home and enter a GitHub repository URL.");
        setLoading(false);
        return;
      }
      if (queryUrl) {
        sessionStorage.setItem("repositoryUrl", queryUrl);
      }
      setRepositoryUrl(storedUrl);
      try {
        setLoading(true);
        setError(null);
        const result = await analyzeRepository(storedUrl, controller.signal);
        if (!controller.signal.aborted) {
          setAnalysis(result);
        }
      } catch (err) {
        if (controller.signal.aborted || (err instanceof Error && err.name === "AbortError")) {
          return;
        }
        setError(err instanceof Error ? err.message : "Failed to analyze repository.");
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }

    loadRepository();
    return () => controller.abort();
  }, [refreshTick]);

  if (loading) {
    return (
      <main className="dashboard-page container">
        <div className="loading-view">
          <div className="spinner" />
          <h2>Analyzing repository…</h2>
          <p>Fetching metadata, detecting stack, evaluating health, and preparing semantic index.</p>
        </div>
      </main>
    );
  }

  if (error) {
    return (
      <main className="dashboard-page container">
        <div className="error-view">
          <div className="glass-card error-card space-y-4">
            <div className="error-icon">⚠️</div>
            <h2>Analysis failed</h2>
            <p>{error}</p>
            <div className="flex flex-wrap justify-center gap-3">
              {repositoryUrl && (
                <button type="button" onClick={triggerReanalyze} className="btn-primary">
                  Retry
                </button>
              )}
              <Link href="/" className="btn-secondary">
                Back to home
              </Link>
            </div>
          </div>
        </div>
      </main>
    );
  }

  if (!analysis) {
    return null;
  }

  const repository = analysis.repository;
  const stack = analysis.technology_stack;
  const statistics = analysis.statistics;
  const health = analysis.health;
  const indexing = analysis.indexing;
  const categoryMax = health?.category_max || {
    documentation: 20,
    organization: 30,
    testing: 20,
    dependencies: 10,
    ci_cd: 20,
  };
  const structuredFindings: HealthFinding[] = health?.findings ?? [];
  const actualIssues = structuredFindings.filter((f) => f.kind === "issue");
  const optionalRecs = structuredFindings.filter((f) => f.kind !== "issue");

  return (
    <main className="dashboard-page container">
      {analysis.status === "partial" && analysis.warning && (
        <div className="banner-warning">
          <div className="banner-warning-icon">⚠️</div>
          <div>
            <strong>Partial analysis:</strong> {analysis.warning}
            <div style={{ marginTop: "4px", fontSize: "13px" }}>
              Analyzed {analysis.analyzed_files?.toLocaleString()} out of {analysis.total_files?.toLocaleString()} total entries.
            </div>
          </div>
        </div>
      )}

      {/* Header */}
      <section className="dashboard-header">
        <div>
          <h1 className="repo-title gradient-text">{repository.name}</h1>
          <div className="repo-meta">
            <span>{repository.owner}</span>
            <span>•</span>
            <span>{repository.default_branch}</span>
            {repository.language && (
              <>
                <span>•</span>
                <span style={{ color: "var(--accent-primary)" }}>{repository.language}</span>
              </>
            )}
            {health?.repository_type && (
              <>
                <span>•</span>
                <span className="status-pill info">{health.repository_type}</span>
              </>
            )}
          </div>
          {repository.description && <p className="dashboard-description">{repository.description}</p>}
        </div>

        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={triggerReanalyze} className="btn-secondary">
            Re-analyze
          </button>
          <a href={repository.url} target="_blank" rel="noopener noreferrer" className="btn-secondary">
            View on GitHub ↗
          </a>
        </div>
      </section>

      {/* Repository Stats */}
      <section className="dashboard-section">
        <div className="stats-grid">
          <StatCard title="Stars" value={repository.stars.toLocaleString()} />
          <StatCard title="Forks" value={repository.forks.toLocaleString()} />
          <StatCard title="Total files" value={statistics.total_files.toLocaleString()} />
          <StatCard title="Directories" value={statistics.total_directories.toLocaleString()} />
        </div>
      </section>

      {/* Semantic code index */}
      <section className="dashboard-section" id="indexing">
        <h2 className="section-title">Semantic code index</h2>
        <div className="glass-card p-5 space-y-3">
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className={indexStatusPill(indexing?.status)}>{indexing?.status || "unknown"}</span>
            {indexing?.duplicate && <span className="status-pill info">attached to active job</span>}
            <span className="text-secondary">
              {indexing?.indexed_files ?? 0} indexed files · {indexing?.indexed_chunks ?? 0} code chunks
            </span>
            {typeof indexing?.updated_files === "number" && (
              <span className="text-secondary">· {indexing.updated_files} updated</span>
            )}
            {typeof indexing?.unchanged_files === "number" && indexing.unchanged_files > 0 && (
              <span className="text-secondary">· {indexing.unchanged_files} cached</span>
            )}
            {typeof indexing?.failed_files === "number" && indexing.failed_files > 0 && (
              <span className="text-red-300">· {indexing.failed_files} failed</span>
            )}
            {typeof indexing?.skipped_files === "number" && indexing.skipped_files > 0 && (
              <span className="text-secondary">· {indexing.skipped_files} skipped</span>
            )}
          </div>
          {indexing?.job_id && (
            <IndexProgress key={indexing.job_id} jobId={indexing.job_id} onComplete={updateIndex} onRetry={triggerReanalyze} />
          )}
          {indexing?.error && !indexing?.job_id && <p className="form-error">{indexing.error}</p>}
          {indexing?.failed_paths && indexing.failed_paths.length > 0 && (
            <details className="text-xs text-secondary">
              <summary className="cursor-pointer">Failed files ({indexing.failed_paths.length})</summary>
              <p className="mt-1 break-all">{indexing.failed_paths.join(", ")}</p>
            </details>
          )}
          <p className="text-secondary text-sm">
            Languages: {stack.languages.length ? stack.languages.join(", ") : "No language metadata available"}
          </p>
        </div>
      </section>

      {/* AI Insights & Architecture */}
      {(analysis.ai_summary || analysis.ai_architecture) && (
        <section className="dashboard-section" id="architecture">
          <div className="glass-card ai-insights-card">
            <h2 className="ai-title">
              <span className="ai-icon">✨</span>
              Architecture insights
            </h2>
            {analysis.ai_summary && (
              <div className="ai-content">
                {analysis.ai_summary.split("\n\n").map((paragraph, index) => (
                  <p key={index} style={{ marginBottom: "16px" }}>
                    {paragraph}
                  </p>
                ))}
              </div>
            )}
            {analysis.ai_architecture && (
              <div className="mt-6 pt-6" style={{ borderTop: "1px solid hsla(280, 80%, 60%, 0.2)" }}>
                <h3 className="font-semibold text-lg mb-4" style={{ color: "hsl(280, 80%, 80%)" }}>
                  Architecture visualization
                </h3>
                <div className="bg-black/30 rounded-lg p-2 overflow-hidden border border-[var(--border-color)]">
                  <MermaidDiagram chart={analysis.ai_architecture} />
                </div>
              </div>
            )}
          </div>
        </section>
      )}

      {/* Source relationships */}
      {analysis.code_graph && analysis.code_graph.nodes.length > 0 && (
        <section className="dashboard-section">
          <h2 className="section-title">Source relationships</h2>
          <div className="glass-card p-5 space-y-4">
            <p className="text-secondary text-sm">
              {analysis.code_graph.nodes.length} indexed source files · {analysis.code_graph.edges.length} observed relationships
            </p>
            <DependencyGraph graph={analysis.code_graph} />
            <SymbolExplorer
              key={`${repositoryUrl}:${analysis.code_graph.symbols?.length ?? 0}`}
              graph={analysis.code_graph}
              repositoryUrl={repositoryUrl}
            />
            {!!analysis.code_graph.coverage?.length && (
              <div>
                <h3 className="font-semibold">Reported coverage</h3>
                {analysis.code_graph.coverage.map((item) => (
                  <p key={item.file} className="text-secondary text-sm">
                    {item.percent ?? item.line_rate}% · {item.file}
                  </p>
                ))}
              </div>
            )}
            {!!analysis.code_graph.database?.length && (
              <div>
                <h3 className="font-semibold">Possible database interactions</h3>
                {analysis.code_graph.database.slice(0, 20).map((item, index) => (
                  <p key={`${item.file}:${item.line}:${index}`} className="text-secondary text-sm">
                    {item.call} · {item.file}:{item.line}
                  </p>
                ))}
              </div>
            )}
            {!!analysis.code_graph.complexity?.length && (
              <div>
                <h3 className="font-semibold">Functions with most branches</h3>
                <p className="text-secondary text-xs">Static AST estimates, including nested branches.</p>
                {analysis.code_graph.complexity.slice(0, 8).map((item, index) => (
                  <p key={`${item.file}:${item.line}:${item.symbol}:${index}`} className="text-secondary text-sm">
                    {item.symbol} · {item.file}:{item.line} · complexity {item.complexity} · {item.lines} lines
                  </p>
                ))}
              </div>
            )}
            {analysis.code_graph.routes.length > 0 && (
              <div>
                <h3 className="font-semibold">Detected API routes</h3>
                {analysis.code_graph.routes.slice(0, 20).map((route, index) => (
                  <p key={`${route.file}:${route.line}:${route.route}:${index}`} className="text-secondary text-sm">
                    {route.method} {route.route} · {route.file}:{route.line} ({route.symbol})
                  </p>
                ))}
              </div>
            )}
            {analysis.code_graph.models.length > 0 && (
              <div>
                <h3 className="font-semibold">Detected model classes</h3>
                {analysis.code_graph.models.slice(0, 20).map((model, index) => (
                  <p key={`${model.file}:${model.line}:${model.symbol}:${index}`} className="text-secondary text-sm">
                    {model.symbol} · {model.file}:{model.line}
                  </p>
                ))}
              </div>
            )}
          </div>
        </section>
      )}

      {/* Repository Health */}
      {health && (
        <section className="dashboard-section" id="health">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
            <h2 className="section-title" style={{ marginBottom: 0 }}>
              Repository health
            </h2>
            <div className="flex flex-wrap gap-2">
              {(health.repository_types?.length ? health.repository_types : health.repository_type ? [health.repository_type] : []).map(
                (type) => (
                  <span key={type} className="status-pill info">
                    {type}
                  </span>
                )
              )}
              {health.is_partial_analysis && <span className="status-pill warn">Partial tree</span>}
            </div>
          </div>

          <div className="health-dashboard">
            <div className="glass-card health-overall">
              <div
                className="health-gauge"
                style={
                  {
                    "--score": health.score,
                    background: `conic-gradient(${scoreColor(health.score)} calc(var(--score) * 1%), var(--border-highlight) 0)`,
                  } as React.CSSProperties
                }
              >
                <span className="health-score-value">{health.score}</span>
                <span className="health-score-grade">{health.grade}</span>
              </div>
              <p className="text-secondary text-sm">Context-aware health score</p>
            </div>

            <div className="glass-card health-details">
              <HealthCategory
                title="Documentation"
                score={health.categories.documentation}
                max={categoryMax.documentation ?? 20}
                explanation={health.score_explanations?.documentation}
              />
              <HealthCategory
                title="Organization & security"
                score={health.categories.organization}
                max={categoryMax.organization ?? 30}
                explanation={health.score_explanations?.organization}
              />
              <HealthCategory
                title="Testing"
                score={health.categories.testing}
                max={categoryMax.testing ?? 20}
                explanation={health.score_explanations?.testing}
              />
              <HealthCategory
                title="Dependencies"
                score={health.categories.dependencies}
                max={categoryMax.dependencies ?? 10}
                explanation={health.score_explanations?.dependencies}
              />
              <HealthCategory
                title="CI/CD & containers"
                score={health.categories.ci_cd}
                max={categoryMax.ci_cd ?? 20}
                explanation={health.score_explanations?.ci_cd}
              />
            </div>
          </div>

          {structuredFindings.length > 0 ? (
            <div className="space-y-4 mt-4">
              {actualIssues.length > 0 && (
                <div className="space-y-2">
                  <h3 className="text-sm font-semibold">Issues detected ({actualIssues.length})</h3>
                  {actualIssues.map((finding, index) => (
                    <FindingCard key={`finding-issue-${index}`} finding={finding} />
                  ))}
                </div>
              )}
              {optionalRecs.length > 0 && (
                <details open={actualIssues.length === 0}>
                  <summary className="text-sm font-semibold cursor-pointer text-secondary">
                    Optional recommendations ({optionalRecs.length})
                  </summary>
                  <div className="space-y-2 mt-2">
                    {optionalRecs.map((finding, index) => (
                      <FindingCard key={`finding-rec-${index}`} finding={finding} />
                    ))}
                  </div>
                </details>
              )}
            </div>
          ) : health.issues.length > 0 || health.recommendations.length > 0 ? (
            <div className="health-issues">
              {health.issues.map((issue, index) => (
                <div key={`issue-${index}`} className="health-issue-item">
                  <span className="health-issue-icon">⚠️</span>
                  <div>
                    <strong>Issue detected:</strong> {issue}
                  </div>
                </div>
              ))}
              {health.recommendations.map((rec, index) => (
                <div
                  key={`rec-${index}`}
                  className="health-issue-item"
                  style={{ background: "hsla(210, 40%, 98%, 0.05)", borderColor: "var(--border-color)" }}
                >
                  <span className="health-issue-icon" style={{ color: "var(--accent-primary)" }}>
                    💡
                  </span>
                  <div>
                    <strong>Recommendation:</strong> {rec}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-sm text-green-300 mt-4">No health issues detected for this repository.</p>
          )}
        </section>
      )}

      <SemanticSearch repositoryUrl={repositoryUrl} />
      <DeveloperWorkflows repositoryUrl={repositoryUrl} fileTree={analysis.file_tree} />
      <RepositoryChanges repositoryUrl={repositoryUrl} />
      <EvaluationDashboard />

      {/* Technology Stack */}
      <section className="dashboard-section">
        <h2 className="section-title">Technology stack</h2>
        <div className="tech-grid">
          <TechnologyGroup title="Languages" values={stack.languages} />
          <TechnologyGroup title="Frameworks" values={stack.frameworks} />
          <TechnologyGroup title="Libraries" values={stack.libraries} />
          <TechnologyGroup title="Tools" values={stack.tools} />
          <TechnologyGroup title="Databases" values={stack.databases} />
        </div>
      </section>

      {/* README */}
      <section className="dashboard-section">
        <h2 className="section-title">README</h2>
        <div className="readme-container">
          {analysis.readme ? (
            <div className="readme-content text-sm space-y-2">
              <ReactMarkdown>{analysis.readme}</ReactMarkdown>
            </div>
          ) : (
            <p className="tech-empty">This repository does not contain a README.</p>
          )}
        </div>
      </section>

      {/* File Tree */}
      <section className="dashboard-section">
        <h2 className="section-title">Repository structure</h2>
        <div className="file-tree-container">
          <RepositoryTree nodes={analysis.file_tree} />
        </div>
      </section>

      <ChatInterface repositoryUrl={repositoryUrl} />
    </main>
  );
}

function FindingCard({ finding }: { finding: HealthFinding }) {
  return (
    <div className="glass-card p-3 space-y-1 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className={severityPill(finding.severity)}>{finding.severity}</span>
        <span className="status-pill">{finding.category.replace("_", "/")}</span>
        {finding.deduction > 0 && <span className="text-xs text-secondary">−{finding.deduction} pts</span>}
      </div>
      <p className="font-medium">{finding.message}</p>
      <p className="text-xs text-secondary">{finding.explanation}</p>
      {finding.evidence && <p className="text-xs text-secondary">Evidence: {finding.evidence}</p>}
      <p className="text-xs" style={{ color: "hsl(235, 86%, 82%)" }}>
        Suggestion: {finding.recommendation}
      </p>
    </div>
  );
}

function StatCard({ title, value }: { title: string; value: string }) {
  return (
    <div className="glass-card interactive stat-box">
      <span className="stat-label">{title}</span>
      <span className="stat-value">{value}</span>
    </div>
  );
}

function TechnologyGroup({ title, values }: { title: string; values: string[] }) {
  return (
    <div className="glass-card interactive">
      <h3 className="tech-group-title">{title}</h3>
      {values.length > 0 ? (
        <div className="tech-tags">
          {values.map((value) => (
            <span key={value} className="tech-tag">
              {value}
            </span>
          ))}
        </div>
      ) : (
        <p className="tech-empty">None detected</p>
      )}
    </div>
  );
}

function HealthCategory({
  title,
  score,
  max,
  explanation,
}: {
  title: string;
  score: number;
  max: number;
  explanation?: string;
}) {
  const safeMax = max > 0 ? max : 1;
  const percentage = Math.max(0, Math.min(100, (score / safeMax) * 100));
  return (
    <div className="health-category">
      <div className="health-category-header">
        <span>{title}</span>
        <span style={{ color: "var(--text-secondary)" }}>
          {score} / {max}
        </span>
      </div>
      <div className="health-progress-bar">
        <div
          className="health-progress-fill"
          style={{ width: `${percentage}%`, background: scoreColor(percentage) }}
        />
      </div>
      {explanation && <p className="text-xs text-secondary mt-1">{explanation}</p>}
    </div>
  );
}
