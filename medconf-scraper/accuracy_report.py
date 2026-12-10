#!/usr/bin/env python
"""Nightly accuracy sample (Brief F5): re-read a rotating sample of live events from their own pages and compare every
stored field with what the page says. Verdicts per field: match / mismatch / unverifiable, stored in `field_checks`
(through accuracy_store). Accuracy % = match / (match + mismatch) per source and per field.

Run:
  python accuracy_report.py --sources all|14,51 [--sample-pct 5 --min 3] [--budget-seconds N] [--shard i/n]
                            [--run-id ID] [--dry-run] [--no-fail]
  python accuracy_report.py --sources all --scorecard 10        # one-off retro-check -> reports/accuracy/source_scorecards.md

Sample = rotating (rows whose last field check is oldest / never first, so every row is checked about monthly)
         + every row whose field_evidence.method is vision or llm (when that column exists)
         + every row named in the latest contradiction run (stale_detail excluded: it says "old", not "wrong").
         Forced rows are capped at --max-forced (default 25) per source, vision/llm first.
Scorecard = a fixed N rows per source (N, or 5 when the source has fewer than 10 live rows), oldest-checked first.
Gate (per source, `evaluate_source`):
  red    overall accuracy < 90 % on TWO consecutive reports, or any field < 80 % over the last 7 nights
  amber  overall accuracy < 95 % (also the first report below 90 %)
  green  otherwise;  grey = fewer than MIN_DECISIVE decisive field verdicts (not enough evidence)
Exit code 1 when any source is red (--no-fail: advisory). Scorecard runs never fail. --dry-run writes nothing to the
database; reports are still written under reports/accuracy/.

Robots.txt is respected (robots_gate.allowed / pace) and pages are fetched with the remediator's PageCache (the
existing fixed browser agent; no custom User-Agent is introduced). Ids, titles and field values only in the reports.

VERDICT MAPPING (audit check -> match / mismatch / unverifiable). The audit's own OK only proves PRESENCE for most
fields, so it never becomes `match` by itself: `match` needs the stored value to be found on the page.
  audit SUSPECT          -> mismatch      (stored value looks wrong: venue prose, nav-leak description, title city vs
                                           online, 'stored as free' with fees on the page, abstract_open with no
                                           programme) - except length-only description findings -> unverifiable
  audit MISSING          -> unverifiable  detail 'missing: ...' (completeness is coverage_report's job, not accuracy)
  audit OK / ABSENT / NA -> the local value-vs-page comparison decides (below); nothing to compare -> unverifiable/skip
  start_date / end_date  (dates are read from the event's own part of the page: text after a 'Related Events' / 'You may
                         also like' / dated 'Upcoming events' block is ignored; 3/9/2027 is month-first when the page has
                         an unambiguous month-first date such as 4/22/2029; 'A and B' is two dates, not a range)
                         match if the stored date is a page date (ISO, '12 March 2027', 'March 12, 2027', '12-14 March
                         2027', 12/03/2027); mismatch if absent but the page has other dates in the same month, or
                         the page range that begins at the stored start ends on another day; else unverifiable
  venue_name / city      match if the name (all/most words) is on the page; mismatch if absent but a labelled
                         Venue/Location/Address block names something else (and the value is not read from a
                         sub-page); else unverifiable
  event_format           match when the page markers agree (online words / in-person words); mismatch when they clearly
                         contradict; else unverifiable
  cpd_points             match if the number (or a whole multiple, multi-day) appears next to 'CPD'; mismatch if the
                         page gives other CPD numbers; else unverifiable
  abstract_deadline      match if the date sits in an abstract/submission/deadline window; mismatch if the page has such
                         windows with dates and the stored one is nowhere on the page; else unverifiable
  abstract_status        audit only: OK with abstract_open true -> match; SUSPECT -> mismatch
  pricing_tiers          tiers read from the event's own page are matched by amount (or stored evidence_text); >= half
                         found -> match, fewer -> mismatch (only when the page shows amounts); tiers read from other
                         pages, or a page with no amounts -> unverifiable; 'stored free' guard from the audit
  description            audit SUSPECT (nav-leak) -> mismatch; length-only and title-word-overlap findings -> unverifiable;
                         >= 60 % of its distinctive words on the page, or every content word supported by the page
                         (description_rewrite.unsupported_content_words) -> match; most words absent from a long page
                         -> mismatch; else unverifiable
  specialty / is_flagship / event_type are classifications with no page truth: not measured here.
"""
from __future__ import annotations

import argparse
import json
import logging
import math
import re
import sys
import time
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

import accuracy_store as acc

logger = logging.getLogger("accuracy_report")

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "reports" / "accuracy"

SAMPLE_PCT = 5.0
SAMPLE_MIN = 3
SCORECARD_N = 10
SCORECARD_SMALL_N = 5
SCORECARD_SMALL_BELOW = 10
MAX_FORCED = 25
RED_OVERALL = 90.0
RED_FIELD = 80.0
AMBER_BELOW = 95.0
MIN_DECISIVE = 5            # decisive verdicts (match + mismatch) needed before a gate fires / a source is graded
WINDOW_DAYS = 7             # rolling window for the per-field gate
HISTORY_DAYS = 14           # field_checks read for previous reports + follow-ups
REPEAT_MIN_ROWS = 2         # distinct rows with a mismatch on one field => follow-up
ROW_BUDGET_S = 60.0
DEFAULT_BUDGET_S = 3000.0
MEASURED_FIELDS = ("start_date", "end_date", "venue_name", "city", "event_format", "cpd_points", "abstract_deadline",
                   "abstract_status", "pricing_tiers", "description")
PAGE_MARKER = "_page"
CHECKED_MARKERS = ("start_date", PAGE_MARKER)   # every checked row has one of these (last-checked reads use them)
MIN_PAGE_CHARS = 200


# =====================================================================================================
# 1. page-vs-value comparison (pure)
# =====================================================================================================

@dataclass
class FieldResult:
    field: str
    verdict: str                     # match | mismatch | unverifiable
    stored: Any = None
    page: Any = None
    detail: str = ""
    method: str = "page_text"


_MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november",
     "december"])}
_MONTHS.update({k[:3]: v for k, v in list(_MONTHS.items())})
_MONTHS["sept"] = 9
_MON = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_SEP = r"\s*(?:-|–|—|to|until|&|and)\s*"
_ORD = r"(?:st|nd|rd|th)?"
_DAY = rf"(\d{{1,2}}){_ORD}"

