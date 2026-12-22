#!/usr/bin/env python
"""Cross-source data coverage report + regression gate (read-only).

Per ACTIVE source (non-archived events only):
  fees_pct      % of events with at least one pricing tier
  abstracts_pct % of conferences + workshops with an abstract deadline or note
                (courses and on-demand rows excluded; same rule as
                remediator/detector.py)
  (TBC / TBA / "to be confirmed" venue or city = not yet published: excluded from numerator
   and denominator of all four location metrics; reported as "Location pending (TBC)")
  venue_pct     % of in-person/hybrid/unset-format events with a venue
  city_pct      % of in-person/hybrid/unset-format events with a city
                (online rows are NOT_APPLICABLE for venue and city)

Writes reports/coverage/<date>.json + .md, prints a GitHub job summary when
GITHUB_STEP_SUMMARY is set, and compares with reports/coverage/baseline.json.

Provenance line: "tiers without provenance written since 2026-10-31: N" counts pricing_tiers
rows written since the provenance migration with no evidence_identity; N > 0 is red (exit 1),
same as a regression. If the columns do not exist yet it prints "provenance columns absent".

Exit codes: 0 ok (also: DB/transport error -> "coverage check skipped"), 1 regression,
2 config error (missing SUPABASE_URL / SUPABASE_KEY).
Regression (red) = a source with >= MIN_EVENTS events whose metric is more than
MAX_DROP_PP points below the baseline on TWO consecutive daily reports (today's and
the previous report file), OR a source registered in the last RECENT_DAYS days has
no coverage entry (no live events). First run / no previous report: never red.
Sources with fewer than MIN_EVENTS events are advisory only (printed, never red).
--update-baseline rewrites the baseline from the current numbers.

Description health (owner update 3, ticket E4): `description_failing_positive_check` = the number of LIVE descriptions (every
non-archived row with a non-empty text, active source or not) that fail description_quality.describes_event, the same function the
nightly safety net (tools/description_safety_net.py) and the description writer use. It is shown in the report and is RED when > 0
(`evaluate`, independent of the baseline); a checker crash on one row counts that row as passing (a checker bug must not turn
the gate red). `description_ok_pct` is unchanged.

Freshness (Brief F1, 2026-12-08): `freshness_age_days` per source = {median, max, stale_n, oldest_id, n} of the days since each LIVE
row's last successful re-read (conferences.last_detail_at; created_at when it was never re-read). RED when any live row of a source
is > FRESHNESS_RED_DAYS (10) days old, ONLY for sources where DATA_CONTRACT_SOURCES enforcement is on (env: unset/"" = off, "all",
or comma separated ids; `contract_on`) and whose latest scrape status is not blocked/unreachable. Every other source reports the
metric without gating. Rows without the columns (before the migration) give None.

Possible duplicates (NT-1, owner night 2026-12-14): live rows grouped by source_id + title key (database.dedupe_title_key,
mirrored here as `title_key` because the CI job installs only supabase + dotenv) + start_date with more than one row are
listed under "Possible duplicates (owner review - never merged automatically)". Titles are public event names; no user
data. The section NEVER adds to the problems list (never red) and a read failure only drops the section.

Course-hub safety nets (Resus course-hub mission, 2026-12-05). Course hubs = sources with
scraper_sources.default_event_type = 'course' plus any source whose extractor sets
ALWAYS_REDETAIL. Per hub source: courses_live and sessions_future (course_sessions with
start_date >= today on its live courses). RED when sessions_future fell more than
SESSION_DROP_FRAC (40 %) AND by >= SESSION_DROP_MIN (10) sessions vs the baseline on two
consecutive daily reports. Stale-date check: a live course whose start_date is in the past
while it has no future session (and has not ended), or whose start_date is in the past
while future sessions exist (frozen parent date). RED for hub sources on two consecutive
reports, advisory for any other source. A baseline / previous report without these keys
means "no baseline": never red, never a crash.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import description_quality

MIN_EVENTS = 25  # below this a single event moves a metric by > MAX_DROP_PP: advisory only
MAX_DROP_PP = 10.0
RECENT_DAYS = 7
METRICS = ("fees_pct", "abstracts_pct", "venue_pct", "city_pct", "country_pct", "region_pct", "description_ok_pct")
UK_COUNTRY = "United Kingdom"
PAGE = 1000  # PostgREST row cap (HQ LESSONS #87)
PROVENANCE_SINCE = "2026-10-31"
SESSION_DROP_FRAC = 0.40   # course hubs: sessions_future drop that counts ...
SESSION_DROP_MIN = 10      # ... when it is also at least this many sessions

FRESHNESS_RED_DAYS = 10    # F1: a live row not successfully re-read for longer than this is red (enforced sources only)

# EV-F2 (owner 2026-12-14): sources whose problem is KNOWN and outside our control. Their freshness ("not re-read") and
# blocked / unreachable lines move to the "Known blocked (never red)" line of the report and never turn the gate red; their
# metric regressions stay red (EV-FX1 MEDIUM-4); any other source behaves exactly as before. Add an id only with the evidence for it.
KNOWN_BLOCKED = {
    69: "ERA - runner-IP block, 403 on 3/3 attempts (reports/coverage/q5_run_49125099514.md, Group G2; CLAUDE.md 'Runner blocks 2026-12-01')",
    78: "ARRS - member-gated listing, 302 to login.aspx (reports/coverage/q5_run_49125099514.md, Group H)",
    147: "AAP - runner-IP block (CLAUDE.md 'Runner blocks measured 2026-12-01')",
    159: "EANS - runner-IP block (CLAUDE.md 'Runner blocks measured 2026-12-01')",
    160: "ABN - runner-IP block (CLAUDE.md 'Runner blocks measured 2026-12-01')",
    164: "FACE - runner-IP block (CLAUDE.md 'Runner blocks measured 2026-12-01')",
    53: "Advance HE - runner-IP block (CLAUDE.md 'Runner blocks measured 2026-12-01')",
    42: "ARVO - runner-IP block (CLAUDE.md 'Runner blocks measured 2026-12-01')",
    40: "RCoA - inactive, Cloudflare blocks runner IPs (CLAUDE.md source list)",
    72: "BIASP - inactive, runner IPs challenged (CLAUDE.md wave 2c batch 1)",
}
KNOWN_BLOCKED_PREFIX = "known blocked: "
_SRC_LINE = re.compile(r"^source (\d+)\b")

REPO_ROOT = Path(__file__).resolve().parent.parent
COVERAGE_DIR = REPO_ROOT / "reports" / "coverage"
BASELINE = COVERAGE_DIR / "baseline.json"


_PLACEHOLDER = re.compile(
    r"(?<![a-z0-9])(?:t\.?\s?b\.?\s?[ca]\.?|to\s+be\s+(?:confirmed|announced|decided|determined|advised|released|published))(?![a-z0-9])")
_FILLER = {"venue", "location", "city", "place", "see", "website", "site", "web", "page", "details", "detail",
           "soon", "for", "further", "info", "information", "to", "be", "the", "and", "or", "shortly", "later",
           "in", "due", "course", "check", "back", "more", "will", "announced", "confirmed", "yet", "not", "a",
           "available", "published", "released", "at", "this", "time", "date", "dates", "online", "visit", "our"}


def is_placeholder_place(text) -> bool:
    """True when a venue/city value says the place is NOT YET PUBLISHED (TBC, TBA, to be confirmed /
    announced / decided, "venue TBC", "TBC - see website"). A real place never matches: "Tbilisi" has no
    word boundary after "tb", and "TBC Bank Arena" leaves a non-filler word behind."""
    if not isinstance(text, str) or not text.strip():
        return False
    low = text.lower().replace("\u2013", " ").replace("\u2014", " ")
    m = _PLACEHOLDER.search(low)
    if not m:
        return False
    rest = re.sub(r"[^a-z0-9 ]+", " ", low[:m.start()] + " " + low[m.end():]).split()
    return all(w in _FILLER for w in rest)


def contract_setting(env: dict | None = None) -> tuple[str, frozenset]:
    """Local reader of DATA_CONTRACT_SOURCES (a parallel ticket provides data_contract.contract_on; this tiny copy lets the
    coverage gate run without it): unset / "" -> ("off", {}), "all" -> ("all", {}), "1,2,3" -> ("ids", {1,2,3}).
    Unparseable tokens are ignored (fail closed = not enforced)."""
    raw = ((env if env is not None else os.environ).get("DATA_CONTRACT_SOURCES") or "").strip().lower()
    if not raw:
        return "off", frozenset()
    if raw == "all":
        return "all", frozenset()
    ids = set()
    for tok in re.split(r"[,\s]+", raw):
        if tok.isdigit():
            ids.add(int(tok))
    return ("ids", frozenset(ids)) if ids else ("off", frozenset())


def contract_on(source_id, env: dict | None = None) -> bool:
    mode, ids = contract_setting(env)
    if mode == "all":
        return True
    try:
        return mode == "ids" and int(source_id) in ids
    except (TypeError, ValueError):
        return False


def _parse_ts(v):
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    if isinstance(v, str) and v:
        try:
            d = datetime.fromisoformat(v.replace("Z", "+00:00"))
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def freshness_age_days(ages: list[tuple[int, float]]) -> dict | None:
    """ages = [(conference_id, days)] of one source's live rows -> {median, max, stale_n, oldest_id, n} (None when empty)."""
    if not ages:
        return None
    days = sorted(a for _, a in ages)
    mid = len(days) // 2
    med = days[mid] if len(days) % 2 else (days[mid - 1] + days[mid]) / 2
    oldest = max(ages, key=lambda x: x[1])
    return {"median": round(med, 1), "max": round(oldest[1], 1), "stale_n": sum(1 for d in days if d > FRESHNESS_RED_DAYS),
            "oldest_id": oldest[0], "n": len(days)}


