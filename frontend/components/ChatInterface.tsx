"use client";

import { useState, useRef, useEffect } from "react";
import ReactMarkdown from "react-markdown";
import { ChatMessage, sendChatMessage } from "../services/api";

export default function ChatInterface() {
  const [isOpen, setIsOpen] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, isLoading]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || isLoading) return;

    const userMessage: ChatMessage = { role: "user", content: input.trim() };
    setMessages((prev) => [...prev, userMessage]);
    setInput("");
    setIsLoading(true);

    try {
      const url = sessionStorage.getItem("repositoryUrl") || "";
      const response = await sendChatMessage(url, userMessage.content, messages);
      
      let answerContent = response.answer;
      if (url) {
        const [owner, repo] = new URL(url).pathname.split("/").filter(Boolean);
        answerContent = answerContent.replace(/\[([^\]\n]+?):(\d+)(?:-(\d+))?\]/g, (citation, path: string, first: string, last?: string) => {
          const start = Number(first);
          const end = Number(last || first);
          const verified = response.citations.some((item) => item.path === path && item.start_line <= start && end <= item.end_line);
          if (!verified) return citation;
          const encoded = path.split("/").map(encodeURIComponent).join("/");
          const anchor = `L${first}${last ? `-L${last}` : ""}`;
          return `[${path}:${first}${last ? `-${last}` : ""}](https://github.com/${encodeURIComponent(owner)}/${encodeURIComponent(repo.replace(/\.git$/, ""))}/blob/HEAD/${encoded}#${anchor})`;
        });
      }
      if (response.citation_check?.invalid) {
        answerContent += "\n\nSome citations could not be verified against the retrieved source.";
      } else if (response.citation_check?.valid === 0 && response.citations?.length) {
        answerContent += "\n\nThe answer contains no verified inline citations.";
      }
      if (response.citations?.length) {
        const repositoryUrl = sessionStorage.getItem("repositoryUrl") || "";
        const parsed = new URL(repositoryUrl);
        const [owner, repo] = parsed.pathname.split("/").filter(Boolean);
        const citations = response.citations.map((citation) => {
          const href = `https://github.com/${owner}/${repo.replace(/\.git$/, "")}/blob/HEAD/${citation.path.split("/").map(encodeURIComponent).join("/")}#L${citation.start_line}`;
          return `- [${citation.path}:${citation.start_line}-${citation.end_line}](${href}) · ${citation.symbol} · relevance ${citation.score}`;
        });
        answerContent += `\n\n**Retrieved source evidence**\n${citations.join("\n")}`;
      }

      const botMessage: ChatMessage = { role: "assistant", content: answerContent };
      setMessages((prev) => [...prev, botMessage]);
    } catch (error) {
      const errorMessage: ChatMessage = { 
        role: "assistant", 
        content: `Error: ${error instanceof Error ? error.message : "Failed to get response"}` 
      };
      setMessages((prev) => [...prev, errorMessage]);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <>
      {/* Floating Action Button */}
      <button
        onClick={() => setIsOpen(!isOpen)}
        className="fixed bottom-6 right-6 w-14 h-14 rounded-full bg-blue-600 hover:bg-blue-700 text-white shadow-lg flex items-center justify-center text-2xl z-50 transition-transform hover:scale-105"
        style={{ background: 'var(--accent-gradient)' }}
      >
        {isOpen ? "✕" : "💬"}
      </button>

      {/* Chat Window */}
      {isOpen && (
        <div 
          className="fixed bottom-24 right-6 w-96 h-[32rem] max-w-[calc(100vw-3rem)] rounded-2xl shadow-2xl flex flex-col overflow-hidden z-50 glass-card p-0"
          style={{ background: 'var(--glass-bg)', borderColor: 'var(--border-color)', backdropFilter: 'blur(20px)' }}
        >
          {/* Header */}
          <div className="p-4 border-b flex justify-between items-center" style={{ borderColor: 'var(--border-color)', background: 'hsla(0,0%,0%,0.2)' }}>
            <h3 className="font-semibold text-lg flex items-center gap-2">
              <span className="text-xl">✨</span> Code Chat
            </h3>
          </div>

          {/* Messages */}
          <div className="flex-1 overflow-y-auto p-4 space-y-4">
            {messages.length === 0 ? (
              <div className="h-full flex flex-col items-center justify-center text-center opacity-50 text-sm">
                <span className="text-4xl mb-2">👋</span>
                <p>Ask me anything about this codebase!</p>
                <p className="mt-2 text-xs">I can read files and explain the architecture.</p>
              </div>
            ) : (
              messages.map((msg, idx) => (
                <div 
                  key={idx} 
                  className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
                >
                  <div 
                    className={`max-w-[85%] p-3 rounded-2xl ${
                      msg.role === "user" 
                        ? "text-white rounded-br-sm" 
                        : "rounded-bl-sm"
                    }`}
                    style={{
                      background: msg.role === 'user' ? 'var(--accent-gradient)' : 'hsla(210, 40%, 98%, 0.1)',
                      color: msg.role === 'user' ? '#fff' : 'var(--text-primary)',
                      border: msg.role === 'assistant' ? '1px solid var(--border-color)' : 'none'
                    }}
                  >
                    <div className="text-sm prose prose-invert max-w-none">
                      <ReactMarkdown>{msg.content}</ReactMarkdown>
                    </div>
                  </div>
                </div>
              ))
            )}
            {isLoading && (
              <div className="flex justify-start">
                <div className="max-w-[85%] p-4 rounded-2xl rounded-bl-sm" style={{ background: 'hsla(210, 40%, 98%, 0.1)' }}>
                  <div className="flex gap-1">
                    <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '0ms' }}></div>
                    <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '150ms' }}></div>
                    <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" style={{ animationDelay: '300ms' }}></div>
                  </div>
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          {/* Input */}
          <form onSubmit={handleSubmit} className="p-3 border-t flex gap-2" style={{ borderColor: 'var(--border-color)', background: 'hsla(0,0%,0%,0.2)' }}>
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about the code..."
              className="flex-1 bg-transparent px-3 py-2 text-sm outline-none placeholder-gray-500 rounded-lg focus:ring-1 focus:ring-[var(--accent-primary)] transition-all"
              style={{ background: 'hsla(210, 40%, 98%, 0.05)', border: '1px solid var(--border-color)' }}
            />
            <button
              type="submit"
              disabled={isLoading || !input.trim()}
              className="p-2 rounded-lg text-white disabled:opacity-50 transition-all hover:scale-105 active:scale-95"
              style={{ background: 'var(--accent-gradient)' }}
            >
              ➤
            </button>
          </form>
        </div>
      )}
    </>
  );
}
