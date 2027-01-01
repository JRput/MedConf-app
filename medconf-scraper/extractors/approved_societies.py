"""Masterlist v2, societies whose site terms restrict reuse; the owner decided on 2026-12-29 to list them. robots.txt is followed as
everywhere, and a page that asks for a human check is never read."""
import re
from datetime import date, timedelta
from html import escape
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin

from .event_site import FeeRead, give_evidence, page_lines, plain, tier
from .europe_congresses import CongressReader, amount, line_table
from .main_list_1 import links
from .main_list_3 import about, days
from .society_reader import SocietyReader, day_in, whole, see_also
from .world_societies import DrawnReader, mark, place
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

    def words(self, lines: List[str]) -> str:
        return next((ln for ln in lines if " we invite you to the " in ln), "")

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
    NO_PRICES_AT = re.compile(r"sirmeeting\.org|opens soon")  # asks for a human check
    LISTING_URL = "https://www.sirweb.org/education/events/"
    FORBIDDEN_HOSTS = ("sirmeeting.org",)
    KNOWN = re.compile(r"(?i)\(1YR\)|\(PGY|\(MS1\)|EXH_MBR|membership|on-demand|team|\bmember\b.*\$|^\$[\d,]+$|\((?:STD|VIRTUAL|MBR)")
    KNOWN_EVENTS = re.compile(r"(?i)industry insights|industry-sponsored|on-demand|JVIR")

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

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """The course list names every NASS meeting; Spine Across the Sea keeps its deadline on a page of its own."""
        if "Across the Sea" not in str(event.get("conference_name")):
            return html
        if url.rstrip("/").endswith("/sats"):
            return html
        return see_also(f"<h1>{event.get('conference_name')}</h1>", "https://www.spine.org/sats") if "Courses-Conferences" in url else ""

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


# ---- CIRSE -------------------------------------------------------------------------------------------------------------------
class CIRSEExtractor(SocietyReader):
    """Its calendar of events also lists other societies' meetings: those are left out unless they are in the UK or Ireland. Each
    congress has a site of its own, laid out alike: a registration, a venue and a submission page."""
    SOCIETY, SPECIALTY, ORGANISER = "CIRSE", "Interventional Radiology", "Cardiovascular and Interventional Radiological Society of Europe"
    LISTING_URL = "https://www.cirse.org/onsite/event-calendar/"
    ICCIR = "https://www.cirse.org/onsite/iccir/"
    # home -> (short name, fees, venue, where cases or abstracts are sent in)
    SITES = {"cirsecongress.cirse.org": ("https://cirsecongress.cirse.org/", "attend/registration/", "attend/venue-and-transportation/"),
             "www.ecio.org": ("https://www.ecio.org/", "attend/registration/", "attend/venue-and-transportation-palma/"),
             "www.etconference.org": ("https://www.etconference.org/", "attend/registration-2/", "attend/venue-and-transportation-berlin/"),
             "www.ecipconference.org": ("https://www.ecipconference.org/", "attend/registration/", "attend/venue-and-transportation-estoril/")}
    KNOWN = re.compile(r"(?i)all-access|cirse member\W*$|membership|insurance|travel support|guidelines for|open for abstract|abstract submission|case submission|submit abstract")
    KNOWN_EVENTS = re.compile(r"(?i)winter school|all-access|past|IDEAS|promo|webinar|become a|esir course|satellite|host|abstract submission for|"
                              r"\bIROS\b|IICIR|\bASVA\b|APSCVIR|Asia Pacific|\bIGET\b|JSIR|Gulf Aorta|PAIRS|WIRES|Val d.Is|MRI Symposium|Endovascular Forum|\bBSIR\b")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        for row in re.findall(r"(?is)<article\b.*?</article>", html):
            when, name = re.search(r'(?is)mec-sl-calendar"></i>(.*?)</div>', row), re.search(r'(?is)mec-event-title"><a[^>]*?href="([^"]*)"[^>]*>(.*?)</a>', row)
            at = re.search(r'(?is)mec-sl-map-marker"></i>(.*?)</div>', row)
            if not when or not name:
                continue
            title, where, found = plain(name[2]), plain(at[1]) if at else "", re.findall(r"([A-Z][a-z]{2}) (\d\d) (20\d\d)", plain(when[1]))
            (start, _), (end, _) = days("{1} {0} {2}".format(*found[0])) if found else (None, None), days("{1} {0} {2}".format(*found[-1])) if found else (None, None)
            host = name[1].split("/")[2] if name[1].startswith("http") else ""
            own = host == "www.cirse.org" or host in self.SITES
            home = bool(re.search(r"(?i), (?:UK|Great Britain|United Kingdom|Ireland)$", where))
            if not start or not (own or home):
                if start:
                    self.left_out.append((start, end))
                continue
            short = re.search(r"\u2013 ([A-Z]{2,6}) 20\d\d$", title)
            title = re.sub(r"^ESIR course \u2013 ", "", title)
            if host in self.SITES or name[1] == self.ICCIR:
                page = self.SITES[host][0] if host in self.SITES else self.ICCIR
                title = title if start[:4] in title else f"{title} {start[:4]}"
            else:
                page = name[1]
                title = f"ESIR course: {title}" if own else title
            out.append({"title": title, "booking_url": page, "source_url": f"{page}#{start[:4]}" if page != name[1] or short else page, "start_date": start,
                        "end_date": end, "at": where, "site": host if host in self.SITES else "iccir" if page == self.ICCIR else "", "own": own})
        return out or None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        town, _, country = shell["at"].rpartition(", ")
        town = re.sub(r" near .+$", "", town)
        place(out, city="" if town == "Kent" else town, country={"UK": "United Kingdom", "Great Britain": "United Kingdom"}.get(country, country))
        out["_location_authoritative"] = True
        start = date.fromisoformat(shell["start_date"])
        if not shell["own"]:
            out["organiser_name"] = None
            return None
        if shell["site"]:
            fees = (self.SITES[shell["site"]][0] + self.SITES[shell["site"]][1]) if shell["site"] in self.SITES else self.ICCIR + "registration/"
            hall = (self.SITES[shell["site"]][0] + self.SITES[shell["site"]][2]) if shell["site"] in self.SITES else self.ICCIR + "venue-and-transportation/"
            out["organiser_url"] = fees
            self.hall(page_lines(self.get(hall)), out, start)
            # their front pages open with "Read the welcome address" and "Submit your abstract", not with what the meeting is
            if "Paediatric Radiology" in shell["title"]:
                out["specialty"] = "Radiology"
            out["description"] = next((ln for ln in page_lines(html) if ln.startswith("For the first time")), "") or f"{shell['title']}, in {town}: a meeting of the {self.ORGANISER}."
            page = page_lines(self.get(fees))
            return whole(self.fees(page, start), fees)
        lines = page_lines(html)
        named = after(lines, "Programme | Chairpersons | Faculty | Venue | Registration | Accommodation") or next(
            (i + 1 for i, ln in enumerate(lines) if ln.startswith("Programme | ")), 0)
        out["description"] = next((ln for ln in lines[named:named + 8] if len(ln) > 100), "") if named else ""
        self.hall(lines, out, start)
        return whole(self.fees(lines, start))

    @staticmethod
    def hall(lines: List[str], out: Dict[str, Any], start: date) -> None:
        """"Venue", the hall, its street and its town on a line each."""
        at = [i for i, ln in enumerate(lines[:-3]) if ln.strip(" :") == "Venue" and re.search(r"\d", " ".join(lines[i + 2:i + 5])) and len(lines[i + 1]) < 110]
        if at:
            i = at[-1]
            stop = next((j for j in range(i + 2, min(i + 6, len(lines))) if len(lines[j]) > 70 or lines[j] in ("Registration", "Transportation", "Accommodation", "Application")), i + 4)
            out["venue_name"], out["venue_address"] = lines[i + 1], ", ".join(lines[i + 2:stop])

    @staticmethod
    def fees(lines: List[str], start: date) -> List[Dict[str, Any]]:
        """Two tables, members' and everybody's: the booking periods, then a ticket's name and a price for each period. The one for
        holders of the All-Access Pass comes after them and is not a ticket anybody can buy."""
        out: List[Dict[str, Any]] = []
        heads_: List[Head] = []
        i, open_ = 0, False
        while i < len(lines):
            m = re.fullmatch(r"(?i)(opening|early|regular|onsite) fee(?: until| from)?", lines[i])
            if re.search(r"(?i)^AAP holder|all-access pass 20|^these fees include|^registration fees include", lines[i]) and out:
                break
            if m:
                if not open_:
                    heads_, open_ = [], True
                last = day_in(lines[i + 1], start) if i + 1 < len(lines) else None
                early = m[1].lower() in ("opening", "early")
                heads_.append((m[1].capitalize().replace("Onsite", "On site"), early, last.isoformat() if early and last else None))
                i += 2
                continue
            if heads_:
                open_ = False
                n = 1
                while n < 4 and i + n < len(lines) and amount(lines[i + n], "EUR") is None:
                    n += 1                                       # a name set over several lines: "Course registration", "(CIRSE Member*)", "- team**"
                prices = [amount(ln, "EUR") for ln in lines[i + n:i + n + len(heads_)]]
                following = lines[i + n + len(heads_)] if i + n + len(heads_) < len(lines) else ""
                if amount(lines[i], "EUR") is None and len(prices) == len(heads_) and None not in prices and amount(following, "EUR") is None \
                        and not any(re.search(r"(?i)membership|accompanied by|become", ln) or len(ln) > 60 for ln in lines[i:i + n]):
                    name = re.sub(r"\*+", "", " ".join(lines[i:i + n]))
                    name = re.sub(r"\s*[\u2013-] ?team\b", ", team of two", re.sub(r"\s+([,)])", r"\1", name)).strip()
                    out += [tier([name, h[0]], p, "EUR", h[1], h[2]) for h, p in zip(heads_, prices)]
                    i += n + len(heads_)
                    continue
            i += 1
        return out

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """The menus of every page name the deadlines of all five congresses."""
        lines, name = page_lines(html), str(event.get("conference_name") or "")
        if "ESIR course" in name:
            return ""
        a = max((i for i, ln in enumerate(lines) if re.fullmatch(r"(?i)(?:abstract|case) submission", ln)), default=0)
        told = [ln for ln in lines[a:a + 6] if re.search(r"(?i)submi", ln)] if a and "submission" in url else []
        sent = "".join(f'<a href="{u}">{escape(t)}</a>' for t, u in links(html, url) if re.search(r"/submit/abstract-submission|/iccir/case-submission", u) and
                       u.split("/")[2] == url.split("/")[2] and ("iccir" in u) == ("/iccir/" in url))
        return f"<title>{escape(name)}</title>" + "".join(f"<p>{escape(ln)}</p>" for ln in told) + sent


