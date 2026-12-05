"""
email_templates.py

HTML + plain-text renderers for the two MedConf emails (UX Brief C):

    render_digest(ctx)   -> (subject, html, text)
    render_reminder(ctx) -> (subject, html, text)

Design rules (Brief C section 4):
  * table layout, <= 600 px, inline CSS, explicit colours, a `color-scheme`
    meta plus a dark-mode @media block; no background images;
  * no tracking pixels, no click-tracking redirects: every link is a plain
    `{base}/...` URL;
  * every scraped / user string is HTML-escaped before it reaches the page;
  * the brand comes from one constant, the base URL from
    `email_config.get_settings().base_url` (so the domain switch is one change);
  * test mode (`settings.mode == "test"`): subject prefix "[TEST] " and a banner.

No recipient address is ever put into an email body or the outbox; the sender
resolves it at send time.

ctx for render_digest:
    token            unsubscribe token (notification_preferences.email_token)
    specialty_label  display label of the user's specialty, or None
    specialty_slug   optional slug used for the "see all" link
    new_events       [{id, name, start_date, city, event_type}]   (already capped)
    new_total        total number of new events (>= len(new_events))
    deadlines        [{id, name, kind: 'abstract'|'early_bird', date}]
    starting         [{id, name, date, city}]
ctx for render_reminder:
    token, title, body, conference_id
"""

import html as _html
import os
import re
from datetime import date, datetime
from typing import Optional
from urllib.parse import quote

try:  # contract module (C-send, written in parallel); tests patch this name
    import email_config
except ImportError:  # pragma: no cover
    email_config = None

SITE_NAME = "MedConf"
CONTACT_EMAIL = "hellomedicon@gmail.com"  # keep in step with medconf-website/src/lib/site.ts
TEST_PREFIX = "[TEST] "
TEST_BANNER = (f"Test email from {SITE_NAME} — sent from a Mediguide address "
               f"while {SITE_NAME} has no domain of its own. "
               f"Testers keep receiving test emails while they are on the test list.")

PREVIEW_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "email-previews")
MAX_PREVIEWS = 5

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+")
_TOKEN_RE = re.compile(r"([?&]t=)[0-9A-Fa-f\-]{8,}")


# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------
def _e(v) -> str:
    return _html.escape("" if v is None else str(v), quote=True)


def _one_line(v) -> str:
    return " ".join(str(v or "").split())


def _to_date(d) -> Optional[date]:
    if not d:
        return None
    if isinstance(d, datetime):
        return d.date()
    if isinstance(d, date):
        return d
    try:
        return datetime.strptime(str(d)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def fmt_date(d) -> str:
    x = _to_date(d)
    return f"{x.day} {x:%b} {x.year}" if x else ""


def _base(settings) -> str:
    return str(settings.base_url).rstrip("/")


def _is_test(settings) -> bool:
    return getattr(settings, "mode", "off") == "test"


def event_url(base: str, conference_id) -> str:
    return f"{base}/conferences/{conference_id}"


def unsubscribe_urls(base: str, token, kind: str) -> dict:
    """Page URL (footer link) and the one-click POST target (List-Unsubscribe header)."""
    q = f"t={quote(str(token), safe='')}&k={quote(kind, safe='')}"
    return {"page": f"{base}/email/unsubscribe?{q}", "post": f"{base}/api/email/unsubscribe?{q}"}


def redact_for_preview(html: str) -> str:
    """Remove every email address and unsubscribe token from a preview copy."""
    html = _EMAIL_RE.sub("[email removed]", html)
    return _TOKEN_RE.sub(r"\1TOKEN", html)


def write_preview(kind: str, n: int, html: str, preview_dir: Optional[str] = None) -> str:
    d = preview_dir or PREVIEW_DIR
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, f"{kind}-{n}.html")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(redact_for_preview(html))
    return path


# ----------------------------------------------------------------------------
# shared layout
# ----------------------------------------------------------------------------
_CSS = """
:root { color-scheme: light dark; supported-color-schemes: light dark; }
body, table, td { font-family: -apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; }
@media (prefers-color-scheme: dark) {
  .bg { background-color: #0f1115 !important; }
  .card { background-color: #181b22 !important; border-color: #2a2f3a !important; }
  .txt { color: #e8eaed !important; }
  .muted { color: #a8b0bd !important; }
  .lnk { color: #8ab4f8 !important; }
  .rule { border-color: #2a2f3a !important; }
  .banner { background-color: #3a2f0b !important; color: #ffe08a !important; }
}
@media only screen and (max-width: 620px) { .wrap { width: 100% !important; } }
"""

_TXT = "color:#1a1a1a;font-size:15px;line-height:22px;"
_MUTED = "color:#5b6472;font-size:13px;line-height:19px;"
_LNK = "color:#1a56db;text-decoration:underline;"


