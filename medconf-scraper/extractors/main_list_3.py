"""Masterlist v2, main list, UK and Ireland: the societies whose calendar runs on LightMedia's website system (BASO, BASHH,
BAHNO, BAOMS, PCCS), then BCCA, BMUS, the British Society for Heart Failure, BSP, the Irish College of Ophthalmologists, PCDS and
UKSMO."""
import re
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin

import location
from . import event_site
from .event_site import FeeRead, page_lines, plain, tier
from .main_list_1 import links
from .society_reader import _NOT_ABOUT_RE, SocietyReader, day_in, price_list, span, tables, whole
from .world_societies import DrawnReader, mark, money_of, place
from .world_societies_2 import after

_UK, _IE = "United Kingdom", "Ireland"
_POSTCODE = r"[A-Z]{1,2}\d[A-Z\d]? ?\d[A-Z]{2}"
_WEEKDAY = r"(?i)\b(?:mon|tues|wednes|thurs|fri|satur|sun)day,?\s*"


def days(cell: str) -> Tuple[Optional[str], Optional[str]]:
    """The day or days of "16 Mar 9:30AM \u2013 17 Mar 4:30PM 2027", "05.02.2027 - 06.02.2027", "Wednesday 3 & Thursday 4 February 2027"."""
    text = re.sub(_WEEKDAY, "", re.sub(r"\s*\b\d\d?[:.]\d\d\s*(?:[ap]m\b)?(?!\.?\d)", "", plain(cell).replace("\u2013", "-"), flags=re.I))
    dotted = re.findall(r"\b(\d\d)\.(\d\d)\.(20\d\d)\b", plain(cell))
    if dotted:
        iso = [f"{y}-{m}-{d}" for d, m, y in dotted]
        return iso[0], iso[-1]
    return span(re.sub(r"(?<=\d) ?& ?(?=\d)|(?<=(?:st|nd|rd|th)) ?& ?(?=\d)", " - ", re.sub(r"[\s,-]+$", "", text)))


def spot(at: str) -> Tuple[str, str, str]:
    """"Leggett Building, University of Surrey, Guildford, GU2 7WG" -> name, address, town. The town is a known one or none."""
    at = re.sub(r"\s+", " ", at).strip(" ,.")
    code = re.search(rf"[\s,]*({_POSTCODE})\b", at)
    rest = re.sub(r"(?i)[\s,]*\b(?:UK|United Kingdom|England|Scotland|Wales)$", "", (at[:code.start()] if code else at).strip(" ,")).strip(" ,")
    rest = re.sub(r"(?i)[\s,]*\b(?:UK|England|Scotland|Wales)$", "", rest).strip(" ,")
    words = rest.split(" ")
    town = next((t for n in (4, 3, 2, 1) if len(words) >= n for t in [" ".join(words[-n:]).split(", ")[-1]]
                 if t[:1].isupper() and location.is_known_place(t)), "")
    if town and rest == town:
        return "", "", town
    name = rest[:-len(town)].strip(" ,") if town and not re.search(rf"\b(?:of|for|in) {re.escape(town)}$", rest) else rest
    name = name.split(", ")[0]
    street = re.search(r" \d+[\u2013-]?\d* [A-Z]| (?:[A-Z][\w']+ )(?:Rd|Road|St|Street)$", name)
    name = name[:street.start()] if street else name
    return re.sub(r"^(.{8,}) \1\b.*$", r"\1", name), at if code or street else "", town


def about(lines: List[str], leave: Optional[re.Pattern] = None) -> str:
    """The first line that tells what an event is about."""
    return next((ln for ln in lines if len(ln) > 100 and not _NOT_ABOUT_RE.search(ln) and not (leave and leave.search(ln))), "")


