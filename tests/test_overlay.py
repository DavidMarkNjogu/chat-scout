import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.test_chat_scout import create_mock_brain, create_mock_db


class TestOverlay(unittest.TestCase):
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

    def test_overlay_controller_searches_and_formats_without_chat_clutter(self):
        from chat_scout.overlay import run_overlay_query

        view = run_overlay_query(
            "global env safe",
            db_path=self.db_path,
            brain_dir=self.brain_dir,
        )
        self.assertGreaterEqual(len(view["rows"]), 2)
        self.assertEqual(view["master_id"], "master-40d07bf7")
        self.assertIn("MERGE_CANDIDATE", view["merge_brief"])
        self.assertIn("CROSS_LINK_ONLY", view["merge_brief"])
        for row in view["rows"]:
            self.assertTrue(row["link"].startswith("conversation://"))

    def test_overlay_shim_on_path(self):
        exe = shutil.which("chat-scout-overlay")
        self.assertIsNotNone(exe, "chat-scout-overlay must be on PATH globally")

    def test_overlay_does_not_call_os_startfile_on_unregistered_conversation_scheme(self):
        overlay_src = (ROOT / "chat_scout" / "overlay.py").read_text(encoding="utf-8")
        self.assertNotIn("os.startfile", overlay_src)


if __name__ == "__main__":
    unittest.main()
