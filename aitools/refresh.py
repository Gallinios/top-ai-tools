"""Daily refresh cycle, processed in hourly batches.

* At the first run of a UTC day the list of IDs is frozen (members, then
  watchlist challengers, then reviewed projects due a weekly recheck).
* Each hourly run processes the next `batch_size` IDs and persists the cursor
  after every request, so a crash or restart resumes exactly where it stopped.
* Temporary failures go to a retry queue. Counts are never overwritten on
  failure, so a failed request cannot turn into a zero.
* Hours 22–23 UTC are reserved for retries. The cycle stops at the end of the day.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta

from .db import get_state, iso, set_state, utcnow
from .github import GitHubClient, NotFound, RateLimited, Transient, repo_fields


# ---------------------------------------------------------------- storage helpers
def upsert_repo(conn, f: dict, checked_at: str) -> None:
    conn.execute(
        """INSERT INTO repos(github_id, full_name, description, language, license_spdx, stargazers_count,
               forks_count, pushed_at, created_at, archived, is_fork, topics, status, unavailable_since,
               last_checked_at, first_seen_at)
           VALUES(:github_id,:full_name,:description,:language,:license_spdx,:stargazers_count,:forks_count,
               :pushed_at,:created_at,:archived,:is_fork,:topics,'active',NULL,:checked,:checked)
           ON CONFLICT(github_id) DO UPDATE SET
               full_name=excluded.full_name, description=COALESCE(excluded.description, repos.description),
               language=excluded.language, license_spdx=excluded.license_spdx,
               stargazers_count=excluded.stargazers_count, forks_count=excluded.forks_count,
               pushed_at=excluded.pushed_at, created_at=COALESCE(excluded.created_at, repos.created_at),
               archived=excluded.archived, is_fork=excluded.is_fork, topics=excluded.topics,
               status='active', unavailable_since=NULL, last_checked_at=excluded.last_checked_at""",
        {**f, "checked": checked_at},
    )
    conn.execute(
        "INSERT OR IGNORE INTO name_history(github_id, full_name, seen_at) VALUES(?,?,?)",
        (f["github_id"], f["full_name"], checked_at),
    )


def record_snapshot(conn, github_id: int, day: str, stars: int, checked_at: str) -> None:
    if stars is None:
        raise ValueError("refusing to record a snapshot without a star count")
    conn.execute(
        """INSERT INTO snapshots(github_id, day, stars, checked_at) VALUES(?,?,?,?)
           ON CONFLICT(github_id, day) DO UPDATE SET stars=excluded.stars, checked_at=excluded.checked_at""",
        (github_id, day, stars, checked_at),
    )


def mark_unavailable(conn, github_id: int, now: datetime) -> str:
    """First 404 marks a repo unavailable; a 404 on a later day confirms it as gone (hidden)."""
    row = conn.execute("SELECT status, unavailable_since FROM repos WHERE github_id=?", (github_id,)).fetchone()
    today = now.strftime("%Y-%m-%d")
    if row and row["status"] in ("unavailable", "gone") and row["unavailable_since"] and row["unavailable_since"][:10] < today:
        conn.execute("UPDATE repos SET status='gone' WHERE github_id=?", (github_id,))
        return "gone"
    conn.execute(
        "UPDATE repos SET status='unavailable', unavailable_since=COALESCE(unavailable_since, ?) WHERE github_id=?",
        (iso(now), github_id),
    )
    return "unavailable"


# ---------------------------------------------------------------- fetching
def fetch_one(conn, client: GitHubClient, github_id: int, now: datetime) -> str:
    """Refresh one repository. Returns 'ok', 'unavailable' or 'gone'.
    Raises RateLimited / Transient without touching stored counts."""
    row = conn.execute("SELECT full_name FROM repos WHERE github_id=?", (github_id,)).fetchone()
    body = None
    if row:
        try:
            body = client.repo_by_name(row["full_name"])  # follows rename redirects
        except NotFound:
            body = None
        if body is not None and body.get("id") != github_id:
            body = None  # the old name now belongs to a different repository
    if body is None:
        try:
            body = client.repo_by_id(github_id)
        except NotFound:
            return mark_unavailable(conn, github_id, now)
    if body.get("private"):
        conn.execute("UPDATE repos SET status='gone' WHERE github_id=?", (github_id,))
        return "gone"
    if not isinstance(body.get("stargazers_count"), int):
        raise Transient("response missing stargazers_count")
    f = repo_fields(body)
    checked = iso(now)
    upsert_repo(conn, f, checked)
    record_snapshot(conn, github_id, now.strftime("%Y-%m-%d"), f["stargazers_count"], checked)
    return "ok"


# ---------------------------------------------------------------- cycles
def frozen_ids(conn, cfg: dict, now: datetime | None = None) -> list[int]:
    capacity = cfg["refresh"]["batch_size"] * cfg["refresh"]["batch_hours"]
    latest = conn.execute("SELECT members, watchlist FROM rankings ORDER BY id DESC LIMIT 1").fetchone()
    ordered = []
    if latest:
        ordered = json.loads(latest["members"]) + json.loads(latest["watchlist"])
    published = [r["github_id"] for r in conn.execute(
        """SELECT e.github_id, r.last_checked_at FROM editorial e JOIN repos r USING(github_id)
           WHERE r.status != 'gone' AND e.github_id NOT IN (SELECT github_id FROM exclusions)
           ORDER BY r.last_checked_at IS NOT NULL, r.last_checked_at, e.github_id""")]
    in_list = set(ordered)
    ordered = [i for i in ordered if i in set(published)]  # drop excluded / gone members
    week_ago = iso((now or utcnow()) - timedelta(days=7))
    checked = {r["github_id"]: r["last_checked_at"] for r in conn.execute("SELECT github_id, last_checked_at FROM repos")}
    unavailable = {r[0] for r in conn.execute("SELECT github_id FROM repos WHERE status='unavailable'")}
    for gid in published:
        if len(ordered) >= capacity:
            break
        if gid in in_list:
            continue
        # New approvals (never fetched) and unavailable repos (awaiting confirmation)
        # every day; other reviewed projects in weekly batches.
        if not latest or checked.get(gid) is None or checked[gid] < week_ago or gid in unavailable:
            ordered.append(gid)
    return ordered[:capacity]


def ensure_cycle(conn, cfg: dict, now: datetime):
    day = now.strftime("%Y-%m-%d")
    # Stop any earlier unfinished cycle: each cycle ends with its day.
    conn.execute(
        "UPDATE cycles SET completed_at=?, complete=0 WHERE day < ? AND completed_at IS NULL", (iso(now), day))
    row = conn.execute("SELECT * FROM cycles WHERE day=?", (day,)).fetchone()
    if row is None:
        ids = frozen_ids(conn, cfg, now)
        conn.execute("INSERT INTO cycles(day, ids, cursor, started_at) VALUES(?,?,0,?)", (day, json.dumps(ids), iso(now)))
        conn.commit()
        row = conn.execute("SELECT * FROM cycles WHERE day=?", (day,)).fetchone()
    return row


def _reopen_for_new_approvals(conn, cfg, cycle):
    """Projects approved after today's cycle froze its ID list would wait until tomorrow.
    If a finished cycle has never-fetched approvals, append them and reopen it, so they
    are fetched and published in the next run instead."""
    ids = json.loads(cycle["ids"])
    known = set(ids)
    fresh = [r["github_id"] for r in conn.execute(
        """SELECT e.github_id FROM editorial e LEFT JOIN repos r USING(github_id)
           WHERE (r.github_id IS NULL OR (r.last_checked_at IS NULL AND r.status != 'gone'))
             AND e.github_id NOT IN (SELECT github_id FROM exclusions)
           ORDER BY e.github_id""") if r["github_id"] not in known]
    room = cfg["refresh"]["batch_size"] * cfg["refresh"]["batch_hours"] - len(ids)
    fresh = fresh[:max(room, 0)]
    if not fresh:
        return cycle
    conn.execute("UPDATE cycles SET ids=?, completed_at=NULL, complete=0 WHERE day=?",
                 (json.dumps(ids + fresh), cycle["day"]))
    conn.commit()
    return conn.execute("SELECT * FROM cycles WHERE day=?", (cycle["day"],)).fetchone()


def run_batch(conn, client: GitHubClient, cfg: dict, now: datetime | None = None, sleep=time.sleep) -> dict:
    """Process one hourly batch. Safe to call repeatedly and after crashes."""
    now = now or utcnow()
    rc = cfg["refresh"]
    cycle = ensure_cycle(conn, cfg, now)
    day = cycle["day"]
    run_id = conn.execute("INSERT INTO runs(kind, started_at) VALUES('refresh', ?)", (iso(now),)).lastrowid
    conn.commit()
    result = {"day": day, "processed": 0, "ok": 0, "failed": 0, "stopped": None, "cycle_completed": False}

    if cycle["completed_at"]:
        cycle = _reopen_for_new_approvals(conn, cfg, cycle)
    if cycle["completed_at"]:
        result["stopped"] = "cycle already finished for today"
        _finish_run(conn, run_id, client, result, ok=bool(cycle["complete"]))
        return result

    ids = json.loads(cycle["ids"])
    cursor = cycle["cursor"]
    rate_limited = False

    def attempt(gid: int) -> bool:
        """Returns False when the batch must stop (rate limit)."""
        nonlocal rate_limited
        try:
            outcome = fetch_one(conn, client, gid, now)
            # 'unavailable' and 'gone' are real answers from GitHub, not failures: the
            # project leaves the ranking and is rechecked tomorrow (see frozen_ids).
            conn.execute("DELETE FROM retry_queue WHERE day=? AND github_id=?", (day, gid))
            result["ok"] += 1
            if outcome != "ok":
                result.setdefault(outcome, 0)
                result[outcome] += 1
            return True
        except RateLimited as e:
            rate_limited = True
            result["stopped"] = f"rate limited until {e.reset_at}"
            return False
        except Transient as e:
            _queue_retry(conn, day, gid, str(e))
            result["failed"] += 1
            return True

    # Main pass ------------------------------------------------------------
    while cursor < len(ids) and result["processed"] < rc["batch_size"]:
        if not client.budget_ok(rc["min_remaining_budget"]):
            result["stopped"] = f"API budget low ({client.remaining} left)"
            break
        if not attempt(ids[cursor]):
            break  # cursor not advanced: this ID is retried first next hour
        cursor += 1
        result["processed"] += 1
        conn.execute("UPDATE cycles SET cursor=? WHERE day=?", (cursor, day))
        conn.commit()
        sleep(rc["spacing_seconds"])

    # Retry pass: only after the main pass is done ---------------------------
    if cursor >= len(ids) and not rate_limited and not result["stopped"]:
        pending = conn.execute(
            "SELECT github_id FROM retry_queue WHERE day=? AND attempts < ? ORDER BY attempts, github_id",
            (day, rc["max_attempts"])).fetchall()
        for r in pending:
            if result["processed"] >= rc["batch_size"] or not client.budget_ok(rc["min_remaining_budget"]):
                break
            conn.execute("UPDATE retry_queue SET attempts = attempts + 1 WHERE day=? AND github_id=?", (day, r["github_id"]))
            if not attempt(r["github_id"]):
                break
            result["processed"] += 1
            conn.commit()
            sleep(rc["spacing_seconds"])

    # Completion -------------------------------------------------------------
    left = conn.execute("SELECT COUNT(*) FROM retry_queue WHERE day=?", (day,)).fetchone()[0]
    retryable = conn.execute("SELECT COUNT(*) FROM retry_queue WHERE day=? AND attempts < ?",
                             (day, rc["max_attempts"])).fetchone()[0]
    last_hour = now.hour >= rc["batch_hours"] + rc["retry_hours"] - 1
    ok_count = conn.execute("SELECT COUNT(*) FROM snapshots WHERE day=? AND github_id IN (SELECT value FROM json_each(?))",
                            (day, json.dumps(ids))).fetchone()[0]
    if cursor >= len(ids) and (left == 0 or retryable == 0 or last_hour):
        complete = 1 if left == 0 else 0
        conn.execute("UPDATE cycles SET completed_at=?, complete=?, ok_count=?, fail_count=? WHERE day=?",
                     (iso(now), complete, ok_count, left, day))
        result["cycle_completed"] = True
        result["cycle_complete"] = bool(complete)
        set_state(conn, "last_cycle", {"day": day, "complete": bool(complete), "failed": left, "at": iso(now)})
    else:
        conn.execute("UPDATE cycles SET ok_count=?, fail_count=? WHERE day=?", (ok_count, left, day))
    conn.commit()

    # A run is healthy if it refreshed something, or had nothing left to do with no
    # unresolved failures. Runs that only fail, or sit idle on a broken cycle, count
    # towards the two-consecutive-failures alert.
    ran_ok = result["ok"] > 0 or (result["processed"] == 0 and left == 0 and not rate_limited)
    _finish_run(conn, run_id, client, result, ok=ran_ok)
    return result


def _queue_retry(conn, day, gid, err, attempts=1):
    conn.execute(
        """INSERT INTO retry_queue(day, github_id, attempts, last_error) VALUES(?,?,?,?)
           ON CONFLICT(day, github_id) DO UPDATE SET last_error=excluded.last_error""",
        (day, gid, attempts, err[:300]))


def _finish_run(conn, run_id, client, result, ok):
    conn.execute(
        "UPDATE runs SET finished_at=?, ok=?, processed=?, failures=?, api_remaining=?, message=? WHERE id=?",
        (iso(utcnow()), 1 if ok else 0, result["processed"], result["failed"], client.remaining,
         result.get("stopped"), run_id))
    conn.commit()
