"use client";

import { useCallback, useEffect, useState } from "react";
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
import { analyzeRepository, RepositoryAnalysis } from "../../services/api";

export default function AnalyzePage() {
  const [analysis, setAnalysis] = useState<RepositoryAnalysis | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [repositoryUrl, setRepositoryUrl] = useState("");
  const updateIndex = useCallback((result: Partial<RepositoryAnalysis>) => {
    setAnalysis((previous) => previous ? {
      ...previous,
      indexing: result.indexing ?? previous.indexing,
      code_graph: result.code_graph ?? previous.code_graph,
      ai_summary: result.ai_summary ?? previous.ai_summary,
      ai_architecture: result.ai_architecture ?? previous.ai_architecture,
    } : previous);
  }, []);

  useEffect(() => {
    async function loadRepository() {
      const storedUrl = sessionStorage.getItem("repositoryUrl");
      if (!storedUrl) {
        setError("No repository URL was provided.");
        setLoading(false);
        return;
      }
      setRepositoryUrl(storedUrl);
      try {
        setLoading(true);
        setError(null);

        const result = await analyzeRepository(storedUrl as string);
        setAnalysis(result);
      } catch (err) {
        const message =
          err instanceof Error
            ? err.message
            : "Failed to analyze repository.";
        setError(message);
      } finally {
        setLoading(false);
      }
    }

    loadRepository();
  }, []);

  if (loading) {
    return (
      <main className="dashboard-page container">
        <div className="loading-view">
          <div className="spinner"></div>
          <h2>Analyzing Repository...</h2>
          <p>Please wait while we extract code and build the file tree.</p>
        </div>
      </main>
    );
  }

  if (error) {
    return (
      <main className="dashboard-page container">
        <div className="error-view">
          <div className="glass-card error-card">
            <div className="error-icon">⚠️</div>
            <h2>Analysis Failed</h2>
            <p>{error}</p>
            <button 
              onClick={() => window.history.back()} 
              className="btn-secondary"
            >
              Go Back
            </button>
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

  return (
    <main className="dashboard-page container">
      {/* Warning Banner */}
      {analysis.status === "partial" && analysis.warning && (
        <div className="banner-warning">
          <div className="banner-warning-icon">⚠️</div>
          <div>
            <strong>Partial Analysis:</strong> {analysis.warning}
            <div style={{ marginTop: '4px', fontSize: '13px' }}>
              Analyzed {analysis.analyzed_files?.toLocaleString()} out of {analysis.total_files?.toLocaleString()} total files.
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
                <span style={{ color: 'var(--accent-primary)' }}>{repository.language}</span>
              </>
            )}
          </div>
          {repository.description && (
            <p className="dashboard-description">
              {repository.description}
            </p>
          )}
        </div>

        <a
          href={repository.url}
          target="_blank"
          rel="noopener noreferrer"
          className="btn-secondary"
        >
          View on GitHub ↗
        </a>
      </section>

      {analysis.code_graph && analysis.code_graph.nodes.length > 0 && (
        <section className="dashboard-section">
          <h2 className="section-title">Source relationships</h2>
          <div className="glass-card p-5">
            <p className="text-secondary">{analysis.code_graph.nodes.length} indexed source files · {analysis.code_graph.edges.length} observed relationships</p>
            <DependencyGraph graph={analysis.code_graph} />
            <SymbolExplorer graph={analysis.code_graph} repositoryUrl={repositoryUrl} />
            {!!analysis.code_graph.coverage?.length && <div className="mt-4">
              <h3>Reported coverage</h3>
              {analysis.code_graph.coverage.map((item) => <p key={item.file} className="text-secondary">{item.percent}% · {item.file}</p>)}
            </div>}
            {!!analysis.code_graph.database?.length && <div className="mt-4">
              <h3>Possible database interactions</h3>
              {analysis.code_graph.database.slice(0, 20).map((item, index) => <p key={index} className="text-secondary">
                {item.call} · {item.file}:{item.line}
              </p>)}
            </div>}
            {!!analysis.code_graph.complexity?.length && <div className="mt-4">
              <h3>Functions with most branches</h3>
              <p className="text-secondary">Python AST estimates, including nested branches.</p>
              {analysis.code_graph.complexity.slice(0, 8).map((item) => <p key={`${item.file}:${item.line}`} className="text-secondary">
                {item.symbol} · {item.file}:{item.line} · complexity {item.complexity} · {item.lines} lines
              </p>)}
            </div>}
            {analysis.code_graph.routes.length > 0 && <div className="mt-4">
              <h3>Detected API routes</h3>
              {analysis.code_graph.routes.slice(0, 20).map((route) => <p key={`${route.file}:${route.line}`} className="text-secondary">
                {route.method} {route.route} · {route.file}:{route.line} ({route.symbol})
              </p>)}
            </div>}
            {analysis.code_graph.models.length > 0 && <div className="mt-4">
              <h3>Detected model classes</h3>
              {analysis.code_graph.models.slice(0, 20).map((model) => <p key={`${model.file}:${model.line}`} className="text-secondary">
                {model.symbol} · {model.file}:{model.line}
              </p>)}
            </div>}
          </div>
        </section>
      )}

      {/* AI Insights */}
      <section className="dashboard-section mt-8">
        <div className="glass-card p-5">
          <h2 className="section-title">Semantic code index</h2>
          <p className="text-secondary">
            Status: <strong>{analysis.indexing?.status || "unknown"}</strong>
            {" · "}{analysis.indexing?.indexed_files ?? 0} source files
            {" · "}{analysis.indexing?.indexed_chunks ?? 0} code chunks
          </p>
          {analysis.indexing?.job_id && <IndexProgress jobId={analysis.indexing.job_id} onComplete={updateIndex} />}
          <p className="text-secondary" style={{ marginTop: 8 }}>
            Languages: {stack.languages.length ? stack.languages.join(", ") : "No language metadata available"}
          </p>
        </div>
      </section>

      {/* AI Insights */}
      {analysis.ai_summary && (
        <section className="dashboard-section mt-8">
          <div className="glass-card ai-insights-card">
            <h2 className="ai-title">
              <span className="ai-icon">✨</span>
              AI Insights
            </h2>
            <div className="ai-content">
              {analysis.ai_summary.split('\n\n').map((paragraph, index) => (
                <p key={index} style={{ marginBottom: '16px' }}>{paragraph}</p>
              ))}
            </div>
            
            {/* Architecture Diagram */}
            {analysis.ai_architecture && (
              <div className="mt-8 pt-6" style={{ borderTop: '1px solid hsla(280, 80%, 60%, 0.2)' }}>
                <h3 className="font-semibold text-lg mb-4" style={{ color: 'hsl(280, 80%, 80%)' }}>Architecture Visualization</h3>
                <div className="bg-black/30 rounded-lg p-2 overflow-hidden border border-[var(--border-color)]">
                  <MermaidDiagram chart={analysis.ai_architecture} />
                </div>
              </div>
            )}
          </div>
        </section>
      )}

      {/* Repository Health */}
      {health && (
        <section className="dashboard-section">
          <h2 className="section-title">Repository Health</h2>
          
          <div className="health-dashboard">
            {/* Overall Score */}
            <div className="glass-card health-overall">
              <div className="health-gauge" style={{ '--score': health.score } as React.CSSProperties}>
                <span className="health-score-value">{health.score}</span>
                <span className="health-score-grade">{health.grade}</span>
              </div>
              <p className="text-secondary" style={{ fontSize: '14px' }}>
                Overall Health Score
              </p>
            </div>

            {/* Category Breakdown */}
            <div className="glass-card health-details">
              <HealthCategory title="Documentation" score={health.categories.documentation} max={20} />
              <HealthCategory title="Organization" score={health.categories.organization} max={30} />
              <HealthCategory title="Testing" score={health.categories.testing} max={20} />
              <HealthCategory title="Dependencies" score={health.categories.dependencies} max={10} />
              <HealthCategory title="CI/CD & Docker" score={health.categories.ci_cd} max={20} />
            </div>
          </div>

          {/* Issues & Recommendations */}
          {(health.issues.length > 0 || health.recommendations.length > 0) && (
            <div className="health-issues">
              {health.issues.map((issue, index) => (
                <div key={`issue-${index}`} className="health-issue-item">
                  <span className="health-issue-icon">⚠️</span>
                  <div>
                    <strong>Issue Detected:</strong> {issue}
                  </div>
                </div>
              ))}
              {health.recommendations.map((rec, index) => (
                <div key={`rec-${index}`} className="health-issue-item" style={{ background: 'hsla(210, 40%, 98%, 0.05)', borderColor: 'var(--border-color)' }}>
                  <span className="health-issue-icon" style={{ color: 'var(--accent-primary)' }}>💡</span>
                  <div>
                    <strong>Recommendation:</strong> {rec}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      <SemanticSearch repositoryUrl={repositoryUrl} />
      <DeveloperWorkflows repositoryUrl={repositoryUrl} />
      <RepositoryChanges repositoryUrl={repositoryUrl} />
      <EvaluationDashboard />

      {/* Repository Stats */}
      <section className="dashboard-section">
        <div className="stats-grid">
          <StatCard title="Stars" value={repository.stars.toLocaleString()} />
          <StatCard title="Forks" value={repository.forks.toLocaleString()} />
          <StatCard title="Total Files" value={statistics.total_files.toLocaleString()} />
          <StatCard title="Directories" value={statistics.total_directories.toLocaleString()} />
        </div>
      </section>

      {/* Technology Stack */}
      <section className="dashboard-section">
        <h2 className="section-title">Technology Stack</h2>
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
            <pre className="readme-content">{analysis.readme}</pre>
          ) : (
            <p className="tech-empty">This repository does not contain a README.</p>
          )}
        </div>
      </section>

      {/* File Tree */}
      <section className="dashboard-section">
        <h2 className="section-title">Repository Structure</h2>
        <div className="file-tree-container">
          <RepositoryTree nodes={analysis.file_tree} />
        </div>
      </section>

      {/* Floating Chat Interface */}
      <ChatInterface />
    </main>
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

function HealthCategory({ title, score, max }: { title: string; score: number; max: number }) {
  const percentage = (score / max) * 100;
  return (
    <div className="health-category">
      <div className="health-category-header">
        <span>{title}</span>
        <span style={{ color: 'var(--text-secondary)' }}>{score} / {max}</span>
      </div>
      <div className="health-progress-bar">
        <div className="health-progress-fill" style={{ width: `${percentage}%` }}></div>
      </div>
    </div>
  );
}
