# Done Contract: chat-scout

## Checks
- [x] Repo initialized at `C:\Users\user pc\Desktop\2026\chat-scout` on `main` with hardened `.gitignore` (`git init -b main`, commit `1804def`)
- [x] TDD Step 1: `tests/test_chat_scout.py` written first (7 red), then `chat_scout/engine.py` + `cli.py` pass 7/7 + live DB smoke test (`40d07bf7` Master, `6650cb37`/`8855b624`/`756f0a2f` `CROSS_LINK_ONLY`)
- [x] TDD Step 2: `tests/test_global_install.py` written first (2 red), then `chat-scout.cmd` on `PATH` + `SKILL.md` in `~/.agents/skills/` & `~/.gemini/config/skills/` pass 9/9
- [x] TDD Step 3: `tests/test_overlay.py` written first (2 red), then `chat_scout/overlay.py` + `chat-scout-overlay.cmd` pass 11/11 (`python -m unittest discover -s tests -v`)
- [x] Clean atomic git commits on `main` (local-only; no remote configured)
