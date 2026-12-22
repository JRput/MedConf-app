"""The shared pricing step (pricing fix, Dec 2026): follow a source's PricingMap, read its fees, nothing else.

`read_prices(pmap, page_html, page_url)` returns a PriceRead:
  tiers     tier dicts ready for the usual write path (tier_label, price_gbp, currency, is_early_bird,
            early_bird_deadline, evidence_url, evidence_identity)
  complete  True when the mapped place was read (an empty list then means "no prices there");
            False when it could not be read (fetch failed, link missing, format not read yet) - the caller keeps
            the stored prices
  pages     evidence.CapturedPage for every extra page read, so the data contract can quote the amounts
  notes     short audit lines for the run log

It never guesses: no link is followed and no document opened unless the map names it, and it writes only prices.
Never raises."""
from __future__ import annotations

import contextlib
import contextvars
import html as _html
import logging
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Callable, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

from extractors.pricing_map import NOT_YET_READ, PricingMap

logger = logging.getLogger("medconf-scraper")

FETCH_TIMEOUT_S = 20.0


@dataclass
class PriceRead:
    location: str
    tiers: List[dict] = field(default_factory=list)
    complete: bool = False
    pages: list = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    event: dict = field(default_factory=dict, repr=False)
    # The step REFUSED something it saw as unsafe (a hidden price tab, one label at two prices, AI rows the page does
    # not print, another event's booking page, a bot check, a fee page that moved, a failed picture read): the old
    # reader made exactly these mistakes, so its result must not fill in for this read (llm_agent fallback)
    refused: bool = False

    def summary(self) -> dict:
        return {"location": self.location, "complete": self.complete, "tiers": len(self.tiers),
                "notes": self.notes[:6], **({"refused": True} if self.refused else {})}


_REFUSALS: "contextvars.ContextVar[Optional[List[str]]]" = contextvars.ContextVar("pricing_step_refusals", default=None)


def _refused(why: str) -> None:
    """Record a refusal from a helper that has no PriceRead (read_prices turns it into res.refused + a note)."""
    got = _REFUSALS.get()
    if got is not None:
        got.append(why)


def _refuse(res: "PriceRead", note: str) -> None:
    res.refused = True
    res.notes.append(note)


NOT_FOUND = "__pricing_step_not_found__"   # fetch result: the page answered 404/410 (it does not exist)


def _default_fetch(url: str):
    """(final_url, html) or None: one GET following redirects, behind robots.txt, body <= 2 MB, read within
    FETCH_TIMEOUT_S, error / bot-block pages refused. The final URL lets the step refuse a fee page that moved."""
    try:
        import robots_gate
        if not robots_gate.allowed(url):
            logger.info(f"  pricing step: robots.txt disallows {url}")
            return None
        robots_gate.pace(url)
    except Exception:  # noqa: BLE001 - robots check unavailable: be conservative
        return None
    try:
        import time
        import httpx
        from extractors import http_fetch
        limit, deadline = 2_000_000, time.monotonic() + FETCH_TIMEOUT_S
        with httpx.Client(timeout=FETCH_TIMEOUT_S, follow_redirects=True,
                          headers=dict(getattr(http_fetch, "DEFAULT_HEADERS", {}) or {})) as c:
            with c.stream("GET", url) as r:
                buf = bytearray()
                for chunk in r.iter_bytes():
                    buf += chunk
                    if len(buf) > limit or time.monotonic() > deadline:
                        return None
                if r.status_code in (404, 410):
                    return NOT_FOUND
                if r.status_code >= 400:
                    return None
                text = bytes(buf).decode(r.encoding or "utf-8", errors="replace")
                looks = getattr(http_fetch, "_looks_blocked", None)
                if looks and looks(r.status_code, text):
                    return None
                return str(r.url), text
    except Exception as e:  # noqa: BLE001
        logger.info(f"  pricing step: fetch failed {url}: {type(e).__name__}")
        return None


def _same_address(a: str, b: str) -> bool:
    """Same page for redirect purposes: http/https, a leading www. and a trailing slash do not count."""
    pa, pb = urlparse(a or ""), urlparse(b or "")
    return (_host(a) == _host(b) and (pa.path.rstrip("/") or "/") == (pb.path.rstrip("/") or "/")
            and pa.query == pb.query)


_HIDDEN_CLASS = re.compile(r"(?:^|\s)(?:hidden|d-none|is-hidden|visually-hidden|sr-only|screen-reader-text)(?:\s|$)", re.I)
_HIDDEN_STYLE = re.compile(r"(?:display\s*:\s*none|visibility\s*:\s*hidden)", re.I)


def _is_hidden(attrs: dict) -> bool:
    return ("hidden" in attrs or str(attrs.get("aria-hidden") or "").lower() == "true"
            or bool(_HIDDEN_CLASS.search(attrs.get("class") or "")) or bool(_HIDDEN_STYLE.search(attrs.get("style") or "")))


def _drop_hidden(html: str, keep_root: bool = False) -> str:
    """The HTML without elements a reader does not see (hidden attribute, aria-hidden, display:none, a 'hidden' class).
    `keep_root`: the part is a mapped section whose own root may be a hidden (inactive) tab panel - keep that root."""
    sp = _Spans(html)
    cut, end = [], -1
    for k, (tag, attrs, st, en, _p) in enumerate(sp.els):
        if en is None or st < end:
            continue                                   # inside an element already cut
        if keep_root and k == 0 and st <= 0 and en >= len(html.rstrip()) - 1:
            continue
        if _is_hidden(attrs):
            cut.append((st, en))
            end = en
    if not cut:
        return html
    out, pos = [], 0
    for st, en in cut:
        out.append(html[pos:st])
        pos = en
    out.append(html[pos:])
    return "".join(out)


def _host(u: str) -> str:
    h = (urlparse(u or "").hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}


def _norm_text(t: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(t or "")).strip().lower()


class _Spans(HTMLParser):
    """Element spans [start, end) by character offset, with attrs and parent index. Tolerant of unclosed tags."""

    def __init__(self, html: str):
        super().__init__(convert_charrefs=False)
        self.src = html
        self._lines = [0]
        for m in re.finditer("\n", html):
            self._lines.append(m.end())
        self.els: list = []          # [tag, attrs, start, end, parent]
        self._stack: list = []
        try:
            self.feed(html)
            self.close()
        except Exception:  # noqa: BLE001
            pass
        for i in self._stack:
            self.els[i][3] = len(html)

    def _off(self) -> int:
        line, col = self.getpos()
        return self._lines[line - 1] + col

    def handle_starttag(self, tag, attrs):
        parent = self._stack[-1] if self._stack else None
        self.els.append([tag, dict(attrs), self._off(), None, parent])
        if tag in _VOID:
            self.els[-1][3] = self._off() + len(self.get_starttag_text() or "")
        else:
            self._stack.append(len(self.els) - 1)

    def handle_startendtag(self, tag, attrs):
        parent = self._stack[-1] if self._stack else None
        start = self._off()
        self.els.append([tag, dict(attrs), start, start + len(self.get_starttag_text() or ""), parent])

    def handle_endtag(self, tag):
        for k in range(len(self._stack) - 1, -1, -1):
            if self.els[self._stack[k]][0] == tag:
                end = self._off()
                end = self.src.find(">", end) + 1 or end
                for i in self._stack[k:]:
                    self.els[i][3] = end
                del self._stack[k:]
                return

    def text(self, i: int) -> str:
        tag, _a, st, en, _p = self.els[i]
        return re.sub(r"<[^>]+>", " ", self.src[st:en])


def _section_html(html: str, section: str) -> Optional[str]:
    """The HTML of the part of the page `section` names, matched on its visible text (entities decoded, whitespace and
    case ignored): the panel a tab / link controls (aria-controls, href="#id"); for a heading, everything up to the next
    heading of the same or a higher level; otherwise the element that contains the matched label (an accordion's
    <details>, a panel with a title). None when the text is not on the page."""
    if not html or not section:
        return None
    want = _norm_text(section)
    sp = _Spans(html)
    hits = [i for i, e in enumerate(sp.els) if e[3] is not None and _norm_text(sp.text(i)) == want]
    if not hits:
        return None
    i = min(hits, key=lambda k: sp.els[k][3] - sp.els[k][2])             # the innermost element with that text
    tag, attrs, st, en, parent = sp.els[i]
    # a tab / link label (the matched element or one of its two nearest ancestors): the panel it controls
    k, target = i, None
    for _ in range(3):
        a = sp.els[k][1]
        href = a.get("href") or ""
        target = a.get("aria-controls") or (href[1:] if href.startswith("#") and len(href) > 1 else None)
        if target or sp.els[k][4] is None:
            break
        k = sp.els[k][4]
    if target:
        for e in sp.els:
            if e[1].get("id") == target and e[3]:
                return html[e[2]:e[3]]
        return None
    m = re.fullmatch(r"h([1-6])", tag)
    if m:
        level = int(m.group(1))
        nxt = re.compile(r"<h([1-%d])\b" % level, re.I).search(html, en)
        stop = nxt.start() if nxt else len(html)
        if parent is not None and sp.els[parent][3]:
            stop = min(stop, sp.els[parent][3])
        return html[en:stop]
    if parent is not None and sp.els[parent][3]:
        return html[sp.els[parent][2]:sp.els[parent][3]]
    return None


def _anchors(html: str, base: str):
    for m in re.finditer(r"(?is)<a\b[^>]*\bhref\s*=\s*[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", html or ""):
        text = re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()
        yield urljoin(base, _html.unescape(m.group(1)).strip()), text


def _target_url(pmap: PricingMap, html: str, page_url: str) -> Optional[str]:
    base = f"{urlparse(page_url).scheme}://{urlparse(page_url).netloc}"
    for tpl in pmap.url_patterns:
        return tpl.format(url=page_url.rstrip("/"), base=base)
    wanted = [w.lower() for w in pmap.link_texts]
    for href, text in _anchors(html, page_url):
        if text.lower() in wanted and href.startswith(("http://", "https://")):
            return href.split("#")[0]
    return None


