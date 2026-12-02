import math
import os
import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from app.core.ingestion_queue import queue_depth
from arq.connections import ArqRedis
from arq.constants import in_progress_key_prefix, job_key_prefix
from arq.utils import timestamp_ms
from redis.exceptions import ConnectionError


class MetricsTests(unittest.IsolatedAsyncioTestCase):
    async def test_redis_unavailable(self):
        redis = AsyncMock()
        redis.execute_command.side_effect = ConnectionError()
        self.assertTrue(math.isnan(await queue_depth(redis)))

    @unittest.skipUnless(
        os.getenv("DAY1_INTEGRATION") == "1", "Cần Redis kiểm thử riêng"
    )
    async def test_shared_snapshot_queued_running_deferred_expired(self):
        clients = [ArqRedis.from_url(os.environ["REDIS_URL"]) for _ in range(2)]
        for client in clients:
            self.addAsyncCleanup(client.aclose)
        redis = clients[0]
        queue = f"test:{uuid4()}"
        ids = [f"{queue}:{i}" for i in range(5)]
        lease = in_progress_key_prefix + ids[2]
        keys = [job_key_prefix + i for i in ids]

        async def delete_test_keys():
            await redis.delete(queue, queue + ":depth", lease, *keys)

        self.addAsyncCleanup(delete_test_keys)
        with patch("app.core.ingestion_queue.QUEUE", queue):
            for i in range(5):
                await redis.enqueue_job(
                    "ingest_document",
                    _queue_name=queue,
                    _job_id=ids[i],
                    _defer_by=120 if i == 3 else None,
                )
            await redis.set(lease, "1", ex=120)
            await redis.delete(keys[4])
            self.assertEqual(await queue_depth(redis), 2)
            await redis.zrem(queue, ids[0])
            self.assertEqual(await queue_depth(clients[1]), 2)
            await redis.delete(queue + ":depth")
            self.assertEqual(await queue_depth(clients[1]), 1)
            await redis.delete(lease)
            await redis.zadd(queue, {ids[3]: timestamp_ms() - 1})
            await redis.delete(queue + ":depth")
            self.assertEqual(await queue_depth(redis), 3)
