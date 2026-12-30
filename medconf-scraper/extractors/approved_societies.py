"""Masterlist v2, societies whose site terms restrict reuse; the owner decided on 2026-12-29 to list them. robots.txt is followed as
everywhere, and a page that asks for a human check is never read."""
import re
from datetime import date
from html import escape
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin

from .event_site import FeeRead, page_lines, plain, tier
from .europe_congresses import CongressReader, amount, line_table
from .main_list_1 import links
from .main_list_3 import about, days
from .society_reader import SocietyReader, day_in, whole
from .world_societies import mark, place
from .world_societies_2 import after

Head = Tuple[str, bool, Optional[str]]


def heads(lines: List[str], start: date, n: int) -> List[Head]:
    """The price columns of a table printed cell by cell, a name and its days each: "EARLY RATE" / "UNTIL 10 March 2027"."""
    out = []
    for i in range(0, 2 * n, 2):
        name = re.sub(r"(?i)\s+(?:rate|fee(?: until| from)?)$", "", lines[i]).capitalize().replace("onsite", "on site")
        early = not i and bool(re.match(r"(?i)early|opening", name)) or bool(re.match(r"(?i)early", name))
        last = day_in(lines[i + 1], start) if early else None
        out.append((name, early, last.isoformat() if last else None))
    return out


def block(lines: List[str], first: str, last: str) -> List[str]:
    """The lines after the one that is `first`, up to the one that starts with `last`; nothing when either is missing."""
    a = after(lines, first)
    b = next((i for i in range(a, len(lines)) if lines[i].startswith(last)), None) if a else None
    return [ln.strip(" *") for ln in lines[a:b]] if b else []


class KenesCongress(CongressReader):
    """One congress on a site of the organiser Kenes: its fees printed cell by cell, three booking periods."""
    KNOWN = re.compile(r"(?i)handling fee|abstract submission deadline")
    CATEGORY = ("", "", "")                       # the line above the headings, the line above the first ticket, the line after the last

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        lines = page_lines(html)
        a, rows = after(lines, self.CATEGORY[0]), block(lines, self.CATEGORY[1], self.CATEGORY[2])
        return line_table(rows, heads(lines[a:], start, 3)) if a and rows else []


class ESPGHANExtractor(KenesCongress):
    SOCIETY, SPECIALTY, ORGANISER = "ESPGHAN", "Paediatrics", "European Society for Paediatric Gastroenterology, Hepatology and Nutrition"
    LISTING_URL = "https://espghancongress.org/"
    TITLE, VENUE = "ESPGHAN Annual Meeting {year}", LISTING_URL + "general-information/"

    def hall(self, lines: List[str]) -> Tuple[str, str]:
        named = [next((ln.partition(": ")[2] for ln in lines if ln.startswith(first)), "") for first in ("Venue Name: ", "Full address: ")]
        return named[0], named[1]

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        for ln in page_lines(html):
            m = re.fullmatch(r"ESPGHAN (20\d\d) \| (.+ \1) \| ([A-Z][\w ]+), ([A-Z][\w ]+)", ln)
            if m and days(m[2])[0]:
                return (*days(m[2]), m[3], m[4])
        return None, None, "", ""


class ESTSExtractor(KenesCongress):
    SOCIETY, SPECIALTY, ORGANISER = "ESTS", "Cardiothoracic Surgery", "European Society of Thoracic Surgeons"
    LISTING_URL = "https://estsmeeting.com/"
    TITLE, FEES, VENUE = "ESTS Annual Meeting {year}", LISTING_URL + "register/", LISTING_URL + "general-information/"
    CATEGORY = ("Registration Category", "ONSITE RATE", "* Country Income")

    def hall(self, lines: List[str]) -> Tuple[str, str]:
        i = after(lines, "Venue")
        while i and not re.search(r"(?i)cent(?:er|re)|hall|hotel", lines[i]) and not re.search(r"\d", lines[i]):
            i += 1
        return (lines[i], ", ".join(lines[i + 1:i + 3])) if i else ("", "")

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        lines = page_lines(html)
        i = after(lines, "Meeting dates")
        at = next((m for ln in lines for m in [re.search(r"\d\w\w Meeting of the European Society of Thoracic Surgeons in ([A-Z]\w+), ([A-Z]\w+)", ln)] if m), None)
        return (*days(lines[i]), at[1], at[2]) if i and at else (None, None, "", "")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        lines = page_lines(html)
        a, rows = after(lines, self.CATEGORY[0]), block(lines, self.CATEGORY[1], self.CATEGORY[2])
        return line_table(rows[1:], heads(lines[a:], start, 3)) if a and rows else []                    # the first line is the last heading's days


