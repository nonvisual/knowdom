"""Local, project-scoped OpenCode v2 counters. Never export conversation content."""

import argparse
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path

TOKENS = ("input", "cache_read", "cache_write", "output", "reasoning")
ID = re.compile(r"[a-zA-Z0-9_-]{1,128}")


def read_labels(path: str | None) -> dict[str, dict[str, object]]:
    if not path:
        return {}
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object keyed by session ID.")
    for key, row in data.items():
        if (not ID.fullmatch(key) or not isinstance(row, dict) or row.keys() - {"parent", "role", "pr"}
                or any(not isinstance(row[k], str) or not ID.fullmatch(row[k]) for k in ("parent", "role") if k in row)
                or ("pr" in row and (type(row["pr"]) is not int or row["pr"] < 1))):
            raise ValueError("Invalid session label. Use parent, role, or a positive integer pr.")
    return data


def duplicate_chars(db: sqlite3.Connection, sessions: set[str]) -> int:
    seen: set[bytes] = set()
    repeated = 0
    for session in sessions:
        rows = db.execute("""
            SELECT json_extract(c.value, '$.text') AS output
            FROM session_part p, json_each(p.data, '$.state.content') c
            WHERE p.session_id=? AND p.type='tool' AND json_extract(c.value, '$.type')='text'
                AND length(output)>500
        """, (session,))
        for (output,) in rows:
            digest = hashlib.sha256(output.encode()).digest()
            if digest in seen:
                repeated += len(output)
            seen.add(digest)
    return repeated


def summarize(
    db: sqlite3.Connection, root: Path, args: argparse.Namespace,
) -> tuple[dict[str, dict[str, int]], int | None]:
    labels = read_labels(args.labels)
    if args.pr is not None and (args.pr < 1 or not labels):
        raise ValueError("--pr needs a positive PR number and a populated --labels file.")
    since = 0
    if args.last is not None:
        if not re.fullmatch(r"[1-9]\d{0,4}d", args.last):
            raise ValueError("Use --last Nd, for example --last 7d.")
        since = int(time.time() * 1000) - int(args.last[:-1]) * 86_400_000
    db.row_factory = sqlite3.Row
    rows = {r["id"]: r for r in db.execute("""
        SELECT s.id, s.parent_id, s.agent, s.time_created, s.time_updated, s.tokens_input,
               s.tokens_cache_read, s.tokens_cache_write, s.tokens_output, s.tokens_reasoning
        FROM session_v2 s JOIN project p ON p.id=s.project_id WHERE p.worktree=?
    """, (str(root),))}
    requested = set(args.session or [])
    if (requested | labels.keys()) - rows.keys():
        raise ValueError("Unknown session ID for this project.")
    groups: defaultdict[str, Counter[str]] = defaultdict(Counter)
    buckets: dict[str, str] = {}
    for key, row in rows.items():
        chain: set[str] = set()
        current = key
        pr = None
        while current in rows:
            if current in chain:
                raise ValueError("Session parent cycle.")
            chain.add(current)
            label = labels.get(current, {})
            pr = pr or label.get("pr")
            if "parent" in label and label["parent"] not in rows:
                raise ValueError("Unknown parent session for this project.")
            current = str(label.get("parent", rows[current]["parent_id"] or ""))
        if (row["time_created"] < since or (requested and not chain & requested)
                or (args.pr is not None and pr != args.pr)):
            continue
        role = str(labels.get(key, {}).get("role") or row["agent"] or "unknown")
        group = (role if ID.fullmatch(role) else "unknown") if args.by_role else key
        if not ID.fullmatch(group):
            raise ValueError("Unsupported OpenCode session ID.")
        buckets[key] = group
        totals = groups[group]
        totals["sessions"] += 1
        totals["session_span_ms"] += max(0, row["time_updated"] - row["time_created"])
        for token in TOKENS:
            totals[token] += row[f"tokens_{token}"]
    if not buckets:
        raise ValueError("No matching OpenCode sessions for this project and filters.")
    for key, group in buckets.items():
        totals = groups[group]
        totals["compactions"] += db.execute(
            "SELECT count(*) FROM session_message WHERE session_id=? AND type='compaction'", (key,)
        ).fetchone()[0]
        count, chars, errors = db.execute("""
            SELECT count(*), coalesce(sum((SELECT sum(length(json_extract(c.value, '$.text')))
                    FROM json_each(p.data, '$.state.content') c
                    WHERE json_extract(c.value, '$.type')='text')),0),
                   coalesce(sum(json_extract(p.data, '$.state.status')='error'),0)
            FROM session_part p WHERE p.session_id=? AND p.type='tool'
        """, (key,)).fetchone()
        totals.update(tool_calls=count, tool_chars=chars, tool_errors=errors)
    repeated = duplicate_chars(db, set(buckets)) if args.duplicates else None
    return {name: dict(groups[name]) for name in sorted(groups)}, repeated


def report(args: argparse.Namespace) -> int:
    data = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    path = Path(args.db) if args.db else data / "opencode/opencode.db"
    common = subprocess.check_output(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], text=True)
    root = Path(common.strip()).resolve().parent
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN")
            groups, repeated = summarize(db, root, args)
    except sqlite3.Error as error:
        raise ValueError("Cannot read local OpenCode v2 counters. Check --db and schema compatibility.") from error
    totals: Counter[str] = Counter()
    for group in groups.values():
        totals.update(group)
    if args.json:
        print(json.dumps({"group_by": "role" if args.by_role else "session", "groups": groups,
                          "total": totals, "duplicate_tool_chars": repeated}))
    else:
        print("Group  " + "  ".join(totals))
        for name, group in [*groups.items(), ("TOTAL", totals)]:
            print(name + "  " + "  ".join(f"{group[k]:,}" for k in totals))
        if repeated is not None:
            print(f"Repeated tool text (>500 chars per block): {repeated:,} characters")
        print("Lifetime counters. Session spans include idle/overlap. Unlinked T3 workers need --labels. Cost unknown.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="knowdom usage", description=__doc__)
    parser.add_argument("--db", help="alternate local OpenCode database")
    parser.add_argument("--last", metavar="7d", help="sessions created in the last N days")
    parser.add_argument("--session", action="append", help="session ID (repeatable); include recorded descendants")
    parser.add_argument("--pr", type=int, help="filter by PR using --labels")
    parser.add_argument("--labels", help="local JSON mapping session IDs to role, parent or PR")
    parser.add_argument("--by-role", action="store_true")
    parser.add_argument("--duplicates", action="store_true", help="count repeated tool text locally across sessions")
    parser.add_argument("--json", action="store_true")
    try:
        return report(parser.parse_args())
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(f"Usage unavailable: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
