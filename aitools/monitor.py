"""Run health: staleness, consecutive failures and API budget."""
from __future__ import annotations

from datetime import datetime, timedelta

from .db import get_state, utcnow


def status(conn, cfg: dict, now: datetime | None = None) -> dict:
    now = now or utcnow()
    runs = conn.execute("SELECT * FROM runs WHERE kind='refresh' AND finished_at IS NOT NULL ORDER BY id DESC LIMIT 10").fetchall()
    consecutive = 0
    for r in runs:
        if r["ok"]:
            break
        consecutive += 1
    last_ok = conn.execute(
        "SELECT MAX(last_checked_at) FROM repos WHERE github_id IN (SELECT github_id FROM editorial)").fetchone()[0]
    stale = True
    if last_ok:
        last = datetime.fromisoformat(last_ok.replace("Z", "+00:00"))
        stale = now - last > timedelta(hours=cfg["site"]["stale_after_hours"])
    cycle = conn.execute("SELECT * FROM cycles ORDER BY day DESC LIMIT 1").fetchone()
    return {
        "now": now.isoformat(),
        "last_successful_check": last_ok,
        "stale": stale,
        "consecutive_failed_runs": consecutive,
        "alert": consecutive >= 2,
        "api_remaining": runs[0]["api_remaining"] if runs else None,
        "recent_runs": [dict(started=r["started_at"], ok=bool(r["ok"]), processed=r["processed"],
                             failures=r["failures"], message=r["message"]) for r in runs[:5]],
        "cycle": dict(day=cycle["day"], cursor=cycle["cursor"], total=len(__import__("json").loads(cycle["ids"])),
                      complete=bool(cycle["complete"]), finished=cycle["completed_at"]) if cycle else None,
        "last_ranking": get_state(conn, "last_successful_ranking"),
        "last_rank_skip": get_state(conn, "last_rank_skip"),
    }
