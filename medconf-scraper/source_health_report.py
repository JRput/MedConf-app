#!/usr/bin/env python
"""Nightly per-source health payload (Brief F9, data side) + weekly admin notification.

Run:
  python source_health_report.py [--dry-run] [--weekly] [--sources all|1,2] [--run-date YYYY-MM-DD]

For every ACTIVE source it builds a payload (JSON, upserted into `source_health` on (source_id, run_date) through
accuracy_store; the website reads it only via admin_source_health()):
  last_run        latest scraper_logs status / time / found / errors / first 160 chars of error_details
  live_events, sessions (course_sessions of the live courses; future_sessions = starting today or later)
  freshness       median / max days since last successful re-read (last_detail_at, created_at when never re-read),
                  stale_n (> 10 days), oldest_id (the oldest unchecked live event)
  accuracy        7-night field_checks aggregate: accuracy %, decisive verdicts, per-field %, report count
  contradictions  open gating contradictions (latest contradiction run), per code, plus stale_detail separately
  coverage        fees / abstracts / venue / city / country % (coverage_report.compute_coverage)
  shape           last structural alarm (source_shape_runs.alarms) with its time; latest run time
  descriptions    share of live events with a good description (description_quality 'ok' or 'rewritten'), n checked
  flags           stored values the data contract kept but could not confirm (public.contract_flags, ticket OR-TD): open,
                  over_7d (today - first_flagged_on >= 7), up to 10 examples (conference_id, field, reason_code,
                  first_flagged_on; never the stored value), note (set when the table is missing/unreadable: zeros)
  ai              ai_due / ai_done / ai_deferred from the latest shape run's stats
  venue           (VP4, optional key) venue specificity of the live in-person rows: n, named, named_pct, median_words,
                  shortened_recent (holding-table shortenings, last 2 days), alarms [[level, text]]; amber / red reasons when
                  venues got shorter or lost building names (shape.venue_alarms; thresholds in shape.py)
  rag, rag_reasons
  (RD4 mass-change brake: held changes waiting for the owner's decision (data_quarantine held_at set, decided_at null) add an
  AMBER reason "N change(s) held by the mass-change brake (fields ...)" - counts and field names only, no payload key, so the
  website reader and its fixture are unchanged. The scraper also puts the held counts of a run at the front of that run's
  scraper_logs error_details, shown as last_run.detail.)

RAG (Level 2 decisions, recorded): live_events = 0 -> grey. RED: last run failed; a structural alarm in the last 2 days;
7-night accuracy < 90 % (>= 5 decisive verdicts) or any field < 80 % (>= 5 verdicts); freshness max > 10 days when the
source is enforced (DATA_CONTRACT_SOURCES) and not blocked/unreachable; good-description share dropped > 10 points vs the
previous health row. AMBER: last run blocked/unreachable/partial; accuracy < 95 %; any open gating contradiction;
freshness max > 10 days on a non-enforced source; good-description share < 50 %; any flag kept unconfirmed for 7+ days
(OR-TD: amber, never red); D3-T1: any live row kept on a cancellation notice (conferences.cancel_notice set; listed in
the report with its sentence - amber, never red); D4-BRK: any cancellation label held by the label brake (a possible
site-wide notice: optional payload key `cancel_notice_held` {n, sentences}; amber with the count, never red; these held
entries are not counted in the RD4 reason). GREEN otherwise.

Weekly (Monday UTC, or --weekly): one in-app notification (type 'source_health') to every admin (user_profiles.is_admin):
"N sources red, M amber" with the path /admin/sources in the body. Idempotent per ISO week: the body starts with a
[YYYY-Www] marker and an admin who already has that marker's notification is skipped. Older unread source_health notices
of that admin are removed first, like fire_moderation_digest.py. If the notifications CHECK does not yet allow
'source_health' (migration not applied) the insert fails soft with a log line.

Flag alarm (OR-TD, owner Q6): on a full run (all active sources) where at least one stored value has been flagged for 7+ days
(sum of flags.over_7d > 0), one more in-app 'source_health' notification per admin: "N stored values flagged for 7+ days on
M sources", marker [YYYY-MM-DD flags], path /admin/sources. Idempotent per calendar date and admin; it replaces that admin's
older UNREAD flag notices only (the weekly notice and the weekly cleanup never touch each other). Same soft failure as above.

`--dry-run` writes nothing to the database (no source_health rows, no notifications) and prints what it would do; the
report is still written under reports/accuracy/. Row ids and counts only: no personal data.
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Optional

import accuracy_store as acc
import accuracy_report as ar
import contradiction_scan as cs
import coverage_report as cov
import shape

logger = logging.getLogger("source_health_report")

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "reports" / "accuracy"

ADMIN_PATH = "/admin/sources"
ACCURACY_NIGHTS = 7
SHAPE_ALARM_DAYS = 2
DESC_OK_AMBER = 50.0
DESC_DROP_RED = 10.0
FRESH_DAYS = cov.FRESHNESS_RED_DAYS
FLAG_ALARM_DAYS = 7          # owner Q6 (2026-12-10): alarm once a value has stayed flagged this many days
FLAG_EXAMPLES = 10
FLAG_COLS = "conference_id,field,source_id,reason_code,first_flagged_on,last_flagged_on"

CONF_COLS = ("id,source_id,event_type,event_format,venue_name,city,region,country,abstract_deadline,abstract_deadline_note,"
             "is_on_demand,conference_name,start_date,end_date,description,schedule_type,location_count,last_detail_at,"
             "created_at,description_quality")


# The payload keys, defined ONCE (security review V1b M2). `build_payloads` produces exactly this shape; the website reader
# (medconf-website/src/lib/admin/source-health.ts `parseSourceRow`) reads exactly these keys, proven by ONE fixture generated
# from the builder (medconf-website/src/lib/__tests__/fixtures/source_health_payload.json, test_source_health_report.py
# `test_the_shared_fixture_is_what_the_builder_produces`). Change a key here and that test fails until the fixture is
# regenerated (REGEN_SOURCE_HEALTH_FIXTURE=1) and the website reader follows.
#   None = the value itself may be null; a tuple = the keys of a nested object (null object allowed where noted).
PAYLOAD_SCHEMA: dict = {
    "source_name": None, "society": None,
    "last_run": ("status", "at", "found", "errors", "detail"),                      # null when the source has no log
    "live_events": None, "sessions": None, "future_sessions": None,
    "freshness": ("median", "max", "stale_n", "oldest_id", "n"),                    # null when no live row
    "accuracy": ("accuracy", "decisive", "reports", "fields"),                      # fields = {name: {accuracy, decisive}}
    "contradictions": ("open", "by_code", "stale_detail"),
    "coverage": ("fees_pct", "abstracts_pct", "venue_pct", "city_pct", "country_pct"),
    "shape": ("last_run_at", "last_alarm", "alarm_recent"),                         # last_alarm = {at, alarms[]} or null
    "ai": ("due", "done", "deferred"),                                              # null when no AI stats
    "descriptions": ("good_pct", "n_checked", "n_ok", "previous_good_pct"),
    "flags": ("open", "over_7d", "examples", "note"),                              # examples = [{conference_id, field, reason_code, first_flagged_on}]
    "rag": None, "rag_reasons": None,
}


# VP4: keys a payload MAY carry beyond PAYLOAD_SCHEMA (the website reader ignores unknown keys, so the shared fixture and the
# reader are unchanged). `venue` = the venue-specificity metric + its alarms (shape.venue_metrics / venue_alarms).
OPTIONAL_SCHEMA: dict = {"venue": ("n", "named", "named_pct", "median_words", "shortened_recent", "alarms"),
                         # D3-T1: live rows whose page shows a cancellation notice (present only when the source has one)
                         "cancel_notices": ("n", "rows"),
                         # D4-BRK: cancellation labels the label brake holds for the owner (possible site-wide notice)
                         "cancel_notice_held": ("n", "sentences")}
CANCEL_HOLD_FIELD = "cancel_notice"
CANCEL_HOLD_REASON = "cancel_notice_held"            # == database.CANCEL_HOLD_REASON (no database import here)
CANCEL_HOLD_SENTENCES_MAX = 3
# D3-T1 (owner 2026-12-13): a live row with conferences.cancel_notice set was KEPT live on a cancellation notice (banner /
# body sentence). Listed per source; the source is at least AMBER (never red for this) until the notice goes away or the
# owner archives the event.
CANCEL_NOTICE_COLS = "id,source_id,conference_name,cancel_notice"
CANCEL_NOTICE_ROWS_MAX = 20


def payload_schema_violations(p: dict) -> list[str]:
    """Differences between a payload and PAYLOAD_SCHEMA (empty list = conforms). Nested objects may be null."""
    out = []
    required = set(p) - set(OPTIONAL_SCHEMA)
    if required != set(PAYLOAD_SCHEMA):
        out.append(f"top-level keys differ: {sorted(required ^ set(PAYLOAD_SCHEMA))}")
    for k, keys in OPTIONAL_SCHEMA.items():
        if k in p and p[k] is not None and set(p[k]) != set(keys):
            out.append(f"{k} keys differ: {sorted(set(p[k]) ^ set(keys))}")
    for k, keys in PAYLOAD_SCHEMA.items():
        v = p.get(k)
        if keys is not None and v is not None and set(v) != set(keys):
            out.append(f"{k} keys differ: {sorted(set(v) ^ set(keys))}")
    return out


# --------------------------------------------------------------------- pure pieces

def _ts(v) -> Optional[datetime]:
    return cov._parse_ts(v)


def latest_per_source(rows: list[dict], time_key: str) -> dict:
    out: dict = {}
    for r in rows:
        sid = r.get("source_id")
        t = str(r.get(time_key) or "")
        if sid is not None and (sid not in out or t > str(out[sid].get(time_key) or "")):
            out[sid] = r
    return out


GOOD_DESCRIPTION = ("ok", "rewritten")


def description_share(rows: list[dict]) -> dict:
    """{good_pct, n_checked, n_ok}: share of ALL live events with a good description. Good = description_quality 'ok'
    (passed the gate as scraped) or 'rewritten' (written by the rewrite tool, which only publishes texts that pass the
    same gate; REWRITTEN in description_quality.py). Level 2 decision: counting 'ok' alone gave 15 of 1,896 on
    2026-12-08 because 1,344 live descriptions are 'rewritten'. A blanked / unchecked / flagged text is not good.
    good_pct is None when `description_quality` was not read (column absent)."""
    if not rows or not any("description_quality" in r for r in rows):
        return {"good_pct": None, "n_checked": 0, "n_ok": 0}
    ok = [r for r in rows if r.get("description_quality") in GOOD_DESCRIPTION]
    return {"good_pct": round(100.0 * len(ok) / len(rows), 1),
            "n_checked": sum(1 for r in rows if r.get("description_quality")), "n_ok": len(ok)}


def contradiction_summary(rows: list[dict], source_id: int) -> dict:
    by = {r["reason_code"]: r for r in rows if r.get("source_id") == source_id}
    gating = {c: by[c]["count"] for c in cs.GATING_CODES if c in by and by[c]["count"]}
    return {"open": sum(gating.values()), "by_code": gating, "stale_detail": (by.get("stale_detail") or {}).get("count", 0)}


def _flag_date(v) -> Optional[date]:
    try:
        return date.fromisoformat(str(v)[:10])
    except ValueError:
        return None


def flags_summary(rows: list[dict], today: date, note: Optional[str] = None) -> dict:
    """rows = ONE source's contract_flags rows (live events only). {open, over_7d, examples, note}: over_7d counts rows with
    today - first_flagged_on >= FLAG_ALARM_DAYS (a row with an unreadable date is open but never over); examples = the oldest
    FLAG_EXAMPLES (oldest first_flagged_on, then conference_id, field), WITHOUT the stored value."""
    dated = [(r, _flag_date(r.get("first_flagged_on"))) for r in rows]
    over = sum(1 for _, d in dated if d is not None and (today - d).days >= FLAG_ALARM_DAYS)
    dated.sort(key=lambda x: (x[1] or date.max, x[0].get("conference_id") or 0, str(x[0].get("field") or "")))
    ex = [{"conference_id": r.get("conference_id"), "field": r.get("field"), "reason_code": r.get("reason_code"),
           "first_flagged_on": str(r.get("first_flagged_on") or "")[:10] or None} for r, _ in dated[:FLAG_EXAMPLES]]
    return {"open": len(rows), "over_7d": over, "examples": ex, "note": note}


def shape_summary(rows: list[dict], now: datetime) -> dict:
    """rows = one source's source_shape_runs rows (any order)."""
    if not rows:
        return {"last_run_at": None, "last_alarm": None, "alarm_recent": False, "ai": None}
    rows = sorted(rows, key=lambda r: str(r.get("run_at") or ""), reverse=True)
    alarmed = next((r for r in rows if r.get("alarms")), None)
    st = rows[0].get("stats") or {}
    ai = {k: st.get(f"ai_{k}") for k in ("due", "done", "deferred")}
    recent = bool(alarmed and (_ts(alarmed.get("run_at")) or now) >= now - timedelta(days=SHAPE_ALARM_DAYS))
    return {"last_run_at": rows[0].get("run_at"),
            "last_alarm": {"at": alarmed.get("run_at"), "alarms": list(alarmed.get("alarms") or [])} if alarmed else None,
            "alarm_recent": recent, "ai": ai if any(v is not None for v in ai.values()) else None}


