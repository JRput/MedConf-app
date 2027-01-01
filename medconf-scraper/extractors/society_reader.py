"""Base for the masterlist v2 readers: one small reader per society that reads its events, dates, venue and ticket prices
from fixed places on the society's own pages. No AI, no guessing.

A subclass gives `list_events()` (the upcoming events as shells) and `read(shell, html, url, out)` (fills `out` for one event
and returns its FeeRead, or None when the organiser has not published fees). Everything it does not read stays empty: the
shared follow-up steps that would search other pages for a price or a venue are off, because on these sites they find last
year's fees, dinners and hotel rates. Abstract dates belong to the nightly abstract reader and are never set here.

A society's calendar also lists other bodies' events. Kept: the society's own events, and events in the UK or Ireland.
Left out: events overseas that somebody else runs, exams, and events of a society that is a source of its own.
"""
import re
from datetime import date
from typing import Any, Callable, Dict, List, Optional, Tuple

import robots_gate
from browser import looks_like_challenge
from logger import logger

from . import event_site, self_check
from .base import HUMAN_CHECK_HOSTS, BaseExtractor
from .event_site import FeeRead, page_lines, plain, tier
from .tribe_events import pick_description
from .wordpress_generic import find_dates

_MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
_DAY_RE = re.compile(r"(?i)\b(?:(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
                     r"|(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?)\b,?(?:\s+(20\d\d))?")

# a line about fees, sponsors or the running order does not describe the event
_NOT_ABOUT_RE = re.compile(r"(?i)[\u00a3\u20ac$]\s?\d|\bsponsor|support this meeting|technical storage or access|purposes of personali[sz]ation|please log in|event endorsed by|registrations will be taken|signed out in seconds|^format:|^mission\b"
                           r"|^(?-i:(?:[A-Z][\w.\u2019'-]*(?: [\w.\u2019'-]+){1,3}, ){3,})")                      # a list of speakers


_POINTS_RE = re.compile(r"(?i)\b(?:accredited|approved|awarded) (?:for|with) (\d{1,3})(?![\d.]) (?:[\w-]+ )?(?:CPD|CME)\b(?: (?:points?|credits?|hours?))?")
_FULL_RE = re.compile(r"(?i)\b(?:(?:is|are|now) (?:now )?(?:fully booked|sold out)|^(?:fully booked|sold out))\b")
_THIS_FULL_RE = re.compile(r"(?i)\b(?:this|the|our) (?:\w+ ){0,2}(?:event|course|conference|congress|meeting|webinar|seminar|symposium)\b")
_MAYBE_RE = re.compile(r"(?i)\b(?:if|once|when|until|unless|before|workshops?|dinner|hotel|rooms?|early bird)\b")


def points(lines: List[str]) -> Optional[Tuple[int, str]]:
    """The whole number of CPD or CME points an event HAS been given, with its line. "Applied for" is not given, 9.5 does not
    fit the column, and two different numbers on one page are not this event's."""
    found = {int(m[1]): ln for ln in lines for m in [_POINTS_RE.search(ln)] if m}
    return next(iter(found.items())) if len(found) == 1 else None


def with_year(said: str, today: date) -> str:
    """Event calendars leave the year out of the days of the running year: "January 9" in 2027, "December 6, 2026 - February 20"."""
    return said if not said.strip() or re.search(r"20\d\d\W*$", said) else f"{said.strip()}, {today.year}"


def in_reach(start: str, today: date) -> bool:
    """The save step takes no date more than four years away (data_contract.WINDOW_YEARS_AHEAD): a later meeting waits."""
    return start <= f"{today.year + 4}{today.isoformat()[4:]}"


def fully_booked(lines: List[str]) -> str:
    """The line that says the whole event is full, else ""."""
    return next((ln for ln in lines if _FULL_RE.search(ln) and not _MAYBE_RE.search(ln)), "")


def day_in(text: str, start: date) -> Optional[date]:
    """The last day a price heading names; a day without a year is the latest one not after the event starts."""
    found = _DAY_RE.findall(text or "")
    if not found:
        return None
    d1, m1, m2, d2, year = found[-1]
    day, month = int(d1 or d2), _MONTHS[(m1 or m2).lower()]
    try:
        if year:
            return date(int(year), month, day)
        return date(start.year, month, day) if date(start.year, month, day) <= start else date(start.year - 1, month, day)
    except ValueError:
        return None


