"use client";

import { FormEvent, useState } from "react";
import { buildGitHubFileUrl, SearchResult, searchRepository } from "../services/api";
import CodeExcerpt from "./CodeExcerpt";

export default function SemanticSearch({ repositoryUrl }: { repositoryUrl: string }) {
  const [query, setQuery] = useState("");
  const [language, setLanguage] = useState("");
  const [topK, setTopK] = useState(6);
  const [results, setResults] = useState<SearchResult[]>([]);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [searched, setSearched] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (query.trim().length < 2 || loading) return;
    setLoading(true);
    setError("");
    setSearched(true);
    try {
      const items = await searchRepository(repositoryUrl, query.trim(), language, topK);
      setResults(items);
      const initial: Record<string, boolean> = {};
      items.forEach((item, idx) => {
        initial[`${item.path}:${item.start_line}:${item.end_line}:${idx}`] = idx < 2;
      });
      setExpanded(initial);
    } catch (err) {
      setResults([]);
      setError(err instanceof Error ? err.message : "Semantic search failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="dashboard-section" id="search">
      <h2 className="section-title">Semantic code search</h2>
      <div className="glass-card p-5 space-y-4">
        <form onSubmit={submit} className="space-y-3">
          <div className="input-wrapper">
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search functions, classes, API routes, or behavior..."
            />
            <button className="btn-primary" disabled={loading || query.trim().length < 2}>
              {loading ? "Searching…" : "Search code"}
            </button>
          </div>
          <div className="flex flex-wrap gap-3 text-sm">
            <label className="text-secondary flex items-center gap-2">
              Language
              <input
                className="field-input"
                style={{ width: "120px" }}
                value={language}
                onChange={(event) => setLanguage(event.target.value)}
                placeholder="py, ts, go"
              />
            </label>
            <label className="text-secondary flex items-center gap-2">
              Results
              <select value={topK} onChange={(event) => setTopK(Number(event.target.value))}>
                <option value={5}>5</option>
                <option value={6}>6</option>
                <option value={10}>10</option>
                <option value={15}>15</option>
              </select>
            </label>
            {searched && (
              <button
                type="button"
                className="btn-secondary"
                onClick={() => {
                  setQuery("");
                  setResults([]);
                  setSearched(false);
                  setError("");
                }}
              >
                Clear
              </button>
            )}
          </div>
        </form>

        {error && <p className="form-error">{error}</p>}

        {results.length > 0 && (
          <div className="space-y-3">
            <p className="text-xs text-secondary">
              Showing {results.length} matching code chunk{results.length === 1 ? "" : "s"} (hybrid vector + BM25{results.some((r) => r.score_kind === "rerank") ? " + reranked" : ""}).
            </p>
            {results.map((result, idx) => {
              const key = `${result.path}:${result.start_line}:${result.end_line}:${idx}`;
              const isOpen = !!expanded[key];
              const href = buildGitHubFileUrl(repositoryUrl, result.path, result.start_line, result.end_line);
              return (
                <article key={key} className="glass-card p-4 space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2 text-sm">
                        {href ? (
                          <a href={href} target="_blank" rel="noreferrer" className="text-blue-300 hover:underline break-all">
                            {result.path}:{result.start_line}-{result.end_line}
                          </a>
                        ) : (
                          <span className="break-all">{result.path}:{result.start_line}-{result.end_line}</span>
                        )}
                        <span className="status-pill info">{result.symbol}</span>
                        <span className="text-xs text-secondary">{result.language}</span>
                      </div>
                      {result.match_reasons && result.match_reasons.length > 0 && (
                        <div className="flex flex-wrap gap-1.5">
                          {result.match_reasons.map((reason) => (
                            <span key={reason} className="reason-chip">{reason}</span>
                          ))}
                        </div>
                      )}
                    </div>
                    <div className="flex items-center gap-2 text-xs text-secondary">
                      {typeof result.confidence === "number" && (
                        <span>conf {(result.confidence * 100).toFixed(0)}%</span>
                      )}
                      <button
                        type="button"
                        className="btn-secondary"
                        style={{ padding: "4px 10px", fontSize: "12px" }}
                        onClick={() => setExpanded((prev) => ({ ...prev, [key]: !isOpen }))}
                      >
                        {isOpen ? "Hide source" : "View source"}
                      </button>
                    </div>
                  </div>
                  {isOpen && (
                    <CodeExcerpt
                      text={result.text}
                      symbol={result.symbol}
                      startLine={result.start_line}
                      language={result.language}
                    />
                  )}
                </article>
              );
            })}
          </div>
        )}

        {!loading && searched && results.length === 0 && !error && (
          <p className="text-secondary text-sm">
            No matching code chunks were found. Make sure repository indexing has completed, or try broader keywords or remove the language filter.
          </p>
        )}
      </div>
    </section>
  );
}
