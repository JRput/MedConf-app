"""Masterlist v2, UK and Ireland, the nine societies whose site rules restrict copying (added on the owner's decision of
31 December 2026: days, place, prices and a link only): BADS, BSSPD, BAGP, BCIG, BES, BSGM, BSACP, BACPR and the SSM."""
import re
from datetime import date
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

from . import event_site
from .event_site import FeeRead, page_lines, plain, tier
from .main_list_1 import day, ld_events, links
from .main_list_3 import LightMediaReader, days, spot
from .society_reader import SocietyReader, day_in, span, whole
from .uk_list_2 import _POUNDS, _UK, between, pounds
from .world_societies import place


class BADSExtractor(SocietyReader):
    """The society's conference has a page named after it in the menu, and one Register page; the Events page holds other bodies' days."""
    SOCIETY, SPECIALTY, ORGANISER = "BADS", "General Surgery", "British Association of Day Surgery"
    LISTING_URL = "https://www.bads.co.uk/events/"
    REGISTER = "https://www.bads.co.uk/conference/register/"
    KNOWN_EVENTS = re.compile(r"(?i)operating theatres conference|conference registration")            # the society only speaks there
    KNOWN = re.compile(r"(?i)\u00a3100 \+ VAT on joint|per year")                # an offer for joint days; the membership
    ABOUT_ON_PAGE = False

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        own = next(((m[1], u) for t, u in links(html, self.LISTING_URL) for m in [re.fullmatch(r"BADS Conference (20\d\d)", t)] if m), None)
        if own:
            lines = page_lines(self.get(own[1]))
            when = next((ln.split(" | ") for ln in lines if re.match(r"\d.{3,30} 20\d\d \| ", ln) and span(ln.split(" | ")[0])[0]), None)
            if not when:
                self.unread.append(f"BADS Conference {own[0]}: day not read")
            else:
                start, end = span(when[0])
                out.append({"title": f"BADS Annual Conference {own[0]}", "booking_url": own[1], "start_date": start, "end_date": end, "at": when[1], "own": True})
        for at, name, card in re.findall(r'(?s)<a class="event[^"]*" href="([^"]+)" title="([^"]+)">(.*?)</a>', html):
            got = [plain(p) for p in re.findall(r"(?s)<p>(.*?)</p>", card)]
            start, end = span(got[0]) if got else (None, None)
            if start:
                name = re.sub(r"^The Annual National Conference", "Perioperative Association Annual National Conference", plain(name))
                out.append({"title": name if start[:4] in name else f"{name} ({start[:4]})", "booking_url": urljoin(self.LISTING_URL, at), "start_date": start, "end_date": end, "at": got[1] if len(got) > 1 else "", "own": False})
            else:
                self.unread.append(f"{plain(name)}: day not read")
        return out if "Upcoming Events" in plain(html) else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        at = re.sub(r",? and online$", "", shell["at"])
        if re.fullmatch(r"(?i)online|virtual.*", at):
            out["event_format"] = "online"
        else:
            name, address, town = spot(at)
            place(out, name, town, _UK)
            out["venue_address"] = address
            if at != shell["at"]:
                out["event_format"] = "hybrid"
        lines = page_lines(html)
        if not shell["own"]:
            by = next((m[1] for ln in lines for m in [re.match(r"(?:The )?(.+?) invites? you to", ln)] if m), "")
            by = by.replace("Assocation", "Association")            # misspelt on the page
            out.update(organiser_name=by, organiser_url=url)
            return None
        out.update(organiser_name=self.ORGANISER, organiser_url=self.REGISTER)
        page = page_lines(re.sub(r"</?(?:span|strong|b|em)\b[^>]*>", "", self.get(self.REGISTER)))            # "SAS G<span>rade</span>"
        return whole(self.prices(page, shell["start_date"]), self.REGISTER) if any(f"BADS Conference {shell['start_date'][:4]}" in ln for ln in page) else None

    @staticmethod
    def prices(lines: List[str], start: str) -> List[Dict[str, Any]]:
        """"BADS Members: \u00a3270 early bird / \u00a3300 regular" under the line that says for whom; all of it, or nothing."""
        part, out, group = between(lines, r"^Conference Registration Fees$", r"^Become a BADS member$"), [], ""
        until = next((day_in(ln, date.fromisoformat(start)) for ln in part if ln.startswith("Early bird rates are available until")), None)
        for ln in part:
            m = re.fullmatch(rf"(?:(BADS Members|Non-members): )?{_POUNDS} early bird / {_POUNDS} regular", ln)
            if not m:
                group = ln if "\u00a3" not in ln else ""
                continue
            if not group:
                return []
            for name, early, cost in (("Early bird", True, m[2]), ("Regular", False, m[3])):
                out.append(tier([group, m[1] or "", name], pounds(cost), "GBP", early, until.isoformat() if early and until else None))
        return out if len(out) == sum(ln.count("\u00a3") for ln in part) and until else []


