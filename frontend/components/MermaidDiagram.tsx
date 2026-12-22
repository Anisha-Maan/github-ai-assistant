"use client";

import { useEffect, useState } from "react";
import mermaid from "mermaid";

interface MermaidDiagramProps {
  chart: string;
}

let initialized = false;

export default function MermaidDiagram({ chart }: MermaidDiagramProps) {
  const [svgContent, setSvgContent] = useState<string>("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    if (!initialized) {
      mermaid.initialize({
        startOnLoad: false,
        theme: "dark",
        securityLevel: "strict",
        fontFamily: "Inter, sans-serif",
      });
      initialized = true;
    }

    const renderDiagram = async () => {
      if (!chart?.trim()) {
        if (active) {
          setSvgContent("");
          setError(null);
        }
        return;
      }
      try {
        const id = `mermaid-${Math.random().toString(36).slice(2, 11)}`;
        const cleanChart = chart.replace(/```mermaid\r?\n?/gi, "").replace(/```\r?\n?/g, "").trim();
        const { svg } = await mermaid.render(id, cleanChart);
        if (active) {
          setSvgContent(svg);
          setError(null);
        }
      } catch (err) {
        if (active) {
          setSvgContent("");
          setError(err instanceof Error ? err.message : "Failed to render diagram syntax.");
        }
      }
    };

    renderDiagram();
    return () => {
      active = false;
    };
  }, [chart]);

  if (error) {
    return (
      <div className="p-4 rounded border border-red-500/50 bg-red-500/10 text-red-300 text-sm">
        Failed to render architecture diagram: {error}
      </div>
    );
  }

  if (!svgContent) {
    return <p className="text-sm text-secondary p-4">Rendering diagram…</p>;
  }

  return (
    <div
      className="mermaid-container flex justify-center p-4 overflow-x-auto"
      dangerouslySetInnerHTML={{ __html: svgContent }}
    />
  );
}
