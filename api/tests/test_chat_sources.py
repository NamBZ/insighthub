import os
import unittest
from contextlib import nullcontext
from unittest.mock import MagicMock, patch

from app.core.db import get_conn
from app.main import app
from app.services.retrieval import retrieve
from fastapi.testclient import TestClient


class ChatSourcesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_highest_score_per_returned_source_in_generation_order(self) -> None:
        contexts = [
            {"source": "a.md", "chunk_text": "a1", "id": 1, "similarity": -0.9},
            {"source": "b.md", "chunk_text": "b1", "id": 2, "similarity": 0.0},
            {"source": "a.md", "chunk_text": "a2", "id": 3, "similarity": -0.3},
            {"source": "c.md", "chunk_text": "c1", "id": 4},
            {"source": "a.md", "chunk_text": "a3", "id": 5, "similarity": None},
            {"source": "d.md", "chunk_text": "d1", "id": 6, "similarity": 0.94},
        ]
        names = ["b.md", "a.md", "c.md", "absent.md"]
        generated = {"answer": "Đáp án [nguồn: a.md]", "sources": names}
        with (
            patch("app.routers.chat.retrieve", return_value=contexts) as retrieval,
            patch("app.routers.chat.generate", return_value=generated) as generation,
        ):
            response = self.client.post("/chat", json={"question": "Q", "top_k": 6})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        retrieval.assert_called_once_with("Q", top_k=6)
        generation.assert_called_once_with("Q", contexts)
        self.assertEqual(body["answer"], generated["answer"])
        self.assertEqual(body["sources"], names)
        self.assertEqual(body["contexts"], contexts)
        self.assertEqual(
            body["source_details"],
            [
                {"filename": "b.md", "similarity": 0.0},
                {"filename": "a.md", "similarity": -0.3},
                {"filename": "c.md", "similarity": None},
                {"filename": "absent.md", "similarity": None},
            ],
        )

    def test_no_context_still_returns_404(self) -> None:
        with (
            patch("app.routers.chat.retrieve", return_value=[]),
            patch("app.routers.chat.generate") as generation,
        ):
            response = self.client.post("/chat", json={"question": "Q"})
        self.assertEqual(response.status_code, 404)
        generation.assert_not_called()

    def test_scores_come_from_existing_retrieval_query(self) -> None:
        values = [0.92375, 0.0, -0.125, None, float("nan"), float("inf"), -float("inf")]
        conn = MagicMock()
        conn.execute.return_value.fetchall.return_value = [
            (i, "chunk", "file.md", value) for i, value in enumerate(values)
        ]
        with (
            patch("app.services.retrieval.get_conn", return_value=nullcontext(conn)),
            patch("app.services.retrieval.embed", return_value=[[1.0]]) as embedding,
            patch(
                "app.routers.chat.generate",
                return_value={"answer": "A", "sources": ["file.md"]},
            ),
        ):
            response = self.client.post("/chat", json={"question": "Q", "top_k": 7})
        self.assertEqual(response.status_code, 200)
        embedding.assert_called_once_with(["Q"], input_type="query")
        self.assertEqual(conn.execute.call_count, 2)  # SET ef_search và SELECT top-k.
        self.assertEqual(conn.execute.call_args.args[1], ([1.0], [1.0], 7))
        expected = round(0.92375, 4)
        self.assertEqual(
            [c["similarity"] for c in response.json()["contexts"]],
            [expected, 0.0, -0.125, None, None, None, None],
        )
        self.assertEqual(
            response.json()["source_details"],
            [{"filename": "file.md", "similarity": expected}],
        )

    @unittest.skipUnless(
        os.getenv("DAY1_INTEGRATION") == "1", "Cần PostgreSQL với pgvector"
    )
    def test_real_cosine_distance_and_top_k(self) -> None:
        query = [1.0, 0.0] + [0.0] * 1022
        with get_conn() as conn:
            # Các bảng tạm chỉ tồn tại trong connection test, kể cả khi DB đã có dữ liệu.
            for table in ("documents", "chunks"):
                conn.execute(
                    f"CREATE TEMP TABLE {table} (LIKE public.{table} INCLUDING DEFAULTS) ON COMMIT DROP"
                )
            conn.execute(
                "INSERT INTO documents (id, filename, status, chunk_count) VALUES (1, 'a.md', 'ready', 3)"
            )
            for idx, pair in enumerate(([0.0, 1.0], [-1.0, 0.0], [3.0, 4.0]), start=1):
                conn.execute(
                    "INSERT INTO chunks (id, document_id, chunk_text, embedding) VALUES (%s, 1, 'chunk', %s::vector)",
                    (idx, list(pair) + [0.0] * 1022),
                )
            with (
                patch(
                    "app.services.retrieval.get_conn", return_value=nullcontext(conn)
                ),
                patch("app.services.retrieval.embed", return_value=[query]),
            ):
                contexts = retrieve("Q", top_k=2)
        self.assertEqual(
            [(c["id"], c["similarity"]) for c in contexts], [(3, 0.6), (1, 0.0)]
        )
