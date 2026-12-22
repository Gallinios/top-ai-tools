"""Command-line entry point:  python -m aitools <command>

Typical schedule (see .github/workflows/refresh.yml):
  hourly  : python -m aitools hourly      # one refresh batch; ranks + exports when the cycle finishes
  daily   : python -m aitools discover     # new candidates → review queue
  weekly  : python -m aitools review-queue && python -m aitools audit
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import catalog, discover, export, monitor, news, ranking, refresh, review
from .db import connect, utcnow
from .github import GitHubClient

ROOT = catalog.ROOT
DEFAULT_DB = os.environ.get("AITOOLS_DB", str(ROOT / "data" / "aitools.db"))
SITE_DATA = ROOT / "site" / "data" / "catalog.json"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="aitools")
    ap.add_argument("--db", default=DEFAULT_DB)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate", help="check reviewed.toml")
    sub.add_parser("sync", help="load reviewed.toml into the database")
    s = sub.add_parser("import-seed", help="import a snapshot JSON captured outside the pipeline")
    s.add_argument("path")
    sub.add_parser("hourly", help="run one refresh batch; rank and export when the cycle finishes")
    r = sub.add_parser("rank", help="rebuild membership for a finished cycle")
    r.add_argument("--day")
    r.add_argument("--force", action="store_true", help="rank even if the cycle is incomplete (day-one bootstrap)")
    d = sub.add_parser("discover", help="search GitHub for new candidates")
    d.add_argument("--backfill", action="store_true")
    sub.add_parser("review-queue", help="write catalog/review_queue.md")
    sub.add_parser("audit", help="write this week's 10-entry editorial audit")
    e = sub.add_parser("export", help="write site/data/catalog.json")
    e.add_argument("--out", default=str(SITE_DATA))
    sub.add_parser("status", help="print run health as JSON")
    sub.add_parser("check", help="exit 2 after two consecutive failed runs (for alerting)")
    sc = sub.add_parser("spotcheck", help="compare 10 stored projects with live GitHub and verify the cutoff order")
    sc.add_argument("-n", type=int, default=10)
    args = ap.parse_args(argv)

    Path(args.db).parent.mkdir(parents=True, exist_ok=True)
    conn = connect(args.db)
    cfg = catalog.load_config()

    if args.cmd == "validate":
        problems = catalog.validate(catalog.load_reviewed(), cfg)
        print("\n".join(problems) or "reviewed.toml OK")
        return 1 if problems else 0
    if args.cmd == "sync":
        reviewed = catalog.load_reviewed()
        problems = catalog.validate(reviewed, cfg)
        if problems:
            print("\n".join(problems), file=sys.stderr)
            return 1
        print(json.dumps(catalog.sync(conn, reviewed)))
        return 0
    if args.cmd == "import-seed":
        print(f"imported {catalog.import_seed(conn, Path(args.path))} rows")
        return 0
    if args.cmd == "hourly":
        catalog.sync(conn, catalog.load_reviewed())
        result = refresh.run_batch(conn, GitHubClient.from_env(), cfg)
        if result["cycle_completed"]:
            result["ranking"] = ranking.rebuild(conn, cfg, result["day"])
            export.write(conn, cfg, SITE_DATA)
            result["news"] = news.refresh(SITE_DATA.parent / "news.json")
            result["exported"] = True
        elif os.environ.get("FORCE_EXPORT") or os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":  # a manual run always republishes the site
            export.write(conn, cfg, SITE_DATA)
            result["news"] = news.refresh(SITE_DATA.parent / "news.json")
            result["exported"] = True
        print(json.dumps(result))
        return 0
    if args.cmd == "rank":
        day = args.day or utcnow().strftime("%Y-%m-%d")
        print(json.dumps(ranking.rebuild(conn, cfg, day, force=args.force)))
        return 0
    if args.cmd == "discover":
        print(json.dumps(discover.run(conn, GitHubClient.from_env(), cfg, "backfill" if args.backfill else "daily")))
        return 0
    if args.cmd == "review-queue":
        n = review.queue(conn, ROOT / "catalog" / "review_queue.md")
        print(f"{n} candidates written to catalog/review_queue.md")
        return 0
    if args.cmd == "audit":
        print(review.audit_sample(conn, ROOT / "catalog" / "audits"))
        return 0
    if args.cmd == "export":
        data = export.write(conn, cfg, Path(args.out))
        print(f"exported {len(data['projects'])} projects to {args.out}")
        return 0
    if args.cmd == "status":
        print(json.dumps(monitor.status(conn, cfg), indent=2))
        return 0
    if args.cmd == "check":
        st = monitor.status(conn, cfg)
        print(json.dumps({k: st[k] for k in ("stale", "consecutive_failed_runs", "alert", "last_successful_check")}))
        return 2 if st["alert"] else 0
    if args.cmd == "spotcheck":
        return spotcheck(conn, cfg, args.n)
    return 1


def spotcheck(conn, cfg, n: int) -> int:
    """Acceptance check: live counts vs stored counts, plus cutoff and tie order."""
    import random
    rk = ranking.latest_ranking(conn)
    if not rk:
        print("no ranking yet")
        return 1
    members = json.loads(rk["members"])
    client = GitHubClient.from_env()
    ok = True
    for gid in random.sample(members, min(n, len(members))):
        row = conn.execute("SELECT full_name, stargazers_count, last_checked_at FROM repos WHERE github_id=?", (gid,)).fetchone()
        live = client.repo_by_id(gid)
        diff = live["stargazers_count"] - row["stargazers_count"]
        print(f"{row['full_name']:<45} stored {row['stargazers_count']:>8,} at {row['last_checked_at']}  live {live['stargazers_count']:>8,}  diff {diff:+}")
    stars = dict(conn.execute("SELECT github_id, stars FROM snapshots WHERE day=?", (rk["cycle_day"],)).fetchall())
    seq = [(-(stars[g]), g) for g in members]
    if seq != sorted(seq):
        ok = False
        print("ORDER ERROR: members are not sorted by stars desc, then ID asc")
    print(f"cutoff: {rk['cutoff_stars']:,} stars (ID {rk['cutoff_id']}); order verified: {ok}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
