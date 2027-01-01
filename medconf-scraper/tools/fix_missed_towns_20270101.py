"""One-off (2027-01-01, owner: "Prepare the fix"): seven events whose organiser names the town, but whose reader missed it, so the Atlas had
no pin for them. Every value was read on the page named here on 2027-01-01; the readers now read the same.

Dry run by default. `--apply` writes through database.patch_conference (compare-and-swap) after copying the old values to data_quarantine;
`--undo [--apply]` puts them back where the row still holds ours. Run from medconf-scraper/ with DATA_CONTRACT_SOURCES=all:
  python tools/fix_missed_towns_20270101.py [--undo] [--apply]
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

TOOL = "fix_missed_towns_20270101"
RUN_ID = "missed-towns-20270101"
REASON = "owner_event_town"
UK, US = "United Kingdom", "United States"
FIELDS = ("city", "region", "country", "venue_name", "venue_address", "event_format")
BIR = "https://www.mybir.org.uk/l/s/community-event?language=en_GB&id="
# id: (what to write, the page that says so)
FIX = {
    6690: ({"city": "London"}, "https://www.sleepsociety.org.uk/event/10th-clinical-update-sleep-international-conference/"),
    6806: ({"venue_name": "The Royal National Hotel", "city": "London", "region": "London", "country": UK, "event_format": "in_person"}, BIR + "a17QC00006SJaOpYAL"),
    6809: ({"venue_name": "Holland House Hotel & Spa", "city": "Cardiff", "region": "Wales", "country": UK, "event_format": "in_person"}, BIR + "a17QC00006c8qkWYAQ"),
    6813: ({"venue_name": "NCVO London", "city": "London", "region": "London", "country": UK, "event_format": "in_person"}, BIR + "a17QC00006OOWMcYAP"),
    7051: ({"venue_name": "Caesars Palace", "city": "Las Vegas"}, "https://www.asnr.org/events/asnr-2029-annual-meeting/"),
    7163: ({"venue_name": "New Zealand Convention Centre", "venue_address": "101 Hobson Street", "city": "Auckland"},
           "https://acem.org.au/events-library/42nd-annual-scientific-meeting-2027/"),
    7445: ({"venue_name": "American Society of Nuclear Cardiology Headquarters", "venue_address": "10300 Eaton Place", "city": "Fairfax"},
           "https://www.asnc.org/event/asnc-cardiac-pet-mbf-hands-on-workshop/"),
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
        want, url = FIX[row["id"]]
        patch = {k: v for k, v in want.items() if row.get(k) != v}
        head = f"  #{row['id']} {row['conference_name'][:50]}: " + ", ".join(f"{k} {row.get(k)!r} -> {x!r}" for k, x in patch.items())
        if row.get("archived") or row.get("city") or any(row.get(k) for k in patch):
            print(f"{head} SKIP: changed since the review")
            continue
        shown = ", ".join(x for x in (want.get("venue_name") or row.get("venue_name"), want.get("venue_address"), want["city"], want.get("country") or row.get("country")) if x)
        ctx = db.tool_context(TOOL, row["source_id"], methods={"city": "review", "venue_name": "review"},
                              corpus=[EvidenceText(url, "strong", "structured", f"Venue: {shown}")])
        v = data_contract.check_conference(dict(patch), row, ctx)
        lost = {k: v.row.get(k) for k in patch if v.row.get(k) != patch[k]}
        extra = {k: v.row[k] for k in FIELDS if k in v.row and k not in patch and v.row[k] != row.get(k)}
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
                                 expected={k: row.get(k) for k in ("archived", *FIELDS)})
        saved += bool(ok)
        print(head + (" SAVED" if ok else " SKIP: changed since read"))
    print(f"{len(rows)} found, ready {ready}, saved {saved}")
    return 0 if ready == len(FIX) and (saved == ready or not args.apply) else 1


if __name__ == "__main__":
    sys.exit(main())
