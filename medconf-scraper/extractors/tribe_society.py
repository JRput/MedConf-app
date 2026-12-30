"""UK Kidney Association (ukkidney.org) and College of Anaesthesiologists of Ireland (anaesthesia.ie): both calendars run on
The Events Calendar and are read from its public feed, which carries dates, venue record, organiser, tags and the event text.

The feed's `cost_details` is only used when it holds a value: UKKA leaves "\u00a30" in the currency field of events that say
nothing about a price, and that is not "free"."""
import html as _html
import re
from datetime import date
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from . import event_site
from .event_site import FeeRead, page_lines, plain, tier
from .society_reader import SocietyReader, fully_booked, span, whole
from .tribe_events import TribeEventsExtractor, pick_description

_UK_IE = {"united kingdom", "uk", "england", "scotland", "wales", "northern ireland", "ireland", "republic of ireland"}
_POSTCODE_RE = re.compile(r"(?i)^[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}$")
_FEE_HEAD_RE = re.compile(r"(?i)^(?:registration|course|conference|delegate)?\s*(?:fees?|costs?|prices?)\b")
_FEE_END_RE = re.compile(r"(?i)^(?:cancel|membership|ukka membership|how to|programme|register)")
_ROW_RE = re.compile(r"^(.{3,90}?)\s*(?::|-|\u2013)\s*([\u00a3\u20ac])\s?(\d[\d,]*(?:\.\d\d)?)$")
_PER_RE = re.compile(r"(?i)^([\u00a3\u20ac])\s?(\d[\d,]*(?:\.\d\d)?)\s+(per (?:person|delegate|candidate))\.?$")
_EXTRA_RE = re.compile(r"(?i)\ben[- ]suite|\broom\b|\baccommodation\b|\bextra night")
_CUR = {"\u00a3": "GBP", "\u20ac": "EUR"}


def fee_lines(lines: List[str]) -> List[Dict[str, Any]]:
    """The ticket lines under a fees heading: 'Member registration: \u00a31400', '\u00a3300 per person'."""
    out, inside = [], False
    for ln in lines:
        row, per = _ROW_RE.match(ln), _PER_RE.match(ln)
        if inside and row and not _EXTRA_RE.search(row[1]) and not event_site._NOT_TICKET_RE.search(row[1]):
            out.append(tier([row[1]], float(row[3].replace(",", "")), _CUR[row[2]]))
        elif inside and per:
            out.append(tier([per[3].capitalize()], float(per[2].replace(",", "")), _CUR[per[1]]))
        elif _FEE_HEAD_RE.match(ln) and len(ln) < 100:
            inside = True
        elif _FEE_END_RE.match(ln):
            inside = False
    return out


