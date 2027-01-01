"""Masterlist v2, international societies: most say years ahead when and where they meet and give the prices of the next
meeting on a page of its own. Never read: ihpbacongress.org (its robots.txt shuts AI readers out) and the IFSSH congress sites
(they ask for a human check)."""
import re
from datetime import date
from html import escape
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin

from . import event_site
from .event_site import FeeRead, page_lines, plain, tier
from .ems_calendar import _UK_PLACES
from .europe_congresses import amount, one_year, rate_table
from .main_list_1 import links
from .main_list_3 import about, days
from .society_reader import SocietyReader, day_in, in_reach, tables, whole
from .world_societies import place
from .world_societies_2 import after


class MeetingsAhead(SocietyReader):
    """A page that lists the society's coming annual meetings; `rows` gives (year, days, hall, town, country) for each."""
    CURRENCY = "USD"
    NAME = ""                                                     # "{year}" and, where the page numbers its meetings, "{nth}"
    COUNTRY = "United States"

    def rows(self, lines: List[str]) -> List[Dict[str, str]]:
        raise NotImplementedError

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        for r in self.rows(page_lines(html)):
            start, end = days(r["days"])
            if start and not in_reach(start, today):              # the save step refuses a date that far off
                self.left_out.append((start, end))
            elif start and start[:4] == r.get("year", start[:4]):
                out.append({"title": self.NAME.format(year=start[:4], nth=r.get("nth", "")), "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{start[:4]}",
                            "start_date": start, "end_date": end, "venue": r.get("venue", ""), "city": r.get("city", ""), "country": r.get("country") or self.COUNTRY})
        ahead = [s for s in out if s["end_date"] >= today.isoformat()]
        return (self.next_one(ahead[:1], html) + ahead[1:] + self.others(html, today)) if ahead else None

    def next_one(self, first: List[Dict[str, Any]], html: str) -> List[Dict[str, Any]]:
        """The next meeting, with the address of its own page if it has one."""
        return first

    def others(self, html: str, today: date) -> List[Dict[str, Any]]:
        return []

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        place(out, shell.get("venue", ""), shell.get("city", ""), shell.get("country", ""))
        out["_location_authoritative"] = True
        return self.details(shell, html, url, out)

    def details(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        where = ", ".join(x for x in (shell.get("venue"), shell.get("city")) if x)
        out["description"] = f"The {shell['start_date'][:4]} meeting of the {self.ORGANISER}" + (f", at the {where}." if shell.get("venue") else f", in {where}." if where else ".")
        return None

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        return one_year(event, html)


class AACPDMExtractor(MeetingsAhead):
    SOCIETY, SPECIALTY, ORGANISER = "AACPDM", "Paediatrics", "American Academy for Cerebral Palsy and Developmental Medicine"
    ROOT = "https://www.aacpdm.org"
    LISTING_URL = ROOT + "/events/upcoming-events"
    NAME = "AACPDM {nth} Annual Meeting ({year})"
    KNOWN = re.compile(r"(?i)exhibit|lived experience|cancel|refund|networking celebration|pre-conference|^rate: \$|\(plus tax\)")

    def rows(self, lines: List[str]) -> List[Dict[str, str]]:
        out = []
        for name, ln in zip(lines, lines[1:]):
            nth, m = re.fullmatch(r"(\d+(?:st|nd|rd|th)) Annual Meeting", name), re.fullmatch(r"(.+20\d\d) \| (.+?) - ([^,]+), .+", ln)
            if nth and m:
                out.append({"nth": nth[1], "days": m[1], "venue": m[2], "city": m[3]})
        return out

    def next_one(self, first: List[Dict[str, Any]], html: str) -> List[Dict[str, Any]]:
        own = f"/events/{first[0]['start_date'][:4]}/home"
        return [dict(first[0], booking_url=self.ROOT + own, source_url="")] if f'href="{own}"' in html else first

    def others(self, html: str, today: date) -> List[Dict[str, Any]]:
        """Its online courses, each on a page of its own."""
        out = []
        for u in dict.fromkeys(re.findall(r'href="(/professional-opportunities/ecourses/20\d\d-[^"]+)"', html)):
            lines = page_lines(self.get(self.ROOT + u))
            opens, closes = (day_in(next((ln for ln in lines if ln.startswith(w)), ""), today) for w in ("Course Opens:", "Course Closes:"))
            if opens and closes:
                out.append({"title": f"AACPDM {lines[0].split(' | ')[0]}", "booking_url": self.ROOT + u, "start_date": opens.isoformat(), "end_date": closes.isoformat(), "course": True})
            else:
                self.unread.append(self.ROOT + u)
        return out

    @staticmethod
    def event_type(title: str) -> str:
        return "course" if "eCourse" in title else "conference"

    def details(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        year = shell["start_date"][:4]
        if shell.get("course"):
            out["event_format"], lines = "online", page_lines(html)
            out["description"] = next((lines[i] for i in [after(lines, "Course Summary")] if i), "")
            rows = [re.fullmatch(r"(AACPDM Members|Non-AACPDM Members): (\$\d+)", ln) for ln in lines]
            return whole([tier([m[1]], amount(m[2], "USD"), "USD", False, None) for m in rows if m], url)
        if url == self.LISTING_URL:
            return super().details(shell, html, url, out)
        out["description"] = about(page_lines(html))
        hotel, fees = page_lines(self.get(f"{self.ROOT}/events/{year}/hotel-travel")), f"{self.ROOT}/events/{year}/registration"
        at = next((i for i, ln in enumerate(hotel) if ln == shell["venue"]), 0)
        if at and re.search(r" [A-Z]{2} \d{5}$", hotel[at + 2]):
            out["venue_address"] = f"{hotel[at + 1]}, {hotel[at + 2]}"
        out["organiser_url"] = fees
        table = next((t for t in tables(self.get(fees)) if "Base Registration Rates" in plain(t)), "")
        table = re.sub(r"(?is)<tr\b(?:(?!</tr>).)*lived experience.*?</tr>", "", table)          # its one merged cell stands for "contact the office"
        tiers = rate_table(table, date.fromisoformat(shell["start_date"]), "USD", skip=re.compile(r"(?i)exhibitor"),
                           who=lambda c: re.sub(r"\s*\((?:If you plan|Must be).*", "", event_site.label(c)).strip(" /"))
        return whole(tiers, fees)


class AACAPExtractor(MeetingsAhead):
    """Its Psychopharmacology Update Institute and annual meeting programmes sit on studio.m-anage.com, whose robots.txt shuts AI
    readers out: never read, so the institute is left out."""
    SOCIETY, SPECIALTY, ORGANISER = "AACAP", "Child and Adolescent Psychiatry", "American Academy of Child and Adolescent Psychiatry"
    ROOT = "https://www.aacap.org"
    KNOWN_EVENTS = re.compile(r"(?i)advocacy day|legislative conference|2026|psychopharm")
    LISTING_URL = ROOT + "/AACAP/CME_and_Meetings/Future_Annual_Meetings.aspx"
    NAME = "AACAP Annual Meeting {year}"
    FORBIDDEN_HOSTS = ("m-anage.com", "confex.com")

    def rows(self, lines: List[str]) -> List[Dict[str, str]]:
        out = []
        for i, ln in enumerate(lines[:-3]):
            m = re.fullmatch(r"(20\d\d) Annual Meeting", ln)
            if m:
                town = lines[i + 3] if re.search(r", (?:[A-Z]{2}|ON, Canada)$", lines[i + 3]) else ""
                out.append({"year": m[1], "days": lines[i + 1], "venue": lines[i + 2], "city": town.split(",")[0] or ("New York" if lines[i + 2].startswith("New York ") else ""),
                            "country": "Canada" if town.endswith("Canada") else ""})
        return out


class AANPExtractor(MeetingsAhead):
    SOCIETY, SPECIALTY, ORGANISER = "AANP", "Pathology", "American Association of Neuropathologists"
    LISTING_URL = "https://www.neuropath.org/meetings"
    NAME = "AANP {nth} Annual Meeting ({year})"
    KNOWN = re.compile(r"(?i)DSS case|room block|^abstract deadline|\$\s?\d \d")          # "$7 2 5.00" is read as 725
    KNOWN_EVENTS = re.compile(r"(?i)International Congress of Neuropathology|teaching rounds|pre-meeting")

    def rows(self, lines: List[str]) -> List[Dict[str, str]]:
        out = []
        for ln in lines:
            m = re.fullmatch(r"20\d\d \(?(\d+) ?(st|nd|rd|th) ?\)? Meeting [\u2013-] (\w+ \d+-\d+, 20\d\d)[:;] (.+), ([^,]+), ([A-Z]{2})", ln)
            if m:
                out.append({"nth": m[1] + m[2], "days": m[3], "venue": m[4], "city": m[5]})
        return out

    def details(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().details(shell, html, url, out)
        lines, year = page_lines(html), shell["start_date"][:4]
        a = next((i for i, ln in enumerate(lines) if re.match(rf"{year} \d+ ?\w\w Meeting", ln)), None)      # the next meeting: its fees follow
        b = after(lines, "Future Meetings - Save the Date!")
        if a is None or not b or a > b:
            self.KNOWN = re.compile(".")                         # the prices and the abstract day on this page are the next meeting's
            return None
        at, tiers = after(lines, shell["venue"]), []
        if at and re.search(r" [A-Z]{2} \d{5}$", lines[at + 1]):
            out["venue_address"] = f"{lines[at]}, {lines[at + 1]}"
        last = day_in(next((ln for ln in lines[a:b] if ln.startswith("Early-Bird Registration ends")), ""), date.fromisoformat(shell["start_date"]))
        for ln in lines[a:b]:
            m = re.fullmatch(r"(.+?): \$ ?([\d .]+)", ln)
            if m:
                name = re.sub(r"\s*\((?:e\.g\.|must).*\)", "", m[1])
                tiers.append(tier([name, "Early bird" if last else ""], amount("$" + m[2].replace(" ", ""), "USD"), "USD", bool(last), last.isoformat() if last else None))
        return whole(tiers, url)

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """One page for the coming meeting and, under it, those after it: the coming one's part, under its own name."""
        lines, year = page_lines(html), str(event.get("start_date"))[:4]
        a = next((i for i, ln in enumerate(lines) if re.match(rf"{year} \d+ ?\w\w Meeting", ln)), None)
        b = after(lines, "Future Meetings - Save the Date!")
        if a is None or not b or a > b:
            return ""
        return f"<title>{event.get('conference_name')}</title>" + "".join(f"<p>{escape(ln)}</p>" for ln in lines[a:b - 1] if not ln.startswith("DSS Case"))


class ASRMExtractor(MeetingsAhead):
    """The congress and the symposium for nurses, managers and advanced practice providers; the boot camp and the two fellows'
    symposia take invited fellows only."""
    SOCIETY, SPECIALTY, ORGANISER = "ASRM", "Sexual & Reproductive Health", "American Society for Reproductive Medicine"
    ROOT = "https://www.asrm.org"
    LISTING_URL = ROOT + "/news-and-events/upcoming-meetings/"
    KNOWN = re.compile(r"(?i)group discount|save \$|processing fee|room rate|crawl")
    KNOWN_EVENTS = re.compile(r"(?i)boot camp|fellows|other societies|APGO|ESSM|fertility conference|AMA |CREOG|SGO|ACOG|ESHRE|CFAS")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        for u in dict.fromkeys(re.findall(r'href="([^"]*/asrm-20\d\d-landing-page/)"', html)):
            url = urljoin(self.ROOT, u)
            m = re.search(r"will be held (?:\w+ \W? ?\w+, )?(\w+ \d+\s?[-\u2013]\s?\d+, 20\d\d) in ([\w. ]+), [\w ]+, USA", plain(self.get(url)))
            start, end = days(m[1]) if m else (None, None)
            if start:
                out.append({"title": f"ASRM Scientific Congress & Expo {start[:4]}", "booking_url": url, "start_date": start, "end_date": end, "city": m[2], "country": self.COUNTRY})
            else:
                self.unread.append(url)
        lines = page_lines(html)
        start, end = next((d for name, ln in zip(lines, lines[1:]) if name.endswith("Exchange (RISE)") for d in [days(ln)] if d[0]), (None, None))
        page = next((urljoin(self.ROOT, u) for u in re.findall(r'href="([^"]*symposium--exchange-rise/)"', html)), "")
        if start and page:
            own = page_lines(self.get(page))
            town = next((own[i + 1] for i, ln in enumerate(own[:-1]) if days(ln)[0] == start and re.fullmatch(r"[A-Z][\w. ]+, [A-Z]{2}", own[i + 1])), "")
            out.append({"title": f"ASRM Reproductive Interprofessional Symposium & Exchange (RISE) {start[:4]}", "booking_url": page, "source_url": f"{page}#{start[:4]}",
                        "start_date": start, "end_date": end, "city": town.split(",")[0], "country": self.COUNTRY, "rise": True})
        return out or None

    def details(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        out["description"] = next((ln for ln in lines if re.match(r"The meetings of the ASRM Association|ASRM 20\d\d invites you", ln)), "")
        shop = next(iter(re.findall(r'href="(https://store\.asrm\.org/Meet/MeetingDetails/productId/\d+)"', html)), "")
        if not shell.get("rise") or not shop:
            return None
        lines = page_lines(self.get(shop))                       # the shop's page: hotel, list price, member price
        if not any(shell["start_date"] == days(ln.replace(" To ", " - "))[0] for ln in lines):
            return None
        out["organiser_url"] = shop
        out["venue_name"] = next((m[1] for ln in lines for m in [re.fullmatch(r"Location: (.+?) \| .+", ln)] if m), "")
        got = [(name, amount(lines[i], "USD")) for name, head in (("Non-member", "List Price"), ("ASRM member", "Member Price")) for i in [after(lines, head)] if i]
        return whole([tier([name], price, "USD", False, None) for name, price in got], shop) if len(got) == 2 and all(p for _, p in got) else None


class ASTMHExtractor(MeetingsAhead):
    """The price page keeps last year's meeting until the next one's prices are out: it names its year."""
    SOCIETY, SPECIALTY, ORGANISER = "ASTMH", "Infectious Disease", "American Society of Tropical Medicine and Hygiene"
    ROOT = "https://www.astmh.org/annual-meeting"
    LISTING_URL = ROOT + "/past-meeting"
    NAME = "ASTMH Annual Meeting {year}"
    KNOWN_EVENTS = re.compile(r"(?i)community event|deadline|challenge")

    def rows(self, lines: List[str]) -> List[Dict[str, str]]:
        out = []
        for i, ln in enumerate(lines[:-3]):
            m = re.fullmatch(r"(20\d\d) Annual Meeting", ln)
            if m:
                out.append({"year": m[1], "days": re.sub(r"\s*\(.*", "", lines[i + 1]), "venue": lines[i + 2], "city": lines[i + 3].split(",")[0]})
        return out

    def next_one(self, first: List[Dict[str, Any]], html: str) -> List[Dict[str, Any]]:
        return [dict(first[0], main=True)]

    def details(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().details(shell, html, url, out)
        if not shell.get("main"):
            return None
        fees = self.ROOT + "/registration"
        page = self.get(fees)
        if f"ASTMH {shell['start_date'][:4]} Registration" not in plain(page):
            self._opened.pop(fees, None)                         # last year's page: nothing on it is this meeting's
            return None
        out["organiser_url"] = fees
        table = next((t for t in tables(page) if "Regular Member" in plain(t)), "").replace("Through ", "until ").replace("Beginning ", "from ")
        return whole(rate_table(table, date.fromisoformat(shell["start_date"]), "USD"), fees)

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """The list of meetings links to dozens of old abstract books, and not to the page with the next meeting's abstract dates, which names its year."""
        return one_year(event, re.sub(r'href="[^"]*cloudfront[^"]*"', "", html)) + ('<a href="/annual-meeting/abstracts-and-education">Abstracts</a>' if "past-meeting" in url else "")


class ICOMSExtractor(SocietyReader):
    """The society's calendar holds other bodies' courses; its own conference, every two years, has this site."""
    SOURCE_TYPE = "single_congress"
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "IAOMS", "Oral and Maxillofacial Surgery", "International Association of Oral and Maxillofacial Surgeons", "USD"
    ROOT = "https://icoms.joynconference.com/conference"
    LISTING_URL = ROOT + "/home"
    KNOWN = re.compile(r"(?i)accompanying|implantology|master class|gala|luncheon|walk/run|5K|tour|refund|administrative fee|add-on|dinner|cancel|^US\$(?:379|490)$")
    OTHER_FEES = re.compile(r"(?i)networking events & add-ons")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines = page_lines(html)
        for i, ln in enumerate(lines[:-2]):
            start, end = days(ln) if re.fullmatch(r"\w+ \d+\s?[\u2013-]\s?\d+, 20\d\d", ln) else (None, None)
            at = next((m for x in lines[i + 1:i + 3] for m in [re.fullmatch(r"(.+?) ([A-Z]\w+), ([A-Z]\w+)", x)] if m), None)
            if start and at:
                return [{"title": f"International Conference on Oral and Maxillofacial Surgery (ICOMS) {start[:4]}", "booking_url": self.LISTING_URL,
                         "source_url": f"{self.LISTING_URL}#{start[:4]}", "start_date": start, "end_date": end, "city": at[2], "country": at[3]}]
        return None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        fees, year = self.ROOT + "/registration", shell["start_date"][:4]
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, fees
        lines = page_lines(self.get(self.ROOT + "/venue-and-travel"))
        at = after(lines, "Congress Venue")
        place(out, lines[at] if at else "", shell["city"], shell["country"])
        hall = next((i for i, ln in enumerate(lines) if at and i > at and ln == lines[at] and re.match(r"\d{5} ", lines[i + 2])), 0)
        if hall:
            out["venue_address"] = f"{lines[hall + 1]}, {lines[hall + 2]}"
        out["description"] = next((ln for ln in page_lines(self.get(self.ROOT + "/about-icoms")) if re.match(r"The \d+\w\w International Conference on", ln)), "")
        page = self.get(fees)
        table = next((t for t in tables(page) if plain(t).startswith("Registration Category")), "")
        rows, tiers = event_site._grid(table) if table and f"ICOMS {year}" in plain(page) else [], []
        for r in rows[1:]:
            name = re.sub(r"[*\u2020\u2021]", "", event_site.label(r[0])).strip()
            if re.match(r"Accompanying|Implantology", name):
                continue
            name = re.sub(r"\s*Low & lower-middle income countries", " from a low- or lower-middle-income country", re.sub(r"(Residents)\s*IAOMS members", r"\1, IAOMS members", name))
            for i, (head, cell) in enumerate(zip(rows[0][1:], r[1:])):
                price, when = amount(plain(cell).replace("US$", "$"), "USD"), re.match(r"(Early Bird|Regular|Late / On-Site)", plain(head))
                if price is None or not when:
                    return None
                last = day_in(plain(head), date.fromisoformat(shell["start_date"])) if i == 0 else None
                tiers.append(tier([name, when[1]], price, "USD", i == 0, last.isoformat() if last else None))
        return whole(tiers, fees)

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        return one_year(event, html)


class IFSSHExtractor(SocietyReader):
    """Days and towns from the federation's own two pages; the congress sites ask for a human check, so they are linked, not read."""
    SOCIETY, SPECIALTY, ORGANISER = "IFSSH", "Hand Surgery", "International Federation of Societies for Surgery of the Hand"
    ROOT = "https://www.ifssh.info"
    LISTING_URL = ROOT + "/triennial-congresses.php"
    COURSE_URL = ROOT + "/mid-term-course.php"
    COUNTRIES = {"Singapore": "Singapore"}
    KNOWN_EVENTS = re.compile(r"(?i)2031")                         # "dates TBC"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        for page, url, title in ((html, self.LISTING_URL, "IFSSH Triennial Congress"), (self.get(self.COURSE_URL), self.COURSE_URL, "IFSSH Mid-Term Course in Hand Surgery")):
            lines = page_lines(page)
            for i, ln in enumerate(lines[:-2]):
                start, end = days(re.sub(r"(?<=[a-z]),(?= 20\d\d)", "", ln)) if re.search(r"\d.*20\d\d$", ln) else (None, None)
                if not start or end < today.isoformat():
                    continue
                town = next((x for x in lines[i + 1:i + 3] if not re.search(r"\d|www\.", x)), "")
                site = next((x for x in lines[i + 1:i + 5] if x.startswith("www.")), "")
                city, _, country = town.partition(", ")
                out.append({"title": f"{title} {start[:4]}", "booking_url": url, "source_url": f"{url}#{start[:4]}", "start_date": start, "end_date": end, "city": city,
                            "country": country or self.COUNTRIES.get(city, ""), "site": f"https://{site}/" if site else ""})
        return out or None

    @staticmethod
    def event_type(title: str) -> str:
        return "course" if "Course" in title else "conference"

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, shell["site"] or url
        place(out, city=shell["city"], country=shell["country"])
        out["_location_authoritative"] = True
        out["description"] = f"The {self.ORGANISER} holds its {shell['title'][6:-5].lower()} in {shell['city']} in {shell['start_date'][:4]}."
        return None


class IHPBAExtractor(SocietyReader):
    """The world congress every two years, from the association's own page; its regional congresses are the regional bodies' own."""
    SOCIETY, SPECIALTY, ORGANISER = "IHPBA", "General Surgery", "International Hepato-Pancreato-Biliary Association"
    LISTING_URL = "https://www.ihpba.org/education-resources/world-congress/"
    OTHER_URL = "https://www.ihpba.org/education-resources/other-meetings/"
    FORBIDDEN_HOSTS = ("ihpbacongress.org",)
    KNOWN_EVENTS = re.compile(r"(?i)A-?H?PHPBA|AHPBA|webinar|chapter")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        for name, ln in zip(lines, lines[1:]):
            m = re.fullmatch(r"(\d+(?:st|nd|rd|th)) World Congress [-\u2013] (.+)", name)
            start, end = days(ln) if m else (None, None)
            if not start:
                continue
            hall = re.fullmatch(r"(.+?) \(Location: (.+)\)", m[2])
            city, _, country = m[2].partition(", ")
            if hall:                                             # "The Netherlands (Location: RAI Amsterdam)"
                city, country = hall[2].split(" ")[-1], hall[1].replace("The ", "")
            out.append({"title": f"IHPBA {m[1]} World Congress ({start[:4]})", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{start[:4]}",
                        "start_date": start, "end_date": end, "venue": hall[2] if hall else "", "city": city, "country": country})
        return out + self.endorsed() if out else None

    def endorsed(self) -> List[Dict[str, Any]]:
        """Its table of other meetings (dates / event / place / web site): the ones held in the UK."""
        html, out = self.get(self.OTHER_URL), []
        rows = [re.findall(r"(?is)<td\b[^>]*>(.*?)</td>", r) for t in tables(html) for r in re.findall(r"(?is)<tr\b.*?</tr>", t)]
        rows = [r for r in rows if len(r) == 4]
        if ["Dates", "Event", "Location"] not in [[plain(c) for c in r[:3]] for r in rows]:
            self.unread.append(self.OTHER_URL)
        for row in rows:
            name, (start, end), (hall, _, city) = plain(row[1]), days(plain(row[0])), plain(row[2]).rpartition(", ")
            if start and city.lower() in _UK_PLACES:
                site = next((u for _t, u in links(row[3], self.OTHER_URL)), self.OTHER_URL)
                out.append({"title": name, "booking_url": site, "source_url": f"{self.OTHER_URL}#{start}", "start_date": start, "end_date": end, "venue": hall,
                            "city": city, "country": "United Kingdom", "endorsed": True})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        place(out, shell["venue"], shell["city"], shell["country"])
        if shell.get("endorsed"):
            out["organiser_name"], out["organiser_url"] = None, shell["booking_url"]
            out["_location_authoritative"] = True
            out["description"] = f"{shell['title']}, {shell['venue']}, {shell['city']}: a meeting listed by the {self.ORGANISER}."
            return None
        out["_location_authoritative"] = True
        out["description"] = f"The world congress of the {self.ORGANISER}, held every two years: in {shell['city']} in {shell['start_date'][:4]}."
        return None

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        return one_year(event, html)


class NAMEExtractor(MeetingsAhead):
    SOCIETY, SPECIALTY, ORGANISER = "NAME", "Forensic Pathology", "National Association of Medical Examiners"
    LISTING_URL = "https://www.thename.org/future-meetings"
    NAME = "NAME Annual Meeting {year}"
    INTERIM_URL = "https://www.thename.org/future-interim-meetings"
    KNOWN_EVENTS = re.compile(r"(?i)webinar")

    def rows(self, lines: List[str]) -> List[Dict[str, str]]:
        out = []
        for i, ln in enumerate(lines[:-3]):
            m = re.fullmatch(r"(20\d\d) Annual Meeting", ln)
            at = next((j for j in range(i + 1, min(i + 4, len(lines) - 2)) if re.search(r"20\d\d \(", lines[j])), None) if m else None
            if at and re.fullmatch(r"[A-Z][\w. ]+, [A-Z][\w ]+", lines[at + 2]):
                out.append({"year": m[1], "days": re.sub(r"\s*\(.*", "", lines[at]), "venue": lines[at + 1], "city": lines[at + 2].split(",")[0]})
        return out

    def others(self, html: str, today: date) -> List[Dict[str, Any]]:
        """Half a day online every April, on a page of their own: name and subject / day."""
        lines, out = page_lines(self.get(self.INTERIM_URL)), []
        if not any("held virtually" in ln for ln in lines):
            self.unread.append(self.INTERIM_URL)
            return []
        for name, ln in zip(lines, lines[1:]):
            m, (start, end) = re.fullmatch(r"NAME (20\d\d) Interim Meeting: (.+)", name), days(ln)
            if m and start and start[:4] == m[1]:
                out.append({"title": f"NAME Interim Meeting {m[1]}: {m[2]}", "booking_url": self.INTERIM_URL, "source_url": f"{self.INTERIM_URL}#{m[1]}", "start_date": start,
                            "end_date": end, "subject": m[2]})
        return out

    def details(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        if not shell.get("subject"):
            return super().details(shell, html, url, out)
        out["event_format"] = "online"
        out["description"] = f"The {shell['start_date'][:4]} interim meeting of the {self.ORGANISER}, held online. Subject: {shell['subject']}."
        return None
