"""Masterlist v2, societies whose site terms restrict reuse; the owner decided on 2026-12-29 to list them. robots.txt is followed as
everywhere, and a page that asks for a human check is never read."""
import re
from datetime import date
from html import escape
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin

from .event_site import FeeRead, give_evidence, page_lines, plain, tier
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
