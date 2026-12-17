import { useCallback, useEffect, useRef, useState } from "react";
import { FileText, Menu, MessageSquareText, X } from "lucide-react";
import {
  askQuestion,
  deleteDocument,
  deleteSession,
  fetchDocuments,
  fetchHistory,
  fetchSessions,
  pollUploadJob,
  renameSession,
  uploadDocument,
} from "./api";
import Chat from "./components/Chat";
import PdfViewer from "./components/PdfViewer";
import Sidebar from "./components/Sidebar";

const SESSION_STORAGE_KEY = "rag_session_id";
const UPLOAD_JOBS_STORAGE_KEY = "rag_active_upload_jobs";

function loadStoredUploadJobs() {
  try {
    const raw = sessionStorage.getItem(UPLOAD_JOBS_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed)
      ? parsed.filter((item) => item && typeof item.jobId === "string")
      : [];
  } catch {
    return [];
  }
}

function saveStoredUploadJobs(jobs) {
  try {
    if (jobs.length === 0) {
      sessionStorage.removeItem(UPLOAD_JOBS_STORAGE_KEY);
    } else {
      sessionStorage.setItem(UPLOAD_JOBS_STORAGE_KEY, JSON.stringify(jobs));
    }
  } catch {
    // Ignore sessionStorage quota/access errors
  }
}

function addStoredUploadJob(jobId, filename) {
  const existing = loadStoredUploadJobs().filter((j) => j.jobId !== jobId);
  saveStoredUploadJobs([...existing, { jobId, filename }]);
}

function removeStoredUploadJob(jobId) {
  if (!jobId) return;
  saveStoredUploadJobs(loadStoredUploadJobs().filter((j) => j.jobId !== jobId));
}

function getOrCreateSessionId() {
  const existing = localStorage.getItem(SESSION_STORAGE_KEY);
  if (existing) return existing;
  const created = crypto.randomUUID();
  localStorage.setItem(SESSION_STORAGE_KEY, created);
  return created;
}

