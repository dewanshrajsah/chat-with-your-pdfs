"""FastAPI application entry point, CORS setup, and HTTP route definitions."""

import os
import threading
import time
from typing import Any
import uuid
from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.db import delete_session, get_chat_history, init_db, list_sessions, rename_session
from app.ingest import delete_pdf_file, get_pdf_path, ingest_pdf, save_pdf_file, validate_filename
from app.rag import answer_question
from app.vectorstore import delete_document, list_documents

load_dotenv()

app = FastAPI(
    title="Chat with your PDFs API",
    description="Plain-Python RAG backend using FastAPI, Gemini, ChromaDB, and SQLite.",
    version="0.1.0",
)

# Configure CORS so a React frontend (e.g., Vite on :5173 or CRA on :3000) can call this API
_DEFAULT_ALLOWED_ORIGINS = ["http://localhost:5173", "http://localhost:3000"]


def _parse_allowed_origins(raw_origins: str | None) -> list[str]:
    """Parse comma-separated CORS origins, stripping whitespace and trailing slashes."""
    if not raw_origins:
        return list(_DEFAULT_ALLOWED_ORIGINS)
    origins = [
        origin.strip().rstrip("/")
        for origin in raw_origins.split(",")
        if origin.strip().rstrip("/")
    ]
    return origins or list(_DEFAULT_ALLOWED_ORIGINS)


allowed_origins = _parse_allowed_origins(os.getenv("ALLOWED_ORIGINS"))

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class AskRequest(BaseModel):
    """Request payload for asking a question against uploaded PDFs."""

    question: str
    session_id: str
    filename_filter: str | None = None
    top_k: int = 4


class RenameSessionRequest(BaseModel):
    """Request payload for renaming a chat session."""

    title: str


# WHY: Initializing SQLite tables on startup ensures the database is ready
# before any /ask or /history request arrives.
@app.on_event("startup")
def on_startup() -> None:
    """Initialize SQLite tables and verify vector store readiness on server startup."""
    init_db()
    print(f"CORS allowed origins: {allowed_origins}")


# WHY: A lightweight health endpoint lets the React frontend or deployment
# checks confirm the API server is reachable.
@app.get("/health")
def health_check() -> dict[str, str]:
    """Return a simple status payload to verify the API is running."""
    return {"status": "ok"}


_JOB_TTL_SECONDS = 3600
_upload_jobs: dict[str, dict[str, Any]] = {}
_upload_jobs_lock = threading.Lock()


def _prune_finished_jobs_locked(now: float) -> None:
    """Remove finished jobs older than _JOB_TTL_SECONDS. Caller must hold _upload_jobs_lock."""
    stale_ids = [
        jid
        for jid, job in _upload_jobs.items()
        if job["status"] in ("done", "error")
        and job.get("finished_at") is not None
        and (now - job["finished_at"]) > _JOB_TTL_SECONDS
    ]
    for jid in stale_ids:
        _upload_jobs.pop(jid, None)


def _serialize_job(job: dict[str, Any]) -> dict[str, Any]:
    """Return the public API view of an upload job."""
    return {
        "job_id": job["job_id"],
        "status": job["status"],
        "done": job["done"],
        "total": job["total"],
        "filename": job["filename"],
        "result": job["result"],
        "error": job["error"],
        "http_status": job["http_status"],
    }


def _run_ingestion_job(job_id: str, file_bytes: bytes, filename: str) -> None:
    """Run blocking PDF ingestion in a threadpool worker and update job state."""
    def on_progress(done_chunks: int, total_chunks: int) -> None:
        with _upload_jobs_lock:
            job = _upload_jobs.get(job_id)
            if job is not None:
                job["done"] = done_chunks
                job["total"] = total_chunks

    try:
        result = ingest_pdf(file_bytes, filename, progress=on_progress)
        with _upload_jobs_lock:
            job = _upload_jobs.get(job_id)
            if job is not None:
                job["status"] = "done"
                job["done"] = result["num_chunks"]
                job["total"] = result["num_chunks"]
                job["result"] = result
                job["finished_at"] = time.monotonic()
    except HTTPException as exc:
        with _upload_jobs_lock:
            job = _upload_jobs.get(job_id)
            if job is not None:
                job["status"] = "error"
                job["error"] = str(exc.detail)
                job["http_status"] = exc.status_code
                job["finished_at"] = time.monotonic()
    except ValueError as exc:
        with _upload_jobs_lock:
            job = _upload_jobs.get(job_id)
            if job is not None:
                job["status"] = "error"
                job["error"] = str(exc)
                job["http_status"] = 400
                job["finished_at"] = time.monotonic()
    except Exception as exc:
        with _upload_jobs_lock:
            job = _upload_jobs.get(job_id)
            if job is not None:
                job["status"] = "error"
                job["error"] = str(exc) or exc.__class__.__name__
                job["http_status"] = 500
                job["finished_at"] = time.monotonic()


