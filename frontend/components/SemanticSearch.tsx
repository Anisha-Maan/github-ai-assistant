"use client";

import { FormEvent, useState } from "react";
import { SearchResult, searchRepository } from "../services/api";
import CodeExcerpt from "./CodeExcerpt";

export default function SemanticSearch({ repositoryUrl }: { repositoryUrl: string }) {
  const [query, setQuery] = useState("");
  const [language, setLanguage] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (query.trim().length < 2 || loading) return;
    setLoading(true);
    setError("");
    try {
      setResults(await searchRepository(repositoryUrl, query.trim(), language));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Semantic search failed.");
    } finally {
      setLoading(false);
    }
  }

  return <section className="dashboard-section">
    <h2 className="section-title">Semantic code search</h2>
    <div className="glass-card p-5">
      <form onSubmit={submit} className="repository-form">
        <div className="input-wrapper">
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Describe the code you want to find" />
          <button className="btn-primary" disabled={loading || query.trim().length < 2}>{loading ? "Searching…" : "Search code"}</button>
        </div>
        <label className="text-secondary">Language extension (optional)
          <input value={language} onChange={(event) => setLanguage(event.target.value.trim().toLowerCase())} placeholder="py, ts, tsx" />
        </label>
      </form>
      {error && <p className="form-error">{error}</p>}
      {results.length > 0 && <div className="mt-4 space-y-3">{results.map((result) => {
        const parsed = new URL(repositoryUrl);
        const [owner, repo] = parsed.pathname.split("/").filter(Boolean);
        const href = `https://github.com/${owner}/${repo}/blob/HEAD/${result.path}#L${result.start_line}`;
        return <article key={`${result.path}:${result.start_line}`} className="glass-card p-4">
          <a href={href} target="_blank" rel="noreferrer" className="text-blue-300">{result.path}:{result.start_line}-{result.end_line}</a>
          <span className="text-secondary"> · {result.symbol} · relevance {result.score}</span>
          <CodeExcerpt text={result.text} symbol={result.symbol} startLine={result.start_line} />
        </article>;
      })}</div>}
      {!loading && query && results.length === 0 && !error && <p className="text-secondary mt-4">No semantic matches yet. Analyze the repository to build its code index.</p>}
    </div>
  </section>;
}