def _pct(n: int, d: int):
    return round(100.0 * n / d, 1) if d else None


def description_ok(c: dict) -> bool:
    """True when the row's description has no BROKEN quality reason (strict_style=False)."""
    try:
        return description_quality.check_description(
            c.get("description"), title=c.get("conference_name") or "", start_date=c.get("start_date"),
            end_date=c.get("end_date"), city=c.get("city"), venue_name=c.get("venue_name"),
            strict_style=False).ok
    except Exception:  # noqa: BLE001 - a checker bug must not turn the gate red
        return False


def description_fails_positive_check(c: dict) -> bool:
    """True when the row has a non-empty description that fails description_quality.describes_event (the positive check)."""
    text = c.get("description")
    if not isinstance(text, str) or not text.strip():
        return False                       # nothing published: not a failing description
    try:
        return not description_quality.describes_event(text, c).ok
    except Exception:  # noqa: BLE001 - a checker bug must not turn the gate red
        return False


POSITIVE_FAIL_IDS_MAX = 200


def compute_coverage(sources: list[dict], confs: list[dict], tier_conf_ids: set, now: datetime | None = None) -> dict:
    """Pure function. sources = active scraper_sources rows; confs = non-archived rows. `now` (default: current UTC time)
    only feeds freshness_age_days, which needs conferences.last_detail_at / created_at in confs (absent -> None)."""
    acc: dict[int, dict] = {}
    for s in sources:
        acc[s["id"]] = {"name": s.get("source_name"), "society": s.get("society"),
                        "events": 0, "fee_ok": 0, "abs_n": 0, "abs_ok": 0,
                        "loc_n": 0, "venue_n": 0, "city_n": 0, "pending_n": 0,
                        "venue_ok": 0, "city_ok": 0, "country_ok": 0, "uk_n": 0, "region_ok": 0, "desc_ok": 0}
    tot = {"events": 0, "fee_ok": 0, "abs_n": 0, "abs_ok": 0,
           "loc_n": 0, "venue_n": 0, "city_n": 0, "pending_n": 0,
           "venue_ok": 0, "city_ok": 0, "country_ok": 0, "uk_n": 0, "region_ok": 0, "desc_ok": 0}
    # `country` exists only after migration 20261204000002: without the key the two place metrics are n/a
    has_country = any("country" in c for c in confs)
    # description_ok_pct: share of ALL live events whose stored description passes
    # description_quality.check_description with strict_style=False, i.e. no BROKEN reason (style-only
    # `contains_logistics` counts OK; NULL / empty is `empty` = not OK). Computed from the text, not from the
    # stored code, so it works before every row has been re-checked. n/a when `description` was not fetched.
    has_desc = any("description" in c for c in confs)
    now = now or datetime.now(timezone.utc)
    has_fresh = any("last_detail_at" in c or "created_at" in c for c in confs)
    ages: dict[int, list] = {}
    failing_ids: list[int] = []
    failing_n = 0
    failing_by_source: dict[str, int] = {}
    for c in confs:
        if has_desc and description_fails_positive_check(c):        # every live row, active source or not
            failing_n += 1
            failing_by_source[str(c.get("source_id"))] = failing_by_source.get(str(c.get("source_id")), 0) + 1
            if len(failing_ids) < POSITIVE_FAIL_IDS_MAX:
                failing_ids.append(c["id"])
        a = acc.get(c.get("source_id"))
        if a is None:
            continue
        if has_fresh:
            ref = _parse_ts(c.get("last_detail_at")) or _parse_ts(c.get("created_at"))
            if ref is not None:
                ages.setdefault(c.get("source_id"), []).append((c["id"], max(0.0, (now - ref).total_seconds() / 86400.0)))
        desc_ok = has_desc and description_ok(c)
        for t in (a, tot):
            t["events"] += 1
            if desc_ok:
                t["desc_ok"] += 1
            if c["id"] in tier_conf_ids:
                t["fee_ok"] += 1
            if c.get("event_type") in ("conference", "workshop") and not c.get("is_on_demand"):
                t["abs_n"] += 1
                if c.get("abstract_deadline") or c.get("abstract_deadline_note"):
                    t["abs_ok"] += 1
            if (c.get("event_format") or "").lower() in ("in_person", "hybrid", ""):
                # TBC / TBA / "to be confirmed" = not yet published, not missing: out of numerator AND
                # denominator, like online rows. A TBC venue with a real city still counts the city.
                sched = c.get("schedule_type")
                if sched == "none_published":
                    continue                      # the organiser publishes no sessions or centres: nothing to publish
                if sched == "local_centres" or (c.get("location_count") or 0) > 1:
                    # Dates / places are set by local centres or the course runs at several places: its locations
                    # live elsewhere (course_centres / sessions), so venue, city, country and region are PUBLISHED
                    # even though the parent row holds none of them (RDISP D2d). Columns absent before the
                    # migration (key missing) fall through to the ordinary rule.
                    t["loc_n"] += 1
                    t["city_n"] += 1
                    t["venue_n"] += 1
                    t["venue_ok"] += 1
                    t["city_ok"] += 1
                    t["country_ok"] += 1
                    if c.get("country") in (None, "", UK_COUNTRY):
                        t["uk_n"] += 1
                        t["region_ok"] += 1
                    continue
                v_tbc = is_placeholder_place(c.get("venue_name"))
                c_tbc = is_placeholder_place(c.get("city"))
                if c_tbc or (v_tbc and not c.get("city")):
                    t["pending_n"] += 1          # place unknown: no location metric for this row
                    continue
                t["loc_n"] += 1
                t["city_n"] += 1
                if not v_tbc:
                    t["venue_n"] += 1
                    if c.get("venue_name"):
                        t["venue_ok"] += 1
                if c.get("city"):
                    t["city_ok"] += 1
                if c.get("country"):
                    t["country_ok"] += 1
                if c.get("country") == UK_COUNTRY:
                    t["uk_n"] += 1
                    if c.get("region"):
                        t["region_ok"] += 1

    def fmt(a):
        return {"events": a["events"],
                "fees_pct": _pct(a["fee_ok"], a["events"]),
                "abstracts_pct": _pct(a["abs_ok"], a["abs_n"]), "abstracts_n": a["abs_n"],
                "venue_pct": _pct(a["venue_ok"], a["venue_n"]),
                "city_pct": _pct(a["city_ok"], a["city_n"]), "location_n": a["loc_n"],
                "location_pending_n": a["pending_n"],
                # country_pct: in-person/hybrid/unset rows with a country; region_pct: of those whose
                # country is the United Kingdom, the share with a region (None until `country` exists)
                "country_pct": _pct(a["country_ok"], a["loc_n"]) if has_country else None,
                "region_pct": _pct(a["region_ok"], a["uk_n"]) if has_country else None,
                "uk_location_n": a["uk_n"],
                "description_ok_pct": _pct(a["desc_ok"], a["events"]) if has_desc else None}

    out = {}
    for sid, a in acc.items():
        row = fmt(a)
        row["name"], row["society"] = a["name"], a["society"]
        row["freshness_age_days"] = freshness_age_days(ages.get(sid, [])) if has_fresh else None
        out[str(sid)] = row
    totals = fmt(tot)
    totals["freshness_age_days"] = freshness_age_days([x for v in ages.values() for x in v]) if has_fresh else None
    totals["description_failing_positive_check"] = failing_n if has_desc else None
    return {"sources": out, "totals": totals, "description_failing_ids": failing_ids,
            "description_failing_by_source": failing_by_source}


