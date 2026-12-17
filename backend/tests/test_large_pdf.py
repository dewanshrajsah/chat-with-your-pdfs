"""End-to-end test script for large (120-page) PDF ingestion and deduplication.

Generates a 120-page in-memory PDF (~2,500 chars/page), uploads it via POST /upload,
polls GET /upload/{job_id} until completion, queries a specific page (page 87),
and re-uploads the same file to verify skipped_existing == num_chunks.

Run from the backend/ directory:
    python tests/test_large_pdf.py --mock
    python tests/test_large_pdf.py
"""

import argparse
import hashlib
import math
import os
import re
import sys
import tempfile
import time
import types as py_types
from pathlib import Path
from unittest.mock import patch

# Ensure `app` is importable when running `python tests/test_large_pdf.py` from backend/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def build_sample_pdf(pages: list[str]) -> bytes:
    """Build a minimal, valid multi-page PDF in pure Python (no extra libraries)."""

    def _escape(text: str) -> str:
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    objects: list[bytes] = []
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")

    page_obj_ids: list[int] = []
    font_obj_id = 3
    next_id = 4

    page_entries: list[tuple[int, bytes, bytes]] = []
    for text in pages:
        page_id = next_id
        content_id = next_id + 1
        next_id += 2
        page_obj_ids.append(page_id)

        stream_data = f"BT /F1 10 Tf 36 750 Td ({_escape(text)}) Tj ET".encode("latin-1")
        content_obj = (
            f"{content_id} 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode("latin-1")
            + stream_data
            + b"\nendstream\nendobj\n"
        )
        page_obj = (
            f"{page_id} 0 obj\n<< /Type /Page /Parent 2 0 R "
            f"/MediaBox [0 0 612 792] /Resources << /Font << /F1 {font_obj_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>\nendobj\n"
        ).encode("latin-1")
        page_entries.append((page_id, page_obj, content_obj))

    kids_str = " ".join(f"{pid} 0 R" for pid in page_obj_ids)
    objects.append(
        f"2 0 obj\n<< /Type /Pages /Kids [{kids_str}] /Count {len(page_obj_ids)} >>\nendobj\n".encode(
            "latin-1"
        )
    )
    objects.append(
        b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
    )
    for _, page_obj, content_obj in page_entries:
        objects.append(page_obj)
        objects.append(content_obj)

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n".encode("latin-1"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    pdf.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "latin-1"
        )
    )
    return bytes(pdf)


def generate_large_pages(num_pages: int = 120, target_chars: int = 2500) -> list[str]:
    """Generate distinct, varied text (~2,500 chars) for each page."""
    topics = [
        "hydrology", "aerodynamics", "cryptography", "botany", "seismology",
        "acoustics", "metallurgy", "optics", "cartography", "thermodynamics",
    ]
    pages: list[str] = []
    for page_num in range(1, num_pages + 1):
        topic = topics[(page_num - 1) % len(topics)]
        if page_num == 87:
            header = (
                "Page 87 Field Report: The Cobalt Orchid Beacon at Station-87 "
                "operates at 433.92 MHz with a backup lithium array rated for 140 hours. "
            )
        else:
            header = (
                f"Page {page_num} Technical Archive ({topic}): "
                f"Observation record REC-{page_num:04d} documents sensor calibration "
                f"and baseline telemetry for sector {page_num * 3}. "
            )

        filler_parts = []
        idx = 1
        while len(header) + sum(len(p) for p in filler_parts) < target_chars:
            filler_parts.append(
                f"[P{page_num}-S{idx}] Sector {page_num} {topic} measurement "
                f"alpha={page_num * 7 + idx} beta={(page_num * idx) % 97} "
                f"verified nominal under standard operating conditions. "
            )
            idx += 1

        page_text = (header + "".join(filler_parts))[:target_chars]
        pages.append(page_text)
    return pages


def _deterministic_vector(text: str, dim: int = 384) -> list[float]:
    """Hash text tokens into a normalized deterministic vector for --mock mode."""
    vec = [0.0] * dim
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    for tok in tokens:
        digest = hashlib.sha256(tok.encode("utf-8")).digest()
        bucket = int.from_bytes(digest[:4], "big") % dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[bucket] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def poll_until_done(client, job_id: str, timeout_seconds: int = 1200) -> dict:
    """Poll GET /upload/{job_id} until status is 'done' or raise on error/timeout."""
    deadline = time.monotonic() + timeout_seconds
    last_reported = (-1, -1)

    while time.monotonic() < deadline:
        res = client.get(f"/upload/{job_id}")
        assert res.status_code == 200, f"GET /upload/{job_id} failed: {res.status_code} {res.text}"
        job = res.json()
        done, total = job.get("done", 0), job.get("total", 0)
        if (done, total) != last_reported:
            pct = int(round((done / total) * 100)) if total else 0
            print(f"  progress: {done}/{total} ({pct}%) [status={job['status']}]", flush=True)
            last_reported = (done, total)

        if job["status"] == "done":
            return job["result"]
        if job["status"] == "error":
            raise AssertionError(
                f"Upload job {job_id} failed (http_status={job.get('http_status')}): {job.get('error')}"
            )
        time.sleep(0.2 if os.getenv("_LARGE_PDF_MOCK") == "1" else 2.0)

    raise AssertionError(f"Upload job {job_id} timed out after {timeout_seconds}s")


