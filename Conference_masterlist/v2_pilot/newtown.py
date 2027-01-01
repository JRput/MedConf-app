"""Country of event 7172 (ANZSPM acupuncture course): python newtown.py [--apply]. Run from medconf-scraper/.

The organiser's event page says "Mary Potter Hospice ... 48 Mein Street NEWTOWN 6242 NEW ZEALAND" (read 1 Jan 2027). The town alone was
taken for the Newtown in Wales. Old values are copied to data_quarantine first; written only while they are still the stored ones."""
import os
import sys

os.environ.setdefault("QUARANTINE_DAYS", "90")
import database as db
import quarantine

RUN, CID = "newtown-nz-20270101", 7172
OLD, NEW = {"country": "United Kingdom", "region": "Wales"}, {"country": "New Zealand", "region": None}
apply = "--apply" in sys.argv


def stored():
    return db.supabase.table("conferences").select("source_id,conference_name,city,country,region").eq("id", CID).single().execute().data


row = stored()
now = {k: row[k] for k in OLD}
if now == OLD and row["city"] == "Newtown" and row["source_id"] == 481 and apply:
    quarantine.require(db.supabase)
    quarantine.record(db.supabase, [quarantine.make_row(
        run_id=RUN, source_id=481, table_name="conferences", reason_code="replaced", writer="tool:newtown", row_id=CID, conference_id=CID,
        field=k, old_value=OLD[k], new_value={"proposed": NEW[k], "written": NEW[k]}) for k in OLD])
    db.restore_conference_values(CID, NEW, OLD)
    row = stored()
    now = {k: row[k] for k in OLD}
print(CID, row["conference_name"], row["city"], now)
sys.exit(0 if now == (NEW if apply else OLD) else 1)
