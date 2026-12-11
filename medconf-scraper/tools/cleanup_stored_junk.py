"""One-off, REPORTED clean-up of junk prices already stored (FW8-T3; owner rule 2026-12-09, Brief F "NEW values vs STORED values").

A stored `pricing_tiers` row of a LIVE conference is judged with the STATIC fee rules only - rules that need no page:
    data_contract.tier_static_reason(tier, conference, ctx)   (deny-list: hotel / dinner / refund / admin / sponsor / travel
        grant / membership / exam ..., not-a-ticket labels, another edition's year, amount sanity, currency required)
  + database._is_centre_charge_tier(tier)                     (RCUK-style per-candidate charge to centres)
exactly as database.replace_pricing_tiers builds `static_bad` - since RD2 (owner decisions 2026-12-11) that includes rule B (a label
segment that is a page sentence, fee_label_sentence: BSH #4060 / #4061, FPH #4072) and rule C (the stored evidence shows the
amount only as a narrative magnitude "£14.7bn", fee_narrative_amount: FPH #4072 £14.70).
RD2 rule D: a STORED venue_name / city of a live conference that is only a notice ("RECORDING ONLY", "TBC", "Sold out") or a
single lower-case word ("royal") is listed too (location.is_notice_value) and, on --apply, emptied through database.patch_conference
(compare-and-swap on the value read; the contract records the removal under location_notice_value and copies the old value to
the holding table first). The report shows every column the contract would write with it. Page-evidence rules are never used here: a price is never removed
because a page could not confirm it (owner rule). The source's FIELD_POLICY is NOT applied either (Resus's centre-set-fee
policy is not a "non-ticket row" rule; RCUK-sold fixed-price courses keep their prices) - Level-2 decision, board log.

DRY RUN by default: reads only, writes the report (`<out>.md` + `<out>.json`), changes nothing. --apply:
  1. fail closed: `data_quarantine` must be readable, else NOTHING is written (exit 2);
  2. the removed tiers are copied to data_quarantine FIRST (reason = the static rule code, writer quarantine.CLEANUP_WRITER,
     run id = --run-id / env QUARANTINE_RUN_ID / `cleanup-<YYYYMMDD>`; 30 days, a `trial-` run 90 days);
  3. only those ids are deleted, through database.delete_pricing_tiers_where (compare-and-swap on id + label; the only writer of
     pricing_tiers). A tier edited since the read is skipped and reported.
Every removed price is listed in the report with conference id, title, label, amount, currency, reason and detail; the report also
lists EVERY stored tier of the sources named by --list-all (default 51 = EANM) with its verdict, removed or kept, so the owner can
check them one by one.

Restore (also puts back the automatic early-bird reminders the removal cancelled):
    ./.venv/bin/python tools/restore_quarantine.py --run-id cleanup-20261209 --apply

Run from medconf-scraper/:
    ./.venv/bin/python tools/cleanup_stored_junk.py --sources 14,17,51 --out ../reports/accuracy/cleanup_dryrun
    ./.venv/bin/python tools/cleanup_stored_junk.py --all --out ../reports/accuracy/cleanup_all --apply
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import data_contract  # noqa: E402
import quarantine  # noqa: E402

PAGE = 1000
CONF_COLUMNS = "id,source_id,conference_name,start_date,end_date,event_type,archived,venue_name,city"
LOCATION_FIELDS = ("venue_name", "city")
DEFAULT_LIST_ALL = (51,)                     # EANM: the owner checks its tiers one by one
Verdict = Optional[Tuple[str, str]]


def _client():
    from dotenv import load_dotenv
    from supabase import create_client
    load_dotenv(ROOT / ".env")
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])


def _paged(make_query) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    offset = 0
    while True:
        batch = make_query().order("id").range(offset, offset + PAGE - 1).execute().data or []
        out += batch
        if len(batch) < PAGE:
            return out
        offset += PAGE


def live_conferences(client, source_ids: Optional[Iterable[int]]) -> List[Dict[str, Any]]:
    """Live (archived = false) conferences of these sources (None = every source), oldest id first."""
    if source_ids is None:
        return _paged(lambda: client.table("conferences").select(CONF_COLUMNS).eq("archived", False))
    out: List[Dict[str, Any]] = []
    for sid in sorted(set(source_ids)):
        out += _paged(lambda sid=sid: client.table("conferences").select(CONF_COLUMNS).eq("archived", False).eq("source_id", sid))
    return out


def stored_tiers(client, conference_ids: List[int]) -> Dict[int, List[Dict[str, Any]]]:
    """{conference_id: [tier rows as stored]} (paged: a chunk of conferences can hold more than 1000 tiers)."""
    by: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    for i in range(0, len(conference_ids), 100):
        chunk = conference_ids[i:i + 100]
        for t in _paged(lambda chunk=chunk: client.table("pricing_tiers").select("*").in_("conference_id", chunk)):
            by[t["conference_id"]].append(t)
    return by


def judge_tier(db, tier: Dict[str, Any], conf: Dict[str, Any], ctx) -> Verdict:
    """(reason_code, detail) when the STATIC rules remove the tier, else None. Same two calls, same order as
    database.replace_pricing_tiers (`static_bad`)."""
    why = data_contract.tier_static_reason(tier, conf, ctx)
    if why is None and db._is_centre_charge_tier(tier):
        why = ("fee_centre_charge", "charge to training centres")
    return why


def make_ctx(source_id: Optional[int]):
    """A tool context with NO page corpus (nothing can be evidenced by it) and NO FIELD_POLICY."""
    return data_contract.ContractContext(source_id=source_id, writer=quarantine.CLEANUP_WRITER, field_policy={})


def _entry(conf: Dict[str, Any], t: Dict[str, Any], why: Verdict) -> Dict[str, Any]:
    return {"source_id": conf.get("source_id"), "conference_id": conf.get("id"), "title": conf.get("conference_name"),
            "tier_id": t.get("id"), "label": t.get("tier_label"), "amount": t.get("price_gbp"), "currency": t.get("currency"),
            "verdict": "removed" if why else "kept", "reason": why[0] if why else None, "detail": why[1] if why else None}


def judge_location(conf: Dict[str, Any]) -> List[Tuple[str, Any]]:
    """RD2 rule D: the (field, stored value) pairs of `conf` whose venue_name / city is a notice / fragment, not a place."""
    import location
    return [(f, conf.get(f)) for f in LOCATION_FIELDS
            if conf.get(f) not in (None, "") and location.is_notice_value(conf.get(f))]


def _location_writes(db, client, conf_id: int, field: str, ctx) -> Dict[str, Any]:
    """What the contract would write when the tool empties `field` (read-only: check_conference on the stored row)."""
    rows = client.table("conferences").select("*").eq("id", conf_id).limit(1).execute().data or []
    if not rows:
        return {}
    v = data_contract.check_conference({field: None}, dict(rows[0]), ctx)
    return {k: x for k, x in v.row.items() if rows[0].get(k) != x}


def scan(db, client, source_ids: Optional[Iterable[int]]) -> Dict[str, Any]:
    """Judge every stored tier of the live conferences of `source_ids` (and their venue / city, RD2 rule D). Reads only.
    Returns {'confs', 'entries', 'tiers', 'locations'}: one entry per stored tier (verdict removed / kept) and one per stored
    notice venue / city."""
    confs = live_conferences(client, source_ids)
    tiers = stored_tiers(client, [c["id"] for c in confs])
    entries: List[Dict[str, Any]] = []
    locations: List[Dict[str, Any]] = []
    ctxs: Dict[Any, Any] = {}
    for c in confs:
        ctx = ctxs.setdefault(c.get("source_id"), make_ctx(c.get("source_id")))
        for t in sorted(tiers.get(c["id"], []), key=lambda x: x.get("id") or 0):
            entries.append(_entry(c, t, judge_tier(db, t, c, ctx)))
        for f, val in judge_location(c):
            locations.append({"source_id": c.get("source_id"), "conference_id": c["id"], "title": c.get("conference_name"),
                              "field": f, "value": val, "reason": data_contract.LOCATION_NOTICE_VALUE,
                              "writes": _location_writes(db, client, c["id"], f, ctx)})
    return {"confs": confs, "entries": entries, "tiers": tiers, "locations": locations}


def apply_locations(db, client, locations: List[Dict[str, Any]], run_id: str) -> Dict[str, Any]:
    """RD2 rule D --apply: empty each listed venue / city through database.patch_conference (CAS on the value read). Contract
    ON: the contract copies the old value (reason location_notice_value) before the write. OFF: the copy is made here first.
    Marks each entry `status` removed | skipped_changed."""
    quarantine.require(client)
    db.set_run_id(run_id)
    done = skipped = 0
    for e in locations:
        cid, f, val, sid = e["conference_id"], e["field"], e["value"], e["source_id"]
        ctx = make_ctx(sid)
        on, _sid = db._contract_on_for(cid, {"source_id": sid}, ctx=ctx)
        if not on:
            quarantine.record(client, [db._qrow(ctx, sid, "conferences", data_contract.LOCATION_NOTICE_VALUE, row_id=cid,
                                                conference_id=cid, field=f, old=val, new={"proposed": None, "written": None})])
        ok = db.patch_conference(cid, {f: None}, expected={f: val}, ctx=ctx if on else None)
        e["status"] = "removed" if ok else "skipped_changed"
        done += bool(ok)
        skipped += (not ok)
    return {"loc_emptied": done, "loc_skipped": skipped}


def summarise(confs: List[Dict[str, Any]], entries: List[Dict[str, Any]], applied: Optional[Dict[int, str]] = None) -> Dict[Any, Dict[str, Any]]:
    """Per source: conferences, stored tiers, kept, removed (would be removed on a dry run) and removed counts by reason."""
    per: Dict[Any, Dict[str, Any]] = {}
    for c in confs:
        per.setdefault(c.get("source_id"), {"conferences": 0, "tiers": 0, "kept": 0, "removed": 0, "by_reason": {}})["conferences"] += 1
    for e in entries:
        p = per.setdefault(e["source_id"], {"conferences": 0, "tiers": 0, "kept": 0, "removed": 0, "by_reason": {}})
        p["tiers"] += 1
        if e["verdict"] == "removed":
            p["removed"] += 1
            p["by_reason"][e["reason"]] = p["by_reason"].get(e["reason"], 0) + 1
        else:
            p["kept"] += 1
    return {k: per[k] for k in sorted(per, key=lambda x: (x is None, x))}


def apply_cleanup(db, client, confs: List[Dict[str, Any]], entries: List[Dict[str, Any]], tiers: Dict[int, List[Dict[str, Any]]],
                  run_id: str) -> Dict[str, Any]:
    """Quarantine copy first, then delete only the removed tier ids (database.delete_pricing_tiers_where, CAS on id + label).
    Fails closed: when data_quarantine is not usable nothing is written. Marks each removed entry `status`:
    removed | skipped_changed (edited / gone since the read) | not_applied (run aborted before it). Returns {'deleted', 'skipped', 'aborted'}."""
    quarantine.require(client)                                   # raises QuarantineUnavailable before any write
    db.set_run_id(run_id)
    by_conf = {c["id"]: c for c in confs}
    groups: Dict[int, Dict[str, List[Dict[str, Any]]]] = defaultdict(lambda: defaultdict(list))
    for e in entries:
        if e["verdict"] == "removed":
            groups[e["conference_id"]][e["reason"]].append(e)
    deleted = skipped = 0
    aborted: Optional[str] = None
    for cid in sorted(groups):
        conf = by_conf[cid]
        full = {t["id"]: t for t in tiers.get(cid, [])}
        sid = conf.get("source_id")
        ctx = make_ctx(sid)
        on, _sid = db._contract_on_for(cid, conf, ctx=ctx)
        try:
            if not on:
                # the helper copies only when the contract is ON for the source: copy here, BEFORE any delete
                rows = [db._qrow(ctx, sid, "pricing_tiers", reason, row_id=e["tier_id"], conference_id=cid, old=full[e["tier_id"]])
                        for reason, es in groups[cid].items() for e in es if e["tier_id"] in full]
                quarantine.record(client, rows)
            for reason, es in groups[cid].items():
                ids = [e["tier_id"] for e in es if e["tier_id"] in full]
                if not ids:
                    continue
                db.delete_pricing_tiers_where(cid, ids, ctx=ctx, reason=reason,
                                              expected_labels={e["tier_id"]: e["label"] for e in es if e["tier_id"] in full})
        except quarantine.QuarantineUnavailable as e:
            aborted = f"{type(e).__name__}: {str(e)[:160]} (conference {cid}); stopped, nothing further written"
            break
        left = {r["id"] for r in (client.table("pricing_tiers").select("id").eq("conference_id", cid).execute().data or [])}
        for es in groups[cid].values():
            for e in es:
                gone = e["tier_id"] not in left
                e["status"] = "removed" if gone else "skipped_changed"
                deleted += gone
                skipped += (not gone)
    for es in (e for g in groups.values() for gs in g.values() for e in gs):
        es.setdefault("status", "not_applied")
    return {"deleted": deleted, "skipped": skipped, "aborted": aborted}


# ------------------------------------------------------------------------------------------------ report

def _money(e: Dict[str, Any]) -> str:
    return f"{e['amount']} {e['currency']}"


def _cell(v: Any) -> str:
    return str(v if v is not None else "").replace("|", "/").replace("\n", " ")


def report_json(args_info: Dict[str, Any], per: Dict[Any, Dict[str, Any]], entries: List[Dict[str, Any]],
                list_all: Iterable[int], result: Optional[Dict[str, Any]],
                locations: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    removed = [e for e in entries if e["verdict"] == "removed"]
    la = set(list_all)
    return {"generated": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"), **args_info,
            "totals": {"tiers": len(entries), "removed": len(removed), "kept": len(entries) - len(removed),
                       "by_reason": dict(Counter(e["reason"] for e in removed))},
            "result": result, "per_source": {str(k): v for k, v in per.items()},
            "locations": locations or [],
            "removed": removed, "listed_in_full": {str(s): [e for e in entries if e["source_id"] == s] for s in sorted(la)}}


def report_md(rep: Dict[str, Any]) -> str:
    mode = "APPLIED" if rep["apply"] else "DRY RUN (nothing written)"
    t = rep["totals"]
    L = [f"# Stored junk-price clean-up - {mode}", "",
         f"Generated {rep['generated']} · run id `{rep['run_id']}` · sources: {rep['sources']}", "",
         "Judged by the STATIC fee rules only (`data_contract.tier_static_reason` + centre charge); no page evidence is used, "
         "so a price is never removed because a page could not confirm it. Removed prices are copied to the holding table first "
         "and restorable: `tools/restore_quarantine.py --run-id <run id> --apply`.", "",
         f"**{t['tiers']} stored tiers judged; {t['removed']} {'removed' if rep['apply'] else 'would be removed'}, {t['kept']} kept.**"]
    if rep.get("result"):
        r = rep["result"]
        L.append(f"Deleted {r['deleted']}, skipped (changed since read) {r['skipped']}." + (f" **ABORTED: {r['aborted']}**" if r.get("aborted") else ""))
    L += ["", "## Per source", "", "| source | live events | tiers | kept | removed | by reason |", "|---|---|---|---|---|---|"]
    for sid, p in rep["per_source"].items():
        L.append(f"| {sid} | {p['conferences']} | {p['tiers']} | {p['kept']} | {p['removed']} | "
                 f"{', '.join(f'{k} {v}' for k, v in sorted(p['by_reason'].items())) or '-'} |")
    locs = rep.get("locations") or []
    L += ["", f"## Stored venue / city notices (RD2 rule D): {len(locs)}", ""]
    if not locs:
        L.append("None.")
    else:
        L += ["| source | conf | title | field | stored value | reason | contract also writes | status |",
              "|---|---|---|---|---|---|---|---|"]
        for e in locs:
            extra = {k: v for k, v in (e.get("writes") or {}).items() if k != e["field"]}
            L.append(f"| {e['source_id']} | {e['conference_id']} | {_cell(e['title'])} | {e['field']} | {_cell(e['value'])} | "
                     f"{e['reason']} | {_cell(extra) if extra else '-'} | {e.get('status', 'would empty')} |")
    L += ["", "## Every removed price", ""]
    if not rep["removed"]:
        L.append("None.")
    else:
        L += ["| source | conf | title | label | amount | reason | detail | status |", "|---|---|---|---|---|---|---|---|"]
        for e in rep["removed"]:
            L.append(f"| {e['source_id']} | {e['conference_id']} | {_cell(e['title'])} | {_cell(e['label'])} | {_money(e)} | "
                     f"{e['reason']} | {_cell(e['detail'])} | {e.get('status', 'would remove')} |")
    for sid, es in rep["listed_in_full"].items():
        L += ["", f"## Source {sid}: every stored tier, one by one", ""]
        if not es:
            L.append("No stored tiers on live events.")
            continue
        L += ["| conf | title | label | amount | verdict | reason | detail |", "|---|---|---|---|---|---|---|"]
        for e in es:
            L.append(f"| {e['conference_id']} | {_cell(e['title'])} | {_cell(e['label'])} | {_money(e)} | "
                     f"{e.get('status') or e['verdict']} | {e['reason'] or ''} | {_cell(e['detail'])} |")
    return "\n".join(L) + "\n"


def write_reports(out: str, rep: Dict[str, Any]) -> Tuple[Path, Path]:
    stem = Path(out)
    stem.parent.mkdir(parents=True, exist_ok=True)
    j, m = stem.with_name(stem.name + ".json"), stem.with_name(stem.name + ".md")
    j.write_text(json.dumps(quarantine.json_safe(rep), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    m.write_text(report_md(rep), encoding="utf-8")
    return m, j


def _ids(raw: str) -> List[int]:
    return [int(x) for x in raw.replace(" ", "").split(",") if x]


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--sources", help="comma-separated source ids, e.g. 14,17,51")
    g.add_argument("--all", action="store_true", help="every source")
    ap.add_argument("--out", required=True, help="report path stem: writes <out>.md and <out>.json")
    ap.add_argument("--apply", action="store_true", help="quarantine then delete the junk tiers; default is a dry run")
    ap.add_argument("--run-id", dest="run_id", help="quarantine run id (default env QUARANTINE_RUN_ID, else cleanup-<YYYYMMDD>)")
    ap.add_argument("--list-all", dest="list_all", default=",".join(map(str, DEFAULT_LIST_ALL)),
                    help="source ids whose EVERY stored tier is listed with its verdict (default 51 = EANM; '' for none)")
    args = ap.parse_args(argv)
    sources = None if args.all else _ids(args.sources)
    list_all = _ids(args.list_all)
    run_id = args.run_id or (os.environ.get("QUARANTINE_RUN_ID") or "").strip() or f"cleanup-{_dt.date.today():%Y%m%d}"
    import database as db            # lazy: importing it opens the Supabase client
    client = db.supabase
    if args.apply and not quarantine.table_available(client, refresh=True):
        print("ABORT: data_quarantine is missing or unreadable - nothing was written (apply migration 20261208000000).")
        return 2
    sc = scan(db, client, sources)
    per = summarise(sc["confs"], sc["entries"])
    result = None
    if args.apply:
        try:
            result = apply_cleanup(db, client, sc["confs"], sc["entries"], sc["tiers"], run_id)
            if not result.get("aborted"):
                result.update(apply_locations(db, client, sc["locations"], run_id))
        except quarantine.QuarantineUnavailable as e:
            print(f"ABORT: {e} - nothing was written.")
            return 2
    rep = report_json({"apply": bool(args.apply), "run_id": run_id, "sources": "all" if sources is None else sources}, per,
                      sc["entries"], list_all, result, sc["locations"])
    md, js = write_reports(args.out, rep)
    t = rep["totals"]
    print(f"{'APPLY' if args.apply else 'DRY RUN'}: {t['tiers']} stored tiers judged, {t['removed']} "
          f"{'removed' if args.apply else 'would be removed'}, {t['kept']} kept")
    for sid, p in per.items():
        print(f"  source {sid}: {p['conferences']} live events, {p['tiers']} tiers, kept {p['kept']}, removed {p['removed']}"
              + (f"  {p['by_reason']}" if p["by_reason"] else ""))
    locs = sc["locations"]
    print(f"stored venue / city notices (RD2 rule D): {len(locs)} {'listed' if not args.apply else 'judged'}")
    for e in locs:
        print(f"  source {e['source_id']} conf {e['conference_id']}: {e['field']} {str(e['value'])[:40]!r}"
              + (f" -> {e.get('status')}" if args.apply else "  (would empty)"))
    if result:
        print(f"deleted {result['deleted']}, skipped {result['skipped']}" + (f"; ABORTED: {result['aborted']}" if result["aborted"] else "")
              + (f"; venue/city emptied {result['loc_emptied']}, skipped {result['loc_skipped']}" if "loc_emptied" in result else ""))
    print(f"report: {md} and {js}" + ("" if args.apply else "  (dry run, nothing written to the database)"))
    return 1 if result and result["aborted"] else 0


if __name__ == "__main__":
    sys.exit(main())
