"""Google Gemini API embedding helpers using the google-genai SDK."""

from collections.abc import Iterator
import os
import random
import re
import time
from typing import Any
from dotenv import load_dotenv
from fastapi import HTTPException
from google import genai
from google.genai import errors, types

load_dotenv()

EMBEDDING_MODEL = "gemini-embedding-001"
EMBED_BATCH_SIZE = int(os.getenv("EMBED_BATCH_SIZE", "20"))
EMBED_TPM_BUDGET = int(os.getenv("EMBED_TPM_BUDGET", "25000"))
EMBED_MAX_RETRIES = int(os.getenv("EMBED_MAX_RETRIES", "8"))

_MAX_RETRY_WAIT_SECONDS = 90.0
_RETRY_IN_RE = re.compile(r"retry\s+in\s+(\d+(?:\.\d+)?)\s*s(?:ec(?:ond)?s?)?", re.IGNORECASE)
_RETRY_DELAY_TEXT_RE = re.compile(
    r"['\"]?retryDelay['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)s?['\"]?", re.IGNORECASE
)


# WHY: Centralizing client creation ensures every embedding call loads the API key
# from .env consistently and fails fast with a clear message if the key is missing.
def get_genai_client() -> genai.Client:
    """Load GEMINI_API_KEY from .env and return an initialized google.genai.Client."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY is not set in the environment or .env file.")
    return genai.Client(api_key=api_key)


def _parse_retry_delay_value(value: Any) -> float | None:
    """Parse a numeric or '<N>s' retryDelay value into positive seconds."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value) if value > 0 else None
    if isinstance(value, str):
        match = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*s?\s*", value, re.IGNORECASE)
        if match:
            seconds = float(match.group(1))
            return seconds if seconds > 0 else None
    return None


def _find_retry_delay_in_obj(obj: Any) -> float | None:
    """Recursively search structured error details for a retryDelay field."""
    if isinstance(obj, dict):
        if "retryDelay" in obj:
            parsed = _parse_retry_delay_value(obj["retryDelay"])
            if parsed is not None:
                return parsed
        for val in obj.values():
            found = _find_retry_delay_in_obj(val)
            if found is not None:
                return found
    elif isinstance(obj, (list, tuple)):
        for item in obj:
            found = _find_retry_delay_in_obj(item)
            if found is not None:
                return found
    return None


def _extract_retry_delay(exc: Exception) -> float | None:
    """Extract a server-suggested retry delay in seconds from an API error, if present."""
    details = getattr(exc, "details", None)
    if details is not None:
        found = _find_retry_delay_in_obj(details)
        if found is not None:
            return found

    for candidate in (getattr(exc, "message", None), str(exc)):
        if not isinstance(candidate, str) or not candidate:
            continue
        for pattern in (_RETRY_IN_RE, _RETRY_DELAY_TEXT_RE):
            match = pattern.search(candidate)
            if match:
                seconds = float(match.group(1))
                if seconds > 0:
                    return seconds
    return None


def _compute_retry_wait(attempt: int, exc: Exception) -> float:
    """Return suggested retry delay if present, else capped exponential backoff with jitter."""
    suggested = _extract_retry_delay(exc)
    if suggested is not None:
        return suggested

    base_delay = 5.0 * (2 ** (attempt - 1))
    jitter = random.uniform(0.0, base_delay * 0.25)
    return min(_MAX_RETRY_WAIT_SECONDS, base_delay + jitter)