def recent_source_ids(sources: list[dict], now: datetime, days: int = RECENT_DAYS) -> list[int]:
    cutoff = now - timedelta(days=days)
    ids = []
    for s in sources:
        v = s.get("created_at")
        if not v:
            continue
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        if d >= cutoff:
            ids.append(s["id"])
    return sorted(ids)


def needs_coverage(recent_ids: list[int], latest_status: dict[int, str | None]) -> list[int]:
    """Recent sources whose missing coverage entry is a real problem. A new source with no
    live events is NOT a regression when its latest scrape ended `success` (0 cards is only
    recorded as success when the extractor verified the listing empty — between-editions
    congress sites such as ACR 152 / FACE 164, 2026-11-14) or when it was `blocked` /
    `unreachable` (a transient access problem the scrape job already reports). It IS a
    problem when the latest run `failed` or the source has never been scraped."""
    return [sid for sid in recent_ids
            if latest_status.get(sid) not in ("success", "partial", "blocked", "unreachable")]


def latest_log_status(cl, ids: list[int]) -> dict[int, str | None]:
    out: dict[int, str | None] = {}
    for sid in ids:
        try:
            rows = (cl.table("scraper_logs").select("status").eq("source_id", sid)
                    .order("id", desc=True).limit(1).execute().data)
        except Exception:  # noqa: BLE001 — unknown status keeps the strict rule
            rows = []
        out[sid] = rows[0]["status"] if rows else None
    return out


