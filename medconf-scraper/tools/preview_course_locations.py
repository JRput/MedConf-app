"""Read-only dry run of the multi-location rule (RDISP D2b) for every course-hub source.

For each source whose extractor sets ALWAYS_REDETAIL (and any source with stored future sessions), reads the live (not archived) conferences
and their stored FUTURE course_sessions and computes what scraper._place_summary would write:
  - more than one distinct city -> parent venue/city/region NULL + location_* columns
  - one city -> parent place kept, location_count = 1
Prints per source: courses with sessions, rows whose parent place would be cleared, rows that
would gain/change location_*, and 3 examples (city/venue -> location line).
Never writes to the database. Needs SUPABASE_URL / SUPABASE_KEY (.env).

Run from medconf-scraper/:  ./.venv/bin/python -m tools.preview_course_locations
"""
from __future__ import annotations

import os
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PAGE = 1000


def location_line(summary: dict) -> str:
    n, sample = summary.get("location_count"), summary.get("location_sample") or []
    if not n:
        return ""
    if n == 1:
        return "1 location"
    more = n - len(sample)
    return f"{n} locations · e.g. {', '.join(sample)}" + (f" +{more} more" if more > 0 else "")


def hub_source_ids() -> list:
    from extractors import EXTRACTOR_REGISTRY
    return sorted(i for i, cls in EXTRACTOR_REGISTRY.items() if getattr(cls, "ALWAYS_REDETAIL", False) is True)


def main() -> int:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    from supabase import create_client
    import location
    from scraper import _place_summary
    cl = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    today = date.today().isoformat()

    def places(rows):
        out = []
        for s in rows:
            try:
                _, res = location.normalise_row({"city": s.get("city"), "region": s.get("region"),
                                                 "venue_name": s.get("venue_name")},
                                                include_country=False, title_key="_none")
                out.append({"city": res.city or None, "region": res.region or None})
            except Exception:  # noqa: BLE001
                out.append({"city": s.get("city"), "region": s.get("region")})
        return out

    def sources_with_future_sessions():
        """Non-hub sources can emit sessions too (Derma 71, ATACC 82, Interface 83): the rule applies to them."""
        ids, off = set(), 0
        while True:
            b = (cl.table("course_sessions").select("course_id").gte("start_date", today)
                 .order("id").range(off, off + PAGE - 1).execute().data or [])
            ids |= {r["course_id"] for r in b}
            if len(b) < PAGE:
                break
            off += PAGE
        ids, out = sorted(ids), set()
        for i in range(0, len(ids), 100):
            out |= {r["source_id"] for r in cl.table("conferences").select("source_id")
                    .in_("id", ids[i:i + 100]).execute().data or []}
        return out

    total_changed = 0
    for sid in sorted(set(hub_source_ids()) | sources_with_future_sessions()):
        try:
            courses = (cl.table("conferences")
                       .select("id,conference_name,city,venue_name,region,location_count")
                       .eq("source_id", sid).eq("archived", False).order("id").execute().data or [])
        except Exception as e:  # noqa: BLE001 - migration 20261205000004 not applied yet
            if "location_count" not in str(e):
                raise
            courses = (cl.table("conferences").select("id,conference_name,city,venue_name,region")
                       .eq("source_id", sid).eq("archived", False).order("id").execute().data or [])
        by_course: dict = {}
        for chunk_start in range(0, len(courses), 100):
            ids = [c["id"] for c in courses[chunk_start:chunk_start + 100]]
            off = 0
            while True:
                batch = (cl.table("course_sessions").select("course_id,city,region,venue_name")
                         .in_("course_id", ids).gte("start_date", today).order("id")
                         .range(off, off + PAGE - 1).execute().data or [])
                for r in batch:
                    by_course.setdefault(r["course_id"], []).append(r)
                if len(batch) < PAGE:
                    break
                off += PAGE
        with_sessions = cleared = summarised = 0
        examples = []
        for c in courses:
            sess = by_course.get(c["id"])
            if not sess:
                continue
            with_sessions += 1
            summ = _place_summary(places(sess))
            if not summ:
                continue
            clears = any(k in summ for k in ("city", "venue_name", "region")) and any(
                c.get(k) for k in ("city", "venue_name", "region"))
            if clears:
                cleared += 1
            if summ.get("location_count") != c.get("location_count"):
                summarised += 1
            if clears and len(examples) < 3:
                before = " · ".join(x for x in (c.get("city"), c.get("venue_name")) if x) or "-"
                examples.append(f"    #{c['id']} {(c['conference_name'] or '')[:40]!r}: {before}  ->  {location_line(summ)}")
        total_changed += cleared
        print(f"source {sid}: live courses {len(courses)}, with future sessions {with_sessions}, "
              f"parent place cleared {cleared}, location_* would change {summarised}")
        for e in examples:
            print(e)
    print(f"TOTAL rows whose parent venue/city/region the rule clears: {total_changed}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
