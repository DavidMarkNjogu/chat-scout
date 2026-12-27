# How to run

**Read my chats:** double-click **My chats** on the Desktop. No internet, login or AI needed.
The icon opens `C:\Users\user pc\chat-archive\index.html`. Any browser can open that file too.

**Add new chats:** double-click **Update my chats** on the Desktop (it opens `C:\Users\user pc\chat-archive\Update my chats.cmd`), or:

```powershell
cd "C:\Users\user pc\Desktop\2026\chat-scout"; python -m chat_scout.archive
```

**Let an AI read them:** tell it to start from `C:\Users\user pc\chat-archive\INDEX.md`. Every chat is also a text file there.

**Move to another computer:** copy the whole `chat-archive` folder. Keep it private: never put it on GitHub.

## Prove it works

| Command | Last line must be |
|---|---|
| `python -m chat_scout.check_archive --self-test` | `SELF-TEST PASSED` |
| `python -m chat_scout.check_archive` | `CHECK PASSED` |
| `node tests/check-viewer.mjs` | `VIEWER PASSED` |

`CHECK FAILED` with "missing" right after you chatted only means new messages came in. Update, then check again.
