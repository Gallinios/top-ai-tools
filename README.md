# Top AI Tools on GitHub

A public directory that answers two questions: which AI tools can help me with a specific task, and which ones are gaining attention this week.

* **Static website**: plain HTML, CSS and JavaScript, with no build step. It reads one JSON file and never calls GitHub, so it works during a GitHub outage.
* **Data pipeline**: Python standard library plus SQLite. It refreshes star counts in hourly batches, keeps one snapshot per repository per UTC day, and rebuilds the ranking after each complete cycle.
* **Editorial layer**: a version-controlled `catalog/reviewed.toml`. Nothing reaches the site without a human-written summary.

Current state: a public beta with **110 reviewed projects** across all 8 categories. 104 are ranked; 6 are archived and kept for reference only. 3 more are excluded, with the reason recorded. The star counts are real, taken from the GitHub REST API on 21 Dec 2026 at 11:35 UTC.

## Architecture

```
                 ┌──────────────── GitHub Actions (free for public repos) ────────────────┐
                 │                                                                        │
 GitHub REST ───►│  refresh.yml  (hourly)   python -m aitools hourly                      │
 API             │     freeze day's IDs → 50 per hour → snapshots → rank → export         │
                 │  weekly.yml   (daily/weekly) discover → review queue PR → audit sample │
                 │                                │                                       │
                 │                    data/aitools.db  ◄──►  orphan `data` branch         │
                 └────────────────────────────────┼───────────────────────────────────────┘
                                                  │ site/data/catalog.json
 catalog/reviewed.toml ── sync ──► editorial      ▼
 (human review, in Git)                       GitHub Pages ──► visitors (static, cached)
```

| Path | What it is |
| --- | --- |
| `catalog/reviewed.toml` | Published projects keyed by GitHub ID, with summaries, use cases, setup notes and tags. Exclusions and their reasons. |
| `catalog/config.toml` | Categories and their guides, cap and watchlist sizes, refresh timing, discovery searches. |
| `aitools/` | Pipeline: `github.py` (client), `refresh.py` (cycle), `ranking.py`, `discover.py`, `review.py`, `export.py`, `monitor.py`, `cli.py`. |
| `site/` | The website. `lib.js` holds the pure filter, sort and URL logic and is unit-tested. |
| `data/seed/` | Day-one snapshot used to bootstrap the database. |
| `tests/` | Python acceptance tests and Node tests for the site logic. |
| `docs/RECOVERY.md` | What to do when something breaks. |

## Quick start

```bash
python -m aitools sync                                     # load reviewed.toml
python -m aitools import-seed data/seed/github_snapshot_2026-12-21.json
python -m aitools rank --day 2026-12-21 --force            # day-one bootstrap
python -m aitools export                                   # → site/data/catalog.json
python -m http.server -d site 8000                         # open http://localhost:8000
```

Python 3.11 or later; no packages to install. Optional: `cp .env.example .env` and set `GITHUB_TOKEN`.

| Command | Purpose |
| --- | --- |
| `python -m aitools hourly` | One refresh batch. Ranks and exports when the day's cycle completes. |
| `python -m aitools discover [--backfill]` | Search GitHub for new candidates, which go to the review queue. |
| `python -m aitools review-queue` / `audit` | Weekly review queue and a 10-entry sample audit. |
| `python -m aitools status` / `check` | Run health. `check` exits with code 2 after two consecutive failed runs. |
| `python -m aitools spotcheck` | Compare 10 stored projects with live GitHub and verify the cutoff and tie order. |
| `python scripts/build_preview.py` | Build simulated-history demo data and a single-file `dist/preview.html`. |

## How the rules in the brief are implemented

**Ranking.** The default is most stars. The alternative is stars gained in seven days: the last completed cycle's count minus the count exactly seven calendar days earlier. Negative values are kept. If either count is missing, the project shows "Insufficient history" and is listed after all ranked projects, without a position number. Either order can be reversed. Filtering happens first, then sorting, then pagination at 25 per page. Ascending GitHub ID breaks ties in both directions. The full state lives in the URL, for example `#/category/local-models?sort=growth&dir=asc&page=2`.

**Membership.** Each day the list is the top 1,000 eligible reviewed projects by fresh star counts, with no category quotas and ties broken by ID. The next 100 form a private watchlist that is refreshed daily. Other reviewed projects are rechecked in weekly batches. If a cycle is incomplete, yesterday's list stays. Each ranking stores its time, cutoff star count and cutoff ID. Weekly growth only reorders the selected set. Until the catalog reaches 1,000, the site shows the real count and a beta subtitle instead of "Top 1,000".

