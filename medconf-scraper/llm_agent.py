# llm_agent.py
"""LLM orchestration engine - the reasoning loop that drives the scraper."""

import json
import hashlib
import re
from openai import OpenAI
from config import KIMI_API_KEY, KIMI_BASE_URL, SCRAPER_MAX_STEPS
from llm_client import chat_completion
from browser import BrowserController
from extractors import get_extractor
from typing import Dict, Any, List, Optional
from urllib.parse import urlparse
from logger import logger
from shape import LayoutUnknown
import data_contract

# Brief F organiser hook: another ticket adds extractors/organiser.py; used only when it exists.
try:
    from extractors.organiser import find_organiser as _find_organiser
except Exception:  # noqa: BLE001 - ImportError (not built yet) or a broken module: the hook stays off
    _find_organiser = None


# ----------------------------------------------------------------------
# event_type classifiers — used by the merge layer when the per-source
# extractor doesn't return an explicit event_type.
# ----------------------------------------------------------------------

def _event_type_from_category(cat: Optional[str]) -> Optional[str]:
    """Map a source-provided listing-card category badge to event_type.

    RCP exposes 'Conference' / 'Workshop' / 'Webinar' / 'Social' / 'Ceremony'.
    Most other sources don't expose this — they pass None and we fall through
    to the title heuristic.
    """
    if not cat:
        return None
    c = cat.strip().lower()
    if c in ("workshop", "webinar"):
        return "workshop"
    if c in ("course",):
        return "course"
    if c in ("conference",):
        return "conference"
    # 'social' / 'ceremony' fall through to None → title heuristic / default
    return None


from extractors.degree_rule import is_degree_title  # noqa: E402


# Title-keyword rules. Order matters — more-specific terms first.
# Each entry is (regex, event_type).
_TITLE_RULES = [
    # "Course" is overloaded — "ATLS Provider course" is a course, but "Trauma
    # Symposium 2026" is a conference. We trust the word when it appears.
    (re.compile(r"\b(?:masterclass|workshop|webinar|seminar|short course|study day|training day|teaching day|skills lab|simulation)\b", re.I), "workshop"),
    (re.compile(r"\b(?:course|programme|cpd|certification|fellowship programme|training programme)\b", re.I), "course"),
    (re.compile(r"\b(?:conference|congress|symposium|summit|annual meeting|forum|expo)\b", re.I), "conference"),
]


def _event_type_from_title(title: Optional[str]) -> Optional[str]:
    """Title keyword heuristic. Returns None when nothing matches confidently
    — caller falls through to 'conference' as the safe default."""
    if not title:
        return None
    # Awarded qualifications first (shared with the SQL is_degree_title).
    if is_degree_title(title):
        return "degree"
    for rx, kind in _TITLE_RULES:
        if rx.search(title):
            return kind
    return None


# Flagship = international or national-level major conference. These are
# the once-a-year flagship events of a Royal College / specialty society
# (RCEM Annual Conference, RCOG World Congress, RCP Annual Conference,
# RCGP Annual Conference, etc). Distinct from regional / local events.
_FLAGSHIP_TITLE_RE = re.compile(
    r"\b("
    r"world\s+congress"
    r"|international\s+congress"
    r"|international\s+conference"
    r"|annual\s+conference"
    r"|annual\s+congress"
    r"|annual\s+meeting"
    r"|annual\s+symposium"
    r"|annual\s+scientific\s+(?:meeting|conference)"
    r"|national\s+conference"
    r"|national\s+congress"
    r")\b",
    re.I,
)


_JUNK_TITLE_RE = re.compile(
    r"^("
    r"there are no results"
    r"|no results"
    r"|no events"
    r"|no upcoming events"
    r"|loading"
    r"|page not found"
    r"|sorry,?\s*(?:something|we)"
    r"|search results"
    r"|select a"
    r"|\.\.\."
    r")",
    re.I,
)


def _same_page(a: Optional[str], b: Optional[str]) -> bool:
    """Same host (ignoring a leading www.) and same path, ignoring query, fragment and a trailing slash."""
    if not a or not b:
        return False
    try:
        pa, pb = urlparse(a), urlparse(b)
    except ValueError:
        return False
    host = lambda p: (p.hostname or "").lower().removeprefix("www.")  # noqa: E731
    path = lambda p: (p.path or "").rstrip("/")  # noqa: E731
    return bool(host(pa)) and host(pa) == host(pb) and path(pa) == path(pb)


class PageGone(Exception):
    """RD3b: the event's own page answered HTTP 404/410, or its <title> / first <h1> says the event is cancelled (D3-T1: a
    banner or body notice never raises this - see cancel_reading). `error_page` makes extract_detail_for_shell flag
    `_detail_error_page`, which scraper.py records as last_detail_outcome='error_page'."""
    error_page = True


class PageUnreachable(Exception):
    """OB-T1 (owner 2026-12-12): the event's own page answered with a server error - a 5xx, or a redirect to the site's own
    error page (RCSEng /server-error?aspxerrorpath=...). NOT gone (only 404 / 410 is): extract_detail_for_shell flags
    `_detail_unreachable` (+ `_detail_failed`), scraper.py proposes nothing for the row, keeps it whole and records a failed
    read. Every source, data contract on or off."""
    unreachable = True


def unreachable_read(browser, booking_url: Optional[str]) -> Optional[str]:
    """Why the browser's last navigation (to `booking_url`) was unreachable (extractors.http_fetch.unreachable_answer on its
    status and landed URL), else None. Never raises."""
    try:
        from extractors import http_fetch
        status = getattr(browser, "last_status", None)
        landed = getattr(browser, "last_url", None)
        if not isinstance(landed, str):
            landed = getattr(getattr(browser, "page", None), "url", None)
        return http_fetch.unreachable_answer(status if isinstance(status, int) else None, booking_url,
                                             landed if isinstance(landed, str) else None)
    except Exception:  # noqa: BLE001
        return None


# A "cancelled" status in the page's <title> or first <h1>. "cancellation policy/fees" never matches: `cancell?ed` needs the
# past participle. D3-T1 (owner 2026-12-13): ONLY this heading rule (and HTTP 404 / 410, and the date passing) archives;
# a status banner or a body sentence never does - it sets the row's cancel_notice (kept live + flagged + reported).
_CANCELLED_RX = re.compile(r"\b(?:cancell?ed|postponed\s+indefinitely|indefinitely\s+postponed)\b", re.I)
_CANCEL_NEGATED_RX = re.compile(r"\b(?:if|unless|in\s+case|in\s+the\s+event)\b[^.]{0,40}\bcancell?ed\b|\bcancell?ed\s+(?:sessions?|talks?|bookings?|tickets?|registrations?)\b", re.I)


# RD6 (N1): status BANNERS are read only from a block element (div / p / section / aside - never a <span>, the usual
# per-session badge) whose class names a banner / alert / notice / status / cancel and that does not sit inside a list,
# table or session / date / card container. Since D3-T1 a banner is a NOTICE source only (never an archive).
_BANNER_TAGS = frozenset({"div", "p", "section", "aside"})
_BANNER_CLASS_RX = re.compile(r"banner|alert|notice|status|cancel", re.I)
_LISTISH_TAGS = frozenset({"li", "ul", "ol", "tr", "td", "th", "table", "tbody", "dl", "dd", "dt"})
_LISTISH_CLASS_RX = re.compile(r"session|date|slot|occurrence|item|card|row|list|course-run|instance|schedule|timetable", re.I)
_MONTH_WORDS = (r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|"
                r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?")
_ROW_DATE_RX = re.compile(r"\b(?P<d>\d{1,2})(?:st|nd|rd|th)?\s+(?P<m>" + _MONTH_WORDS + r")\.?,?\s+(?P<y>20\d\d)\b"
                          r"|\b(?P<m2>" + _MONTH_WORDS + r")\.?\s+(?P<d2>\d{1,2})(?:st|nd|rd|th)?,?\s+(?P<y2>20\d\d)\b"
                          r"|\b(?P<iy>20\d\d)-(?P<im>\d\d)-(?P<id>\d\d)\b"
                          r"|\b(?P<sd>\d{1,2})/(?P<sm>\d{1,2})/(?P<sy>20\d\d)\b", re.I)
_VOID_TAGS = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"})


def _row_dates(text: str) -> List[str]:
    """ISO dates written in `text` (d Month yyyy, Month d yyyy, yyyy-mm-dd, dd/mm/yyyy)."""
    from datetime import date as _date
    out = []
    for m in _ROW_DATE_RX.finditer(text or ""):
        g = m.groupdict()
        try:
            if g["d"]:
                d = _date(int(g["y"]), _MONTH_NO[g["m"].lower()[:3]], int(g["d"]))
            elif g["d2"]:
                d = _date(int(g["y2"]), _MONTH_NO[g["m2"].lower()[:3]], int(g["d2"]))
            elif g["iy"]:
                d = _date(int(g["iy"]), int(g["im"]), int(g["id"]))
            else:
                d = _date(int(g["sy"]), int(g["sm"]), int(g["sd"]))
        except (ValueError, KeyError):
            continue
        out.append(d.isoformat())
    return out


_MONTH_NO = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}


def _hard_excluded(tag: str, cls: str) -> bool:
    """D3-FX2 (H2): THE exclusion rule shared by the status-banner scan and the main-content scan - a script / form / button
    ..., nav / footer / aside, a site header (a <header> classed site / masthead / global / top bar), a list / table /
    session / date / card container (grid-layout tokens like Bootstrap's "row" already removed from `cls`), a menu /
    cookie / sidebar / related-items block. Any other <header> is a SOFT container (see _soft_container): ignored unless it
    holds the page's first <h1>."""
    if tag == "header" and not _SITE_HEADER_CLASS_RX.search(cls):
        return False
    return (tag in _CONTENT_SKIP_TAGS or tag in _CONTENT_CHROME_TAGS or tag in _LISTISH_TAGS
            or bool(_LISTISH_CLASS_RX.search(cls)) or bool(_CONTENT_CHROME_CLASS_RX.search(cls)))


# D3-FX2 (Level 2): a <header> that holds the page's first <h1> is the EVENT's own hero header, not site chrome - RSM puts
# its "This event has been cancelled" status inside <header class="o-hero o-hero--event"> with the event's h1
# (fixtures/fx2_rsm_1596_cancelled.html). A header without the first h1 (the site header, a header after the h1) is
# ignored like nav / footer / aside.
_SITE_HEADER_CLASS_RX = re.compile(r"site|masthead|global|top-?bar|topnav|top-nav", re.I)


# D3-R3 (foreman, after retry rule 5): the D3-FX3 "own status box" exemption (an <aside> or news / promo container whose
# class names alert / notice / status counted as the page's own) was REVERTED - it let a site-wide "noticeboard" /
# "widget notices" / "latest-news notices" sidebar flag every event page of a source (review D3-R3 N-H1, HIGH). Asides and
# other-events containers are ignored again whatever their class (the D3-FX2 state; the missed own-page status boxes are
# the reviewed MEDIUM D3-R2 M3c).


# D3-FX3 (H2 rest): an <h1> classed as the site logo / brand is never the event's hero heading
_LOGO_H1_CLASS_RX = re.compile(r"logo|brand|site-?(?:title|name)|masthead", re.I)
_HERO_STOP = frozenset({"the", "and", "for", "with", "home", "welcome", "event", "events", "page", "www", "com", "org"})


def _hero_tokens(text: str) -> set:
    return {w for w in _name_tokens(text) if len(w) >= 3 and w not in _HERO_STOP}


def _soft_container(tag: str, cls: str) -> bool:
    """Ignored unless it holds the page's first <h1>: a (non-site) <header>, or an other-events container (M3)."""
    return tag == "header" or _other_events_class(cls)


# D3-FX2 (M3): a container of OTHER events / news in the main content ("upcoming-events", "other-events", "more-events",
# "similar-events", "you-may-also-like", "events-feed", "latest-news", "news", "event-grid", "tile", "recommended",
# "listing", "feed", "carousel", "slider", "promo" ...). Matched per class token on its hyphen / underscore parts. Such a
# container is ignored UNLESS it holds the page's first <h1> (then it is the page's own wrapper: a "news-article" or
# "listing-detail" page about this event).
_OTHER_EVENTS_PARTS = frozenset({"news", "feed", "feeds", "listing", "listings", "tile", "tiles", "carousel", "slider",
                                 "swiper", "promo", "promos", "promotion", "promotions", "recommended",
                                 "recommendations", "upcoming", "similar"})
_OTHER_EVENTS_PAIR_RX = re.compile(r"(?:other|more|related|latest|future|past|featured|further)-(?:events?|courses?|meetings?|"
                                   r"conferences?|news|posts?|articles?|items?)\b|you-may-also-like|also-like|events?-grid",
                                   re.I)


def _other_events_class(cls: str) -> bool:
    for tok in (cls or "").lower().split():
        norm = "-".join(p for p in re.split(r"[-_]+", tok) if p)
        if _OTHER_EVENTS_PARTS & set(norm.split("-")) or _OTHER_EVENTS_PAIR_RX.search(norm):
            return True
    return False


