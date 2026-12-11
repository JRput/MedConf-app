#!/usr/bin/env python
"""Contradiction scan (Brief F5): cheap whole-DB checks for facts that cannot all be true. No fetching.

Run:
  python contradiction_scan.py [--dry-run] [--no-fail] [--run-id ID] [--out-dir DIR]

Reads every live (archived = false) conference, all course_sessions, all pricing_tiers and the archived courses, counts
each reason code per source with the row ids, stores the counts in `contradiction_runs` (through accuracy_store), compares
with the previous run and goes RED (exit 1) when any gating code increased for any source, naming the NEW row ids.
`stale_detail` is counted and reported separately and never gates. First run (no previous run) is a baseline: never red.
`--dry-run` writes nothing to the database (reports under reports/accuracy/ are still written). `--no-fail` = advisory.

Reason codes
  past_live                  live row whose LAST date is already past (course: latest session, else end/start date;
                             event: end_date, else start_date)
  archived_course_future      archived course that still has a session starting today or later
  online_physical_venue      event_format 'online' with a physical venue_name / city
  description_year_mismatch  description names an older edition year than the event (description_quality
                             `wrong_edition`), or the title carries an edition year the event's dates do not
  fee_label_denylist         a pricing tier whose label is not a ticket category (hotel, dinner, refund, membership ...)
  abstract_deadline_shared   the same abstract deadline on >= 5 live events of one source (site-wide deadline)
  start_after_end            start_date later than end_date
  cpd_out_of_range           cpd_points <= 0, or more than 10 per event day
  duplicate_across_sources   same normalised title in two sources with start dates within 3 days
  stale_detail               live row whose last successful re-read (last_detail_at) is more than 10 days old
                             (reported separately, NOT part of the increase gate)

Row ids and titles only: no personal data in the reports.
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
from typing import Any, Iterable, Optional

import accuracy_store as acc
import fee_rules

logger = logging.getLogger("contradiction_scan")

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "reports" / "accuracy"

GATING_CODES = ("past_live", "archived_course_future", "online_physical_venue", "description_year_mismatch",
                "fee_label_denylist", "abstract_deadline_shared", "start_after_end", "cpd_out_of_range",
                "duplicate_across_sources")
SEPARATE_CODES = ("stale_detail",)
ALL_CODES = GATING_CODES + SEPARATE_CODES

SHARED_DEADLINE_MIN = 5
CPD_PER_DAY_MAX = 10
DUP_DAYS = 3
STALE_DAYS = 10
NO_SOURCE = 0            # contradiction_runs.source_id for live rows with no source (the NULL source_id row = totals)

_ONLINE_RX = re.compile(r"\b(?:online|virtual|zoom|teams|webinar|webcast|remote|live ?stream|youtube|digital|"
                        r"on-?demand|n/?a)\b", re.I)


# --------------------------------------------------------------------- helpers

def _d(v) -> Optional[date]:
    if isinstance(v, date) and not isinstance(v, datetime):
        return v
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, str) and len(v) >= 10:
        try:
            return date.fromisoformat(v[:10])
        except ValueError:
            return None
    return None


def _ts(v) -> Optional[datetime]:
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    if isinstance(v, str) and v:
        try:
            t = datetime.fromisoformat(v.replace("Z", "+00:00"))
            return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def _sid(row: dict) -> int:
    s = row.get("source_id")
    return int(s) if s is not None else NO_SOURCE


def normalise_title(title: Any) -> str:
    """Lower-case, punctuation-free, 'the'-free title used for the duplicate key."""
    t = re.sub(r"[^a-z0-9 ]+", " ", str(title or "").lower().replace("&", " and "))
    return " ".join(w for w in t.split() if w != "the")


# "Non-sponsors industry rate" names who the ticket is for, not a sponsor package. fee_rules' sponsor rule does not make that
# distinction (reported to the foreman: the contract writer refuses such a label); the scan stays as lenient as its test.
_NON_SPONSOR_RX = re.compile(r"(?i)\bnon[- ]?(?:sponsor|exhibitor)s?\b|\bnot (?:sponsor|exhibit)\w*")


def _amt(v: Any) -> Optional[float]:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def fee_label_denied(label: Any, row: Optional[dict] = None, amount: Optional[float] = None) -> bool:
    """True when a tier label names something that is not a ticket category: fee_rules.deny_reason, the one deny-list the
    contract writer and this scan share (phrases that only describe what a genuine ticket includes - '(incl. networking
    dinner)' - or who it is for - 'non-sponsors rate' - are removed first by fee_rules; a social event may sell dinner tickets)."""
    if not label:
        return False
    text = _NON_SPONSOR_RX.sub(" ", str(label))
    return fee_rules.deny_reason(text, social_event=fee_rules._is_social(row), amount=amount) is not None


