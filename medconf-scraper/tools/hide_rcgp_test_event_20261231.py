"""One-off (owner, 2026-12-31): hide conference 3076 "Genetic Haemochromatosis test event" (RCGP), whose page is empty.
The RCGP reader no longer lists test events (RCGPExtractor.keep_shell). Dry run by default; --apply archives it.
Undo: tools/restore_quarantine.py --run-id hide-rcgp-test-20261231 --apply"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
RUN_ID, TOOL, CID = "hide-rcgp-test-20261231", "hide_rcgp_test_event_20261231", 3076
TITLE = "Genetic Haemochromatosis test event"


def main(argv=None) -> int:
    apply = "--apply" in (sys.argv[1:] if argv is None else argv)
    import database as db
    import quarantine
    db.set_run_id(RUN_ID)
    row = db.supabase.table("conferences").select("*").eq("id", CID).execute().data[0]
    print({k: row.get(k) for k in ("id", "source_id", "conference_name", "archived", "last_seen_at", "last_detail_at",
                                   "last_detail_outcome")})
    if row["conference_name"] != TITLE or row["archived"]:
        print("SKIP: another title, or hidden already")
        return 1
    if not apply:
        print("DRY RUN: would archive")
        return 0
    quarantine.record(db.supabase, [quarantine.make_row(
        run_id=RUN_ID, source_id=row["source_id"], table_name="conferences", reason_code="owner_hidden", writer=f"tool:{TOOL}",
        row_id=CID, conference_id=CID, field="archived", old_value=False, new_value={"written": True})], dedupe=False)
    ok = db.patch_conference(CID, {"archived": True}, expected={"archived": False}, existing=row,
                             ctx=db.tool_context(TOOL, row["source_id"]))
    print("archived" if ok else "SKIP: changed since read")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
