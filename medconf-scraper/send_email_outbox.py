"""
send_email_outbox.py

Sends queued rows of `email_outbox` through Resend (UX Brief C, section 3.3).

  python send_email_outbox.py            # send
  python send_email_outbox.py --dry-run  # select and report, send nothing, write nothing

Rules:
  * EMAIL_MODE=off  -> prints "EMAIL_MODE=off — nothing sent", exit 0.
  * unsafe mode/sender combination -> exit 1 with a clear message (assert_mode_safe).
  * budget = EMAIL_DAILY_CAP - rows already 'sent' since 00:00 UTC (all kinds);
    reminders first, then digests, each oldest first; the rest wait for tomorrow.
  * the recipient address is resolved at send time from the auth user id; it is
    never stored and never printed. Run output holds row ids, kinds and counts only.
  * test mode delivers only to resolved testers; a row whose mode differs from
    the current mode is skipped.
  * 429 / 5xx / network errors are transient: attempts+1, stay queued until
    attempts reaches 3, then failed. Other 4xx is permanent: failed.

Exit 0 on a normal run (individual row failures are recorded, not fatal),
1 on configuration errors or an unexpected crash.
"""

import argparse
import os
import sys
from datetime import datetime, timezone
from typing import Dict, Optional, Tuple

import httpx
from dotenv import load_dotenv

import email_config as ec

RESEND_URL = "https://api.resend.com/emails"
HTTP_TIMEOUT = 20.0
MAX_ATTEMPTS = 3
KIND_ORDER = ("reminder", "digest")  # reminders first
_PREF_COLUMN = {"digest": "email_digest", "reminder": "email_reminders"}


def _supabase():
    from supabase import create_client

    load_dotenv()
    missing = [k for k in ("SUPABASE_URL", "SUPABASE_KEY") if not os.environ.get(k)]
    if missing:
        raise EnvironmentError(f"Missing required environment variables: {', '.join(missing)}")
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])


def today_start_iso(now: Optional[datetime] = None) -> str:
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    return now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat()


def sent_today(sb, now: Optional[datetime] = None) -> int:
    res = (
        sb.table("email_outbox").select("id", count="exact")
        .eq("status", "sent").gte("sent_at", today_start_iso(now)).limit(1).execute()
    )
    return res.count or 0


def select_queued(sb, budget: int):
    """Queued rows, reminders before digests, each oldest first, at most `budget`."""
    rows = []
    for kind in KIND_ORDER:
        left = budget - len(rows)
        if left <= 0:
            break
        got = (
            sb.table("email_outbox")
            .select("id,user_id,kind,subject,payload,mode,attempts")
            .eq("status", "queued").eq("kind", kind)
            .order("created_at").limit(left).execute().data
        ) or []
        rows.extend(got[:left])
    return rows


def classify_status(code: int) -> str:
    """'sent' | 'transient' | 'permanent' for a Resend HTTP status."""
    if 200 <= code < 300:
        return "sent"
    if code == 429 or code >= 500:
        return "transient"
    return "permanent"


