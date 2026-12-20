"use client";

import MermaidDiagram from "./MermaidDiagram";
import type { RepositoryAnalysis } from "../services/api";

export default function DependencyGraph({ graph }: { graph: RepositoryAnalysis["code_graph"] }) {
  const paths = [...new Set(graph.edges.flatMap((edge) => [edge.source, edge.target]))].slice(0, 40);
  const ids = new Map(paths.map((path, index) => [path, `m${index}`]));
  const nodes = paths.map((path) => `  ${ids.get(path)}["${path.replace(/[^\w./ -]/g, "_")}"]`);
  const links = [...new Set(graph.edges
    .filter((edge) => ids.has(edge.source) && ids.has(edge.target))
    .map((edge) => `  ${ids.get(edge.source)} --> ${ids.get(edge.target)}`))];
  if (!links.length) return <p className="text-secondary">No module relationships were detected.</p>;
  return <MermaidDiagram chart={["graph TD", ...nodes, ...links].join("\n")} />;
}