def _page(preheader_title: str, body_rows: str, settings, kind: str, token) -> str:
    base = _base(settings)
    urls = unsubscribe_urls(base, token, kind)
    test = _is_test(settings)
    why = ("You are receiving this because you are on the MedConf test-recipient list."
           if test else
           ("You are receiving this because you turned on the weekly digest in your MedConf settings."
            if kind == "digest" else
            "You are receiving this because you chose to get your reminders by email in your MedConf settings."))
    banner = (f'<tr><td class="banner" style="background-color:#fff4cc;color:#5c4400;padding:10px 24px;'
              f'font-size:13px;line-height:19px;">{_e(TEST_BANNER)}</td></tr>') if test else ""
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<meta name="supported-color-schemes" content="light dark">
<title>{_e(preheader_title)}</title>
<style>{_CSS}</style>
</head>
<body class="bg" style="margin:0;padding:0;background-color:#f4f5f7;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" class="bg" style="background-color:#f4f5f7;">
<tr><td align="center" style="padding:16px 8px;">
<table role="presentation" class="wrap" width="600" cellpadding="0" cellspacing="0" border="0" style="width:600px;max-width:600px;">
{banner}
<tr><td class="card" style="background-color:#ffffff;border:1px solid #e1e4e8;padding:24px;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
<tr><td class="txt" style="color:#1a1a1a;font-size:20px;line-height:26px;font-weight:700;padding-bottom:16px;">{_e(SITE_NAME)}</td></tr>
{body_rows}
</table>
</td></tr>
<tr><td style="padding:16px 24px;">
<p class="muted" style="margin:0 0 8px 0;{_MUTED}">{_e(why)}</p>
<p class="muted" style="margin:0;{_MUTED}">
<a class="lnk" href="{_e(base)}/settings" style="{_LNK}">Manage email settings</a> &middot;
<a class="lnk" href="{_e(urls['page'])}" style="{_LNK}">Unsubscribe</a> &middot;
Contact: <a class="lnk" href="mailto:{_e(CONTACT_EMAIL)}" style="{_LNK}">{_e(CONTACT_EMAIL)}</a>
</p>
</td></tr>
</table>
</td></tr></table>
</body></html>
"""


def _text_footer(settings, kind: str, token) -> str:
    base = _base(settings)
    urls = unsubscribe_urls(base, token, kind)
    test = _is_test(settings)
    why = ("You are receiving this because you are on the MedConf test-recipient list."
           if test else
           ("You are receiving this because you turned on the weekly digest in your MedConf settings."
            if kind == "digest" else
            "You are receiving this because you chose to get your reminders by email in your MedConf settings."))
    return "\n".join([
        "--",
        why,
        f"Manage email settings: {base}/settings",
        f"Unsubscribe: {urls['page']}",
        f"Contact: {CONTACT_EMAIL}",
    ])


def _row(inner: str, pad: str = "0 0 16px 0") -> str:
    return f'<tr><td style="padding:{pad};">{inner}</td></tr>'


def _heading(text: str) -> str:
    return (f'<tr><td class="txt rule" style="color:#1a1a1a;font-size:16px;line-height:22px;font-weight:700;'
            f'padding:8px 0 6px 0;border-top:1px solid #e1e4e8;">{_e(text)}</td></tr>')


def _event_line(base: str, cid, name, detail: str) -> str:
    return (f'<tr><td style="padding:0 0 10px 0;">'
            f'<a class="lnk" href="{_e(event_url(base, cid))}" style="{_LNK}font-size:15px;line-height:22px;">{_e(_one_line(name))}</a>'
            + (f'<br><span class="muted" style="{_MUTED}">{_e(detail)}</span>' if detail else "")
            + '</td></tr>')


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


# ----------------------------------------------------------------------------
# digest
# ----------------------------------------------------------------------------
def digest_subject(ctx: dict) -> str:
    new_total = int(ctx.get("new_total") or len(ctx.get("new_events") or []))
    parts = []
    if new_total:
        label = ctx.get("specialty_label")
        parts.append(f"{new_total} new {label + ' ' if label else ''}{'event' if new_total == 1 else 'events'}")
    dl_total = int(ctx.get("deadlines_total") or len(ctx.get("deadlines") or []))
    st_total = int(ctx.get("starting_total") or len(ctx.get("starting") or []))
    if dl_total:
        parts.append(_plural(dl_total, "deadline", "deadlines"))
    if st_total:
        parts.append(f"{st_total} starting soon")
    return f"Your {SITE_NAME} digest: " + ", ".join(parts)


def _event_detail(ev: dict) -> str:
    bits = [fmt_date(ev.get("start_date")), _one_line(ev.get("city"))]
    return " · ".join(b for b in bits if b)


def render_digest(ctx: dict) -> tuple:
    settings = email_config.get_settings()
    base = _base(settings)
    token = ctx.get("token")
    subject = digest_subject(ctx)
    if _is_test(settings):
        subject = TEST_PREFIX + subject

    new_events = list(ctx.get("new_events") or [])
    new_total = int(ctx.get("new_total") or len(new_events))
    deadlines = list(ctx.get("deadlines") or [])
    starting = list(ctx.get("starting") or [])
    dl_more = int(ctx.get("deadlines_total") or len(deadlines)) - len(deadlines)
    st_more = int(ctx.get("starting_total") or len(starting)) - len(starting)
    label = ctx.get("specialty_label")
    kind_name = {"abstract": "Abstract deadline", "early_bird": "Early-bird price ends"}

    rows = [_row(f'<span class="txt" style="{_TXT}">Here is your weekly summary.</span>', "0 0 12px 0")]
    text = [f"{SITE_NAME} weekly digest", ""]
    if _is_test(settings):
        text = [TEST_BANNER, ""] + text

    if new_events:
        title = f"New in {label}" if label else "New events"
        rows.append(_heading(title))
        text += [title.upper()]
        for ev in new_events:
            rows.append(_event_line(base, ev["id"], ev["name"], _event_detail(ev)))
            d = _event_detail(ev)
            text.append(f"- {_one_line(ev['name'])}" + (f" ({d})" if d else ""))
            text.append(f"  {event_url(base, ev['id'])}")
        more = new_total - len(new_events)
        if more > 0:
            q = "?sort=newest" + (f"&specialty={quote(str(ctx['specialty_slug']), safe='')}" if ctx.get("specialty_slug") else "")
            link = f"{base}/conferences{q}"
            rows.append(_row(f'<a class="lnk" href="{_e(link)}" style="{_LNK}">and {more} more</a>', "0 0 12px 0"))
            text += [f"  and {more} more: {link}"]
        text.append("")

    if deadlines:
        rows.append(_heading("Deadlines in the next 14 days"))
        text += ["DEADLINES IN THE NEXT 14 DAYS"]
        for dl in deadlines:
            what = kind_name.get(dl.get("kind"), "Deadline")
            rows.append(_event_line(base, dl["id"], dl["name"], f"{what}: {fmt_date(dl.get('date'))}"))
            text.append(f"- {_one_line(dl['name'])} ({what}: {fmt_date(dl.get('date'))})")
            text.append(f"  {event_url(base, dl['id'])}")
        if dl_more > 0:
            link = f"{base}/conferences?sort=deadline"
            rows.append(_row(f'<a class="lnk" href="{_e(link)}" style="{_LNK}">and {dl_more} more deadlines</a>', "0 0 12px 0"))
            text.append(f"  and {dl_more} more deadlines: {link}")
        text.append("")

    if starting:
        rows.append(_heading("Your saved events starting in the next 30 days"))
        text += ["YOUR SAVED EVENTS STARTING IN THE NEXT 30 DAYS"]
        for ev in starting:
            rows.append(_event_line(base, ev["id"], ev["name"], _event_detail({"start_date": ev.get("date"), "city": ev.get("city")})))
            d = _event_detail({"start_date": ev.get("date"), "city": ev.get("city")})
            text.append(f"- {_one_line(ev['name'])}" + (f" ({d})" if d else ""))
            text.append(f"  {event_url(base, ev['id'])}")
        if st_more > 0:
            link = f"{base}/saved"
            rows.append(_row(f'<a class="lnk" href="{_e(link)}" style="{_LNK}">and {st_more} more saved events</a>', "0 0 12px 0"))
            text.append(f"  and {st_more} more saved events: {link}")
        text.append("")

    rows.append(_row(f'<a class="lnk" href="{_e(base)}/conferences" style="{_LNK}">Browse all events on {_e(SITE_NAME)}</a>', "8px 0 0 0"))
    text += [f"Browse all events: {base}/conferences", "", _text_footer(settings, "digest", token)]

    return subject, _page(subject, "\n".join(rows), settings, "digest", token), "\n".join(text) + "\n"


# ----------------------------------------------------------------------------
# reminder
# ----------------------------------------------------------------------------
def render_reminder(ctx: dict) -> tuple:
    settings = email_config.get_settings()
    base = _base(settings)
    token = ctx.get("token")
    title = _one_line(ctx.get("title"))
    body = _one_line(ctx.get("body"))
    link = event_url(base, ctx["conference_id"])
    subject = (TEST_PREFIX if _is_test(settings) else "") + title

    rows = [
        _row(f'<span class="txt" style="color:#1a1a1a;font-size:18px;line-height:25px;font-weight:600;">{_e(title)}</span>', "0 0 8px 0"),
    ]
    if body:
        rows.append(_row(f'<span class="txt" style="{_TXT}">{_e(body)}</span>', "0 0 16px 0"))
    rows.append(_row(f'<a class="lnk" href="{_e(link)}" style="{_LNK}">View the event on {_e(SITE_NAME)}</a>', "0"))

    text = ([TEST_BANNER, ""] if _is_test(settings) else []) + [title] + ([body] if body else []) + [
        "", f"View the event: {link}", "", _text_footer(settings, "reminders", token)]
    return subject, _page(subject, "\n".join(rows), settings, "reminders", token), "\n".join(text) + "\n"
