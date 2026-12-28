# Start here

Saves Marcus's Claude Code and Antigravity chats as plain files, and shows them in one offline page that looks like Claude. Works without any AI subscription. Python and a browser only; nothing to install.

Run it: [HOW-TO-RUN.md](../../HOW-TO-RUN.md). Original request: [the brief](../briefs/2026-12-24-claude-history-viewer.md).

## The idea in five lines
1. `archive.py` reads the apps' own files. It never writes to them.
2. It hides the kinds of keys and passwords it knows (it can miss an unusual one), then writes each chat twice: `data/c/<id>.js` for the page, `text/<project>/*.md` for AI agents.
3. `viewer/` is the page. It is copied next to the data.
4. A page opened by double-click can't load JSON, but it can load scripts. So each data file calls one function: `INDEX(...)`, `CHAT(...)` or `WORDS(...)`.
5. `check_archive.py` reads the originals again and compares, for both apps.

## I want to change...

| What | File | Look for |
|---|---|---|
| Colours | `chat_scout/viewer/app.css` | `:root` near the top: light, then dark |
| How see-through the bars are | `chat_scout/viewer/app.css` | `--glass`, just under the line that starts `/* Glass` |
| How Antigravity chats look, apart from Claude's | `chat_scout/viewer/app.css` | `[data-view=antigravity]` |
| Words on buttons | `chat_scout/viewer/index.html` | the words themselves |
| How messages look | `chat_scout/viewer/app.js` | `function html()` |
| What "Continue elsewhere" copies | `chat_scout/viewer/app.js` | `function carry()` |
| What counts as a secret | `chat_scout/archive.py` | `SECRETS` |
| How much of each step is kept | `chat_scout/archive.py` | `CAP` (then add 1 to `FORMAT`) |
| Add another app (Codex, a web chat) | `chat_scout/archive.py` | copy `read_antigravity()`, then add its jobs in `run()` |

Afterwards run `python -m chat_scout.archive` and reload the page.

## Must not change
- Source files are read-only. A message already saved is never removed, even if the app shortens or deletes its file.
- The archive stays out of git and off the internet: it is every private conversation.
- No server and no installs. It has to open in ten years.

## Side chats
Questions asked with `/btw` are kept as their own chat, marked "Side chat", with a button back to the main one. The rule is in `archive.py`: look for `sideChat`.

## Not kept
- Screenshots that tools took, the assistant's private thinking, and tool output past 1,500 characters.
- Helper agents' own conversations. Their final reports are kept.
- Chats Claude Code had already deleted: only what Marcus typed, the title or the last summary is left.
- Chats on claude.ai, ChatGPT and other websites. Older `chat_scout` search (`cli.py`, `overlay.py`) is separate and unchanged.