class BSSPDExtractor(SocietyReader):
    """The annual conference has a page of its own under Events. The journal club and the practice viva day are for members only."""
    SOCIETY, SPECIALTY, ORGANISER = "BSSPD", "Dentistry", "British Society of Prosthodontics"
    LISTING_URL = "https://www.bsspd.org/Events.aspx"
    KNOWN_EVENTS = re.compile(r"(?i)journal club|viva|programme$")
    KNOWN = re.compile(r"(?i)pre-conference workshop|conference dinner|late booking fee|for trainees\)")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, seen = [], False
        for t, u in dict.fromkeys(links(html, self.LISTING_URL)):
            m = re.match(r"Annual Conference (20\d\d)\b", t)
            if not m or any(s["booking_url"] == u for s in out):
                continue
            seen = True
            lines = page_lines(self.get(u))
            when = next((ln for ln in lines if ln.startswith("Dates:")), "")
            start, end = days(re.sub(r" to (?=\w+day )", " - ", when[6:].strip()))
            if start:
                out.append({"title": f"BSSPD Annual Conference {m[1]}", "booking_url": u, "start_date": start, "end_date": end,
                            "at": next((ln[6:].strip() for ln in lines if ln.startswith("Venue:")), "")})
            else:
                self.unread.append(f"{t}: day not read")
        return out if seen or "Conferences and events" in plain(html) else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        name, address, town = spot(shell["at"])
        place(out, name, town, _UK)
        rates = next((u for t, u in links(html, url) if t.startswith("Rates and book online")), "")
        out.update(venue_address=address, organiser_name=self.ORGANISER, organiser_url=rates or url)
        return whole(self.packages(page_lines(self.get(rates)), shell["start_date"][:4]), rates) if rates else None

    @staticmethod
    def packages(lines: List[str], year: str) -> List[Dict[str, Any]]:
        """"2027 Conference - Friday only (non-members): \u00a3390.00". Workshops the day before and the dinner are extras."""
        out, seen = [], 0
        for ln in between(lines, r"member packages$", r"^Book now$"):
            m = re.fullmatch(rf"(.+?): {_POUNDS}", ln)
            if not m or re.search(r"(?i)workshop|dinner", m[1]):
                continue
            seen += 1
            got = re.fullmatch(rf"{year} (?:(Full conference) attendance|Conference \u2013 (Thursday|Friday|Saturday) only) \((.+)\)", m[1])
            if got:
                who = got[3].replace("DCPs", "DCP").replace(" rate", "")
                who = {"BSSPD members": "BSSPD member", "non-members": "Non-member"}.get(who, re.sub(r"^(.+) (BSSPD member|non-member)$", lambda x: f"{x[2][0].upper()}{x[2][1:]} \u00b7 {x[1]}", who))
                out.append(tier([who, got[1] or f"{got[2]} only"], pounds(m[2]), "GBP"))
        return out if len(out) == seen else []