class IFSOECExtractor(KenesCongress):
    """Held together with the obesity society's congress, which has its own site and its own prices."""
    SOCIETY, SPECIALTY, ORGANISER = "IFSO-EC", "General Surgery", "International Federation for the Surgery and Other Therapies for Obesity, European Chapter"
    LISTING_URL = "https://ifso-ec2027.com/"
    TITLE, FEES, VENUE = "IFSO-EC Congress {year}", LISTING_URL + "registration/", LISTING_URL + "general-information/"
    KNOWN = re.compile(r"(?i)handling fee|abstract submission|^deadline|pre-congress|adipositas|integrated obesity management|bariatric|fellow of the european board")

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        lines = page_lines(html)
        start, end = next((days(lines[i + 1]) for i, ln in enumerate(lines[:-1]) if ln.startswith("Congress Dates")), (None, None))
        at = next((m for ln in page_lines(self.get(self.VENUE)) for m in [re.search(rf"attending IFSO EC {str(start)[:4]} in ([A-Z]\w+), ([A-Z]\w+)", ln)] if m), None)
        return (start, end, at[1], at[2]) if at else (None, None, "", "")

    def hall(self, lines: List[str]) -> Tuple[str, str]:
        i = after(lines, "Meeting Venue")
        return (lines[i], ", ".join(lines[i + 2:i + 5])) if i else ("", "")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        lines = page_lines(html)
        a, rows = after(lines, "CATEGORY"), block(lines, "LATE / ONSITE RATE", "Pre-Congress Course")
        return line_table(rows[1:], heads(lines[a:], start, 3)) if a and rows else []


