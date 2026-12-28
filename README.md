# Chat Scout

Keeps every Claude Code and Antigravity chat on your own computer, as one page you can search and read with the internet off.

- **Search everything.** Type a few words and jump to the exact message.
- **Read it like the app.** Your messages, the answers, and every step in between. Light, dark and phone sizes.
- **Side chats too.** Questions asked with `/btw` are kept and marked.
- **Carry on elsewhere.** One button copies what another AI needs to continue a chat.
- **Yours for good.** Plain files, no account, no server, nothing to install but Python and a browser.

It only reads the apps' own files. It never changes them, and nothing leaves the computer. Known kinds of keys and passwords are hidden before saving, but it can miss an unusual one, so treat the archive as private.

## Use it

```powershell
python -m chat_scout.archive
```

This writes a folder called `chat-archive` in your user folder. Open `index.html` inside it. Run the command again to add new chats.

More: [how to run and check it](HOW-TO-RUN.md), and [how it is built, and what to change where](docs/handoff/START-HERE.md).

## What it can't do

- Chats on claude.ai, ChatGPT or other websites are not read.
- Tested on Windows only.
- If an app changes how it stores chats, the reader for that app needs an update.

## Licence

None chosen yet, so all rights are reserved.