def held_reason(held: Optional[dict]) -> Optional[str]:
    """RD4: the amber reason for {field: n} held changes of one source, or None."""
    total = sum((held or {}).values())
    if not total:
        return None
    fields = ", ".join(f"{f} {n}" for f, n in sorted(held.items(), key=lambda kv: (-kv[1], str(kv[0]))))
    return f"{total} change(s) held by the mass-change brake ({fields}): approve or reject with tools/held_changes.py"


def rag_for(p: dict, *, enforced: bool, held: Optional[dict] = None) -> tuple[str, list[str]]:
    """(rag, reasons) for one payload. See module docstring for the rules. `held` = {field: n} held changes of the source
    (RD4; amber)."""
    if not p.get("live_events"):
        return "grey", ["no live events"]
    red: list[str] = []
    amber: list[str] = []
    status = (p.get("last_run") or {}).get("status")
    if status == "failed":
        red.append("last run failed")
    elif status in ("blocked", "unreachable", "partial"):
        amber.append(f"last run {status}")
    if (p.get("shape") or {}).get("alarm_recent"):
        red.append("structural alarm: " + "; ".join(p["shape"]["last_alarm"]["alarms"][:2]))
    a = p.get("accuracy") or {}
    if a.get("decisive", 0) >= ar.MIN_DECISIVE:
        if a["accuracy"] < ar.RED_OVERALL:
            red.append(f"accuracy {a['accuracy']:.1f}% < {ar.RED_OVERALL:.0f}%")
        elif a["accuracy"] < ar.AMBER_BELOW:
            amber.append(f"accuracy {a['accuracy']:.1f}% < {ar.AMBER_BELOW:.0f}%")
        for name, f in sorted((a.get("fields") or {}).items()):
            if f.get("decisive", 0) >= ar.MIN_DECISIVE and f.get("accuracy") is not None and f["accuracy"] < ar.RED_FIELD:
                red.append(f"field {name} {f['accuracy']:.0f}% < {ar.RED_FIELD:.0f}%")
    c = p.get("contradictions") or {}
    if c.get("open"):
        amber.append(f"{c['open']} open contradiction(s)")
    f = p.get("freshness") or {}
    if f.get("stale_n") and status not in ("blocked", "unreachable"):
        msg = f"{f['stale_n']} live row(s) not re-read for > {FRESH_DAYS} days (max {f['max']:.1f} d)"
        (red if enforced else amber).append(msg + ("" if enforced else " (not enforced)"))
    d = p.get("descriptions") or {}
    if d.get("good_pct") is not None:
        prev = d.get("previous_good_pct")
        if prev is not None and prev - d["good_pct"] > DESC_DROP_RED:
            red.append(f"good descriptions fell {prev:.0f}% -> {d['good_pct']:.0f}%")
        elif d["good_pct"] < DESC_OK_AMBER:
            amber.append(f"good descriptions {d['good_pct']:.0f}% < {DESC_OK_AMBER:.0f}%")
    for level, msg in ((p.get("venue") or {}).get("alarms") or []):          # VP4: venues got shorter / lost building names
        (red if level == "red" else amber).append(msg)
    fl = p.get("flags") or {}
    if fl.get("over_7d"):
        amber.append(f"{fl['over_7d']} stored value(s) kept unconfirmed for {FLAG_ALARM_DAYS}+ days")
    hr = held_reason(held)
    if hr:
        amber.append(hr)
    cn = p.get("cancel_notices") or {}
    if cn.get("n"):
        ids = [r.get("conference_id") for r in cn.get("rows") or []]
        shown = ", ".join(f"#{i}" for i in ids[:4]) + (f" +{cn['n'] - 4}" if cn["n"] > 4 else "")
        amber.append(f"{cn['n']} live row(s) kept on a cancellation notice ({shown}): check the event page")
    ch = p.get("cancel_notice_held") or {}
    if ch.get("n"):
        amber.append(f"CANCEL NOTICE HELD — possible site-wide notice: {ch['n']} cancellation label(s) held (not shown): "
                     f"approve or reject with tools/held_changes.py --field cancel_notice")
    if red:
        return "red", red + amber
    if amber:
        return "amber", amber
    return "green", []


