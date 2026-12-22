"""Top-N membership and weekly growth."""
from __future__ import annotations

import json
from datetime import date, timedelta

from .db import iso, set_state, utcnow


def eligible(conn, day: str) -> list[tuple[int, int]]:
    """Reviewed, not excluded, active, not archived, with a fresh count from `day`.
    Returns (github_id, stars) sorted by stars desc, then GitHub ID asc (stable tie-break)."""
    rows = conn.execute(
        """SELECT e.github_id, s.stars FROM editorial e
           JOIN repos r USING(github_id)
           JOIN snapshots s ON s.github_id = e.github_id AND s.day = ?
           WHERE e.github_id NOT IN (SELECT github_id FROM exclusions)
             AND r.status = 'active' AND r.archived = 0
           ORDER BY s.stars DESC, e.github_id ASC""",
        (day,)).fetchall()
    return [(r[0], r[1]) for r in rows]


def rebuild(conn, cfg: dict, day: str, force: bool = False) -> dict | None:
    """Rebuild membership after a refresh cycle. Keeps the previous list if the cycle was incomplete."""
    cycle = conn.execute("SELECT * FROM cycles WHERE day=?", (day,)).fetchone()
    if not force and (cycle is None or not cycle["complete"]):
        set_state(conn, "last_rank_skip", {"day": day, "reason": "cycle incomplete", "at": iso(utcnow())})
        conn.commit()
        return None
    cap, wl = cfg["site"]["cap"], cfg["site"]["watchlist_size"]
    ranked = eligible(conn, day)
    members, watch = ranked[:cap], ranked[cap:cap + wl]
    cutoff = members[-1] if members else (None, None)
    conn.execute(
        "INSERT INTO rankings(computed_at, cycle_day, cutoff_stars, cutoff_id, members, watchlist) VALUES(?,?,?,?,?,?)",
        (iso(utcnow()), day, cutoff[1], cutoff[0], json.dumps([m[0] for m in members]), json.dumps([w[0] for w in watch])))
    set_state(conn, "last_successful_ranking", {"day": day, "at": iso(utcnow()), "cutoff_stars": cutoff[1],
                                                "count": len(members)})
    conn.commit()
    return {"members": len(members), "watchlist": len(watch), "cutoff_stars": cutoff[1], "cutoff_id": cutoff[0]}


def latest_ranking(conn):
    return conn.execute("SELECT * FROM rankings ORDER BY id DESC LIMIT 1").fetchone()


def weekly_growth(conn, github_id: int, day: str) -> int | None:
    """Stars on `day` minus stars exactly seven calendar days earlier. None if either is missing.
    Negative values are kept."""
    then = (date.fromisoformat(day) - timedelta(days=7)).isoformat()
    rows = dict(conn.execute("SELECT day, stars FROM snapshots WHERE github_id=? AND day IN (?, ?)",
                             (github_id, day, then)).fetchall())
    if day not in rows or then not in rows:
        return None
    return rows[day] - rows[then]


def prune_snapshots(conn, keep_days: int = 400) -> int:
    """History is kept for at least 90 days; we default to over a year."""
    cutoff = (utcnow().date() - timedelta(days=max(keep_days, 90))).isoformat()
    n = conn.execute("DELETE FROM snapshots WHERE day < ?", (cutoff,)).rowcount
    conn.commit()
    return n