_SECTION_MARK = "<h2>Registration fees</h2>"
_SECTION_PREFIX = "Registration fees · "


def _tables(html: str, pmap: PricingMap, in_section: bool = False) -> List[dict]:
    """Fee tables. Inside a mapped section the map has already said "these are the fees", so the shared parser gets a
    fee heading in front of the section (it otherwise reads only tables under a fee-worded heading or header row)."""
    from extractors.pricing_tables import parse_pricing_tables
    if not in_section:
        return parse_pricing_tables(html, default_currency=pmap.default_currency or "", allow_zero=True,
                                    plain_fallback=False)
    tiers = parse_pricing_tables(_SECTION_MARK + html, default_currency=pmap.default_currency or "", allow_zero=True,
                                 plain_fallback=False)
    # The added heading is ours, not the organiser's: never let it become part of a ticket label (it would make every
    # stored label look new, e.g. "Registration fees · Standard Fee" against the stored "Standard Fee").
    for t in tiers:
        for key in ("tier_label", "_grid_row_label"):
            label = str(t.get(key) or "")
            if label.startswith(_SECTION_PREFIX):
                t[key] = label[len(_SECTION_PREFIX):].strip()
    return tiers


def _lines(html: str, pmap: PricingMap) -> List[dict]:
    """'Label: £N' / 'Label £N' fee lines (the remediator's strict labelled-line reader: one amount per label, the
    currency printed with the amount, side charges refused)."""
    import evidence as _ev
    from remediator.fixers.pricing import labelled_fee_tiers
    text = _NOTE_AFTER_AMOUNT.sub(r"\1", _amount_first_lines(_ev.text_from_html(html)))
    text = _DOT_LEADER.sub(": ", text.translate(_ZERO_WIDTH))
    if getattr(pmap, "line_groups", False):
        text, groups = _grouped_lines(text)
    else:
        groups = []
    tiers = labelled_fee_tiers(text)
    if tiers and _unread_fee_lines(text, tiers):
        # a 'label: amount' line the strict reader could not take (a label over its word limit: "Pair registration
        # (neurosurgery and otolaryngology – head and neck surgery). . . $4,000") would make the read a partial set that
        # looks complete: give nothing, so the AI reader (map's ai) or the society's own reader takes the page
        logger.info("  pricing step: fee lines left unread beside read ones; lines read dropped")
        return []
    for t in tiers:                        # "1-Day ticket - Members" -> "1-Day ticket · Members"
        label = str(t.get("tier_label") or "")
        for g in groups:
            if label.startswith(g + _GROUP_JOIN):
                t["tier_label"] = f"{g} · {label[len(g) + len(_GROUP_JOIN):]}"
                break
    return tiers


# round 2 (19 Dec 2026): a worded note in brackets after a line's amount ("Members: £50.00 (Refundable within 10 days
# of attendance)", BSG) is not part of the price; only a bracket of words with no currency sign and no VAT / tax word is
# dropped, so a VAT bracket "£295.00 (£354.00)" is untouched. The label still decides whether the line is a ticket.
_NOTE_AFTER_AMOUNT = re.compile(r"((?:[£€$]|GBP|EUR|USD)\s?\d[\d,]*(?:\.\d{1,2})?)\s*\((?=[^)]*[A-Za-z])(?![^)]*\b(?:VAT|GST|tax)\b)"
                                r"[^)£€$]{1,120}\)[ \t]*$",
                                re.M)
_ZERO_WIDTH = {0x200b: None, 0x200c: None, 0x200d: None, 0xfeff: None}
# a dot leader between label and amount ("• Attending physician. . . $2,500", AANS course site) reads as "label: amount"
_DOT_LEADER = re.compile(r"[ \t]*(?:\.[ \t]*){3,}(?=(?:[£€$]|GBP|EUR|USD)\s?\d)")
_LINE_HAS_AMOUNT = re.compile(r"(?:[£€$]|GBP|EUR|USD)\s?\d")


_GROUP_JOIN = " - "
_FEE_LINE = re.compile(r"(?m)^[ \t]*[•*·\-–]?[ \t]*([A-Za-z][^\n:£€$]{2,150}?)[ \t]*:[ \t]*((?:[£€$]|GBP|EUR|USD)[ \t]?\d[\d,]*"
                       r"(?:\.\d{1,2})?)[ \t]*$")


def _unread_fee_lines(text: str, tiers: List[dict]) -> bool:
    """True when the text holds a whole-line 'label: amount' fee line whose amount the read did not take and whose
    label is not a side charge (dinner, cancellation...) the reader rightly refused."""
    from remediator.fixers.pricing import _is_side_charge
    import money as _money
    got = {round(float(t.get("price_gbp") or 0), 2) for t in tiers}
    for m in _FEE_LINE.finditer(text or ""):
        label = m.group(1).strip()
        if _is_side_charge(label) or _NOT_TICKET_WORDS.search(label):
            continue
        amounts = _money.find_amounts(m.group(2))
        if amounts and amounts[0].high is None and round(float(amounts[0].amount), 2) not in got:
            return True
    return False


_NOT_TICKET_WORDS = re.compile(r"(?i)\b(?:dinner|lunch|gala|social|accommodation|hotel|parking|exhibit\w*|sponsor\w*|"
                               r"booth|stand|cancel\w*|refund\w*|admin\w*|deposit|membership|bursar\w*|grant|prize|"
                               r"award|total|vat|discount|saving)\b")


def _grouped_lines(text: str):
    """'label: amount' lines under a short line without an amount (a ticket sub-heading) get that sub-heading in front
    of their label. A longer line without an amount (a sentence) ends the group. Returns (text, sub-headings used)."""
    out, group, used = [], "", set()
    for line in (text or "").split("\n"):
        s = line.strip()
        if not s:
            continue
        if _LINE_HAS_AMOUNT.search(s):
            if group and ":" in s:
                out.append(f"{group}{_GROUP_JOIN}{s}")
                used.add(group)
            else:
                out.append(s)
            continue
        group = s if len(s) <= 40 and not s.endswith((".", "!", "?", ":")) else ""
        out.append(s)
    return "\n".join(out), sorted(used, key=len, reverse=True)


_AMT = r"(?:[£€$]|GBP|EUR|USD)\s?\d[\d,]*(?:\.\d{1,2})?"
_AMOUNT_FIRST_RX = re.compile(rf"^(?:(?:cost|price|fees?)\s*:?\s*)?({_AMT})\s+([A-Za-z][^£€$|]{{1,80}}?)\s*$", re.I)


def _amount_first_lines(text: str) -> str:
    """A line of several 'amount label' pairs ("Cost: £100 SAM Members | £200 non-SAM members", SAM 18 Dec: read as
    'SAM Members £200') is rewritten as one 'label: amount' line per pair, but only when EVERY '|'-separated part of
    the line is such a pair. Other lines are left as they are."""
    out = []
    for line in (text or "").split("\n"):
        parts = [p.strip() for p in line.split("|")]
        hits = [_AMOUNT_FIRST_RX.match(p) for p in parts]
        if len(parts) >= 2 and all(hits):
            out += [f"{m.group(2).strip()}: {m.group(1)}" for m in hits]
        else:
            out.append(line)
    return "\n".join(out)


def _apply_currency_marks(text: str, pmap: PricingMap) -> str:
    """The map's own amount prefixes, written as their ISO code ("R 2200" -> "ZAR 2200"): only directly before a number,
    never site-wide - the mark is this source's, named in its map."""
    for mark, code in (pmap.currency_marks or {}).items():
        text = re.sub(rf"(?<![A-Za-z0-9]){re.escape(mark)}(?:\s|&nbsp;|\\u00a0)?(?=\d)", f"{code} ", text or "")
    return text


_PAYLOAD_TABLE_RE = re.compile(r"(?is)<table\b.*?</table>")


def _payload_tables(html: str) -> str:
    """The fee tables a JavaScript site carries inside its page payload (e.g. ESMO's Nuxt data: the table HTML sits in a
    script as an escaped string and is only drawn by JavaScript). Unescapes the string and returns its <table>s.
    A Nuxt page (__NUXT_DATA__) gives only the tables of the page's OWN content item: the payload also carries the full
    record of every related-content card (ESMO's Cape Town courses carried Summit Africa's rand fee table, 16 Dec)."""
    m = re.search(r'(?is)<script[^>]*id="__NUXT_DATA__"[^>]*>(.*?)</script>', html or "")
    if m:
        return "\n".join(_nuxt_own_tables(m.group(1)))
    decoded = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), html or "")
    decoded = decoded.replace("\\n", " ").replace("\\t", " ").replace('\\"', '"').replace("\\/", "/")
    return "\n".join(_PAYLOAD_TABLE_RE.findall(decoded))


def _nuxt_own_tables(raw: str) -> List[str]:
    """Nuxt devalue payload: a flat JSON array whose containers hold indices into it. From the page's own item
    (state 'page' -> 'item') walk down, never into another titled content item (a related event / course record).
    Anything unexpected gives no tables (fail closed)."""
    import json
    try:
        arr = json.loads(_html.unescape(raw.strip()))
    except ValueError:
        return []
    if not isinstance(arr, list):
        return []

    def node(i):
        return arr[i] if isinstance(i, int) and not isinstance(i, bool) and 0 <= i < len(arr) else None

    root = None
    for v in arr:
        if isinstance(v, dict) and "page" in v and "dataLoaded" in v:
            page = node(v.get("page"))
            if isinstance(page, dict) and "item" in page:
                root = page.get("item")
                break
    if root is None:
        return []

    def titled_item(v) -> bool:
        if not (isinstance(v, dict) and "elements" in v and "system" in v):
            return False
        el = node(v.get("elements"))
        return isinstance(el, dict) and "title" in el

    out, seen, stack = [], set(), [root]
    while stack:
        i = stack.pop()
        if i in seen:
            continue
        seen.add(i)
        v = node(i)
        if isinstance(v, str):
            if "<table" in v:
                out.extend(_PAYLOAD_TABLE_RE.findall(v))
            continue
        if i != root and titled_item(v):
            continue                                    # another page's record (related content): not this event's
        kids = v.values() if isinstance(v, dict) else v if isinstance(v, list) else ()
        stack.extend(k for k in kids if isinstance(k, int) and not isinstance(k, bool))
    return out