def accuracy_summary(rows: list[dict]) -> dict:
    """7-night field_checks rows of ONE source -> {accuracy, decisive, reports, fields:{f:{accuracy,decisive}}}."""
    agg = ar.aggregate(rows)
    a = next(iter(agg.values()), None)
    if not a:
        return {"accuracy": None, "decisive": 0, "reports": 0, "fields": {}}
    return {"accuracy": a["accuracy"], "decisive": a["decisive"], "reports": len({r.get("run_id") for r in rows}),
            "fields": {k: {"accuracy": v["accuracy"], "decisive": v["match"] + v["mismatch"]} for k, v in a["fields"].items()}}


def build_payloads(sources: list[dict], confs: list[dict], sessions: list[dict], tier_conf_ids: set, logs: list[dict],
                   checks: list[dict], contra_rows: list[dict], shapes: list[dict], previous_health: dict, today: date,
                   now: datetime, enforced: Callable[[int], bool] = cov.contract_on, flags: Optional[list[dict]] = None,
                   flags_note: Optional[str] = None, held: Optional[dict] = None, venue_metric: bool = False,
                   venue_history: Optional[dict] = None, venue_shortened: Optional[dict] = None,
                   cancel_notices: Optional[list[dict]] = None,
                   cancel_holds: Optional[dict] = None) -> dict[int, dict]:
    """Pure assembly of {source_id: payload}; rag and rag_reasons included. `flags` = contract_flags rows (None = table
    missing/unread: every source gets zeros plus `flags_note`); flags of events that are not live are ignored.
    VP4: `venue_metric=True` adds the optional `venue` object (metric + alarms vs `venue_history[source_id]`, the earlier nights'
    metrics, and `venue_shortened[source_id]`, the holding-table shortenings); off by default so the shared fixture is unchanged.
    D3-T1: `cancel_notices` = live conferences rows with cancel_notice set ({id, source_id, conference_name, cancel_notice});
    a source with at least one gets the optional `cancel_notices` object {n, rows: [{conference_id, title, notice}]} and is
    at least amber."""
    coverage = cov.compute_coverage(sources, confs, tier_conf_ids, now)["sources"]
    by_source: dict = defaultdict(list)
    for c in confs:
        by_source[c.get("source_id")].append(c)
    conf_source = {c["id"]: c.get("source_id") for c in confs}
    sess_total: dict = defaultdict(int)
    sess_future: dict = defaultdict(int)
    for s in sessions:
        sid = conf_source.get(s.get("course_id"))
        if sid is None:
            continue
        sess_total[sid] += 1
        if str(s.get("start_date") or "") >= today.isoformat():
            sess_future[sid] += 1
    flags_by: dict = defaultdict(list)
    for f in flags or []:
        if f.get("conference_id") in conf_source:
            flags_by[f.get("source_id")].append(f)
    notices_by: dict = defaultdict(list)
    for c in cancel_notices or []:
        if c.get("id") in conf_source and str(c.get("cancel_notice") or "").strip():
            notices_by[c.get("source_id")].append(c)
    last_log = latest_per_source(logs, "run_started_at")
    checks_by: dict = defaultdict(list)
    for r in checks:
        checks_by[r.get("source_id")].append(r)
    shapes_by: dict = defaultdict(list)
    for r in shapes:
        shapes_by[r.get("source_id")].append(r)
    out: dict = {}
    for s in sources:
        sid = s["id"]
        rows = by_source.get(sid, [])
        lg = last_log.get(sid)
        cv = coverage.get(str(sid)) or {}
        prev = (previous_health.get(sid) or {}).get("descriptions") or {}
        p = {
            "source_name": s.get("source_name"), "society": s.get("society"),
            "last_run": ({"status": lg.get("status"), "at": lg.get("run_started_at"), "found": lg.get("conferences_found"),
                          "errors": lg.get("errors_encountered"), "detail": (lg.get("error_details") or "")[:160]} if lg else None),
            "live_events": len(rows), "sessions": sess_total.get(sid, 0), "future_sessions": sess_future.get(sid, 0),
            "freshness": cv.get("freshness_age_days"),
            "accuracy": accuracy_summary(checks_by.get(sid, [])),
            "contradictions": contradiction_summary(contra_rows, sid),
            "coverage": {k: cv.get(k) for k in ("fees_pct", "abstracts_pct", "venue_pct", "city_pct", "country_pct")},
            "shape": {k: v for k, v in shape_summary(shapes_by.get(sid, []), now).items() if k != "ai"},
            "ai": shape_summary(shapes_by.get(sid, []), now)["ai"],
            "descriptions": {**description_share(rows), "previous_good_pct": prev.get("good_pct")},
            "flags": flags_summary(flags_by.get(sid, []), today, flags_note),
        }
        if venue_metric:
            vm = shape.venue_metrics(rows)
            short = int((venue_shortened or {}).get(sid, 0))
            p["venue"] = {**vm, "shortened_recent": short,
                          "alarms": [list(a) for a in shape.venue_alarms(vm, (venue_history or {}).get(sid, []), short)]}
        if notices_by.get(sid):
            rows_n = sorted(notices_by[sid], key=lambda c: c.get("id") or 0)
            p["cancel_notices"] = {"n": len(rows_n), "rows": [
                {"conference_id": c.get("id"), "title": (c.get("conference_name") or "")[:120],
                 "notice": str(c.get("cancel_notice") or "")[:300]} for c in rows_n[:CANCEL_NOTICE_ROWS_MAX]]}
        ch = (cancel_holds or {}).get(sid)
        if ch and ch.get("n"):
            p["cancel_notice_held"] = {"n": int(ch["n"]),
                                       "sentences": [str(x)[:300] for x in (ch.get("sentences") or [])][:CANCEL_HOLD_SENTENCES_MAX]}
        p["rag"], p["rag_reasons"] = rag_for(p, enforced=enforced(sid), held=(held or {}).get(sid))
        out[sid] = p
    return out


