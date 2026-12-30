"""Small UK societies brought over from the rejected list: BOSTAA (bostaa.ac.uk), the Paediatric Mental Health Association
(pmha-uk.org) and the Paediatric Radiation Oncology Society (intpros.org, whose congress has a site of its own)."""
import re
import unicodedata
from datetime import date
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

import location

from . import event_site
from .event_site import FeeRead, page_lines, plain, tier
from .society_reader import SocietyReader, day_in, phase, span, tables, whole

_POUNDS_RE = re.compile(r"^(.{3,120}?)\s*[-\u2013]\s*\u00a3\s?(\d[\d,]*)\)?$")


def days(text: str) -> Tuple[Optional[str], Optional[str]]:
    """`span` for the ways these sites write a range: "January 28th & 29th, 2027", "28\u1d57\u02b0 Jan 2027, (10:00) - 29\u1d57\u02b0 Jan 2027"."""
    text = re.sub(r"\(\d\d?:\d\d\)", "", unicodedata.normalize("NFKC", text))
    text = re.sub(r"(?i)(?<=\d)(?:st|nd|rd|th)\b", "", text).replace("&", "-")
    two = re.fullmatch(r"\s*(\d+ \w+ 20\d\d)[\s,]*[-\u2013]\s*(\d+ \w+ 20\d\d)[\s,]*", text)
    return (span(two[1])[0], span(two[2])[0]) if two else span(text)


def put_place(out: Dict[str, Any], address: str) -> None:
    """One line with the venue and its address -> venue and town."""
    place = location.split_venue(address)
    out["venue_name"], out["city"], out["event_format"] = place.venue_name, place.city, "in_person"