_ROW_RE = re.compile(r"(?is)<tr\b[^>]*>(.*?)</tr>")
_CELL_RE = re.compile(r"(?is)<t[dh]\b[^>]*>(.*?)</t[dh]>")
_DATE_RE = re.compile(r"(?i)\b(\d{1,2})(?:st|nd|rd|th)?\s+(january|february|march|april|may|june|july|august|september|"
                      r"october|november|december)\s+(\d{4})\b")
_MONTH_NO = {m: i for i, m in enumerate(("january", "february", "march", "april", "may", "june", "july", "august",
                                         "september", "october", "november", "december"), 1)}
_PLAIN_COLUMN = {"fee", "fees", "price", "prices", "amount", "cost", "rate"}


def _cell_lines(cell: str) -> List[str]:
    h = re.sub(r"(?i)<br\s*/?>", "\n", cell)
    h = _html.unescape(re.sub(r"(?s)<[^>]+>", " ", h)).replace("\u00a0", " ")
    return [ln for ln in (re.sub(r"\s+", " ", x).strip() for x in h.split("\n")) if ln]


def _grid_name(lines: List[str]) -> str:
    """A grid header / row label: its words without the date line or the trailing 'until ...' and footnote marks."""
    if not lines:
        return ""
    name = re.split(r"(?i)\s+(?:until|up to|from|before|by)\s+\d", lines[0])[0]
    if _DATE_RE.search(name) and len(lines) == 1:
        name = re.split(r"(?i)\s+(?:until|up to|from|before|by)\b", name)[0]
    keep = [name] + [ln for ln in lines[1:] if not _DATE_RE.search(ln) and not re.match(r"(?i)\(.*\)$", ln)]
    out = " / ".join(x.strip(" :*") for x in keep if x.strip(" :*"))
    out = re.sub(r"(?i)\b(registration)\s+fees?$", r"\1", out)      # "Early registration fee" -> "Early registration"
    return re.sub(r"\*+", "", out).strip()


def _grid_date(lines: List[str]) -> Optional[str]:
    for ln in lines:
        m = _DATE_RE.search(ln)
        if m and re.search(r"(?i)until|up to|by|before", ln):
            return f"{int(m.group(3)):04d}-{_MONTH_NO[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"
    return None


def _grid_tiers(tables_html: str) -> List[dict]:
    """Fee grids: a header row of column names over rows of 'label | amount | amount ...' with one amount per cell, read
    as 'row · column' (ESMO congresses: member grade x deadline; ESMO summits: deadline x member grade). Every cell is
    read in its own column - the shared parser kept only the last column of a grid whose header row has no <th>."""
    import money
    out: List[dict] = []
    for table in _PAYLOAD_TABLE_RE.findall(tables_html or ""):
        rows = [[_cell_lines(c) for c in _CELL_RE.findall(r)] for r in _ROW_RE.findall(table)]
        rows = [r for r in rows if any(r)]
        if len(rows) < 2 or len(rows[0]) < 2:
            continue
        head = rows[0]
        if any(money.find_amounts(" ".join(c), context=" ".join(c)) for c in head[1:]):
            continue
        for row in rows[1:]:
            if len(row) != len(head):
                continue
            label = _grid_name(row[0])
            if not label:
                continue
            for k in range(1, len(head)):
                # "HKD 2, 230.00" (ESMO GU Asia 2027): a stray space after the thousands comma inside one amount
                text = re.sub(r"(\d{1,3}),\s+(\d{3}\.\d{2})\b", r"\1,\2", " ".join(row[k]))
                found = [m for m in money.find_amounts(text, context=text) if m.currency and m.high is None]
                if len(found) != 1:
                    continue
                col = _grid_name(head[k])
                tier_label = label if (not col or col.lower() in _PLAIN_COLUMN) else f"{label} · {col}"
                early = bool(re.search(r"(?i)early", tier_label))
                out.append({"tier_label": tier_label[:120], "price_gbp": found[0].amount,
                            "currency": found[0].currency, "is_early_bird": early,
                            "early_bird_deadline": (_grid_date(head[k]) or _grid_date(row[0])) if early else None})
    return out


_VISION = [None]          # tests put a stand-in vision reader here
_LOGO_RX = re.compile(r"(?i)(?:\blogo|[-_/]logo|\bicon\b|favicon|sponsor|badge|avatar|banner)")
MAX_FEE_IMAGES = 3
VISION_TIMEOUT_S = 90


class ImageReadFailed(Exception):
    """A fee picture could not be read in full: the read is incomplete and the stored prices are kept."""


def _vision_read(urls: List[str]) -> List[dict]:
    """Every picture must be read, within one VISION_TIMEOUT_S budget for all of them. A fee table split over
    several pictures is one table: one picture failing (or the time running out) fails the whole read, never a
    partial set (standard rates gone, early-bird kept). A picture read without error that holds no prices is a logo
    or photo and is skipped, unless other pictures gave prices (then a part of the table may be missing: failed)."""
    import time
    import vision
    import pricing_switch
    if pricing_switch.ai_reader_off():
        # never a partial set: a fee picture nobody read makes the read incomplete (stored kept, event flagged for Haiku)
        raise ImageReadFailed("AI reader off tonight: fee picture left for the weekly Haiku review")
    out: List[dict] = []
    empty = 0
    deadline = time.time() + VISION_TIMEOUT_S
    for i, u in enumerate(urls, 1):
        left = deadline - time.time()
        if left < 5:
            raise ImageReadFailed(f"time ran out before picture {i} of {len(urls)}")
        try:
            import haiku_client
            ctx = haiku_client.vision_on_haiku() if haiku_client.enabled() else contextlib.nullcontext()
            with ctx:
                got = vision.call_with_hard_timeout(
                    lambda: vision.extract_pricing_from_images([u], fetch_timeout=min(30.0, left), call_timeout=left),
                    left)
        except Exception as e:  # noqa: BLE001 - a timeout or model error is a failed picture
            raise ImageReadFailed(f"picture {i} of {len(urls)}: {type(e).__name__}") from e
        if not got:
            empty += 1                       # read fine, no prices: a logo / photo, not a fee table (19 Dec 2026)
            continue
        out.extend(got)
    if out and empty:
        # some pictures gave prices and some did not: a fee table split over pictures may have lost a part
        raise ImageReadFailed(f"{empty} of {len(urls)} pictures gave no prices beside pictures that did")
    return out


def _image_tiers(part: str, base_url: str, pmap: PricingMap, vision_read=None) -> List[dict]:
    """Fee tables drawn as pictures inside the mapped place: at most MAX_FEE_IMAGES fee images (under a fee heading,
    money words nearby, or a fee word in alt/src), robots-checked, read by the vision model."""
    if not (pmap.images or pmap.location == "image"):
        return []
    try:
        import safe_fetch
        if safe_fetch.enabled():
            return []
    except Exception:  # noqa: BLE001
        pass
    from remediator.image_scan import select_fee_images
    urls = []
    for c in select_fee_images(part or "", base_url, strict=False):
        u = c.src
        if _LOGO_RX.search(f"{u[:300] if not u.startswith('data:') else ''} {getattr(c, 'alt', '') or ''}"):
            continue                         # logos, icons, sponsor badges: never fee tables
        if not u.startswith("data:"):
            try:
                import robots_gate
                if not robots_gate.allowed(u):
                    continue
            except Exception:  # noqa: BLE001
                continue
        urls.append(u)
        if len(urls) >= MAX_FEE_IMAGES:
            break
    if not urls:
        return []
    tiers = (vision_read or _vision_read)(urls)
    for t in tiers:
        t.setdefault("_from_image", True)
    return tiers


_AI = [None]              # tests put a stand-in AI reader here
AI_TEXT_LIMIT = 15_000
_AI_PROMPT = """You read a conference web page and list its REGISTRATION TICKET prices.
Event: {event}
Return ONLY JSON: {{"tiers": [{{"label": "...", "amount_text": "...", "currency": "only for a free ticket, else null", "early_bird_deadline": "YYYY-MM-DD or null"}}]}}
Rules:
- Only prices a delegate pays to attend this event (member / non-member / student / day ticket / virtual, with early / standard / late / onsite rates).
- NOT: hotels, dinners, social events, exhibitors, sponsors, press, membership, refunds, deposits, travel, workshops sold as extras, other events.
- label: "<table or ticket title> · <category> · <rate period>", using only words printed on the page; leave out parts the page does not give.
- amount_text: copy the amount EXACTLY as printed, with its currency symbol or code (e.g. "€ 300", "£1,365.00", "USD 850").
- A ticket the page says is free: amount_text is the word printed ("Free", "No charge", "Complimentary") and add "currency": the 3-letter code of the other prices on the page (e.g. "EUR"), or null if the page shows no other price.
- If the page shows no ticket prices, return {{"tiers": []}}.
PAGE TEXT:
{text}"""


