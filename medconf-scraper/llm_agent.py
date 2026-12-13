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
    """RD3b: the event's own page answered HTTP 404/410, or says the event is cancelled. `error_page` makes
    extract_detail_for_shell flag `_detail_error_page`, which scraper.py records as last_detail_outcome='error_page'."""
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


# A "cancelled" status in a heading/title/banner. "cancellation policy/fees" never matches: `cancell?ed` needs the past
# participle. Only the title, the main <h1> and short status-banner elements are read, never body prose.
_CANCELLED_RX = re.compile(r"\b(?:cancell?ed|postponed\s+indefinitely|indefinitely\s+postponed)\b", re.I)
_CANCEL_NEGATED_RX = re.compile(r"\b(?:if|unless|in\s+case|in\s+the\s+event)\b[^.]{0,40}\bcancell?ed\b|\bcancell?ed\s+(?:sessions?|talks?|bookings?|tickets?|registrations?)\b", re.I)


# RD6 (N1, Level 2): a status BANNER counts only when it is about the whole event. It is read only from a block element
# (div / p / section / aside - never a <span>, the usual per-session badge) whose class names a banner / alert / notice /
# status / cancel, that does not sit inside a list, table or session / date / card container, whose short text names the
# event ("This event has been cancelled", "Event cancelled") or is the bare status word ("Cancelled") - never a text with a
# date / time / session word or more than one status word (a list of sessions) - and never on a page that still lists a
# future dated session / date row that is not itself cancelled (a course hub with one cancelled session is a live hub).
_BANNER_TAGS = frozenset({"div", "p", "section", "aside"})
_BANNER_CLASS_RX = re.compile(r"banner|alert|notice|status|cancel", re.I)
_LISTISH_TAGS = frozenset({"li", "ul", "ol", "tr", "td", "th", "table", "tbody", "dl", "dd", "dt"})
_LISTISH_CLASS_RX = re.compile(r"session|date|slot|occurrence|item|card|row|list|course-run|instance|schedule|timetable", re.I)
_MONTH_WORDS = (r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|"
                r"oct(?:ober)?|nov(?:ember)?|dec(?:ember)?")
_SESSION_WORD_RX = re.compile(r"\d|\b(?:sessions?|dates?|times?|slots?|cohorts?|runs?|intakes?|module|day\s+\d|am|pm|"
                              r"monday|tuesday|wednesday|thursday|friday|saturday|sunday|" + _MONTH_WORDS + r")\b", re.I)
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