class _TribeSociety(SocietyReader):
    SOURCE_TYPE = "api_feed"
    API = ""
    REGISTRARS: tuple = ()                                                      # booking sites whose page says when an event is full

    @property
    def LISTING_URL(self) -> str:                                            # noqa: N802 - the base's setting, dated today
        return f"{self.API}?per_page=50&start_date={date.today().isoformat()}"

    def keep(self, e: Dict[str, Any], shell: Dict[str, Any]) -> bool:
        raise NotImplementedError

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        data = TribeEventsExtractor._parse_json_body(html)
        if not isinstance(data, dict) or "events" not in data:
            return None
        events = list(data["events"])
        for n in range(2, int(data.get("total_pages") or 1) + 1):
            more = TribeEventsExtractor._parse_json_body(self.get(f"{self.LISTING_URL}&page={n}"))
            if not isinstance(more, dict):
                return None                                                    # half a calendar is not a calendar
            events += more.get("events") or []
        out = []
        for e in events:
            v = e.get("venue") if isinstance(e.get("venue"), dict) else {}
            org = e.get("organizer") if isinstance(e.get("organizer"), list) else []
            s = {"title": plain(e.get("title") or ""), "booking_url": e.get("url"), "start_date": (e.get("start_date") or "")[:10],
                 "end_date": (e.get("end_date") or "")[:10], "start_time": None if e.get("all_day") else (e.get("start_date") or "")[11:16] or None,
                 "venue": plain(v.get("venue") or ""), "city": plain(v.get("city") or ""), "country": plain(v.get("country") or ""),
                 "postcode": (v.get("zip") or "").strip(), "organiser": plain(org[0].get("organizer") or "") if org else "",
                 "tags": [t.get("name") for t in e.get("tags") or []], "categories": [c.get("name") for c in e.get("categories") or []],
                 "website": _html.unescape(e.get("website") or ""), "text": e.get("description") or "",
                 "cost": (e.get("cost_details") or {}).get("values") or [], "currency": (e.get("cost_details") or {}).get("currency_code") or ""}
            if s["title"] and s["booking_url"] and not re.search(r"(?i)\bcancell?ed\b", s["title"]) and self.keep(e, s):
                out.append(s)
        return out

    @staticmethod
    def in_uk_ie(s: Dict[str, Any]) -> bool:
        return s["country"].lower() in _UK_IE or bool(_POSTCODE_RE.match(s["postcode"]))

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(shell["text"])
        out["description"] = pick_description(lines, shell["title"])
        opening = " ".join(lines[:4])
        if re.search(r"(?i)\bthis is a [\w-]+ course\b", opening):
            out["event_type"] = "course"
        name = shell["organiser"].split(" \u2013 ")[-1]
        if name:
            out["organiser_name"] = name
        venue, city = shell["venue"], shell["city"]
        if venue and not city and "," in venue:
            venue, city = [x.strip() for x in venue.rsplit(",", 1)]
            city = re.sub(r"^(?:North|South|East|West|Central)\s+(?=[A-Z])", "", city)
        if city and venue.lower().endswith(", " + city.lower()):
            venue = venue[: -len(city) - 2]
        if venue or city:
            out["event_format"] = "in_person"
            out["venue_name"], out["city"] = venue, city
            out["region"] = shell["country"] or ("United Kingdom" if self.in_uk_ie(shell) else "")
        elif re.search(r"(?i)\bvirtual\b", " ".join(shell["tags"])) or re.search(r"(?i)\bwebinar\b", shell["title"]):
            out["event_format"] = "online"
            if re.search(r"(?i)\bwebinar\b", opening) and out["event_type"] == "conference":
                out["event_type"] = "workshop"
        if shell["website"]:
            out["organiser_url"] = shell["website"]
        full = fully_booked(lines)
        if not full and urlparse(shell["website"]).netloc in self.REGISTRARS:   # places run out on the booking page first
            page = page_lines(event_site.shown(shell["website"], self.page, "h2"))
            if any(shell["title"].rsplit(" ", 1)[0].lower() in ln.lower() for ln in page[:40]):
                full = fully_booked(page)
                event_site.give_evidence(out, shell["website"], "strong", full)
        if full:
            out["is_sold_out"] = True
        tiers = fee_lines(lines)
        if not tiers and len(shell["cost"]) == 1 and shell["currency"]:
            tiers = [tier(["Registration"], float(shell["cost"][0]), shell["currency"])]
        return whole(tiers, url)