def _ai_call(prompt: str) -> str:
    import llm_client
    import haiku_client
    from vision import _client_get
    if haiku_client.enabled():
        # dry-run round 2 (19 Dec 2026): PRICING_AI_PROVIDER=haiku - the same prompt, answered by Claude Haiku 5.5
        resp = haiku_client.adapter().chat.completions.create(messages=[{"role": "user", "content": prompt}],
                                                              max_tokens=3000, timeout=120.0)
        content = resp.choices[0].message.content or ""
        if not content.strip():
            raise _AIEmptyReply(f"finish={getattr(resp.choices[0], 'finish_reason', None)}")
        return content
    # Thinking off, as llm_agent does: with it on, the model spends the whole token budget on reasoning and the
    # reply comes back empty (finish_reason "length").
    resp = llm_client.chat_completion(_client_get(), chain="text", messages=[{"role": "user", "content": prompt}],
                                      max_tokens=3000, temperature=0,
                                      extra_body={"chat_template_kwargs": {"thinking": False}})
    choice = resp.choices[0]
    content = choice.message.content or ""
    if not content.strip():
        raise _AIEmptyReply(f"finish={getattr(choice, 'finish_reason', None)}")
    return content


class _AIEmptyReply(Exception):
    """The model answered with no text (e.g. it ran out of tokens while thinking)."""


def _squash(t: str) -> str:
    return re.sub(r"\s+", " ", (t or "").replace("\u00a0", " ")).strip().lower()


# a label that says the ticket is free can never carry a price (ERS 17 Dec 2026: the AI paired "Free for ERS members" with the
# non-members' EUR 10)
_FREE_AMOUNT_RX = re.compile(r"(?i)\s*(?:free(?: of charge)?|no charge|complimentary)\s*")
_FREE_LABEL_RX = re.compile(r"(?i)\b(free|no charge|free of charge|complimentary|no fee)\b")