_RX_ISO = re.compile(r"\b(20\d\d)-(\d\d)-(\d\d)\b")
_RX_DMY_RANGE_XMONTH = re.compile(rf"\b{_DAY}\s+(?:of\s+)?({_MON})\.?{_SEP}{_DAY}\s+(?:of\s+)?({_MON})\.?,?\s+(20\d\d)\b", re.I)
_RX_DMY_RANGE = re.compile(rf"\b{_DAY}{_SEP}{_DAY}\s+(?:of\s+)?({_MON})\.?,?\s+(20\d\d)\b", re.I)
_RX_DMY = re.compile(rf"\b{_DAY}\s+(?:of\s+)?({_MON})\.?,?\s+(20\d\d)\b", re.I)
_RX_MDY_RANGE_XMONTH = re.compile(rf"\b({_MON})\.?\s+{_DAY}{_SEP}({_MON})\.?\s+{_DAY},?\s+(20\d\d)\b", re.I)
_RX_MDY_RANGE = re.compile(rf"\b({_MON})\.?\s+{_DAY}{_SEP}{_DAY},?\s+(20\d\d)\b", re.I)
_RX_MDY = re.compile(rf"\b({_MON})\.?\s+{_DAY},?\s+(20\d\d)\b", re.I)
_RX_NUM = re.compile(r"\b(\d{1,2})[/.](\d{1,2})[/.](20\d\d)\b")


def _mk(y: int, m: int, d: int) -> Optional[date]:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _mon(s: str) -> int:
    k = s.lower().rstrip(".")
    return _MONTHS.get(k) or _MONTHS[k[:3]]


_LIST_SEP_RX = re.compile(r"(?i)\b(?:and)\b|&")


def numeric_convention(text: str) -> Optional[str]:
    """'mdy' / 'dmy' when the page's all-numeric dates (3/9/2027) settle which way round they are written, else None. One
    unambiguous date (the day > 12: 4/22/2029) decides for the whole page; both kinds present = no convention. Pure."""
    us = uk = 0
    for m in _RX_NUM.finditer(text or ""):
        a, b = int(m.group(1)), int(m.group(2))
        if a <= 12 < b:
            us += 1
        elif b <= 12 < a:
            uk += 1
    if us and not uk:
        return "mdy"
    if uk and not us:
        return "dmy"
    return None


def extract_dates(text: str, numeric: Optional[str] = None) -> tuple[set, list]:
    """(all dates named on the page, [(range_start, range_end)] for explicit ranges). Pure. `numeric` ('mdy' | 'dmy' | None) says how
    all-numeric dates are written; None keeps day/month first and also reads an unambiguous month/day. 'A and B' / 'A & B' name two
    dates (sessions of a series), never a range."""
    t = text or ""
    dates: set = set()
    ranges: list = []

    def add(*ds):
        for d in ds:
            if d:
                dates.add(d)

    def add_range(m, a, b):
        add(a, b)
        if a and b and not _LIST_SEP_RX.search(m.group(0)):
            ranges.append((a, b))

    for m in _RX_ISO.finditer(t):
        add(_mk(int(m.group(1)), int(m.group(2)), int(m.group(3))))
    for m in _RX_DMY_RANGE_XMONTH.finditer(t):
        y = int(m.group(5))
        add_range(m, _mk(y, _mon(m.group(2)), int(m.group(1))), _mk(y, _mon(m.group(4)), int(m.group(3))))
    for m in _RX_DMY_RANGE.finditer(t):
        y, mo = int(m.group(4)), _mon(m.group(3))
        add_range(m, _mk(y, mo, int(m.group(1))), _mk(y, mo, int(m.group(2))))
    for m in _RX_DMY.finditer(t):
        add(_mk(int(m.group(3)), _mon(m.group(2)), int(m.group(1))))
    for m in _RX_MDY_RANGE_XMONTH.finditer(t):
        y = int(m.group(5))
        add_range(m, _mk(y, _mon(m.group(1)), int(m.group(2))), _mk(y, _mon(m.group(3)), int(m.group(4))))
    for m in _RX_MDY_RANGE.finditer(t):
        y, mo = int(m.group(4)), _mon(m.group(1))
        add_range(m, _mk(y, mo, int(m.group(2))), _mk(y, mo, int(m.group(3))))
    for m in _RX_MDY.finditer(t):
        add(_mk(int(m.group(3)), _mon(m.group(1)), int(m.group(2))))
    for m in _RX_NUM.finditer(t):
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if numeric == "mdy":
            add(_mk(y, a, b))
            continue
        add(_mk(y, b, a))                 # UK day/month
        if numeric != "dmy" and a <= 12 and b > 12:
            add(_mk(y, a, b))             # unambiguous US month/day
    return dates, ranges


# ---- the event's own part of the page ---------------------------------------------------------------
# A page also lists OTHER events (a "Related Events" sidebar, "You may also like", "Upcoming events"): their dates are not the
# event's. ACEP 3080 / 4037 were flagged red because a sidebar date fell in the stored month.
MAIN_MIN_BEFORE = 300
MAIN_LOOKAHEAD = 500
_RELATED_RX = re.compile(
    r"(?i)\b(?:related\s+(?:events?|courses?|conferences?|meetings?|content|posts?|articles?)|"
    r"you\s+(?:may|might)\s+also\s+(?:like|be\s+interested(?:\s+in)?)|similar\s+events?|more\s+events?\s+like\s+this|"
    r"events?\s+you\s+(?:may|might)\s+(?:also\s+)?like)\b")
_LISTING_RX = re.compile(r"(?i)\b(?:upcoming|other|more|forthcoming|latest|featured|next)\s+(?:upcoming\s+)?events?\b")


def main_content(text: str) -> str:
    """The page text up to the first related / other-events block that lists dates. The cut exists only to keep other events'
    dates out, so a marker with no date within MAIN_LOOKAHEAD characters after it (a navigation menu entry such as "Related
    Events | Contact Us") is not a block and cuts nothing; a marker earlier than MAIN_MIN_BEFORE characters is navigation
    too. Pure."""
    t = text or ""
    cut = len(t)
    for rx in (_RELATED_RX, _LISTING_RX):
        for m in rx.finditer(t):
            if m.start() < MAIN_MIN_BEFORE or m.start() >= cut:
                continue
            if not extract_dates(t[m.end():m.end() + MAIN_LOOKAHEAD])[0]:
                continue
            cut = m.start()
            break
    return t[:cut]


def _d(v) -> Optional[date]:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str) and len(v) >= 10:
        try:
            return date.fromisoformat(v[:10])
        except ValueError:
            return None
    return None


def _norm(s: Any) -> str:
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s.lower()).split())


_STOP_TOK = {"the", "and", "of", "for", "centre", "center", "hotel", "conference", "congress", "meeting", "hall",
             "room", "suite", "university", "college", "building", "campus", "floor", "road", "street", "house"}


def _tokens(s: str) -> list[str]:
    return [w for w in _norm(s).split() if len(w) >= 3 and w not in _STOP_TOK]


def _word_in(needle_norm: str, hay_norm: str) -> bool:
    return bool(needle_norm) and re.search(r"(?<![a-z0-9])" + re.escape(needle_norm) + r"(?![a-z0-9])", hay_norm) is not None


def _cmp_date_value(d: date, dates: set) -> tuple[str, Optional[str]]:
    if d in dates:
        return "match", d.isoformat()
    same = sorted(x for x in dates if (x.year, x.month) == (d.year, d.month))
    if same:
        return "mismatch", ", ".join(x.isoformat() for x in same[:4])
    return "unverifiable", None


