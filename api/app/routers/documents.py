"""Upload tài liệu và xem trạng thái."""

import asyncio

from fastapi import APIRouter, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from psycopg import OperationalError

from app.core.db import get_conn
from app.core.ingestion_queue import (
    QueueUnavailable,
    discard_queued_document,
    enqueue_document,
)
from app.core.metrics import documents_total
from app.services.document_state import (
    create_pending_document,
    document_state,
    remove_document,
)

router = APIRouter(prefix="/documents", tags=["documents"])

ALLOWED_EXT = (".txt", ".md", ".pdf")
MAX_SIZE_MB = 10


@router.post(
    "",
    status_code=202,
    response_model=None,
    responses={410: {"description": "Tài liệu đã bị xóa trong lúc tải lên"}},
)
async def upload_document(
    file: UploadFile, request: Request
) -> dict[str, object] | JSONResponse:
    if not file.filename or not file.filename.lower().endswith(ALLOWED_EXT):
        raise HTTPException(400, f"Chỉ chấp nhận: {', '.join(ALLOWED_EXT)}")

    content = await file.read(MAX_SIZE_MB * 1024 * 1024 + 1)
    if len(content) > MAX_SIZE_MB * 1024 * 1024:
        raise HTTPException(413, f"File vượt quá {MAX_SIZE_MB}MB")

    try:
        document_id = await asyncio.to_thread(create_pending_document, file.filename)
    except OperationalError as exc:
        raise HTTPException(503, "Không thể xác nhận metadata tài liệu") from exc
    try:
        await enqueue_document(
            request.app.state.redis, document_id, file.filename, content
        )
        # GET có thể thấy metadata và DELETE có thể chạy trước khi enqueue xong.
        if await asyncio.to_thread(document_state, document_id) is None:
            await discard_queued_document(request.app.state.redis, document_id)
            raise HTTPException(410, "Tài liệu đã bị xóa trong lúc tải lên")
    except (QueueUnavailable, OperationalError):
        return JSONResponse(
            status_code=503,
            content={"id": document_id, "detail": "Chưa xác nhận được job ingestion"},
        )

    return {
        "id": document_id,
        "filename": file.filename,
        "status": "pending",
        "chunk_count": 0,
    }


@router.get("", response_model=None)
async def list_documents() -> list[dict[str, object]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, filename, status, chunk_count, created_at "
            "FROM documents ORDER BY created_at DESC"
        ).fetchall()

    # Cập nhật gauge cho Prometheus
    counts: dict[str, int] = {}
    for r in rows:
        counts[r[2]] = counts.get(r[2], 0) + 1
    for status in ("pending", "ready", "failed"):
        documents_total.labels(status=status).set(counts.get(status, 0))

    return [
        {
            "id": r[0],
            "filename": r[1],
            "status": r[2],
            "chunk_count": r[3],
            "created_at": r[4].isoformat() if r[4] else None,
        }
        for r in rows
    ]


@router.delete(
    "/{document_id}",
    status_code=204,
    response_class=Response,
    responses={
        404: {"description": "Không tìm thấy tài liệu"},
        503: {"description": "Chưa xác nhận được việc xóa trong database"},
    },
)
async def delete_document(document_id: int, request: Request) -> Response:
    """Xóa tài liệu và toàn bộ chunk, kể cả embedding của từng chunk."""
    try:
        deleted = await asyncio.to_thread(remove_document, document_id)
    except OperationalError as exc:
        raise HTTPException(503, "Chưa xác nhận được việc xóa tài liệu") from exc
    if not deleted:
        raise HTTPException(404, "Không tìm thấy tài liệu")
    await discard_queued_document(request.app.state.redis, document_id)
    return Response(status_code=204)