def _ai_tiers(part: str, pmap: PricingMap, res: PriceRead, ai_call=None) -> List[dict]:
    """Last resort when the rules read nothing at the mapped place: an AI lists the ticket prices of that page's text.
    Kept only when (1) the amount appears on the page exactly as the AI copied it, with a currency, (2) a word of its
    label appears within 300 characters of that amount, (3) the label is not a non-ticket charge, (4) a label that says
    free never carries an amount above 0: it is kept at 0 when the page says free near the label's words. Never raises."""
    if not pmap.ai:
        return []
    import pricing_switch
    if pricing_switch.ai_reader_off():
        res.notes.append("AI reader off tonight: left for the weekly Haiku review")
        return []
    try:
        import json
        import money
        import fee_rules
        import evidence as _ev
        text = _ev.text_from_html(part or "")
        if not text.strip():
            return []
        page = _squash(text)
        ev = res.event or {}
        prompt = _AI_PROMPT.format(event=f"{ev.get('conference_name') or '?'} ({ev.get('start_date') or 'date unknown'})",
                                   text=text[:AI_TEXT_LIMIT])
        raw = (ai_call or _ai_call)(prompt)
        if not (raw or "").strip():
            raise _AIEmptyReply("no text")
        m = re.search(r"\{.*\}", raw, re.S)
        if not m:
            res.notes.append("ai reader failed: no JSON in the reply")
            return []
        items = json.loads(m.group(0)).get("tiers") or []
    except _AIEmptyReply as e:
        res.notes.append(f"ai reader failed: empty reply ({e})")
        return []
    except Exception as e:  # noqa: BLE001
        res.notes.append(f"ai reader failed: {type(e).__name__}")
        return []
    out, dropped = [], 0
    for it in items:
        if not isinstance(it, dict):
            continue
        label = re.sub(r"\s+", " ", str(it.get("label") or "")).strip(" ·")
        amount_text = re.sub(r"\s+", " ", str(it.get("amount_text") or "")).strip()
        if _FREE_AMOUNT_RX.fullmatch(amount_text):
            # TEST BRANCH 18 Dec (Haiku compare): a free ticket written as the page's own word ("Free"), kept at 0 when
            # that word is printed within 300 characters of a word of its label and the currency is known
            words = [w for w in re.findall(r"[a-z]{3,}", label.lower()) if w not in _STOP and not _FREE_LABEL_RX.fullmatch(w)]
            fcur = str(it.get("currency") or pmap.default_currency or "").upper()
            hits = [m.start() for m in re.finditer(re.escape(_squash(amount_text)), page)]
            ok = label and len(fcur) == 3 and words and any(
                any(re.search(rf"\b{re.escape(w)}", page[max(0, h - 300): h + 300]) for w in words) for h in hits)
            if ok and not fee_rules.deny_reason(label, amount=0.0):
                out.append({"tier_label": label[:120], "price_gbp": 0.0, "currency": fcur, "is_early_bird": False,
                            "early_bird_deadline": None, "_from_ai": True, "_free_word": True})
            else:
                dropped += 1
            continue
        amount_text, at, pos = _vat_inclusive(amount_text, page)
        found = [x for x in money.find_amounts(amount_text, context=amount_text) if x.high is None]
        cur = (found[0].currency if found and found[0].currency else pmap.default_currency) if len(found) == 1 else None
        words = [w for w in re.findall(r"[a-z]{3,}", label.lower()) if w not in _STOP]
        near = page[max(0, pos - 300): pos + len(at) + 300] if pos >= 0 else ""
        if (not label or pos < 0 or not cur or not words or not any(re.search(rf"\b{re.escape(w)}", near) for w in words)
                or fee_rules.deny_reason(label, amount=found[0].amount)):
            dropped += 1
            continue
        amount = found[0].amount
        if amount > 0 and _FREE_LABEL_RX.search(label) and not any(
                x.amount == amount for x in money.find_amounts(label, context=label)):
            # Haiku dry run 19 Dec: ERS "€10 for non-members · Non-member · Free" - the label prints this very amount, so
            # its "free" is another category's word (or a mislabelled rate period), never a reason to make it 0
            # the label says free (ERS: "Free for ERS members" paired with the non-members' EUR 10): the row is kept at 0
            # when the page itself says free next to the label's words, else dropped (18 Dec: dropping it lost the member row)
            fm = _FREE_LABEL_RX.search(page)
            if not fm or not any(re.search(rf"\b{re.escape(w)}", page[max(0, fm.start() - 200): fm.end() + 200])
                                 for w in words if not _FREE_LABEL_RX.fullmatch(w)):
                dropped += 1
                continue
            amount = 0.0
        dl = it.get("early_bird_deadline")
        dl = dl if isinstance(dl, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", dl) and dl in text else None
        out.append({"tier_label": label[:120], "price_gbp": amount, "currency": cur,
                    "is_early_bird": bool(re.search(r"(?i)early", label)), "early_bird_deadline": dl,
                    "_from_ai": True})
    out, tidied = _ai_tidy(out)
    over = _ai_amounts_overused(out, text)
    if over:
        # BSH 18 Dec: the page prints "Delegate £0.00" once; the AI made it "Delegate · Member" AND "Delegate ·
        # Non-Member". More rows at an amount than the page prints it = rows the AI made up: the read is not used
        _refuse(res, f"ai reader: {over} not used: more rows than the page prints that amount; stored prices kept")
        return []
    res.notes.append(f"ai reader: {len(out)} price(s) kept, {dropped} dropped by the on-page checks"
                     + (f", {tidied} repeat(s) removed" if tidied else ""))
    return out


def _ai_amounts_overused(tiers: List[dict], text: str) -> str:
    """'' when every printed amount carries no more AI rows than the times the page prints it; else which amount.
    A row at 0 for a label that says free (no printed £0) is not counted."""
    import money
    printed: Dict[tuple, int] = {}
    for m in money.find_amounts(text or ""):
        if m.high is None and m.currency:
            key = (round(float(m.amount), 2), m.currency)
            printed[key] = printed.get(key, 0) + 1
    used: Dict[tuple, int] = {}
    for t in tiers:
        key = (round(float(t["price_gbp"]), 2), t["currency"])
        if key[0] == 0 and key not in printed and (_FREE_LABEL_RX.search(t["tier_label"]) or t.get("_free_word")):
            continue
        used[key] = used.get(key, 0) + 1
    for key, n in used.items():
        if n > printed.get(key, 0):
            return f"{n} rows at {key[1]} {key[0]:g} (printed {printed.get(key, 0)}x)"
    return ""


_VAT_RX = re.compile(r"(?i)^\s*\+\s*vat\b")
_VAT_INC_RX = re.compile(r"(?i)^\s*\+\s*vat\s*\(\s*(?:inc\w*\s+vat\s*)?([£€$]\s?\d[\d,]*(?:\.\d{1,2})?)\s*\)")
# "£295.00 (£354.00)" (healthcareconferencesuk.co.uk, 19 Dec 2026): a bracketed second amount that is the first plus
# 20 % UK VAT is the VAT-inclusive price
_BRACKET_RX = re.compile(r"(?i)^\s*\(\s*(?:inc\w*\.?\s*vat\s*)?([£€$]\s?\d[\d,]*(?:\.\d{1,2})?)\s*(?:inc\w*\.?\s*vat)?\s*\)")


def _first_number(text: str) -> Optional[float]:
    m = re.search(r"\d[\d,]*(?:\.\d{1,2})?", text or "")
    try:
        return float(m.group(0).replace(",", "")) if m else None
    except ValueError:
        return None


def _vat_bracket(amount_text: str, after: str) -> Optional[str]:
    """The VAT-inclusive amount in brackets after `amount_text` ("£295.00 (£354.00)"), when it is 1.2 times it."""
    m = _BRACKET_RX.match(after or "")
    if not m:
        return None
    ex, inc = _first_number(amount_text), _first_number(m.group(1))
    if ex and inc and abs(inc - ex * 1.2) <= 0.011 * ex + 0.01:
        return m.group(1)
    return None


def _vat_inclusive(amount_text: str, page: str) -> Tuple[str, str, int]:
    """Rai 15 Dec: where a page prints a price before VAT and with VAT ("£160 + VAT (£192)"), MedConf shows the
    price INCLUDING VAT. Returns (amount_text, squashed amount, position on the page); position -1 drops the price:
    a '+ VAT' price with no VAT-inclusive figure beside it is never stored as if it were the whole price."""
    m = re.search(r"(?i)\+\s*vat\s*\(\s*([£€$]\s?\d[\d,]*(?:\.\d{1,2})?)\s*\)", amount_text or "")
    whole = re.match(r"\s*([£€$]\s?\d[\d,]*(?:\.\d{1,2})?)\s*(\(.*\))\s*$", amount_text or "")
    if m:
        amount_text = m.group(1)                           # the AI copied the whole "£160 + VAT (£192)"
    elif whole and _vat_bracket(whole.group(1), whole.group(2)):
        amount_text = _vat_bracket(whole.group(1), whole.group(2))   # the AI copied the whole "£295.00 (£354.00)"
    elif re.search(r"(?i)\+\s*vat", amount_text or ""):
        return amount_text, _squash(amount_text), -1
    at = _squash(amount_text)
    pos = page.find(at) if at else -1
    if pos >= 0:
        after = page[pos + len(at): pos + len(at) + 40]
        inc = _VAT_INC_RX.match(after)
        bracket = None if inc else _vat_bracket(amount_text, after)
        if inc or bracket:                                 # the AI copied only the ex-VAT "£160" / "£295.00"
            amount_text = inc.group(1) if inc else bracket
            at2 = _squash(amount_text)
            pos = page.find(at2, pos)
            at = at2
        elif _VAT_RX.match(after):
            pos = -1
    return amount_text, at, pos


_SENTENCE_RX = re.compile(r"(?i)[.!?;](?:\s|$)|\b(?:must|please|should|will|can|may|include|including|required)\b")


_EMPTY_PARTS = frozenset({"null", "none", "n/a", "undefined", "nan", "-"})


def _ai_tidy(tiers: List[dict]) -> Tuple[List[dict], int]:
    """AI labels as a reader expects them: a label part that is a sentence ("Applicants must include a copy of student
    ID") is dropped (no part left: the price is dropped), and a price whose label parts are all inside a longer label
    for the same amount is the same row read twice ("EADV Member · Early" beside "Symposium ticket · EADV Member · Early")."""
    clean = []
    for t in tiers:
        parts = [p.strip() for p in str(t.get("tier_label") or "").split("·")]
        # round 2: a model's empty field written out ("HIS Members · null", HIS 4185 / SBNS 3943) is not a label part
        parts = [p for p in parts if p and p.lower() not in _EMPTY_PARTS and len(p.split()) <= 8
                 and not _SENTENCE_RX.search(p)]
        if parts:
            clean.append(dict(t, tier_label=" · ".join(parts)))
    out, removed = [], len(tiers) - len(clean)
    for t in clean:
        mine = {p.lower() for p in t["tier_label"].split(" · ")}
        longer = any(o is not t and o.get("price_gbp") == t.get("price_gbp") and o.get("currency") == t.get("currency")
                     and mine < {p.lower() for p in o["tier_label"].split(" · ")} for o in clean)
        if longer or any(o["tier_label"] == t["tier_label"] and o.get("price_gbp") == t.get("price_gbp")
                         and o.get("currency") == t.get("currency") for o in out):
            removed += 1
            continue
        out.append(t)
    return out, removed


_TD_RE = re.compile(r"(?is)<(t[dh])\b([^>]*)>(.*?)</\1\s*>")
_SPAN_RE = {k: re.compile(rf"""(?i)\b{k}\s*=\s*["']?(\d+)""") for k in ("rowspan", "colspan")}
_BLOCK_TAG_RE = re.compile(r"(?i)</?(?:p|div|br|li|h[1-6])\b[^>]*>")
_EX_VAT_RE = re.compile(r"(?i)(?:\+|\bplus|\bexcl?\.?|\bex\b|\bexcluding)\s*(?:vat|tax)\b")
_CAPTION_NOISE_RE = re.compile(r"(?i)\b(?:on[- ]demand|registration|fees?|rates?|prices?|costs?|tickets?|category|type)\b")


def _table_grid(table_html: str) -> List[List[str]]:
    """One <table> as rows of cell texts, rowspan / colspan copied into every slot they cover ('' = empty cell), so a
    merged first column ("Virtual fees full conference" over 4 rows) stays beside each of its rows."""
    from extractors.pricing_tables import _cell_text
    grid: List[List[Optional[str]]] = []
    for ri, row in enumerate(re.findall(r"(?is)<tr\b[^>]*>(.*?)</tr\s*>", table_html)):
        while len(grid) <= ri:
            grid.append([])
        ci = 0
        for _tag, attrs, body in _TD_RE.findall(row):
            while ci < len(grid[ri]) and grid[ri][ci] is not None:
                ci += 1
            text = _cell_text(_BLOCK_TAG_RE.sub(" ", body))
            spans = {}
            for k, rx in _SPAN_RE.items():
                m = rx.search(attrs)
                spans[k] = max(1, min(int(m.group(1)), 50)) if m else 1
            for r in range(spans["rowspan"]):
                while len(grid) <= ri + r:
                    grid.append([])
                line = grid[ri + r]
                for c in range(spans["colspan"]):
                    while len(line) <= ci + c:
                        line.append(None)
                    line[ci + c] = text
            ci += spans["colspan"]
    return [[c or "" for c in r] for r in grid]


def _tokens(text: str) -> set:
    return set(re.findall(r"[a-z0-9]+", re.sub(r"non[\s-]+member", "nonmember", (text or "").lower())))


_FREE_CELL_RX = re.compile(r"(?i)\s*(?:free(?: of charge)?|no charge|complimentary)\s*\*?\s*")


def _grid_table_tiers(grid: List[List[str]], gid: str) -> Optional[List[dict]]:
    """Tiers of one plain price table (rows of cell texts). Each price gets its row label (every non-price cell of the
    row), its column heading when the row has several prices or the heading names something ("Both days"), and the
    heading row's caption when it says more than "fees" ("LMIC On-demand fees" -> "LMIC"). A heading row between
    priced rows starts a new block. None = a price this reader cannot label with certainty: the whole table is left
    to the next reader (fail closed)."""
    from extractors.pricing_tables import _cell_money
    import money as _money
    rows = [[re.sub(r"\s+", " ", c or "").strip() for c in r] for r in grid or []]
    tiers: List[dict] = []
    header: List[str] = []
    # round 3: a cell that just says "Free" in a table whose other prices name ONE currency is a £0 price, not a column
    # heading (RCP: "RCP subscribing member | Free" over "Non-subscribing resident doctor | £60" made "Free" the
    # heading of the £60 / £120 rows)
    curs = {m.currency for r in rows for c in r if c for m in [_cell_money(c, allow_zero=True)] if m is not None}
    table_cur = next(iter(curs)) if len(curs) == 1 and None not in curs else None
    for r in rows:
        money_cells = {j: _cell_money(c, allow_zero=True) for j, c in enumerate(r) if c}
        if table_cur:
            for j, c in enumerate(r):
                if j and c and money_cells.get(j) is None and _FREE_CELL_RX.fullmatch(c):
                    money_cells[j] = _money.Money(amount=0.0, currency=table_cur)
        cols = [j for j, m in money_cells.items() if m is not None]
        if not cols:
            if any(re.search(r"\d", c) and re.search(r"[£€$]|\b(?:GBP|EUR|USD|CHF)\b", c) for c in r):
                return None                                  # an amount inside prose: not a plain price table
            if any(r):
                header = r                                   # a heading row (for the rows below it)
            continue
        if any(_EX_VAT_RE.search(r[j]) for j in cols):
            return None                                      # '+ VAT': MedConf shows the price including VAT
        if any(money_cells[j].currency is None for j in cols):
            return None                                      # never a price without its currency
        label_cells: List[str] = []
        for j, c in enumerate(r):
            if j in cols or not c or c in label_cells:
                continue
            if header and j < len(header) and c == header[j]:
                continue                                     # a rowspan heading copied down
            label_cells.append(c)
        row_label = " · ".join(label_cells)
        caption = ""
        if header and header[0] and 0 not in cols and header[0] not in label_cells:
            caption = re.sub(r"\s+", " ", _CAPTION_NOISE_RE.sub(" ", header[0])).strip(" -–:·")
        heads = [header[j] if header and j < len(header) else "" for j in cols]
        if header and heads[0] == header[0] and 0 not in cols:
            heads = [h if j != 0 else "" for h, j in zip(heads, cols)]
        if len(cols) > 1 and (not all(heads) or len({h.lower() for h in heads}) != len(heads)):
            return None                                      # two prices on a row and no column names to tell apart
        for j, head in zip(cols, heads):
            lt, ht = _tokens(row_label), _tokens(head)
            if ("member" in ht and "nonmember" in lt) or ("nonmember" in ht and "member" in lt):
                return None                                  # a Member column under a Non-member row (or reverse)
            parts = [p for p in (caption, row_label) if p]
            if head and not (ht and ht <= lt):
                parts.append(head)
            label = " · ".join(parts)[:160]
            if not row_label and not head:
                return None                                  # an unlabelled price
            m = money_cells[j]
            t = {"tier_label": label, "price_gbp": float(m.amount), "currency": m.currency,
                 "is_early_bird": bool(re.search(r"(?i)\bearly\b", label)), "early_bird_deadline": None}
            if len(cols) > 1:
                t.update({"_grid_id": gid, "_grid_cols": len(cols), "_grid_row_label": row_label or label,
                          "_grid_col_label": head})
            tiers.append(t)
    return tiers


def _plain_tiers(html: str) -> List[dict]:
    tiers: List[dict] = []
    for no, m in enumerate(re.finditer(r"(?is)<table\b[^>]*>(.*?)</table\s*>", html or ""), 1):
        got = _grid_table_tiers(_table_grid(m.group(1)), f"plain-table-{no}")
        if got is None:
            logger.info(f"  pricing step: plain table {no} has prices it cannot label; left to the next reader")
            continue
        tiers.extend(got)
    return tiers


def _plain_price_tables(html: str, pmap: PricingMap, whole: Optional[str] = None) -> List[dict]:
    """Price tables with no fee-worded heading (RCEM: a bare 'Non-member all grades | £240' table; 'On-demand fees |
    Member | Non-member'; a merged 'Virtual fees full conference' first column; a '| | Both days' heading row). Read
    only on a page the map names as the fee page, and only when the shared table parser found nothing there.
    `whole` = the page before hidden content was dropped. Fails closed for the whole page (the next reader decides):
    - a hidden part holds price tables (RSM 18 Dec: the 'Non - Member' tab is hidden until clicked, so only the
      member table, mostly £0, would be read and look complete);
    - one label at two prices (EADV: in-person, virtual and one-day tables under one heading)."""
    from extractors.pricing_tables import _finish_grids
    base = whole if whole is not None else html
    if len(_plain_tiers(base)) != len(_plain_tiers(_drop_hidden(base, keep_root=whole is None))):
        logger.info("  pricing step: hidden parts of the page (tabs) hold price tables; plain tables not read")
        _refused("hidden parts of the page (tabs) hold price tables; plain tables not read")
        return []
    tiers = _plain_tiers(html)
    seen: Dict[str, set] = {}
    for t in tiers:
        seen.setdefault(t["tier_label"].lower(), set()).add((t["price_gbp"], t["currency"]))
    if any(len(v) > 1 for v in seen.values()):
        logger.info("  pricing step: plain tables give one label two prices; plain tables not read")
        _refused("plain tables give one label two prices; not read")
        return []
    _finish_grids(tiers)
    return tiers


def _raw(part: str, pmap: PricingMap, in_section: bool = False, whole: Optional[str] = None) -> List[dict]:
    part = _apply_currency_marks(part, pmap)
    if pmap.layout == "data":
        return _page_data(part, pmap)
    if pmap.layout == "lines":
        return _lines(part, pmap)
    if pmap.layout == "payload_table":
        # the drawn tables when the page was rendered; otherwise the same tables from the page's payload (never both)
        drawn = "\n".join(_PAYLOAD_TABLE_RE.findall(part))
        tables = drawn or _apply_currency_marks(_payload_tables(part), pmap)
        return _grid_tiers(tables) or _tables(tables, pmap, in_section)
    return _tables(part, pmap, in_section) or _plain_price_tables(part, pmap, whole)


def _page_data(html: str, pmap: PricingMap) -> List[dict]:
    from extractors.wordpress_generic import json_ld_events, tiers_from_offers
    tiers: List[dict] = []
    for ev in json_ld_events(html):
        tiers.extend(tiers_from_offers(ev, pmap.default_currency or ""))
    return tiers


_TIMEFRAME_RE = re.compile(r"(?i)^(?:super[- ]early|early(?:[- ]?bird)?|late|full|standard|regular|on[- ]?site|advance)"
                           r"(?:\s+(?:registration|rate|fee|price))?\b")


def _timeframe_first(label: str) -> str:
    """'ESMO Member · Early registration' -> 'Early registration · ESMO Member' (only when the last part is a timeframe)."""
    parts = [p.strip() for p in label.split(" · ")]
    if len(parts) >= 2 and _TIMEFRAME_RE.match(parts[-1]) and not _TIMEFRAME_RE.match(parts[0]):
        parts = [parts[-1]] + parts[:-1]
    return " · ".join(parts)


_INCLUDES_RX = re.compile(r"\((?:includ(?:es|ing)|incl\.?|with)\b[^)]*\)")


def _finish(tiers: List[dict], pmap: PricingMap, url: str, identity: str) -> List[dict]:
    out, seen = [], set()
    ignore = [w.lower() for w in pmap.ignore]
    for t in tiers or []:
        if not isinstance(t, dict):
            continue
        label = str(t.get("tier_label") or "")
        # round 2: what a ticket INCLUDES is not what it is ("Nonmember (includes 1 Year Regular Membership)", ARVO
        # 2053, was dropped by the 'membership' ignore word): an "(includes …)" bracket is not matched against ignore
        if any(w in _INCLUDES_RX.sub(" ", label.lower()) for w in ignore):
            continue
        if pmap.timeframe_first:
            label = _timeframe_first(label)
        t = dict(t)
        for old, new in (pmap.label_map or {}).items():
            label = label.replace(old, new)
            for k in ("_grid_row_label", "_grid_col_label"):    # the contract's grid check compares them with the label
                if isinstance(t.get(k), str):
                    t[k] = t[k].replace(old, new)
        t["tier_label"] = label
        if not t.get("currency"):
            continue                                   # never a price without its currency
        key = (label, t.get("price_gbp"), t.get("currency"))
        if key in seen:
            continue
        seen.add(key)
        t.setdefault("evidence_url", url)
        t.setdefault("evidence_identity", identity)
        out.append(t)
    # rows the map ignores (press, exhibitor) leave their grid: the grid's row count is the rows still in it, so the
    # contract's row-count check (labels vs rows) still holds for what is saved
    rows: Dict[str, set] = {}
    for t in out:
        if t.get("_grid_id") is not None and t.get("_grid_row") is not None:
            rows.setdefault(str(t["_grid_id"]), set()).add(t["_grid_row"])
    for t in out:
        if t.get("_grid_id") is not None and t.get("_grid_rows") is not None and str(t["_grid_id"]) in rows:
            t["_grid_rows"] = len(rows[str(t["_grid_id"])])
    return out


def read_prices(pmap: PricingMap, page_html: Optional[str], page_url: str,
                fetch: Optional[Callable[[str], Optional[str]]] = None, event: Optional[dict] = None,
                render: Optional[Callable[[str], Optional[tuple]]] = None) -> PriceRead:
    """`event` (conference_name, start_date, end_date) is needed only to accept an outside booking page. `render`
    (url -> (final_url, html) loaded in a real browser) is used only for booking pages of a map with booking_render."""
    res = PriceRead(location=getattr(pmap, "location", "?"), event=dict(event or {}))
    refusals: List[str] = []
    token = _REFUSALS.set(refusals)
    page_html = _format_part(page_html, pmap, event or {}, res)
    try:
        _read(pmap, page_html or "", page_url or "", fetch or _default_fetch, res)
        if not res.complete and (pmap.booking_link_texts or pmap.location == "booking_page") and page_html:
            _read_booking(pmap, page_html, page_url or "", fetch or _default_fetch, res, event or {}, render)
    except ImageReadFailed as e:
        res.tiers, res.complete, res.pages = [], False, []
        _refuse(res, f"picture read failed ({e}); stored prices kept")
    except Exception as e:  # noqa: BLE001
        res.tiers, res.complete, res.pages = [], False, []
        _refuse(res, f"error: {type(e).__name__}: {str(e)[:120]}")
        logger.warning(f"  pricing step failed on {page_url}: {e}")
    finally:
        _REFUSALS.reset(token)
    if refusals and not res.complete:
        res.refused = True
        res.notes.extend(f"refused: {r}" for r in dict.fromkeys(refusals))
    return res


_SKIP_LINK = re.compile(r"(?i)\.(?:pdf|jpe?g|png|gif|docx?|xlsx?|ics)(?:[?#]|$)")
_STOP = {"the", "and", "for", "with", "from", "into", "your", "day", "days", "course", "conference", "meeting", "event",
         "annual", "update", "study", "workshop", "symposium", "society", "national", "international", "2025", "2026",
         "2027", "2028", "2029"}
_MONTHS_FULL = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
                "november", "december")