def check_start_date(row: dict, dates: set, ranges: list) -> Optional[FieldResult]:
    d = _d(row.get("start_date"))
    if d is None:
        return None
    v, pv = _cmp_date_value(d, dates)
    if v == "mismatch":
        # a multi-day course/series page lists many dates: the stored one being in a range's interior is fine
        if any(a <= d <= b for a, b in ranges):
            v, pv = "match", d.isoformat()
    return FieldResult("start_date", v, d.isoformat(), pv, "stored date " + ("on the page" if v == "match" else
                       "not on the page; other dates in the same month" if v == "mismatch" else "not found on the page"))


def check_end_date(row: dict, dates: set, ranges: list) -> Optional[FieldResult]:
    e, s = _d(row.get("end_date")), _d(row.get("start_date"))
    if e is None or s is None:
        return None
    starts = [(a, b) for a, b in ranges if a == s]
    if starts:
        if any(b == e for _, b in starts):
            return FieldResult("end_date", "match", e.isoformat(), e.isoformat(), "page range ends on the stored end")
        return FieldResult("end_date", "mismatch", e.isoformat(), "; ".join(f"{a}..{b}" for a, b in starts[:2]),
                           "page range from the stored start ends on another day")
    if e == s:
        sv, _ = _cmp_date_value(s, dates)
        return FieldResult("end_date", "match" if sv == "match" else "unverifiable", e.isoformat(), None,
                           "single-day event, its date is on the page" if sv == "match" else "no range to compare")
    v, pv = _cmp_date_value(e, dates)
    return FieldResult("end_date", v, e.isoformat(), pv, "stored end date " + ("on the page" if v == "match" else
                       "not on the page; other dates in the same month" if v == "mismatch" else "not found on the page"))


_LOC_LABEL_RX = re.compile(
    r"(?i)\b(?:venue|location|where|held at|held in|taking place (?:at|in))\s*[:\-–]\s*(.{3,90})")


def location_windows(text: str) -> list[str]:
    out = []
    for m in _LOC_LABEL_RX.finditer(text or ""):
        w = re.split(r"\s(?:when|date|time|price|cost|fee|register|book|contact)\b\s*[:\-–]", m.group(1))[0]
        w = re.split(r"\.\s|\s\|\s", w)[0].strip()
        if len(w) >= 3 and re.search(r"[A-Z][a-z]", w):
            out.append(w[:90])
    return out[:4]


def _elsewhere(row: dict) -> bool:
    """True when the venue/city was read from a page other than the event's own (strong sub-page evidence)."""
    ev = (row.get("venue_evidence_url") or "").rstrip("/")
    own = (row.get("source_url") or "").rstrip("/")
    return bool(ev) and ev != own


def check_place(row: dict, field: str, page_text: str, page_norm: str) -> Optional[FieldResult]:
    val = (row.get(field) or "").strip()
    if not val or (row.get("event_format") or "").lower() == "online":
        return None
    vn = _norm(val)
    if not vn:
        return None
    if _word_in(vn, page_norm):
        return FieldResult(field, "match", val, val, "name on the page")
    toks = _tokens(val)
    if len(toks) >= 2 and sum(_word_in(t, page_norm) for t in toks) / len(toks) >= 0.75:
        return FieldResult(field, "match", val, None, "most words of the name on the page")
    if len(page_text) >= 800 and not _elsewhere(row):
        wins = location_windows(page_text)
        other = []
        for w in wins:
            wn = _norm(w)
            if toks and any(_word_in(t, wn) for t in toks):
                continue
            other.append(w)
        if other and len(other) == len(wins):
            return FieldResult(field, "mismatch", val, other[0], "a labelled venue/location block names something else")
    return FieldResult(field, "unverifiable", val, None, "not found on the own page")


_ONLINE_WORDS = re.compile(r"\b(?:online|virtual|webinar|webcast|live[- ]?stream(?:ed)?|zoom|ms teams|microsoft teams)\b", re.I)
# A STATEMENT that the event itself is online (not a menu item such as "Online Learning" or a link to a webinar series).
_ONLINE_STATEMENT = re.compile(
    r"(?:\b(?:this|the)\s+(?:[\w-]+\s+){0,4}?(?:is|will be|takes place|will take place|runs?)\s+(?:an?\s+|held\s+|delivered\s+|run\s+|taught\s+)?"
    r"(?:fully\s+|entirely\s+|completely\s+)?(?:online|virtual(?:ly)?|remotely|via\s+zoom|a\s+webinar|a\s+live\s+webinar)\b"
    r"|\b(?:fully|entirely|completely)\s+(?:online|virtual)\b|\bonline[- ]only\b|\bvirtual[- ]only\b|"
    r"\b(?:held|delivered|run)\s+(?:entirely\s+|fully\s+)?(?:online|virtually)\b)", re.I)
_INPERSON_WORDS = re.compile(r"\b(?:in[- ]person|face[- ]to[- ]face|on[- ]site|onsite|venue\s*[:\-–]|congress cent(?:re|er)|"
                             r"convention cent(?:re|er))", re.I)


def check_event_format(row: dict, page_text: str) -> Optional[FieldResult]:
    fmt = (row.get("event_format") or "").lower()
    if fmt not in ("online", "in_person", "hybrid") or len(page_text) < MIN_PAGE_CHARS:
        return None
    on = len(_ONLINE_WORDS.findall(page_text))
    strong_online = _ONLINE_STATEMENT.search(page_text) is not None
    city = _norm(row.get("city"))
    inp = len(_INPERSON_WORDS.findall(page_text)) + (1 if city and _word_in(city, _norm(page_text)) else 0)
    if fmt == "online":
        if strong_online or (on >= 1 and inp == 0):
            return FieldResult("event_format", "match", fmt, "online markers", "page says the event is online/virtual")
        if inp >= 1 and on == 0:
            return FieldResult("event_format", "mismatch", fmt, "in-person markers", "page names a venue / in-person, no online words")
    elif fmt == "in_person":
        if strong_online and inp == 0:
            return FieldResult("event_format", "mismatch", fmt, "online statement", "page says the event is online/virtual only")
        if inp >= 1 and not strong_online:
            return FieldResult("event_format", "match", fmt, "in-person markers", "page says in person / names the venue or city")
    else:  # hybrid
        if on >= 1 and inp >= 1:
            return FieldResult("event_format", "match", fmt, "both markers", "page has online and in-person wording")
    return FieldResult("event_format", "unverifiable", fmt, None, "page markers inconclusive")


_CPD_NUM_RX = re.compile(r"(?<![\w#.])(\d{1,3}(?:\.\d)?)\s*(?:CPD|CME)\b|\bCPD\s*(?:credits?|points?|hours?)?\s*[:\-–=]?\s*(\d{1,3}(?:\.\d)?)\b", re.I)


