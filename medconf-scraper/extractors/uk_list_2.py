"""Masterlist v2, UK and Ireland, second round (priority 2), first half: the Age Anaesthesia Association, LabMed, BAPO, the British Heart
Valve Society, BOPSS, BPAIIG, BPNS and BSCN (one website system), the British Sleep Society, BSCOS, BSDS, BSMD and BSCMR."""
import re
from datetime import date
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

import location

from . import event_site
from .event_site import FeeRead, page_lines, plain, tier
from .main_list_1 import day, ld_events, links
from .main_list_3 import about, days, spot
from .society_reader import SocietyReader, day_in, fully_booked, span, whole, with_year
from .world_societies import mark, money_of, place

_UK = "United Kingdom"
_POUNDS = r"\u00a3\s?(\d[\d,]*(?:\.\d\d)?)"


def pounds(text: str) -> float:
    return float(text.replace(",", ""))


def between(lines: List[str], first: str, last: str) -> List[str]:
    """The lines after the first that matches `first`, up to the next that matches `last`."""
    a = next((i + 1 for i, ln in enumerate(lines) if re.search(first, ln)), None)
    if a is None:
        return []
    b = next((i for i in range(a, len(lines)) if re.search(last, lines[i])), len(lines))
    return lines[a:b]


def span_of(line: str) -> str:
    """"April 5, 2027", alone on its line."""
    m = re.fullmatch(r"([A-Z][a-z]+) (\d+), (20\d\d)", line.strip())
    return (span(f"{m[2]} {m[1]} {m[3]}")[0] or "") if m else ""


