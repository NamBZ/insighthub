"""Chạy bằng arq worker.settings.WorkerSettings."""

import asyncio
import logging
import socket
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from app.core.config import get_settings
from app.core.db import close_pool, get_pool
from app.core.ingestion_queue import QUEUE
from app.core.metrics import ingestion_errors_total
from arq.connections import RedisSettings
from prometheus_client import CollectorRegistry, start_http_server

from worker.tasks import ingest_document

cfg = get_settings()


async def startup(ctx: dict[str, Any]) -> None:
    # ARQ mặc định log repr(args) ở INFO, gồm cả nội dung file.
    logging.getLogger("arq.worker").setLevel(logging.WARNING)
    logging.basicConfig(level=cfg.log_level, format="%(message)s")
    get_pool()
    ctx["executor"] = ThreadPoolExecutor(max_workers=cfg.ingestion_concurrency)
    ctx["slots"] = asyncio.Semaphore(cfg.ingestion_concurrency)
    registry = CollectorRegistry()
    registry.register(ingestion_errors_total)
    ctx["metrics_server"], ctx["metrics_thread"] = start_http_server(
        9090, registry=registry
    )


async def shutdown(ctx: dict[str, Any]) -> None:
    await asyncio.to_thread(ctx["executor"].shutdown, wait=True)
    await asyncio.to_thread(ctx["metrics_server"].shutdown)
    ctx["metrics_server"].server_close()
    ctx["metrics_thread"].join()
    close_pool()


class WorkerSettings:
    functions = (ingest_document,)
    redis_settings = RedisSettings.from_dsn(cfg.redis_url)
    queue_name = QUEUE
    max_jobs = cfg.ingestion_concurrency
    job_timeout = cfg.ingestion_timeout_seconds + 60
    max_tries = cfg.ingestion_max_tries
    keep_result = 0
    job_completion_wait = 30
    health_check_interval = 10
    health_check_key = f"{QUEUE}:health:{socket.gethostname()}"
    on_startup = startup
    on_shutdown = shutdown