def send_via_resend(client: httpx.Client, api_key: str, sender: str, to_addr: str, row: dict) -> Tuple[str, Optional[str], str]:
    """Returns (outcome, provider_message_id, error). The error never holds an address."""
    payload = row.get("payload") or {}
    html, text, unsub = payload.get("html"), payload.get("text"), payload.get("unsubscribe_url")
    if not html or not unsub:
        return "permanent", None, "payload incomplete"
    body = {
        "from": sender,
        "to": [to_addr],
        "subject": row["subject"],
        "html": html,
        "text": text or "",
        "headers": {
            "List-Unsubscribe": f"<{unsub}>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        },
    }
    try:
        resp = client.post(
            RESEND_URL, json=body, timeout=HTTP_TIMEOUT,
            headers={"Authorization": f"Bearer {api_key}", "Idempotency-Key": str(row["id"])},
        )
    except httpx.HTTPError as e:
        return "transient", None, f"network {type(e).__name__}"
    outcome = classify_status(resp.status_code)
    if outcome == "sent":
        try:
            mid = resp.json().get("id")
        except ValueError:
            mid = None
        return "sent", mid, ""
    return outcome, None, f"http {resp.status_code}"


def _live_recipient(sb, user_id: str) -> Optional[str]:
    try:
        u = sb.auth.admin.get_user_by_id(user_id)
    except Exception:  # noqa: BLE001 - unknown user
        return None
    user = getattr(u, "user", None) or u
    return getattr(user, "email", None) or None


def _opted_in(sb, user_id: str, kind: str) -> bool:
    col = _PREF_COLUMN[kind]
    data = sb.table("notification_preferences").select(col).eq("user_id", user_id).limit(1).execute().data or []
    return bool(data and data[0].get(col))


def _update(sb, row_id, patch: dict) -> None:
    sb.table("email_outbox").update(patch).eq("id", row_id).eq("status", "queued").execute()


def run(sb, settings: ec.EmailSettings, api_key: Optional[str], client: Optional[httpx.Client] = None,
        dry_run: bool = False, now: Optional[datetime] = None, out=print) -> int:
    if settings.mode == "off":
        out("EMAIL_MODE=off — nothing sent")
        return 0
    try:
        ec.assert_mode_safe(settings)
    except ec.EmailConfigError as e:
        out(f"REFUSED: {e}")
        return 1
    if not dry_run and not api_key:
        out("REFUSED: RESEND_API_KEY is not set")
        return 1

    already = sent_today(sb, now)
    budget = max(0, settings.daily_cap - already)
    rows = select_queued(sb, budget)
    out(f"mode={settings.mode} cap={settings.daily_cap} sent_today={already} budget={budget} selected={len(rows)}")
    if not rows:
        return 0

    testers: Dict[str, str] = {}
    if settings.mode == "test":
        testers, unknown = ec.resolve_testers(sb, settings)
        out(f"testers matched={len(testers)} listed_without_account={unknown}")

    counts = {"sent": 0, "queued_retry": 0, "failed": 0, "skipped": 0, "would_send": 0}
    own_client = client is None and not dry_run
    if own_client:
        client = httpx.Client()
    try:
        for row in rows:
            rid, kind, uid = row["id"], row["kind"], row["user_id"]
            if row.get("mode") != settings.mode:
                out(f"row {rid} {kind}: skipped (mode mismatch)")
                counts["skipped"] += 1
                if not dry_run:
                    _update(sb, rid, {"status": "skipped", "error": "mode mismatch"})
                continue
            if settings.mode == "test":
                to_addr = testers.get(uid)
                if not to_addr:
                    out(f"row {rid} {kind}: skipped (not a tester in test mode)")
                    counts["skipped"] += 1
                    if not dry_run:
                        _update(sb, rid, {"status": "skipped", "error": "not a tester in test mode"})
                    continue
            else:
                if ec.delivery_for(settings, uid, testers, _opted_in(sb, uid, kind)) != "deliver":
                    out(f"row {rid} {kind}: skipped (no longer opted in)")
                    counts["skipped"] += 1
                    if not dry_run:
                        _update(sb, rid, {"status": "skipped", "error": "no longer opted in"})
                    continue
                to_addr = _live_recipient(sb, uid)
                if not to_addr:
                    out(f"row {rid} {kind}: skipped (no account)")
                    counts["skipped"] += 1
                    if not dry_run:
                        _update(sb, rid, {"status": "skipped", "error": "no account"})
                    continue
            if dry_run:
                out(f"row {rid} {kind}: would send")
                counts["would_send"] += 1
                continue

            outcome, mid, err = send_via_resend(client, api_key, settings.sender, to_addr, row)
            attempts = int(row.get("attempts") or 0)
            stamp = (now or datetime.now(timezone.utc)).isoformat()
            if outcome == "sent":
                _update(sb, rid, {
                    "status": "sent", "sent_at": stamp,
                    "provider_message_id": mid, "attempts": attempts + 1, "error": None,
                })
                if kind == "digest":
                    sb.table("notification_preferences").update(
                        {"digest_last_sent_at": stamp}
                    ).eq("user_id", uid).execute()
                counts["sent"] += 1
                out(f"row {rid} {kind}: sent")
            elif outcome == "transient" and attempts + 1 < MAX_ATTEMPTS:
                _update(sb, rid, {"attempts": attempts + 1, "error": err})
                counts["queued_retry"] += 1
                out(f"row {rid} {kind}: transient failure ({err}), attempt {attempts + 1}, stays queued")
            else:
                _update(sb, rid, {"status": "failed", "attempts": attempts + 1, "error": err})
                counts["failed"] += 1
                out(f"row {rid} {kind}: failed ({err})")
    finally:
        if own_client:
            client.close()
    out("summary " + " ".join(f"{k}={v}" for k, v in counts.items()))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="report only; send and write nothing")
    args = ap.parse_args(argv)
    try:
        settings = ec.get_settings()
        if settings.mode == "off":
            print("EMAIL_MODE=off — nothing sent")
            return 0
        sb = _supabase()
        return run(sb, settings, os.environ.get("RESEND_API_KEY"), dry_run=args.dry_run)
    except Exception as e:  # noqa: BLE001 - type only, never secrets or addresses
        print(f"send_email_outbox failed: {type(e).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