# ---- ASBrS -------------------------------------------------------------------------------------------------------------------
class ASBrSExtractor(SocietyReader):
    """The page of meetings names three years; the next one has pages of its own. Pre-meeting courses are bought on top of it, and
    the fellows' summit takes the society's own fellows."""
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "ASBrS", "Breast Surgery", "American Society of Breast Surgeons", "USD"
    ROOT = "https://www.breastsurgeons.org"
    LISTING_URL = ROOT + "/meeting/"
    WEBINARS = ROOT + "/education/webinars/"
    KNOWN = re.compile(r"(?i)guest|premeeting|single-port|axillary|lymphatic|workshop|lecture|\$[\d,]+$")
    KNOWN_EVENTS = re.compile(r"(?i)fellows? summit|skills summit|exhibitor|premeeting")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        for i, ln in enumerate(lines[:-3]):
            m, (start, end) = re.fullmatch(r"ASBrS (20\d\d)", ln), days(lines[i + 1])
            town = re.fullmatch(r"([A-Z][\w. ]+), [A-Z][\w ]+", lines[i + 3])
            if m and start and start[:4] == m[1] and town:
                own = f"{self.LISTING_URL}{m[1]}/"
                page = own if f'/meeting/{m[1]}' in html else self.LISTING_URL
                out.append({"title": f"ASBrS Annual Meeting {m[1]}", "booking_url": page, "source_url": f"{self.LISTING_URL}#{m[1]}", "start_date": start,
                            "end_date": end, "venue": lines[i + 2], "city": town[1], "own": page == own})
        return out + self.webinars(today) if out else None

    def webinars(self, today: date) -> List[Dict[str, Any]]:
        lines, out = page_lines(self.get(self.WEBINARS)), []
        a = after(lines, "Upcoming Activities")
        if not a:
            self.unread.append(self.WEBINARS)
            return []
        b = after(lines, "Recent Activities") or len(lines)
        for name, ln in zip(lines[a:b], lines[a + 1:b]):
            start, _ = days(re.sub(r", \d+:\d\d [AP]M ET$", "", ln))
            if start and re.search(r"[AP]M ET$", ln):
                out.append({"title": name, "booking_url": self.WEBINARS, "source_url": f"{self.WEBINARS}#{start}", "start_date": start, "end_date": start, "webinar": True})
        return out

    @staticmethod
    def event_type(title: str) -> str:
        return "conference" if title.startswith("ASBrS Annual Meeting") else "workshop"

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        if shell.get("webinar"):
            out["event_format"], out["description"] = "online", f"{shell['title']}: a live online session of the {self.ORGANISER}."
            return None
        year = shell["start_date"][:4]
        place(out, shell["venue"], shell["city"], "United States")
        out["_location_authoritative"] = True
        if not shell["own"]:
            out["description"] = f"The {year} annual meeting of the {self.ORGANISER}, in {shell['city']}."
            self.KNOWN = re.compile(".")
            return None
        lines = page_lines(html)
        out["description"] = next((ln for ln in lines if ln.startswith("The ASBrS Annual Meeting is")), "")
        at = next((ln for ln in lines if ln.startswith("Venue: ") and " | " in ln), "")
        out["venue_address"] = at.partition(" | ")[2]
        fees = f"{self.LISTING_URL}{year}/fees"
        lines, start = page_lines(self.get(fees)), date.fromisoformat(shell["start_date"])
        if not any(ln.startswith("General Session: ") and ln.endswith(year) for ln in lines):
            return None
        rows = block(lines, "On Site", "Note: Industry")
        a, out["organiser_url"] = after(lines, "Early Rate"), fees
        early = day_in(lines[a], start) if a else None
        if not early or not rows:
            return None
        text = "\n".join(rows).replace("Member:\n", "Member, ").split("\n")
        return whole(line_table(text, [("Early", True, early.isoformat()), ("Regular", False, None), ("On site", False, None)], "USD"), fees)


# ---- SIR ---------------------------------------------------------------------------------------------------------------------
class SIRExtractor(SocietyReader):
    """Its event list. The monthly Industry Insights webinars are the sponsors'. The annual meeting's own site, sirmeeting.org, turns
    readers away, so its prices are not known."""
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "SIR", "Interventional Radiology", "Society of Interventional Radiology", "USD"
    LISTING_URL = "https://www.sirweb.org/education/events/"
    FORBIDDEN_HOSTS = ("sirmeeting.org",)
    KNOWN = re.compile(r"(?i)\(1YR\)|\(PGY|\(MS1\)|EXH_MBR|membership|on-demand|team|\bmember\b.*\$|^\$[\d,]+$|\((?:STD|VIRTUAL|MBR)")
    KNOWN_EVENTS = re.compile(r"(?i)industry insights|on-demand|JVIR")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        for url, card in re.findall(r'(?is)<a href="([^"]+)" class="horizontal-card js-card">(.*?)</a\s*>', html):
            def cell(name: str) -> str:
                m = re.search(rf'(?is)class="[^"]*\b{name}\b[^"]*"[^>]*>(.*?)</(?:div|span|h3)>', card)
                return plain(m[1]) if m else ""
            title, (start, end) = cell("js-title"), days(cell("js-timestamp"))
            if start and end >= today.isoformat() and int(start[:4]) <= today.year + 4 and not self.KNOWN_EVENTS.search(title):
                out.append({"title": title if title.startswith("SIR ") else f"SIR {title}", "booking_url": urljoin(self.LISTING_URL, url), "start_date": start, "end_date": end,
                            "at": cell("js-location"), "price": cell("js-price"), "about": cell("js-text"), "online": cell("js-content-type") == "Virtual"})
        return out or None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"], lines = self.ORGANISER, url, page_lines(html)
        said = lines[after(lines, "About")] if after(lines, "About") else ""
        out["description"] = said if len(said) > 60 else shell["about"] or f"A meeting of the {self.ORGANISER}."
        if shell["online"]:
            out["event_format"] = "online"
        else:                                                    # "Los Angeles Convention Center, CA" / "Emory Conference Center Hotel, Atlanta, GA"
            parts = shell["at"].split(", ")
            town = parts[1] if len(parts) == 3 or len(parts[-1]) > 2 else re.sub(r" (?:Convention|Conference) Center.*", "", parts[0])
            place(out, parts[0], town, "United States")
            out["_location_authoritative"] = True
        found = self.rates(lines, date.fromisoformat(shell["start_date"]))
        if found:
            return whole(found)
        full = amount(shell["price"], "USD")
        return whole([tier(["Registration"], full, "USD")]) if full else None

    def rates(self, lines: List[str], start: date) -> List[Dict[str, Any]]:
        """The in-person table (early bird / standard) and the online one below it. Team packages are bought by a practice."""
        a, b = after(lines, "In person registration"), after(lines, "Virtual registration") or next((i for i, ln in enumerate(lines) if ln.startswith("Virtual registration")), 0)
        if not a or not lines[a].startswith("Early bird"):
            return []
        last = day_in(lines[a + 1], start)
        stop = next((i for i in range(a, len(lines)) if lines[i].startswith(("Physician + practice", "Team package"))), a)
        out = line_table([ln.strip("*") for ln in lines[a + 4:stop]], [("Early bird", True, last.isoformat() if last else None), ("Standard", False, None)], "USD")
        c = after(lines[b:], "Rates") if b else 0
        for name, price in zip(lines[b + c::2], lines[b + c + 1::2]) if c else []:
            p = amount(price, "USD")
            if p is None:
                break
            out.append(tier([name, "Virtual"], p, "USD"))
        return out


