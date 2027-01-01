"""Masterlist v2, main list, meetings before May 2027, UK, Ireland and Europe: BASH (headache), BAOS (oral surgery), BritSpine,
BSGAR, RCSI, SCTS and the EPA."""
import json
import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urljoin, urlparse

import location
from . import event_site
from .event_site import FeeRead, page_lines, plain, tier
from .society_reader import SocietyReader, day_in, span, tables, whole
from .world_societies import DrawnReader, mark, money_of, place
from .world_societies_2 import after

_UK = "United Kingdom"


def links(html: str, base: str = "") -> List[Tuple[str, str]]:
    """[(text, address)] of a page, without anything between the tags."""
    return [(plain(t), urljoin(base, event_site._html.unescape(u))) for u, t in re.findall(r'(?is)<a\b[^>]*?\bhref="([^"#][^"]*)"[^>]*>(.*?)</a\s*>', html or "")]


def ld_events(html: str) -> List[Dict[str, Any]]:
    """The Event records a page carries for search engines (ld+json)."""
    out: List[Dict[str, Any]] = []
    for m in re.finditer(r'(?is)<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', html or ""):
        try:
            data = json.loads(m[1])
        except ValueError:
            continue
        rows = data if isinstance(data, list) else data.get("@graph", [data])
        out += [r for r in rows if isinstance(r, dict) and str(r.get("@type", "")).endswith("Event")]
    return out


def day(value: Any) -> str:
    """The day of an ld+json date ("2027-4-23", "2027-02-25T08:30:00+00:00") as ISO, or ""."""
    m = re.match(r"(20\d\d)-(\d\d?)-(\d\d?)", str(value or ""))
    return f"{m[1]}-{int(m[2]):02d}-{int(m[3]):02d}" if m else ""


def with_vat(cell: str, currency: str = "GBP") -> Optional[float]:
    """"£589.06 £490.88 ex VAT" -> 589.06: the first amount, and only when the second is the same price without the VAT."""
    m = re.fullmatch(r"(\S+) (\S+) ex VAT", plain(cell))
    gross, net = (money_of(m[1], currency), money_of(m[2], currency)) if m else (None, None)
    return gross if gross and net and abs(net * 1.2 - gross) < 0.05 else None


