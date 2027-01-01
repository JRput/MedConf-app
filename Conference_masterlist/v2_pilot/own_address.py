"""Give the other rows retired on 31 Dec 2026 their own address back (see tools/merge_duplicate_events.py, step 3): archived rows only,
only while no other row holds the address. A page that is listed again then finds its archived row, which stays archived."""
import re
import sys

import database as db
from tools.merge_duplicate_events import RETIRE_PAIRS, RETIRED_AGAIN

sb, bad = db.supabase, 0
again = {p["keep"] for p in RETIRED_AGAIN}
for p in RETIRE_PAIRS:
    if p["keep"] in again:
        continue
    row = sb.table("conferences").select("*").eq("id", p["drop"]).single().execute().data
    m = re.fullmatch(r"(.+)#merged-into-(\d+)", row["source_url"])
    if not m:
        print(p["drop"], "already has its own address")
        continue
    held = sb.table("conferences").select("id").eq("source_url", m[1]).execute().data
    if not row["archived"] or int(m[2]) != p["keep"] or held:
        print(p["drop"], "NOT changed: archived", row["archived"], "held by", held)
        bad += 1
        continue
    ok = db.patch_conference(p["drop"], {"source_url": m[1]}, expected={"source_url": row["source_url"], "archived": True},
                             ctx=db.tool_context("merge_duplicate_events", p["source_id"]), existing=row)
    now = sb.table("conferences").select("source_url,archived").eq("id", p["drop"]).single().execute().data
    good = bool(ok) and now == {"source_url": m[1], "archived": True}
    bad += not good
    print(p["drop"], "own address back" if good else f"NOT changed: {now}")
sys.exit(1 if bad else 0)