def _booking_link(pmap: PricingMap, html: str, page_url: str) -> Optional[str]:
    if pmap.location == "booking_page" and pmap.url_patterns and not (pmap.booking_link_texts or pmap.link_texts):
        return _target_url(pmap, html, page_url)
    wanted = [w.lower() for w in (pmap.booking_link_texts or pmap.link_texts)]
    for href, text in _anchors(html, page_url):
        t = text.lower()
        if not href.startswith(("http://", "https://")) or _SKIP_LINK.search(href):
            continue
        if _same_address(href, page_url) or not _booking_host_ok(pmap, href):
            continue
        if any(w and w in t for w in wanted):
            return href.split("#")[0]
    return None


def _date_forms(iso: Optional[str]) -> List[str]:
    try:
        y, m, d = (int(x) for x in str(iso)[:10].split("-"))
    except (TypeError, ValueError):
        return []
    mon = _MONTHS_FULL[m - 1]
    return [f"{d} {mon} {y}", f"{d}{'th'} {mon}", f"{mon} {d}, {y}", f"{d:02d}/{m:02d}/{y}", f"{d}/{m}/{y}",
            f"{d} {mon[:3]} {y}", f"{y}-{m:02d}-{d:02d}", f"{d} {mon}", f"{d}st {mon}", f"{d}nd {mon}", f"{d}rd {mon}"]


def _under_page(target: str, page_url: str) -> bool:
    """The target sits strictly under the event page's own path on the same host (IFPA: the event page
    /ifpa-conference-2027 and its sign-up page /ifpa-conference-2027/registration/register, which never repeats the
    event's name). A bare host page (path '/') roots nothing: a society home page is not one event."""
    base = (urlparse(page_url or "").path or "/").rstrip("/")
    path = urlparse(target or "").path or "/"
    return bool(base) and _host(target) == _host(page_url) and path.startswith(base + "/") and path.rstrip("/") != base


def _names_event(event: dict, text: str) -> Tuple[bool, str]:
    """The outside page is about THIS event: most of the title's distinctive words, or one of them with the start
    date, appear on it. Never just 'a page with prices'."""
    low = " ".join((text or "").lower().split())
    words = [w for w in re.findall(r"[a-z0-9]{3,}", str(event.get("conference_name") or "").lower()) if w not in _STOP]
    if not words:
        return False, "event has no distinctive title words"
    hit = sum(1 for w in set(words) if re.search(rf"\b{re.escape(w)}\b", low))
    share = hit / len(set(words))
    dated = any(f.lower() in low for f in _date_forms(event.get("start_date")))
    if share >= 0.6 or (dated and hit >= 1):
        return True, f"title words {hit}/{len(set(words))}{', start date' if dated else ''}"
    return False, f"title words {hit}/{len(set(words))}{', start date' if dated else ', no start date'}"