def last_date(row: dict, sessions: list[dict]) -> Optional[date]:
    """The last date of a live row: courses with sessions use the latest session end (or start); everything else
    end_date, else start_date."""
    if row.get("event_type") == "course" and sessions:
        ds = [_d(s.get("end_date")) or _d(s.get("start_date")) for s in sessions]
        ds = [x for x in ds if x]
        if ds:
            return max(ds)
    return _d(row.get("end_date")) or _d(row.get("start_date"))


def _title_years(title: str) -> list[int]:
    return [int(y) for y in re.findall(r"\b(20\d\d)\b", title or "")]


def year_mismatch(row: dict) -> bool:
    start, end = _d(row.get("start_date")), _d(row.get("end_date"))
    years = {x.year for x in (start, end) if x}
    if not years or row.get("is_on_demand"):
        return False
    ty = _title_years(row.get("conference_name") or "")
    if ty and not (set(ty) & years):
        # "ESOC 2027" on an event dated 2026 (a one-year slip across New Year is still a mismatch worth listing)
        return True
    desc = row.get("description")
    if isinstance(desc, str) and desc.strip():
        try:
            import description_quality
            r = description_quality.check_description(
                desc, title=row.get("conference_name") or "", start_date=row.get("start_date"),
                end_date=row.get("end_date"), city=row.get("city"), venue_name=row.get("venue_name"),
                strict_style=False)
            return (not r.ok) and r.reason == "wrong_edition"
        except Exception:  # noqa: BLE001 - a checker bug must not break the scan
            return False
    return False


# --------------------------------------------------------------------- the pure scan

