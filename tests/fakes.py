"""A fake GitHub API that behaves like the real one for the endpoints we use."""
from __future__ import annotations

import urllib.parse
from datetime import datetime, timezone

from aitools.github import Response, Transient


class FakeGitHub:
    def __init__(self):
        self.repos: dict[int, dict] = {}          # id -> repository body
        self.redirects: dict[str, int] = {}       # old lowercase name -> id
        self.calls: list[str] = []
        self.remaining = 5000
        self.rate_limit_after: int | None = None  # 403 once this many calls are made
        self.outage = False                       # 503 for every request
        self.crash_after: int | None = None       # raise a non-HTTP exception (simulated kill)
        self.search_results: dict[str, list[dict]] = {}
        self.search_totals: dict[str, int] = {}

    # -- setup helpers ----------------------------------------------------
    def add(self, gid, name, stars, **extra):
        self.repos[gid] = {"id": gid, "full_name": name, "stargazers_count": stars, "forks_count": 0,
                           "language": "Python", "license": {"spdx_id": "MIT"}, "pushed_at": "2026-12-01T00:00:00Z",
                           "created_at": "2024-01-01T00:00:00Z", "archived": False, "fork": False, "topics": [],
                           "private": False, "description": "", **extra}

    def rename(self, gid, new_name):
        self.redirects[self.repos[gid]["full_name"].lower()] = gid
        self.repos[gid]["full_name"] = new_name

    # -- transport --------------------------------------------------------
    def __call__(self, method, url, headers):
        path = url.replace("https://api.github.com", "")
        self.calls.append(path)
        if self.crash_after is not None and len(self.calls) > self.crash_after:
            raise KeyboardInterrupt("simulated process kill")
        if self.outage:
            return Response(503, {}, {"message": "Service unavailable"})
        if self.rate_limit_after is not None and len(self.calls) > self.rate_limit_after:
            return Response(403, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "9999999999"},
                            {"message": "API rate limit exceeded"})
        self.remaining -= 1
        h = {"x-ratelimit-remaining": str(self.remaining), "x-ratelimit-reset": "9999999999"}
        if path.startswith("/repositories/"):
            gid = int(path.split("/")[2])
            return Response(200, h, dict(self.repos[gid])) if gid in self.repos else Response(404, h, {"message": "Not Found"})
        if path.startswith("/repos/"):
            name = urllib.parse.unquote(path[len("/repos/"):]).lower()
            for r in self.repos.values():
                if r["full_name"].lower() == name:
                    return Response(200, h, dict(r))
            if name in self.redirects and self.redirects[name] in self.repos:
                return Response(200, h, dict(self.repos[self.redirects[name]]))  # urllib follows the 301
            return Response(404, h, {"message": "Not Found"})
        if path.startswith("/search/repositories"):
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(path).query)
            q, page = qs["q"][0], int(qs["page"][0])
            window = q.split("created:")[1]
            key = q.split(" stars:")[0]
            total = self.search_totals.get((key, window), len(self.search_results.get(key, [])))
            items = self.search_results.get(key, [])[(page - 1) * 100: page * 100]
            return Response(200, h, {"total_count": total, "incomplete_results": False, "items": items})
        raise Transient("unknown path " + path)


def at(day: str, hour: int) -> datetime:
    return datetime.fromisoformat(f"{day}T{hour:02d}:05:00").replace(tzinfo=timezone.utc)