def _scan_status_blocks(html: str):
    """(banner texts that may speak for the whole event, texts of list / table / session rows). One HTMLParser pass; a
    malformed page is read as far as it parses."""
    from html.parser import HTMLParser

    class _Scan(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.stack: List[tuple] = []           # (tag, listish, banner capture index or None, row capture index or None)
            self.banners: List[List[str]] = []
            self.banner_ok: List[bool] = []
            self.rows: List[List[str]] = []

        def handle_starttag(self, tag, attrs):
            tag = tag.lower()
            if tag in _VOID_TAGS:
                return
            cls = " ".join(v or "" for k, v in attrs if k in ("class", "id"))
            in_list = any(e[1] for e in self.stack)
            listish = tag in _LISTISH_TAGS or bool(_LISTISH_CLASS_RX.search(cls))
            b = r = None
            if tag in _BANNER_TAGS and _BANNER_CLASS_RX.search(cls):
                self.banners.append([])
                self.banner_ok.append(not in_list and not listish)
                b = len(self.banners) - 1
            if tag in ("li", "tr") or (listish and tag in ("div", "article", "section")):
                self.rows.append([])
                r = len(self.rows) - 1
            self.stack.append((tag, listish, b, r))

        def handle_endtag(self, tag):
            tag = tag.lower()
            for i in range(len(self.stack) - 1, -1, -1):
                if self.stack[i][0] == tag:
                    del self.stack[i:]
                    return

        def handle_data(self, data):
            for _t, _l, b, r in self.stack:
                if b is not None:
                    self.banners[b].append(data)
                if r is not None:
                    self.rows[r].append(data)

    p = _Scan()
    try:
        p.feed(html)
        p.close()
    except Exception:  # noqa: BLE001 - whatever parsed is used
        pass
    norm = lambda parts: re.sub(r"\s+", " ", " ".join(parts)).strip()  # noqa: E731
    banners = [norm(t) for t, ok in zip(p.banners, p.banner_ok) if ok]
    return banners, [norm(t) for t in p.rows]


# D2-FXA (owner 2026-12-13; blind review of D2-T3): a status banner is read SENTENCE BY SENTENCE
# (_cancel_sentences: split after . ! ? followed by a space or the end - Level 2, recorded). One sentence decides; another
# sentence of the same banner never cancels it out and never makes it count ("This event has been cancelled. All delegates
# will receive a full refund." archives: the status sentence itself carries no refund wording).
# A sentence about the event's status (exactly one "cancelled" / "postponed", <= 120 characters) NEVER counts when it
# carries, ANYWHERE in it (Level 2 word lists, recorded):
#   - a condition: if, unless, where, when(ever), in case, in the (unlikely) event, subject to, provided that, "should the /
#     this / it / we ..." ("Notice: should the course be cancelled, we will contact you"; "The course will be cancelled if
#     minimum numbers are not reached"; "Please note the course will be cancelled when numbers are too low");
#   - a hedge (may / might / could / can / would be, reserves the right) or a negation (not, never, cannot, no longer, n't);
#   - a past-edition marker: last year / time / edition / month, previous(ly), prior year / edition, return(s) in / this /
#     next / for / on, returning, back in / this / next, COVID-19, pandemic, coronavirus ("Please note the event was
#     cancelled last year but returns this autumn");
#   - a session / date word (a written date means the extractor reads that date instead; RD6 N1).
# What is left is judged by its SUBJECT (_WHOLE_EVENT_RX): "this / the" + an event word directly, after an optional short
# lead-in ("Unfortunately", "We regret (that)", "We are sorry (but / to announce)", "Regrettably", "Please note (that)", or
# any short clause ending in , : ; or a dash that names no event: "Due to unforeseen circumstances, ..."); or a bare event
# word ("Event cancelled"); or the bare status word ("Cancelled"). A NAMED event ("Unfortunately the BSG meeting has been
# cancelled", "This year's conference has been cancelled") never counts: it is kept and flagged (unclear wording).
# Verdict of one sentence (_sentence_verdict):
#   'unambiguous' - "this / the" + event word + has (now) been / has had to be / is (now) / was + cancelled / postponed
#                   indefinitely; "will (now) be cancelled" only when the status word ends the sentence;
#   'banner'      - the short RD6 N1 shapes ("Cancelled", "Event cancelled ..."): archive a single-date page; on a page that
#                   lists >= 2 session rows with different future dates the row is kept (CANCEL_KEPT_LIVE_SESSIONS);
#   'policy'      - a whole-event / leading-status sentence that itself carries refund / policy / terms wording
#                   ("Unfortunately this course has been cancelled and all delegates will be refunded", "Cancelled: refunds
#                   will be processed automatically"): kept + flagged;
#   'postponed'   - plain "postponed" about the event (foreman, HIGH: a postponed banner often sits beside a "New dates"
#                   block and the event is still on): kept + flagged; "postponed indefinitely" counts like cancelled;
#   'unclear'     - kept + flagged: a named event, an insufficient / minimum / low numbers reason, "will be cancelled ..."
#                   with more words after the status, a banner longer than 300 characters, or a banner that says the event
#                   still goes ahead / is not cancelled / has new dates.
# A conditional / hedged / negated / past-edition sentence is not a notice at all (None, no flag): "If this event has been
# cancelled, you will receive a full refund".
_CANCEL_SENTENCE_SPLIT_RX = re.compile(r"(?<=[.!?])\s+")
_CANCEL_CONDITION_RX = re.compile(
    r"\b(?:if|unless|where|when(?:ever)?|in\s+case|in\s+the\s+(?:unlikely\s+)?event|subject\s+to|provided\s+that)\b|"
    r"\bshould\s+(?:the|this|it|an?|any|we|you|there|numbers?|fewer|less)\b|^\W*should\b", re.I)
_CANCEL_HEDGE_RX = re.compile(r"\b(?:may|might|could|can|would)\s+(?:be|have\s+been)\b|\bin\s+the\s+unlikely\s+event\b|"
                              r"\breserves?\s+the\s+right\b", re.I)
_CANCEL_NEGATION_RX = re.compile(r"\b(?:not|never|cannot|no\s+longer)\b|n['’]t\b", re.I)
_CANCEL_PAST_EDITION_RX = re.compile(
    r"\b(?:last\s+(?:year|time|edition|month)|previous(?:ly)?|prior\s+(?:year|edition)|returns?\s+(?:in|this|next|for|on)|"
    r"returning|back\s+(?:in|this|next)|covid(?:-?19)?|pandemic|coronavirus)\b", re.I)
_CANCEL_POLICY_RX = re.compile(r"\b(?:refunds?|refunded|refundable|non-refundable|polic(?:y|ies)|"
                               r"terms\s*(?:and|&)\s*conditions|t\s*&\s*cs?|terms\s+of\s+(?:booking|registration|sale|business)|"
                               r"conditions\s+(?:of\s+(?:booking|registration|sale)|apply))\b", re.I)
# a reason that is often a rule rather than a notice ("cancelled due to insufficient bookings"): never archives, flagged
_CANCEL_DOUBT_RX = re.compile(r"\b(?:insufficient|minimum\s+numbers?|low\s+(?:numbers?|uptake|bookings?|registrations?))\b",
                              re.I)
# banner-level: the event still runs / is not cancelled / has new dates -> never archives, flagged
_CANCEL_STILL_ON_RX = re.compile(
    r"\b(?:go(?:es|ing)?\s+ahead|as\s+planned|still\s+(?:take|taking|go|going|run|running|be|being)|unaffected|"
    r"not\s+(?:be(?:en)?\s+)?(?:affected|cancell?ed|postponed)|will\s+continue|re-?scheduled|new\s+dates?)\b", re.I)
_CANCEL_LEAD_IN = (r"(?:unfortunately|regrettably|sadly|"
                   r"we\s+regret(?:\s+(?:that|to\s+(?:announce|inform\s+you|advise\s+you)\s+that))?|"
                   r"we(?:\s+are|['’]re)\s+sorry(?:\W+but|\s+to\s+(?:announce|inform\s+you|say)(?:\s+that)?)?|"
                   r"please\s+note(?:\s+that)?)\W+")
_CANCEL_EVENT_WORDS = (r"event|conference|congress|meeting|symposium|summit|course|workshop|webinar|programme|program|"
                       r"study\s+day|masterclass|master\s+class")
_CANCEL_EVENT_WORD_RX = re.compile(r"\b(?:" + _CANCEL_EVENT_WORDS + r")\b", re.I)
_CANCEL_VERB = r"has\s+(?:now\s+)?been|has\s+had\s+to\s+be|is(?:\s+now)?|was|will(?:\s+now)?\s+be"
_CANCEL_STATUS = r"cancell?ed|postponed(?:\s+indefinitely)?|indefinitely\s+postponed"
_WHOLE_EVENT_RX = re.compile(
    r"^\W*(?P<prefix>[^,:;.!?–—]{1,60}?\s*[,:;–—]\s+|[^,:;.!?–—]{1,60}?\s+-\s+)??(?P<lead>" + _CANCEL_LEAD_IN + r")?"
    r"(?:(?P<det>this|the)\s+)?(?P<ev>" + _CANCEL_EVENT_WORDS + r")\s+(?:(?P<verb>" + _CANCEL_VERB + r")\s+)?"
    r"(?P<status>" + _CANCEL_STATUS + r")\b(?P<rest>.*)$", re.I | re.S)
_NAMED_STATUS_RX = re.compile(r"\b(?:" + _CANCEL_EVENT_WORDS + r")\s+(?:(?:" + _CANCEL_VERB + r")\s+)?(?:" + _CANCEL_STATUS
                              + r")\b", re.I)
_LEADING_STATUS_RX = re.compile(r"^\W*(?:" + _CANCEL_STATUS + r")\b", re.I)
_BARE_SENTENCE_STATUS_RX = re.compile(r"^\W*(?:" + _CANCEL_STATUS + r")\W*$", re.I)
_INDEFINITE_RX = re.compile(r"\bindefinitely\b", re.I)
_SENTENCE_STATUS_RX = re.compile(r"\b(?:cancell?ed|postponed)\b", re.I)
_BANNER_MAX = 300           # Level 2: a longer "banner" block may flag, never archive
_SENTENCE_MAX = 120

# verdict priority inside one banner (and across banners for the kept flag)
_ARCHIVE_VERDICTS = ("unambiguous", "banner")
_FLAG_VERDICTS = ("policy", "postponed", "unclear")


def _cancel_sentences(text: str) -> List[str]:
    """D2-FXA (Level 2): the sentences of a banner text - split after . ! ? followed by whitespace (or the end)."""
    return [s.strip() for s in _CANCEL_SENTENCE_SPLIT_RX.split(text or "") if s and s.strip()]


def _cancel_hedged(text: str) -> bool:
    """A conditional / hedged / negated / past-edition text: never a statement that THIS event IS cancelled (D2-FXA:
    the words count anywhere in the text, not only at its start)."""
    t = text or ""
    return bool(_CANCEL_CONDITION_RX.search(t) or _CANCEL_HEDGE_RX.search(t) or _CANCEL_NEGATION_RX.search(t)
                or _CANCEL_PAST_EDITION_RX.search(t))


def _cancel_policy_wording(text: str) -> bool:
    """Refund / policy / terms wording (D2-T3)."""
    return bool(_CANCEL_POLICY_RX.search(text or ""))


def _sentence_verdict(sentence: str) -> Optional[str]:
    """D2-FXA: None | 'unambiguous' | 'banner' | 'policy' | 'postponed' | 'unclear' for ONE sentence (see the block above)."""
    s = (sentence or "").strip()
    if not s or len(s) > _SENTENCE_MAX:
        return None
    statuses = _SENTENCE_STATUS_RX.findall(s)
    if len(statuses) != 1:
        return None
    if _CANCEL_NEGATED_RX.search(s) or _cancel_hedged(s) or _SESSION_WORD_RX.search(s):
        return None
    postponed_plain = statuses[0].lower() == "postponed" and not _INDEFINITE_RX.search(s)
    m = _WHOLE_EVENT_RX.match(s)
    if m and m.group("prefix") and _CANCEL_EVENT_WORD_RX.search(m.group("prefix")):
        m = None                                    # the lead-in clause names an event: not "this" event for sure
    if not m:
        if _LEADING_STATUS_RX.match(s):
            if _cancel_policy_wording(s):
                return "policy"                     # "Cancelled: refunds will be processed automatically"
            if _BARE_SENTENCE_STATUS_RX.match(s):
                return "postponed" if postponed_plain else "banner"
            return None                             # "Cancelled: Leeds." - a list item, as before
        if _NAMED_STATUS_RX.search(s) and not _cancel_policy_wording(s):
            return "postponed" if postponed_plain else "unclear"   # "the BSG meeting has been cancelled"
        return None                                 # a general rule ("courses cancelled by us are refunded")
    if postponed_plain:
        return "postponed"
    if _cancel_policy_wording(s):
        return "policy"
    if _CANCEL_DOUBT_RX.search(s):
        return "unclear"
    verb = (m.group("verb") or "").lower()
    if verb.startswith("will") and re.search(r"\w", m.group("rest") or ""):
        return "unclear"                            # "will be cancelled ..." with more after the status word
    if m.group("det") and verb:
        return "unambiguous"
    return "banner"


def _rank(verdict: Optional[str]) -> int:
    order = _ARCHIVE_VERDICTS + _FLAG_VERDICTS
    return order.index(verdict) if verdict in order else len(order)


def _banner_verdict(text: str) -> Optional[str]:
    """D2-FXA: the verdict of one status banner - the strongest of its sentences' verdicts. An archive verdict on a banner
    longer than _BANNER_MAX, or one that also says the event still goes ahead / is not cancelled / has new dates, is
    downgraded to 'unclear' (kept + flagged). The short 'banner' shape keeps the RD6 N1 bounds on the WHOLE text (one status
    word, no session / date word, <= 120 characters): "Cancelled. York." is a list, not a banner."""
    if not text:
        return None
    vs = [v for v in (_sentence_verdict(s) for s in _cancel_sentences(text)) if v]
    if not vs:
        return None
    best = min(vs, key=_rank)
    if best == "banner" and (len(text) > _SENTENCE_MAX or len(_SENTENCE_STATUS_RX.findall(text)) != 1
                             or _SESSION_WORD_RX.search(text)):
        best = min((v for v in vs if v != "banner"), key=_rank, default=None)
        if best is None:
            return None
    if best in _ARCHIVE_VERDICTS and (len(text) > _BANNER_MAX or _CANCEL_STILL_ON_RX.search(text)):
        return "unclear"
    return best


def _event_banner(text: str) -> bool:
    """A banner text that states the WHOLE event is cancelled ('unambiguous' or the short 'banner' shape; _banner_verdict).
    Never a conditional / hedged / named-event / refund-worded status sentence."""
    return _banner_verdict(text) in _ARCHIVE_VERDICTS


def _unambiguous_event_banner(text: str) -> bool:
    """D2-T3 / D2-FXA: a banner with a sentence that states THIS whole event is cancelled (or postponed indefinitely)."""
    return _banner_verdict(text) == "unambiguous"


def _notice_with_policy_wording(text: str) -> bool:
    """D2-T3 / D2-FXA: a banner whose status sentence itself carries refund / policy wording (kept + flagged)."""
    return _banner_verdict(text) == "policy"


def _has_live_session_rows(rows: List[str]) -> bool:
    """A list / table / session row with a date from today on that is not itself cancelled: the event still runs."""
    from datetime import date as _date
    today = _date.today().isoformat()
    return any(any(d >= today for d in _row_dates(t)) and not _CANCELLED_RX.search(t) for t in rows if t)


# FX2 B1b (Level 2): the RD6 N1 live-session veto is for COURSE HUBS only. A single-date event's own "Date and time" row,
# its ticket row and its "Registrations will close on ..." row are not sessions (RSM #1596 stayed live under a "This event
# has been cancelled" banner). The veto applies only when the page lists >= 2 session rows with DIFFERENT first future dates
# (rows about tickets / pricing / deadlines / registration or booking closing / abstracts never count), or the extractor
# marks its source as a course hub (`hub=True`: ALWAYS_REDETAIL / SOURCE_TYPE 'course_hub' - then the RD6 rule as before,
# any live session row) - AND never against an unambiguous whole-event sentence ("This event has been cancelled", "This
# course has been cancelled", "The conference is cancelled").
_NOT_SESSION_ROW_RX = re.compile(
    r"\b(?:tickets?|pricing|prices?|deadlines?|early[\s-]?bird|available\s+until|abstracts?|"
    r"(?:registrations?|bookings?|booking)\s+(?:will\s+|is\s+|are\s+)?(?:close|closes|closed|closing|end|ends|deadline))\b", re.I)


def _lists_hub_sessions(rows: List[str]) -> bool:
    """>= 2 session rows (not ticket / deadline rows, not cancelled) with different first future dates."""
    from datetime import date as _date
    today = _date.today().isoformat()
    firsts = set()
    for t in rows:
        if not t or _CANCELLED_RX.search(t) or _NOT_SESSION_ROW_RX.search(t):
            continue
        fut = [d for d in _row_dates(t) if d >= today]
        if fut:
            firsts.add(fut[0])
    return len(firsts) >= 2


CANCEL_KEPT_LIVE_SESSIONS = "kept_live_sessions"
# D2-T3 (Level 2): a whole-event cancellation sentence that itself carries refund / policy wording: kept live and flagged
CANCEL_KEPT_POLICY_WORDING = "kept_policy_wording"
# D2-FXA (foreman, HIGH): a plain "postponed" notice about the event: kept live and flagged
CANCEL_KEPT_POSTPONED = "kept_postponed"
# D2-FXA (Level 2): a cancellation notice that may not be about this event / may be a rule: kept live and flagged
CANCEL_KEPT_UNCLEAR = "kept_unclear_wording"
_FLAG_VERDICT_TO_KEPT = {"policy": CANCEL_KEPT_POLICY_WORDING, "postponed": CANCEL_KEPT_POSTPONED,
                         "unclear": CANCEL_KEPT_UNCLEAR}
# verdict -> (contract_flags reason_code, the note logged / stored with the flag). Every kept verdict is flagged and reported.
CANCEL_KEPT_NOTES = {
    CANCEL_KEPT_LIVE_SESSIONS: ("hub_cancel_notice_kept_live_sessions",
                                "page shows a cancelled notice but still lists upcoming sessions; hub kept"),
    CANCEL_KEPT_POLICY_WORDING: ("cancel_notice_kept_policy_wording",
                                 "page shows a cancellation notice with refund / policy wording; kept live"),
    CANCEL_KEPT_POSTPONED: ("cancel_notice_kept_postponed",
                            "page says the event is postponed (no new date read); kept live"),
    CANCEL_KEPT_UNCLEAR: ("cancel_notice_kept_unclear_wording",
                          "page shows a cancellation notice that may not be about this event (another event named, a "
                          "low-numbers reason, or the event said to go ahead); kept live"),
}


_SUBEVENT_WORDS = {"workshop", "masterclass", "master class", "webinar", "symposium", "study day"}


def _other_event_subject(banner: str, head_text: str) -> bool:
    """D2 foreman (review note 3): True when the banner's whole-event sentence names its subject with an event word other than
    "event" ("the workshop", "Workshop cancelled") that the page's own <title>/<h1> does not use - on a conference page a
    cancelled workshop is a sub-event, so the page must not be archived (kept + flagged 'unclear'). "this <word>" and
    "the event" always refer to the page's own event."""
    for sentence in _cancel_sentences(banner or ""):
        m = _WHOLE_EVENT_RX.match((sentence or "").strip())
        if not m:
            continue
        det, ev = (m.group("det") or "").lower(), re.sub(r"\s+", " ", (m.group("ev") or "").lower())
        if det == "this" or ev not in _SUBEVENT_WORDS:
            return False                    # a whole-event word (event, conference, congress, meeting, course, ...) counts
        return not re.search(r"\b" + re.escape(ev).replace(r"\ ", r"\s+") + r"s?\b", head_text or "", re.I)
    return False


def cancel_verdict(html: Optional[str], hub: bool = False) -> Optional[str]:
    """OB-T1 (owner 2026-12-12, HIGH): None (the page says nothing about the whole event being cancelled), 'cancelled',
    CANCEL_KEPT_LIVE_SESSIONS, or (D2-T3 / D2-FXA) CANCEL_KEPT_POLICY_WORDING / CANCEL_KEPT_POSTPONED / CANCEL_KEPT_UNCLEAR
    (no archive-worthy statement, but a status banner that must not sit unnoticed: kept live and flagged).

    A whole-event statement is the page's <title> or first <h1> saying cancelled, or (RD6 N1) a top-level status banner with
    a sentence about THIS whole event (_banner_verdict 'unambiguous' / 'banner'). A COURSE HUB - `hub` (the extractor marks
    the source: ALWAYS_REDETAIL / SOURCE_TYPE 'course_hub') or (FX2 B1b) a page that lists >= 2 session rows with different
    future dates - is cancelled only when the page says so AND no upcoming session remains listed (a list / table / session
    row with a date from today on that is not itself cancelled); while one does, the hub is KEPT (CANCEL_KEPT_LIVE_SESSIONS:
    the caller keeps the row and flags it). A page that is not a marked hub is cancelled by a heading or an 'unambiguous'
    sentence; a short 'banner' ("Cancelled") on a page with >= 2 session rows is kept (and flagged)."""
    if not html or not isinstance(html, str):
        return None
    import html as _html
    def _txt(frag):
        return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", frag))).strip()
    texts = []
    try:
        m = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
        if m:
            texts.append(_txt(m.group(1)))
        m = re.search(r"<h1\b[^>]*>(.*?)</h1>", html, re.I | re.S)
        if m:
            texts.append(_txt(m.group(1)))
    except Exception:  # noqa: BLE001
        return None
    heading = any(_CANCELLED_RX.search(t) and not _CANCEL_NEGATED_RX.search(t) for t in texts if len(t) <= 300)
    try:
        banners, rows = _scan_status_blocks(html)
    except Exception:  # noqa: BLE001
        banners, rows = [], []
    head_text = " ".join(texts)
    verdicts = []
    for t in banners[:20]:
        v = _banner_verdict(t)
        if v in _ARCHIVE_VERDICTS and _other_event_subject(t, head_text):
            v = "unclear"                   # D2 foreman: "The workshop has been cancelled" on a CONFERENCE page - a sub-event
        if v:
            verdicts.append(v)
    unambiguous = "unambiguous" in verdicts
    if not heading and not any(v in _ARCHIVE_VERDICTS for v in verdicts):
        flags = [v for v in verdicts if v in _FLAG_VERDICTS]
        return _FLAG_VERDICT_TO_KEPT[min(flags, key=_rank)] if flags else None
    if hub:
        # an extractor-marked course hub: archived only when no upcoming session remains listed (owner 2026-12-12)
        return CANCEL_KEPT_LIVE_SESSIONS if _has_live_session_rows(rows) else "cancelled"
    # OB-R1 B1: NOT a marked hub - a cancelled <title>/<h1> or an unambiguous whole-event sentence always wins (a sidebar of
    # other events or a two-day programme table is not a course hub, RSM #1596 class); only an ambiguous banner ("Cancelled")
    # on a page that lists >= 2 session rows with different future dates is kept (and flagged)
    if heading or unambiguous:
        return "cancelled"
    if _lists_hub_sessions(rows):
        return CANCEL_KEPT_LIVE_SESSIONS
    return "cancelled"


def page_cancelled(html: Optional[str], hub: bool = False) -> bool:
    """True when cancel_verdict says 'cancelled' (the page says the whole event is cancelled and, for a course hub, no
    upcoming session remains listed). `hub`: the extractor marks the source as a course hub."""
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
        hub_cancel_kept = cancel_kept_code = None
        cancel_checked = False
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
                if getattr(self, "contract", False):
                    hub = (getattr(self.extractor, "ALWAYS_REDETAIL", False) is True
                           or getattr(self.extractor, "SOURCE_TYPE", None) == "course_hub")
                    verdict = cancel_verdict(self._held_page()[0], hub=hub)
                    cancel_checked = True
                    if verdict == "cancelled":
                        raise PageGone("page says the event is cancelled")
                    if verdict in CANCEL_KEPT_NOTES:
                        # OB-T1 C: a course hub is never archived while an upcoming session is still listed on its page;
                        # D2-T3 / D2-FXA: a refund-worded / postponed / unclear notice never archives. All: kept + flagged
                        cancel_kept_code, hub_cancel_kept = CANCEL_KEPT_NOTES[verdict]
                        logger.warning(f"  {title_short}: {hub_cancel_kept} ({booking_url})")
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
                merged["_cancel_kept_code"] = cancel_kept_code
            elif cancel_checked:
                # D2-FXA: the own page was checked and shows no cancellation notice - a good read clears an open flag
                merged["_cancel_checked"] = True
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
                self._discover_missing(merged, booking_url)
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
            if not merged.get("organiser_name") and _find_organiser is not None and page_html:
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
