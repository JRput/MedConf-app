"""One-off (2026-12-31, owner decision "Printed towns plus 9 clear ones"): the town of 59 events, 'online' for 17.

Source of every value: the review of the 120 events that had no town (each page opened on 2026-12-31).
  PRINTED   50 towns the organiser prints on the event's page (or on the page named here).
  INFERRED  9 towns worked out from a venue name / postcode the page does print. The page does NOT print the town: these
            are the owner's one-off exception to the evidence rule, and their field_evidence says so (method 'owner').
  ONLINE    17 events the organiser holds online that were stored in person / hybrid / blank.
Only city (with the region / country it stands in) and event_format are written, plus the four stored "venues" of NOT_A_VENUE,
which are the town itself or no place at all and are emptied. Any other stored city, venue, date or price is never touched: a row that has a city by now, is archived, or (ONLINE) has a venue is skipped. Events held in two towns keep both
names ("Edinburgh and Birmingham").

Dry run by default: prints stored -> planned and what the data contract says. `--apply` writes through
database.patch_conference (compare-and-swap on the values as read) after copying the old values to data_quarantine.
`--undo` (dry run too, add --apply) puts the old values back from those copies wherever the row still holds ours; use it and
not restore_quarantine.py, which cannot put an empty value back.

Run from medconf-scraper/ with DATA_CONTRACT_SOURCES=all:  python tools/save_event_towns_20261231.py [--undo] [--apply]
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

RUN_ID = "event-towns-20261231"
TOOL = "save_event_towns_20261231"
UK, US = "United Kingdom", "United States"
OHIO = "https://www.ohacep.org/aws/OACEP/pt/sp/calendar"
AANS = "https://annualmeeting.aans.org/future-meetings/"
OHIO_VENUE = "Embassy Suites by Hilton Columbus"

# id -> (city, region, country, what the page prints, page when it is not the event's own source_url)
PRINTED = {i: ("Columbus", "Ohio", US, OHIO_VENUE, OHIO) for i in (2977, 2978, 2979, 2980, 2981, 3053, 3054)}
PRINTED.update({
    3080: ("Dublin", "Ohio", US, "Ohio University, Dublin Integrated Education Center",
           "https://www.ohacep.org/aws/OACEP/pt/sp/certifyingexam"),
    2955: ("Bray", None, "Ireland", "Killruddery and Bray Fire Station (day 1: Glencullen)",
           "https://www.ataccgroup.com/product/17-19th-june-2027-atacc-ireland/"),
    4063: ("Newport Beach", "California", US, "900 Newport Center Drive",
           "https://safepartum.com/home/advanced-ob-hemorrhage-workshop/"),
    6719: ("London", "London", UK, "Guy Scadding Building, Cale Street, SW3 6LY",
           "https://www.royalmarsden.nhs.uk/palliative-haematology"),
    6551: ("Paris", None, "France", "Renaissance Paris La Defense Hotel",
           "https://edqualityinstitute.cventevents.com/event/Paris2027/home"),
    4065: ("Edinburgh and Birmingham", None, UK, "RCSEd, Nicolson Street, Edinburgh; RCSEd Birmingham", None),
    6033: ("London", "London", UK, "Jubilee House, 20 Queen Elizabeth Street, SE1 2LS", None),
    6069: ("Panama City", None, "Panama", "Grand Sheraton Panamá", "https://congresoaleh.com"),
    6070: ("Algiers", None, "Algeria", "", None),
    6178: ("Taipei", None, "Taiwan", "NTUH International Convention Center", None),
    6124: ("Chester-le-Street", "North East", UK, "Lumley Castle, Ropery Lane, DH3 4NX",
           "https://www.bsg.org.uk/getmedia/6f1d6532-9a44-4fd7-8644-6346de0ea134/LUMLEY_1.PDF"),
    1654: ("Mawgan Porth", "South West", UK, "Bedruthan Hotel & Spa, TR8 4BU", None),
    3090: ("Manchester", "North West", UK, "", None),
    3072: ("Newcastle", None, UK, "", None),                # the page does not say which Newcastle: no region
    6097: ("Shipley", "Yorkshire and the Humber", UK, "Hollins Hall Hotel, BD17 7QW", None),
    3122: ("Norwich", "East of England", UK, "", None),
    1419: ("Glasgow", "Scotland", UK, "Clinical Anatomy Skills Centre, University of Glasgow", None),
    1996: ("Newport", "Wales", UK, "ICC Wales, Coldra Wood, NP18 1DE", None),
    3934: ("Buenos Aires and Mendoza", None, "Argentina", "", None),
    2174: ("San Diego", "California", US, "San Diego Convention Center", AANS),
    2177: ("Washington DC", "District of Columbia", US, "", AANS),
    3375: ("Newport", "Wales", UK, "ICC Wales",
           "https://associationofbreastsurgery.org.uk/media/2znbiiqn/abs-sponsorship-brochure-2027.pdf"),
    6079: ("Big Sky", "Montana", US, "Big Sky Resort, 50 Big Sky Resort Rd", None),
    4344: ("Sutton Scotney", "South East", UK, "Norton Park Hotel, SO21 3NB", None),
    4685: ("Cambridge", "East of England", UK, "The Clinical School, Addenbrooke's Hospital", None),
    2708: ("Bristol", "South West", UK, "", None),
    2697: ("Colchester", "East of England", UK, "ICENI Centre, Colchester Hospital, CO4 5JL", None),
    2701: ("Colchester", "East of England", UK, "ICENI Centre, Colchester Hospital, CO4 5JL", None),
    6099: ("Cardiff", "Wales", UK, "Cardiff Gate Business Park, CF23 8RS", None),
    6153: ("Slough", "South East", UK, "415 Perth Ave, SL1 4TQ", None),
    3694: ("Chatham", "South East", UK, "Medway Campus, Canterbury Christ Church University", None),
    6676: ("Orpington", "London", UK, "Princess Royal University Hospital, BR6 8ND", None),
    3600: ("Paris", None, "France", "PANASIM Simulation Centre, 75017", None),
    5959: ("Fulbourn", "East of England", UK, "Victoria House, Fulbourn, Cambridge, CB21 5XB", None),
    1399: ("Glasgow", "Scotland", UK, "RCPSG, 232-242 St Vincent Street", None),
    6081: ("Macclesfield", "North West", UK, "Masonic Hall, 1 Riseley Street", None),
    6083: ("Macclesfield", "North West", UK, "Masonic Hall, 1 Riseley Street", None),
})
PRINTED.update({i: ("London", "London", UK, "", None) for i in (3491, 5756, 5757, 6008, 6013, 6098)})
INFERRED = {
    1160: ("London", "London", UK, "postcode NW1 2FB", None),
    4304: ("London", "London", UK, "postcode NW1 2FB", None),
    5963: ("Fulbourn", "East of England", UK, "Bevan Room, Victoria House, CB21 5XA", None),
    3986: ("Newport", "Wales", UK, "ICC Wales", None),
    3646: ("Ajman", None, "United Arab Emirates", "Ajman University UAE", None),
    6603: ("Keele", "West Midlands", UK, "Keele University", None),
    4354: ("St George's", None, "Grenada", "St. George's University, Grenada",
           "https://www.zeffy.com/en-US/ticketing/the-art-of-medicine-conference--2027"),
    4631: ("London", "London", UK, "Homerton HANS Unit", None),
    6435: ("Glasson", None, "Ireland", "Glasson Lakehouse", None),
}
ONLINE = (489, 968, 1455, 1998, 3553, 3562, 3660, 3920, 4095, 4350, 5967, 6221, 6695, 6697, 6700, 6705, 6708)
# stored "venues" that are the town itself or no place at all: emptied in the same write
NOT_A_VENUE = {6069: "Panama City", 6070: "Algiers", 1998: "N/A", 4095: "This event is online via Teams"}
PLACE = ("city", "region", "country")
COLS = "id,source_id,conference_name,source_url,archived,event_format,venue_name," + ",".join(PLACE)


def plan(row: dict):
    """(patch, None) for a stored row, or (None, why it is skipped)."""
    i = row["id"]
    if row.get("archived"):
        return None, "archived"
    if row.get("city"):
        return None, f"has a town already: {row['city']!r}"
    clear = {"venue_name": None} if row.get("venue_name") and row["venue_name"] == NOT_A_VENUE.get(i) else {}
    if i in ONLINE:
        if row.get("event_format") == "online":
            return None, "already online"
        if row.get("venue_name") and not clear:
            return None, f"has a venue: {row['venue_name']!r}"
        return {"event_format": "online", **clear}, None
    if row.get("event_format") == "online":
        return None, "stored as online"
    want = dict(zip(PLACE, {**PRINTED, **INFERRED}[i][:3]))
    clash = {k: row[k] for k in ("region", "country") if row.get(k) and want[k] and row[k] != want[k]}
    if clash:
        return None, f"stored {clash} disagrees"
    return {**{k: v for k, v in want.items() if v and row.get(k) != v}, **clear}, None


def context(db, row: dict):
    """Tool context with the place text that carries the town (none for ONLINE)."""
    from evidence import EvidenceText
    i = row["id"]
    if i in ONLINE:
        return db.tool_context(TOOL, row["source_id"])
    city, _r, _c, shown, url = {**PRINTED, **INFERRED}[i]
    if i in INFERRED:
        text = f"Location: {city} (owner decision 2026-12-31: town worked out, the page prints only '{shown}')"
    else:
        text = f"Location: {city}" + (f" ({shown})" if shown else "")
    return db.tool_context(
        TOOL, row["source_id"], methods={"city": "owner" if i in INFERRED else "review"},
        corpus=[EvidenceText(url or row["source_url"], "strong" if url else "own_page", "structured", text)])


def _name(row):
    return f"#{row['id']} src {row['source_id']} {str(row['conference_name'])[:44]!r}"


def undo(db, apply: bool) -> int:
    copies = (db.supabase.table("data_quarantine").select("conference_id,field,old_value,new_value").eq("run_id", RUN_ID)
              .eq("reason_code", "owner_event_town").execute().data or [])
    by: dict = {}
    for c in copies:
        by.setdefault(c["conference_id"], {})[c["field"]] = (c["old_value"], c["new_value"]["written"])
    n = 0
    for cid, f in sorted(by.items()):
        old, ours = {k: v[0] for k, v in f.items()}, {k: v[1] for k, v in f.items()}
        ok = db.restore_conference_values(cid, old, ours) if apply else None
        n += bool(ok)
        print(f"  #{cid} {ours} -> {old}" + ("" if ok is None else " restored" if ok else " SKIP (changed since)"))
    print(f"undo {'restored ' + str(n) + ' of' if apply else 'would restore'} {len(by)}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--undo", action="store_true")
    args = ap.parse_args(argv)
    import data_contract
    import database as db
    import quarantine
    if (os.environ.get(data_contract.ENV_SWITCH) or "").strip() != "all":
        print(f"set {data_contract.ENV_SWITCH}=all first (the data contract must judge these writes)")
        return 2
    db.set_run_id(RUN_ID)
    if args.undo:
        return undo(db, args.apply)
    ids = sorted([*PRINTED, *INFERRED, *ONLINE])
    rows = db.supabase.table("conferences").select("*").in_("id", ids).execute().data or []
    done = ready = skipped = 0
    print(f"{'APPLY' if args.apply else 'DRY RUN'}: {len(ids)} events, {len(rows)} found")
    for row in sorted(rows, key=lambda r: r["id"]):
        patch, why = plan(row)
        head = f"  {_name(row)} [{row.get('event_format')}, venue {row.get('venue_name')!r}]"
        if patch is None:
            print(f"{head} SKIP: {why}")
            skipped += 1
            continue
        ctx = context(db, row)
        v = data_contract.check_conference(dict(patch), row, ctx)
        lost = {k: v.row.get(k) for k in patch if v.row.get(k) != patch[k]}
        extra = {k: x for k, x in v.row.items() if k in COLS.split(",") and k not in patch and x != row.get(k)}
        line = head + " " + ", ".join(f"{k} {row.get(k)!r} -> {x!r}" for k, x in patch.items())
        if v.reject_row or lost or extra:
            print(f"{line} SKIP: contract refuses {lost or v.reject_reason} / also changes {extra}")
            skipped += 1
            continue
        ready += 1
        if not args.apply:
            print(line)
            continue
        quarantine.record(db.supabase, [quarantine.make_row(
            run_id=RUN_ID, source_id=row["source_id"], table_name="conferences", reason_code="owner_event_town",
            writer=f"tool:{TOOL}", row_id=row["id"], conference_id=row["id"], field=k, old_value=row.get(k),
            new_value={"written": x}) for k, x in patch.items()], dedupe=False)
        landed = db.patch_conference(row["id"], dict(patch), ctx=ctx, existing=row,
                                     expected={k: row.get(k) for k in ("event_format", "venue_name", "archived", *PLACE)})
        done += bool(landed)
        print(line + (" SAVED" if landed else " SKIP: changed since read"))
    print(f"not found: {sorted(set(ids) - {r['id'] for r in rows})}")
    print(f"ready {ready}, saved {done}, skipped {skipped}")
    print(f"undo: python tools/{TOOL}.py --undo --apply")
    return 0


if __name__ == "__main__":
    sys.exit(main())
