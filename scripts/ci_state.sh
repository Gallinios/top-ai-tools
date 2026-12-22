#!/usr/bin/env bash
# Persist data/aitools.db between workflow runs on an orphan `data` branch.
#   restore : fetch the database (or bootstrap from the seed snapshot on first run)
#   save    : commit it back, amending a single commit so the branch never grows
set -euo pipefail
cmd=${1:?restore|save}
DB=data/aitools.db

if [ "$cmd" = "restore" ]; then
  if git fetch --depth=1 origin data 2>/dev/null; then
    git show origin/data:aitools.db > "$DB"
    echo "restored database from data branch ($(du -h "$DB" | cut -f1))"
  else
    echo "no data branch yet: bootstrapping from the seed snapshot"
    python -m aitools sync
    for f in data/seed/*.json; do python -m aitools import-seed "$f"; done
    python -m aitools rank --force --day "$(python - <<'EOF'
import json,glob; print(json.load(open(sorted(glob.glob("data/seed/*.json"))[-1]))["fetched_at"][:10])
EOF
)"
    python -m aitools export
  fi
  python -m aitools sync >/dev/null
  exit 0
fi

if [ "$cmd" = "save" ]; then
  msg=${2:-update}
  sqlite3 "$DB" "PRAGMA wal_checkpoint(TRUNCATE);" 2>/dev/null || true
  tmp=$(mktemp -d)
  cp "$DB" "$tmp/aitools.db"
  cd "$tmp"
  git init -q -b data
  git config user.name "directory-bot"; git config user.email "directory-bot@users.noreply.github.com"
  git add aitools.db
  git commit -q -m "database: $msg $(date -u +%FT%TZ)"
  cd "$OLDPWD"
  # actions/checkout left credentials for `origin`, so push from the main checkout.
  git fetch -q "$tmp" +data:refs/heads/_data
  git push -q -f origin _data:data
  echo "saved database to data branch"
fi
