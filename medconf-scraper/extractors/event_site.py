"""Fees from an event's OWN congress site, for societies whose listing only points at it (EADV 81, ESE 163).

The society's card or page links the congress site, and the fees sit on that site's registration page, one click further
than the event page reaches. Two readers use this module, each naming the link it trusts;
nothing here runs for any other source.

  * registration_links(html, base)   the site's own links to a registration / fees page, best first;
  * fee_tables(html, year, start)     every ticket table of such a page -> FeeRead(tiers, state);
  * picture_table(words, start)       the same table when the site publishes it only as a picture (OCR words).

A table is read whole or not at all. Refused: a price cell that is not one amount in a printed currency, a price column
without a heading, two different prices under one label. Left out: rows that are no ticket (accompanying person,
exhibitor, dinner) and tables that list anything but "ticket type | price | price" (a course menu with day and time
columns). FeeRead.state is 'other_edition' when the page's own price dates belong to an earlier edition: congress sites
keep last time's fees up for months, and those are not this event's prices.
"""
import html as _html
import re
import time
from datetime import date, timedelta
from typing import Any, Dict, List, NamedTuple, Optional, Tuple
from urllib.parse import urljoin, urlparse

import money
import robots_gate
from logger import logger

from .base import HUMAN_CHECK_HOSTS
from .http_fetch import DEFAULT_USER_AGENT, _fetch_via_browser, fetch_html
from .pricing_map import PricingMap
from .tribe_events import html_to_lines
from .wordpress_generic import find_dates

OK, NONE, OTHER_EDITION, UNCLEAR, UNDATED = "ok", "none", "other_edition", "unclear", "undated"
# the reader has shown that this event has no published fees yet: a stored earlier edition's set goes (with its copy)
NO_FEES_YET = PricingMap(location="none", notes="the page still shows an earlier edition's fees")
# price dates older than this before the event belong to an earlier edition (early-bird windows open 9-15 months ahead)
_EDITION_DAYS = 480
MAX_PAGES = 4


class FeeRead(NamedTuple):
    tiers: List[Dict[str, Any]]
    state: str
    url: str = ""


# ---- text helpers --------------------------------------------------------------------------------------------------
_DROP_RE = re.compile(r"(?is)<!--.*?-->|<(script|style|noscript|template|svg)\b.*?</\1\s*>")
_FOOTNOTE_RE = re.compile(r"(?is)<sup\b[^>]*>.*?</sup\s*>")


def plain(fragment: str) -> str:
    text = _html.unescape(re.sub(r"<[^>]+>", " ", fragment or ""))
    return re.sub(r"\s+", " ", re.sub(r"[\u200b-\u200d\ufeff]", "", text)).strip()


def page_lines(html: str) -> List[str]:
    # a line break in the HTML source is only a space
    return html_to_lines(re.sub(r"(?<=[^>\s])[ \t]*\n\s*(?=[^<\s])", " ", _DROP_RE.sub(" ", html or "")))


def one_date(text: str) -> Optional[date]:
    """The one date a heading names ("Until 31 October, 2026", "April 30 (Fri), 2027"), else None."""
    # find_dates leaves deadline wording out on purpose ("until 10 March 2027" is not an event date), so it goes first
    text = re.sub(r"(?i)\((?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\)|\b(?:until|by|before|from|up to|deadline)\b:?", " ", text or "")
    text = re.sub(r"(?i)(?<=\d)\s*(?:st|nd|rd|th)\b", "", text)
    found = [d for d in find_dates(text, date(2000, 1, 1)) if not d["range"]]
    return date.fromisoformat(found[0]["start"]) if len(found) == 1 else None


# ---- the site's registration page ----------------------------------------------------------------------------------
_REG_TEXT_RE = re.compile(r"(?i)\bregist(?:er|ration)s?\b|\bfees?\b|\bparticipants\b")
_REG_PATH_RE = re.compile(r"(?i)regist|fees?\b")
_NOT_REG_RE = re.compile(
    r"(?i)log-?in|sign-?in|newsletter|group|accommodation|hotel|travel|visa|grant|sponsor|exhibit|press|media|interest|abstract|"
    r"deadline|opening|social|faq|terms|cancel|policy|domestic|/events/|google\.com|\.(?:pdf|ics|jpe?g|png)\b")


def _host(url: str) -> str:
    return re.sub(r"^www\.", "", (urlparse(url).hostname or "").lower())


