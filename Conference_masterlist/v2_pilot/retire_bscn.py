"""Retire 6513 (BSCN teaching course as listed by ILAE British, 245) in favour of 6797 (BSCN's own entry, 311). Run from medconf-scraper/.

tools/merge_duplicate_events.py takes pairs of one source only. Same steps here for this one pair: re-read and check, holding copy first,
archive (never delete), move user references. The kept row is not touched. Undo: holding copies under run id RUN."""
import os
import sys

os.environ.setdefault("QUARANTINE_DAYS", "90")
import database as db
from tools.merge_duplicate_events import merged_address

RUN, KEEP, DROP = "merge-bscn-20261231", (6797, 311), (6513, 245)
sb = db.supabase


def read(cid):
    return sb.table("conferences").select("*").eq("id", cid).single().execute().data


keep, drop = read(KEEP[0]), read(DROP[0])
bad = [f"{n}: {r[k]!r}" for n, r, k, want in (
    ("keep source", keep, "source_id", KEEP[1]), ("drop source", drop, "source_id", DROP[1]), ("keep archived", keep, "archived", False),
    ("drop archived", drop, "archived", False), ("start", drop, "start_date", keep["start_date"]), ("end", drop, "end_date", keep["end_date"]),
    ("city", drop, "city", keep["city"])) if r[k] != want]
if db.dedupe_title_key(keep["conference_name"]) != db.dedupe_title_key(drop["conference_name"]):
    bad.append("titles differ")
if bad:
    sys.exit(f"refused, nothing changed: {bad}")
tiers = sb.table("pricing_tiers").select("*").eq("conference_id", drop["id"]).execute().data or []
sessions = sb.table("course_sessions").select("*").eq("course_id", drop["id"]).execute().data or []
kr, dr = db.conference_references(keep["id"], sb), db.conference_references(drop["id"], sb)
ops = db.plan_reference_moves(drop["id"], keep["id"], dr["moved"], kr["moved"])
print("holding copies:", len(db.hold_merged_event_copy(keep["id"], drop, tiers, sessions, run_id=RUN, writer="tool:merge_duplicate_events", client=sb)))
ok = db.patch_conference(drop["id"], {"archived": True, "source_url": merged_address(drop["source_url"], keep["id"])},
                         expected={"source_url": drop["source_url"], "archived": False},
                         ctx=db.tool_context("merge_duplicate_events", drop["source_id"]), existing=drop)
if not ok:
    sys.exit("the row changed since it was read: not archived")
print("references moved:", db.apply_reference_moves(ops, drop["id"], keep["id"], client=sb) or "none")
after = read(DROP[0])
print("6513 archived:", after["archived"], after["source_url"], "| 6797 archived:", read(KEEP[0])["archived"])
