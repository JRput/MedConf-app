"""Archive RCPE (source 30) ceremony rows: a diploma ceremony is not a course or conference (owner, 2026-12-16).

The RCPE extractor no longer lists ceremony cards (extractors/rcpe.py `is_ceremony`). This tool archives the rows that
were stored before that change (on 2026-12-16: 1889, 1899, 1905, 1907, the "MRCP(UK) Diploma Ceremony" events).
Rows are archived, never deleted (project rule).

Candidates: every live source-30 row whose conference_name names a ceremony. Each write touches ONE column of ONE row
and is compare-and-swap: archived = true WHERE id = N AND conference_name = <name as read> AND archived = false. A row
changed since it was read is left alone (logged). Nothing else is written. Undo: set archived = false on the row.

Dry-run (default) never writes.

Run from medconf-scraper/:  ./.venv/bin/python tools/archive_rcpe_ceremonies.py [--apply]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SOURCE_ID = 30
COLS = "id,conference_name,start_date,source_url,archived"


def candidates(rows: list[dict]) -> list[dict]:
    from extractors.rcpe import is_ceremony
    return [r for r in rows if not r.get("archived") and is_ceremony(r.get("conference_name"))]


def _live_rows(db) -> list[dict]:
    out, off = [], 0
    while True:
        chunk = (db.table("conferences").select(COLS).eq("source_id", SOURCE_ID).eq("archived", False)
                 .order("id").range(off, off + 999).execute().data)
        out += chunk
        if len(chunk) < 1000:
            return out
        off += 1000


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--apply", action="store_true", help="write (compare-and-swap); default is a dry run")
    args = ap.parse_args(argv)

    import database
    live = _live_rows(database.supabase)
    rows = candidates(live)
    print(f"{'APPLY' if args.apply else 'DRY RUN'}: {len(live)} live RCPE rows, {len(rows)} ceremony rows\n")
    written = lost = 0
    for r in rows:
        print(f"[{r['id']}] ARCHIVE {r['conference_name']!r} start={r.get('start_date')}\n        {r.get('source_url')}")
        if not args.apply:
            continue
        landed = database.patch_conference(
            r["id"], {"archived": True},
            expected={"conference_name": r["conference_name"], "archived": False},
            ctx=database.tool_context("archive_rcpe_ceremonies", SOURCE_ID))
        if landed:
            written += 1
            print("        WROTE archived=true")
        else:
            lost += 1
            print("        NOT WRITTEN: row changed since it was read (compare-and-swap)")
    print(f"\nsummary: candidates={len(rows)} written={written} not_written={lost}"
          + ("" if args.apply else "  (dry run, nothing written)"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