def week_marker(d: date) -> str:
    y, w, _ = d.isocalendar()
    return f"[{y}-W{w:02d}]"


def notification_text(payloads: dict, today: date) -> tuple[str, str]:
    red = sorted((sid for sid, p in payloads.items() if p["rag"] == "red"))
    amber = [sid for sid, p in payloads.items() if p["rag"] == "amber"]
    title = f"{len(red)} source{'s' if len(red) != 1 else ''} red, {len(amber)} amber"
    names = ", ".join(f"{payloads[s].get('source_name') or s} ({s})" for s in red[:6])
    body = (f"{week_marker(today)} Source health this week: {title}."
            + (f" Red: {names}{' ...' if len(red) > 6 else ''}." if red else "")
            + f" Open {ADMIN_PATH}")
    return title, body


# --------------------------------------------------------------------- IO

def load_flags(client) -> tuple[Optional[list[dict]], Optional[str]]:
    """(rows, note). Fails soft: a missing table (migration 20261210000000 not applied yet) or any read error gives
    (None, note) so every payload carries zeros plus the note; the nightly job never stops here."""
    try:
        return acc.fetch_all(client, "contract_flags", FLAG_COLS, order="conference_id", missing_ok=False), None
    except Exception as e:  # noqa: BLE001
        if acc.is_missing_schema(e):
            return None, "contract_flags table missing (migration 20261210000000 not applied)"
        logger.warning("contract_flags read failed: %s %s", type(e).__name__, getattr(e, "code", "") or "")
        return None, f"contract_flags unreadable ({type(e).__name__})"


