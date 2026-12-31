"""One-off repair (proposal 31 Dec 2026; run only after the owner's OK): clear stored venue names that are not this event's.

Found by a cross-source check (live events of one source sharing a venue name across different cities):
  A. any source - the venue name is only a field label ("Venue", "Location", ...). Cause: ESMO's JSON-LD carries a CMS
     element as Place.name ({"name": "Venue", "type": "rich_text", "value": "<p>Palazzo ...</p>"}) and the shared venue
     reader took its label (fixed in location._txt).
  B. any source - the venue name is only a town that is not the event's own city (EURETINA "Copenhagen" on events in
     Ljubljana / London).
  C. SCCM (52) - a calendar card's venue that its own card does not show (another card's title fragment
     "FCCS-Medsim Simulation Center-...", "Pediatrics-Seattle Children's Hospital", or "San Diego Convention Center" on
     Danville courses). SCCM cards give only a town; the flagship Congress row is left alone.
Rules A-C only ever clear (a tool cannot write a value: that needs page evidence); the nightly read then fills the real
venue where the event's own page has one. Old values were written before the data contract (11 Dec) and are kept nightly
as "stored_value_kept_unconfirmed".

Every clear is copied to data_quarantine FIRST (patch_conference copies replaced values, not plain clears), then written
compare-and-swap through database.patch_conference. Undo: tools/restore_quarantine.py --run-id wrong-venues-20261231 --apply

    ./.venv/bin/python tools/repair_wrong_venues_20261231.py              # dry run: prints old -> new per row
    ./.venv/bin/python tools/repair_wrong_venues_20261231.py --apply
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

RUN_ID = "wrong-venues-20261231"
SCCM = 52


def is_label_only(venue: Any) -> bool:
    import location
    return bool(venue) and location._label_key(str(venue).strip(" :")) in location._LABEL_ONLY


def is_other_town(venue: Any, city: Any) -> bool:
    """The venue is only a town (a known place name, nothing else) and not the row's own city."""
    import location
    if not venue or not city:
        return False
    if location._key(venue) == location._key(city):
        return False
    if str(venue).strip().lower().startswith("the "):
        return False  # "The Hythe" (Vail), "The Place" (Edinburgh): names, not bare towns
    if not location.is_city_as_venue(venue):
        return False
    vw, cw = location.place_words(venue), location.place_words(city)
    return not (vw <= cw or cw <= vw)


def sccm_card_text(row: Dict[str, Any], cards: Dict[str, Dict[str, Any]]) -> Optional[str]:
    """The row's own calendar card as text (title, location, description), or None (no card / not a card row)."""
    for key in ("source_url", "booking_url"):
        u = str(row.get(key) or "")
        if "#evt-" in u:
            c = cards.get(u.split("#evt-", 1)[1])
            return None if c is None else " ".join([c["title"], c["location"], c["description"]])
    return None


def _is_card_row(row: Dict[str, Any]) -> bool:
    return any("#evt-" in str(row.get(k) or "") for k in ("source_url", "booking_url"))


