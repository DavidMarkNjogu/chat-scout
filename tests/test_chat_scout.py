import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def create_mock_db(db_path: Path) -> None:
    conn = sqlite3.connect(str(db_path))
    conn.execute("""
        CREATE TABLE conversation_summaries (
            conversation_id TEXT PRIMARY KEY,
            title TEXT,
            preview TEXT,
            step_count INTEGER,
            last_modified_time TEXT,
            workspace_uris TEXT,
            parent_conversation_id TEXT,
            nesting_depth INTEGER
        )
    """)
    conn.execute("""
        CREATE VIRTUAL TABLE conversations_fts USING fts5(
            conversation_id,
            chunk_index,
            chunk_first_step,
            chunk_last_step,
            last_modified_time,
            step_count,
            last_step_created_at,
            archived,
            user_step_byte_offsets,
            agent_step_byte_offsets,
            title,
            workspace,
            project,
            user_body,
            agent_body
        )
    """)

    rows = [
        (
            "master-40d07bf7",
            "Safe Global Env Setup",
            "Safe Global Env Setup",
            4011,
            "2026-10-18 23:31:18+00:00",
            '["file:///c%3A/Users/user%20pc/Desktop/2026/LifeCore2"]',
            "",
            0,
            "so wouldnt it be safe to limit the global env to antigravity?",
            "Yes, place ~/.env outside OneDrive and keep mcp_config.json secret-free.",
        ),
        (
            "large-756f0a2f",
            "AI UI Skills and Tools",
            "AI UI Skills and Tools",
            1453,
            "2026-11-13 06:10:43+00:00",
            '["file:///c%3A/Users/user%20pc/Desktop/2026/Rentra"]',
            "",
            0,
            "arent they supposed to be global? i dont like how env gets read in terminal",
            "Use global:Load-DotEnv from USERPROFILE/.env safely.",
        ),
        (
            "small-sat-1111",
            "Quick Env Check",
            "Quick Env Check",
            14,
            "2026-11-14 09:00:00+00:00",
            '["file:///c%3A/Users/user%20pc/Desktop/2026/LifeCore2"]',
            "master-40d07bf7",
            1,
            "quick check on global env safe loading in powershell",
            "Confirmed ~/.env loads cleanly without printing secrets.",
        ),
        (
            "unrelated-9999",
            "CSS Grid Layout",
            "CSS Grid Layout",
            55,
            "2026-11-01 10:00:00+00:00",
            '["file:///c%3A/Users/user%20pc/Desktop/2026/Blog"]',
            "",
            0,
            "fix sidebar width on mobile",
            "Updated grid-template-columns for 390px viewport.",
        ),
    ]

    for cid, title, prev, steps, mtime, ws, parent, depth, u_body, a_body in rows:
        conn.execute(
            "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (cid, title, prev, steps, mtime, ws, parent, depth),
        )
        conn.execute(
            """INSERT INTO conversations_fts (
                conversation_id, chunk_index, chunk_first_step, chunk_last_step,
                last_modified_time, step_count, last_step_created_at, archived,
                user_step_byte_offsets, agent_step_byte_offsets, title, workspace,
                project, user_body, agent_body
            ) VALUES (?, 0, 0, ?, ?, ?, ?, 0, '', '', ?, ?, '', ?, ?)""",
            (cid, steps, mtime, steps, mtime, title, ws, u_body, a_body),
        )
    conn.commit()
    conn.close()


def create_mock_brain(brain_dir: Path) -> None:
    # Unindexed conversation only present in brain/transcript.jsonl
    unindexed = brain_dir / "unindexed-2222" / ".system_generated" / "logs"
    unindexed.mkdir(parents=True, exist_ok=True)
    with open(unindexed / "transcript.jsonl", "w", encoding="utf-8") as f:
        f.write("{corrupt json line\n")
        f.write(json.dumps({
            "role": "user",
            "text": "streaming dev workflow into lovable and bolt with global env"
        }) + "\n")
        f.write(json.dumps({
            "role": "assistant",
            "text": "Wire Lovable MCP and keep global env safe."
        }) + "\n")


