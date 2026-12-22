"""EADV (European Academy of Dermatology and Venereology) events: family subclass with a flat-page listing.

`/events/calendar/` is an Elementor page of "partner" meetings, not EADV's own: each card is an image link (target=_blank, to
the partner congress site) followed by `<p><strong>Title</strong></p><p>City, Country<br/>23-25 April 2026</p>`; cards are
repeated in hidden responsive variants and sorted by year (past ones stay on the page). No detail pages on eadv.org, so
shells are complete and booking_url is the partner site; fees live there (organiser_url is set for the explorer).
EADV's own meetings (the Spring Symposium and the autumn Congress) have dedicated pages `/symposium/` and `/congress/`
whose <title> reads "EADV Symposium | Dresden 20-22 May 2027 | eadv.org"; they are added as shells when still upcoming.
The venue comes from `<page>/about/the-venue/`. A UEMS diploma examination card is not a CME event and is skipped.

Fees (22 Dec 2026): every congress prints them on its own site's registration page, each in its own way, so this
reader opens that page itself (extractors/event_site.py) - ticket tables (EADV, ESPD, World Congress of Dermatology), the
tabbed list of the EHSF conference, and the Dermoscopy congress's price table, which is a picture. A registration page
that still shows the previous edition's prices gives none. When the page cannot be read, the shared pricing map is tried
as before.
"""
import html as _html
import re
import time
from datetime import date
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urljoin

from playwright.sync_api import Page

from . import event_site
from .http_fetch import fetch_html
from .tribe_events import html_to_lines
from .wordpress_generic import WordPressGenericExtractor, pick_event_dates, _iso, _mon, _meta
from .description_text import cut_at_sentence
from logger import logger

_CARD_SPLIT_RE = re.compile(r"""(?is)<a href="(https?://[^"]+)" target="_blank" rel="nofollow noopener">""")
_TEXT_RE = re.compile(r"(?is)<p><strong>(.*?)</strong></p>\s*<p>(.*?)</p>")
_OWN_PAGES = ("https://eadv.org/symposium/", "https://eadv.org/congress/")
_MON_RE = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"


def _txt(frag: str) -> str:
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", frag))).replace("\xa0", " ").strip()


_VENUE_WORD_RE = re.compile(r"(?i)\b(?:congress|convention|conference|exhibition)\s+cent(?:re|er)|\bcent(?:re|er)\b|\bhotel\b|\bpalais\b|\bmesse\b|\barena\b|\bauditorium\b|\buniversity\b|\bhall\b|\bcampus\b|\bresort\b")


def partner_venue(html: str, place: str) -> Optional[str]:
    """Venue name on a partner congress site: the short line just above the
    card's own 'City, Country' line (IFPA 2027: 'May 20-22, 2027' /
    'Waterfront Congress Centre' / 'Stockholm, Sweden'), else the first short
    line naming a venue-type building that also mentions the city."""
    lines = html_to_lines(re.sub(r"(?is)<(script|style|svg|noscript|nav|header|footer|template)\b.*?</\1\s*>", " ", html))
    city = place.split(",")[0].strip().lower()
    norm = re.sub(r"\s+", " ", place).strip().lower()
    for i, l in enumerate(lines):
        if re.sub(r"\s+", " ", l).strip().lower() == norm and i > 0:
            prev = lines[i - 1].strip()
            if 4 <= len(prev) <= 80 and not re.search(r"\d{4}", prev) and _VENUE_WORD_RE.search(prev):
                return prev
    for l in lines:
        t = l.strip()
        if len(t) <= 80 and _VENUE_WORD_RE.search(t) and city in t.lower() and not re.search(r"\d{4}|[.!?]$", t):
            return t
    return None


_WHEN = {"early bird": "Early bird", "regular period": "Regular", "late/on-site fee": "Late / on-site"}
_EURO_LINE_RE = re.compile(r"^(\d{1,4}),(\d{2}) \u20ac$")