class BASHExtractor(SocietyReader):
    """The Events page names each meeting with its date and town; the Hull meeting has a leaflet. Tickets of the society's own
    conference are on Ticket Tailor, which asks visitors for a human check: linked, never opened."""
    SOCIETY, SPECIALTY, ORGANISER = "BASH", "Neurology", "British Association for the Study of Headache"
    LISTING_URL = "https://bash.org.uk/events/"
    KNOWN = re.compile(r"(?i)^location: [\w, ]+$|to guarantee|can pay \u00a330|cost will be \u00a370")            # a deposit that is paid back; the dinner

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: Dict[str, Dict[str, Any]] = {}
        lines, parts = page_lines(html), re.split(r"(?=Date:)", html)[1:]
        dated = [i for i, ln in enumerate(lines[:-1]) if ln.startswith("Date:")]
        for i, part in zip(dated, parts):
            title = lines[i - 1]
            if lines[i - 2].endswith("&"):
                title = f"{lines[i - 2]} {title}"                # one heading set over two lines
            title, (start, end) = re.sub(r"^Meeting: ", "", title), span(lines[i][5:].strip())
            at = re.match(r"Location: ([A-Z]\w+)", lines[i + 1])
            if not start or not at:
                self.unread.append(f"{title}: date or place not read")
                continue
            out.setdefault(title, {"title": f"{title} ({start[:4]})", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{mark(title, start)}", "start_date": start,
                                   "end_date": end, "city": at[1], "about": lines[i + 2] if len(lines[i + 2]) > 80 else "",
                                   "register": next((u for t, u in links(part) if t.startswith("REGISTRATION")), "")})
        return list(out.values()) or ([] if "Events" in " ".join(lines[:60]) else None)

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, city=shell["city"], country=_UK)
        out["description"] = shell["about"]
        self._opened = {}                                        # the list page holds the other meetings too
        wrapped = parse_qs(urlparse(shell["register"]).query).get("url")                    # a link copied from Outlook
        booking = wrapped[0] if wrapped and "safelinks" in shell["register"] else shell["register"]
        if booking.lower().endswith(".pdf"):
            return self.leaflet(page_lines(self.get(booking)), shell, booking, out)
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, booking or url
        return None                                              # Ticket Tailor asks for a human check: linked, not read

    def leaflet(self, lines: List[str], shell: Dict[str, Any], url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        """The invitation of the Hull meeting: free to attend; the venue stands at its foot, the post code in a line of its own."""
        at = next((i for i, ln in enumerate(lines) if i > 2 and re.fullmatch(r"[A-Z]{1,2}\d\w? \d[A-Z]{2}", ln)), None)
        text = " ".join(lines)
        if at is None or not any(span(ln)[0] == shell["start_date"] for ln in lines):
            return None
        out["venue_name"], out["city"] = lines[at - 3], lines[at - 1]
        out["venue_address"] = f"{lines[at - 2]}, {lines[at - 1]}, {lines[at]}"
        event_site.give_evidence(out, url, "strong", f"Venue: {lines[at - 3]}, {out['venue_address']}")
        out["organiser_url"] = shell["booking_url"].split("#")[0]
        who = re.search(r"organised jointly by the (International Headache Society) \(IHS\) and the (Department of Neurology Hull University Teaching Hospitals)", text)
        out["organiser_name"] = f"{who[1]} and {who[2]}" if who else None
        out["description"] = (re.search(r"The meeting attracts.*?(The Hull meeting is the biggest headache educational event in the UK\.)", text) or ["", ""])[1]
        points = re.search(r"attracts (\d+) External CME credits by the RCP", text)
        if points:                                               # the CPD field takes the event's own page only: said in words
            out["description"] += f" It {points[0]}."
        return whole([tier(["Delegate"], 0.0, "GBP")], url) if "The meeting is free to attend" in text else None


class BAOSExtractor(SocietyReader):
    """Other Events is a calendar with a record for each event; the annual conference has a page of its own, booked on Eventbrite."""
    SOCIETY, SPECIALTY, ORGANISER = "BAOS", "Oral and Maxillofacial Surgery", "British Association of Oral Surgeons"
    ROOT = "https://www.baos.org.uk"
    LISTING_URL = ROOT + "/other-events/"
    KNOWN_EVENTS = re.compile(r"(?i)essay competition|poster abstract competition")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = [{"title": plain(e["name"]), "booking_url": e["url"], "source_url": f"{e['url']}#{day(e['startDate'])[:4]}", "start_date": day(e["startDate"]),
                "end_date": day(e.get("endDate"))} for e in ld_events(html) if e.get("url", "").startswith(self.ROOT)]
        own = sorted({u for _t, u in links(html) if re.fullmatch(re.escape(self.ROOT) + r"/20\d\d-baos-annual-scientific-conference/", u)})
        for url in own:
            year = url[len(self.ROOT) + 1:][:4]
            if int(year) < today.year:
                continue
            days = next((s for s in (span(ln) for ln in page_lines(self.get(url)) if len(ln) < 40) if s[0] and s[0][:4] == year), None)
            if days:
                out.append({"title": f"{year} BAOS Annual Scientific Conference", "booking_url": url, "start_date": days[0], "end_date": days[1]})
            elif int(year) > today.year:
                self.unread.append(f"annual conference {year}: no dates read on {url}")
        return out if own else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], lines = self.ORGANISER, page_lines(html)
        if "annual-scientific-conference" in url:
            out["organiser_url"] = booking = next((u for _t, u in links(html) if "eventbrite.co.uk/e/" in u), "")
            out["description"] = next((ln for ln in lines if ln.startswith("BAOS will host")), "")
            page = self.get(booking) if booking else ""
            sold = next((e for e in ld_events(page) if day(e.get("startDate")) == shell["start_date"]), {})
            address = (sold.get("location") or {}).get("address") or {}
            if address.get("addressLocality"):
                place(out, sold["location"].get("name"), address["addressLocality"], _UK)
                out["venue_address"] = ", ".join(dict.fromkeys(x for x in (*(address.get("streetAddress") or "").split(", "), address["addressLocality"]) if x))
            whole_meeting = next((ln for ln in page_lines(page) if re.match(r"CPD awarded for 3 days: \d+ points", ln)), "")
            if whole_meeting:                                    # the CPD field takes the event's own page only: said in words
                out["description"] += f" {re.match(r'[^:]+: [0-9]+ points', whole_meeting)[0]}."
            return None                                          # Eventbrite shows the lowest and highest price only, social events included
        at = after(lines, "Location")
        if at:
            soon = re.fullmatch(r"([A-Z]\w+) tbc", lines[at])
            town = re.search(rf"{re.escape(lines[at])} in ([A-Z]\w+)", " ".join(lines))
            if soon:
                place(out, city=soon[1], country=_UK)
                out["_location_authoritative"] = True            # no hall yet: the college in the text is not it
            elif town:
                place(out, lines[at], town[1], _UK)
                out["venue_address"] = f"{lines[at + 1]}, {town[1]}" if re.search(r"(?i) (st|street|road)$", lines[at + 1]) else ""
        out["description"] = next((ln for ln in lines if len(ln) > 60 and re.match(r"The 20\d\d BAOS|Save the date for", ln)), "")
        return None


