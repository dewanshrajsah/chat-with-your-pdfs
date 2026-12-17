"""End-to-end test script for the PDF RAG backend.

Uploads a sample in-memory PDF, checks Swagger UI at /docs, asks 2 questions,
and prints the answers, cited sources, and saved chat history.

Run from the backend/ directory:
    python tests/test_flow.py
"""

import os
import sys
from pathlib import Path

# Ensure `app` is importable when running `python tests/test_flow.py` from backend/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


def build_sample_pdf(pages: list[str]) -> bytes:
    """Build a minimal, valid multi-page PDF in pure Python (no extra libraries)."""

    def _escape(text: str) -> str:
        return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    objects: list[bytes] = []

    # Object 1: Catalog, Object 2: Pages (kids filled in below)
    objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")

    page_obj_ids = []
    # Object 3: Font
    font_obj_id = 3
    next_id = 4

    page_entries: list[tuple[int, bytes, bytes]] = []
    for text in pages:
        page_id = next_id
        content_id = next_id + 1
        next_id += 2
        page_obj_ids.append(page_id)

        stream_data = f"BT /F1 12 Tf 72 720 Td ({_escape(text)}) Tj ET".encode("latin-1")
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


def main() -> None:
    """Run the upload -> ask (x2) -> history -> Swagger UI verification flow."""
    sample_pdf = build_sample_pdf(
        [
            "Project Aurora is a solar-powered weather station deployed in Ladakh at 4500 meters altitude. "
            "Its battery lasts 72 hours without sunlight.",
            "The lead engineer for Project Aurora is Dr. Maya Lin, and the telemetry interval is 15 minutes.",
        ]
    )

    session_id = "test-session-001"
    questions = [
        "How long does Project Aurora's battery last without sunlight?",
        "Who is the lead engineer for Project Aurora and what is the telemetry interval?",
    ]

    with TestClient(app) as client:
        # 1. Verify Swagger UI (/docs)
        docs_res = client.get("/docs")
        print(f"GET /docs -> {docs_res.status_code}")
        assert docs_res.status_code == 200, f"/docs failed: {docs_res.text}"
        assert "Swagger UI" in docs_res.text

        # 2. Upload sample PDF
        upload_res = client.post(
            "/upload",
            files={"file": ("project_aurora.pdf", sample_pdf, "application/pdf")},
        )
        print(f"POST /upload -> {upload_res.status_code}: {upload_res.json()}")
        assert upload_res.status_code == 200, f"/upload failed: {upload_res.text}"

        # 3. Ask 2 questions
        for idx, question in enumerate(questions, start=1):
            ask_res = client.post(
                "/ask",
                json={"question": question, "session_id": session_id},
            )
            print(f"\n--- Question {idx} ---")
            print(f"Q: {question}")
            print(f"Status: {ask_res.status_code}")
            data = ask_res.json()
            assert ask_res.status_code == 200, f"/ask failed: {data}"
            print(f"A: {data['answer']}")
            print("Sources:")
            for src in data["sources"]:
                print(
                    f"  - {src['filename']} (page {src['page']}): {src['text_snippet']}"
                )

        # 4. Verify chat history and documents list
        history_res = client.get(f"/history/{session_id}")
        print(
            f"\nGET /history/{session_id} -> {history_res.status_code}, "
            f"messages={len(history_res.json().get('messages', []))}"
        )
        docs_list_res = client.get("/documents")
        print(f"GET /documents -> {docs_list_res.status_code}: {docs_list_res.json()}")


if __name__ == "__main__":
    main()
