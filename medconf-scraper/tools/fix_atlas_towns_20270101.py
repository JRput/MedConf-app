"""One-off (2027-01-01, owner decision "Fix pins and loading"): the state / country six events stand in, so that the Atlas pins them in
the right town. Every value was read on the organiser's page on 2027-01-01.

Dry run by default. `--apply` writes through database.patch_conference (compare-and-swap) after copying the old values to
data_quarantine; `--undo [--apply]` puts them back where the row still holds ours.
Run from medconf-scraper/ with DATA_CONTRACT_SOURCES=all:  python tools/fix_atlas_towns_20270101.py [--undo] [--apply]
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

TOOL = "fix_atlas_towns_20270101"
RUN_ID = "atlas-towns-20270101"
REASON = "owner_event_town"
US = "United States"
PLACE = ("city", "region", "country")
# id: (city as stored now, {what to write}, the organiser's words, their page when it is not the event's own)
FIX = {
    6989: ("Arlington", {"region": "Virginia"}, "Arlington, Virginia", None),
    7261: ("Ardmore", {"region": "Pennsylvania"}, "Ardmore, Pennsylvania", None),
    7006: ("Stevenson", {"region": "Washington"}, "Stevenson, WA", None),
    7007: ("Stevenson", {"region": "Washington"}, "Skamania Lodge, Stevenson, WA", None),
    4115: ("Hillsborough", {"city": "Mount Prospect"}, "SCCM Headquarters, Mount Prospect, IL", None),
    7207: ("San Jose", {"country": "Costa Rica"}, "San Jose, Costa Rica", None),
}


def undo(db, apply: bool) -> int:
    copies = (db.supabase.table("data_quarantine").select("conference_id,field,old_value,new_value").eq("run_id", RUN_ID)
              .eq("reason_code", REASON).execute().data or [])
    by: dict = {}
    for c in copies:
        by.setdefault(c["conference_id"], {})[c["field"]] = (c["old_value"], c["new_value"]["written"])
    for cid, f in sorted(by.items()):
        old, ours = {k: v[0] for k, v in f.items()}, {k: v[1] for k, v in f.items()}
        ok = db.restore_conference_values(cid, old, ours) if apply else None
        print(f"  #{cid} {ours} -> {old}" + ("" if ok is None else " restored" if ok else " SKIP (changed since)"))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--undo", action="store_true")
    args = ap.parse_args(argv)
    import data_contract
    import database as db
    import quarantine
    from evidence import EvidenceText
    if (os.environ.get(data_contract.ENV_SWITCH) or "").strip() != "all":
        print(f"set {data_contract.ENV_SWITCH}=all first (the data contract must judge these writes)")
        return 2
    db.set_run_id(RUN_ID)
    if args.undo:
        return undo(db, args.apply)
    rows = db.supabase.table("conferences").select("*").in_("id", sorted(FIX)).execute().data or []
    ready = saved = 0
    for row in sorted(rows, key=lambda r: r["id"]):
        city, patch, shown, url = FIX[row["id"]]
        head = f"  #{row['id']} {city}: " + ", ".join(f"{k} {row.get(k)!r} -> {x!r}" for k, x in patch.items())
        if row.get("archived") or row.get("city") != city or any(row.get(k) and k != "city" for k in patch):
            print(f"{head} SKIP: changed since the review")
            continue
        ctx = db.tool_context(TOOL, row["source_id"], methods={"city": "review"},
                              corpus=[EvidenceText(url or row["source_url"], "own_page", "structured", f"Location: {shown}")])
        v = data_contract.check_conference(dict(patch), row, ctx)
        lost = {k: v.row.get(k) for k in patch if v.row.get(k) != patch[k]}
        extra = {k: v.row[k] for k in (*PLACE, "venue_name", "event_format") if k in v.row and k not in patch and v.row[k] != row.get(k)}
        if v.reject_row or lost or extra:
            print(f"{head} SKIP: contract refuses {lost or v.reject_reason} / also changes {extra}")
            continue
        ready += 1
        if not args.apply:
            print(head)
            continue
        quarantine.record(db.supabase, [quarantine.make_row(
            run_id=RUN_ID, source_id=row["source_id"], table_name="conferences", reason_code=REASON, writer=f"tool:{TOOL}",
            row_id=row["id"], conference_id=row["id"], field=k, old_value=row.get(k), new_value={"written": x})
            for k, x in patch.items()], dedupe=False)
        ok = db.patch_conference(row["id"], dict(patch), ctx=ctx, existing=row,
                                 expected={k: row.get(k) for k in ("venue_name", "archived", *PLACE)})
        saved += bool(ok)
        print(head + (" SAVED" if ok else " SKIP: changed since read"))
    print(f"{len(rows)} found, ready {ready}, saved {saved}")
    return 0 if ready == len(FIX) and (saved == ready or not args.apply) else 1


if __name__ == "__main__":
    sys.exit(main())