def load_cancel_notices(client) -> tuple[Optional[list[dict]], Optional[str]]:
    """D3-T1: (live rows with cancel_notice set, note). Fails soft: a missing column (migration of ticket D3-T2 not applied)
    or any read error gives (None, note) - the report runs on without the list, never red."""
    try:
        rows = acc.fetch_all(client, "conferences", CANCEL_NOTICE_COLS, filters=[("eq", "archived", False)], missing_ok=False)
    except Exception as e:  # noqa: BLE001
        if acc.is_missing_schema(e):
            return None, "conferences.cancel_notice column missing (migration not applied)"
        logger.warning("cancel_notice read failed: %s %s", type(e).__name__, getattr(e, "code", "") or "")
        return None, f"cancel_notice unreadable ({type(e).__name__})"
    return [r for r in rows if str(r.get("cancel_notice") or "").strip()], None


def load_held(client) -> dict:
    """RD4: {source_id: {field: n}} of the changes the mass-change brake holds for the owner's decision. Fails soft: {} when
    the held columns are missing (migration 20261211000001 not applied) or unreadable."""
    try:
        import quarantine
        if not quarantine.held_available(client):
            return {}
        rows = quarantine._paged(lambda: client.table(quarantine.TABLE).select("id,source_id,field,held_at,decided_at")
                                 .not_.is_("held_at", "null").is_("decided_at", "null"))
    except Exception as e:  # noqa: BLE001
        logger.warning("held changes unreadable: %s", type(e).__name__)
        return {}
    out: dict = defaultdict(lambda: defaultdict(int))
    for r in rows:
        if r.get("held_at") and not r.get("decided_at") and r.get("field") != CANCEL_HOLD_FIELD:
            out[r.get("source_id")][r.get("field")] += 1        # D4-BRK: held labels have their own reason (load_cancel_holds)
    return {sid: dict(v) for sid, v in out.items()}


