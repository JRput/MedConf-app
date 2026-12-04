"""Backfill auto reminders for existing saves (UX Brief B, acceptance B8).

Dry-run (default): reads every saved_conferences row and computes, in Python, how many
auto reminders of each type WOULD be created, from the event data and the user's
preferences (missing preference row = all on). It does not call the RPC. The SQL function
public.auto_reminders_for_save is authoritative; this count is an estimate of it.

--apply: calls auto_reminders_for_save(user, conference) once per save and prints the
created counts it returns.

Output holds counts and number of users only (no ids, no emails).

Run from medconf-scraper/:  ./.venv/bin/python tools/backfill_auto_reminders.py [--apply]
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402
from supabase import create_client  # noqa: E402

from fire_reminders import current_target  # noqa: E402

PAGE = 1000
# (reminder_type, lead days, preference column)
TYPES = [
    ("abstract_deadline", 7, "auto_remind_abstract"),
    ("registration_deadline", 7, "auto_remind_early_bird"),
    ("conference_start", 3, "auto_remind_start"),
]


def _all(sb, table, cols):
    out, a = [], 0
    while True:
        chunk = sb.table(table).select(cols).order("user_id").order("conference_id") \
            .range(a, a + PAGE - 1).execute().data or []
        out.extend(chunk)
        if len(chunk) < PAGE:
            return out
        a += PAGE


def _in(sb, table, cols, col, ids):
    ids = list(ids)
    out = []
    for i in range(0, len(ids), 200):
        a = 0
        while True:  # page past the 1000-row PostgREST cap
            chunk = sb.table(table).select(cols).in_(col, ids[i:i + 200]).order("id") \
                .range(a, a + PAGE - 1).execute().data or []
            out.extend(chunk)
            if len(chunk) < PAGE:
                break
            a += PAGE
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    load_dotenv(".env")
    sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    today = date.today()

    # Preflight: the migration must have added user_reminders.source
    try:
        sb.table("user_reminders").select("source").limit(1).execute()
    except Exception as e:
        print(f"PREFLIGHT FAILED: user_reminders.source not available yet ({str(e)[:120]}). "
              "Apply the Brief B migration first, then rerun.")
        return 2

    saves = _all(sb, "saved_conferences", "user_id, conference_id")
    print(f"{today} saves read: {len(saves)}")
    conf_ids = {s["conference_id"] for s in saves}
    confs = {c["id"]: c for c in _in(sb, "conferences", "id, archived, abstract_deadline, start_date", "id", conf_ids)}
    tiers, sessions = {}, {}
    for t in _in(sb, "pricing_tiers", "conference_id, is_early_bird, early_bird_deadline", "conference_id", conf_ids):
        tiers.setdefault(t["conference_id"], []).append(t)
    for s in _in(sb, "course_sessions", "course_id, start_date", "course_id", conf_ids):
        sessions.setdefault(s["course_id"], []).append(s)

    users = {s["user_id"] for s in saves}
    prefs = {}
    for p in _in(sb, "notification_preferences", ", ".join(["id"] + [t[2] for t in TYPES]), "id", users):
        prefs[p["id"]] = p
    # A (user, event) pair with ANY reminder row (any source, any status) is never touched: a cancelled auto
    # row is a user's "switch off", and auto_reminders_for_save would put it back to scheduled.
    has_reminder = set()
    for r in _in(sb, "user_reminders", "id, user_id, conference_id", "user_id", users):
        has_reminder.add((r["user_id"], r["conference_id"]))
    skipped = 0

    totals = {t[0]: 0 for t in TYPES}
    touched = set()
    for s in saves:
        u, c = s["user_id"], s["conference_id"]
        conf = confs.get(c)
        if not conf or conf.get("archived"):
            continue
        if (u, c) in has_reminder:
            skipped += 1
            continue
        if args.apply:
            try:
                n = sb.rpc("auto_reminders_for_save", {"p_user": u, "p_conference": c}).execute().data
                n = int(n or 0)
            except Exception as e:
                print(f"  rpc failed for one save: {str(e)[:100]}")
                continue
            totals["created_by_rpc"] = totals.get("created_by_rpc", 0) + n
            if n:
                touched.add(u)
            continue
        pref = prefs.get(u, {})
        for rtype, lead, col in TYPES:
            if pref.get(col) is False:
                continue
            tgt = current_target(conf, tiers.get(c, []), sessions.get(c, []), rtype, today)
            if not tgt or tgt < today:
                continue
            totals[rtype] += 1
            touched.add(u)

    print(("APPLIED" if args.apply else "DRY RUN (would create; SQL is authoritative)") + " per-type totals:")
    for k, v in totals.items():
        print(f"  {k}: {v}")
    print(f"saves skipped (already have a reminder row of any source/status): {skipped}")
    print(f"users touched: {len(touched)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