class UKKidneyExtractor(_TribeSociety):
    SOCIETY, SPECIALTY = "UKKA", "Nephrology"
    API = "https://ukkidney.org/wp-json/tribe/events/v1/events"
    REGISTRARS = ("app.oxfordabstracts.com",)
    COURSE_ABSTRACTS = True                                                    # the taster course takes posters

    def keep(self, e: Dict[str, Any], s: Dict[str, Any]) -> bool:
        return "External" not in s["categories"] or self.in_uk_ie(s)

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """"Poster presentation and prize opportunities" heads the one call for posters; the word prize makes the nightly
        abstract reader take it for an award, and the full stops of a mail address cut "submit to x@y.com by 8 January" in two."""
        html = re.sub(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", "us", html)
        return re.sub(r"(?i)(poster presentation) and prize(?= opportunities)", r"\1", html)


_MEETING_LINK_RE = re.compile(r'href="(https://www\.anaesthesia\.ie/[\w-]+/[\w-]*(?:conference|congress|symposium)[\w-]*/)"')
# "Mark your calendars for 26-28 May 2027 as Annual Congress returns to University College Dublin (UCD) for three days of ..."
_CONGRESS_RE = re.compile(r"(?i)Mark your calendars? for (.{4,40}? 20\d\d) as (?:the |our )?(?:CAI )?(.{4,60}?) (?:returns to|takes place (?:at|in)|comes to) (?:the )?([^(.,]{4,80}?)(?: \([A-Z]+\))?(?: for\b|[.,]|$)")


class AnaesthesiaIrelandExtractor(_TribeSociety):
    """The calendar holds exam dates, courses and the congress. The SAFE course is sold by the Association of Anaesthetists: the
    course page links that booking page, which carries the venue and the three fees (in pounds)."""
    SOCIETY, SPECIALTY = "CAI", "Anaesthetics"
    NO_PRICES_AT = re.compile(r"cai\.eventsair\.com")         # a form without a price (looked at 30 Dec 2026)
    API = "https://www.anaesthesia.ie/wp-json/tribe/events/v1/events"
    ROOT = "https://www.anaesthesia.ie/"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        """The calendar, and the College's conferences: those have a page of their own in the menu and are not on the calendar."""
        out = super().list_events(html, today)
        home = self.get(self.ROOT)
        if out is None or not home:
            return None
        links = lambda page: [u for u in sorted(set(_MEETING_LINK_RE.findall(page))) if min(map(int, re.findall(r"20\d\d", u)), default=9999) >= today.year]     # noqa: E731
        todo = links(home)
        for link in todo:                                                      # the congress has a page of all years, which alone links the new one
            page = self.get(link)
            todo += [u for u in links(page) if u not in todo] if len(todo) < 12 else []
            for ln in page_lines(page):
                c = _CONGRESS_RE.match(ln)
                days = span(c[1].replace("\u2013", "-")) if c else (None, None)
                if days[0]:
                    out.append({"title": f"CAI {c[2]} {days[0][:4]}", "booking_url": link, "start_date": days[0], "end_date": days[1], "own_page": True,
                                "venue": c[3], "city": next((t for t in ("Dublin", "Cork", "Galway", "Limerick") if t in c[3]), "")})
                    break
                m = re.match(r"(?i)Join us (?:at|for) the (?:CAI )?(.+? 20\d\d) on (?:the )?(.+? 20\d\d)\b", ln)
                days = span(re.sub(r"(?<=\d)(?:st|nd|rd|th)\b| of\b", "", m[2])) if m else (None, None)
                if days[0]:
                    out.append({"title": m[1], "booking_url": link, "start_date": days[0], "end_date": days[1], "own_page": True})
                    break
        return out

    def keep(self, e: Dict[str, Any], s: Dict[str, Any]) -> bool:
        return not re.search(r"(?i)\b(?:MCQ|exams?|examination|OSCE|SOE|viva|trials?)\b", s["title"])

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        if shell.get("own_page"):
            out["organiser_name"] = "College of Anaesthesiologists of Ireland"
            if shell.get("venue"):
                out["venue_name"], out["event_format"], out["region"] = shell["venue"], "in_person", "Ireland"
                out.update({"city": shell["city"]} if shell["city"] else {})
            book = re.search(r'(?is)href="(https://[^"]+)"[^>]*>(?:\s|<[^>]+>)*Register here', html)
            if book:
                out["organiser_url"] = book[1]
            return None                                                        # no fee is printed on these pages
        fees = super().read(shell, html, url, out)
        link = re.search(r'href="(https://anaesthetists\.org/[^"]+/eventDateId/\d+)"', shell["text"])
        if not link:
            return fees
        out["organiser_url"] = link[1]
        page = self.get(link[1])
        lines = page_lines(page)
        start = date.fromisoformat(shell["start_date"])
        if not any(re.search(rf"\b{start.day}\b.*\b{start:%B} {start.year}$", ln) for ln in lines):
            return fees                                                        # another date's page
        box = re.search(r'(?is)events-info-location.*?<p>(.*?)</p>', page)
        place = [plain(x) for x in re.split(r"(?i)<br\s*/?>", box[1])] if box else []
        m = re.match(r"^(.+?)\s+-\s+(\w+)$", place[0]) if place else None
        if m:
            out["venue_name"], out["city"], out["event_format"] = m[1], m[2], "in_person"
            out["region"] = "Ireland" if m[2] in ("Limerick", "Dublin", "Cork", "Galway", "Waterford") else ""
        box = re.search(r'(?is)events-info-fees.*?<p>(.*?)</p>', page)
        rows = [_ROW_RE.match(plain(x)) for x in re.split(r"(?i)<br\s*/?>", box[1])] if box else []
        return whole([tier([r[1]], float(r[3].replace(",", "")), _CUR[r[2]]) for r in rows if r], link[1]) if rows and all(rows) else fees
