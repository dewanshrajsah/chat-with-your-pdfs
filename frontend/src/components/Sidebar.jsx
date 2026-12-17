import { useRef, useState } from "react";
import {
  AlertCircle,
  Check,
  CheckCircle2,
  FileText,
  Loader2,
  MessageSquare,
  MessageSquareText,
  Moon,
  Pencil,
  Plus,
  Sun,
  Trash2,
  UploadCloud,
  X,
} from "lucide-react";

function formatRelativeTime(isoString) {
  if (!isoString) return "";
  const timestamp = Date.parse(isoString);
  if (Number.isNaN(timestamp)) return "";
  const diffSeconds = Math.max(0, Math.floor((Date.now() - timestamp) / 1000));
  if (diffSeconds < 60) return "just now";
  const diffMinutes = Math.floor(diffSeconds / 60);
  if (diffMinutes < 60) return `${diffMinutes}m ago`;
  const diffHours = Math.floor(diffMinutes / 60);
  if (diffHours < 24) return `${diffHours}h ago`;
  const diffDays = Math.floor(diffHours / 24);
  if (diffDays < 30) return `${diffDays}d ago`;
  return new Date(timestamp).toLocaleDateString();
}

export default function Sidebar({
  documents,
  sessions = [],
  activeSessionId,
  onSelectSession,
  onRenameSession,
  onDeleteSession,
  uploadJobs = [],
  uploadStatus,
  onUpload,
  onDismissUpload,
  onDelete,
  onOpenPdf,
  darkMode,
  onToggleDarkMode,
  onNewChat,
  isOpen,
  onClose,
}) {
  const [isDragging, setIsDragging] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState(null);
  const [editingId, setEditingId] = useState(null);
  const [editingTitle, setEditingTitle] = useState("");
  const fileInputRef = useRef(null);

  function startEditing(chat) {
    setConfirmDeleteId(null);
    setEditingId(chat.id);
    setEditingTitle(chat.title || "");
  }

  function submitRename(chat) {
    const trimmed = editingTitle.trim();
    setEditingId(null);
    if (trimmed && trimmed !== (chat.title || "")) {
      onRenameSession(chat.id, trimmed);
    }
  }

  function handleFiles(files) {
    if (!files || files.length === 0) return;
    onUpload(Array.from(files));
  }

  const hasActiveUploads = uploadJobs.some((job) => job.status === "processing");

  function handleDrop(e) {
    e.preventDefault();
    setIsDragging(false);
    handleFiles(e.dataTransfer.files);
  }

  return (
    <>
      {isOpen && (
        <div
          onClick={onClose}
          className="fixed inset-0 z-20 bg-slate-950/60 backdrop-blur-xs md:hidden transition-opacity"
        />
      )}

      <aside
        className={`fixed md:static inset-y-0 left-0 z-30 h-full w-80 shrink-0 flex flex-col overflow-hidden bg-white/75 dark:bg-slate-900/55 backdrop-blur-xl border-r border-slate-200/80 dark:border-white/10 shadow-xl shadow-slate-900/5 dark:shadow-black/30 transition-transform duration-300 ease-out ${
          isOpen ? "translate-x-0" : "-translate-x-full md:translate-x-0"
        }`}
      >
        <div className="flex items-center justify-between px-4 py-4 border-b border-slate-200/70 dark:border-white/10">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 text-white shadow-md shadow-indigo-500/25">
              <MessageSquareText className="h-4 w-4" />
            </div>
            <h1 className="text-sm font-semibold tracking-tight text-slate-900 dark:text-white truncate">
              Chat with your PDFs
            </h1>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            <button
              type="button"
              onClick={onToggleDarkMode}
              title={darkMode ? "Switch to light mode" : "Switch to dark mode"}
              aria-label="Toggle theme"
              className="flex h-8 w-8 items-center justify-center rounded-xl bg-slate-100/90 dark:bg-white/5 border border-slate-200/70 dark:border-white/10 text-slate-600 dark:text-slate-300 hover:bg-slate-200/80 dark:hover:bg-white/10 hover:text-indigo-600 dark:hover:text-indigo-400 transition-all cursor-pointer"
            >
              {darkMode ? (
                <Sun className="h-4 w-4" />
              ) : (
                <Moon className="h-4 w-4" />
              )}
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close sidebar"
              className="md:hidden flex h-8 w-8 items-center justify-center rounded-xl bg-slate-100/90 dark:bg-white/5 border border-slate-200/70 dark:border-white/10 text-slate-600 dark:text-slate-300 hover:bg-slate-200/80 dark:hover:bg-white/10 transition-all cursor-pointer"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="p-4">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setIsDragging(true);
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
            className={`group relative rounded-2xl p-[1.5px] transition-all duration-200 cursor-pointer ${
              isDragging
                ? "bg-gradient-to-br from-indigo-500 via-violet-500 to-fuchsia-500 shadow-lg shadow-indigo-500/25 scale-[1.01]"
                : "bg-gradient-to-br from-indigo-500/35 via-violet-500/35 to-slate-300/40 dark:to-white/10 hover:from-indigo-500/60 hover:via-violet-500/60 hover:to-fuchsia-500/40"
            }`}
          >
            <div
              className={`rounded-[14px] border-2 border-dashed px-4 py-5 text-center transition-all duration-200 ${
                isDragging
                  ? "border-indigo-400 dark:border-violet-300 bg-indigo-50/90 dark:bg-indigo-950/70"
                  : "border-indigo-300/60 dark:border-indigo-400/25 bg-white/80 dark:bg-slate-950/70 group-hover:bg-indigo-50/40 dark:group-hover:bg-indigo-950/30"
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,application/pdf"
                multiple
                className="hidden"
                onChange={(e) => {
                  handleFiles(e.target.files);
                  e.target.value = "";
                }}
              />

              <div className="mx-auto mb-2.5 flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500/15 to-violet-500/15 dark:from-indigo-500/20 dark:to-violet-500/20 text-indigo-600 dark:text-indigo-400 group-hover:scale-105 transition-transform">
                {hasActiveUploads ? (
                  <Loader2 className="h-5 w-5 animate-spin" />
                ) : (
                  <UploadCloud className="h-5 w-5" />
                )}
              </div>

              <p className="text-sm font-medium text-slate-800 dark:text-slate-100">
                {hasActiveUploads ? "Uploading & indexing..." : "Drop PDFs here"}
              </p>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                {hasActiveUploads
                  ? "Drop more PDFs or click to add"
                  : "or click to browse"}
              </p>
            </div>
          </div>

          {uploadJobs.length > 0 && (
            <div className="mt-3 space-y-2">
              {uploadJobs.map((job) => {
                const isError = job.status === "error";
                const percent =
                  job.total > 0
                    ? Math.min(100, Math.round((job.done / job.total) * 100))
                    : 0;
                const isRateLimited = /429|rate limit/i.test(job.error || "");

                if (isError) {
                  return (
                    <div
                      key={job.id}
                      className="flex items-start gap-2 rounded-2xl bg-rose-50/90 dark:bg-rose-950/40 border border-rose-200/80 dark:border-rose-500/20 px-3 py-2.5 text-xs text-rose-700 dark:text-rose-300 shadow-xs"
                    >
                      <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-rose-600 dark:text-rose-400" />
                      <div className="min-w-0 flex-1">
                        <p className="font-medium truncate" title={job.filename}>
                          {job.filename}
                        </p>
                        <p className="mt-0.5 leading-relaxed break-words">
                          {job.error || "Upload failed."}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => onDismissUpload?.(job.id)}
                        aria-label={`Dismiss error for ${job.filename}`}
                        className="shrink-0 rounded-lg p-1 text-rose-500 hover:bg-rose-100 dark:hover:bg-rose-900/40 hover:text-rose-700 dark:hover:text-rose-200 transition-colors cursor-pointer"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  );
                }

                return (
                  <div
                    key={job.id}
                    className="rounded-2xl bg-white/80 dark:bg-white/[0.04] border border-slate-200/80 dark:border-white/10 px-3 py-2.5 text-xs shadow-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-indigo-600 dark:text-indigo-400" />
                        <span
                          className="font-medium text-slate-800 dark:text-slate-100 truncate"
                          title={job.filename}
                        >
                          {job.filename}
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => onDismissUpload?.(job.id)}
                        title="Stop tracking"
                        aria-label={`Cancel tracking ${job.filename}`}
                        className="shrink-0 rounded-lg p-0.5 text-slate-400 hover:bg-slate-100 dark:hover:bg-white/10 hover:text-slate-600 dark:hover:text-slate-200 transition-colors cursor-pointer"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    </div>

                    <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-indigo-500 to-violet-500 transition-all duration-300"
                        style={{ width: `${job.total > 0 ? percent : 15}%` }}
                      />
                    </div>

                    <p className="mt-1.5 text-[11px] text-slate-500 dark:text-slate-400">
                      {job.total > 0
                        ? `Embedding chunk ${job.done} of ${job.total} (${percent}%)`
                        : "Preparing upload..."}
                    </p>
                    {isRateLimited && (
                      <p className="mt-0.5 text-[11px] text-amber-600 dark:text-amber-400">
                        Rate limit hit, it will retry automatically
                      </p>
                    )}
                  </div>
                );
              })}
            </div>
          )}

          {uploadStatus && (
            <div className="mt-3 flex items-start gap-2 rounded-2xl bg-emerald-50/90 dark:bg-emerald-950/40 border border-emerald-200/80 dark:border-emerald-500/20 px-3 py-2.5 text-xs text-emerald-700 dark:text-emerald-300 shadow-xs">
              <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5 text-emerald-600 dark:text-emerald-400" />
              <span className="leading-relaxed">{uploadStatus}</span>
            </div>
          )}
        </div>

        <div className="flex-1 min-h-0 overflow-y-auto px-4 pb-4 space-y-5">
          <div>
            <div className="flex items-center justify-between mb-2.5 px-1">
              <h2 className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                Chats ({sessions.length})
              </h2>
            </div>

            {sessions.length === 0 ? (
              <div className="rounded-2xl border border-slate-200/70 dark:border-white/10 bg-slate-50/70 dark:bg-white/[0.03] px-3.5 py-4 text-center">
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  No chats yet. Ask a question to start.
                </p>
              </div>
            ) : (
              <ul className="space-y-1.5">
                {sessions.map((chat) => {
                  const isActive = chat.id === activeSessionId;
                  const isConfirming = confirmDeleteId === chat.id;
                  const isEditing = editingId === chat.id;
                  return (
                    <li
                      key={chat.id}
                      onClick={() => {
                        if (!isConfirming && !isEditing) {
                          setConfirmDeleteId(null);
                          onSelectSession(chat.id);
                        }
                      }}
                      className={`group flex items-center justify-between gap-2 rounded-2xl px-3 py-2.5 text-sm border transition-all duration-150 ${
                        isConfirming || isEditing ? "" : "cursor-pointer"
                      } ${
                        isActive
                          ? "bg-indigo-50/90 dark:bg-indigo-500/15 border-indigo-300 dark:border-indigo-400/50 shadow-xs"
                          : "bg-white/80 dark:bg-white/[0.04] border-slate-200/80 dark:border-white/10 shadow-xs hover:border-indigo-300 dark:hover:border-indigo-500/40 hover:bg-white dark:hover:bg-white/[0.07]"
                      }`}
                    >
                      <div className="flex items-center gap-2.5 min-w-0 flex-1">
                        <div
                          className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-lg ${
                            isActive
                              ? "bg-indigo-600 text-white dark:bg-indigo-500"
                              : "bg-indigo-50 dark:bg-indigo-500/15 text-indigo-600 dark:text-indigo-400"
                          }`}
                        >
                          <MessageSquare className="h-3.5 w-3.5" />
                        </div>
                        <div className="min-w-0 flex-1">
                          {isEditing ? (
                            <input
                              type="text"
                              value={editingTitle}
                              onChange={(e) => setEditingTitle(e.target.value)}
                              onClick={(e) => e.stopPropagation()}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") {
                                  e.preventDefault();
                                  submitRename(chat);
                                } else if (e.key === "Escape") {
                                  setEditingId(null);
                                }
                              }}
                              autoFocus
                              aria-label="Chat title"
                              className="w-full rounded-lg border border-indigo-400/70 bg-white dark:bg-slate-950 px-2 py-0.5 text-xs font-medium text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-1 focus:ring-indigo-500"
                            />
                          ) : (
                            <>
                              <p
                                className={`truncate text-xs font-medium ${
                                  isActive
                                    ? "text-indigo-900 dark:text-indigo-100"
                                    : "text-slate-700 dark:text-slate-200"
                                }`}
                                title={chat.title}
                              >
                                {chat.title || "New Chat"}
                              </p>
                              <p className="text-[10px] text-slate-400 dark:text-slate-500">
                                {formatRelativeTime(chat.updated_at)}
                              </p>
                            </>
                          )}
                        </div>
                      </div>

                      {isEditing ? (
                        <div
                          className="flex items-center gap-1 shrink-0"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <button
                            type="button"
                            onClick={() => submitRename(chat)}
                            aria-label="Save chat title"
                            title="Save"
                            className="flex h-6 w-6 items-center justify-center rounded-lg bg-indigo-600 text-white hover:bg-indigo-500 transition-colors cursor-pointer"
                          >
                            <Check className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditingId(null)}
                            aria-label="Cancel rename"
                            title="Cancel"
                            className="flex h-6 w-6 items-center justify-center rounded-lg bg-slate-200/80 dark:bg-white/10 text-slate-600 dark:text-slate-300 hover:bg-slate-300/80 dark:hover:bg-white/20 transition-colors cursor-pointer"
                          >
                            <X className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      ) : isConfirming ? (
                        <div
                          className="flex items-center gap-1 shrink-0"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <button
                            type="button"
                            onClick={() => {
                              setConfirmDeleteId(null);
                              onDeleteSession(chat.id);
                            }}
                            aria-label={`Confirm delete ${chat.title}`}
                            title="Confirm delete"
                            className="flex h-6 w-6 items-center justify-center rounded-lg bg-rose-600 text-white hover:bg-rose-500 transition-colors cursor-pointer"
                          >
                            <Check className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmDeleteId(null)}
                            aria-label="Cancel delete"
                            title="Cancel"
                            className="flex h-6 w-6 items-center justify-center rounded-lg bg-slate-200/80 dark:bg-white/10 text-slate-600 dark:text-slate-300 hover:bg-slate-300/80 dark:hover:bg-white/20 transition-colors cursor-pointer"
                          >
                            <X className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      ) : (
                        <div
                          className="flex items-center gap-0.5 shrink-0"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <button
                            type="button"
                            onClick={() => startEditing(chat)}
                            aria-label={`Rename chat ${chat.title}`}
                            title="Rename chat"
                            className="flex h-7 w-7 items-center justify-center rounded-lg text-slate-400 opacity-70 group-hover:opacity-100 hover:text-indigo-600 dark:hover:text-indigo-400 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors cursor-pointer"
                          >
                            <Pencil className="h-3.5 w-3.5" />
                          </button>
                          <button
                            type="button"
                            onClick={() => {
                              setEditingId(null);
                              setConfirmDeleteId(chat.id);
                            }}
                            aria-label={`Delete chat ${chat.title}`}
                            title="Delete chat"
                            className="flex h-7 w-7 items-center justify-center rounded-lg text-slate-400 opacity-70 group-hover:opacity-100 hover:text-rose-600 dark:hover:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-500/15 transition-colors cursor-pointer"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </div>

          <div>
            <div className="flex items-center justify-between mb-2.5 px-1">
              <h2 className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                Documents ({documents.length})
              </h2>
            </div>

          {documents.length === 0 ? (
            <div className="rounded-2xl border border-slate-200/70 dark:border-white/10 bg-slate-50/70 dark:bg-white/[0.03] px-3.5 py-4 text-center">
              <p className="text-xs text-slate-500 dark:text-slate-400">
                No PDFs uploaded yet.
              </p>
            </div>
          ) : (
            <ul className="space-y-2">
              {documents.map((filename) => (
                <li
                  key={filename}
                  onClick={() => onOpenPdf?.(filename)}
                  title={`Open ${filename}`}
                  className="group flex items-center justify-between gap-2.5 rounded-2xl px-3 py-2.5 text-sm bg-white/80 dark:bg-white/[0.04] border border-slate-200/80 dark:border-white/10 shadow-xs hover:border-indigo-300 dark:hover:border-indigo-500/40 hover:bg-white dark:hover:bg-white/[0.07] transition-all duration-150 cursor-pointer"
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-indigo-50 dark:bg-indigo-500/15 text-indigo-600 dark:text-indigo-400">
                      <FileText className="h-3.5 w-3.5" />
                    </div>
                    <span
                      className="truncate text-xs font-medium text-slate-700 dark:text-slate-200"
                      title={filename}
                    >
                      {filename}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      onDelete(filename);
                    }}
                    aria-label={`Delete ${filename}`}
                    title={`Delete ${filename}`}
                    className="shrink-0 flex h-7 w-7 items-center justify-center rounded-lg text-slate-400 hover:text-rose-600 dark:hover:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-500/15 transition-colors cursor-pointer"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          )}
          </div>
        </div>

        <div className="p-4 border-t border-slate-200/70 dark:border-white/10">
          <button
            type="button"
            onClick={onNewChat}
            className="w-full flex items-center justify-center gap-2 rounded-2xl border border-slate-200/90 dark:border-white/10 bg-white/80 dark:bg-white/[0.04] px-3.5 py-2.5 text-xs font-medium text-slate-700 dark:text-slate-200 shadow-xs hover:bg-slate-100/90 dark:hover:bg-white/10 hover:border-indigo-300 dark:hover:border-indigo-500/40 transition-all cursor-pointer"
          >
            <Plus className="h-3.5 w-3.5 text-indigo-600 dark:text-indigo-400" />
            <span>New Chat Session</span>
          </button>
        </div>
      </aside>
    </>
  );
}
