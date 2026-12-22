"use client";

import { FormEvent, useMemo, useState } from "react";
import ReactMarkdown from "react-markdown";
import { ArtifactKind, ArtifactResult, buildGitHubFileUrl, FileTreeNode, generateArtifact } from "../services/api";

type Framework = "pytest" | "vitest" | "jest";
const labels: Record<ArtifactKind, string> = {
  review: "Code quality review",
  tests: "Generate tests",
  refactor: "Propose a refactor",
  documentation: "Generate documentation",
};

function download(text: string, filename: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function collectFiles(nodes: FileTreeNode[]): string[] {
  const paths: string[] = [];
  for (const node of nodes) {
    if (node.type === "file") paths.push(node.path);
    else if (node.children?.length) paths.push(...collectFiles(node.children));
  }
  return paths.slice(0, 500);
}

function severityPill(severity: string): string {
  if (severity === "critical" || severity === "high") return "status-pill danger";
  if (severity === "medium") return "status-pill warn";
  return "status-pill info";
}

export default function DeveloperWorkflows({
  repositoryUrl,
  fileTree = [],
}: {
  repositoryUrl: string;
  fileTree?: FileTreeNode[];
}) {
  const [kind, setKind] = useState<ArtifactKind>("review");
  const [path, setPath] = useState("");
  const [instruction, setInstruction] = useState("");
  const [framework, setFramework] = useState<Framework>("pytest");
  const [result, setResult] = useState<ArtifactResult | null>(null);
  const [history, setHistory] = useState<Array<{ id: string; item: ArtifactResult }>>([]);
  const [approved, setApproved] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const availableFiles = useMemo(() => collectFiles(fileTree), [fileTree]);

  function handleKindChange(next: ArtifactKind) {
    setKind(next);
    if (next !== "documentation" && path === "__repository__") {
      setPath("");
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!path.trim() || loading) return;
    setLoading(true);
    setError("");
    setApproved(false);
    setResult(null);
    try {
      const generated = await generateArtifact({
        repository_url: repositoryUrl,
        kind,
        file_path: path.trim(),
        instruction,
        test_framework: framework,
      });
      setResult(generated);
      setHistory((previous) => [{ id: `${Date.now()}-${Math.random()}`, item: generated }, ...previous].slice(0, 20));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Generation failed.");
    } finally {
      setLoading(false);
    }
  }

  const downloadBase = result?.target_path?.split("/").pop() || result?.file_path.split("/").pop() || "artifact";

  return (
    <section className="dashboard-section" id="workflows">
      <h2 className="section-title">Developer workflows</h2>
      <div className="glass-card p-5 space-y-4">
        <form onSubmit={submit} className="space-y-3">
          <div className="grid gap-3 md:grid-cols-2">
            <label className="block text-sm text-secondary space-y-1">
              <span>Workflow</span>
              <select className="block w-full" value={kind} onChange={(e) => handleKindChange(e.target.value as ArtifactKind)}>
                {Object.entries(labels).map(([value, label]) => (
                  <option key={value} value={value}>{label}</option>
                ))}
              </select>
            </label>
            {kind === "tests" && (
              <label className="block text-sm text-secondary space-y-1">
                <span>Test framework</span>
                <select className="block w-full" value={framework} onChange={(e) => setFramework(e.target.value as Framework)}>
                  <option value="pytest">pytest</option>
                  <option value="vitest">Vitest</option>
                  <option value="jest">Jest</option>
                </select>
              </label>
            )}
          </div>

          <label className="block text-sm text-secondary space-y-1">
            <span>Source file path</span>
            <input
              list="workflow-file-options"
              className="field-input"
              value={path}
              onChange={(e) => setPath(e.target.value)}
              placeholder="app/services/example.py"
              required
            />
            {availableFiles.length > 0 && (
              <datalist id="workflow-file-options">
                {availableFiles.map((filePath) => (
                  <option key={filePath} value={filePath} />
                ))}
              </datalist>
            )}
          </label>

          {kind === "documentation" && (
            <button type="button" className="btn-secondary" onClick={() => setPath("__repository__")}>
              Document entire repository
            </button>
          )}

          <label className="block text-sm text-secondary space-y-1">
            <span>Instructions (optional)</span>
            <textarea
              className="field-input"
              rows={2}
              value={instruction}
              onChange={(e) => setInstruction(e.target.value)}
              placeholder="Describe the focus of this review, test suite, or refactor..."
            />
          </label>

          <button className="btn-primary" disabled={loading || !path.trim()}>
            {loading ? "Generating…" : "Generate for review"}
          </button>
        </form>

        {error && <p className="form-error">{error}</p>}

        {result && (
          <article className="space-y-3 border-t pt-4" style={{ borderColor: "var(--border-color)" }}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-semibold">
                {labels[result.kind]} · {result.file_path}
              </h3>
              <span className="status-pill info">AI suggestion</span>
            </div>
            <p className="text-secondary text-sm">{result.explanation}</p>

            {result.kind === "review" && result.findings.length === 0 && (
              <p className="text-sm text-green-300">No verified findings were reported for this file.</p>
            )}

            {result.findings.map((finding, index) => {
              const href = buildGitHubFileUrl(repositoryUrl, result.file_path, finding.line);
              return (
                <div key={`${finding.line}-${index}`} className="glass-card p-3 space-y-2">
                  <div className="flex flex-wrap items-center gap-2 text-sm">
                    <span className={severityPill(finding.severity)}>{finding.severity}</span>
                    {finding.category && <span className="status-pill">{finding.category}</span>}
                    {href ? (
                      <a href={href} target="_blank" rel="noreferrer" className="text-blue-300 hover:underline">
                        Line {finding.line}
                      </a>
                    ) : (
                      <span>Line {finding.line}</span>
                    )}
                  </div>
                  <pre className="readme-content text-xs overflow-x-auto" style={{ whiteSpace: "pre-wrap" }}>{finding.evidence}</pre>
                  <p className="text-sm">{finding.explanation}</p>
                  <p className="text-sm text-secondary">Fix: {finding.suggestion}</p>
                </div>
              );
            })}

            {result.kind === "documentation" && result.content && (
              <div className="glass-card p-4 text-sm space-y-2">
                <ReactMarkdown>{result.content}</ReactMarkdown>
              </div>
            )}

            {result.kind !== "documentation" && (result.diff || result.content) && (
              <pre className="readme-content text-xs" style={{ whiteSpace: "pre-wrap", maxHeight: 480, overflow: "auto" }}>
                {result.diff || result.content}
              </pre>
            )}

            <div className="flex flex-wrap gap-2">
              {result.diff && (
                <button className="btn-secondary" onClick={() => setApproved(true)} disabled={approved}>
                  {approved ? "Proposal approved for download" : "Approve proposal"}
                </button>
              )}
              {result.diff && approved && (
                <button className="btn-primary" onClick={() => download(result.diff!, `${downloadBase}.patch`)}>
                  Download Git diff
                </button>
              )}
              {result.content && result.kind === "tests" && (
                <button className="btn-secondary" onClick={() => download(result.content, downloadBase)}>
                  Download test file
                </button>
              )}
              {result.kind === "documentation" && result.content && (
                <button className="btn-primary" onClick={() => download(result.content, `${downloadBase}.md`)}>
                  Download Markdown
                </button>
              )}
              {result.kind === "review" && result.findings.length > 0 && (
                <button
                  className="btn-secondary"
                  onClick={() =>
                    download(
                      `# Code review: ${result.file_path}\n\n${result.explanation}\n\n` +
                        result.findings
                          .map((f) => `## ${f.severity.toUpperCase()} · line ${f.line}\n\n\`\`\`\n${f.evidence}\n\`\`\`\n\n${f.explanation}\n\nFix: ${f.suggestion}`)
                          .join("\n\n"),
                      `code-review-${downloadBase}.md`
                    )
                  }
                >
                  Download review report
                </button>
              )}
            </div>
          </article>
        )}

        {history.length > 0 && (
          <details className="text-sm">
            <summary className="cursor-pointer text-secondary">Results in this session ({history.length})</summary>
            <div className="mt-2 space-y-1">
              {history.map(({ id, item }) => (
                <button
                  key={id}
                  type="button"
                  className="block text-left text-secondary hover:text-white cursor-pointer"
                  onClick={() => {
                    setResult(item);
                    setApproved(false);
                  }}
                >
                  {labels[item.kind]} · {item.file_path}
                </button>
              ))}
            </div>
          </details>
        )}
      </div>
    </section>
  );
}
