"""
InsightHub API — Application entrypoint
RAG Notebook API gateway. Chạy: uvicorn app.main:app
"""

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from arq.connections import ArqRedis
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.core.config import get_settings
from app.core.db import close_pool, get_pool
from app.core.ingestion_queue import QUEUE, queue_depth
from app.core.metrics import http_requests_total, ingestion_queue_depth
from app.routers import chat, documents, health

settings = get_settings()
logging.basicConfig(level=settings.log_level)
logger = logging.getLogger("insighthub.main")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    get_pool()  # mở connection pool khi khởi động
    logger.info("InsightHub API started — env=%s", settings.environment)
    redis = ArqRedis.from_url(
        settings.redis_url, socket_connect_timeout=2, socket_timeout=3
    )
    app.state.redis = redis
    try:
        yield
    finally:
        await redis.aclose()
        close_pool()
    logger.info("InsightHub API stopped")


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # ⚠️ Day 6: siết lại cho production
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def metrics_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    response = await call_next(request)
    http_requests_total.labels(
        method=request.method,
        endpoint=request.url.path,
        status=response.status_code,
    ).inc()
    return response


@app.get("/metrics")
async def metrics(request: Request) -> Response:
    ingestion_queue_depth.labels(queue=QUEUE).set(
        await queue_depth(request.app.state.redis)
    )
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


app.include_router(health.router)
app.include_router(documents.router)
app.include_router(chat.router)


@app.get("/", response_model=None)
async def root() -> dict[str, str]:
    return {"service": "InsightHub API", "version": "0.1.0", "docs": "/docs"}
