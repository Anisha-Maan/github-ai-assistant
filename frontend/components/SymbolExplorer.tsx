"use client";

import { useState } from "react";
import MermaidDiagram from "./MermaidDiagram";
import { buildGitHubFileUrl, getImpact, RepositoryAnalysis } from "../services/api";

export default function SymbolExplorer({
  graph,
  repositoryUrl,
}: {
  graph: RepositoryAnalysis["code_graph"];
  repositoryUrl: string;
}) {
  const symbols = graph.symbols ?? [];
  const [selected, setSelected] = useState(0);
  const [impact, setImpact] = useState<Array<{ file: string; symbol: string; line: number; depth: number }> | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const safeIndex = Math.min(selected, Math.max(0, symbols.length - 1));
  const symbol = symbols[safeIndex];
  if (!symbol) return null;

  const allCalls = (graph.symbol_calls ?? []).filter(
    (call) =>
      (call.source_file === symbol.file && call.source_symbol === symbol.name) ||
      (call.target_file === symbol.file && call.target_symbol === symbol.name)
  );
  const callers = allCalls.filter((c) => c.target_file === symbol.file && c.target_symbol === symbol.name);
  const callees = allCalls.filter((c) => c.source_file === symbol.file && c.source_symbol === symbol.name);
  const calls = allCalls.slice(0, 20);
  const names = [
    ...new Set(
      calls.flatMap((call) => [`${call.source_file}: ${call.source_symbol}`, `${call.target_file}: ${call.target_symbol}`])
    ),
  ];
  const ids = new Map(names.map((name, index) => [name, `s${index}`]));
  const chart = [
    "graph LR",
    ...names.map((name) => `  ${ids.get(name)}["${name.replace(/[^\w./ : -]/g, "_")}"]`),
    ...calls.map(
      (call) =>
        `  ${ids.get(`${call.source_file}: ${call.source_symbol}`)} --> ${ids.get(`${call.target_file}: ${call.target_symbol}`)}`
    ),
  ].join("\n");

  async function inspect() {
    setLoading(true);
    setError("");
    setImpact(null);
    try {
      setImpact(await getImpact(repositoryUrl, symbol.file, symbol.name));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Impact analysis failed.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mt-4 space-y-2 border-t pt-4" style={{ borderColor: "var(--border-color)" }}>
      <h3 className="font-semibold">Function and class explorer</h3>
      <select
        className="w-full max-w-xl"
        value={safeIndex}
        onChange={(event) => {
          setSelected(Number(event.target.value));
          setImpact(null);
          setError("");
        }}
      >
        {symbols.map((item, index) => (
          <option key={`${item.file}:${item.line}:${item.name}:${index}`} value={index}>
            {item.file} · {item.name} ({item.kind})
          </option>
        ))}
      </select>
      <p className="text-secondary text-sm">
        Lines {symbol.line}–{symbol.end_line} · {symbol.branches} observed branches · {callers.length} incoming / {callees.length} outgoing call{callees.length === 1 ? "" : "s"}
      </p>
      {calls.length > 0 ? (
        <>
          <MermaidDiagram chart={chart} />
          {allCalls.length > 20 && (
            <p className="text-xs text-secondary">Showing first 20 of {allCalls.length} observed calls.</p>
          )}
        </>
      ) : (
        <p className="text-sm text-secondary">No resolved calls for this symbol.</p>
      )}
      <button className="btn-secondary" onClick={inspect} disabled={loading}>
        {loading ? "Analyzing impact…" : "Find dependent symbols"}
      </button>
      {error && <p className="form-error">{error}</p>}
      {impact !== null && impact.length === 0 && (
        <p className="text-sm text-secondary">No reverse symbol dependencies observed in the saved graph.</p>
      )}
      {impact && impact.length > 0 && (
        <div className="space-y-1 text-sm">
          {impact.map((item, idx) => {
            const href = buildGitHubFileUrl(repositoryUrl, item.file, item.line);
            return (
              <p className="text-secondary" key={`${item.file}:${item.symbol}:${item.line}:${idx}`}>
                {href ? (
                  <a href={href} target="_blank" rel="noreferrer" className="text-blue-300 hover:underline">
                    {item.file}:{item.line}
                  </a>
                ) : (
                  <span>{item.file}:{item.line}</span>
                )}{" "}
                · {item.symbol} · depth {item.depth}
              </p>
            );
          })}
        </div>
      )}
    </div>
  );
}
