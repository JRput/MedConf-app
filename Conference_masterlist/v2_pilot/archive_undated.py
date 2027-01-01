"""Archive 6970 (AACAP 2031): the meeting is more than four years away, so its days could not be stored and the row stands without a date.
The corrected reader lists it again once it is in reach, at the same address. Run from medconf-scraper/."""
import sys

import database as db

row = db.supabase.table("conferences").select("*").eq("id", 6970).single().execute().data
if row["archived"]:
    sys.exit("already archived")
if row["source_id"] != 270 or row["start_date"]:
    sys.exit("refused: not the row that was looked at")
ok = db.patch_conference(6970, {"archived": True}, expected={"archived": False}, ctx=db.tool_context("archive_undated", 270), existing=row)
print("6970 archived" if ok else "6970 NOT archived")
sys.exit(0 if ok else 1)