# ---- LightMedia ----------------------------------------------------------------------------------------------------
class LightMediaReader(SocietyReader):
    """One website system, five societies: a calendar page for each year (a row = days, title with its link, place) and an event
    page with tabs, among them "Prices": a ticket table, or a line that the event is free."""
    ROOT = CALENDAR = ""
    HEADING = "Events in"
    ABOUT_ON_PAGE = False                                         # `read` takes the text from the Event tab; the rest is menus and cookies
    NOT_ABOUT = re.compile(r"(?i)cookies?\b|intended for UK practising|save the date|joining link|\bbooking|\brefund|please (?:note|only)|learn more about this provider|registration will open")
    ONLINE = re.compile(r"(?i)^(?:via )?(?:zoom|online|virtual|(?:ms |microsoft )?teams|webinar)\b")

    def keep(self, title: str, at: str) -> bool:
        return True

    def shows(self, page: str, year: int) -> bool:
        return f"{self.HEADING} {year}" in plain(page)

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        read = False
        for year in (today.year, today.year + 1, today.year + 2):
            url = self.ROOT + self.CALENDAR.format(year)
            page = html if url == self.LISTING_URL else self.get(url)
            if not self.shows(page, year):
                if year < today.year + 2:
                    self.unread.append(f"calendar page of {year} not read")
                continue
            read = True
            for n in range(2, 9):                                 # 25 rows a page: "date/2027/?page=2"
                if not re.search(rf'href="[^"]*[?&]page={n}"', page):
                    break
                more = self.get(f"{url}?page={n}")
                if not self.shows(more, year):
                    self.unread.append(f"calendar page {n} of {year} not read")
                    break
                page += more
            out += self.rows(page)
        return out if read else None

    def rows(self, page: str) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        for row in re.split(r'(?=<div class="date_row)', page)[1:]:
            cells = [plain(c) for c in re.findall(r'(?s)<div class="col-sm-4">(.*?)</div>', row)]
            link = re.search(r'<a href="([^"]+)"', row)
            start, end = days(cells[0]) if cells else (None, None)
            if len(cells) < 3 or not link or not start:
                self.unread.append(f"calendar row not read: {' '.join(cells)[:90]}")
            elif (self.KNOWN_EVENTS and self.KNOWN_EVENTS.search(cells[1])) or not self.keep(cells[1], cells[2]):
                self.left_out.append((start, end))
            else:
                title = re.sub(rf"(?:20\d\d|(?<=\b[A-Z][a-z][a-z] ){start[2:4]})$", start[:4], cells[1])       # last year's notice used again; "Feb 27"
                out.append({"title": title if start[:4] in title else f"{title} ({start[:4]})", "booking_url": urljoin(self.ROOT, link[1]),
                            "start_date": start, "end_date": end, "at": cells[2]})
        return out

    def tab(self, html: str) -> List[str]:
        """The event page from its title on, without the menus above and the footer below."""
        lines = page_lines(html)
        first = next((i for i, ln in enumerate(lines) if re.match(r"\d{1,2} (?:- \d{1,2} )?[A-Z][a-z]{2}.*\b20\d\d\b", ln)), 0)
        last = next((i for i, ln in enumerate(lines) if i > first and re.match(r"(?i)\u2190? ?(?:view )?other events$|show menu$", ln)), len(lines))
        return [part for ln in lines[first:last] for part in ln.split(" | ")]      # one society puts "When | day | Where" in one line

    def tickets(self, html: str, start: str) -> List[Dict[str, Any]]:
        part = re.search(r'(?s)id="prices"(.*?)(?=<div role="tabpanel"|<div[^>]*class="[^"]*tab-pane|\Z)', html)
        if not part:
            return []
        if re.search(r"This event is free for all delegates", plain(part[1])):
            return [tier(["All delegates"], 0.0, self.CURRENCY)]
        if 'hybrid_prices' in part[1]:
            return self.panels(part[1], start)
        text, out = plain(part[1]), []
        until = re.search(r"Earlybird booking is available [^.]*?until ([^.]+)\.", text)
        before = re.search(r"Advance booking is available [^.]*?until ([^.]+)\.\s*Late booking is available", text)        # then the price goes up
        for table in tables(part[1])[:1]:
            head = re.search(r"(?s)<thead.*?</thead>", table)
            if head and len(re.findall(r"<tr\b", head[0])) == 1:   # "Ticket" says it runs over two rows; there is only one, and the names would shift
                table = table.replace(head[0], re.sub(r"""\browspan=["']?\d+["']?""", "", head[0]))
            grid = [[plain(c) for c in row] for row in event_site._grid(table)]
            if not grid or grid[0][0] != "Ticket":
                return []
            for row in grid[1:]:
                one = bool(before) and len(set(row[1:])) == 1                      # one price all along
                for head, cell in list(zip(grid[0][1:], row[1:]))[:1 if one else None]:
                    head = "Price" if one else head
                    amount = money_of(cell, self.CURRENCY)
                    if amount is None:
                        return []                                # half a ticket table is no ticket table
                    ends = until if head.lower().startswith("early") else before if head.lower().startswith("advance") else None
                    early = head.lower().startswith("early") or bool(ends)
                    last = day_in(ends[1], date.fromisoformat(start)) if ends else None
                    out.append(tier([self.ticket(row[0]), {"Price": "", "Earlybird Booking": "Early Bird", "Advance Booking": "Advance", "Advance booking": "Advance", "Late booking": "Late"}.get(head, head)],
                                    amount, self.CURRENCY, early, last.isoformat() if last else None))
        return out

    def panels(self, part: str, start: str) -> List[Dict[str, Any]]:
        """The other form of the ticket list: a panel "Early Bird, from ... until ..." and a panel "Standard", each a list of amounts."""
        out: List[Dict[str, Any]] = []
        for panel in re.split(r'(?=<div class="panel panel-)', part)[1:]:
            head = re.sub(r"\s*(?:Current|Expired|Closed)$", "", plain(next(iter(re.findall(r'(?s)<h3 class="panel-title">(.*?)</h3>', panel)), "")))
            until = re.search(r"until (\d{1,2} \w+ 20\d\d)", plain(panel))
            early = head.lower().startswith("early")
            last = day_in(until[1], date.fromisoformat(start)) if until and early else None
            for cost, who in re.findall(r'(?s)<li[^>]*>\s*<strong[^>]*>(.*?)</strong>(.*?)</li>', panel):
                amount = money_of(plain(cost), self.CURRENCY)
                if amount is None or not head or (early and not last):
                    return []
                out.append(tier([self.ticket(plain(who)), head], amount, self.CURRENCY, early, last.isoformat() if last else None))
        return out

    @staticmethod
    def ticket(name: str) -> str:
        """The organisers' list sometimes runs several names together ("Non-Member Other HCPNon-Member Resident Dr"): the first one counts."""
        return re.sub(r"^Non-Member Member\b", "Non-Member", re.split(r"(?<=\S)(?=(?:BASHH |Non-)Member)", name)[0])

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = self.tab(html)
        self.where(shell, lines, out)
        run = re.findall(r"(\d{1,2} [A-Z][a-z]{2} 20\d\d) \d", lines[0]) if lines and re.search(r"[AP]M, \d", lines[0]) else []
        last = span(run[-1])[0] if len(run) > 1 else None            # "10 Jun 2027 8:50AM \u2013 5:30PM, 11 Jun 2027 ...": the calendar row has the first day only
        if last and shell["start_date"] < last <= (date.fromisoformat(shell["start_date"]) + timedelta(days=6)).isoformat():
            out["end_date"] = last
        by = next((ln.split(":", 1)[1].strip() for ln in lines if ln.startswith("Organised by:")), "")
        ours = self.SOCIETY in f"{shell['title']} {by}"
        out["organiser_name"], out["organiser_url"] = self.ORGANISER if ours else "", url
        if out.get("event_format") == "in_person" and any(re.match(r"(?i)virtual online\b", ln) for ln in lines):
            out["event_format"] = "hybrid"                       # a theory evening online, a day in the hall later
        more = next((u for t, u in links(html, url) if t == "Further details about this event" and self.ROOT not in u), "")
        if more:
            out["organiser_url"] = more
        out["description"] = about(lines, self.NOT_ABOUT) or next((ln for ln in lines if re.search(r"\binvited to join\b", ln)), "")
        return self.fees(shell, html, url, lines)

    def where(self, shell: Dict[str, Any], lines: List[str], out: Dict[str, Any]) -> None:
        if self.ONLINE.search(shell["at"]):
            out["event_format"] = "online"
            return
        if not shell["at"]:
            return                                               # a meeting two years ahead: the place is not said yet
        name, address, town = spot(shell["at"])
        place(out, name, town, _UK)
        out["venue_address"] = address
        out["_location_authoritative"] = True

    def fees(self, shell: Dict[str, Any], html: str, url: str, lines: List[str]) -> Optional[FeeRead]:
        return whole(self.tickets(html, shell["start_date"]), url)


