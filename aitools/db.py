"""SQLite storage. One file, no server. Every write path is idempotent."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- API fields only. Editorial text lives in `editorial`.
CREATE TABLE IF NOT EXISTS repos (
    github_id        INTEGER PRIMARY KEY,
    full_name        TEXT NOT NULL,
    description      TEXT,
    language         TEXT,
    license_spdx     TEXT,
    stargazers_count INTEGER,          -- NULL = never fetched; never written as 0 on failure
    forks_count      INTEGER,
    pushed_at        TEXT,
    created_at       TEXT,
    archived         INTEGER NOT NULL DEFAULT 0,
    is_fork          INTEGER NOT NULL DEFAULT 0,
    topics           TEXT NOT NULL DEFAULT '[]',
    status           TEXT NOT NULL DEFAULT 'active',   -- active | unavailable | gone
    unavailable_since TEXT,
    last_checked_at  TEXT,             -- last SUCCESSFUL check, UTC ISO-8601
    first_seen_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS name_history (
    github_id  INTEGER NOT NULL,
    full_name  TEXT NOT NULL,
    seen_at    TEXT NOT NULL,
    PRIMARY KEY (github_id, full_name)
);

CREATE TABLE IF NOT EXISTS editorial (
    github_id   INTEGER PRIMARY KEY,
    category    TEXT NOT NULL,
    tags        TEXT NOT NULL DEFAULT '[]',
    summary     TEXT NOT NULL,
    use_case    TEXT NOT NULL,
    setup       TEXT,
    synced_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS exclusions (
    github_id INTEGER PRIMARY KEY,
    full_name TEXT,
    reason    TEXT NOT NULL,
    date      TEXT
);

CREATE TABLE IF NOT EXISTS candidates (
    github_id    INTEGER PRIMARY KEY,
    full_name    TEXT NOT NULL,
    stars        INTEGER,
    description  TEXT,
    topics       TEXT NOT NULL DEFAULT '[]',
    is_fork      INTEGER NOT NULL DEFAULT 0,
    archived     INTEGER NOT NULL DEFAULT 0,
    suggested_category TEXT,
    queries      TEXT NOT NULL DEFAULT '[]',
    first_seen   TEXT NOT NULL,
    last_seen    TEXT NOT NULL,
    last_rechecked TEXT
);

-- One row per repository per UTC day. Repeat runs update the same row.
CREATE TABLE IF NOT EXISTS snapshots (
    github_id  INTEGER NOT NULL,
    day        TEXT NOT NULL,
    stars      INTEGER NOT NULL,
    checked_at TEXT NOT NULL,
    PRIMARY KEY (github_id, day)
);

CREATE TABLE IF NOT EXISTS cycles (
    day          TEXT PRIMARY KEY,
    ids          TEXT NOT NULL,        -- frozen JSON list of IDs for the day
    cursor       INTEGER NOT NULL DEFAULT 0,
    started_at   TEXT NOT NULL,
    completed_at TEXT,
    complete     INTEGER NOT NULL DEFAULT 0,  -- 1 only if every ID succeeded or was confirmed gone
    ok_count     INTEGER NOT NULL DEFAULT 0,
    fail_count   INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS retry_queue (
    day        TEXT NOT NULL,
    github_id  INTEGER NOT NULL,
    attempts   INTEGER NOT NULL DEFAULT 1,
    last_error TEXT,
    PRIMARY KEY (day, github_id)
);

CREATE TABLE IF NOT EXISTS rankings (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    computed_at  TEXT NOT NULL,
    cycle_day    TEXT NOT NULL,
    cutoff_stars INTEGER,
    cutoff_id    INTEGER,
    members      TEXT NOT NULL,    -- JSON list of IDs, rank order
    watchlist    TEXT NOT NULL     -- JSON list of IDs, rank order
);

CREATE TABLE IF NOT EXISTS runs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    kind          TEXT NOT NULL,
    started_at    TEXT NOT NULL,
    finished_at   TEXT,
    ok            INTEGER,
    processed     INTEGER NOT NULL DEFAULT 0,
    failures      INTEGER NOT NULL DEFAULT 0,
    api_remaining INTEGER,
    message       TEXT
);

CREATE TABLE IF NOT EXISTS discovery_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_at      TEXT NOT NULL,
    query       TEXT NOT NULL,
    date_window TEXT NOT NULL,
    total_count INTEGER,
    fetched     INTEGER,
    incomplete  INTEGER NOT NULL DEFAULT 0,
    note        TEXT
);

CREATE TABLE IF NOT EXISTS state (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def get_state(conn, key, default=None):
    row = conn.execute("SELECT value FROM state WHERE key = ?", (key,)).fetchone()
    return json.loads(row["value"]) if row else default


def set_state(conn, key, value):
    conn.execute(
        "INSERT INTO state(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, json.dumps(value)),
    )