# ---- ESRA --------------------------------------------------------------------------------------------------------------------
class ESRAExtractor(SocietyReader):
    """The page of its meetings: a card each. The annual congress has a site of its own, linked when it opens. "SOLD OUT" may stand
    behind a price: the price is still what a place costs."""
    SOCIETY, SPECIALTY, ORGANISER = "ESRA", "Anaesthetics", "European Society of Regional Anaesthesia and Pain Therapy"
    LISTING_URL = "https://esraeurope.org/meetings/?meeting_type=esra-events"
    KNOWN = re.compile(r"(?i)handling fee|administration fee|combined cadws|combined cad |sold out")
    KNOWN_EVENTS = re.compile(r"(?i)world day|examination|diploma|affiliated|webinar|glasgow, scotland")   # Glasgow: RA-UK's own list has it

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, year = [], ""
        for m in re.finditer(r'(?is)>\s*(20\d\d)\s*<|<div class="meeting-card">(.*?)<div class="meeting-location">(.*?)</div>', html):
            if m[1]:
                year = m[1]
                continue
            title, link = re.search(r'(?is)class="meeting-title">(.*?)</div>', m[2]), re.search(r'<a href="([^"]+)"', m[2])
            day, month = (re.search(rf'(?is)class="{c}">(.*?)</div>', m[2]) for c in ("day", "month"))
            if not (title and day and month and year):
                continue
            start, end = days(f"{plain(day[1])} {plain(month[1])} {year}")
            if not start or self.KNOWN_EVENTS.search(plain(title[1])):
                self.left_out.append((start or "", end or ""))
                continue
            page = link[1] if link else self.LISTING_URL
            out.append({"title": plain(title[1]) + ("" if link else f" {year}"), "booking_url": page, "start_date": start, "end_date": end, "at": plain(m[3]),
                        **({} if link else {"source_url": f"{self.LISTING_URL}#{mark(plain(title[1]), start)}"}), "own": bool(link)})
        return out or None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        town, _, country = shell["at"].rpartition(", ")
        place(out, city=town, country=country)
        out["_location_authoritative"] = True
        if not shell["own"]:
            out["description"] = f"The {shell['title']}, in {town}: the yearly congress of the {self.ORGANISER}."
            return None
        lines = page_lines(html)
        i = next((i for i, ln in enumerate(lines) if re.fullmatch(r"(?i)(?:workshop |conference |course )?venue", ln.strip(" :")) and i + 1 < len(lines) and len(lines[i + 1]) < 90), None)
        if i is not None:
            i += 1 if not lines[i + 1].endswith(":") else 2
            out["venue_name"] = lines[i].strip(" *")
        out["description"] = next((ln for ln in lines if len(ln) > 100 and re.match(r"(?:This is a|In the |ESRA|Over )", ln)), "")
        found = self.fees(lines)
        if found and all(re.search(r"SOLD OUT\s*$", ln) for ln in lines if re.search(r"(?i)\d ?Euros?\b(?!.*fee)|\u20ac ?\d", ln) and re.search(r"(?i)member|trainee", ln)):
            out["is_sold_out"] = True
            give_evidence(out, url, "own_page", next(ln for ln in lines if ln.endswith("SOLD OUT")))
        return whole(found)

    @staticmethod
    def fees(lines: List[str]) -> List[Dict[str, Any]]:
        out, group = [], ""
        for ln in lines:
            if re.match(r"(?i)eastern european and other eligible", ln):
                group = "Eastern European and other eligible countries"
            elif re.match(r"(?i)(?:standard|all other|other european|participants from (?:all )?other)", ln) and len(ln) < 80:
                group = "Other countries"
            m = re.fullmatch(r"(.*?(?:Member|Trainee|\)).*?)(?:\s*[\u2013-])?\s*(?:\u20ac ?([\d.,]+)|([\d.,]+) ?Euros?)[\s*]*(SOLD OUT)?", ln, re.I)
            if m and not re.search(r"(?i)combined", ln):
                price = amount("\u20ac " + (m[2] or m[3]), "EUR")
                name = re.sub(r"\s*[\u2013-]?\s*(?:Pain CadWs|RA CadWs|Pain CAD|RA CAD)\s*$", "", m[1]).strip(" \u2013-")
                if price is not None:
                    out.append(tier([group, name], price, "EUR"))
        return out


