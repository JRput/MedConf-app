"""Merge reviewed same-source duplicate events into one row; scan every source for same-title same-date duplicates (EV-D7).

Owner (2026-12-14): RCPCH (31) moved its course pages. The old addresses answer 301 to the new ones, the listing links only
the new ones, so each new address was inserted as a second row while the old row kept being re-read through the redirect:
"How to Manage: Common cardiac problems" (15 Dec) and "Statement and Report Writing: Level 3, England/Wales - January 2027"
appear twice on MedConf, once on rcpch.ac.uk. Evidence: reports/ev_d7_duplicates_20261214.md.

MERGE (only the REVIEWED pairs below; nothing is matched by free text at apply time):
  survivor (Level 2, recorded): the row that holds user data, else the OLDER id - here 1884 and 1887 (no user data on any of
  the four rows). The survivor keeps every stored value; only its source_url moves to the new address.
  Order per pair (--apply), each step compare-and-swap, the pair stops at the first step that does not land:
    1. re-read both rows; refuse unless both are live rows of the reviewed source, the survivor still holds the old address,
       the dropped row still holds the new address, and title key + start date still match;
    2. holding copy FIRST (data_quarantine, reason 'duplicate_merged', run id RUN_ID): the whole dropped row, its pricing tiers
       and course sessions (database.hold_merged_event_copy) - no copy, no merge;
    3. archive the dropped row (archived = TRUE, never deleted - project convention) and move its source_url to
       '<new address>#merged-into-<survivor>' so the survivor can take the address (conferences.source_url is unique). The
       fragment keeps the row out of every re-read (scraper._readable_url) and its URL key still names the survivor's page,
       so an archived re-read never un-archives it next to the survivor (_ContractRun.duplicate_of);
    4. move every user reference from the dropped row to the survivor (database.plan_reference_moves /
       apply_reference_moves: saves, reminders, notifications incl. the conference_ids array, CPD entries and prompt
       dismissals, community contributions / facts / tiers; collision rules in plan_reference_moves);
    5. survivor source_url = the new address.
  All conferences writes go through database.patch_conference with a tool ContractContext (single-writer rule).
  The 'retire-*' groups skip step 1's address checks and step 5: their survivors already hold the current address. Step 3 only archives
  there and KEEPS the dropped row's address: the society still lists that page, so a freed address came back as a new row the next
  night (1 Jan 2027, five of 28). Under its own address the archived row is found again and stays archived next to the live survivor
  (_ContractRun.duplicate_of).
  Undo: patch the dropped row back (archived FALSE, source_url = the new address after moving the survivor's back); the moved
  reference ids are printed by the run.

SCAN (--scan, read-only): every source's live rows grouped by (source_id, dedupe_title_key, start_date) with more than one row,
marked "place differs" (city / venue both set and different: distinct events), "course hub" (ALWAYS_REDETAIL source) or
"same title + date" (possible address move / listing double); --probe adds one HEAD per http(s) address (no fragment) to show
200 vs a redirect. Never merges anything.

Exit: 0 = every selected pair passed its checks (dry run) / merged (apply), or the scan ran; 1 otherwise.
Run from medconf-scraper/:  ./.venv/bin/python tools/merge_duplicate_events.py [--group owner|rcpch-redirects|all]
                                [--pair KEEP:DROP ...] [--apply]
                            ./.venv/bin/python tools/merge_duplicate_events.py --scan [--source N] [--probe]
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

TOOL = "merge_duplicate_events"
RUN_ID = "merge-duplicates-20261214"
_BASE = "https://www.rcpch.ac.uk/education-careers/courses/rcpch-course/"
REVIEWED: Tuple[Dict[str, Any], ...] = (
    {"keep": 1884, "drop": 3622, "source_id": 31, "start_date": "2026-12-15",
     "title": "How to Manage: Common cardiac problems",
     "old_url": _BASE + "how-manage-common-cardiac-problems-online",
     "new_url": _BASE + "how-manage-common-cardiac-problems-0"},
    {"keep": 1887, "drop": 3625, "source_id": 31, "start_date": "2027-01-12",
     "title": "Statement and Report Writing: Level 3, England/Wales - January 2027",
     "old_url": _BASE + "statement-report-writing-level-3-englandwales-online-january",
     "new_url": _BASE + "statement-report-writing-level-3-englandwales-january-2027"},
)

_EV = "https://www.rcpch.ac.uk/news-events/events/"


def _rp(keep, drop, start, old_slug, new_slug, base=_BASE):
    return {"keep": keep, "drop": drop, "source_id": 31, "start_date": start, "match": "redirect",
            "old_url": base + old_slug, "new_url": base + new_slug,
            "evidence": f"HEAD {old_slug} -> 301 {new_slug} (2026-12-14)"}


# Group 'rcpch-redirects' (foreman request 2026-12-14, ticket EV-L3 evidence): live RCPCH rows no longer on the listing whose
# address answers 301 to ANOTHER live RCPCH row's address (one HEAD each, 2 s apart, 2026-12-14). The titles differ only by
# the old "(online)" wording, so these pairs are matched on the redirect + the same start AND end date (no title check).
# Survivor (Level 2, same rule): no user data on any of these rows -> the OLDER id, i.e. the old-address row; its source_url
# moves to the new address. NOT in the group (reported, not merged): 2997 (the multi-date "AAC Training Days - online" series
# row, 2027-03-10..2027-10-13, also 301 -> the March page that 3128 redirects to); 1892 and 3442 (307 to the course index:
# page gone, archive candidates, no twin); 1890 1896 1898 1904 2610 3458 (200: their own pages still exist, only unlisted).
REDIRECT_PAIRS: Tuple[Dict[str, Any], ...] = (
    _rp(1900, 3645, "2027-03-11", "statement-report-writing-level-3-scotland-online-march-2027",
        "statement-report-writing-level-3-scotland-march-2027"),
    _rp(1902, 3648, "2027-03-19", "how-manage-paediatric-allergy-training-2-pat-2-online",
        "how-manage-paediatric-allergy-training-2-pat-2"),
    _rp(1906, 3650, "2027-05-04", "statement-report-writing-level-3-englandwales-online-may",
        "statement-report-writing-level-3-englandwales-may-2027"),
    _rp(1908, 3652, "2027-06-15", "effective-educational-supervision-online-june", "effective-educational-supervision-june"),
    _rp(1909, 3655, "2027-06-23", "statement-report-writing-level-3-englandwales-online-june",
        "statement-report-writing-level-3-englandwales-june-2027"),
    _rp(3128, 3643, "2027-03-10", "advisory-appointments-committee-aac-training-day-online-march",
        "advisory-appointments-committee-aac-training-day-march", base=_EV),
    _rp(3131, 3653, "2027-06-17", "advisory-appointments-committee-aac-training-day-online-june",
        "advisory-appointments-committee-aac-training-day-june", base=_EV),
    _rp(3133, 3656, "2027-10-13", "advisory-appointments-committee-aac-training-day-online-october",
        "advisory-appointments-committee-aac-training-day-october", base=_EV),
    _rp(3457, 3634, "2027-02-01", "how-manage-gastroenterology-online", "how-manage-gastroenterology"),
)
# Group 'retire-20261231': both rows of each pair were compared with the organiser's pages on 31 Dec 2026. Here the survivor is the row
# whose address is current and whose values are complete, and it is not touched: only the other row is archived (holding copy first,
# user references moved). (keep, drop, source, start date)
def _retire(keep, drop, source, start):
    return {"keep": keep, "drop": drop, "source_id": source, "start_date": start, "match": "retire", "evidence": "compared with the organiser's page"}


RETIRE_PAIRS: Tuple[Dict[str, Any], ...] = tuple(_retire(*p) for p in (
    (1435, 6095, 25, "2027-02-18"), (4042, 4106, 25, "2027-03-25"), (4563, 4246, 30, "2027-02-11"), (3128, 2997, 31, "2027-03-10"),
    (3640, 3458, 31, "2027-02-25"), (1842, 6012, 32, "2027-03-04"), (3659, 3490, 32, "2027-02-25"), (4263, 3759, 32, "2027-02-02"),
    (6098, 6010, 32, "2027-02-23"), (4427, 1773, 38, "2027-05-21"), (3851, 2361, 52, "2027-03-12"), (2576, 2388, 52, "2027-04-10"),
    (3561, 3872, 52, "2027-06-17"), (3844, 3744, 52, "2027-01-27"), (3846, 3745, 52, "2027-02-08"), (3849, 3746, 52, "2027-02-23"),
    (3865, 3747, 52, "2027-03-19"), (3867, 3748, 52, "2027-05-07"), (3873, 3749, 52, "2027-06-17"), (3875, 3750, 52, "2027-07-23"),
    (3878, 3751, 52, "2027-09-16"), (3884, 3752, 52, "2027-11-19"), (3948, 2943, 80, "2027-10-18"), (4323, 3026, 88, "2027-06-30"),
    (3035, 4232, 93, "2027-09-16"), (3661, 3303, 116, "2027-02-05"), (3596, 3266, 126, "2027-03-24"), (3979, 3980, 159, "2027-06-06")))
# Five of them were listed again under the address step 3 had freed, and came back as new rows in the night of 1 Jan 2027.
RETIRED_AGAIN: Tuple[Dict[str, Any], ...] = tuple(_retire(*p) for p in (
    (1435, 6976, 25, "2027-02-18"), (4042, 6977, 25, "2027-03-25"), (2576, 6980, 52, "2027-04-10"), (3561, 6981, 52, "2027-06-17"),
    (3979, 6971, 159, "2027-06-06")))
GROUPS: Dict[str, Tuple[Dict[str, Any], ...]] = {
    "retire-20261231": RETIRE_PAIRS, "retire-20270101": RETIRED_AGAIN, "retire-scts-2028": (_retire(6354, 6972, 216, "2028-03-12"),), "owner": REVIEWED, "rcpch-redirects": REDIRECT_PAIRS, "all": REVIEWED + REDIRECT_PAIRS}


def merged_address(new_url: str, keep_id: int) -> str:
    return f"{new_url}#merged-into-{keep_id}"


def _read_row(sb, cid: int) -> Optional[Dict[str, Any]]:
    rows = sb.table("conferences").select("*").eq("id", cid).limit(1).execute().data or []
    return dict(rows[0]) if rows else None


def _user_refs(refs: Dict[str, Any]) -> int:
    return sum(len(v) for v in refs["moved"].values())


def check_pair(db, pair: Dict[str, Any], keep: Optional[Dict[str, Any]], drop: Optional[Dict[str, Any]]) -> List[str]:
    """The reasons this reviewed pair may NOT be merged now ([] = ok). Pure (no I/O)."""
    out: List[str] = []
    if keep is None or drop is None:
        return [f"row missing (keep {keep is not None}, drop {drop is not None})"]
    for name, r in (("keep", keep), ("drop", drop)):
        if str(r.get("source_id")) != str(pair["source_id"]):
            out.append(f"{name} #{r.get('id')} belongs to source {r.get('source_id')}, reviewed {pair['source_id']} (OR-FW10)")
        if r.get("archived"):
            out.append(f"{name} #{r.get('id')} is archived")
    if pair.get("match") == "retire":                 # same event by name and days; the place was compared by hand
        if db.dedupe_title_key(keep.get("conference_name")) != db.dedupe_title_key(drop.get("conference_name")):
            out.append(f"titles differ: {keep.get('conference_name')!r} vs {drop.get('conference_name')!r}")
        for k in ("start_date", "end_date"):
            if str(keep.get(k) or "")[:10] != str(drop.get(k) or "")[:10]:
                out.append(f"{k} differs: {keep.get(k)} vs {drop.get(k)}")
        if str(keep.get("start_date") or "")[:10] != pair["start_date"]:
            out.append(f"start_date changed: {keep.get('start_date')}")
        return out
    if keep.get("source_url") != pair["old_url"]:
        out.append(f"keep #{keep.get('id')} source_url changed: {keep.get('source_url')}")
    if drop.get("source_url") != pair["new_url"]:
        out.append(f"drop #{drop.get('id')} source_url changed: {drop.get('source_url')}")
    redirect = pair.get("match") == "redirect"
    tk = db.dedupe_title_key(pair.get("title"))
    for name, r in (("keep", keep), ("drop", drop)):
        if not redirect and db.dedupe_title_key(r.get("conference_name")) != tk:
            out.append(f"{name} #{r.get('id')} title changed: {r.get('conference_name')!r}")
        if str(r.get("start_date") or "")[:10] != pair["start_date"]:
            out.append(f"{name} #{r.get('id')} start_date changed: {r.get('start_date')}")
    if redirect and str(keep.get("end_date") or "")[:10] != str(drop.get("end_date") or "")[:10]:
        # a redirect pair has no title check: start AND end date must agree (a multi-date series row is never folded)
        out.append(f"end_date differs: {keep.get('end_date')} vs {drop.get('end_date')}")
    for k in ("city", "venue_name"):
        a, b = keep.get(k), drop.get(k)
        if a and b and db.dedupe_title_key(a) != db.dedupe_title_key(b):
            out.append(f"{k} differs: {a!r} vs {b!r}")
    return out


def survivor_note(pair, keep, drop, keep_refs, drop_refs) -> Optional[str]:
    """Level 2 survivor rule: the row holding user data, else the older id. A warning when the reviewed survivor breaks it."""
    nk, nd = _user_refs(keep_refs), _user_refs(drop_refs)
    if nd and not nk:
        return f"drop #{drop['id']} holds {nd} user reference(s) and keep #{keep['id']} none: re-review the survivor"
    if not nk and not nd and int(keep["id"]) > int(drop["id"]):
        return f"no user data on either row and keep #{keep['id']} is the newer id: re-review the survivor"
    return None


def contract_preview(db, row: Dict[str, Any], patch: Dict[str, Any]) -> List[str]:
    """What the data contract would refuse in this patch (read-only check_conference with the tool context)."""
    import data_contract
    ctx = db.tool_context(TOOL, row.get("source_id"))
    v = data_contract.check_conference(dict(patch), dict(row), ctx)
    out = [f"{r.field}: {r.reason_code}" for r in v.rejections]
    if v.reject_row:
        out.append(f"whole row refused: {v.reject_reason}")
    return out


def plan_pair(db, sb, pair: Dict[str, Any]) -> Dict[str, Any]:
    keep, drop = _read_row(sb, pair["keep"]), _read_row(sb, pair["drop"])
    plan: Dict[str, Any] = {"pair": pair, "keep": keep, "drop": drop, "problems": check_pair(db, pair, keep, drop)}
    if keep is None or drop is None:
        return plan
    keep_refs, drop_refs = db.conference_references(keep["id"], sb), db.conference_references(drop["id"], sb)
    plan.update(keep_refs=keep_refs, drop_refs=drop_refs,
                ops=db.plan_reference_moves(drop["id"], keep["id"], drop_refs["moved"], keep_refs["moved"]))
    retire = pair.get("match") == "retire"
    note = None if retire else survivor_note(pair, keep, drop, keep_refs, drop_refs)
    if note:
        plan["problems"].append(note)
    plan["tiers"] = sb.table("pricing_tiers").select("*").eq("conference_id", drop["id"]).execute().data or []
    plan["sessions"] = sb.table("course_sessions").select("*").eq("course_id", drop["id"]).execute().data or []
    plan["drop_patch"] = {"archived": True} if retire else {"archived": True, "source_url": merged_address(pair["new_url"], keep["id"])}
    plan["keep_patch"] = {"source_url": keep["source_url"] if retire else pair["new_url"]}
    plan["contract"] = {"drop": contract_preview(db, drop, plan["drop_patch"]),
                        "keep": contract_preview(db, keep, plan["keep_patch"])}
    return plan


def print_plan(plan: Dict[str, Any]) -> None:
    p, keep, drop = plan["pair"], plan["keep"], plan["drop"]
    label = p.get("title") or p.get("evidence")
    print(f"\n== pair keep #{p['keep']} / drop #{p['drop']} (source {p['source_id']}): {label!r} {p['start_date']}")
    if keep and drop and p.get("match") == "redirect":
        print(f"  titles: keep {keep.get('conference_name')!r} | drop {drop.get('conference_name')!r}")
    for name, r in (("keep", keep), ("drop", drop)):
        if r:
            print(f"  {name} #{r['id']}: created {str(r.get('created_at'))[:10]} last_seen {str(r.get('last_seen_at'))[:10]} "
                  f"archived={r.get('archived')} source_url={r.get('source_url')}")
    if "ops" in plan:
        for name, refs in (("keep", plan["keep_refs"]), ("drop", plan["drop_refs"])):
            moved = {t: len(v) for t, v in refs["moved"].items() if v}
            kept = {t: n for t, n in refs["kept"].items() if n}
            print(f"  {name} references: user/community {moved or '{}'}; row-own {kept}")
        print(f"  holding copy: 1 conferences row + {len(plan['tiers'])} tier(s) + {len(plan['sessions'])} session(s) "
              f"(run id {RUN_ID})")
        by: Dict[str, int] = defaultdict(int)
        for op in plan["ops"]:
            by[f"{op['table']} {op['op']}"] += 1
        print(f"  reference moves: {dict(by) or 'none'}")
        for op in plan["ops"]:
            print(f"    {op}")
        print(f"  before: keep #{keep['id']} source_url={keep['source_url']} | drop #{drop['id']} live source_url={drop['source_url']}")
        print(f"  after:  keep #{keep['id']} source_url={plan['keep_patch']['source_url']} | drop #{drop['id']} "
              f"archived source_url={plan['drop_patch'].get('source_url', drop['source_url'])}")
        print(f"  contract preview: drop {plan['contract']['drop'] or 'no refusal'}; keep {plan['contract']['keep'] or 'no refusal'}")
    print(f"  checks: {'OK' if not plan['problems'] else plan['problems']}")


def apply_pair(db, sb, plan: Dict[str, Any]) -> str:
    """Steps 1-5 of the module docstring. Returns 'ok' or the step that did not land."""
    pair = plan["pair"]
    fresh = plan_pair(db, sb, pair)                        # step 1: re-read + re-check right before writing
    if fresh["problems"]:
        return f"refused: {fresh['problems']}"
    keep, drop = fresh["keep"], fresh["drop"]
    ctx = db.tool_context(TOOL, pair["source_id"])
    ids = db.hold_merged_event_copy(keep["id"], drop, fresh["tiers"], fresh["sessions"], run_id=RUN_ID,
                                    writer=f"tool:{TOOL}", client=sb)                       # step 2
    print(f"  holding copies: {len(ids)}")
    if not db.patch_conference(drop["id"], fresh["drop_patch"], expected={"source_url": drop["source_url"], "archived": False},
                               ctx=ctx, existing=drop):                                     # step 3
        return "drop row changed since read (archive / address move not applied)"
    moved = db.apply_reference_moves(fresh["ops"], drop["id"], keep["id"], client=sb)   # step 4
    print(f"  references: {moved or 'none'}")
    if pair.get("match") != "retire" and not db.patch_conference(keep["id"], fresh["keep_patch"], expected={"source_url": pair["old_url"], "archived": False},
                               ctx=ctx, existing=keep):                                     # step 5
        return ("survivor changed since read (address not moved, dropped row already archived). On its next read the "
                "scraper's insert guard folds the new address into the survivor ONLY if the survivor's old address redirects "
                "there (M3) or title + date still match (M2) and no conflict rule refuses; otherwise it inserts a new row - "
                "review this pair")
    if any(k.endswith(" skipped") for k in moved):
        return f"merged, but some reference moves did not land: {moved}"
    return "ok"


# ---------------------------------------------------------------- scan (read-only)
_SCAN_COLS = "id,source_id,conference_name,start_date,source_url,city,venue_name,event_type,created_at,last_seen_at"


def live_rows(sb, source_id: Optional[int] = None) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    off = 0
    while True:
        q = sb.table("conferences").select(_SCAN_COLS).eq("archived", False)
        if source_id is not None:
            q = q.eq("source_id", source_id)
        batch = q.order("id").range(off, off + 999).execute().data or []
        out += batch
        if len(batch) < 1000:
            return out
        off += 1000


def duplicate_groups(db, rows: List[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
    """Live rows grouped by (source_id, title key, start_date) with more than one row (rows without a date are skipped)."""
    g: Dict[tuple, List[Dict[str, Any]]] = defaultdict(list)
    for r in rows:
        tk, sd = db.dedupe_title_key(r.get("conference_name")), str(r.get("start_date") or "")[:10]
        if tk and sd:
            g[(r.get("source_id"), tk, sd)].append(r)
    return [sorted(v, key=lambda r: r["id"]) for k, v in sorted(g.items(), key=lambda kv: (kv[0][0], kv[0][2], kv[0][1]))
            if len(v) > 1]


def classify(db, group: List[Dict[str, Any]], hub_sources: set) -> str:
    for k in ("city", "venue_name"):
        vals = {db.dedupe_title_key(r.get(k)) for r in group if r.get(k)}
        if len(vals) > 1:
            return f"place differs ({k}): distinct events"
    if group[0].get("source_id") in hub_sources:
        return "course hub source: shared titles expected"
    seen = sorted(str(r.get("last_seen_at") or "")[:10] for r in group)
    if seen[0] < seen[-1]:
        return f"same title + date; one row last seen {seen[0]} (possible address move)"
    return "same title + date; all rows seen on the latest run (both listed: review)"


def _hub_sources() -> set:
    try:
        from extractors import EXTRACTOR_REGISTRY
        return {sid for sid, cls in EXTRACTOR_REGISTRY.items() if getattr(cls, "ALWAYS_REDETAIL", False) is True}
    except Exception:  # noqa: BLE001
        return set()


def probe(url: str) -> str:
    if not str(url or "").lower().startswith(("http://", "https://")) or "#" in str(url):
        return "-"
    import httpx
    try:
        r = httpx.head(url, follow_redirects=False, timeout=15, headers={"User-Agent": "Mozilla/5.0"})
        loc = r.headers.get("location")
        return f"{r.status_code}" + (f" -> {loc}" if loc else "")
    except Exception as e:  # noqa: BLE001
        return f"error {type(e).__name__}"


def scan(db, sb, source_id: Optional[int], do_probe: bool) -> List[Dict[str, Any]]:
    groups = duplicate_groups(db, live_rows(sb, source_id))
    hubs = _hub_sources()
    out = []
    for grp in groups:
        verdict = classify(db, grp, hubs)
        out.append({"source_id": grp[0]["source_id"], "start_date": str(grp[0]["start_date"])[:10],
                    "title": grp[0]["conference_name"], "verdict": verdict,
                    "rows": [{**{k: r.get(k) for k in ("id", "source_url", "city", "venue_name", "event_type")},
                              "created": str(r.get("created_at"))[:10], "last_seen": str(r.get("last_seen_at"))[:10],
                              "probe": probe(r.get("source_url")) if do_probe else None} for r in grp]})
    per: Dict[Any, int] = defaultdict(int)
    for g in out:
        per[g["source_id"]] += 1
    print(f"{len(out)} duplicate group(s) across {len(per)} source(s): {dict(per)}")
    for g in out:
        print(f"\nsource {g['source_id']} | {g['start_date']} | {g['title'][:70]!r} | {g['verdict']}")
        for r in g["rows"]:
            print(f"  #{r['id']} created {r['created']} last_seen {r['last_seen']} city={r['city']!r} "
                  f"venue={str(r['venue_name'])[:30]!r} {r['source_url']}" + (f"  [{r['probe']}]" if r["probe"] else ""))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", action="store_true", help="merge the reviewed pairs (holding copy first, compare-and-swap)")
    ap.add_argument("--group", choices=sorted(GROUPS), default="owner",
                    help="owner = the two owner-named pairs (default); rcpch-redirects = the 301 pairs; all = both")
    ap.add_argument("--pair", action="append", help="KEEP:DROP - limit to these pairs of the group (repeatable)")
    ap.add_argument("--scan", action="store_true", help="read-only report of same-title same-date live duplicates")
    ap.add_argument("--source", type=int, help="--scan: one source only")
    ap.add_argument("--probe", action="store_true", help="--scan: one HEAD request per address (200 vs redirect)")
    args = ap.parse_args(argv)
    if args.group.startswith("retire-"):
        global RUN_ID
        RUN_ID = args.group.replace("retire", "merge-duplicates")
    import logging
    logging.getLogger("httpx").setLevel(logging.WARNING)       # one line per REST read is noise in the dry-run report
    try:
        import database as db
        sb = db.supabase
        if args.scan:
            if args.apply:
                print("ERROR: --scan never writes; drop --apply", file=sys.stderr)
                return 1
            scan(db, sb, args.source, args.probe)
            return 0
        group = GROUPS[args.group]
        pairs = list(group)
        if args.pair:
            want = set()
            for s in args.pair:
                k, _, d = s.partition(":")
                want.add((int(k), int(d)))
            unknown = want - {(p["keep"], p["drop"]) for p in group}
            if unknown:
                print(f"ERROR: not reviewed in group {args.group}: {sorted(unknown)}", file=sys.stderr)
                return 1
            pairs = [p for p in group if (p["keep"], p["drop"]) in want]
        plans = [plan_pair(db, sb, p) for p in pairs]
        for pl in plans:
            print_plan(pl)
        bad = [pl for pl in plans if pl["problems"]]
        if not args.apply:
            print(f"\nDRY RUN - nothing written. {len(plans) - len(bad)} pair(s) pass, {len(bad)} refused. Re-run with --apply "
                  f"to merge (holding copies under run id {RUN_ID}).")
            return 1 if bad else 0
        import quarantine
        quarantine.require(sb)                                  # fails closed before any write
        db.set_run_id(RUN_ID)
        failed = 0
        for pl in plans:
            note = apply_pair(db, sb, pl)
            failed += note != "ok"
            print(f"pair keep #{pl['pair']['keep']} / drop #{pl['pair']['drop']}: {note}")
        return 1 if failed else 0
    except Exception as e:  # noqa: BLE001
        print(f"ERROR: {type(e).__name__}: {str(e)[:300]}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