class TestChatScoutEngine(unittest.TestCase):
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

    def test_search_returns_ranked_matches_and_conversation_links(self):
        from chat_scout.engine import search_chats

        results = search_chats(
            "global env safe",
            db_path=self.db_path,
            brain_dir=self.brain_dir,
        )
        ids = [r.conversation_id for r in results]
        self.assertIn("master-40d07bf7", ids)
        self.assertIn("small-sat-1111", ids)
        self.assertNotIn("unrelated-9999", ids)
        for r in results:
            self.assertEqual(r.link, f"conversation://{r.conversation_id}")

    def test_transcript_fallback_finds_unindexed_and_survives_corrupt_jsonl(self):
        from chat_scout.engine import search_chats

        results = search_chats(
            "lovable bolt global env",
            db_path=self.db_path,
            brain_dir=self.brain_dir,
        )
        ids = [r.conversation_id for r in results]
        self.assertIn("unindexed-2222", ids)

    def test_cluster_analysis_picks_master_and_blocks_over_merge(self):
        from chat_scout.engine import analyze_cluster, search_chats

        results = search_chats(
            "global env",
            db_path=self.db_path,
            brain_dir=self.brain_dir,
        )
        cluster = analyze_cluster(results, standalone_step_threshold=250)
        self.assertEqual(cluster.master.conversation_id, "master-40d07bf7")

        decisions = {d.conversation_id: d.action for d in cluster.decisions}
        # Large standalone chat (1453 steps) must NEVER be merged
        self.assertEqual(decisions["large-756f0a2f"], "CROSS_LINK_ONLY")
        # Small satellite (14 steps) IS a safe merge candidate
        self.assertEqual(decisions["small-sat-1111"], "MERGE_CANDIDATE")

    def test_merge_brief_extracts_satellite_context_without_mutating_db(self):
        from chat_scout.engine import analyze_cluster, build_merge_brief, search_chats

        results = search_chats("global env", db_path=self.db_path, brain_dir=self.brain_dir)
        cluster = analyze_cluster(results, standalone_step_threshold=250)
        brief = build_merge_brief(cluster)
        self.assertIn("master-40d07bf7", brief)
        self.assertIn("small-sat-1111", brief)
        self.assertIn("CROSS_LINK_ONLY", brief)
        self.assertIn("large-756f0a2f", brief)

    def test_adversarial_queries_do_not_crash(self):
        from chat_scout.engine import search_chats

        self.assertEqual(search_chats("", db_path=self.db_path, brain_dir=self.brain_dir), [])
        self.assertEqual(search_chats("   ", db_path=self.db_path, brain_dir=self.brain_dir), [])
        # FTS5 syntax-breaking inputs
        res = search_chats('C++ env/mcp: "safe" AND OR NOT * ()', db_path=self.db_path, brain_dir=self.brain_dir)
        self.assertIsInstance(res, list)

    def test_missing_db_graceful(self):
        from chat_scout.engine import search_chats

        res = search_chats(
            "lovable",
            db_path=self.tmp_path / "nonexistent.db",
            brain_dir=self.brain_dir,
        )
        self.assertEqual([r.conversation_id for r in res], ["unindexed-2222"])

    def test_long_natural_language_prompt_filters_stopwords_and_avoids_noise(self):
        from chat_scout.engine import search_chats

        long_prompt = (
            "I had a chat where i talked about global env and mcp_config. "
            "like since i had my other integrations setup on the other one I needed to switch over "
            "and it resulted in having to reconfigure each and every single one once more. "
            "you suggested creating a safe global env so both still have it set up get it"
        )
        results = search_chats(
            long_prompt,
            db_path=self.db_path,
            brain_dir=self.brain_dir,
            limit=5,
        )
        ids = [r.conversation_id for r in results]
        # Must find the exact matching chat(s) and NOT return unrelated CSS grid chat
        self.assertIn("master-40d07bf7", ids)
        self.assertNotIn("unrelated-9999", ids)
        self.assertLessEqual(len(results), 3)

    def test_pb_existence_detection_and_transcript_recovery(self):
        from chat_scout.engine import recover_conversation, search_chats

        conv_dir = self.tmp_path / "conversations"
        conv_dir.mkdir()
        (conv_dir / "master-40d07bf7.pb").write_bytes(b"fake-pb")
        (conv_dir / "large-756f0a2f.db").write_bytes(b"fake-db")

        results = search_chats(
            "global env safe",
            db_path=self.db_path,
            brain_dir=self.brain_dir,
            conversations_dir=conv_dir,
        )
        by_id = {r.conversation_id: r for r in results}
        self.assertTrue(by_id["master-40d07bf7"].has_pb)
        self.assertTrue(by_id["large-756f0a2f"].has_pb)
        self.assertFalse(by_id["small-sat-1111"].has_pb)

        out_file = recover_conversation(
            "small-sat-1111",
            db_path=self.db_path,
            brain_dir=self.brain_dir,
            out_dir=self.tmp_path / "recovered",
        )
        self.assertIsNotNone(out_file)
        self.assertTrue(out_file.exists())
        text = out_file.read_text(encoding="utf-8")
        self.assertIn("small-sat-1111", text)
        self.assertIn("Confirmed ~/.env loads cleanly", text)

        self.assertIsNone(
            recover_conversation(
                "does-not-exist-0000",
                db_path=self.db_path,
                brain_dir=self.brain_dir,
                out_dir=self.tmp_path / "recovered",
            )
        )

    def test_fts_aggregates_keyword_coverage_across_chunks(self):
        from chat_scout.engine import search_chats

        conn = sqlite3.connect(str(self.db_path))
        conn.execute(
            "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            ("chunked-7936", "Multi Chunk Thread", "Multi Chunk Thread", 321, "2026-11-12", "[]", "", 0),
        )
        conn.execute(
            """INSERT INTO conversations_fts (
                conversation_id, chunk_index, chunk_first_step, chunk_last_step,
                last_modified_time, step_count, last_step_created_at, archived,
                user_step_byte_offsets, agent_step_byte_offsets, title, workspace,
                project, user_body, agent_body
            ) VALUES (?, 0, 0, 100, '2026-11-12', 321, '2026-11-12', 0, '', '', 'Multi Chunk Thread', '[]', '', ?, ?)""",
            ("chunked-7936", "wire floot and gmail", "calendar and drive"),
        )
        conn.execute(
            """INSERT INTO conversations_fts (
                conversation_id, chunk_index, chunk_first_step, chunk_last_step,
                last_modified_time, step_count, last_step_created_at, archived,
                user_step_byte_offsets, agent_step_byte_offsets, title, workspace,
                project, user_body, agent_body
            ) VALUES (?, 1, 101, 321, '2026-11-12', 321, '2026-11-12', 0, '', '', 'Multi Chunk Thread', '[]', '', ?, ?)""",
            ("chunked-7936", "add to global mcp setup", "configured globally"),
        )
        conn.commit()
        conn.close()

        results = search_chats(
            "floot gmail global mcp",
            db_path=self.db_path,
            brain_dir=self.brain_dir,
            limit=5,
        )
        self.assertGreaterEqual(len(results), 1)
        self.assertEqual(results[0].conversation_id, "chunked-7936")
        self.assertGreaterEqual(results[0].score, 100.0)

    def test_cli_json_output(self):
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "chat_scout.cli",
                "global env safe",
                "--db",
                str(self.db_path),
                "--brain",
                str(self.brain_dir),
                "--json",
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertIn("results", payload)
        self.assertIn("cluster", payload)
        self.assertEqual(payload["cluster"]["master"]["conversation_id"], "master-40d07bf7")


if __name__ == "__main__":
    unittest.main()
