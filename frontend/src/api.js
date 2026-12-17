const API_BASE_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

async function handleResponse(response) {
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || `Request failed with status ${response.status}`);
  }
  return data;
}

export async function fetchDocuments() {
  const res = await fetch(`${API_BASE_URL}/documents`);
  return handleResponse(res);
}

const REQUEST_TIMEOUT_MS = 15 * 1000;
const POLL_INTERVAL_MS = 2000;

function createTimeoutSignal(externalSignal) {
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(new Error("Request timed out.")), REQUEST_TIMEOUT_MS);

  const onExternalAbort = () => controller.abort(externalSignal?.reason);
  if (externalSignal) {
    if (externalSignal.aborted) {
      controller.abort(externalSignal.reason);
    } else {
      externalSignal.addEventListener("abort", onExternalAbort, { once: true });
    }
  }

  return {
    signal: controller.signal,
    cleanup: () => {
      clearTimeout(timeoutId);
      if (externalSignal) {
        externalSignal.removeEventListener("abort", onExternalAbort);
      }
    },
  };
}

function sleep(ms, signal) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException("Aborted", "AbortError"));
      return;
    }
    const timer = setTimeout(() => {
      if (signal) {
        signal.removeEventListener("abort", onAbort);
      }
      resolve();
    }, ms);
    function onAbort() {
      clearTimeout(timer);
      reject(new DOMException("Aborted", "AbortError"));
    }
    if (signal) {
      signal.addEventListener("abort", onAbort, { once: true });
    }
  });
}

export async function pollUploadJob(jobId, { onProgress, signal } = {}) {
  while (true) {
    if (signal?.aborted) {
      throw new DOMException("Aborted", "AbortError");
    }

    const { signal: reqSignal, cleanup } = createTimeoutSignal(signal);
    let job;
    try {
      const res = await fetch(
        `${API_BASE_URL}/upload/${encodeURIComponent(jobId)}`,
        { signal: reqSignal }
      );
      job = await handleResponse(res);
    } catch (err) {
      if (signal?.aborted) {
        throw new DOMException("Aborted", "AbortError");
      }
      throw err;
    } finally {
      cleanup();
    }

    if (onProgress) {
      onProgress(job.done ?? 0, job.total ?? 0);
    }

    if (job.status === "done") {
      return job.result;
    }
    if (job.status === "error") {
      throw new Error(job.error || "Upload failed.");
    }

    await sleep(POLL_INTERVAL_MS, signal);
  }
}

export async function uploadDocument(file, { onProgress, onJobCreated, signal } = {}) {
  const formData = new FormData();
  formData.append("file", file);

  const { signal: reqSignal, cleanup } = createTimeoutSignal(signal);
  let job;
  try {
    const res = await fetch(`${API_BASE_URL}/upload`, {
      method: "POST",
      body: formData,
      signal: reqSignal,
    });
    job = await handleResponse(res);
  } catch (err) {
    if (signal?.aborted) {
      throw new DOMException("Aborted", "AbortError");
    }
    if (err.name === "AbortError") {
      throw new Error("Upload request timed out. Please try again.");
    }
    throw err;
  } finally {
    cleanup();
  }

  if (onJobCreated) {
    onJobCreated(job);
  }

  return pollUploadJob(job.job_id, { onProgress, signal });
}

export function getDocumentFileUrl(filename) {
  return `${API_BASE_URL}/documents/${encodeURIComponent(filename)}/file`;
}

export async function deleteDocument(filename) {
  const res = await fetch(
    `${API_BASE_URL}/documents/${encodeURIComponent(filename)}`,
    { method: "DELETE" }
  );
  return handleResponse(res);
}

export async function fetchHistory(sessionId) {
  const res = await fetch(
    `${API_BASE_URL}/history/${encodeURIComponent(sessionId)}`
  );
  return handleResponse(res);
}

export async function fetchSessions() {
  const res = await fetch(`${API_BASE_URL}/sessions`);
  return handleResponse(res);
}

export async function deleteSession(sessionId) {
  const res = await fetch(
    `${API_BASE_URL}/sessions/${encodeURIComponent(sessionId)}`,
    { method: "DELETE" }
  );
  return handleResponse(res);
}

export async function renameSession(sessionId, title) {
  const res = await fetch(
    `${API_BASE_URL}/sessions/${encodeURIComponent(sessionId)}`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title }),
    }
  );
  return handleResponse(res);
}

export async function askQuestion(question, sessionId) {
  const res = await fetch(`${API_BASE_URL}/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, session_id: sessionId }),
  });
  return handleResponse(res);
}