def _booking_host_ok(pmap: PricingMap, href: str) -> bool:
    hosts = [h.lower().lstrip(".") for h in (pmap.booking_hosts or ())]
    if not hosts:
        return True
    h = _host(href)
    return any(h == x or h.endswith("." + x) for x in hosts)


def _safe_address(url: str) -> Tuple[bool, str]:
    try:
        import safe_fetch
        return safe_fetch.check_url_safe(url)
    except Exception as e:  # noqa: BLE001
        return False, f"address check failed ({type(e).__name__})"


def _jsonld_offers(body: str, pmap: PricingMap, event: dict) -> List[dict]:
    """Ticket prices in the page's schema.org Event data (Eventbrite: an AggregateOffer lowPrice / highPrice, or named
    Offers). Only an Event whose own name names this event; amounts with their priceCurrency, never a default."""
    import json
    out: List[dict] = []
    for raw in re.findall(r"(?is)<script[^>]*application/ld\+json[^>]*>(.*?)</script>", body or ""):
        try:
            data = json.loads(_html.unescape(raw.strip()))
        except ValueError:
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for it in items:
            if not isinstance(it, dict) or "Event" not in str(it.get("@type") or ""):
                continue
            if not _names_event(event, str(it.get("name") or ""))[0]:
                continue
            offers = it.get("offers") or []
            for o in offers if isinstance(offers, list) else [offers]:
                if not isinstance(o, dict):
                    continue
                cur = str(o.get("priceCurrency") or "").upper() or None
                if not cur:
                    continue
                if "AggregateOffer" in str(o.get("@type") or ""):
                    lo, hi = _num(o.get("lowPrice")), _num(o.get("highPrice"))
                    if lo is not None and hi is not None and lo != hi:
                        out += [{"tier_label": "Ticket (from)", "price_gbp": lo, "currency": cur},
                                {"tier_label": "Ticket (up to)", "price_gbp": hi, "currency": cur}]
                    elif lo is not None or hi is not None:
                        out.append({"tier_label": "Ticket", "price_gbp": lo if lo is not None else hi, "currency": cur})
                else:
                    p = _num(o.get("price"))
                    if p is not None:
                        out.append({"tier_label": str(o.get("name") or "Ticket").strip()[:120], "price_gbp": p,
                                    "currency": cur})
    for t in out:
        t.setdefault("is_early_bird", bool(re.search(r"(?i)early", t["tier_label"])))
        t.setdefault("early_bird_deadline", None)
        t["_from_jsonld"] = True
    return out


def _num(v) -> Optional[float]:
    try:
        f = float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None
    return f if f >= 0 else None


def _format_part(html: Optional[str], pmap: PricingMap, event: dict, res: PriceRead) -> Optional[str]:
    """The part of a page under the event's own format heading (map.format_headings), from that heading to the next
    listed heading of another format. Anything unsure (no map setting, hybrid / unknown format, heading missing or
    found more than once) returns the page unchanged."""
    heads = dict(getattr(pmap, "format_headings", None) or {})
    fmt = str((event or {}).get("event_format") or "").lower()
    if not html or not heads or fmt not in heads:
        return html
    def find(text):
        rx = re.compile(r"(?is)>\s*" + r"\s+".join(re.escape(w) for w in text.split()) + r"\s*<")
        return [m.start() for m in rx.finditer(html)]
    mine = find(heads[fmt])
    if len(mine) != 1:
        return html
    start = mine[0]
    others = [p for f, h in heads.items() if f != fmt for p in find(h) if p > start]
    end = min(others) if others else len(html)
    res.notes.append(f"read only the part under '{heads[fmt]}' ({fmt} event)")
    return html[start:end]


def _read_booking(pmap: PricingMap, html: str, url: str, fetch, res: PriceRead, event: dict, render=None) -> None:
    """Prices on an outside booking page that the event page links to with one of the map's link texts. Accepted
    only when the page names this event; read as fee tables, then 'label: amount' lines, then the page's event data.
    `render` (url -> (final_url, html) from a real browser) is tried when the map says its booking pages need one and the
    plain fetch failed or showed no prices (RCPath's own booking pages fill their prices in with JavaScript; some
    organisers' sites refuse plain downloads). Never raises (caller)."""
    target = _booking_link(pmap, html, url)
    if not target:
        res.notes.append("booking link not found on the event page")
        return
    if not event.get("conference_name"):
        res.notes.append(f"booking page {target}: event details not given; not read")
        return
    production = fetch is _default_fetch
    if production:
        ok, why = _safe_address(target)
        if not ok:
            res.notes.append(f"booking page {target} refused ({why})")
            return
    got = fetch(target)
    got = None if got == NOT_FOUND else got
    if got and _booking_body(pmap, url, target, got, res, event, production, fetch=fetch, render=render):
        return
    if pmap.booking_render and render is not None:
        try:
            import robots_gate
            if not robots_gate.allowed(target):
                res.notes.append(f"booking page {target}: robots.txt disallows it")
                return
        except Exception:  # noqa: BLE001
            return
        try:
            rendered = render(target)
        except Exception as e:  # noqa: BLE001
            rendered = None
            res.notes.append(f"booking page {target}: browser load failed ({type(e).__name__}: {str(e)[:100]})")
        if rendered and _booking_body(pmap, url, target, rendered, res, event, production, how="browser",
                                      fetch=fetch, render=render):
            return
        if not rendered and not any("browser load failed" in n for n in res.notes):
            res.notes.append(f"booking page {target}: browser showed nothing")
    if not got:
        res.notes.append(f"booking page {target} could not be read")


def _booking_body(pmap: PricingMap, url: str, target: str, got, res: PriceRead, event: dict, production: bool,
                  how: str = "plain fetch", fetch=None, render=None) -> bool:
    """True when this copy of the booking page gave prices (res filled); False leaves res for another try."""
    final, body = got if isinstance(got, tuple) else (target, got)
    if not body:
        return False
    if not _booking_host_ok(pmap, final):
        res.notes.append(f"booking page {target} moved to {final}, a site this map does not allow; not used")
        return False
    if production and not _safe_address(final)[0]:
        res.notes.append(f"booking page {target} moved to an internal address; not used")
        return False
    if _is_challenge(body):
        _refuse(res, f"booking page {final} is a bot check ({how}); not used")
        return False
    import evidence as _ev
    text = _ev.text_from_html(body)
    try:
        from extractors.discovery import page_identity, REJECTED
        row = {"conference_name": event.get("conference_name"), "start_date": event.get("start_date"),
               "end_date": event.get("end_date")}
        verdict, why = page_identity(row, final, body, text, own=())
        if verdict == REJECTED:
            _refuse(res, f"booking page {final} is about another event ({why}); not used")
            return False
    except Exception as e:  # noqa: BLE001 - identity check unavailable: refuse
        res.notes.append(f"booking page {final}: identity check failed ({type(e).__name__}); not used")
        return False
    ok, why = (True, "a page under the event page") if _under_page(final, url) else _names_event(event, text)
    if not ok:
        res.notes.append(f"booking page {final} does not name this event ({why}); not used")
        return False
    part = _drop_hidden(_format_part(body, pmap, event, res))
    raw = (_tables(_apply_currency_marks(part, pmap), pmap) or _lines(_apply_currency_marks(part, pmap), pmap)
           or _jsonld_offers(body, pmap, event)
           or _image_tiers(part, final, pmap, _VISION[0]) or _ai_tiers(part, pmap, res, _AI[0]))
    tiers = _finish(raw, pmap, final, "strong")
    if not tiers:
        res.notes.append(f"no prices parsed on booking page {final} ({how})")
        return _fee_link_hop(pmap, final, body, res, event, production, fetch, render, why)
    res.tiers, res.complete, res.location = tiers, True, "booking_page"
    res.pages.append(_ev.CapturedPage(url=final, text=text, html=body))
    if any(t.get("_from_jsonld") for t in tiers):
        # the event data the prices came from, as the contract's structured evidence (amount + priceCurrency)
        blobs = re.findall(r"(?is)<script[^>]*application/ld\+json[^>]*>(.*?)</script>", body)
        res.pages.append(_ev.CapturedPage(url=final, text="\n".join(b.strip() for b in blobs), kind="structured"))
    res.notes.append(f"read {len(tiers)} price(s) from booking page {final} ({why}; {how})")
    return True