def registration_links(html: str, base: str) -> List[str]:
    """Same-site links to the registration / fees page, the most telling first."""
    if not urlparse(base).path:
        base += "/"
    scored: Dict[str, int] = {}
    for m in re.finditer(r"""(?is)<a\b[^>]*\bhref\s*=\s*["']([^"'#][^"']*)["'][^>]*>(.*?)</a\s*>""", _DROP_RE.sub(" ", html or "")):
        url = urljoin(base, _html.unescape(m.group(1)).strip()).split("#")[0]
        text = plain(m.group(2))
        if _host(url) != _host(base) or url.rstrip("/") == base.split("#")[0].rstrip("/"):
            continue
        where = url[len(base.split("?")[0]):] if url.startswith(base.split("?")[0]) else urlparse(url).path + "?" + urlparse(url).query
        if not (_REG_TEXT_RE.search(text) or _REG_PATH_RE.search(where)) or _NOT_REG_RE.search(f"{text} {where}"):
            continue
        score = (4 * bool(re.search(r"(?i)\bfees?\b", f"{text} {where}")) + 3 * bool(re.search(r"(?i)\bindividual|\binternational(?: participants)?$", text))
                 + 2 * bool(re.fullmatch(r"(?i)registrations?", text)) + bool(re.search(r"(?i)regist", where)))
        scored[url] = max(score, scored.get(url, 0))
    return [u for u, _s in sorted(scored.items(), key=lambda kv: -kv[1])]


# ---- ticket tables -------------------------------------------------------------------------------------------------
_TABLE_RE = re.compile(r"(?is)<table\b[^>]*>(.*?)</table\s*>")
_ROW_RE = re.compile(r"(?is)<tr\b[^>]*>(.*?)</tr\s*>")
_CELL_RE = re.compile(r"(?is)<t[dh]\b([^>]*)>(.*?)</t[dh]\s*>")
_NO_PRICE_RE = re.compile(r"(?i)^(?:|-+|\u2013|\u2014|n/?a|not available|tbc|tba)$")
_NOT_TICKET_RE = re.compile(
    r"(?i)\baccompany|\bexhibitor\b(?!\))|\bsponsor(?:s|ed)?\b(?<!non-sponsor)(?<!non sponsor)|\bdinner\b|\bgala\b|\breception\b|\bnetworking event\b|"
    r"\baccommodation\b|\bpress\b|\bcertificate\b")
_GENERIC_HEAD_RE = re.compile(
    r"(?i)^(?:registration|course|congress|conference|delegate)?\s*(?:fees?|prices?|rates?|cost)$|^(?:categor(?:y|ies)|classification|role|registration type)$")
_EARLY_RE = re.compile(r"(?i)\bearly\b|\bpre-?registration\b|\badvance\b")
_BY_RE = re.compile(r"(?i)\b(?:until|by|before|up to|to|deadline)\b|~")


def _span(attrs: str, name: str) -> int:
    m = re.search(rf"""(?i)\b{name}\s*=\s*["']?(\d+)""", attrs)
    return min(max(int(m.group(1)), 1), 60) if m else 1


def _grid(table: str) -> List[List[str]]:
    """The table's cells as HTML, merged cells repeated into every place they cover."""
    grid: List[List[str]] = []
    pending: Dict[Tuple[int, int], str] = {}
    for r, row in enumerate(_ROW_RE.findall(table)):
        out: List[str] = []
        for attrs, body in _CELL_RE.findall(row):
            while (r, len(out)) in pending:
                out.append(pending.pop((r, len(out))))
            for _ in range(_span(attrs, "colspan")):
                for k in range(1, _span(attrs, "rowspan")):
                    pending[(r + k, len(out))] = body
                out.append(body)
        while (r, len(out)) in pending:
            out.append(pending.pop((r, len(out))))
        if any(plain(c) for c in out):
            grid.append(out)
        else:
            grid.append([])                 # keeps the row numbers of merged cells right
    return [g for g in grid if g]


def _price(cell: str, currency: str) -> Optional[Tuple[float, str]]:
    """(amount, currency) when the cell is exactly one amount with a currency (its own, or the table's), else None."""
    text = plain(cell).strip(" *")
    m = money.parse_amount(text, context=currency or None)
    if m is None or not m.currency or m.high is not None or m.amount < 0:
        return None
    if re.sub(r"[\s*]", "", text[:m.span[0]] + text[m.span[1]:]):
        return None
    return float(m.amount), m.currency


