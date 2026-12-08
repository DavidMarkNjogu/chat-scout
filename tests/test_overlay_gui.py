import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.test_chat_scout import create_mock_brain, create_mock_db


class TestOverlayGUI(unittest.TestCase):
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

    def test_real_overlay_interactive_flows_and_geometry(self):
        from chat_scout.overlay import launch_overlay

        root, api = launch_overlay(
            db_path=self.db_path,
            brain_dir=self.brain_dir,
            run_mainloop=False,
        )
        try:
            root.update_idletasks()
            root.update()

            # 1. Verify zero clipped buttons & healthy search input width
            for btn in api["buttons"]:
                self.assertGreaterEqual(btn.winfo_width(), btn.winfo_reqwidth())
            self.assertGreaterEqual(api["entry"].winfo_width(), 250)

            # 2. Search interaction
            api["query_var"].set("global env safe")
            api["do_search"]()
            root.update_idletasks()

            items = api["tree"].get_children()
            self.assertGreaterEqual(len(items), 2)
            brief_txt = api["brief_box"].get("1.0", "end").strip()
            self.assertIn("# Topic Cluster & Merge Brief", brief_txt)

            # 3. Double-click copies markdown conversation:// link
            api["tree"].selection_set(items[0])
            api["on_double_click"](None)
            clip = root.clipboard_get()
            self.assertIn("conversation://", clip)

            # 4. Copy Brief copies full brief
            api["copy_brief"]()
            self.assertIn("# Topic Cluster & Merge Brief", root.clipboard_get())

            # 5. Recover MD writes file & copies path
            api["recover_selected"]()
            rec_path = Path(root.clipboard_get())
            self.assertTrue(rec_path.exists())
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
