"""Static, crawlable pages for search engines.

The interactive site is a single page with #/ routes, which Google does not index well.
This module writes plain HTML next to it from the same catalog.json: one page per project and
per category, a directory index, sitemap.xml and robots.txt. Real content, real titles, no tricks:
each page says what the tool is, links to the interactive version and to GitHub."""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

e = html.escape


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _short(text: str, n: int) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


def _page(base: str, path: str, title: str, desc: str, body: str, jsonld: dict | None = None) -> str:
    ld = f'<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>' if jsonld else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(desc)}">
<link rel="canonical" href="{base}/{path}">
<meta property="og:type" content="website">
<meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:url" content="{base}/{path}">
<meta name="twitter:card" content="summary">
<script>try{{var t=localStorage.getItem("theme");if(t)document.documentElement.setAttribute("data-theme",t)}}catch(e){{}}</script>
<link rel="stylesheet" href="{'../' if '/' in path else ''}styles.css?v=9">
{ld}
</head>
<body>
<header class="site-head"><div class="wrap head-row">
  <a class="wordmark" href="{base}/#/">AI Tools<span> on GitHub</span></a>
  <nav class="site-nav" aria-label="Main">
    <a href="{base}/#/finder">Finder</a><a href="{base}/#/tools">All tools</a><a href="{base}/#/tools?sort=growth">Trending</a>
    <a href="{base}/directory.html">Directory</a><a href="{base}/#/about">About</a>
  </nav></div></header>
<main class="wrap">
{body}
</main>
<footer class="site-foot"><div class="wrap foot-row"><p>Star counts from the GitHub REST API. Summaries are written for this site. Rankings are never paid for.</p>
<p><a href="{base}/#/about">Corrections and privacy</a></p></div></footer>
<!-- Cloudflare Web Analytics --><script type='module' src='https://static.cloudflareinsights.com/beacon.min.js' data-cf-beacon='{{"token": "08b4386debcd4ad18ac3b1c59b9b98f2"}}'></script><!-- End Cloudflare Web Analytics -->
</body>
</html>
"""


def build(data: dict, out: Path, base: str) -> int:
    base = base.rstrip("/")
    cats = {c["slug"]: c for c in data["categories"]}
    by_id = {p["id"]: p for p in data["projects"]}
    live = [p for p in data["projects"] if not p["archived"] and not p["unavailable"]]
    (out / "tools").mkdir(parents=True, exist_ok=True)
    (out / "category").mkdir(parents=True, exist_ok=True)
    for old in list((out / "tools").glob("*.html")) + list((out / "category").glob("*.html")):
        old.unlink()  # a project that left the list must not keep a stale page
    urls = [f"{base}/", f"{base}/directory.html"]
    day = (data.get("generated_at") or "")[:10]

    def fmt(n):
        return f"{n:,}" if n is not None else "unavailable"

    for p in live:
        c = cats[p["category"]]
        path = f"tools/{slug(p['name'])}.html"
        urls.append(f"{base}/{path}")
        sim = [by_id[i] for i in p["similar"] if i in by_id and not by_id[i]["archived"]]
        lic = p["license"] if p["license"] and p["license"] != "NOASSERTION" else "not stated"
        title = f"{p['name']}: {_short(p['summary'], 48)} | AI Tools"
        desc = _short(f"{p['summary']} {p['use_case']}", 155)
        interactive = f"{base}/#/project/{p['id']}/{p['name']}"
        body = f"""<p class="crumbs"><a href="{base}/category/{c['slug']}.html">{e(c['name'])}</a></p>