# ---- CIS (Clinical Immunology Society) ----------------------------------------------------------------------------------------
class CISExtractor(CongressReader):
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "CIS", "Allergy & Immunology", "Clinical Immunology Society", "USD"
    LISTING_URL = "https://clinimmsoc.org/CIS/Meetings.htm"
    ROOT = "https://cis.clinimmsoc.org/education/meetings/am{0}"
    TITLE = "CIS Annual Meeting {year}"
    KNOWN = re.compile(r"(?i)exhibit|sponsor|processing fee|\$25\b|refund|room rate|submit|abstract")
    KNOWN_EVENTS = re.compile(r"(?i)school|exhibit|webinar")

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        lines = page_lines(html)
        for i, ln in enumerate(lines[:-2]):
            if re.fullmatch(r"20\d\d Annual Meeting", ln) and days(lines[i + 1])[0] and re.fullmatch(r"[\w .]+, [A-Z]{2}", lines[i + 2]) and days(lines[i + 1])[0] >= date.today().isoformat():
                return (*days(lines[i + 1]), lines[i + 2].split(", ")[0], "United States")
        return None, None, "", ""

    def congress(self, shell: Dict[str, Any], html: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        root = self.ROOT.format(shell["start_date"][2:4])
        home, fees, hotel = root, root + "/attendee-information/registration-information", root + "/attendee-information/hotel-information"
        out["organiser_url"] = fees
        out["description"] = next((ln for ln in page_lines(self.get(home)) if ln.startswith("Welcome to the ")), "")
        lines = page_lines(self.get(hotel))
        for i, ln in enumerate(lines[:-1]):
            m = re.search(r"will be held at the (.+?) in [A-Z]", ln)
            if m:
                out["venue_name"], out["venue_address"] = m[1], lines[i + 1] if re.match(r"\d", lines[i + 1]) else ""
                break
        lines, start = page_lines(self.get(fees)), date.fromisoformat(shell["start_date"])
        a, b = after(lines, "Registration Class"), next((i for i, ln in enumerate(lines) if ln.startswith("Registering Via")), 0)
        if not a or lines[a] != "Early Bird" or lines[a + 2] != "Regular" or lines[a + 4] != "Onsite":
            return None
        last = day_in(lines[a + 1], start)
        found = line_table(lines[a + 5:b], [("Early bird", True, last.isoformat() if last else None), ("Regular", False, None), ("On site", False, None)], "USD")
        return whole([t for t in found if not re.match(r"(?i)industry|exhibitor", t["tier_label"])], fees)


# ---- EUPHA -------------------------------------------------------------------------------------------------------------------
class EUPHAExtractor(SocietyReader):
    """Its own page of events holds webinars; the yearly conference has a site of its own, with a page for each coming edition."""
    SOCIETY, SPECIALTY, ORGANISER = "EUPHA", "Public Health", "European Public Health Association"
    LISTING_URL = "https://eupha.org/events"
    CONFERENCE = "https://ephconference.eu/conferences/future-conferences/"
    KNOWN = re.compile(r"(?i)abstract and workshop|early bird")
    KNOWN_EVENTS = re.compile(r"(?i)pre-?conference|abstract|registration|notification")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        a = after(lines, "Upcoming")
        if not a:
            return None
        for i in range(a, len(lines) - 2):
            if lines[i] == "Webinar" and days(lines[i + 2])[0]:
                page = next((u for t, u in links(html, self.LISTING_URL) if t == "Read more" and self._same(lines[i + 1], u)), "")
                if page:
                    start, end = days(lines[i + 2])
                    out.append({"title": lines[i + 1], "booking_url": page, "start_date": start, "end_date": end, "online": True})
        page = self.get(self.CONFERENCE)
        lines = page_lines(page)
        for i, ln in enumerate(lines[:-1]):
            m, (start, end) = re.fullmatch(r"EPH Conference ([A-Z][a-z]+), ([A-Z][a-z]+) \((\d+\w\w)\)", ln), days(lines[i + 1])
            if m and start:
                hall = lines[i - 1].split(", ")[0]
                own = f"https://ephconference.eu/{m[1].lower()}-{start[:4]}/"
                out.append({"title": f"{m[3]} European Public Health Conference {start[:4]}", "booking_url": own if own in page else self.CONFERENCE,
                            "source_url": f"{self.CONFERENCE}#{start[:4]}", "start_date": start, "end_date": end, "city": m[1], "country": m[2], "venue": hall, "online": False})
        if not page or not any(not s["online"] for s in out):
            self.unread.append(self.CONFERENCE)
        return out

    @staticmethod
    def _same(title: str, url: str) -> bool:
        return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] in url

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        if shell["online"]:
            out["event_format"], out["event_type"] = "online", "workshop"
            out["description"] = next((ln for ln in page_lines(html) if re.match(r"This (?:[\w-]+ )?webinar will", ln)), "") or f"{shell['title']}: a webinar of the {self.ORGANISER}."
            return None
        place(out, shell["venue"], shell["city"], shell["country"])
        out["_location_authoritative"] = True
        out["description"] = f"The {shell['title']}, in {shell['city']}: the yearly conference of the {self.ORGANISER}, with pre-conferences on its first day."
        return None

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """The dates run round the top of every page of the site: "Abstract and workshop submissions close" / "1 May 2027"."""
        year, lines = str(event.get("start_date"))[:4], page_lines(html)
        if "ephconference" not in url:
            return ""
        a = next((i for i, ln in enumerate(lines[:-1]) if ln == "EPH Conference" and lines[i + 1].endswith(year)), None)
        told = [f"{lines[i]}: {lines[i + 1]}" for i in range(0, a) if re.match(r"(?i)abstract .*submissions (?:open|close)", lines[i])] if a else []
        return f"<title>{escape(str(event.get('conference_name')))}</title>" + "".join(f"<p>{escape(t)}</p>" for t in dict.fromkeys(told))


# ---- ETA (thyroid) -----------------------------------------------------------------------------------------------------------
class ETAExtractor(SocietyReader):
    """Its list names other societies' thyroid meetings too; the annual meeting is its own. The congress site, eta2027.com, does not open yet."""
    SOCIETY, SPECIALTY, ORGANISER = "ETA", "Diabetes & Endocrinology", "European Thyroid Association"
    LISTING_URL = "https://www.eurothyroid.com/event-list.html"
    KNOWN_EVENTS = re.compile(r"\bWCTC\b|\bAOTA\b|\bATA\b")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        a = after(lines, "Upcoming Events")
        for i in range(a, len(lines) - 2) if a else ():
            (start, end), at = days(lines[i]), re.fullmatch(r"- (.+), (.+)", lines[i + 1])
            if not start or not at:
                continue
            title = lines[i + 2]
            page = next((u for t, u in links(html, self.LISTING_URL) if t.endswith(title) and "/events/" in u), "")
            if "European Thyroid Association" not in title or not page:
                self.left_out.append((start, end))
                continue
            out.append({"title": f"{title} {start[:4]}", "booking_url": page, "start_date": start, "end_date": end, "city": at[1], "country": at[2]})
        return out if a else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        i = after(lines, "Venue")
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        place(out, lines[i] if i else "", shell["city"], shell["country"])
        out["description"] = f"The {shell['title']}, in {shell['city']}."
        return None


