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
    Only actual sends use the budget: a row that is skipped never takes a slot.
  * a reminder queued more than 2 days ago is skipped as 'stale' (a reminder held back by
    the cap or a refused config must never arrive days late).
  * the recipient address is resolved at send time from the auth user id; it is
    never stored and never printed. The run log is public (open repository): it holds
    row ids, kinds, counts and short error classes only, never an address, user id,
    subject or event title.
  * test mode delivers only to resolved testers; a row whose mode differs from
    the current mode is skipped.
  * 429 / 5xx / network errors are transient: attempts+1, stay queued until
    attempts reaches 3, then failed. Other 4xx is permanent: failed.

Exit 0 on a normal run (individual row failures are recorded, not fatal),
1 on configuration errors or an unexpected crash.
"""

import argparse
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional, Tuple

import httpx
from dotenv import load_dotenv

import email_config as ec
from email_templates import CONTACT_EMAIL

RESEND_URL = "https://api.resend.com/emails"
HTTP_TIMEOUT = 20.0
MAX_ATTEMPTS = 3
STALE_REMINDER = timedelta(days=2)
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


def select_queued(sb, kind: str, limit: int):
    """Queued rows of one kind, oldest first, at most `limit`."""
    return (
        sb.table("email_outbox")
        .select("id,user_id,kind,subject,payload,mode,attempts,created_at")
        .eq("status", "queued").eq("kind", kind)
        .order("created_at").limit(limit).execute().data
    ) or []


def _is_stale(row: dict, now: datetime) -> bool:
    """A reminder created more than STALE_REMINDER ago is too old to send."""
    if row.get("kind") != "reminder":
        return False
    try:
        created = datetime.fromisoformat(str(row.get("created_at")).replace("Z", "+00:00"))
    except ValueError:
        return False
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    return now - created > STALE_REMINDER


_EMAIL_RE = re.compile(r"[^\s<>\"'(),;:]+@[^\s<>\"'(),;]+")
ERROR_CAP = 200


def redact(text: str) -> str:
    return _EMAIL_RE.sub("[email]", text)


_NAME_RE = re.compile(r"^[a-z_]{1,64}$")
_CTRL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]+")
_AT_VARIANTS = ("@", "%40", "\uff20", "&#64;")


def _body(resp: httpx.Response):
    try:
        body = resp.json()
    except ValueError:
        return None, None
    if not isinstance(body, dict):
        return None, None
    name, msg = body.get("name"), body.get("message")
    return (name if isinstance(name, str) else None), (msg if isinstance(msg, str) else None)


def public_error(resp: httpx.Response) -> str:
    """Safe for the PUBLIC run log: status code and an allow-listed name only."""
    name, _ = _body(resp)
    out = f"http {resp.status_code}"
    if name and _NAME_RE.match(name):
        out += f" {name}"
    return out


def error_text(resp: httpx.Response) -> str:
    """Private DB value: `http <code> <name>: <message>`; message sanitised, withheld if it may hold an address."""
    name, msg = _body(resp)
    out = f"http {resp.status_code}"
    if name:
        out += " " + _CTRL_RE.sub(" ", name).strip()
    if msg:
        clean = _CTRL_RE.sub(" ", msg).strip()
        low = clean.lower()
        out += ": " + ("[message withheld]" if any(v in low for v in _AT_VARIANTS) else clean)
    return out[:ERROR_CAP]


def classify_status(code: int) -> str:
    """'sent' | 'transient' | 'permanent' for a Resend HTTP status."""
    if 200 <= code < 300:
        return "sent"
    if code == 429 or code >= 500:
        return "transient"
    return "permanent"


def send_via_resend(client: httpx.Client, api_key: str, sender: str, to_addr: str, row: dict) -> Tuple[str, Optional[str], str, str]:
    """Returns (outcome, provider_message_id, db_error, public_error); only public_error may be printed."""
    payload = row.get("payload") or {}
    html, text, unsub = payload.get("html"), payload.get("text"), payload.get("unsubscribe_url")
    if not html or not unsub:
        return "permanent", None, "payload incomplete", "payload incomplete"
    body = {
        "from": sender,
        "to": [to_addr],
        "reply_to": CONTACT_EMAIL,  # the sender address has no inbox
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
        msg = f"network {type(e).__name__}"
        return "transient", None, msg, msg
    outcome = classify_status(resp.status_code)
    if outcome == "sent":
        try:
            mid = resp.json().get("id")
        except ValueError:
            mid = None
        return "sent", mid, "", ""
    return outcome, None, error_text(resp), public_error(resp)


def _live_recipient(sb, user_id: str) -> Optional[str]:
    try:
        u = sb.auth.admin.get_user_by_id(user_id)
    except Exception:  # noqa: BLE001 - unknown user
        return None
    user = getattr(u, "user", None) or u
    return getattr(user, "email", None) or None


def _opted_in(sb, user_id: str, kind: str) -> bool:
    col = _PREF_COLUMN[kind]
    data = sb.table("notification_preferences").select(col).eq("id", user_id).limit(1).execute().data or []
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
    out(f"mode={settings.mode} cap={settings.daily_cap} sent_today={already} budget={budget}")
    if budget == 0:
        return 0

    testers: Dict[str, str] = {}
    if settings.mode == "test":
        testers, unknown = ec.resolve_testers(sb, settings)
        out(f"testers matched={len(testers)} listed_without_account={unknown}")

    counts = {"sent": 0, "queued_retry": 0, "failed": 0, "skipped": 0, "would_send": 0}
    clock = now or datetime.now(timezone.utc)
    own_client = client is None and not dry_run
    if own_client:
        client = httpx.Client()

    def skip(row, why: str) -> None:
        out(f"row {row['id']} {row['kind']}: skipped ({why})")
        counts["skipped"] += 1
        if not dry_run:
            _update(sb, row["id"], {"status": "skipped", "error": why})

    def handle(row) -> bool:
        """Process one row; True when it used a slot of the budget (an actual send)."""
        rid, kind, uid = row["id"], row["kind"], row["user_id"]
        if row.get("mode") != settings.mode:
            skip(row, "mode mismatch")
            return False
        if _is_stale(row, clock):
            skip(row, "stale")
            return False
        if settings.mode == "test":
            to_addr = testers.get(uid)
            if not to_addr:
                skip(row, "not a tester in test mode")
                return False
        else:
            if ec.delivery_for(settings, uid, testers, _opted_in(sb, uid, kind)) != "deliver":
                skip(row, "no longer opted in")
                return False
            to_addr = _live_recipient(sb, uid)
            if not to_addr:
                skip(row, "no account")
                return False
        if dry_run:
            out(f"row {rid} {kind}: would send")
            counts["would_send"] += 1
            return True

        outcome, mid, err, pub = send_via_resend(client, api_key, settings.sender, to_addr, row)
        attempts = int(row.get("attempts") or 0)
        stamp = clock.isoformat()
        if outcome == "sent":
            _update(sb, rid, {
                "status": "sent", "sent_at": stamp,
                "provider_message_id": mid, "attempts": attempts + 1, "error": None,
            })
            if kind == "digest":
                sb.table("notification_preferences").update(
                    {"digest_last_sent_at": stamp}
                ).eq("id", uid).execute()
            counts["sent"] += 1
            out(f"row {rid} {kind}: sent")
            return True
        if outcome == "transient" and attempts + 1 < MAX_ATTEMPTS:
            _update(sb, rid, {"attempts": attempts + 1, "error": err})
            counts["queued_retry"] += 1
            out(f"row {rid} {kind}: transient failure ({pub}), attempt {attempts + 1}, stays queued")
        else:
            _update(sb, rid, {"status": "failed", "attempts": attempts + 1, "error": err})
            counts["failed"] += 1
            out(f"row {rid} {kind}: failed ({pub})")
        return False

    used = 0
    seen = set()  # rows already handled this run (some stay queued: retries and dry runs)
    try:
        for kind in KIND_ORDER:
            while used < budget:
                # Rows handled earlier may still be queued, so over-fetch by len(seen).
                rows = [r for r in select_queued(sb, kind, budget - used + len(seen)) if r["id"] not in seen]
                if not rows:
                    break
                for row in rows:
                    if used >= budget:
                        break
                    seen.add(row["id"])
                    if handle(row):
                        used += 1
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
