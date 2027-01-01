"""BIA (British Infection Association) events: concrete5 site, family subclass.

`/education-events/infection-events` is a concrete5 `event_list` block: server-rendered cards
(`ccm-block-calendar-event-list-event`, title link `...?occurrenceID=N`, date "18 Nov 2026 - 22 Nov 2026"),
limited to 20 items per load (`data-page="20"`; the Load more control only appears past that, 8 events today).
Event pages are free prose: venue / format sit in sentences ("at Millennium Point in Birmingham",
"held in London and online", "| 12th October 2026 | 8:30am - 4:00pm | Holiday Inn, ..."), and registration and
fees live on external Fitwise / EventsAir or society sites, stored as `organiser_url`.

Fees, the street address and a virtual ticket stand only on the event's OWN site (Jan 2027: four of six events had no
or half of their prices), so `_own_site` opens its registration and venue pages (event_site.py). A site counts as the
event's own when BIA links its front page and the address or that page names this year's event; a page shared by
several events (escv.eu/workshops) is not opened.
"""
import re
from datetime import date
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urljoin, urlparse

from . import event_site
from .tribe_events import html_to_lines
from .wordpress_generic import WordPressGenericExtractor, clip_venue, split_location

_UK_CITIES = {"London", "Birmingham", "Glasgow", "Edinburgh", "Manchester", "Liverpool", "Leeds", "Cardiff", "Bristol", "Newcastle", "Belfast", "Sheffield", "Nottingham", "Oxford", "Cambridge"}
_OWN_HOST = "britishinfection.org"
_LINK_RE = re.compile(r"""<a\b[^>]*href=["'](https?://[^"']+)["'][^>]*>(.*?)</a>""", re.I | re.S)
_SKIP_HOST_RE = re.compile(r"safelinks\.protection|facebook|linkedin|twitter|x\.com|youtube|instagram|mailto|google\.|bit\.ly|britishinfection", re.I)
_REG_TEXT_RE = re.compile(r"register|registration|book|here|website|find out more|visit|^\s*https?://", re.I)     # the last: a link shown as its address (obic.org.uk)
_PROSE_VENUE_RES = [
    re.compile(r"\b(?:at|in)\s+(?:the\s+)?([A-Z][\w&' .-]{2,50}?)\s+in\s+([A-Z][a-z]+(?: [A-Z][a-z]+)?)\b(?= on\b|[.,]| for\b)"),   # at Millennium Point in Birmingham on
    re.compile(r"\bat the\s+([A-Z]{2,}[\w ]*),\s+([A-Z][a-z]+),\s+(UK|United Kingdom)\b"),                                    # at the SEC, Glasgow, UK
    re.compile(r"\bheld at\s+(?:the\s+)?((?:[\w&'-]+ ){1,4}?(%s))\b(?= by\b| on\b| and\b|[.,])" % "|".join(sorted(_UK_CITIES))),   # held at voco Sheffield by IHG
]
_PIPE_DATE_RE = re.compile(r"^\s*\d{1,2}(?:st|nd|rd|th)?(?:\s*[-\u2013]\s*\d{1,2}(?:st|nd|rd|th)?)?\s+[A-Z][a-z]+\s+20\d\d\s*,?\s*")


def _place_segment(line: str, title: str) -> str:
    """The part of a "date | venue, city | website" line that names the place: '' when the line holds only a date, a title
    or a link (Dec 2026: the link was stored as the venue of four events)."""
    for seg in reversed(re.sub(r"\s*\([^)]*\)", "", line).split("|")):
        if re.search(r"https?://|www\.|\bwebsite\b", seg, re.I) or seg.strip().lower() == title.strip().lower():
            continue
        seg = _PIPE_DATE_RE.sub("", seg).strip()
        if seg and not re.match(r"\d{1,2}[:.]\d{2}", seg):
            return seg
    return ""


_POSTCODE_RE = re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]? ?\d[A-Z]{2}\b")
_VENUE_LINK_RE = re.compile(r"""(?is)<a\b[^>]*\bhref\s*=\s*["']([^"'#]+)["'][^>]*>\s*(?:<[^>]+>\s*)*venue\b""")
_VIRTUAL_RE = re.compile(r"\bvirtual (?:option|ticket|attendance)\b|\(virtual\)", re.I)


def own_fees(html: str, start: date) -> event_site.FeeRead:
    """event_site's ticket tables, for the three ways these sites differ: a ticket priced "FREE", the early price on a row of
    its own ("Early Bird (until 31st January 2027)"), and OBIC's two heading rows."""
    both = _both_days(html, start)
    if both is not None:
        return both
    read = event_site.fee_tables(re.sub(r"(?i)>\s*FREE\s*(?=<)", ">\u00a30", html or ""), start, "GBP")
    for t in read.tiers:
        row = event_site.column([t["tier_label"]])
        if row.early and row.deadline:
            t.update(tier_label=row.name, is_early_bird=True, early_bird_deadline=row.deadline)
    return read


