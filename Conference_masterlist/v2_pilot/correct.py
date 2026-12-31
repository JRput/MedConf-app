"""Specialties of ten stored events (agreed list, 31 Dec 2026): python correct.py [--apply]. Run from medconf-scraper/."""
import sys

import database as db

WANT = {1888: "Colorectal Surgery", 4014: "Radiology", 4016: "Radiology", 4017: "Radiology", 4018: "Radiology", 4394: "Emergency Medicine", 579: "Emergency Medicine",
        3307: "Hand Surgery", 1962: "Paediatrics", 4243: "General Practice"}
apply = "--apply" in sys.argv
bad = 0
if apply:
    import quarantine
    quarantine.require(db.supabase)
    db.set_run_id("specialties-20261231")
for cid, new in WANT.items():
    row = db.supabase.table("conferences").select("*").eq("id", cid).single().execute().data
    old = row["specialty"]
    if old == new:
        print(cid, "already", new)
        continue
    ctx = db.tool_context("specialties_20261231", row["source_id"])
    if apply:
        ok = db.patch_conference(cid, {"specialty": new}, expected={"specialty": old, "archived": False}, ctx=ctx, existing=row)
        now = db.supabase.table("conferences").select("specialty").eq("id", cid).single().execute().data["specialty"]
        bad += now != new
        print(cid, row["conference_name"][:50], old, "->", now, ok)
    else:
        import data_contract
        v = data_contract.check_conference({"specialty": new}, dict(row), ctx)
        print(cid, row["conference_name"][:50], "|", old, "->", new, "| archived", row["archived"], "| refused:", [r.reason_code for r in v.rejections], v.reject_row)
sys.exit(1 if bad else 0)
