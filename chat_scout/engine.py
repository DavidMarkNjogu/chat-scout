from __future__ import annotations

import json
import os
import re
import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

DEFAULT_DB_PATH = Path(r"C:\Users\user pc\.gemini\antigravity\conversation_summaries.db")
DEFAULT_BRAIN_DIR = Path(r"C:\Users\user pc\.gemini\antigravity\brain")
DEFAULT_CONVERSATIONS_DIR = Path(r"C:\Users\user pc\.gemini\antigravity\conversations")
DEFAULT_RECOVER_DIR = Path(__file__).resolve().parent.parent / "recovered"
FTS_RESERVED = {"AND", "OR", "NOT", "NEAR"}
STOPWORDS = {
    "i", "me", "my", "you", "your", "we", "our", "they", "them", "their", "it", "its",
    "a", "an", "the", "and", "or", "but", "if", "so", "as", "at", "by", "for", "from",
    "in", "into", "of", "on", "to", "with", "is", "am", "are", "was", "were", "be",
    "been", "being", "have", "has", "had", "having", "do", "does", "did", "will",
    "would", "could", "should", "can", "may", "might", "must", "shall", "that", "this",
    "these", "those", "what", "which", "who", "whom", "where", "when", "why", "how",
    "all", "any", "both", "each", "every", "more", "most", "other", "some", "such",
    "no", "nor", "not", "only", "own", "same", "than", "too", "very", "just", "also",
    "then", "now", "here", "there", "about", "over", "once", "still", "even", "since",
    "while", "like", "chat", "talked", "told", "said", "suggested", "asked", "needed",
    "need", "want", "wanted", "get", "got", "set", "up", "out", "off", "one", "single",
    "way", "thing", "things", "matter", "ultimately", "basically", "actually", "really",
    "ets", "etc", "resulted", "pick", "creating", "create", "make", "made",
}


@dataclass
class ChatMatch:
    conversation_id: str
    title: str
    step_count: int
    last_modified_time: str
    workspace_uris: str
    parent_conversation_id: str
    nesting_depth: int
    score: float
    snippets: list[str]
    source: str  # "fts" | "transcript"
    has_pb: bool = True

    @property
    def link(self) -> str:
        return f"conversation://{self.conversation_id}"

    def to_dict(self) -> dict:
        data = asdict(self)
        data["link"] = self.link
        return data


@dataclass
class MergeDecision:
    conversation_id: str
    title: str
    step_count: int
    action: str  # "MASTER" | "MERGE_CANDIDATE" | "CROSS_LINK_ONLY"
    reason: str
    link: str
    snippets: list[str]


@dataclass
class ClusterAnalysis:
    master: ChatMatch | None
    decisions: list[MergeDecision]

    def to_dict(self) -> dict:
        return {
            "master": self.master.to_dict() if self.master else None,
            "decisions": [asdict(d) for d in self.decisions],
        }


def _tokenize(query: str) -> list[str]:
    raw_tokens = re.findall(r"[A-Za-z0-9_.-]+", query)
    tokens: list[str] = []
    for tok in raw_tokens:
        cleaned = tok.strip(".-_").lower()
        if not cleaned:
            continue
        if cleaned.upper() in FTS_RESERVED or cleaned in STOPWORDS:
            continue
        if len(cleaned) < 2:
            continue
        if cleaned not in tokens:
            tokens.append(cleaned)
    return tokens


def _build_fts_queries(tokens: list[str]) -> list[str]:
    if not tokens:
        return []
    quoted = [f'"{t.replace(chr(34), "")}"' for t in tokens[:16]]
    queries = []
    if len(quoted) <= 6:
        queries.append(" AND ".join(quoted))
    if len(quoted) > 1:
        queries.append(" OR ".join(quoted))
    return queries