def scan(live: list[dict], sessions: list[dict], tiers: list[dict], archived_courses: list[dict],
         today: date, now: Optional[datetime] = None) -> dict[str, dict[int, list[int]]]:
    """Pure. Returns {reason_code: {source_id: sorted row ids}} (only non-empty entries).
    live = non-archived conference rows; sessions = ALL course_sessions rows (course_id, start_date, end_date);
    tiers = pricing_tiers rows (conference_id, tier_label); archived_courses = archived course rows (id, source_id)."""
    now = now or datetime.now(timezone.utc)
    found: dict[str, dict[int, set]] = {c: defaultdict(set) for c in ALL_CODES}

    by_course: dict[int, list[dict]] = defaultdict(list)
    future_course_ids: set = set()
    for s in sessions:
        by_course[s["course_id"]].append(s)
        sd = _d(s.get("start_date"))
        if sd and sd >= today:
            future_course_ids.add(s["course_id"])
    live_by_id = {r["id"]: r for r in live}

    # past_live, start_after_end, online_physical_venue, cpd_out_of_range, stale_detail, description year
    for r in live:
        sid, rid = _sid(r), r["id"]
        ld = last_date(r, by_course.get(rid, []))
        if ld and ld < today:
            found["past_live"][sid].add(rid)
        s, e = _d(r.get("start_date")), _d(r.get("end_date"))
        if s and e and s > e:
            found["start_after_end"][sid].add(rid)
        if (r.get("event_format") or "").lower() == "online":
            for key in ("venue_name", "city"):
                v = (r.get(key) or "").strip()
                if v and not _ONLINE_RX.search(v):
                    found["online_physical_venue"][sid].add(rid)
                    break
        cpd = r.get("cpd_points")
        if isinstance(cpd, (int, float)) and not isinstance(cpd, bool):
            days = max(1, ((e - s).days + 1) if (s and e and e >= s) else 1)
            if cpd <= 0 or cpd > CPD_PER_DAY_MAX * days:
                found["cpd_out_of_range"][sid].add(rid)
        ref = _ts(r.get("last_detail_at")) or _ts(r.get("created_at"))
        if ref and (now - ref) > timedelta(days=STALE_DAYS):
            found["stale_detail"][sid].add(rid)
        if year_mismatch(r):
            found["description_year_mismatch"][sid].add(rid)

    # archived course that still has a future session
    for r in archived_courses:
        if r.get("archived") and r["id"] in future_course_ids:
            found["archived_course_future"][_sid(r)].add(r["id"])

    # fee labels
    for t in tiers:
        r = live_by_id.get(t.get("conference_id"))
        if r is not None and fee_label_denied(t.get("tier_label"), r, _amt(t.get("price_gbp"))):
            found["fee_label_denylist"][_sid(r)].add(r["id"])

    # the same abstract deadline on >= 5 live events of one source
    groups: dict[tuple, list[int]] = defaultdict(list)
    for r in live:
        ad = r.get("abstract_deadline")
        if ad:
            groups[(_sid(r), str(ad)[:10])].append(r["id"])
    for (sid, _), ids in groups.items():
        if len(ids) >= SHARED_DEADLINE_MIN:
            found["abstract_deadline_shared"][sid].update(ids)

    # likely duplicates across sources: same normalised title, different source, start dates within 3 days
    by_title: dict[str, list[dict]] = defaultdict(list)
    for r in live:
        key = normalise_title(r.get("conference_name"))
        if len(key) >= 12 and len(key.split()) >= 3 and _d(r.get("start_date")):
            by_title[key].append(r)
    for rows in by_title.values():
        if len({_sid(r) for r in rows}) < 2:
            continue
        for i, a in enumerate(rows):
            for b in rows[i + 1:]:
                if _sid(a) != _sid(b) and abs((_d(a["start_date"]) - _d(b["start_date"])).days) <= DUP_DAYS:
                    found["duplicate_across_sources"][_sid(a)].add(a["id"])
                    found["duplicate_across_sources"][_sid(b)].add(b["id"])

    return {c: {sid: sorted(ids) for sid, ids in per.items() if ids} for c, per in found.items()
            if any(per.values())}


# --------------------------------------------------------------------- comparison with the previous run

def previous_index(prev_rows: Iterable[dict]) -> dict[tuple, dict]:
    """{(reason_code, source_id): row} of a previous run, totals rows (source_id NULL) excluded."""
    return {(r["reason_code"], r["source_id"]): r for r in prev_rows if r.get("source_id") is not None}


def compare(current: dict[str, dict[int, list[int]]], prev_rows: Optional[list[dict]]) -> list[dict]:
    """Increases of the GATING codes vs the previous run: [{code, source_id, prev, now, new_ids}].
    prev_rows None/[] = no previous run = baseline, nothing is an increase."""
    if not prev_rows:
        return []
    prev = previous_index(prev_rows)
    out = []
    for code in GATING_CODES:
        for sid, ids in sorted(current.get(code, {}).items()):
            p = prev.get((code, sid))
            p_count = int(p["count"]) if p else 0
            if len(ids) > p_count:
                p_ids = set((p or {}).get("row_ids") or [])
                out.append({"code": code, "source_id": sid, "prev": p_count, "now": len(ids),
                            "new_ids": sorted(set(ids) - p_ids)[:50]})
    return out


