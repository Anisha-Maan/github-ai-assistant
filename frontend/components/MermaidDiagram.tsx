"use client";

import { useEffect, useRef, useState } from "react";
import mermaid from "mermaid";

interface MermaidDiagramProps {
  chart: string;
}

export default function MermaidDiagram({ chart }: MermaidDiagramProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [svgContent, setSvgContent] = useState<string>("");
  const [error, setError] = useState<boolean>(false);

  useEffect(() => {
    // Initialize mermaid with dark mode theme to match our UI
    mermaid.initialize({
      startOnLoad: false,
      theme: "dark",
      securityLevel: "loose",
      fontFamily: "Inter, sans-serif",
    });

    const renderDiagram = async () => {
      if (containerRef.current && chart) {
        try {
          // Add a unique ID for the mermaid render
          const id = `mermaid-${Math.random().toString(36).substr(2, 9)}`;
          // Clean the chart string just in case the AI added markdown blocks
          const cleanChart = chart.replace(/```mermaid\n?/g, "").replace(/```\n?/g, "").trim();
          
          const { svg } = await mermaid.render(id, cleanChart);
          setSvgContent(svg);
          setError(false);
        } catch (err) {
          console.error("Mermaid rendering failed:", err);
          setError(true);
        }
      }
    };

    renderDiagram();
  }, [chart]);

  if (error) {
    return (
      <div className="p-4 rounded border border-red-500 bg-red-500/10 text-red-500 text-sm">
        Failed to render architecture diagram.
      </div>
    );
  }

  return (
    <div 
      ref={containerRef}
      className="mermaid-container flex justify-center p-4 overflow-x-auto"
      dangerouslySetInnerHTML={{ __html: svgContent }}
    />
  );
}
