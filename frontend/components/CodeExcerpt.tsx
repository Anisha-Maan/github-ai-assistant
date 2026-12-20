const TOKENS = /("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`[^`]*`|\/\/[^\n]*|#[^\n]*|\b(?:async|await|class|const|def|else|export|for|from|function|if|import|interface|let|new|return|throw|type|while|public|private|void)\b)/g;

export default function CodeExcerpt({ text, symbol, startLine }: { text: string; symbol: string; startLine: number }) {
  const marker = `Symbol: ${symbol}\n`;
  const source = text.includes(marker) ? text.split(marker, 2)[1].split("\nStatic relationships:\n", 1)[0] : text;
  return <pre className="readme-content overflow-x-auto mt-2" style={{ whiteSpace: "pre" }}>
    <code>{source.split("\n").map((line, index) => <span key={index} className="block">
      <span className="select-none text-secondary mr-3">{String(startLine + index).padStart(3, " ")}</span>
      {line.split(TOKENS).map((token, part) => {
        const color = /^["'`]/.test(token) ? "#86d8a3" : /^(\/\/|#)/.test(token) ? "#9ca3af" : part % 2 ? "#b6a0ff" : undefined;
        return <span key={part} style={{ color }}>{token}</span>;
      })}
    </span>)}</code>
  </pre>;
}
