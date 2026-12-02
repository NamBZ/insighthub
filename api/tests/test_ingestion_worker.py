import asyncio
import os
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from app.core.db import get_conn, get_pool
from app.services.document_state import (
    create_pending_document,
    document_state,
    fail_pending_document,
)
from app.services.ingestion import DocumentInactive, process_document
from arq import Retry, Worker
from arq.connections import ArqRedis
from psycopg import OperationalError
from worker.tasks import ingest_document


class WorkerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.pool = self.enterContext(ThreadPoolExecutor(max_workers=2))
        self.ctx = {
            "executor": self.pool,
            "slots": asyncio.Semaphore(2),
            "job_try": 1,
            "job_id": "test",
        }
        self.cfg = SimpleNamespace(ingestion_timeout_seconds=5, ingestion_max_tries=3)
        self.enterContext(patch("worker.tasks.get_settings", return_value=self.cfg))

    async def test_thread_concurrency_and_responsive_loop(self):
        release = threading.Event()
        started = threading.Barrier(3, timeout=3)
        thread_ids = set()

        def work(*_):
            thread_ids.add(threading.get_ident())
            if not release.is_set():
                started.wait()
            release.wait(timeout=4)
            return 1

        with patch("worker.tasks.process_document", side_effect=work) as run:
            jobs = [
                asyncio.create_task(ingest_document(self.ctx, i, "x.txt", b"x"))
                for i in range(3)
            ]
            try:
                await asyncio.to_thread(started.wait)
                self.assertEqual(run.call_count, 2)
                self.assertNotIn(threading.get_ident(), thread_ids)
            finally:
                release.set()
            self.assertEqual(await asyncio.gather(*jobs), [1, 1, 1])

    async def test_retry_then_terminal_error(self):
        with (
            patch("worker.tasks.process_document", side_effect=OperationalError()),
            patch("worker.tasks.fail_pending_document") as fail,
            patch("worker.tasks.document_state", return_value=("failed", 0)),
        ):
            with self.assertRaises(Retry) as retry:
                await ingest_document(self.ctx, 1, "x.txt", b"x")
            self.assertEqual(retry.exception.defer_score, 5000)
            fail.assert_not_called()
            self.ctx["job_try"] = 3
            with self.assertRaises(OperationalError):
                await ingest_document(self.ctx, 1, "x.txt", b"x")
            fail.assert_called_once_with(1)


@unittest.skipUnless(os.getenv("DAY1_INTEGRATION") == "1", "Cần DB kiểm thử riêng")
class PersistenceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        get_pool()
        self.doc = create_pending_document("test.txt")
        self.addCleanup(self.delete_document)

    def delete_document(self):
        with get_conn() as conn:
            conn.execute("DELETE FROM documents WHERE id=%s", (self.doc,))

    def count_chunks(self):
        with get_conn() as conn:
            return conn.execute(
                "SELECT count(*) FROM chunks WHERE document_id=%s", (self.doc,)
            ).fetchone()[0]

    async def test_arq_retries_db_error_then_finishes(self):
        redis = ArqRedis.from_url(os.environ["REDIS_URL"])
        queue = f"test:{uuid4()}"
        attempts = 0

        def flaky_db(*args):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                raise OperationalError("transient")
            return process_document(*args)

        with ThreadPoolExecutor(max_workers=1) as executor:
            runner = Worker(
                [ingest_document],
                redis_pool=redis,
                queue_name=queue,
                burst=True,
                poll_delay=0.05,
                handle_signals=False,
                keep_result=0,
                ctx={"executor": executor, "slots": asyncio.Semaphore(1)},
            )
            try:
                await redis.enqueue_job(
                    "ingest_document", self.doc, "x.txt", b"", _queue_name=queue
                )
                with patch("worker.tasks.process_document", side_effect=flaky_db):
                    await asyncio.wait_for(runner.async_run(), timeout=15)
                self.assertEqual(
                    (runner.jobs_retried, runner.jobs_complete, runner.jobs_failed),
                    (1, 1, 0),
                )
                self.assertEqual(document_state(self.doc), ("ready", 0))
            finally:
                await runner.close()

    async def test_deletion_during_embedding(self):
        started = threading.Event()
        resume = threading.Event()

        def delayed_embed(*args, **kwargs):
            started.set()
            resume.wait(timeout=4)
            return [[0.01] * 1024]

        with patch("app.services.ingestion.embed", side_effect=delayed_embed):
            job = asyncio.create_task(
                asyncio.to_thread(process_document, self.doc, "x.txt", b"x")
            )
            try:
                self.assertTrue(await asyncio.to_thread(started.wait, 3))
                await asyncio.to_thread(self.delete_document)
            finally:
                resume.set()
            with self.assertRaises(DocumentInactive):
                await job
        self.assertEqual(self.count_chunks(), 0)

    async def test_parallel_replay_and_existing_ready(self):
        barrier = threading.Barrier(2, timeout=4)

        def embed(chunks, **kwargs):
            barrier.wait()
            return [[0.01] * 1024 for _ in chunks]

        def process():
            return process_document(self.doc, "x.md", b"hello")

        with patch("app.services.ingestion.embed", side_effect=embed) as provider:
            self.assertEqual(
                await asyncio.gather(
                    asyncio.to_thread(process), asyncio.to_thread(process)
                ),
                [1, 1],
            )
            self.assertEqual(process(), 1)
            self.assertEqual(provider.call_count, 2)
        self.assertEqual(self.count_chunks(), 1)
        fail_pending_document(self.doc)
        self.assertEqual(document_state(self.doc), ("ready", 1))

    async def test_empty_and_deleted(self):
        self.assertEqual(process_document(self.doc, "x.txt", b""), 0)
        self.assertEqual(document_state(self.doc), ("ready", 0))
        self.delete_document()
        with self.assertRaises(DocumentInactive):
            process_document(self.doc, "x.txt", b"")

    async def test_timeout_fences_late_writer(self):
        release = threading.Event()

        def embed(*args, **kwargs):
            release.wait(timeout=4)
            return [[0.01] * 1024]

        with (
            ThreadPoolExecutor(max_workers=1) as pool,
            patch("app.services.ingestion.embed", side_effect=embed),
            patch(
                "worker.tasks.get_settings",
                return_value=SimpleNamespace(
                    ingestion_timeout_seconds=0.3, ingestion_max_tries=3
                ),
            ),
        ):
            ctx = {
                "executor": pool,
                "slots": asyncio.Semaphore(1),
                "job_try": 1,
                "job_id": "late",
            }
            try:
                with self.assertRaises(TimeoutError):
                    await ingest_document(ctx, self.doc, "x.txt", b"hello")
                self.assertEqual(document_state(self.doc), ("failed", 0))
            finally:
                release.set()
        self.assertEqual(self.count_chunks(), 0)