def _drops(baseline: dict | None, current: dict, min_events: int | None, max_events: int | None = None):
    """{(sid, metric): (bv, nv, events, name)} for metrics more than MAX_DROP_PP under baseline."""
    out = {}
    base = (baseline or {}).get("sources", {})
    for sid, e in (current or {}).get("sources", {}).items():
        b = base.get(sid)
        n = e.get("events") or 0
        if not b or (min_events is not None and n < min_events) or (max_events is not None and n >= max_events):
            continue
        for m in METRICS:
            if m == "abstracts_pct":      # most events have no call: fewer notes is no regression (abstract_nightly.py)
                continue
            nv, bv = e.get(m), b.get(m)
            if nv is None or bv is None:
                continue
            if bv - nv > MAX_DROP_PP:
                out[(sid, m)] = (bv, nv, n, e.get("name"))
    return out


def evaluate_freshness(current: dict, latest_status: dict | None = None, enforced=None) -> tuple[list[str], list[str]]:
    """(problems, advisories) for freshness_age_days. RED: a source whose enforcement is on (`enforced(source_id)`,
    default `contract_on`, i.e. DATA_CONTRACT_SOURCES) has a live row older than FRESHNESS_RED_DAYS and its latest scrape status
    is not blocked/unreachable (those sources already have their own alarms). Everything else is reported, never red; the
    advisory is ONE summary line, not one per source."""
    enforced = enforced or contract_on
    latest_status = latest_status or {}
    problems: list[str] = []
    unenforced = 0
    for sid, e in sorted((current or {}).get("sources", {}).items(), key=lambda kv: int(kv[0])):
        f = e.get("freshness_age_days")
        if not f or not f.get("stale_n"):
            continue
        if latest_status.get(int(sid)) in ("blocked", "unreachable"):
            continue
        if enforced(int(sid)):
            problems.append(f"source {sid} ({e.get('name')}): {f['stale_n']} live row(s) not re-read for > {FRESHNESS_RED_DAYS} days "
                            f"(max {f['max']:.1f} d, oldest event {f['oldest_id']})")
        else:
            unenforced += 1
    adv = ([f"freshness: {unenforced} source(s) have live rows older than {FRESHNESS_RED_DAYS} days "
            f"(not enforced: DATA_CONTRACT_SOURCES does not name them)"] if unenforced else [])
    return problems, adv


def evaluate(baseline: dict | None, current: dict, recent_ids: list[int],
             previous: dict | None = None, latest_status: dict | None = None, enforced=None) -> tuple[list[str], list[str]]:
    """(regressions, advisories). A regression needs the same drop vs the baseline on
    today's report AND the previous one; a single-day dip, or no previous report,
    is advisory. Small sources (< MIN_EVENTS) are always advisory. Freshness (F1) is red per
    `evaluate_freshness` (`latest_status` = {source_id: latest scrape status}, `enforced` = predicate)."""
    problems: list[str] = []
    advisories: list[str] = []
    cur = current["sources"]
    for sid in recent_ids:
        e = cur.get(str(sid))
        if not e or not e["events"]:
            problems.append(f"source {sid}: registered in the last {RECENT_DAYS} days but has no coverage entry (no live events)")
    prev_drops = _drops(baseline, previous, MIN_EVENTS) if previous else None
    for (sid, m), (bv, nv, n, name) in _drops(baseline, current, MIN_EVENTS).items():
        msg = f"source {sid} ({name}): {m} fell {bv:.1f}% -> {nv:.1f}% (-{bv - nv:.1f} pp, {n} events)"
        if prev_drops is not None and (sid, m) in prev_drops:
            problems.append(msg + " on 2 consecutive reports")
        else:
            advisories.append(msg + (" (first day below threshold)" if prev_drops is not None
                                     else " (no previous report to confirm)"))
    for (sid, m), (bv, nv, n, name) in _drops(baseline, current, None, MIN_EVENTS).items():
        advisories.append(f"source {sid} ({name}): {m} fell {bv:.1f}% -> {nv:.1f}% "
                          f"(-{bv - nv:.1f} pp, only {n} events: advisory)")
    hp, ha = evaluate_course_hubs(baseline, current, previous)
    fp, fa = evaluate_freshness(current, latest_status, enforced)
    hp, ha = hp + fp, ha + fa
    n_fail = (current.get("totals") or {}).get("description_failing_positive_check")
    if n_fail:                  # RED while any live description fails the positive check (no baseline, no second report needed)
        problems.append(f"live descriptions failing the positive check: {n_fail}")
    problems, advisories = problems + hp, advisories + ha
    return split_known_blocked(problems, advisories)


