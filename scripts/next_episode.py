#!/usr/bin/env python3
"""Pick today's episode.

Prints GitHub-Actions-style lines:  episode=episodes/epNN.txt  and  stem=epNN
Rules: an explicitly requested episode wins; otherwise the first episode never
posted; once every episode has been posted, the one posted longest ago
(set ON_EMPTY=skip to stop posting instead of repeating).
"""
import json, os, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "state" / "posted.json"


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8") or "[]")
    return []


def pick(requested="", on_empty="repeat"):
    episodes = sorted(p for p in (ROOT / "episodes").glob("ep*.txt") if re.fullmatch(r"ep\d+", p.stem))
    if requested:
        p = (ROOT / requested).resolve()
        if not p.is_file():
            sys.exit(f"Requested episode not found: {requested}")
        return p
    if not episodes:
        sys.exit("No episodes/ep*.txt files found")
    posted = load_state()
    last_posted = {}
    for i, row in enumerate(posted):
        last_posted[row["episode"]] = i
    for ep in episodes:
        if ep.stem not in last_posted:
            return ep
    if on_empty == "skip":
        return None
    return min(episodes, key=lambda ep: last_posted[ep.stem])


if __name__ == "__main__":
    ep = pick(sys.argv[1] if len(sys.argv) > 1 else "", os.environ.get("ON_EMPTY", "repeat"))
    if ep is None:
        print("episode=")
        print("stem=")
    else:
        print(f"episode={ep.relative_to(ROOT).as_posix()}")
        print(f"stem={ep.stem}")
