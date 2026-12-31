"""One-off (2026-12-31): clear wrong stored places on BAETS masterclasses and two RCGP AKT courses.

  2159 BAETS Thyroid Masterclass     venue 'Royal College of Surgeons of Edinburgh' -> NULL, city 'London' -> NULL
  2164 BAETS Parathyroid Masterclass venue 'Royal College of Surgeons of Edinburgh' -> NULL, city 'Edinburgh' -> NULL
  2137 RCGP AKT preparation course   venue 'Royal College of General Practitioners' -> NULL (no address on the page)
  4300 RCGP south-west AKT SPEX      archived False -> True (owner, 2026-12-31: invitation-only, hidden; the RCGP
                                     reader no longer lists it, see RCGPExtractor.keep_shell)

Both BAETS courses are held in Birmingham (RCS Edinburgh booking pages); the fixed BAETS reader stores city Birmingham
with that page as evidence on its next read (or `main.py --run-now --source 46 --recheck-all`). 'London' came from
BAETS's office address in the footer; the college is where people book, not the place.

Dry run by default. `--apply`: each old value is copied to data_quarantine first (run id below), then cleared only if the
row still holds it (compare-and-swap). Undo: tools/restore_quarantine.py --run-id repair-baets-rcgp-20261231 --apply
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

RUN_ID = "repair-baets-rcgp-20261231"
TOOL = "repair_baets_rcgp_venues_20261231"
# conference id -> {field: (old value, new value)}
FIXES = {
    2159: {"venue_name": ("Royal College of Surgeons of Edinburgh", None), "city": ("London", None)},
    2164: {"venue_name": ("Royal College of Surgeons of Edinburgh", None), "city": ("Edinburgh", None)},
    2137: {"venue_name": ("Royal College of General Practitioners", None)},
    4300: {"archived": (False, True)},
}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    os.environ.setdefault("QUARANTINE_RUN_ID", RUN_ID)
    import database as db
    import quarantine
    db.set_run_id(RUN_ID)
    rows = (db.supabase.table("conferences").select("id,source_id,conference_name,venue_name,city,archived")
            .in_("id", list(FIXES)).execute().data or [])
    done = skipped = 0
    print(f"{'APPLY' if args.apply else 'DRY RUN'}: {len(FIXES)} rows planned")
    for r in sorted(rows, key=lambda x: x["id"]):
        want = FIXES[r["id"]]
        stale = {f: r.get(f) for f, (old, _new) in want.items() if r.get(f) != old}
        line = f"  #{r['id']} src {r['source_id']} {str(r['conference_name'])[:50]!r}: " + ", ".join(
            f"{f} {old!r} -> {new!r}" for f, (old, new) in want.items())
        if stale or (r.get("archived") and "archived" not in want):
            print(line + f" | SKIP (row now {stale or 'archived'})")
            skipped += 1
            continue
        if not args.apply:
            print(line)
            continue
        quarantine.record(db.supabase, [quarantine.make_row(
            run_id=RUN_ID, source_id=r["source_id"], table_name="conferences", reason_code="repair_wrong_venue",
            writer=f"tool:{TOOL}", conference_id=r["id"], field=f, old_value=old, new_value={"written": new})
            for f, (old, new) in want.items()], dedupe=False)
        landed = db.patch_conference(r["id"], {f: new for f, (_o, new) in want.items()},
                                     expected={f: old for f, (old, _n) in want.items()},
                                     ctx=db.tool_context(TOOL, r["source_id"]))
        done += bool(landed)
        skipped += not landed
        print(line + (" cleared" if landed else " changed since read, skipped"))
    missing = set(FIXES) - {r["id"] for r in rows}
    if missing:
        print(f"  not found: {sorted(missing)}")
    if args.apply:
        print(f"cleared {done}, skipped {skipped}")
    print(f"undo: ./.venv/bin/python tools/restore_quarantine.py --run-id {RUN_ID} --apply")
    return 0


if __name__ == "__main__":
    sys.exit(main())