# EV-FX1 MEDIUM-4: only the lines a known block EXPLAINS move - freshness ("not re-read") and blocked / unreachable lines.
# A metric regression (venue / fees / city ... fell), a course-hub stale date or any other line of a known-blocked source
# stays where it was (red stays red): the block does not explain wrong or missing data on rows that were read.
_KNOWN_BLOCKED_KIND = re.compile(r"not re-read|\bblocked\b|\bunreachable\b", re.I)


def _known_blocked_line(line: str) -> bool:
    m = _SRC_LINE.match(line)
    return bool(m) and int(m.group(1)) in KNOWN_BLOCKED and bool(_KNOWN_BLOCKED_KIND.search(line))


def split_known_blocked(problems: list[str], advisories: list[str]) -> tuple[list[str], list[str]]:
    """EV-F2 / EV-FX1: a freshness or blocked / unreachable line about a KNOWN_BLOCKED source ("source N ...") is never
    red: it moves to the advisories with the KNOWN_BLOCKED_PREFIX tag (the report prints them on the "Known blocked (never
    red)" line). Every other line - a known-blocked source's metric regression included - is unchanged."""
    keep: list[str] = []
    moved: list[str] = []
    for p in problems:
        if _known_blocked_line(p):
            moved.append(KNOWN_BLOCKED_PREFIX + p)
        else:
            keep.append(p)
    adv = [KNOWN_BLOCKED_PREFIX + a if _known_blocked_line(a) else a for a in advisories]
    return keep, adv + moved


def course_hub_ids(sources: list[dict]) -> list[int]:
    """Ids of active course-hub sources: default_event_type == 'course', or the registered
    extractor class sets ALWAYS_REDETAIL (the extractor import is optional: a failure only
    narrows detection to the DB flag)."""
    ids = {s["id"] for s in sources if s.get("default_event_type") == "course"}
    try:
        from extractors import EXTRACTOR_REGISTRY
        active = {s["id"] for s in sources}
        for sid, cls in EXTRACTOR_REGISTRY.items():
            if sid in active and getattr(cls, "ALWAYS_REDETAIL", False):
                ids.add(sid)
    except Exception:  # noqa: BLE001
        pass
    return sorted(ids)


def stale_shape(course: dict, future_ids: set, today: str):
    """'past_no_future' / 'frozen_parent' / None for one live course row."""
    if course.get("archived") or course.get("is_on_demand"):
        return None
    start = course.get("start_date")
    if not start or start >= today:
        return None
    if course["id"] in future_ids:
        return "frozen_parent"          # parent date in the past while future sessions exist
    end = course.get("end_date")
    if end and end >= today:
        return None                      # multi-day course still running
    return "past_no_future"


def compute_course_hubs(hub_ids: list[int], confs: list[dict], future_sessions: list[dict],
                        today: str) -> dict:
    """Pure. confs = non-archived rows (id, source_id, event_type, start_date, end_date, ...);
    future_sessions = course_sessions rows (course_id, start_date) already filtered to
    start_date >= today. Returns {"hub": {sid: {courses_live, sessions_future}},
    "stale": {sid: [{"id", "shape"}]}} (stale covers every source's course rows)."""
    hubs = set(hub_ids)
    per_course: dict = {}
    for r in future_sessions:
        if (r.get("start_date") or "") >= today:
            per_course[r["course_id"]] = per_course.get(r["course_id"], 0) + 1
    future_ids = set(per_course)
    hub = {sid: {"courses_live": 0, "sessions_future": 0} for sid in hubs}
    stale: dict = {}
    for c in confs:
        sid = c.get("source_id")
        is_course = c.get("event_type") == "course"
        if sid in hubs and (is_course or c["id"] in future_ids):
            hub[sid]["courses_live"] += 1
            hub[sid]["sessions_future"] += per_course.get(c["id"], 0)
        if is_course or sid in hubs:
            shape = stale_shape(c, future_ids, today)
            if shape:
                stale.setdefault(sid, []).append({"id": c["id"], "shape": shape})
    return {"hub": hub, "stale": {k: sorted(v, key=lambda x: x["id"]) for k, v in stale.items()}}


def attach_course_hubs(current: dict, hubs: dict) -> None:
    """Merge compute_course_hubs output into a compute_coverage result (JSON-safe keys)."""
    for sid, h in hubs["hub"].items():
        e = current["sources"].get(str(sid))
        if e is not None:
            e["course_hub"] = True
            e["courses_live"] = h["courses_live"]
            e["sessions_future"] = h["sessions_future"]
    current["course_hub_ids"] = sorted(hubs["hub"])
    current["stale_courses"] = {str(k): v for k, v in hubs["stale"].items()}


