from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .engine import (
    DEFAULT_BRAIN_DIR,
    DEFAULT_CONVERSATIONS_DIR,
    DEFAULT_DB_PATH,
    analyze_cluster,
    build_merge_brief,
    recover_conversation,
    search_chats,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="chat-scout",
        description="Search local Antigravity conversations by vague thought and analyze safe merges.",
    )
    parser.add_argument("query", nargs="?", default="", help="Remembered topic, phrase, or keywords")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="Path to conversation_summaries.db")
    parser.add_argument("--brain", type=Path, default=DEFAULT_BRAIN_DIR, help="Path to brain/ directory")
    parser.add_argument("--conversations", type=Path, default=DEFAULT_CONVERSATIONS_DIR, help="Path to conversations/ directory")
    parser.add_argument("--recover", metavar="CONVERSATION_ID", help="Recover a conversation to Markdown")
    parser.add_argument("--limit", type=int, default=5, help="Max results")
    parser.add_argument(
        "--merge-threshold",
        type=int,
        default=250,
        help="Step count above which a chat is protected as CROSS_LINK_ONLY",
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    parser.add_argument("--merge-brief", action="store_true", help="Emit Markdown merge/cross-link brief")

    args = parser.parse_args(argv)
    if args.recover:
        out = recover_conversation(args.recover, db_path=args.db, brain_dir=args.brain)
        if not out:
            print(f"No recoverable content found for {args.recover}", file=sys.stderr)
            return 1
        print(f"Recovered to: {out}")
        return 0

    if not args.query.strip():
        parser.error("query is required unless --recover is passed")

    results = search_chats(
        args.query,
        db_path=args.db,
        brain_dir=args.brain,
        conversations_dir=args.conversations,
        limit=args.limit,
    )
    cluster = analyze_cluster(results, standalone_step_threshold=args.merge_threshold)

    if args.json:
        payload = {
            "query": args.query,
            "results": [r.to_dict() for r in results],
            "cluster": cluster.to_dict(),
        }
        print(json.dumps(payload, indent=2))
        return 0

    if args.merge_brief:
        print(build_merge_brief(cluster))
        return 0

    if not results:
        print("No matching conversations found.")
        return 0

    print(f"Found {len(results)} matching conversation(s):\n")
    for r in results:
        print(f"- [{r.title}]({r.link}) | {r.step_count} steps | {r.last_modified_time or r.source}")
        for snip in r.snippets[:2]:
            print(f"    {snip}")
    print("\n" + build_merge_brief(cluster))
    return 0


if __name__ == "__main__":
    sys.exit(main())