class BAGPExtractor(LightMediaReader):
    """The gynaecological pathologists. Left out: the course the site has from the BSCCP."""
    SOCIETY, SPECIALTY, ORGANISER = "BAGP", "Pathology", "British Association of Gynaecological Pathologists"
    ROOT, CALENDAR = "https://www.thebagp.org", "/events/calendar/date/{}/"
    LISTING_URL = ROOT + "/events/"
    KNOWN_EVENTS = re.compile(r"(?i)basic cervical histopathology")


class BCIGExtractor(LightMediaReader):
    """The calendar holds the monthly webinars; the yearly meeting stands on the home page and in the news."""
    SOCIETY, SPECIALTY, ORGANISER = "BCIG", "ENT", "British Cochlear Implant Group"
    ROOT, CALENDAR = "https://www.bcig.org.uk", "/events/calendar/date/{}?view=year"
    LISTING_URL = ROOT + "/events"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = super().list_events(html, today)
        home = self.get(self.ROOT + "/")
        lines = page_lines(home)
        head = next((i for i, ln in enumerate(lines) if re.fullmatch(r"BCIG 20\d\d", ln)), None)
        if not lines:
            self.unread.append("home page (yearly meeting) not read")
        if out is None or head is None:
            return out
        n = next((i for i in range(head + 1, min(head + 6, len(lines))) if days(lines[i].title())[0]), None)
        if n is None:
            self.unread.append(f"{lines[head]}: day not read")
            return out
        start, end = days(lines[n].title())
        if not any(s["start_date"] == start for s in out):          # once it stands in the calendar too, that row counts
            news = next((u for t, u in links(home, self.ROOT + "/") if re.search(rf"/news/\d+/bcig_{start[:4]}\b", u)), "")
            out.append({"title": f"BCIG Annual Meeting {start[:4]}", "booking_url": news or f"{self.ROOT}/", "start_date": start, "end_date": end, "at": lines[n + 1].title()})
        return out


class BESExtractor(LightMediaReader):
    SOCIETY, SPECIALTY, ORGANISER = "BES", "Dentistry", "British Endodontic Society"
    ROOT, CALENDAR = "https://britishendodonticsociety.org.uk", "/events/calendar/date/{}/"
    LISTING_URL = ROOT + "/events/"


class BSGMExtractor(SocietyReader):
    """Cards: a day and a title, on this site or on that of one of its member groups (same layout). Kept are events in the UK and online;
    the place is under "Event location". Left out: events overseas, and the festival the site has from the RCPath."""
    SOCIETY, SPECIALTY, ORGANISER = "BSGM", "Clinical Genetics", "British Society for Genetic Medicine"
    LISTING_URL = "https://bsgm.org.uk/events/"
    KNOWN_EVENTS = re.compile(r"(?i)festival of genomics|gordon research")
    ABOUT_ON_PAGE = False
    OWN = {"www.clingensoc.org": "Clinical Genetics Society", "www.agnc.org.uk": "Association of Genetic Nurses and Counsellors"}

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        cards = re.findall(r'(?s)<a href="([^"]+)" class="event-item">.*?<p class="date">(.*?)</p>.*?<h3 class="card-title">(.*?)</h3>', html)
        for at, when, name in cards:
            title, (start, end) = plain(name), span(plain(when))
            if self.KNOWN_EVENTS.search(title):
                self.left_out += [(start, end)] if start else []
            elif start:
                page = page_lines(self.get(urljoin(self.LISTING_URL, at)))
                run = [span(ln)[0] for ln in page if re.fullmatch(r"\d+(?:st|nd|rd|th) [A-Z][a-z]+ 20\d\d", ln)]
                last = max([d for d in run if d and start <= d <= day_after(start, 14)] or [start])
                out.append({"title": title if start[:4] in title else f"{title} ({start[:4]})", "booking_url": urljoin(self.LISTING_URL, at), "start_date": start, "end_date": last})
            else:
                self.unread.append(f"{title}: day not read")
        return out if cards else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        at = " ".join(between(lines, r"^Event location$", r"^(?:Submit an event|Contact details)$"))
        if re.match(r"(?i)online|virtual|zoom", at):
            out["event_format"] = "online"
        elif at:
            at = re.sub(r"\s*,(?:\s*,)*\s*", ", ", at).strip(" ,")
            name, address, town = spot(at)
            town = town or next((t for t in ("London", "Hinxton") if t in at), "")
            place(out, "The Great Hall, King's College London" if re.match(r"The Great Hall, King.s College London", at) else name, town, _UK)
            out["venue_address"] = address
        text = " ".join(lines)
        by = re.search(r"This event is being organised by the ([A-Z][\w ]+?) for the (\w+)", text)
        out["organiser_name"] = "Prenatal Genomics Group" if by and "Prenatal Genomics Group" in text else ""
        out["organiser_url"] = next((u for t, u in links(html, url) if t == "event page" or "my.bsgm.org.uk/item" in u), url)
        got = [(m[1], m[2]) for ln in lines for m in [re.fullmatch(rf"(.+?) - {_POUNDS}", ln)] if m]
        return whole([tier([who], pounds(cost), "GBP") for who, cost in got], url) if got and len(got) == sum(bool(re.search(r"\u00a3\d", ln)) for ln in lines) else None