def _session_drops(baseline: dict | None, current: dict | None) -> dict:
    """{sid: (base, now, name)} for hub sources whose sessions_future fell by more than
    SESSION_DROP_FRAC and by >= SESSION_DROP_MIN. Missing keys = no baseline = no drop."""
    out = {}
    base = (baseline or {}).get("sources", {})
    for sid, e in (current or {}).get("sources", {}).items():
        b = base.get(sid) or {}
        nv, bv = e.get("sessions_future"), b.get("sessions_future")
        if not isinstance(nv, int) or not isinstance(bv, int) or bv <= 0:
            continue
        if bv - nv >= SESSION_DROP_MIN and (bv - nv) > SESSION_DROP_FRAC * bv:
            out[sid] = (bv, nv, e.get("name"))
    return out


def evaluate_course_hubs(baseline: dict | None, current: dict,
                         previous: dict | None = None) -> tuple[list[str], list[str]]:
    """(regressions, advisories) for the course-hub safety nets."""
    problems: list[str] = []
    advisories: list[str] = []
    prev_drops = _session_drops(baseline, previous) if previous else None
    for sid, (bv, nv, name) in sorted(_session_drops(baseline, current).items(), key=lambda kv: int(kv[0])):
        msg = (f"course hub {sid} ({name}): future sessions fell {bv} -> {nv} "
               f"(-{bv - nv}, -{100.0 * (bv - nv) / bv:.0f}%)")
        if prev_drops is not None and sid in prev_drops:
            problems.append(msg + " on 2 consecutive reports")
        else:
            advisories.append(msg + (" (first day below threshold)" if prev_drops is not None
                                     else " (no previous report to confirm)"))
    hubs = {str(i) for i in current.get("course_hub_ids") or []}
    prev_stale = (previous or {}).get("stale_courses") if previous else None
    for sid, rows in sorted((current.get("stale_courses") or {}).items(), key=lambda kv: int(kv[0])):
        if not rows:
            continue
        ids = ", ".join(f"{r['id']} ({r['shape']})" for r in rows[:25]) + (" ..." if len(rows) > 25 else "")
        msg = f"source {sid}: {len(rows)} live course(s) with a stale date: {ids}"
        if sid not in hubs:
            advisories.append(msg + " (not a course hub: advisory)")
        elif prev_stale is not None and prev_stale.get(sid):
            problems.append(msg + " on 2 consecutive reports")
        else:
            advisories.append(msg + (" (first day)" if prev_stale is not None
                                     else " (no previous report to confirm)"))
    return problems, advisories


def compare(baseline: dict | None, current: dict, recent_ids: list[int],
            previous: dict | None = None) -> list[str]:
    """Regression messages only (empty = pass)."""
    return evaluate(baseline, current, recent_ids, previous)[0]


def load_previous(out_dir: Path, day: str) -> dict | None:
    """Latest dated report in out_dir strictly before `day`, or None."""
    best = None
    for p in out_dir.glob("????-??-??.json"):
        if p.stem < day and (best is None or p.stem > best.stem):
            best = p
    if best is None:
        return None
    try:
        return json.loads(best.read_text())
    except (OSError, ValueError):
        return None


def provenance_check(client, since: str = PROVENANCE_SINCE) -> tuple[str, int]:
    """(report line, N). N = pricing_tiers written on/after `since` with evidence_identity NULL;
    N is 0 when the columns are absent or the query fails (the line says so, never red)."""
    try:
        res = (client.table("pricing_tiers").select("id", count="exact")
               .gte("written_at", since).is_("evidence_identity", "null").limit(1).execute())
        n = res.count if getattr(res, "count", None) is not None else len(res.data or [])
        return f"tiers without provenance written since {since}: {n}", int(n)
    except Exception as e:  # noqa: BLE001
        text = f"{getattr(e, 'code', '')} {e}"
        if any(m in text for m in ("42703", "does not exist", "evidence_identity", "written_at")):
            return "provenance columns absent", 0
        return f"provenance check skipped ({type(e).__name__}: {str(e)[:120]})", 0


_TITLE_KEY_RX = re.compile(r"[^0-9a-z]+")
DUPLICATE_GROUPS_SHOWN = 200   # report size guard; the count line always gives the full totals


def title_key(title) -> str:
    """Same rule as database.dedupe_title_key (equivalence-tested): case, accents, whitespace and punctuation ignored,
    '&' reads as 'and'; '' for an empty title."""
    t = unicodedata.normalize("NFKD", str(title or "")).casefold().replace("&", " and ")
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    return " ".join(_TITLE_KEY_RX.sub(" ", t).split())


def possible_duplicates(confs: list[dict]) -> list[dict]:
    """NT-1: live rows of one source with the same title key and start date (> 1 row). Report-only, never merged,
    never red. [{source_id, start_date, ids, title}] sorted by source id, date, title."""
    groups: dict[tuple, list[dict]] = {}
    for c in confs:
        if c.get("archived"):
            continue
        tk, sd, sid = title_key(c.get("conference_name")), str(c.get("start_date") or "")[:10], c.get("source_id")
        if not tk or not sd or sid is None:
            continue
        groups.setdefault((int(sid), sd, tk), []).append(c)
    out = []
    for (sid, sd, tk), rows in groups.items():
        if len(rows) < 2:
            continue
        ids = sorted(int(r["id"]) for r in rows)
        title = next((str(r.get("conference_name") or "") for r in rows if int(r["id"]) == ids[0]), "")
        out.append({"source_id": sid, "start_date": sd, "ids": ids, "title": title})
    return sorted(out, key=lambda g: (g["source_id"], g["start_date"], g["title"].casefold(), g["ids"]))


