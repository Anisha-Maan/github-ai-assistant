"use client";

import { useState } from "react";

const SLASH_COMMENT_LANGS = new Set(["js", "jsx", "ts", "tsx", "mjs", "cjs", "java", "go", "rs", "c", "cpp", "h", "hpp", "cs", "kt", "kts", "scala", "swift", "php", "css", "scss"]);
const HASH_COMMENT_LANGS = new Set(["py", "pyi", "sh", "bash", "zsh", "rb", "yaml", "yml", "toml", "dockerfile", "makefile", "r"]);

const TOKENS_BASE =
  /("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`[^`]*`|\b(?:async|await|class|const|def|else|export|for|from|func|fn|function|if|impl|import|interface|let|new|package|private|pub|public|return|struct|throw|trait|type|var|void|while)\b)/g;

export default function CodeExcerpt({
  text,
  symbol,
  startLine,
  language,
}: {
  text: string;
  symbol: string;
  startLine: number;
  language?: string;
}) {
  const [copied, setCopied] = useState(false);
  const marker = symbol ? `Symbol: ${symbol}\n` : "";
  const afterSymbol = marker && text.includes(marker) ? text.split(marker, 2)[1] : text;
  const source = afterSymbol.split("\nStatic relationships:\n", 1)[0];
  const lang = (language || "").toLowerCase();
  const isSlash = SLASH_COMMENT_LANGS.has(lang);
  const isHash = HASH_COMMENT_LANGS.has(lang);

  async function copyCode() {
    try {
      await navigator.clipboard.writeText(source);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard may be unavailable in restricted contexts.
    }
  }

  return (
    <div className="relative mt-2">
      <div className="flex justify-end mb-1">
        <button
          type="button"
          className="btn-secondary"
          style={{ padding: "2px 8px", fontSize: "11px" }}
          onClick={copyCode}
        >
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre className="readme-content overflow-x-auto max-h-96" style={{ whiteSpace: "pre", margin: 0 }}>
        <code>
          {source.split("\n").map((line, index) => {
            const trimmed = line.trimStart();
            const isCommentLine =
              (isSlash && trimmed.startsWith("//")) ||
              (isHash && trimmed.startsWith("#")) ||
              (!isSlash && !isHash && (trimmed.startsWith("//") || trimmed.startsWith("#")));
            return (
              <span key={index} className="block">
                <span className="select-none text-secondary mr-3">{String(startLine + index).padStart(3, " ")}</span>
                {isCommentLine ? (
                  <span style={{ color: "#9ca3af" }}>{line}</span>
                ) : (
                  line.split(TOKENS_BASE).map((token, part) => {
                    const color = /^["'`]/.test(token) ? "#86d8a3" : part % 2 ? "#b6a0ff" : undefined;
                    return (
                      <span key={part} style={{ color }}>
                        {token}
                      </span>
                    );
                  })
                )}
              </span>
            );
          })}
        </code>
      </pre>
    </div>
  );
}
