"""
email_templates.py

HTML + plain-text renderers for the digest and reminder emails (UX Brief C):

    render_digest(ctx)   -> (subject, html, text)
    render_reminder(ctx) -> (subject, html, text)

Design rules (Brief C section 4):
  * one look for every email we send: the layout, colours and tone of the welcome email
    (medconf-website/src/lib/email/welcome.ts, owner-approved 23 Dec 2026). `shell()` below is that
    layout; scripts/build_auth_emails.py uses it for the Supabase account emails too;
  * table layout, <= 600 px, inline CSS, explicit colours, a `color-scheme`
    meta plus a dark-mode @media block; no background images. The one picture is the header
    ({ASSETS}/<name>-header.png, drawn by medconf-website/scripts/render-email-headers.mjs);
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
    reminder_type    optional: abstract_deadline | abstract_opens | registration_deadline | conference_start
    target_date      optional: shown for a start reminder, whose body is only the place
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

SITE_NAME = "MediCon"
CONTACT_EMAIL = "hellomedicon@gmail.com"  # keep in step with medconf-website/src/lib/site.ts
TEST_PREFIX = "[TEST] "
TEST_BANNER = (f"Test email from {SITE_NAME}. "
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
# shared layout (keep in step with medconf-website/src/lib/email/welcome.ts)
# ----------------------------------------------------------------------------
# Pictures and the font always come from the live site, whatever SITE_URL says: a mail client must be able to reach them.
ASSETS = "https://www.medi-con.co.uk/brand/email"
FONT = "font-family:Inter,-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;"
MONO = "font-family:'JetBrains Mono',ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;"

_CSS = f"""
@font-face {{ font-family:Inter; font-weight:100 900; src:url({ASSETS}/inter-latin.woff2) format('woff2'); }}
@media (prefers-color-scheme: dark) {{
  .mc-body {{ background-color:#131211 !important; }}
  .mc-card {{ background-color:#191816 !important; border-color:#2a2724 !important; }}
  .mc-rule {{ border-color:#2a2724 !important; }}
  .mc-txt {{ color:#efece5 !important; }}
  .mc-muted {{ color:#a8a294 !important; }}
  .mc-link {{ color:#67bdb2 !important; }}
  .mc-banner {{ background-color:#3a2f0b !important; color:#ffe08a !important; }}
}}
"""

# header picture -> its words, shown when a mail client blocks pictures
HEADERS = {
    "abstract": "Abstracts close soon.",
    "early-bird": "Early bird ends soon.",
    "start": "Nearly time to go.",
    "reminder": "Don't miss this one.",
    "digest": "Your week at a glance.",
    "confirm": "Just one more click.",
    "recovery": "Let's get you back in.",
    "sign-in": "Your link to sign in.",
    "email-change": "New email? Let's confirm it.",
    "invite": "You're invited.",
    "code": "Your security code.",
}


def para(inner: str, margin: str = "0 0 18px") -> str:
    """A paragraph of body text. `inner` is HTML: escape anything scraped before calling."""
    return f'<p class="mc-txt" style="margin:{margin};{FONT}font-size:16px;line-height:1.6;color:#1f1d19;">{inner}</p>'


def button(href: str, label: str) -> str:
    return (f'<table role="presentation" cellspacing="0" cellpadding="0" border="0" style="margin:10px 0 30px;"><tr>'
            f'<td bgcolor="#0f766e" style="background-color:#0f766e;border-radius:999px;">'
            f'<a href="{_e(href)}" style="display:inline-block;padding:15px 28px;{FONT}font-size:16px;font-weight:600;'
            f'line-height:1.2;color:#ffffff;text-decoration:none;border-radius:999px;">{_e(label)}&nbsp;&rarr;</a></td></tr></table>')


def sign_off(bye: str = "See you at the next one,") -> str:
    return para(f'{_e(bye)}<br><strong style="font-weight:600;">The {_e(SITE_NAME)} team</strong>', "0")


def small_link(href: str, label: str) -> str:
    return f'<a class="mc-link" href="{_e(href)}" style="color:#0c5e58;">{_e(label)}</a>'


def shell(title: str, preheader: str, header: str, content: str, footer: str, home: str, banner: str = "") -> str:
    """The whole page. `content` and `footer` are HTML; the rest is plain text."""
    alt = f"{SITE_NAME}. {HEADERS[header]}"
    banner_row = (f'<tr><td class="mc-banner" style="background-color:#fff4cc;color:#5c4400;padding:10px 32px;{FONT}'
                  f'font-size:13px;line-height:1.5;">{_e(banner)}</td></tr>\n') if banner else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="color-scheme" content="light dark">
<meta name="supported-color-schemes" content="light dark">
<title>{_e(title)}</title>
<style>{_CSS}</style>
</head>
<body class="mc-body" style="margin:0;padding:0;background-color:#F6F1E7;">
<div style="display:none;max-height:0;overflow:hidden;">{_e(preheader)}</div>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" class="mc-body" bgcolor="#F6F1E7" style="background-color:#F6F1E7;">
<tr><td align="center" style="padding:24px 12px 32px;">
<!--[if mso]><table role="presentation" width="600" cellspacing="0" cellpadding="0" border="0"><tr><td><![endif]-->
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" class="mc-card" bgcolor="#FBF8F2" style="max-width:600px;background-color:#FBF8F2;border:1px solid #E0D8C8;border-radius:12px;overflow:hidden;">
{banner_row}<tr><td bgcolor="#F6F1E7" style="background-color:#F6F1E7;font-size:0;line-height:0;"><a href="{_e(home)}" style="text-decoration:none;"><img src="{ASSETS}/{header}-header.png" width="600" alt="{_e(alt)}" style="display:block;width:100%;max-width:600px;height:auto;border:0;{FONT}font-size:28px;line-height:1.3;font-weight:700;color:#0c5e58;"></a></td></tr>
<tr><td class="mc-rule" style="padding:32px;border-top:1px solid #E0D8C8;">
{content}
</td></tr>
</table>
<!--[if mso]></td></tr></table><![endif]-->
<p class="mc-muted" style="margin:20px auto 0;max-width:520px;{FONT}font-size:12px;line-height:1.6;color:#6a6458;text-align:center;">{footer}</p>
</td></tr>
</table>
</body>
</html>
"""


def _why(settings, kind: str) -> str:
    if _is_test(settings):
        return f"You're getting this because you're on the {SITE_NAME} test list."
    if kind == "digest":
        return f"You're getting this because the weekly digest comes with your {SITE_NAME} account."
    return f"You're getting this because you have a reminder set for an event on {SITE_NAME}."


def _page(subject: str, preheader: str, header: str, content: str, settings, kind: str, token) -> str:
    base = _base(settings)
    stop = (f'Want to stop these emails? Turn them off any time in your {small_link(f"{base}/settings", "email settings")}, '
            f'or {small_link(unsubscribe_urls(base, token, kind)["page"], "unsubscribe here")}.')
    footer = " &middot; ".join([
        small_link(f"{base}/privacy", "Privacy"),
        small_link(f"mailto:{CONTACT_EMAIL}", CONTACT_EMAIL),
    ])
    return shell(subject, preheader, header, content, f"{_e(_why(settings, kind))}<br>{stop}<br>{footer}", base,
                 TEST_BANNER if _is_test(settings) else "")


def _text_footer(settings, kind: str, token) -> str:
    base = _base(settings)
    return "\n".join([
        "--",
        _why(settings, kind),
        "Want to stop these emails? Turn them off any time in your email settings, or unsubscribe.",
        f"Email settings: {base}/settings",
        f"Unsubscribe: {unsubscribe_urls(base, token, kind)['page']}",
        f"Privacy: {base}/privacy",
        f"Contact: {CONTACT_EMAIL}",
    ])


def _table(rows: list) -> str:
    return ('<table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="margin:0 0 20px;">\n'
            + "\n".join(rows) + "\n</table>")


def _heading(text: str) -> str:
    return (f'<h2 class="mc-txt" style="margin:10px 0 12px;{FONT}font-size:18px;line-height:1.4;font-weight:600;'
            f'color:#1f1d19;">{_e(text)}</h2>')


def _event_row(href: str, name, detail: str) -> str:
    d = (f'\n<p class="mc-muted" style="margin:2px 0 0;{FONT}font-size:15px;line-height:1.55;color:#5f5a50;">{_e(detail)}</p>'
         if detail else "")
    return (f'<tr><td class="mc-rule" style="padding:14px 0;border-top:1px solid #E0D8C8;">'
            f'<a class="mc-link" href="{_e(href)}" style="{FONT}font-size:16px;line-height:1.5;font-weight:600;'
            f'color:#0c5e58;text-decoration:none;">{_e(_one_line(name))}&nbsp;&rarr;</a>{d}</td></tr>')


def _more_row(href: str, label: str) -> str:
    return (f'<tr><td class="mc-rule" style="padding:14px 0;border-top:1px solid #E0D8C8;{FONT}font-size:15px;'
            f'line-height:1.5;">{small_link(href, label)}</td></tr>')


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

    intro = "Here's your weekly round-up, with the dates worth keeping an eye on."
    content = [para("Hello,"), para(intro)]
    text = [f"{SITE_NAME} weekly digest", "", "Hello,", "", intro, ""]
    if _is_test(settings):
        text = [TEST_BANNER, ""] + text

    if new_events:
        title = f"New in {label}" if label else "New events"
        content.append(_heading(title))
        rows = []
        text += [title.upper()]
        for ev in new_events:
            rows.append(_event_row(event_url(base, ev["id"]), ev["name"], _event_detail(ev)))
            d = _event_detail(ev)
            text.append(f"- {_one_line(ev['name'])}" + (f" ({d})" if d else ""))
            text.append(f"  {event_url(base, ev['id'])}")
        more = new_total - len(new_events)
        if more > 0:
            q = "?sort=newest" + (f"&specialty={quote(str(ctx['specialty_slug']), safe='')}" if ctx.get("specialty_slug") else "")
            link = f"{base}/conferences{q}"
            rows.append(_more_row(link, f"and {more} more"))
            text += [f"  and {more} more: {link}"]
        content.append(_table(rows))
        text.append("")

    if deadlines:
        content.append(_heading("Deadlines in the next 14 days"))
        rows = []
        text += ["DEADLINES IN THE NEXT 14 DAYS"]
        for dl in deadlines:
            what = kind_name.get(dl.get("kind"), "Deadline")
            rows.append(_event_row(event_url(base, dl["id"]), dl["name"], f"{what}: {fmt_date(dl.get('date'))}"))
            text.append(f"- {_one_line(dl['name'])} ({what}: {fmt_date(dl.get('date'))})")
            text.append(f"  {event_url(base, dl['id'])}")
        if dl_more > 0:
            link = f"{base}/conferences?sort=deadline"
            rows.append(_more_row(link, f"and {dl_more} more deadlines"))
            text.append(f"  and {dl_more} more deadlines: {link}")
        content.append(_table(rows))
        text.append("")

    if starting:
        content.append(_heading("Your saved events starting in the next 30 days"))
        rows = []
        text += ["YOUR SAVED EVENTS STARTING IN THE NEXT 30 DAYS"]
        for ev in starting:
            rows.append(_event_row(event_url(base, ev["id"]), ev["name"], _event_detail({"start_date": ev.get("date"), "city": ev.get("city")})))
            d = _event_detail({"start_date": ev.get("date"), "city": ev.get("city")})
            text.append(f"- {_one_line(ev['name'])}" + (f" ({d})" if d else ""))
            text.append(f"  {event_url(base, ev['id'])}")
        if st_more > 0:
            link = f"{base}/saved"
            rows.append(_more_row(link, f"and {st_more} more saved events"))
            text.append(f"  and {st_more} more saved events: {link}")
        content.append(_table(rows))
        text.append("")

    help_ = ("Can't find an event, or spotted something we could do better? Just reply to this email. "
             "It comes straight to us, and we'd love to hear from you.")
    content += [button(f"{base}/conferences", "Browse all events"), para(_e(help_)), sign_off()]
    text += [f"Browse all events: {base}/conferences", "", help_, "",
             f"See you at the next one,\nThe {SITE_NAME} team", "", _text_footer(settings, "digest", token)]

    return (subject, _page(subject, intro, "digest", "\n".join(content), settings, "digest", token),
            "\n".join(text) + "\n")


# ----------------------------------------------------------------------------
# reminder
# ----------------------------------------------------------------------------
_SYMBOL = {"GBP": "£", "EUR": "€", "USD": "$"}

# reminder_type -> (header picture, opening line, what to do next, sign-off)
_REMINDERS = {
    "abstract_deadline": (
        "abstract",
        "A quick heads-up: there isn't long left to send in an abstract for an event you're keeping an eye on.",
        "If you're planning to submit, the event page has the details and a link to the organiser's site.",
        "Good luck with it,"),
    "abstract_opens": (
        "reminder",
        "A quick heads-up: abstract submissions are due to open today for an event you're keeping an eye on.",
        "If you're planning to submit, the event page has the details and a link to the organiser's site.",
        "Good luck with it,"),
    "registration_deadline": (
        "early-bird",
        "A quick heads-up: the early-bird price is about to end for an event you're keeping an eye on.",
        "If you're planning to go, it's worth booking before then. You book on the organiser's own site, "
        "and the event page will take you there.",
        "See you at the next one,"),
    "conference_start": (
        "start",
        "It's nearly here: an event you're keeping an eye on is about to start.",
        "Before it starts, have a quick look at the organiser's site for any last-minute changes. We hope you enjoy it.",
        "Have a great time,"),
}
_REMINDER_DEFAULT = ("reminder", "Here's your reminder about an event you're keeping an eye on.",
                     "The event page has the details and a link to the organiser's site.", "See you at the next one,")


def render_reminder(ctx: dict) -> tuple:
    settings = email_config.get_settings()
    base = _base(settings)
    token = ctx.get("token")
    title = _one_line(ctx.get("title"))
    # the in-app wording ("18 Jan 2027 — from 295 GBP (early-bird)"), with the price as people write it
    detail = _one_line(ctx.get("body")).replace(" — ", " · ").replace(" (early-bird)", "")
    detail = re.sub(r"\bfrom (\d[\d.]*) (GBP|EUR|USD)\b", lambda m: f"from {_SYMBOL[m[2]]}{m[1]}", detail)
    rtype = ctx.get("reminder_type")
    header, intro, next_step, bye = _REMINDERS.get(rtype, _REMINDER_DEFAULT)
    when = fmt_date(ctx.get("target_date"))
    if rtype == "conference_start" and when and when not in detail:
        detail = f"{when} \u00b7 {detail}" if detail else when
    link = event_url(base, ctx["conference_id"])
    subject = (TEST_PREFIX if _is_test(settings) else "") + title

    content = "\n".join([para("Hello,"), para(_e(intro)), _table([_event_row(link, title, detail)]),
                         para(_e(next_step)), button(link, "View the event"), sign_off(bye)])
    text = ([TEST_BANNER, ""] if _is_test(settings) else []) + [
        "Hello,", "", intro, "", title] + ([detail] if detail else []) + [
        "", next_step, "", f"View the event: {link}", "", f"{bye}\nThe {SITE_NAME} team", "",
        _text_footer(settings, "reminders", token)]
    return (subject, _page(subject, detail or intro, header, content, settings, "reminders", token),
            "\n".join(text) + "\n")
