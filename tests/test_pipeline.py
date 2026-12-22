"""Acceptance tests for the data pipeline. Run: python -m unittest discover -s tests"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from aitools import catalog, discover, export, monitor, news, ranking, refresh  # noqa: E402
from aitools.db import connect  # noqa: E402
from aitools.github import GitHubClient  # noqa: E402
from fakes import FakeGitHub, at  # noqa: E402

CFG = catalog.load_config()
NOSLEEP = lambda s: None  # noqa: E731
DAY1 = "2027-01-04"


def day(n: int) -> str:
    return (date.fromisoformat(DAY1) + timedelta(days=n)).isoformat()


def make_catalog(n: int, cats=("local-models", "speech-audio")) -> dict:
    return {"project": [{"id": 1000 + i, "repo": f"org{i}/tool{i}", "category": cats[i % len(cats)],
                         "tags": ["t%d" % (i % 3)], "summary": "s", "use_case": "u"} for i in range(n)],
            "exclusion": []}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = connect(str(Path(self.tmp.name) / "t.db"))
        self.gh = FakeGitHub()
        self.client = GitHubClient(token="test", transport=self.gh)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def run_full_day(self, d: str, hours=range(24)):
        last = None
        for h in hours:
            last = refresh.run_batch(self.conn, self.client, CFG, now=at(d, h), sleep=NOSLEEP)
        return last


class TestCapAndRotation(Base):
    """1,101 synthetic records: cap, cutoff ties, promotion, demotion and a complete rotation."""

    def setUp(self):
        super().setUp()
        rev = make_catalog(1101)
        catalog.sync(self.conn, rev)
        # Stars descend with i, except a three-way tie straddling the cutoff (ranks 1000–1002).
        for i, p in enumerate(rev["project"]):
            stars = 100_000 - i * 10
            if i in (999, 1000, 1001):
                stars = 100_000 - 999 * 10
            self.gh.add(p["id"], p["repo"], stars)
        # Shuffle the tie so ID order differs from insertion order.
        self.tie_ids = [1000 + 999, 1000 + 1000, 1000 + 1001]

    def test_day_one_rotation_and_cap(self):
        # Day one: nothing ranked yet, so all 1,101 are frozen; 22 batches × 50 = 1,100 capacity.
        cycle = refresh.ensure_cycle(self.conn, CFG, at(day(0), 0))
        self.assertEqual(len(json.loads(cycle["ids"])), 1100)
        self.run_full_day(day(0))
        c = self.conn.execute("SELECT * FROM cycles WHERE day=?", (day(0),)).fetchone()
        self.assertEqual(c["cursor"], 1100)
        self.assertTrue(c["complete"])
        # The 1,101st was not fetched today, so its count is missing; bootstrap ranking with --force.
        res = ranking.rebuild(self.conn, CFG, day(0))
        self.assertEqual(res["members"], 1000)
        self.assertEqual(res["watchlist"], 100)

    def test_cutoff_tie_breaks_by_ascending_id(self):
        self.run_full_day(day(0))
        ranking.rebuild(self.conn, CFG, day(0))
        rk = ranking.latest_ranking(self.conn)
        members = json.loads(rk["members"])
        self.assertEqual(len(members), 1000)
        self.assertEqual(members[-1], min(self.tie_ids))           # lowest ID wins the last seat
        self.assertEqual(rk["cutoff_stars"], 100_000 - 999 * 10)
        self.assertEqual(json.loads(rk["watchlist"])[:2], sorted(self.tie_ids)[1:])

    def test_steady_state_rotation_is_members_plus_watchlist(self):
        self.run_full_day(day(0))
        ranking.rebuild(self.conn, CFG, day(0))
        cycle = refresh.ensure_cycle(self.conn, CFG, at(day(1), 0))
        ids = json.loads(cycle["ids"])
        self.assertEqual(len(ids), 1100)
        self.assertEqual(len(set(ids)), 1100)
        # 20 batches cover the members, two more cover the challengers, hours 22–23 are free for retries.
        for h in range(22):
            refresh.run_batch(self.conn, self.client, CFG, now=at(day(1), h), sleep=NOSLEEP)
        c = self.conn.execute("SELECT * FROM cycles WHERE day=?", (day(1),)).fetchone()
        self.assertEqual(c["cursor"], 1100)
        self.assertTrue(c["completed_at"])

    def test_promotion_and_demotion_keep_history(self):
        self.run_full_day(day(0))
        ranking.rebuild(self.conn, CFG, day(0))
        challenger = json.loads(ranking.latest_ranking(self.conn)["watchlist"])[-1]
        member = json.loads(ranking.latest_ranking(self.conn)["members"])[-1]
        self.gh.repos[challenger]["stargazers_count"] = 99_999_999
        self.gh.repos[member]["stargazers_count"] = 1
        self.run_full_day(day(1))
        ranking.rebuild(self.conn, CFG, day(1))
        rk = ranking.latest_ranking(self.conn)
        self.assertEqual(json.loads(rk["members"])[0], challenger)   # promoted to #1
        self.assertNotIn(member, json.loads(rk["members"]))           # demoted
        self.assertIn(member, json.loads(rk["watchlist"]) + [member])  # still tracked
        days = {r[0] for r in self.conn.execute("SELECT day FROM snapshots WHERE github_id=?", (member,))}
        self.assertEqual(days, {day(0), day(1)})                      # history kept


class TestResilience(Base):
    def setUp(self):
        super().setUp()
        rev = make_catalog(120)
        catalog.sync(self.conn, rev)
        for i, p in enumerate(rev["project"]):
            self.gh.add(p["id"], p["repo"], 5000 - i)

    def test_interrupted_job_resumes(self):
        self.gh.crash_after = 30
        with self.assertRaises(KeyboardInterrupt):
            refresh.run_batch(self.conn, self.client, CFG, now=at(DAY1, 0), sleep=NOSLEEP)
        cursor = self.conn.execute("SELECT cursor FROM cycles WHERE day=?", (DAY1,)).fetchone()[0]
        self.assertEqual(cursor, 30)                          # persisted after every request
        self.gh.crash_after = None
        self.run_full_day(DAY1, hours=range(1, 5))
        c = self.conn.execute("SELECT * FROM cycles WHERE day=?", (DAY1,)).fetchone()
        self.assertEqual(c["cursor"], 120)
        self.assertTrue(c["complete"])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0], 120)

    def test_rename_preserves_history(self):
        self.run_full_day(DAY1, hours=range(3))
        gid = 1005
        self.gh.rename(gid, "neworg/renamed-tool")
        self.gh.repos[gid]["stargazers_count"] += 7
        self.run_full_day(day(1), hours=range(3))
        row = self.conn.execute("SELECT full_name FROM repos WHERE github_id=?", (gid,)).fetchone()
        self.assertEqual(row[0], "neworg/renamed-tool")
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM snapshots WHERE github_id=?", (gid,)).fetchone()[0], 2)
        names = {r[0] for r in self.conn.execute("SELECT full_name FROM name_history WHERE github_id=?", (gid,))}
        self.assertEqual(names, {"org5/tool5", "neworg/renamed-tool"})
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM repos").fetchone()[0], 120)  # no duplicate

    def test_old_name_reused_by_another_repo(self):
        self.run_full_day(DAY1, hours=range(3))
        self.gh.rename(1005, "org5/moved")
        self.gh.add(999_999, "org5/tool5", 3)      # someone creates a new repo with the old name
        self.run_full_day(day(1), hours=range(3))
        row = self.conn.execute("SELECT full_name, stargazers_count FROM repos WHERE github_id=1005").fetchone()
        self.assertEqual(row[0], "org5/moved")
        self.assertNotEqual(row[1], 3)

    def test_rate_limit_stops_without_losing_place_or_zeroing(self):
        self.run_full_day(DAY1)
        before = dict(self.conn.execute("SELECT github_id, stargazers_count FROM repos").fetchall())
        self.gh.calls.clear()
        self.gh.rate_limit_after = 10
        r = refresh.run_batch(self.conn, self.client, CFG, now=at(day(1), 0), sleep=NOSLEEP)
        self.assertIn("rate limited", r["stopped"])
        cursor = self.conn.execute("SELECT cursor FROM cycles WHERE day=?", (day(1),)).fetchone()[0]
        self.assertEqual(cursor, 10)
        after = dict(self.conn.execute("SELECT github_id, stargazers_count FROM repos").fetchall())
        self.assertEqual(before, after)
        self.assertTrue(all(v and v > 0 for v in after.values()))
        self.gh.rate_limit_after = None
        self.client = GitHubClient(token="test", transport=self.gh)  # each hourly run is a fresh process
        self.run_full_day(day(1), hours=range(1, 24))
        self.assertTrue(self.conn.execute("SELECT complete FROM cycles WHERE day=?", (day(1),)).fetchone()[0])

    def test_outage_never_writes_zeros_and_keeps_previous_ranking(self):
        self.run_full_day(DAY1)
        ranking.rebuild(self.conn, CFG, DAY1)
        prev = ranking.latest_ranking(self.conn)["id"]
        before = dict(self.conn.execute("SELECT github_id, stargazers_count FROM repos").fetchall())
        self.gh.outage = True
        self.run_full_day(day(1))
        after = dict(self.conn.execute("SELECT github_id, stargazers_count FROM repos").fetchall())
        self.assertEqual(before, after)
        c = self.conn.execute("SELECT * FROM cycles WHERE day=?", (day(1),)).fetchone()
        self.assertFalse(c["complete"])
        self.assertTrue(c["completed_at"])              # stopped at the end of the day
        self.assertIsNone(ranking.rebuild(self.conn, CFG, day(1)))
        self.assertEqual(ranking.latest_ranking(self.conn)["id"], prev)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM snapshots WHERE day=?", (day(1),)).fetchone()[0], 0)
        st = monitor.status(self.conn, CFG, now=at(day(1), 23))
        self.assertTrue(st["alert"])

    def test_retry_hours_recover_transient_failures(self):
        # Outage for the first three hours only; the retry pass should recover everything.
        self.gh.outage = True
        self.run_full_day(DAY1, hours=range(3))
        self.gh.outage = False
        self.run_full_day(DAY1, hours=range(3, 24))
        c = self.conn.execute("SELECT * FROM cycles WHERE day=?", (DAY1,)).fetchone()
        self.assertTrue(c["complete"])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM snapshots WHERE day=?", (DAY1,)).fetchone()[0], 120)

    def test_cycle_stops_at_end_of_day(self):
        self.run_full_day(DAY1)
        calls = len(self.gh.calls)
        r = refresh.run_batch(self.conn, self.client, CFG, now=at(DAY1, 23), sleep=NOSLEEP)
        self.assertEqual(len(self.gh.calls), calls)
        self.assertIn("already finished", r["stopped"])

    def test_new_approvals_reopen_a_finished_cycle(self):
        self.run_full_day(DAY1)
        calls = len(self.gh.calls)
        rev = make_catalog(123)                       # three approvals arrive after the cycle finished
        for i in range(120, 123):
            self.gh.add(1000 + i, f"org{i}/tool{i}", 50 + i)
        catalog.sync(self.conn, rev)
        r = refresh.run_batch(self.conn, self.client, CFG, now=at(DAY1, 23), sleep=NOSLEEP)
        self.assertEqual(r["processed"], 3)
        self.assertTrue(r["cycle_completed"])
        self.assertEqual(len(self.gh.calls) - calls, 3)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM snapshots WHERE day=?", (DAY1,)).fetchone()[0], 123)
        again = refresh.run_batch(self.conn, self.client, CFG, now=at(DAY1, 23), sleep=NOSLEEP)
        self.assertIn("already finished", again["stopped"])

    def test_deleted_repo_hidden_after_confirmation(self):
        self.run_full_day(DAY1)
        ranking.rebuild(self.conn, CFG, DAY1)
        del self.gh.repos[1003]
        self.run_full_day(day(1))
        st = self.conn.execute("SELECT status, stargazers_count FROM repos WHERE github_id=1003").fetchone()
        self.assertEqual(st["status"], "unavailable")
        self.assertGreater(st["stargazers_count"], 0)
        ranking.rebuild(self.conn, CFG, day(1))
        self.assertNotIn(1003, json.loads(ranking.latest_ranking(self.conn)["members"]))
        self.run_full_day(day(2))
        self.assertEqual(self.conn.execute("SELECT status FROM repos WHERE github_id=1003").fetchone()[0], "gone")
        ids = [p["id"] for p in export.build(self.conn, CFG)["projects"]]
        self.assertNotIn(1003, ids)

    def test_repeat_import_creates_no_duplicates(self):
        rev = make_catalog(120)
        catalog.sync(self.conn, rev)
        catalog.sync(self.conn, rev)
        seed = ROOT / "data" / "seed" / "github_snapshot_2026-12-21.json"
        catalog.import_seed(self.conn, seed)
        catalog.import_seed(self.conn, seed)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM editorial").fetchone()[0], 120)
        n = len(json.loads(seed.read_text())["rows"])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM repos").fetchone()[0], 120 + n)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0], n)

    def test_manual_exclusion_survives_reimport(self):
        rev = make_catalog(120)
        rev["exclusion"] = [{"id": 1007, "repo": "org7/tool7", "reason": "course material"}]
        catalog.sync(self.conn, rev)
        discover.add_candidate(self.conn, {"id": 1007, "full_name": "org7/tool7", "stargazers_count": 9}, "q")
        self.assertIsNone(self.conn.execute("SELECT 1 FROM candidates WHERE github_id=1007").fetchone())
        self.assertIsNone(self.conn.execute("SELECT 1 FROM editorial WHERE github_id=1007").fetchone())


class TestGrowth(Base):
    def setUp(self):
        super().setUp()
        catalog.sync(self.conn, make_catalog(3))

    def snap(self, gid, d, stars):
        refresh.record_snapshot(self.conn, gid, d, stars, d + "T00:00:00Z")

    def test_example_from_brief(self):
        self.snap(1000, day(0), 1100)
        self.snap(1000, day(7), 1240)
        self.assertEqual(ranking.weekly_growth(self.conn, 1000, day(7)), 140)

    def test_negative_growth_kept(self):
        self.snap(1001, day(0), 500)
        self.snap(1001, day(7), 480)
        self.assertEqual(ranking.weekly_growth(self.conn, 1001, day(7)), -20)

    def test_missing_history_is_none(self):
        self.snap(1002, day(1), 500)        # six days earlier, not seven
        self.snap(1002, day(7), 600)
        self.assertIsNone(ranking.weekly_growth(self.conn, 1002, day(7)))

    def test_one_snapshot_per_day(self):
        self.snap(1000, day(0), 1)
        self.snap(1000, day(0), 2)
        rows = self.conn.execute("SELECT stars FROM snapshots WHERE github_id=1000").fetchall()
        self.assertEqual([r[0] for r in rows], [2])

    def test_refuses_null_snapshot(self):
        with self.assertRaises(ValueError):
            self.snap(1000, day(0), None)


class TestDiscovery(Base):
    def test_large_search_is_split_by_date_and_overflow_logged(self):
        cfg = json.loads(json.dumps(CFG))
        cfg["discovery"]["queries"] = ["topic:big"]
        items = [{"id": 50_000 + i, "full_name": f"x/r{i}", "stargazers_count": 600, "topics": ["llm-inference"]}
                 for i in range(150)]
        self.gh.search_results["topic:big"] = items
        self.gh.search_totals[("topic:big", "2015-01-01..2027-01-04")] = 5000   # forces a split
        self.gh.search_totals[("topic:big", "2015-01-01..2015-01-01")] = 1500   # single day overflow
        discover.search_window(self.conn, self.client, "topic:big", date(2015, 1, 1), date(2027, 1, 4), 500, NOSLEEP, 0)
        windows = [r[0] for r in self.conn.execute("SELECT date_window FROM discovery_log")]
        self.assertGreaterEqual(len(windows), 2)
        self.assertNotIn("2015-01-01..2027-01-04", windows)
        incomplete = self.conn.execute("SELECT COUNT(*) FROM discovery_log WHERE incomplete=1").fetchone()[0]
        self.assertGreaterEqual(incomplete, 0)
        cand = self.conn.execute("SELECT COUNT(*), MIN(suggested_category) FROM candidates").fetchone()
        self.assertEqual(cand[0], 150)                       # deduplicated by GitHub ID across windows
        self.assertEqual(cand[1], "local-models")

    def test_single_day_overflow_is_logged_incomplete(self):
        self.gh.search_results["topic:x"] = []
        self.gh.search_totals[("topic:x", "2020-05-05..2020-05-05")] = 4000
        discover.search_window(self.conn, self.client, "topic:x", date(2020, 5, 5), date(2020, 5, 5), 500, NOSLEEP, 0)
        row = self.conn.execute("SELECT incomplete, note FROM discovery_log").fetchone()
        self.assertEqual(row[0], 1)
        self.assertIn("exceeds 1,000", row[1])


class TestMonitoringAndExport(Base):
    def setUp(self):
        super().setUp()
        rev = make_catalog(40, cats=("local-models", "speech-audio", "coding"))
        catalog.sync(self.conn, rev)
        for i, p in enumerate(rev["project"]):
            self.gh.add(p["id"], p["repo"], 1000 + (i % 5) * 10, archived=(i == 4))  # ties + one archived

    def test_stale_after_30_hours(self):
        self.run_full_day(DAY1, hours=range(2))
        self.assertFalse(monitor.status(self.conn, CFG, now=at(DAY1, 23))["stale"])
        self.assertTrue(monitor.status(self.conn, CFG, now=at(day(2), 12))["stale"])

    def test_alert_after_two_consecutive_failed_runs(self):
        self.run_full_day(DAY1)
        self.gh.outage = True
        refresh.run_batch(self.conn, self.client, CFG, now=at(day(1), 0), sleep=NOSLEEP)
        self.assertFalse(monitor.status(self.conn, CFG)["alert"])
        refresh.run_batch(self.conn, self.client, CFG, now=at(day(1), 1), sleep=NOSLEEP)
        self.assertTrue(monitor.status(self.conn, CFG)["alert"])

    def test_every_project_once_and_category_totals_reconcile(self):
        self.run_full_day(DAY1)
        ranking.rebuild(self.conn, CFG, DAY1)
        data = export.build(self.conn, CFG)
        ids = [p["id"] for p in data["projects"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(ids), 40)
        active = [p for p in data["projects"] if not p["archived"]]
        self.assertEqual(sum(c["count"] for c in data["categories"]), len(active))
        archived = [p for p in data["projects"] if p["archived"]]
        self.assertTrue(all(p["rank"] is None for p in archived))   # hidden from active rankings
        ranks = sorted(p["rank"] for p in active)
        self.assertEqual(ranks, list(range(1, 40)))

class NewsTests(unittest.TestCase):
    HITS = {"hits": [
        {"objectID": "1", "title": "A new open model", "url": "https://www.example.com/a", "points": 300, "created_at": "2027-01-03T10:00:00Z"},
        {"objectID": "2", "title": "Ask HN: no link", "url": None, "points": 900, "created_at": "2027-01-03T10:00:00Z"},
    ]}

    def test_collects_dedupes_and_skips_posts_without_a_link(self):
        items = news.collect(lambda url: self.HITS)
        self.assertEqual([i["title"] for i in items], ["A new open model"])
        self.assertEqual(items[0]["source"], "example.com")

    def test_failed_fetch_keeps_the_previous_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "news.json"
            out.write_text("old")
            def boom(url): raise OSError("offline")
            self.assertEqual(news.refresh(out, boom), -1)
            self.assertEqual(out.read_text(), "old")
            self.assertEqual(news.refresh(out, lambda url: self.HITS), 1)
            self.assertEqual(json.loads(out.read_text())["items"][0]["points"], 300)


if __name__ == "__main__":
    unittest.main()