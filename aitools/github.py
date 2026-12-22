"""Minimal GitHub REST client. Standard library only.

Errors are classified so callers never confuse a failure with real data:
  NotFound     – 404/410: repository deleted, made private, or name reused
  RateLimited  – primary or secondary rate limit; carries the reset time
  Transient    – network errors, 5xx, anything worth retrying later
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

API = "https://api.github.com"


class GitHubError(Exception):
    pass


class NotFound(GitHubError):
    pass


class Transient(GitHubError):
    pass


class RateLimited(GitHubError):
    def __init__(self, reset_at: float | None, msg: str = "rate limited"):
        super().__init__(msg)
        self.reset_at = reset_at


@dataclass
class Response:
    status: int
    headers: dict
    body: dict | list


def urllib_transport(method: str, url: str, headers: dict) -> Response:
    """Default transport. Follows redirects (GitHub uses 301 for renamed repos)."""
    req = urllib.request.Request(url, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return Response(r.status, {k.lower(): v for k, v in r.headers.items()}, json.loads(r.read() or b"null"))
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read() or b"null")
        except ValueError:
            body = None
        return Response(e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, body)
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
        raise Transient(f"network: {e}") from e


@dataclass
class GitHubClient:
    token: str | None = None
    transport: callable = urllib_transport
    remaining: int | None = None
    reset_at: float | None = None
    calls: int = 0
    _headers: dict = field(default_factory=dict)

    @classmethod
    def from_env(cls) -> "GitHubClient":
        return cls(token=os.environ.get("GITHUB_TOKEN") or None)

    def _request(self, path: str) -> Response:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "top-ai-tools-directory",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        self.calls += 1
        r = self.transport("GET", API + path, headers)
        if "x-ratelimit-remaining" in r.headers:
            self.remaining = int(r.headers["x-ratelimit-remaining"])
        if "x-ratelimit-reset" in r.headers:
            self.reset_at = float(r.headers["x-ratelimit-reset"])
        if r.status == 200:
            return r
        if r.status in (404, 410):
            raise NotFound(f"{r.status} {path}")
        if r.status in (403, 429):
            msg = (r.body or {}).get("message", "") if isinstance(r.body, dict) else ""
            if r.status == 429 or self.remaining == 0 or "rate limit" in msg.lower() or "retry-after" in r.headers:
                reset = self.reset_at
                if "retry-after" in r.headers:
                    reset = time.time() + float(r.headers["retry-after"])
                raise RateLimited(reset, f"{r.status} {msg}".strip())
            # 403 for other reasons (e.g. DMCA/blocked repo) — treat as unavailable, not as zero.
            raise NotFound(f"403 {msg}")
        if r.status == 451:
            raise NotFound("451 unavailable for legal reasons")
        raise Transient(f"HTTP {r.status} {path}")

    # --- endpoints -------------------------------------------------------
    def repo_by_name(self, full_name: str) -> dict:
        return self._request("/repos/" + urllib.parse.quote(full_name, safe="/")).body

    def repo_by_id(self, github_id: int) -> dict:
        return self._request(f"/repositories/{int(github_id)}").body

    def search_repos(self, q: str, page: int = 1, per_page: int = 100) -> dict:
        qs = urllib.parse.urlencode({"q": q, "per_page": per_page, "page": page, "sort": "stars", "order": "desc"})
        return self._request("/search/repositories?" + qs).body

    def budget_ok(self, minimum: int) -> bool:
        if self.remaining is None or self.remaining >= minimum:
            return True
        if self.reset_at and time.time() >= self.reset_at:
            self.remaining = None  # the window has reset; the next response will tell us the new budget
            return True
        return False


def repo_fields(body: dict) -> dict:
    """Map the REST repository object onto our columns."""
    lic = body.get("license") or None
    return {
        "github_id": body["id"],
        "full_name": body["full_name"],
        "description": body.get("description"),
        "language": body.get("language"),
        "license_spdx": lic.get("spdx_id") if lic else None,
        "stargazers_count": body["stargazers_count"],
        "forks_count": body.get("forks_count"),
        "pushed_at": body.get("pushed_at"),
        "created_at": body.get("created_at"),
        "archived": 1 if body.get("archived") else 0,
        "is_fork": 1 if body.get("fork") else 0,
        "topics": json.dumps(body.get("topics") or []),
        "private": bool(body.get("private")),
    }