def mark(title: str, start: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") + "-" + start[:4]


class BOSTAAExtractor(SocietyReader):
    """The "Upcoming" page lists the meetings. An event's own page is complete but the server sends it with error code 500, so it is
    opened in the browser, and the event is stored under the list's address."""
    SOCIETY, SPECIALTY = "BOSTAA", "Trauma & Orthopaedics"
    ORGANISER = "British Orthopaedic Sports Trauma and Arthroscopy Association"
    LISTING_URL = "https://www.bostaa.ac.uk/Upcoming"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        if "Upcoming Meetings" not in plain(html):
            return None
        out = []
        for c in re.split(r'(?=<div class="event col-12")', html)[1:]:
            head = re.search(r'(?is)<h2>\s*<a href="([^"]+)">(.*?)</a>', c)
            facts = [plain(x) for x in re.findall(r"(?is)<li\b[^>]*>(.*?)</li>", c)]
            when = next((days(x) for x in facts if days(x)[0]), None)
            if head and when:
                title = plain(head[2])
                out.append({"title": title, "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{mark(title, when[0])}",
                            "start_date": when[0], "end_date": when[1], "own": urljoin(self.LISTING_URL, head[1])})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"] = self.ORGANISER
        page = event_site.shown(shell["own"], self.page, "h1")
        lines = page_lines(page)
        info = next((i for i, ln in enumerate(lines) if ln == "Event Information"), None)
        if info is None or days(lines[info + 1]) != (shell["start_date"], shell["end_date"]):
            return None                                                        # not this event's page
        event_site.give_evidence(out, shell["own"], "strong", " | ".join(lines[info:]))
        put_place(out, lines[info + 2])
        about = [ln for ln in lines[info:] if len(ln) > 80 and not re.search(r"\d{4}|\u00a3", ln)]
        out["description"] = next((ln for ln in about if ln.startswith("A hands-on")), about[0] if about else None)
        book = re.search(r'(?is)<a\b[^>]*href="(https://[^"]+)"[^>]*>\s*Register Now', page)
        if book:
            out["organiser_url"] = book[1]
        at = next((i for i, ln in enumerate(lines) if re.match(r"(?i)registration fee", ln)), None)
        tiers = []
        for ln in lines[at + 1:] if at is not None else []:
            m = _POUNDS_RE.match(ln)
            if not m:
                break
            tiers.append(tier([m[1]], float(m[2].replace(",", "")), "GBP"))
        return whole(tiers, shell["own"])


class PMHAExtractor(SocietyReader):
    """One winter conference on one page. Tickets are sold on letsreg.com behind a human check: that page is linked, not read."""
    SOURCE_TYPE = "single_congress"
    SOCIETY, SPECIALTY, ORGANISER = "PMHA", "Paediatrics", "Paediatric Mental Health Association"
    LISTING_URL = "https://www.pmha-uk.org/annual-conference"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines = page_lines(html)
        at = next((i for i, ln in enumerate(lines) if re.fullmatch(r"The 20\d\d PMHA [\w ]*Conference", ln)), None)
        when = days(lines[at + 1]) if at is not None else (None, None)
        if not when[0] or when[0][:4] != lines[at][4:8]:
            return None
        return [{"title": f"PMHA {lines[at][14:]} {when[0][:4]}", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{when[0][:4]}",
                 "start_date": when[0], "end_date": when[1]}]

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"] = self.ORGANISER
        lines = page_lines(html)
        # the footer block: venue / "Hand Picked Hotels" / street, town, county, / postcode
        code = next((i for i, ln in enumerate(lines) if re.fullmatch(r"[A-Z]{1,2}\d[A-Z\d]? \d[A-Z]{2}", ln)), None)
        name = next((m[1] for ln in lines for m in [re.match(r"\{(.+?), [A-Z]{1,2}\d[A-Z\d]? \d[A-Z]{2}\}$", ln)] if m), None)
        if name:
            put_place(out, ", ".join([name, lines[code - 1].strip(" ,\u200b"), lines[code]]) if code else name)
            out["venue_name"] = name
        book = re.search(r'(?is)<a\b[^>]*href="(https://www\.letsreg\.com/[^"]+)"', html)
        if book:
            out["organiser_url"] = book[1]
        themes = [lines[i + 1] for i, ln in enumerate(lines[:-1]) if re.match(r"\(Day \d\) - ", ln)]
        if len(themes) == 2:
            out["description"] = f"Two days of talks, workshops and networking on child mental health. Day 1: {themes[0]}. Day 2: {themes[1]}."
        return None


class PROSExtractor(SocietyReader):
    """The society's calendar names the congress and links its page, which links the congress site. The congress and the education day
    before it are booked apart, at different places and prices, so they are two events."""
    KNOWN_EVENTS = re.compile(r"PROS 20\d\d Conference")                       # the calendar's name for the congress it reads
    SOCIETY, SPECIALTY, ORGANISER = "PROS", "Clinical Oncology", "Paediatric Radiation Oncology Society"
    LISTING_URL = "https://intpros.org/news-calendar/events/"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        links = sorted(set(re.findall(r'href="(/news-calendar/events/pros-20\d\d-conference/)"', html)))
        if "Calendar" not in plain(html):
            return None
        out = []
        for path in links:
            page = self.get(urljoin(self.LISTING_URL, path))
            lines = page_lines(page)
            site = re.search(r'href="(https://www\.pros20\d\d\.org)/?"', page)
            about = next((ln for ln in lines if ln.startswith("The conference brings together")), None)
            for i, ln in enumerate(lines[:-1]):
                m = re.match(r"PROS (20\d\d) Congress$|PROS (Education Day)$", ln)
                when = days(lines[i - 1]) if m and i else (None, None)
                if not when[0] or not site:
                    continue
                year = when[0][:4]
                title = f"PROS {year} Congress" if m[1] else f"PROS {year} Education Day"
                out.append({"title": title, "booking_url": site[1], "source_url": f"{site[1]}/#{'congress' if m[1] else 'education-day'}",
                            "start_date": when[0], "end_date": when[1], "city": lines[i + 1].split(",")[0], "education": not m[1], "about": about})
        return out

    def programme(self, url: Optional[str]) -> str:
        parts = [m[1] for ln in page_lines(self.get(url) if url else "") for m in [re.match(r"Session \d+: (.+)", ln)] if m]
        return (f"The education day before the PROS congress, open to attend in person or online. Sessions: {'; '.join(parts)}." if parts else
                "The education day before the PROS congress, open to attend in person or online.")

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """The call for abstracts is for the congress; the education day has none."""
        return "" if "Education Day" in str(event.get("conference_name") or "") else html

    @staticmethod
    def event_type(title: str) -> str:
        return "course" if "Education Day" in title else "conference"

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out.update(organiser_name=self.ORGANISER, city=shell["city"], event_format="hybrid" if shell["education"] else "in_person")
        menu = {plain(t).lower(): u for u, t in re.findall(r'(?is)<a\b[^>]*data-part="(?:menu-item-link|dropdown-item)"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html)}
        out["description"] = self.programme(menu.get("education programme")) if shell["education"] else shell["about"]
        info = page_lines(self.get(menu.get("congress information", "")) if menu.get("congress information") else "")
        for i, ln in enumerate(info):
            if shell["education"] and ln.startswith("Education day venue"):
                out["venue_name"] = info[i + 1 + (info[i + 1] == "\u200b")].strip(" ,")
            elif not shell["education"] and ln.startswith("Conference venue: "):
                out["venue_name"] = re.sub(rf"\s+{re.escape(shell['city'])}$", "", ln.split(": ", 1)[1])
        fees_url = menu.get("registration")
        page = self.get(fees_url) if fees_url else ""
        lines = page_lines(page)
        if shell["start_date"][:4] not in plain(page):
            return None
        out["organiser_url"] = fees_url
        start = date.fromisoformat(shell["start_date"])
        blocks: Dict[str, List[Tuple[str, float]]] = {}
        name = ""
        for ln in lines:
            m = _POUNDS_RE.match(ln)
            if re.match(r"(?i)(late|early bird|registration fee \()", ln) and not m:
                name = ln
            elif m and name:
                blocks.setdefault(name, []).append((re.sub(r"^(Member|Non-Member) - ", "\\1 \u00b7 ", m[1]), float(m[2].replace(",", ""))))
            elif re.match(r"(?i)education day", ln):
                name = ""
        self.sibling_prices = [price for rows in blocks.values() for _who, price in rows]        # the congress and the education day share this page
        tiers = []
        if shell["education"]:
            text = " ".join(lines)
            if re.search(r"access to this event is free for all PROS members", text):
                tiers.append(tier(["PROS member"], 0.0, "GBP"))
            for head, rows in blocks.items():
                if head.startswith("Registration Fee ("):
                    tiers += [tier([who], price, "GBP") for who, price in rows]
            return whole(tiers, fees_url) if len(tiers) > 1 else None
        for head, rows in blocks.items():
            early = head.lower().startswith("early")
            if early or head.lower().startswith("late"):
                last = day_in(head, start) if early else None
                tiers += [tier([who, "Early bird" if early else "Late and onsite"], price, "GBP", early, last.isoformat() if last else None)
                          for who, price in rows]
        return whole(tiers, fees_url)


class PEdSIGExtractor(SocietyReader):
    """A short list of meetings. The event page says when, and what a ticket costs and who may have it, but not where."""
    SOCIETY, SPECIALTY, ORGANISER = "PEdSIG", "Medical Education", "Paediatric Educators Special Interest Group"
    LISTING_URL = "https://www.pedsig.co.uk/pages/32-events"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        if "Upcoming Events" not in plain(html):
            return None
        out = []
        for path, title, when in re.findall(r'(?is)<h2 class="title"><a href="(/events/[^"]+)">(.*?)</a></h2>.*?mdi-calendar">(.*?)</div>', html):
            start, end = days(re.sub(r"\d\d?:\d\d[ap]m(?: to \d\d?:\d\d[ap]m)?", "", plain(when)))
            if start:
                out.append({"title": plain(title), "booking_url": urljoin(self.LISTING_URL, path), "start_date": start, "end_date": end})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"] = self.ORGANISER
        table = re.search(r'(?is)<table class="tickets">(.*?)</table>', html)
        tiers = []
        for row in re.findall(r"(?is)<tr\b.*?</tr>", table[1]) if table else []:
            cells = [plain(c) for c in re.findall(r"(?is)<td\b[^>]*>(.*?)</td>", row)]
            if len(cells) < 3:
                continue                                                       # the headings
            cost = 0.0 if cells[1].lower() == "free" else next((float(m.replace(",", "")) for m in re.findall(r"^\u00a3([\d,.]+)$", cells[1])), None)
            if cost is None:
                return None
            tiers.append(tier(["Members only" if "Members only" in cells[2] and cells[0] == "Ticket" else
                               cells[0] + (" (members only)" if "Members only" in cells[2] else "")], cost, "GBP"))
        return whole(tiers) if tiers else None


class AssociationOfAnaesthetistsExtractor(SocietyReader):
    """"Book an event" lists everything in one go: meetings with a day, and recordings without one (left out). An event page has a
    "Key details" panel with fixed boxes for the place and the fees. Left out: practical assessments (exams), and two joint events
    already read from the partner's own site: the SAFE course in Limerick (CAI) and "Less Than Full-Time Matters" (RCoA)."""
    FORBIDDEN_HOSTS = ("gasfest.org",)                    # the festival's own site: its robots.txt turns AI crawlers away; linked, never read
    PARTNER_LISTS = re.compile(r"(?i)^SAFE .*Limerick|^(?:Webinar: )?Less Than Full-Time")
    KNOWN_EVENTS = re.compile(r"(?i)\bassessment\b|\brecordings?\b|SAFE .*Limerick|Less Than Full-Time")
    SOCIETY, SPECIALTY, ORGANISER = "AoA", "Anaesthetics", "Association of Anaesthetists"
    LISTING_URL = "https://anaesthetists.org/CPD-and-events/Book-an-event"
    EVENT_URL = "https://anaesthetists.org/Home/Education-events/Events/Event-Details/eventDateId/"

    @staticmethod
    def when(text: str) -> Tuple[Optional[str], Optional[str]]:
        text = re.sub(r"(?i)\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b", " ", text)
        m = re.match(r"\s*(\d+)(?:\s*(?:-|\u2013|and|&)\s*(\d+))?\s+([A-Z][a-z]+)\s+(20\d\d)\b", text)
        return span(f"{m[1]} - {m[2]} {m[3]} {m[4]}" if m[2] else f"{m[1]} {m[3]} {m[4]}") if m else (None, None)

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        cards = re.split(r'(?=<div class="wrapper-aagbi-grid">)', html)[1:]
        if not cards:
            return None
        out = []
        for c in cards:
            kind, day, title, city = (plain(m[1]) if (m := re.search(rf'(?is)class="{k}[^"]*"[^>]*>(.*?)</span>\s*(?=<span|</span>|</a>|<div)', c)) else ""
                                      for k in ("aagbi-grid-type", "aagbi-grid-date", "aagbi-grid-title", "location-label"))
            number = re.search(r"eventDateId[=/](\d+)", c)
            start, end = self.when(day)
            if not start or not number or re.search(r"(?i)\brecordings?\b", kind + title) or re.search(r"(?i)\bassessment\b", title) or self.PARTNER_LISTS.search(title):
                continue
            out.append({"title": re.sub(r"^Webinar: | - 20\d\d$", "", title), "booking_url": self.EVENT_URL + number[1], "start_date": start, "end_date": end,
                        "kind": kind, "town": city})
        return out

    @staticmethod
    def box(html: str, name: str) -> List[str]:
        m = re.search(rf'(?is)<div class="events-info-{name} panel-item">(.*?)</div>\s*<div class="(?:events-info-|event-info-tac|panel-item)', html)
        return page_lines(re.sub(r"(?i)<br\b[^>]*>", "<br>", m[1]))[1:] if m else []

    @staticmethod
    def fees(lines: List[str], start: date) -> List[Dict[str, Any]]:
        """"\u00a3230 - Members" or "Member - \u00a3445", one or several to a line, under a heading for the way of attending or the
        booking period. A line with a price that fits neither gives no prices at all."""
        out, attend, early, last, later = [], "", False, None, False
        for ln in lines:
            pairs = [(who, price) for price, who in re.findall(r"\u00a3([\d,.]+) - ([A-Z][^\u00a3]*?)(?=\s*\u00a3|$)", ln)] if ln.startswith("\u00a3") else \
                re.findall(r"([A-Z][^\u00a3]*?) - \u00a3([\d,.]+)", ln)
            if len(pairs) != ln.count("\u00a3"):
                return []
            if not pairs:
                if re.match(r"(?i)(?:in-person|online) attendance$", ln):
                    attend, early, later = ln.split()[0], False, False
                elif re.match(r"(?i)early bird\b", ln):
                    early, later, last = True, False, day_in(ln, start)
                elif re.match(r"(?i)fees from\b", ln):
                    early, later, last = False, True, None
                continue
            out += [tier([attend, who, "Early bird" if early else "Standard" if later else ""], float(price.replace(",", "")), "GBP", early,
                         last.isoformat() if last else None) for who, price in pairs]
        return out

    @staticmethod
    def meeting_fees(html: str, start: date, closed: Optional[List[float]] = None) -> List[Dict[str, Any]]:
        """The Winter Scientific Meeting's booking page: a one-cell table names the ticket ("2 - day online ticket"), the next one has
        the prices. Columns the page says have closed are left out; the non-member price is the same in every row."""
        out, ticket = [], ""
        over = "Early booking has now closed" in plain(html)
        for t in tables(html):
            rows = [[plain(c) for c in r] for r in event_site._grid(t)]
            rows = [r for r in rows if any(r)]
            if len(rows) == 1 and len([c for c in rows[0] if c]) == 1:
                m = re.match(r"(\d) - day (in person|online) ticket", rows[0][0])
                ticket = f"{m[1]} day{'s' if m[1] != '1' else ''} {m[2]}" if m else ""
                continue
            if not ticket or not rows or rows[0][0] != "Ticket type":
                continue
            for j, head in enumerate(rows[0][1:], 1):
                if re.search(r"(?i)saving|\bclosed\b", head) or (over and head.startswith("*")):
                    if closed is not None:                                     # the self-check knows them
                        closed += [float(a.replace(",", "")) for r in rows[1:] if j < len(r) for a in re.findall(r"\u00a3(\d[\d,]*(?:\.\d+)?)", r[j])]
                    continue
                prices = [(r[0], re.fullmatch(r"\u00a3([\d,.]+)", r[j]) if j < len(r) else None) for r in rows[1:]]
                if not all(p for _w, p in prices):
                    return []
                name, early, last = phase(head, start)
                if re.match(r"(?i)non\W+member", head):
                    if len({p[1] for _w, p in prices}) != 1:
                        return []
                    prices, name = [("Non-member", prices[0][1])], ""
                name = re.sub(r"(?i)\s*member booking$", "", name)
                out += [tier([ticket, re.sub(r"\s*- stage", " - stage", who), name], float(p[1].replace(",", "")), "GBP", early, last) for who, p in prices]
            ticket = ""
        return out + AssociationOfAnaesthetistsExtractor.fee_sentences(page_lines(html)) if out else []

    @staticmethod
    def fee_sentences(lines: List[str]) -> List[Dict[str, Any]]:
        """Tickets that are not in the tables: "A 1-day fee of \u00a380 (in-person) or \u00a370 (virtual) is available for medical students". """
        out = []
        for ln in lines:
            m = re.match(r"(?i)A (1-day )?fee of (\u00a3.+?)( per day)? is ava\w+ for (.+?)\.?$", ln)
            if not m or not (m[1] or m[3]):
                continue
            who = m[4][0].upper() + m[4][1:].replace("'s ", "s ")
            for price, mode in re.findall(r"\u00a3([\d,.]*\d)(?: \((in-person|virtual)\))?", m[2]):
                out.append(tier([{"in-person": "1 day in person", "virtual": "1 day online"}.get(mode, "1 day"), who], float(price.replace(",", "")), "GBP"))
        return out

    def about(self, html: str) -> Optional[str]:
        """The first sentences under "About this ..." (what comes before is the same on every page), else the opening of the text."""
        m = re.search(r'(?is)<div class="event-body">(.*)', html)
        lines = page_lines(re.sub(r"(?i)<br\b[^>]*>", "<br>", m[1])) if m else []
        at = next((i for i, ln in enumerate(lines) if re.match(r"(?i)about this (?:webinar|seminar|event|course|meeting)\b", ln) and len(ln) < 40), None)
        if at is None:
            at = -1
        good = []
        for ln in lines[at + 1:at + 8]:
            if re.match(r"(?i)intended audience|organiser|chair|speakers|topics|lectures|learning", ln):
                break
            if len(ln) >= 60 and not re.search(r"(?i)\u00a3|refund|discount|book (?:your place|now)|\u00b7|^you can log in|^please ignore|^for further", ln):
                good.append(ln.lstrip("- "))
        return " ".join(good[:2]) or None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"] = self.ORGANISER
        if self.when(" ".join(self.box(html, "date"))) != (shell["start_date"], shell["end_date"]):
            return None                                                        # not this event's page, or its dates disagree
        kind, where, start = shell["kind"].lower(), self.box(html, "location"), date.fromisoformat(shell["start_date"])
        if shell["town"] == "Online":
            out["event_format"] = "online"
        else:
            # "Education Centre - Lincoln" is in Pilgrim Hospital, Boston: the town is the list's, the hospital comes from the address
            name, _dash, area = (where[0] if where else "").partition(" - ")
            site = re.search(r"((?:(?!Group\b)[A-Z][a-z]+ )+Hospital)\b", " ".join(where[1:])) if area and area != shell["town"] else None
            out["venue_name"], out["city"] = (f"{name}, {site[1]}" if site else where[0] if where else None), shell["town"]
            if len(where) > 1:
                address = ", ".join(x.strip(" ,").removeprefix(where[0]).strip() for x in where[1:])
                county = re.search(rf"{re.escape(shell['town'])} ([A-Z][a-z]+)(?:,|$)", address)
                out["region"] = location.evidence_region(shell["town"], address) or (county[1] if county else None)
                if not site:
                    out["venue_address"] = address
            out["event_format"] = "hybrid" if "hybrid" in kind + shell["title"].lower() else "in_person"
            event_site.give_evidence(out, url, "own_page", "Location: " + ", ".join([*where, shell["town"]]))
        out["event_type"] = {"course": "course", "webinar": "workshop", "seminar": "workshop"}.get(kind, "conference")
        out["description"] = self.about(html)
        fees, link = self.box(html, "fees"), re.search(r'(?is)events-info-fees.{0,300}?<a\b[^>]*href="(https://[^"]+)"[^>]*>\s*See fees here', html)
        if not link:
            tiers = self.fees(fees, start)
            return whole(tiers) if tiers else None
        out["organiser_url"] = link[1]
        page = self.get(link[1]) if urlparse(link[1]).netloc == urlparse(self.LISTING_URL).netloc else ""
        if self.when(" ".join(re.findall(r"(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day \d+\D+(?:\d+\D+)?20\d\d", plain(page))[:1])) != (shell["start_date"], shell["end_date"]):
            return None
        self.sibling_prices = []
        tiers = self.meeting_fees(page, start, self.sibling_prices)
        return whole(tiers, link[1]) if tiers else None
