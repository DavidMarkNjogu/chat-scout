# Brief: read my Claude Code chats without Claude

Written 24 Dec 2026 from the SunBird chat. Status: NOT STARTED. For any agent (Claude Code or Antigravity).

## What Marcus wants
When he opens a project folder in another tool after losing Claude Pro, he can read every Claude Code chat from that folder: his messages and Claude's replies, looking as it does inside Claude Code. He double-clicks one file and it opens. This laptop only.

## Before you start
- C: had about 150 MB free on 24 Dec 2026. **Below 3 GB free, do not start.** The source chats alone are about 211 MB.
- Claude Pro ends Mon 28 Dec 2026, about 12:29 PM Nairobi time. Run the final export before that.
- Claude Code deletes old chat files by itself (30 days by default). The oldest left is from 27 Nov 2026. 40 chats from an earlier account are already gone.

## Facts already checked
- Source: `C:\Users\user pc\.claude\projects\<folder-name>\<session-id>.jsonl`, one JSON entry per line. Subagent files sit in a `subagents` folder under the session.
- The real project path is the `cwd` value inside the entries. Use that, not the folder name: some names differ only in the case of the drive letter (`C--` and `c--`), and both belong to one project.
- Chat titles are in `C:\Users\user pc\AppData\Roaming\Claude\claude-code-sessions\**\*.json`: match `cliSessionId` to the file name, then read `title`. Side chats (`btw: ...`) are separate files.
- The file format is internal to Claude Code and can change. Skip unknown entries and count them. Never crash on one.

## What to build
One Python script, standard library only, inside chat-scout. For each project folder it writes:

| File | For |
|---|---|
| `chat-history/Open chat history.html` | Marcus. One self-contained file: list of chats on the left, conversation on the right, search box |
| `chat-history/<date>-<title>.md` | Antigravity and other agents |

- Put the data inside the HTML. A page opened by double-click cannot load separate JSON files.
- Show his messages, Claude's replies with formatting, code blocks and tables. Collapse tool calls to one line each. Hide system reminders and hook text.
- Works offline. No emoji, one SVG line-icon set, not Inter/Arial/Roboto/system-ui.
- No timer or background job is needed: once Pro ends, no new chats are made. One command he can run again is enough.

## Safety
- Treat the source files as read-only.
- Hide secrets before writing (API keys, tokens, passwords, `.env` values). Chats can contain anything a tool printed.
- `chat-history/` must never be pushed. Add it to `.git/info/exclude`, not `.gitignore`, so shared repos such as Rentra are untouched.
- If the project folder no longer exists, write to `C:\Users\user pc\chat-history\` instead.
- Write to a temporary file, then rename it, so a full disk cannot leave half a file.

## Done when
1. SunBird works first: Marcus opens the page and says it reads like Claude Code.
2. A check script compares source and output: the number of his messages and Claude's replies must match for every chat, and it prints both numbers.
3. The check fails when one message is deliberately removed, and when a fake key is planted.
4. The page opens with Wi-Fi off.
5. Then run it for every project.