def span(text: str) -> Tuple[Optional[str], Optional[str]]:
    """The one date or date range a line states ("6 - 10 April 2027") as ISO (start, end); (None, None) if none or several."""
    found = {(d["start"], d.get("end") or d["start"]) for d in find_dates(text or "", date(2000, 1, 1))}
    return found.pop() if len(found) == 1 else (None, None)


def phase(cell: str, start: date) -> Tuple[str, bool, Optional[str]]:
    """A price heading -> (name, early bird?, its last day): "Early until 14 Dec 2026" -> ("Early", True, "2026-12-14")."""
    text = plain(cell)
    cut = re.search(r"(?i)\s*(?:[(:]|\b(?:until|on or before|before|from|register|deadline|ends)\b)", text)
    name = re.sub(r"(?i)\s+(?:registration|rates?|fees?)$", "", text[:cut.start()] if cut else text).strip(" *-\u2013")
    if name.isupper():
        name = name.capitalize()
    early = bool(re.search(r"(?i)\bearly\b|\badvance\b", name))
    last = day_in(text[cut.start():], start) if cut and early else None
    return name, early, last.isoformat() if last else None


class SocietyReader(BaseExtractor):
    SOURCE_TYPE = "listing"
    SOCIETY = ""
    SPECIALTY = ""
    CURRENCY = "GBP"
    ORGANISER = ""                       # the society's full name, for events it runs itself
    LISTING_URL = ""

    DISCOVERY_ENABLED = False
    PRICING_READER_ONLY = True
    page: Any = None
    _own_url: str = ""
    seller_silent: str = ""                       # the page of a known seller that gave no price
    OWN_ABSTRACT_VERDICT = True
    sibling_prices: List[float] = []
    KNOWN: Optional[re.Pattern] = None            # self-check: lines this reader leaves out on purpose
    OTHER_FEES: Optional[re.Pattern] = None       # self-check: the heading after which a page prices something else
    _shut: frozenset = frozenset()               # registration links that would not open in this run
    NO_PRICES_AT: Optional[re.Pattern] = None     # self-check: registration links looked at by hand that show no price ("text address")
    KNOWN_EVENTS: Optional[re.Pattern] = None     # self-check: events it leaves out on purpose
    OLDER_PAGES: Optional[re.Pattern] = None      # self-check: further pages of the list that, looked at by hand, hold past events only
    DESCRIBES_ITS_EVENTS = True                   # its text is about the one event, also where a page is shared by several (description_scrape)
    ABOUT_ON_PAGE = True                          # False: the page lists events and says nothing about one, so no line of it describes one
    unread: List[str] = []                        # self-check: a place the map names that gave nothing this time
    left_out: List[Tuple[str, str]] = []          # self-check: the days of list rows left out on purpose

    # ---- hooks -----------------------------------------------------------------------------------------------------
    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        """Upcoming events from the listing page; None when the page is not laid out as expected (the run then fails loudly)."""
        raise NotImplementedError

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        raise NotImplementedError

    # ---- shared ----------------------------------------------------------------------------------------------------
    def off_limits(self, url: str) -> bool:
        """A site that asks for a human check, or whose rules keep automated readers out: linked at most, never opened."""
        return any(h in url for h in (*HUMAN_CHECK_HOSTS, *self.FORBIDDEN_HOSTS))

    def get(self, url: str) -> str:
        """A page's HTML, robots.txt first; "" when it cannot be read."""
        if self.off_limits(url):
            return ""
        html = event_site.get(url, getattr(self, "browser", None)) or ""
        self._opened = {**getattr(self, "_opened", {}), url: html}
        return html

    def off_the_list(self, html: str, shells: List[Dict[str, Any]], today: date) -> List[str]:
        """Self-check of the list: events named or dated on the listing, the home page or the site's other calendar pages that
        were not read."""
        home = "/".join(self.LISTING_URL.split("/")[:3]) + "/"
        pages = [(self.LISTING_URL, html), (home, "" if home == self.LISTING_URL else self.get(home))]
        read = [u for s in shells for u in (s.get("page_url"), s.get("booking_url")) if u]
        out = [m for m in self_check.more_pages({self.LISTING_URL: html, **getattr(self, "_opened", {})}) if not (self.OLDER_PAGES and self.OLDER_PAGES.search(m))]
        try:
            more = self_check.calendar_pages(pages[1][1] + html, home, [self.LISTING_URL, home, *read])
            pages += [(u, self.get(u)) for u in more]
            for url, page in pages:
                out += self_check.off_the_list(page, url, [f"{s.get('title')} {s['start_date'][:4]}" for s in shells], read, today, self.KNOWN_EVENTS)
                out += self_check.other_dates(page, url, shells, today, self.KNOWN_EVENTS, self.left_out)
        except Exception as e:  # noqa: BLE001 - a check never costs the scrape
            logger.warning(f"{self.SOCIETY}: list self-check skipped ({type(e).__name__}: {e})")
        return list(dict.fromkeys(out))

    def list_shells_override(self) -> Optional[List[Dict[str, Any]]]:
        today = date.today()
        html = self.get(self.LISTING_URL)
        self.left_out, self.unread = [], []
        found = self.list_events(html, today) if html else None
        if found is None:
            logger.warning(f"{self.SOCIETY}: listing not read ({self.LISTING_URL}): {len(html)} characters, begins {' | '.join(page_lines(html)[:4])[:160]!r}")
            return []
        shells: Dict[str, Dict[str, Any]] = {}
        for s in found:
            if not s.get("start_date") or (s.get("end_date") or s["start_date"]) < today.isoformat():
                continue
            # an event is known by its booking_url: two events on one page, or a site reused every year, need a #mark of their own
            s["page_url"] = s["booking_url"]
            s["booking_url"] = s.pop("source_url", None) or s["page_url"]
            shells.setdefault(s["booking_url"], s)
        if not shells and not self.unread:                      # events that would not open are not "no events": a failed read
            self.verified_empty = "the listing page was read and shows no upcoming event"
        self.events_missed = self.unread + self.off_the_list(html, list(shells.values()), today)
        for m in self.events_missed:
            logger.warning(f"{self.SOCIETY}: SELF-CHECK on the site but not read: {m}")
        return list(shells.values())

    def elsewhere(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        """The price on the page of whoever sells the tickets, for the sites `sellers` knows."""
        from . import sellers
        from .main_list_1 import links
        near = [out.get("organiser_url") or "", shell.get("book") or ""]
        if "#" not in (shell.get("source_url") or ""):           # a page of its own: every link on it belongs to this event
            near += [u for _t, u in links(html, url)]

        def open_(at: str, drawn: str = "") -> str:
            tab = self.page or getattr(getattr(self, "browser", None), "page", None)
            page = event_site.shown(at, tab, drawn) if drawn else event_site.get(at, getattr(self, "browser", None)) or ""
            self._opened[at] = ""                                # it lists other events too: not part of the self-check
            return page
        got, asked = sellers.ask(open_, [u for u in near if u], shell["start_date"], shell.get("title") or "")
        if not got:
            self.seller_silent = asked
            return None
        if got.full:
            out["is_sold_out"] = True
            event_site.give_evidence(out, got.url, "strong", got.full)
        return whole(got.tiers, got.url)

    def extract_detail(self, page: Any, shell: Dict[str, Any], llm_call: Callable[[str], Optional[str]]) -> Dict[str, Any]:
        url = shell.get("page_url") or shell.get("booking_url") or ""
        self._opened, self._own_url, self.seller_silent, self.title_read = {}, url, "", shell.get("title") or ""
        if url.split("#")[0].rstrip("/") != (shell.get("booking_url") or url).split("#")[0].rstrip("/"):       # known by a #mark on the list: the browser is on the list, not on its page
            html = self.get(url)
        else:
            try:
                html = page.content() if page is not None else ""
            except Exception:  # noqa: BLE001
                html = ""
            if len(" ".join(page_lines(html))) < 200 and not looks_like_challenge(html):          # E-AHPBA's site breaks the browser's connection, the plain page comes through
                html = self.get(url) or html
        out: Dict[str, Any] = {"society": self.SOCIETY, "specialty": self.SPECIALTY, "_specialty_authoritative": True,
                               "event_type": self.event_type(shell.get("title") or ""), "_evidence": ["event_type"]}
        for k in ("start_date", "end_date", "start_time"):
            if shell.get(k):
                out[k] = shell[k]
        self.sibling_prices = []                                                # prices of another event on the same fees page
        self.page = page                                                        # for a booking page that is drawn by scripts
        fees = self.read(shell, html, url, out) or FeeRead([], event_site.NONE)
        if not fees.tiers and not out.get("is_sold_out"):
            fees = self.elsewhere(shell, html, url, out) or fees
        if fees.tiers:
            event_site.set_tiers(out, fees.tiers, fees.url or url, "own_page" if (fees.url or url) == url else "strong")
        if not out.get("description") and self.ABOUT_ON_PAGE:
            lines = [ln for ln in page_lines(re.sub(r"(?is)<(header|footer|nav)\b.*?</\1\s*>", " ", html)) if not _NOT_ABOUT_RE.search(ln)]
            desc = pick_description(lines, shell.get("title") or "")
            if desc:
                out["description"] = desc
        if not out.get("cpd_points"):
            given = points(page_lines(shell.get("text") or "") or page_lines(html))
            if given:
                out["cpd_points"], out["cpd_accredited"] = given[0], True
                event_site.give_evidence(out, url, "own_page", given[1])
        if not out.get("is_sold_out"):
            full = next((ln for ln in self_check.body(html) if _THIS_FULL_RE.search(ln) and fully_booked([ln])), "")
            if full:                                                            # a bare "Sold out" may be the dinner: flagged, not stored
                out["is_sold_out"] = True
                event_site.give_evidence(out, url, "own_page", full)
        if re.search(r"(?i)\.pdf(?:$|\?)", out.get("organiser_url") or ""):
            out.pop("organiser_url")                                            # a leaflet is not a booking page
        if out.get("city") and re.fullmatch(r"[A-Z]{2,4}", out.get("venue_name") or ""):
            out["venue_name"] += " " + out["city"]                              # "ICC" says little without "Belfast"
        place = ", ".join(x for x in (out.get("venue_name"), out.get("city"), out.get("region")) if x)
        if out.get("venue_name"):
            out["_location_authoritative"] = True                               # read from its fixed place: no second reader
        if place:
            event_site.give_evidence(out, url, "own_page", "Venue: " + place)
        if out.get("venue_name") and out.get("venue_address"):
            event_site.give_evidence(out, url, "own_page", "Address: " + out["venue_address"])
        out["_self_check"] = self.check(out, html)
        return {k: v for k, v in out.items() if v not in (None, "", []) or k == "_self_check"}

    def check(self, out: Dict[str, Any], own: str) -> Optional[List[Tuple[str, str]]]:
        """What the opened pages show and `out` lacks (self_check.missed); None = not checked, stored flags stay."""
        if not own:
            return None
        with_vat = [(float(t["price_gbp"]), re.search(r"incl\. (\d+)% VAT", t["tier_label"])) for t in out.get("pricing_tiers") or []]
        net = [round(p / (1 + int(m[1]) / 100), 2) for p, m in with_vat if m]           # the page prints these without the VAT: known, not missed
        try:
            found = self_check.missed(out, [own, *self._opened.values()], own, self.KNOWN, self.OTHER_FEES, [*self.sibling_prices, *net])
            line = self_check.abstract_line(own)
            if not out.get("pricing_tiers") and not out.get("is_sold_out") and not any(f == "check:prices" for f, _t in found):
                url = self._own_url
                if self.seller_silent:
                    found.append(("check:prices", f"the page that sells the tickets gave no price: {self.seller_silent}"[:240]))
                found += self.behind(self_check.unopened_fees(own, url, self._opened, self.NO_PRICES_AT, (out.get("start_date") or "")[:4])[:2],
                                     out.get("start_date") or "")
            if self._own_url.split("#")[0].rstrip("/") == self.LISTING_URL.split("#")[0].rstrip("/") and "check:" not in "".join(f for f, _t in found):
                found += self.one_click_further(out, own, line)
            return found + ([("check:abstracts", line)] if line and not (self.KNOWN and self.KNOWN.search(line)) else [])
        except Exception as e:  # noqa: BLE001
            logger.warning(f"{self.SOCIETY}: self-check skipped ({type(e).__name__}: {e})")
            return None

    def one_click_further(self, out: Dict[str, Any], listing: str, line: str) -> List[Tuple[str, str]]:
        """For an event read from a list it shares with others: opens the link to the event's own page, if the reader never did, and flags
        what stands there and was not returned."""
        at = self_check.own_page(listing, self.LISTING_URL, self.title_read, self._opened)
        if not at or self.off_limits(at) or robots_gate.slow(at):
            return []
        try:
            page = event_site.get(at, getattr(self, "browser", None)) or ""
        except Exception as e:  # noqa: BLE001 - a check never costs the scrape
            logger.info(f"{self.SOCIETY}: self-check, own page not opened ({type(e).__name__}): {at}")
            return []
        if not self_check.on_this_day(page, out.get("start_date") or ""):       # another edition, or another event of a like name
            return []
        more = self_check.missed(out, [page], page, self.KNOWN, self.OTHER_FEES, self.sibling_prices)
        last = self_check.last_day(page, out.get("start_date") or "")
        if last > (out.get("end_date") or out.get("start_date") or ""):
            more.append(("check:events", f"its own page runs to {last}, saved until {out.get('end_date')}"))
        if not out.get("pricing_tiers") and not out.get("is_sold_out") and not any(f == "check:prices" for f, _t in more):      # and its registration page (AAEM: 24 prices two links from the list)
            more += self.behind(self_check.unopened_fees(page, at, self._opened, self.NO_PRICES_AT, (out.get("start_date") or "")[:4])[:2], out.get("start_date") or "")
        return [(f, f"on its own page, never opened ({at}): {t}"[:240]) for f, t in more] or []

    def behind(self, unopened: List[str], start: str) -> List[Tuple[str, str]]:
        """Opens the registration links the reader did not follow and flags the first that shows ticket prices. Many show none (a
        form, a sign-in, a page still to be filled): those are only logged, and looked at again on the next read, so
        that prices published later are noticed."""
        tab = self.page or getattr(getattr(self, "browser", None), "page", None)
        for said in unopened:
            at = said[said.rfind("(") + 1:-1]
            if self.off_limits(at) or at in self._shut:
                continue
            try:
                if robots_gate.slow(at):                                       # asks for a longer wait between pages than we keep
                    continue
                page = event_site.get(at, getattr(self, "browser", None)) or ""
                if not page or looks_like_challenge(page):                     # asks for a browser check: once a night is enough
                    self._shut = self._shut | {at}
                got = self_check.prices_behind(page, start, self.sibling_prices)
                if not got and tab is not None and re.search(r"eventsair|cvent|eventscloud|/register", at, re.I):
                    got = self_check.prices_behind(event_site.shown(at, tab, "table, form"), start, self.sibling_prices)
            except Exception as e:  # noqa: BLE001 - a check never costs the scrape
                logger.info(f"{self.SOCIETY}: self-check link not opened ({type(e).__name__}): {at}")
                continue
            if got:
                return [("check:prices", f"no price saved, and {len(got)} amount(s) stand on a page that was not read ({', '.join(f'{a:g}' for a in got[:5])}): {at}"[:240])]
            logger.info(f"{self.SOCIETY}: self-check, no price on the unread link {at}")
        return []

    @staticmethod
    def event_type(title: str) -> str:
        if re.search(r"(?i)\b(?:course|masterclass|training)\b", title) and not re.search(r"(?i)\b(?:congress|annual meeting)\b", title):
            return "course"
        return "workshop" if re.search(r"(?i)\b(?:webinar|workshop|teaching day|study day)\b", title) else "conference"


def fee_grid(table: str, start: date, currency: str, who: Callable[[str], str] = event_site.label) -> List[Dict[str, Any]]:
    """A ticket table whose first column is the category and every other column a price: all of it, or nothing. Headings may
    be set over several rows ("Advance" over "Full registration" / "Day pass")."""
    rows = [r for r in event_site._grid(table) if any(plain(c) for c in r)]
    first = next((i for i, r in enumerate(rows) if any(event_site._price(c, currency) for c in r[1:])), None)
    if not first:
        return []
    width = len(rows[first])
    heads = []
    for j in range(1, width):
        cells = list(dict.fromkeys(plain(r[j]) for r in rows[:first] if len(r) == width and plain(r[j])))
        read = [phase(c, start) for c in cells]
        name = " \u00b7 ".join(n for n, _e, _d in read if n)
        early = any(e for _n, e, _d in read)
        heads.append((name, early, next((d for _n, e, d in read if e and d), None)))
    if len({h[0].lower() for h in heads}) != len(heads):
        return []
    out = []
    for r in rows[first:]:
        if len(r) != width or not who(r[0]):
            return []
        for cell, (name, early, last) in zip(r[1:], heads):
            price = event_site._price(cell, currency)
            if price is None and re.fullmatch(r"(?i)free", plain(cell)):
                price = (0.0, currency)
            if price is None:
                if event_site._NO_PRICE_RE.match(plain(cell)):
                    continue
                return []
            out.append(tier([who(r[0]), name], price[0], price[1], early, last))
    return out


def banded_grid(table: str, start: date, currency: str) -> List[Dict[str, Any]]:
    """A ticket table whose groups ("Member", "Non-member") are rows of their own across the whole table, over the categories of
    that group: all of it, or nothing. The group may also stand above the headings ("BGCS MEMBER RATES")."""
    rows, band, out = [[plain(c) for c in r] for r in event_site._grid(table)], "", []
    rows = [r for r in rows if any(r)]
    if len(rows) < 3 or any(len(r) != len(rows[0]) for r in rows):
        return []

    def group(r: List[str]) -> str:
        return r[0] if r[0] and len({c for c in r if c}) == 1 and (len(r) > 2 or not r[-1]) and not event_site._price(r[0], currency) else ""

    def named(text: str) -> str:
        text = re.sub(r"(?i)\s*\b(?:rates?|prices?|fees?)$", "", text.strip(" :*"))
        text = re.sub(r"\b(?:NON-)?MEMBERS?\b", lambda m: m[0].capitalize(), text)
        return "" if text.lower() == "other" else text
    if group(rows[0]):
        band = named(rows.pop(0)[0])
    heads = [phase(re.sub(r"(?i)\s*\bprices?\b", "", c), start) for c in rows[0][1:]]
    if not heads or len({h[0].lower() for h in heads}) != len(heads):
        return []
    for words in rows[1:]:
        if group(words):
            band = named(words[0])
            continue
        who = re.sub(r"\*(?=/)|\s*\*(?!/).*$", "", words[0]).strip()                       # "*Free membership offer": a note, not part of the ticket
        got = [event_site._price(c, currency) for c in words[1:]]
        if not who or not all(got):
            return []
        name = " \u00b7 ".join(x[0].upper() + x[1:] for x in re.split(r"\s+[-\u2013]\s+", who) if x.lower() != band.lower())
        out += [tier([band, name, h[0]], g[0], g[1], h[1], h[2]) for h, g in zip(heads, got)]
    return out


def price_list(table: str, currency: str) -> List[Dict[str, Any]]:
    """A table of two columns, ticket and price, under at most one heading row: all of it, or nothing."""
    out = []
    for n, r in enumerate(event_site._grid(table)):
        words = [plain(c) for c in r]
        if n == 0 and (len(words) < 2 or not words[1]):
            continue
        got = event_site._price(r[1], currency) if len(words) == 2 and words[0] else None
        if not got:
            return []
        out.append(tier([re.sub(r"(?i)\s+registration$", "", re.sub(r"\s*(?:-|\s)\s*(?=(?:Single|Both) Days?$)", " \u00b7 ", words[0])).strip(" *")], got[0], got[1]))
    return out


def tables(html: str) -> List[str]:
    """Every table's inside, each row closed: HTML lets "</tr>" be left out, and an open last row would be lost without a word."""
    out = []
    for m in event_site._TABLE_RE.finditer(html or ""):
        parts = re.split(r"(?i)(?=<tr\b)", m.group(1))
        out.append("".join(p if i == 0 or re.search(r"(?i)</tr", p) else re.sub(r"(?is)(?=</t(?:body|head|foot)\b)|\Z", "</tr>", p, count=1) for i, p in enumerate(parts)))
    return out


def see_also(html: str, url: str) -> str:
    """The page, with a link to where this society keeps its abstract dates: for `abstract_page`, when no link of the page says so."""
    return f'<p><a href="{url}">Abstract submission deadline</a></p>{html}'


def day_first(html: str, event: Dict[str, Any], heading: str) -> str:
    """Key dates written with the day above its meaning ("1 Apr 2027" / "Abstract - Call for Abstracts - CLOSE"), turned round so
    that a day is not taken for the line before it. No such list on the page: the page as it is."""
    lines = page_lines(html)
    at = next((n for n, ln in enumerate(lines) if re.search(heading, ln)), None)
    day = re.compile(r"(?:\d{1,2} [A-Z][a-z]+|[A-Z][a-z]+ \d{1,2}), ?20\d\d|\d{1,2} [A-Z][a-z]+ 20\d\d")
    pairs = [(a, b) for a, b in zip(lines[at:], lines[at + 1:]) if day.fullmatch(a) and not day.fullmatch(b)] if at is not None else []
    return f"<h1>{event.get('conference_name')}</h1>" + "".join(f"<p>{what}: {when}</p>" for when, what in pairs) if pairs else html


def whole(tiers: List[Dict[str, Any]], url: str = "") -> FeeRead:
    return event_site._whole(tiers)._replace(url=url)
