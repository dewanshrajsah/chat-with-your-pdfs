import { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  ArrowUp,
  Bot,
  FileText,
  Sparkles,
  X,
} from "lucide-react";
import Message from "./Message";

const EXAMPLE_PROMPTS = [
  "Summarize this document",
  "What are the key topics?",
  "Explain the main concept in simple words",
];

export default function Chat({
  messages,
  isAsking,
  error,
  onDismissError,
  onSend,
  onOpenPdf,
}) {
  const [input, setInput] = useState("");
  const bottomRef = useRef(null);
  const inputRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, isAsking]);

  useEffect(() => {
    if (!isAsking) {
      inputRef.current?.focus();
    }
  }, [isAsking]);

  function handleSubmit(e) {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || isAsking) return;
    onSend(trimmed);
    setInput("");
  }

  function handleExampleClick(prompt) {
    setInput(prompt);
    inputRef.current?.focus();
  }

  return (
    <div className="flex-1 flex flex-col min-w-0 min-h-0 overflow-hidden">
      <div className="flex-1 min-h-0 overflow-y-auto px-4 md:px-6 py-6">
        <div className="mx-auto max-w-3xl space-y-5">
          {messages.length === 0 && !isAsking && (
            <div className="flex flex-col items-center justify-center text-center py-12 md:py-16 px-4">
              <div className="mb-5 flex h-16 w-16 items-center justify-center rounded-3xl bg-gradient-to-br from-indigo-500/20 via-violet-500/20 to-fuchsia-500/15 border border-indigo-400/30 shadow-lg shadow-indigo-500/15">
                <FileText className="h-8 w-8 text-indigo-600 dark:text-indigo-400" />
              </div>

              <h2 className="text-2xl md:text-3xl font-semibold tracking-tight text-slate-900 dark:text-white">
                Chat with your PDFs
              </h2>
              <p className="mt-2 max-w-md text-sm text-slate-600 dark:text-slate-400">
                Upload a PDF in the sidebar and ask questions to get grounded answers with page-level citations.
              </p>

              <div className="mt-8 flex flex-wrap items-center justify-center gap-2.5 max-w-xl">
                {EXAMPLE_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => handleExampleClick(prompt)}
                    className="group inline-flex items-center gap-2 rounded-2xl border border-slate-200/90 dark:border-white/10 bg-white/80 dark:bg-white/[0.04] px-4 py-2.5 text-xs font-medium text-slate-700 dark:text-slate-200 shadow-xs hover:border-indigo-400/60 dark:hover:border-indigo-400/40 hover:bg-indigo-50/70 dark:hover:bg-indigo-500/10 hover:text-indigo-700 dark:hover:text-indigo-200 transition-all cursor-pointer"
                  >
                    <Sparkles className="h-3.5 w-3.5 text-indigo-500 dark:text-indigo-400 group-hover:scale-110 transition-transform" />
                    <span>{prompt}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((msg, idx) => (
            <Message key={msg.id ?? idx} message={msg} onOpenPdf={onOpenPdf} />
          ))}

          {isAsking && (
            <div className="flex items-start gap-3 justify-start">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-indigo-500/20 to-violet-500/20 border border-indigo-400/30 text-indigo-600 dark:text-indigo-300 shadow-xs mt-0.5">
                <Bot className="h-4 w-4" />
              </div>
              <div
                aria-label="Generating answer"
                className="rounded-2xl rounded-tl-sm bg-white/90 dark:bg-slate-900/75 border border-slate-200/80 dark:border-white/10 backdrop-blur-md px-4 py-3.5 shadow-sm flex items-center gap-1.5"
              >
                <span
                  className="h-2 w-2 rounded-full bg-indigo-500 dark:bg-indigo-400 animate-typing-dot"
                  style={{ animationDelay: "0ms" }}
                />
                <span
                  className="h-2 w-2 rounded-full bg-indigo-500 dark:bg-indigo-400 animate-typing-dot"
                  style={{ animationDelay: "150ms" }}
                />
                <span
                  className="h-2 w-2 rounded-full bg-violet-500 dark:bg-violet-400 animate-typing-dot"
                  style={{ animationDelay: "300ms" }}
                />
              </div>
            </div>
          )}

          {error && (
            <div className="flex items-center justify-between gap-3 rounded-2xl bg-rose-50/90 dark:bg-rose-950/50 border border-rose-200 dark:border-rose-500/30 px-4 py-3 text-xs text-rose-700 dark:text-rose-300 shadow-sm backdrop-blur-md">
              <div className="flex items-center gap-2.5 min-w-0">
                <AlertCircle className="h-4 w-4 shrink-0 text-rose-600 dark:text-rose-400" />
                <span className="leading-relaxed">{error}</span>
              </div>
              <button
                type="button"
                onClick={onDismissError}
                aria-label="Dismiss error"
                className="shrink-0 flex h-6 w-6 items-center justify-center rounded-lg text-rose-500 hover:bg-rose-200/60 dark:hover:bg-rose-500/20 transition-colors cursor-pointer"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          )}

          <div ref={bottomRef} />
        </div>
      </div>

      <div className="shrink-0 px-4 md:px-6 pb-5 pt-2">
        <form
          onSubmit={handleSubmit}
          className="mx-auto max-w-3xl flex items-center gap-2 rounded-full bg-white/85 dark:bg-slate-900/80 backdrop-blur-xl border border-slate-200/90 dark:border-white/10 p-1.5 pl-5 shadow-xl shadow-slate-900/10 dark:shadow-black/40 focus-within:ring-2 focus-within:ring-indigo-500/50 focus-within:border-indigo-400/60 transition-all"
        >
          <input
            ref={inputRef}
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask a question about your PDFs..."
            disabled={isAsking}
            autoFocus
            className="flex-1 bg-transparent py-2 text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:outline-none disabled:opacity-60"
          />
          <button
            type="submit"
            disabled={isAsking || !input.trim()}
            aria-label="Send message"
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-gradient-to-r from-indigo-600 to-violet-600 text-white shadow-md shadow-indigo-500/25 hover:from-indigo-500 hover:to-violet-500 active:scale-95 disabled:opacity-40 disabled:cursor-not-allowed transition-all cursor-pointer"
          >
            <ArrowUp className="h-4 w-4" />
          </button>
        </form>
      </div>
    </div>
  );
}
