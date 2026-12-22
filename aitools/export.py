"""Write the public dataset the website reads. The site never calls GitHub."""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from .db import get_state, iso, utcnow
from . import seo
from .ranking import latest_ranking, weekly_growth


def _similar(p, pool, k=4):
    tags = set(p["tags"])
    scored = []
    for q in pool:
        if q["id"] == p["id"]:
            continue
        s = (3 if q["category"] == p["category"] else 0) + len(tags & set(q["tags"]))
        if s >= 3:
            scored.append((-s, q["archived"], -(q["stars"] or 0), q["id"]))
    return [x[3] for x in sorted(scored)[:k]]


def build(conn, cfg: dict) -> dict:
    rk = latest_ranking(conn)
    members = json.loads(rk["members"]) if rk else []
    rank_of = {gid: i + 1 for i, gid in enumerate(members)}
    growth_day = rk["cycle_day"] if rk else None
    rows = conn.execute(
        """SELECT r.*, e.category, e.tags, e.summary, e.use_case, e.setup
           FROM editorial e JOIN repos r USING(github_id)
           WHERE e.github_id NOT IN (SELECT github_id FROM exclusions) AND r.status != 'gone'
           ORDER BY r.github_id""").fetchall()
    hist = {}
    for gid, day, st in conn.execute(
            "SELECT github_id, day, stars FROM snapshots WHERE day >= date((SELECT MAX(day) FROM snapshots), '-60 day') ORDER BY day"):
        hist.setdefault(gid, []).append([day, st])
    def daily(gid):
        if not growth_day:
            return None
        d = dict(hist.get(gid, []))
        prev = (date.fromisoformat(growth_day) - timedelta(days=1)).isoformat()
        return d[growth_day] - d[prev] if growth_day in d and prev in d else None

    projects = []
    for r in rows:
        stars = r["stargazers_count"]
        projects.append({
            "id": r["github_id"],
            "name": r["full_name"],
            "url": f"https://github.com/{r['full_name']}",
            "category": r["category"],
            "tags": json.loads(r["tags"]),
            "summary": r["summary"],
            "use_case": r["use_case"],
            "setup": r["setup"],
            "language": r["language"],
            "license": r["license_spdx"],
            "pushed_at": r["pushed_at"],
            "created_at": r["created_at"],
            "stars": stars,
            "forks": r["forks_count"],
            "growth7": weekly_growth(conn, r["github_id"], growth_day) if growth_day else None,
            "growth1": daily(r["github_id"]),
            "archived": bool(r["archived"]),
            "fork": bool(r["is_fork"]),
            "unavailable": r["status"] == "unavailable",
            "rank": rank_of.get(r["github_id"]),
            "history": hist.get(r["github_id"], []),
            "checked_at": r["last_checked_at"],
        })
    for p in projects:
        p["similar"] = _similar(p, projects)

    first_day = conn.execute("SELECT MIN(day) FROM snapshots").fetchone()[0]
    days = conn.execute("SELECT COUNT(DISTINCT day) FROM snapshots").fetchone()[0]
    last_refresh = conn.execute(
        "SELECT MAX(last_checked_at) FROM repos WHERE github_id IN (SELECT github_id FROM editorial)").fetchone()[0]
    counts = {}
    for p in projects:
        if not p["archived"]:
            counts[p["category"]] = counts.get(p["category"], 0) + 1
    ranked = len(members)
    full = ranked >= cfg["site"]["cap"]
    return {
        "generated_at": iso(utcnow()),
        "site": {
            "title": cfg["site"]["title_full"] if full else "AI Tools on GitHub",
            "subtitle": cfg["site"]["subtitle_full"] if full else
                f"{ranked} reviewed projects ranked by stars. Public beta — the list grows to 1,000 as we review more. Updated daily.",
            "beta": not full,
            "page_size": cfg["site"]["page_size"],
            "stale_after_hours": cfg["site"]["stale_after_hours"],
            "repo_url": cfg["site"]["repo_url"],
            "contact_email": cfg["site"]["contact_email"],
            "credit": cfg["site"]["maintainer_credit"],
        },
        "refresh": {
            "last_successful_refresh": last_refresh,
            "last_ranking": rk["computed_at"] if rk else None,
            "ranking_day": growth_day,
            "cutoff_stars": rk["cutoff_stars"] if rk else None,
            "history_started": first_day,
            "history_days": days,
            "daily_available_from": (date.fromisoformat(first_day) + timedelta(days=1)).isoformat() if first_day else None,
            "growth_available_from": (date.fromisoformat(first_day) + timedelta(days=7)).isoformat() if first_day else None,
            "last_cycle": get_state(conn, "last_cycle"),
        },
        "categories": [
            {"slug": c["slug"], "name": c["name"], "task": c["task"], "guide": c["guide"].strip(),
             "count": counts.get(c["slug"], 0)}
            for c in cfg["category"]
        ],
        "projects": projects,
    }


def write(conn, cfg: dict, out: Path) -> dict:
    data = build(conn, cfg)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    tmp.replace(out)  # atomic: the site never reads a half-written file
    if cfg["site"].get("site_url"):
        seo.build(data, out.parent.parent, cfg["site"]["site_url"])  # crawlable pages, sitemap, robots
    return data
