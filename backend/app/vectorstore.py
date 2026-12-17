"""ChromaDB persistent local vector store operations."""

import os
from typing import Any
import chromadb
from dotenv import load_dotenv

load_dotenv()

_CHROMA_GET_BATCH_SIZE = 250


# WHY: PersistentClient writes vectors and metadata to disk so uploaded PDFs
# survive server restarts without needing to re-extract or re-embed them.
def get_chroma_client(persist_dir: str | None = None) -> chromadb.ClientAPI:
    """Initialize and return a persistent local ChromaDB client."""
    path = persist_dir or os.getenv("CHROMA_PERSIST_DIR", "./data/chroma")
    os.makedirs(path, exist_ok=True)
    return chromadb.PersistentClient(path=path)


# WHY: Using a single named collection with cosine similarity groups all PDF
# chunks together while letting us filter by filename metadata when needed.
# Cosine distance is standard for text embeddings because it measures angle
# (semantic direction) rather than vector magnitude.
def get_collection(collection_name: str = "pdf_documents") -> chromadb.Collection:
    """Get or create the ChromaDB collection used to store PDF chunk embeddings."""
    client = get_chroma_client()
    return client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )


# WHY: Storing deterministic IDs (filename + page + chunk_index) with upsert
# prevents duplicate entries if the same PDF is uploaded twice. Saving filename
# and page metadata alongside each vector enables accurate source citations later.
def add_chunks(
    chunks: list[dict[str, Any]],
    embeddings: list[list[float]],
) -> None:
    """Store text chunks, their embedding vectors, and metadata in ChromaDB.

    Each chunk dictionary is expected to include text and metadata such as
    source filename, page number, and chunk index.
    """
    if not chunks:
        return

    collection = get_collection()
    ids = [
        f"{chunk['metadata']['source']}_p{chunk['metadata']['page']}_c{chunk['metadata']['chunk_index']}"
        for chunk in chunks
    ]
    documents = [chunk["text"] for chunk in chunks]
    metadatas = [chunk["metadata"] for chunk in chunks]

    collection.upsert(
        ids=ids,
        documents=documents,
        embeddings=embeddings,
        metadatas=metadatas,
    )


# WHY: Querying with n_results capped to collection.count() avoids ChromaDB
# errors on small or empty collections. Returning text, metadata, and distance
# gives the RAG layer everything needed for prompt building and citations.
def query_similar_chunks(
    query_embedding: list[float],
    top_k: int = 4,
    filename_filter: str | None = None,
) -> list[dict[str, Any]]:
    """Search ChromaDB for the top-k chunks most similar to the query embedding.

    Optionally filters results to a specific PDF filename and returns matched
    texts, metadata, and similarity distances.
    """
    collection = get_collection()
    total_chunks = collection.count()
    if total_chunks == 0:
        return []

    query_kwargs: dict[str, Any] = {
        "query_embeddings": [query_embedding],
        "n_results": min(top_k, total_chunks),
        "include": ["documents", "metadatas", "distances"],
    }
    if filename_filter:
        query_kwargs["where"] = {"source": filename_filter}

    results = collection.query(**query_kwargs)
    documents = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]
    distances = results.get("distances", [[]])[0]

    return [
        {"text": doc, "metadata": meta, "distance": dist}
        for doc, meta, dist in zip(documents, metadatas, distances)
    ]


# WHY: Reading only metadata from ChromaDB avoids loading large chunk texts or
# embedding vectors into memory just to list which PDFs have been uploaded.
def list_documents() -> list[str]:
    """Return a sorted list of unique PDF filenames stored in ChromaDB."""
    collection = get_collection()
    if collection.count() == 0:
        return []

    results = collection.get(include=["metadatas"])
    metadatas = results.get("metadatas") or []
    filenames = {meta["source"] for meta in metadatas if meta and "source" in meta}
    return sorted(filenames)


# WHY: Deleting by metadata filter removes every chunk belonging to a PDF in
# one call, and checking existing IDs first lets the API report 404 when a
# requested filename is not in the store.
def delete_document(filename: str) -> int:
    """Delete all stored chunks and embeddings belonging to a given PDF filename."""
    collection = get_collection()
    existing = collection.get(where={"source": filename}, include=[])
    chunk_ids = existing.get("ids") or []
    if not chunk_ids:
        return 0

    collection.delete(where={"source": filename})
    return len(chunk_ids)


def get_existing_ids(ids: list[str]) -> set[str]:
    """Return the subset of ``ids`` that already exist in the pdf_documents collection."""
    if not ids:
        return set()

    collection = get_collection()
    found: set[str] = set()
    for start in range(0, len(ids), _CHROMA_GET_BATCH_SIZE):
        batch_ids = ids[start : start + _CHROMA_GET_BATCH_SIZE]
        result = collection.get(ids=batch_ids, include=[])
        found.update(result.get("ids") or [])
    return found


def get_existing_text_hashes(ids: list[str]) -> dict[str, str | None]:
    """Return a mapping of existing chunk ID -> stored ``text_hash`` metadata."""
    if not ids:
        return {}

    collection = get_collection()
    hashes: dict[str, str | None] = {}
    for start in range(0, len(ids), _CHROMA_GET_BATCH_SIZE):
        batch_ids = ids[start : start + _CHROMA_GET_BATCH_SIZE]
        result = collection.get(ids=batch_ids, include=["metadatas"])
        found_ids = result.get("ids") or []
        metadatas = result.get("metadatas") or []
        for doc_id, meta in zip(found_ids, metadatas):
            hashes[doc_id] = meta.get("text_hash") if isinstance(meta, dict) else None
    return hashes


def delete_stale_chunks(filename: str, valid_ids: set[str]) -> int:
    """Delete stored chunks for ``filename`` whose IDs are not in ``valid_ids``."""
    collection = get_collection()
    existing = collection.get(where={"source": filename}, include=[])
    existing_ids = existing.get("ids") or []
    stale_ids = [doc_id for doc_id in existing_ids if doc_id not in valid_ids]
    if not stale_ids:
        return 0

    for start in range(0, len(stale_ids), _CHROMA_GET_BATCH_SIZE):
        collection.delete(ids=stale_ids[start : start + _CHROMA_GET_BATCH_SIZE])
    return len(stale_ids)