def _clean_snippet(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _search_fts(db_path: Path, tokens: list[str], limit: int) -> dict[str, ChatMatch]:
    if not db_path.exists():
        return {}

    uri = f"file:{db_path.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=5.0)
    matches: dict[str, ChatMatch] = {}
    matched_tokens_by_id: dict[str, set[str]] = {}
    best_bm25_by_id: dict[str, float] = {}
    try:
        for fts_q in _build_fts_queries(tokens):
            try:
                rows = conn.execute(
                    """
                    SELECT
                        f.conversation_id,
                        COALESCE(s.title, ''),
                        COALESCE(s.step_count, 0),
                        COALESCE(s.last_modified_time, ''),
                        COALESCE(s.workspace_uris, ''),
                        COALESCE(s.parent_conversation_id, ''),
                        COALESCE(s.nesting_depth, 0),
                        bm25(conversations_fts) AS rank_score,
                        snippet(conversations_fts, 13, '[', ']', '...', 14) AS u_snip,
                        snippet(conversations_fts, 14, '[', ']', '...', 14) AS a_snip,
                        COALESCE(f.user_body, '') || ' ' || COALESCE(f.agent_body, '') AS full_body
                    FROM conversations_fts f
                    LEFT JOIN conversation_summaries s
                        ON f.conversation_id = s.conversation_id
                    WHERE conversations_fts MATCH ?
                    ORDER BY rank_score
                    LIMIT ?
                    """,
                    (fts_q, limit * 5),
                ).fetchall()
            except sqlite3.OperationalError:
                continue

            is_and = " AND " in fts_q
            for row in rows:
                (
                    cid,
                    title,
                    steps,
                    mtime,
                    ws,
                    parent,
                    depth,
                    rank_score,
                    u_snip,
                    a_snip,
                    full_body,
                ) = row
                snips = [
                    _clean_snippet(s)
                    for s in (u_snip, a_snip)
                    if s and s.strip()
                ]
                combined_low = " ".join([title or "", full_body or ""]).lower()
                chunk_tokens = {t for t in tokens if t in combined_low}
                agg_tokens = matched_tokens_by_id.setdefault(cid, set())
                agg_tokens.update(chunk_tokens)
                bm25_val = abs(float(rank_score))
                best_bm25_by_id[cid] = max(best_bm25_by_id.get(cid, 0.0), bm25_val)

                if not is_and and len(tokens) >= 3 and len(agg_tokens) < 2:
                    continue
                coverage = len(agg_tokens) / max(1, len(tokens))
                rel = (coverage * 100.0) + best_bm25_by_id[cid] + (25.0 if is_and else 0.0)
                if cid not in matches:
                    matches[cid] = ChatMatch(
                        conversation_id=cid,
                        title=title or "(untitled)",
                        step_count=int(steps or 0),
                        last_modified_time=str(mtime or ""),
                        workspace_uris=str(ws or ""),
                        parent_conversation_id=str(parent or ""),
                        nesting_depth=int(depth or 0),
                        score=rel,
                        snippets=snips[:3],
                        source="fts",
                    )
                else:
                    existing = matches[cid]
                    existing.score = max(existing.score, rel)
                    for s in snips:
                        if s not in existing.snippets and len(existing.snippets) < 4:
                            existing.snippets.append(s)
            if len(matches) >= limit and is_and:
                break
    finally:
        conn.close()
    return matches


def _extract_jsonl_text(path: Path, filter_tokens: list[str] | None = None) -> Iterable[str]:
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            if filter_tokens:
                low_line = line.lower()
                if not any(t in low_line for t in filter_tokens):
                    continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                for key in ("text", "content", "message", "user_input", "output"):
                    val = obj.get(key)
                    if isinstance(val, str) and val.strip():
                        if "<SYSTEM_MESSAGE>" in val or "[STANDING INVARIANTS" in val or "user-invariants.md" in val:
                            continue
                        yield val


def _search_transcripts(
    brain_dir: Path,
    tokens: list[str],
    existing_ids: set[str],
    limit: int,
) -> dict[str, ChatMatch]:
    if not brain_dir.exists() or not tokens:
        return {}

    low_tokens = [t.lower() for t in tokens]
    found: dict[str, ChatMatch] = {}

    for entry in brain_dir.iterdir():
        if not entry.is_dir():
            continue
        cid = entry.name
        if cid in existing_ids:
            continue

        transcript = entry / ".system_generated" / "logs" / "transcript.jsonl"
        candidate_files: list[Path] = []
        if transcript.exists():
            candidate_files.append(transcript)
        for md in entry.glob("*.md"):
            candidate_files.append(md)

        if not candidate_files:
            continue

        hit_tokens: set[str] = set()
        snippets: list[str] = []
        line_count = 0

        for fpath in candidate_files:
            if fpath.suffix == ".jsonl":
                chunks = _extract_jsonl_text(fpath, filter_tokens=low_tokens)
            else:
                try:
                    chunks = [fpath.read_text(encoding="utf-8", errors="ignore")]
                except OSError:
                    chunks = []

            for chunk in chunks:
                line_count += 1
                low = chunk.lower()
                matched_here = [t for t in low_tokens if t in low]
                if matched_here:
                    hit_tokens.update(matched_here)
                    if len(snippets) < 3:
                        snippets.append(_clean_snippet(chunk)[:200])

        if hit_tokens:
            coverage = len(hit_tokens) / len(low_tokens)
            min_hits = 2 if len(low_tokens) < 4 else max(2, len(low_tokens) // 2)
            if len(low_tokens) >= 3 and len(hit_tokens) < min_hits:
                continue
            score = (coverage * 100.0) + min(10.0, line_count * 0.1)
            found[cid] = ChatMatch(
                conversation_id=cid,
                title="(unindexed transcript)",
                step_count=line_count,
                last_modified_time="",
                workspace_uris="",
                parent_conversation_id="",
                nesting_depth=0,
                score=score,
                snippets=snippets,
                source="transcript",
            )
            if len(found) >= limit:
                break

    return found


def search_chats(
    query: str,
    db_path: Path = DEFAULT_DB_PATH,
    brain_dir: Path = DEFAULT_BRAIN_DIR,
    conversations_dir: Path = DEFAULT_CONVERSATIONS_DIR,
    limit: int = 5,
) -> list[ChatMatch]:
    tokens = _tokenize(query)
    if not tokens:
        return []

    matches = _search_fts(db_path, tokens, limit=limit)
    transcript_matches = _search_transcripts(
        brain_dir,
        tokens,
        existing_ids=set(matches.keys()),
        limit=limit,
    )
    matches.update(transcript_matches)

    for m in matches.values():
        m.has_pb = (
            (conversations_dir / f"{m.conversation_id}.pb").exists()
            or (conversations_dir / f"{m.conversation_id}.db").exists()
        )

    ranked = sorted(
        matches.values(),
        key=lambda m: (m.score, m.step_count),
        reverse=True,
    )
    if ranked and len(tokens) >= 3:
        top_score = ranked[0].score
        # Drop low-confidence tail noise when a strong match exists
        if top_score >= 40.0:
            ranked = [m for m in ranked if m.score >= max(20.0, top_score * 0.55)]
    return ranked[:limit]


def recover_conversation(
    conversation_id: str,
    db_path: Path = DEFAULT_DB_PATH,
    brain_dir: Path = DEFAULT_BRAIN_DIR,
    out_dir: Path = DEFAULT_RECOVER_DIR,
) -> Path | None:
    chunks: list[tuple[int, int, int, str, str]] = []
    title = "(untitled)"

    if db_path.exists():
        uri = f"file:{db_path.as_posix()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True)
        try:
            row = conn.execute(
                "SELECT title FROM conversation_summaries WHERE conversation_id = ?",
                (conversation_id,),
            ).fetchone()
            if row and row[0]:
                title = str(row[0])
            chunks = conn.execute(
                """
                SELECT chunk_index, chunk_first_step, chunk_last_step,
                       COALESCE(user_body, ''), COALESCE(agent_body, '')
                FROM conversations_fts
                WHERE conversation_id = ?
                ORDER BY chunk_index
                """,
                (conversation_id,),
            ).fetchall()
        finally:
            conn.close()

    transcript_lines: list[str] = []
    if not chunks:
        tpath = brain_dir / conversation_id / ".system_generated" / "logs" / "transcript.jsonl"
        if tpath.exists():
            transcript_lines = list(_extract_jsonl_text(tpath))

    if not chunks and not transcript_lines:
        return None

    out_dir.mkdir(parents=True, exist_ok=True)
    safe_slug = re.sub(r"[^A-Za-z0-9_-]+", "-", title).strip("-")[:40] or "chat"
    out_file = out_dir / f"{conversation_id[:8]}-{safe_slug}.md"

    with open(out_file, "w", encoding="utf-8") as f:
        f.write(f"# Recovered Chat: {title} (`{conversation_id}`)\n\n")
        if chunks:
            for idx, s1, s2, u_body, a_body in chunks:
                f.write(f"## Chunk {idx} (Steps {s1}-{s2})\n\n")
                if u_body.strip():
                    f.write("### User\n\n" + u_body.strip() + "\n\n")
                if a_body.strip():
                    f.write("### Assistant\n\n" + a_body.strip() + "\n\n")
        else:
            f.write("## Recovered Transcript Lines\n\n")
            for line in transcript_lines:
                f.write(line.strip() + "\n\n")

    return out_file


def analyze_cluster(
    matches: list[ChatMatch],
    standalone_step_threshold: int = 250,
) -> ClusterAnalysis:
    if not matches:
        return ClusterAnalysis(master=None, decisions=[])

    child_counts: dict[str, int] = {}
    for m in matches:
        if m.parent_conversation_id:
            child_counts[m.parent_conversation_id] = (
                child_counts.get(m.parent_conversation_id, 0) + 1
            )

    def master_rank(m: ChatMatch) -> tuple[int, int, int, float]:
        is_root = 1 if (not m.parent_conversation_id and m.nesting_depth == 0) else 0
        referenced_as_parent = child_counts.get(m.conversation_id, 0)
        return (is_root, referenced_as_parent, m.step_count, m.score)

    master = max(matches, key=master_rank)
    decisions: list[MergeDecision] = [
        MergeDecision(
            conversation_id=master.conversation_id,
            title=master.title,
            step_count=master.step_count,
            action="MASTER",
            reason="Primary OG/heaviest thread in this topic cluster.",
            link=master.link,
            snippets=master.snippets,
        )
    ]

    for m in matches:
        if m.conversation_id == master.conversation_id:
            continue
        if m.step_count >= standalone_step_threshold:
            decisions.append(
                MergeDecision(
                    conversation_id=m.conversation_id,
                    title=m.title,
                    step_count=m.step_count,
                    action="CROSS_LINK_ONLY",
                    reason=(
                        f"Large standalone chat ({m.step_count} steps >= "
                        f"{standalone_step_threshold}); protected from over-merging."
                    ),
                    link=m.link,
                    snippets=m.snippets,
                )
            )
        else:
            decisions.append(
                MergeDecision(
                    conversation_id=m.conversation_id,
                    title=m.title,
                    step_count=m.step_count,
                    action="MERGE_CANDIDATE",
                    reason=(
                        f"Small satellite thread ({m.step_count} steps < "
                        f"{standalone_step_threshold}); safe to distill into master."
                    ),
                    link=m.link,
                    snippets=m.snippets,
                )
            )

    return ClusterAnalysis(master=master, decisions=decisions)


def build_merge_brief(cluster: ClusterAnalysis) -> str:
    if not cluster.master:
        return "No matching conversations found."

    lines = [
        f"# Topic Cluster & Merge Brief",
        "",
        f"## Master Node",
        f"- **[{cluster.master.title}]({cluster.master.link})** (`{cluster.master.conversation_id}` · {cluster.master.step_count} steps)",
        "",
    ]

    merges = [d for d in cluster.decisions if d.action == "MERGE_CANDIDATE"]
    cross_links = [d for d in cluster.decisions if d.action == "CROSS_LINK_ONLY"]

    if merges:
        lines.append("## MERGE_CANDIDATE (Safe Satellite Context to Fold In)")
        for d in merges:
            lines.append(f"- **[{d.title}]({d.link})** (`{d.conversation_id}` · {d.step_count} steps) — {d.reason}")
            for snip in d.snippets[:2]:
                lines.append(f"  - Context: {snip}")
        lines.append("")

    if cross_links:
        lines.append("## CROSS_LINK_ONLY (Protected Standalone Chats)")
        for d in cross_links:
            lines.append(f"- **[{d.title}]({d.link})** (`{d.conversation_id}` · {d.step_count} steps) — {d.reason}")
        lines.append("")

    return "\n".join(lines)
