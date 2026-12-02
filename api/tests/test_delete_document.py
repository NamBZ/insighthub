import asyncio
import os
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from app.core.db import get_conn
from app.core.ingestion_queue import enqueue_document
from app.main import app
from app.services.document_state import create_pending_document, remove_document
from app.services.ingestion import process_document
from arq import Worker
from arq.connections import ArqRedis
from arq.constants import in_progress_key_prefix, job_key_prefix, retry_key_prefix
from httpx import ASGITransport, AsyncClient, Response
from psycopg import OperationalError
from redis.exceptions import ConnectionError
from worker.tasks import ingest_document


class DeleteApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.client = AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        )
        self.addAsyncCleanup(self.client.aclose)

    async def test_missing_returns_404(self) -> None:
        with patch("app.routers.documents.remove_document", return_value=False):
            res = await self.client.delete("/documents/10")
        self.assertEqual(res.status_code, 404)

    async def test_redis_outage_after_commit(self) -> None:
        redis = AsyncMock()
        redis.execute_command.side_effect = ConnectionError()
        with (
            patch.object(app.state, "redis", redis, create=True),
            patch("app.routers.documents.remove_document", return_value=True),
            self.assertLogs("insighthub.queue", level="WARNING"),
        ):
            res = await self.client.delete("/documents/10")
        self.assertEqual((res.status_code, res.content), (204, b""))
        redis.execute_command.assert_awaited_once()

    async def test_db_error_leaves_job_alone(self) -> None:
        with (
            patch(
                "app.routers.documents.remove_document", side_effect=OperationalError()
            ),
            patch("app.routers.documents.discard_queued_document") as discard,
        ):
            res = await self.client.delete("/documents/10")
        self.assertEqual(res.status_code, 503)
        discard.assert_not_awaited()


