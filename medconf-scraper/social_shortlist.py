"""Read-only shortlist of events for the weekly social posts.

Reads the `directory_events` view and lists abstract calls that close soon and events that start soon. It never writes
to the database. The list is printed as GitHub Actions notices, because the weekly Claude session can read those through
api.github.com but cannot reach GitHub's file storage. The repository is public, so the list holds event facts only and
is capped (MAX_DEADLINES / MAX_EVENTS).

    python social_shortlist.py deadlines|events

The shortlist is only a starting point. Every date is checked on the organiser's own page before it is posted.
"""
import json
import os
import sys
from collections import Counter
from datetime import date, timedelta

import httpx

DEADLINE_FROM_DAYS, DEADLINE_TO_DAYS = 5, 45
EVENT_FROM_DAYS, EVENT_TO_DAYS = 42, 150  # six weeks' notice, so study leave can still be booked
PER_SPECIALTY = 6
MAX_DEADLINES, MAX_EVENTS = 80, 130
PAGE = 1000
CHUNK, MAX_NOTICES = 3500, 10  # GitHub keeps 10 notices per step

# Sources whose sites (or part of them) do not allow automated readers: src/lib/admin/restricted-sources.ts.
RESTRICTED = {60, 90, 105, 140, 141, 142, 150, 157, 162, 165, 169}
COMMUNITY = 1000

FIELDS = (
    "id,conference_name,specialty,event_type,start_date,end_date,city,country,place_scope,event_format,"
    "abstract_open,abstract_deadline,organiser_url,booking_url,source_url,source_id,society,is_flagship,"
    "is_on_demand,is_sold_out,is_non_clinical,schedule_type,may_be_cancelled"
)


def eligible(row: dict) -> bool:
    return (
        row.get("source_id") not in RESTRICTED | {COMMUNITY}
        and not row.get("may_be_cancelled")
        and not row.get("is_non_clinical")
        and not row.get("is_on_demand")
        and not row.get("is_sold_out")
        and bool(row.get("start_date"))
    )


def build(rows: list[dict], today: date) -> dict:
    def within(value, lo, hi):
        return value and today + timedelta(lo) <= date.fromisoformat(value) <= today + timedelta(hi)

    ok = [r for r in rows if eligible(r)]
    deadlines = [
        r for r in ok if r.get("abstract_open") and within(r.get("abstract_deadline"), DEADLINE_FROM_DAYS, DEADLINE_TO_DAYS)
    ]
    events = [
        r for r in ok if within(r["start_date"], EVENT_FROM_DAYS, EVENT_TO_DAYS) and r.get("event_type") != "degree"
        and r.get("schedule_type") in (None, "sessions")
    ]
    deadlines.sort(key=lambda r: (r["abstract_deadline"], r["id"]))
    # Within a specialty: conferences first, then UK, then by date. Every specialty gets a few before the cap applies.
    events.sort(key=lambda r: (r.get("event_type") != "conference", r.get("place_scope") != "uk", r["start_date"], r["id"]))
    taken: Counter = Counter()
    ranked = []
    for r in events:
        taken[r.get("specialty")] += 1
        if taken[r.get("specialty")] <= PER_SPECIALTY:
            ranked.append((taken[r.get("specialty")], r))
    ranked.sort(key=lambda pair: pair[0])  # stable: first choice of every specialty, then second choices, and so on
    return {
        "made_on": today.isoformat(),
        "counts": {"live": len(rows), "eligible": len(ok), "deadlines": len(deadlines), "events": len(events)},
        "deadlines": deadlines[:MAX_DEADLINES],
        "events": [r for _, r in ranked[:MAX_EVENTS]],
    }


def fetch_rows() -> list[dict]:
    url, key = os.environ["SUPABASE_URL"].rstrip("/"), os.environ["SUPABASE_KEY"]
    rows: list[dict] = []
    with httpx.Client(timeout=60, headers={"apikey": key, "Authorization": f"Bearer {key}"}) as client:
        while True:
            resp = client.get(
                f"{url}/rest/v1/directory_events",
                params={"select": FIELDS, "order": "id", "limit": PAGE, "offset": len(rows)},
            )
            resp.raise_for_status()
            batch = resp.json()
            rows += batch
            if len(batch) < PAGE:
                return rows


def line(row: dict) -> str:
    """One event per line, tab-separated."""
    cells = (
        row["id"], row.get("abstract_deadline"), row["conference_name"], row.get("society"), row.get("specialty"),
        row.get("event_type"), row.get("event_format"), row.get("city"), row.get("country"), row["start_date"],
        row.get("end_date"), (row.get("organiser_url") or row.get("source_url") or "").split("?")[0],
    )
    return "\t".join(" ".join(str(c or "").split())[:120] for c in cells)


def notices(lines: list[str]) -> list[str]:
    """Pack lines into notice-sized blocks, whole lines only."""
    blocks: list[str] = []
    for text in lines:
        if blocks and len(blocks[-1].encode()) + len(text.encode()) + 1 <= CHUNK:
            blocks[-1] += "\n" + text
        else:
            blocks.append(text)
    return blocks


def main() -> int:
    kind = sys.argv[1]
    result = build(fetch_rows(), date.today())
    blocks = notices([json.dumps(result["counts"])] + [line(r) for r in result[kind]])
    for i, block in enumerate(blocks[:MAX_NOTICES], 1):
        body = block.replace("%", "%25").replace("\r", "").replace("\n", "%0A")
        print(f"::notice title={kind} {i}/{len(blocks)}::{body}")
    if len(blocks) > MAX_NOTICES:
        print(f"{len(blocks) - MAX_NOTICES} blocks left out", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