class OneMeetingReader(SocietyReader):
    """A society whose site is about its one next meeting: `WHEN` finds the days on the listing page (group 1), `TITLE` names it."""
    WHEN: re.Pattern
    TITLE = VENUE = ADDRESS = CITY = ""
    COUNTRY = _UK

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        text = re.sub(r"[\s\u200b]+", " ", " ".join(page_lines(html)))
        m = self.WHEN.search(text)
        start, end = days(m[1]) if m else (None, None)
        return [{"title": f"{self.TITLE} {start[:4]}", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{start[:4]}",
                 "start_date": start, "end_date": end, "text": text}] if start else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        named = self.VENUE and self.VENUE.lower() in shell["text"].lower()                    # it may move: only while the page still says so
        town = self.CITY if self.CITY and re.search(rf"\b{self.CITY.split(' upon ')[0]}\b", shell["text"]) else ""
        if named or town:
            place(out, self.VENUE if named else "", self.CITY if named or town else "", self.COUNTRY)
        out.update(organiser_name=self.ORGANISER, organiser_url=url)
        return self.fees(shell, html, url, out)

    def fees(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        return None


class AgeAnaesthesiaExtractor(OneMeetingReader):
    """The fees are a leaflet (PDF) on the Registration Fees page; the booking form shows none before it is filled in."""
    SOCIETY, SPECIALTY, ORGANISER = "AAA", "Anaesthetics", "Age Anaesthesia Association"
    ROOT = "https://www.ageanaesthesia.com"
    NO_PRICES_AT = re.compile(r"emdevents\.eventsair\.com")
    TITLE = "Age Anaesthesia Association Annual Scientific Meeting"
    VENUE, CITY = "The Frederick Douglass Centre", "Newcastle upon Tyne"
    WHEN = re.compile(r"will be held in .{3,80}? on ((?:\w+day )?\d.{5,45}? 20\d\d)")

    @property
    def LISTING_URL(self) -> str:                                            # noqa: N802 - the page of the coming spring meeting
        t = date.today()
        return f"{self.ROOT}/asm{t.year + (t.month > 5)}"

    def fees(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_url"] = next((u for t, u in links(html, url) if t.startswith("Register for")), url)
        at = self.ROOT + "/regfees"
        leaflet = next((u for _t, u in links(self.get(at), at) if u.lower().endswith(".pdf")), "")
        text = " ".join(page_lines(self.get(leaflet))) if leaflet else ""
        return whole(self.leaflet(text, shell["start_date"]), leaflet)

    @staticmethod
    def leaflet(text: str, start: str) -> List[Dict[str, Any]]:
        """Each ticket kind, then early and standard for one day, then early and standard for two: all of it, or nothing."""
        text = re.sub(r"\s+", " ", text)
        if start[:4] not in text or not re.search(r"1 DAY 2 DAYS", text):
            return []
        last = re.search(r"Early Bird ends: (\d+)(?:st|nd|rd|th)? ([A-Z][a-z]+)", text)
        until = day_in(f"{last[1]} {last[2]}", date.fromisoformat(start)) if last else None
        out, at = [], re.search(r"1 DAY 2 DAYS", text).end()
        for m in re.finditer(r"([A-Z][^\u00a3]+?) \((AAA Member|Non-Member)\) " + r"\s*".join(rf"(?:Early Bird|Standard) Rate\s*-?\s*{_POUNDS}" for _ in range(4)), text[at:]):
            who = "Consultant/Specialist Doctor" if m[1].startswith("Consultant") else "Resident/Specialty Doctor, AHP, Nurse, Medical Associate Professional"
            for name, early, amount in zip(("1 day", "1 day", "2 days", "2 days"), (True, False, True, False), m.groups()[2:]):
                out.append(tier([who, m[2], name, "Early Bird" if early else "Standard"], pounds(amount), "GBP", early, until.isoformat() if until and early else None))
        return out if len(out) == text.count("\u00a3") else []


class LabMedExtractor(SocietyReader):
    """Event calendar cards. Recordings are left out; EuroMedLab, which it hosts, has its fees on the congress's own site."""
    SOCIETY, SPECIALTY, ORGANISER = "LabMed", "Pathology", "Association for Laboratory Medicine"
    LISTING_URL = "https://labmed.org.uk/events-and-awards/event-calendar.html"
    CONGRESS = "https://www.euromedlab2027london.org/registration/"
    KNOWN_EVENTS = re.compile(r"(?i)on demand|rare paediatric diseases|audit day")
    KNOWN = re.compile(r"(?i)panel of 2 to 4 colleagues|invoice re-issuing")          # a prize, and the charge for a corrected invoice

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        cards = re.split(r'(?=<div class="meta article-date">)', html)[1:]
        for card in cards:
            when, link = re.search(r'(?s)article-date">(.*?)</div>', card), re.search(r'(?s)<h4 class="article-title">\s*<a href="([^"]+)"[^>]*>(.*?)</a>', card)
            if not link:
                continue
            title = plain(link[2])
            start, end = days(when[1])
            if self.KNOWN_EVENTS.search(title):
                if start:
                    self.left_out.append((start, start))
                continue
            if not start:
                self.unread.append(f"{title}: day not read")
                continue
            at = re.search(r'(?s)class="event-venue">(.*?)</span>', card)
            out.append({"title": title if start[:4] in title else f"{title} ({start[:4]})", "booking_url": link[1], "start_date": start, "end_date": end, "at": plain(at[1]) if at else "",
                        "teaser": plain(re.search(r'(?s)article-teaser">(.*?)</div>', card)[1]) if "article-teaser" in card else ""})
        return out if cards else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        top = between(lines, r"Add to calendar", r"^(?:Return to listing|Speakers|Agenda|Programme|How to submit)$")
        out.update(organiser_name=self.ORGANISER, organiser_url=url)
        run = next((m for ln in lines for m in [re.search(r"will run from .*?(\d+ [A-Z][a-z]+) to .*?(\d+ [A-Z][a-z]+ 20\d\d)", ln)] if m), None)
        if run and span(run[2])[0] and shell["start_date"] <= span(run[2])[0]:
            out["end_date"] = span(run[2])[0]                    # the card gives the first of three days
        if "EuroMedLab" in shell["title"]:
            place(out, "ExCeL London", "London", _UK)
            out.update(organiser_name="IFCC, EFLM and the Association for Laboratory Medicine", organiser_url=self.CONGRESS,
                       description="The 27th European Congress of Clinical Chemistry and Laboratory Medicine, run by the IFCC with the EFLM and the Association for Laboratory Medicine.")
            return whole(self.congress(self.get(self.CONGRESS), shell["start_date"]), self.CONGRESS)
        if re.search(r"(?i)\bteams\b|\bonline\b|\bzoom\b", " ".join([shell["at"], shell["teaser"], *top[:2]])):
            out["event_format"] = "online"
        else:
            at = ", ".join(top[:next((i for i, ln in enumerate(top) if ln == "Booking"), 0)])                    # "Birmingham, IET Birmingham: Austin Court"
            town = next((t for t in (spot(at)[2], at.split(", ")[0]) if t and location.is_known_place(t)), "")
            place(out, re.sub(rf"^IET {town}: ", "IET ", ", ".join(x for x in at.split(", ") if x != town)), town, _UK)
        out["description"] = about(top, re.compile(r"(?i)abstract|purchase order|bookings will|a labmed member")) or shell["teaser"]
        got = [(m[1], m[2]) for ln in top for m in [re.match(rf"(?i)((?:LabMed )?(?:non[- ])?members?(?: price)?)\s*(?::|-|\u2013)\s*(free|{_POUNDS})$", ln)] if m]
        return whole([tier(["Non-member" if who.lower().startswith("non") else "LabMed member"], 0.0 if cost.lower() == "free" else pounds(cost.strip("\u00a3 ")), "GBP") for who, cost in got], url)

    @staticmethod
    def congress(html: str, start: str) -> List[Dict[str, Any]]:
        """"\u00a3 615,00": the amounts stand in the Italian way; the last day of each column is in its heading."""
        lines = page_lines(html)
        table = next((t for t in event_site._TABLE_RE.findall(html) if "Full Registration" in plain(t)), "")
        grid = [[plain(c) for c in r] for r in event_site._grid(table)] if table else []
        if not grid or not any("UK VAT included" in ln for ln in lines) or len(grid[0]) != 4 or not grid[0][1].startswith("Until"):
            return []
        until, out = day_in(grid[0][1], date.fromisoformat(start)), []
        late = day_in(grid[0][2], date.fromisoformat(start))
        for who, *cells in grid[1:]:
            got = [re.fullmatch(r"\u00a3 ?(\d+),00", c) for c in cells]
            if not all(got):
                return []
            for name, m in zip(("Early", "Late", "On site"), got):
                stop = until if name == "Early" else None
                out.append(tier([who.strip(" *"), {"Early": "Early", "Late": f"Until {late.day} {late:%B}" if late else "Late"}.get(name, name)], float(m[1]), "GBP", name == "Early",
                                stop.isoformat() if stop else None))
        return out


class BAPOExtractor(SocietyReader):
    """Upcoming events page: the cards under "UK EVENTS". The ones overseas are other societies' and are left out."""
    SOCIETY, SPECIALTY, ORGANISER = "BAPO", "ENT", "British Association of Paediatric Otorhinolaryngology"
    LISTING_URL = "https://www.bapo.co.uk/upcoming-events/"
    ABOUT_ON_PAGE = False
    KNOWN_EVENTS = re.compile(r"(?i)ASPO|ESPO|American Society|European Society|interim meeting")
    NO_PRICES_AT = re.compile(r"billetto\.co\.uk|aspo\.us")      # the ticket shop turns readers away; the American meeting's own fees
    KNOWN = re.compile(r"^(?:1 Wimpole Street|Ashridge House|BALTIC Centre)")          # places of the other cards

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        part = re.search(r"(?s)>UK EVENTS<(.*?)>INTERNATIONAL EVENTS<", html)
        if not part:
            return None
        lines, out = page_lines(part[1]), []
        abroad = html[part.end():]
        self.left_out += [(a, b) for ln in page_lines(abroad) if len(ln) < 60 for a, b in [days(ln)] if a]
        at = [i for i, ln in enumerate(lines) if days(ln)[0] and len(ln) < 60 and "deadline" not in lines[i - 1].lower()]
        for n, i in enumerate(at):
            start, end = days(lines[i])
            stop = at[n + 1] - 2 if n + 1 < len(at) else len(lines)
            head = lines[at[n - 1] + 1:i] if n else lines[:i]
            tail = next((k + 1 for k in range(len(head) - 1, -1, -1) if re.search(r"(?i)^(?:book now|more details coming soon|find out more)$|affiliated organisations|^events ?\.?$|\.$", head[k])), 0)
            names = head[tail:]
            if len(names) < 2:
                self.unread.append(f"{lines[i]}: title not read")
                continue
            title, town = ": ".join(names[:-1]) if names[0].startswith("BAPO 2") else " ".join(names[:-1]), names[-1]
            title = re.sub(r"^BAPO (20\d\d): Annual Meeting", r"BAPO Annual Meeting \1", title)
            text = lines[i + 1:stop]
            book = re.search(r'(?s)' + re.escape(event_site._html.escape(names[0], quote=False)) + r'.*?<a[^>]*href="([^"]+)"[^>]*>(?:\s|<[^>]+>)*BOOK NOW', html[part.start():])
            block = plain(book[0]) if book else ""
            out.append({"title": title if start[:4] in title else f"{title} ({start[:4]})", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{mark(title, start)}",
                        "start_date": start, "end_date": end, "town": town, "at": text[0] if text else "", "lines": text,
                        "book": event_site._html.unescape(book[1]) if book and len(re.findall(r"20\d\d", block)) < 9 and "BOOK NOW" in text else ""})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines, at = shell["lines"], shell["at"]
        venue = "" if at == "TBC" else re.split(r", (?=Newcastle|Berkhamsted|W1G)", at)[0]
        place(out, venue, {"Newcastle": "Gateshead" if "Gateshead" in at else "Newcastle upon Tyne"}.get(shell["town"], shell["town"]), _UK)
        ours = "BAPO" in shell["title"]
        out.update(organiser_name=self.ORGANISER if ours else "NIHR Great Ormond Street Hospital Biomedical Research Centre" if "GOSH BRC" in shell["title"] else "",
                   organiser_url=shell["book"] or url, description=about(lines, re.compile(r"Who is it for|the Confederation"))
                   or next((ln for ln in lines if len(ln) > 70 and not re.search(r"\u00a3|the Confederation", ln)), ""))
        fee = [m for ln in lines for m in [re.search(rf"included in the {_POUNDS} registration fee", ln)] if m]
        return whole([tier(["Registration, room and meals included"], pounds(fee[0][1]), "GBP")], url) if len(fee) == 1 else None


class BHVSExtractor(SocietyReader):
    """Upcoming events page: title, then the day, above "Past events". The event page's button leads to a page with the tickets."""
    SOCIETY, SPECIALTY, ORGANISER = "BHVS", "Cardiology", "British Heart Valve Society"
    LISTING_URL = "https://bhvs.org/upcoming-events/"
    KNOWN_EVENTS = re.compile(r"(?i)National Valve Disease Academy")          # monthly calls for one year's enrolled group
    KNOWN = re.compile(r"(?i)annual membership")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        part = re.search(r"(?s)>\s*Upcoming events\s*<(.*?)>\s*Past events\s*<", html)
        if not part:
            return None
        out, lines = [], page_lines(part[1])
        for title, url in dict.fromkeys((t, u) for t, u in links(part[1], self.LISTING_URL) if t and "/event/" in u):
            said = next((ln for i, ln in enumerate(lines) if i and title.startswith(lines[i - 1][:40]) and days(ln)[0]), "")
            start, end = days(said) if said else next(((a, b) for ln in [title] for a, b in [days(ln[-40:])] if a), (None, None))
            if self.KNOWN_EVENTS.search(title):
                continue
            if not start:
                self.unread.append(f"{title}: day not read")
                continue
            out.append({"title": re.sub(r"\s*\w+day \d.*$", "", title) + f" ({start[:4]})", "booking_url": url, "start_date": start, "end_date": end})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        at = next((m[1] for ln in lines for m in [re.search(r"(?i)taking place at (?:the )?(.+?), this ", ln)] if m), "")
        _name, address, town = spot(at)
        if at:
            place(out, at.split(", London")[0].replace("Holiday Inn, ", "Holiday Inn "), town, _UK)
            out["venue_address"] = address
        book = next((u for t, u in links(html, url) if t.lower().startswith("book your place")), "")
        out.update(organiser_name=self.ORGANISER, organiser_url=book or url, description=about(lines[1:], re.compile(r"(?i)^taking place|join us for")))
        shop, tiers = self.get(book) if book else "", []
        if day_named(shop, shell["start_date"]):
            for who, cost in re.findall(r'(?s)<div class="title[^"]*">(.*?)</div>\s*<div class="price[^"]*">(.*?)</div>', shop):
                if plain(who).lower() in ("member", "non member"):                # the third box sells the membership
                    tiers.append(tier([plain(who).capitalize().replace("Non member", "Non-member")], money_of(cost, "GBP") or 0.0, "GBP"))
        return whole(tiers, book) if all(t["price_gbp"] for t in tiers) else None


def day_named(html: str, start: str) -> bool:
    """Does the page name the first day of the event ("Friday 26th February 2027")?"""
    d = date.fromisoformat(start)
    return bool(re.search(rf"\b0?{d.day}(?:st|nd|rd|th)?\b[^|\n]{{0,25}}?\b{d:%b}[a-z]* {d.year}\b|\b{d:%B} {d.day},? {d.year}\b", " ".join(page_lines(html))))


class BOPSSExtractor(SocietyReader):
    """The annual meeting from the line under "Future BOPSS meetings"; other bodies' courses from the events page, the UK ones."""
    SOCIETY, SPECIALTY, ORGANISER = "BOPSS", "Ophthalmology", "British Oculoplastic Surgery Society"
    LISTING_URL = "https://www.bopss.co.uk/meetings"
    EVENTS = "https://www.bopss.co.uk/category/events/"
    KNOWN_EVENTS = re.compile(r"(?i)^BOPSS (?:20[01]\d|202[0-6])\b|Doha|UCLA|WSOPRAS|Barcelona|FADIPAR|Masterclass|nominations?|election|president|secretary")
    KNOWN = re.compile(r"(?i)dinner and disco|just \u00a350|per night")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        found, out = False, []
        for t, u in links(html, self.LISTING_URL):
            m = re.fullmatch(r"BOPSS (20\d\d) \((.+?)\)", t)
            if not m:
                continue
            found = True
            said = re.search(re.escape(f"({m[2]})") + r"\s*,?\s*(\d[^|<]{8,40}?20\d\d)", " ".join(page_lines(html)))
            start, end = days(said[1]) if said else (None, None)
            if start and start[:4] == m[1] and end >= today.isoformat():
                out.append({"title": f"BOPSS Annual Meeting {m[1]}", "booking_url": u, "start_date": start, "end_date": end, "town": m[2], "own": True})
        page = self.get(self.EVENTS)
        listed = page_lines(page)                                # a card = first day, last day, title
        self.left_out += [(span_of(a), span_of(b)) for a, b, t in zip(listed, listed[1:], listed[2:]) if span_of(a) and span_of(b) and self.KNOWN_EVENTS.search(t)]
        for t, u in dict.fromkeys(links(page, self.EVENTS)):
            if "/events/" not in u or t in ("", "View full details"):
                continue
            card = page_lines(self.get(u))
            top = between(card, r"^Start date: ", r"^This news post")
            start = days(next((ln for ln in card if ln.startswith("Start date: ")), "")[12:])[0]
            end = days(next((ln for ln in top if ln.startswith("End date: ")), "")[10:])[1]
            at = next((top[i + 1] for i, ln in enumerate(top[:-1]) if ln.startswith("Address:") and len(ln) < 10), "") or next((ln[8:].strip() for ln in top if ln.startswith("Address: ")), "")
            if start and re.search(r"United Kingdom|\bUK\b|Ireland", at):
                out.append({"title": t, "booking_url": u, "start_date": start, "end_date": end or start, "at": at, "own": False})
            elif start:
                self.left_out.append((start, end or start))
        if not page:
            self.unread.append("events page not read")
        return out if found else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        if shell["own"]:
            at = next((lines[i + 1:i + 3] for i, ln in enumerate(lines[:-2]) if ln.startswith("Conference & exhibition")), ["", ""])
            place(out, at[0], "Gateshead" if "Gateshead" in at[1] else shell["town"], _UK)
            out.update(venue_address=at[1], organiser_name=self.ORGANISER, organiser_url=url,
                       description=f"The annual meeting of the {self.ORGANISER}: a Recent Advances day, then two days of scientific meeting." if any("Recent Advances Day" in ln for ln in lines) else "")
            return None                                          # opens 11 January 2027
        name, _address, town = spot(shell["at"])
        place(out, name, town, _UK)
        out.update(organiser_url=url, description=about(lines) or next((ln for ln in lines if "hands-on" in ln), ""))
        fee = {m[1] for ln in lines for m in [re.match(rf"(?:Cost: )?{_POUNDS} per day\b", ln)] if m}
        return whole([tier(["1 day"], pounds(fee.pop()), "GBP")], url) if len(fee) == 1 else None


class BPAIIGExtractor(SocietyReader):
    """List of upcoming meetings: a heading with its link, then the machine-readable days."""
    SOCIETY, SPECIALTY, ORGANISER = "BPAIIG", "Paediatrics", "British Paediatric Allergy, Immunity and Infection Group"
    LISTING_URL = "https://www.bpaiig.org/event-list"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        for m in re.finditer(r'(?s)<h2>(?:<a href="#"></a>)?\s*<a href="(/event-[^"]+)">(.*?)</a>\s*</h2>(.*?)(?=<h2>|\Z)', html):
            got = [day(x) for x in re.findall(r'content="(20\d\d-\d\d-\d\d)T', m[3])]
            title = plain(m[2])
            if not got:
                self.unread.append(f"{title}: day not read")
                continue
            title = re.sub(r"^BPAIIG Training days GOSH.*", "BPAIIG Training Days, Great Ormond Street Hospital", title)
            title = re.sub(r"^(20\d\d) Winter Meeting$", r"BPAIIG Winter Meeting \1", title)
            out.append({"title": title if got[0][:4] in title else f"{title} ({got[0][:4]})", "booking_url": urljoin(self.LISTING_URL, m[1]), "start_date": got[0], "end_date": got[-1]})
        return out if out or "Upcoming Events/Meetings" in html else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines, text = page_lines(html), " ".join(page_lines(html))
        venue = next((ln[6:].strip() for ln in lines if ln.startswith("Venue:")), "")
        if re.search(r"(?i)one-day online course", text):
            out["event_format"] = "online"
        elif venue and venue != "TBC":
            parts = re.sub(r"\s*\(.*$", "", venue).split(", ")
            place(out, ", ".join(p for p in parts if not re.search(r"London$", p)), "London" if "London" in venue else "", _UK)
        if "For online attendees" in text and "For in person attendees" in text:
            out["event_format"] = "hybrid"                       # the place itself is still to be confirmed
        register = next((u for t, u in links(html, url) if t.lower() == "click here" and "/file/" not in u), "")
        out.update(organiser_name=self.ORGANISER, organiser_url=register or url,
                   description=next((ln for ln in lines if re.match(r"(?i)this (?:dynamic|course|meeting)|these training days cover", ln)), ""))
        free = next((ln for ln in lines if re.match(r"(?i)(?:course fee|cost): free\b", ln)), "")
        two = re.search(rf"{_POUNDS} for one day / {_POUNDS} for both days", text)
        if two:
            return whole([tier(["1 day"], pounds(two[1]), "GBP"), tier(["2 days"], pounds(two[2]), "GBP")], url)
        return whole([tier(["BPAIIG member" if "member" in free.lower() else "All delegates"], 0.0, "GBP")], url) if free else None


class _MeetingsSite(SocietyReader):
    """The website system of BPNS and BSCN: a table of events with links, and an event page whose parts are named in the markup."""
    ROOT = ""
    MEMBERS_ONLY = "This meeting is not open to members of the public"

    @staticmethod
    def part(html: str, name: str) -> str:
        m = re.search(rf'(?s)<span id="[^"]*_{name}">(.*?)</span>\s*</div>', html)
        return m[1] if m else ""

    def title_of(self, title: str) -> str:
        return title

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, rows = [], re.findall(r'(?s)<a class="event-title" href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html)
        for at, name in rows:
            title, url = plain(name), urljoin(self.LISTING_URL, event_site._html.unescape(at))
            page = self.get(url)
            start, end = (days(plain(self.part(page, k)))[0] for k in ("lblStartDate", "lblEndDate"))
            if self.KNOWN_EVENTS and self.KNOWN_EVENTS.search(title):
                if start:
                    self.left_out.append((start, end))
            elif not start:
                self.unread.append(f"{title}: day not read")
            else:
                out.append({"title": self.title_of(title), "booking_url": url, "start_date": start, "end_date": end or start})
        return out if rows else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        at, about_it = plain(self.part(html, "lblLocation")), page_lines(self.part(html, "lblDetails"))
        venue, _, town = at.removesuffix(", UK").removesuffix(", Sussex").rpartition(", ")
        if not venue and town == "Clare College Cambridge":
            venue, town = "Clare College", "Cambridge"
        if town in ("Online",):
            out["event_format"] = "online"
        elif town:
            place(out, venue.replace("college", "College"), town.capitalize() if town.isupper() else town, _UK)
        if out.get("event_format") == "in_person" and re.search(r"in person or virtual", " ".join(about_it)):
            out["event_format"] = "hybrid"
        out.update(organiser_name=self.ORGANISER, organiser_url=url, description=about(about_it, re.compile(self.MEMBERS_ONLY)))
        self.ABOUT_ON_PAGE = False                               # what is left on the page is menus and the notice for guests
        return None


class BPNSExtractor(_MeetingsSite):
    """Left out: the dinner, and the row that repeats the spring meeting for those who follow it from home. Two London meetings of
    the neuromuscular centre stand under "Latest News" with their days; their own pages turn readers away."""
    SOCIETY, SPECIALTY, ORGANISER = "BPNS", "Neurology", "British Peripheral Nerve Society"
    LISTING_URL = "https://www.bpns.org.uk/events.aspx"
    KNOWN_EVENTS = re.compile(r"(?i)^dinner|VIRTUAL")
    NO_PRICES_AT = re.compile(r"ucl\.ac\.uk")

    def title_of(self, title: str) -> str:
        return re.sub(r"^BPNS AUTUMN meeting", "BPNS Autumn Meeting", title).replace(" (in person)", "").replace(" (In Person)", "")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = super().list_events(html, today)
        if out is None:
            return None
        for s in out:
            if s["start_date"][:4] not in s["title"]:
                s["title"] += f" ({s['start_date'][:4]})"
        lines = page_lines(html)
        for i, ln in enumerate(lines[:-1]):
            days_of = re.search(r"from \w+day (\d+)\w* ([A-Z][a-z]+) to \w+day (\d+)\w* ([A-Z][a-z]+ 20\d\d)|^\w+day (\d+)\w* ([A-Z][a-z]+) and \w+day (\d+)\w* ([A-Z][a-z]+ 20\d\d)", lines[i + 1])
            if not days_of or not re.search(r"Neuromuscular", ln):
                continue
            a, b, c, d = [x for x in days_of.groups() if x]
            start, end = span(f"{a} {b} {d[-4:]}")[0], span(f"{c} {d}")[0]
            link = next((u for n, (t, u) in enumerate(links(html, self.LISTING_URL)) if "conferences-and-events" in u and re.search(r"translational" if "Translational" in ln else r"update", u)), "")
            if start and end:
                out.append({"title": ln if start[:4] in ln else f"{ln} ({start[:4]})", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{mark(ln, start)}",
                            "start_date": start, "end_date": end, "said": lines[i + 1], "book": link})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        if "said" not in shell:
            return super().read(shell, html, url, out)
        at = re.search(r"in the (.+?Lecture Theatre), .*?(33 Queen Square), London (WC1N 3BG)", shell["said"])
        if at:
            place(out, f"{at[1]}, {at[2]}", "London", _UK)
        out.update(organiser_url=shell["book"] or url)
        self.ABOUT_ON_PAGE = False
        return None


class BSCNExtractor(_MeetingsSite):
    """The teaching course can be booked for the hall or for the screen, on a page each: one event with both prices."""
    SOCIETY, SPECIALTY, ORGANISER = "BSCN", "Neurology", "British Society for Clinical Neurophysiology"
    LISTING_URL = "https://www.bscn.org.uk/events.aspx"
    KNOWN_EVENTS = re.compile(r"(?i)\(Virtual access\)")
    KNOWN = re.compile(r"(?i)bursary of")

    def title_of(self, title: str) -> str:
        return title.replace(" (In-person access)", "")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = super().list_events(html, today)
        for s in out or []:
            if s["start_date"][:4] not in s["title"]:
                s["title"] += f" ({s['start_date'][:4]})"
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().read(shell, html, url, out)
        lines = page_lines(self.part(html, "lblDetails"))
        out["description"] = about(lines, re.compile(r"delighted to announce that the .* will be held"))
        tiers = self.fees(lines, "In person")
        other = next((u for t, u in links(html, url) if "event-details" in u and u != url and re.search(r"(?i)virtual|here", t)), "")
        page = self.get(other) if tiers and other else ""
        if "virtual access" in plain(page).lower():
            more = self.fees(page_lines(self.part(page, "lblDetails")), "Virtual")
            if not more:
                self.unread.append("virtual fees not read")
            tiers += more
            out["event_format"] = "hybrid"
        return whole(tiers, url)

    @staticmethod
    def fees(lines: List[str], how: str) -> List[Dict[str, Any]]:
        got = [m for ln in lines for m in [re.match(rf"\W*((?:BSCN |Non-)[\w ]*?(?:Members?|members?)[\w ]*):\s*{_POUNDS}$", ln)] if m]
        return [tier([how, re.sub(r"s$", "", m[1])], pounds(m[2]), "GBP") for m in got]


class BritishSleepExtractor(SocietyReader):
    """Events calendar; the Royal Society of Medicine's day is on the site from the RSM itself."""
    SOCIETY, SPECIALTY, ORGANISER = "British Sleep Society", "Respiratory Medicine", "British Sleep Society"
    LISTING_URL = "https://www.sleepsociety.org.uk/events/"
    KNOWN_EVENTS = re.compile(r"(?i)royal society of medicine|sleep and ageing|promotional partner|ISDA|ESRS|ISMC|Southampton Sleep")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        for e in ld_events(html):
            title, start, text = plain(e.get("name") or ""), day(e.get("startDate")), plain(event_site._html.unescape(e.get("description") or ""))
            if self.KNOWN_EVENTS.search(f"{title} {text}"):
                self.left_out.append((start, day(e.get("endDate")) or start))
                continue
            title = re.sub(r"^Free webinar: (\w)", lambda m: "Webinar: " + m[1].upper(), title)
            out.append({"title": title if start[:4] in title else f"{title} ({start[:4]})", "booking_url": e.get("url"), "start_date": start, "end_date": day(e.get("endDate")) or start, "free": "free webinar" in text.lower()})
        return out if out or "tribe-events" in html else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        if re.search(r"(?i)\bwebinar\b", shell["title"]):
            out["event_format"] = "online"
        out.update(organiser_url=next((u for _t, u in links(html, url) if "events.teams.microsoft.com" in u), url), description=about(lines, re.compile(r"(?i)^how can care|it.s part of|cookie")))
        return whole([tier(["All delegates"], 0.0, "GBP")], url) if shell["free"] else None


class BSCOSExtractor(SocietyReader):
    """The society's meetings page names the annual meeting with its own site, which gives all three days and the prices (PDF)."""
    SOCIETY, SPECIALTY, ORGANISER = "BSCOS", "Trauma & Orthopaedics", "British Society for Children's Orthopaedic Surgery"
    LISTING_URL = "https://www.bscos.org.uk/public/events-education/bscos-meetings-and-courses"
    NO_PRICES_AT = re.compile(r"jotform\.com|passkey\.com")
    KNOWN = re.compile(r"^\u00a395$|^22 CPD Points$")              # the dinner; points that are "applied for", not given

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        cards, out = re.split(r'(?=<div class="events-list__date")', html)[1:], []
        for card in cards:
            title, when = re.search(r'(?s)events-list__title">(.*?)</h3>', card), re.search(r"(?s)<p>(.*?)</p>", card)
            m = re.match(r"(\d\d)/(\d\d)/(20\d\d)(?: - (\d\d)/(\d\d)/(20\d\d))?", plain(when[1])) if when else None
            link = next((u for t, u in links(card) if t == "View Event"), "")
            if not title or not m or not link:
                continue
            start, end = f"{m[3]}-{m[2]}-{m[1]}", f"{m[6]}-{m[5]}-{m[4]}" if m[4] else f"{m[3]}-{m[2]}-{m[1]}"
            if end < today.isoformat():
                continue
            town = re.search(r'(?s)fa-map-marker-alt"></i>(.*?)</li>', card)
            name = plain(title[1])
            out.append({"title": name if start[:4] in name else f"{name} {start[:4]}", "booking_url": link, "source_url": f"{link}#{start[:4]}", "start_date": start, "end_date": end, "town": plain(town[1]) if town else ""})
            head = re.search(r"BLRS BSCOS 20\d\d.{0,40}?(\d.{4,30}? 20\d\d)", " ".join(page_lines(self.get(link)))) if "blrsbscos" in link else None
            own = days(head[1]) if head else (None, None)
            if own[0] and own[0] <= start and own[1] == end:
                out[-1]["start_date"] = own[0]                   # the meeting's own site counts the symposium day before it
        return out if cards else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        text = " ".join(page_lines(html))
        place(out, "Sheffield City Hall" if "Sheffield City Hall" in text else "", shell["town"], _UK)
        out.update(organiser_name="British Limb Reconstruction Society and " + self.ORGANISER if "BLRS" in shell["title"] else self.ORGANISER,
                   organiser_url=url, description=about(page_lines(html)))
        leaflet = next((u.split("?")[0] for t, u in links(html, url) if t == "Ticket Prices"), "")
        return whole(self.leaflet(" ".join(page_lines(self.get(leaflet))), shell["start_date"]), leaflet) if leaflet else None

    @staticmethod
    def leaflet(text: str, start: str) -> List[Dict[str, Any]]:
        """Three, two or one day, each early, mid and late: nine amounts to a ticket kind, in that order; three for students."""
        text = re.sub(r"\s+", " ", text)
        heads = re.findall(r"EARLY before (\d+ \w{3}) MID before (\d+ \w{3}) LATE after \d+ \w{3}", text)
        kinds = (("Member consultant", "MEMBER CONSULTANTS"), ("Member trainee or AHP", "MEMBER TRAINEES"), ("Non-member consultant", "NON MEMBER CONSULTANTS"),
                 ("Non-member trainee or AHP", "NON MEMBER TRAINEES"), ("Medical student or FY doctor", "MEDICAL STUDENTS"))
        if len(heads) != 3 or len(set(heads)) != 1 or not re.search(r"THREE DAYS ATTENDANCE TWO DAYS ATTENDANCE SINGLE DAY ATTENDANCE", text):
            return []
        until = day_in(heads[0][0], date.fromisoformat(start))
        mid = day_in(heads[0][1], date.fromisoformat(start))
        out = []
        for name, said in kinds:
            m = re.search(rf"(?<!NON ){said}[^\u00a3]*((?:{_POUNDS} ?)+)", text)
            got = [pounds(x) for x in re.findall(_POUNDS, m[1])] if m else []
            size = 3 if said.startswith("MEDICAL") else 9
            if len(got) != size:
                return []
            for n, amount in enumerate(got):
                long = ("3 days", "2 days", "1 day")[n // (size // 3)]
                step = "" if size == 3 else ("Early", f"Before {mid.day} {mid:%B}", "Late")[n % 3]
                early = step == "Early"
                out.append(tier([name, long, step], amount, "GBP", early, date.fromordinal(until.toordinal() - 1).isoformat() if early else None))
        extra = re.search(rf"{_POUNDS} For delegates attending this symposium only", text)
        return out + ([tier(["Research symposium only (10 March)"], pounds(extra[1]), "GBP")] if extra and start.endswith("-03-10") else [])


class BSDSExtractor(SocietyReader):
    """Forthcoming meetings: title, day, a line about it. Tickets are sold on eventsforce, which shuts automated readers out."""
    SOCIETY, SPECIALTY, ORGANISER = "BSDS", "Dermatology", "British Society for Dermatological Surgery"
    LISTING_URL = "https://bsds.org.uk/events/"
    NO_PRICES_AT = re.compile(r"eventsforce\.net")
    KNOWN_EVENTS = re.compile(r"(?i)annual dinner")
    OLDER_PAGES = re.compile(r"bsds\.org\.uk/events/page/")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        part = re.search(r'(?s)id="futureevents"(.*?)(?:>\s*Event archive\s*<|\Z)', html)
        if not part:
            return None
        out = []
        for card in re.split(r'(?=<h2 class="entry-title">)', part[1])[1:]:
            link = next(iter(links(card, self.LISTING_URL)), ("", ""))
            m = re.search(r"\b(\d\d)/(\d\d)/(20\d\d)\b", plain(card))
            if not link[0] or not m or self.KNOWN_EVENTS.search(link[0]):
                continue
            start = f"{m[3]}-{m[2]}-{m[1]}"
            run = re.search(r"(\d+)\w* ([A-Z][a-z]+) \u2013 (\d+)\w* ([A-Z][a-z]+ 20\d\d)", link[0])
            end = span(f"{run[3]} {run[4]}")[0] if run else start
            title = re.sub(r"\s*\u2013 \d+(?:st|nd|rd|th) [A-Z][a-z]+ .*$|\s*,? \d+(?:st|nd|rd|th) [A-Z][a-z]+ 20\d\d.*$", "", link[0])
            out.append({"title": f"BSDS {title} ({start[:4]})", "booking_url": link[1], "start_date": start, "end_date": end or start})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines, text = page_lines(html), " ".join(page_lines(html))
        at = re.search(r" at (?:the )?([A-Z][\w /]+?), (University of Bristol), (Bristol)", text)
        if re.search(r"Location: (?:Zoom|Microsoft Teams|Virtual)", text):
            out["event_format"] = "online"
        elif at:
            place(out, f"{at[1]}, {at[2]}", at[3], _UK)
        out.update(organiser_name=self.ORGANISER, organiser_url=next((u for _t, u in links(html, url) if "eventsforce.net" in u), url),
                   description=about(lines[1:], re.compile(r"(?i)pleased to announce|cookies|to register|course fees")))
        if "course is at full capacity" in text:
            out["is_sold_out"] = True
            event_site.give_evidence(out, url, "own_page", next(ln for ln in lines if "at full capacity" in ln))
        both = re.search(rf"complimentary to BSDS members and {_POUNDS} for non-members", text)
        if both:
            return whole([tier(["BSDS member"], 0.0, "GBP"), tier(["Non-member"], pounds(both[1]), "GBP")], url)
        got = [m for ln in between(lines, r"^Course Fees", r"^What is NTN") for m in [re.match(rf"(.+?) \u2013 {_POUNDS}(?: \(.*\))?$", ln)] if m]
        return whole([tier([m[1]], pounds(m[2]), "GBP") for m in got], url)


class BSMDExtractor(SocietyReader):
    """One page of events: day, place, button, title, a line about it. The BAD annual meeting is on the site from the BAD itself."""
    SOCIETY, SPECIALTY, ORGANISER = "BSMD", "Dermatology", "British Society for Medical Dermatology"
    LISTING_URL = "https://www.bsmd.org.uk/events-courses"
    ABOUT_ON_PAGE = False
    KNOWN_EVENTS = re.compile(r"(?i)BAD Annual Meeting|evening lecture|SCE revision")
    KNOWN = re.compile(r"^BAD, Willan House")
    NO_PRICES_AT = re.compile(r"tickettailor\.com|eventsforce\.net")            # both turn readers away

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        for i, ln in enumerate(lines[:-4]):
            when = re.sub(r"^(\d+)-(\d+)th ", r"\1 - \2 ", ln)
            start, end = days(when) if len(ln) < 40 else (None, None)
            if not start or not re.match(r"(?i)book now|coming soon|more info", lines[i + 2]):
                continue
            title = lines[i + 3]
            out.append({"title": f"{title} {start[:4]}" if start[:4] not in title else title, "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{mark(title, start)}", "start_date": start,
                        "end_date": end, "at": lines[i + 1], "about": lines[i + 4], "n": sum(1 for x in lines[:i + 3] if x.strip().lower() == "book now")})
        books = [u for t, u in links(html, self.LISTING_URL) if t.strip().lower() == "book now"]
        for s in out:
            s["book"] = books[s["n"] - 1] if s["n"] and s["n"] <= len(books) and lines[lines.index(s["at"]) + 1].strip().lower() == "book now" else ""
        return out or ([] if "Events and Courses" in lines else None)

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        name, _, town = shell["at"].rpartition(", ")
        place(out, name, town, _UK)
        out.update(organiser_name=self.ORGANISER, organiser_url=shell["book"] or url, description=shell["about"] if len(shell["about"]) > 60 else "")
        return None


class BSCMRExtractor(SocietyReader):
    """Upcoming Events, above "Past Events"; webinars for members only are left out. The tickets stand on the event page; a member's ticket says so in its name."""
    SOCIETY, SPECIALTY, ORGANISER = "BSCMR", "Cardiology", "British Society of Cardiovascular Magnetic Resonance"
    LISTING_URL = "https://bscmr.org/events/"
    OLDER_PAGES = re.compile(r"bscmr\.org/(?:events/)?page/")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        part = re.search(r"(?s)>\s*Upcoming Events\s*<(.*?)>\s*Past Events\s*<", html)
        if not part:
            return None
        out = []
        for card in re.split(r'(?=<span class="tribe-event-date-start">)', part[1])[1:]:
            got = [days(with_year(re.sub(r"(?<=[a-z]),|@.*$", "", plain(x)), today).replace(",", ""))[0] for x in re.findall(r'(?s)tribe-event-date-(?:start|end)">(.*?)</span>', card)]
            link = next(((t, u) for t, u in links(card) if "/event/" in u and t and t.lower() != "read more"), ("", ""))
            if not got or not got[0] or not link[0]:
                self.unread.append(f"{link[0] or plain(card)[:60]}: day not read")
                continue
            if re.search(r"exclusively for BSCMR members", plain(self.get(link[1]))):
                self.left_out.append((got[0], got[-1] or got[0]))
                continue
            title = re.sub(r" \u2013 (London|\w+) \d+\w* \u2013 \d+\w* [A-Z][a-z]+$", "", link[0])
            out.append({"title": title if got[0][:4] in title else f"{title} ({got[0][:4]})", "booking_url": link[1], "start_date": got[0], "end_date": got[-1] or got[0]})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        if re.search(r"(?i)\bwebinar\b", shell["title"]):
            out["event_format"] = "online"
        else:
            at = next((m for ln in lines for m in [re.search(r"taking place at (?:the )?(.+?), (Imperial College London)\b", ln)] if m), None)
            if at:
                place(out, f"{at[1]}, {at[2]}", "London", _UK)
        out.update(organiser_name=self.ORGANISER, organiser_url=url, description=about(lines[1:], re.compile(r"(?i)(?:delighted|pleased) to announce|login|log in|cookie|member")))
        tiers = []
        for box in re.split(r'(?=<div id="tribe-block-tickets-item-\d+")', html)[1:]:
            name, cost = re.search(r'(?s)tickets-item-content-title"[^>]*>(.*?)</div>', box), re.search(r'data-ticket-price="([\d.]+)"', box)
            if not name or not cost:
                return None
            words = [w for w in re.split(r"\s+\u2013\s+|\s+-\s+", re.sub(rf"\s*{shell['start_date'][:4]}$", "", plain(name[1]))) if w]
            m = re.match(r"(Non-Member|Member) (.+)", words[0])
            words = [m[1], m[2], *words[1:]] if m else words
            tiers.append(tier(words, float(cost[1]), "GBP"))
        return whole(tiers, url)
