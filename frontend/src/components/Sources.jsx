import { useState } from "react";
import { ChevronDown, ChevronRight, FileText, Quote } from "lucide-react";

export default function Sources({ sources, onOpenPdf }) {
  const [isOpen, setIsOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(null);

  if (!sources || sources.length === 0) {
    return null;
  }

  function toggleChip(idx) {
    setActiveIndex((prev) => (prev === idx ? null : idx));
  }

  return (
    <div className="mt-3 pt-2.5 border-t border-slate-200/80 dark:border-white/10">
      <button
        type="button"
        onClick={() => setIsOpen((prev) => !prev)}
        className="inline-flex items-center gap-1.5 text-xs font-medium text-indigo-600 dark:text-indigo-400 hover:text-indigo-500 dark:hover:text-indigo-300 transition-colors cursor-pointer"
      >
        {isOpen ? (
          <ChevronDown className="h-3.5 w-3.5" />
        ) : (
          <ChevronRight className="h-3.5 w-3.5" />
        )}
        <span>Sources ({sources.length})</span>
      </button>

      {isOpen && (
        <div className="mt-2.5 space-y-2">
          <div className="flex flex-wrap gap-1.5">
            {sources.map((src, idx) => {
              const isSelected = activeIndex === idx;
              return (
                <button
                  key={`${src.filename}-${src.page}-${idx}`}
                  type="button"
                  onClick={() => toggleChip(idx)}
                  className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium border transition-all cursor-pointer max-w-full ${
                    isSelected
                      ? "bg-indigo-50 dark:bg-indigo-500/20 border-indigo-300 dark:border-indigo-400/50 text-indigo-700 dark:text-indigo-200 shadow-xs"
                      : "bg-slate-100/90 dark:bg-white/[0.05] border-slate-200/80 dark:border-white/10 text-slate-700 dark:text-slate-300 hover:bg-slate-200/70 dark:hover:bg-white/10"
                  }`}
                >
                  <FileText className="h-3 w-3 shrink-0 text-indigo-500 dark:text-indigo-400" />
                  <span className="truncate max-w-[160px]" title={src.filename}>
                    {src.filename}
                  </span>
                  <span
                    role="button"
                    tabIndex={0}
                    onClick={(e) => {
                      e.stopPropagation();
                      onOpenPdf?.(src.filename, src.page);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        e.stopPropagation();
                        onOpenPdf?.(src.filename, src.page);
                      }
                    }}
                    title={`Open ${src.filename} at page ${src.page}`}
                    className="shrink-0 rounded-full px-1.5 py-0.5 text-[11px] text-indigo-600 dark:text-indigo-400 font-semibold hover:bg-indigo-100 dark:hover:bg-indigo-500/30 hover:underline transition-colors"
                  >
                    p. {src.page}
                  </span>
                </button>
              );
            })}
          </div>

          {activeIndex !== null && sources[activeIndex] && (
            <blockquote className="relative rounded-xl bg-slate-100/80 dark:bg-slate-950/60 border border-slate-200/80 dark:border-white/10 border-l-2 border-l-indigo-500 px-3.5 py-2.5 text-xs text-slate-600 dark:text-slate-300 leading-relaxed">
              <div className="flex items-center gap-1.5 mb-1 text-[11px] font-medium text-slate-500 dark:text-slate-400">
                <Quote className="h-3 w-3 text-indigo-500 dark:text-indigo-400" />
                <span className="truncate">
                  {sources[activeIndex].filename} · p. {sources[activeIndex].page}
                </span>
              </div>
              <p className="italic">{sources[activeIndex].text_snippet}</p>
            </blockquote>
          )}
        </div>
      )}
    </div>
  );
}