class BASOExtractor(LightMediaReader):
    """The cancer surgeons' calendar is short. The breast surgeons' conference is left out: the site has it from their own page."""
    SOCIETY, SPECIALTY, ORGANISER = "BASO", "Surgical Oncology", "BASO ~ The Association for Cancer Surgery"
    ROOT, CALENDAR = "https://www.baso.org.uk", "/events/calendar/date/{}/"
    LISTING_URL = ROOT + "/events"
    KNOWN_EVENTS = re.compile(r"(?i)association of breast surgery conference|^ASiT\b|surgeons in training")

    def keep(self, title: str, at: str) -> bool:
        return not re.search(r"^ASiT\b|(?i:surgeons in training)", title)                 # the trainees' conference comes from their own site

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, home = super().list_events(html, today), self.get(self.ROOT + "/")
        lines = page_lines(home)
        for i, ln in enumerate(lines):                           # the association's own conference: days and town on the home page only
            m = re.fullmatch(r"(20\d\d) (BASO Annual Scientific Conference)", ln)
            for said in lines[i + 1:i + 4] if m and out is not None else ():
                start, end = days(said.split(" | ")[0])
                if start and start[:4] == m[1]:
                    page = f"{self.ROOT}/conference/{m[1]}_conference.aspx"
                    out.append({"title": f"{m[2]} {m[1]}", "booking_url": page, "start_date": start, "end_date": end, "at": "", "town": said.split(" | ")[-1].title(),
                                "about": lines[i + 1] if lines[i + 1].startswith("Theme:") else ""})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        if "town" not in shell:
            return super().read(shell, html, url, out)
        place(out, "", shell["town"] if location.is_known_place(shell["town"]) else "", _UK)
        out.update(organiser_name=self.ORGANISER, organiser_url=url, _location_authoritative=True,
                   description=f"The annual scientific conference of {self.ORGANISER}. {shell['about']}".strip() + ("." if shell["about"] else ""))
        return None

    def where(self, shell: Dict[str, Any], lines: List[str], out: Dict[str, Any]) -> None:
        super().where(shell, lines, out)
        said = next((m[1] for ln in lines for m in [re.search(r"welcoming you to ([A-Z]\w+)", ln)] if m and location.is_known_place(m[1])), "")
        if said and not out.get("city"):
            out["city"] = said

    def fees(self, shell: Dict[str, Any], html: str, url: str, lines: List[str]) -> Optional[FeeRead]:
        cost = [money_of(ln.split(":", 1)[1], "GBP") for ln in lines if ln.startswith("Cost:")]
        return whole([tier(["Course fee"], cost[0], "GBP")], url) if len(cost) == 1 and cost[0] is not None else super().fees(shell, html, url, lines)


class BASHHExtractor(LightMediaReader):
    """Left out: the European society's webinars, the joint conference (the site has it from CoSRH) and scientific meetings that
    are held online, which only members may join."""
    SOCIETY, SPECIALTY, ORGANISER = "BASHH", "Genitourinary Medicine", "British Association for Sexual Health and HIV"
    NO_PRICES_AT = re.compile(r"/webinar$")                   # the joining page of a members' evening
    ROOT, CALENDAR = "https://www.bashh.org", "/professionals/events/calendar/date/{}/"
    LISTING_URL = ROOT + "/professionals/events/"
    KNOWN_EVENTS = re.compile(r"(?i)\bIUSTI|joint BASHH & CoSRH")
    KNOWN = re.compile(r"(?i)memberships? (?:starting )?from \u00a3|starting from \u00a3\d+ (?:with|annually)")

    def keep(self, title: str, at: str) -> bool:
        return not (re.search(r"(?i)scientific meeting", title) and self.ONLINE.search(at))

    def where(self, shell: Dict[str, Any], lines: List[str], out: Dict[str, Any]) -> None:
        full = next((ln[6:].strip() for ln in lines if ln.startswith("Venue:") and re.search(_POSTCODE, ln)), "")
        super().where({**shell, "at": full or shell["at"]}, lines, out)
        if full:
            out["venue_name"] = shell["at"]