def day_after(start: str, n: int) -> str:
    return date.fromordinal(date.fromisoformat(start).toordinal() + n).isoformat()


class BSACPExtractor(SocietyReader):
    """A WordPress calendar: each event as a record for search engines. Fees are behind the booking form; the page gives the members' discount."""
    SOCIETY, SPECIALTY, ORGANISER = "BSACP", "Obstetrics & Gynaecology", "British Society of Abortion Care Providers"
    LISTING_URL = "https://bsacp.org.uk/events/"
    KNOWN = re.compile(r"(?i)\u00a325 off")
    KNOWN_EVENTS = re.compile(r"(?i)annual general meeting")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        for e in ld_events(html):
            title, start = re.sub(r"\s*\|\s*", ", ", plain(plain(e.get("name") or ""))), day(e.get("startDate"))
            if self.KNOWN_EVENTS.search(title):
                self.left_out += [(start, start)] if start else []
            elif start and e.get("url"):
                out.append({"title": title if start[:4] in title else f"{title} ({start[:4]})", "booking_url": e["url"], "start_date": start, "end_date": day(e.get("endDate")) or start,
                            "at": plain(((e.get("location") or {}) if isinstance(e.get("location"), dict) else {}).get("name") or "")})
        return out if out or "tribe-events-view" in html else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        at = " ".join(between(lines, r"^VENUE$", r"^(?:ORGANISERS?|Add to calendar)$")) or shell["at"]
        if re.match(r"(?i)online|virtual|zoom|(?:ms )?teams", at):
            out["event_format"] = "online"
        elif at:
            name, address, town = spot(at)
            place(out, name, town, _UK)
            out["venue_address"] = address
        out.update(organiser_name=self.ORGANISER, organiser_url=url)
        return None


