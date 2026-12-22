"""Weekly editorial workflow: a review queue of new candidates and a sample audit of published entries."""
from __future__ import annotations

import json
import random
from pathlib import Path

from .db import iso, utcnow
from .ranking import latest_ranking


def queue(conn, out: Path, limit: int = 60) -> int:
    """Write a Markdown review queue. Candidates above the current cutoff come first.
    Each entry carries a TOML stub to paste into reviewed.toml (approve) or [[exclusion]] (exclude)."""
    rk = latest_ranking(conn)
    cutoff = rk["cutoff_stars"] if rk and rk["cutoff_stars"] is not None else 0
    full = rk is not None and len(json.loads(rk["members"])) >= 1000
    rows = conn.execute(
        """SELECT * FROM candidates
           WHERE github_id NOT IN (SELECT github_id FROM editorial)
             AND github_id NOT IN (SELECT github_id FROM exclusions)
           ORDER BY (CASE WHEN stars >= ? THEN 0 ELSE 1 END), stars DESC, github_id ASC LIMIT ?""",
        (cutoff if full else 0, limit)).fetchall()
    lines = [f"# Review queue — generated {iso(utcnow())}", "",
             f"Current cutoff: {cutoff if full else 'none (catalog below cap)'} stars. "
             "Candidates above the cutoff are listed first.", "",
             "For each entry: check that it is a runnable tool (not a list, course, paper-only repo, "
             "weights-only repo, empty demo or duplicate fork), write an original summary, then paste the "
             "stub into `reviewed.toml`. To exclude, paste the exclusion stub with a reason.", ""]
    for r in rows:
        flags = [f for f, on in (("FORK", r["is_fork"]), ("ARCHIVED", r["archived"])) if on]
        lines += [
            f"## {r['full_name']} — {r['stars']:,} stars {' '.join('`'+f+'`' for f in flags)}",
            f"https://github.com/{r['full_name']}  ",
            f"GitHub description: {r['description'] or '(none)'}  ",
            f"Topics: {', '.join(json.loads(r['topics'])) or '(none)'}  ",
            f"Found by: {', '.join(json.loads(r['queries']))}", "",
            "```toml", "[[project]]", f"id = {r['github_id']}", f'repo = "{r["full_name"]}"',
            f'category = "{r["suggested_category"] or "TODO"}"', 'tags = []',
            'summary = "TODO: original one-sentence summary"', 'use_case = "TODO: one concrete use case"',
            "", "# or", "[[exclusion]]", f"id = {r['github_id']}", f'repo = "{r["full_name"]}"',
            'reason = "TODO"', f'date = "{utcnow().date()}"', "```", ""]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines))
    return len(rows)


def audit_sample(conn, out_dir: Path, n: int = 10) -> Path:
    """Sample published entries for a weekly relevance check. Seeded by ISO week so reruns match."""
    year, week, _ = utcnow().isocalendar()
    ids = [r[0] for r in conn.execute(
        "SELECT github_id FROM editorial WHERE github_id NOT IN (SELECT github_id FROM exclusions) ORDER BY github_id")]
    rng = random.Random(f"{year}-W{week}")
    pick = rng.sample(ids, min(n, len(ids)))
    path = out_dir / f"{year}-W{week:02d}.md"
    lines = [f"# Editorial audit {year}-W{week:02d}", "",
             "For each entry: is it still relevant and correctly categorised? Is the summary still accurate? "
             "Record any correction and the change made.", "",
             "| Project | Category | Still relevant? | Correction made |", "| --- | --- | --- | --- |"]
    for gid in pick:
        r = conn.execute("SELECT r.full_name, e.category FROM repos r JOIN editorial e USING(github_id) WHERE github_id=?",
                         (gid,)).fetchone()
        lines.append(f"| [{r['full_name']}](https://github.com/{r['full_name']}) | {r['category']} |  |  |")
    out_dir.mkdir(parents=True, exist_ok=True)
    if not path.exists():  # never overwrite a filled-in audit
        path.write_text("\n".join(lines) + "\n")
    return path
