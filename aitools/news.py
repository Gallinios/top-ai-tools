"""AI news: headlines about AI that people are discussing on Hacker News.

Fetched by the pipeline once a day (never by visitors' browsers), written to site/data/news.json.
We store only a headline, its link, the source site, points and date, and link back to the original.
A failed fetch leaves the previous file in place: stale news is better than a broken page."""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

QUERIES = ["LLM", "OpenAI", "Anthropic Claude", "open source AI model", "AI agents", "Gemini", "machine learning"]
API = "https://hn.algolia.com/api/v1/search_by_date"
MIN_POINTS = 60


def _get(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "ai-tools-directory"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def collect(fetch=_get, now: datetime | None = None, limit: int = 20) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    since = int((now - timedelta(days=7)).timestamp())
    seen: dict[str, dict] = {}
    for q in QUERIES:
        params = urllib.parse.urlencode({
            "query": q, "tags": "story", "hitsPerPage": 30,
            "numericFilters": f"points>={MIN_POINTS},created_at_i>={since}"})
        for h in fetch(f"{API}?{params}").get("hits", []):
            url = h.get("url")
            if not url or not h.get("title"):
                continue  # discussion-only posts have no article to link to
            seen[h["objectID"]] = {
                "title": " ".join(h["title"].split())[:200], "url": url,
                "source": urllib.parse.urlparse(url).netloc.removeprefix("www."),
                "points": h.get("points") or 0, "date": (h.get("created_at") or "")[:10],
                "discussion": f"https://news.ycombinator.com/item?id={h['objectID']}"}
    return sorted(seen.values(), key=lambda x: (-x["points"], x["title"]))[:limit]


def refresh(out: Path, fetch=_get, now: datetime | None = None) -> int:
    try:
        items = collect(fetch, now)
    except Exception:  # network or API trouble: keep what we have
        return -1
    if not items:
        return 0
    now = now or datetime.now(timezone.utc)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps({"generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "source": "Hacker News",
                               "items": items}, ensure_ascii=False, separators=(",", ":")))
    tmp.replace(out)
    return len(items)
