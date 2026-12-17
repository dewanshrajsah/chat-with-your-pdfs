import { Bot } from "lucide-react";
import Sources from "./Sources";

export default function Message({ message, onOpenPdf }) {
  const isUser = message.role === "user";

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] md:max-w-[75%] rounded-2xl rounded-br-sm bg-gradient-to-br from-indigo-600 to-violet-600 px-4 py-3 text-sm leading-relaxed text-white shadow-md shadow-indigo-500/20">
          <p className="whitespace-pre-wrap">{message.content}</p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex items-start gap-3 justify-start">
      <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-indigo-500/20 to-violet-500/20 border border-indigo-400/30 text-indigo-600 dark:text-indigo-300 shadow-xs mt-0.5">
        <Bot className="h-4 w-4" />
      </div>
      <div className="max-w-[85%] md:max-w-[78%] rounded-2xl rounded-tl-sm bg-white/90 dark:bg-slate-900/75 border border-slate-200/80 dark:border-white/10 backdrop-blur-md px-4 py-3 text-sm leading-relaxed text-slate-800 dark:text-slate-100 shadow-sm">
        <p className="whitespace-pre-wrap">{message.content}</p>
        <Sources sources={message.sources} onOpenPdf={onOpenPdf} />
      </div>
    </div>
  );
}