def check_cpd(row: dict, page_text: str) -> Optional[FieldResult]:
    v = row.get("cpd_points")
    if not isinstance(v, (int, float)) or isinstance(v, bool) or v <= 0:
        return None
    nums = []
    for m in _CPD_NUM_RX.finditer(page_text or ""):
        try:
            nums.append(float(m.group(1) or m.group(2)))
        except ValueError:
            pass
    if not nums:
        return FieldResult("cpd_points", "unverifiable", v, None, "no CPD number on the page")
    if any(n == v or (n > 0 and v % n == 0 and v / n <= 6) for n in nums):
        return FieldResult("cpd_points", "match", v, ", ".join(f"{n:g}" for n in nums[:4]), "CPD number on the page")
    return FieldResult("cpd_points", "mismatch", v, ", ".join(f"{n:g}" for n in nums[:4]), "page gives other CPD numbers")


_ABS_KEY_RX = re.compile(r"(?i)abstract|submission|call for (?:papers|abstracts|posters)|poster|deadline|close[sd]?\b")


def check_abstract_deadline(row: dict, page_text: str, dates: set, numeric: Optional[str] = None) -> Optional[FieldResult]:
    d = _d(row.get("abstract_deadline"))
    if d is None:
        return None
    win_dates: set = set()
    for m in re.finditer(r"(?i)abstract|call for (?:papers|abstracts|posters)|submission", page_text or ""):
        w = page_text[max(0, m.start() - 160): m.end() + 260]
        wd, _ = extract_dates(w, numeric)
        win_dates |= wd
    if d in win_dates:
        return FieldResult("abstract_deadline", "match", d.isoformat(), d.isoformat(), "date next to an abstract/submission mention")
    if win_dates and d not in dates:
        return FieldResult("abstract_deadline", "mismatch", d.isoformat(), ", ".join(x.isoformat() for x in sorted(win_dates)[:4]),
                           "page abstract/submission dates do not include the stored one")
    return FieldResult("abstract_deadline", "unverifiable", d.isoformat(), None, "no abstract date to compare")


def _same_url(a: Optional[str], b: Optional[str]) -> bool:
    return (a or "").split("#")[0].rstrip("/") == (b or "").split("#")[0].rstrip("/")


def check_pricing_tiers(row: dict, tiers: list, page_text: str, page_norm: str) -> Optional[FieldResult]:
    paid = [t for t in tiers if _num(t.get("price_gbp")) and _num(t.get("price_gbp")) > 0]
    if not paid:
        return None
    own = [t for t in paid if not t.get("evidence_url") or _same_url(t.get("evidence_url"), row.get("source_url"))]
    if not own:
        return FieldResult("pricing_tiers", "unverifiable", f"{len(paid)} tiers", None, "tiers were read from another page")
    try:
        import money
        amounts = [m.amount for m in money.find_amounts(page_text or "")]
    except Exception:  # noqa: BLE001
        amounts = []
    found = 0
    for t in own:
        p = _num(t.get("price_gbp"))
        ev = _norm(t.get("evidence_text"))
        if (ev and len(ev) >= 8 and ev in page_norm) or any(abs(a - p) < 0.01 for a in amounts):
            found += 1
    if not amounts and found == 0:
        return FieldResult("pricing_tiers", "unverifiable", f"{len(own)} tiers", None, "no amounts on the own page")
    if found / len(own) >= 0.5:
        return FieldResult("pricing_tiers", "match", f"{len(own)} tiers", f"{found} found", f"{found}/{len(own)} stored amounts on the page")
    return FieldResult("pricing_tiers", "mismatch", ", ".join(f"{_num(t['price_gbp']):g} {t.get('currency') or ''}".strip() for t in own[:4]),
                       ", ".join(f"{a:g}" for a in sorted(set(amounts))[:6]), f"only {found}/{len(own)} stored amounts on the page")


def _num(v) -> Optional[float]:
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


DESC_OFF_PAGE_MIN_WORDS = 6      # unsupported content words needed before a description counts as "not about this page"
DESC_OFF_PAGE_RATIO = 0.6
DESC_OFF_PAGE_MIN_PAGE = 1500    # a thin page proves nothing about a description


def _description_grounding(row: dict, page_text: str) -> Optional[tuple[str, str]]:
    """(verdict, detail) from the content-word support rule the description writer uses (description_rewrite
    .unsupported_content_words: every content word of a sentence must occur, stem-matched, on the event's page, apart from
    function / generic-event / paraphrase words, the title's words and the row's own city / venue). None when it cannot run."""
    try:
        import description_rewrite as dr
        desc = (row.get("description") or "").strip()
        title = row.get("conference_name") or ""
        words = {w for w in re.findall(r"[a-z]{4,}", desc.lower())}
        bad = dr.unsupported_content_words(desc, page_text, title, dr._row_words(row))
    except Exception as e:  # noqa: BLE001 - a helper bug must not turn a description red
        logger.debug("description grounding unavailable: %s", e)
        return None
    if not bad:
        return "match", "every content word of the description is supported by the event's page"
    if len(bad) >= DESC_OFF_PAGE_MIN_WORDS and words and len(bad) / len(words) >= DESC_OFF_PAGE_RATIO \
            and len(page_text or "") >= DESC_OFF_PAGE_MIN_PAGE:
        return "mismatch", f"{len(bad)} of its {len(words)} words are not on the event's page (e.g. {', '.join(bad[:4])})"
    return "unverifiable", f"{len(bad)} content word(s) not on the page ({', '.join(bad[:3])}); may be rewritten"


def check_description(row: dict, page_norm: str, page_text: Optional[str] = None) -> Optional[FieldResult]:
    desc = (row.get("description") or "").strip()
    if not desc:
        return None
    toks = sorted({w for w in _norm(desc).split() if len(w) >= 5})
    if len(toks) < 8:
        return FieldResult("description", "unverifiable", desc[:120], None, "too few distinctive words to compare")
    ratio = sum(1 for w in toks if w in set(page_norm.split())) / len(toks)
    if ratio >= 0.6:
        return FieldResult("description", "match", desc[:120], None, f"{ratio:.0%} of its words are on the page")
    if page_text:
        g = _description_grounding(row, page_text)
        if g:
            return FieldResult("description", g[0], desc[:120], None, g[1])
    return FieldResult("description", "unverifiable", desc[:120], None, f"only {ratio:.0%} of its words on the page (may be rewritten)")


# ---- audit integration -----------------------------------------------------------------------------

def _audit_results(row: dict, tiers: list, page_text: str, page_html: Optional[str], source: dict) -> dict:
    """{field: FieldVerdict} from remediator/audit.py's per-field checks (read-only reuse). check_pricing is called only
    when tiers exist (its early branch: the 'stored as free' guard), because with no tiers it launches a browser probe."""
    out: dict = {}
    try:
        from remediator import audit
    except Exception as e:  # noqa: BLE001
        logger.warning("audit module unavailable: %s", e)
        return out
    pairs = [("description", audit.check_description), ("venue_name", audit.check_venue_name),
             ("city", audit.check_city), ("event_format", audit.check_event_format),
             ("cpd_points", audit.check_cpd_points), ("abstract_status", audit.check_abstract_status)]
    for name, fn in pairs:
        try:
            out[name] = fn(row, page_text, page_html, source)
        except Exception as e:  # noqa: BLE001
            logger.debug("audit check %s crashed on %s: %s", name, row.get("id"), e)
    if tiers:
        try:
            out["pricing_tiers"] = audit.check_pricing(row, page_text, page_html, source, tiers, None)
        except Exception as e:  # noqa: BLE001
            logger.debug("audit pricing check crashed on %s: %s", row.get("id"), e)
    return out


