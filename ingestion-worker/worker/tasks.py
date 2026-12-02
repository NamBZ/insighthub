"""ARQ điều phối retry, CPU và I/O đồng bộ chạy trong executor riêng."""

import asyncio
import json
import logging
from typing import Any

from app.core.config import get_settings
from app.services.document_state import document_state, fail_pending_document
from app.services.ingestion import process_document
from arq import Retry
from psycopg import OperationalError

logger = logging.getLogger("insighthub.worker")


async def ingest_document(
    ctx: dict[str, Any], document_id: int, filename: str, content: bytes
) -> int:
    cfg = get_settings()
    attempt = ctx["job_try"]
    fields = {"document_id": document_id, "job_id": ctx["job_id"], "attempt": attempt}
    slots: asyncio.Semaphore = ctx["slots"]

    def release_thread(future: asyncio.Future[int]) -> None:
        # Thread có thể hoàn tất sau khi coroutine bị timeout hoặc bị hủy.
        slots.release()
        if not future.cancelled():
            future.exception()

    try:
        async with asyncio.timeout(cfg.ingestion_timeout_seconds):
            await slots.acquire()
            try:
                future = asyncio.get_running_loop().run_in_executor(
                    ctx["executor"], process_document, document_id, filename, content
                )
            except BaseException:
                slots.release()
                raise
            future.add_done_callback(release_thread)
            count = await asyncio.shield(future)
    except Exception as exc:
        if isinstance(exc, OperationalError) and attempt < cfg.ingestion_max_tries:
            logger.warning(
                json.dumps({**fields, "status": "retry", "error": type(exc).__name__})
            )
            raise Retry(defer=5 * 2 ** (attempt - 1)) from exc

        # UPDATE có điều kiện cùng khóa dòng với commit của pipeline.
        await asyncio.to_thread(fail_pending_document, document_id)
        state = await asyncio.to_thread(document_state, document_id)
        if state is None:
            logger.info(json.dumps({**fields, "status": "deleted"}))
            return 0
        if state[0] == "ready":
            return state[1]  # Commit thắng cuộc đua với timeout.
        logger.error(
            json.dumps({**fields, "status": "failed", "error": type(exc).__name__})
        )
        raise
    logger.info(json.dumps({**fields, "status": "ready", "chunk_count": count}))
    return count