# WHY: Yielding one batch at a time lets callers persist embeddings incrementally
# while pacing requests under EMBED_TPM_BUDGET so large PDFs don't exhaust free-tier TPM.
def embed_texts_iter(
    texts: list[str],
    batch_size: int | None = None,
) -> Iterator[tuple[int, list[list[float]]]]:
    """Yield ``(batch_start_index, batch_embeddings)`` for each embedded batch.

    Estimates tokens per batch as ``sum(len(text)) / 4`` and paces batches to stay
    within ``EMBED_TPM_BUDGET``. Retries HTTP 429 errors up to ``EMBED_MAX_RETRIES``
    times using server-suggested delays or capped exponential backoff with jitter.
    """
    if not texts:
        return

    effective_batch_size = batch_size if batch_size is not None else EMBED_BATCH_SIZE
    if effective_batch_size <= 0:
        raise ValueError("batch_size must be a positive integer.")

    client = get_genai_client()
    total_chunks = len(texts)
    total_batches = (total_chunks + effective_batch_size - 1) // effective_batch_size
    max_retries = EMBED_MAX_RETRIES

    for batch_num, i in enumerate(range(0, total_chunks, effective_batch_size), start=1):
        batch = texts[i : i + effective_batch_size]
        est_tokens = sum(len(text) for text in batch) / 4
        batch_start = time.monotonic()

        print(
            f"[embed_texts_iter] Batch {batch_num}/{total_batches}: "
            f"embedding {len(batch)} chunks ({i + 1}-{i + len(batch)} of {total_chunks}), "
            f"est. {est_tokens:.0f} tokens",
            flush=True,
        )

        batch_embeddings: list[list[float]] = []
        for attempt in range(1, max_retries + 1):
            try:
                response = client.models.embed_content(
                    model=EMBEDDING_MODEL,
                    contents=batch,
                    config=types.EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT"),
                )
                batch_embeddings = [
                    embedding.values for embedding in response.embeddings
                ]
                print(
                    f"[embed_texts_iter] Batch {batch_num}/{total_batches} complete "
                    f"({i + len(batch)}/{total_chunks} chunks embedded)",
                    flush=True,
                )
                break
            except errors.APIError as exc:
                is_rate_limit = getattr(exc, "code", None) == 429 or "429" in str(exc)
                if not is_rate_limit:
                    raise HTTPException(
                        status_code=502,
                        detail=f"Gemini embedding request failed: {exc}",
                    ) from exc

                if attempt == max_retries:
                    raise HTTPException(
                        status_code=429,
                        detail=(
                            f"Gemini embedding rate limit exceeded after {max_retries} tries. "
                            "Please wait a minute and try uploading again."
                        ),
                    ) from exc

                wait_time = _compute_retry_wait(attempt, exc)
                print(
                    f"[embed_texts_iter] 429 rate limit on batch {batch_num}/{total_batches} "
                    f"(attempt {attempt}/{max_retries}). Waiting {wait_time:.2f}s before retry...",
                    flush=True,
                )
                time.sleep(wait_time)

        yield i, batch_embeddings

        if i + effective_batch_size < total_chunks and EMBED_TPM_BUDGET > 0:
            min_duration = (est_tokens / EMBED_TPM_BUDGET) * 60.0
            elapsed = time.monotonic() - batch_start
            remaining = min_duration - elapsed
            if remaining > 0:
                print(
                    f"[embed_texts_iter] TPM pacing: sleeping {remaining:.2f}s "
                    f"(est. {est_tokens:.0f} tokens, budget {EMBED_TPM_BUDGET}/min)",
                    flush=True,
                )
                time.sleep(remaining)


# WHY: Thin wrapper around embed_texts_iter so existing callers that expect a flat
# list of vectors continue to work without modification.
def embed_texts(
    texts: list[str],
    batch_size: int | None = None,
) -> list[list[float]]:
    """Generate embedding vectors for a list of document text chunks.

    Calls the Gemini embedding model in batches with rate-limit retries
    and returns one float vector per input string.
    """
    if not texts:
        return []

    all_embeddings: list[list[float]] = []
    for _, batch_embeddings in embed_texts_iter(texts, batch_size=batch_size):
        all_embeddings.extend(batch_embeddings)
    return all_embeddings


# WHY: Queries use task_type="RETRIEVAL_QUERY" so Gemini maps the short user
# question into the same asymmetric search space as the longer document chunks.
def embed_query(query: str) -> list[float]:
    """Generate an embedding vector for a single user search query."""
    client = get_genai_client()
    response = client.models.embed_content(
        model=EMBEDDING_MODEL,
        contents=query,
        config=types.EmbedContentConfig(task_type="RETRIEVAL_QUERY"),
    )
    return response.embeddings[0].values
