"""Find new candidate repositories with GitHub Search.

GitHub Search returns at most 1,000 results per query, so each query is run
over creation-date windows. A window with more than 1,000 matches is split in
half until it fits; a single day that still overflows is logged as incomplete.
Candidates go to the review queue, never directly to the site.
"""
from __future__ import annotations

import json
import time
from datetime import date, timedelta

from .db import get_state, iso, set_state, utcnow
from .github import GitHubClient, RateLimited, Transient

SEARCH_CAP = 1000

KEYWORDS = {
    "local-models": ["inference", "llama", "gguf", "local-llm", "quantiz", "serving", "llm-inference"],
    "agents": ["agent", "workflow", "automation", "mcp", "multi-agent", "orchestration"],
    "search-retrieval": ["rag", "retrieval", "vector", "embedding", "semantic-search", "search"],
    "coding": ["coding", "code-generation", "copilot", "developer-tools", "codegen", "ide"],
    "chat": ["chat", "chatgpt", "webui", "llm-ui", "assistant"],
    "image-video": ["diffusion", "image", "video", "stable-diffusion", "upscal", "segmentation"],
    "speech-audio": ["speech", "tts", "asr", "whisper", "audio", "voice", "text-to-speech"],
    "model-dev": ["fine-tun", "training", "evaluation", "benchmark", "lora", "mlops", "llmops"],
}


def suggest_category(topics: list[str], description: str | None) -> str | None:
    text = " ".join(topics) + " " + (description or "").lower()
    scores = {c: sum(text.count(k) for k in ks) for c, ks in KEYWORDS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] else None


def split_window(a: date, b: date) -> tuple[tuple[date, date], tuple[date, date]]:
    mid = a + (b - a) // 2
    return (a, mid), (mid + timedelta(days=1), b)


def search_window(conn, client: GitHubClient, query: str, a: date, b: date, min_stars: int,
                  sleep=time.sleep, spacing: float = 2.5) -> int:
    q = f"{query} stars:>={min_stars} created:{a.isoformat()}..{b.isoformat()}"
    first = client.search_repos(q, page=1)
    sleep(spacing)
    total = first.get("total_count", 0)
    if total > SEARCH_CAP and a < b:
        left, right = split_window(a, b)
        return (search_window(conn, client, query, *left, min_stars, sleep, spacing)
                + search_window(conn, client, query, *right, min_stars, sleep, spacing))
    items = list(first.get("items", []))
    page = 2
    while len(items) < min(total, SEARCH_CAP) and page <= 10:
        body = client.search_repos(q, page=page)
        sleep(spacing)
        if not body.get("items"):
            break
        items += body["items"]
        page += 1
    incomplete = total > SEARCH_CAP or bool(first.get("incomplete_results")) or len(items) < min(total, SEARCH_CAP)
    conn.execute(
        "INSERT INTO discovery_log(run_at, query, date_window, total_count, fetched, incomplete, note) VALUES(?,?,?,?,?,?,?)",
        (iso(utcnow()), query, f"{a}..{b}", total, len(items), int(incomplete),
         "single-day window exceeds 1,000 results; raise min_stars or narrow the query" if total > SEARCH_CAP else None))
    for it in items:
        add_candidate(conn, it, query)
    conn.commit()
    return len(items)


def add_candidate(conn, item: dict, query: str) -> None:
    gid = item["id"]
    if conn.execute("SELECT 1 FROM editorial WHERE github_id=? UNION SELECT 1 FROM exclusions WHERE github_id=?",
                    (gid, gid)).fetchone():
        return
    now = iso(utcnow())
    topics = item.get("topics") or []
    existing = conn.execute("SELECT queries FROM candidates WHERE github_id=?", (gid,)).fetchone()
    queries = sorted(set((json.loads(existing["queries"]) if existing else []) + [query]))
    conn.execute(
        """INSERT INTO candidates(github_id, full_name, stars, description, topics, is_fork, archived,
               suggested_category, queries, first_seen, last_seen)
           VALUES(?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(github_id) DO UPDATE SET full_name=excluded.full_name, stars=excluded.stars,
               description=excluded.description, topics=excluded.topics, archived=excluded.archived,
               queries=excluded.queries, last_seen=excluded.last_seen""",
        (gid, item["full_name"], item.get("stargazers_count"), item.get("description"), json.dumps(topics),
         int(bool(item.get("fork"))), int(bool(item.get("archived"))),
         suggest_category(topics, item.get("description")), json.dumps(queries), now, now))


def run(conn, client: GitHubClient, cfg: dict, mode: str = "daily", today: date | None = None, sleep=time.sleep) -> dict:
    """mode='daily': recent window + one rotating slice of older history.
    mode='backfill': the whole history, once."""
    d = cfg["discovery"]
    today = today or utcnow().date()
    start = date.fromisoformat(d["backfill_start"])
    recent_from = today - timedelta(days=d["recent_days"])
    windows = []
    if mode == "backfill":
        windows.append((start, today))
    else:
        windows.append((recent_from, today))
        # Rotation: split older history into `rotation_days` slices and visit one per day.
        span = (recent_from - start).days
        n = d["rotation_days"]
        idx = get_state(conn, "discovery_rotation", 0) % n
        a = start + timedelta(days=span * idx // n)
        b = start + timedelta(days=span * (idx + 1) // n - 1) if idx < n - 1 else recent_from - timedelta(days=1)
        windows.append((a, b))
        set_state(conn, "discovery_rotation", idx + 1)
    found, errors = 0, []
    for query in d["queries"]:
        for a, b in windows:
            try:
                found += search_window(conn, client, query, a, b, d["min_stars"], sleep)
            except RateLimited as e:
                errors.append(f"rate limited during {query!r}; stopping")
                conn.execute("INSERT INTO discovery_log(run_at, query, date_window, incomplete, note) VALUES(?,?,?,1,?)",
                             (iso(utcnow()), query, f"{a}..{b}", "rate limited"))
                conn.commit()
                return {"found": found, "errors": errors}
            except Transient as e:
                errors.append(f"{query!r} {a}..{b}: {e}")
                conn.execute("INSERT INTO discovery_log(run_at, query, date_window, incomplete, note) VALUES(?,?,?,1,?)",
                             (iso(utcnow()), query, f"{a}..{b}", str(e)[:200]))
                conn.commit()
    return {"found": found, "errors": errors}