def label(cell: str) -> str:
    """A ticket type as printed, without footnote marks; ticket types that share one cell are joined with " / "."""
    parts = [plain(p).strip(" *\u2020\u2021:") for p in re.split(r"(?i)<br\s*/?>|</(?:p|li|div|span)\s*>", _FOOTNOTE_RE.sub(" ", cell))]
    parts = ["Other" if p.lower() in ("etc", "etc.", "others") else p for p in parts if p]
    if len(parts) > 1 and not all(re.search(r"(?i)\bmember\b", p) for p in parts):
        parts = [" ".join(parts)]            # one name set over several lines / spans
    if parts == ["PA"]:
        return "PA (physician assistant)"    # two letters alone say nothing to a reader, nor to the ticket-name check
    return re.sub(r"\s+", " ", " / ".join(parts)).strip(" *\u2020\u2021:")


class _Column(NamedTuple):
    name: str
    early: bool
    deadline: Optional[str]
    dates: Tuple[date, ...]


def column(cells: List[str]) -> _Column:
    """A price column from its heading cells: "Early Bird Rates Until 31st October, 2026" -> ("Early Bird Rates", early,
    2026-10-31). The dates it names say which edition the table is for."""
    names: List[str] = []
    deadline = None
    dates: List[date] = []
    for text in dict.fromkeys(plain(_FOOTNOTE_RE.sub(" ", c)) for c in cells):
        if not text:
            continue
        cut = re.search(r"(?i)[(\[]|\b(?:until|by|from|before|up to)\s+\d|~|\bdeadline\b", text)
        name = (text[:cut.start()] if cut else text).strip(" *:-\u2013,(")
        if cut:
            tail = text[cut.start():]
            for y in re.findall(r"(?<!\d)(20\d\d)(?!\d)", tail):
                dates.append(date(int(y), 12, 31))
            last = one_date(re.sub(r"(?i)^.*?(\d{1,2} \w+)\s*[\u2013-]\s*(?=\d)", "", tail))
            if last:
                dates = [last]
                if _BY_RE.search(tail) or re.search(r"[\u2013-]", tail):
                    deadline = last
        if name and not _GENERIC_HEAD_RE.match(name) and not one_date(name):
            names.append(name)
    name = " ".join(names)
    if not re.fullmatch(r"(?i)(?:mid|full|member|reduced) rates?", name):
        name = re.sub(r"(?i)\s+(?:course\s+)?(?:fees?|rates?)$", "", name).strip()
    if name.isupper() or name.istitle():
        name = name[:1].upper() + name[1:].lower()
    early = bool(_EARLY_RE.search(name))
    return _Column(name, early, deadline.isoformat() if early and deadline else None, tuple(dates))


def other_edition(dates, start: date) -> bool:
    """True when the price dates belong to an earlier edition than the event starting on `start`."""
    return bool(dates) and max(dates) < start - timedelta(days=_EDITION_DAYS - 365) and (
        max(dates) < start - timedelta(days=_EDITION_DAYS) or max(dates).year < start.year and start - max(dates) > timedelta(days=300))


_GROUP_RE = re.compile(r"(?i)^(.{3,40}?\b(?:ticket|registration|pass))\s+includes:?$")


def _table_name(above: List[str]) -> str:
    """The ticket this table prices, when the page sells several ("1-day ticket includes" above each table)."""
    for ln in reversed(above[-25:]):
        m = _GROUP_RE.match(ln)
        if m:
            return m.group(1)[:1].upper() + m.group(1)[1:].lower()
        if money.parse_amount(ln) and re.search(r"[\u20ac$\u00a3]|\b[A-Z]{3}\b", ln):
            return ""                         # the previous table
    return ""