class BACPRExtractor(SocietyReader):
    """A Squarespace calendar. "Members Hour" sessions are for members only; prices stand on the members' site, on each event's own page."""
    SOCIETY, SPECIALTY, ORGANISER = "BACPR", "Cardiology", "British Association for Cardiovascular Prevention and Rehabilitation"
    LISTING_URL = "https://www.bacpr.org/forthcoming-events-calendar"
    KNOWN_EVENTS = re.compile(r"(?i)members hour")
    ABOUT_ON_PAGE = False

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        cards = re.split(r'(?=<h1 class="eventlist-title">)', html)[1:]
        for card in cards:
            m = re.search(r'(?s)<a href="([^"]+)"[^>]*>(.*?)</a>', card)
            got = re.findall(r'<time class="event-(?:date|time-localized-end|meta-heading|time-localized-start)[^"]*" datetime="(20\d\d-\d\d-\d\d)"', card)
            title = plain(m[2]) if m else ""
            if self.KNOWN_EVENTS.search(title):
                self.left_out += [(min(got), max(got))] if got else []
            elif not got:
                self.unread.append(f"{title}: day not read")
            elif max(got) >= today.isoformat():
                out.append({"title": title if got[0][:4] in title else f"{title} ({got[0][:4]})", "booking_url": urljoin(self.LISTING_URL, m[1]), "start_date": min(got), "end_date": max(got),
                            "book": next((u for _t, u in links(card, self.LISTING_URL) if "members.bacpr.org/events/" in u), "")})
        return out if cards else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        where = next((e.get("location") for e in ld_events(html) if isinstance(e.get("location"), dict)), None) or {}
        name, address = plain(where.get("name") or ""), re.sub(r"\s*\n\s*", ", ", where.get("address") or "")
        if name:
            town = spot(address)[2] or next((t for t in ("Belfast", "Birmingham") if t in address), "")
            place(out, re.sub(r" \((.+)\)$", r", \1", name), town, _UK)
            out["venue_address"] = address
        book = shell["book"] or next((u for t, u in links(html, url) if "members.bacpr.org/events/" in u), "")
        out.update(organiser_name=self.ORGANISER, organiser_url=book or url)
        if not book:
            return None
        lines = page_lines(event_site.shown(book, self.page or getattr(getattr(self, "browser", None), "page", None), "tg-event-booking .list-group-item-text"))
        if not any(plain_day(shell["start_date"]) in ln for ln in lines):
            return None                                          # the link still leads to an earlier run of the same seminar
        if "Online" in lines:
            out["event_format"] = "online"
        out["description"] = next((ln for ln in between(lines, r"^Description$", r"^Tutors:$") if len(ln) > 100), "")
        got = dict(m.groups() for a, b in zip(lines, lines[1:]) for m in [re.fullmatch(rf"(.*[Mm]ember.*)\n{_POUNDS}", f"{a}\n{b}")] if m)
        return whole([tier([who], pounds(cost), "GBP") for who, cost in got.items()], book)


def plain_day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%B} {d.year}"


class SSMExtractor(SocietyReader):
    """Upcoming events: the society's own conference, and the public health science conference it runs with others (its own site asks for a browser check, so its fees are not read)."""
    SOCIETY, SPECIALTY, ORGANISER = "SSM", "Public Health", "Society for Social Medicine and Population Health"
    LISTING_URL = "https://www.socsocmed.org.uk/news-and-events/upcoming-events"
    PHS = "https://ukiphs.org/"                            # asks visitors for a browser check: linked, never opened
    NO_PRICES_AT = re.compile(r"ukiphs\.org|hg3conferences")
    KNOWN = re.compile(r"^Location: [A-Z][a-z]+$")
    KNOWN_EVENTS = re.compile(r"(?i)save the date")
    ABOUT_ON_PAGE = False

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: Dict[str, Dict[str, Any]] = {}
        for u in dict.fromkeys(u for _t, u in links(html, self.LISTING_URL) if "/DB/futureevents/" in u):
            lines = page_lines(self.get(u))
            i = next((i for i, ln in enumerate(lines) if re.match(r"\d+ [A-Z][a-z]+ 20\d\d(?: - |$)", ln)), None)
            start, end = span(lines[i]) if i is not None else (None, None)
            if not start:
                self.unread.append(f"{u}: day not read")
                continue
            title = lines[i + 1]
            out[u] = {"title": title if start[:4] in title else f"{title} ({start[:4]})", "booking_url": u, "start_date": start, "end_date": end,
                      "at": next((ln[9:].strip() for ln in lines[i:] if ln.startswith("Location:")), "")}
        return list(out.values()) if out or "Upcoming Events" in plain(html) else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        town, _, venue = shell["at"].partition(", ")
        place(out, venue, town, _UK)
        if "Public Health Science" not in shell["title"]:
            out.update(organiser_name=self.ORGANISER, organiser_url=url)
            return None
        out.update(organiser_name="UK & Ireland Public Health Science Conference", organiser_url=self.PHS)
        return None
