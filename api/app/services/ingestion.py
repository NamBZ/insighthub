"""Pipeline ingestion đồng bộ, chạy trong executor của worker."""

import logging

from app.core.db import get_conn
from app.services.chunking import chunk_text
from app.services.document_state import document_state
from app.services.embeddings import embed

logger = logging.getLogger("insighthub.ingestion")


def extract_text(filename: str, content: bytes) -> str:
    """Trích text từ file. Hỗ trợ .txt, .md, .pdf."""
    lower = filename.lower()
    if lower.endswith((".txt", ".md")):
        return content.decode("utf-8", errors="ignore")
    if lower.endswith(".pdf"):
        import io

        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(content))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    raise ValueError(f"Định dạng không hỗ trợ: {filename}")


class DocumentInactive(Exception):
    """Tài liệu đã bị xóa hoặc đã kết thúc với trạng thái failed."""


def process_document(document_id: int, filename: str, content: bytes) -> int:
    """Trả về số chunk đã commit cho tài liệu, kể cả khi phát lại job."""
    state = document_state(document_id)
    if state is None or state[0] == "failed":
        raise DocumentInactive(document_id)
    if state[0] == "ready":
        return state[1]
    text = extract_text(filename, content)
    chunks = chunk_text(text)
    if not chunks:
        logger.warning("Document %s không có nội dung", document_id)

    # Embed theo batch — embedding API là bottleneck chính
    vectors = embed(chunks, input_type="document") if chunks else []

    with get_conn() as conn, conn.transaction():
        # Chỉ giữ khóa trong lúc commit kết quả, sau khi gọi provider.
        row = conn.execute(
            "SELECT status, chunk_count FROM documents WHERE id = %s FOR UPDATE",
            (document_id,),
        ).fetchone()
        if row is None or row[0] == "failed":
            raise DocumentInactive(document_id)
        if row[0] == "ready":
            return int(row[1])
        for chunk, vector in zip(chunks, vectors, strict=True):
            conn.execute(
                """
                    INSERT INTO chunks (document_id, chunk_text, embedding)
                    VALUES (%s, %s, %s::vector)
                    """,
                (document_id, chunk, vector),
            )
        conn.execute(
            "UPDATE documents SET status = 'ready', chunk_count = %s WHERE id = %s",
            (len(chunks), document_id),
        )
    logger.info("Document %s: %d chunks ingested", document_id, len(chunks))
    return len(chunks)