def fee_tables(html: str, start: date, default_currency: str = "", page_deadline: Optional[str] = None) -> FeeRead:
    """Every ticket table of a registration page (see the module text)."""
    html = _DROP_RE.sub(" ", html or "")
    tiers: List[Dict[str, Any]] = []
    seen_tables = set()
    stale = False
    for t in _TABLE_RE.finditer(html):
        rows = _grid(t.group(1))
        prices = [[_price(c, default_currency) for c in r] for r in rows]
        first = next((i for i, p in enumerate(prices) if any(p[1:])), None)
        if first is None:
            continue                          # dates, programme, bank details
        key = tuple(tuple(plain(c) for c in r) for r in rows)
        if key in seen_tables:
            continue                          # the phone copy of the same table
        seen_tables.add(key)
        width = len(rows[first])
        cols = sorted({j for p in prices[first:] for j, x in enumerate(p) if x})
        body = rows[first:]
        if first == 0 or cols != list(range(1, width)) or any(len(r) != width for r in body):
            if any(plain(c) for r in body for j, c in enumerate(r) if j and j not in cols and len(r) == width) or first == 0:
                continue                      # a menu with day / time columns, or a list without headings: not tickets
            return FeeRead([], UNCLEAR)
        heads = [column([r[j] for r in rows[:first] if len(r) == width]) for j in cols]
        if other_edition([d for h in heads for d in h.dates], start):
            stale = True
            continue
        if len(cols) > 1 and len({h.name.lower() for h in heads}) != len(cols):
            return FeeRead([], UNCLEAR)
        group = _table_name(page_lines(html[:t.start()]))
        for r, p in zip(body, prices[first:]):
            who = label(r[0])
            if not who:
                return FeeRead([], UNCLEAR)
            if _NOT_TICKET_RE.search(who):
                continue
            for j, h in zip(cols, heads):
                if p[j] is None:
                    if _NO_PRICE_RE.match(plain(r[j])):
                        continue
                    return FeeRead([], UNCLEAR)
                tiers.append(tier([group, who, h.name], p[j][0], p[j][1], h.early,
                                  h.deadline or (page_deadline if h.early else None)))
    return _whole(tiers, stale)


def _whole(tiers: List[Dict[str, Any]], stale: bool = False) -> FeeRead:
    prices: Dict[str, float] = {}
    for t in tiers:
        if prices.setdefault(t["tier_label"].lower(), t["price_gbp"]) != t["price_gbp"]:
            return FeeRead([], UNCLEAR)       # one label, two prices: the tables were not told apart
    if tiers:
        return FeeRead(list({t["tier_label"].lower(): t for t in tiers}.values()), OK)
    return FeeRead([], OTHER_EDITION if stale else NONE)


def tier(parts: List[str], amount: float, currency: str, early: bool = False, deadline: Optional[str] = None) -> Dict[str, Any]:
    return {"tier_label": " \u00b7 ".join(p for p in parts if p)[:200], "price_gbp": float(amount), "currency": currency,
            "is_early_bird": early, "early_bird_deadline": deadline if early else None}


# ---- a ticket table published as a picture -------------------------------------------------------------------------
_PIC_PRICE_RE = re.compile(r"^(?:\u20ac\s?(\d{2,4})|(\d{2,4})\s?\u20ac)$")


def _bands(values: List[float], gap: float) -> List[float]:
    out: List[List[float]] = []
    for v in sorted(values):
        if out and v - out[-1][-1] <= gap:
            out[-1].append(v)
        else:
            out.append([v])
    return [sum(g) / len(g) for g in out]


def read_picture(png: bytes, start: date) -> FeeRead:
    """picture_table on a PNG, with whichever text recogniser this machine has (fee_picture_ocr); 'none' without one."""
    from . import fee_picture_ocr as ocr
    backend = ocr.available_backend()
    if backend is None:
        logger.info("event site: the fees are a picture and this machine has no text recogniser - stored prices kept")
        return FeeRead([], NONE)
    try:
        img = ocr._image_from(png)
        if backend == "apple":
            words = ocr._apple_words(img)
        else:
            # Tesseract misses black text on a coloured heading; a black-only copy of the picture shows it
            words = ocr._ocr_words(img.point(lambda p: 0 if p < 100 else 255))
            for w in ocr._ocr_words(img):
                if not any(abs(o["x"] - w["x"]) < max(12, w["h"]) and abs(o["y"] - w["y"]) < w["h"] for o in words):
                    words.append(w)
            words = [w for w in words if w["conf"] >= 50]
    except Exception as e:  # noqa: BLE001 - an unreadable picture is "no price", never a failed event
        logger.warning(f"event site: fee picture not read ({type(e).__name__}: {e})")
        return FeeRead([], UNCLEAR)
    return picture_table(words, start)