def tabbed_fees(lines: List[str], start: date) -> event_site.FeeRead:
    """EHSF's registration page: one tab per ticket type, in it "Early Bird" / "Regular Period" / "Late/On-site Fee", and under
    the first of them the ways to attend ("on site attendance", "on site attendance + media library access") with a price
    each; the later periods repeat the prices in that order without the names. All or nothing."""
    deadlines = {}
    for ln in lines:
        m = re.match(r"(?i)(early bird|regular) fee deadline:\s*(.+)$", ln)
        if m:
            deadlines[m.group(1).lower()] = event_site.one_date(m.group(2))
    early = deadlines.get("early bird")
    if not early:
        return event_site.FeeRead([], event_site.NONE)
    if event_site.other_edition([d for d in deadlines.values() if d], start):
        return event_site.FeeRead([], event_site.OTHER_EDITION)
    tiers: List[Dict[str, Any]] = []
    i, n = 0, len(lines)
    while i < n:
        if lines[i].lower() != "early bird" or i == 0:
            i += 1
            continue
        who = re.sub(r"\s+(?:[a-z]\)[, ]*)+$", "", lines[i - 1]).strip()
        ways: List[str] = []
        periods = []
        while i < n and lines[i].lower() in _WHEN:
            when, i = _WHEN[lines[i].lower()], i + 1
            named: List[str] = []
            amounts: List[float] = []
            while i < n and (_EURO_LINE_RE.match(lines[i]) or re.match(r"(?i)on ?site attendance", lines[i])):
                m = _EURO_LINE_RE.match(lines[i])
                if m:
                    amounts.append(float(f"{m.group(1)}.{m.group(2)}"))
                else:
                    named.append(lines[i])
                i += 1
            ways = named or ways
            periods.append((when, amounts))
        if len(who) < 3 or not ways or [w for w, _a in periods] != list(_WHEN.values()) or any(len(a) != len(ways) for _w, a in periods):
            return event_site.FeeRead([], event_site.UNCLEAR)
        if re.match(r"(?i)press\b", who):
            continue
        for when, amounts in periods:
            for way, amount in zip(ways, amounts):
                tiers.append(event_site.tier([who, way[:1].upper() + way[1:], when], amount, "EUR", when == "Early bird", early.isoformat()))
    if len({t["tier_label"].lower() for t in tiers}) != len(tiers):
        return event_site.FeeRead([], event_site.UNCLEAR)
    return event_site.FeeRead(tiers, event_site.OK if tiers else event_site.NONE)


def ticket_deadlines(lines: List[str]) -> Dict[str, str]:
    """EADV's "Registration deadlines": "Full and 1-Day Ticket" / "07 Apr 2027" ... -> {"full": …, "1-day": …}: the first date
    after a ticket's name ends its early-bird price."""
    out: Dict[str, str] = {}
    at = next((i for i, l in enumerate(lines) if l == "Registration deadlines"), None)
    if at is None:
        return out
    for i in range(at + 1, min(at + 20, len(lines) - 1)):
        m = re.match(r"(?i)((?:full|1-day|virtual|symposium)(?: and (?:full|1-day|virtual))?) ticket$", lines[i])
        d = event_site.one_date(lines[i + 1]) if m else None
        for name in re.split(r"(?i) and ", m.group(1)) if d else ():
            out[name.lower()] = d.isoformat()
    return out


def hall_line(lines: List[str]) -> Optional[str]:
    """"7th World Congress of DERMOSCOPY 2027 - LYON Congress Center" -> "Lyon Congress Center"."""
    for ln in lines:
        m = re.search(r"20\d\d\s*[-\u2013|]\s*([A-Z][\w' -]{2,40}?) ((?:Congress|Convention) Cent(?:er|re))$", ln)
        if m:
            return f"{m.group(1).title() if m.group(1).isupper() else m.group(1)} {m.group(2)}"
    return None


def own_title(lines: List[str], start: str) -> Optional[str]:
    """The congress site's own name for the meeting: the heading lines right above its date line ("56th ANNUAL" / "ESDR
    MEETING" / "1-4 September 2027")."""
    for i, ln in enumerate(lines[:80]):
        d = pick_event_dates(ln.replace("\u2013", "-"), date.today())
        if not d or d[0] != start:
            continue
        name = " ".join(x for x in lines[max(0, i - 2):i] if len(x) <= 60)
        if re.search(r"(?i)\b(?:meeting|congress|conference|symposium)\b", name) and re.search(r"\d", name):
            return re.sub(r"\b(?:ANNUAL|MEETING|CONGRESS|CONFERENCE|SYMPOSIUM|INTERNATIONAL|WORLD)\b", lambda m: m.group(0).capitalize(), name)
    return None


