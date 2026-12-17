
# Chat with your PDFs — RAG Chatbot

A full-stack Retrieval-Augmented Generation (RAG) application for uploading PDF documents and asking grounded questions with page-level source citations. Built with **plain Python** (no LangChain or LlamaIndex) on the backend and **React + Vite + Tailwind CSS** on the frontend.

> **Live Demo:** `[Add live Vercel URL here]`
>
> **Screenshots:** `[Add application screenshots or GIF here]`

---

## Architecture

```mermaid
flowchart LR
    U["Upload PDF (POST /upload)"] --> E["Extract & Clean Text (pypdf)"]
    E --> C["Chunk Text (~800 chars, 150 overlap)"]
    C --> EM1["Embed Chunks (Gemini Embedding API)"]
    EM1 --> DB[("ChromaDB Persistent Vector Store")]

    Q["User Question (POST /ask)"] --> EM2["Embed Query (Gemini Embedding API)"]
    EM2 --> R["Retrieve Top-4 Chunks"]
    DB --> R
    R --> P["Build Grounded Prompt"]
    P --> LLM["Gemini 2.5 Flash"]
    LLM --> A["Answer + Source Citations"]
    A --> SQL[("SQLite Chat History")]
```

---

## Features

- **Plain-Python RAG Pipeline**: Transparent, framework-free implementation of PDF extraction, chunking, batched embeddings, vector search, and prompt construction.
- **Grounded Answers with Citations**: Instructs Gemini to answer strictly from retrieved context (or reply `"I couldn't find that in the documents"`) and returns `{filename, page, text_snippet}` for every answer.
- **Persistent Storage**: Local ChromaDB vector storage and SQLite conversation history keyed by `session_id`.
- **Modern React UI**: Drag-and-drop PDF upload, document management (list/delete), chat interface with loading states, collapsible **Sources** drawer under each AI response, and light/dark mode toggle.
- **Docker Ready**: Multi-container setup with Nginx-served frontend, Uvicorn backend, and shared persistent volume.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Backend** | Python 3.12+, FastAPI, Uvicorn, `pypdf`, `python-dotenv` |
| **Embeddings & LLM** | Google Gemini API (`google-genai` SDK: `gemini-embedding-001` & `gemini-2.5-flash`) |
| **Vector Store** | ChromaDB (persistent local storage) |
| **Chat History** | SQLite (`sqlite3`) |
| **Frontend** | React, Vite, Tailwind CSS |
| **Containers** | Docker, Docker Compose, Nginx |

---

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/health` | Health check (`{"status": "ok"}`) |
| `POST` | `/upload` | Upload a PDF and start background ingestion (returns HTTP 202 with `job_id`) |
| `GET` | `/upload/{job_id}` | Poll background upload/ingestion status, progress (`done`/`total`), result, or error |
| `GET` | `/documents` | List all indexed PDF filenames that are ready for querying |
| `GET` | `/documents/{filename}/file` | Serve the stored PDF inline for browser viewing |
| `DELETE` | `/documents/{filename}` | Remove a PDF and all of its chunks from ChromaDB and disk |
| `POST` | `/ask` | Ask a question (`{question, session_id}`), retrieve top-4 chunks, return `{answer, sources}` |
| `GET` | `/history/{session_id}` | Retrieve chronological chat history for a `session_id` |
| `GET` | `/sessions` | List saved chat sessions ordered by most recently updated |
| `PATCH` | `/sessions/{session_id}` | Rename an existing chat session |
| `DELETE` | `/sessions/{session_id}` | Delete a chat session and all of its messages |

Interactive Swagger documentation is available at `http://localhost:8000/docs` when the backend is running.

---

## How to Run Locally

### Prerequisites
- Python 3.11+
- Node.js 20+
- A Google Gemini API key

### 1. Backend
```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
# Edit backend/.env and set GEMINI_API_KEY=your_actual_key

uvicorn app.main:app --reload --port 8000
```

### 2. Frontend
```bash
cd frontend
cp .env.example .env
# Edit frontend/.env if your backend runs on a different URL (default: http://localhost:8000)

npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

---

## How to Run with Docker

1. Ensure `backend/.env` exists with your `GEMINI_API_KEY` (never baked into the Docker image).
2. From the repository root:
   ```bash
   docker compose up --build
   ```
3. Access the app:
   - **Frontend**: `http://localhost:3000`
   - **Backend Swagger UI**: `http://localhost:8000/docs`
4. Stop containers (while keeping ChromaDB and SQLite data in the `rag_data` volume):
   ```bash
   docker compose down
   ```

---

## Deployment

When deploying the backend to a hosting platform (with a separate frontend URL such as a Vercel domain), set the `ALLOWED_ORIGINS` environment variable to the exact frontend URL (including `https://`, with no trailing slash), for example:

```bash
ALLOWED_ORIGINS=https://chat-with-pdfs.vercel.app
```

---

## Future Improvements

- **Re-ranking**: Add a cross-encoder or LLM-based re-ranker after initial vector retrieval to improve top-k precision on dense documents.
- **Hybrid Search**: Combine semantic vector similarity with BM25/keyword search to better handle exact product codes, names, and acronyms.
- **RAG Evaluation**: Integrate automated evaluation metrics (faithfulness, answer relevance, context recall) with a benchmark Q&A dataset.
- **Authentication & Multi-tenancy**: Add user authentication (JWT/OAuth) and per-user document/session isolation.
