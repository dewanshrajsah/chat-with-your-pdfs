"""Retrieval-Augmented Generation (RAG) orchestration using Gemini and ChromaDB."""

from typing import Any

from app.db import save_message
from app.embeddings import embed_query, get_genai_client
from app.vectorstore import query_similar_chunks

LLM_MODEL = "gemini-3.5-flash-lite"
FALLBACK_NOT_FOUND = "I couldn't find that in the documents"

# ==============================================================================
# FINAL RAG PROMPT TEMPLATE
# ==============================================================================
RAG_PROMPT_TEMPLATE = """You are a helpful assistant that answers questions strictly using the provided document context.

Instructions:
- Answer ONLY from the Context below. Do not use outside knowledge or guess.
- If the answer is not contained in the Context, reply with exactly: "I couldn't find that in the documents"
- Keep your answer clear and concise.

Context:
{context}

Question:
{question}

Answer:"""


# WHY: Formatting each retrieved chunk with its filename and page header makes
# it easy for the LLM to distinguish between documents and cite accurate sources.
def format_context(context_chunks: list[dict[str, Any]]) -> str:
    """Format retrieved ChromaDB chunks into a readable context block."""
    sections: list[str] = []
    for chunk in context_chunks:
        meta = chunk.get("metadata") or {}
        filename = meta.get("source", "unknown")
        page = meta.get("page", "?")
        sections.append(f"[Source: {filename}, Page {page}]\n{chunk['text']}")
    return "\n\n---\n\n".join(sections)


# WHY: Keeping prompt assembly in its own function using RAG_PROMPT_TEMPLATE
# makes the exact instructions sent to the LLM transparent and easy to inspect.
def build_prompt(
    question: str,
    context_chunks: list[dict[str, Any]],
    chat_history: list[dict[str, Any]] | None = None,
) -> str:
    """Construct a grounded prompt for the LLM from retrieved chunks and the question."""
    context_text = format_context(context_chunks)
    return RAG_PROMPT_TEMPLATE.format(context=context_text, question=question)


# WHY: Isolating the Gemini text generation call allows us to swap models or
# add generation config in one place without touching retrieval or storage logic.
def generate_answer(prompt: str) -> str:
    """Send the assembled prompt to the Gemini LLM and return the generated text."""
    client = get_genai_client()
    response = client.models.generate_content(
        model=LLM_MODEL,
        contents=prompt,
    )
    return (response.text or "").strip() or FALLBACK_NOT_FOUND


# WHY: Running retrieval, prompt building, generation, and SQLite persistence in
# one pipeline guarantees every question and answer is saved together under the
# same session_id, and short-circuits cleanly if no PDF chunks exist yet.
def answer_question(
    session_id: str,
    question: str,
    top_k: int = 4,
    filename_filter: str | None = None,
) -> dict[str, Any]:
    """Execute the end-to-end RAG flow for a user question.

    1. Embed the question using Gemini.
    2. Retrieve the top-k (default 4) relevant chunks from ChromaDB.
    3. Build the grounded prompt and generate an answer with Gemini.
    4. Save the user question and assistant answer to SQLite.
    5. Return the answer text along with source citations.
    """
    query_embedding = embed_query(question)
    chunks = query_similar_chunks(
        query_embedding=query_embedding,
        top_k=top_k,
        filename_filter=filename_filter,
    )

    if not chunks:
        answer = FALLBACK_NOT_FOUND
        sources: list[dict[str, Any]] = []
    else:
        prompt = build_prompt(question=question, context_chunks=chunks)
        answer = generate_answer(prompt)
        sources = [
            {
                "filename": (chunk.get("metadata") or {}).get("source", "unknown"),
                "page": (chunk.get("metadata") or {}).get("page", 0),
                "text_snippet": chunk["text"][:200],
            }
            for chunk in chunks
        ]

    save_message(session_id=session_id, role="user", content=question)
    save_message(session_id=session_id, role="assistant", content=answer, sources=sources)

    return {
        "answer": answer,
        "sources": sources,
    }