class EadvExtractor(WordPressGenericExtractor):
    SOURCE_TYPE = "listing"

    # Bare host on purpose: since 2026-11-14 www.eadv.org answers 403 to every request
    # (robots.txt included) from the runner and from a laptop alike, while eadv.org, the
    # canonical host the own pages above already use, serves the calendar normally.
    LISTING_URL = "https://eadv.org/events/calendar/"
    SOCIETY = "EADV"
    DEFAULT_SPECIALTY = "Dermatology"
    PREFER_DEFAULT_SPECIALTY = True
    DEFAULT_CURRENCY = "EUR"
    MAX_FUTURE_DAYS = 600

    # ---- listing -----------------------------------------------------------
    def list_shells_override(self) -> Optional[List[Dict[str, Any]]]:
        html = self._fetch(self.LISTING_URL)
        if not html:
            return None
        today = date.today()
        shells: List[Dict[str, Any]] = []
        seen = set()
        parts = _CARD_SPLIT_RE.split(html)                        # [pre, href1, seg1, href2, seg2, ...]
        for href, seg in zip(parts[1::2], parts[2::2]):
            tm = _TEXT_RE.search(seg[:6000])
            if not tm:
                continue
            title = _txt(re.sub(r"(?is)<strong>\s*</strong>", "", tm.group(1)))
            lines = [x for x in (_txt(p) for p in re.split(r"(?i)<br\s*/?>", re.sub(r"(?is)<strong>.*", "", tm.group(2)))) if x]
            if not title or not lines or re.search(r"(?i)\bexamination\b", title):
                continue
            d = self._dates(lines[-1], href, today)
            if not d or d[1] < today.isoformat() or (date.fromisoformat(d[0]) - today).days > self.MAX_FUTURE_DAYS:
                continue
            key = (re.sub(r"\W+", "", title.lower()), d[0])
            if key in seen:
                continue
            seen.add(key)
            place = lines[0] if len(lines) > 1 else None
            remote = any(re.search(r"(?i)\bremote\b|\bonline\b|\bvirtual\b", x) for x in lines[1:-1])
            url = _html.unescape(href)
            shells.append({"title": title, "booking_url": url, "source_url": url, "start_date": d[0], "end_date": d[1],
                           "venue_raw": place, "category": "conference", "_place": place, "_remote": remote, "_partner": True})
        # the calendar's editors sometimes copy a card and leave the old title on it (the ESDR meeting, 1-4 September 2027, is
        # headed "26th World Congress of Dermatology"): a title used for two sites is checked against the second one's own page
        first: Dict[str, str] = {}
        for sh in shells:
            if first.setdefault(sh["title"].lower(), sh["booking_url"]) != sh["booking_url"]:
                sh["_title_in_doubt"] = True
        shells += self._own_events(today, seen)
        logger.info(f"{self.SOCIETY}: {len(shells)} upcoming events ({sum(1 for s in shells if s.get('_partner'))} partner, rest EADV's own)")
        return shells or None

    @staticmethod
    def _dates(line: str, href: str, today: date):
        line = line.replace("–", "-")
        d = pick_event_dates(line, today)
        if d:
            return d
        m = re.match(rf"(\d{{1,2}})\s*-\s*(\d{{1,2}})\s+({_MON_RE})$", line.strip())      # "20-22 May" (year only in the URL)
        ym = re.search(r"(20\d\d)", href)
        if m and ym:
            mon = _mon(m.group(3))
            return _iso(int(ym.group(1)), mon, int(m.group(1))), _iso(int(ym.group(1)), mon, int(m.group(2)))
        return None

    def _own_events(self, today: date, seen) -> List[Dict[str, Any]]:
        out = []
        for url in _OWN_PAGES:
            time.sleep(self.REQUEST_GAP_S)
            html = fetch_html(url, browser=getattr(self, "browser", None))
            tm = re.search(r"(?is)<title>(.*?)</title>", html or "")
            if not tm:
                continue
            t = _txt(tm.group(1))
            m = re.match(r"(EADV [A-Za-z ]+?)\s*(\d{4})?\s*\|\s*([^|]+?)\s+(\d{1,2})(?:\s+(" + _MON_RE + r"))?\s*-\s*(\d{1,2})\s+(" + _MON_RE + r")(?:\s+(\d{4}))?\s*\|", t)
            if not m:
                continue
            name, ytitle, city, d1, m1, d2, m2, y = m.groups()
            year = int(y or ytitle or 0)
            if not year:
                continue
            s = _iso(year, _mon(m1 or m2), int(d1))
            e = _iso(year, _mon(m2), int(d2))
            if not s or not e or e < today.isoformat():
                continue                                        # e.g. the Congress page still shows Vienna 2026 (past)
            title = f"{name} {year}" if not re.search(r"\d{4}", name) else name
            if (re.sub(r"\W+", "", title.lower()), s) in seen:
                continue
            out.append({"title": title, "booking_url": url, "source_url": url, "start_date": s, "end_date": e, "venue_raw": city,
                        "category": "conference", "_place": city, "_remote": False, "_partner": False, "_venue_page": url + "about/the-venue/"})
        return out

    # ---- detail ------------------------------------------------------------
    def extract_detail(self, page: Page, shell: Dict[str, Any], llm_call: Callable[[str], Optional[str]]) -> Dict[str, Any]:
        html = ""
        if page is not None:
            try:
                html = page.content()
            except Exception:  # noqa: BLE001
                html = ""
        return self.detail_from_html(html, shell, llm_call)

    def _get(self, url: str) -> Optional[str]:
        return event_site.get(url, getattr(self, "browser", None))

    def _picture(self, url: str, page_html: str, start: date) -> event_site.FeeRead:
        """The fee table published as a picture: the one image on the registration page whose file name says fees ("tarifs",
        "fees", "rates"), drawn in the browser and read from the screen."""
        found = {urljoin(url, _html.unescape(m.group(1))) for m in re.finditer(r"""(?is)<img\b[^>]*\bsrc=["']([^"']+)["']""", page_html)
                 if re.search(r"(?i)tarif|\bfees?\b|[-_]fees?[-_.]|[-_]rates?[-_.]|pricing", m.group(1).rsplit("/", 1)[-1])}
        page = getattr(getattr(self, "browser", None), "page", None)
        if len(found) != 1 or page is None:
            return event_site.FeeRead([], event_site.NONE)
        png = event_site.picture_png(found.pop(), url, page)
        return event_site.read_picture(png, start) if png else event_site.FeeRead([], event_site.NONE)

    def _read_fees(self, html: str, base: str, start: date) -> event_site.FeeRead:
        own = base in _OWN_PAGES
        links = [base + "registration/"] if own else event_site.registration_links(html, base)[:event_site.MAX_PAGES]
        last = event_site.FeeRead([], event_site.NONE)
        for link in links:
            page = self._get(link)
            if not page:
                continue
            lines = event_site.page_lines(page)
            read = event_site.read_pages([(link, page)], start)
            if read.state == event_site.NONE:
                read = tabbed_fees(lines, start)
            if read.state == event_site.NONE and not own:
                read = self._picture(link, page, start)
            if not own and not self._venue_said:
                self._venue_said = (link, hall_line(lines))
            read = read._replace(url=link)
            if read.tiers and own:
                until = ticket_deadlines(lines)
                for t in read.tiers:
                    t["tier_label"] = t["tier_label"].replace("Sympsosium", "Symposium")       # the page's own misprint
                    if t["is_early_bird"]:
                        t["early_bird_deadline"] = until.get(t["tier_label"].split(" ")[0].lower())
            if read.tiers:
                return read
            if read.state != event_site.NONE:
                last = read
        return last

    def _own_call(self, out: Dict[str, Any], base: str) -> None:
        """EADV's own abstracts page keeps last year's dates under "Information for the Congress 2027 are not available yet"."""
        page = self._get(base + "scientific-programme/abstracts/")
        lines = event_site.page_lines(page or "")
        said = next((l for l in lines if re.match(r"(?i)information for the (?:congress|symposium) 20\d\d (?:is|are) not available yet", l)), None)
        if said:
            out["abstract_open"] = False
            out["abstract_deadline_note"] = f"Abstract dates for {re.search(r'20[0-9][0-9]', said).group(0)} not published yet"

    def detail_from_html(self, html: str, shell: Dict[str, Any], llm_call: Callable[[str], Optional[str]]) -> Dict[str, Any]:
        title = shell["title"]
        if shell.get("_title_in_doubt"):
            title = own_title(event_site.page_lines(html), shell["start_date"]) or title
        out: Dict[str, Any] = {"conference_name": title, "society": self.SOCIETY, "event_type": "conference",
                               "start_date": shell["start_date"], "end_date": shell["end_date"], "specialty": self.DEFAULT_SPECIALTY}
        place = shell.get("_place") or ""
        parts = [p.strip() for p in place.split(",") if p.strip()]
        venue = None
        if shell.get("_venue_page"):
            vh = fetch_html(shell["_venue_page"], browser=getattr(self, "browser", None)) or ""
            lines = html_to_lines(re.sub(r"(?is)<(script|style|svg|noscript|nav|header|footer)\b.*?</\1\s*>", " ", vh))
            ai = next((i for i, l in enumerate(lines) if re.match(r"^[\w .'-]+\d{4,5}\s+[\w-]+,\s*[A-Za-z ]+$", l) or re.search(r"\b\d{4,5}\b.*,\s*(?:Germany|Austria|France|Spain|Italy|Portugal|Greece|Czech Republic)$", l)), None)
            if ai and ai > 0:
                venue = lines[ai - 1]
                cm = re.search(r"\d{4,5}\s+([^,]+?)(?:-[A-Za-z]+)?,\s*([A-Za-z ]+)$", lines[ai])
                if cm:
                    parts = [cm.group(1).strip(), cm.group(2).strip()]
            md = _meta(vh, "og:description")
            if md:
                out["description"] = cut_at_sentence(_html.unescape(md), 600, strict=True)
        if parts:
            out["city"] = parts[0]
            if len(parts) > 1:
                out["region"] = "United Kingdom" if parts[-1] == "UK" else parts[-1]
            out["event_format"] = "hybrid" if shell.get("_remote") else "in_person"
        elif shell.get("_remote"):
            out["event_format"] = "online"
        if not venue and html and shell.get("_partner") and place:
            venue = partner_venue(html, place)
        if venue:
            out["venue_name"] = venue
        if not out.get("description"):
            md = None
            if html and shell.get("_partner"):
                md = re.sub(r"\s+", " ", _html.unescape(_meta(html, "og:description") or _meta(html, "description") or "")).strip()
            if md and len(md) >= 60 and not re.search(r"(?i)cookie|javascript|just a moment|enable", md):
                out["description"] = cut_at_sentence(md, 600, strict=True)
        base = shell.get("booking_url") or ""
        if shell.get("_partner"):
            out["organiser_url"] = base                                # fees / registration are on the partner congress site
        self._venue_said = None
        read = self._read_fees(html, base, date.fromisoformat(shell["start_date"])) if html and base else event_site.FeeRead([], event_site.NONE)
        if read.tiers:
            event_site.set_tiers(out, read.tiers, read.url, "strong")
        elif read.state == event_site.OTHER_EDITION:
            logger.info(f"{self.SOCIETY}: {title}: the registration page still shows an earlier edition's prices - none stored ({read.url})")
        # read here, or known to be last time's: no other price reader may pick that page up again
        event_site.own_verdict(self, read)
        said = self._venue_said and self._venue_said[1]
        if said and not out.get("venue_name") and (out.get("city") or "-").lower() in said.lower():
            out["venue_name"] = said
            event_site.give_evidence(out, self._venue_said[0], "strong", "Venue: " + ", ".join(x for x in (said, out.get("city"), out.get("region")) if x))
        if base in _OWN_PAGES:
            self._own_call(out, base)
        return out
