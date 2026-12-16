#!/bin/bash
# Nightly RCoA (source 40) refresh on Rai's Mac — Rai's request 2026-12-16: "run in line with the usual scrapes".
#
# rcoa.ac.uk's Cloudflare check refuses GitHub's servers, so RCoA can't join the GitHub nightly scrape; this runs the
# SAME scrape (tools/rcoa_refresh.py --apply → scraper.scrape_source, data contract, mass-change brake) from the Mac.
# launchd starts it daily (com.medconf.rcoa-nightly.plist); a run missed while the Mac slept starts when it wakes.
#
# Settings come from ~/.medconf/rcoa_nightly.env (never committed):
#   MEDCONF_WORKTREE   a git worktree used ONLY by this job (never the main folder with uncommitted work)
#   MEDCONF_PYTHON     the scraper venv's python
#   MEDCONF_ENV_FILE   file with the production variables (SUPABASE_URL, SUPABASE_KEY, KIMI_API_KEY,
#                      DATA_CONTRACT_SOURCES=all, ...), sourced before the run
#
# Each run: one at a time (lock), at most one successful run per day, worktree moved to origin/main (only if clean),
# the RCoA / picture-reader tests must pass, then the scrape. Pages RCoA blocks part-way keep their stored data
# (scrape_source never blanks a row on a failed read). Log: ~/Library/Logs/MedConf/rcoa-YYYY-MM-DD.log.
# A macOS notification says when it failed, or when the brake held price changes for Rai's OK.
set -u
CONF="${HOME}/.medconf/rcoa_nightly.env"
LOG_DIR="${HOME}/Library/Logs/MedConf"
STATE_DIR="${HOME}/.medconf/state"
mkdir -p "$LOG_DIR" "$STATE_DIR"
TODAY="$(date +%Y-%m-%d)"
LOG="${LOG_DIR}/rcoa-${TODAY}.log"
exec >>"$LOG" 2>&1
echo "=== $(date '+%Y-%m-%d %H:%M:%S %Z') RCoA nightly start"

notify() { /usr/bin/osascript -e "display notification \"$1\" with title \"MedConf RCoA\"" >/dev/null 2>&1 || true; }
fail() { echo "FAILED: $1"; notify "Nightly RCoA run failed: $1 (log: $LOG)"; exit 1; }

[ -f "$CONF" ] || fail "settings file $CONF missing"
# shellcheck disable=SC1090
source "$CONF"
: "${MEDCONF_WORKTREE:?}" "${MEDCONF_PYTHON:?}" "${MEDCONF_ENV_FILE:?}"

if [ -f "${STATE_DIR}/rcoa-done-${TODAY}" ]; then
  echo "already ran successfully today; nothing to do"; exit 0
fi
LOCK="${STATE_DIR}/rcoa.lock"
if ! mkdir "$LOCK" 2>/dev/null; then
  # a lock older than 3 hours is a leftover from a crash
  if [ -n "$(find "$LOCK" -maxdepth 0 -mmin +180 2>/dev/null)" ]; then rm -rf "$LOCK"; mkdir "$LOCK" || exit 0
  else echo "another run is in progress"; exit 0; fi
fi
trap 'rm -rf "$LOCK"' EXIT

cd "$MEDCONF_WORKTREE" || fail "worktree $MEDCONF_WORKTREE missing"
if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "worktree has local edits; running the code as it is (not updated)"
else
  git fetch -q origin main && git checkout -q --detach origin/main || echo "could not update to origin/main; running current code"
fi
echo "code: $(git rev-parse --short HEAD)"

cd medconf-scraper || fail "medconf-scraper folder missing"
set -a
# shellcheck disable=SC1090
source "$MEDCONF_ENV_FILE" || fail "env file $MEDCONF_ENV_FILE unreadable"
set +a

"$MEDCONF_PYTHON" -m pytest -q -p no:cacheprovider test_fee_picture_ocr.py test_rcoa_pricing.py test_rcoa_on_demand.py \
  || fail "RCoA tests failed on $(git rev-parse --short HEAD); nothing scraped"

# keep the Mac awake for the run (it may have just woken for it)
/usr/bin/caffeinate -i "$MEDCONF_PYTHON" tools/rcoa_refresh.py --apply
rc=$?
if grep -q "BRAKE source 40 .*held" "$LOG"; then
  notify "RCoA: some price changes are held for your OK (ask Claude to show them)"
fi
[ $rc -eq 0 ] || fail "scrape ended with status code $rc"
touch "${STATE_DIR}/rcoa-done-${TODAY}"
find "$STATE_DIR" -name 'rcoa-done-*' -mtime +7 -delete 2>/dev/null
find "$LOG_DIR" -name 'rcoa-*.log' -mtime +30 -delete 2>/dev/null
echo "=== $(date '+%Y-%m-%d %H:%M:%S %Z') RCoA nightly done"
