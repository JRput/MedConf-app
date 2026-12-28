"""
email_config.py

Single source of truth for the email switches (UX Brief C, section 1).

  EMAIL_MODE             off | test | live      (default off)
  EMAIL_FROM             sender, e.g. "MedConf <updates@mail.example.com>"
  EMAIL_DAILY_CAP        integer, default 60   (Resend free plan is 100 a day for the whole account; 40 stay free for sign-up, reset and welcome emails)
  EMAIL_TEST_RECIPIENTS  comma list of tester addresses (secret; test mode only)
  SITE_URL               base URL for links, default https://www.medi-con.co.uk

Nothing here ever logs or prints an email address.
"""

import os
from dataclasses import dataclass, field
from email.utils import parseaddr
from typing import Dict, List, Optional, Tuple

# Domains that may send in test mode only. Keep this the ONE place that lists them.
TEST_ONLY_DOMAINS = ("resend.dev", "mediguide.co.uk", "medi-guide.co.uk")  # medi-guide.co.uk = the verified Resend domain used for test sends (2026-12-05)

MODES = ("off", "test", "live")
DEFAULT_CAP = 60
DEFAULT_BASE_URL = "https://www.medi-con.co.uk"
_PAGE = 200


class EmailConfigError(RuntimeError):
    """Raised when the switches are unsafe or inconsistent."""


@dataclass(frozen=True)
class EmailSettings:
    mode: str = "off"
    sender: str = ""
    daily_cap: int = DEFAULT_CAP
    test_recipients: Tuple[str, ...] = field(default_factory=tuple)
    base_url: str = DEFAULT_BASE_URL


def _clean(v: Optional[str]) -> str:
    return (v or "").strip()


def get_settings(env=None) -> EmailSettings:
    env = os.environ if env is None else env
    mode = _clean(env.get("EMAIL_MODE")).lower() or "off"
    if mode not in MODES:
        raise EmailConfigError(f"EMAIL_MODE must be one of off/test/live (got {mode!r})")
    raw_cap = _clean(env.get("EMAIL_DAILY_CAP"))
    try:
        cap = int(raw_cap) if raw_cap else DEFAULT_CAP
    except ValueError as e:
        raise EmailConfigError("EMAIL_DAILY_CAP must be an integer") from e
    if cap < 0:
        raise EmailConfigError("EMAIL_DAILY_CAP must not be negative")
    testers = tuple(
        dict.fromkeys(a.strip().lower() for a in _clean(env.get("EMAIL_TEST_RECIPIENTS")).split(",") if a.strip())
    )
    base = _clean(env.get("SITE_URL")) or DEFAULT_BASE_URL
    return EmailSettings(
        mode=mode,
        sender=_clean(env.get("EMAIL_FROM")),
        daily_cap=cap,
        test_recipients=testers,
        base_url=base.rstrip("/"),
    )


def sender_domain(sender: str) -> str:
    addr = parseaddr(sender or "")[1]
    return addr.rsplit("@", 1)[1].lower() if "@" in addr else ""


def _is_test_only(domain: str) -> bool:
    return any(domain == d or domain.endswith("." + d) for d in TEST_ONLY_DOMAINS)


def assert_mode_safe(settings: EmailSettings) -> None:
    """Fail loudly on an unsafe combination. `off` is always safe."""
    if settings.mode == "test":
        if not settings.sender:
            raise EmailConfigError("EMAIL_MODE=test needs EMAIL_FROM to be set")
    elif settings.mode == "live":
        if not settings.sender:
            raise EmailConfigError("EMAIL_MODE=live needs EMAIL_FROM to be set")
        if _is_test_only(sender_domain(settings.sender)):
            raise EmailConfigError(
                "EMAIL_MODE=live refused: EMAIL_FROM is on a test-only domain "
                f"({', '.join(TEST_ONLY_DOMAINS)}); use MedConf's own verified domain"
            )
        if settings.test_recipients:
            raise EmailConfigError(
                "EMAIL_MODE=live refused: EMAIL_TEST_RECIPIENTS is still set; delete that secret first"
            )


def resolve_testers(sb, settings: EmailSettings) -> Tuple[Dict[str, str], int]:
    """Match the listed tester addresses to MedConf accounts.

    Returns ({user_id: email}, number of listed addresses with no account).
    Case-insensitive. Pages through the auth admin API (service key).
    """
    wanted = set(settings.test_recipients)
    if not wanted:
        return {}, 0
    found: Dict[str, str] = {}
    page = 1
    while True:
        users: List = sb.auth.admin.list_users(page=page, per_page=_PAGE) or []
        for u in users:
            email = (getattr(u, "email", None) or "").strip().lower()
            if email in wanted:
                found[str(u.id)] = email
        if len(users) < _PAGE:
            break
        page += 1
    unknown = len(wanted - set(found.values()))
    return found, unknown


def delivery_for(settings: EmailSettings, user_id: str, testers: Dict[str, str], opted_in: bool) -> str:
    """'deliver' | 'would_send' | 'none'."""
    if settings.mode == "test":
        if user_id in testers:
            return "deliver"  # being on the list is the consent to test emails
        return "would_send" if opted_in else "none"
    if settings.mode == "live":
        return "deliver" if opted_in else "none"
    return "none"