# ---- IUSTI -------------------------------------------------------------------------------------------------------------------
class IUSTIExtractor(SocietyReader):
    """The union's page names its coming world congresses; each has a site of its own, and only the next one's shows prices."""
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "IUSTI", "Sexual & Reproductive Health", "International Union against Sexually Transmitted Infections", "USD"
    LISTING_URL = "https://iusti.org/events/"
    KNOWN = re.compile(r"(?i)accompanying|refund|industry representative|abstract submission|scholarship")
    KNOWN_EVENTS = re.compile(r"(?i)past|europe congress|symposium proposal")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        a, b = after(lines, "IUSTI Conferences and Meetings"), after(lines, "Past Events") or len(lines)
        for i in range(a + 1, b) if a else ():
            when, _, at = lines[i].partition(" | ")
            (start, end), where = days(when), at.split(", ")
            if start and len(where) >= 2:
                title = lines[i - 2]                             # its second line is a theme, or the congresses' numbers
                site = next((u for t, u in links(html, self.LISTING_URL) if t == "Learn More" and start[:4] in u), "") or self.LISTING_URL
                out.append({"title": title, "booking_url": site, "source_url": f"{self.LISTING_URL}#{start[:4]}", "start_date": start, "end_date": end,
                            "venue": where[0] if len(where) == 3 else "", "city": where[-2].replace("Capetown", "Cape Town"), "country": where[-1]})
        return out if a else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        place(out, shell["venue"], shell["city"], shell["country"])
        out["_location_authoritative"] = True
        lines = page_lines(html)
        out["description"] = next((ln for ln in lines if ln.startswith("The theme for the ")), "") or f"The {shell['title']}, in {shell['city']}: a congress of the {self.ORGANISER}."
        fees = next((urljoin(url, u) for t, u in links(html, url) if t == "Registration"), "")
        if not fees:
            return None
        out["organiser_url"] = fees
        lines, start = page_lines(self.get(fees)), date.fromisoformat(shell["start_date"])
        a, b = after(lines, "Category"), next((i for i, ln in enumerate(lines) if ln.startswith("Note:")), 0)
        if not a or not b or not re.match(r"Early Registration", lines[a]):
            return None
        until = re.search(r"- (?:(\d+) )?([A-Z][a-z]+) (20\d\d)\)", lines[a])
        site = next((ln for i, ln in enumerate(page_lines(html)[1:], 1) if page_lines(html)[i - 1] == "Early Bird Registration" and ln.startswith("Deadline")), "")
        last = day_in(site.replace("Deadline \u2013 ", ""), start) if site and until else None
        found = line_table([ln.strip("* ") for ln in lines[a + 3:b]], [("Early", True, last.isoformat() if last else None), ("Regular", False, None), ("Late", False, None)], "USD")
        return whole([t for t in found if not re.match(r"(?i)medical industry|accompanying", t["tier_label"])], fees)


# ---- ACTACC -----------------------------------------------------------------------------------------------------------------
class ACTACCExtractor(SocietyReader):
    """A calendar of cards (title, days, place), one page an event, and pages of its own for the annual meeting."""
    SOCIETY, SPECIALTY, ORGANISER = "ACTACC", "Anaesthetics", "Association for Cardiothoracic Anaesthesia and Critical Care"
    LISTING_URL = "https://actacc.org/education/meetings-calendar"
    ASM = "https://actacc.org/asm/"
    KNOWN = re.compile(r"(?i)workshop|dinner|one ticket|cancellation prior|non-refundable|£100 discount|prize of|% discount|^£(?:50|30|80|100|125)$|consultant - £[35]0|drawn from|single fare")
    KNOWN_EVENTS = re.compile(r"(?i)EACTAIC|abstract|deadline")
    TOWNS = (("euston|guy's|SW17", "London"), ("bristol", "Bristol"), ("peterborough", "Peterborough"), ("AB25", "Aberdeen"), ("glenfield", "Leicester"), ("G81", "Clydebank"),
             ("lancaster", "Lancaster"))
    HEAD = re.compile(r"(?i)(?:course )?(?:fees?|costs?|prices?)")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, cards = [], re.findall(r'(?is)<a href="(/education/meetings-calendar/[^"]+)"[^>]*>(.*?)</a\s*>', html)
        for path, card in cards:
            lines = page_lines(card)
            when = after(lines, "calendar_month")
            at = after(lines, "location_on")
            start, end = days(" ".join(lines[when:at - 1])) if when and at else (None, None)
            if not start:
                self.unread.append(urljoin(self.LISTING_URL, path))
                continue
            if re.search(r"(?i)\bitaly\b|EACTAIC", " ".join(lines)):                       # the European society's own congress
                self.left_out.append((start, end))
                continue
            out.append({"title": re.sub(r" \(\d\)$", "", lines[0]), "booking_url": urljoin(self.LISTING_URL, path), "start_date": start, "end_date": end, "at": lines[at],
                        "free": "FREE EVENT" in lines, "main": False})
        lines = page_lines(self.get(self.ASM + "overview"))
        when, at = after(lines, "calendar_month"), after(lines, "location_on")
        start, end = days(lines[when]) if when and at else (None, None)
        if start:
            out.append({"title": f"ACTACC Annual Scientific Meeting {start[:4]}", "booking_url": self.ASM + "overview", "source_url": f"{self.ASM}overview#{start[:4]}", "start_date": start,
                        "end_date": end, "at": lines[at], "free": False, "main": True})
        else:
            self.unread.append(self.ASM + "overview")
        return out if cards else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        own = re.split(r"(?i)>\s*Other Events\s*<", html)[0]                               # below it stand three other events' cards
        lines = page_lines(own)
        lines = lines[after(lines, "Meetings Calendar"):]
        start = date.fromisoformat(shell["start_date"])
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        cpd = next((m for ln in lines for m in [re.search(r"(?i)\b(?:approved|recognised) .*?\bfor (\d+) CPD points", ln)] if m), None)
        if cpd:
            out["cpd_points"], out["cpd_accredited"] = int(cpd[1]), True
            give_evidence(out, url, "own_page", cpd[0])
        out["event_type"] = "conference" if shell["main"] else "course"
        if shell["at"] == "Webinar":
            out["event_format"], out["event_type"] = "online", "workshop"
        else:
            at = shell["at"].split(", ")
            place(out, at[0], next((town for has, town in self.TOWNS if re.search(rf"(?i){has}", shell["at"])), ""), "United Kingdom")
            out["venue_address"], out["_location_authoritative"] = ", ".join(at[1:]), True
        out["description"] = next((ln for ln in lines if len(ln) > 90 and "discount" not in ln.lower() and "event you would like" not in ln and ln != shell["at"]
                                   and not re.search(r"\b[A-Z]{1,2}\d{1,2}[A-Z]? \d[A-Z]{2}\b", ln)), "")
        if shell["main"]:
            fees = self.ASM + "registration"
            page = page_lines(self.get(fees))
            out["organiser_url"] = fees
            rows = block(page, "Scientific Meeting Fees", "Workshop Fees")
            return whole([tier([rows[i], name], float(p), "GBP") for i in range(0, len(rows) - 1, 2) for name, p in re.findall(r"(One Day|Two Day) - £(\d+)", rows[i + 1])], fees)
        if shell["free"]:
            give_evidence(out, self.LISTING_URL, "own_page", f"{shell['title']}: FREE EVENT")
            return whole([tier(["All participants", "Free event"], 0, "GBP")], self.LISTING_URL)
        return whole(self.prices(lines, start), url)

    def prices(self, lines: List[str], start: date) -> List[Dict[str, Any]]:
        """The lines under the fee heading: "£400 Doctors (…)", "Consultant - £150", "Trainees: £250", "£450 to 19 March 2027", or an amount alone."""
        said = next((m for ln in lines for m in [re.search(r"standard price £(\d+) for (Consultants)", ln)] if m), None)
        if said:
            return [tier([said[2], "Standard price"], float(said[1]), "GBP")]
        i, out, group = next((i for i, ln in enumerate(lines) if self.HEAD.fullmatch(ln)), None), [], ""
        for ln in lines[i + 1:] if i is not None else ():
            first = re.fullmatch(r"£(\d+(?:\.\d\d)?)(?: (.+))?", ln)
            last = re.fullmatch(r"(.+?)(?: -|:) £(\d+(?:\.\d\d)?)", ln)
            if not first and not last:
                if re.fullmatch(r"Standard|ACTACC Discounted", ln):
                    group = {"Standard": "Standard", "ACTACC Discounted": "ACTACC member"}[ln]
                    continue
                break
            p, name = (float(first[1]), first[2] or "") if first else (float(last[2]), last[1])
            to, since = re.fullmatch(r"to (.+20\d\d)", name), re.fullmatch(r"from (.+20\d\d)", name)
            name = re.sub(r"^\(for (.+)\)$", r"\1", re.sub(r"\s*\(Drawn.*\)$", "", name)).replace("resident doctors", "Resident doctors")
            if to or since:
                last_day = day_in(name, start) if to else None
                out.append(tier(["Course fee", "Early" if to else "Later"], p, "GBP", bool(to), last_day.isoformat() if last_day else None))
            else:
                out.append(tier([group, name or ("Consultants and others" if group else "Course fee")], p, "GBP"))
        return out

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """Only the annual meeting takes abstracts; its page prints the label and the day on two lines."""
        lines = page_lines(html)
        if "/asm" not in url:
            return ""
        i = after(lines, "Submission Deadline")
        year = str(event.get("start_date"))[:4]
        said = f"<title>{escape(str(event.get('conference_name')))}</title><p>Call for Abstracts: submission deadline {escape(lines[i])}</p>" if i and year in lines[i] else ""
        return "".join(f'<a href="{escape(u)}">{escape(t)}</a>' for t, u in links(html, url) if t == "Abstracts" and "/asm/abstracts" in u) + said


