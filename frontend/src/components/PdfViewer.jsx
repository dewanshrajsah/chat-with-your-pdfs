import { useEffect, useState } from "react";
import { AlertCircle, ExternalLink, FileText, Loader2 } from "lucide-react";
import { getDocumentFileUrl } from "../api";

export default function PdfViewer({ filename, page = 1, navVersion = 0 }) {
  const [status, setStatus] = useState("loading");
  const fileUrl = getDocumentFileUrl(filename);
  const iframeSrc = `${fileUrl}#page=${page}`;

  useEffect(() => {
    let cancelled = false;
    setStatus("loading");

    fetch(fileUrl, { method: "HEAD" })
      .then((res) => {
        if (!cancelled) {
          setStatus(res.ok ? "ready" : "missing");
        }
      })
      .catch(() => {
        if (!cancelled) {
          setStatus("missing");
        }
      });

    return () => {
      cancelled = true;
    };
  }, [fileUrl]);

  return (
    <div className="flex-1 flex flex-col min-h-0 overflow-hidden">
      <div className="shrink-0 flex items-center justify-between gap-3 px-4 md:px-6 py-2.5 border-b border-slate-200/70 dark:border-white/10 bg-white/50 dark:bg-slate-900/35 backdrop-blur-md">
        <div className="flex items-center gap-2 min-w-0">
          <FileText className="h-4 w-4 shrink-0 text-indigo-600 dark:text-indigo-400" />
          <span
            className="truncate text-xs font-medium text-slate-700 dark:text-slate-200"
            title={filename}
          >
            {filename}
          </span>
          {page > 1 && (
            <span className="shrink-0 rounded-full bg-indigo-50 dark:bg-indigo-500/20 px-2 py-0.5 text-[11px] font-semibold text-indigo-600 dark:text-indigo-300">
              p. {page}
            </span>
          )}
        </div>

        {status === "ready" && (
          <a
            href={iframeSrc}
            target="_blank"
            rel="noopener noreferrer"
            className="shrink-0 inline-flex items-center gap-1.5 rounded-xl border border-slate-200/80 dark:border-white/10 bg-white/80 dark:bg-white/5 px-3 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-white/10 hover:text-indigo-600 dark:hover:text-indigo-400 transition-colors"
          >
            <span>Open in new window</span>
            <ExternalLink className="h-3.5 w-3.5" />
          </a>
        )}
      </div>

      {status === "loading" && (
        <div className="flex-1 flex items-center justify-center gap-2 text-sm text-slate-500 dark:text-slate-400">
          <Loader2 className="h-4 w-4 animate-spin text-indigo-500" />
          <span>Loading PDF...</span>
        </div>
      )}

      {status === "missing" && (
        <div className="flex-1 flex items-center justify-center p-6">
          <div className="max-w-md rounded-2xl border border-slate-200/80 dark:border-white/10 bg-white/85 dark:bg-slate-900/70 backdrop-blur-md px-6 py-5 text-center shadow-sm">
            <div className="mx-auto mb-3 flex h-10 w-10 items-center justify-center rounded-xl bg-amber-50 dark:bg-amber-500/15 text-amber-600 dark:text-amber-400">
              <AlertCircle className="h-5 w-5" />
            </div>
            <p className="text-sm font-medium text-slate-800 dark:text-slate-100">
              Original file not stored. Re-upload this PDF to view it.
            </p>
          </div>
        </div>
      )}

      {status === "ready" && (
        <iframe
          key={`${filename}-${page}-${navVersion}`}
          src={iframeSrc}
          title={filename}
          className="flex-1 w-full h-full border-0 bg-white"
        />
      )}
    </div>
  );
}
