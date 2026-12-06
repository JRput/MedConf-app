"""Nightly CODE-ONLY fact check of event descriptions (TICKET_DESCRIPTIONS owner update 2, round C item 11).

No AI and no page fetch. For every live row with a description it compares the dates and the venue / city the text states with the
event's stored fields (start_date / end_date, city, venue_name). A REAL conflict flags the description for a rewrite on the next run
(description_store.flag_for_rewrite -> desc_outcome 'flagged:date_mismatch' | 'flagged:venue_mismatch', desc_fingerprint NULL, so
description_batch rewrites it with force=True). Unknown is never a conflict: a row with no stored city / venue, an unrecognised place
name, an online / on-demand event, or a row whose dates come from course sessions (event_type 'course' with sessions, or
schedule_type 'sessions' / 'local_centres') is not judged.

Rules (Level 2, recorded 2026-12-06)
  * dates: a sentence's stated dates count only when the sentence is not about another date (deadline / abstract / registration /
    early-bird / opens / closes / application / booking) and not a history sentence (since / founded / previous / last year / was held ...);
    a date conflicts when description_quality._date_contradiction says it is outside start_date..end_date;
  * places (FV-F, FAIL CLOSED, owner 2026-12-06): description_quality.place_conflicts, the SAME helper the rewrite writer uses. A
    sentence conflicts when it names ANY known place (gazetteer city, country, UK nation / region, US state) anywhere in it - with
    or without a preposition, inside an organisation name ("Royal College of Surgeons of Edinburgh") or a venue name ("ExCeL
    London"), in a list, in a history or negation clause - unless that place is the stored city (alias / homonym resolved), the
    stored region or country, a nation / region / country that CONTAINS the stored city, or a word-for-word part of the title or
    stored venue name. A row with no stored place owns none (any place conflicts); local-centres / multi-city courses and
    on-demand recordings are judged on places too. Some accurate sentences are flagged by design (a flag only queues a rewrite).
    Month / weekday names are never places, nor a medical eponym (Glasgow Coma Scale), nor a lowercase word, nor a common-word
    town (Reading, Bath) opening a sentence. If the gazetteer cannot be loaded the tool refuses to run (exit 2);
  * dates: numeric dates (05/03/2027, 05.03.2027, 05-03-2027, 05 / 03 / 2027, 2027/03/05) are read UK day-first (a dotted number after
    "version" / "release" is not a date); an ambiguous one (both parts <= 12) conflicts
    only when neither the day-first nor the month-first reading falls inside the stored range;
  * a row decided (desc_decided_at) in the last 14 days, or already flagged / queued, is not flagged again (a persistent mismatch is
    retried every two weeks, not every night);
  * a sentence that states a day-level date equal to the stored start or end date is trusted: its other dates (a range running past a
    stored one-day end) are the event row's gap, not the description's error.

  ./.venv/bin/python tools/description_fact_check.py            # dry run: counts + examples (writes nothing)
  ./.venv/bin/python tools/description_fact_check.py --apply    # flag the mismatches (the nightly job)
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

REFLAG_DAYS = 14
SESSION_SCHEDULES = ("sessions", "local_centres")

_OTHER_DATE_RX = re.compile(
    r"(?i)\b(?:deadlines?|abstracts?|submissions?|submit|registration|register|early[- ]?bird|opens?|opened|closes?|closed|closing|"
    r"applications?|apply|booking|bookings|book|call for|notification|notified|bursar(?:y|ies)|scholarships?|nominations?|until|till|launch\w*|released?|publish\w*)\b")


def _norm(t) -> str:
    return re.sub(r"\s+", " ", t or "").strip()


# ---------------------------------------------------------------- dates

def is_session_row(row: dict, sessions) -> bool:
    return ((row.get("event_type") == "course" and bool(sessions))
            or row.get("schedule_type") in SESSION_SCHEDULES)


def date_conflicts(row: dict, sessions=None) -> list:
    """Stated dates that lie outside the stored start_date..end_date. [] when the row is not judged."""
    import description_quality as Q
    if row.get("is_on_demand") or is_session_row(row, sessions):
        return []
    start, end = Q._to_date(row.get("start_date")), Q._to_date(row.get("end_date"))
    if start is None:
        return []
    end = end or start
    out = []
    for sent in Q._sentences(row.get("description") or ""):
        if _OTHER_DATE_RX.search(sent) or Q._HISTORY_RX.search(sent):
            continue
        bad, anchored = [], False
        for st in Q._stated_dates(sent):
            if Q._date_contradiction(st, start, end):
                bad.append(st[3])
            elif st[2] is not None and (st[0] is None or st[0] in (start.year, end.year)) and \
                    any((st[1], st[2]) == (d.month, d.day) for d in (start, end)):
                anchored = True
        if not anchored:
            out += bad
    return list(dict.fromkeys(out))


# ---------------------------------------------------------------- places

def place_conflicts(row: dict) -> list:
    """Places the description names that the row does not own (FAIL CLOSED, owner 2026-12-06: any known city / country / region
    anywhere in a sentence, even inside an organisation or venue name, unless it is the stored city / region / country or part of
    the title / venue). Every row is judged: a row with no stored place owns none, a local-centres or multi-city course has no
    stored city, an on-demand recording is judged like any other row (the writer judges them the same way)."""
    import description_quality as Q
    return Q.place_conflicts(_norm(row.get("description")), city=row.get("city"), venue_name=row.get("venue_name"),
                             region=row.get("region"), country=row.get("country"), title=row.get("conference_name") or "",
                             event_format=row.get("event_format"))


def mismatch(row: dict, sessions=None):
    """('date_mismatch' | 'venue_mismatch', detail) for the first real conflict of the row, else None."""
    if not (row.get("description") or "").strip():
        return None
    d = date_conflicts(row, sessions)
    if d:
        return "date_mismatch", "; ".join(d[:3])
    v = place_conflicts(row)
    if v:
        return "venue_mismatch", "; ".join(v[:3])
    return None


# ---------------------------------------------------------------- store state

def _recent(ts, days=REFLAG_DAYS, now=None) -> bool:
    if not ts:
        return False
    try:
        t = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return False
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return (now or datetime.now(timezone.utc)) - t < timedelta(days=days)


def should_flag(sp, now=None) -> bool:
    """Not already flagged / queued, and not decided in the last REFLAG_DAYS days (a mismatch the rewrite could not clear is retried every two weeks, not nightly)."""
    if sp is None:
        return True
    if (sp.desc_outcome or "").startswith(("flagged:", "queued:")):
        return False
    return not _recent(sp.desc_decided_at, now=now)


def flag(client, store, sp, cid: int, reason: str) -> bool:
    """Flag for rewrite. A conference with no event_page_text row yet gets one (outcome 'not_read', no text) so the flag exists;
    otherwise description_store.flag_for_rewrite."""
    if sp is not None:
        return store.flag_for_rewrite(client, cid, reason)
    try:
        client.table(store.TABLE).insert({"conference_id": int(cid), "outcome": "not_read",
                                          "desc_outcome": f"flagged:{reason}"}).execute()
        return True
    except Exception as e:  # noqa: BLE001
        print(f"flag insert failed for {cid}: {type(e).__name__}")
        return False


# ---------------------------------------------------------------- database

def _page(client, table, select, flt=None):
    rows, o = [], 0
    while True:
        q = client.table(table).select(select)
        if flt:
            q = flt(q)
        b = q.order("id" if table != "course_sessions" else "id").range(o, o + 999).execute().data
        rows += b
        if len(b) < 1000:
            return rows
        o += 1000


def load_rows(client):
    cols = ("id,conference_name,description,start_date,end_date,city,venue_name,region,country,event_type,schedule_type,"
            "is_on_demand,event_format")
    rows = _page(client, "conferences", cols, lambda q: q.eq("archived", False))
    sess = defaultdict(list)
    for s in _page(client, "course_sessions", "id,course_id,start_date"):
        sess[s["course_id"]].append(s["start_date"])
    return rows, sess


class PlaceCheckUnavailable(RuntimeError):
    """The location gazetteer cannot be loaded: no place verdict can be given, nothing may be flagged or passed."""


UNAVAILABLE_MESSAGE = ("description fact check: the location gazetteer (location.py data/) cannot be loaded, so places cannot be "
                       "checked. Nothing was flagged and nothing was written. Fix the data files and run again.")


def run(client, *, apply: bool, store=None, now=None, rows=None, sessions=None, out=print):
    import description_quality as Q
    if not Q.place_check_available():
        raise PlaceCheckUnavailable(UNAVAILABLE_MESSAGE)
    if store is None:
        import description_store as store
    if rows is None:
        rows, sessions = load_rows(client)
    sessions = sessions or {}
    found = []
    for r in rows:
        m = mismatch(r, sessions.get(r["id"]))
        if m:
            found.append((r, m))
    stored = store.load(client, [r["id"] for r, _ in found]) if found else {}
    counts = Counter(m[0] for _, m in found)
    to_flag = [(r, m) for r, m in found if should_flag(stored.get(r["id"]), now)]
    flagged = 0
    if apply:
        for r, (reason, _) in to_flag:
            if flag(client, store, stored.get(r["id"]), r["id"], reason):
                flagged += 1
    out(f"live rows {len(rows)}; mismatches {len(found)} ({', '.join(f'{k} {v}' for k, v in sorted(counts.items())) or 'none'}); "
        f"would flag now {len(to_flag)}; " + (f"flagged {flagged}" if apply else "dry run, nothing written"))
    return found, to_flag, flagged


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="flag the mismatches (default: dry run)")
    ap.add_argument("--examples", type=int, default=10)
    a = ap.parse_args(argv)
    import description_quality as Q
    if not Q.place_check_available():              # before any database access: nothing to flag, nothing to pass
        print(UNAVAILABLE_MESSAGE, file=sys.stderr)
        return 2
    from dotenv import load_dotenv
    from supabase import create_client
    load_dotenv(ROOT / ".env")
    client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    try:
        found, _, _ = run(client, apply=a.apply)
    except PlaceCheckUnavailable:
        print(UNAVAILABLE_MESSAGE, file=sys.stderr)
        return 2
    for r, (reason, detail) in found[:a.examples]:
        print(f"  {r['id']} [{reason}] stated: {detail[:80]} | stored: {r.get('start_date')}..{r.get('end_date')} "
              f"city={r.get('city')!r} venue={(r.get('venue_name') or '')[:40]!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
