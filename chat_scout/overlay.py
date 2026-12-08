from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from .engine import (
    DEFAULT_BRAIN_DIR,
    DEFAULT_DB_PATH,
    analyze_cluster,
    build_merge_brief,
    recover_conversation,
    search_chats,
)


def run_overlay_query(
    query: str,
    db_path: Path = DEFAULT_DB_PATH,
    brain_dir: Path = DEFAULT_BRAIN_DIR,
    limit: int = 5,
    merge_threshold: int = 250,
) -> dict[str, Any]:
    matches = search_chats(query, db_path=db_path, brain_dir=brain_dir, limit=limit)
    cluster = analyze_cluster(matches, standalone_step_threshold=merge_threshold)
    decisions_by_id = {d.conversation_id: d for d in cluster.decisions}
    rows = []
    for m in matches:
        dec = decisions_by_id.get(m.conversation_id)
        rows.append(
            {
                "conversation_id": m.conversation_id,
                "title": m.title,
                "step_count": m.step_count,
                "pb_status": "LIVE" if m.has_pb else "NO .pb",
                "action": dec.action if dec else "MATCH",
                "reason": dec.reason if dec else "",
                "link": m.link,
                "snippets": m.snippets,
                "last_modified_time": m.last_modified_time,
            }
        )
    return {
        "query": query,
        "master_id": cluster.master.conversation_id if cluster.master else None,
        "rows": rows,
        "merge_brief": build_merge_brief(cluster),
    }


def launch_overlay(
    db_path: Path = DEFAULT_DB_PATH,
    brain_dir: Path = DEFAULT_BRAIN_DIR,
    run_mainloop: bool = True,
) -> Any:
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("Chat Scout — Zero-Clutter Search")
    root.geometry("860x600")
    root.minsize(680, 480)
    root.configure(bg="#111418")
    root.attributes("-topmost", True)

    style = ttk.Style()
    style.theme_use("clam")
    style.configure("TFrame", background="#111418")
    style.configure("TLabel", background="#111418", foreground="#e6edf3", font=("Bahnschrift", 11))
    style.configure("TButton", background="#238636", foreground="#ffffff", font=("Bahnschrift", 10))
    style.configure("Treeview", background="#161b22", fieldbackground="#161b22", foreground="#e6edf3", rowheight=28)
    style.configure("Treeview.Heading", background="#21262d", foreground="#e6edf3", font=("Bahnschrift", 10, "bold"))

    top = ttk.Frame(root, padding=12)
    top.pack(fill=tk.X)

    query_var = tk.StringVar()
    entry = tk.Entry(
        top,
        textvariable=query_var,
        bg="#161b22",
        fg="#e6edf3",
        insertbackground="#e6edf3",
        font=("Bahnschrift", 12),
        relief=tk.FLAT,
    )
    entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=6, padx=(0, 8))
    entry.focus_set()

    tree = ttk.Treeview(root, columns=("action", "pb", "steps", "title", "link"), show="headings", height=10)
    tree.heading("action", text="Role")
    tree.heading("pb", text="State")
    tree.heading("steps", text="Steps")
    tree.heading("title", text="Conversation")
    tree.heading("link", text="Link")
    tree.column("action", width=130, anchor=tk.W)
    tree.column("pb", width=70, anchor=tk.CENTER)
    tree.column("steps", width=65, anchor=tk.E)
    tree.column("title", width=280, anchor=tk.W)
    tree.column("link", width=290, anchor=tk.W)
    tree.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 8))

    brief_box = tk.Text(
        root,
        height=10,
        bg="#0d1117",
        fg="#c9d1d9",
        font=("Consolas", 10),
        relief=tk.FLAT,
        wrap=tk.WORD,
    )
    brief_box.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 8))

    status_var = tk.StringVar(value="Type a remembered topic and press Enter.")
    status_lbl = ttk.Label(root, textvariable=status_var)
    status_lbl.pack(fill=tk.X, padx=12, pady=(0, 8))

    def do_search(_event=None):
        q = query_var.get().strip()
        for item in tree.get_children():
            tree.delete(item)
        brief_box.delete("1.0", tk.END)
        if not q:
            status_var.set("Enter keywords to search.")
            return
        data = run_overlay_query(q, db_path=db_path, brain_dir=brain_dir)
        for row in data["rows"]:
            tree.insert("", tk.END, values=(row["action"], row["pb_status"], row["step_count"], row["title"], row["link"]))
        brief_box.insert("1.0", data["merge_brief"])
        status_var.set(f"Found {len(data['rows'])} match(es). Double-click a row to copy its conversation:// link.")

    def on_double_click(_event):
        sel = tree.selection()
        if not sel:
            return
        vals = tree.item(sel[0], "values")
        if len(vals) >= 5:
            title = vals[3]
            link = vals[4]
            md_link = f"[{title}]({link})"
            root.clipboard_clear()
            root.clipboard_append(md_link)
            status_var.set(f"Copied {md_link} — paste into any Antigravity chat to click & open.")

    def recover_selected():
        sel = tree.selection()
        if not sel:
            status_var.set("Select a row first to recover its transcript.")
            return
        vals = tree.item(sel[0], "values")
        if len(vals) >= 5:
            cid = vals[4].replace("conversation://", "")
            out = recover_conversation(cid, db_path=db_path, brain_dir=brain_dir)
            if out:
                root.clipboard_clear()
                root.clipboard_append(str(out))
                status_var.set(f"Recovered to {out} (path copied to clipboard).")
            else:
                status_var.set(f"No recoverable content found for {cid}.")

    def copy_brief():
        txt = brief_box.get("1.0", tk.END).strip()
        if txt:
            root.clipboard_clear()
            root.clipboard_append(txt)
            status_var.set("Copied merge/cross-link brief to clipboard.")

    btn_frame = ttk.Frame(top)
    btn_frame.pack(side=tk.RIGHT)
    b_search = tk.Button(btn_frame, text="Search", command=do_search, bg="#238636", fg="#ffffff", relief=tk.FLAT, padx=12, pady=6)
    b_search.pack(side=tk.LEFT, padx=(0, 6))
    b_recover = tk.Button(btn_frame, text="Recover MD", command=recover_selected, bg="#1f6feb", fg="#ffffff", relief=tk.FLAT, padx=12, pady=6)
    b_recover.pack(side=tk.LEFT, padx=(0, 6))
    b_copy = tk.Button(btn_frame, text="Copy Brief", command=copy_brief, bg="#30363d", fg="#e6edf3", relief=tk.FLAT, padx=12, pady=6)
    b_copy.pack(side=tk.LEFT)

    entry.bind("<Return>", do_search)
    tree.bind("<Double-1>", on_double_click)
    root.bind("<Escape>", lambda _e: root.destroy())

    if not run_mainloop:
        return root, {
            "entry": entry,
            "query_var": query_var,
            "tree": tree,
            "brief_box": brief_box,
            "status_var": status_var,
            "buttons": [b_search, b_recover, b_copy],
            "do_search": do_search,
            "recover_selected": recover_selected,
            "copy_brief": copy_brief,
            "on_double_click": on_double_click,
        }

    root.mainloop()
    return None


if __name__ == "__main__":
    launch_overlay()