def load_cancel_holds(client) -> dict:
    """D4-BRK: {source_id: {"n": events, "sentences": [...]}} of the cancellation labels the label brake holds for the owner
    (open held entries, field cancel_notice). Fails soft: {} when the held columns are missing or unreadable."""
    try:
        import quarantine
        if not quarantine.held_available(client):
            return {}
        rows = quarantine._paged(lambda: client.table(quarantine.TABLE)
                                 .select("id,source_id,conference_id,field,reason_code,new_value,held_at,decided_at")
                                 .not_.is_("held_at", "null").is_("decided_at", "null").eq("field", CANCEL_HOLD_FIELD))
    except Exception as e:  # noqa: BLE001
        logger.warning("held cancellation labels unreadable: %s", type(e).__name__)
        return {}
    return cancel_holds_summary(rows)


def cancel_holds_summary(rows: list[dict]) -> dict:
    """Pure: open held cancellation-label entries -> {source_id: {"n": distinct events, "sentences": [most frequent first]}}."""
    events: dict = defaultdict(set)
    sentences: dict = defaultdict(lambda: defaultdict(int))
    for r in rows or []:
        if not r.get("held_at") or r.get("decided_at") or r.get("field") != CANCEL_HOLD_FIELD:
            continue
        if r.get("reason_code") != CANCEL_HOLD_REASON:
            continue
        sid = r.get("source_id")
        events[sid].add(r.get("conference_id"))
        nv = r.get("new_value") if isinstance(r.get("new_value"), dict) else {}
        s = str(nv.get("proposed") or "").strip()
        if s:
            sentences[sid][s] += 1
    return {sid: {"n": len(ids), "sentences": [s for s, _ in sorted(sentences[sid].items(), key=lambda kv: (-kv[1], kv[0]))]}
            for sid, ids in events.items()}


def load_venue_shortenings(client, days: int = 2) -> dict:
    """VP4: {source_id: n} holding-table copies of the last `days` days whose venue / city was replaced by a shorter form."""
    try:
        since = (acc.utcnow() - timedelta(days=days)).isoformat()
        rows = acc.fetch_all(client, "data_quarantine", "source_id,field,old_value,new_value,reason_code,restored_at,removed_at",
                             filters=[("eq", "table_name", "conferences"), ("gte", "removed_at", since)])
        return shape.venue_shortenings(rows)
    except Exception as e:  # noqa: BLE001 - the metric alone still runs; an unreadable holding table is never a red night
        logger.warning("venue shortenings not read (%s)", type(e).__name__)
        return {}


def load_inputs(client, source_ids: Optional[list[int]], today: date) -> dict:
    sources = acc.fetch_all(client, "scraper_sources", "id,source_name,society,active", filters=[("eq", "active", True)])
    if source_ids:
        sources = [s for s in sources if s["id"] in set(source_ids)]
    try:
        confs = acc.fetch_all(client, "conferences", CONF_COLS, filters=[("eq", "archived", False)], missing_ok=False)
    except Exception:  # noqa: BLE001 - description_quality / schedule columns missing: fall back to the core set
        confs = acc.fetch_all(client, "conferences",
                              "id,source_id,event_type,event_format,venue_name,city,region,abstract_deadline,"
                              "abstract_deadline_note,is_on_demand,conference_name,start_date,end_date,description,"
                              "last_detail_at,created_at", filters=[("eq", "archived", False)])
    live_ids = {c["id"] for c in confs}
    sessions = [s for s in acc.fetch_all(client, "course_sessions", "id,course_id,start_date") if s.get("course_id") in live_ids]
    tiers = {t["conference_id"] for t in acc.fetch_all(client, "pricing_tiers", "id,conference_id")}
    since = lambda days: (acc.utcnow() - timedelta(days=days)).isoformat()  # noqa: E731
    logs = acc.fetch_all(client, "scraper_logs", "id,source_id,run_started_at,status,conferences_found,errors_encountered,error_details",
                         filters=[("gte", "run_started_at", since(21))])
    checks = acc.fetch_all(client, "field_checks", "run_id,checked_at,conference_id,source_id,field,verdict",
                           filters=[("gte", "checked_at", since(ACCURACY_NIGHTS))])
    _, contra = acc.latest_contradiction_run(client)
    shapes = acc.fetch_all(client, "source_shape_runs", "run_id,run_at,source_id,alarms,stats",
                           filters=[("gte", "run_at", since(14))])
    prev_rows = acc.fetch_all(client, "source_health", "source_id,run_date,payload", order="run_date",
                              filters=[("lt", "run_date", today.isoformat()), ("gte", "run_date", (today - timedelta(days=14)).isoformat())])
    previous: dict = {}
    for r in sorted(prev_rows, key=lambda r: r["run_date"]):
        previous[r["source_id"]] = r.get("payload") or {}
    flags, flags_note = load_flags(client)
    notices, notices_note = load_cancel_notices(client)
    vhist: dict = defaultdict(list)                           # VP4: earlier nights' venue metrics, newest first
    for r in sorted(prev_rows, key=lambda r: r["run_date"], reverse=True):
        vm = (r.get("payload") or {}).get("venue")
        if vm:
            vhist[r["source_id"]].append(vm)
    return {"venue_history": dict(vhist), "venue_shortened": load_venue_shortenings(client), "sources": sources, "confs": confs, "sessions": sessions, "tiers": tiers, "logs": logs, "checks": checks,
            "contra": contra, "shapes": shapes, "previous": previous, "flags": flags, "flags_note": flags_note,
            "held": load_held(client), "cancel_notices": notices, "cancel_notices_note": notices_note,
            "cancel_holds": load_cancel_holds(client)}


FLAG_MARKER_RE = re.compile(r"^\[\d{4}-\d{2}-\d{2} flags\]")


def flags_marker(d: date) -> str:
    return f"[{d.isoformat()} flags]"