def _both_days(html: str, start: date) -> Optional[event_site.FeeRead]:
    """OBIC: "BOTH DAYS | ONE DAY" over "By 8th March | From 9th March | (No early bird)". None when the page has no such table;
    any cell that is not one price, or a changed heading, refuses it."""
    for table in event_site._TABLE_RE.findall(html or ""):
        rows = [[event_site.plain(c) for c in r] for r in event_site._grid(table)]
        if not rows or not re.match(r"(?i)registration package$", rows[0][0]):
            continue
        by = re.fullmatch(r"(?i)by (\d+)(?:st|nd|rd|th) (\w+)", rows[1][1]) if len(rows) > 2 and len(rows[1]) == 4 else None
        until = event_site.one_date(f"{by[1]} {by[2]} {start.year}") if by else None
        if [c.upper() for c in rows[0][1:] if c] != ["BOTH DAYS", "BOTH DAYS", "ONE DAY"] or not until or until >= start \
                or not rows[1][2].lower().startswith("from ") or "no early bird" not in rows[1][3].lower():
            return event_site.FeeRead([], event_site.UNCLEAR)
        tiers = []
        for who, *cells in rows[2:]:
            if event_site._NOT_TICKET_RE.search(who):
                continue
            got = [event_site._price(c, "GBP") for c in cells]
            if len(got) != 3 or not got[0] or not got[1] or not (got[2] or event_site._NO_PRICE_RE.match(cells[2])):
                return event_site.FeeRead([], event_site.UNCLEAR)
            if got[0] == got[1]:                                   # one price for both periods
                tiers.append(event_site.tier([who, "Both days"], *got[0]))
            else:
                tiers += [event_site.tier([who, "Both days", "Early bird"], *got[0], True, until.isoformat()),
                          event_site.tier([who, "Both days", "Standard"], *got[1])]
            if got[2]:
                tiers.append(event_site.tier([who, "One day"], *got[2]))
        return event_site.FeeRead(tiers, event_site.OK if tiers else event_site.NONE)
    return None


def address(lines: List[str], venue: str) -> str:
    """The street address printed right under (or after) the venue's name: "119 Norfolk St, Sheffield, S1 2JE"; "" without one."""
    for n, ln in enumerate(lines):
        if not ln.lower().startswith(venue.lower()):
            continue
        rest = re.sub(r"^(?: by IHG)?[\s,]*", "", ln[len(venue):])
        got = [rest] if rest else []
        for nxt in lines[n + 1:n + 6]:
            if len(nxt) > 90:
                break
            got.append(re.sub(r"(?i)^address:\s*", "", nxt).strip(" ,"))
            code = _POSTCODE_RE.search(got[-1])
            if code:
                got[-1] = got[-1][:code.end()]                     # OBIC prints the country in Danish after it
                return ", ".join(got) if re.search(r"(?i)\b(?:st|street|rd|road|lane|way|avenue|square|place)\b", ", ".join(got)) else ""
    return ""