def storage_rows(run_id: str, current: dict[str, dict[int, list[int]]], run_at: Optional[datetime] = None) -> list[dict]:
    """contradiction_runs rows: one per (code, source) with count > 0, plus one TOTALS row per code with
    source_id NULL (written even when the code is 0 so an all-clean run still exists as a baseline)."""
    S = acc.Store
    rows = []
    for code in ALL_CODES:
        per = current.get(code, {})
        rows.append(S.contradiction_row(run_id, code, None, sum(len(v) for v in per.values()), (), run_at))
        for sid, ids in sorted(per.items()):
            rows.append(S.contradiction_row(run_id, code, sid, len(ids), ids, run_at))
    return rows


# --------------------------------------------------------------------- report

def render_markdown(run_id: str, day: str, current: dict, increases: list[dict], prev_rows: Optional[list[dict]],
                    names: dict[int, str], titles: dict[int, str], dry_run: bool, stored: str) -> str:
    prev_tot = {r["reason_code"]: r["count"] for r in (prev_rows or []) if r.get("source_id") is None}
    lines = [f"## Contradiction scan {day} ({run_id}){' [dry run]' if dry_run else ''}", "", f"Storage: {stored}", ""]
    gate = "RED" if increases else ("baseline (no previous run)" if not prev_rows else "ok")
    lines += [f"**Gate:** {gate}", ""]
    if increases:
        lines += ["**Increases vs the previous run (new row ids):**", ""]
        for i in increases:
            lines.append(f"- `{i['code']}` source {i['source_id']} ({names.get(i['source_id'], '?')}): "
                         f"{i['prev']} -> {i['now']}; new ids: {', '.join(map(str, i['new_ids'][:25]))}"
                         + (" ..." if len(i['new_ids']) > 25 else ""))
        lines.append("")
    lines += ["| code | total | previous | sources |", "|---|---|---|---|"]
    for code in ALL_CODES:
        per = current.get(code, {})
        tot = sum(len(v) for v in per.values())
        pt = prev_tot.get(code)
        lines.append(f"| {code}{' (separate)' if code in SEPARATE_CODES else ''} | {tot} | "
                     f"{'-' if pt is None else pt} | {len(per)} |")
    lines.append("")
    for code in ALL_CODES:
        per = current.get(code, {})
        if not per:
            continue
        lines += [f"### {code}", ""]
        for sid, ids in sorted(per.items(), key=lambda kv: -len(kv[1]))[:25]:
            sample = ", ".join(f"{i} ({titles.get(i, '')[:40]})" for i in ids[:4])
            lines.append(f"- source {sid} ({names.get(sid, '?')}): {len(ids)} - {sample}" + (" ..." if len(ids) > 4 else ""))
        if len(per) > 25:
            lines.append(f"- ... {len(per) - 25} more source(s) in the JSON report")
        lines.append("")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------- IO

LIVE_COLS = ("id,source_id,conference_name,event_type,event_format,start_date,end_date,venue_name,city,cpd_points,"
             "abstract_deadline,description,is_on_demand,last_detail_at,created_at")


class ScanReadError(RuntimeError):
    """The scan's input is not trustworthy (a read failed, or the database claims to have no live rows)."""


def load_data(client) -> dict:
    """Read the whole input. Every read is strict (missing_ok=False): a missing/renamed column or a transient error raises
    instead of becoming an empty list, which the scan would treat as 'zero contradictions' and store as the new baseline
    (security review V1b M1). Zero live rows is a failed read, not a clean database."""
    live = acc.fetch_all(client, "conferences", LIVE_COLS, filters=[("eq", "archived", False)], missing_ok=False)
    sessions = acc.fetch_all(client, "course_sessions", "id,course_id,start_date,end_date", missing_ok=False)
    live_ids = {r["id"] for r in live}
    tiers = [t for t in acc.fetch_all(client, "pricing_tiers", "id,conference_id,tier_label", missing_ok=False)
             if t.get("conference_id") in live_ids]
    archived = acc.fetch_all(client, "conferences", "id,source_id,event_type,archived",
                             filters=[("eq", "archived", True), ("eq", "event_type", "course")], missing_ok=False)
    sources = acc.fetch_all(client, "scraper_sources", "id,source_name,active", missing_ok=False)
    data = {"live": live, "sessions": sessions, "tiers": tiers, "archived_courses": archived, "sources": sources}
    check_data(data)
    return data


