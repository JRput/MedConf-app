#!/usr/bin/env python3
# main.py
"""Entry point for the MedConf scraper.

Usage:
  python main.py                              # start the weekly APScheduler
  python main.py --run-now                    # scrape ALL active sources immediately
  python main.py --run-now --source <id>      # scrape ONE source immediately
  python main.py --run-now --source <id> --recheck-all   # Brief F trial: re-read EVERY live row of the source
                                              # (+ rows archived in the last 90 days), no budgets; needs
                                              # DATA_CONTRACT_SOURCES to name the source (refused otherwise)

The --source flag is what GitHub Actions uses to run each source as its own
isolated cloud worker (one source per worker, all in parallel).
"""

import argparse
import sys

from config import validate_config
from datetime import datetime, timezone
from database import (
    get_last_success_at,
    get_active_sources,
    get_recent_log_statuses,
    archive_expired_conferences,
    archive_stale_conferences,
    archive_undated_past_conferences,
    close_passed_abstract_deadlines,
    update_source_last_full_walk,
)
import database
from logger import logger, log_scrape_run
from scheduler import run_all_sources, start_scheduler
from scraper import scrape_source, finish_shape
import scraper
import data_contract


RECENT_SUCCESS_DAYS = 7
BLOCKED_STREAK_LIMIT = 3
# Non-success outcomes tolerated individually; N in a row go red.
TOLERATED_STATUSES = ("blocked", "unreachable")


def blocked_streak_reached(source_id: int, limit: int = BLOCKED_STREAK_LIMIT) -> bool:
    """True if the current blocked run is the `limit`-th consecutive one.

    Call BEFORE logging the current run: the previous limit-1 log rows must
    all be 'blocked'. A lookup failure counts as not reached (never mask a
    real failure, but don't turn a DB hiccup into a red run either).
    """
    try:
        prior = get_recent_log_statuses(source_id, limit - 1)
    except Exception as e:
        logger.warning(f"Source {source_id}: blocked-streak lookup failed: {e}")
        return False
    if not (len(prior) == limit - 1 and all(st in TOLERATED_STATUSES for st in prior)):
        return False
    # An intermittently challenged source (ARVO: success 13 Oct, blocked x3 on
    # 14 Oct) is a WARNING, not an outage: only a streak with no success in the
    # last RECENT_SUCCESS_DAYS turns the group red.
    try:
        last_ok = get_last_success_at(source_id)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Source {source_id}: last-success lookup failed: {e}")
        last_ok = None
    if last_ok and (datetime.now(timezone.utc) - last_ok).days < RECENT_SUCCESS_DAYS:
        logger.warning(f"Source {source_id}: {limit} consecutive blocked/unreachable runs but a success "
                       f"on {last_ok.date()} — intermittent, tolerated")
        return False
    return True


def run_single_source(source_id: int, recheck_all: bool = False) -> int:
    """Scrape exactly one source by id. Returns 0 on success, 1 on failure."""
    sources = get_active_sources()
    target = next((s for s in sources if s["id"] == source_id), None)
    if not target:
        logger.error(f"Source id={source_id} not found among active sources")
        return 1

    logger.info(f"Single-source run: scraping source {target['id']}: {target['source_name']}"
                + (" (--recheck-all)" if recheck_all else ""))
    summary = scrape_source(target, recheck_all=True) if recheck_all else scrape_source(target)
    summary = finish_shape(summary)      # Brief F6: store the shape fingerprint; an alarm on a contract source -> failed
    streak_reached = summary["status"] in TOLERATED_STATUSES and blocked_streak_reached(target["id"])
    log_scrape_run(summary)
    if summary["status"] in ("success", "partial"):
        try:
            update_source_last_full_walk(target["id"])
        except Exception as e:
            logger.warning(f"Failed to update last_full_walk_at: {e}")

    # Archival + housekeeping sweep runs regardless of single/multi-source
    # flow. Cheap and idempotent — better to run too often than miss it.
    try:
        archive_expired_conferences()
        archive_undated_past_conferences()
        archive_stale_conferences(stale_days=14)
        closed = close_passed_abstract_deadlines()
        if closed:
            logger.info(f"Flipped abstract_open=FALSE on {closed} past-deadline rows")
    except Exception as e:
        logger.warning(f"Housekeeping sweep failed: {e}")
    log_brake_report(target["id"], header=f"Source {target['id']} mass-change brake")
    log_cancel_notice_report(target["id"], header=f"Source {target['id']}")

    if summary["status"] in TOLERATED_STATUSES:
        if streak_reached:
            what = "blocked by anti-bot" if summary["status"] == "blocked" else "unreachable"
            logger.error(f"Source {target['id']} {what} for "
                         f"{BLOCKED_STREAK_LIMIT} consecutive runs"
                         + ("" if summary["status"] == "blocked" else " (blocked/unreachable)"))
            return 1
        return 2   # tolerated: already warned + recorded as 'blocked' (counted, not failed)
    return 0 if summary["status"] in ("success", "partial") else 1