def map_audit(field: str, fv) -> Optional[FieldResult]:
    """audit FieldVerdict -> FieldResult for the statuses that are decisive on their own (SUSPECT, MISSING)."""
    status = getattr(fv, "status", None)
    reason = getattr(fv, "reason", "") or ""
    stored = getattr(fv, "db_value", None)
    ev = getattr(fv, "page_evidence", None)
    if status == "SUSPECT":
        if field == "description" and re.search(r"^(?:Too (?:short|long)|Description shares no distinctive token)", reason):
            # length-only findings, and the audit's title-word-overlap heuristic: a genuine programme text ("ALS has been
            # developed ...") often shares no word with a title like "Recertification (Advanced Life Support)". That is no
            # evidence the text is wrong; the page-based check in check_description decides.
            return FieldResult(field, "unverifiable", stored, ev, "audit: " + reason, "audit")
        return FieldResult(field, "mismatch", stored, ev, "audit: " + reason, "audit")
    if status == "MISSING":
        return FieldResult(field, "unverifiable", stored, ev, "missing: " + reason, "audit")
    return None


def check_row(row: dict, tiers: list, page_text: str, page_html: Optional[str], source: dict,
              audit_fn: Optional[Callable] = None) -> list[FieldResult]:
    """All field verdicts for one event. A page that could not be read gives ONE `_page` unverifiable result."""
    text = page_text or ""
    if len(text) < MIN_PAGE_CHARS or re.search(r"(?i)just a moment|access denied|enable javascript and cookies|verify you are human", text[:600]):
        return [FieldResult(PAGE_MARKER, "unverifiable", None, None, "page unreadable or challenged", "fetch")]
    # dates come from the event's own part of the page, read in the page's own numeric convention (ACEP writes 3/9/2027 = 9 March)
    own_text = main_content(text)
    numeric = numeric_convention(text)
    dates, ranges = extract_dates(own_text, numeric)
    pn = _norm(text)
    results: dict[str, FieldResult] = {}
    for fn in (lambda: check_start_date(row, dates, ranges), lambda: check_end_date(row, dates, ranges),
               lambda: check_place(row, "venue_name", text, pn), lambda: check_place(row, "city", text, pn),
               lambda: check_event_format(row, text), lambda: check_cpd(row, text),
               lambda: check_abstract_deadline(row, own_text, dates, numeric),
               lambda: check_pricing_tiers(row, tiers, text, pn), lambda: check_description(row, pn, text)):
        try:
            r = fn()
        except Exception as e:  # noqa: BLE001 - one comparator must never lose the row
            logger.debug("comparator crashed on %s: %s", row.get("id"), e)
            continue
        if r:
            results[r.field] = r
    audit = (audit_fn or _audit_results)(row, tiers, text, page_html, source)
    for field, fv in audit.items():
        mapped = map_audit(field, fv)
        if mapped is None:
            # audit OK: abstract_open with an abstract programme on the page is a presence proof of the stored flag
            if field == "abstract_status" and getattr(fv, "status", None) == "OK" and row.get("abstract_open") is True \
                    and "abstract_status" not in results:
                results[field] = FieldResult(field, "match", "abstract_open=true", None, "page has an abstract programme", "audit")
            continue
        cur = results.get(field)
        if mapped.verdict == "mismatch" or cur is None:
            results[field] = mapped
        elif mapped.verdict == "unverifiable" and cur.verdict == "unverifiable" and field not in ("pricing_tiers",):
            results[field] = mapped
    if "start_date" not in results:
        results["start_date"] = FieldResult("start_date", "unverifiable", row.get("start_date"), None, "no start date stored")
    order = {f: i for i, f in enumerate(MEASURED_FIELDS)}
    return sorted(results.values(), key=lambda r: order.get(r.field, 99))


# =====================================================================================================
# 2. sample selection (pure)
# =====================================================================================================

def target_count(n_live: int, pct: float, min_n: int) -> int:
    return min(n_live, max(min_n, math.ceil(n_live * pct / 100.0)))


def select_sample(rows: list[dict], last_checked: dict, forced: dict, pct: float, min_n: int,
                  max_forced: int = MAX_FORCED) -> list[dict]:
    """Rotating sample for one source. rows = live rows with a source_url; last_checked = {id: iso timestamp};
    forced = {id: priority} (lower first; vision/llm rows before contradiction rows). Returns forced rows (capped)
    followed by the oldest-checked / never-checked rows up to the target count (forced rows count toward it)."""
    rows = [r for r in rows if r.get("source_url")]
    n = target_count(len(rows), pct, min_n)
    by_id = {r["id"]: r for r in rows}
    forced_ids = sorted((i for i in forced if i in by_id), key=lambda i: (forced[i], i))[:max_forced]
    chosen = [by_id[i] for i in forced_ids]
    taken = set(forced_ids)
    rest = sorted((r for r in rows if r["id"] not in taken), key=lambda r: (last_checked.get(r["id"]) or "", r["id"]))
    for r in rest:
        if len(chosen) >= max(n, len(forced_ids)):
            break
        chosen.append(r)
    return chosen


def scorecard_count(n_live: int, n: int = SCORECARD_N) -> int:
    """Fixed N per source: N, or 5 when the source has fewer than 10 live rows (never more than it has)."""
    k = SCORECARD_SMALL_N if n_live < SCORECARD_SMALL_BELOW else n
    return min(n_live, k)


def select_scorecard(rows: list[dict], last_checked: dict, n: int = SCORECARD_N) -> list[dict]:
    rows = sorted((r for r in rows if r.get("source_url")), key=lambda r: (last_checked.get(r["id"]) or "", r["id"]))
    return rows[:scorecard_count(len(rows), n)]


def shard_sources(source_ids: list[int], shard: Optional[str]) -> list[int]:
    """`i/n` (0-based i): every n-th source of the sorted list."""
    ids = sorted(source_ids)
    if not shard:
        return ids
    m = re.fullmatch(r"(\d+)/(\d+)", shard.strip())
    if not m or int(m.group(2)) < 1 or int(m.group(1)) >= int(m.group(2)):
        raise ValueError(f"bad --shard {shard!r}; expected i/n with 0 <= i < n")
    i, n = int(m.group(1)), int(m.group(2))
    return ids[i::n]


# =====================================================================================================
# 3. aggregation and gate (pure)
# =====================================================================================================

