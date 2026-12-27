"""Is every message really in the archive? Recounts from the original files with separate code.

python -m chat_scout.check_archive              check the archive
python -m chat_scout.check_archive --self-test  prove this check notices a missing message and a leaked key
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import re
import shutil
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .archive import CLAUDE, OUT, hide_secrets, human_text, read_chat

LEAK = re.compile(r"AIza[0-9A-Za-z_-]{35}|sk-(?:ant|proj|or)-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{36}|"
                  r"AKIA[0-9A-Z]{16}|sbp_[a-f0-9]{40}|GOCSPX-[\w-]{20,}|BEGIN [A-Z ]*PRIVATE KEY-----[^\"]{40}")


def expected(path: str) -> tuple[collections.Counter, collections.Counter]:
    """Every reply, and every message a person typed, straight from the original."""
    you, replies, seen = collections.Counter(), collections.Counter(), set()
    for line in open(path, encoding="utf-8", errors="replace"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") not in ("user", "assistant") or d.get("isSidechain") or d["uuid"] in seen:
            continue
        seen.add(d["uuid"])
        c = d["message"]["content"]
        parts = [c] if isinstance(c, str) else [b["text"] for b in c if b.get("type") == "text"]
        if d["type"] == "assistant":
            for p in parts:
                if p.strip():
                    replies[hide_secrets(p.strip())] += 1
        elif (d.get("origin") or {}).get("kind") == "human":
            t = hide_secrets(human_text("\n".join(parts)))
            if t:
                you[t] += 1
    return you, replies


def check_one(args: tuple[str, str]) -> tuple[str, int, int, int, str]:
    path, out = args
    chat = read_chat(Path(out) / "data" / "c" / f"{Path(path).stem}.js")
    if not chat:
        return path, 0, 0, 1, "not in the archive"
    you, replies = expected(path)
    got_you = collections.Counter(i["x"] for i in chat["items"] if i["r"] == "u")
    got_replies = collections.Counter(i["x"] for i in chat["items"] if i["r"] == "a")
    lost = (you - got_you) + (replies - got_replies)
    if chat["row"]["copied"]:      # a side chat leaves its parent's messages to the parent's page
        parent = read_chat(Path(out) / "data" / "c" / f"{chat['row']['parent']}.js")
        lost -= collections.Counter(i["x"] for i in (parent or {"items": []})["items"] if i["r"] in "ua")
    lost.pop("No response requested.", None)   # filler the app writes itself, not a real reply
    sample = next(iter(lost), "")[:90].replace("\n", " ")
    return path, sum(you.values()), sum(replies.values()), sum(lost.values()), sample


def leaks(out: Path) -> list[str]:
    return [str(p) for p in out.rglob("*") if p.suffix in (".js", ".md") and LEAK.search(p.read_text(encoding="utf-8"))]


def check(out: Path, sources: list[str]) -> bool:
    ok, total = True, [0, 0, 0]
    with ProcessPoolExecutor(3) as pool:
        for path, you, replies, lost, sample in pool.map(check_one, [(s, str(out)) for s in sources]):
            total = [total[0] + you, total[1] + replies, total[2] + lost]
            if lost:
                ok = False
                print(f"FAIL {Path(path).stem}: {lost} missing, for example: {sample}")
    print(f"Claude Code: {len(sources)} chats, {total[0]:,} of your messages and {total[1]:,} replies in the originals, {total[2]} missing")
    found = leaks(out)
    for f in found:
        print("FAIL a key is readable in", f)
    print(f"Keys left readable: {len(found)}")
    return ok and not found


def self_test() -> bool:
    from .archive import build, publish
    tmp = Path(tempfile.mkdtemp(prefix="chat-check-"))
    try:
        src = tmp / "one.jsonl"
        base = {"timestamp": "2026-12-27T10:00:00.000Z", "cwd": "C:\\demo"}
        key = "AIza" + "B1" * 18
        src.write_text("\n".join(json.dumps({**base, **d}) for d in [
            {"type": "user", "uuid": "1", "origin": {"kind": "human"}, "message": {"content": "hello there"}},
            {"type": "assistant", "uuid": "2", "message": {"content": [{"type": "text", "text": f"the key is {key}"}]}},
        ]), encoding="utf-8")
        out = tmp / "out"
        build({"id": "one", "app": "claude", "path": str(src), "cwd": "", "out": str(out), "stamp": "x"})
        publish(out)
        good = check(out, [str(src)])
        page = out / "data" / "c" / "one.js"
        text = page.read_text(encoding="utf-8")
        page.write_text(text.replace("hello there", "hello"), encoding="utf-8")
        print("-- one message damaged on purpose:")
        missed = check(out, [str(src)])
        page.write_text(text.replace("[secret hidden]", key), encoding="utf-8")
        print("-- one key put back on purpose:")
        leaked = not leaks(out)
        print("found" if not leaked else "NOT found")
        return good and not missed and not leaked
    finally:
        shutil.rmtree(tmp)          # only the folder this test made


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    passed = self_test() if a.self_test else check(a.out, glob.glob(str(CLAUDE / "*" / "*.jsonl")))
    print(("SELF-TEST " if a.self_test else "CHECK ") + ("PASSED" if passed else "FAILED"))
    sys.exit(not passed)
