"""Trạng thái bền vững của tài liệu, dùng chung giữa API và worker."""

from app.core.db import get_conn
from app.core.metrics import ingestion_errors_total


def create_pending_document(filename: str) -> int:
    with get_conn() as conn:
        row = conn.execute(
            "INSERT INTO documents (filename, status) VALUES (%s, 'pending') RETURNING id",
            (filename,),
        ).fetchone()
        return int(row[0])


def document_state(document_id: int) -> tuple[str, int] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT status, chunk_count FROM documents WHERE id = %s", (document_id,)
        ).fetchone()
        return (str(row[0]), int(row[1])) if row else None


def remove_document(document_id: int) -> bool:
    # DELETE chờ cùng khóa dòng với commit của worker. FK xóa cả chunk và vector.
    with get_conn() as conn, conn.transaction():
        row = conn.execute(
            "DELETE FROM documents WHERE id = %s RETURNING id", (document_id,)
        ).fetchone()
        return row is not None


def fail_pending_document(document_id: int) -> None:
    with get_conn() as conn:
        result = conn.execute(
            "UPDATE documents SET status = 'failed' WHERE id = %s AND status = 'pending'",
            (document_id,),
        )
    if result.rowcount:
        ingestion_errors_total.inc()