def _is_flag_notice(body: Optional[str]) -> bool:
    return bool(FLAG_MARKER_RE.match(body or ""))


def _notify_admins(client, *, marker: str, title: str, body: str, dry_run: bool, mine: Callable[[Optional[str]], bool]) -> dict:
    """One 'source_health' notification per admin, idempotent on `marker` (an admin whose notices already include one that
    starts with it is skipped). Older UNREAD notices of that admin for which `mine(body)` is true are removed first, so the
    weekly notice and the flag notice never replace each other. Returns {"notified", "skipped", "title"}."""
    admins = acc.fetch_all(client, "user_profiles", "id", order="id", filters=[("eq", "is_admin", True)])
    notified = skipped = 0
    for a in admins:
        uid = a["id"]
        existing = acc.fetch_all(client, "notifications", "id,body,read_at", order="id",
                                 filters=[("eq", "user_id", uid), ("eq", "type", "source_health")])
        if any((e.get("body") or "").startswith(marker) for e in existing):
            skipped += 1
            continue
        if dry_run:
            print(f"DRY RUN: would notify admin {str(uid)[:8]}: {title}")
            notified += 1
            continue
        try:
            for e in existing:
                if not e.get("read_at") and mine(e.get("body")):
                    client.table("notifications").delete().eq("id", e["id"]).execute()
            client.table("notifications").insert({"user_id": uid, "type": "source_health", "title": title, "body": body,
                                                  "conference_id": None}).execute()
            notified += 1
        except Exception as e:  # noqa: BLE001
            if acc.is_missing_schema(e) or "check" in str(e).lower():
                # Class name and PostgREST/Postgres code only (security review V1b L1): the message of a failed insert can quote
                # the row, i.e. part of an admin's user id.
                logger.warning("notification not sent (type 'source_health' not allowed yet?): %s %s",
                               type(e).__name__, getattr(e, "code", "") or "")
                break
            raise
    return {"notified": notified, "skipped": skipped, "title": title}


def send_weekly(client, payloads: dict, today: date, dry_run: bool) -> dict:
    """In-app notification to every admin, once per ISO week. Returns {"notified", "skipped", "title"}."""
    title, body = notification_text(payloads, today)
    return _notify_admins(client, marker=week_marker(today), title=title, body=body, dry_run=dry_run,
                          mine=lambda b: not _is_flag_notice(b))


def flag_totals(payloads: dict) -> tuple[int, int]:
    """(stored values flagged for 7+ days, number of sources with at least one)."""
    over = [(p.get("flags") or {}).get("over_7d") or 0 for p in payloads.values()]
    return sum(over), sum(1 for n in over if n)


def flag_notification_text(payloads: dict, today: date) -> Optional[tuple[str, str]]:
    n, m = flag_totals(payloads)
    if not n:
        return None
    title = f"{n} stored value{'s' if n != 1 else ''} flagged for {FLAG_ALARM_DAYS}+ days on {m} source{'s' if m != 1 else ''}"
    return title, f"{flags_marker(today)} {title}. Open {ADMIN_PATH}"


def send_flag_alarm(client, payloads: dict, today: date, dry_run: bool) -> Optional[dict]:
    """Daily admin notice while any value stays flagged 7+ days (owner Q6); None when nothing is over the limit.
    Idempotent per calendar date and admin."""
    text = flag_notification_text(payloads, today)
    if text is None:
        return None
    title, body = text
    return _notify_admins(client, marker=flags_marker(today), title=title, body=body, dry_run=dry_run, mine=_is_flag_notice)


