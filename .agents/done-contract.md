# Done Contract: chat-scout Deep QA & Visual QA Loop

StartedAt: 2026-12-08T06:40:54+03:00
Timeline: 30m

## Checks
- [x] Live DB precision/recall fuzzing (20 queries in `qa_fuzz_live.py` -> fixed cross-chunk FTS5 keyword aggregation, `json.loads` pre-filter 5.2x speedup, and WAL `timeout=5.0`)
- [x] Live `chat-scout-overlay` GUI interactive & geometry QA (`tests/test_overlay_gui.py`: zero clipped buttons, entry width >= 250px, Search / Double-Click / Copy Brief / Recover MD verified; `.visual/` CopyFromScreen skipped in headless Session 0)
- [x] Concurrency & boundary stress tests (`tests/test_stress.py`: 30-thread WAL reads under active writes, `249/250/251` merge boundary, 25-chunk 4,500-step recovery `<500ms`)
- [x] Global CLI & cross-agent skill verification (`tests/test_global_install.py`: `chat-scout`, `chat-scout-overlay`, `~/.agents/skills/chat-scout/SKILL.md`)
- [x] All 19 tests pass with 0 failures (`python -m unittest discover -s tests -v` -> 19/19 OK in 1.609s) + clean commit on `main`