class BritSpineExtractor(DrawnReader):
    """The UK spine societies' joint meeting, its masterclasses the day before, and the National Spine Network's own meeting on
    that day, which has a page and prices of its own. BritSpine's fee table is a page inside the page."""
    SOURCE_TYPE = "single_congress"
    SOCIETY, SPECIALTY, ORGANISER = "BritSpine", "Orthopaedics", "UK Spine Societies Board"
    ROOT = "https://www.britspine.com"
    LISTING_URL = ROOT + "/"
    DRAWN, SELECTOR, SCROLL = re.compile(re.escape(ROOT) + "/registration$"), 'iframe[src*="filesusr.com/html/"]', True
    NSN = "https://www.nationalspinenetwork.co.uk/NSN"
    KNOWN = re.compile(r"(?i)conference dinner|^\u00a3(?:90|75)\.00")
    VENUE = ("ICC Wales", "Newport", _UK)

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        m = re.search(r"will be held at the International Convention Centre \(ICC\) Wales on (\d[^.]{4,30}? 20\d\d)", " ".join(page_lines(html)))
        start, end = span(m[1]) if m else (None, None)
        if not start:
            return None
        year = start[:4]
        out = [{"title": f"BritSpine {year}", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{year}", "start_date": start, "end_date": end}]
        for title, url, rx in ((f"BritSpine Masterclasses {year}", self.ROOT + "/masterclasses", rf"Masterclasses will take place on (\w+ \d+ \w+ {year})"),
                               (f"National Spine Network (NSN) Annual Meeting {year}", self.NSN + year, rf"(\w+ \d+ \w+ {year}) at the International Convention Centre \(ICC\) Wales")):
            m = re.search(rx, " ".join(page_lines(self.get(url))))
            day1, _ = span(m[1]) if m else (None, None)
            if day1:
                out.append({"title": title, "booking_url": url, "source_url": f"{url}#{year}", "start_date": day1, "end_date": day1})
            else:
                self.unread.append(f"{title}: no date read on {url}")
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, *self.VENUE)
        start, lines = date.fromisoformat(shell["start_date"]), page_lines(html)
        if url.startswith(self.NSN):
            out["organiser_name"], out["organiser_url"] = "National Spine Network", url
            out["description"] = next((ln for ln in lines if ln.startswith("Join us for the National Spine Network")), "")
            grid = [r for t in tables(html) for r in event_site._grid(t) if len(r) == 3 and "ex VAT" in plain(r[1]) + plain(r[2]) or [plain(c) for c in r[1:]] == ["NSN Member", "Standard"]]
            heads = [plain(c) for c in grid[0][1:]] if grid else []
            rows = [(who, plain(r[0]), c) for r in grid[1:] for who, c in zip(heads, r[1:])] if heads == ["NSN Member", "Standard"] else []
            return self.priced([(who, when, c) for who, when, c in rows], start, url)
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, self.ROOT + "/registration"
        other = "masterclass" in url
        if other:
            out["event_type"] = "workshop"
        out["description"] = next((ln for ln in lines if ln.startswith("These sessions are designed" if other else "BritSpine, the UK Spine Societies")), "")
        frame = re.search(r'<iframe[^>]*src="(https://[^"]+\.filesusr\.com/html/[^"]+)"', self.get(self.ROOT + "/registration"))
        grid = [r for t in tables(self.get(frame[1]) if frame else "") for r in event_site._grid(t)]
        if not grid or plain(grid[0][0]) != "Ticket Category":
            return None
        heads, rows, taken = [plain(c) for c in grid[0][1:]], [], False
        for r in grid[1:]:
            name = plain(r[0])
            if all(plain(c) == name for c in r):                  # a band: "Full Conference Tickets", "Day Tickets", "Masterclasses", "Social Events"
                band = name
                taken = name.startswith("Masterclasses") if other else bool(re.match(r"Full Conference|Day Tickets", name))
                if not re.match(r"Full Conference|Day Tickets|Masterclasses|Social Events", band):
                    return None
                continue
            if taken:
                who = re.sub(r"\(Subsidised(?: Category)?\)", "(subsidised category)", name.replace("*", ""))
                who = re.sub(r"\((Standard|Society Member) Ticket\)", r"(\1)", who)
                rows += [(who, h, c) for h, c in zip(heads, r[1:]) if plain(c) != "\u2014"]
        self.sibling_prices = [p for r in grid[1:] for p in (with_vat(c) for c in r[1:]) if p]
        self.sibling_prices += [round(p / 1.2, 2) for p in self.sibling_prices]
        return self.priced(rows, start, frame[1])

    @staticmethod
    def priced(rows: List[Tuple[str, str, str]], start: date, url: str) -> Optional[FeeRead]:
        tiers = []
        for who, when, cell in rows:
            m, amount = re.match(r"(Early Bird|Standard|Regular|Late)\b", when), with_vat(cell)
            if not m or amount is None:
                return None
            early = m[1] == "Early Bird"
            last = day_in((re.search(r"(?i)until (\d+ \w+ 20\d\d)", when) or ["", ""])[1], start) if early else None
            tiers.append(tier([who, m[1]], amount, "GBP", early, last.isoformat() if last else None))
        return whole(tiers, url)


class BSGARExtractor(SocietyReader):
    """The annual meeting has a page of its own; Courses lists everybody's courses, of which the UK ones are kept. The meeting is
    booked on a site that refuses automated readers, behind a short link: not followed, no prices."""
    SOCIETY, SPECIALTY = "BSGAR", "Radiology"
    ORGANISER = "British Society of Gastrointestinal and Abdominal Radiology"
    ROOT = "https://www.bsgar.org"
    LISTING_URL = ROOT + "/education/courses/"
    MEETING = ROOT + "/annual-meeting/"
    KNOWN = re.compile(r"(?i)prize|vouchers")
    KNOWN_EVENTS = re.compile(r"(?i)bowel us workshop|world radiology|\(ARGANZ\)")           # "April 2027 in Norwich - details to follow": no day yet

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        if "Venue:" not in html and not any("no " in ln.lower() and "course" in ln.lower() for ln in lines):
            return None
        address = dict(links(html, self.LISTING_URL))
        for i, ln in enumerate(lines[1:-1], 1):
            m = re.fullmatch(r"Venue: (.+), (?:UK|United Kingdom|Ireland)", lines[i + 1])
            start, end = span(ln)
            if start and not m and lines[i + 1].startswith("Venue:"):
                self.left_out.append((start, end))               # overseas, or an online course of somebody else
                continue
            if start and address.get(lines[i - 1]):
                out.append({"title": lines[i - 1], "booking_url": address[lines[i - 1]], "start_date": start, "end_date": end, "at": lines[i + 1][7:]})
        page = " ".join(page_lines(self.get(self.MEETING)))
        m = re.search(r"The (\d+\w\w BSGAR Annual Meeting) (\d+\w\w to \d+\w\w \w+ (20\d\d)) at (The [\w ]+?), ([A-Z]\w+)\b", page)
        start, end = span(m[2]) if m else (None, None)
        if start:
            out.append({"title": f"{m[1]} ({m[3]})", "booking_url": self.MEETING, "source_url": f"{self.MEETING}#{m[3]}", "start_date": start, "end_date": end, "hall": (m[4], m[5])})
        else:
            self.unread.append("annual meeting: name, days and hall not read")
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        if "hall" in shell:
            out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
            place(out, *shell["hall"], _UK)
            if any("both in person and live-streamed" in ln for ln in lines):
                out["event_format"] = "hybrid"
            out["description"] = next((ln for ln in lines if ln.startswith("This 2-day meeting")), "")
            return None
        *hall, city, country = shell["at"].split(", ")
        place(out, hall[0] if hall else "", city, _UK if country != "Ireland" else country)
        out["venue_address"] = ", ".join([*hall[1:], city]) if hall[1:] else ""
        at = next((i for i, ln in enumerate(lines) if ln.startswith("Event Date")), None)
        said = lines[at + 1] if at is not None and at + 1 < len(lines) else ""
        out["description"] = said if len(said) > 80 else f"{shell['title']}, at {shell['at']}. Listed by the {self.ORGANISER}."
        out["organiser_url"] = next((u for t, u in links(html) if not u.startswith(self.ROOT) and u.startswith("http") and (t == "here" or t.startswith("http"))), url)
        return None


class RCSIExtractor(SocietyReader):
    """The college's events pages, 20 to a page. Kept: scientific meetings and talks. Left out: alumni events, conferrings and
    awards, and the webinars and open days that advertise its own degree courses."""
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "RCSI", "Surgery", "Royal College of Surgeons in Ireland", "EUR"
    NO_PRICES_AT = re.compile(r"encoura\.org|rcsi\.eventsair\.com")  # forms without a price (looked at 30 Dec 2026)
    ROOT = "https://www.rcsi.com"
    LISTING_URL = ROOT + "/dublin/news-and-events/events?page=0"
    KNOWN_EVENTS = re.compile(r"(?i)\balumni\b|conferring|awards? ceremony|open (?:day|evening)|\b(?:BSc|MSc|MCh|MPharm|diploma|master)\b|undergraduate")
    COURSE_RE = re.compile(r"(?i)\bRCSI.s Masters? in\b|entry requirements|how to apply")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, seen, page = [], 0, html
        for n in range(1, 8):
            year = None
            for m in re.finditer(r'(?s)<span class="h3 h3-border">(\d{4})</span>|<li class="wrapped wrapped-borderless">(.*?)</li>', page):
                if m[1]:
                    year = m[1]
                    continue
                part = {k: plain((re.search(rx, m[2], re.S) or ["", ""])[1]) for k, rx in
                        (("day", r'class="day">(.*?)</span>'), ("month", r'class="month">(.*?)</span>'), ("title", r"<h3[^>]*>(.*?)</h3>"))}
                link = re.search(r'href="([^"]+)"', m[2])
                seen += 1
                if self.KNOWN_EVENTS.search(part["title"]) or not link or not year:
                    continue
                url = urljoin(self.ROOT, link[1])
                body = self.get(url)
                if "webinar" in part["title"].lower() and self.COURSE_RE.search(plain(body)):
                    continue
                lines = page_lines(body)
                at = after(lines, "Date")
                start, end = span(lines[at]) if at else (None, None)
                if not start:
                    self.unread.append(f"{part['title']}: no date read on {url}")
                    continue
                title = re.sub(r"^ISU (?=Annual)", "Irish Society of Urology (ISU) ", re.sub(r"^(?=Charter (?:Meeting|Day))", "RCSI ", part["title"]))
                out.append({"title": title if start[:4] in title or not re.search(r"Meeting$", title) else f"{title} {start[:4]}", "booking_url": url, "start_date": start, "end_date": end})
            if f"page={n}" not in page:
                break
            page = self.get(self.LISTING_URL[:-1] + str(n))
        return out if seen else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        stop = next((i for i, ln in enumerate(lines) if ln == "Upcoming events"), len(lines))
        lines = lines[:stop]
        kind, at = after(lines, "Category"), after(lines, "Location")
        if not at:
            return None
        if kind and "Surgical" not in " ".join(lines[kind:at]):
            out["specialty"] = "Multi-specialty"
        irish = "Irish Society of Urology" in " ".join(lines)
        if irish:
            out["specialty"] = "Urology"
        out["organiser_name"] = "Irish Society of Urology" if irish else self.ORGANISER
        out["organiser_url"] = next((u for t, u in links(html) if t.replace("Opens in new window", "").strip() == "Register"), url)
        year = shell["start_date"][:4]
        about = [ln for ln in lines[at + 1:] if len(ln) > 60 and not re.search(rf"(?i)\b20(?!{year[2:]})\d\d\b|registration", ln)]
        out["description"] = about[0] if about else f"{shell['title']}, at {lines[at]}."
        parts = lines[at].split(", ")
        if lines[at] == "Online":
            out["event_format"] = "online"
            return None
        town = parts.pop(0) if len(parts) > 2 and parts[0] in parts[1:] else "Dublin" if "Dublin" in lines[at] else ""
        place(out, re.sub(r" and online$", "", parts[0]), town, "Ireland")
        out["venue_address"] = ", ".join(parts[1:])
        if parts[0].endswith(" and online"):
            out["event_format"] = "hybrid"
        return None


class SCTSExtractor(SocietyReader):
    """The society's calendar, a page for each year. Its annual meeting's page says little: days and hall are on the FAQ page, the
    ticket table on the booking site. Football, the dinner and a year-long training scheme are left out, and Papworth's skills
    course, which the site has from the British Thoracic Society already."""
    SOCIETY, SPECIALTY = "SCTS", "Cardiothoracic Surgery"
    ORGANISER = "Society for Cardiothoracic Surgery in Great Britain and Ireland"
    ROOT = "https://scts.org"
    LISTING_URL = ROOT + "/events"
    later = False
    MEETINGS = ROOT + "/upcoming_meeting_and_scts_university/default.aspx"
    FAQ = ROOT + "/scts_annual_meeting/annual_meeting_faqs.aspx"
    KNOWN = re.compile(r"(?i)wet lab|per ticket|annual dinner|10% admin")
    KNOWN_EVENTS = re.compile(r"(?i)football|annual dinner|training pathway|cardiothoracic skills course")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, seen = [], 0
        for year in (today.year, today.year + 1):
            page = self.get(f"{self.ROOT}/events/calendar/date/{year}/?year={year}")
            if f"Events in {year}" not in page:
                self.unread.append(f"calendar page of {year} not read")
                continue
            for row in re.split(r'(?=<div class="date_row)', page)[1:]:
                cells = [plain(c) for c in re.findall(r'(?s)<div class="col-sm-4">(.*?)</div>', row)]
                link = re.search(r'<strong><a href="([^"]+)"', row)
                if len(cells) < 3 or not link:
                    self.unread.append(f"calendar row not read: {' '.join(cells)[:80]}")
                    continue
                seen += 1
                start, end = span(re.sub(r"\s*\d\d?:\d\d[AP]M|(?<=[AP]M)$", "", re.sub(r" \d\d?:\d\d[AP]M \u2013 \d\d?:\d\d[AP]M$", "", cells[0])).strip())
                if self.KNOWN_EVENTS.search(cells[1]):
                    self.left_out += [(start, end)] if start else []
                elif start:
                    title = cells[1] if start[:4] in cells[1] else f"{cells[1]} ({start[:4]})"
                    url = urljoin(self.ROOT, link[1])
                    own = {"source_url": f"{self.MEETINGS}#{start[:4]}"} if re.fullmatch(r"SCTS Annual Meeting 20\d\d", title) and start[:4] > "2027" else {}   # it is on the meetings page first: one address all along
                    out.append({"title": title, "booking_url": url, "start_date": start, "end_date": end, "at": cells[2], **own})
                else:
                    self.unread.append(f"{cells[1]}: date not read ({cells[0]})")
        for ln in page_lines(self.get(self.MEETINGS)):               # later years stand on the meetings page only
            m = re.fullmatch(r"(SCTS Annual Meeting (20\d\d)) - ([A-Z]\w+) (\d.+20\d\d)", ln)
            start, end = span(m[4]) if m else (None, None)
            if start and not any(s["title"] == m[1] for s in out):
                out.append({"title": m[1], "booking_url": self.MEETINGS, "source_url": f"{self.MEETINGS}#{m[2]}", "start_date": start, "end_date": end, "at": m[3]})
        return out if seen or "Events" in html else None

    @staticmethod
    def hall(at: str) -> Tuple[str, str, str]:
        """"Getinge Training Facility Unit 3 Indurent Park, Andressey Way Derby DE21 6YH" -> name, address, town."""
        m = re.fullmatch(r"(.+?) ((?:Unit )?\d.*?([A-Z][a-z]+) [A-Z]{1,2}\d\w? \d[A-Z]{2})", at)
        if m:
            return m[1], m[2], m[3]
        *name, town = at.split(" ")
        if location.is_known_place(town):
            return " ".join(name), "", town
        return at, "", ""

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        cut = next((i for i, ln in enumerate(lines) if ln == "Other events"), len(lines))
        lines = lines[next((i for i, ln in enumerate(lines) if ln.startswith("Date/Time:")), 0):cut]
        name, address, town = self.hall(shell["at"])
        named = next((m for m in (re.search(r"20\d\d \| ([A-Z][\w ]+)$", ln) for ln in lines) if m), None)
        place(out, name or (named[1] if named else ""), town, _UK)
        out["venue_address"] = address
        by = next((ln for ln in lines if ln.startswith("Organised by:")), "")
        ours = "SCTS" in shell["title"] or "SCTS" in by
        out["organiser_name"], out["organiser_url"] = self.ORGANISER if ours else "", url
        if "SCTS Annual Meeting" in shell["title"]:
            return self.meeting(shell, html, out)
        site = re.search(r"(?i)find out more: (www\.[\w./-]+)", " ".join(lines))
        if site:
            out["organiser_url"] = f"https://{site[1].rstrip('.')}"
        out["description"] = next((ln for ln in lines if len(ln) > 100 and not re.search(r"(?i)refund|\bfees?\b|registration|consultant surgeon|deadline", ln)), "")
        if not out["description"]:
            out["description"] = next((ln for ln in lines if ln.startswith("Join ")), "")
        points = next((ln for ln in lines if re.match(r"CPD points ?: \d+ points", ln)), "")
        if points:
            out["cpd_points"], out["cpd_accredited"] = int(re.search(r"\d+", points)[0]), True
            event_site.give_evidence(out, url, "own_page", points)
        at, tiers = after(lines, "Price"), []
        while at and at + 1 < len(lines):
            amount = money_of(lines[at + 1], "GBP")
            if amount is None:
                break
            tiers.append(tier([lines[at]], amount, "GBP"))
            at += 2
        return whole(tiers, url)

    def meeting(self, shell: Dict[str, Any], html: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        year, lines = shell["start_date"][:4], page_lines(self.get(self.FAQ))
        at = after(lines, f"Where is the SCTS Annual Meeting {year}?") or next((i + 1 for i, ln in enumerate(lines) if ln == f"Where is the SCTS Annual Meeting {year}?"), 0)
        if at:
            out["venue_name"] = lines[at]
        self.later = shell["page_url"] == self.MEETINGS          # that page is about the next meeting; of a later one it gives days and town only
        out["description"] = f"The {year} annual meeting of the {self.ORGANISER}, at the {out.get('venue_name') or shell['at']}."
        book = re.search(rf"https://www\.miceconciergeme\.com/scts{year}/registration/Site/Register", html)
        if not book:
            return None
        out["organiser_url"], page = book[0], self.get(book[0])
        tiers = []
        for name, amount in re.findall(r'(?s)class="label-text">([^<]+)</span>(?:(?!class="label-text").)*?data-amount="([\d.]+)"', page):
            parts = [p.strip() for p in plain(name).split("|")]
            if len(parts) != 3:
                continue                                         # "I am booking a single ticket", wet labs
            early = parts[2].endswith("(Early Bird)")
            tiers.append(tier([parts[0], parts[1], re.sub(r" \(Early Bird\)$", "", parts[2]), "Early Bird" if early else "Standard"], float(amount), "GBP", early))
        return whole(tiers, book[0])

    def check(self, out: Dict[str, Any], own: str) -> Optional[List[Tuple[str, str]]]:
        later, self.later = self.later, False
        return [] if later else super().check(out, own)

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """The meetings page gives the abstract dates of the next meeting only."""
        shown = re.search(r"access to the SCTS Annual Meeting (20\d\d)", plain(html))
        if shown and shown[1] != str(event.get("start_date"))[:4]:
            return ""
        return re.sub(r"(Abstract submissions: )[^.<]*\. (?=Deadline: )", r"\1", html)


class EPAExtractor(SocietyReader):
    """The congress (a site of its own, reused every year), the year's webinars, and the policy summit in Brussels. Fees are
    printed without the Italian VAT and stored with it."""
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "EPA", "Psychiatry", "European Psychiatric Association", "EUR"
    ROOT = "https://www.europsy.net"
    LISTING_URL = ROOT + "/past-future-congresses/"
    CONGRESS = "https://epa-congress.org/"
    KNOWN = re.compile(r"(?i)euros? (?:off|discount)|over \u20ac150 off|urban ticket|ten-journey|\bfare\b|taxi")
    OTHER_FEES = re.compile(r"Courses \(on-site only\)")
    KNOWN_EVENTS = re.compile(r"\bEPA 20\d\d\b")                      # links to the congress, which is read from the list of coming congresses

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """"Abstracts must be received by the extended deadline on 7 October 2026": said as a deadline."""
        return re.sub(r"Abstracts must be received by the (?:<strong>)?(extended )?deadline (?:on|of) ", lambda m: f"Abstract submission deadline {m[1] or ''}: ", html)

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        a, b = after(lines, "Future Congresses"), after(lines, "Previous Congresses")
        if not a or b <= a:
            return None
        for i in range(a, b - 2):
            m = re.fullmatch(r"([A-Z][\w ]+), ([A-Z][\w ]+?) ?\| ?(.+20\d\d)", lines[i + 1])
            start, end = span(m[3]) if m and "European Congress of Psychiatry" in lines[i] else (None, None)
            if start:
                out.append({"title": f"{lines[i]} (EPA {start[:4]})", "booking_url": self.CONGRESS, "source_url": f"{self.CONGRESS}#{start[:4]}", "start_date": start,
                            "end_date": end, "city": m[1], "country": m[2]})
        for _t, url in dict.fromkeys(links(html)):
            m = re.fullmatch(re.escape(self.ROOT) + r"/(?:(20\d\d)-webinar-series|advocacy-events/summit-(20\d\d))/", url)
            if not m or int(m[1] or m[2]) < today.year or any(s["booking_url"] == url for s in out):
                continue
            page = page_lines(self.get(url))
            if m[1]:
                at = after(page, f"Upcoming {m[1]} EPA Webinars")
                stop = next((i for i in range(at, len(page)) if page[i].startswith("Wish to discover")), at)
                got = [(page[i - 1], span(page[i])[0]) for i in range(at + 1, stop) if len(page[i]) < 25 and span(page[i])[0]] if at else []
                out += [{"title": t, "booking_url": url, "source_url": f"{url}#{mark(t, d)}", "start_date": d, "end_date": d, "webinar": True} for t, d in got]
                if not got and int(m[1]) > today.year:
                    self.unread.append(f"webinar series {m[1]}: nothing read")
            else:
                i = next((i for i, ln in enumerate(page[:-1]) if re.match(rf"[A-Z]\w+ \| \d+ \w+ {m[2]}\b", ln)), 0)
                hall = re.match(r"Venue \| (.+?) ?, (.+)$", page[i + 1]) if i else None
                start, _ = span(page[i].split("|")[1].split(",")[0]) if i else (None, None)
                if start and hall:
                    out.append({"title": page[i - 1], "booking_url": url, "start_date": start, "end_date": start, "city": page[i].split(" |")[0], "country": hall[2].split(", ")[-1],
                                "hall": (hall[1], ", ".join(hall[2].split(", ")[:-1]))})
                else:
                    self.unread.append(f"summit {m[2]}: day or hall not read")
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"], lines = self.ORGANISER, url, page_lines(html)
        if shell.get("webinar"):
            out["event_format"], out["event_type"] = "online", "workshop"
            out["description"] = f"{shell['title']}: a webinar of the {self.ORGANISER}."
            return None
        place(out, city=shell["city"], country=shell["country"])
        if "hall" in shell:
            out["venue_name"], out["venue_address"] = shell["hall"]
            out["description"] = next((ln for ln in lines if ln.startswith("The European Psychiatric Association is pleased")), "")
            full = next((ln for ln in lines if "We have reached full capacity" in ln), "")
            if full:
                out["is_sold_out"] = True
                event_site.give_evidence(out, url, "own_page", full)
            return None
        start, year = date.fromisoformat(shell["start_date"]), shell["start_date"][:4]
        welcome = next((ln for ln in lines if "will take place on" in ln and shell["title"].split(" (")[0] in ln), "")
        if not welcome or span(re.search(r"will take place on (.+? 20\d\d)", welcome)[1])[0] != shell["start_date"]:
            return None                                          # the site is still another year's
        out["description"] = next((ln for ln in lines if ln.startswith(f"The theme of the {year} Congress")), "")
        hall = page_lines(self.get(self.CONGRESS + "venue-and-travel-information/"))
        at = after(hall, f"EPA {year} Congress Venue")
        self._opened.pop(self.CONGRESS + "venue-and-travel-information/", None)              # read; the rest is fares and hotels
        if at and re.match(r"\d{5} ", hall[at + 3]):
            out["venue_name"], out["venue_address"] = f"{hall[at]}, {hall[at + 1]}", f"{hall[at + 2]}, {hall[at + 3]}"
        out["organiser_url"] = fees_url = self.CONGRESS + "registration/"
        page = self.get(fees_url)
        vat = re.search(r"all rates below are exclusive of VAT \((\d+)%\)", " ".join(page_lines(page)))
        found = [event_site._grid(t) for t in tables(page) if "EPA Member" in plain(t)]
        if len(found) != 1 or not vat or [plain(c).split(" ")[0] for c in found[0][0][1:]] != ["Early", "Regular", "On-site"]:
            return None
        until, tiers = day_in(plain(found[0][1][1]), start), []
        for r in found[0][2:]:
            for name, cell in zip(("Early", "Regular", "On-site"), r[1:]):
                net = money_of(cell, "EUR")
                if net is None or not until:
                    return None
                early = name == "Early"
                tiers.append(tier([event_site.label(r[0]).replace("*", ""), name, f"incl. {vat[1]}% VAT"], round(net * (1 + int(vat[1]) / 100), 2), "EUR", early,
                                  until.isoformat() if early else None))
        return whole(tiers, fees_url)