def aggregate(verdict_rows: Iterable[dict]) -> dict:
    """{source_id: {"fields": {field: {match, mismatch, unverifiable, accuracy}}, "match", "mismatch", "decisive",
    "accuracy", "rows": n distinct conference ids, "unreadable": n}} from field_checks-shaped dicts."""
    per: dict = {}
    rows_seen: dict = defaultdict(set)
    unreadable: dict = defaultdict(set)
    for v in verdict_rows:
        sid = v.get("source_id")
        s = per.setdefault(sid, {"fields": {}, "match": 0, "mismatch": 0})
        rows_seen[sid].add(v.get("conference_id"))
        if v["field"] == PAGE_MARKER:
            unreadable[sid].add(v.get("conference_id"))
            continue
        f = s["fields"].setdefault(v["field"], {"match": 0, "mismatch": 0, "unverifiable": 0})
        f[v["verdict"]] += 1
        if v["verdict"] in ("match", "mismatch"):
            s[v["verdict"]] += 1
    for sid, s in per.items():
        for f in s["fields"].values():
            d = f["match"] + f["mismatch"]
            f["accuracy"] = round(100.0 * f["match"] / d, 1) if d else None
        s["decisive"] = s["match"] + s["mismatch"]
        s["accuracy"] = round(100.0 * s["match"] / s["decisive"], 1) if s["decisive"] else None
        s["rows"] = len(rows_seen[sid])
        s["unreadable"] = len(unreadable[sid])
    return per


def evaluate_source(cur: Optional[dict], prev: Optional[dict], window: Optional[dict] = None) -> tuple[str, list[str]]:
    """(status, reasons) with status red | amber | green | grey.
    cur = aggregate entry of this report; prev = aggregate entry of the previous report (None = none);
    window = aggregate entry over the last 7 nights (current included) for the per-field gate (default: cur)."""
    reasons: list[str] = []
    if not cur or cur.get("decisive", 0) < MIN_DECISIVE:
        return "grey", [f"fewer than {MIN_DECISIVE} decisive field verdicts"]
    status = "green"
    win = window or cur
    for name, f in sorted((win.get("fields") or {}).items()):
        d = f["match"] + f["mismatch"]
        if d >= MIN_DECISIVE and f["accuracy"] is not None and f["accuracy"] < RED_FIELD:
            status = "red"
            reasons.append(f"field {name} {f['accuracy']:.0f}% < {RED_FIELD:.0f}% over {d} verdicts")
    acc_now = cur["accuracy"]
    if acc_now is not None and acc_now < RED_OVERALL:
        prev_bad = (prev is not None and prev.get("decisive", 0) >= MIN_DECISIVE
                    and prev.get("accuracy") is not None and prev["accuracy"] < RED_OVERALL)
        if prev_bad:
            status = "red"
            reasons.append(f"overall {acc_now:.1f}% < {RED_OVERALL:.0f}% on two consecutive reports "
                           f"(previous {prev['accuracy']:.1f}%)")
        else:
            reasons.append(f"overall {acc_now:.1f}% < {RED_OVERALL:.0f}% (first report below the line)")
            if status != "red":
                status = "amber"
    elif acc_now is not None and acc_now < AMBER_BELOW and status == "green":
        status = "amber"
        reasons.append(f"overall {acc_now:.1f}% < {AMBER_BELOW:.0f}%")
    return status, reasons


def previous_reports(history: list[dict], current_run_id: str) -> dict:
    """{source_id: aggregate entry of that source's most recent EARLIER nightly report}. history = field_checks rows
    (any age); scorecard runs (run_id starting 'score') are not reports."""
    runs: dict = defaultdict(lambda: defaultdict(list))   # sid -> run_id -> rows
    latest: dict = defaultdict(dict)                       # sid -> run_id -> max checked_at
    for h in history:
        rid = h.get("run_id")
        if rid == current_run_id or str(rid).startswith("score"):
            continue
        sid = h.get("source_id")
        runs[sid][rid].append(h)
        latest[sid][rid] = max(latest[sid].get(rid, ""), str(h.get("checked_at") or ""))
    out = {}
    for sid, by_run in runs.items():
        rid = max(latest[sid], key=lambda r: latest[sid][r])
        out[sid] = aggregate(by_run[rid]).get(sid)
    return out


def repeated_mismatches(rows: Iterable[dict], min_rows: int = REPEAT_MIN_ROWS) -> list[dict]:
    """Follow-up list: (source, field) with mismatches on at least `min_rows` distinct events."""
    seen: dict = defaultdict(set)
    sample: dict = {}
    for r in rows:
        if r.get("verdict") == "mismatch" and r.get("field") != PAGE_MARKER:
            k = (r.get("source_id"), r["field"])
            seen[k].add(r.get("conference_id"))
            sample.setdefault(k, r)
    out = []
    for (sid, field), ids in sorted(seen.items(), key=lambda kv: (-len(kv[1]), str(kv[0]))):
        if len(ids) >= min_rows:
            s = sample[(sid, field)]
            out.append({"source_id": sid, "field": field, "rows": sorted(i for i in ids if i is not None),
                        "example_stored": s.get("stored_value"), "example_page": s.get("page_value")})
    return out


# =====================================================================================================
# 4. IO: data loading, page fetching, the run
# =====================================================================================================

ROW_COLS = ("id,source_id,conference_name,event_type,event_format,start_date,end_date,venue_name,city,cpd_points,"
            "abstract_open,abstract_deadline,abstract_deadline_note,description,source_url,is_on_demand,is_flagship,"
            "specialty,venue_evidence_url")


def load_live_rows(client, source_id: int) -> list[dict]:
    cols = ROW_COLS + ",field_evidence"
    rows = acc.fetch_all(client, "conferences", cols, filters=[("eq", "source_id", source_id), ("eq", "archived", False)],
                         missing_ok=True)
    if not rows:                       # column field_evidence may not exist yet: read without it
        rows = acc.fetch_all(client, "conferences", ROW_COLS,
                             filters=[("eq", "source_id", source_id), ("eq", "archived", False)])
    return rows


def forced_priorities(rows: list[dict], contradiction_ids: set) -> dict:
    """{id: priority}: 0 = vision/llm evidence, 1 = named in the latest contradiction run."""
    out: dict = {}
    for r in rows:
        fe = r.get("field_evidence")
        if isinstance(fe, dict) and any(isinstance(v, dict) and v.get("method") in ("vision", "llm") for v in fe.values()):
            out[r["id"]] = 0
        elif r["id"] in contradiction_ids:
            out[r["id"]] = 1
    return out


def load_last_checked(client, source_ids: list[int], days: int = 90) -> dict:
    since = (acc.utcnow() - timedelta(days=days)).isoformat()
    rows = acc.fetch_all(client, "field_checks", "id,conference_id,checked_at", order="id",
                         filters=[("in", "field", list(CHECKED_MARKERS)), ("gte", "checked_at", since),
                                  ("in", "source_id", source_ids)])
    out: dict = {}
    for r in rows:
        cid = r.get("conference_id")
        if cid is not None and str(r["checked_at"]) > out.get(cid, ""):
            out[cid] = str(r["checked_at"])
    return out


def load_contradiction_ids(client) -> dict[int, set]:
    """{source_id: row ids} named in the latest contradiction run (stale_detail excluded)."""
    _, rows = acc.latest_contradiction_run(client)
    out: dict = defaultdict(set)
    for r in rows:
        if r.get("source_id") and r.get("reason_code") != "stale_detail":
            out[r["source_id"]].update(r.get("row_ids") or [])
    return out