def check_data(data: dict) -> None:
    """Refuse an input no real database produces (the production site always has live events)."""
    if not data.get("live"):
        raise ScanReadError("zero live conference rows read: not scanning, not storing a baseline")


def run(client, *, run_id: str, dry_run: bool, out_dir: Path, today: Optional[date] = None,
        data: Optional[dict] = None) -> dict:
    today = today or date.today()
    if data is None:
        data = load_data(client)
    check_data(data)
    current = scan(data["live"], data["sessions"], data["tiers"], data["archived_courses"], today)
    _, prev_rows = acc.latest_contradiction_run(client, before_run_id=run_id)
    increases = compare(current, prev_rows)

    store = acc.Store(client, dry_run=dry_run)
    store.insert_contradiction_runs(storage_rows(run_id, current))
    if dry_run:
        stored = f"dry run: nothing written ({store.would_write['contradiction_runs']} rows would be)"
    elif "contradiction_runs" in store.skipped_tables:
        stored = "contradiction_runs table missing (migration not applied): not stored"
    else:
        stored = f"{store.written['contradiction_runs']} rows written to contradiction_runs"

    names = {s["id"]: s.get("source_name") or "" for s in data["sources"]}
    titles = {r["id"]: r.get("conference_name") or "" for r in data["live"]}
    md = render_markdown(run_id, today.isoformat(), current, increases, prev_rows, names, titles, dry_run, stored)
    result = {"run_id": run_id, "date": today.isoformat(), "dry_run": dry_run, "red": bool(increases),
              "baseline": not prev_rows, "increases": increases, "stored": stored,
              "counts": {c: {str(s): len(ids) for s, ids in per.items()} for c, per in current.items()},
              "row_ids": {c: {str(s): ids[:200] for s, ids in per.items()} for c, per in current.items()}}
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"contradictions-{today.isoformat()}" + ("-dryrun" if dry_run else "")
    (out_dir / f"{stem}.md").write_text(md)
    (out_dir / f"{stem}.json").write_text(json.dumps(result, indent=2))
    result["markdown"] = md
    result["report_path"] = str(out_dir / f"{stem}.md")
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="write nothing to the database")
    ap.add_argument("--no-fail", action="store_true", help="advisory: exit 0 even when red")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--out-dir", default=str(OUT_DIR))
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    try:
        client = acc.get_client()
    except KeyError:
        print("ERROR: SUPABASE_URL / SUPABASE_KEY not set", file=sys.stderr)
        return 2
    run_id = args.run_id or acc.new_run_id("contra")
    try:
        res = run(client, run_id=run_id, dry_run=args.dry_run, out_dir=Path(args.out_dir))
    except Exception as e:  # noqa: BLE001
        # A failed scan says nothing about contradictions, but it must not look like a clean night either (security review
        # V1b M1): with the gate on (no --no-fail) the job goes red; in advisory mode it still exits 0 but logs an ERROR.
        # Class name and PostgREST code only: an exception text can carry request details.
        detail = f"{type(e).__name__} {getattr(e, 'code', '') or ''}".strip()
        logger.error("contradiction scan FAILED (%s); nothing was stored for this run", detail)
        print(f"ERROR: contradiction scan failed: {detail}")
        return 0 if args.no_fail else 1
    print(res["markdown"])
    if res["red"]:
        for i in res["increases"]:
            print(f"RED {i['code']} source {i['source_id']}: {i['prev']} -> {i['now']} new ids {i['new_ids'][:10]}")
    return 1 if (res["red"] and not args.no_fail) else 0


if __name__ == "__main__":
    sys.exit(main())