# ---- NASS --------------------------------------------------------------------------------------------------------------------
class NASSExtractor(CongressReader):
    """The registration page keeps last year's prices until the next meeting's are out: its deadline names the year."""
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "NASS", "Spinal Surgery", "North American Spine Society", "USD"
    LISTING_URL = "https://www.spine.org/AM"
    TITLE = "NASS Annual Meeting {year}"
    KNOWN_EVENTS = re.compile(r"(?i)anytime|coding update|course|exhibit")
    COURSES = "https://www.spine.org/Education/Courses-Conferences"

    def more_events(self, html: str, today: date) -> List[Dict[str, Any]]:
        """The society's other meetings, from its page of courses and conferences: name, days, town."""
        lines, out = page_lines(self.get(self.COURSES)), {}
        for i, ln in enumerate(lines[:-2]):
            m, (start, end) = re.fullmatch(r"(20\d\d) (.{8,90})", ln), days(lines[i + 1])
            at = re.fullmatch(r"([A-Z][\w .]+?) ?, ([A-Z]{2})", lines[i + 2])
            if m and at and start and start >= today.isoformat() and "Annual Meeting" not in ln:
                out[ln] = {"title": f"NASS {m[2]} {m[1]}", "booking_url": self.COURSES, "source_url": f"{self.COURSES}#{start}", "start_date": start, "end_date": end,
                           "city": at[1], "country": "United States"}
        if not lines:
            self.unread.append(self.COURSES)
        return list(out.values())

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["description"] = f"{shell['title']}: a course of the {self.ORGANISER}."
        return None

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        lines = page_lines(html)
        i = next((i for i, ln in enumerate(lines[:-3]) if re.fullmatch(r"NASS \d+\w\w Annual Meeting", ln)), None)
        return (*days(lines[i + 1]), lines[i + 2].split(", ")[0], "United States") if i is not None else (None, None, "", "")

    def words(self, lines: List[str]) -> str:
        return next((ln for ln in lines if ln.startswith("Save the date and plan")), "").partition("Save the date and plan your schedule now for ")[2]

    def congress(self, shell: Dict[str, Any], html: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        out["description"] = self.words(lines)
        i = next((i for i, ln in enumerate(lines[:-3]) if re.fullmatch(r"NASS \d+\w\w Annual Meeting", ln)), 0)
        out["venue_name"] = lines[i + 3] if re.search(r"(?i)cent(?:er|re)|hotel|hall", lines[i + 3]) else ""
        return None