class PageFetcher:
    """Robots-respecting page reads through the remediator's PageCache. get(row) -> (text, html, note)."""

    def __init__(self, row_budget: float = ROW_BUDGET_S):
        self.row_budget = row_budget
        self._cache = None

    def __enter__(self):
        from remediator.fetcher import PageCache
        self._cache = PageCache()
        self._cache.__enter__()
        return self

    def __exit__(self, *a):
        if self._cache is not None:
            self._cache.__exit__(*a)

    def get(self, row: dict) -> tuple[str, Optional[str], str]:
        url = row.get("source_url") or ""
        if not url.startswith(("http://", "https://")):
            return "", None, "no_url"
        try:
            import robots_gate
            if not robots_gate.allowed(url):
                return "", None, "robots_disallowed"
            robots_gate.pace(url)
        except Exception as e:  # noqa: BLE001
            # A robots helper bug must NOT become a fetch without the check (security review V1b L7): no request is made, the row
            # is recorded unreadable ('robots_error'), and the error is a WARNING with the class name only.
            logger.warning("robots gate error (%s): row %s not fetched", type(e).__name__, row.get("id"))
            return "", None, "robots_error"
        try:
            from remediator import audit
            with audit._wallclock(self.row_budget, f"row {row.get('id')}"):
                text = self._cache.get(url) or ""
                html = self._cache.get_html(url)
            return text, html, "ok" if text else "empty"
        except BaseException as e:  # noqa: BLE001 - BudgetExceeded derives from BaseException
            if isinstance(e, (KeyboardInterrupt, SystemExit)):
                raise
            try:
                from remediator import audit
                audit._discard_browser(self._cache)
            except Exception:  # noqa: BLE001
                pass
            return "", None, f"budget_or_error:{type(e).__name__}"


_TIER_COLS = "id,conference_id,tier_label,price_gbp,currency,evidence_url"


def load_tiers(client, conference_ids: list) -> list[dict]:
    """The tiers of the sampled events, WITH `evidence_text` when the column exists (security review V1b L8: it was never selected,
    so check_pricing_tiers' evidence-text match path was dead and every tier fell back to amount matching alone). Feature-detected:
    before migration 20261208 the column is missing, the read raises a missing-schema error and the old column set is used."""
    flt = [("in", "conference_id", list(conference_ids))]
    try:
        return acc.fetch_all(client, "pricing_tiers", _TIER_COLS + ",evidence_text", filters=flt, missing_ok=False)
    except Exception as e:  # noqa: BLE001
        if not acc.is_missing_schema(e):
            raise
        logger.info("pricing_tiers.evidence_text not available yet; matching tiers by amount only")
        return acc.fetch_all(client, "pricing_tiers", _TIER_COLS, filters=flt)


def check_source(client_rows: list[dict], tiers_by_conf: dict, source: dict, fetch: Callable[[dict], tuple],
                 run_id: str, method_tag: str, deadline: Optional[float], now: Optional[datetime] = None) -> tuple[list[dict], list[int]]:
    """Check the given sample rows. Returns (field_checks rows, ids deferred because the budget ran out)."""
    out: list[dict] = []
    deferred: list[int] = []
    S = acc.Store
    for row in client_rows:
        if deadline is not None and time.time() >= deadline:
            deferred.append(row["id"])
            continue
        text, html, note = fetch(row)
        results = check_row(row, tiers_by_conf.get(row["id"], []), text, html, source)
        if results and results[0].field == PAGE_MARKER and note not in ("ok", "empty"):
            results[0].detail = f"page not read: {note}"
        for r in results:
            out.append(S.field_check_row(run_id, row["id"], row.get("source_id"), r.field, r.verdict, r.stored, r.page,
                                         r.detail, f"{method_tag}:{r.method}", now))
    return out, deferred


# ---- report ---------------------------------------------------------------------------------------

def render_markdown(title: str, run_id: str, per_source: dict, names: dict, statuses: dict, mismatches: list[dict],
                    titles: dict, followups: list[dict], deferred: dict, dry_run: bool, stored: str) -> str:
    def f(v):
        return "n/a" if v is None else f"{v:.0f}%"
    lines = [f"## {title} ({run_id}){' [dry run]' if dry_run else ''}", "", f"Storage: {stored}", ""]
    reds = [s for s, (st, _) in statuses.items() if st == "red"]
    ambers = [s for s, (st, _) in statuses.items() if st == "amber"]
    lines += [f"**Gate:** {'RED' if reds else 'ok'} - {len(reds)} red, {len(ambers)} amber, "
              f"{sum(1 for st, _ in statuses.values() if st == 'green')} green, "
              f"{sum(1 for st, _ in statuses.values() if st == 'grey')} grey (not enough evidence)", ""]
    head = "| id | source | status | rows | decisive | accuracy | " + " | ".join(MEASURED_FIELDS) + " | unreadable | notes |"
    lines += [head, "|" + "---|" * (head.count("|") - 1)]
    for sid in sorted(per_source, key=lambda s: (s is None, s)):
        a = per_source[sid]
        st, why = statuses.get(sid, ("grey", []))
        cells = [f(a["fields"].get(fld, {}).get("accuracy")) for fld in MEASURED_FIELDS]
        note = "; ".join(why)[:140] + (f"; deferred {len(deferred[sid])}" if deferred.get(sid) else "")
        lines.append(f"| {sid} | {names.get(sid, '')} | {st} | {a['rows']} | {a['decisive']} | {f(a['accuracy'])} | "
                     + " | ".join(cells) + f" | {a['unreadable']} | {note} |")
    if deferred:
        lines += ["", "**Deferred (budget ran out; checked first next run):** "
                  + ", ".join(f"source {sid}: {len(ids)} row(s)" for sid, ids in sorted(deferred.items()))]
    if followups:
        lines += ["", "**Follow-up (repeated mismatch on one field):**", ""]
        for fu in followups:
            lines.append(f"- source {fu['source_id']} ({names.get(fu['source_id'], '')}) field `{fu['field']}`: rows "
                         f"{', '.join(map(str, fu['rows'][:10]))}; e.g. stored `{fu['example_stored']}` vs page `{fu['example_page']}`")
    if mismatches:
        lines += ["", "**Mismatches in this report:**", ""]
        for m in mismatches[:150]:
            lines.append(f"- source {m['source_id']} row {m['conference_id']} ({titles.get(m['conference_id'], '')[:50]}) "
                         f"`{m['field']}`: stored `{m['stored_value']}` vs page `{m['page_value']}` - {m['detail']}")
        if len(mismatches) > 150:
            lines.append(f"- ... {len(mismatches) - 150} more in the JSON report")
    return "\n".join(lines) + "\n"