def _fee_link_hop(pmap: PricingMap, final: str, body: str, res: PriceRead, event: dict, production: bool, fetch, render,
                  why: str) -> bool:
    """Round 2 (19 Dec 2026): the booking page named this event but shows no prices; its own fee page is one link
    further ('Registration', 'Pricing', 'Registration and fees' on an IFOS congress site, RCP Medicine, BIA's eventsair
    site). Followed once, only on the booking page's own site (same host and same first path part: one congress of a
    host that runs several), and read like the booking page. True when it gave prices."""
    if not pmap.booking_fee_link_texts or fetch is None:
        return False
    wanted = [w.lower() for w in pmap.booking_fee_link_texts if w]
    first = [x for x in (urlparse(final).path or "/").split("/") if x][:1]
    nxt = None
    for href, text in _anchors(body, final):
        if not href.startswith(("http://", "https://")) or _SKIP_LINK.search(href) or _same_address(href, final):
            continue
        if _host(href) != _host(final):
            continue
        if first and [x for x in (urlparse(href).path or "/").split("/") if x][:1] != first:
            continue
        t = " ".join(text.lower().split())
        if any(w == t or w in t for w in wanted):
            nxt = href.split("#")[0]
            break
    if not nxt:
        res.notes.append(f"booking page {final}: no fee link ({', '.join(pmap.booking_fee_link_texts)}) on it")
        return False
    if production and not _safe_address(nxt)[0]:
        res.notes.append(f"fee page {nxt} refused (internal address)")
        return False
    tries = [(fetch, "plain fetch")] + ([(render, "browser")] if (render is not None and pmap.booking_render) else [])
    for getter, how in tries:
        try:
            got = getter(nxt)
        except Exception as e:  # noqa: BLE001
            res.notes.append(f"fee page {nxt}: {how} failed ({type(e).__name__})")
            continue
        got = None if got == NOT_FOUND else got
        final2, body2 = got if isinstance(got, tuple) else (nxt, got)
        if not body2 or _host(final2) != _host(final):
            continue
        if _is_challenge(body2):
            _refuse(res, f"fee page {final2} is a bot check ({how}); not used")
            return False
        import evidence as _ev
        text2 = _ev.text_from_html(body2)
        try:
            from extractors.discovery import page_identity, REJECTED
            row = {"conference_name": event.get("conference_name"), "start_date": event.get("start_date"),
                   "end_date": event.get("end_date")}
            verdict, why2 = page_identity(row, final2, body2, text2, own=())
            if verdict == REJECTED:
                _refuse(res, f"fee page {final2} is about another event ({why2}); not used")
                return False
        except Exception as e:  # noqa: BLE001
            res.notes.append(f"fee page {final2}: identity check failed ({type(e).__name__}); not used")
            return False
        part = _drop_hidden(body2)
        raw = (_tables(_apply_currency_marks(part, pmap), pmap) or _lines(_apply_currency_marks(part, pmap), pmap)
               or _jsonld_offers(body2, pmap, event)
               or _image_tiers(part, final2, pmap, _VISION[0]) or _ai_tiers(part, pmap, res, _AI[0]))
        tiers = _finish(raw, pmap, final2, "strong")
        if not tiers:
            res.notes.append(f"no prices parsed on fee page {final2} ({how})")
            continue
        res.tiers, res.complete, res.location = tiers, True, "booking_page"
        res.pages.append(_ev.CapturedPage(url=final2, text=text2, html=body2))
        res.notes.append(f"read {len(tiers)} price(s) from fee page {final2}, one link past the booking page "
                         f"({why}; {how})")
        return True
    return False


def browser_render(page, wait_s: float = 8.0) -> Callable[[str], Optional[tuple]]:
    """A `render` for read_prices: loads the URL in a fresh browser context beside `page` (never navigates `page`
    itself) and returns (final_url, html) once the body stops changing, or None."""
    def render(url: str) -> Optional[tuple]:
        ctx = p = None
        try:
            import time
            # the browser's own user agent: a borrowed Chrome string on a different browser build gets its HTTP/2
            # stream reset by some organisers' firewalls (Hartley Taylor, BSAC: ERR_HTTP2_PROTOCOL_ERROR)
            ctx = page.context.browser.new_context()
            p = ctx.new_page()
            p.set_default_timeout(int(FETCH_TIMEOUT_S * 1000))
            p.goto(url, wait_until="domcontentloaded", timeout=int(FETCH_TIMEOUT_S * 1500))
            last, end = "", time.monotonic() + wait_s
            while time.monotonic() < end:
                body = p.content()
                if body == last:
                    break
                last = body
                p.wait_for_timeout(1000)
            return (p.url, last[:2_000_000]) if last else None
        except Exception as e:  # noqa: BLE001
            logger.info(f"  pricing step: browser load of {url} failed: {type(e).__name__}: {str(e)[:160]}")
            raise                                   # _read_booking notes why
        finally:
            for x in (p, ctx):
                try:
                    if x is not None:
                        x.close()
                except Exception:  # noqa: BLE001
                    pass
    return render


def _evidence_page(url: str, html: str, pmap: PricingMap):
    """The page as the data contract should quote it: the map's own currency marks written as codes ("R 2200" ->
    "ZAR 2200") and, for a payload_table map, the fee tables decoded from the page payload added as text. The amounts
    and labels are the page's own; only this source's reviewed map is applied. Marked map_page for scraper.py."""
    import evidence as _ev
    marked = _apply_currency_marks(html or "", pmap)
    text = _ev.text_from_html(_one_line_cells(marked))
    if pmap.layout == "payload_table" and not _PAYLOAD_TABLE_RE.search(marked):
        tables = _apply_currency_marks(_payload_tables(html or ""), pmap)
        if tables:
            text = f"{text}\n{_ev.text_from_html(_one_line_cells(tables))}"
    return _ev.CapturedPage(url=url, text=text, html=marked, map_page=True)


_CELL_BLOCK_RE = re.compile(r"(?is)</?(?:p|div|br|span|ul|ol|li|h[1-6])\b[^>]*>")


def _one_line_cells(html: str) -> str:
    """A table row as one line of text, as a browser shows it (ESGO wraps each row name in a <p>, which would put the
    name on its own line, away from its prices)."""
    return re.sub(r"(?is)(<t[dh]\b[^>]*>)(.*?)(</t[dh]>)",
                  lambda m: m.group(1) + " ".join(_CELL_BLOCK_RE.sub(" ", m.group(2)).split()) + m.group(3), html or "")


def _is_challenge(html: str) -> bool:
    """A bot check ("Just a moment...", Cloudflare) served instead of the page (FICM EEG in the ICU, 15 Dec)."""
    try:
        import evidence as _ev
        return bool(_ev._CHALLENGE_TEXT_RX.search(_ev.text_from_html(html or "")[:5000]))
    except Exception:  # noqa: BLE001
        return False


def _read_own_page(pmap: PricingMap, html: str, url: str, res: PriceRead, use_section: bool = True) -> bool:
    part = html
    section = pmap.section if use_section else None
    if section:
        part = _section_html(html, section)
        if part is None:
            res.notes.append(f"section {section!r} not found on the page")
            return False
    else:
        # a mapped section is read whole (a tab panel and its own accordion boxes are hidden until clicked);
        # elsewhere content a reader does not see is dropped (EURETINA's stale hidden fee table)
        part = _drop_hidden(part)
    res.tiers = _finish(_raw(part, pmap, bool(section), whole=None if section else html) or _image_tiers(part, url, pmap, _VISION[0])
                        or _ai_tiers(part, pmap, res, _AI[0]), pmap, url, "own_page")
    res.complete = True
    try:
        res.pages.append(_evidence_page(url, html, pmap))
    except Exception:  # noqa: BLE001
        pass
    return True


def _read_fee_page(pmap: PricingMap, target: str, got, res: PriceRead) -> bool:
    final, body = got if isinstance(got, tuple) else (target, got)
    if not body:
        res.notes.append(f"fee page {target} could not be read")
        return False
    if _is_challenge(body):
        _refuse(res, f"fee page {target} is a bot check, not the page; stored prices kept")
        return False
    if not _same_address(final, target):
        # EURETINA: /euretinai-2027/registration/ redirects to the 2023 meeting's fee page
        _refuse(res, f"fee page {target} redirected to {final}; not used")
        return False
    part = body
    if pmap.section:
        part = _section_html(body, pmap.section)
        if part is None:
            res.notes.append(f"section {pmap.section!r} not found on {target}")
            return False
    else:
        part = _drop_hidden(part)
    res.tiers = _finish(_raw(part, pmap, bool(pmap.section), whole=None if pmap.section else body) or _image_tiers(part, final, pmap, _VISION[0])
                        or _ai_tiers(part, pmap, res, _AI[0]), pmap, target, "strong")
    res.complete = True
    try:
        import evidence as _ev
        res.pages.append(_evidence_page(target, body, pmap))
    except Exception:  # noqa: BLE001
        pass
    return True


def _read(pmap: PricingMap, html: str, url: str, fetch, res: PriceRead) -> PriceRead:
    loc = pmap.location
    if loc == "booking_page":
        return res                                  # read_prices goes straight to the booking page
    if loc == "none":
        res.complete = True
        res.notes.append("map: no prices on the event's own site")
        return res
    if loc in NOT_YET_READ:
        res.notes.append(f"map: {loc} reading not built yet; stored prices kept")
        return res
    if pmap.applies_to == "shared":
        res.notes.append("map: shared fee page matching not built yet; stored prices kept")
        return res
    if not html:
        res.notes.append("event page not read")
        return res
    if _is_challenge(html):
        _refuse(res, "event page is a bot check, not the page; stored prices kept")
        return res
    if loc in ("page", "tab", "image"):
        if not _read_own_page(pmap, html, url, res):
            return res
    elif loc == "page_data":
        res.tiers = _finish(_page_data(html, pmap), pmap, url, "own_page")
        res.complete = True
    elif loc == "subpage":
        target = _target_url(pmap, html, url)
        if not target:
            res.notes.append("mapped fee link not found on the event page")
            return res
        if _host(target) != _host(url):
            res.notes.append(f"mapped fee page {target} is on another site; not followed")
            return res
        got = fetch(target)
        if got == NOT_FOUND and pmap.page_fallback:
            # the map says: no fee page means the fees sit on the event page itself (only a real 404/410, never a
            # failed fetch - a congress's fee page that timed out must not be replaced by a partial event-page table)
            res.notes.append(f"fee page {target} does not exist; read the event page")
            if not _read_own_page(pmap, html, url, res, use_section=False):
                return res
        elif not _read_fee_page(pmap, target, None if got == NOT_FOUND else got, res):
            return res
    if res.complete and not res.tiers:
        # nothing parsed at the mapped place: a layout change or a miss, never proof the prices are gone. Only
        # location='none' says an event has no prices; this read keeps the stored ones
        res.complete = False
        res.pages = []
        res.notes.append(f"no prices parsed at the mapped {loc}; stored prices kept")
        return res
    res.notes.append(f"read {len(res.tiers)} price(s) from {loc}")
    return res
