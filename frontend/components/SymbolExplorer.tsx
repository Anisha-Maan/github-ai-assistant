"use client";

import { useState } from "react";
import MermaidDiagram from "./MermaidDiagram";
import { getImpact, RepositoryAnalysis } from "../services/api";

export default function SymbolExplorer({ graph, repositoryUrl }: {
  graph: RepositoryAnalysis["code_graph"]; repositoryUrl: string;
}) {
  const symbols = graph.symbols ?? [];
  const [selected, setSelected] = useState(0);
  const [impact, setImpact] = useState<Array<{ file: string; symbol: string; line: number; depth: number }>>([]);
  const [error, setError] = useState("");
  const symbol = symbols[selected];
  if (!symbol) return null;
  const calls = (graph.symbol_calls ?? []).filter((call) =>
    (call.source_file === symbol.file && call.source_symbol === symbol.name) ||
    (call.target_file === symbol.file && call.target_symbol === symbol.name)).slice(0, 20);
  const names = [...new Set(calls.flatMap((call) => [
    `${call.source_file}: ${call.source_symbol}`, `${call.target_file}: ${call.target_symbol}`,
  ]))];
  const ids = new Map(names.map((name, index) => [name, `s${index}`]));
  const chart = ["graph LR", ...names.map((name) => `  ${ids.get(name)}["${name.replace(/[^\w./ : -]/g, "_")}"]`),
    ...calls.map((call) => `  ${ids.get(`${call.source_file}: ${call.source_symbol}`)} --> ${ids.get(`${call.target_file}: ${call.target_symbol}`)}`)].join("\n");
  async function inspect() {
    setError("");
    try { setImpact(await getImpact(repositoryUrl, symbol.file, symbol.name)); }
    catch (err) { setError(err instanceof Error ? err.message : "Impact analysis failed."); }
  }
  return <div className="mt-4 space-y-2">
    <h3>Function and class explorer</h3>
    <select className="text-black p-2" value={selected} onChange={(event) => { setSelected(Number(event.target.value)); setImpact([]); setError(""); }}>
      {symbols.map((item, index) => <option key={`${item.file}:${item.line}:${item.name}`} value={index}>{item.file} · {item.name}</option>)}
    </select>
    <p className="text-secondary">Lines {symbol.line}–{symbol.end_line} · {symbol.branches} observed branches</p>
    {calls.length > 0 ? <MermaidDiagram chart={chart} /> : <p>No resolved calls for this symbol.</p>}
    <button className="btn-secondary" onClick={inspect}>Find dependent symbols</button>
    {error && <p className="form-error">{error}</p>}
    {impact.map((item) => <p className="text-secondary" key={`${item.file}:${item.symbol}`}>{item.file}:{item.line} · {item.symbol} · depth {item.depth}</p>)}
  </div>;
}
