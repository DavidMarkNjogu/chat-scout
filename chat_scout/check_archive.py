"""Is every message really in the archive? Reads the original files again and compares.

It shares two helpers with the exporter (human_text, hide_secrets), so a fault inside those is only caught by --self-test.
The key check knows common shapes of keys. It cannot recognise every password.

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

from .archive import CLAUDE, GEMINI, OUT, hide_secrets, human_text, is_machine, read_chat

LEAK = re.compile(r"AIza[0-9A-Za-z_-]{35}|sk-(?:ant|proj|or)-[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{36}|"
                  r"AKIA[0-9A-Z]{16}|whsec_[A-Za-z0-9]{20}|xai-[A-Za-z0-9]{20}|(?i:password)[*:` ]{2,8}[a-z]{3,}[0-9]{3,}\b|sbp_[a-f0-9]{40}|GOCSPX-[\w-]{20,}|BEGIN [A-Z ]*PRIVATE KEY-----[^\"]{40}")


def expected(path: str) -> tuple[collections.Counter, collections.Counter]:
    """Every reply, and every message a person typed, straight from the original."""
    you, replies, seen = collections.Counter(), collections.Counter(), set()
    for line in open(path, encoding="utf-8", errors="replace"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") == "attachment" and (d.get("attachment") or {}).get("type") == "queued_command":
            a = d["attachment"]
            d = {**d, "type": "user", "origin": a.get("origin"), "message": {"content": a.get("prompt") or ""}}
        if d.get("type") not in ("user", "assistant") or d.get("isSidechain") or d["uuid"] in seen:
            continue
        seen.add(d["uuid"])
        c = d["message"]["content"]
        parts = [c] if isinstance(c, str) else [b["text"] for b in c if b.get("type") == "text"]
        if d["type"] == "assistant":
            for p in parts:
                if p.strip():
                    replies[hide_secrets(p.strip())] += 1
        elif (d.get("origin") or {}).get("kind", "human") == "human" and not d.get("isMeta") and not d.get("isCompactSummary") and not is_machine("\n".join(parts)):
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
    got_you = collections.Counter(i["x"] for i in chat["items"] if i["r"] in "up")
    got_replies = collections.Counter(i["x"] for i in chat["items"] if i["r"] == "a")
    lost = (you - got_you) + (replies - got_replies)
    if chat["row"]["copied"]:      # a side chat leaves its parent's messages to the parent's page
        parent = read_chat(Path(out) / "data" / "c" / f"{chat['row']['parent']}.js")
        lost -= collections.Counter(i["x"] for i in (parent or {"items": []})["items"] if i["r"] in "uap")
    lost.pop("No response requested.", None)   # filler the app writes itself, not a real reply
    sample = next(iter(lost), "")[:90].replace("\n", " ")
    return path, sum(you.values()), sum(replies.values()), sum(lost.values()), sample


def check_antigravity(out: Path) -> bool:
    """Every message and reply, by its time, from every copy Antigravity keeps."""
    want: dict[str, set] = collections.defaultdict(set)
    for f in glob.glob(str(GEMINI / "antigravity*/brain/*/.system_generated/logs/transcript*.jsonl")):
        cid = Path(f).parents[2].name
        for line in open(f, encoding="utf-8", errors="replace"):
            if '"USER_INPUT"' not in line and '"PLANNER_RESPONSE"' not in line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            text = d.get("content") if isinstance(d.get("content"), str) else ""
            role = {"USER_INPUT": "u", "PLANNER_RESPONSE": "a"}.get(d.get("type"))
            if role == "u":
                text = human_text(text)
            if role and text.strip():
                want[cid].add((role, d["created_at"][:19]))
    total = lost = 0
    for cid, marks in want.items():
        chat = read_chat(out / "data" / "c" / f"{cid}.js")
        missing = marks - {(i["r"], i["t"][:19]) for i in (chat or {"items": []})["items"]}
        total, lost = total + len(marks), lost + len(missing)
        if missing:
            print(f"FAIL Antigravity {cid}: {len(missing)} missing, for example {sorted(missing)[0]}")
    print(f"Antigravity: {len(want)} chats, {total:,} messages and replies in the originals, {lost} missing")
    return not lost


def leaks(out: Path) -> list[str]:
    return [str(p) for p in out.rglob("*") if p.suffix in (".js", ".md") and LEAK.search(p.read_text(encoding="utf-8"))]


def check(out: Path, sources: list[str], antigravity: bool = False) -> bool:
    ok, total = True, [0, 0, 0]
    with ProcessPoolExecutor(3) as pool:
        for path, you, replies, lost, sample in pool.map(check_one, [(s, str(out)) for s in sources]):
            total = [total[0] + you, total[1] + replies, total[2] + lost]
            if lost:
                ok = False
                print(f"FAIL {Path(path).stem}: {lost} missing, for example: {sample}")
    print(f"Claude Code: {len(sources)} chats, {total[0]:,} of your messages and {total[1]:,} replies in the originals, {total[2]} missing")
    if antigravity:
        ok = check_antigravity(out) and ok
    found = leaks(out)
    for f in found:
        print("FAIL a key is readable in", f)
    print(f"Keys left readable: {len(found)}")
    return ok and not found


KEYS = [(a + b + c, b) for a, b, c in [
    ("password=", "CorrectHorseBattery", ""), ("password: ", "Ab1xyz9", ""), ("DB_PASSWORD=", "Ab$12345678xyz", ""),
    ("- **Admin**: `a@b.co` | Password: `", "admin123", "`"), ("**Password**: `", "admin123", "`"), ("log in with password `", "admin123", "` and"), ("SMTP_PASS=", "k3j4h5g6", ""), ("DB_PWD=", "k3j4h5g6", ""),
    ("MPESA_CONSUMER_KEY=", "a1b2c3d4e5f6g7", ""), ("ENCRYPTION_KEY=", "a1b2c3d4e5f6g7", ""), ("Authorization: Bearer ", "a1b2c3d4e5f6g7h8i9", ""),
    ("", "whsec_" + "a1" * 12, ""), ("", "SG." + "a1" * 11 + "." + "b2" * 20, ""), ("", "xai-" + "a1" * 20, ""), ("", "123456789:" + "aB3-_" * 7, ""),
    ("x --token ", "a1b2c3d4e5f6g7", ""), ("https://x.co/?key=", "a1b2c3d4e5f6g7h8", ""), ('{\\"password\\": \\"', "s3cretvalue", '\\"}'), ("nAIza", "B1" * 18, ""),
]]
PLAIN = ["password: string", "const token = getToken()", "password = form.password", "the password is wrong", "token: 12", "Bearer token", "tokens: 1200", "pass: every check"]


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
        page.write_text(text, encoding="utf-8")
        # a source that shrinks, even with a new format, must not take saved messages away
        src.write_text(json.dumps({**base, "type": "user", "uuid": "9", "origin": {"kind": "human"}, "message": {"content": "only this"}}), encoding="utf-8")
        build({"id": "one", "app": "claude", "path": str(src), "cwd": "", "out": str(out), "stamp": "99:y"})
        kept = [i["x"] for i in read_chat(page)["items"]]
        shrink = "hello there" in kept and "only this" in kept
        print("saved messages survive a shrunken source:", shrink)
        readable = [k for k in KEYS if k[1] in hide_secrets(k[0])]
        print(f"{len(KEYS) - len(readable)} of {len(KEYS)} kinds of made-up secrets hidden", [k[0][:12] for k in readable])
        plain = [t for t in PLAIN if hide_secrets(t) != t]
        print("ordinary text left alone:", not plain, plain)
        return good and not missed and not leaked and shrink and not readable and not plain
    finally:
        shutil.rmtree(tmp)          # only the folder this test made


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    passed = self_test() if a.self_test else check(a.out, glob.glob(str(CLAUDE / "*" / "*.jsonl")), True)
    print(("SELF-TEST " if a.self_test else "CHECK ") + ("PASSED" if passed else "FAILED"))
    sys.exit(not passed)
