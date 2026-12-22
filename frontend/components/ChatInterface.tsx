"use client";

import { useState, useRef, useEffect } from "react";
import ReactMarkdown from "react-markdown";
import { buildGitHubFileUrl, ChatMessage, sendChatMessage } from "../services/api";

export default function ChatInterface({ repositoryUrl }: { repositoryUrl?: string }) {
  const [isOpen, setIsOpen] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [history, setHistory] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape" && isOpen) setIsOpen(false);
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isOpen]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || isLoading) return;

    const userMessage: ChatMessage = { role: "user", content: input.trim() };
    setMessages((prev) => [...prev, userMessage]);
    setInput("");
    setIsLoading(true);

    try {
      const url = repositoryUrl || sessionStorage.getItem("repositoryUrl") || "";
      if (!url) {
        throw new Error("No repository URL is loaded.");
      }
      const response = await sendChatMessage(url, userMessage.content, history);

      let answerContent = response.answer;
      const citations = response.citations ?? [];
      answerContent = answerContent.replace(
        /\[([^\]\n]+?):(\d+)(?:-(\d+))?\]/g,
        (citation, path: string, first: string, last?: string) => {
          const start = Number(first);
          const end = Number(last || first);
          const verified = citations.some((item) => item.path === path && item.start_line <= start && end <= item.end_line);
          if (!verified) return citation;
          const href = buildGitHubFileUrl(url, path, start, end);
          return href ? `[${path}:${first}${last ? `-${last}` : ""}](${href})` : citation;
        }
      );

      if (response.citation_check?.invalid) {
        answerContent += "\n\n*Some citations could not be verified against the retrieved source and were removed.*";
      } else if (response.citation_check?.valid === 0 && citations.length) {
        answerContent += "\n\n*The answer contains no verified inline citations.*";
      }

      if (citations.length) {
        const lines = citations.map((citation) => {
          const href = buildGitHubFileUrl(url, citation.path, citation.start_line, citation.end_line);
          const label = `${citation.path}:${citation.start_line}-${citation.end_line}`;
          const link = href ? `[${label}](${href})` : label;
          const reason = citation.match_reasons?.[0] ? ` · ${citation.match_reasons[0]}` : "";
          return `- ${link} · ${citation.symbol}${reason}`;
        });
        answerContent += `\n\n**Retrieved source evidence**\n${lines.join("\n")}`;
      }

      const botMessage: ChatMessage = { role: "assistant", content: answerContent };
      setMessages((prev) => [...prev, botMessage]);
      // Keep clean conversation history without error messages.
      setHistory((prev) => [...prev, userMessage, { role: "assistant" as const, content: response.answer }].slice(-12));
    } catch (error) {
      const errorMessage: ChatMessage = {
        role: "assistant",
        content: `Error: ${error instanceof Error ? error.message : "Failed to get response"}`,
      };
      setMessages((prev) => [...prev, errorMessage]);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <>
      <button
        type="button"
        aria-label={isOpen ? "Close code chat" : "Open code chat"}
        onClick={() => setIsOpen(!isOpen)}
        className="chat-fab"
      >
        {isOpen ? "✕" : "💬"}
      </button>

      {isOpen && (
        <div role="dialog" aria-label="Repository code chat" className="chat-drawer">
          <div className="chat-header">
            <h3 className="font-semibold text-base flex items-center gap-2">
              <span>✨</span> Code Chat
            </h3>
            {messages.length > 0 && (
              <button
                type="button"
                className="text-xs text-secondary hover:text-white cursor-pointer"
                onClick={() => {
                  setMessages([]);
                  setHistory([]);
                }}
              >
                Clear
              </button>
            )}
          </div>

          <div className="chat-messages">
            {messages.length === 0 ? (
              <div className="h-full flex flex-col items-center justify-center text-center opacity-60 text-sm px-4">
                <span className="text-4xl mb-2">👋</span>
                <p>Ask me anything about this codebase!</p>
                <p className="mt-2 text-xs">I cite verified file paths and lines from the semantic index.</p>
              </div>
            ) : (
              messages.map((msg, idx) => (
                <div key={idx} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
                  <div
                    className={`max-w-[88%] p-3 rounded-2xl text-sm break-words ${
                      msg.role === "user" ? "text-white rounded-br-sm" : "rounded-bl-sm"
                    }`}
                    style={{
                      background: msg.role === "user" ? "var(--accent-gradient)" : "hsla(210, 40%, 98%, 0.08)",
                      color: msg.role === "user" ? "#fff" : "var(--text-primary)",
                      border: msg.role === "assistant" ? "1px solid var(--border-color)" : "none",
                    }}
                  >
                    <ReactMarkdown
                      components={{
                        a: ({ href, children }) => (
                          <a href={href} target="_blank" rel="noreferrer" className="text-blue-300 underline break-all">
                            {children}
                          </a>
                        ),
                      }}
                    >
                      {msg.content}
                    </ReactMarkdown>
                  </div>
                </div>
              ))
            )}
            {isLoading && (
              <div className="flex justify-start">
                <div className="p-3 rounded-2xl rounded-bl-sm" style={{ background: "hsla(210, 40%, 98%, 0.08)" }}>
                  <div className="flex gap-1">
                    <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: "0ms" }} />
                    <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: "150ms" }} />
                    <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: "300ms" }} />
                  </div>
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          <form onSubmit={handleSubmit} className="chat-input-bar">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about the code..."
              aria-label="Ask about the code"
              className="chat-input"
            />
            <button
              type="submit"
              aria-label="Send message"
              disabled={isLoading || !input.trim()}
              className="chat-send-btn"
            >
              ➤
            </button>
          </form>
        </div>
      )}
    </>
  );
}
