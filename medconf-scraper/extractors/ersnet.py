"""ERS (European Respiratory Society) events: WordPress family subclass with ERS's own fee and abstract reader.

ERS publishes one events list but five kinds of event page (checked on all 32 live events, 22 Dec 2026):
  * course (www.ersnet.org/events/…): the fees are a table in the "Fees" tab; read by the pricing step, whose map for
    source 60 names that tab (pricing_maps_test.py);
  * research seminar (www.ersnet.org/events/…): no fee table, one sentence "Attendance is free of charge"; the abstract
    date is in the "Abstract submission" tab ("upload your abstract … by the registration deadline (31 January, 2027)");
  * conference (channel.ersnet.org/event-NNN-…): fees and abstracts are on their own pages (/hp-NNN-1-registration,
    /hp-NNN-1-abstracts-and-bursaries) linked from the event's menu, never on the event page;
  * academy / virtual school (channel.ersnet.org/…): the fees are only in a tab whose address
    (/container-detail-media-viewer.php?id=…) ERS's robots.txt disallows ("Disallow: /*?"). Owner decision 22 Dec 2026:
    keep to that rule - these events show no price and the link to ERS;
  * webinar (channel.ersnet.org/media-NNN-…): one line "Fees: Free for ERS members / €10 for non-members".
A sub-page is used only when the event page itself links it AND its <title> carries the event's own title. A price that
cannot be labelled with certainty is left out (the stored prices are then kept)."""
import html as _html
import re
from datetime import date
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

import robots_gate
from logger import logger

from .http_fetch import fetch_html
from .wordpress_generic import _COUNTRIES, WordPressGenericExtractor, dedupe_consecutive, find_dates, html_to_lines

_CHROME_RE = re.compile(r"(?is)<(script|style|svg|noscript|nav|footer|aside|template)\b.*?</\1\s*>")
_TITLE_RE = re.compile(r"(?is)<title[^>]*>(.*?)</title>")
_MENU_LINK_RE = re.compile(r"""(?is)<a\b[^>]*\bhref=["'](/hp-\d+-[^"'?#]+)["'][^>]*>(.*?)</a\s*>""")

# "Fees: Free for ERS members / €10 for non-members"; "Fees: Free for ERS members and non-members"
_WEBINAR_FEE_RE = re.compile(r"(?i)^fees?\s*:\s*(.+)$")
_FEE_PART_RE = re.compile(r"(?i)^(?:(?P<free>free)|€\s?(?P<amt>\d[\d,]*(?:\.\d{2})?))\s+for\s+(?P<who>[a-z][a-z \-]{2,40})$")
_FREE_ALL_RE = re.compile(r"(?i)^free(?:\s+(?:for\s+(?:all|everyone|(?:ers\s+)?members\s+and\s+non[- ]members)|of\s+charge))?\.?$")
# the event itself is free, in ERS's own words (seminars, satellites, scientific workshops)
_FREE_EVENT_RES = tuple(re.compile(p) for p in (
    r"(?i)\bAttendance is free(?: of charge)?\b(?!\s+for\b)",
    r"(?i)\bRegistration for this (?:workshop|event|seminar|webinar|conference) is free\b(?!\s+for\b)",
    r"(?i)^(?:\d[^|]{4,40}\|\s*)?Free online event$",
    r"^FREE registration$",
))

_ABSTRACT_CLOSED_RE = re.compile(r"(?i)\babstract submissions?\b[^.?]{0,120}?\b(?:is|are)\s+(?:now\s+)?closed\b")
_ABSTRACT_OPEN_RES = (
    re.compile(r"(?i)\babstract submissions?\b[^.?]{0,120}?\b(?:is|are)\s+(?:now\s+)?open\b"),
    re.compile(r"(?i)\byou may upload your abstract\b"),
)
_ABSTRACT_DEADLINE_RES = (
    re.compile(r"(?i)\bdeadline to submit is\s+([^.;()]{6,40})"),
    re.compile(r"(?i)\bupload your abstract\b[^.()]{0,90}\bdeadline\s*\(([^()]{6,40})\)"),
)


_TAB_NAMES = frozenset({"Description", "Fees", "Policies", "Bursary", "Bursaries", "Venue", "Case submission", "Abstract submission",
                        "Practical information", "CME information"})