export default function App() {
  const [sessionId, setSessionId] = useState(getOrCreateSessionId);
  const [sessions, setSessions] = useState([]);
  const [documents, setDocuments] = useState([]);
  const [messages, setMessages] = useState([]);
  const [uploadJobs, setUploadJobs] = useState([]);
  const [uploadStatus, setUploadStatus] = useState("");
  const uploadControllersRef = useRef(new Map());
  const [isAsking, setIsAsking] = useState(false);
  const [error, setError] = useState("");
  const [darkMode, setDarkMode] = useState(true);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [openTabs, setOpenTabs] = useState([]);
  const [activeTab, setActiveTab] = useState("chat");

  useEffect(() => {
    document.documentElement.classList.toggle("dark", darkMode);
  }, [darkMode]);

  function refreshSessions() {
    return fetchSessions()
      .then((data) => setSessions(Array.isArray(data) ? data : data.sessions || []))
      .catch((err) => setError(err.message));
  }

  const finalizeUploadSuccess = useCallback(async (localId, jobId, result) => {
    removeStoredUploadJob(jobId);
    uploadControllersRef.current.delete(localId);
    setUploadJobs((prev) => prev.filter((j) => j.id !== localId));
    setUploadStatus(
      `Uploaded ${result.filename} (${result.num_pages} pages, ${result.num_chunks} chunks)`
    );
    const data = await fetchDocuments();
    setDocuments(data.documents || []);
  }, []);

  useEffect(() => {
    fetchDocuments()
      .then((data) => setDocuments(data.documents || []))
      .catch((err) => setError(err.message));

    refreshSessions();

    const storedJobs = loadStoredUploadJobs();
    for (const { jobId, filename } of storedJobs) {
      const controller = new AbortController();
      uploadControllersRef.current.set(jobId, controller);

      setUploadJobs((prev) => {
        if (prev.some((j) => j.id === jobId)) return prev;
        return [
          ...prev,
          {
            id: jobId,
            jobId,
            filename: filename || "Uploading PDF...",
            status: "processing",
            done: 0,
            total: 0,
            error: "",
          },
        ];
      });

      pollUploadJob(jobId, {
        signal: controller.signal,
        onProgress: (done, total) => {
          setUploadJobs((prev) =>
            prev.map((j) => (j.id === jobId ? { ...j, done, total } : j))
          );
        },
      })
        .then((result) => finalizeUploadSuccess(jobId, jobId, result))
        .catch((err) => {
          uploadControllersRef.current.delete(jobId);
          if (err.name === "AbortError") return;
          removeStoredUploadJob(jobId);
          if (err.message && err.message.includes("not found")) {
            setUploadJobs((prev) => prev.filter((j) => j.id !== jobId));
            return;
          }
          setUploadJobs((prev) =>
            prev.map((j) =>
              j.id === jobId ? { ...j, status: "error", error: err.message } : j
            )
          );
        });
    }

    const controllers = uploadControllersRef.current;
    return () => {
      for (const controller of controllers.values()) {
        controller.abort();
      }
      controllers.clear();
    };
  }, [finalizeUploadSuccess]);

  useEffect(() => {
    let cancelled = false;
    fetchHistory(sessionId)
      .then((data) => {
        if (!cancelled) {
          setMessages(data.messages || []);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err.message);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [sessionId]);

  async function startSingleUpload(file) {
    setError("");
    setUploadStatus("");
    const localId = crypto.randomUUID();
    const controller = new AbortController();
    uploadControllersRef.current.set(localId, controller);
    let activeJobId = null;

    setUploadJobs((prev) => [
      ...prev,
      {
        id: localId,
        jobId: null,
        filename: file.name,
        status: "processing",
        done: 0,
        total: 0,
        error: "",
      },
    ]);

    try {
      const result = await uploadDocument(file, {
        signal: controller.signal,
        onJobCreated: (job) => {
          activeJobId = job.job_id;
          addStoredUploadJob(job.job_id, job.filename || file.name);
          setUploadJobs((prev) =>
            prev.map((j) =>
              j.id === localId ? { ...j, jobId: job.job_id } : j
            )
          );
        },
        onProgress: (done, total) => {
          setUploadJobs((prev) =>
            prev.map((j) => (j.id === localId ? { ...j, done, total } : j))
          );
        },
      });
      await finalizeUploadSuccess(localId, activeJobId, result);
    } catch (err) {
      uploadControllersRef.current.delete(localId);
      removeStoredUploadJob(activeJobId);
      if (err.name === "AbortError") {
        return;
      }
      setUploadJobs((prev) =>
        prev.map((j) =>
          j.id === localId ? { ...j, status: "error", error: err.message } : j
        )
      );
    }
  }

  function handleUpload(fileOrFiles) {
    const files = Array.isArray(fileOrFiles)
      ? fileOrFiles
      : fileOrFiles instanceof FileList
        ? Array.from(fileOrFiles)
        : [fileOrFiles];
    for (const file of files) {
      if (file) {
        startSingleUpload(file);
      }
    }
  }

  function handleDismissUpload(id) {
    const controller = uploadControllersRef.current.get(id);
    if (controller) {
      controller.abort();
      uploadControllersRef.current.delete(id);
    }
    setUploadJobs((prev) => {
      const target = prev.find((j) => j.id === id);
      if (target?.jobId) {
        removeStoredUploadJob(target.jobId);
      }
      return prev.filter((j) => j.id !== id);
    });
  }

  async function handleDelete(filename) {
    setError("");
    try {
      await deleteDocument(filename);
      setDocuments((prev) => prev.filter((doc) => doc !== filename));
      setOpenTabs((prev) => prev.filter((tab) => tab.filename !== filename));
      if (activeTab === filename) {
        setActiveTab("chat");
      }
    } catch (err) {
      setError(err.message);
    }
  }

  function handleOpenPdf(filename, page = 1) {
    const targetPage = Number(page) > 0 ? Number(page) : 1;
    setOpenTabs((prev) => {
      const existing = prev.find((tab) => tab.filename === filename);
      if (existing) {
        return prev.map((tab) =>
          tab.filename === filename
            ? { ...tab, page: targetPage, navVersion: tab.navVersion + 1 }
            : tab
        );
      }
      return [...prev, { filename, page: targetPage, navVersion: 1 }];
    });
    setActiveTab(filename);
    setSidebarOpen(false);
  }

  function handleCloseTab(filename) {
    setOpenTabs((prev) => {
      const next = prev.filter((tab) => tab.filename !== filename);
      if (activeTab === filename) {
        setActiveTab(next.length > 0 ? next[next.length - 1].filename : "chat");
      }
      return next;
    });
  }

  async function handleSend(question) {
    setError("");
    setMessages((prev) => [...prev, { role: "user", content: question }]);
    setIsAsking(true);
    try {
      const result = await askQuestion(question, sessionId);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: result.answer,
          sources: result.sources || [],
        },
      ]);
      await refreshSessions();
    } catch (err) {
      setError(err.message);
    } finally {
      setIsAsking(false);
    }
  }

  function handleNewChat() {
    const nextId = crypto.randomUUID();
    localStorage.setItem(SESSION_STORAGE_KEY, nextId);
    setSessionId(nextId);
    setMessages([]);
    setError("");
    setSidebarOpen(false);
  }

  function handleSelectSession(id) {
    if (id === sessionId) {
      setSidebarOpen(false);
      return;
    }
    localStorage.setItem(SESSION_STORAGE_KEY, id);
    setSessionId(id);
    setError("");
    setSidebarOpen(false);
  }

  async function handleDeleteSession(id) {
    setError("");
    try {
      await deleteSession(id);
      setSessions((prev) => prev.filter((s) => s.id !== id));
      if (id === sessionId) {
        handleNewChat();
      }
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleRenameSession(id, title) {
    setError("");
    try {
      const updated = await renameSession(id, title);
      setSessions((prev) =>
        prev.map((s) => (s.id === id ? { ...s, title: updated.title } : s))
      );
    } catch (err) {
      setError(err.message);
    }
  }

  const currentPdfTab = openTabs.find((tab) => tab.filename === activeTab);

  return (
    <div className="relative flex h-dvh w-full overflow-hidden bg-gradient-to-br from-slate-50 via-indigo-50/40 to-violet-50/50 dark:from-slate-950 dark:via-slate-950 dark:to-indigo-950 text-slate-900 dark:text-slate-100 transition-colors duration-300">
      <div className="pointer-events-none absolute -top-40 -right-40 h-96 w-96 rounded-full bg-indigo-500/10 dark:bg-indigo-500/15 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-40 -left-40 h-96 w-96 rounded-full bg-violet-500/10 dark:bg-violet-500/15 blur-3xl" />

      <Sidebar
        documents={documents}
        sessions={sessions}
        activeSessionId={sessionId}
        onSelectSession={(id) => {
          setActiveTab("chat");
          handleSelectSession(id);
        }}
        onRenameSession={handleRenameSession}
        onDeleteSession={handleDeleteSession}
        uploadJobs={uploadJobs}
        uploadStatus={uploadStatus}
        onUpload={handleUpload}
        onDismissUpload={handleDismissUpload}
        onDelete={handleDelete}
        onOpenPdf={(filename) => handleOpenPdf(filename, 1)}
        darkMode={darkMode}
        onToggleDarkMode={() => setDarkMode((prev) => !prev)}
        onNewChat={() => {
          setActiveTab("chat");
          handleNewChat();
        }}
        isOpen={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
      />

      <main className="relative flex-1 flex flex-col min-w-0 min-h-0 h-full overflow-hidden">
        <header className="shrink-0 flex items-center gap-2 px-3 md:px-4 pt-2.5 border-b border-slate-200/70 dark:border-white/10 bg-white/60 dark:bg-slate-900/40 backdrop-blur-xl overflow-x-auto">
          <button
            type="button"
            onClick={() => setSidebarOpen(true)}
            aria-label="Open documents sidebar"
            className="md:hidden shrink-0 mb-2 flex items-center gap-1.5 rounded-xl border border-slate-200/80 dark:border-white/10 bg-white/80 dark:bg-white/5 px-2.5 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-white/10 transition-colors cursor-pointer"
          >
            <Menu className="h-4 w-4" />
            <span>Docs</span>
          </button>

          <div className="flex items-center gap-1 min-w-0">
            <button
              type="button"
              onClick={() => setActiveTab("chat")}
              className={`shrink-0 flex items-center gap-2 rounded-t-xl px-3.5 py-2 text-xs font-medium border-b-2 transition-all cursor-pointer ${
                activeTab === "chat"
                  ? "border-indigo-500 text-indigo-600 dark:text-indigo-300 bg-white/80 dark:bg-white/[0.06]"
                  : "border-transparent text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200 hover:bg-white/40 dark:hover:bg-white/[0.03]"
              }`}
            >
              <MessageSquareText className="h-3.5 w-3.5" />
              <span>Chat</span>
            </button>

            {openTabs.map((tab) => {
              const isTabActive = activeTab === tab.filename;
              return (
                <div
                  key={tab.filename}
                  className={`group flex items-center gap-1.5 rounded-t-xl pl-3 pr-1.5 py-2 text-xs font-medium border-b-2 transition-all max-w-[180px] ${
                    isTabActive
                      ? "border-indigo-500 text-indigo-600 dark:text-indigo-300 bg-white/80 dark:bg-white/[0.06]"
                      : "border-transparent text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200 hover:bg-white/40 dark:hover:bg-white/[0.03]"
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => setActiveTab(tab.filename)}
                    title={tab.filename}
                    className="flex items-center gap-1.5 min-w-0 cursor-pointer"
                  >
                    <FileText className="h-3.5 w-3.5 shrink-0" />
                    <span className="truncate">{tab.filename}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleCloseTab(tab.filename)}
                    aria-label={`Close ${tab.filename}`}
                    title="Close tab"
                    className="shrink-0 flex h-4 w-4 items-center justify-center rounded-md text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-200/70 dark:hover:bg-white/10 transition-colors cursor-pointer"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </div>
              );
            })}
          </div>
        </header>

        {currentPdfTab ? (
          <PdfViewer
            filename={currentPdfTab.filename}
            page={currentPdfTab.page}
            navVersion={currentPdfTab.navVersion}
          />
        ) : (
          <Chat
            messages={messages}
            isAsking={isAsking}
            error={error}
            onDismissError={() => setError("")}
            onSend={handleSend}
            onOpenPdf={handleOpenPdf}
          />
        )}
      </main>
    </div>
  );
}
