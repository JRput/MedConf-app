"""Specialties of ten stored events: python correct.py [--apply]. Run from medconf-scraper/.

The owner's rule R1 (11 Dec 2026) keeps stored specialties fixed, so patch_conference refuses these. On 31 Dec 2026 18:33 UTC the
owner approved exactly these ten as a one-off, from a list of old and new values. So: these ids only, only while the stored value
is still the one the owner was shown, old value copied to data_quarantine first, written by the owner route of database.py."""
import os
import sys

os.environ.setdefault("QUARANTINE_DAYS", "90")
import database as db
import quarantine

RUN = "owner-specialties-20261231"
WANT = {1888: ("Mental Health", "Colorectal Surgery"), 4014: ("Cardiology", "Radiology"), 4016: ("Cardiology", "Radiology"),
        4017: ("Cardiology", "Radiology"), 4018: ("Cardiology", "Radiology"), 4394: ("Internal Medicine", "Emergency Medicine"),
        579: ("General Practice", "Emergency Medicine"), 3307: ("Orthopaedics", "Hand Surgery"),
        1962: ("Continuing professional development", "Paediatrics"), 4243: ("Mental Health", "General Practice")}
apply = "--apply" in sys.argv
bad = 0
if apply:
    quarantine.require(db.supabase)
for cid, (old, new) in WANT.items():
    row = db.supabase.table("conferences").select("id,conference_name,specialty,archived,source_id").eq("id", cid).single().execute().data
    now = row["specialty"]
    if now == old and apply:
        quarantine.record(db.supabase, [quarantine.make_row(
            run_id=RUN, source_id=row["source_id"], table_name="conferences", reason_code="replaced", writer="tool:owner_specialties",
            row_id=cid, conference_id=cid, field="specialty", old_value=old, new_value={"proposed": new, "written": new})])
        db.restore_conference_values(cid, {"specialty": new}, {"specialty": old})
        now = db.supabase.table("conferences").select("specialty").eq("id", cid).single().execute().data["specialty"]
    ok = now == new if apply else now in (old, new)
    bad += not ok
    print(cid, row["conference_name"][:50], "|", old, "->", new, "| stored now:", now, "| archived", row["archived"], "| OK" if ok else "| NOT CHANGED")
sys.exit(1 if bad else 0)
