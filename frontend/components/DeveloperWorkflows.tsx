"use client";

import { FormEvent, useState } from "react";
import { ArtifactKind, ArtifactResult, generateArtifact } from "../services/api";

type Framework = "pytest" | "vitest" | "jest";
const labels: Record<ArtifactKind, string> = {
  review: "Code quality review", tests: "Generate tests", refactor: "Propose a refactor", documentation: "Generate documentation",
};

function download(text: string, filename: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export default function DeveloperWorkflows({ repositoryUrl }: { repositoryUrl: string }) {
  const [kind, setKind] = useState<ArtifactKind>("review");
  const [path, setPath] = useState("");
  const [instruction, setInstruction] = useState("");
  const [framework, setFramework] = useState<Framework>("pytest");
  const [result, setResult] = useState<ArtifactResult | null>(null);
  const [history, setHistory] = useState<ArtifactResult[]>([]);
  const [approved, setApproved] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!path.trim() || loading) return;
    setLoading(true);
    setError("");
    setApproved(false);
    try {
      const generated = await generateArtifact({ repository_url: repositoryUrl, kind, file_path: path.trim(), instruction, test_framework: framework });
      setResult(generated);
      setHistory((previous) => [generated, ...previous].slice(0, 20));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Generation failed.");
    } finally {
      setLoading(false);
    }
  }

  return <section className="dashboard-section">
    <h2 className="section-title">Developer workflows</h2>
    <div className="glass-card p-5 space-y-4">
      <form onSubmit={submit} className="space-y-3">
        <label className="block">Workflow
          <select className="block text-black p-2" value={kind} onChange={(e) => setKind(e.target.value as ArtifactKind)}>
            {Object.entries(labels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </label>
        <label className="block">Source file path
          <input className="block w-full" value={path} onChange={(e) => setPath(e.target.value)} placeholder="app/services/example.py" required />
        </label>
        {kind === "documentation" && <button type="button" className="btn-secondary" onClick={() => setPath("__repository__")}>Document repository</button>}
        {kind === "tests" && <label className="block">Test framework
          <select className="block text-black p-2" value={framework} onChange={(e) => setFramework(e.target.value as Framework)}>
            <option value="pytest">pytest</option><option value="vitest">Vitest</option><option value="jest">Jest</option>
          </select>
        </label>}
        <label className="block">Instructions
          <input className="block w-full" value={instruction} onChange={(e) => setInstruction(e.target.value)} placeholder="Describe the focus of this request" />
        </label>
        <button className="btn-primary" disabled={loading || !path.trim()}>{loading ? "Generating…" : "Generate for review"}</button>
      </form>
      {error && <p className="form-error">{error}</p>}
      {result && <article className="space-y-3">
        <h3>{labels[result.kind]} · {result.file_path}</h3>
        <p>{result.explanation}</p>
        {result.findings.map((finding, index) => <div key={index} className="glass-card p-3">
          <strong>AI suggestion · {finding.severity} · line {finding.line}</strong>
          <pre className="readme-content">{finding.evidence}</pre>
          <p>{finding.explanation}</p><p>{finding.suggestion}</p>
        </div>)}
        {(result.diff || result.content) && <pre className="readme-content" style={{ whiteSpace: "pre-wrap", maxHeight: 480, overflow: "auto" }}>{result.diff || result.content}</pre>}
        {result.diff && <button className="btn-secondary" onClick={() => setApproved(true)} disabled={approved}>{approved ? "Proposal approved for download" : "Approve proposal"}</button>}
        {result.diff && approved && <button className="btn-primary" onClick={() => download(result.diff!, "proposal.patch")}>Download Git diff</button>}
        {result.kind === "documentation" && <button className="btn-primary" onClick={() => download(result.content, "documentation.md")}>Download Markdown</button>}
        {result.kind === "review" && <button className="btn-secondary" onClick={() => download(
          `# Code review: ${result.file_path}\n\n${result.explanation}\n\n` + result.findings.map((finding) =>
            `## ${finding.severity} · line ${finding.line}\n\n${finding.evidence}\n\n${finding.explanation}\n\n${finding.suggestion}`
          ).join("\n\n"), "code-review.md"
        )}>Download review report</button>}
      </article>}
      {history.length > 0 && <details><summary>Results in this session</summary>
        {history.map((item, index) => <button key={index} className="block text-secondary" onClick={() => { setResult(item); setApproved(false); }}>{labels[item.kind]} · {item.file_path}</button>)}
      </details>}
    </div>
  </section>;
}