def run(client, *, source_ids: list[int], run_id: str, dry_run: bool, out_dir: Path, sample_pct: float = SAMPLE_PCT,
        min_n: int = SAMPLE_MIN, scorecard: Optional[int] = None, budget_s: float = DEFAULT_BUDGET_S,
        max_forced: int = MAX_FORCED, fetcher_factory: Optional[Callable] = None, today: Optional[date] = None) -> dict:
    t0 = time.time()
    today = today or date.today()
    sources = {s["id"]: s for s in acc.fetch_all(client, "scraper_sources", "id,source_name,society,active")}
    store = acc.Store(client, dry_run=dry_run)
    contradiction_ids = load_contradiction_ids(client) if scorecard is None else {}
    last_checked = load_last_checked(client, source_ids)
    since = (acc.utcnow() - timedelta(days=HISTORY_DAYS)).isoformat()
    history = acc.fetch_all(client, "field_checks",
                            "run_id,checked_at,conference_id,source_id,field,verdict,stored_value,page_value",
                            filters=[("gte", "checked_at", since), ("in", "source_id", source_ids)])
    fetch_cm = (fetcher_factory or PageFetcher)()
    all_rows: list[dict] = []
    titles: dict = {}
    deferred: dict = {}
    sampled: dict = {}
    with fetch_cm as fetcher:
        for idx, sid in enumerate(source_ids):
            src = sources.get(sid) or {"id": sid}
            live = load_live_rows(client, sid)
            titles.update({r["id"]: r.get("conference_name") or "" for r in live})
            if scorecard is not None:
                sample = select_scorecard(live, last_checked, scorecard)
            else:
                sample = select_sample(live, last_checked, forced_priorities(live, contradiction_ids.get(sid, set())),
                                       sample_pct, min_n, max_forced)
            if not sample:
                continue
            ids = [r["id"] for r in sample]
            tiers = load_tiers(client, ids)
            tbc: dict = defaultdict(list)
            for t in tiers:
                tbc[t["conference_id"]].append(t)
            left = max(1, len(source_ids) - idx)
            remaining = budget_s - (time.time() - t0)
            deadline = time.time() + max(30.0, remaining / left) if remaining > 0 else time.time()
            rows, defer = check_source(sample, tbc, src, fetcher.get if hasattr(fetcher, "get") else fetcher, run_id,
                                       "scorecard" if scorecard is not None else "nightly", deadline)
            all_rows += rows
            sampled[sid] = len(ids)
            if defer:
                deferred[sid] = defer
            logger.warning("source %s: %d rows sampled, %d verdicts, %d deferred", sid, len(ids), len(rows), len(defer))

    store.insert_field_checks(all_rows)
    if dry_run:
        stored = f"dry run: nothing written ({store.would_write['field_checks']} field_checks rows would be)"
    elif "field_checks" in store.skipped_tables:
        stored = "field_checks table missing (migration not applied): not stored"
    else:
        stored = f"{store.written['field_checks']} field_checks rows written"

    per_source = aggregate(all_rows)
    prev = previous_reports(history, run_id)
    window_cut = (acc.utcnow() - timedelta(days=WINDOW_DAYS)).isoformat()
    window_rows = [h for h in history if h.get("run_id") != run_id and str(h.get("checked_at")) >= window_cut] + all_rows
    windows = aggregate(window_rows)
    statuses = {sid: evaluate_source(per_source[sid], prev.get(sid), windows.get(sid)) for sid in per_source}
    mismatches = [r for r in all_rows if r["verdict"] == "mismatch"]
    followups = repeated_mismatches([h for h in history if h.get("run_id") != run_id] + all_rows)
    followups = [f for f in followups if f["source_id"] in per_source]
    names = {sid: (sources.get(sid) or {}).get("source_name") or "" for sid in per_source}
    is_card = scorecard is not None
    title = "Source scorecards" if is_card else f"Accuracy report {today.isoformat()}"
    md = render_markdown(title, run_id, per_source, names, statuses, mismatches, titles, followups, deferred, dry_run, stored)
    red = any(st == "red" for st, _ in statuses.values())
    result = {"run_id": run_id, "date": today.isoformat(), "dry_run": dry_run, "scorecard": is_card, "red": red,
              "stored": stored, "sampled": sampled, "deferred": {str(k): v for k, v in deferred.items()},
              "sources": {str(sid): {**per_source[sid], "status": statuses[sid][0], "reasons": statuses[sid][1],
                                     "name": names.get(sid)} for sid in per_source},
              "mismatches": mismatches, "follow_ups": followups, "seconds": round(time.time() - t0, 1)}
    out_dir.mkdir(parents=True, exist_ok=True)
    if is_card:
        stem = "source_scorecards" + ("_dryrun" if dry_run else "")
    else:
        stem = f"accuracy-{today.isoformat()}-{run_id}" + ("-dryrun" if dry_run else "")
    (out_dir / f"{stem}.md").write_text(md)
    (out_dir / f"{stem}.json").write_text(json.dumps(result, indent=2, default=str))
    result["markdown"], result["report_path"] = md, str(out_dir / f"{stem}.md")
    return result


def parse_sources(arg: str, client) -> list[int]:
    if arg.strip().lower() == "all":
        rows = acc.fetch_all(client, "scraper_sources", "id,active", filters=[("eq", "active", True)])
        return sorted(r["id"] for r in rows)
    return sorted({int(x) for x in re.split(r"[,\s]+", arg.strip()) if x})


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sources", default="all", help="all | comma separated source ids")
    ap.add_argument("--sample-pct", type=float, default=SAMPLE_PCT)
    ap.add_argument("--min", dest="min_n", type=int, default=SAMPLE_MIN)
    ap.add_argument("--scorecard", type=int, nargs="?", const=SCORECARD_N, default=None,
                    help="retro-check: N events per source (5 when < 10 live rows); writes source_scorecards.md")
    ap.add_argument("--budget-seconds", type=float, default=DEFAULT_BUDGET_S)
    ap.add_argument("--shard", default=None, help="i/n (0-based): every n-th source")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--max-forced", type=int, default=MAX_FORCED)
    ap.add_argument("--dry-run", action="store_true", help="write nothing to the database")
    ap.add_argument("--no-fail", action="store_true", help="advisory: exit 0 even when a source is red")
    ap.add_argument("--out-dir", default=str(OUT_DIR))
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    try:
        client = acc.get_client()
    except KeyError:
        print("ERROR: SUPABASE_URL / SUPABASE_KEY not set", file=sys.stderr)
        return 2
    try:
        ids = shard_sources(parse_sources(args.sources, client), args.shard)
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    run_id = args.run_id or acc.new_run_id("score" if args.scorecard is not None else "acc")
    res = run(client, source_ids=ids, run_id=run_id, dry_run=args.dry_run, out_dir=Path(args.out_dir),
              sample_pct=args.sample_pct, min_n=args.min_n, scorecard=args.scorecard, budget_s=args.budget_seconds,
              max_forced=args.max_forced)
    print(res["markdown"])
    for sid, s in res["sources"].items():
        if s["status"] == "red":
            print(f"RED source {sid} ({s['name']}): " + "; ".join(s["reasons"]))
    if res["scorecard"] or args.no_fail:
        return 0
    return 1 if res["red"] else 0


if __name__ == "__main__":
    sys.exit(main())
