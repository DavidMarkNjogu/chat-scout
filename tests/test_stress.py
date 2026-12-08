import concurrent.futures
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.test_chat_scout import create_mock_brain, create_mock_db


class TestStressAndBoundaries(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)
        self.db_path = self.tmp_path / "conversation_summaries.db"
        self.brain_dir = self.tmp_path / "brain"
        self.brain_dir.mkdir()
        create_mock_db(self.db_path)
        create_mock_brain(self.brain_dir)

    def tearDown(self):
        self.tmp.cleanup()

    def test_concurrent_wal_reads_under_active_writes(self):
        from chat_scout.engine import search_chats

        init_conn = sqlite3.connect(str(self.db_path), timeout=5.0)
        init_conn.execute("PRAGMA journal_mode=WAL")
        init_conn.commit()
        init_conn.close()

        stop_flag = threading.Event()
        errors = []

        def writer():
            wconn = sqlite3.connect(str(self.db_path), timeout=5.0)
            idx = 0
            try:
                while not stop_flag.is_set() and idx < 25:
                    wconn.execute(
                        "INSERT OR REPLACE INTO conversation_summaries VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (f"wal-{idx}", "WAL Test", "WAL Test", 10 + idx, "2026-12-08", "[]", "", 0),
                    )
                    wconn.commit()
                    idx += 1
                    time.sleep(0.005)
            except Exception as exc:
                errors.append(exc)
            finally:
                wconn.close()

        t = threading.Thread(target=writer)
        t.start()
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
                futs = [
                    pool.submit(search_chats, "global env safe", self.db_path, self.brain_dir)
                    for _ in range(30)
                ]
                for f in concurrent.futures.as_completed(futs):
                    res = f.result()
                    self.assertGreaterEqual(len(res), 1)
        finally:
            stop_flag.set()
            t.join()

        self.assertEqual(errors, [], f"WAL writer/reader errors: {errors}")

    def test_merge_threshold_exact_boundary(self):
        from chat_scout.engine import ChatMatch, analyze_cluster

        master = ChatMatch("m1", "Master", 1000, "", "", "", 0, 100.0, [], "fts")
        b249 = ChatMatch("b249", "At 249", 249, "", "", "", 0, 90.0, [], "fts")
        b250 = ChatMatch("b250", "At 250", 250, "", "", "", 0, 90.0, [], "fts")
        b251 = ChatMatch("b251", "At 251", 251, "", "", "", 0, 90.0, [], "fts")

        cluster = analyze_cluster([master, b249, b250, b251], standalone_step_threshold=250)
        actions = {d.conversation_id: d.action for d in cluster.decisions}
        self.assertEqual(actions["m1"], "MASTER")
        self.assertEqual(actions["b249"], "MERGE_CANDIDATE")
        self.assertEqual(actions["b250"], "CROSS_LINK_ONLY")
        self.assertEqual(actions["b251"], "CROSS_LINK_ONLY")

    def test_large_multi_chunk_recovery_performance(self):
        from chat_scout.engine import recover_conversation

        conn = sqlite3.connect(str(self.db_path))
        conn.execute(
            "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("huge-4500", "Huge Thread", "Huge Thread", 4500, "2026-12-08", "[]", "", 0),
        )
        for i in range(25):
            conn.execute(
                """INSERT INTO conversations_fts (
                    conversation_id, chunk_index, chunk_first_step, chunk_last_step,
                    last_modified_time, step_count, last_step_created_at, archived,
                    user_step_byte_offsets, agent_step_byte_offsets, title, workspace,
                    project, user_body, agent_body
                ) VALUES (?, ?, ?, ?, '2026-12-08', 4500, '2026-12-08', 0, '', '', 'Huge Thread', '[]', '', ?, ?)""",
                ("huge-4500", i, i * 180, (i + 1) * 180 - 1, f"User step {i}", f"Agent step {i}"),
            )
        conn.commit()
        conn.close()

        t0 = time.perf_counter()
        out = recover_conversation(
            "huge-4500",
            db_path=self.db_path,
            brain_dir=self.brain_dir,
            out_dir=self.tmp_path / "recovered",
        )
        dt_ms = (time.perf_counter() - t0) * 1000
        self.assertIsNotNone(out)
        self.assertLess(dt_ms, 500.0)
        text = out.read_text(encoding="utf-8")
        self.assertIn("Chunk 0", text)
        self.assertIn("Chunk 24", text)


if __name__ == "__main__":
    unittest.main()
