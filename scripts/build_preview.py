"""Build two things from the current database:

1. site/data/demo.json – the real catalog plus SIMULATED seven-day history, so the weekly
   growth view can be demonstrated before real history exists. Clearly labelled on the site.
2. dist/preview.html  – a single self-contained page (data and scripts inlined) for sharing a
   preview without hosting.

Usage: python scripts/build_preview.py
"""
from __future__ import annotations

import json
import re
import random
import shutil
import sqlite3
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from aitools import catalog, export  # noqa: E402
from aitools.db import connect  # noqa: E402


def build_demo(db_path: Path) -> dict:
    cfg = catalog.load_config()
    with tempfile.TemporaryDirectory() as tmp:
        tmp_db = Path(tmp) / "demo.db"
        src = sqlite3.connect(db_path)
        dst = sqlite3.connect(tmp_db)
        src.backup(dst)
        src.close(); dst.close()
        conn = connect(str(tmp_db))
        rk = conn.execute("SELECT cycle_day FROM rankings ORDER BY id DESC LIMIT 1").fetchone()
        day = rk["cycle_day"]
        week_ago = (date.fromisoformat(day) - timedelta(days=7)).isoformat()
        rng = random.Random(42)
        for gid, stars in conn.execute("SELECT github_id, stars FROM snapshots WHERE day=?", (day,)).fetchall():
            roll = rng.random()
            if roll < 0.06:
                continue                                    # leave gaps: "Insufficient history"
            rate = rng.lognormvariate(-5.6, 1.0)            # typical weekly growth ~0.4%
            delta = int(stars * rate) if roll > 0.1 else -rng.randint(1, 40)   # a few losses
            start = max(0, stars - delta)
            for k in range(0, 7):
                d = (date.fromisoformat(week_ago) + timedelta(days=k)).isoformat()
                v = start + int(delta * k / 7) + (rng.randint(-2, 2) if k else 0)
                conn.execute("INSERT OR REPLACE INTO snapshots(github_id, day, stars, checked_at) VALUES(?,?,?,?)",
                             (gid, d, max(0, v), d + "T12:00:00Z"))
        conn.commit()
        data = export.build(conn, cfg)
        conn.close()
    data["simulated"] = True
    data["refresh"]["history_started"] = week_ago
    data["refresh"]["history_days"] = 8
    return data


def inline_preview(real: dict, demo: dict, out: Path) -> None:
    site = ROOT / "site"
    html = (site / "index.html").read_text()
    css = (site / "styles.css").read_text()
    js = "\n".join((site / f).read_text() for f in ("lib.js", "guides.js"))
    app = (site / "app.js").read_text()
    data = ("window.AITOOLS_DATA=" + json.dumps(real, ensure_ascii=False, separators=(",", ":")) + ";\n"
            "window.AITOOLS_DEMO_DATA=" + json.dumps(demo, ensure_ascii=False, separators=(",", ":")) + ";")
    data = data.replace("</", "<\\/")
    import base64
    font = base64.b64encode((site / "fonts" / "schibsted-grotesk-latin-wght-normal.woff2").read_bytes()).decode()
    css = css.replace('url("fonts/schibsted-grotesk-latin-wght-normal.woff2")', f'url("data:font/woff2;base64,{font}")')
    html = re.sub(r'<link rel="preload"[^>]*>\n', "", html)
    html = html.replace('<link rel="stylesheet" href="styles.css">', f"<style>\n{css}\n</style>")
    html = html.replace('<script src="lib.js"></script>\n<script src="guides.js"></script>\n<script src="app.js"></script>',
                        f"<script>\n{data}\n</script>\n<script>\n{js}\n</script>\n<script>\n{app}\n</script>")
    assert "src=\"app.js\"" not in html
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html)


def main():
    db = ROOT / "data" / "aitools.db"
    real = json.loads((ROOT / "site" / "data" / "catalog.json").read_text())
    demo = build_demo(db)
    (ROOT / "site" / "data" / "demo.json").write_text(json.dumps(demo, ensure_ascii=False, separators=(",", ":")))
    inline_preview(real, demo, ROOT / "dist" / "preview.html")
    print("wrote site/data/demo.json and dist/preview.html")


if __name__ == "__main__":
    main()