class BAHNOExtractor(LightMediaReader):
    """The annual meeting stands on the home page only (its heading there still says 2026); the calendar holds the rest."""
    SOCIETY, SPECIALTY, ORGANISER = "BAHNO", "Head and Neck Surgery", "British Association of Head and Neck Oncologists"
    ROOT, CALENDAR = "https://bahno.org.uk", "/news_and_events/events/date/{}/"
    LISTING_URL = ROOT + "/news_and_events/events"
    HEADING = "Meetings & Events in"
    KNOWN_EVENTS = re.compile(r"(?i)experts summit")
    KNOWN = re.compile(r"(?i)^programme available here\. \d+ CPD points$")            # which year's programme it is, the page does not say

    def keep(self, title: str, at: str) -> bool:
        return bool(re.search(_POSTCODE, at) or self.ONLINE.search(at) or "BAHNO" in title)

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = super().list_events(html, today)
        home = self.ROOT + "/"
        lines = page_lines(self.get(home))
        for i, ln in enumerate(lines[:-2]):
            m = re.fullmatch(r"BAHNO Annual Scientific Meeting 20\d\d", ln)
            start, end = days(re.sub(r"^\W+", "", lines[i + 1])) if m else (None, None)
            if out is not None and start and not any(s["title"].startswith("BAHNO Annual") for s in out):
                book = next((u for t, u in links(self.get(home)) if f"bahno{start[:4]}asm" in u), "")
                out.append({"title": f"BAHNO Annual Scientific Meeting {start[:4]}", "booking_url": home, "source_url": f"{home}#annual-scientific-meeting-{start[:4]}",
                            "start_date": start, "end_date": end, "at": lines[i + 2], "book": book,
                            "about": next((x for x in lines[i:] if x.startswith("This conference will provide")), "")})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        if "about" not in shell:
            return super().read(shell, html, url, out)
        parts = shell["at"].split(", ")
        place(out, parts[0], parts[-1] if location.is_known_place(parts[-1]) else "", _UK)
        out.update(organiser_name=self.ORGANISER, organiser_url=shell["book"] or url, description=shell["about"])
        return None


class BAOMSExtractor(LightMediaReader):
    """The surgeons' calendar takes notices from everybody. Kept: their own meeting and events in the UK. Left out: events the site
    has from their organisers (the Edinburgh, Newcastle and RCS England rows, the trainees' conference from BASO, BAHNO's
    meeting from BAHNO)."""
    SOCIETY, SPECIALTY, ORGANISER = "BAOMS", "Oral and Maxillofacial Surgery", "British Association of Oral and Maxillofacial Surgeons"
    NO_PRICES_AT = re.compile(r"/webschool-")                # an online series, its page names no price
    ROOT, CALENDAR = "https://www.baoms.org.uk", "/education/events_and_courses/date/{}/"
    LISTING_URL = ROOT + "/education/events_and_courses"
    OLDER_PAGES = re.compile(r"/events_and_courses\?page=")     # the same events as on the pages of each year, which are read to the end
    KNOWN_EVENTS = re.compile(r"(?i)^SAS conference|national microvascular course|edinburgh head and neck course|^RCSEd |^ASiT |^BAHNO ")
    TOPICS = ((re.compile(r"(?i)skin (?:cancer|flap)"), "Dermatology"), (re.compile(r"(?i)dental showcase"), "Dentistry"), (re.compile(r"(?i)medico-legal"), "Medico-Legal"))

    def keep(self, title: str, at: str) -> bool:
        return bool(re.search(rf"{_POSTCODE}$", at) or self.ONLINE.search(at) or "BAOMS" in title)

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        got = super().read(shell, html, url, out)
        out["specialty"] = next((s for t, s in self.TOPICS if t.search(shell["title"])), self.SPECIALTY)
        text = " ".join(self.tab(html))
        if "Join us in person or online" in text:
            out["event_format"] = "hybrid"
        hours = re.search(r"Earn:? (\d+) CPD hours", text)
        if hours:
            out["cpd_points"], out["cpd_accredited"] = int(hours[1]), True
            event_site.give_evidence(out, url, "own_page", f"Earn: {hours[1]} CPD hours")
        return got


class PCCSExtractor(LightMediaReader):
    """Free meetings. The spring conference takes members only. An event whose heading and text name different days waits until
    the society has put that right."""
    SOCIETY, SPECIALTY, ORGANISER = "PCCS", "Cardiology", "Primary Care Cardiovascular Society"
    ROOT, CALENDAR = "https://pccsuk.org", "/events/calendar/date/{}/"
    LISTING_URL = ROOT + "/events"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        found, out = super().list_events(html, today), []
        for s in found or []:
            lines = self.tab(self.get(s["booking_url"]))
            at = after(lines, "When")
            said = days(lines[at]) if at and at < len(lines) else (None, None)
            if said[0] and said != (s["start_date"], s["end_date"]):
                self.unread.append(f"{s['title']}: the page gives two dates ({s['start_date']} and {said[0]})")
                self.left_out += [(s["start_date"], s["end_date"]), said]
            else:
                out.append(s)
        return None if found is None else out

    def where(self, shell: Dict[str, Any], lines: List[str], out: Dict[str, Any]) -> None:
        town = next((ln for ln in lines if location.is_known_place(ln)), "")
        if not shell["at"] and "Virtual" in lines:
            out["event_format"] = "online"
        elif not shell["at"]:
            place(out, "", town, _UK)
            out["_location_authoritative"] = True
        else:
            super().where(shell, lines, out)
            code = next((ln for ln in lines if re.search(_POSTCODE, ln) and len(ln) < 120), "")
            out["venue_address"] = code if out.get("city") and out["city"] in code else ""

    def fees(self, shell: Dict[str, Any], html: str, url: str, lines: List[str]) -> Optional[FeeRead]:
        if "Free for PCCS members" in lines:
            return whole([tier(["PCCS members"], 0.0, "GBP")], url)
        return super().fees(shell, html, url, lines)