# ---- PCRS -------------------------------------------------------------------------------------------------------------------
class PCRSExtractor(SocietyReader):
    """Its yearly conference has a page of its own; the events page names what else it runs (in 2027 the international group's meeting)."""
    SOCIETY, SPECIALTY, ORGANISER = "PCRS", "Respiratory Medicine", "Primary Care Respiratory Society"
    LISTING_URL = "https://www.pcrs-uk.org/events"
    CONFERENCE = "https://www.pcrs-uk.org/conference"
    IPCRG = "https://www.pcrs-uk.org/ipcrg-{year}"
    KNOWN = re.compile(r"(?i)dinner|commercial|research school|starting at just|€|^£ ?(?:50|125|75|475|155)$|deadline for submissions|main deadline|bursary|per year")
    KNOWN_EVENTS = re.compile(r"(?i)abstract|deadline|call opens|notice of|research school|conference 2026")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        a = after(lines, "Our events")
        for i in range(a, len(lines) - 2) if a else ():
            if lines[i] == "Other events":
                break
            start, end = days(f"{lines[i + 1]} {lines[i + 2]}" if lines[i + 2].startswith("- ") else lines[i + 1])
            page = next((u for t, u in links(html, self.LISTING_URL) if "/event/" in u and lines[i] in t), "")
            if start and page:
                out.append({"title": lines[i], "booking_url": page, "start_date": start, "end_date": end, "main": False})
        head = page_lines(self.get(self.CONFERENCE))
        for ln in head:
            m = re.fullmatch(r"(\d+)(?:st|nd|rd|th) - (\d+)(?:st|nd|rd|th) (\w+ 20\d\d), (.+)", ln)
            if m:
                start, end = days(f"{m[1]} - {m[2]} {m[3]}")
                out.append({"title": f"PCRS Respiratory Conference {start[:4]}", "booking_url": self.CONFERENCE, "source_url": f"{self.CONFERENCE}#{start[:4]}", "start_date": start,
                            "end_date": end, "hall": m[4], "main": True})
                break
        else:
            self.unread.append(self.CONFERENCE)
        return out if a else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"], out["_location_authoritative"] = self.ORGANISER, url, True
        lines = page_lines(html)
        out["description"] = next((ln for ln in lines if ln.startswith(("The UK's leading", "The International Primary Care"))), "")
        if shell["main"]:
            place(out, shell["hall"], next((t for t in ("Telford",) if t in shell["hall"]), ""), "United Kingdom")
            return None                                          # "starting at just £155" names one ticket of a table that is not up yet
        root = self.IPCRG.format(year=shell["start_date"][:4])
        if "IPCRG" not in shell["title"]:
            return None
        at = next((ln.split(", ") for ln in page_lines(self.get(root + "/venue")) if re.search(r", [A-Z]{1,2}\d+ ?\d[A-Z]{2}$", ln)), None)
        if at:
            place(out, at[0], at[-2], "United Kingdom")
            out["venue_address"] = ", ".join(at[1:])
        fees = root + "/registration-rates"
        lines = page_lines(self.get(fees))
        rows, vat = block(lines, "Scientific Meeting Registration", "Research School Registration"), any("inclusive of the standard UK VAT at 20%" in ln for ln in lines)
        out["organiser_url"] = fees
        got = []
        for i, ln in enumerate(rows[:-1]):
            p = re.fullmatch(r"€ ?\d+ / £ ?(\d+)", rows[i + 1])
            if p and "/" not in ln and not ln.startswith("Commercial"):                    # the second price of each row is the dinner
                got.append(tier([ln, "Meeting registration", "incl. 20% VAT" if vat else ""], float(p[1]), "GBP"))
        return whole(got, fees)

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """The international meeting's early deadline is for visa cases only; the main one is told on every page of it."""
        if "IPCRG" not in str(event.get("conference_name")):
            return ""
        said = [ln for ln in page_lines(html) if ln.startswith("Deadline for submissions of abstracts")]
        return "".join(f"<p>{escape(ln)}</p>" for ln in dict.fromkeys(said))


# ---- ASiT -------------------------------------------------------------------------------------------------------------------
class ASiTExtractor(SocietyReader):
    """Cards of events: the yearly conference and courses for its members only (left out). Prices stand on the members' booking site."""
    SOCIETY, SPECIALTY, ORGANISER = "ASiT", "General Surgery", "Association of Surgeons in Training"
    NO_PRICES_AT = re.compile(r"members\.asit\.org")          # prices show after signing in
    LISTING_URL = "https://asit.org/events"
    KNOWN_EVENTS = re.compile(r"(?i)P4ST3|preparing for ST3|abstract|deadline")
    KNOWN = re.compile(r"(?i)abstract")

    HOME = "https://asit.org/"                                   # names an event before the events page does

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        found, out = {}, []
        for page in (html, self.get(self.HOME)):
            lines = page_lines(page)
            for i in range(1, len(lines) - 1):
                if re.fullmatch(r"\d\d/\d\d/20\d\d", lines[i]):
                    d = lines[i]
                    link = next((urljoin(self.LISTING_URL, u) for u, t in re.findall(r'href="(/events/[^"]+)" title="([^"]*)"', page) if plain(t) == lines[i - 1]), "")
                    found.setdefault((lines[i - 1], f"{d[6:]}-{d[3:5]}-{d[:2]}"), link)
        for (title, first), page in found.items():
            if "P4ST3" in title or not page:                     # for members only
                self.left_out.append((first, first))
                continue
            start, end = first, first
            if "Conference" in title:
                said = next((m[1] for ln in page_lines(self.get(page)) for m in [re.search(r"taking place from (.+? 20\d\d) at", ln)] if m), "")
                start, end = days(said)
            if start == first:
                out.append({"title": title if first[:4] in title else f"{title} {first[:4]}", "booking_url": page, "start_date": start, "end_date": end})
            else:
                self.unread.append(page)
        return out if found else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        out["organiser_name"], out["organiser_url"], out["_location_authoritative"] = self.ORGANISER, url, True
        at = next((ln.split(", ") for ln in lines if re.search(r", (?:[A-Z]{1,2}\d+ ?\d[A-Z]{2}|D\d\d [A-Z0-9]{4})$", ln)), None)
        if at and at[-1].startswith("D"):                        # an Irish postcode; no other town has a D of two figures
            place(out, at[0], "Dublin", "Ireland")
        elif at:
            place(out, at[0], at[-2], "United Kingdom")
        if at:
            out["venue_address"] = ", ".join(at[1:])
        whom = next((ln.partition(": ")[2] for ln in lines if ln.startswith("Aimed at: ")), "")
        out["description"] = next((ln for ln in lines if ln.startswith("Bringing together")), "") or (f"{shell['title']}, by the {self.ORGANISER}, for {whom[:1].lower()}{whom[1:]}." if whom else "")
        return None