def render_possible_duplicates(groups: list[dict] | None) -> list[str]:
    if groups is None:
        return []
    srcs = len({g["source_id"] for g in groups})
    lines = ["", "**Possible duplicates (owner review — never merged automatically):** "
             + (f"{len(groups)} group(s) across {srcs} source(s) — same source, same title, same start date"
                if groups else "none")]
    if groups:
        lines += ["", "| source | start date | ids | title |", "|---|---|---|---|"]
        for g in groups[:DUPLICATE_GROUPS_SHOWN]:
            t = g["title"].replace("|", "/").replace("\n", " ")[:120]
            lines.append(f"| {g['source_id']} | {g['start_date']} | {', '.join(str(i) for i in g['ids'])} | {t} |")
        if len(groups) > DUPLICATE_GROUPS_SHOWN:
            lines.append(f"| … | | | {len(groups) - DUPLICATE_GROUPS_SHOWN} more group(s) in the JSON report |")
    return lines


def _fresh_cell(f) -> str:
    return "-" if not f else f"{f['median']:.1f}/{f['max']:.1f}"


def render_markdown(current: dict, problems: list[str], day: str, advisories: list[str] | None = None,
                    provenance: str | None = None) -> str:
    def f(v):
        return "n/a" if v is None else f"{v:.0f}%"
    t = current["totals"]
    lines = [f"## Coverage report {day}", "",
             f"Global: {t['events']} events | fees {f(t['fees_pct'])} | abstracts {f(t['abstracts_pct'])} "
             f"| venue {f(t['venue_pct'])} | city {f(t['city_pct'])} | country {f(t.get('country_pct'))} "
             f"| UK region {f(t.get('region_pct'))} | descriptions ok {f(t.get('description_ok_pct'))}",
             f"Location pending (TBC): {t.get('location_pending_n', 0)} events"]
    tf = t.get("freshness_age_days")
    if tf:
        lines.append(f"Freshness (days since last successful re-read): median {tf['median']:.1f}, max {tf['max']:.1f}, "
                     f"{tf['stale_n']} live row(s) over {FRESHNESS_RED_DAYS} days (gate enforced only where DATA_CONTRACT_SOURCES applies)")
    nf = t.get("description_failing_positive_check")
    lines.append("Live descriptions failing the positive check: " + ("n/a" if nf is None else str(nf)) + " (must be 0)")
    ids = current.get("description_failing_ids") or []
    if nf:
        by = current.get("description_failing_by_source") or {}
        lines.append("  by source: " + ", ".join(f"{k}: {v}" for k, v in sorted(by.items(), key=lambda kv: -kv[1])[:15])
                     + "; ids: " + ", ".join(str(i) for i in ids[:30]) + (" ..." if len(ids) > 30 or nf > len(ids) else ""))
    lines.append("")
    lines += ["**Regressions:** " + ("none" if not problems else ""), ""]
    lines += [f"- {p}" for p in problems]
    if provenance:
        lines += ["", f"**Provenance:** {provenance}"]
    kb = [a[len(KNOWN_BLOCKED_PREFIX):] for a in (advisories or []) if a.startswith(KNOWN_BLOCKED_PREFIX)]
    advisories = [a for a in (advisories or []) if not a.startswith(KNOWN_BLOCKED_PREFIX)]
    if kb:
        lines += ["", "**Known blocked (never red):** " + "; ".join(kb)]
    if advisories:
        lines += ["", "**Advisory (never red):**", ""] + [f"- {a}" for a in advisories]
    lines += render_possible_duplicates(current.get("possible_duplicates"))
    stale = current.get("stale_courses") or {}
    if stale:
        lines += ["", "**Stale course dates (live course, next date already past):**", ""]
        for sid, rows in sorted(stale.items(), key=lambda kv: int(kv[0])):
            tag = "hub" if int(sid) in (current.get("course_hub_ids") or []) else "advisory"
            lines.append(f"- source {sid} ({tag}): " + ", ".join(f"{r['id']} ({r['shape']})" for r in rows))
    lines += ["", "| id | source | events | fees | abstracts | venue | city | country | UK region | descriptions ok | location pending (TBC) | courses live | future sessions | freshness med/max d |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for sid, e in sorted(current["sources"].items(), key=lambda kv: int(kv[0])):
        lines.append(f"| {sid} | {e.get('name') or ''} | {e['events']} | {f(e['fees_pct'])} | "
                     f"{f(e['abstracts_pct'])} | {f(e['venue_pct'])} | {f(e['city_pct'])} | "
                     f"{f(e.get('country_pct'))} | {f(e.get('region_pct'))} | {f(e.get('description_ok_pct'))} | "
                     f"{e.get('location_pending_n', 0)} | "
                     f"{e.get('courses_live', '-')} | {e.get('sessions_future', '-')} | {_fresh_cell(e.get('freshness_age_days'))} |")
    return "\n".join(lines) + "\n"


def _fetch_all(client, table: str, cols: str, order: str = "id", **eq) -> list[dict]:
    rows, start = [], 0
    while True:
        q = client.table(table).select(cols).order(order)
        for k, v in eq.items():
            q = q.eq(k, v)
        batch = q.range(start, start + PAGE - 1).execute().data or []
        rows += batch
        if len(batch) < PAGE:
            return rows
        start += PAGE


def _fetch_future_sessions(client, today: str) -> list[dict]:
    rows, start = [], 0
    while True:
        batch = (client.table("course_sessions").select("id,course_id,start_date").gte("start_date", today)
                 .order("id").range(start, start + PAGE - 1).execute().data or [])
        rows += batch
        if len(batch) < PAGE:
            return rows
        start += PAGE


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--update-baseline", action="store_true")
    ap.add_argument("--out-dir", default=str(COVERAGE_DIR))
    ap.add_argument("--baseline", default=str(BASELINE))
    args = ap.parse_args()
    try:
        from dotenv import load_dotenv
        load_dotenv(Path(__file__).resolve().parent / ".env")
    except ImportError:
        pass
    url, key = os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY")
    if not url or not key:
        print("ERROR: SUPABASE_URL / SUPABASE_KEY not set", file=sys.stderr)
        return 2
    try:
        from supabase import create_client
        cl = create_client(url, key)
        sources = _fetch_all(cl, "scraper_sources", "id,source_name,society,active,created_at,default_event_type", active=True)
        cols = ("id,source_id,event_type,event_format,venue_name,city,region,abstract_deadline,"
                "abstract_deadline_note,is_on_demand")
        try:
            # schedule_type / location_count exist after migration 20261205000004 (RDISP): feature-detected
            confs = _fetch_all(cl, "conferences", cols + ",country,schedule_type,location_count", archived=False)
        except Exception:  # noqa: BLE001 - new columns not migrated yet
            try:
                confs = _fetch_all(cl, "conferences", cols + ",country", archived=False)
            except Exception:  # noqa: BLE001 - `country` column not migrated yet: place metrics are n/a
                confs = _fetch_all(cl, "conferences", cols, archived=False)
        try:  # description text for description_ok_pct; any failure = metric n/a, never red
            desc = {r["id"]: r for r in _fetch_all(
                cl, "conferences", "id,conference_name,start_date,end_date,city,venue_name,description", archived=False)}
            confs = [{**c, **{k: v for k, v in desc.get(c["id"], {}).items() if k != "id"}} for c in confs]
            for c in confs:
                c.setdefault("description", None)
        except Exception:  # noqa: BLE001
            pass
        try:  # freshness inputs (F1); any failure = metric n/a, never red
            fr = {r["id"]: r for r in _fetch_all(cl, "conferences", "id,last_detail_at,created_at", archived=False)}
            confs = [{**c, **{k: v for k, v in fr.get(c["id"], {}).items() if k != "id"}} for c in confs]
        except Exception:  # noqa: BLE001
            pass
        tiers = {r["conference_id"] for r in _fetch_all(cl, "pricing_tiers", "id,conference_id")}
        today = date.today().isoformat()
        hub_ids = course_hub_ids(sources)
        hub_confs = _fetch_all(cl, "conferences", "id,source_id,event_type,start_date,end_date,archived,is_on_demand",
                               archived=False)
        future_sessions = _fetch_future_sessions(cl, today)
        try:  # NT-1 possible duplicates: any failure = section absent, never red
            dup_confs = _fetch_all(cl, "conferences", "id,source_id,conference_name,start_date,archived", archived=False)
        except Exception:  # noqa: BLE001
            dup_confs = None
        prov_line, prov_n = provenance_check(cl)
    except Exception as e:
        # A transient DB / network error says nothing about coverage: never red.
        msg = f"coverage check skipped: could not read Supabase ({type(e).__name__}: {str(e)[:200]})"
        print(msg)
        summ = os.getenv("GITHUB_STEP_SUMMARY")
        if summ:
            try:
                with open(summ, "a", encoding="utf-8") as fh:
                    fh.write(msg + "\n")
            except OSError:
                pass
        return 0

    now = datetime.now(timezone.utc)
    day = date.today().isoformat()
    current = compute_coverage(sources, confs, tiers)
    current["date"] = day
    attach_course_hubs(current, compute_course_hubs(hub_ids, hub_confs, future_sessions, today))
    if dup_confs is not None:   # NT-1: report-only, never added to problems
        current["possible_duplicates"] = possible_duplicates(dup_confs)
    bp = Path(args.baseline)
    baseline = json.loads(bp.read_text()) if bp.exists() else None
    previous = load_previous(Path(args.out_dir), day)
    recent = recent_source_ids(sources, now)
    recent = needs_coverage(recent, latest_log_status(cl, recent))
    stale_ids = [int(sid) for sid, e in current["sources"].items()
                 if (e.get("freshness_age_days") or {}).get("stale_n") and contract_on(int(sid))]
    problems, advisories = evaluate(baseline, current, recent, previous,
                                    latest_status=latest_log_status(cl, stale_ids) if stale_ids else None)
    if prov_n > 0:
        problems.append(prov_line)      # red, same mechanism as a regression
    if baseline is None:
        print("NOTE: no baseline file; regression comparison skipped")

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    current["regressions"] = problems
    current["advisories"] = advisories
    (out / f"{day}.json").write_text(json.dumps(current, indent=2))
    md = render_markdown(current, problems, day, advisories, provenance=prov_line)
    (out / f"{day}.md").write_text(md)
    print(md)
    summ = os.getenv("GITHUB_STEP_SUMMARY")
    if summ:
        with open(summ, "a", encoding="utf-8") as fh:
            fh.write(md)
    if args.update_baseline:
        clean = {k: v for k, v in current.items() if k not in ("regressions", "advisories", "stale_courses",
                                                           "description_failing_ids", "description_failing_by_source",
                                                           "possible_duplicates")}
        bp.write_text(json.dumps(clean, indent=2))
        print(f"baseline updated: {bp}")
        return 0
    for p in problems:
        print("REGRESSION", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
