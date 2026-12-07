import shutil
import subprocess
import unittest
from pathlib import Path


class TestGlobalInstall(unittest.TestCase):
    def test_global_cli_on_path_and_runs_from_home(self):
        exe = shutil.which("chat-scout")
        self.assertIsNotNone(exe, "chat-scout must be on PATH globally")
        proc = subprocess.run(
            [exe, "--help"],
            cwd=str(Path.home()),
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn("conversation_summaries.db", proc.stdout)

    def test_global_skills_installed_for_all_agents(self):
        skill_paths = [
            Path.home() / ".agents" / "skills" / "chat-scout" / "SKILL.md",
            Path.home() / ".gemini" / "config" / "skills" / "chat-scout" / "SKILL.md",
        ]
        for path in skill_paths:
            self.assertTrue(path.exists(), f"Missing global skill: {path}")
            content = path.read_text(encoding="utf-8")
            self.assertTrue(content.startswith("---"), f"Missing YAML frontmatter in {path}")
            self.assertIn("name: chat-scout", content)
            self.assertIn("conversation://", content)
            self.assertIn("CROSS_LINK_ONLY", content)


if __name__ == "__main__":
    unittest.main()
