"""PDF text extraction, cleaning, chunking, and ingestion pipeline."""

from collections.abc import Callable
import hashlib
import io
import os
import re
from typing import Any
from pypdf import PdfReader

from app.embeddings import embed_texts_iter
from app.vectorstore import (
    add_chunks,
    delete_stale_chunks,
    get_existing_ids,
    get_existing_text_hashes,
)


def get_pdf_storage_dir() -> str:
    """Return the configured directory for storing uploaded PDF files."""
    path = os.getenv("PDF_STORAGE_DIR", "./data/pdfs")
    os.makedirs(path, exist_ok=True)
    return path


def validate_filename(filename: str) -> str:
    """Validate that a filename has no path separators or parent-dir traversal."""
    if not filename or "/" in filename or "\\" in filename or ".." in filename:
        raise ValueError("Invalid filename.")
    return os.path.basename(filename)


def get_pdf_path(filename: str) -> str:
    """Return the full disk path for a stored PDF filename."""
    safe_name = validate_filename(filename)
    return os.path.join(get_pdf_storage_dir(), safe_name)


def save_pdf_file(file_bytes: bytes, filename: str) -> str:
    """Persist uploaded PDF bytes to disk and return the saved file path."""
    safe_name = validate_filename(os.path.basename(filename))
    dest_path = os.path.join(get_pdf_storage_dir(), safe_name)
    with open(dest_path, "wb") as f:
        f.write(file_bytes)
    return dest_path


def delete_pdf_file(filename: str) -> bool:
    """Delete a stored PDF file from disk if it exists."""
    path = get_pdf_path(filename)
    if os.path.isfile(path):
        os.remove(path)
        return True
    return False


# WHY: Extracting text page-by-page (instead of as one giant string) preserves
# exact page boundaries so every chunk later knows which page it came from for
# user-facing citations.
def extract_text_from_pdf(file_bytes: bytes, filename: str) -> list[dict[str, Any]]:
    """Extract text page-by-page from raw PDF bytes.

    Returns a list of dictionaries containing the 1-based page number
    and cleaned text for each page.
    """
    reader = PdfReader(io.BytesIO(file_bytes))
    pages: list[dict[str, Any]] = []

    for page_num, page in enumerate(reader.pages, start=1):
        raw_text = page.extract_text() or ""
        pages.append(
            {
                "page": page_num,
                "text": clean_text(raw_text),
            }
        )

    return pages


# WHY: PDFs often contain irregular line breaks, tabs, and repeated spaces from
# multi-column layouts. Collapsing whitespace produces cleaner chunks and avoids
# wasting characters in the ~800-character chunk budget.
def clean_text(text: str) -> str:
    """Normalize whitespace and strip noisy formatting artifacts from PDF text."""
    return re.sub(r"\s+", " ", text).strip()


# WHY: ~1200 characters balances retrieval context with prompt budget for large PDFs.
# A 150-character overlap ensures sentences or facts split across a chunk boundary are
# still captured intact in at least one chunk. Keeping filename, page, chunk_index, and
# text_hash metadata lets the RAG pipeline cite exact sources and resume safely.
DEFAULT_CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1200"))
DEFAULT_CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "150"))


def chunk_text(
    pages: list[dict[str, Any]],
    filename: str,
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[dict[str, Any]]:
    """Split extracted PDF pages into overlapping text chunks with metadata.

    Each returned chunk includes 'text' and metadata ('source', 'page',
    'chunk_index', 'text_hash') for citation tracking and deduplication.
    """
    effective_size = chunk_size if chunk_size is not None else DEFAULT_CHUNK_SIZE
    effective_overlap = chunk_overlap if chunk_overlap is not None else DEFAULT_CHUNK_OVERLAP

    if effective_overlap >= effective_size:
        raise ValueError("chunk_overlap must be smaller than chunk_size.")

    chunks: list[dict[str, Any]] = []
    chunk_index = 0
    step = effective_size - effective_overlap

    for page_data in pages:
        text = page_data["text"]
        page_num = page_data["page"]

        if not text:
            continue

        start = 0
        while start < len(text):
            end = start + effective_size
            chunk = text[start:end].strip()

            if chunk:
                text_hash = hashlib.sha1(chunk.encode("utf-8")).hexdigest()
                chunks.append(
                    {
                        "text": chunk,
                        "metadata": {
                            "source": filename,
                            "page": page_num,
                            "chunk_index": chunk_index,
                            "text_hash": text_hash,
                        },
                    }
                )
                chunk_index += 1

            if end >= len(text):
                break
            start += step

    return chunks


MAX_CHUNKS_PER_PDF = int(os.getenv("MAX_CHUNKS_PER_PDF", "2000"))


def _chunk_id(chunk: dict[str, Any]) -> str:
    """Build the deterministic ChromaDB ID for a chunk."""
    meta = chunk["metadata"]
    return f"{meta['source']}_p{meta['page']}_c{meta['chunk_index']}"


# WHY: Orchestrating extraction, chunking, incremental embedding, and per-batch
# ChromaDB upserts lets large PDFs resume cleanly after partial failures without
# re-embedding already-stored chunks.
def ingest_pdf(
    file_bytes: bytes,
    filename: str,
    progress: Callable[[int, int], None] | None = None,
) -> dict[str, Any]:
    """Run the full ingestion pipeline for an uploaded PDF.

    Extracts text, splits into chunks, saves the raw PDF, embeds only missing or
    changed chunks batch-by-batch into ChromaDB, prunes stale chunks on success,
    and returns a summary (filename, num_pages, num_chunks, skipped_existing).
    """
    pages = extract_text_from_pdf(file_bytes, filename)
    chunks = chunk_text(pages, filename)

    if not chunks:
        raise ValueError(f"No extractable text found in '{filename}'.")

    if len(chunks) > MAX_CHUNKS_PER_PDF:
        raise ValueError(
            f"PDF '{filename}' has {len(chunks)} chunks, which exceeds the "
            f"maximum limit of {MAX_CHUNKS_PER_PDF} chunks per file."
        )

    save_pdf_file(file_bytes, filename)

    chunk_ids = [_chunk_id(chunk) for chunk in chunks]
    existing_ids = get_existing_ids(chunk_ids)
    existing_hashes = (
        get_existing_text_hashes(list(existing_ids)) if existing_ids else {}
    )

    missing_chunks = [
        chunk
        for chunk, doc_id in zip(chunks, chunk_ids)
        if not (
            doc_id in existing_ids
            and existing_hashes.get(doc_id) == chunk["metadata"]["text_hash"]
        )
    ]

    total_chunks = len(chunks)
    skipped_existing = total_chunks - len(missing_chunks)
    done_chunks = skipped_existing

    if missing_chunks:
        missing_texts = [chunk["text"] for chunk in missing_chunks]
        for batch_start, batch_embeddings in embed_texts_iter(missing_texts):
            batch_chunks = missing_chunks[
                batch_start : batch_start + len(batch_embeddings)
            ]
            add_chunks(batch_chunks, batch_embeddings)
            done_chunks += len(batch_chunks)
            if progress is not None:
                progress(done_chunks, total_chunks)
    elif progress is not None:
        progress(total_chunks, total_chunks)

    delete_stale_chunks(filename, set(chunk_ids))

    return {
        "filename": filename,
        "num_pages": len(pages),
        "num_chunks": total_chunks,
        "skipped_existing": skipped_existing,
    }
