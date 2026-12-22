"use client";

import { useState } from "react";
import ReactMarkdown from "react-markdown";
import {
  ArchitectureChanges,
  ChangeReport,
  getArchitectureChanges,
  getChanges,
  reviewPullRequest,
} from "../services/api";

export default function RepositoryChanges({ repositoryUrl }: { repositoryUrl: string }) {
  const [report, setReport] = useState<ChangeReport | null>(null);
  const [changeError, setChangeError] = useState("");
  const [comparing, setComparing] = useState(false);

  const [base, setBase] = useState("");
  const [head, setHead] = useState("");
  const [graphChanges, setGraphChanges] = useState<ArchitectureChanges | null>(null);
  const [graphError, setGraphError] = useState("");
  const [comparingGraphs, setComparingGraphs] = useState(false);

  const [prNumber, setPrNumber] = useState("");
  const [review, setReview] = useState("");
  const [reviewedFiles, setReviewedFiles] = useState<string[]>([]);
  const [dependents, setDependents] = useState<string[]>([]);
  const [prError, setPrError] = useState("");
  const [reviewingPr, setReviewingPr] = useState(false);

  async function compare() {
    setComparing(true);
    setChangeError("");
    try {
      const next = await getChanges(repositoryUrl);
      setReport(next);
      if (next.base && !base) setBase(next.base);
      if (next.head && !head) setHead(next.head);
    } catch (err) {
      setReport(null);
      setChangeError(err instanceof Error ? err.message : "Comparison failed.");
    } finally {
      setComparing(false);
    }
  }

  async function reviewPr() {
    const number = Number(prNumber);
    if (!Number.isInteger(number) || number < 1) {
      setPrError("Enter a valid positive pull request number.");
      return;
    }
    setReviewingPr(true);
    setPrError("");
    setReview("");
    setReviewedFiles([]);
    setDependents([]);
    try {
      const result = await reviewPullRequest(repositoryUrl, number);
      setReview([result.review, result.warning].filter(Boolean).join("\n\n"));
      setReviewedFiles(result.files ?? []);
      setDependents(result.dependent_modules ?? []);
    } catch (err) {
      setPrError(err instanceof Error ? err.message : "Review failed.");
    } finally {
      setReviewingPr(false);
    }
  }

  async function compareGraphs() {
    if (!base.trim() || !head.trim()) return;
    setComparingGraphs(true);
    setGraphError("");
    setGraphChanges(null);
    try {
      setGraphChanges(await getArchitectureChanges(repositoryUrl, base.trim(), head.trim()));
    } catch (err) {
      setGraphError(err instanceof Error ? err.message : "Graph comparison failed.");
    } finally {
      setComparingGraphs(false);
    }
  }

  return (
    <section className="dashboard-section" id="changes">
      <h2 className="section-title">Repository changes &amp; PR review</h2>
      <div className="glass-card p-5 space-y-5">
        <div className="space-y-2">
          <button className="btn-secondary" onClick={compare} disabled={comparing}>
            {comparing ? "Comparing…" : "Check for updates"}
          </button>
          {changeError && <p className="form-error">{changeError}</p>}
          {report && (
            <div className="space-y-2 text-sm">
              <p>
                Status: <span className={report.status === "current" ? "status-pill ok" : "status-pill warn"}>{report.status.replaceAll("_", " ")}</span>
              </p>
              {report.status === "current" && report.files.length === 0 && (
                <p className="text-secondary">Your index matches the latest commit on the default branch.</p>
              )}
              {report.base && (
                <p className="text-secondary">Indexed {report.base.slice(0, 8)} · Current {report.head?.slice(0, 8)}</p>
              )}
              {report.files.map((file) => (
                <p key={`${file.status}-${file.path}`}>
                  <span className="status-pill mr-2">{file.status}</span>
                  {file.previous_path ? `${file.previous_path} → ${file.path}` : file.path}
                </p>
              ))}
              {report.affected_modules.length > 0 && (
                <p className="text-secondary">Related modules to check: {report.affected_modules.join(", ")}</p>
              )}
              {report.commits.map((commit) => (
                <p key={commit.sha} className="text-secondary">
                  {commit.sha.slice(0, 8)} · {commit.message}
                  {commit.author ? ` (${commit.author})` : ""}
                </p>
              ))}
              {report.comparison_may_be_truncated && <p className="text-xs text-yellow-300">GitHub may have truncated the file list.</p>}
            </div>
          )}
        </div>

        <div className="space-y-2 border-t pt-4" style={{ borderColor: "var(--border-color)" }}>
          <h3 className="font-semibold">Compare saved architecture graphs</h3>
          <p className="text-secondary text-sm">Enter two fully indexed commit hashes.</p>
          <div className="grid gap-2 md:grid-cols-2">
            <label className="text-sm text-secondary space-y-1">
              <span>Base commit</span>
              <input className="field-input" value={base} onChange={(e) => setBase(e.target.value)} placeholder="abc1234..." />
            </label>
            <label className="text-sm text-secondary space-y-1">
              <span>Head commit</span>
              <input className="field-input" value={head} onChange={(e) => setHead(e.target.value)} placeholder="def5678..." />
            </label>
          </div>
          <button className="btn-secondary" onClick={compareGraphs} disabled={comparingGraphs || !base.trim() || !head.trim()}>
            {comparingGraphs ? "Comparing…" : "Compare graphs"}
          </button>
          {graphError && <p className="form-error">{graphError}</p>}
          {graphChanges && (
            <div className="text-sm space-y-1">
              <p>
                {graphChanges.added.length} relationships added · {graphChanges.removed.length} removed
                {(graphChanges.routes_added?.length || graphChanges.routes_removed?.length)
                  ? ` · ${graphChanges.routes_added?.length ?? 0} routes added / ${graphChanges.routes_removed?.length ?? 0} removed`
                  : ""}
              </p>
              {graphChanges.added.length === 0 && graphChanges.removed.length === 0 && (
                <p className="text-secondary">No architectural relationship changes detected.</p>
              )}
              {graphChanges.added.map((edge, i) => (
                <p key={`added-${i}`} className="text-green-300">+ {edge.source} → {edge.target} ({edge.kind})</p>
              ))}
              {graphChanges.removed.map((edge, i) => (
                <p key={`removed-${i}`} className="text-red-300">− {edge.source} → {edge.target} ({edge.kind})</p>
              ))}
            </div>
          )}
        </div>

        <div className="space-y-2 border-t pt-4" style={{ borderColor: "var(--border-color)" }}>
          <h3 className="font-semibold">Pull request review</h3>
          <div className="flex flex-wrap items-end gap-2">
            <label className="text-sm text-secondary space-y-1">
              <span>Pull request number</span>
              <input
                className="field-input"
                style={{ width: "160px" }}
                type="number"
                min="1"
                value={prNumber}
                onChange={(e) => setPrNumber(e.target.value)}
                placeholder="42"
              />
            </label>
            <button className="btn-secondary" onClick={reviewPr} disabled={reviewingPr || !prNumber}>
              {reviewingPr ? "Reviewing…" : "Review pull request"}
            </button>
          </div>
          {prError && <p className="form-error">{prError}</p>}
          {reviewedFiles.length > 0 && (
            <p className="text-xs text-secondary">Reviewed files ({reviewedFiles.length}): {reviewedFiles.slice(0, 10).join(", ")}{reviewedFiles.length > 10 ? "…" : ""}</p>
          )}
          {dependents.length > 0 && (
            <p className="text-xs text-secondary">Potentially impacted modules: {dependents.join(", ")}</p>
          )}
          {review && (
            <div className="glass-card p-4 text-sm space-y-2">
              <ReactMarkdown>{review}</ReactMarkdown>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