@unittest.skipUnless(
    os.getenv("DAY1_INTEGRATION") == "1", "Cần PostgreSQL và Redis kiểm thử"
)
class DeleteIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.client = AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        )
        self.addAsyncCleanup(self.client.aclose)
        self.redis = ArqRedis.from_url(os.environ["REDIS_URL"])
        self.addAsyncCleanup(self.redis.aclose)
        self.enterContext(patch.object(app.state, "redis", self.redis, create=True))
        self.queue = f"test:{uuid4()}"
        self.enterContext(patch("app.core.ingestion_queue.QUEUE", self.queue))
        self.addAsyncCleanup(self.delete_keys, self.queue)

    async def delete_keys(self, *keys: str) -> None:
        await self.redis.delete(*keys)

    def create_doc(self, name: str) -> int:
        doc = create_pending_document(name)
        self.addCleanup(remove_document, doc)
        job = f"ingest:{doc}"
        self.addAsyncCleanup(
            self.delete_keys,
            job_key_prefix + job,
            retry_key_prefix + job,
            in_progress_key_prefix + job,
        )
        return doc

    async def test_pending_payload_and_concurrent_deletes(self) -> None:
        target = self.create_doc("same.txt")
        sibling = self.create_doc("same.txt")
        for doc in (target, sibling):
            await enqueue_document(self.redis, doc, "same.txt", b"test upload")
        job = f"ingest:{target}"
        await self.redis.set(retry_key_prefix + job, 1)
        responses = await asyncio.gather(
            self.client.delete(f"/documents/{target}"),
            self.client.delete(f"/documents/{target}"),
        )
        self.assertEqual(sorted(r.status_code for r in responses), [204, 404])
        self.assertEqual(
            next(r.content for r in responses if r.status_code == 204), b""
        )
        self.assertIsNone(await self.redis.zscore(self.queue, job))
        self.assertEqual(
            await self.redis.exists(job_key_prefix + job, retry_key_prefix + job), 0
        )
        self.assertIsNotNone(await self.redis.zscore(self.queue, f"ingest:{sibling}"))
        self.assertEqual(
            await self.redis.exists(f"{job_key_prefix}ingest:{sibling}"), 1
        )

    async def test_delete_during_worker_embedding(self) -> None:
        doc = self.create_doc("active.txt")
        job = f"ingest:{doc}"
        started, resume = threading.Event(), threading.Event()

        def delayed_embed(texts: list[str], input_type: str) -> list[list[float]]:
            started.set()
            if not resume.wait(timeout=10):
                raise TimeoutError("test worker")
            return [[1.0] * 1024 for _ in texts]

        await enqueue_document(self.redis, doc, "active.txt", b"active")
        with (
            ThreadPoolExecutor(max_workers=1) as executor,
            patch("app.services.ingestion.embed", side_effect=delayed_embed),
        ):
            runner = Worker(
                [ingest_document],
                redis_pool=ArqRedis.from_url(os.environ["REDIS_URL"]),
                queue_name=self.queue,
                burst=True,
                keep_result=0,
                poll_delay=0.05,
                handle_signals=False,
                ctx={"executor": executor, "slots": asyncio.Semaphore(1)},
            )
            task = asyncio.create_task(runner.async_run())
            try:
                self.assertTrue(await asyncio.to_thread(started.wait, 5))
                self.assertEqual(
                    (await self.client.delete(f"/documents/{doc}")).status_code, 204
                )
                self.assertEqual(
                    await self.redis.exists(in_progress_key_prefix + job), 1
                )
            finally:
                resume.set()
                try:
                    await asyncio.wait_for(task, timeout=10)
                finally:
                    await runner.close()
        self.assertEqual(
            (runner.jobs_complete, runner.jobs_retried, runner.jobs_failed), (1, 0, 0)
        )
        self.assertEqual(
            await self.redis.exists(in_progress_key_prefix + job, job_key_prefix + job),
            0,
        )
        with get_conn() as conn:
            self.assertIsNone(
                conn.execute(
                    "SELECT id FROM chunks WHERE document_id=%s", (doc,)
                ).fetchone()
            )

    async def test_delete_between_metadata_commit_and_enqueue(self) -> None:
        async def delete_then_enqueue(
            redis: ArqRedis, doc: int, name: str, body: bytes
        ) -> None:
            self.assertEqual(
                (await self.client.delete(f"/documents/{doc}")).status_code, 204
            )
            await enqueue_document(redis, doc, name, body)
            self.addAsyncCleanup(self.delete_keys, f"{job_key_prefix}ingest:{doc}")
            self.assertEqual(await redis.zcard(self.queue), 1)

        with patch(
            "app.routers.documents.enqueue_document", side_effect=delete_then_enqueue
        ):
            res = await self.client.post(
                "/documents", files={"file": ("race.txt", b"race")}
            )
        self.assertEqual(res.status_code, 410)
        self.assertEqual(await self.redis.zcard(self.queue), 0)

    async def test_cascade_and_subsequent_chat_with_duplicate_filename(self) -> None:
        name = f"{uuid4()}.txt"
        target, sibling = self.create_doc(name), self.create_doc(name)
        vector = [1.0] + [0.0] * 1023
        with patch("app.services.ingestion.embed", return_value=[vector]):
            process_document(target, name, b"deleted passage")
            process_document(sibling, name, b"retained passage")

        def chunk_texts(response: Response) -> set[str]:
            self.assertEqual(response.status_code, 200)
            return {
                c["chunk_text"]
                for c in response.json()["contexts"]
                if c["source"] == name
            }

        with (
            patch("app.services.retrieval.embed", return_value=[vector]),
            patch("app.services.llm.settings.llm_provider", "gemini"),
            patch("app.services.llm.settings.gemini_api_key", ""),
        ):
            query = {"question": "test", "top_k": 20}
            self.assertEqual(
                chunk_texts(await self.client.post("/chat", json=query)),
                {"deleted passage", "retained passage"},
            )
            self.assertEqual(
                (await self.client.delete(f"/documents/{target}")).status_code, 204
            )
            self.assertEqual(
                chunk_texts(await self.client.post("/chat", json=query)),
                {"retained passage"},
            )
            self.assertEqual(
                (await self.client.delete(f"/documents/{sibling}")).status_code, 204
            )
            after = await self.client.post("/chat", json=query)
            if after.status_code != 404:  # DB kiểm thử có thể có các tài liệu khác.
                self.assertEqual(chunk_texts(after), set())
                self.assertNotIn(name, after.json()["sources"])
                self.assertNotIn(
                    name, [s["filename"] for s in after.json()["source_details"]]
                )
        with get_conn() as conn:
            self.assertIsNone(
                conn.execute(
                    "SELECT id FROM documents WHERE id=%s", (target,)
                ).fetchone()
            )
            self.assertEqual(
                conn.execute(
                    "SELECT count(*) FROM chunks WHERE document_id=%s", (target,)
                ).fetchone()[0],
                0,
            )
