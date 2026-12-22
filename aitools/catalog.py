"""Load the version-controlled config and review files and sync them into the database."""
from __future__ import annotations

import json
import tomllib
from pathlib import Path

from .db import iso, utcnow

ROOT = Path(__file__).resolve().parent.parent


def load_config(root: Path = ROOT) -> dict:
    with open(root / "catalog" / "config.toml", "rb") as f:
        return tomllib.load(f)


def load_reviewed(root: Path = ROOT, path: Path | None = None) -> dict:
    with open(path or root / "catalog" / "reviewed.toml", "rb") as f:
        data = tomllib.load(f)
    data.setdefault("project", [])
    data.setdefault("exclusion", [])
    return data


def validate(reviewed: dict, config: dict) -> list[str]:
    """Return a list of problems. Empty list means the file is publishable."""
    problems = []
    slugs = {c["slug"] for c in config["category"]}
    seen = set()
    excluded = {e["id"] for e in reviewed["exclusion"]}
    for p in reviewed["project"]:
        where = f"{p.get('repo', '?')} ({p.get('id')})"
        for key in ("id", "repo", "category", "summary", "use_case"):
            if not p.get(key):
                problems.append(f"{where}: missing {key}")
        if p.get("category") not in slugs:
            problems.append(f"{where}: unknown category {p.get('category')!r}")
        if p.get("id") in seen:
            problems.append(f"{where}: duplicate id")
        if p.get("id") in excluded:
            problems.append(f"{where}: listed as both project and exclusion")
        seen.add(p.get("id"))
    for e in reviewed["exclusion"]:
        if not e.get("reason"):
            problems.append(f"exclusion {e.get('id')}: a reason is required")
    return problems


def sync(conn, reviewed: dict) -> dict:
    """Make the editorial and exclusion tables match the review file exactly."""
    now = iso(utcnow())
    excluded = {e["id"] for e in reviewed["exclusion"]}
    ids = []
    for p in reviewed["project"]:
        if p["id"] in excluded:
            continue
        ids.append(p["id"])
        conn.execute(
            """INSERT INTO editorial(github_id, category, tags, summary, use_case, setup, synced_at)
               VALUES(?,?,?,?,?,?,?)
               ON CONFLICT(github_id) DO UPDATE SET category=excluded.category, tags=excluded.tags,
                 summary=excluded.summary, use_case=excluded.use_case, setup=excluded.setup,
                 synced_at=excluded.synced_at""",
            (p["id"], p["category"], json.dumps(p.get("tags", [])), p["summary"], p["use_case"], p.get("setup"), now),
        )
        # Make sure every reviewed project has a repos row to refresh. Stars stay NULL until fetched.
        conn.execute(
            "INSERT OR IGNORE INTO repos(github_id, full_name, first_seen_at) VALUES(?,?,?)",
            (p["id"], p["repo"], now),
        )
    placeholders = ",".join("?" * len(ids)) or "NULL"
    removed = conn.execute(f"DELETE FROM editorial WHERE github_id NOT IN ({placeholders})", ids).rowcount
    conn.execute("DELETE FROM exclusions")
    for e in reviewed["exclusion"]:
        conn.execute(
            "INSERT INTO exclusions(github_id, full_name, reason, date) VALUES(?,?,?,?)",
            (e["id"], e.get("repo"), e["reason"], e.get("date")),
        )
    # An exclusion also removes a pending candidate so the queue does not resurface it.
    conn.execute("DELETE FROM candidates WHERE github_id IN (SELECT github_id FROM exclusions)")
    conn.commit()
    return {"published": len(ids), "removed": removed, "excluded": len(excluded)}


def import_seed(conn, path: Path) -> int:
    """Import a snapshot file captured outside the pipeline (used for the day-one import)."""
    from .refresh import record_snapshot, upsert_repo

    data = json.loads(Path(path).read_text())
    fields = data["fields"]
    checked = data["fetched_at"]
    n = 0
    for row in data["rows"]:
        r = dict(zip(fields, row))
        upsert_repo(conn, {
            "github_id": r["github_id"], "full_name": r["full_name"], "description": None,
            "language": r["language"], "license_spdx": r["license_spdx"],
            "stargazers_count": r["stargazers_count"], "forks_count": r["forks_count"],
            "pushed_at": r["pushed_at"], "created_at": r["created_date"],
            "archived": int(r["archived"]), "is_fork": int(r["fork"]), "topics": json.dumps(r["topics"]),
            "private": False,
        }, checked)
        record_snapshot(conn, r["github_id"], checked[:10], r["stargazers_count"], checked)
        n += 1
    conn.commit()
    return n
