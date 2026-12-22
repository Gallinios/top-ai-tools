# Recovery guide

The site only reads `site/data/catalog.json`, so it keeps working whatever happens to the pipeline. The worst visible effect of any failure is old numbers plus the "Counts may be out of date" banner after 30 hours.

## First, look

```bash
scripts/ci_state.sh restore         # get the production database locally (needs repo access)
python -m aitools status            # last runs, cycle cursor, staleness, API budget
```

## Common situations

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| Alert issue "Refresh failing" | GitHub outage, expired token, rate limit | Check the failed run log. If GitHub was down, do nothing: the next run resumes from the saved cursor and the two retry hours catch up. If the token expired, replace the `DIRECTORY_GITHUB_TOKEN` secret, or delete it to fall back to the built-in token. |
| Stale banner on the site | No complete cycle for over 30 hours | Run the `refresh` workflow manually (Actions → refresh → Run workflow) a few times, then check `status`. Counts never drop to zero; the old ones stay until fresh ones arrive. |
| Ranking did not change today | The cycle was incomplete, so yesterday's list was kept on purpose | `status` shows `last_rank_skip`. Tomorrow's complete cycle fixes it. To force it once the counts are fresh: `python -m aitools rank --day YYYY-MM-DD --force && python -m aitools export`. |
| A project vanished | Repository deleted or made private (confirmed by two checks on different days) | If it was a mistake on GitHub's side, it reappears at its next successful check. |
| A project shows under a new name | It was renamed on GitHub | Nothing to do: entries are keyed by GitHub ID and history is kept. Optionally update the `repo` hint in `reviewed.toml`. |
| `data` branch lost or corrupted | Accidental force-push | Download the last database from a recent workflow run, or let `ci_state.sh restore` bootstrap from `data/seed/`. Snapshot history since the seed is lost in that case, so weekly growth shows "Insufficient history" for seven days. |
| Wrong entry published | Editorial mistake | Edit `catalog/reviewed.toml` (or add an `[[exclusion]]` with a reason), merge, then run the refresh workflow. |

## Manual run, step by step

```bash
python -m aitools sync          # apply reviewed.toml
python -m aitools hourly        # one batch; ranks and exports when the day's cycle completes
python -m aitools export        # rewrite site/data/catalog.json from the database
scripts/ci_state.sh save "manual fix"
```