def run_test(use_mock: bool) -> None:
    """Run the 120-page PDF upload, retrieval, and deduplication test."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        os.environ["CHROMA_PERSIST_DIR"] = os.path.join(tmpdir, "chroma")
        os.environ["SQLITE_DB_PATH"] = os.path.join(tmpdir, "chat_history.db")
        os.environ["PDF_STORAGE_DIR"] = os.path.join(tmpdir, "pdfs")
        if use_mock:
            os.environ["_LARGE_PDF_MOCK"] = "1"
            os.environ["GEMINI_API_KEY"] = "mock-key"

        from fastapi.testclient import TestClient  # noqa: E402
        from app import embeddings as emb_mod  # noqa: E402
        from app import rag as rag_mod  # noqa: E402
        from app.main import app  # noqa: E402

        embed_call_count = 0

        class _FakeModels:
            def embed_content(self, model, contents, config=None):
                nonlocal embed_call_count
                embed_call_count += 1
                items = [contents] if isinstance(contents, str) else list(contents)
                return py_types.SimpleNamespace(
                    embeddings=[
                        py_types.SimpleNamespace(values=_deterministic_vector(text))
                        for text in items
                    ]
                )

            def generate_content(self, model, contents):
                return py_types.SimpleNamespace(
                    text="According to page 87, the Cobalt Orchid Beacon operates at 433.92 MHz."
                )

        fake_client = py_types.SimpleNamespace(models=_FakeModels())

        pages = generate_large_pages(num_pages=120, target_chars=2500)
        pdf_bytes = build_sample_pdf(pages)
        filename = "large_120_page_test.pdf"
        print(f"Generated {len(pages)}-page PDF ({len(pdf_bytes):,} bytes)")

        def _execute():
            nonlocal embed_call_count
            with TestClient(app) as client:
                # 1. First upload
                up1 = client.post(
                    "/upload",
                    files={"file": (filename, pdf_bytes, "application/pdf")},
                )
                assert up1.status_code == 202, f"Expected 202, got {up1.status_code}: {up1.text}"
                job1 = up1.json()
                print(f"Upload #1 started: job_id={job1['job_id']}")

                res1 = poll_until_done(client, job1["job_id"], timeout_seconds=1200)
                print(f"Upload #1 result: {res1}")
                assert res1["num_chunks"] > 300, f"Expected >300 chunks, got {res1['num_chunks']}"
                assert res1["num_pages"] == 120
                assert res1["skipped_existing"] == 0

                # 2. Verify GET /documents lists the file
                docs_res = client.get("/documents")
                assert docs_res.status_code == 200
                assert filename in docs_res.json().get("documents", [])

                # 3. Ask a question targeting page 87
                ask_res = client.post(
                    "/ask",
                    json={
                        "question": "What frequency does the Cobalt Orchid Beacon on page 87 operate at?",
                        "session_id": "large-pdf-test-session",
                    },
                )
                assert ask_res.status_code == 200, f"/ask failed: {ask_res.text}"
                ask_data = ask_res.json()
                cited_pages = [src["page"] for src in ask_data.get("sources", [])]
                print(f"Cited pages for page-87 question: {cited_pages}")
                assert 87 in cited_pages, f"Expected page 87 in sources, got {cited_pages}"

                # 4. Re-upload same file and verify full deduplication
                calls_before_reupload = embed_call_count
                up2 = client.post(
                    "/upload",
                    files={"file": (filename, pdf_bytes, "application/pdf")},
                )
                assert up2.status_code == 202, f"Expected 202, got {up2.status_code}: {up2.text}"
                job2 = up2.json()
                print(f"Upload #2 (re-upload) started: job_id={job2['job_id']}")

                res2 = poll_until_done(client, job2["job_id"], timeout_seconds=1200)
                print(f"Upload #2 result: {res2}")
                assert res2["skipped_existing"] == res1["num_chunks"], (
                    f"Expected skipped_existing={res1['num_chunks']}, got {res2['skipped_existing']}"
                )
                if use_mock:
                    assert embed_call_count == calls_before_reupload, (
                        "Expected 0 embedding API calls on duplicate re-upload"
                    )

        if use_mock:
            with patch.object(emb_mod, "get_genai_client", return_value=fake_client), \
                 patch.object(rag_mod, "get_genai_client", return_value=fake_client), \
                 patch.object(emb_mod, "EMBED_TPM_BUDGET", 10_000_000):
                _execute()
        else:
            _execute()

    print("LARGE_PDF_TEST_PASSED")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Test 120-page PDF ingestion & deduplication.")
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Monkeypatch Gemini calls with deterministic fake vectors (no API quota used).",
    )
    args = parser.parse_args()
    run_test(use_mock=args.mock)