# ---- Irish Thoracic Society ---------------------------------------------------------------------------------------------------
class ITSExtractor(SocietyReader):
    """Cards of its own and of others' events; its home page tells a venue that the event's page does not have yet."""
    SOCIETY, SPECIALTY, ORGANISER = "ITS", "Respiratory Medicine", "Irish Thoracic Society"
    LISTING_URL = "https://irishthoracicsociety.com/events-list/"
    HOME = "https://irishthoracicsociety.com/"
    SLEEP = "https://www.sleepsociety.org.uk/event/10th-clinical-update-sleep-international-conference/"
    KNOWN = re.compile(r"(?i)pre-sale|both sold out|call for abstracts opens|CPD approval will be")
    ABOUT_ON_PAGE = False                                        # the external events stand on the list only
    KNOWN_EVENTS = re.compile(r"(?i)member gathering|world .*day|awareness|lung month|\bday\b(?<!education day)")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, cards = [], re.findall(r'(?is)<li class="card\b([^"]*)"([^>]*)>(.*?)</li\s*>', html)
        home = page_lines(self.get(self.HOME))
        for _kind, attrs, card in cards:
            got = {k: plain(v) for k, v in re.findall(r'data-(title|s|e|loc|url)="([^"]*)"', attrs)}
            start, end = got.get("s", "")[:10], got.get("e", "")[:10]
            title = re.sub(r"\s*\(opens in a new tab\)$", "", got.get("title", ""))
            title = re.sub(r"^(Irish Sleep Society) \d+(?:st|nd|rd|th) (Annual .+)$", rf"\1 \2 {start[:4]}", title)       # the society's own site gives that number to last year's
            if not start or not title or end < today.isoformat():
                continue
            if re.search(r"(?i)gathering", title) or "Awareness" in card:                   # a dinner for members during another society's congress
                self.left_out.append((start, end))
                continue
            page = got.get("url") or self.LISTING_URL
            said = next((home[i + 1].partition(" · ")[2] for i in range(len(home) - 1) if home[i] == title and " · " in home[i + 1]), "")
            shell = {"title": title, "start_date": start, "end_date": end, "at": got.get("loc") or said, "own": "ITS event" in plain(card)}
            other = page.rstrip("/") == self.LISTING_URL.rstrip("/") or "irishthoracicsociety.com" not in page
            shell.update({"booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{mark(title, start)}", "site": "" if page.startswith(self.LISTING_URL) else page} if other else
                         {"booking_url": page, "site": ""})
            out.append(shell)
        return out if cards else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_url"], out["_location_authoritative"] = shell["site"] or url, True
        if shell["own"]:
            out["organiser_name"] = self.ORGANISER
        at = shell["at"].split(", ") if shell["at"] else []
        if at and re.match(r"(?i)online", at[0]):
            out["event_format"] = "online"
        elif len(at) == 1 and at[0] in ("Kilkenny", "Dublin", "Cork", "Galway", "Limerick"):
            place(out, "", at[0], "Ireland")
        elif at and at[0] != "Royal College of Physicians":
            place(out, at[0], re.sub(r" \d+$", "", at[-1]) if len(at) > 1 else "", "Ireland")
            out["venue_address"] = ", ".join(at[1:]) if len(at) > 2 else ""
        elif at:                                                     # London's or Dublin's: the British Sleep Society names the town of the sleep conference
            said = re.sub(r"\s+", " ", plain(self.get(self.SLEEP))) if "Clinical Update Sleep" in shell["title"] else ""
            day_ = f"{date.fromisoformat(shell['start_date']):%-d %B %Y}"
            london = f"Date: {date.fromisoformat(shell['start_date']):%A} {day_} Venue: Royal College of Physicians, London" in said
            place(out, at[0], *(("London", "United Kingdom") if london else ()))
        if not shell["own"]:
            return None
        said = next((ln for ln in page_lines(html) if ln.startswith(("An interactive", "Two days of", "One day of"))), "")
        out["description"] = said or f"The {shell['title']} of the {self.ORGANISER}."
        return None