def _scan_page(html: str):
    """D3-FX2: ONE HTMLParser pass -> (banners, rows, blocks).

    banners  status-banner texts: a div / p / section / aside whose class names a banner / alert / notice / status / cancel,
             not inside (and not itself) a list / table / session container (RD6) and - D3-FX2 (H2) - not inside / itself
             excluded by _hard_excluded (header / nav / footer / aside, chrome / sidebar / related classes: the SAME rule
             as the content blocks) nor inside an other-events container (M3)
    rows     texts of list / table / session rows (unchanged: the hub "live session" test)
    blocks   [(tag, text, lead)] main content blocks (h1-h4, p, strong / b, div / section) in document order, outside every
             _hard_excluded element and every other-events container (M3); text inside an other-events container never
             reaches an enclosing block either. A block over 600 characters (a page wrapper) is dropped, duplicates are
             kept once, at most the first 40. `lead` (D3-FX2, H1) = the text of a strong / b that OPENS a p / div / section
             block (no text before it), else None.
    A malformed page is read as far as it parses."""
    from html.parser import HTMLParser

    class _Scan(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.stack: List[dict] = []
            self.soft: List[bool] = []             # other-events container -> holds the page's first <h1>
            self.soft_header: List[bool] = []      # D3-FX3: that soft container is a <header>
            self.h1_seen = False
            self.h1_logo = False                   # D3-FX3: the first h1 is classed logo / brand / site title
            self.h1_parts: List[str] = []
            self.title_parts: List[str] = []
            self.banners: List[list] = []          # [parts, ok, soft ids]
            self.rows: List[List[str]] = []
            self.blocks: List[dict] = []

        def _soft_ids(self):
            return tuple(e["soft"] for e in self.stack if e["soft"] is not None)

        def handle_starttag(self, tag, attrs):
            tag = tag.lower()
            if tag in _VOID_TAGS:
                return
            raw = " ".join(v or "" for k, v in attrs if k in ("class", "id"))
            cls = " ".join(t for t in raw.split() if not _GRID_TOKEN_RX.match(t))
            hard = _hard_excluded(tag, cls)
            in_hard = any(e["hard"] for e in self.stack)
            in_list = any(e["listish"] for e in self.stack)
            listish = tag in _LISTISH_TAGS or bool(_LISTISH_CLASS_RX.search(raw))
            first_h1 = tag == "h1" and not self.h1_seen
            if first_h1:
                self.h1_seen = True
                self.h1_logo = bool(_LOGO_H1_CLASS_RX.search(raw))
                for e in self.stack:
                    if e["soft"] is not None:
                        self.soft[e["soft"]] = True
            parent_block = next((e["block"] for e in reversed(self.stack) if e["block"] is not None), None)
            e = {"tag": tag, "hard": hard, "listish": listish, "soft": None, "banner": None, "row": None, "block": None,
                 "h1": first_h1, "title": tag == "title"}
            if not hard and not in_hard and _soft_container(tag, cls):
                self.soft.append(False)
                self.soft_header.append(tag == "header")
                e["soft"] = len(self.soft) - 1
            self.stack.append(e)
            if tag in _BANNER_TAGS and _BANNER_CLASS_RX.search(raw):
                self.banners.append([[], not (in_list or listish or in_hard or hard), self._soft_ids()])
                e["banner"] = len(self.banners) - 1
            if tag in ("li", "tr") or (listish and tag in ("div", "article", "section")):
                self.rows.append([])
                e["row"] = len(self.rows) - 1
            if not hard and not in_hard and tag in _CONTENT_BLOCK_TAGS:
                self.blocks.append({"tag": tag, "parts": [], "lead": None, "text_seen": False})
                e["block"] = len(self.blocks) - 1
                if tag in ("strong", "b") and parent_block is not None:
                    p = self.blocks[parent_block]
                    if p["tag"] in ("p", "div", "section") and not p["text_seen"] and p["lead"] is None:
                        p["lead"] = e["block"]

        def handle_endtag(self, tag):
            tag = tag.lower()
            for i in range(len(self.stack) - 1, -1, -1):
                if self.stack[i]["tag"] == tag:
                    del self.stack[i:]
                    return

        def handle_data(self, data):
            sids = self._soft_ids()
            for e in self.stack:
                if e["h1"]:
                    self.h1_parts.append(data)
                if e["title"]:
                    self.title_parts.append(data)
                if e["banner"] is not None:
                    self.banners[e["banner"]][0].append(data)
                if e["row"] is not None:
                    self.rows[e["row"]].append(data)
            if any(e["hard"] for e in self.stack):
                return
            for e in self.stack:
                if e["block"] is not None:
                    b = self.blocks[e["block"]]
                    b["parts"].append((data, sids))
                    if data.strip():
                        b["text_seen"] = True

    p = _Scan()
    try:
        p.feed(html)
        p.close()
    except Exception:  # noqa: BLE001 - whatever parsed is used
        pass
    norm = lambda parts: re.sub(r"\s+", " ", " ".join(parts)).strip()  # noqa: E731
    # D3-FX3 (H2 rest): a <header> holding the first h1 is the event's hero ONLY when that h1 is not a logo / brand h1 and
    # shares a significant word with the page's <title> (no <title>: the h1 decides alone). A logo h1 ("Resus Council" on
    # the "ALS Provider Course" page) makes its <header> site chrome: ignored.
    title, h1_text = norm(p.title_parts), norm(p.h1_parts)
    hero_ok = not p.h1_logo and (not title or (bool(h1_text) and h1_text.lower() in title.lower())
                                 or bool(_hero_tokens(h1_text) & _hero_tokens(title)))
    foreign = {i for i, has_h1 in enumerate(p.soft) if not has_h1 or (p.soft_header[i] and not hero_ok)}
    banners = [norm(parts) for parts, ok, sids in p.banners if ok and not (set(sids) & foreign)]
    texts = [norm(t for t, sids in b["parts"] if not (set(sids) & foreign)) for b in p.blocks]
    out, seen = [], set()
    for i, b in enumerate(p.blocks):
        t = texts[i]
        if not t or len(t) > _CONTENT_BLOCK_CHARS or t in seen:
            continue
        seen.add(t)
        lead = texts[b["lead"]] if b["lead"] is not None else None
        out.append((b["tag"], t, lead or None))
        if len(out) >= _CONTENT_BLOCKS_MAX:
            break
    return banners, [norm(t) for t in p.rows], out


def _scan_status_blocks(html: str):
    """(banner texts, texts of list / table / session rows) - see _scan_page."""
    banners, rows, _blocks = _scan_page(html)
    return banners, rows


def _has_live_session_rows(rows: List[str]) -> bool:
    """A list / table / session row with a date from today on that is not itself cancelled: the event still runs."""
    from datetime import date as _date
    today = _date.today().isoformat()
    return any(any(d >= today for d in _row_dates(t)) and not _CANCELLED_RX.search(t) for t in rows if t)


# ---------------------------------------------------------------------------------------------------------------------
# D3-T1 (owner 2026-12-13): CANCELLATION NOTICES. "A notice banner never archives. The event stays live, is flagged, and is
# listed in the nightly report." A NOTICE is one sentence (or, in a banner block / heading, a bare status word) that states
# the WHOLE event is cancelled / postponed. It is judged sentence by sentence; whatever the wording, a notice never archives
# (cancel_verdict -> CANCEL_NOTICE, never 'cancelled').
#
#   genuine: [lead-in(s)] this|the|our|this year's [modifiers] <event noun> has been|is|was|has had to be|will (now) be|
#            ... cancelled|canceled|postponed|called off [indefinitely] (any reason after it: "as the venue is no longer
#            available", "due to insufficient bookings", "and will not go ahead"), or "... will no longer take place / will
#            not go ahead"; lead-ins: Unfortunately / We regret (that|to announce|to inform you that) / We are sorry (but|to
#            announce (that)) / We're sorry / Regrettably / Sadly / Please note (that|:) / Due to <x>, / Notice: / Update: /
#            CANCELLED - ; a bare status ("Cancelled", "Event cancelled", "Postponed", "Event postponed") only as the whole
#            text of a banner block or a heading.
#   never:   a sentence starting If / Should / In the (unlikely) event / Unless / Where (the grammar is anchored: these never
#            open it); a conditional anywhere (if / unless / when / should / in case / subject to / provided); a modal or a
#            negation (may / might / could / would be, has not been - not in the grammar); refund / policy / terms / fees
#            returned wording in the SAME sentence; a past edition (last year / previous / an earlier year / returns); a
#            sub-item (sessions, talks, bookings - not an event noun; "the workshop" on a page whose title / h1 names a
#            conference; any sentence of the same block saying the event goes ahead); still-on wording in the same sentence
#            (will now take place online / moved online / will go ahead / as planned / at the <X> venue only / for
#            non-members).
#   D3-FX (foreman 2026-12-13, after the owner's flag-only rule made flagging the safe outcome):
#     - refund / policy wording no longer vetoes a DEFINITE whole-event statement: a singular this / the / our <event noun>
#       that has been | is | was (now) cancelled / postponed (or will no longer take place), with no condition, no
#       when / should / once, no "cancelled by <someone>" habitual present ("the course is cancelled by the College and
#       fees are refunded"), no policy label ("Cancellation policy:", "terms and conditions:") and no policy wording BEFORE
#       the subject. In a banner block or a heading a bare status lead followed by refund wording ("Event cancelled - full
#       refunds will be made", "Cancelled: refunds will be processed automatically") is a notice too. Generic / plural /
#       policy / conditional sentences ("courses cancelled by the College are refunded", "bookings cancelled ...",
#       "In the event that this conference is cancelled, fees are returned") still never count.
#     - a POSTPONEMENT to a new date is a notice (the stored date is now wrong: the reader must check the organiser's
#       site): "postponed to 12 May 2027", "postponed until March", "postponed to a later date", "cancelled and
#       rescheduled for May"; still-on wording does not veto a postponement, and another sentence of the block that gives
#       the new date ("It will now take place on 12 May 2027") does not either. Still-on wording that is NOT a postponement
#       ("cancelled and will now take place online", "at the Leeds venue only", "for non-members") stays None.
#   D3-FX2 (review D3-R1, 2026-12-14):
#     - H1: a NAMED subject ("The BTS Winter Meeting", "ESMO Congress 2027", "the AAOS Annual Meeting") counts when every word
#       of it is in the page's <title> / first <h1> (_names_this_event); leads "Sorry," / "Update <date>:" / "NEW DATE:";
#       a bare status as the whole text of a strong / b opening its own paragraph (_bold_lead_notice); a named bare status
#       ("Winter Meeting cancelled") in a banner / heading on that event's page.
#     - H2 / M3: banners and content blocks share ONE exclusion rule (_hard_excluded) and ignore other-events containers
#       (news / feed / tile / upcoming-events ... - _other_events_class) and <header>s that do not hold the first h1.
#     - M3: the sub-event rule covers this / that / our (not only "the"); "for <some group> only" is a partial scope.
#     - M2: "postponed from <old date>" (sentence or title) is no notice: the page already shows the new edition.
#   D3-FX3 (re-verify D3-R2, 2026-12-14):
#     - NEW-H1: a bold status lead never counts as a calendar LEGEND (a rest with | / = or legend words: dates, sessions,
#       courses, marked, shown, colours, line through, key, will not run ...) nor on a page listing dated session rows /
#       a marked course hub; "<p><strong>CANCELLED</strong></p>" and "CANCELLED - see below" on a single-date event stay.
#     - H2: a <header> holding the first h1 is the event's hero only when that h1 is not a logo / brand h1 and shares a
#       word with the <title> (or is part of it).
#     - NEW-M4: a named subject must end in an event noun (or be a 2+ word run of the title / h1), names no sub-part
#       (dinner, gala, reception, day N, registration, session, social, tour, satellite), every word literally in the
#       title / h1 (acronym-by-initials dropped), the sub-event rule applies, and a named "was cancelled" is history.
#     - NEW-M3: "this / that / our <noun>" is a sub-event only for a clear sub-part (workshop, masterclass, session) on a
#       page naming another event ("this course" on a Meeting page is a notice; "the <part noun>" unchanged); "for ...
#       only" is a partial scope only with an audience / place noun; a container with its own banner / alert / notice /
#       status class (news-alert, promo-banner, aside.event-status) is the page's status box, not chrome / a feed.
_NOTICE_LEAD_DATE = (r"(?:\d{1,2}(?:st|nd|rd|th)?\s+(?:" + _MONTH_WORDS + r")\.?(?:,?\s+\d{4})?|(?:" + _MONTH_WORDS
                     + r")\.?\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}|\d{4}-\d\d-\d\d)")
_NOTICE_LEAD = (r"(?:unfortunately|regrettably|sadly|please\s+note(?:\s+that)?|(?:important\s+)?(?:notice|update|announcement|"
                r"information)|important|we\s+regret(?:\s+to\s+(?:announce|inform\s+(?:you|delegates|attendees)|say|advise))?"
                r"(?:\s+that)?|we(?:\s+are|'re|’re)\s+(?:very\s+)?(?:sorry|sad|disappointed)(?:\s+to\s+(?:announce|inform\s+"
                r"(?:you|delegates|attendees)|say|advise)(?:\s+that)?)?|but|however|(?:due|owing)\s+to\s+[^,.;:!?]{2,80}|"
                r"as\s+a\s+result\s+of\s+[^,.;:!?]{2,80}|cancell?ed|postponed|"
                # D3-FX2 (H1): "Sorry, ...", "Update 1 June 2027: ...", "UPDATE 01/06/2027 - ...", "NEW DATE: ..."
                r"sorry|(?:updated?|updated\s+on)\s+" + _NOTICE_LEAD_DATE + r"|new\s+dates?)")
_NOTICE_SEP = r"(?:\s*[,:;!]\s*|\s+[-–—]\s+|\s+)"
_NOTICE_NOUN = (r"(?:event|conference|congress|meeting|symposium|summit|course|workshop|webinar|programme|program|study\s+day|"
                r"masterclass|master\s+class|seminar|training(?:\s+(?:day|course|event))?|forum|festival|expo|exhibition|"
                r"convention|colloquium|retreat|bootcamp|boot\s+camp|update\s+day|teaching\s+day)")
_NOTICE_MOD_WORDS = (r"annual|scientific|national|international|regional|spring|summer|autumn|winter|joint|clinical|"
                     r"educational|teaching|research|members'?|virtual|online|in-person|face-to-face|residential|one-day|"
                     r"two-day")
_NOTICE_MOD = r"(?:(?:" + _NOTICE_MOD_WORDS + r"|20\d\d(?:/\d\d)?|\d{1,2}(?:st|nd|rd|th))\s+){0,3}"
_NOTICE_SUBJ = (r"(?P<subj>(?P<det>this\s+year(?:'|’)?s|this|that|the|our)\s+" + _NOTICE_MOD + r"(?P<noun>" + _NOTICE_NOUN
                + r")(?P<pl>s?))")
_NOTICE_ADV = r"(?:\s+(?:now|unfortunately|sadly|regrettably|officially|unavoidably|also))?"
_NOTICE_VERB = (r"(?P<verb>(?:has|have|had)" + _NOTICE_ADV + r"\s+(?:been|had\s+to\s+be)|is" + _NOTICE_ADV + r"(?:\s+being)?|"
                r"was" + _NOTICE_ADV + r"|will" + _NOTICE_ADV + r"\s+be|had\s+to\s+be)" + _NOTICE_ADV + r"\s+")
_NOTICE_STATUS = r"(?P<status>cancell?ed|postponed|called\s+off)\b"
_NOTICE_NOT_ON = (r"(?:will\s+no\s+longer\s+(?:take\s+place|go\s+ahead|run|be\s+(?:held|running|taking\s+place))|"
                  r"(?:will\s+not|won't|won’t|cannot|can\s+no\s+longer)\s+(?:now\s+)?(?:take\s+place|go\s+ahead|run|be\s+held)|"
                  r"is\s+no\s+longer\s+(?:taking\s+place|going\s+ahead|running|being\s+held))\b")
_NOTICE_SENTENCE_RX = re.compile(r"^\W*(?:" + _NOTICE_LEAD + _NOTICE_SEP + r"){0,3}" + _NOTICE_SUBJ + r"\s+(?:"
                                 + _NOTICE_VERB + _NOTICE_STATUS + r"|" + _NOTICE_NOT_ON + r")", re.I)
# D3-FX2 (H1): a NAMED subject ("The BTS Winter Meeting", "ESMO Congress 2027", "the AAOS Annual Meeting", "The Acute
# Medicine Update"): capitalised words / numbers / event nouns and modifiers (+ of / and / & / for / in / on), up to 8
# words, optionally after "the". It counts ONLY when every word of it is in the page's own <title> / first <h1>
# (_names_this_event): "the BSG meeting has been cancelled" on a page about something else stays nothing.
_NAMED_WORD = (r"(?:[A-Z][\w'’&.\-/]*|\d[\w'’\-/]*|(?i:(?:" + _NOTICE_NOUN + r"|" + _NOTICE_MOD_WORDS + r"))(?![\w'’-]))")
_NOTICE_NAMED = _NAMED_WORD + r"(?:\s+(?:" + _NAMED_WORD + r"|of|and|&|for|in|on|the)){0,7}"
_NOTICE_NAMED_RX = re.compile(r"^\W*(?:(?i:" + _NOTICE_LEAD + r")" + _NOTICE_SEP + r"){0,3}(?P<subj>(?:(?P<det>(?i:the))\s+)?"
                              r"(?P<named>" + _NOTICE_NAMED + r"))(?P<noun>)(?P<pl>)\s+(?i:" + _NOTICE_VERB + _NOTICE_STATUS
                              + r"|" + _NOTICE_NOT_ON + r")")
_NOTICE_NAMED_BARE_RX = re.compile(r"^\W*(?:(?i:the)\s+)?(?P<named>" + _NOTICE_NAMED + r")\s+(?i:cancell?ed|postponed|"
                                   r"called\s+off)(?:\s+(?i:indefinitely))?\W*$")
_NAME_STOP = frozenset({"the", "of", "and", "for", "in", "on", "a", "an", "this", "that", "our"})
_NOTICE_BARE_RX = re.compile(r"^\W*(?:(?:this\s+)?" + _NOTICE_NOUN + r"\s+)?(?:cancell?ed|postponed|called\s+off)"
                             r"(?:\s+indefinitely)?\W*$", re.I)
_NOTICE_COND_RX = re.compile(r"\b(?:if|unless|whether|in\s+case|in\s+the\s+(?:unlikely\s+)?event|subject\s+to|"
                             r"provided(?:\s+that)?|otherwise)\b", re.I)
# a FUTURE statement ("will be cancelled") is conditional with these words too ("... will be cancelled when numbers are low")
_NOTICE_FUTURE_COND_RX = re.compile(r"\b(?:when|whenever|should|once)\b", re.I)
_NOTICE_POLICY_RX = re.compile(r"\b(?:refund\w*|reimburs\w*|repaid|repay\w*|polic(?:y|ies)|terms|conditions\s+of|"
                               r"cancellation\s+(?:fee|charge)s?|admin(?:istration)?\s+(?:fee|charge)s?|fees?\s+(?:will\s+be\s+|are\s+|"
                               r"is\s+)?(?:returned|refunded|credited)|money\s+back|credit\s+note|transfer\s+(?:your|the)\s+"
                               r"(?:place|booking|registration))\b", re.I)
_NOTICE_PAST_RX = re.compile(r"\b(?:last\s+year|previous(?:ly)?|years?\s+ago|past\s+(?:year|edition)s?|returns?|returning|"
                             r"will\s+return|is\s+back|was\s+(?:also\s+)?cancell?ed\s+in)\b", re.I)
_NOTICE_STILL_ON_RX = re.compile(r"\b(?:will\s+(?:now\s+|still\s+|instead\s+)?(?:go\s+ahead|take\s+place|run|proceed|be\s+held|"
                                 r"be\s+delivered|be\s+going\s+ahead|be\s+(?:run|hosted|streamed)|move|be\s+moved)|go(?:es|ing)?\s+ahead|"
                                 r"as\s+planned|(?:moved|move|moving|switched|switching|transferred)\s+(?:to\s+)?(?:online|virtual|a\s+virtual|"
                                 r"an\s+online)|now\s+(?:be\s+)?(?:held\s+|running\s+|taking\s+place\s+)?(?:online|virtually)|"
                                 r"(?:held|run|delivered|hosted)\s+(?:online|virtually)|(?:online|virtually)\s+instead|instead|"
                                 r"still\s+(?:on|running|going\s+ahead|taking\s+place))\b", re.I)
_NOTICE_NEGATED_RX = re.compile(r"\b(?:not|no\s+longer|never|won't|won’t|cannot|can't|can’t)\b(?:\s+\w+){0,4}", re.I)
_NOTICE_PARTIAL_RX = re.compile(r"\b(?:venue|location|site|campus|centre|center|city|day|days|stream|session|sessions|element|"
                                r"part|component|members|delegates|attendees)\s+only\b|\bonly\s+(?:at|in|for|on)\b|"
                                r"\bfor\s+(?:non-?members|members|in-person|face-to-face|online|virtual|overseas|international|"
                                r"some|certain|non-?member)\b|\b(?:in-person|face-to-face|physical|online|virtual|social)\s+"
                                r"(?:element|part|component|attendance|option|programme|sessions?|dinner)\b|"
                                # D3-FX2 (M3): "cancelled for delegates travelling by train only"; D3-FX3 (NEW-M3 b): only
                                # with an audience / place noun ("for this year only", "for 2027 only" are whole-event)
                                r"\bfor\s+[^.;:!?]{0,60}?\b(?:members|non-?members|delegates|trainees|students|in-person|"
                                r"face-to-face|online|virtual|attendees|participants|venue|site)\b[^.;:!?]{0,40}?\bonly\b", re.I)
_NOTICE_RESCHEDULED_RX = re.compile(r"\bpostponed\s+(?:to|until|till|and\s+(?:will|is)|for)\s+(?!further\s+notice)|"
                                    r"\b(?:rescheduled|re-scheduled|new\s+dates?|moved\s+to\s+\d|now\s+(?:be\s+)?(?:held|take\s+place|"
                                    r"run)\s+on)\b", re.I)
# D3-FX2 (M2): "postponed from <old date / year>" - the page already shows the NEW edition (the stored one): no notice
_NOTICE_POSTPONED_FROM_RX = re.compile(r"\bpostponed\s+from\b", re.I)
# D3-FX: a policy LABEL anywhere ("Cancellation policy:", "Terms and conditions:") keeps vetoing even a definite sentence
_NOTICE_POLICY_LABEL_RX = re.compile(r"\b(?:polic(?:y|ies)|terms(?:\s+(?:and|&)\s+conditions)?|conditions)\s*:", re.I)
# "... is cancelled by the College ..." (present tense + an agent): a standing rule, not a notice about this event
_NOTICE_BY_AGENT_RX = re.compile(r"\b(?:cancell?ed|postponed|called\s+off)\s+by\b", re.I)
# a sentence carrying refund wording (the rest of a bare status lead "Event cancelled - full refunds will be made")
_NOTICE_REFUND_RX = re.compile(r"\b(?:refund\w*|reimburs\w*|repaid|repay\w*|fees?\s+(?:will\s+be\s+|are\s+|is\s+)?"
                               r"(?:returned|refunded|credited)|money\s+back|credit\s+note)\b", re.I)
# a bare status LEAD (banner / heading only): "[this] [<event noun>] cancelled|postponed|called off [indefinitely]" then a
# separator and the rest of the sentence ("Cancelled: refunds will be processed automatically")
_NOTICE_STATUS_LEAD_RX = re.compile(r"^\W*(?:(?:this\s+)?" + _NOTICE_NOUN + r"\s+)?(?:cancell?ed|postponed|called\s+off)"
                                    r"(?:\s+indefinitely)?(?:\s*[:!.]\s*|\s*[-–—]\s*)(?P<rest>\S.*)$", re.I)
# a sentence that gives a (new) date: a digit or a month name (the second sentence of "This event has been postponed. It
# will now take place on 12 May 2027.")
_NOTICE_DATEISH_RX = re.compile(r"\b(?:\d{1,4}|jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|"
                                r"sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|spring|summer|autumn|winter|"
                                r"later\s+date|next\s+year)\b", re.I)
_NOTICE_YEAR_RX = re.compile(r"\b((?:19|20)\d\d)\b")
_NOTICE_PART_NOUNS = frozenset({"workshop", "webinar", "seminar", "masterclass", "master class", "course", "study day",
                                "training", "session", "bootcamp", "boot camp", "teaching day", "update day"})
_NOTICE_WHOLE_NOUN_RX = re.compile(r"\b(?:conference|congress|meeting|symposium|summit|forum|festival|expo|convention)\b", re.I)
_NOTICE_SENTENCE_MAX = 250
_NOTICE_MAX = 300
_CONTENT_BLOCK_TAGS = frozenset({"h1", "h2", "h3", "h4", "p", "strong", "b", "div", "section"})
_CONTENT_HEADING_TAGS = frozenset({"h1", "h2", "h3", "h4"})
_CONTENT_SKIP_TAGS = frozenset({"script", "style", "noscript", "template", "svg", "button", "select", "option", "textarea",
                                "form", "iframe"})
_CONTENT_CHROME_TAGS = frozenset({"nav", "header", "footer", "aside"})
_CONTENT_CHROME_CLASS_RX = re.compile(r"\b[\w-]*(?:nav|menu|breadcrumb|footer|sidebar|cookie|consent|gdpr|related|teaser|"
                                      r"newsletter|popup|modal)[\w-]*\b", re.I)
# grid-layout class tokens ("row", "col-md-8" ...) are not list rows: they wrap whole pages (Bootstrap / Foundation)
_GRID_TOKEN_RX = re.compile(r"^(?:row|rows|row-cols-\S+|no-gutters|g[xy]?-\d+|columns?|col(?:-\S+)?|grid|container(?:-\S+)?)$",
                            re.I)
_CONTENT_BLOCKS_MAX = 40
_CONTENT_BLOCK_CHARS = 600
CANCEL_NOTICE = "notice"
CANCEL_KEPT_LIVE_SESSIONS = "kept_live_sessions"


def _notice_text(text: str) -> str:
    """The stored form of a notice: trimmed, whitespace-collapsed, cut at 300 characters."""
    return re.sub(r"\s+", " ", str(text or "")).strip()[:_NOTICE_MAX]


def _notice_sentences(text: str) -> List[str]:
    """`text` split into sentences (after . ! ? ; followed by a space)."""
    return [s.strip() for s in re.split(r"(?<=[.!?;])\s+", text or "") if s and s.strip()]


def _still_on(sentence: str) -> bool:
    """The sentence says the event still runs (negated phrases - "will not go ahead" - removed first)."""
    return bool(_NOTICE_STILL_ON_RX.search(_NOTICE_NEGATED_RX.sub(" ", sentence or "")))


def _past_edition(sentence: str) -> bool:
    from datetime import date as _date
    if _NOTICE_PAST_RX.search(sentence or ""):
        return True
    return any(int(y) < _date.today().year for y in _NOTICE_YEAR_RX.findall(sentence or ""))


def _notice_match(sentence: str):
    """The grammar match of ONE whole-event notice sentence (the D3-T1 rules + the D3-FX refinements above), else None."""
    s = re.sub(r"\s+", " ", sentence or "").strip()
    if not s or len(s) > _NOTICE_SENTENCE_MAX:
        return None
    m = _NOTICE_SENTENCE_RX.match(s) or _NOTICE_NAMED_RX.match(s)      # D3-FX2: a named subject (see notice_sentence)
    if not m:
        return None
    if (_NOTICE_COND_RX.search(s) or _past_edition(s) or _NOTICE_PARTIAL_RX.search(s)
            or _NOTICE_POSTPONED_FROM_RX.search(s)):
        return None
    verb = re.sub(r"\s+", " ", (m.group("verb") or "").lower())
    if verb.startswith("will") and _NOTICE_FUTURE_COND_RX.search(s):
        return None
    if not _is_postponement(m, s) and _still_on(s):
        return None        # "cancelled and will now take place online" - still on (a postponement is never "still on")
    if (_NOTICE_POLICY_RX.search(s) or _NOTICE_POLICY_LABEL_RX.search(s)) and not _definite_whole_event(m, s):
        return None        # refund / policy wording in a generic, policy or conditional sentence
    return m


def _is_postponement(m, s: str) -> bool:
    """D3-FX: the matched sentence postpones / reschedules the whole event ("postponed to 12 May 2027", "postponed until
    March", "cancelled and rescheduled for May"): the stored date is wrong, so it is a notice."""
    return (m.group("status") or "").lower() == "postponed" or bool(_NOTICE_RESCHEDULED_RX.search(s))


def _definite_whole_event(m, s: str) -> bool:
    """D3-FX: refund / policy wording does not veto a DEFINITE statement about this one event: a singular subject, a
    has been | is | was (now) | had to be verb (or "will no longer take place"), no when / should / once, no policy label,
    no policy wording before the subject, and no "is cancelled by <someone>" (a habitual rule)."""
    if m.group("pl"):
        return False                                       # "the courses have been cancelled and fees refunded"
    verb = re.sub(r"\s+", " ", (m.group("verb") or "").lower())
    if verb.startswith("will"):
        return False                                       # "the course will be cancelled and fees refunded"
    if _NOTICE_FUTURE_COND_RX.search(s) or _NOTICE_POLICY_LABEL_RX.search(s):
        return False
    if _NOTICE_POLICY_RX.search(s[:m.start("subj")]):
        return False                                       # "Under our refund policy, the course is cancelled ..."
    if verb.startswith("is") and " now" not in verb and _NOTICE_BY_AGENT_RX.search(s):
        return False                                       # "the course is cancelled by the College and fees refunded"
    return True


def _status_lead_notice(sentence: str) -> bool:
    """D3-FX: a bare status LEAD followed by refund wording ("Event cancelled - full refunds will be made", "Cancelled:
    refunds will be processed automatically"). Counted only in a banner block or a heading (the caller's allow_bare). Never
    with a condition, a policy label, a partial scope, a past edition or still-on wording."""
    s = re.sub(r"\s+", " ", sentence or "").strip()
    if not s or len(s) > _NOTICE_SENTENCE_MAX:
        return False
    m = _NOTICE_STATUS_LEAD_RX.match(s)
    if not m or not _NOTICE_REFUND_RX.search(m.group("rest")):
        return False
    return not (_NOTICE_COND_RX.search(s) or _NOTICE_FUTURE_COND_RX.search(s) or _NOTICE_POLICY_LABEL_RX.search(s)
                or _NOTICE_PARTIAL_RX.search(s) or _past_edition(s) or _still_on(s))


def notice_sentence(sentence: str, page_heading: str = "") -> bool:
    """True when ONE sentence states the whole event is cancelled / postponed (the D3-T1 rules + D3-FX refinements above).
    `page_heading` = the page's title + first h1 (a "the workshop ..." sentence on a page whose heading names a conference
    is a sub-event)."""
    m = _notice_match(sentence)
    if not m:
        return False
    if m.groupdict().get("named") is not None:
        # D3-FX2 (H1) / D3-FX3 (NEW-M4): the named subject must be the page's own event, and a named past-tense statement
        # ("Sadly the Winter Meeting was cancelled.") is history, not a notice (Level 2)
        if re.sub(r"\s+", " ", (m.group("verb") or "").lower()).startswith("was"):
            return False
        named = m.group("named")
        if not _names_this_event(named, page_heading):
            return False
        return not _sub_event(_named_noun(named), "the", page_heading)
    noun = re.sub(r"\s+", " ", (m.group("noun") or "").lower())
    det = re.sub(r"\s+", " ", (m.group("det") or "").lower())
    return not _sub_event(noun, det, page_heading)


# D3-FX3 (NEW-M3 a): "this / that / our <noun>" is the page's own event unless the noun is a CLEAR sub-part of a bigger event
_NOTICE_CLEAR_SUB_NOUNS = frozenset({"workshop", "masterclass", "master class", "session"})


def _sub_event(noun: str, det: str, page_heading: str) -> bool:
    """True when "<det> <noun>" on a page whose title / h1 names a DIFFERENT whole event (conference, congress, meeting ...)
    is a part of that event, not the event itself:
      "the" (or a named subject): any part noun (workshop, webinar, masterclass, course, study day, session ...) - as since
            D3-T1;
      "this" / "that" / "our" / "this year's" (D3-FX3, NEW-M3 a): only a clear sub-part (workshop, masterclass, session):
            "This workshop has been cancelled" on "Annual Congress 2027" is a sub-event, "this course has been cancelled"
            on "Winter Meeting 2027" is the page's own event (a notice).
    A noun the title / h1 itself names is the page's own event ("Annual Congress 2027 - Imaging Workshop")."""
    if not noun or not page_heading or not _NOTICE_WHOLE_NOUN_RX.search(page_heading) or noun in page_heading.lower():
        return False
    parts = _NOTICE_PART_NOUNS if det in ("the", "") else _NOTICE_CLEAR_SUB_NOUNS
    return noun in parts


def _name_tokens(text: str) -> List[str]:
    t = re.sub(r"['’]s\b", "", (text or "").lower())
    return [w for w in re.split(r"[^a-z0-9]+", t) if w]


# D3-FX3 (NEW-M4): a named subject must END in one of these event nouns (a trailing year aside) - or be a 2+ word run of the
# page's own title / h1 - and must not name a sub-part of the event (a dinner, a day, a session, registration ...)
_NAMED_END_NOUNS = frozenset({"meeting", "conference", "congress", "course", "update", "symposium", "summit", "workshop",
                              "webinar", "day", "masterclass", "forum", "event"})
_NAMED_SUBPART_RX = re.compile(r"\b(?:dinner|gala|reception|registration|sessions?|social|socials|tour|tours|satellite|"
                               r"day\s+(?:\d+|one|two|three|four|five|1st|2nd|3rd|4th|5th))\b", re.I)
_YEARISH_RX = re.compile(r"(?:19|20)\d\d(?:/\d\d)?")


def _named_noun(named: str) -> str:
    """The event noun a named subject ends in (a trailing year aside), '' when none: "the BTS Winter Meeting 2027" ->
    "meeting"."""
    toks = [w for w in _name_tokens(named) if not _YEARISH_RX.fullmatch(w)]
    if len(toks) >= 2 and " ".join(toks[-2:]) in ("study day", "master class"):
        return " ".join(toks[-2:]).replace("master class", "masterclass")
    return toks[-1] if toks and toks[-1] in _NAMED_END_NOUNS else ""


def _names_this_event(named: str, heading: str) -> bool:
    """D3-FX2 (H1) / D3-FX3 (NEW-M4): a named subject is the page's own event when
      - EVERY word of it (stopwords aside) is LITERALLY in the page's <title> / first <h1> (D3-FX3: no acronym-by-initials
        matching any more - "The RCP Conference" on "Royal College of Pathologists ..." and "The UK Meeting" on "Urology
        Knowledge Meeting" collided; a named acronym must be written in the title / h1),
      - a year it names is one the heading names (when the heading names any),
      - it ENDS in an event noun (meeting, conference, congress, course, update, symposium, summit, workshop, webinar,
        (study) day, masterclass, forum, event; a trailing year aside) or is a run of 2+ words of the title / h1 itself,
      - and it names no sub-part (dinner, gala, reception, day N, registration, session(s), social, tour, satellite).
    At least one non-year word is needed."""
    if not named or not heading:
        return False
    if _NAMED_SUBPART_RX.search(named):
        return False
    toks = [w for w in _name_tokens(named) if w not in _NAME_STOP]
    head = _name_tokens(heading)
    hs = set(head)
    years = [w for w in toks if re.fullmatch(r"(?:19|20)\d\d", w)]
    words = [w for w in toks if w not in years]
    if not words:
        return False
    if any(w not in hs for w in words):
        return False
    head_years = {w for w in hs if re.fullmatch(r"(?:19|20)\d\d", w)}
    if years and head_years and any(y not in head_years for y in years):
        return False
    if _named_noun(named):
        return True
    run = [w for w in _name_tokens(named)]
    while run and run[0] in _NAME_STOP:
        run = run[1:]
    return len(run) >= 2 and f" {' '.join(run)} " in f" {' '.join(head)} "


def _block_notice(text: str, *, allow_bare: bool, page_heading: str = "") -> Optional[str]:
    """The notice a block's text carries, else None. A bare status word counts only as the WHOLE text of a banner block or
    heading (`allow_bare`); every other notice is a single whole-event sentence, unless another sentence of the same block
    says the event (still) goes ahead."""
    t = re.sub(r"\s+([.,;:!?])", r"\1", re.sub(r"\s+", " ", text or "")).strip()   # text nodes joined with spaces
    if not t:
        return None
    if allow_bare and len(t) <= 60 and _NOTICE_BARE_RX.match(t):
        return _notice_text(t)
    if allow_bare and len(t) <= 60:
        nb = _NOTICE_NAMED_BARE_RX.match(t)            # D3-FX2 (H1): "Winter Meeting cancelled" on the Winter Meeting page
        if nb and _names_this_event(nb.group("named"), page_heading):
            return _notice_text(t)
    sentences = _notice_sentences(t)
    hits = [s for s in sentences if notice_sentence(s, page_heading) or (allow_bare and _status_lead_notice(s))]
    if not hits:
        return None
    m = _notice_match(hits[0])
    postponed = bool(m) and _is_postponement(m, re.sub(r"\s+", " ", hits[0]).strip())
    if any(_still_on(s) and not (postponed and _NOTICE_DATEISH_RX.search(s)) for s in sentences if s not in hits):
        return None        # "The workshop has been cancelled. The conference will go ahead as planned."
    return _notice_text(hits[0])


def _scan_content_blocks(html: str) -> List[tuple]:
    """[(tag, text, lead)] of the page's main content blocks - see _scan_page."""
    return _scan_page(html)[2]


_BOLD_REST_RX = re.compile(r"^[-–—:!.]\s*(?P<r>.*)$")
# D3-FX3 (NEW-H1): words of a calendar / status LEGEND ("<strong>Cancelled</strong> - courses with a line through them",
# "<strong>Postponed</strong>: dates marked in orange have moved", "<b>CANCELLED</b> | FULL | AVAILABLE")
_BOLD_LEGEND_RX = re.compile(r"\b(?:dates?|sessions?|courses?|marked|mark|shown|shows?|colou?r(?:ed|s)?|red|orange|amber|"
                             r"green|gr[ae]y|blue|yellow|purple|pink|black|line\s+through|lined\s+through|strike\w*|"
                             r"struck|crossed|key|legend|will\s+not\s+run|fully\s+booked|sold\s+out|waiting\s+list)\b|[|=]",
                             re.I)


def _bold_lead_notice(text: str, lead: Optional[str], page_heading: str = "", sessions: bool = False) -> Optional[str]:
    """D3-FX2 (H1): a bare status as the WHOLE text of a strong / b that opens its own paragraph - "<p><strong>CANCELLED
    </strong></p>", "<p><b>CANCELLED</b> - see below</p>". The rest of the paragraph (after a separator) must be short (<= 120
    characters) and carry no second status, no date / number, no condition, policy label, partial scope, past edition or
    still-on wording. A bold word inside a sentence ("<b>Cancelled</b> sessions are refunded") never counts.
    D3-FX3 (NEW-H1): never a LEGEND - a rest with "|" / "=" or a legend word (date(s), session(s), course(s), marked, shown,
    a colour, line through, key, will not run, fully booked ...) - and never on a page that lists dated session rows
    or a marked course hub (`sessions`): there a bold status labels the calendar, not the page's event."""
    if not lead or sessions:
        return None
    clean = lambda x: re.sub(r"\s+([.,;:!?])", r"\1", re.sub(r"\s+", " ", x or "")).strip()  # noqa: E731
    b, t = clean(lead), clean(text)
    if not b or len(b) > 60 or not t.startswith(b):
        return None
    named = _NOTICE_NAMED_BARE_RX.match(b)
    if not (_NOTICE_BARE_RX.match(b) or (named and _names_this_event(named.group("named"), page_heading))):
        return None
    rest = t[len(b):].strip()
    if rest:
        if _BOLD_LEGEND_RX.search(rest):
            return None
        m = _BOLD_REST_RX.match(rest)
        r = m.group("r") if m else None
        if (r is None or len(r) > 120 or re.search(r"\d", r) or _CANCELLED_RX.search(r)
                or re.search(r"\b(?:postponed|called\s+off)\b", r, re.I) or _NOTICE_COND_RX.search(r)
                or _NOTICE_FUTURE_COND_RX.search(r) or _NOTICE_POLICY_LABEL_RX.search(r) or _NOTICE_PARTIAL_RX.search(r)
                or _past_edition(r) or _still_on(r)):
            return None
    return _notice_text(t)


def _title_and_h1(html: str) -> List[str]:
    import html as _html

    def _txt(frag):
        return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", frag))).strip()
    texts = []
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
    if m:
        texts.append(_txt(m.group(1)))
    m = re.search(r"<h1\b[^>]*>(.*?)</h1>", html, re.I | re.S)
    if m:
        texts.append(_txt(m.group(1)))
    return texts


def find_cancel_notice(html: Optional[str], banners: Optional[List[str]] = None, scan: Optional[tuple] = None,
                       hub: bool = False) -> Optional[str]:
    """The page's first cancellation NOTICE (the sentence as found, <= 300 chars), else None: the status banners (first 20),
    then the main content blocks (first 40), then a plain "postponed" in the <title> / first <h1>. `hub` = the nightly
    read's course-hub flag (D3-FX3: a bold status lead never counts on a hub or a page listing dated session rows). Never
    raises."""
    if not html or not isinstance(html, str):
        return None
    try:
        heads = _title_and_h1(html)
        heading = " ".join(heads)
        if scan is None:
            scan = _scan_page(html)
        if banners is None:
            banners = scan[0]
        for t in banners[:20]:
            n = _block_notice(t, allow_bare=True, page_heading=heading)
            if n:
                return n
        sessions = bool(hub) or _has_live_session_rows(scan[1])
        for tag, t, lead in scan[2]:
            n = (_bold_lead_notice(t, lead, heading, sessions=sessions)
                 or _block_notice(t, allow_bare=tag in _CONTENT_HEADING_TAGS, page_heading=heading))
            if n:
                return n
        for t in heads:
            # D3-T1: "postponed" (not "indefinitely") in the title / h1 is no cancelled heading - a notice only
            # D3-FX: a postponement to a written new date ("postponed to May 2027") is a notice too
            if (len(t) <= 300 and re.search(r"\bpostponed\b", t, re.I) and not _NOTICE_COND_RX.search(t)
                    and not _NOTICE_FUTURE_COND_RX.search(t) and not _past_edition(t)
                    and not _NOTICE_POSTPONED_FROM_RX.search(t)):          # D3-FX2 (M2)
                return _notice_text(t)
    except Exception:  # noqa: BLE001
        return None
    return None


def cancel_reading(html: Optional[str], hub: bool = False) -> tuple:
    """D3-T1 (owner 2026-12-13): (verdict, sentence).

    verdict 'cancelled' (the caller archives: PageGone) ONLY when the page's <title> or first <h1> says the event is cancelled
    (_CANCELLED_RX, not negated) - except a COURSE HUB the extractor marks (`hub`: ALWAYS_REDETAIL / SOURCE_TYPE 'course_hub')
    that still lists an upcoming session: CANCEL_KEPT_LIVE_SESSIONS (kept + flagged, owner 2026-12-12). A page-detected
    "hub" (dated rows only) is not one: a cancelled heading archives it (OB-R1 B1: sidebars / programme tables).
    verdict CANCEL_NOTICE when a status banner or a body sentence states the whole event is cancelled / postponed
    (find_cancel_notice): the row is KEPT live and flagged, never archived, whatever the wording. None otherwise.
    `sentence` = the heading or notice text (trimmed, whitespace-collapsed, <= 300 chars), None with verdict None."""
    if not html or not isinstance(html, str):
        return None, None
    try:
        heads = _title_and_h1(html)
    except Exception:  # noqa: BLE001
        return None, None
    heading = next((t for t in heads if len(t) <= 300 and _CANCELLED_RX.search(t) and not _CANCEL_NEGATED_RX.search(t)), None)
    try:
        scan = _scan_page(html)
    except Exception:  # noqa: BLE001
        scan = ([], [], [])
    banners, rows = scan[0], scan[1]
    if heading:
        if hub and _has_live_session_rows(rows):
            return CANCEL_KEPT_LIVE_SESSIONS, _notice_text(heading)
        return "cancelled", _notice_text(heading)
    notice = find_cancel_notice(html, banners, scan=scan, hub=hub)
    if notice:
        return CANCEL_NOTICE, notice
    return None, None


def cancel_verdict(html: Optional[str], hub: bool = False) -> Optional[str]:
    """None, 'cancelled' (a cancelled <title> / first <h1>: archived), CANCEL_KEPT_LIVE_SESSIONS (a marked course hub with a
    cancelled heading that still lists an upcoming session: kept + flagged) or CANCEL_NOTICE (a banner / body notice: kept
    + flagged, never archived). See cancel_reading."""
    return cancel_reading(html, hub=hub)[0]


def extractor_is_hub(extractor) -> bool:
    """A COURSE HUB source (cancel_reading's `hub`): the extractor (class or instance) sets ALWAYS_REDETAIL or SOURCE_TYPE
    'course_hub'. The nightly read and the restore tool both decide it here."""
    return (getattr(extractor, "ALWAYS_REDETAIL", False) is True
            or getattr(extractor, "SOURCE_TYPE", None) == "course_hub")


def source_is_hub(source_id) -> bool:
    """extractor_is_hub for a source id's registered extractor (False when none / not constructible)."""
    try:
        from extractors import get_extractor
        return extractor_is_hub(get_extractor({"id": int(source_id), "source_name": ""}))
    except Exception:  # noqa: BLE001
        return False


def page_cancelled(html: Optional[str], hub: bool = False) -> bool:
    """True when cancel_verdict says 'cancelled' (the title / first h1 says the whole event is cancelled and, for a marked
    course hub, no upcoming session remains listed)."""
    return cancel_verdict(html, hub=hub) == "cancelled"


class _LeaveGuard:
    """N4: take one snapshot of the event's OWN page just before an extractor first navigates away from it.

    Extractors such as ESMO wait ~8 s and scroll the own page (so it is rendered) and then navigate the shared browser to
    /registration; the load-event snapshot taken before the extractor runs may be an unrendered shell that churns between
    runs, and the post-extractor snapshot is of the sub-page. While installed, the navigation entry points the extractors
    use - `browser.navigate` and the Playwright page's `goto` (instance attributes: sync Page has no __slots__) - snapshot
    `content()` + `url` first when the browser is still on the own page and the target is another page. Only the first
    snapshot is kept. Never raises into the scrape; restore() puts the originals back (also on an exception)."""

    _MISSING = object()

    def __init__(self, browser, own_urls):
        self.browser = browser
        self.own_urls = [u for u in own_urls if u]
        self.html: Optional[str] = None
        self.url: Optional[str] = None
        self._patched: list = []                     # (obj, name, previous instance value or _MISSING)

    def install(self) -> None:
        try:
            page = getattr(self.browser, "page", None)
            for obj, name in ((self.browser, "navigate"), (page, "goto")):
                if obj is None or not callable(getattr(obj, name, None)):
                    continue
                prev = obj.__dict__.get(name, self._MISSING) if hasattr(obj, "__dict__") else self._MISSING
                orig = getattr(obj, name)
                setattr(obj, name, self._wrap(orig))
                self._patched.append((obj, name, prev))
        except Exception as e:  # noqa: BLE001
            logger.debug(f"  leave-guard install skipped: {e}")

    def restore(self) -> None:
        for obj, name, prev in reversed(self._patched):
            try:
                if prev is self._MISSING:
                    delattr(obj, name)
                else:
                    setattr(obj, name, prev)
            except Exception as e:  # noqa: BLE001
                logger.debug(f"  leave-guard restore skipped: {e}")
        self._patched = []

    def _is_own(self, url) -> bool:
        return any(_same_page(url, u) for u in self.own_urls)

    def _snapshot_before_leaving(self, target) -> None:
        if self.html is not None:
            return
        try:
            if isinstance(target, str) and self._is_own(target):
                return                               # a reload of the own page is not leaving it
            page = self.browser.page
            html, url = page.content(), page.url
            if isinstance(html, str) and html.strip() and self._is_own(url):
                self.html, self.url = html, url
        except Exception as e:  # noqa: BLE001
            logger.debug(f"  leave snapshot skipped: {e}")

    def _wrap(self, orig):
        def wrapper(*args, **kwargs):
            target = args[0] if args else kwargs.get("url")
            self._snapshot_before_leaving(target)
            return orig(*args, **kwargs)
        return wrapper


def _first_not_none(*vals):
    """First argument that is not None (False/0/'' count as real values)."""
    for v in vals:
        if v is not None:
            return v
    return None


def _is_junk_title(title: Optional[str]) -> bool:
    """True when the listing-card title is an empty-state / loading / error
    message that slipped in because a JS-rendered listing rendered its
    not-found view at the moment of harvest. These are NEVER real event
    titles and should never reach `conferences.conference_name`."""
    if not title:
        return True
    t = title.strip()
    return bool(_JUNK_TITLE_RE.match(t))


def _is_flagship_from_title(title: Optional[str]) -> bool:
    """Detect international/national flagship conferences from the title.

    Used as the merge-layer default. Per-source extractors can force-set
    is_flagship=True (RCEM source 8, RCOG source 10) when the source IS
    the flagship event and don't need to round-trip through this regex.

    Also used against the description as a secondary check — many
    flagships use a tagline as their title (e.g. "Defining the future
    of general practice…") but then say "RCGP Annual Conference" inside
    the description body.
    """
    if not title:
        return False
    return bool(_FLAGSHIP_TITLE_RE.search(title))


# Dedicated subsites for known flagship events. The detail URL is the
# most reliable signal when the visible title is a marketing tagline.
_FLAGSHIP_URL_HOSTS = (
    "rcgpac.org.uk",      # RCGP Annual Conference subsite
    "rcem-events.uk",     # RCEM conference registration domain (annual conf etc.)
)


def _is_flagship_from_url(url: Optional[str]) -> bool:
    if not url:
        return False
    u = url.lower()
    return any(host in u for host in _FLAGSHIP_URL_HOSTS)


def _shell_key(u) -> str:
    return (u or "").split("#")[0].split("?")[0].rstrip("/")


def shared_page_info(shells, url: str):
    """(shared, same_url_titles): a row's page is SHARED when its booking url carries a
    #fragment, or the same url (fragment and query stripped) is the booking url of >= 2
    shells of the source. Shared rows get NO scrape-time discovery (FV4)."""
    try:
        k = _shell_key(url)
        same = [x for x in (shells or []) if _shell_key(x.get("booking_url")) == k]
        shared = ("#" in (url or "").rstrip("#")) or len(same) >= 2
        return shared, [x.get("title") for x in same if x.get("title")]
    except Exception:
        return False, []


# Extractor keys that pass through the shell/detail merge untouched: public columns (schedule_type,
# country) and the private `_` hints scraper.py pops (it also discards `_invitation_only`).
_FORWARDED_DETAIL_KEYS = (
    "schedule_type", "country",
    "_centres", "_centres_complete",
    "_specialty_authoritative", "_location_authoritative",
    "_invitation_only", "_sessions_confirmed_empty", "_walk_incomplete",
    "_organiser_not_from_page",   # popped by the organiser hook below (never reaches a write)
    "organiser_name",     # Brief F: the real organiser an extractor read (a plain column; database.py writes it when non-NULL)
    "venue_address",      # VP2: an extractor that hands over a pre-split venue keeps its address (database.py: column permitting)
)


# Brief F: shape header signatures an extractor may report (measured for every source; popped by scraper.py).
_SHAPE_DETAIL_KEYS = ("_header_signatures",)
# Brief F, data-contract sources only: extractor-supplied evidence texts (organiser_name travels for every source).
_CONTRACT_DETAIL_KEYS = ("_evidence_texts",)


def _forwarded_detail_keys(detail: Dict[str, Any], contract: bool = False) -> Dict[str, Any]:
    keys = _FORWARDED_DETAIL_KEYS + _SHAPE_DETAIL_KEYS + (_CONTRACT_DETAIL_KEYS if contract else ())
    return {k: detail[k] for k in keys if k in detail}


class AIBudget:
    """Per-source cap on LLM calls during detail extraction (Brief F1 "AI budget"; data-contract sources only).

    scraper.py processes the source's rows in queue order (new -> near-term -> rest), so the first rows get the
    calls. Once `limit` calls are spent every further call is refused (the extractor sees the same None as a
    failed call and falls back to its heuristics). Row counters: `rows_due` (asked for >= 1 call), `rows_done`
    (every call served), `rows_deferred` (>= 1 call refused)."""

    def __init__(self, limit: Optional[int]):
        self.limit = limit
        self.calls = 0
        self.refused = 0
        self.rows_due = self.rows_done = self.rows_deferred = 0
        self._row: Optional[Dict[str, int]] = None

    def start_row(self) -> None:
        self._row = {"asked": 0, "refused": 0}

    def request(self) -> bool:
        if self._row is not None:
            self._row["asked"] += 1
        if self.limit is not None and self.calls >= self.limit:
            self.refused += 1
            if self._row is not None:
                self._row["refused"] += 1
            return False
        self.calls += 1
        return True

    def end_row(self) -> bool:
        """Close the row's tally. True when at least one of its calls was refused (AI deferred)."""
        r, self._row = self._row, None
        if not r or not r["asked"]:
            return False
        self.rows_due += 1
        if r["refused"]:
            self.rows_deferred += 1
            return True
        self.rows_done += 1
        return False

    def stats(self) -> Dict[str, int]:
        return {"ai_due": self.rows_due, "ai_done": self.rows_done, "ai_deferred": self.rows_deferred,
                "ai_calls": self.calls, "ai_calls_refused": self.refused, "ai_limit": self.limit}


def _main_content_text(html: Optional[str]) -> str:
    """The page's main content (menus, banners, related-event blocks stripped) for the specialty v2 body."""
    if not html:
        return ""
    try:
        from description_pages import clean_page_text
        return clean_page_text(html) or ""
    except Exception as e:  # noqa: BLE001
        logger.debug(f"  main-content text skipped: {e}")
        return ""


class AgentLoop:
    """
    The agentic loop that uses an LLM to navigate websites and extract conference data.
    
    At each step, the LLM receives the current page content and decides:
    - 'navigate': Go to a different URL
    - 'extract': Extract conference data from current page
    - 'done': Task complete
    """
    
    def __init__(self, source: Dict[str, Any]):
        self.source = source
        # Kimi K2 Instruct via NVIDIA's OpenAI-compatible API.
        # max_retries=5 lets the client auto-retry 429s with exponential backoff
        # — addresses the rate-limit failures we saw in the multi-source test.
        # timeout=90s: NVIDIA's gateway only returns its own 504 after ~300s, so
        # without an explicit client timeout a hung request burns ~5 min before we
        # even retry. Failing fast at 90s lets the retry hit a (possibly healthier)
        # backend node sooner. max_retries=5 still covers transient 429s/504s.
        self.client = OpenAI(
            api_key=KIMI_API_KEY,
            base_url=KIMI_BASE_URL,
            max_retries=5,
            timeout=90.0,
        )
        self.browser = BrowserController()
        self.step_count = 0
        self.extracted_data: List[Dict[str, Any]] = []
        self.history: List[str] = []  # Tracks actions taken so far
        # Per-source detail-page extractor (RSMExtractor for source_id=3, etc.).
        # Defaults to FallbackExtractor (LLM-only) for sources without a registered file.
        self.extractor = get_extractor(source)
        # Brief F: data-contract switch for this source (env DATA_CONTRACT_SOURCES), read once per run.
        self.contract = data_contract.contract_on(source.get("id")) if isinstance(source, dict) else False
        # Brief F1 AI budget (set by scraper.py for data-contract sources; None = no cap, today's behaviour).
        self.ai_budget: Optional[AIBudget] = None

    # ------------------------------------------------------------------ #
    # Phase A — listing walk (no LLM, no detail navigation)
    # ------------------------------------------------------------------ #
    def list_shells(self) -> List[Dict[str, Any]]:
        """
        Walk the listing page(s) for this source and return event-card shells.

        Uses pagination config from scraper_sources (pagination_type,
        pagination_template, max_pages_hint). Returns shells with
        title/booking_url/is_sold_out/start_date/start_time/location_hint/
        description_hint/page_index. Deterministic — no LLM calls here.

        Caller is responsible for launching/closing the browser before/after.
        """
        # Per-source extractors may bypass the DOM walker when they have a
        # more reliable listing (e.g. sitemap.xml for course catalogues).
        # We expose the existing browser to overrides that need JS-rendered
        # pages (e.g. RCR's Salesforce portal) so they don't have to start
        # a second sync_playwright instance, which would conflict with the
        # one already running in self.browser.
        try:
            self.extractor.browser = self.browser  # type: ignore[attr-defined]
            override = self.extractor.list_shells_override()
        except Exception as e:
            logger.warning(f"Extractor.list_shells_override failed: {e}")
            override = None

        if override is not None:
            logger.info(f"Listing phase: {len(override)} shells from extractor override")
            return override

        try:
            shells = self.browser.get_event_cards_paginated(self.source)
        except Exception as e:
            logger.warning(f"DOM card extraction failed: {e}")
            return []
        logger.info(f"Listing phase: {len(shells)} cards extracted across all pages")
        return shells

    # ------------------------------------------------------------------ #
    # Phase B — detail enrichment for a SINGLE shell
    # ------------------------------------------------------------------ #
    def extract_detail_for_shell(self, shell: Dict[str, Any]) -> Dict[str, Any]:
        """
        Navigate to one event's detail URL and run the per-source extractor.
        Returns a fully merged conference dict ready for validation + upsert.

        Caller is responsible for browser lifecycle.
        """
        title_short = (shell.get("title") or "")[:60]
        booking_url = shell.get("booking_url")
        if not booking_url:
            logger.warning(f"  No booking_url for '{title_short}' — using listing data only")
            return self._merge_shell_only(shell)
        # Brief F wave-1 fix 1: an extractor that builds its detail entirely from an API feed (Advance HE) sets
        # DETAIL_NAVIGATION False: the browser is never pointed at the event's own page (which may sit behind a
        # challenge), the contract corpus is the extractor's `_evidence_texts` only, and nothing below reads the
        # browser's held page (it still holds whatever an earlier event left there). Default True = unchanged.
        navigates = getattr(self.extractor, "DETAIL_NAVIGATION", True) is not False
        # Fix wave 3 (C2): data-contract sources capture every page the extractor fetches itself (shared fetchers +
        # extractor helpers call evidence.record_page) so the contract can judge its values against those pages.
        import evidence as _ev
        from contextlib import nullcontext
        capture_cm = _ev.capture_pages() if getattr(self, "contract", False) else nullcontext([])
        captured = capture_cm.__enter__()
        hub_cancel_kept = None
        cancel_notice = None       # D3-T1: None = the own page was not read here; "" = read, no notice; text = the notice
        try:
            from extractors import http_fetch as _hf
            unreach0 = len(_hf.unreachable_answers)
            if navigates:
                self.browser.navigate(booking_url)
                if getattr(self, "contract", False) and getattr(self.browser, "last_status", None) in (404, 410):
                    # RD3b: the owner's archive rule needs to know the event's own page is GONE (HTTP 404/410) or says
                    # the event is cancelled. Timeouts / challenges are ordinary failures (row kept + flagged).
                    raise PageGone(f"HTTP {self.browser.last_status}")
                why = unreachable_read(self.browser, booking_url)
                if why:
                    # OB-T1: a 5xx / a redirect to the site's error page - every source: nothing is read off that page
                    raise PageUnreachable(why)
                # Let a client-side page draw before it is snapshotted (bounded, adaptive: ~1 s for a page that is
                # already complete). The snapshot is the description reader's source text.
                try:
                    from description_pages import wait_for_content
                    wait_for_content(self.browser.page)
                except Exception as e:  # noqa: BLE001
                    logger.debug(f"  content wait skipped: {e}")
                # Snapshot the event's OWN page right after navigating, BEFORE the extractor runs: several extractors
                # (ESMO, RCOG, RCR, RCEM, SAM, SITC ...) walk the shared browser to registration / venue / abstract
                # sub-pages and never come back (FV-B H1).
                pre_html, pre_url = self._held_page()
                if pre_html:
                    # D3-T1 (owner 2026-12-13): only a cancelled <title> / first <h1> archives (contract sources: PageGone);
                    # a banner / body notice keeps the row live and sets its cancel_notice (every source, contract on or off)
                    hub = extractor_is_hub(self.extractor)
                    verdict, sentence = cancel_reading(pre_html, hub=hub)
                    if verdict == "cancelled" and getattr(self, "contract", False):
                        raise PageGone("page title / heading says the event is cancelled")
                    if verdict == CANCEL_KEPT_LIVE_SESSIONS:
                        # OB-T1 C: a course hub is never archived while an upcoming session is still listed on its page
                        hub_cancel_kept = "page shows a cancelled notice but still lists upcoming sessions; hub kept"
                        logger.warning(f"  {title_short}: {hub_cancel_kept} ({booking_url})")
                    # a contract-off source never archived on its page's wording: its cancelled heading is a notice too
                    cancel_notice = sentence if verdict is not None and sentence else ""
                    if verdict == CANCEL_NOTICE:
                        logger.warning(f"  {title_short}: cancellation notice on the own page, row kept live "
                                       f"({sentence!r}; {booking_url})")
                guard = _LeaveGuard(self.browser, (booking_url, pre_url))
                guard.install()
                try:
                    detail = self.extractor.extract_detail(
                        page=self.browser.page,
                        shell=shell,
                        llm_call=self._llm_call,
                    )
                finally:
                    guard.restore()
                # scraper.py hands this page to description_scrape (stored main text + fingerprint). Popped there
                # before validation. The post-extractor snapshot is used only when the browser is still on the event's
                # own page (booking URL, or the URL it landed on after navigating); otherwise the pre-extractor one.
                page_html, page_url = self._own_page_after(booking_url, pre_html, pre_url, (guard.html, guard.url))
            else:
                detail = self.extractor.extract_detail(
                    page=getattr(self.browser, "page", None),
                    shell=shell,
                    llm_call=self._llm_call,
                )
                page_html = page_url = None
                why = _hf.unreachable_seen(booking_url, since=unreach0)
                if why:
                    # OB-T1: an API-fed / self-fetching extractor's read of the event's own URL was a server error
                    raise PageUnreachable(why)
            merged = self._merge_shell_and_detail(shell, detail)
            if hub_cancel_kept:
                merged["_hub_cancel_kept"] = hub_cancel_kept
            if cancel_notice is not None:
                merged["_cancel_notice"] = cancel_notice
            if page_html:
                merged["_page_html"], merged["_page_url"] = page_html, page_url
            if getattr(self, "contract", False):
                self._contract_soft_fields(merged, detail, page_html)
            # `_evidence`: keys whose value is backed by the page (extractor-declared) or by
            # the listing card (shell); `_evidence_aware`: the extractor reports evidence at
            # all (ESMO). Both popped by scraper.py.
            merged["_evidence"] = sorted(set(merged.get("_evidence") or []) | set(detail.get("_evidence") or []))
            merged["_evidence_aware"] = "_evidence" in detail
            if navigates:
                self._drop_nav_venue(merged)
                self._complete_venue(merged, detail, page_html, page_url or booking_url)
            if getattr(self, "contract", False):
                # FW8 (V5 HIGH-1): contract sources record the page each tier was READ on, never the booking URL for all
                self._stamp_tier_pages(merged, booking_url, page_html, page_url, captured)
            else:
                self._stamp_own_page_tiers(merged, booking_url)
            self._stamp_own_page_fields(merged, booking_url)
            if navigates:      # both read the browser's held page: nothing of this event when it was never loaded
                self._ensure_submission_info(merged, booking_url)
                owned = self._pricing_map_mode() == "on"
                try:   # merge (18 Dec 2026): with the reader as fall-back, the sub-page follower may still fill its fees
                    import pricing_switch
                    if owned and pricing_switch.pricing_fallback_on((getattr(self, "source", None) or {}).get("id")):
                        owned = False
                except Exception:  # noqa: BLE001
                    pass
                if owned:
                    merged["_pricing_map_owned"] = True     # discovery leaves fees to the pricing step
                self._discover_missing(merged, booking_url)
                merged.pop("_pricing_map_owned", None)
                self._apply_pricing_map(merged, booking_url, page_html, page_url, captured)
            if captured:       # contract sources only (popped by scraper.py; classified there by page identity)
                merged["_captured_pages"] = list(captured)
            return merged
        except Exception as e:
            logger.warning(f"  Detail extraction failed for '{title_short}': {e}")
            merged = self._merge_shell_only(shell)
            if isinstance(e, LayoutUnknown):
                # Brief F6: a parser met a layout it does not know; scraper.py counts it (shape) and keeps the row
                merged["_layout_unknown"] = str(e)[:200] or "layout unknown"
            if getattr(e, "error_page", False) is True:
                # the page itself is a "not found" template (RCSEd): scraper.py inserts nothing for it
                merged["_detail_error_page"] = True
            if getattr(e, "unreachable", False) is True:
                # OB-T1: a server error - scraper.py keeps the stored row whole (no proposals) and inserts nothing new
                merged["_detail_unreachable"] = str(e)[:300] or "unreachable"
            return merged
        finally:
            capture_cm.__exit__(None, None, None)

    def _contract_soft_fields(self, merged: Dict[str, Any], detail: Dict[str, Any], page_html: Optional[str]) -> None:
        """Data-contract sources only (Brief F, item 10). Specialty v2 on the title + the page's MAIN content
        (never menus / related blocks), but ONLY for an extractor class that opts in (`SPECIALTY_V2 = True`) AND
        returned no specialty of its own: extractors decide v2 themselves through `classify_specialty_for_source` /
        `specialty_or_default`, so a fixed-label society (BTOG / ESMO / AACR / SAM) keeps its label (the 2026-12-08
        dry run flipped BTOG 1628 Oncology -> General Practice here). `_specialty_authoritative` is still honoured.
        organiser_name: the extractor's own key wins; else extractors.organiser.find_organiser when that module
        exists. Never raises."""
        try:
            opted_in = getattr(getattr(self, "extractor", None), "SPECIALTY_V2", False) is True
            if opted_in and not merged.get("specialty") and not merged.get("_specialty_authoritative"):
                from extractors.specialty_classifier import classify_specialty
                v2 = classify_specialty(merged.get("conference_name"), _main_content_text(page_html), v2=True)
                if v2:
                    logger.info(f"  specialty v2: None -> {v2!r}")
                    merged["specialty"] = v2
                    merged["_specialty_v2"] = True     # deterministic: kept even when the AI budget is spent
        except Exception as e:  # noqa: BLE001
            logger.warning(f"  specialty v2 skipped: {e}")
        try:
            # `_organiser_not_from_page`: the extractor's "own page" is shared by many events (SCCM's one calendar
            # page), so its first "Hosted by" belongs to one event only. The extractor read the event's own entry.
            from_page = not merged.pop("_organiser_not_from_page", False)
            if from_page and not merged.get("organiser_name") and _find_organiser is not None and page_html:
                name = _find_organiser(page_html, merged)
                if name:
                    merged["organiser_name"] = name
        except Exception as e:  # noqa: BLE001
            logger.warning(f"  organiser hook skipped: {e}")

    def _own_page_after(self, booking_url, pre_html, pre_url, left=(None, None)):
        """(html, url) of the event's own page after the extractor ran: the fresh snapshot while the browser is still
        on the booking URL (or where navigating to it landed); else the snapshot taken just before the extractor first
        navigated away (the rendered, scrolled own page, N4); else the snapshot taken before the extractor."""
        post_html, post_url = self._held_page()
        if post_html and (_same_page(post_url, booking_url) or _same_page(post_url, pre_url)):
            return post_html, post_url
        if left and left[0]:
            return left[0], left[1]
        return pre_html, pre_url

    def _held_page(self):
        """(html, url) of the page the browser holds right now, (None, None) on any failure. Read-only."""
        try:
            page = self.browser.page
            html, url = page.content(), page.url
            return (html, url) if isinstance(html, str) and html.strip() else (None, None)
        except Exception as e:
            logger.debug(f"  held-page capture skipped: {e}")
            return None, None

    @staticmethod
    def _nav_anchor_texts(html: str) -> set:
        """Lower-cased visible text of every link that sits in site chrome (a nav/header/footer
        element, or an <li> whose class names a menu)."""
        from html.parser import HTMLParser

        out: set = set()

        class _P(HTMLParser):          # linear stdlib parse, no backtracking
            def __init__(self):
                super().__init__(convert_charrefs=True)
                self.stack: List[bool] = []   # per open element: does it open a chrome scope?
                self.chrome = 0
                self.in_a = False
                self.buf: List[str] = []

            def handle_starttag(self, tag, attrs):
                if tag in ("br", "img", "input", "meta", "link", "hr"):
                    return
                cls = dict(attrs).get("class") or ""
                opens = tag in ("nav", "header", "footer") or (tag == "li" and "menu" in cls)
                self.stack.append(opens)
                self.chrome += opens
                if tag == "a" and self.chrome:
                    self.in_a, self.buf = True, []

            def handle_endtag(self, tag):
                if tag == "a" and self.in_a:
                    t = re.sub(r"\s+", " ", " ".join(self.buf)).strip().lower()
                    if t:
                        out.add(t)
                    self.in_a = False
                if self.stack:
                    self.chrome -= self.stack.pop()

            def handle_data(self, data):
                if self.in_a:
                    self.buf.append(data)

        try:
            _P().feed((html or "")[:500_000])
        except Exception:
            pass
        return out
        def _menu(li):
            return any("menu" in c for c in (li.get("class") or []))
        blocks = soup.find_all(["nav", "header", "footer"]) + [li for li in soup.find_all("li") if _menu(li)]
        for blk in blocks:
            for a in blk.find_all("a"):
                t = re.sub(r"\s+", " ", a.get_text(" ")).strip().lower()
                if t:
                    out.add(t)
        return out

    def _drop_nav_venue(self, merged: Dict[str, Any]) -> None:
        """Fail-closed guard on the extractor's venue: a venue_name that is exactly the text of a
        navigation/menu link and has no venue word ("Wellbeing", a site menu item that follows the
        "Venue" menu entry) is a scraped menu label, not a place. Dropped (city kept). Never raises."""
        try:
            v = merged.get("venue_name")
            if not v:
                return
            from extractors.tribe_events import _VENUE_WORD_RE
            if _VENUE_WORD_RE.search(v):
                return
            html = self.browser.page.content()
            if re.sub(r"\s+", " ", v).strip().lower() in self._nav_anchor_texts(html):
                logger.warning(f"  venue_name {v!r} is a navigation link, not a venue - dropped")
                merged["venue_name"] = None
        except Exception as e:
            logger.debug(f"  nav-venue guard skipped: {e}")

    def _complete_venue(self, merged: Dict[str, Any], detail: Dict[str, Any], page_html: Optional[str],
                        page_url: Optional[str]) -> None:
        """VP2 item 1 (owner 2026-12-11, "Venue - full and clear"): the ONE shared venue reader. The event's own page is read
        for its whole venue - schema.org Event.location first, else the labelled venue line kept whole - and the extractor's
        venue is completed from it only where it is empty, only a town, or a fragment of the page's venue (location.merge_venue:
        BSSH #4028 "..., 55 Portland St, Greater" -> the hotel + its full address; ESP #2172 "Sq. de Meeus 18" -> the
        Headquarters + its address; ESC #1812 "Sophia Antipolis" -> European Heart House). Not for a course whose place comes
        from its sessions / centres or an extractor that owns the location (`_location_authoritative`). Contract sources also
        hand the structured location to the contract as the event's venue context (an own_page 'structured' text). Never
        raises; no AI."""
        if not page_html:
            return
        try:
            import location
            if getattr(self, "contract", False):
                places = location.structured_places(page_html)
                if places:
                    texts = list(merged.get("_evidence_texts") or [])
                    texts += [{"url": page_url or "", "identity": "own_page", "kind": "structured",
                               "text": location.structured_text(p)} for p in places[:5]]
                    merged["_evidence_texts"] = texts
            if (merged.get("_location_authoritative") is True or merged.get("schedule_type")
                    or (isinstance(merged.get("sessions"), list) and merged.get("sessions"))):
                return
            if merged.get("event_format") == "online" and not merged.get("venue_name"):
                return
            reading = location.read_venue(html=page_html)
            patch = location.merge_venue(merged.get("venue_name"), merged.get("city"), reading)
            if detail.get("venue_address") and "venue_address" in patch and patch.get("venue_name") is None:
                patch.pop("venue_address")          # the extractor's own split address stays with its own venue
            for k, v in patch.items():
                if merged.get(k) != v:
                    logger.info(f"  venue reader: {k} {str(merged.get(k))[:60]!r} -> {str(v)[:60]!r}")
                merged[k] = v
        except Exception as e:  # noqa: BLE001
            logger.debug(f"  venue reader skipped: {e}")

    @staticmethod
    def _stamp_own_page_tiers(merged: Dict[str, Any], url: str) -> None:
        """Provenance: tiers the per-source extractor produced come from the page fetched
        for this row (booking_url) -> (url, own_page). An extractor that already reports
        its own evidence_url/evidence_identity keeps it. Discovery stamps its own tiers."""
        for t in merged.get("pricing_tiers") or []:
            if isinstance(t, dict) and not (t.get("evidence_url") or t.get("evidence_identity")):
                t["evidence_url"] = url
                t["evidence_identity"] = "own_page"

    @staticmethod
    def _stamp_tier_pages(merged: Dict[str, Any], url: str, page_html: Optional[str], page_url: Optional[str],
                          captured) -> None:
        """FW8 (V5 HIGH-1; data-contract sources only - contract OFF keeps `_stamp_own_page_tiers`). Each extractor tier
        gets the page it was read on: an extractor-declared evidence_url stays; otherwise the first page of this read -
        the event's own page, then every page the extractor fetched itself (evidence.capture_pages) - that shows the
        amount next to the tier's label. Only a tier found on no page keeps the own page as a provisional value (the
        write boundary needs one); data_contract.check_tiers then records the page its evidence is FOUND on, or refuses
        the tier (fail closed), so the booking URL is never stored for a price read on a fee sub-page. Never raises."""
        tiers = [t for t in (merged.get("pricing_tiers") or []) if isinstance(t, dict)]
        if not tiers:
            return
        own = page_url or url
        pages = []
        try:
            import evidence as _ev
            if page_html:
                pages.append(_ev.EvidenceText(own, "own_page", "page", _ev.text_from_html(page_html)))
            for c in captured or []:
                cu, ct = getattr(c, "url", None), getattr(c, "text", None)
                if cu and ct:
                    same = _same_page(cu, url) or _same_page(cu, own)
                    pages.append(_ev.EvidenceText(cu, "own_page" if same else "strong",
                                                  "structured" if getattr(c, "kind", "") == "structured" else "page", ct))
        except Exception as e:  # noqa: BLE001
            logger.debug(f"  tier page attribution skipped: {e}")
            pages = []
        for t in tiers:
            if t.get("evidence_url") or t.get("evidence_identity"):
                if t.get("evidence_url") and not t.get("evidence_identity"):
                    t["evidence_identity"] = "own_page" if _same_page(t["evidence_url"], url) else "strong"
                continue
            hit = None
            try:
                import evidence as _ev
                hit = _ev.find("fee", t.get("price_gbp"), pages, label_hint=t.get("tier_label") or "",
                               currency=t.get("currency")) if pages else None
            except Exception as e:  # noqa: BLE001
                logger.debug(f"  tier page attribution failed: {e}")
            t["evidence_url"], t["evidence_identity"] = (hit.url, hit.identity) if hit else (own, "own_page")

    @staticmethod
    def _stamp_own_page_fields(merged: Dict[str, Any], url: str) -> None:
        """Provenance for venue / abstract values the per-source extractor supplied: they come
        from the page fetched for this row -> (url, own_page). Only fields actually present are
        stamped; a re-detail that supplies the value again replaces any stale discovery evidence.
        Discovery (apply_to_row) overrides only for the fields it itself fills."""
        if merged.get("venue_name") or merged.get("city"):
            merged["venue_evidence_url"] = url
            merged["venue_evidence_identity"] = "own_page"
        if (merged.get("abstract_deadline") or merged.get("abstract_deadline_note")
                or merged.get("abstract_open") is True):
            merged["abstract_evidence_url"] = url
            merged["abstract_evidence_identity"] = "own_page"

    def _ensure_submission_info(self, merged: Dict[str, Any], url: str) -> None:
        """Pipeline-level guarantee (Mission P6): if the extractor left every
        submission field empty, classify the already-loaded detail page text and,
        failing that, follow ONE call-for-papers link. Extractor values always
        win. Never raises."""
        self._cfp_not_followed = None
        try:
            if (merged.get("abstract_deadline") or merged.get("abstract_deadline_note")
                    or merged.get("abstract_open") is True):
                return
            if getattr(getattr(self, "extractor", None), "OWN_ABSTRACT_VERDICT", False) is True:
                return
            from datetime import date
            from extractors.abstract_classifier import classify_page_submission
            text = (self.browser.get_page_text() or "")[:250_000]
            html = ""
            try:
                html = self.browser.page.content()
            except Exception:
                pass
            start = None
            try:
                start = date.fromisoformat(str(merged.get("start_date"))[:10])
            except (ValueError, TypeError):
                pass
            forbidden = getattr(getattr(self, "extractor", None), "FORBIDDEN_HOSTS", ())
            if forbidden and html:
                from extractors.abstract_classifier import find_call_for_papers_link
                cfp_host = (urlparse(find_call_for_papers_link(html, url) or "").hostname or "").lower()
                if cfp_host and any(cfp_host == h or cfp_host.endswith("." + h) for h in forbidden):
                    logger.info(f"  submission link skipped: forbidden host {cfp_host}")
                    html = ""
            from extractors import abstract_classifier as _ac
            followed = []

            def _fetch(link):
                followed.append(link)
                return _ac._default_fetcher(link)
            hit = classify_page_submission(text, html, url, date.today(), start, fetcher=_fetch)
            if not followed:
                # OR-FW6: this row's page was classified and its call-for-papers link NOT followed (the page text did not
                # advertise a programme: ACPGBI's link sits in a hidden nav menu) -> discovery may still try that link
                self._cfp_not_followed = url
            if not hit:
                return
            is_open, deadline, note, source = hit
            merged["abstract_open"] = bool(is_open)
            merged["abstract_deadline"] = deadline.isoformat() if deadline else None
            merged["abstract_deadline_note"] = note
            if source == "page text":
                merged["abstract_evidence_url"] = url
                merged["abstract_evidence_identity"] = "own_page"
            else:
                # read off a followed call-for-papers link whose identity is not verified here:
                # leave the provenance unknown rather than mislabel it
                merged.pop("abstract_evidence_url", None)
                merged.pop("abstract_evidence_identity", None)
            logger.info(f"  submission info from {source}: open={is_open} "
                        f"deadline={deadline} note={note}")
        except Exception as e:
            logger.warning(f"  submission guarantee skipped: {e}")

    def _pricing_map_mode(self) -> Optional[str]:
        """'on' | 'compare' | None for this source (pricing_switch.py); None when the reader has no PRICING_MAP."""
        try:
            from extractors.pricing_maps import map_for
            if map_for((getattr(self, "source", None) or {}).get("id"), self.extractor) is None:
                return None
            if not getattr(self, "contract", False):
                return None          # the save rules the step relies on (keep on incomplete read, copies) are contract-only
            import pricing_switch
            sid = (getattr(self, "source", None) or {}).get("id")
            if pricing_switch.pricing_map_on(sid):
                return "on"
            if pricing_switch.pricing_compare_on(sid):
                return "compare"
        except Exception as e:  # noqa: BLE001
            logger.warning(f"  pricing switch unreadable: {e}")
        return None

    def _apply_pricing_map(self, merged: Dict[str, Any], url: str, page_html: Optional[str], page_url: Optional[str],
                           captured) -> None:
        """Pricing fix (Dec 2026). 'on': the pricing step's tiers REPLACE the reader's fees; an incomplete read
        leaves `pricing_tiers` absent so the stored prices are kept. 'compare': nothing changes; both results ride
        on `_pricing_map` for the run log. Touches only `pricing_tiers`. Never raises."""
        mode = self._pricing_map_mode()
        if not mode:
            return
        try:
            from extractors.pricing_step import read_prices, browser_render
            from extractors.pricing_maps import map_for
            pmap = map_for((getattr(self, "source", None) or {}).get("id"), self.extractor)
            bpage = getattr(getattr(self, "browser", None), "page", None)
            res = read_prices(pmap, page_html, page_url or url,
                              event={k: merged.get(k) for k in ("conference_name", "start_date", "end_date", "event_format")},
                              render=browser_render(bpage) if (bpage is not None and pmap.booking_render) else None)
            old = [dict(t) for t in (merged.get("pricing_tiers") or []) if isinstance(t, dict)]
            info = {"mode": mode, **res.summary(),
                    "new": [(t.get("tier_label"), t.get("price_gbp"), t.get("currency")) for t in res.tiers],
                    "old": [(t.get("tier_label"), t.get("price_gbp"), t.get("currency")) for t in old]}
            merged["_pricing_map"] = info
            if mode != "on":
                return
            richer = self._reader_richer(old, pmap, res) if res.complete else []
            if richer:
                # dry-run round 2 (19 Dec 2026): the step's read is complete, but the society's own reader found every
                # amount the step found AND more (BTOG per-day rows, BSSH 2-day column, RSM non-member tab, ARVO
                # membership row): the more complete result wins; it goes through the usual save rules and the contract
                merged["pricing_tiers"] = richer
                info["reader_richer"] = len(richer)
            elif res.complete:
                merged["pricing_tiers"] = res.tiers
                merged["_pricing_map_complete"] = True       # scraper.py: this read may replace the stored set
                if any(t.get("_from_ai") for t in res.tiers):
                    merged["_pricing_map_ai"] = True         # database: an AI set smaller than the stored set is not written
                if pmap.location == "none":
                    merged["_pricing_map_none"] = True       # the map says no prices: the stored set may be emptied
                for p in res.pages:
                    if captured is not None:
                        captured.append(p)
            else:
                fallback = self._pricing_fallback(old, pmap, res)
                if fallback:
                    # merge of the two methods (18 Dec 2026): the step found nothing and refused nothing - the reader's
                    # own fresh result goes through the usual (non-map) save rules and the data contract
                    merged["pricing_tiers"] = fallback
                    info["fallback"] = len(fallback)
                else:
                    merged.pop("pricing_tiers", None)        # incomplete read: the stored prices are kept
                    merged["_pricing_read_incomplete"] = True
                    merged["_pricing_unproven"] = True       # scraper.py: an event with no stored prices is flagged
        except Exception as e:  # noqa: BLE001
            logger.warning(f"  pricing step skipped: {e}")

    def _reader_richer(self, old, pmap, res) -> list:
        """The reader's tiers (map ignore words applied) when they hold every amount of the step's complete read, each
        as often, and more besides; [] otherwise (or when the merge of the two methods is off for this source)."""
        reader = self._pricing_fallback(old, pmap, res, allow_refused=True)
        if not reader or not res.tiers:
            return []
        from collections import Counter

        def amounts(ts):
            out = Counter()
            for t in ts:
                try:
                    out[(round(float(t.get("price_gbp")), 2), str(t.get("currency") or "").upper())] += 1
                except (TypeError, ValueError):
                    return None
            return out
        a_map, a_reader = amounts(res.tiers), amounts(reader)
        if a_map is None or a_reader is None:
            return []
        if all(a_reader[k] >= n for k, n in a_map.items()) and sum(a_reader.values()) > sum(a_map.values()):
            return reader
        return []

    def _pricing_fallback(self, old, pmap, res, allow_refused: bool = False) -> list:
        """The source's own reader's tiers when PRICING_FALLBACK_SOURCES names the source and the step did not refuse
        anything; tiers whose label carries one of the map's ignore words (lunch, dinner, membership, exhibitor ...) are
        dropped. [] = no fallback."""
        try:
            import pricing_switch
            if not pricing_switch.pricing_fallback_on((getattr(self, "source", None) or {}).get("id")):
                return []
        except Exception:  # noqa: BLE001
            return []
        if (getattr(res, "refused", False) and not allow_refused) or not old:
            return []
        ignore = [w.lower() for w in (getattr(pmap, "ignore", ()) or ()) if w]
        out = []
        for t in old:
            if t.get("price_gbp") is None:
                continue
            label = str(t.get("tier_label") or "").lower()
            if any(w in label for w in ignore):
                continue
            out.append(t)
        return out

    def _discover_missing(self, merged: Dict[str, Any], url: str) -> None:
        """Scrape-time sub-page discovery (ticket X3): for fees / venue / abstract
        info the extractor left EMPTY, run the shared engine on the page we already
        hold (no refetch of the main page). Fills only empty fields; the evidence
        trail rides on `_discovery_evidence` (popped by scraper.py and logged).
        Opt out with extractor.DISCOVERY_ENABLED = False. Never raises."""
        try:
            if not getattr(self.extractor, "DISCOVERY_ENABLED", True):
                return
            from extractors import discovery
            if not discovery.missing_fields(merged):
                return
            shells = getattr(self, "shells", None) or []
            shared, _same = shared_page_info(shells, url)
            if shared:
                # one URL, several events: the nightly remediator's windowed guard owns it
                merged["_discovery_evidence"] = {"filled": [], "deferred": [], "evidence": [
                    {"step": "skip", "reason": "shared_page", "url": url, "found": [], "elapsed_ms": 0}]}
                return
            me = _shell_key(url)
            others = [x.get("title") for x in shells
                      if x.get("title") and _shell_key(x.get("booking_url")) != me]
            page = self.browser.page
            text = (self.browser.get_page_text() or "")[:250_000]
            html = ""
            try:
                html = page.content()
            except Exception:
                pass
            base = getattr(page, "url", None) or url
            skip = []
            try:  # _ensure_submission_info already followed this call-for-papers link
                from extractors.abstract_classifier import find_call_for_papers_link
                cfp = find_call_for_papers_link(html, base)
                # OR-FW6: unless it classified THIS row's page and did not follow the link (never a host the extractor
                # forbids); the page discovery then fetches is judged by page_identity for this row like any other
                forbidden = getattr(self.extractor, "FORBIDDEN_HOSTS", ()) or ()
                host = (urlparse(cfp or "").hostname or "").lower()
                if not (getattr(self, "_cfp_not_followed", None) == url and cfp
                        and not any(host == h or host.endswith("." + h) for h in forbidden)):
                    skip.append(cfp)
            except Exception:
                pass
            if getattr(self, "_vision_ledger", None) is None:
                self._vision_ledger = discovery.VisionLedger()   # one per source run
            res = discovery.discover(
                merged, html, text, base,
                hints=getattr(self.extractor, "DISCOVERY_HINTS", None),
                budget=discovery.DiscoveryBudget(vision=self._vision_ledger),
                skip_urls=[u for u in skip if u],
                shell_titles=others,
                contract=bool(getattr(self, "contract", False)))
            written = discovery.apply_to_row(merged, res)
            merged["_discovery_evidence"] = {
                "filled": written, "evidence": res.evidence, "deferred": res.deferred}
            if getattr(self, "contract", False) and res.texts:
                merged["_discovery_texts"] = list(res.texts)      # STRONG sub-page texts (evidence corpus)
            if written or res.deferred:
                logger.info(f"  discovery filled {written} deferred={res.deferred}")
        except Exception as e:
            logger.warning(f"  discovery skipped: {e}")

    # ------------------------------------------------------------------ #
    # Browser lifecycle helpers (called explicitly by scraper.py now)
    # ------------------------------------------------------------------ #
    def open_browser(self) -> None:
        self.browser.launch()

    def close_browser(self) -> None:
        try:
            self.browser.close()
        except Exception:
            pass

    # ------------------------------------------------------------------ #
    # Legacy run() — kept for compatibility with non-incremental callers
    # (e.g. run_rcgp_source.py). Performs the full list-then-detail flow.
    # ------------------------------------------------------------------ #
    def run(self) -> Dict[str, Any]:
        try:
            self.open_browser()
            shells = self.list_shells()
            self.shells = shells
            if not shells:
                logger.info("No structured cards; using legacy LLM fallback")
                return self._run_legacy_fallback()
            for i, shell in enumerate(shells):
                self.step_count += 1
                logger.info(f"Detail {i+1}/{len(shells)}: {(shell.get('title') or '')[:60]}")
                d = self.extract_detail_for_shell(shell)
                d.pop("_evidence", None)  # scraper.py-only hint
                d.pop("_evidence_aware", None)
                d.pop("_discovery_evidence", None)
                for k in ("_discovery_texts", "_evidence_texts", "_header_signatures", "_layout_unknown", "_captured_pages"):
                    d.pop(k, None)
                self.extracted_data.append(d)
            return {
                "data": self.extracted_data,
                "steps_taken": self.step_count,
                "error": None if self.extracted_data else "No data extracted",
            }
        except Exception as e:
            return {"data": self.extracted_data, "steps_taken": self.step_count, "error": str(e)}
        finally:
            self.close_browser()

    def _merge_shell_and_detail(self, shell: Dict[str, Any], detail: Dict[str, Any]) -> Dict[str, Any]:
        """Combine deterministic shell data (trustworthy) with LLM detail (enriched)."""
        booking_url = shell.get("booking_url")
        location_hint = shell.get("location_hint")

        # Prefer detail-page event_format; if absent and listing said "Online", use that
        event_format = detail.get("event_format")
        if event_format is None and location_hint and location_hint.lower() == "online":
            event_format = "online"

        # Prefer detail-page city; if absent and location_hint is a real city (not "Online"), use it
        city = detail.get("city")
        if not city and location_hint and location_hint.lower() != "online":
            city = location_hint

        # Date precedence: listing card is usually canonical, but for multi-page
        # micro-sites (e.g. rcgpac.org.uk) the listing card may only carry the
        # end date or no date at all — fall back to detail-extracted dates then.
        start_date = shell.get("start_date") or detail.get("start_date")
        # Listing shells carry end_date for API-fed sources (Tribe family, IFOS);
        # falling straight back to start_date silently collapsed every
        # multi-day congress to one day (found 2026-10-03 on IFOS).
        end_date = detail.get("end_date") or shell.get("end_date") or start_date

        # Description fallback: if the detail page's description is null
        # (typical when the LLM call timed out / 504'd), fall back to the
        # listing card's description_hint. RCGP and many other listing
        # cards already carry a rich human-written summary — far better
        # than a null. Per-source extractors that have their own
        # deterministic fallback (e.g. RCP's Overview-tab paragraph) will
        # have set detail.description before this point, so they're
        # unaffected by this fallback.
        description = detail.get("description") or shell.get("description_hint")

        # Course extractors pull the proper course title from the detail
        # page's h1 (slug-derived titles in the sitemap-listed shell are
        # ugly). For conferences, shell["title"] from the listing card is
        # canonical. Prefer detail's value when present.
        #
        # Safety net: reject obvious empty-state shell titles ("There are
        # no results matching…", "No events found", "Loading…"). These
        # happen when a JS-rendered listing page briefly shows its empty
        # / loading state during shell harvesting. When the shell title
        # looks junk and the extractor didn't supply a real one, fall
        # back to a URL-slug-derived placeholder so the row is at least
        # identifiable until the next scrape repairs it.
        shell_title = (shell.get("title") or "").strip()
        if _is_junk_title(shell_title):
            slug = (shell.get("booking_url") or "").rstrip("/").rsplit("/", 1)[-1]
            shell_title = slug.replace("-", " ").strip().title() if slug else shell_title
        conference_name = detail.get("conference_name") or shell_title

        # event_type chain:
        #   1. detail extractor's explicit value (highest priority — e.g. RCSEng
        #      courses always set 'course'; RCP sets from category badge)
        #   2. shell.category badge text (RCP captures this via .event-results__first-tag)
        #   3. title-keyword heuristic (covers RCGP/RSM/RCSEng-events whose listing
        #      cards don't expose a category)
        #   4. fallback to 'conference'
        #   0. awarded-qualification title (MSc/PgDip/"Diploma in …") always wins:
        #      the shared degree rule beats any extractor-level guess.
        #      (never over an extractor-supplied workshop/course: only when the extractor
        #      gave no type, or the generic 'conference')
        _det_type = detail.get("event_type")
        event_type = (
            ("degree" if is_degree_title(conference_name) and _det_type in (None, "", "conference") else None)
            or _det_type
            or _event_type_from_category(shell.get("category"))
            or _event_type_from_title(conference_name)
            or "conference"
        )

        is_on_demand = bool(_first_not_none(detail.get("is_on_demand"), shell.get("is_on_demand"), False))

        # Sessions array is course-specific. Pass through to the upsert layer.
        sessions = detail.get("sessions")

        # Keys whose merged value comes from the LISTING CARD: evidence for a re-detail
        # (scraper._non_destructive_changes may overwrite a stored value with them).
        shell_ev = set()
        if detail.get("event_format") is None and event_format:
            shell_ev.add("event_format")
        if shell.get("start_date"):
            shell_ev.add("start_date")
        if not detail.get("end_date") and shell.get("end_date"):     # a defaulted end (= start) is not evidence
            shell_ev.add("end_date")
        if not detail.get("conference_name") and conference_name:
            shell_ev.add("conference_name")

        return {
            **_forwarded_detail_keys(detail, bool(getattr(self, "contract", False))),
            "_evidence": sorted(shell_ev),
            # Deterministic from listing
            "conference_name": conference_name,
            "event_type": event_type,
            "is_sold_out": bool(_first_not_none(detail.get("is_sold_out"), shell.get("is_sold_out"), False)),
            "start_date": start_date,
            "start_time": shell.get("start_time"),
            # LLM-derived from detail page
            "end_date": end_date,  # default end=start for single-day
            "description": description,
            "sessions": sessions,
            "specialty": detail.get("specialty"),
            "venue_name": detail.get("venue_name"),
            "city": city,
            "region": detail.get("region"),
            "event_format": event_format,
            "cpd_points": _first_not_none(detail.get("cpd_points"), shell.get("cpd_points")),
            "cpd_accredited": bool(detail.get("cpd_accredited", False)),
            "abstract_open": bool(detail.get("abstract_open", False)),
            "abstract_deadline": detail.get("abstract_deadline"),
            "abstract_deadline_note": detail.get("abstract_deadline_note"),
            "pricing_tiers": detail.get("pricing_tiers", []) or [],
            # On-demand catch-up flag (RCEM source 7). When True, start_date
            # holds the "available until" deadline rather than a live date.
            "is_on_demand": is_on_demand,
            "on_demand_original_date": detail.get("on_demand_original_date"),
            # Flagship = international/national major LIVE conference. Detection chain:
            #   1. Per-source extractor set detail["is_flagship"] directly
            #      (RCEM source 8, RCOG source 10) — highest priority.
            #   2. Dedicated-subsite URL — `rcgpac.org.uk` is the RCGP
            #      Annual Conference's standalone marketing site; the
            #      title there is typically the year's tagline (e.g.
            #      "Defining the future of general practice…") and won't
            #      hit the title regex, so the URL is the safer signal.
            #   3. Title regex — matches "Annual Conference", "World
            #      Congress", etc.
            # Deliberately NOT matched against `description` — descriptions
            # often reference OTHER flagships ("ahead of RCGP Annual
            # Conference") or use "national" generically, producing too
            # many false positives.
            # Only fires when event_type is conference AND the row isn't
            # an on-demand recording (past-flagship recordings live on
            # the On-Demand chip).
            "is_flagship": bool(detail.get("is_flagship") or (
                event_type == "conference"
                and not is_on_demand
                and (
                    _is_flagship_from_url(booking_url)
                    or _is_flagship_from_title(conference_name)
                )
            )),
            # Identity — prefer the extractor's explicit organiser/booking_url
            # (some sources distinguish the rcem.ac.uk landing page from the
            # third-party registration form) and fall back to the shell.
            "organiser_url": detail.get("organiser_url") or booking_url,
            "booking_url": detail.get("booking_url") or booking_url,
            "source_url": booking_url or self._fallback_source_url(shell["title"]),
        }

    def _merge_shell_only(self, shell: Dict[str, Any]) -> Dict[str, Any]:
        """Fallback when detail extraction fails — use only the listing-level data."""
        booking_url = shell.get("booking_url")
        location_hint = shell.get("location_hint")
        is_online = bool(location_hint and location_hint.lower() == "online")
        shell_ev = {"conference_name"} | ({"start_date"} if shell.get("start_date") else set()) \
            | ({"event_format"} if is_online else set())
        return {
            **({"_title_from_url": True} if shell.get("title_from_url") else {}),   # OB-T1 B: a placeholder, not a title
            "_detail_failed": True,   # scraper.py: a course hub keeps its stored row (bump last_seen only)
            "_evidence": sorted(shell_ev),
            "_evidence_aware": False,
            "conference_name": shell["title"],
            "booking_url": booking_url,
            "is_sold_out": shell.get("is_sold_out", False),
            "start_date": shell.get("start_date"),
            "start_time": shell.get("start_time"),
            "end_date": shell.get("start_date"),
            "city": None if is_online else location_hint,
            "event_format": "online" if is_online else None,
            "pricing_tiers": [],
            "organiser_url": booking_url,
            "source_url": booking_url or self._fallback_source_url(shell["title"]),
        }

    def _fallback_source_url(self, title: str) -> str:
        """Generate a deterministic synthetic URL when no booking_url is available."""
        h = hashlib.md5(title.encode()).hexdigest()[:8]
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower())[:40].strip("-")
        return f"{self.source['base_url']}#{slug}-{h}"

    def _extract_detail(self, shell: Dict[str, Any]) -> Dict[str, Any]:
        """
        Run the per-source extractor against the currently loaded detail page.

        Each source has its own extractor module under extractors/ that knows
        the HTML structure of that source's event pages (CSS selectors for
        pricing tables, venue blocks, etc). The extractor decides which fields
        to derive deterministically vs which to send to the LLM.

        Sources without a registered extractor fall through to FallbackExtractor
        which calls the LLM for everything (the previous default behaviour).
        """
        return self.extractor.extract_detail(
            page=self.browser.page,
            shell=shell,
            llm_call=self._llm_call,
        )

    def _llm_call(self, prompt: str) -> Optional[str]:
        """
        Helper passed to per-source extractors: runs a single chat completion
        against Kimi and returns the raw response text. Centralises model
        config (model name, temperature, max_tokens) and lets the OpenAI client's
        built-in retry policy (max_retries=5) handle transient 429s.
        """
        budget = getattr(self, "ai_budget", None)
        if budget is not None and not budget.request():
            return None                 # Brief F1: the source's AI budget is spent (same answer as a failed call)
        try:
            # max_tokens=512: the soft-fields prompt only needs a ~50-word
            # description + a specialty (~120 tokens). The old 4096 ceiling let
            # the model hold the connection long enough to trip NVIDIA's ~300s
            # gateway timeout (the 504s). A tight cap finishes generation in
            # seconds and makes 504s rare.
            response = chat_completion(
                self.client,
                chain="text",
                max_tokens=512,
                temperature=0.3,
                messages=[{"role": "user", "content": prompt}],
                extra_body={"chat_template_kwargs": {"thinking": False}},
            )
            return response.choices[0].message.content or ""
        except Exception as e:
            logger.warning(f"  LLM call failed: {e}")
            return None

    def _run_legacy_fallback(self) -> Dict[str, Any]:
        """Original single-page LLM extract — used when DOM card extraction fails."""
        page_text = self.browser.get_page_text()
        self.step_count += 1
        logger.info(f"Legacy fallback: single LLM extract on listing page")
        decision = self._get_llm_decision(page_text)
        if decision.get("action") == "extract":
            data = decision.get("data", []) or []
            self.extracted_data.extend(data)
        return {
            "data": self.extracted_data,
            "steps_taken": self.step_count,
            "error": None if self.extracted_data else "Legacy fallback found no data"
        }

    def _get_llm_decision(self, page_text: str) -> Dict[str, Any]:
        """Send the current state to the LLM and parse its JSON response."""
        
        # Truncate page text if very long to stay within token limits
        truncated_text = page_text[:8000]
        
        # Get page links (limited to 50)
        links = self.browser.get_page_links()[:50]
        
        prompt = f"""You are a web scraping agent. Your task is to extract medical conference data from websites.

ORIGINAL INSTRUCTIONS:
{self.source['extraction_instructions']}

CURRENT PAGE URL: {self.browser.get_current_url()}

CURRENT PAGE CONTENT:
{truncated_text}

AVAILABLE LINKS ON PAGE:
{json.dumps(links, indent=2)}

ACTIONS TAKEN SO FAR:
{chr(10).join(self.history)}

CONFERENCES EXTRACTED SO FAR: {len(self.extracted_data)}

INSTRUCTIONS:
Based on the page content and your extraction instructions, decide your next action.

DATA FIDELITY RULES (HIGHEST PRIORITY — never violate):
A. Extract ONLY values that are explicitly visible in CURRENT PAGE CONTENT above. Do NOT use prior knowledge, training-data memory, or plausible guesses.
B. If a field is not on the page, set it to null (for strings, numbers, dates) or [] (for pricing_tiers). NEVER fabricate. NEVER fall back to a generic value.
C. Pricing: if no price (an amount with a currency symbol or code, e.g. £150, €150, EUR 150, S$465, 150 CHF) appears on the page for a specific conference, that conference's "pricing_tiers" MUST be []. Each tier carries the ISO-4217 code of the currency printed with its price ("GBP", "EUR", "USD", "SGD"...) in "currency"; use null if the page does not show which currency (never guess GBP). Copy the number exactly as printed (do not convert currencies). Marketing copy like "free for members" alone is NOT a tier — leave it empty.
D. Dates (start_date / end_date / abstract_deadline): null if no calendar date is shown for that event. Do not infer from event names, "annual" labels, or training data.
E. organiser_url: pick the per-event booking/detail link from AVAILABLE LINKS ON PAGE that corresponds to THIS specific conference. Match by proximity in the page text and by recognisable event slug. If you cannot confidently identify the right link for this event, use null. Do NOT use the listing URL as a fallback.
F. cpd_points: integer if a number is explicitly shown (e.g. "6 CPD points"). Otherwise null. Do not estimate.
G. region / city / venue_name: only what is printed on the page. Use null if absent. Do not infer "United Kingdom" or similar generics.
H. cpd_accredited: true only if the page explicitly says CPD-accredited / CPD-approved / shows a CPD points number. Otherwise false.

PAGINATION RULES:
1. Extract from each page ONLY ONCE. If you've already extracted from this page (check ACTIONS TAKEN SO FAR), navigate to the next page.
2. After extracting from a page, if pagination shows more pages (Next, Page 3, etc.), you MUST navigate to the next page.
3. Do NOT extract from the same page multiple times - this wastes steps and doesn't get new data.

Decision logic:
- If this is the FIRST time seeing conference data on this page, use action 'extract' and return ALL conferences found.
- If you've ALREADY extracted from this page, use action 'navigate' to go to the next page (check pagination links).
- If there are pagination links showing more pages (Next, Page 3, 4, etc.), navigate to the next unvisited page.
- If you see links to individual conference detail pages that might have more info, navigate to them.
- Only use action 'done' when you have visited ALL pages and extracted ALL available conferences.

CRITICAL: Respond ONLY with valid JSON. No text before or after. Use this exact structure:
{{
    "action": "navigate" | "extract" | "done",
    "url": "<only if navigating>",
    "data": [<only if extracting — array of conference objects>],
    "reasoning": "<brief explanation>"
}}

Conference object structure (apply DATA FIDELITY RULES — use null / [] when a field is not visible on the page):
{{
    "conference_name": string (required — the event title as printed),
    "specialty": string or null,
    "start_date": "YYYY-MM-DD" or null,
    "end_date": "YYYY-MM-DD" or null,
    "venue_name": string or null,
    "city": string or null,
    "region": string or null,
    "cpd_accredited": boolean (false unless explicitly stated, see rule H),
    "cpd_points": integer or null (MUST be whole number — null if not stated),
    "abstract_open": boolean (false unless the page explicitly mentions abstract submission is open),
    "abstract_deadline": "YYYY-MM-DD" or null,
    "organiser_url": string or null (per-event link from AVAILABLE LINKS — null if not identifiable, see rule E),
    "description": string or null (a short summary built ONLY from text on this page),
    "pricing_tiers": [{{"tier_label": string, "price_gbp": number (the amount as printed, in the printed currency), "currency": ISO-4217 code or null if the page does not show it}}] (EMPTY ARRAY [] if no prices are shown on the page for this event, see rule C)
}}"""

        # Call Kimi K2.5 API - disable thinking mode for direct JSON output
        response = chat_completion(
            self.client,
            chain="text",
            max_tokens=16384,
            temperature=0.7,
            messages=[{"role": "user", "content": prompt}],
            extra_body={"chat_template_kwargs": {"thinking": False}}  # Disable thinking mode
        )

        # Handle response - Kimi may return content in different places
        message = response.choices[0].message
        raw = message.content
        
        # If content is None, check for reasoning_content (Kimi's thinking mode output)
        if raw is None:
            # Check model_extra for reasoning content
            if hasattr(message, 'model_extra') and message.model_extra:
                raw = message.model_extra.get('reasoning_content') or message.model_extra.get('reasoning')
            # Also check direct attributes
            if raw is None and hasattr(message, 'reasoning_content'):
                raw = message.reasoning_content
            if raw is None and hasattr(message, 'reasoning'):
                raw = message.reasoning
        
        if raw is None:
            raise ValueError(f"No content in LLM response: {message}")
        
        # Ensure raw is a string before calling strip()
        if not isinstance(raw, str):
            raw = str(raw) if raw is not None else ""
        
        if not raw:
            raise ValueError(f"Empty content in LLM response: {message}")
        
        raw = raw.strip()
        
        # Strip markdown code fences if present
        if raw.startswith("```"):
            parts = raw.split("```")
            if len(parts) >= 2:
                raw = parts[1]
                if raw.startswith("json"):
                    raw = raw[4:].strip()
        
        # Try to find JSON in the response
        if not raw.startswith("{"):
            # Look for JSON object in the text
            start = raw.find("{")
            end = raw.rfind("}") + 1
            if start != -1 and end > start:
                raw = raw[start:end]
        
        return json.loads(raw)