**Refresh cycle.** The day's IDs are frozen at 00:05 UTC. Each hourly run processes the next 50, pausing between requests. Hours 00–21 cover 1,100 IDs (1,000 members and 100 challengers); hours 22–23 are kept for retries. The cursor is saved after every request, so an interrupted job resumes where it stopped. Each repository is fetched by its current owner/name, with GitHub's redirect followed for renames. If the old name now belongs to a different repository, the job falls back to `GET /repositories/{id}`. On a rate limit the batch stops without advancing the cursor. Temporary failures go to a retry queue. Counts are only written from a successful response, and a NULL snapshot is refused, so a failure can never become a zero. A repository that returns 404 is marked unavailable, and hidden once a second check on a later day confirms it.

**Discovery.** 26 topic and keyword searches, each split by creation date whenever a window exceeds GitHub's 1,000-result cap. A single day that still overflows is logged as incomplete. Each day the job scans recent projects plus one seventh of the older date range. Candidates are deduplicated by GitHub ID and never published automatically. The weekly pull request lists candidates above the cutoff first, each with a TOML stub to paste in as approved or excluded.

**Monitoring.** Every run records its start and finish times, success, processed and failed counts, and the remaining API budget. Data older than 30 hours shows a stale warning on every page; the browser computes this, so it appears even if exports stop. After two consecutive failed runs, an alert issue is opened.

## Tests (acceptance checklist)

```bash
python -m unittest discover -s tests      # 24 pipeline tests
node --test tests/site.test.js            # 9 site-logic tests
```

| Checklist item | Covered by |
| --- | --- |
| 1,101 synthetic records: cap, cutoff ties, promotion, demotion, full rotation | `TestCapAndRotation` (4 tests) |
| Interrupted job resumes | `test_interrupted_job_resumes` (simulated process kill mid-batch) |
| Every project appears once; category totals reconcile | `test_every_project_once_and_category_totals_reconcile` |
| Star rankings globally and within a filtered category; ties, pagination, missing history, negative growth | `tests/site.test.js`, `TestGrowth` |
| Repeat import; renames; rate limit; outage; no duplicates, lost history or false zeros | `TestResilience` (9 tests) |
| Stale-data warning using a test fixture | `test_stale_after_30_hours`, `tests/site.test.js` |
| Check ten repositories against GitHub at refresh time | `python -m aitools spotcheck` (needs network) |
| Two unattended successful refreshes | Run after deployment: two green runs of the `refresh` workflow |
| Filtered URL on a phone, keyboard to GitHub | Checked with headless Chrome at 390 px: no horizontal scroll; GitHub link reached in 10 Tab presses |

## Deploying (low-cost)

1. Push this folder to a **public** GitHub repository. Actions minutes are free for public repositories.
2. Settings → Pages → Source: **GitHub Actions**.
3. Set `repo_url`, `contact_email` and `maintainer_credit` in `catalog/config.toml`.
4. Run the `refresh` workflow once by hand. On its first run it bootstraps the database from the seed and creates the `data` branch.
5. Optional: add a custom domain in Pages settings.

### Operating costs

| Item | Cost |
| --- | --- |
| GitHub Pages hosting | Free |
| GitHub Actions: about 6 minutes per hourly run plus daily discovery | Free for public repositories. A private repository would need about 4,500 minutes a month, well over the 2,000-minute free tier. |
| GitHub API | Free. The built-in `GITHUB_TOKEN` allows 1,000 requests per hour per repository; refresh uses about 50. |
| Domain (optional) | Roughly $10–20 a year, depending on the registrar and extension |
| Analytics (optional) | Free if self-hosted, or a paid privacy-first service. Set `window.AITOOLS_ANALYTICS_URL` to receive anonymous events. |

There are no recurring costs unless you add a domain or a hosted analytics service.

## Analytics and the usefulness metric

`app.js` sends five anonymous event types, and only when `window.AITOOLS_ANALYTICS_URL` is set: `pageview` (with the route section only), `search_no_results` (no search text), `github_click`, `guide_view`, and the route of each visit. The main metric is the share of directory visits that lead to a GitHub click (`github_click` ÷ `pageview`), as the brief requires.

## What's left from the four-week plan

* **Hands-on guide tests.** Both guides mark their test sections "Not yet tested" and include the test plan. Run the tests and replace those paragraphs.
* **Five usability tests.** Target: four of five people find a suitable tool within one minute. Record where they get stuck, plus one change you made as a result, for the portfolio video.
* **Grow the catalog.** Run `discover --backfill`, then work through the weekly review pull requests.
* **AdSense.** Ads are deliberately off. Apply only once real traffic exists, use a Google-certified consent platform for the EEA, UK and Switzerland, and update the privacy section first.
* **Real usage results in this README.** Add them after 30 days.

## Credits

Data from the GitHub REST API. Font: Schibsted Grotesk (SIL Open Font License), self-hosted. Summaries and guides were written for this directory.