def render_markdown(day: str, payloads: dict, dry_run: bool, stored: str, weekly: Optional[dict],
                    flag_alarm: Optional[dict] = None, cancel_note: Optional[str] = None) -> str:
    def f(v, suffix="%"):
        return "n/a" if v is None else f"{v:.0f}{suffix}"
    n = {k: sum(1 for p in payloads.values() if p["rag"] == k) for k in acc.RAGS}
    lines = [f"## Source health {day}{' [dry run]' if dry_run else ''}", "", f"Storage: {stored}", "",
             f"**{n['red']} red, {n['amber']} amber, {n['green']} green, {n['grey']} grey** of {len(payloads)} active sources", ""]
    if weekly:
        lines += [f"Weekly notification: {weekly['title']} - sent to {weekly['notified']} admin(s), {weekly['skipped']} already had this week's", ""]
    n_over, n_src = flag_totals(payloads)
    notes = sorted({(p.get("flags") or {}).get("note") for p in payloads.values()} - {None})
    lines += [f"Flags kept unconfirmed for {FLAG_ALARM_DAYS}+ days: {n_over} on {n_src} source(s)"
              + (f" ({'; '.join(notes)})" if notes else ""), ""]
    if flag_alarm:
        lines += [f"Flag alarm: {flag_alarm['title']} - sent to {flag_alarm['notified']} admin(s), {flag_alarm['skipped']} already had today's", ""]
    notice_rows = [(sid, r) for sid, p in sorted(payloads.items()) for r in ((p.get("cancel_notices") or {}).get("rows") or [])]
    n_notices = sum((p.get("cancel_notices") or {}).get("n", 0) for p in payloads.values())
    if n_notices or cancel_note:
        lines += [f"Live rows kept on a cancellation notice: {n_notices}" + (f" ({cancel_note})" if cancel_note else ""), ""]
    if notice_rows:
        lines += ["| source | id | event | notice |", "|---|---|---|---|"]
        for sid, r in notice_rows:
            esc = lambda v: str(v or "").replace("|", "/")  # noqa: E731
            lines.append(f"| {sid} | {r['conference_id']} | {esc(r['title'])[:80]} | {esc(r['notice'])[:160]} |")
        lines.append("")
    held_rows = [(sid, p["cancel_notice_held"]) for sid, p in sorted(payloads.items()) if (p.get("cancel_notice_held") or {}).get("n")]
    if held_rows:
        lines += [f"Cancellation labels HELD (possible site-wide notice, not shown): {sum(h['n'] for _, h in held_rows)} "
                  f"on {len(held_rows)} source(s) - approve / reject with tools/held_changes.py --field cancel_notice", "",
                  "| source | held | sentence |", "|---|---|---|"]
        for sid, h in held_rows:
            s = str((h.get("sentences") or ["?"])[0]).replace("|", "/")[:120]
            lines.append(f"| {sid} | {h['n']} | {s} |")
        lines.append("")
    lines += ["| id | source | rag | live | sessions | fresh med/max d | accuracy 7n | open contradictions | flags 7d+/open | desc ok | last run | reasons |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    order = {"red": 0, "amber": 1, "green": 2, "grey": 3}
    for sid, p in sorted(payloads.items(), key=lambda kv: (order[kv[1]["rag"]], kv[0])):
        fr = p.get("freshness")
        lines.append(f"| {sid} | {p.get('source_name') or ''} | {p['rag']} | {p['live_events']} | {p['sessions']} | "
                     f"{cov._fresh_cell(fr)} | {f((p['accuracy'] or {}).get('accuracy'))} | "
                     f"{(p['contradictions'] or {}).get('open', 0)} | "
                     f"{(p.get('flags') or {}).get('over_7d', 0)}/{(p.get('flags') or {}).get('open', 0)} | {f((p['descriptions'] or {}).get('good_pct'))} | "
                     f"{((p.get('last_run') or {}).get('status')) or '-'} | {'; '.join(p['rag_reasons'])[:120]} |")
    return "\n".join(lines) + "\n"


def run(client, *, dry_run: bool, weekly: bool, out_dir: Path, source_ids: Optional[list[int]] = None,
        run_date: Optional[date] = None, inputs: Optional[dict] = None) -> dict:
    today = run_date or datetime.now(timezone.utc).date()
    now = datetime.now(timezone.utc)
    d = inputs or load_inputs(client, source_ids, today)
    payloads = build_payloads(d["sources"], d["confs"], d["sessions"], d["tiers"], d["logs"], d["checks"], d["contra"],
                              d["shapes"], d["previous"], today, now, flags=d.get("flags"), flags_note=d.get("flags_note"),
                              held=d.get("held"), venue_metric=True, venue_history=d.get("venue_history"),
                              venue_shortened=d.get("venue_shortened"), cancel_notices=d.get("cancel_notices"),
                              cancel_holds=d.get("cancel_holds"))
    store = acc.Store(client, dry_run=dry_run)
    store.upsert_source_health([store.health_row(sid, today, p["rag"], p, now) for sid, p in payloads.items()])
    if dry_run:
        stored = f"dry run: nothing written ({store.would_write['source_health']} source_health rows would be)"
    elif "source_health" in store.skipped_tables:
        stored = "source_health table missing (migration not applied): not stored"
    else:
        stored = f"{store.written['source_health']} source_health rows upserted"
    weekly_res = None
    if weekly or today.weekday() == 0:
        weekly_res = send_weekly(client, payloads, today, dry_run)
    # The flag alarm needs the whole picture: a partial --sources run must not send (and thereby use up) today's notice.
    flag_res = send_flag_alarm(client, payloads, today, dry_run) if source_ids is None else None
    md = render_markdown(today.isoformat(), payloads, dry_run, stored, weekly_res, flag_res,
                         cancel_note=d.get("cancel_notices_note"))
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"source_health-{today.isoformat()}" + ("-dryrun" if dry_run else "")
    (out_dir / f"{stem}.md").write_text(md)
    (out_dir / f"{stem}.json").write_text(json.dumps({"date": today.isoformat(), "dry_run": dry_run, "weekly": weekly_res, "flag_alarm": flag_res,
                                                      "sources": {str(k): v for k, v in payloads.items()}}, indent=2, default=str))
    return {"payloads": payloads, "markdown": md, "weekly": weekly_res, "flag_alarm": flag_res, "stored": stored, "report_path": str(out_dir / f"{stem}.md")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="write nothing to the database")
    ap.add_argument("--weekly", action="store_true", help="send the weekly admin notification now (default: Mondays UTC)")
    ap.add_argument("--sources", default="all")
    ap.add_argument("--run-date", default=None)
    ap.add_argument("--out-dir", default=str(OUT_DIR))
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    try:
        client = acc.get_client()
    except KeyError:
        print("ERROR: SUPABASE_URL / SUPABASE_KEY not set", file=sys.stderr)
        return 2
    ids = None if args.sources.strip().lower() == "all" else sorted({int(x) for x in re.split(r"[,\s]+", args.sources) if x})
    rd = date.fromisoformat(args.run_date) if args.run_date else None
    try:
        res = run(client, dry_run=args.dry_run, weekly=args.weekly, out_dir=Path(args.out_dir), source_ids=ids, run_date=rd)
    except Exception as e:  # noqa: BLE001 - a transient DB error must not turn the night red
        print(f"source health skipped: {type(e).__name__} {getattr(e, 'code', '') or ''}".rstrip())
        logger.error("source health report FAILED (%s); nothing was stored", type(e).__name__)
        return 0
    print(res["markdown"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