def brake_lines(source_id=None) -> list:
    """RD4 run report: one 'BRAKE source N <field>: K change(s) held (live L, limit T)' line per braked (source, field) of
    this process (the scraper's session and the archive sweep), optionally of one source. Counts only - never values: the
    repo and its Actions logs are public. A field the holding table could not record is reported as NOT applied."""
    out = []
    for r in database.brake_report():
        if source_id is not None and r.get("source_id") != source_id:
            continue
        if r.get("held"):
            out.append(database.brake_line(r["source_id"], r["field"], r["held"], r["live"], r["limit"]))
        if r.get("errors"):
            out.append(f"BRAKE source {r['source_id']} {r['field']}: {r['errors']} change(s) NOT applied "
                       f"(holding table unavailable; proposed again next run)")
    return out


def log_brake_report(source_id=None, header: str = "") -> None:
    lines = brake_lines(source_id)
    if not lines:
        return
    if header:
        logger.warning(f"{header}: {len(lines)} braked field(s) - approve or reject with tools/held_changes.py")
    for line in lines:
        logger.warning(line)


def cancel_notice_lines(source_id=None) -> list:
    """D3-T1 run report: one "CANCEL NOTICE source N #id '<title>' (<sentence>)" line per row whose own page showed a
    cancellation notice in this process (kept live, cancel_notice set, flagged), optionally of one source. The sentence is
    the organiser's public notice text (<= 300 chars) - never fees or personal data."""
    out, seen = [], set()
    for r in scraper.CANCEL_NOTICES:
        if source_id is not None and r.get("source_id") != source_id:
            continue
        key = (r.get("source_id"), r.get("conference_id"))
        if key in seen:
            continue
        seen.add(key)
        title = str(r.get("title") or "?")[:80].replace("'", "’")
        out.append(f"CANCEL NOTICE source {r.get('source_id')} #{r.get('conference_id')} '{title}' ({r.get('notice')})"
                   + (" [new]" if r.get("new") else ""))
    return out


def cancel_hold_lines(source_id=None) -> list:
    """D4-BRK run report: per source run whose cancellation labels the brake HELD (more than 3 events, or more than 20 % of
    the source's live events, in one run): one "CANCEL NOTICE HELD — possible site-wide notice: source N, K events (of L
    live; P proposed tonight, S already shown with the same sentence[, H already held]), sentence: ..." line (sentence <= 120 chars), then one line per held event and per shown label taken down (ids and
    titles only). Release with tools/held_changes.py approve --source N --field cancel_notice."""
    out = []
    for h in scraper.CANCEL_NOTICE_HOLDS:
        if source_id is not None and h.get("source_id") != source_id:
            continue
        sentences = [str(x) for x in h.get("sentences") or []]
        sentence = sentences[0] if sentences else "?"
        sentence = sentence if len(sentence) <= 120 else sentence[:119] + "…"
        more = f" (+{len(sentences) - 1} other sentence(s))" if len(sentences) > 1 else ""
        counts = (f"{h.get('proposed', h.get('n'))} proposed tonight, {h.get('standing', 0)} already shown with the same "
                  f"sentence" + (f", {h['pending']} already held" if h.get("pending") else ""))
        out.append(f"CANCEL NOTICE HELD — possible site-wide notice: source {h.get('source_id')}, {h.get('n')} events "
                   f"(of {h.get('live')} live; {counts}), sentence: {sentence}{more}")
        for e in h.get("events") or []:
            title = str(e.get("title") or "?")[:80].replace("'", "’")
            out.append(f"  held #{e.get('conference_id')} '{title}'")
        for e in h.get("taken_down") or []:
            title = str(e.get("title") or "?")[:80].replace("'", "’")
            out.append(f"  taken down #{e.get('conference_id')} '{title}'")
        if h.get("error"):
            out.append(f"  ERROR: {h['error']} (no label written; proposed again next run)")
    return out


def log_cancel_notice_report(source_id=None, header: str = "") -> None:
    lines = cancel_notice_lines(source_id)
    if lines:
        logger.warning(f"{header + ': ' if header else ''}{len(lines)} row(s) kept live on a cancellation notice "
                       f"(flagged; the event page says 'may have been cancelled')")
        for line in lines:
            logger.warning(line)
    held = cancel_hold_lines(source_id)
    if held:
        logger.warning(f"{header + ': ' if header else ''}cancellation labels HELD by the label brake (none shown) - "
                       f"approve or reject with tools/held_changes.py --field cancel_notice")
        for line in held:
            logger.warning(line)