# ---- one society, one site -----------------------------------------------------------------------------------------
class BCCAExtractor(SocietyReader):
    """One page: the annual meeting (the home page says "conference") at the top, "Other Events" below. The course's booking site asks readers to wait 20 seconds
    between pages: one page of it is opened in a run, never two."""
    SOCIETY, SPECIALTY, ORGANISER = "BCCA", "Cardiology", "British Congenital Cardiac Association"
    LISTING_URL = "https://www.bcca-uk.org/events"
    booking_read = False

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        for ln in lines:
            m = re.search(r"\(BCCA\) (Annual Meeting), taking place on (.+?20\d\d) at the (.+?), in the heart of (\w+)", ln)
            start, end = days(m[2]) if m else (None, None)
            if start and not any(s["title"].startswith("BCCA Annual") for s in out):
                book = next((u for t, u in links(html) if "eventsair" in u), "") or next(iter(re.findall(r"https://[\w.]+eventsair\.com/[\w/-]+", html)), "")
                out.append({"title": f"BCCA Annual Conference {start[:4]}", "start_date": start, "end_date": end, "at": m[3], "town": m[4], "book": book, "about": ln})
        at = after(lines, "Other Events")
        for i in range(at, len(lines) - 1) if at else ():
            start, end = days(lines[i + 1])
            if start and i + 2 < len(lines):
                name, town = (lines[i + 2].rsplit(", ", 1) + [""])[:2]
                book = next((u for t, u in links(html) if t == "Booking Link" and set(re.findall(r"[a-z]{6,}", lines[i].lower())) <= set(re.findall(r"[a-z]{6,}", u))), "")
                out.append({"title": lines[i] if start[:4] in lines[i] else f"{lines[i]} {start[:4]}", "start_date": start, "end_date": end, "at": name, "town": town,
                            "book": book, "about": lines[i + 3] if i + 3 < len(lines) and len(lines[i + 3]) > 60 else ""})
        for s in out:
            s.update(booking_url=self.LISTING_URL, source_url=f"{self.LISTING_URL}#{mark(s['title'], s['start_date'])}")
        return out if out or "BCCA" in html else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, shell["at"], shell["town"], _UK)
        ours = "Annual Conference" in shell["title"]
        out.update(organiser_name=self.ORGANISER if ours else "", organiser_url=shell["book"] or url, description=shell["about"])
        if "skillsacademy.newcastle-hospitals.nhs.uk/course/" not in shell["book"] or self.booking_read:
            return None
        self.booking_read = True
        for ln in page_lines(self.get(shell["book"])):
            m = re.match(r"\u00a3([\d,]+\.\d\d)(?: Places remaining: (\d+))?", ln)
            if m:
                out["is_sold_out"] = m[2] == "0"
                return whole([tier(["Delegate"], float(m[1].replace(",", "")), "GBP")], shell["book"])
        return None


class BMUSExtractor(SocietyReader):
    """Study days: a page each, linked from the calendar and its menu. Partners' events have a page of their own with a Cost line.
    The liver course is left out: the site has it from BASL."""
    SOCIETY, SPECIALTY, ORGANISER = "BMUS", "Radiology", "British Medical Ultrasound Society"
    ROOT = "https://www.bmus.org"
    LISTING_URL = ROOT + "/mediacentre/events/"
    PARTNERS = ROOT + "/events/"
    KNOWN_EVENTS = re.compile(r"(?i)hepatology ultrasound course|scholarship")
    KNOWN = re.compile(r"(?i)scholarship|^location: [\w, ]+$")                         # a town, not a hall

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        found = dict((u.split("#")[0], t) for t, u in links(html, self.ROOT) if re.fullmatch(r"https://www\.bmus\.org/mediacentre/events/[\w-]+/", u.split("#")[0]))
        out: List[Dict[str, Any]] = []
        for url in found:
            page = self.get(url)
            title, when = (plain(m[1]) if m else "" for m in (re.search(rf"(?s)<{tag}>(.*?)</", page) for tag in ("h1", 'p class="date"')))
            start, end = days(when)
            if start and self.KNOWN_EVENTS.search(title):
                self.left_out.append((start, end))
            elif start and title:
                out.append({"title": title, "booking_url": url, "start_date": start, "end_date": end})
            else:
                self.unread.append(f"{found[url] or url}: date not read ({when})")
        for block in re.split(r'(?=<div class="event">)', self.get(self.PARTNERS))[1:]:
            name = re.search(r'(?s)<h3><a href="([^"]+)">(.*?)</a>', block)
            start, end = days(self.facts(block).get("Dates", ""))
            if name and start and not self.KNOWN_EVENTS.search(plain(name[2])):
                out.append({"title": f"{plain(name[2])} {start[:4]}", "booking_url": urljoin(self.ROOT, name[1]), "start_date": start, "end_date": end})
        return out if found else None

    @staticmethod
    def facts(html: str) -> Dict[str, str]:
        return {plain(k).rstrip(":"): plain(v) for k, v in re.findall(r"(?s)<dt>((?:(?!</dt>).)*)</dt>\s*<dd>(.*?)</dd>", html)}

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        facts = self.facts(html)
        if url.startswith(self.PARTNERS):
            place(out, facts.get("Venue", ""), facts.get("Location", ""), _UK)
            cost = re.fullmatch(r"\u00a3?(\d+(?:\.\d\d)?)", facts.get("Cost", ""))        # typed in without a sign on a British society's form
            out["organiser_url"], out["description"] = url, about(page_lines(html[html.find("Cost:"):]))
            return whole([tier(["Course fee"], float(cost[1]), "GBP")], url) if cost else None
        lines = page_lines(html)
        lines = lines[next((i for i, ln in enumerate(lines) if days(ln) == (shell["start_date"], shell["end_date"])), 0):]
        out["organiser_name"], out["organiser_url"], out["description"] = self.ORGANISER, url, about(lines)
        town = next((m[1].strip() for ln in lines for m in [re.match(r"Location: ([^,]+)", ln)] if m), "")
        if town:
            place(out, "", {"Newcastle": "Newcastle upon Tyne"}.get(town, town), _UK)
            out["_location_authoritative"] = True
        elif "webinar" in shell["title"].lower():
            out["event_format"] = "online"
        free = next((ln for ln in lines if re.match(r"This free ?, half-day BMUS workshop", ln)), "")
        if free:
            return whole([tier(["All delegates"], 0.0, "GBP")], url)
        book = next((u for _t, u in links(html, self.ROOT) if "/meeting-booking/" in u), "")      # the only page that prints the prices
        return whole(next((got for got in (price_list(t, "GBP") for t in tables(self.get(book))) if got), []), book) if book else None


