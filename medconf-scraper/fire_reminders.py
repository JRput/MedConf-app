"""
fire_reminders.py

Runs daily (08:00 UTC) via GitHub Actions. Finds user_reminders rows
whose scheduled_for date has arrived, creates an in-app notification
row for each, and marks the reminder as sent.

In-app notifications always; when EMAIL_MODE is test/live a reminder email is also
queued in email_outbox (UX Brief C; send_email_outbox.py sends it). The /dashboard notification bell
polls notifications for unread counts.

The repository is public, so the run log is public: log lines carry reminder ids, counts and
the first 8 characters of a user id, never a subject, an event title or an address. Email
previews (email-previews/reminder-<kind>.html) are rendered from a SYNTHETIC profile and a
real upcoming public event, never from a real user's reminder.

Idempotent: if the workflow is run twice on the same day, the second
run finds nothing because the first marked everything as 'sent'.
"""

import os
import sys
from datetime import date, datetime, timedelta, timezone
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
    abstract_opens -> conferences.abstract_opens (today or later)
    registration_deadline -> earliest FUTURE early_bird_deadline on an early-bird tier
    conference_start -> next future course session, else start_date
    """
    if reminder_type == "abstract_deadline":
        return _parse(conf.get("abstract_deadline"))
    if reminder_type == "abstract_opens":
        d = _parse(conf.get("abstract_opens"))
        return d if d and d >= today else None
    if reminder_type == "registration_deadline":
        ds = [_parse(t.get("early_bird_deadline")) for t in tiers]
        ds = [d for d in ds if d and d >= today]
        return min(ds) if ds else None
    if reminder_type == "conference_start":
        if sessions:  # an event WITH sessions uses only its sessions (SQL rule); none left -> None
            ss = [_parse(s.get("start_date")) for s in sessions]
            ss = [d for d in ss if d and d >= today]
            return min(ss) if ss else None
        d = _parse(conf.get("start_date"))
        return d if d and d >= today else None
    return None


def retarget(conf: dict, tiers: list, sessions: list, reminder_type: str, stored: Optional[date],
             today: date, manual: bool) -> tuple:
    """Compare a scheduled reminder's stored target with the event's current one.

    Returns (status, date): ("same", None) | ("moved", new_date) | ("gone", None) | ("cancel", None).
    "gone"  = the event no longer has that date (a manual reminder stays on its stored date).
    "cancel" = a session pick that no longer exists with nothing later, or an auto row whose date is gone.
    A manual conference_start on an event with sessions counts as changed only when no session with
    the stored date exists any more (finding 1); then it moves to the nearest future session.
    """
    if manual and reminder_type == "conference_start" and sessions:
        if any(_parse(s.get("start_date")) == stored for s in sessions):
            return "same", None
        cur = current_target(conf, tiers, sessions, reminder_type, today)
        return ("moved", cur) if cur else ("cancel", None)
    cur = current_target(conf, tiers, sessions, reminder_type, today)
    if cur is None:
        return ("gone", None) if manual else ("cancel", None)
    if cur == stored:
        return "same", None
    return "moved", cur


def _cheapest_early_bird(tiers: list, target: date) -> Optional[dict]:
    """Cheapest early-bird tier ending on `target`. Ties: lower price, then
    currency code, then label, then id, so the choice is deterministic."""
    c = [t for t in tiers if t.get("is_early_bird") and _parse(t.get("early_bird_deadline")) == target
         and t.get("price_gbp") is not None and (t.get("currency") or "").strip()]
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
            body += f" \u2014 from {_fmt_amount(t['price_gbp'])} {t['currency'].strip()} (early-bird)"
        return title, body
    if reminder_type == "abstract_deadline":
        lead = f"Abstract deadline for {name} "
        return (lead + (when if n >= 2 else f"is {when}")), _fmt_date(target)
    if reminder_type == "abstract_opens":
        # The page may not have been read again yet on the day itself, so "due to" unless it is confirmed open.
        verb = "are open" if n <= 0 and conf.get("abstract_open") else "are due to open " + when
        return f"Abstract submissions for {name} {verb}", _fmt_date(target)
    if reminder_type == "conference_start":
        if conf.get("event_format") == "online":
            where = "Online"
        else:
            where = (conf.get("city") or "").strip() or (conf.get("venue_name") or "").strip()
        return f"{name} starts {when}", where
    return f"{name}: reminder {when}", _fmt_date(target)


CANCEL_REMINDER_SUFFIX = "this event may have been cancelled, check the organiser's site"


def with_cancel_notice(body: str, conf: dict) -> str:
    """D4-FEED: a reminder for an event with a cancellation notice (conferences.cancel_notice IS NOT NULL) carries the
    notice in its body (in-app text and email alike). Unflagged events: the body is returned unchanged."""
    if conf.get("cancel_notice") is None:
        return body
    return f"{body} \u2014 {CANCEL_REMINDER_SUFFIX}" if body else CANCEL_REMINDER_SUFFIX.capitalize()


def _chunks(seq, n=200):
    seq = list(seq)
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


PAGE = 1000  # PostgREST row cap per request


def _paged(q):
    """Run a select, paging with .range() until a short page (the API caps a response at 1000 rows)."""
    out, a = [], 0
    while True:
        chunk = q().order("id").range(a, a + PAGE - 1).execute().data or []
        out.extend(chunk)
        if len(chunk) < PAGE:
            return out
        a += PAGE


def short_id(uid) -> str:
    """First 8 characters of a user id plus an ellipsis, for public logs."""
    return f"{str(uid)[:8]}\u2026"


SAMPLE_TOKEN = "00000000-0000-0000-0000-000000000000"  # synthetic preview profile ("Sample Clinician")
SAMPLE_CONF = {"id": 0, "conference_name": "Sample Congress 2027", "city": "London", "venue_name": "",
               "event_format": "in_person"}


def _sample_conference(sb, today: date) -> dict:
    """A real upcoming public event for the previews; a fixed sample when there is none."""
    try:
        rows = (sb.table("conferences").select("id, conference_name, city, venue_name, event_format, start_date")
                .eq("archived", False).gte("start_date", (today + timedelta(days=30)).isoformat())
                .order("start_date").limit(1).execute().data or [])
        if rows and rows[0].get("conference_name"):
            return rows[0]
    except Exception as e:  # noqa: BLE001 - type only
        print(f"email: preview event lookup failed ({type(e).__name__}); using a sample event")
    return SAMPLE_CONF


def write_synthetic_previews(sb, today: date) -> int:
    """One preview per reminder kind (abstract, abstracts open, early-bird, start) from the synthetic profile.
    Inert when EMAIL_MODE is off. Never reads a real user. Returns how many were written."""
    try:
        import email_config as mod
        import email_templates
        if getattr(mod.get_settings(), "mode", "off") == "off":
            return 0
        conf = _sample_conference(sb, today)
        cases = [("abstract", "abstract_deadline", today + timedelta(days=7)),
                 ("abstract-opens", "abstract_opens", today),
                 ("early-bird", "registration_deadline", today + timedelta(days=7)),
                 ("start", "conference_start", today + timedelta(days=14))]
        n = 0
        for name, rtype, target in cases:
            title, body = build_notification(rtype, conf, [], target, today)
            _s, html, _t = email_templates.render_reminder(
                {"token": SAMPLE_TOKEN, "title": title, "body": body, "conference_id": conf["id"],
                 "reminder_type": rtype, "target_date": target})
            email_templates.write_preview("reminder", name, html)
            n += 1
        return n
    except Exception as e:  # noqa: BLE001 - previews never stop the run
        print(f"email: previews not written ({type(e).__name__})")
        return 0


def _fetch_in(sb, table, cols, col, ids):
    out = []
    for ch in _chunks(ids):
        out.extend(_paged(lambda ch=ch: sb.table(table).select(cols).in_(col, ch)))
    return out


class _Email:
    """Reminder emails (UX Brief C): enqueue into email_outbox next to the in-app notification.

    Inert unless EMAIL_MODE is test/live. The in-app notification never depends on it.
    """

    def __init__(self, sb, rows, dry_run):
        self.sb, self.dry_run = sb, dry_run
        self.mod = self.templates = self.settings = None
        self.testers, self.prefs, self.queued, self.would = {}, {}, 0, 0
        try:
            import email_config as mod
            import email_templates
            settings = mod.get_settings()
        except Exception as e:  # module missing / misconfigured: reminders stay in-app only
            print(f"email: disabled ({type(e).__name__})")
            return
        if getattr(settings, "mode", "off") == "off":
            return
        self.mod, self.templates, self.settings = mod, email_templates, settings
        try:  # an auth-admin or database error must never take the in-app reminders down with it
            if settings.mode == "test":
                self.testers, unmatched = mod.resolve_testers(sb, settings)
                if unmatched:
                    print(f"email: {unmatched} listed test recipient(s) have no MedConf account; skipped.")
            users = list({r["user_id"] for r in rows})
            for p in _fetch_in(sb, "notification_preferences", "id, email_reminders, email_token", "id", users):
                self.prefs[p["id"]] = p
        except Exception as e:  # noqa: BLE001 - type only: messages can carry addresses
            print(f"email: disabled for this run ({type(e).__name__})")
            self.settings, self.testers, self.prefs = None, {}, {}

    @property
    def on(self) -> bool:
        return self.settings is not None

    def _ensure_row(self, uid) -> dict:
        if self.dry_run:
            print(f"  - user {short_id(uid)}: tester has no preferences row; dry run uses a placeholder token.")
            return {"id": uid, "email_reminders": False, "email_token": "00000000-0000-0000-0000-000000000000"}
        try:
            self.sb.table("notification_preferences").upsert({"id": uid}, on_conflict="id", ignore_duplicates=True).execute()
            rows = _fetch_in(self.sb, "notification_preferences", "id, email_reminders, email_token", "id", [uid])
            if rows:
                self.prefs[uid] = rows[0]
                return rows[0]
        except Exception as e:
            print(f"  - user {short_id(uid)}: could not create preferences row ({type(e).__name__})")
        return {}

    def handle(self, r, conf, title, body, target=None) -> bool:
        """Queue (or report) the email for one fired reminder. Returns False on a write error."""
        pr = self.prefs.get(r["user_id"]) or {}
        if not pr and r["user_id"] in self.testers:  # tester who never opened Settings: no row, no token
            pr = self._ensure_row(r["user_id"])
        delivery = self.mod.delivery_for(self.settings, r["user_id"], self.testers,
                                         opted_in=bool(pr.get("email_reminders")))
        if delivery == "none":
            return True
        if not pr.get("email_token"):
            print(f"  - reminder {r['id']}: no email token for user {short_id(r['user_id'])}; email skipped.")
            return True
        subject, html, text = self.templates.render_reminder(
            {"token": pr["email_token"], "title": title, "body": body, "conference_id": r["conference_id"],
             "reminder_type": r["reminder_type"], "target_date": target})
        if delivery == "would_send":
            self.would += 1
            print(f"would send: reminder for user {short_id(r['user_id'])}")
            return True
        if self.dry_run:
            print(f"  - [dry-run] would queue reminder email for reminder {r['id']}")
            return True
        base = str(self.settings.base_url).rstrip("/")
        try:
            self.sb.table("email_outbox").upsert({
                "user_id": r["user_id"], "kind": "reminder", "period_key": str(r["id"]), "subject": subject,
                "payload": {"html": html, "text": text,
                            "unsubscribe_url": self.templates.unsubscribe_urls(base, pr["email_token"], "reminders")["post"]},
                "mode": self.settings.mode, "status": "queued",
            }, on_conflict="user_id,kind,period_key", ignore_duplicates=True).execute()
            self.queued += 1
            return True
        except Exception as e:
            print(f"  - reminder {r['id']}: email queue failed ({type(e).__name__})")
            return False


def _resync(sb) -> bool:
    """Run the auto-reminder resync RPC. True on success; False (logged) so the caller counts an error."""
    try:
        resp = sb.rpc("resync_auto_reminders").execute()
        d = resp.data
        if isinstance(d, list):
            d = d[0] if d else {}
        d = d or {}
        print(f"resync_auto_reminders: updated={d.get('updated', 0)} cancelled={d.get('cancelled', 0)} "
              f"created={d.get('created', 0)}")
        return True
    except Exception as e:  # never stop firing because of the resync, but do not stay green
        print(f"resync_auto_reminders failed (continuing with the Python fallback): {type(e).__name__}")
        return False


def _load_scheduled(sb) -> list:
    cols = "id, user_id, conference_id, reminder_type, lead_time_days, target_date, scheduled_for"
    try:
        return _paged(lambda: sb.table("user_reminders").select(cols + ", source").eq("status", "scheduled"))
    except Exception as e:  # `source` column not migrated yet: every row is manual
        print(f"user_reminders.source unavailable ({str(e)[:120]}); treating all rows as manual.")
        return _paged(lambda: sb.table("user_reminders").select(cols).eq("status", "scheduled"))


def fire_due_reminders(sb: Client, today: Optional[date] = None, dry_run: bool = False) -> dict:
    today = today or date.today()
    today_iso = today.isoformat()
    errors = 0

    resync_ok = True
    if dry_run:
        print("DRY RUN: nothing is written (resync skipped too).")
    else:
        resync_ok = _resync(sb)
        if not resync_ok:
            errors += 1  # the run must not stay green when the resync did not happen
    write_synthetic_previews(sb, today)

    # Every scheduled reminder: manual rows are re-checked daily (brief section 2) even when not due;
    # auto rows are re-checked here only when the resync RPC failed.
    all_rows = _load_scheduled(sb)
    empty = {"due": 0, "fired": 0, "skipped_archived": 0, "skipped_past": 0, "retargeted": 0, "errors": errors}
    if not all_rows:
        print(f"[{today_iso}] No reminders due.")
        return empty

    def is_manual(r):
        return r.get("source", "manual") != "auto"

    rows = [r for r in all_rows
            if (_parse(r["scheduled_for"]) or today) <= today or is_manual(r) or not resync_ok]

    conference_ids = list({r["conference_id"] for r in rows})
    conf_by_id = {c["id"]: c for c in _fetch_in(
        sb, "conferences",
        "id, conference_name, archived, abstract_deadline, abstract_opens, abstract_open, start_date, city, venue_name, "
        "event_format, cancel_notice",
        "id", conference_ids)}
    tiers_by_conf, sessions_by_conf = {}, {}
    for t in _fetch_in(sb, "pricing_tiers",
                       "id, conference_id, tier_label, price_gbp, currency, is_early_bird, early_bird_deadline",
                       "conference_id", conference_ids):
        tiers_by_conf.setdefault(t["conference_id"], []).append(t)
    for s in _fetch_in(sb, "course_sessions", "id, course_id, start_date", "course_id", conference_ids):
        sessions_by_conf.setdefault(s["course_id"], []).append(s)

    email = _Email(sb, rows, dry_run)
    due = fired = skipped_archived = skipped_past = retargeted = 0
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
            print(f"    error cancelling: {type(e).__name__}")
            return False

    for r in rows:
        was_due = (_parse(r["scheduled_for"]) or today) <= today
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
        sessions = sessions_by_conf.get(r["conference_id"], [])
        target = _parse(r["target_date"])
        changed_to = None
        scheduled_for = _parse(r["scheduled_for"]) or today
        if is_manual(r) or not resync_ok:
            status, cur = retarget(conf, tiers, sessions, r["reminder_type"], target, today, is_manual(r))
            if status == "cancel":
                if cancel(r, "its date no longer exists"):
                    skipped_past += 1
                else:
                    errors += 1
                continue
            if status == "moved":
                changed_to, target = cur, cur
                scheduled_for = max(cur - timedelta(days=int(r["lead_time_days"] or 0)), today)
        if scheduled_for > today:
            if changed_to and not dry_run:
                # moved to a later date: silent re-schedule, nothing fires today
                try:
                    sb.table("user_reminders").update({
                        "target_date": changed_to.isoformat(), "scheduled_for": scheduled_for.isoformat(),
                        "updated_at": now_iso}).eq("id", r["id"]).eq("status", "scheduled").execute()
                    retargeted += 1
                except Exception as e:
                    print(f"  - reminder {r['id']}: failed to re-schedule ({type(e).__name__})")
                    errors += 1
            elif changed_to:
                print(f"  - would re-schedule reminder {r['id']} to {scheduled_for.isoformat()} (date moved)")
            continue
        due += 1
        if target is None or target < today:
            if cancel(r, "target date already past"):
                skipped_past += 1
            else:
                errors += 1
            continue

        title, body = build_notification(r["reminder_type"], conf, tiers, target, today)
        if changed_to:
            # the body already shows the new date for abstract / early-bird copy; add it only when absent
            note = " (date changed)" if _fmt_date(changed_to) in body else f" (date changed to {_fmt_date(changed_to)})"
            body = f"{body}{note}".lstrip()
        body = with_cancel_notice(body, conf)

        if dry_run:
            print(f"  - would fire reminder {r['id']} ({r['reminder_type']})"
                  + (" [target moved]" if changed_to else ""))
            fired += 1
            if email.on:
                email.handle(r, conf, title, body, target)
            continue
        try:
            if changed_to:
                sb.table("user_reminders") \
                    .update({"target_date": changed_to.isoformat(), "scheduled_for": scheduled_for.isoformat(),
                             "updated_at": now_iso}) \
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
            print(f"  - reminder {r['id']}: failed to fire ({type(e).__name__})")
            errors += 1
            continue
        if email.on and not email.handle(r, conf, title, body, target):
            errors += 1  # the in-app notification is already written; make the run visible

    print(f"[{today_iso}] Found {due} due reminder(s).")
    if email.on:
        print(f"[{today_iso}] Reminder emails: queued={email.queued} would_send={email.would}")
    summary = {"due": due, "fired": fired, "skipped_archived": skipped_archived,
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