def recheck_refusal(source_ids) -> list:
    """The ids --recheck-all must refuse: the data contract is off for them (DATA_CONTRACT_SOURCES)."""
    return [sid for sid in source_ids if not data_contract.contract_on(sid)]


def run_source_group(source_ids: list[int], recheck_all: bool = False) -> int:
    """Scrape several sources sequentially in one process (one CI job).

    Added 2026-09-26 for the grouped matrix: at 38+ sources a job-per-source
    matrix exceeds GitHub's free-tier concurrency (20) and just queues.
    Each source is isolated — an exception or failure in one never stops
    the rest — and the exit code is 1 if ANY source failed, so the job
    still goes red and names the culprits.
    """
    failed: list[int] = []
    blocked: list[int] = []
    for sid in source_ids:
        try:
            rc = run_single_source(sid, recheck_all=True) if recheck_all else run_single_source(sid)
        except Exception as e:  # never let one source kill the group
            logger.error(f"Source {sid} crashed: {e}")
            rc = 1
        if rc == 2:
            blocked.append(sid)   # anti-bot challenge, tolerated (<3 consecutive runs)
        elif rc != 0:
            failed.append(sid)
    log_brake_report(header="Run mass-change brake")
    n_notice = len(cancel_notice_lines())
    if n_notice:
        logger.warning(f"Group: {n_notice} row(s) kept live on a cancellation notice (listed per source above)")
    held_sources = sorted({h.get("source_id") for h in scraper.CANCEL_NOTICE_HOLDS}, key=str)
    if held_sources:
        logger.warning(f"Group: cancellation labels HELD (possible site-wide notice) for source(s) {held_sources} "
                       f"(listed per source above)")
    if failed:
        logger.error(f"Group finished with failures in source(s): {failed}"
                     + (f"; blocked by anti-bot (tolerated): {blocked}" if blocked else ""))
        return 1
    if blocked:
        logger.warning(f"Group finished: {len(source_ids) - len(blocked)} source(s) succeeded, "
                       f"{len(blocked)} blocked by anti-bot (tolerated): {blocked}")
        return 0
    logger.info(f"Group finished: all {len(source_ids)} source(s) succeeded")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="MedConf scraper")
    parser.add_argument("--run-now", action="store_true",
                        help="Run a scrape immediately instead of starting the scheduler")
    parser.add_argument("--source", type=int, metavar="ID",
                        help="When used with --run-now, scrape only the source with this id")
    parser.add_argument("--sources", type=str, metavar="ID,ID,...",
                        help="When used with --run-now, scrape these sources sequentially "
                             "(one CI job per group; exit 1 if any fails)")
    parser.add_argument("--recheck-all", action="store_true",
                        help="With --run-now and --source/--sources: re-read every live row of the source(s) "
                             "and rows archived in the last 90 days (un-archive when the page shows future "
                             "dates), with no freshness / AI budgets. Requires the data contract to be on for "
                             "every named source (DATA_CONTRACT_SOURCES); refused otherwise.")
    args = parser.parse_args()

    try:
        validate_config()
    except EnvironmentError as e:
        logger.error(f"Configuration error: {e}")
        return 1
    try:
        # Fix wave 3 (LOW d): a malformed DATA_CONTRACT_SOURCES ("14;17") fails the run loudly before anything is read or
        # written - it never silently means "off"
        data_contract.validate_switch()
    except data_contract.SwitchMalformed as e:
        logger.error(f"Configuration error: {e}")
        return 1

    if args.recheck_all:
        if not args.run_now or (args.source is None and not args.sources):
            logger.error("--recheck-all needs --run-now and --source N or --sources N,M")
            return 1
        ids = [args.source] if args.source is not None else [int(x) for x in args.sources.split(",") if x.strip()]
        refused = recheck_refusal(ids)
        if refused:
            logger.error(f"--recheck-all refused: the data contract is off for source(s) {refused} "
                         f"(set DATA_CONTRACT_SOURCES)")
            return 1
        if args.source is not None:
            return run_single_source(args.source, recheck_all=True)
        return run_source_group(ids, recheck_all=True)

    if args.run_now:
        if args.source is not None:
            return run_single_source(args.source)
        if args.sources:
            ids = [int(x) for x in args.sources.split(",") if x.strip()]
            return run_source_group(ids)
        logger.info("Running scraper immediately for ALL active sources")
        run_all_sources()
        log_brake_report(header="Run mass-change brake")
        log_cancel_notice_report(header="Run")
        return 0

    # No --run-now → start the APScheduler (the legacy local-mode behaviour).
    # In production we use GitHub Actions cron, NOT this in-process scheduler
    # (see HQ LESSON #1 on APScheduler unreliability on macOS).
    start_scheduler()
    return 0


if __name__ == "__main__":
    sys.exit(main())