class BSHHeartFailureExtractor(DrawnReader):
    """The member site's public calendar, drawn by scripts. The European awareness days are a campaign, not a meeting."""
    SOCIETY, SPECIALTY, ORGANISER = "BSH Heart Failure", "Cardiology", "British Society for Heart Failure"
    ROOT = "https://members.bsh.org.uk"
    LISTING_URL = ROOT + "/events"
    DRAWN = re.compile(r"https://members\.bsh\.org\.uk/events")
    SELECTORS = (("/events", "tg-event-box h4 a"),)
    SELECTOR = "tg-event-time time"
    KNOWN_EVENTS = re.compile(r"(?i)awareness days")

    def list_shells_override(self) -> Optional[List[Dict[str, Any]]]:
        self.page = None
        return super().list_shells_override()

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, seen = [], 0
        for box in re.split(r"(?=<tg-event-box )", html)[1:]:
            name = re.search(r'(?s)<h4[^>]*>\s*<a[^>]*href="(/events/\w+/description)"[^>]*>(.*?)</a>', box)
            when = re.search(r"(?s)<tg-event-time.*?</tg-event-time>", box)
            start, _ = days(re.split(r" \(", plain(when[0]))[0]) if when else (None, None)
            if not name or not start:
                self.unread.append(f"calendar box not read: {plain(box)[:80]}")
                continue
            seen += 1
            title, url = plain(name[2]), self.ROOT + name[1]
            if self.KNOWN_EVENTS.search(title):
                self.left_out.append((start, start))
                continue
            dates = self.when(self.get(url))
            if not dates or dates[0] != start:
                self.unread.append(f"{title}: event page not read")
                continue
            self.left_out += [dates] if dates[1] != start else []
            title = title if re.search(r"(?i)\bBSH\b", title) else f"BSH {title}"
            out.append({"title": title if start[:4] in title else f"{title} ({start[:4]})", "booking_url": url, "start_date": start, "end_date": dates[1]})
        return out if seen else None

    @staticmethod
    def when(html: str) -> Optional[Tuple[str, str]]:
        """First and last day of an event page: "Monday, 5 April 2027 09:00 (08:00) - Tuesday, 6 April 2027 17:00 (16:00)"."""
        m = re.search(r"(?s)<tg-event-time.*?</tg-event-time>", html or "")
        found = [span(x)[0] for x in re.findall(r"\d{1,2} [A-Z][a-z]+ 20\d\d", plain(m[0]))] if m else []
        return (found[0], found[-1]) if found and all(found) else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        html = html if self.when(html) else self.get(url)
        at = re.search(r"(?s)<tg-event-location.*?</tg-event-location>", html)
        where = plain(at[0]) if at else ""
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        lines = page_lines(html)
        out["description"] = about(lines[after(lines, "Description"):])
        if where == "Online":
            out["event_format"], out["event_type"] = "online", "workshop"
        elif where:
            name, rest = (where.split(", ", 1) + [""])[:2]
            place(out, name, next((w for w in rest.split(", ") if location.is_known_place(w)), ""), _UK)
            out["venue_address"] = where
        return None