class BiaExtractor(WordPressGenericExtractor):
    SOURCE_TYPE = "listing"

    LISTING_URL = "https://www.britishinfection.org/education-events/infection-events"
    SOCIETY = "BIA"
    DEFAULT_SPECIALTY = "Infectious Disease"
    PREFER_DEFAULT_SPECIALTY = True
    DEFAULT_CURRENCY = "GBP"
    EXTERNAL_LINKS = False

    def detail_from_html(self, html: str, shell: Dict[str, Any], llm_call: Callable[[str], Optional[str]]) -> Dict[str, Any]:
        out = super().detail_from_html(html, shell, llm_call)
        lines = html_to_lines(re.sub(r"(?is)<(script|style|nav|header|footer)\b.*?</\1\s*>", " ", html))
        title = shell.get("title") or ""
        idx = next((i for i, l in enumerate(lines) if l.strip() == title.strip()), 0)
        body = lines[idx + 1: idx + 14]
        text = " ".join(body)
        if re.search(r"https?://|www\.|\bwebsite\b", out.get("venue_name") or "", re.I) or (out.get("venue_name") or "").strip().lower() == title.strip().lower():
            out.pop("venue_name", None)                            # the generic reader took the link or the title for the venue
        if not (out.get("venue_name") or out.get("city")):
            piped = next((l for l in body if "|" in l and re.search(r"20\d\d|\d(?:st|nd|rd|th)", l)), None)
            semi = re.search(r";\s*([A-Z][a-z]+),\s*([A-Z][\w &'-]{3,50}?)\s+(?:In-person|Online|Virtual)", text)
            seg = _place_segment(piped, title) if piped else ""
            if seg:                                                # "... | 12th October 2026 | 8:30am - 4:00pm | Holiday Inn, Birmingham Airport - NEC by IHG"
                parts = [p.strip() for p in seg.split(",")]
                out["venue_name"] = clip_venue(parts[0])
                if len(parts) > 1:
                    cm = re.match(r"[A-Z][a-z]+(?: [A-Z][a-z]+)?", parts[1])
                    if cm and not re.search(r"\b(?:USA|US|UK)\b|[A-Z]{2}$", parts[1]):
                        out["city"] = cm.group(0)
                    elif re.search(r"\bUSA\b", parts[-1]):
                        out["region"] = "United States"
            elif semi:                                             # "7th-8th December; London, Royal College of Physicians In-person and virtual attendance"
                out["city"], out["venue_name"] = semi.group(1), semi.group(2).strip()
            else:
                for rx in _PROSE_VENUE_RES:
                    m = rx.search(text)
                    if m:
                        out["venue_name"], out["city"] = m.group(1).strip(), m.group(2).strip()
                        break
        if not out.get("city"):
            m = re.search(r"\b(?:held )?in ([A-Z][a-z]+) and online\b", text)
            if m:
                out["city"] = m.group(1)
        if re.search(r"\band online\b|\bhybrid\b|in-person and virtual", text, re.I) and (out.get("city") or out.get("venue_name")):
            out["event_format"] = "hybrid"
        elif (out.get("venue_name") or out.get("city")) and not out.get("event_format"):
            out["event_format"] = "in_person"
        elif not out.get("event_format") and re.search(r"\bonline\b|\bwebinar\b|\bvirtual\b", text[:400], re.I):
            out["event_format"] = "online"
        if out.get("city") and re.search(r"\sAirport|\s-\s", out["city"]):
            out["city"] = re.split(r"\s+(?:Airport|-)", out["city"])[0]        # "Birmingham Airport - NEC by IHG" -> Birmingham
        if out.get("city") in _UK_CITIES and not out.get("region"):
            out["region"] = "United Kingdom"
        # registration / fees are on an external site: keep it as organiser_url for the explorer
        for m in _LINK_RE.finditer(re.sub(r"(?is)<(nav|header|footer)\b.*?</\1\s*>", " ", html)):
            href, txt = m.group(1), re.sub(r"<[^>]+>", " ", m.group(2))
            if _SKIP_HOST_RE.search(href) or _OWN_HOST in href:
                continue
            if _REG_TEXT_RE.search(txt) or "eventsair" in href:
                out["organiser_url"] = href
                break
        start = str(out.get("start_date") or shell.get("start_date") or "")[:10]
        read = event_site.FeeRead([], event_site.NONE)
        if re.fullmatch(r"20\d\d-\d\d-\d\d", start):
            read = self._own_site(out, " ".join(lines), date.fromisoformat(start))
        event_site.own_verdict(self, read)
        return out

    def _own_site(self, out: Dict[str, Any], said: str, start: date) -> event_site.FeeRead:
        """Prices, street address and the virtual ticket from the event's own site."""
        none, base = event_site.FeeRead([], event_site.NONE), str(out.get("organiser_url") or "")
        where = urlparse(base)
        if where.path.strip("/") or where.query or not where.hostname or _OWN_HOST in where.hostname:
            return none
        get = lambda url: event_site.get(url, getattr(self, "browser", None)) or ""   # noqa: E731
        home = get(base)
        day = rf"(?<!\d){start.day}(?:st|nd|rd|th)?\b[^.|]{{0,20}}\b{start:%B}\s+{start.year}\b"
        if not home or not (str(start.year) in where.hostname or re.search(day, " ".join(event_site.page_lines(home)))):
            return none                                            # a society's general site, or another year's
        read = none
        for link in event_site.registration_links(home, base)[:event_site.MAX_PAGES]:
            page = get(link)
            read = own_fees(page, start)._replace(url=link)
            if read.tiers:
                event_site.set_tiers(out, read.tiers, link, "strong")
                break
        venue = _VENUE_LINK_RE.search(home) if out.get("venue_name") else None
        if venue:
            url = urljoin(base, venue[1])
            street = address(event_site.page_lines(get(url)), out["venue_name"]) if event_site._host(url) == event_site._host(base) else ""
            if street:
                out["venue_address"] = street
                event_site.give_evidence(out, url, "strong", f"Venue: {out['venue_name']}, {street}")
        virtual = next((t["tier_label"] for t in read.tiers if _VIRTUAL_RE.search(t["tier_label"])), None)
        if virtual and _VIRTUAL_RE.search(said) and out.get("event_format") != "online" and (out.get("venue_name") or out.get("city")):
            out["event_format"] = "hybrid"                         # BIA says so and a virtual ticket is on sale
            out["_evidence"] = sorted(set(out.get("_evidence") or []) | {"event_format"})
        return read
