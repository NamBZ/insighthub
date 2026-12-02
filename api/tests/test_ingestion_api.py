import unittest
from unittest.mock import AsyncMock, patch

from app.core.ingestion_queue import QUEUE, JobStatus
from app.main import app
from httpx import ASGITransport, AsyncClient
from psycopg import OperationalError
from redis.exceptions import ConnectionError, ExecAbortError


class UploadTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.redis = AsyncMock()
        app.state.redis = self.redis
        self.client = AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        )
        self.addAsyncCleanup(self.client.aclose)
        self.create = self.enterContext(
            patch("app.routers.documents.create_pending_document", return_value=42)
        )
        self.fail = self.enterContext(
            patch("app.core.ingestion_queue.fail_pending_document")
        )
        self.state = self.enterContext(
            patch(
                "app.core.ingestion_queue.document_state", return_value=("pending", 0)
            )
        )
        self.enterContext(patch("app.routers.documents.document_state", self.state))

    async def upload(self, name="doc.txt", body=b"hello"):
        return await self.client.post("/documents", files={"file": (name, body)})

    async def test_committed_before_enqueue_and_accepted(self):
        async def enqueue(*args, **kwargs):
            self.create.assert_called_once_with("doc.txt")
            return object()

        self.redis.enqueue_job.side_effect = enqueue
        response = await self.upload()
        self.assertEqual(response.status_code, 202)
        self.assertEqual(
            response.json(),
            {"id": 42, "filename": "doc.txt", "status": "pending", "chunk_count": 0},
        )
        self.redis.enqueue_job.assert_awaited_once_with(
            "ingest_document",
            42,
            "doc.txt",
            b"hello",
            _job_id="ingest:42",
            _queue_name=QUEUE,
        )

    async def test_validation(self):
        self.assertEqual((await self.upload("doc.exe")).status_code, 400)
        self.assertEqual(
            (await self.upload(body=b"x" * (10 * 1024**2 + 1))).status_code, 413
        )
        self.create.assert_not_called()

    async def test_db_commit_error_does_not_enqueue(self):
        self.create.side_effect = OperationalError()
        self.assertEqual((await self.upload()).status_code, 503)
        self.redis.enqueue_job.assert_not_awaited()

    async def test_redis_unavailable_before_send(self):
        self.redis.ping.side_effect = ConnectionError()
        response = await self.upload()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["id"], 42)
        self.fail.assert_called_once_with(42)
        self.redis.enqueue_job.assert_not_awaited()

    async def test_redis_aborted_exec(self):
        self.redis.enqueue_job.side_effect = ExecAbortError()
        self.assertEqual((await self.upload()).status_code, 503)
        self.fail.assert_called_once_with(42)

    async def test_lost_ack_or_duplicate_confirmed(self):
        for status in [JobStatus.queued, JobStatus.in_progress]:
            with (
                self.subTest(status=status),
                patch(
                    "app.core.ingestion_queue.Job.status",
                    new_callable=AsyncMock,
                    return_value=status,
                ),
            ):
                self.redis.enqueue_job.side_effect = (
                    ConnectionError() if status == JobStatus.queued else None
                )
                self.redis.enqueue_job.return_value = None
                self.assertEqual((await self.upload()).status_code, 202)
        self.fail.assert_not_called()

    async def test_unknown_ack_pending_or_already_finished(self):
        self.redis.enqueue_job.side_effect = ConnectionError()
        with patch(
            "app.core.ingestion_queue.Job.status",
            new_callable=AsyncMock,
            side_effect=ConnectionError(),
        ):
            self.assertEqual((await self.upload()).status_code, 503)
            self.state.return_value = ("ready", 1)
            self.assertEqual((await self.upload()).status_code, 202)
        self.fail.assert_not_called()
