"""
fire_reminders.py

Runs daily (08:00 UTC) via GitHub Actions. Finds user_reminders rows
whose scheduled_for date has arrived, creates an in-app notification
row for each, and marks the reminder as sent.

In-app only — there's no email send. The /dashboard notification bell
polls notifications for unread counts.

Idempotent: if the workflow is run twice on the same day, the second
run finds nothing because the first marked everything as 'sent'.
"""

import os
import sys
from datetime import date, datetime, timezone
from typing import Optional

from dotenv import load_dotenv
from supabase import create_client, Client


def _supabase() -> Client:
    load_dotenv()
    url = os.environ["SUPABASE_URL"]
    key = os.environ["SUPABASE_KEY"]  # service-role; bypasses RLS to write notifications
    return create_client(url, key)


def _fmt_date(d: date) -> str:
    return f"{d.day} {d:%b} {d.year}"


def _parse(d) -> Optional[date]:
    if not d:
        return None
    if isinstance(d, date):
        return d
    try:
        return datetime.strptime(str(d)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _fmt_amount(v) -> str:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return str(v)
    return str(int(x)) if x == int(x) else f"{x:.2f}"


def _when(n: int) -> str:
    """'in N days' / 'tomorrow' / 'today' (n is days from today to the target)."""
    if n <= 0:
        return "today"
    if n == 1:
        return "tomorrow"
    return f"in {n} days"


def current_target(conf: dict, tiers: list, sessions: list, reminder_type: str,
                   today: date) -> Optional[date]:
    """The event's current date for a reminder type, or None when it has none.

    abstract_deadline -> conferences.abstract_deadline
    registration_deadline -> earliest FUTURE early_bird_deadline on an early-bird tier
    conference_start -> next future course session, else start_date
    """
    if reminder_type == "abstract_deadline":
        return _parse(conf.get("abstract_deadline"))
    if reminder_type == "registration_deadline":
        ds = [_parse(t.get("early_bird_deadline")) for t in tiers]
        ds = [d for d in ds if d and d >= today]
        return min(ds) if ds else None
    if reminder_type == "conference_start":
        ss = [_parse(s.get("start_date")) for s in sessions]
        ss = [d for d in ss if d and d >= today]
        if ss:
            return min(ss)
        return _parse(conf.get("start_date"))
    return None


def _cheapest_early_bird(tiers: list, target: date) -> Optional[dict]:
    """Cheapest early-bird tier ending on `target`. Ties: lower price, then
    currency code, then label, then id, so the choice is deterministic."""
    c = [t for t in tiers if t.get("is_early_bird") and _parse(t.get("early_bird_deadline")) == target
         and t.get("price_gbp") is not None]
    if not c:
        return None
    return min(c, key=lambda t: (float(t["price_gbp"]), str(t.get("currency") or ""),
                                 str(t.get("tier_label") or ""), t.get("id") or 0))


def build_notification(reminder_type: str, conf: dict, tiers: list, target: date,
                       today: date) -> tuple:
    """(title, body) for one reminder, per the Brief B copy."""
    name = conf["conference_name"]
    n = (target - today).days
    when = _when(n)
    if reminder_type == "registration_deadline":
        title = f"Early-bird price for {name} ends {when}"
        body = _fmt_date(target)
        t = _cheapest_early_bird(tiers, target)
        if t:
            body += f" \u2014 from {_fmt_amount(t['price_gbp'])} {t.get('currency') or 'GBP'} (early-bird)"
        return title, body
    if reminder_type == "abstract_deadline":
        lead = f"Abstract deadline for {name} "
        return (lead + (when if n >= 2 else f"is {when}")), _fmt_date(target)
    if reminder_type == "conference_start":
        if conf.get("event_format") == "online":
            where = "Online"
        else:
            where = (conf.get("city") or "").strip()
        return f"{name} starts {when}", where
    return f"{name}: reminder {when}", _fmt_date(target)


def _chunks(seq, n=200):
    seq = list(seq)
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def _fetch_in(sb, table, cols, col, ids):
    out = []
    for ch in _chunks(ids):
        out.extend(sb.table(table).select(cols).in_(col, ch).execute().data or [])
    return out


def _resync(sb) -> None:
    try:
        resp = sb.rpc("resync_auto_reminders").execute()
        d = resp.data
        if isinstance(d, list):
            d = d[0] if d else {}
        d = d or {}
        print(f"resync_auto_reminders: updated={d.get('updated', 0)} cancelled={d.get('cancelled', 0)}")
    except Exception as e:  # never stop firing because of the resync
        print(f"resync_auto_reminders failed (continuing): {e}")


def fire_due_reminders(sb: Client, today: Optional[date] = None, dry_run: bool = False) -> dict:
    today = today or date.today()
    today_iso = today.isoformat()

    if dry_run:
        print("DRY RUN: nothing is written (resync skipped too).")
    else:
        _resync(sb)

    # Find due, still-scheduled reminders
    cols = "id, user_id, conference_id, reminder_type, lead_time_days, target_date, scheduled_for"
    try:
        due = sb.table("user_reminders").select(cols + ", source") \
            .eq("status", "scheduled").lte("scheduled_for", today_iso).execute()
    except Exception:  # `source` column not migrated yet
        due = sb.table("user_reminders").select(cols) \
            .eq("status", "scheduled").lte("scheduled_for", today_iso).execute()

    rows = due.data or []
    if not rows:
        print(f"[{today_iso}] No reminders due.")
        return {"due": 0, "fired": 0, "skipped_archived": 0, "skipped_past": 0, "retargeted": 0, "errors": 0}

    print(f"[{today_iso}] Found {len(rows)} due reminder(s).")

    conference_ids = list({r["conference_id"] for r in rows})
    conf_by_id = {c["id"]: c for c in _fetch_in(
        sb, "conferences",
        "id, conference_name, archived, abstract_deadline, start_date, city, event_format",
        "id", conference_ids)}
    tiers_by_conf, sessions_by_conf = {}, {}
    for t in _fetch_in(sb, "pricing_tiers",
                       "id, conference_id, tier_label, price_gbp, currency, is_early_bird, early_bird_deadline",
                       "conference_id", conference_ids):
        tiers_by_conf.setdefault(t["conference_id"], []).append(t)
    for s in _fetch_in(sb, "course_sessions", "course_id, start_date", "course_id", conference_ids):
        sessions_by_conf.setdefault(s["course_id"], []).append(s)

    fired = skipped_archived = skipped_past = retargeted = errors = 0
    now_iso = datetime.now(timezone.utc).isoformat()

    def cancel(r, why):
        print(f"  - reminder {r['id']}: {why}; cancelling.")
        if dry_run:
            return True
        try:
            sb.table("user_reminders").update({"status": "cancelled", "updated_at": now_iso}) \
                .eq("id", r["id"]).execute()
            return True
        except Exception as e:
            print(f"    error cancelling: {e}")
            return False

    for r in rows:
        conf = conf_by_id.get(r["conference_id"])
        if not conf:
            if not cancel(r, f"conference {r['conference_id']} missing"):
                errors += 1
            continue
        if conf.get("archived"):
            if cancel(r, "event archived"):
                skipped_archived += 1
            else:
                errors += 1
            continue

        tiers = tiers_by_conf.get(r["conference_id"], [])
        target = _parse(r["target_date"])
        changed_to = None
        if r.get("source", "manual") != "auto":
            cur = current_target(conf, tiers, sessions_by_conf.get(r["conference_id"], []),
                                 r["reminder_type"], today)
            if cur and cur != target and cur >= today:
                changed_to = cur
                target = cur
        if target is None or target < today:
            if cancel(r, "target date already past"):
                skipped_past += 1
            else:
                errors += 1
            continue

        title, body = build_notification(r["reminder_type"], conf, tiers, target, today)
        if changed_to:
            body = f"{body} (date changed to {_fmt_date(changed_to)})".lstrip()

        if dry_run:
            print(f"  - would fire reminder {r['id']}: {title!r} / {body!r}"
                  + (" [target moved]" if changed_to else ""))
            fired += 1
            continue
        try:
            if changed_to:
                sb.table("user_reminders") \
                    .update({"target_date": changed_to.isoformat(), "updated_at": now_iso}) \
                    .eq("id", r["id"]).execute()
                retargeted += 1
            sb.table("notifications").insert({
                "user_id": r["user_id"],
                "type": "reminder",
                "title": title,
                "body": body,
                "conference_id": r["conference_id"],
                "reminder_id": r["id"],
            }).execute()
            sb.table("user_reminders") \
                .update({"status": "sent", "sent_at": now_iso, "updated_at": now_iso}) \
                .eq("id", r["id"]).execute()
            fired += 1
        except Exception as e:
            print(f"  - reminder {r['id']}: failed to fire ({e})")
            errors += 1

    summary = {"due": len(rows), "fired": fired, "skipped_archived": skipped_archived,
               "skipped_past": skipped_past, "retargeted": retargeted, "errors": errors}
    print(f"[{today_iso}] Done: {summary}")
    return summary


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Fire due reminders as in-app notifications")
    ap.add_argument("--dry-run", action="store_true", help="print what would fire; write nothing")
    args = ap.parse_args()
    sb = _supabase()
    summary = fire_due_reminders(sb, dry_run=args.dry_run)
    # Exit non-zero on errors so the workflow fails loudly
    sys.exit(1 if summary["errors"] > 0 else 0)