def picture_table(words: List[Dict[str, Any]], start: date) -> FeeRead:
    """A euro ticket table from OCR words ({text, conf, left, width, x, y, h}): prices in straight columns, headings
    above them, ticket types to their left. Every row must have a price in every column, each read with confidence."""
    found = [(w, float(m.group(1) or m.group(2))) for w in words for m in [_PIC_PRICE_RE.match(w["text"].strip())] if m]
    euros = [w for w in words if "\u20ac" in w["text"]]
    if len(found) < 4 or len(euros) != len(found) or any(w["conf"] < 50 for w, _a in found):
        return FeeRead([], UNCLEAR if euros else NONE)
    h = sorted(w["h"] for w, _a in found)[len(found) // 2]
    xs, ys = _bands([w["x"] for w, _a in found], 2 * h), _bands([w["y"] for w, _a in found], h)
    if len(found) != len(xs) * len(ys) or len(xs) < 2 or len(ys) < 2:
        return FeeRead([], UNCLEAR)
    half = (xs[1] - xs[0]) / 2
    top = (ys[0] - (ys[1] - ys[0]) / 2)

    def text(ws):
        lines: List[List[Dict[str, Any]]] = []
        for w in sorted(ws, key=lambda w: w["y"]):
            if lines and abs(w["y"] - lines[-1][0]["y"]) < h * 0.6:
                lines[-1].append(w)
            else:
                lines.append([w])
        return " ".join(w["text"] for ln in lines for w in sorted(ln, key=lambda w: w["x"]))

    heads = [column([re.sub(r"(?i)\ball taxes included\b", " ", text([w for w in words if w["y"] < top and abs(w["x"] - x) < half]))]) for x in xs]
    if len({c.name.lower() for c in heads if c.name}) != len(xs):
        return FeeRead([], UNCLEAR)
    if other_edition([d for c in heads for d in c.dates], start):
        return FeeRead([], OTHER_EDITION)
    tiers = []
    for i, y in enumerate(ys):
        lo = y - (y - ys[i - 1] if i else ys[1] - ys[0]) / 2
        hi = y + ((ys[i + 1] - y) if i + 1 < len(ys) else (y - ys[i - 1])) / 2
        ws = [w for w in words if lo < w["y"] < hi and w["x"] < xs[0] - half]
        if not re.search(r"[A-Za-z]{3}", text(ws)):
            return FeeRead([], UNCLEAR)
        # "PARAMEDIC" over "Nurse, podiatrist, ...": the ticket type is the part in capitals, the rest explains it
        name = text([w for w in ws if w["text"].isupper()]) or text(ws)
        name = " ".join(x if x in ("IDS",) else x.lower() for x in name.split())
        name = name[:1].upper() + name[1:]
        if _NOT_TICKET_RE.search(name):
            continue
        for j, x in enumerate(xs):
            amount = [a for w, a in found if abs(w["x"] - x) <= 2 * h and abs(w["y"] - y) <= h]
            if len(amount) != 1:
                return FeeRead([], UNCLEAR)
            tiers.append(tier([name, heads[j].name], amount[0], "EUR", heads[j].early, heads[j].deadline))
    return _whole(tiers)


_DEADLINE_LINE_RE = re.compile(r"(?i)^early[ -]?(?:bird )?registration deadline\s*:\s*(.{8,40})$")


def read_pages(pages: List[Tuple[str, str]], start: date, default_currency: str = "") -> FeeRead:
    """The first of `pages` ([(url, html)]) whose ticket tables are for this edition. A page with euro / dollar / pound
    amounts that never names the event's year is 'undated': most likely last time's, so not read, but no proof either."""
    last = FeeRead([], NONE)
    for url, html in pages:
        lines = page_lines(html)
        text = " ".join(lines)
        if re.search(r"[\u20ac$\u00a3]\s?\d|\d\s?\u20ac", text) and str(start.year) not in text:
            last = FeeRead([], UNDATED, url)
            continue
        early = next((one_date(m.group(1)) for m in map(_DEADLINE_LINE_RE.match, lines) if m), None)
        read = fee_tables(html, start, default_currency, early.isoformat() if early and early < start else None)
        if read.tiers:
            return read._replace(url=url)
        if read.state != NONE:
            last = read._replace(url=url)
    return last


# ---- fetching and evidence -----------------------------------------------------------------------------------------
OTHER_DIRECTORIES = {"medicmess.com"}      # another directory of events is never a source or a proof here, even where an organiser links to it


def get(url: str, browser: Any = None) -> Optional[str]:
    if urlparse(url).netloc.removeprefix("www.") in OTHER_DIRECTORIES:
        return None
    if not robots_gate.allowed(url):
        logger.info(f"event site: not read, robots.txt disallows it ({url})")
        return None
    if urlparse(url).path.lower().endswith(".pdf"):
        return _pdf(url)
    if any(h in urlparse(url).netloc for h in HUMAN_CHECK_HOSTS):
        logger.info(f"event site: not read, the site asks visitors for a human check ({url})")
        return None
    body = fetch_html(url, browser=browser)
    return body if body and len(body) > 200 else None


def _pdf(url: str) -> Optional[str]:
    """A PDF's text, one <p> to a line."""
    from safe_fetch import fetch_validated
    from .abstract_classifier import pdf_bytes_to_text
    verdict, _final, body, _enc, _status = fetch_validated(url, deadline=time.monotonic() + 30, max_bytes=8_000_000)
    if verdict != "ok" or not body or body[:4] != b"%PDF":
        return None
    return "".join(f"<p>{_html.escape(ln)}</p>\n" for ln in pdf_bytes_to_text(body).split("\n"))


def shown(url: str, page: Any, selector: str, **agent: Any) -> str:
    """A page that fills itself in with scripts, once `selector` is there; "" when it cannot be read. `user_agent=None`: the
    browser gives its own name; `scroll=True`: the part comes only when it is scrolled into view."""
    if page is None or not robots_gate.allowed(url):
        return ""
    return _fetch_via_browser(url, page, expect_selector=selector, **agent) or ""


def picture_png(url: str, page_url: str, page: Any) -> Optional[bytes]:
    """A picture of the page's own site drawn at double size on white in a separate, script-free browser tab -> PNG bytes."""
    if _host(url) != _host(page_url) or not robots_gate.allowed(url):
        return None
    context = None
    try:
        context = page.context.browser.new_context(user_agent=DEFAULT_USER_AGENT, java_script_enabled=False, viewport={"width": 1700, "height": 1000}, device_scale_factor=2)
        tab = context.new_page()
        tab.set_content(f'<body style="margin:0;background:#fff"><img src="{_html.escape(url, quote=True)}" style="width:1600px">',
                        wait_until="load", timeout=30_000)
        img = tab.locator("img")
        if (img.bounding_box() or {}).get("height", 0) < 200:
            return None                        # not loaded, or a banner
        return img.screenshot(type="png", timeout=30_000)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"event site: fee picture not drawn ({type(e).__name__}: {e})")
        return None
    finally:
        if context is not None:
            context.close()


