"""Contract ARQ và phép đo queue dành riêng cho ingestion."""

import asyncio
import logging

from arq.connections import ArqRedis
from arq.constants import in_progress_key_prefix, job_key_prefix, retry_key_prefix
from arq.jobs import Job, JobStatus
from redis.exceptions import ExecAbortError, RedisError

from app.services.document_state import document_state, fail_pending_document

QUEUE = "insighthub:ingestion"
JOB = "ingest_document"
logger = logging.getLogger("insighthub.queue")


class QueueUnavailable(Exception):
    pass


def _job_id(document_id: int) -> str:
    return f"ingest:{document_id}"


# Chỉ dọn job chưa được nhận. Worker giữ lease tự giải phóng payload khi kết thúc.
_DISCARD = """
if redis.call('EXISTS', KEYS[2]) == 0 then
    redis.call('ZREM', KEYS[1], ARGV[1])
    redis.call('DEL', KEYS[3], KEYS[4])
end
return 0
"""


async def discard_queued_document(redis: ArqRedis, document_id: int) -> None:
    job_id = _job_id(document_id)
    try:
        await redis.execute_command(  # type: ignore[no-untyped-call]
            "EVAL",
            _DISCARD,
            4,
            QUEUE,
            in_progress_key_prefix + job_id,
            job_key_prefix + job_id,
            retry_key_prefix + job_id,
            job_id,
        )
    except (RedisError, OSError):
        # DB đã commit. Job còn lại sẽ bỏ qua tài liệu đã xóa, payload có TTL.
        logger.warning("Chưa dọn được job ingestion document_id=%d", document_id)


async def enqueue_document(
    redis: ArqRedis, document_id: int, filename: str, content: bytes
) -> None:
    job_id = _job_id(document_id)
    # Phân biệt lỗi kết nối trước khi gửi với mất ACK sau EXEC.
    try:
        await redis.ping()
    except (RedisError, OSError) as exc:
        await asyncio.to_thread(fail_pending_document, document_id)
        raise QueueUnavailable from exc

    try:
        job = await redis.enqueue_job(
            JOB, document_id, filename, content, _job_id=job_id, _queue_name=QUEUE
        )
        if job is not None:
            return
    except ExecAbortError as exc:
        await asyncio.to_thread(fail_pending_document, document_id)
        raise QueueUnavailable from exc
    except (RedisError, OSError):
        pass  # Redis có thể đã commit transaction.

    try:
        status = await Job(job_id, redis, _queue_name=QUEUE).status()
        if status in (JobStatus.in_progress, JobStatus.complete):
            return
        if status in (JobStatus.queued, JobStatus.deferred) and await redis.exists(
            job_key_prefix + job_id
        ):
            return
    except (RedisError, OSError):
        pass
    state = await asyncio.to_thread(document_state, document_id)
    if state and state[0] in ("ready", "failed"):
        return  # Worker hoàn tất trước khi API kiểm tra ACK.
    logger.warning("Chưa xác nhận enqueue document_id=%d", document_id)
    raise QueueUnavailable


# ARQ 0.26 giữ cả job đang chạy trong ZSET. Chỉ đọc ID và kiểm tra key,
# không GET payload (có thể tới 10 MiB). Một snapshot dùng chung cho mọi replica.
_DEPTH = """
local cached = redis.call('GET', KEYS[2])
if cached then return tonumber(cached) end
local clock = redis.call('TIME')
local now = clock[1] * 1000 + math.floor(clock[2] / 1000)
local due = redis.call('ZCOUNT', KEYS[1], '-inf', now)
local depth = 0
for offset = 0, due - 1, 256 do
    local ids = redis.call('ZRANGE', KEYS[1], offset, math.min(offset + 255, due - 1))
    for _, id in ipairs(ids) do
        if redis.call('EXISTS', ARGV[1] .. id) == 1
           and redis.call('EXISTS', ARGV[2] .. id) == 0 then
            depth = depth + 1
        end
    end
end
redis.call('SET', KEYS[2], depth, 'EX', 15)
return depth
"""


async def queue_depth(redis: ArqRedis) -> float:
    try:
        value = await redis.execute_command(  # type: ignore[no-untyped-call]  # redis-py 5.2
            "EVAL",
            _DEPTH,
            2,
            QUEUE,
            QUEUE + ":depth",
            job_key_prefix,
            in_progress_key_prefix,
        )
        return float(value)
    except (RedisError, OSError):
        return float("nan")