def plan(rows: List[Dict[str, Any]], sccm_cards: Optional[Dict[str, Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    """Rows to clear, each with `_rule`. Pure."""
    import location
    out = []
    # venue -> cities it is stored with on live SCCM rows (rule D)
    sccm_cities: Dict[str, set] = {}
    for r in rows:
        if r.get("source_id") == SCCM and r.get("venue_name"):
            sccm_cities.setdefault(location._key(r["venue_name"]), set()).add(location._key(r.get("city") or ""))
    for r in rows:
        v = r.get("venue_name")
        if not v:
            continue
        if is_label_only(v):
            out.append({**r, "_rule": "A label only"})
        elif is_other_town(v, r.get("city")):
            out.append({**r, "_rule": "B another town"})
        elif r.get("source_id") == SCCM and sccm_cards is not None:
            text = sccm_card_text(r, sccm_cards)
            if text is not None and location._key(v) not in location._key(text):
                out.append({**r, "_rule": "C not on its own SCCM card"})
            elif text is None and _is_card_row(r):
                # card gone from the calendar: clear only a venue copied from events in other
                # towns that does not even name this event's own town
                city = location._key(r.get("city") or "")
                others = sccm_cities.get(location._key(v), set()) - {city}
                if others and (not city or city not in location._key(v)):
                    out.append({**r, "_rule": "D SCCM card gone, venue from another town's event"})
    return out


def _page_venue(row: Dict[str, Any]) -> str:
    """Read-only: the venue the shared reader finds on the row's own page (what the nightly read would fill)."""
    import location
    from extractors.http_fetch import fetch_html
    url = str(row.get("booking_url") or row.get("source_url") or "").split("#", 1)[0]
    if not url.startswith("http"):
        return "no page"
    try:
        html = fetch_html(url)
    except Exception as e:  # noqa: BLE001
        return f"fetch failed ({type(e).__name__})"
    if not html:
        return "fetch failed"
    r = location.read_venue(html=html)
    return "nothing" if r is None else f"venue {r.venue_name!r}, city {r.city!r}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--source", type=int, action="append", help="only these sources (repeatable); default every source")
    ap.add_argument("--preview", action="store_true",
                    help="dry run only: also read each row's own page and print the venue the nightly reader would fill")
    args = ap.parse_args(argv)
    os.environ.setdefault("QUARANTINE_RUN_ID", RUN_ID)
    import database as db
    import quarantine
    db.set_run_id(RUN_ID)

    cols = "id,source_id,conference_name,venue_name,city,source_url,booking_url"
    rows: List[Dict[str, Any]] = []
    page = 0
    while True:
        q = db.supabase.table("conferences").select(cols).eq("archived", False).not_.is_("venue_name", "null")
        if args.source:
            q = q.in_("source_id", args.source)
        batch = q.order("id").range(page * 1000, page * 1000 + 999).execute().data or []
        rows += batch
        if len(batch) < 1000:
            break
        page += 1

    cards = None
    if not args.source or SCCM in args.source:
        from extractors.http_fetch import fetch_html
        from extractors.sccm import LISTING_URL, parse_cards
        html = fetch_html(LISTING_URL)
        if html:
            cards = {c["ident"]: c for c in parse_cards(html)}
            print(f"SCCM calendar: {len(cards)} cards")
        else:
            print("SCCM calendar could not be read: rule C skipped")

    todo = plan(rows, cards)
    print(f"{'APPLY' if args.apply else 'DRY RUN'}: {len(todo)} of {len(rows)} live rows with a venue to clear")
    done = skipped = 0
    for r in todo:
        line = (f"  #{r['id']} src {r['source_id']} [{r['_rule']}] {str(r['conference_name'])[:55]!r}: "
                f"venue {r['venue_name']!r} -> NULL (city {r.get('city')!r} kept)")
        if not args.apply:
            print(line + (f" | page shows: {_page_venue(r)}" if args.preview and r["source_id"] != SCCM else ""))
            continue
        quarantine.record(db.supabase, [quarantine.make_row(
            run_id=RUN_ID, source_id=r["source_id"], table_name="conferences", reason_code="repair_wrong_venue",
            writer="tool:repair_wrong_venues_20261231", conference_id=r["id"], field="venue_name",
            old_value=r["venue_name"], new_value={"written": None})], dedupe=False)
        landed = db.patch_conference(r["id"], {"venue_name": None}, expected={"venue_name": r["venue_name"]},
                                     ctx=db.tool_context("repair_wrong_venues_20261231", r["source_id"]))
        done += bool(landed)
        skipped += not landed
        print(line + (" cleared" if landed else " changed since read, skipped"))
    if args.apply:
        print(f"cleared {done}, skipped {skipped}")
    print(f"undo: ./.venv/bin/python tools/restore_quarantine.py --run-id {RUN_ID} --apply")
    return 0


if __name__ == "__main__":
    sys.exit(main())