# ---- British Pain Society -----------------------------------------------------------------------------------------------------
class BritishPainExtractor(SocietyReader):
    """A list of what others run for its members' field in the UK and Ireland; most pages say no more than who runs it and when."""
    SOCIETY, SPECIALTY, ORGANISER = "British Pain Society", "Pain Medicine", "The British Pain Society"
    LISTING_URL = "https://www.britishpainsociety.org/mediacentre/events/"
    KNOWN = re.compile(r"(?i)early bird|submission deadline|abstract|also attend|^location: ")
    KNOWN_EVENTS = re.compile(r"(?i)events calendar|proposal|EFIC|deadline")
    RUN_BY = (("Royal Mar", "The Royal Marsden", "https://www.royalmarsden.nhs.uk/studydays"), ("Edinburgh Anaesthesia Festival", "Edinburgh Anaesthesia Festival", ""))

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        rows = re.findall(r'(?is)<h2>\s*<a href="(/mediacentre/events/[^"]+)">(.*?)</a>\s*</h2>\s*<p class="date">(.*?)</p>', html)
        out = []
        for path, title, when in rows:
            start, end = days(re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", plain(when)).replace(" to ", " - "))
            title = plain(title).split(" | ")[0]
            if title == "Events Calendar":                       # one page a year of short notices, brought up to date by hand
                continue
            if start:
                out.append({"title": title, "booking_url": urljoin(self.LISTING_URL, path), "start_date": start, "end_date": end})
            else:
                self.unread.append(urljoin(self.LISTING_URL, path))
        return out if rows else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        lines = lines[after(lines, "Events"):next((i for i, ln in enumerate(lines) if ln == "Back to Events"), len(lines))]
        told = {k: next((ln.partition(": ")[2] for ln in lines if ln.startswith(k + ": ")), "") for k in ("Location", "Organiser")}
        if "Palliative" in shell["title"]:
            out["specialty"] = "Palliative Medicine"
        runs = next(((name, site) for has, name, site in self.RUN_BY if any(has in ln for ln in lines)), (told["Organiser"], ""))
        out["organiser_name"] = runs[0]
        out["organiser_url"] = runs[1] or next((u for t, u in links(html, url) if "registration-and-fees" in u), url)
        hall = next((ln.split(" | ")[2] for ln in lines if ln.count(" | ") == 2), "")
        if hall:
            hall = re.sub(r" \([A-Z]+\)$", "", hall)
            place(out, hall, next((t for t in ("Edinburgh", "Glasgow", "London") if t in hall), ""), "United Kingdom")
            if any("virtual attendance option" in ln for ln in lines):
                out["event_format"] = "hybrid"
        elif told["Location"]:
            at = told["Location"].split(", ")
            place(out, "", at[0], at[-1])
        out["_location_authoritative"] = True
        out["description"] = next((ln for ln in lines if ln.startswith("As Scotland")), "")
        if "registration-and-fees" in out["organiser_url"]:
            return whole(self.festival(self.get(out["organiser_url"]), date.fromisoformat(shell["start_date"])), out["organiser_url"])
        rest = next((ln.partition(": ")[2] for ln in lines if ln.startswith("Organised by the Royal")), "")
        out["description"] = (f"{shell['title']}, run by {runs[0]}: {rest}" if rest else about(lines))
        return None

    @staticmethod
    def festival(html: str, start: date) -> List[Dict[str, Any]]:
        """The Edinburgh Anaesthesia Festival's own fees: "Early Bird" beside "From 10th March 2027"."""
        lines = page_lines(html)
        rows = block(lines, "Registration Type", "REGISTER NOW")
        since = day_in(re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", rows[1]), start) if len(rows) > 1 and rows[0] == "Early Bird" and rows[1].startswith("From ") else None
        if not since:
            return []
        vat = "incl. VAT" if "All rates below are inclusive of VAT" in lines else ""
        return line_table(rows[2:], [("Early bird", True, (since - timedelta(days=1)).isoformat()), ("Standard", False, None)], "GBP", tail=vat)

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        lines = page_lines(html)
        a, b = after(lines, "Call for Abstracts"), after(lines, "Back to Events")
        return "<h2>Call for Abstracts</h2>" + "".join(f"<p>{escape(ln)}</p>" for ln in lines[a:b]) if a and b else ""


# ---- RCPI -------------------------------------------------------------------------------------------------------------------
class RCPIExtractor(DrawnReader):
    """The college's calendar of CPD events is filled in by scripts; every event has a page on the booking site Cvent, drawn too."""
    SOCIETY, SPECIALTY, ORGANISER = "RCPI", "General Medicine", "Royal College of Physicians of Ireland"
    LISTING_URL = "https://www.rcpi.ie/Calendar/calendar?Type=CPDEvents"
    DRAWN = re.compile(r"https://(?:www\.rcpi\.ie/Calendar/|web-eur\.cvent\.com/)")
    SELECTORS = (("Type=CPDEvents", 'a[href^="https://"]:has-text("Date:")'), ("/summary", 'text="Register By"'))
    KNOWN = re.compile(r"(?i)black tie dinner|CPD points|CPD credits")
    KNOWN_EVENTS = re.compile(r"(?i)conferring|exam|ceremony|dinner|-All-")
    FIELDS = (("Paediatric", "Paediatrics"), ("Patholog", "Pathology"), ("Obstetric", "Obstetrics & Gynaecology"), ("Public Health", "Public Health"), ("Occupational", "Occupational Medicine"))

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, cards = [], re.findall(r'(?is)<a\b[^>]*href="(https://[^"]+)"[^>]*>((?:(?!</a).)*?CPD Events\s*</span>.*?)</a\s*>', html)
        for page, card in cards:
            m = re.search(r"CPD Events (.+?) Date: (.+)", plain(card))
            told = self.told(m[2]) if m else {}
            start = days(told.get("Date", ""))[0]
            if not start:
                self.unread.append(page)
                continue
            out.append({"title": m[1], "booking_url": page.split("?")[0], "start_date": start, "end_date": days(told.get("To", ""))[0] or start, "at": told.get("Location", ""),
                        "points": told.get("CPD", ""), "start_time": told.get("Time", "")})
        return out if cards else None                             # the frame without a card is a calendar not filled in yet, never "no events"

    @staticmethod
    def told(text: str) -> Dict[str, str]:
        """"Thu 11 Feb 2027 To: Fri 12 Feb 2027 CPD: 12 Time: 09:00 Location: Online" -> its parts by name."""
        parts = re.split(r"\s*\b(To|CPD|Time|Location):\s*", text)
        return {"Date": parts[0], **{k: v.strip() for k, v in zip(parts[1::2], parts[2::2])}}

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        out["specialty"] = next((field for has, field in self.FIELDS if has in shell["title"]), self.SPECIALTY)
        if "Kildare Street" in shell["at"]:
            place(out, "No. 6 Kildare Street", "Dublin", "Ireland")
            out["event_format"] = "hybrid" if "Online" in shell["at"] else "in_person"
            out["venue_address"] = next((ln for ln in lines if ln.startswith("6 Kildare Street")), "")
        elif shell["at"] == "Online" or "Webinar" in shell["title"]:
            out["event_format"], out["event_type"] = "online", "workshop"
        out["_location_authoritative"] = True
        pending = next((ln for ln in lines if re.search(r"(?i)applying for \d+ CPD|CPD credits pending", ln)), "")
        if shell["points"].isdigit() and not pending:            # the calendar prints the points before they are granted
            out["cpd_points"], out["cpd_accredited"] = int(shell["points"]), True
            give_evidence(out, self.LISTING_URL, "own_page", f"{shell['title']} CPD: {shell['points']}")
        out["description"] = about(lines[after(lines, "Already registered?") or after(lines, "Already Registered?"):], re.compile(r"(?i)cookie|^summary - "))
        return None


# ---- BASS -------------------------------------------------------------------------------------------------------------------
class BASSExtractor(SocietyReader):
    """The spine surgeons' own yearly meeting is BritSpine in 2027 (listed from its own site); what is left are free webinars."""
    SOCIETY, SPECIALTY, ORGANISER = "BASS", "Orthopaedics", "British Association of Spine Surgeons"
    LISTING_URL = "https://spinesurgeons.ac.uk/Events"
    KNOWN_EVENTS = re.compile(r"(?i)britspine")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, cards = [], list(dict.fromkeys((t, u) for t, u in links(re.split(r"(?i)>\s*Past events\s*<", html)[0], self.LISTING_URL) if re.search(r"/event-\d+$", u) and t != "Show details"))
        for title, page in cards:
            if "BritSpine" in title:
                continue
            lines = page_lines(self.get(page))
            i = after(lines, "When")
            m = re.fullmatch(r"(\d\d)/(\d\d)/(20\d\d)", lines[i]) if i else None
            if not m:
                self.unread.append(page)
                continue
            day = f"{m[3]}-{m[2]}-{m[1]}"
            topic = next((lines[k + 1] for k in range(i, len(lines) - 1) if re.match(r"\w+day \d", lines[k])), "")
            out.append({"title": f"BASS Case of the Month: {topic}" if title.startswith("Case of the Month") and topic else title, "booking_url": page, "start_date": day, "end_date": day,
                        "start_time": (re.match(r"\d\d:\d\d", lines[i + 1]) or [""])[0]})
        return out if cards else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        i = after(lines, "Location")
        if i and re.search(r"(?i)zoom|online|webinar", lines[i]):
            out["event_format"], out["event_type"], out["_location_authoritative"] = "online", "workshop", True
        out["description"] = next((ln for ln in lines if ln.startswith(("Join us for", "BASS is pleased"))), "")
        free = next((ln for ln in lines if re.match(r"(?i)free to attend|registration is free", ln)), "")
        if not free:
            return None
        give_evidence(out, url, "own_page", free)
        return whole([tier(["All participants", "Free registration"], 0, "GBP")], url)


# ---- NCCN -------------------------------------------------------------------------------------------------------------------
class NCCNExtractor(DrawnReader):
    """A calendar that prints for every line whether it earns credit; the meetings' own pages stand on nccn.org or the booking site Cvent."""
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "NCCN", "Oncology", "National Comprehensive Cancer Network", "USD"
    NO_PRICES_AT = re.compile(r"education\.nccn\.org|cvent\.")  # prices show after signing in
    LISTING_URL = "https://www.nccn.org/education-research/educational-events-and-programs/calendar-of-events"
    CONFERENCE = "https://www.nccn.org/conference"
    DRAWN = re.compile(r"https://(?:cvent\.me|(?:www\.)?nccn\.org/(?:breast-congress|nursing)|web\.cvent\.com)")
    SELECTORS = (("/21Gywq", 'text="Admission Items"'), ("/breast-congress", 'text="Registration Fees"'), ("/nursing", 'text="Registration Fees"'))
    SELECTOR = 'text="Registration Fees"'
    KNOWN = re.compile(r"(?i)^industry|^\$250\.00$|exhibit|half-price|50% discount|AAPA|ACPE|ANCC|CCM|call for abstracts coming soon|poster session")
    KNOWN_EVENTS = re.compile(r"(?i)policy|advocacy|academy|not a CE-certified|exhibit|fellows program|2026|cervical|EVENT DETAILS|fraudulent|agenda|patient advoca|forum")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        rows = [i for i in range(len(lines) - 4) if re.fullmatch(r"[A-Z][a-z]+ \d+(?:-\d+)?, 20\d\d", lines[i])]
        pages = [u for t, u in links(html, self.LISTING_URL) if t.upper() == "EVENT DETAILS"]
        if not rows or len(rows) != len(pages):
            return None
        for i, page in zip(rows, pages):
            start, end = days(lines[i])
            if lines[i + 3].startswith("Not a CE-certified"):                             # policy meetings and the business school
                self.left_out.append((start, end))
                continue
            title = re.sub(r"[™®]|^(?:Register Now|Save the Dates?|Enroll Now)!\s*", "", lines[i + 2]).strip()
            page = page.split("?")[0]
            nurses = "Nursing" in title                                                   # told on the conference's page
            home = page.rstrip("/").endswith(("/conference", "/hem", "malignancies"))     # used again for every edition
            out.append({"title": title, "booking_url": page, "source_url": f"{page}#{'nursing-' if nurses else ''}{start[:4]}" if home else page, "start_date": start, "end_date": end,
                        "at": lines[i + 1], "online": lines[i + 1] == "Live Webinar", "virtual": "irtual attendance" in lines[i + 3]})
        lines = page_lines(self.get(self.CONFERENCE))
        for i in range(after(lines, "Future Conference Dates") or len(lines), len(lines) - 2):
            m = re.fullmatch(r"NCCN (20\d\d) Annual Conference", lines[i])
            start, end = days(re.sub(r"\w+day, ", "", lines[i + 1])) if m else (None, None)
            if start:
                out.append({"title": lines[i], "booking_url": self.CONFERENCE, "source_url": f"{self.CONFERENCE}#{m[1]}", "start_date": start, "end_date": end, "at": lines[i + 2],
                            "online": False, "virtual": False, "later": True})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"], out["_location_authoritative"] = self.ORGANISER, url, True
        lines = page_lines(html)
        if shell["online"]:
            out["event_format"], out["event_type"] = "online", "workshop"
            at = next((m for ln in lines for m in [re.fullmatch(r"\d\d/\d\d/20\d\d - (\d+):(\d\d)(am|pm) E[SD]T", ln)] if m), None)
            if at:
                out["description"] = next((ln for ln in lines[after(lines, "Register/Take course"):] if len(ln) > 100), "")
            return None
        hall = ""
        if shell.get("later"):
            hall = shell["at"]
            out["description"] = f"The {shell['title']}, in National Harbor." if "National Harbor" in hall else ""
        elif "Annual Con" in shell["title"]:
            day = next((i for i, ln in enumerate(lines[:-1]) if days(re.sub(r"\w+day, ", "", ln))[0] == shell["start_date"]), None)
            hall = lines[day + 1].split("! ")[-1] if day is not None else ""
            out["description"] = next((ln for ln in lines if ln.startswith("Attend the NCCN")), "") or f"The {shell['title']}, in {shell['at']} and online."
        elif "Nursing" in shell["title"]:
            out["description"] = f"The {shell['title']}, the day before the NCCN Annual Conference in San Diego. Nurses can attend it in person or online."
        parts = hall.split(", ")
        at = shell["at"].split(", ") if ", " in shell["at"] else ["", ""]
        place(out, parts[0] if len(parts) == 3 else "", parts[1] if len(parts) == 3 else at[0], "United States")
        if shell["virtual"]:
            out["event_format"] = "hybrid"
        return self.congress(lines, html, url, out) if "Breast" in shell["title"] else None

    def congress(self, lines: List[str], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        i = after(lines, "Location")
        if i:
            out["venue_name"], out["venue_address"] = lines[i], ", ".join(lines[i + 1:i + 4])
        out["description"] = next((ln for ln in lines if ln.startswith("Join us for educational sessions")), "")
        fees = next((u for t, u in links(html, url) if t == "Registration Fees"), "")
        rows = block(page_lines(self.get(fees)), "In-Person Event Registration", "PLEASE NOTE") if fees else []
        got = [tier([rows[k], "Registration"], amount(rows[k + 1], "USD"), "USD") for k in range(len(rows) - 1)
               if amount(rows[k], "USD") is None and amount(rows[k + 1], "USD") is not None and rows[k] != "Industry"]
        if got:
            out["organiser_url"] = fees
        return whole(got, fees)


# ---- ACR (radiology) ----------------------------------------------------------------------------------------------------------
class ACRRadiologyExtractor(SocietyReader):
    """The six yearly courses of its institute for radiologic pathology: a page each, with the next dates at the top and a second
    round further down. The fee list has a column for the past year and one for the coming two."""
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "ACR Radiology", "Radiology", "American College of Radiology", "USD"
    ROOT = "https://www.acr.org/Education-and-CME/ACR-Institute-for-Radiologic-Pathology/Categorical-Courses"
    LISTING_URL = ROOT
    KNOWN = re.compile(r"(?i)less a \$100|CPI program|per course\. discounted|military discount|50% discount")
    KNOWN_EVENTS = re.compile(r"(?i)four-week|additional")
    DAYS = re.compile(r"([A-Z][a-z]{2,8})\.? (\d+)(?:–([A-Z][a-z]{2,8})?\.? ?(\d+))?, (20\d\d)")

    def when(self, text: str) -> Tuple[Optional[str], Optional[str]]:
        m = self.DAYS.fullmatch(text)
        return days(f"{m[2]} {m[1]} {m[5]} - {m[4] or m[2]} {m[3] or m[1]} {m[5]}") if m else (None, None)

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        courses = list(dict.fromkeys(u for _t, u in links(html, self.ROOT) if u.startswith(self.ROOT + "/")))
        out = []
        for page in courses:
            lines = page_lines(self.get(page))
            i = after(lines, "Date")
            name = next((ln for ln in lines[:12] if ln.endswith("Imaging") or ln.endswith("Radiology")), "") or page.rsplit("/", 1)[1]
            rounds = [(lines[i], lines[after(lines, "Format")])] if i and after(lines, "Format") else []
            a = after(lines, "Additional Dates")
            for k in range(a, min(a + 24, len(lines) - 5)) if a else ():
                if lines[k] == "Date":
                    rounds.append((lines[k + 1], lines[k + 5] if lines[k + 4] == "Location" else ""))
            for when, at in rounds:
                start, end = self.when(when)
                if start:
                    out.append({"title": f"AIRP {self.name(page, name)} Categorical Course", "booking_url": page, "source_url": f"{page}#{start}", "start_date": start, "end_date": end, "at": at})
            if not rounds or not self.when(rounds[0][0])[0]:
                self.unread.append(page)
        return out if courses else None

    @staticmethod
    def name(page: str, _title: str) -> str:
        return {"MSK": "Musculoskeletal Imaging", "Breast": "Breast Imaging", "Abdominal": "Abdominal Imaging", "Neuro": "Neuroradiology", "Pediatric": "Pediatric Radiology",
                "Thoracic": "Thoracic and Cardiovascular Imaging"}.get(page.rsplit("/", 1)[1], page.rsplit("/", 1)[1])

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        out["organiser_name"], out["organiser_url"], out["event_type"], out["_location_authoritative"] = self.ORGANISER, url, "course", True
        if shell["at"] == "Virtual":
            out["event_format"] = "online"
        elif shell["at"]:
            place(out, "", shell["at"].split(", ")[0], "United States")
        out["description"] = next((ln for ln in lines[after(lines, "Cost"):] if len(ln) > 90), "")
        rows, year = block(lines, "Category", "Military Discount") or block(lines, "Category", "Cancellation"), shell["start_date"][:4]
        heads_ = [ln for ln in rows[:3] if re.fullmatch(r"20\d\d(?:/20\d\d)*", ln)]
        col = next((k for k, h in enumerate(heads_) if year in h.split("/")), None)
        got = line_table(rows[len(heads_):], [("Course fee", False, None)] * len(heads_), "USD") if col is not None else []
        kept = got[col::len(heads_)] if got else []
        self.sibling_prices = [t["price_gbp"] for t in got if t not in kept]               # the column of the other year
        return whole(kept, url)