_BANNER_RE = re.compile(r"^(?P<part>Part \w+\s*:\s*)?(?P<when>\d{1,2}\b[^|]{0,40}?\b20\d\d)\s*[|\-–]\s*(?P<where>\D.{3,90})$")


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", _html.unescape(s or "").lower()).strip()


def _plain(fragment: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", fragment or ""))).strip()


def _lines(html: str) -> List[str]:
    # a line break in the HTML source is only a space: a sentence wrapped in the source stays one line
    return dedupe_consecutive(html_to_lines(re.sub(r"(?<=[^>\s])[ \t]*\n\s*(?=[^<\s])", " ", _CHROME_RE.sub(" ", html or ""))))


def _one_date(text: str) -> Optional[str]:
    ds = find_dates(text)
    return ds[0]["start"] if len(ds) == 1 and not ds[0]["range"] else None


def _venue_line(lines: List[str], i: int) -> Optional[str]:
    """The line after "… will take place at the following location": a building's name, else None."""
    ln = lines[i].strip() if i < len(lines) else ""
    return ln if 4 <= len(ln) <= 80 and not re.search(r"(?i)^(?:tel|phone|fax|hotel booking)\b|[.:]$|^\d", ln) else None


def _tier(label: str, amount: float, early: bool = False, deadline: Optional[str] = None) -> Dict[str, Any]:
    return {"tier_label": label, "price_gbp": float(amount), "currency": "EUR", "is_early_bird": early,
            "early_bird_deadline": deadline}


def webinar_fee_tiers(lines: List[str]) -> List[Dict[str, Any]]:
    """The tiers of the webinar "Fees:" line. Every part must read as one group with one price, else nothing."""
    for ln in lines:
        m = _WEBINAR_FEE_RE.match(ln)
        if not m:
            continue
        rest = m.group(1).strip()
        if _FREE_ALL_RE.match(rest):
            return [_tier("Registration · Free", 0)]
        tiers = []
        for part in re.split(r"\s*/\s*", rest):
            p = _FEE_PART_RE.match(part.strip().rstrip("."))
            if not p:
                return []
            who = re.sub(r"\s+", " ", p.group("who")).strip()
            who = who[0].upper() + who[1:]
            tiers.append(_tier(who, 0 if p.group("free") else float(p.group("amt").replace(",", ""))))
        return tiers
    return []


def free_event_sentence(lines: List[str]) -> Optional[str]:
    """The page's own statement that this event costs nothing, or None. A page that prints any euro amount is not read
    as free (the fees may be for something else, but the page then needs a person or a table)."""
    if any(re.search(r"€\s?\d|\d\s?€|\bEUR\s?\d", ln) for ln in lines):
        return None
    for rx in _FREE_EVENT_RES:
        for ln in lines:
            m = rx.search(ln)
            if m:
                return m.group(0)
    return None


_TABLE_RE = re.compile(r"(?is)<table\b[^>]*>(.*?)</table\s*>")
_ROW_RE = re.compile(r"(?is)<tr\b[^>]*>(.*?)</tr\s*>")
_CELL_RE = re.compile(r"(?is)<t[dh]\b[^>]*>(.*?)</t[dh]\s*>")
_SPAN_RE = re.compile(r"""(?i)\b(?:row|col)span=["']?(?:[2-9]|1\d)""")
_HEADING_RE = re.compile(r"(?is)<h[1-6]\b[^>]*>(.*?)</h[1-6]\s*>")
_EURO_RE = re.compile(r"\u20ac\s?(\d{1,3}(?:,\d{3})+|\d+)(\.\d{2})?")


def _column(text: str) -> Tuple[str, bool, Optional[str]]:
    """A fee column's heading: "Early-bird (until 31 March, 2027)" -> ("Early bird", True, "2027-03-31"),
    "Regular fees" -> ("Regular", …), "Fee" -> ("", …); any other heading is kept as printed."""
    name = re.sub(r"\s*\([^)]*\)?\s*$", "", text).strip(" *:")
    if re.fullmatch(r"(?i)early[- ]*bird(?: fees?)?", name):
        m = re.search(r"(?i)\b(?:until|before|by)\s+([^()]{6,30})", text)
        return "Early bird", True, _one_date(m.group(1)) if m else None
    if re.fullmatch(r"(?i)(?:regular|standard)(?: fees?)?", name):
        return name.split()[0].capitalize(), False, None
    if re.fullmatch(r"(?i)(?:registration )?fees?", name):
        return "", False, None
    return name, False, None


def fee_page_tiers(html: str) -> List[Dict[str, Any]]:
    """The fee tables of a registration page: "Category | Early-bird (until …) | Regular fees" (or one "Fee" column)
    over one row per ticket group, under a heading that says onsite or online
    when the event sells both. All or nothing: a price cell that is not one euro amount, a merged cell, a column
    without a heading, or two prices under one label mean the table was not understood, and nothing is returned."""
    html = _CHROME_RE.sub(" ", html or "")
    out: List[Dict[str, Any]] = []
    for t in _TABLE_RE.finditer(html):
        rows = [[_plain(c) for c in _CELL_RE.findall(r)] for r in _ROW_RE.findall(t.group(1))]
        rows = [r for r in rows if any(r)]
        if not any(_EURO_RE.search(c) for r in rows for c in r):
            continue                                         # a dates / timeline table
        if _SPAN_RE.search(t.group(1)):
            return []
        cols = [("", False, None)] * (len(rows[0]) - 1)
        if not _EURO_RE.search(" ".join(rows[0])):
            cols = [_column(c) for c in rows[0][1:]]
            rows = rows[1:]
        if len(cols) > 1 and len({c[0] for c in cols if c[0]}) != len(cols):
            return []
        above = [_plain(h) for h in _HEADING_RE.findall(html[:t.start()])]
        mode = re.search(r"(?i)\b(onsite|online)\b", above[-1]) if above else None
        for r in rows:
            who = r[0].strip(" *:")
            if not who or len(r) != len(cols) + 1:
                return []
            for cell, (col, early, deadline) in zip(r[1:], cols):
                m = _EURO_RE.fullmatch(cell.strip(" *"))
                if not m:
                    return []
                label = " · ".join(x for x in (mode.group(1).capitalize() if mode else "", who, col) if x)
                out.append(_tier(label, float(m.group(1).replace(",", "") + (m.group(2) or "")), early, deadline))
    if len({t["tier_label"].lower() for t in out}) != len(out):
        return []
    return out


def abstract_call(lines: List[str], today: Optional[date] = None) -> Optional[Tuple[bool, Optional[str], str]]:
    """(open, deadline, the sentence read) from ERS's own wording, or None when the page says nothing about a call."""
    today = today or date.today()
    for ln in lines:
        if _ABSTRACT_CLOSED_RE.search(ln):
            return False, None, ln
    deadline = said = None
    for ln in lines:
        for rx in _ABSTRACT_DEADLINE_RES:
            m = rx.search(ln)
            if m and _one_date(m.group(1)):
                deadline, said = _one_date(m.group(1)), ln
                break
        if deadline:
            break
    if deadline:
        return deadline >= today.isoformat(), deadline, said
    for ln in lines:
        if any(rx.search(ln) for rx in _ABSTRACT_OPEN_RES):
            return True, None, ln
    return None


class ErsnetExtractor(WordPressGenericExtractor):
    SOURCE_TYPE = "listing"

    LISTING_URL = "https://www.ersnet.org/events/"
    SOCIETY = "ERS"
    DEFAULT_SPECIALTY = "Respiratory Medicine"
    PREFER_DEFAULT_SPECIALTY = True
    DEFAULT_CURRENCY = "EUR"
    # the card grid also links to channel.ersnet.org: /event-NNN-... (conferences) and /media-NNN-... (webinars)
    EVENT_LINK_RE = re.compile(r"^/(?:events/(?!page/)[^/?#]+|event-\d+[^/?#]*|media-\d+[^/?#]*)/?$")

    def venue_from_lines(self, lines, shell):
        """Venue panel: either a second 'Venue' heading (the first is the tab) followed by the address lines,
        or an unheaded block right before 'Cancellation policy'. Both end with the country line."""
        heads = [i for i, l in enumerate(lines) if l == "Venue"]
        if len(heads) >= 2:
            block = []
            for ln in lines[heads[1] + 1:heads[1] + 9]:
                if re.match(r"(?i)tel\b|phone|e-?mail|website", ln):
                    continue
                block.append(ln)
                if ln in _COUNTRIES:
                    return ", ".join(block)
            return None
        if "Cancellation policy" not in lines:
            return None
        block = []
        for ln in reversed(lines[:lines.index("Cancellation policy")]):
            if len(ln) > 60 or re.search(r"[\u20ac\u00a3$]|member|fee", ln, re.I) or len(block) >= 6:
                break
            block.append(ln)
        block.reverse()
        return ", ".join(block) if block and block[-1] in _COUNTRIES else None

    # ---- ERS's own fees, abstracts and place ------------------------------
    def _sub_page(self, url: str) -> Optional[str]:
        if not robots_gate.allowed(url):
            logger.info(f"ERS: sub-page not read, robots.txt disallows it ({url})")
            return None
        body = fetch_html(url, browser=getattr(self, "browser", None))
        return body if body and len(body) > 200 else None

    def _menu_page(self, html: str, base: str, word: str) -> Optional[Tuple[str, str]]:
        """(url, html) of the conference menu page whose name starts with `word`, only when its <title> carries the
        event page's own title (the site's shared menus link other conferences' pages too)."""
        own = _TITLE_RE.search(html or "")
        name = re.sub(r"(?i)\s+ERS Respiratory Channel\s*$", "", _plain(own.group(1)) if own else "").strip(" -–")
        name = _norm(re.sub(r"(?i)^(?:home|landing page)\s*[-–]\s*", "", name))
        if len(name) < 8:
            return None
        links = {urljoin(base, m.group(1)) for m in _MENU_LINK_RE.finditer(html or "")
                 if _norm(_plain(m.group(2))).startswith(word)}
        found = []
        for url in sorted(links)[:4]:
            body = self._sub_page(url)
            t = _TITLE_RE.search(body or "")
            if t and name in _norm(t.group(1)):
                found.append((url, body))
        if len(found) != 1:
            if links:
                logger.warning(f"ERS: {len(links)} '{word}' menu page(s), {len(found)} about this event - not used ({base})")
            return None
        return found[0]

    @staticmethod
    def _evidence(out: Dict[str, Any], url: str, identity: str, kind: str, text: str) -> None:
        out.setdefault("_evidence_texts", []).append({"url": url, "identity": identity, "kind": kind, "text": text})

    def _tier_evidence(self, out: Dict[str, Any], url: str, identity: str, tiers: List[Dict[str, Any]], said: str = "") -> None:
        """The prices as this reader took them from the page's cells / sentence: in the page text a price can sit
        several lines from its column heading, so the save check could not pair them."""
        rows = [f"{t['tier_label']}: €{t['price_gbp']:,.2f}" for t in tiers]
        self._evidence(out, url, identity, "structured", "\n".join(([said + "."] if said else []) + rows))
        for t in tiers:
            t["evidence_url"], t["evidence_identity"] = url, identity

    def _set_venue(self, out: Dict[str, Any], venue: str, url: str, identity: str) -> None:
        """The venue ERS names after "… will take place at the following location": given to the save check as this
        reader's own read, because no "Venue:" label sits next to it on the page."""
        out["venue_name"] = venue
        self._evidence(out, url, identity, "structured",
                       "Venue: " + ", ".join(x for x in (venue, out.get("city"), out.get("region")) if x))

    def _read_place(self, lines: List[str], out: Dict[str, Any], url: str) -> None:
        """Place and format from ERS's own banner line under the title: "17-19 March, 2027 - Mainz, Germany",
        "30 June - 2 July 2027 | Rotterdam, Netherlands, and online | #EarlyDetection2027", "15 March, 2027 | Online",
        "2 February, 2027 | Free online event"; a two-part course has one line per part ("Part 1: … | Online",
        "Part 2: … | Milan, Italy") and is hybrid. A seminar also names its venue in one sentence."""
        if str(out.get("venue_name") or "").startswith("#"):
            out.pop("venue_name")                            # the conference's hashtag, not a place
        if out.get("city") in _TAB_NAMES:
            out.pop("city")                                  # "Venue" / "Fees" are two tabs, not a label and its value
        parts = []
        for ln in lines:
            m = _BANNER_RE.match(ln)
            if m and find_dates(m.group("when")):
                place = re.fullmatch(r"([^,|]{2,40}), ([^,|]{2,40}?)(,? and online)?", m.group("where").split("|")[0].strip())
                if place and place.group(2).strip() not in _COUNTRIES:
                    place = None
                online = bool(re.match(r"(?i)(?:free )?online\b", m.group("where"))) or bool(place and place.group(3))
                if place or online:
                    parts.append((place, online))
                if not m.group("part"):
                    break
        place = next((p for p, _o in parts if p), None)
        if parts:
            online = any(o for _p, o in parts)
            out["event_format"] = "hybrid" if place and online else "online" if online else "in_person"
            # read from ERS's own banner: may correct a stored format (a stored one is otherwise never overwritten)
            out["_evidence"] = sorted(set(out.get("_evidence") or []) | {"event_format"})
        if place:
            out["city"], out["region"] = place.group(1).strip(), place.group(2).strip()
        for i, ln in enumerate(lines):
            m = re.search(r"\btake place at the following location in ([^,.]{2,40}), ([A-Z][^,.]{2,40})\.?$", ln)
            if m and m.group(2).strip() in _COUNTRIES and _venue_line(lines, i + 1):
                self._set_venue(out, _venue_line(lines, i + 1), url, "own_page")
                break

    def detail_from_html(self, html: str, shell: Dict[str, Any], llm_call: Callable[[str], Optional[str]]) -> Dict[str, Any]:
        out = super().detail_from_html(html, shell, llm_call)
        base = shell.get("booking_url") or shell.get("source_url") or ""
        lines = _lines(html)
        channel = (urlparse(base).hostname or "").lower() == "channel.ersnet.org"
        self._read_place(lines, out, base)

        if channel and out.get("city") and not out.get("venue_name"):
            sub = self._menu_page(html, base, "practical information")
            if sub:
                sub_lines = _lines(sub[1])
                at = next((i for i, ln in enumerate(sub_lines)
                           if re.search(r"\bwill take place at the following location:?$", ln)), None)
                venue = _venue_line(sub_lines, at + 1) if at is not None else None
                if venue:
                    self._set_venue(out, venue, sub[0], "strong")

        # fees
        fee_page = None
        tiers = webinar_fee_tiers(lines)
        if tiers:
            out["pricing_tiers"] = tiers
            self._tier_evidence(out, base, "own_page", tiers, next(ln for ln in lines if _WEBINAR_FEE_RE.match(ln)))
        elif channel:
            out.pop("pricing_tiers", None)
            fee_page = self._menu_page(html, base, "registration")
            if fee_page:
                tiers = fee_page_tiers(fee_page[1])
                if not tiers:
                    tiers = webinar_fee_tiers(_lines(fee_page[1]))
                if tiers:
                    out["pricing_tiers"] = tiers
                    self._evidence(out, fee_page[0], "strong", "subpage", "\n".join(_lines(fee_page[1])))
                    self._tier_evidence(out, fee_page[0], "strong", tiers)
                else:
                    logger.warning(f"ERS: registration page read but its fees were not understood ({fee_page[0]})")
        for t in out.get("pricing_tiers") or []:
            t["tier_label"] = re.sub(r"^Fees \u00b7 (?=\S)", "", t["tier_label"])      # the tab's name, not a ticket
        if not out.get("pricing_tiers") and not fee_page:
            said = free_event_sentence(lines)
            if said:
                out["pricing_tiers"] = [_tier("Registration · Free", 0)]
                self._tier_evidence(out, base, "own_page", out["pricing_tiers"], said)

        # abstracts: the event page's own words, else the conference's abstracts page
        call = abstract_call(lines)
        if call is None and channel:
            sub = self._menu_page(html, base, "abstracts")
            if sub:
                sub_lines = _lines(sub[1])
                call = abstract_call(sub_lines)
                if call:
                    self._evidence(out, sub[0], "strong", "subpage", "\n".join(sub_lines))
        if call:
            out["abstract_open"], out["abstract_deadline"], _said = call
            # an open call always carries its note: an empty one would leave a stored "closed" note beside the open call
            out["abstract_deadline_note"] = ("Abstract submission — see page for submission date" if call[0]
                                             else None if call[1] else "Abstract submission — closed")
        return out