def give_evidence(out: Dict[str, Any], url: str, identity: str, text: str) -> None:
    out.setdefault("_evidence_texts", []).append({"url": url, "identity": identity, "kind": "structured", "text": text})


def free_line(lines: List[str]) -> Optional[str]:
    """The page's own statement that the event costs nothing, when it prints no price at all; else None."""
    if any(re.search(r"[\u20ac$\u00a3]\s?\d|\d\s?\u20ac", ln) for ln in lines):
        return None
    for ln in lines:
        m = re.match(r"(?i)register for free$|registration is free for this (?:webinar|event|course)\b", ln)
        if m:
            return m.group(0)
    return None


def own_verdict(reader: Any, read: FeeRead) -> None:
    """What the shared pricing steps may still do for this event after `read` of its own fee page (call for every event: the
    settings are per event). ok: nothing, the prices are read. other_edition: nothing, and the stored ones are last time's.
    undated: nothing, the stored ones stay. Otherwise the reader found no fee page it knows and they run as before."""
    reader.PRICING_MAP = NO_FEES_YET if read.state == OTHER_EDITION and not read.tiers else None
    reader.PRICING_READER_ONLY = bool(read.tiers) or read.state == UNDATED
    reader.DISCOVERY_ENABLED = type(reader).DISCOVERY_ENABLED and (bool(read.tiers) or read.state not in (OTHER_EDITION, UNDATED))


def set_tiers(out: Dict[str, Any], tiers: List[Dict[str, Any]], url: str, identity: str) -> None:
    """The prices and, for the save check, this reader's own record of them: on the page a price can sit several lines
    from its column heading."""
    for t in tiers:
        t["evidence_url"], t["evidence_identity"] = url, identity
    out["pricing_tiers"] = tiers
    rows = [f"{t['tier_label']}: {t['currency']} {t['price_gbp']:,.2f}"
            + (f" (until {date.fromisoformat(t['early_bird_deadline']):%-d %B %Y})" if t["early_bird_deadline"] else "") for t in tiers]
    give_evidence(out, url, identity, "Registration fees\n" + "\n".join(rows))