<article class="project">
<header><h1>{e(p['name'])}</h1>
<p class="lede">{e(p['summary'])}</p>
<a class="btn primary" href="{e(p['url'])}" rel="noopener">Open {e(p['name'])} on GitHub</a>
<a class="btn quiet" href="{interactive}">See charts and compare</a></header>
<div class="project-body"><section class="usecase">
<h2>Use it to</h2><p>{e(p['use_case'])}</p>
{f"<h2>Before you start</h2><p>{e(p['setup'])}</p>" if p.get('setup') else ""}
<h2>Tags</h2><ul class="tags">{''.join(f'<li><a href="{base}/#/tools?q={e(t)}">{e(t)}</a></li>' for t in p['tags'])}</ul>
</section>
<section class="metrics"><h2>On GitHub</h2><dl class="kv">
<div><dt>Stars</dt><dd>{fmt(p['stars'])}</dd></div>
<div><dt>Stars gained, last 7 days</dt><dd>{fmt(p['growth7']) if p['growth7'] is not None else 'Insufficient history'}</dd></div>
<div><dt>Rank by stars</dt><dd>{p['rank'] or 'Not ranked'}</dd></div>
<div><dt>Primary language</dt><dd>{e(p['language'] or 'Unknown')}</dd></div>
<div><dt>Reported license</dt><dd>{e(lic)}</dd></div>
<div><dt>Last code push</dt><dd>{e((p['pushed_at'] or '')[:10])}</dd></div>
</dl></section></div>
{f'<section class="block"><h2>Similar tools</h2><ul class="similar">' + ''.join(f'<li><a href="{base}/tools/{slug(s["name"])}.html">{e(s["name"])}</a><span>{e(s["summary"])}</span></li>' for s in sim) + '</ul></section>' if sim else ''}
</article>"""
        ld = {"@context": "https://schema.org", "@type": "SoftwareSourceCode", "name": p["name"],
              "description": p["summary"], "codeRepository": p["url"], "url": f"{base}/{path}",
              "programmingLanguage": p["language"] or None, "dateModified": (p["pushed_at"] or "")[:10] or None}
        ld = {k: v for k, v in ld.items() if v}
        (out / path).write_text(_page(base, path, title, desc, body, ld))

    for c in data["categories"]:
        items = sorted([p for p in live if p["category"] == c["slug"]], key=lambda p: (-(p["stars"] or 0), p["id"]))
        path = f"category/{c['slug']}.html"
        urls.append(f"{base}/{path}")
        rows = "".join(f'<li><a href="{base}/tools/{slug(p["name"])}.html">{e(p["name"])}</a><span>{e(p["summary"])} ({fmt(p["stars"])} stars)</span></li>' for p in items)
        body = f"""<h1>{e(c['name'])}</h1><p class="lede">For when you need to: {e(c['task'].lower())}.</p>
<h2>How to choose</h2><p>{e(c['guide'])}</p>
<h2>{len(items)} tools, most starred first</h2><ul class="similar">{rows}</ul>
<p><a class="btn quiet" href="{base}/#/category/{c['slug']}">Filter and sort this category</a></p>"""
        (out / path).write_text(_page(base, path, f"{c['name']}: {len(items)} open-source AI tools on GitHub",
                                      _short(f"{c['task']}. {c['guide']}", 155), body))

    sections = "".join(
        f'<h2><a href="{base}/category/{c["slug"]}.html">{e(c["name"])}</a></h2><ul class="similar">'
        + "".join(f'<li><a href="{base}/tools/{slug(p["name"])}.html">{e(p["name"])}</a><span>{e(p["summary"])}</span></li>'
                  for p in sorted([x for x in live if x["category"] == c["slug"]], key=lambda x: (-(x["stars"] or 0), x["id"])))
        + "</ul>" for c in data["categories"])
    (out / "directory.html").write_text(_page(
        base, "directory.html", f"{data['site']['title']}: full directory",
        "Every reviewed open-source AI project on GitHub, grouped by task and ranked by stars.",
        f"<h1>Directory</h1><p class=\"lede\">Every reviewed project, grouped by task. For filters, charts and comparison use the <a href=\"{base}/#/tools\">interactive directory</a>.</p>{sections}"))

    sm = "".join(f"<url><loc>{u}</loc>{f'<lastmod>{day}</lastmod>' if day else ''}</url>" for u in urls)
    (out / "sitemap.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{sm}</urlset>\n')
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {base}/sitemap.xml\n")
    return len(urls)