# WHY: Validating the file extension and non-empty bytes upfront avoids wasting
# embedding API calls on invalid uploads, and running ingestion in BackgroundTasks
# returns HTTP 202 immediately so large PDFs never hit HTTP/proxy timeouts.
@app.post("/upload", status_code=202)
async def upload_pdf(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
) -> dict:
    """Accept a PDF upload, queue background ingestion, and return a job ID."""
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    file_bytes = await file.read()
    if not file_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    safe_filename = os.path.basename(file.filename)
    try:
        safe_filename = validate_filename(safe_filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    job_id = str(uuid.uuid4())
    now = time.monotonic()
    with _upload_jobs_lock:
        _prune_finished_jobs_locked(now)
        if any(
            j["filename"] == safe_filename and j["status"] == "processing"
            for j in _upload_jobs.values()
        ):
            raise HTTPException(
                status_code=409,
                detail=f"Document '{safe_filename}' is already being ingested.",
            )
        save_pdf_file(file_bytes, safe_filename)
        _upload_jobs[job_id] = {
            "job_id": job_id,
            "status": "processing",
            "done": 0,
            "total": 0,
            "filename": safe_filename,
            "result": None,
            "error": None,
            "http_status": None,
            "finished_at": None,
        }

    background_tasks.add_task(_run_ingestion_job, job_id, file_bytes, safe_filename)
    return {"job_id": job_id, "filename": safe_filename, "status": "processing"}


@app.get("/upload/{job_id}")
def get_upload_status(job_id: str) -> dict:
    """Return the current status and progress of a background PDF upload job."""
    with _upload_jobs_lock:
        job = _upload_jobs.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail=f"Upload job '{job_id}' not found.")
        return _serialize_job(job)


# WHY: Exposing the list of indexed PDFs lets the frontend show which
# documents are currently searchable, excluding any still mid-ingestion.
@app.get("/documents")
def get_documents() -> dict:
    """List all PDF filenames currently indexed in ChromaDB and ready for querying."""
    try:
        with _upload_jobs_lock:
            processing_filenames = {
                job["filename"]
                for job in _upload_jobs.values()
                if job["status"] == "processing"
            }
        docs = [doc for doc in list_documents() if doc not in processing_filenames]
        return {"documents": docs}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to list documents: {exc}") from exc


@app.api_route("/documents/{filename}/file", methods=["GET", "HEAD"])
def get_document_file(filename: str) -> FileResponse:
    """Serve the stored PDF inline so it renders inside the browser."""
    try:
        safe_name = validate_filename(filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    pdf_path = get_pdf_path(safe_name)
    if not os.path.isfile(pdf_path):
        raise HTTPException(status_code=404, detail=f"PDF file '{safe_name}' not found.")

    return FileResponse(
        path=pdf_path,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{safe_name}"'},
    )


# WHY: Returning 404 when no chunks match the filename gives clear feedback
# when a user tries to delete a document that is not in ChromaDB.
@app.delete("/documents/{filename}")
def remove_document(filename: str) -> dict:
    """Delete a PDF and all of its chunks from ChromaDB and disk."""
    try:
        safe_name = validate_filename(filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        deleted_chunks = delete_document(safe_name)
        deleted_file = delete_pdf_file(safe_name)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to delete document: {exc}") from exc

    if deleted_chunks == 0 and not deleted_file:
        raise HTTPException(status_code=404, detail=f"Document '{safe_name}' not found.")

    return {"message": f"Deleted '{safe_name}'", "deleted_chunks": deleted_chunks}


# WHY: Validating non-empty question and session_id upfront prevents empty
# embedding calls and ensures every Q&A pair is recorded in SQLite.
@app.post("/ask")
def ask(request: AskRequest) -> dict:
    """Answer a user's question using RAG over indexed PDFs and save chat history."""
    question = request.question.strip()
    session_id = request.session_id.strip()

    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")
    if not session_id:
        raise HTTPException(status_code=400, detail="session_id cannot be empty.")

    try:
        return answer_question(
            session_id=session_id,
            question=question,
            top_k=request.top_k,
            filename_filter=request.filename_filter,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to generate answer: {exc}") from exc


# WHY: Returning past messages in chronological order allows the React UI to
# restore a conversation when reloading a session_id.
@app.get("/history/{session_id}")
def get_history(session_id: str) -> dict:
    """Retrieve the message history for a specific chat session."""
    if not session_id.strip():
        raise HTTPException(status_code=400, detail="session_id cannot be empty.")

    try:
        messages = get_chat_history(session_id)
        return {"session_id": session_id, "messages": messages}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to load history: {exc}") from exc


@app.get("/sessions")
def get_sessions() -> list[dict]:
    """List saved chat sessions ordered by most recently updated."""
    try:
        return list_sessions()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to list sessions: {exc}") from exc


@app.patch("/sessions/{session_id}")
def update_session_title(session_id: str, request: RenameSessionRequest) -> dict:
    """Rename an existing chat session."""
    if not session_id.strip():
        raise HTTPException(status_code=400, detail="session_id cannot be empty.")
    title = request.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="title cannot be empty.")

    try:
        updated = rename_session(session_id, title)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to rename session: {exc}") from exc

    if not updated:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")

    return {"id": session_id, "title": title}


@app.delete("/sessions/{session_id}")
def remove_session(session_id: str) -> dict:
    """Delete a chat session and all of its messages."""
    if not session_id.strip():
        raise HTTPException(status_code=400, detail="session_id cannot be empty.")

    try:
        deleted = delete_session(session_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to delete session: {exc}") from exc

    if not deleted:
        raise HTTPException(status_code=404, detail=f"Session '{session_id}' not found.")

    return {"message": f"Deleted session '{session_id}'"}
