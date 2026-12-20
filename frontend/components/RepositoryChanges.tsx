"use client";

import { useState } from "react";
import { ChangeReport, getArchitectureChanges, getChanges, RepositoryAnalysis, reviewPullRequest } from "../services/api";

export default function RepositoryChanges({ repositoryUrl }: { repositoryUrl: string }) {
  const [report, setReport] = useState<ChangeReport | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const [prNumber, setPrNumber] = useState("");
  const [review, setReview] = useState("");
  const [base, setBase] = useState("");
  const [head, setHead] = useState("");
  const [graphChanges, setGraphChanges] = useState<{ added: RepositoryAnalysis["code_graph"]["edges"]; removed: RepositoryAnalysis["code_graph"]["edges"] } | null>(null);
  async function compare() {
    setLoading(true);
    setError("");
    try { setReport(await getChanges(repositoryUrl)); }
    catch (err) { setError(err instanceof Error ? err.message : "Comparison failed."); }
    finally { setLoading(false); }
  }
  async function reviewPr() {
    const number = Number(prNumber);
    if (!Number.isInteger(number) || number < 1) return;
    setLoading(true);
    setError("");
    try {
      const result = await reviewPullRequest(repositoryUrl, number);
      setReview([result.review, result.warning].filter(Boolean).join("\n\n"));
    } catch (err) { setError(err instanceof Error ? err.message : "Review failed."); }
    finally { setLoading(false); }
  }
  async function compareGraphs() {
    setLoading(true);
    setError("");
    setGraphChanges(null);
    try { setGraphChanges(await getArchitectureChanges(repositoryUrl, base.trim(), head.trim())); }
    catch (err) { setError(err instanceof Error ? err.message : "Graph comparison failed."); }
    finally { setLoading(false); }
  }
  return <section className="dashboard-section">
    <h2 className="section-title">Repository changes</h2>
    <div className="glass-card p-5 space-y-3">
      <button className="btn-secondary" onClick={compare} disabled={loading}>{loading ? "Comparing…" : "Check for updates"}</button>
      {error && <p className="form-error">{error}</p>}
      {report && <div>
        <p>Status · {report.status.replaceAll("_", " ")}</p>
        {report.base && <p className="text-secondary">Indexed {report.base.slice(0, 8)} · Current {report.head?.slice(0, 8)}</p>}
        {report.files.map((file) => <p key={file.path}>{file.status} · {file.path}</p>)}
        {report.affected_modules.length > 0 && <p className="text-secondary">Related modules to check · {report.affected_modules.join(", ")}</p>}
        {report.commits.map((commit) => <p key={commit.sha} className="text-secondary">{commit.sha.slice(0, 8)} · {commit.message}</p>)}
        {report.comparison_may_be_truncated && <p>GitHub may have truncated the file list.</p>}
      </div>}
      <div className="space-y-2">
        <h3>Compare saved architecture graphs</h3>
        <p className="text-secondary">Enter two fully indexed commit hashes.</p>
        <label>Base commit <input value={base} onChange={(e) => setBase(e.target.value)} /></label>
        <label>Head commit <input value={head} onChange={(e) => setHead(e.target.value)} /></label>
        <button className="btn-secondary" onClick={compareGraphs} disabled={loading || !base.trim() || !head.trim()}>Compare graphs</button>
        {graphChanges && <>
          <p>{graphChanges.added.length} relationships added · {graphChanges.removed.length} removed</p>
          {graphChanges.added.map((edge, i) => <p key={`added-${i}`}>+ {edge.source} → {edge.target} ({edge.kind})</p>)}
          {graphChanges.removed.map((edge, i) => <p key={`removed-${i}`}>− {edge.source} → {edge.target} ({edge.kind})</p>)}
        </>}
      </div>
      <div className="space-y-2">
        <label>Pull request number <input type="number" min="1" value={prNumber} onChange={(e) => setPrNumber(e.target.value)} /></label>
        <button className="btn-secondary" onClick={reviewPr} disabled={loading || !prNumber}>Review pull request</button>
        {review && <pre className="readme-content" style={{ whiteSpace: "pre-wrap" }}>{review}</pre>}
      </div>
    </div>
  </section>;
}