class BSPExtractor(SocietyReader):
    """Two lists of cards: the society's own calendar and "Independent Courses & Meetings". The conference page holds two ticket
    tables (with and without early bird); its workshop, dinner, social evening and hotel are priced apart from the ticket."""
    SOCIETY, SPECIALTY, ORGANISER = "BSP", "Dentistry", "British Society of Periodontology and Implant Dentistry"
    ROOT = "https://www.bsperio.org.uk"
    LISTING_URL = ROOT + "/events/bsp-event-calendar"
    OTHERS = ROOT + "/events/courses-meetings"
    ABOUT_ON_PAGE = False
    KNOWN = re.compile(r"(?i)^(?:BSP |non-?)members: \u00a3|per night|\u00a340 per person|conference dinner|cash award|^\u00a3110\b")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, seen = [], 0
        for base, page in ((self.LISTING_URL, html), (self.OTHERS, self.get(self.OTHERS))):
            cards = re.split(r'(?=<div class="card news-card)', page)[1:]
            if not cards:
                self.unread.append(f"no cards on {base}")
            for card in cards:
                name = re.search(rf'(?s)<a href="({re.escape(base)}/[^"]+)">\s*<h2[^>]*>(.*?)</h2>', card)
                when = re.search(r"(?s)<small>(.*?)</small>", card)
                badge = re.search(r'(?s)<p class="day">(.*?)</p>\s*<p class="month-year">(.*?)</p>', card)          # past events keep the badge only
                start, end = days(when[1]) if when else days(f"{badge[1]} {badge[2]}") if badge else (None, None)
                if not name or not start:
                    self.unread.append(f"card not read: {plain(card)[:90]}")
                    continue
                seen += 1
                title = re.sub(r"(20\d\d), \w+$", r"\1", plain(name[2]))
                out.append({"title": title if start[:4] in title else f"{title} ({start[:4]})", "booking_url": name[1], "start_date": start, "end_date": end})
        return out if seen else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        top = next((i for i, ln in enumerate(lines) if days(ln)[0] == shell["start_date"]), 0)
        lines = lines[top:next((i for i, ln in enumerate(lines) if i > top and re.match(r"0844 ", ln)), len(lines))]
        own, text = url.startswith(self.LISTING_URL), " ".join(lines)
        out["organiser_name"], out["organiser_url"] = self.ORGANISER if own else "", url
        if own and "Zoom" in text:
            out["event_format"], out["event_type"] = "online", "workshop"
            return whole([tier(["Members and non-members"], 0.0, "GBP")], url) if "The webinar is free for all members and non members." in lines else None
        if own:
            return self.conference(shell, html, lines, url, out)
        out["description"] = about(lines) or next((ln for ln in lines if ln.startswith("This practical course")), "")
        code = next((i for i, ln in enumerate(lines[:12]) if re.fullmatch(rf".*{_POSTCODE}", ln)), 0)
        if code:                                                 # the address stands above the text, a line for each part
            parts = lines[1:code + 1] if re.fullmatch(_POSTCODE, lines[code]) else [lines[code]]
            name, _, town = spot(", ".join(parts[:-1]) if len(parts) > 1 else parts[0])
            place(out, name, town, _UK)
            out["venue_address"] = ", ".join(parts)
        elif "NEC Birmingham" in text:
            place(out, "NEC Birmingham", "Birmingham", _UK)
        elif re.search(r"course in Coventry\b", text):
            place(out, "", "Coventry", _UK)
            out["_location_authoritative"] = True
        hours = re.search(r"(?m)^(\d+) hours verifiable CPD$", "\n".join(lines))
        if hours:
            out["cpd_points"], out["cpd_accredited"] = int(hours[1]), True
            event_site.give_evidence(out, url, "own_page", hours[0])
        fee, net = re.search(r"Course Fee - (\u00a3[\d,]+)(?!\S)", text), re.search(r"Cost: (\u00a3[\d,]+) ?\+ ?VAT per delegate", text)
        if fee:
            return whole([tier(["Course fee"], money_of(fee[1], "GBP"), "GBP")], url)
        if net:
            return whole([tier(["Course fee", "incl. 20% VAT"], round(money_of(net[1], "GBP") * 1.2, 2), "GBP")], url)
        if "Free to attend for dental professionals." in lines:
            return whole([tier(["Dental professionals"], 0.0, "GBP")], url)
        return None

    def conference(self, shell: Dict[str, Any], html: str, lines: List[str], url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        head = re.fullmatch(r"The (.+), (\w+)", lines[1]) if len(lines) > 1 else None
        if head:
            place(out, head[1], head[2], _UK)
            out["venue_address"] = next((ln for ln in lines if re.search(_POSTCODE, ln) and head[2] in ln and re.match(r"\d", ln)), "")
        out["description"] = next((ln for ln in lines if ln.startswith("For the ") and "Conference" in ln), "")
        until = next((m[1] for ln in lines for m in [re.search(r"Early Bird Rate: Available until (.+?20\d\d)", ln)] if m), "")
        last, tiers = day_in(until, date.fromisoformat(shell["start_date"])), []
        for table in tables(html):
            grid = [[plain(c) for c in row] for row in event_site._grid(table)]
            if not grid or grid[0][0] not in ("Early Bird", "No Early Bird"):
                continue
            early = grid[0][0] == "Early Bird"
            if len(grid) < 3 or grid[1][1:] != ["Member", "Non-Member"] * 2 or (early and not last):
                return None
            for row in grid[2:]:
                for ticket, who, cell in zip(grid[0][1:], grid[1][1:], row[1:]):
                    if not re.fullmatch(r"\u00a3?\d{2,4}", cell):
                        return None                              # the tables carry no currency sign; everything else on the page is in pounds
                    tiers.append(tier([ticket, row[0], who, "Early Bird" if early else "Standard"], float(cell.strip("\u00a3")), "GBP", early, last.isoformat() if early else None))
        return whole(tiers, url)


class ICOExtractor(SocietyReader):
    """The college's list of eye meetings, with a short page for each. Meetings overseas and the surgeons' own week (RCSI is a
    source) are left out, and so is the Cornea & Cataract Day (read from UKISCRS); a notice put up twice counts once."""
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "ICO", "Ophthalmology", "Irish College of Ophthalmologists", "EUR"
    ROOT = "https://www.eyedoctors.ie"
    LISTING_URL = ROOT + "/news-events/"
    ABOUT_ON_PAGE = False
    KNOWN_EVENTS = re.compile(r"(?i)\bARVO\b|\bSOE\b|charter (?:meeting|day)|cornea (?:&|and) cataract day")
    NAMES = {"UKPGS": "UK Paediatric Glaucoma Society Annual Meeting"}

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        part = re.search(r'(?s)<ul class="events-list">(.*?)</ul>', html)
        if not part:
            return None
        out: List[Dict[str, Any]] = []
        for item in re.findall(r"(?s)<li>(.*?)</li>", part[1]):
            when, link = re.search(r"(?s)<em>(.*?)</em>", item), re.search(r'(?s)<a href="([^"]+)"[^>]*>(.*?)</a>', item)
            start, end = days(re.sub(r"(?<=\d) (?=(?:st|nd|rd|th)\b)", "", plain(when[1]))) if when else (None, None)
            if not link or not start:
                self.unread.append(f"list entry not read: {plain(item)[:80]}")
                continue
            title = re.sub(r"(?i)^(?:save the date:?|early bird registration.*?:) ", "", plain(link[2]))
            title = re.sub(r"^(\w+) (20\d\d)$", lambda m: f"{self.NAMES[m[1]]} {m[2]}" if m[1] in self.NAMES else m[0], title)
            title = re.sub(r" - (20\d\d)$", r" \1", title)
            title = title if start[:4] in title else f"{title} {start[:4]}"
            if self.KNOWN_EVENTS.search(title):
                self.left_out.append((start, end))
            elif not any((s["title"], s["start_date"]) == (title, start) for s in out):
                out.append({"title": title, "booking_url": urljoin(self.ROOT, plain(link[1])), "start_date": start, "end_date": end})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        top = next((i + 1 for i, ln in enumerate(lines) if days(ln) == (shell["start_date"], shell["end_date"]) and not re.fullmatch(r"[\d /]+", ln)), 0)
        lines = lines[top:next((i for i, ln in enumerate(lines) if i > top and ln == "News & Events"), len(lines))]
        out["organiser_name"], out["organiser_url"] = self.ORGANISER if "ICO" in shell["title"] else "", url
        out["description"] = about(lines)
        text = " ".join(lines[:6])
        for shape in (r"^(?:The )?([A-Z][\w ]+), ([A-Z]\w+), Co \w+", r"Venue: ([A-Z][\w ]+), ([A-Z]\w+)", r"20\d\d ([A-Z][\w ]+), ([A-Z]\w+)\b", r"20\d\d in The ([A-Z][\w ]+, [A-Z][\w ]+), ([A-Z]\w+)\."):
            m = re.search(shape, text)
            if m:
                place(out, m[1], m[2], _UK if m[2] == "London" else _IE)
                return None
        if "Royal Victoria Eye and Ear Hospital" in lines[0] if lines else False:
            place(out, "Education and Conference Centre, Royal Victoria Eye and Ear Hospital", "Dublin", _IE)
        elif lines and re.fullmatch(r"(\w+), England\.?", lines[0]):
            place(out, "", lines[0].split(",")[0], _UK)
            out["_location_authoritative"] = True
        return None


class PCDSExtractor(SocietyReader):
    """One page with a box for each course: title, day, town, and a link to Glue Up, which asks visitors for a human check: linked,
    never opened. So no prices and no venue, only the town."""
    SOCIETY, SPECIALTY, ORGANISER = "PCDS", "Dermatology", "Primary Care Dermatology Society"
    LISTING_URL = "https://www.pcds.org.uk/events/all-events"
    KNOWN_EVENTS = re.compile(r"(?i)world congress|best practice")
    ABOUT_ON_PAGE = False

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        for box in re.split(r'(?=<div class="[^"]*\bevent-block\b)', html)[1:]:
            box = box.split('class="buttons"')[0] + "".join(re.findall(r'(?s)class="buttons".*?</a\s*>', box)[:1])
            key, title = re.search(r'id="(event-\d+)"', box), re.search(r"(?s)<h2>(.*?)</h2>", box)
            detail = re.search(r'(?s)<p class="detail">(.*?)<br\s*/?>(.*?)</p>', box)
            start, end = days(detail[1]) if detail else (None, None)
            if not key or not title or not start:
                self.unread.append(f"course box not read: {plain(box)[:80]}")
                continue
            book = re.search(r'href="(https://app\.glueup\.com/[^"]+)"', box)
            name = plain(title[1])
            out.append({"title": name if start[:4] in name else f"{name} ({start[:4]})", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{key[1]}",
                        "start_date": start, "end_date": end, "at": plain(detail[2]), "book": book[1].split("#")[0] if book else ""})
        return out or None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, shell["book"] or self.LISTING_URL
        if shell["at"].lower() in ("hybrid", "online", "virtual", "webinar"):
            out["event_format"] = "hybrid" if shell["at"].lower() == "hybrid" else "online"
        else:
            place(out, "", shell["at"].split(",")[0], _UK)
            out["_location_authoritative"] = True
        return None


class UKSMOExtractor(SocietyReader):
    """The medical oncologists' calendar page: a table for each year, day and event side by side."""
    SOCIETY, SPECIALTY, ORGANISER = "UKSMO", "Medical Oncology", "UK Society for Medical Oncology"
    LISTING_URL = "https://www.theacp.org.uk/calendar1"
    ABOUT_ON_PAGE = False

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        years = list(re.finditer(r"Events Calendar (20\d\d)", html))
        for i, year in enumerate(years):
            part = html[year.end():years[i + 1].start() if i + 1 < len(years) else len(html)]
            for row in (event_site._grid(tables(part)[0]) if tables(part) else []):
                if len(row) < 2 or plain(row[0]) == "Date":
                    continue
                start, end = days(f"{plain(row[0])} {year[1]}")
                name = re.sub(r"\s*\([^()]*(?:Zoom|online)[^()]*\)$", "", plain(row[1]))
                if not start:
                    self.unread.append(f"calendar row not read: {plain(row[0])} {name}"[:100])
                    continue
                title, town = (name.rsplit(", ", 1) + [""])[:2] if re.search(r", [A-Z][a-z]+$", name) else (name, "")
                link = re.search(r'href="(https://[^"]+)"', part[max(0, part.find(plain(row[1])[:25]) - 250):part.find(plain(row[1])[:25]) + 5])
                title = title if start[:4] in title else f"{title} ({start[:4]})"
                out.append({"title": title, "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{mark(title, start)}", "start_date": start, "end_date": end,
                            "town": town, "online": bool(re.search(r"(?i)zoom|webinar", plain(row[1]))), "book": link[1] if link and "Webinar" in title else ""})
        return out if years else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, shell["book"] or self.LISTING_URL
        if shell["online"]:
            out["event_format"], out["event_type"] = "online", "workshop"
        else:
            place(out, "", shell["town"], _UK)
            out["_location_authoritative"] = True
        return None
