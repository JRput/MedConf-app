"""Masterlist v2, fourth round, fifth part: societies outside Europe whose site rules restrict copying and that the owner added by name on
1 January 2027; January to June. See world_list_1."""
import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from . import event_site
from .europe_congresses import amount
from .event_site import FeeRead, page_lines, plain, tier
from .main_list_3 import days
from .society_reader import in_reach, tables, whole
from .world_list_1 import Also, Listed, Meeting, Page, rates, rows_of, us_days
from .world_societies import place


class ASTSExtractor(Listed):
    """The list gives each event's first day; the last day and the place are on the event's own page. Left out: advocacy day and other bodies' events."""
    SOCIETY, SPECIALTY, ORGANISER = "ASTS", "Transplantation", "American Society of Transplant Surgeons"
    LISTING_URL = "https://www.asts.org/events-meetings"
    SYMPOSIUM = LISTING_URL + "/winter-symposium"
    COUNTRY = "United States"
    LINK = re.compile(r'href="([^"]*/events-landing/(20\d\d)/(\d\d)/(\d\d)/default-calendar/([^"]+?))\s*"')
    OWN = re.compile(r"winter-symposium|american-transplant-congress|fellows-symposium")
    PLACE = re.compile(r"at (?:the )?(?P<hall>[^\n]+? Center) in (?P<city>[^\n,]+), [A-Z]{2}\.?$|^(?P<inn>[^\n,]+), (?P<street>\d+ [^\n,]+), (?P<town>[^\n,]+), [A-Z]{2} \d{5}$|^Location: (?P<hotel>[^\n(]+?) \((?P<place>[^\n,]+), [A-Z]{2}\)$", re.M)
    SKIP = re.compile(r"Guest Only")
    KNOWN_EVENTS = re.compile(r"IPTA|\b203[12]\b|Late-Breaking")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, links = [], dict.fromkeys(m.groups() for m in self.LINK.finditer(html))
        for url, y, mo, d, slug in links:
            start = f"{y}-{mo}-{d}"
            if not self.OWN.search(slug):
                self.left_out.append((start, start))
                continue
            if start < today.isoformat() or not in_reach(start, today):
                continue
            url = url if url.startswith("http") else "https://www.asts.org" + url
            text = "\n".join(page_lines(self.get(url)))
            when = re.search(r"^(\d+ \w+), (20\d\d)(?: at [^\n-]*)?-(\d+ \w+), (20\d\d)\b", text, re.M)
            end = days(f"{when[3]} {when[4]}")[0] if when else None
            first = days(f"{when[1]} {when[2]}")[0] if when else None
            if first and abs(date.fromisoformat(first) - date.fromisoformat(start)).days == 1:       # an evening start puts the next day in the address
                start = first
            if first != start:
                self.unread.append(f"no last day read for {slug} {y}")
            at = self.PLACE.search(text)
            name = "American Transplant Congress" if "congress" in slug else "ASTS Winter Symposium" if "winter" in slug else "ASTS Fellows Symposium"
            out.append({"title": f"{name} {y}", "booking_url": url, "source_url": url, "start_date": start, "end_date": end or start, "hall": at and (at["hall"] or at["inn"] or at["hotel"]) or "", "city": at and (at["city"] or at["town"] or at["place"]) or "",
                        "country": self.COUNTRY if at else "", "street": at and at["street"] or ""})
        return out if links else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        start, got = date.fromisoformat(shell["start_date"]), None
        self.KNOWN = re.compile(r"Guest|^\$(?:175|50)\b" if shell["start_date"].startswith("2027") else r"\$")   # later symposia link to the prices of 2027
        if "Winter" in shell["title"]:
            page = self.get(self.SYMPOSIUM)
            lines = page_lines(page)
            at = re.search(rf"^{start:%B} {start.day}-\d+, {start.year}\n([^\n]+)\n([^\n,]+), [A-Z]{{2}}$", "\n".join(lines), re.M)
            if at:
                shell = {**shell, "hall": at[1], "city": at[2], "country": self.COUNTRY}
                text = "\n".join(lines)
                last = [re.search(rf"^{n} Rate: [^\n]* [-\u2013] (\w+ \d+, 20\d\d)$", text, re.M) for n in ("Early", "Regular")]
                fees = next((t for t in tables(page) if "Registration Type" in plain(t)), "")
                got = whole(rates(fees, start, skip=self.SKIP, heads=[f"Early Rate until {last[0][1]}", "Regular Rate", "Late Rate"]) if all(last) else [], self.SYMPOSIUM)
        super().read(shell, html, url, out)
        if shell.get("street"):
            out["venue_address"] = f"{shell['street']}, {shell['city']}"
        if got:
            out["organiser_url"] = self.SYMPOSIUM
            out["description"] = next((ln for ln in lines if ln.startswith("The Winter Symposium is our premier event")), "")
        else:
            out["organiser_url"] = shell["booking_url"]
        return got


class STSExtractor(Listed):
    """Webinars show one "Date"; the list's "Event dates" are meetings. Left out: the leadership course and the members' advocacy days."""
    SOCIETY, SPECIALTY, ORGANISER = "STS", "Cardiothoracic Surgery", "Society of Thoracic Surgeons"
    KNOWN_EVENTS = re.compile(r"further page|Advocacy|\| 8 a\.m\.|(?i:webinar)|Feb 11, 2027")
    LISTING_URL = "https://www.sts.org/calendar-of-events"
    COUNTRY = "United States"
    ROW = re.compile(r"^(?P<title>[^\n]+)\n[^\n]+\nEvent dates\n(?P<when>[A-Z]\w+ \d+(?:\u2013(?:[A-Z]\w+ )?\d+)?, 20\d\d)\nLocation\n(?P<city>[^\n,]+)(?:, (?P<country>[^\n]+))?$", re.M)
    OWN = re.compile(r"^(?:\d+\w\w |20\d\d )?STS (?:Annual Meeting|Coding Workshop|Workshop)")
    LANDS = {"California": "United States", "GA": "United States"}
    PAGES = {"Annual Meeting": Page(LISTING_URL + "/63rd-sts-annual-meeting", says="{year}", about="The premier annual event in cardiothoracic surgery", hall="San Diego Convention Center"),
             "Coding Workshop": Page(LISTING_URL + "/2027-sts-coding-workshop", about="The STS 2027 Coding Workshop", form="online",
                                     rows=re.compile(r"\n(?P<who>Member/Employee|Non-member)\n(?P<a>\$\d+)\n(?P<b>\$\d+)(?=\n)"),
                                     periods=(("Early Bird", r"Early bird rates are available until (\w+\.? \d+, 20\d\d)"), ("Standard", ""))),
             "Robotic": Page(LISTING_URL + "/2027-sts-workshop-robotic-thoracic-surgery", about="Featuring didactic lectures")}

    def title(self, m: "re.Match[str]", start: str) -> str:
        return re.sub(r"^(?:20\d\d |\d+\w\w )", "", m["title"])

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        got = super().read(shell, html, url, out)
        if "Workshop" in shell["title"]:
            out["event_type"] = "course"
        return got


class TROGExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "TROG", "Clinical Oncology", "TROG Cancer Research"
    LISTING_URL, FEES, VENUE = "https://www.trogasm.com.au/", "https://www.trogasm.com.au/registration", "https://www.trogasm.com.au/venue"
    TITLE = "TROG Annual Scientific Meeting {year}"
    DAYS = re.compile(r"to be held from (?P<when>\d+\u2013\d+ \w+ 20\d\d) at Wrest Point")
    CITY, COUNTRY, HALL, ADDRESS, CURRENCY = "Hobart", "Australia", "Wrest Point", "410 Sandy Bay Rd, Sandy Bay TAS 7005", "AUD"
    ABOUT, TABLES = "The ASM is an important opportunity", ("", "", None)
    KNOWN = re.compile(r"(?i)^additional |\$(?:95|195)\b")


class APAOExtractor(Meeting):
    """The congress of 2028 is on the academy's own calendar, among other bodies' meetings."""
    SOCIETY, SPECIALTY, ORGANISER = "APAO", "Ophthalmology", "Asia-Pacific Academy of Ophthalmology"
    LISTING_URL, FEES, VENUE = "https://2027.apaophth.org/", "https://2027.apaophth.org/registration/", "https://2027.apaophth.org/congress-venue/"
    CALENDAR = "https://apaophth.org/congress/calendar/"
    TITLE = "Asia-Pacific Academy of Ophthalmology Congress {year}"
    DAYS = re.compile(r"held (?:from )?(?P<when>March \d+[-\u2013]\d+, 20\d\d)")
    CITY, COUNTRY, HALL, ADDRESS = "Singapore", "Singapore", "Suntec Singapore Convention & Exhibition Centre", "1 Raffles Boulevard, Singapore 039593"
    ABOUT, SKIP = "Under the theme", re.compile(r"^(?:Exhibitors|Accompanying|Visitors)")
    NEXT = re.compile(r"^(?:APAO|The \d+\w\w Asia-Pacific Academy of Ophthalmology Congress \(APAO) (20\d\d)\)?\n([^\n]+?)(?:, ([^\n]+))?\n(\w+ \d+ ?[-\u2013] ?(?:\w+ )?\d+, 20\d\d)$", re.M)
    KNOWN = re.compile(r"(?i)administrat(?:ion|ive) fee|^Exhibitors|^Accompanying|^Visitors|^USD (?:150|200|220|20)\b|USD ?(?:150|200|220|20)\b|^(?:150|200|220|20)$")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        return [{**t, "tier_label": re.sub(r" \u0394| \(From (economies[^)]*)\)", lambda m: f" ({m[1]})" if m[1] else "", t["tier_label"])} for t in
                super().tickets(re.sub(r"Registration Fee \(in USD\)", "", html), start)]

    def more_events(self, html: str, today: date) -> List[Dict[str, Any]]:
        out = []
        for m in self.NEXT.finditer("\n".join(page_lines(self.get(self.CALENDAR)))):
            start, end = days(m[4])
            if start and start[:4] not in self.LISTING_URL and start >= today.isoformat() and in_reach(start, today):
                out.append({"title": self.TITLE.format(year=m[1]), "booking_url": self.CALENDAR, "source_url": f"{self.CALENDAR}#{m[1]}", "start_date": start, "end_date": end, "hall": "", "city": m[2], "country": m[3] or ""})
        return out


class AAPHDExtractor(Meeting):
    """The conference's own site asks for a human check, so its prices can't be read."""
    SOCIETY, SPECIALTY, ORGANISER = "AAPHD", "Dentistry", "American Association of Public Health Dentistry"
    KNOWN_EVENTS = re.compile(r"Weekend workshops|Professor, |P[MT] ET")
    LISTING_URL = "https://www.aaphd.org/events/nohc.html"
    VENUE = LISTING_URL
    TITLE = "National Oral Health Conference {year}"
    DAYS = re.compile(r"Conference (?P<when>April \d+\u2013\d+, 20\d\d)")
    CITY, HALL, ABOUT = "St. Louis", "Hyatt Regency St. Louis at the Arch", "The National Oral Health Conference is co-sponsored"


class ANZGOGExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "ANZGOG", "Gynaecological Oncology", "Australia New Zealand Gynaecological Oncology Group"
    LISTING_URL = "https://www.anzgogasm.org.au/"
    TITLE, ABOUT = "ANZGOG Annual Scientific Meeting {year}", "Progress in gynaecological cancer depends"
    DAYS = re.compile(r"in Adelaide from (?P<when>\d+ to \d+ \w+ 20\d\d)")
    CITY, COUNTRY, CURRENCY = "Adelaide", "Australia", "AUD"


class ASPIREExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "ASPIRE", "Obstetrics & Gynaecology", "Asia Pacific Initiative on Reproduction"
    KNOWN_EVENTS = re.compile(r"Operating dates")
    LISTING_URL, FEES = "https://aspire2027.com/", "https://aspire2027.com/registration/"
    VENUE = LISTING_URL
    TITLE = "ASPIRE Congress {year}"
    DAYS = re.compile(r"will take place from (?P<when>\d+ to \d+ \w+ 20\d\d) at PACIFICO")
    CITY, COUNTRY, HALL, ABOUT = "Yokohama", "Japan", "PACIFICO Yokohama North", "Under the theme"
    KNOWN = re.compile(r"(?i)luncheon|^USD 20$|cancellation fee|trade visitor|accompanying|USD (?:110|540|640|700)\b|Membership Bundle|Add-on")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        main = next((t for t in tables(html) if "Registration Categories" in plain(t)), "")
        extra = next((t for t in tables(html) if "Fees for Pre-Congress Courses" in plain(t)), "")
        out = rates(re.sub(r"(?i)sign up to be an aspire member.*?(?=</t[dh]>)", "", main, flags=re.S), start, skip=re.compile(r"^(?:Trade Visitor|Accompanying|Main Congress & 1-Year)"))
        more = rates(re.sub(r"(The Laboratory) of 2030", r"\1", extra), start, skip=re.compile("Add-on"), group="Pre-Congress Course", who=lambda c: re.sub(r"^\d$", "", plain(c)))
        return out + more if out and more else []


class ASPHOExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "ASPHO", "Haematology", "American Society of Pediatric Hematology/Oncology"
    KNOWN_EVENTS = re.compile(r"^2028 Conference$|\| (?:Mon|Tues|Wednes|Thurs|Fri)day, \w+ \d+, 20\d\d \||^(?:Mon|Tues|Wednes|Thurs|Fri)day, \w+ \d+, 20\d\d$")
    LISTING_URL = FEES = "https://aspho.org/meetings/conference/2027-conference/registration"
    REVIEW = "https://aspho.org/meetings/review-course/2027-review-course/2027-review-course"
    HOTEL = "https://aspho.org/meetings/conference/2027-conference/2027-hotel-and-travel"
    VENUE = HOTEL
    TITLE, ABOUT = "ASPHO Conference {year}", "Cancer and blood disorders know no borders"
    DAYS = re.compile(r"\n(?P<when>May \d+-\d+, 20\d\d) \| Montr\u00e9al")
    ALSO = (Also("https://aspho.org/meetings/conference/overview", r"2028 ASPHO Conference\n\w+day, (?P<when>\w+ \d+ - \d+, 20\d\d)\nOregon Convention Center", "ASPHO Conference {year}", "Portland", "Oregon Convention Center"),)
    CITY, COUNTRY, HALL = "Montr\u00e9al", "Canada", "Palais des Congr\u00e8s de Montr\u00e9al"
    PRICE = re.compile(r"^(?P<who>[^\n$]+?),? (?P<a>\$[\d,]+),? \( ?Increases (?P<b>\$[\d,]+) on (\w+ \d+) ?\)$", re.M)
    KNOWN = re.compile(r"(?i)processing fee|MOC post-test|luncheon|academy, |dinner, |clinical conundrums|save (?:up to )?\$|^Rate: |printed syllabus|self-assessment")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        text, out = "\n".join(page_lines(html)), []
        ends = re.search(r"Register by (\w+ \d+) to save", text)
        last = us_days(ends[1], start)[0].isoformat() if ends else None
        for m in self.PRICE.finditer(text):
            group = "International" if "economy" in m["who"] else "Nonmembers" if m.start() > text.find("\nNONMEMBERS\n") else "Members"
            out += [tier([group, m["who"], name], float(m[k].strip("$").replace(",", "")), "USD", k == "a", last if k == "a" else None) for k, name in (("a", "Early"), ("b", "Regular"))]
        return out if last and len(out) == 2 * len(re.findall(r"Increases \$", text)) else []

    def more_events(self, html: str, today: date) -> List[Dict[str, Any]]:
        m = re.search(r"Review Course will take place (\w+ \d+-\d+, 20\d\d) , in a virtual format", "\n".join(page_lines(self.get(self.REVIEW))))
        start, end = days(m[1]) if m else (None, None)
        return super().more_events(html, today) + [{"title": f"ASPHO Review Course {start[:4]}", "booking_url": self.REVIEW, "source_url": self.REVIEW, "start_date": start, "end_date": end, "hall": "", "city": "", "country": ""}] if start else []

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        if shell.get("also") is not None:
            return super().other(shell, html, url, out)
        lines = page_lines(self.get(self.REVIEW))
        out["event_format"], out["event_type"], out["organiser_url"] = "online", "course", self.REVIEW
        out["description"] = next((ln for ln in lines if re.match(r"The 20\d\d ASPHO Review Course will take place", ln)), "")
        self.ABOUT_ON_PAGE, start = False, date.fromisoformat(shell["start_date"])
        return whole(rows_of("\n".join(lines), re.compile(r"^(?P<who>ASPHO Members|Nonmembers): (?P<a>\$[\d,]+) \((?P<b>\$[\d,]+) after", re.M), (("Early Bird", r"Register by (\w+ \d+, 20\d\d) for"), ("Regular", "")), start), self.REVIEW)


class ASRAExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "ASRA", "Anaesthetics", "American Society of Regional Anesthesia and Pain Medicine"
    LISTING_URL = "https://asra.com/events-education/ra-acute-meeting"
    VENUE, FEES = LISTING_URL, LISTING_URL + "/register"
    COURSE = "https://asra.com/events-education/courses/ugra"
    TITLE = "Annual Regional Anesthesiology and Acute Pain Medicine Meeting {year}"
    ALSO = (Also("https://asra.com/events-education/pain-medicine-meeting", r"Annual Pain Medicine Meeting\n(?P<when>\w+ \d+-\d+, 20\d\d)\nAtlanta Marriott Marquis", "ASRA Annual Pain Medicine Meeting {year}", "Atlanta", "Atlanta Marriott Marquis"),)
    DAYS = re.compile(r"Acute Pain Medicine Meeting\n(?P<when>\w+ \d+-\d+, 20\d\d)\nMarriott Marquis Houston")
    CITY, HALL, ABOUT = "Houston", "Marriott Marquis Houston", "Our meeting theme"
    SKIP, UPTO = re.compile(r"Exhibitor|Faculty"), "Special Events"
    KNOWN = re.compile(r"(?i)exhibitor|faculty|guest ticket|workshop|PBLD|specimen dissection|cancell|^(?:US)?\$(?:220|480|30|25|15|275|35|1,000)(?:\.00)?\b")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        out = super().tickets(html, start)
        return [{**t, "tier_label": re.sub(r" \((?:residing|PA, NP)[^)]*\)", "", t["tier_label"])} for t in out]

    def more_events(self, html: str, today: date) -> List[Dict[str, Any]]:
        m = re.search(r"Ultrasound-Guided Regional Anesthesia Course\n(\w+ \d+-\d+, 20\d\d) \| ([^\n]+)", "\n".join(page_lines(self.get(self.COURSE))))
        start, end = days(m[1]) if m else (None, None)
        return super().more_events(html, today) + [{"title": f"ASRA Ultrasound-Guided Regional Anesthesia Course {start[:4]}", "booking_url": self.COURSE, "source_url": self.COURSE, "start_date": start, "end_date": end, "hall": m[2], "city": m[2].split(" at ")[-1],
                 "country": self.COUNTRY}] if start else []

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().other(shell, html, url, out)
        if shell.get("also") is not None:
            return None
        out["event_type"], out["organiser_url"] = "course", self.COURSE
        out["description"] = next((ln for ln in page_lines(self.get(self.COURSE)) if re.search(r"(?i)\b(?:course|workshop)\b.{60,}", ln)), "")
        return whole(rates(next((t for t in tables(self.get(self.COURSE + "/register")) if "$" in plain(t)), ""), date.fromisoformat(shell["start_date"]), skip=re.compile("Anatomy Lab")), self.COURSE + "/register")


class AANEMExtractor(Meeting):
    """The annual meeting's page still shows the prices of 2026."""
    SOCIETY, SPECIALTY, ORGANISER = "AANEM", "Neurology", "American Association of Neuromuscular & Electrodiagnostic Medicine"
    LISTING_URL = "https://www.aanem.org/meetings/annual-meeting"
    ULTRA = "https://www.aanem.org/meetings/ultraemg"
    FUTURE = "https://www.aanem.org/meetings/future-annual-meetings"
    TITLE, CITY = "AANEM Annual Meeting {year}", "San Antonio"
    DAYS = re.compile(r"(?P<when>October \d+\s?[-\u2013]\s?\d+, 20\d\d)")

    def more_events(self, html: str, today: date) -> List[Dict[str, Any]]:
        text = "\n".join(page_lines(self.get(self.ULTRA)))
        m, at = re.search(r"^UltraEMG 20\d\d\n(\w+ \d+-\d+, 20\d\d)$", text, re.M), re.search(r"at the (Sonesta (Fort Lauderdale) Beach Hotel)", text)
        start, end = days(m[1]) if m else (None, None)
        later = []
        for kind, when, city, land in re.findall(r"^20\d\d AANEM (UltraEMG|Annual Meeting)\n(\w+ \d+ to \d+, 20\d\d)\n([^\n,]+), ([^\n]+)$", "\n".join(page_lines(self.get(self.FUTURE))), re.M):
            first, last = days(when.replace(" to ", "-"))
            if first and first > (start if kind == "UltraEMG" and start else f"{self.when(html)[1]}") and in_reach(first, today):
                later.append({"title": f"AANEM {kind} {first[:4]}", "booking_url": self.FUTURE, "source_url": f"{self.FUTURE}#{kind.split()[0].lower()}-{first[:4]}", "start_date": first, "end_date": last, "hall": "", "city": city,
                              "country": land if land == "Canada" else self.COUNTRY})
        return later + [{"title": f"AANEM UltraEMG {start[:4]}", "booking_url": self.ULTRA, "source_url": self.ULTRA, "start_date": start, "end_date": end, "hall": at[1] if at else "", "city": at[2] if at else "", "country": self.COUNTRY if at else ""}] if start else []

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().other(shell, html, url, out)
        if shell["booking_url"] != self.ULTRA:
            out["organiser_url"] = self.FUTURE
            out["event_type"] = "course" if "UltraEMG" in shell["title"] else "conference"
            return None
        fees = self.get(self.ULTRA + "/register")
        out["event_type"], out["organiser_url"] = "course", self.ULTRA
        out["description"] = next((ln for ln in page_lines(self.get(self.ULTRA)) if ln.startswith("Enhance your knowledge of ultrasound")), "")
        return whole(rates(next((t for t in tables(fees) if "$" in plain(t)), ""), date.fromisoformat(shell["start_date"])), self.ULTRA + "/register")


class AAPDExtractor(Listed):
    """State and district courses are other bodies'. The prices of the yearly session are on its booking site."""
    SOCIETY, SPECIALTY, ORGANISER = "AAPD", "Dentistry", "American Academy of Pediatric Dentistry"
    KNOWN_EVENTS = re.compile(r"SSPD|FAPD|CSPD|POHAC|Advocacy|January 15-17, 2027|March 11-14, 2027")
    LISTING_URL = "https://www.aapd.org/education/meetings-calendar-aapd/"
    ROW = re.compile(r"^(?P<title>AAPD 20\d\d|Qualifying Exam Prep Course|Joint Faculty of Dentistry RCSI / AAPD Conference)\n(?P<when>\w+ \d+-\d+, 20\d\d)$", re.M)
    FEES, HALL = "https://www.aapd.org/education/aapd-2027/registration-housing/", "Gaylord National Resort & Convention Center"
    GUESTS = re.compile(r"Adult Guest|Child")
    PLACE = re.compile(r"^(?:\w+ \d+-\d+, 20\d\d \| |AAPD 20\d\d will be taking place in |Location\n(?:(?P<hall>[^\n]+)\n(?P<street>\d+ [^\n]+)\n)?)(?P<city>[A-Z][^\n,|]+),? (?P<state>[A-Z][\w.]+)(?: \d{5}$|$|, \w+ \d+-\d+, 20\d\d)", re.M)

    def title(self, m: "re.Match[str]", start: str) -> str:
        return "AAPD Annual Session" if re.match(r"AAPD 20", m["title"]) else m["title"] if "RCSI" in m["title"] else f"AAPD {m['title']}"

    def page_of(self, title: str) -> str:
        year = title[-4:]
        return ("https://www.aapd.org/education/aapd-2027/" if year == "2027" else f"{self.LISTING_URL}aapd-{year}/") if "Annual Session" in title else \
            self.LISTING_URL + ("joint-faculty-of-dentistry-rcsi--aapd-conference/" if "RCSI" in title else "qualifying-exam-prep/")

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        at, start = self.page_of(shell["title"]), date.fromisoformat(shell["start_date"])
        page = self.get(at)
        text = "\n".join(page_lines(page))
        here = self.PLACE.search(text) if re.search(rf"{start:%B} {start.day}-\d+, {start.year}", text) else None
        if here and "RCSI" not in shell["title"]:
            shell = {**shell, "hall": here["hall"] or "", "city": here["city"], "country": "United States"}
        else:
            shell = {**shell, "country": ""}
        super().read(shell, html, url, out)
        out["organiser_url"] = at
        if here and here["street"]:
            out["venue_address"] = f"{here['street']}, {here['city']}"
        if "Session 2027" in shell["title"]:
            page, out["organiser_url"] = self.get(self.FEES), self.FEES
            if re.search(rf"{self.HALL} in National Harbor, Maryland, for the {start.year} Annual Session", plain(page)):
                place(out, self.HALL, "National Harbor", "United States")
            return whole(rates(next((t for t in tables(page) if "Non-Member Dentist" in plain(t)), ""), start, skip=self.GUESTS, heads=["Early Pricing until April 1, 2027", "Regular"]), self.FEES) if "Early Pricing Until April 1, 2027" in plain(page) else None
        if "Course" not in shell["title"] or not here:
            return None
        out["event_type"] = "course"
        out["description"] = next((ln for ln in page_lines(page) if ln.startswith("This course will help you prepare")), "")
        return whole(rates(next((t for t in tables(page) if "$" in plain(t)), ""), start), at)


class PSANZExtractor(Meeting):
    """The society's page names the days without the year ("Sunday April 4th to Wednesday April 7th"); its heading gives it."""
    SOCIETY, SPECIALTY, ORGANISER = "PSANZ", "Neonatology", "Perinatal Society of Australia and New Zealand"
    LISTING_URL = "https://www.psanz.com.au/congress/"
    VENUE = LISTING_URL
    WELCOME = "https://cvent.me/qN4zyL"
    TITLE = "PSANZ Congress {year}"
    CITY, COUNTRY, HALL, ABOUT, ABOUT_AT = "Darwin", "Australia", "Darwin Convention Centre", "The care of the mother and baby", WELCOME

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        text = "\n".join(page_lines(html))
        m, year = re.search(r"from Sunday (\w+) (\d+)\w\w to Wednesday (\w+) (\d+)\w\w at the Darwin", text), re.search(r"^(20\d\d) Congress$", text, re.M)
        return (*days(f"{m[2]} {m[1]} - {m[4]} {m[3]} {year[1]}"), self.CITY, self.COUNTRY) if m and year else (None, None, "", "")


class GESTExtractor(Listed):
    """Three congresses a year, each with its own site. The one in S\u00e3o Paulo sells its tickets on a Brazilian booking site."""
    SOCIETY, SPECIALTY, ORGANISER = "GEST", "Radiology", "Global Embolization Symposium and Technologies"
    KNOWN_EVENTS = re.compile(r"Virtual")
    LISTING_URL = "https://thegestgroup.com/"
    YEARLY = "https://gest27.myexpoonline.com/"
    MSK, LATAM = "https://gestmsk.com/", "https://www.gestlatam.com.br"
    MONTHS = {"abril": "April", "maio": "May", "mar\u00e7o": "March", "junho": "June"}

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        year, msk, latam = ("\n".join(page_lines(self.get(u))) for u in (self.YEARLY + "LOCATION/DATES", self.MSK, self.LATAM))
        out = []
        m = re.search(r"^(\w+ \d+\u2013\d+, 20\d\d)\n(Sheraton [^\n]+ Hotel)\n(\d+ [^\n(]+?)(?: \([^\n]*)?\n(New York), NY", year, re.M)
        if m:
            out.append(("GEST Annual Conference", self.YEARLY + "LOCATION/DATES", m[1], m[2], m[4], "United States", m[3]))
        m = re.search(r"^GEST MSK 20\d\d\n(\w+ \d+\u2013\d+, 20\d\d)\n((Paris) [^\n]+)$", msk, re.M)
        if m:
            out.append(("GEST MSK Conference", self.MSK, m[1], m[2], m[3], "France", ""))
        m = re.search(r"^GEST LatAm 20\d\d\n[^\n]+\n(\d+) e (\d+) de (\w+) de (20\d\d) \| (S\u00e3o Paulo)-SP\n([^\n]+)$", latam, re.M)
        if m and m[3] in self.MONTHS:
            out.append(("GEST LATAM Conference", self.LATAM, f"{m[1]}-{m[2]} {self.MONTHS[m[3]]} {m[4]}", m[6], m[5], "Brazil", ""))
        if len(out) < 3:
            self.unread.append(f"{3 - len(out)} of the three congresses not read")
        return [{"title": f"{name} {days(when)[0][:4]}", "booking_url": at, "source_url": at, "start_date": days(when)[0], "end_date": days(when)[1], "hall": hall, "city": city, "country": land, "street": street}
                for name, at, when, hall, city, land, street in out if days(when)[0]] or None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().read(shell, html, url, out)
        out["organiser_url"] = shell["booking_url"]
        if shell["street"]:
            out["venue_address"] = f"{shell['street'].strip()}, {shell['city']}"
        if "MSK" in shell["title"]:
            return self.paris(date.fromisoformat(shell["start_date"]))
        if "Annual" not in shell["title"]:
            return None
        fees, start = self.YEARLY + "RegistrationHousing", date.fromisoformat(shell["start_date"])
        text = "\n".join(page_lines(self.get(fees)))
        return whole(rows_of(text, re.compile(r"\n(?P<who>[A-Z][^\n$]+)\n(?P<a>\$[\d,]+)\n(?P<b>\$[\d,]+)\n(?P<c>\$[\d,]+)(?=\n)"), (("Early Bird", r"Early Bird\nThrough (\w+ \d+)"), ("Advanced Rate", r"Advanced Rate\n\w+ \d+\u2013(\w+ \d+)"), ("Onsite Rate", "")), start), fees)

    def paris(self, start: date) -> Optional[FeeRead]:
        """The page shows the prices of the booking period that runs now and those on site."""
        fees = self.MSK + "registration/"
        text = "\n".join(page_lines(event_site.shown(fees, self.page or getattr(getattr(self, "browser", None), "page", None), "text=/\u20ac ?\\d{3}/")))       # scripts fill the prices in
        now = re.search(r"\n(EARLY BIRD|REGULAR|LATE)\n(?:Until |\w+ \d+(?:, 20\d\d)? - )(\w+ \d+, 20\d\d)\nON SALE\n", text)
        if not now or f"ON-SITE\n{start:%B} {start.day}-" not in text:
            return None
        tiers = []
        for who, a, b in re.findall(r"\n(Physician[^\n]*|Fellow[^\n]*|Industrials[^\n]*)\n(\u20ac ?\d+)\nON-SITE\n(\u20ac ?\d+)(?=\n)", text):
            tiers += [tier([who, now[1].capitalize()], amount(a, "EUR"), "EUR", now[1] == "EARLY BIRD", days(now[2])[0] if now[1] == "EARLY BIRD" else None), tier([who, "On-site"], amount(b, "EUR"), "EUR", False, None)]
        return whole(tiers, fees) if len(tiers) == 6 else None


class COAExtractor(Meeting):
    """Its event calendar holds other bodies' meetings; the only course of its own there is the basic science one."""
    SOCIETY, SPECIALTY, ORGANISER = "COA", "Trauma & Orthopaedics", "Canadian Orthopaedic Association"
    KNOWN_EVENTS = re.compile(r"Ortho.{0,10}Care Day|COFAS")
    LISTING_URL = "https://coa-aco.org/annual-meeting/"
    VENUE = LISTING_URL
    CALENDAR = "https://coa-aco.org/education-and-practice/event-calendar/"
    COURSE = "https://orthobasicscienceacademy.org/course/registration/"
    TITLE, ABOUT = "COA Annual Meeting {year}", "The COA | CORS | CORA Annual Meeting is"
    DAYS = re.compile(r"Annual Meeting\n(?P<when>June \d+-\d+, 20\d\d)\nCalgary")
    CITY, COUNTRY, HALL = "Calgary", "Canada", "Calgary TELUS Convention Centre"
    LATER = re.compile(r"^(?P<when>\w+ \d+-\d+, 20\d\d) \u2013 (?P<city>[^\n,]+), \w+$", re.M)

    def more_events(self, html: str, today: date) -> List[Dict[str, Any]]:
        out = super().more_events(html, today)
        for m in re.finditer(r"^(Module \d \([^)\n]+\)) \u2013 \w+, (\w+ \d+, 20\d\d)$", "\n".join(page_lines(self.get(self.CALENDAR))), re.M):
            start = days(m[2])[0]
            out.append({"title": f"COA Basic Science Course {start[:4]}: {m[1]}", "booking_url": self.CALENDAR, "source_url": f"{self.CALENDAR}#{start}", "start_date": start, "end_date": start, "hall": "", "city": "", "country": ""})
        return out

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        if "Module" not in shell["title"]:
            return super().other(shell, html, url, out)
        out["event_format"], out["event_type"], out["organiser_url"], self.ABOUT_ON_PAGE = "online", "course", self.CALENDAR, False
        out["description"] = next((ln for ln in page_lines(self.get(self.CALENDAR)) if ln.startswith("Registration is now open for the 20") and "Basic Science" in ln), "")
        page = self.get(self.COURSE)                                        # one fee for the two modules of a training year
        day = date.fromisoformat(shell["start_date"])
        fee = re.search(r"Registration for the course is \$([\d.,]+) plus tax and includes (Modules \d and \d) ", plain(page))
        ours = re.search(rf"\(.+\) \u2013 \w+, {day:%B} {day.day}, {day.year}$", "\n".join(page_lines(page)), re.M)
        number = re.search(r"Module (\d)", shell["title"])
        if not (fee and ours and number and number[1] in fee[2]):
            return None
        return whole([tier([f"{fee[2]}, excluding tax"], float(fee[1].replace(",", "")), "CAD")], self.COURSE)


class CASExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "CAS", "Anaesthetics", "Canadian Anesthesiologists' Society"
    KNOWN_EVENTS = re.compile(r"WCA 2028|(?:Prep|Day) Webinar")
    LISTING_URL = "https://www.cas.ca/annual-meeting"
    VENUE = "https://www.cas.ca/en/annual-meeting/cas-annual-meeting/venues"
    TITLE = "CAS Annual Meeting {year}"
    DAYS = re.compile(r"CAS Annual Meeting 20\d\d\n(?P<when>\w+ \d+\u2013\d+, 20\d\d) \| Winnipeg")
    CITY, COUNTRY, HALL, ADDRESS = "Winnipeg", "Canada", "RBC Convention Centre Winnipeg", "375 York Ave, Winnipeg, MB R3C 3J3"
    ABOUT, ABOUT_AT = "Join us in Winnipeg, Manitoba", VENUE


class ABSExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "ABS Brachytherapy", "Clinical Oncology", "American Brachytherapy Society"
    LISTING_URL = "https://www.americanbrachytherapy.org/meetings-events/2027-annual-conference/"
    VENUE = LISTING_URL + "hotel/"
    TITLE, ABOUT = "ABS Annual Conference {year}", "Our 2027 theme"
    DAYS = re.compile(r"\n(?P<when>\w+ \d+\u2013\d+, 20\d\d) \u2022 JW Marriott Tampa")
    CITY, HALL, ADDRESS = "Tampa", "JW Marriott Tampa Water Street", "510 Water Street"


class TSANZExtractor(Meeting):
    """The meetings of the two days before are part of the same page and have no booking of their own yet."""
    SOCIETY, SPECIALTY, ORGANISER = "TSANZ Transplantation", "Transplantation", "Transplantation Society of Australia and New Zealand"
    LISTING_URL = "https://tsanz.com.au/meetings/index.htm"
    VENUE = LISTING_URL
    TITLE, ABOUT = "TSANZ Annual Scientific Meeting {year}", "We are honoured to welcome"
    DAYS = re.compile(r"held on the Gold Coast from (?P<when>\d+-\d+ \w+ 20\d\d) at")
    CITY, COUNTRY, HALL = "Gold Coast", "Australia", "Gold Coast Convention and Exhibition Centre"
    KNOWN_EVENTS = re.compile(r"(?i)HLA Day|FACT\) Day|Liver Transplant Meeting|NRP Meeting|Symposia|KOALA|^Abstract Submission|IPNA|IPTA|ISHLT|Nephrology|RACS|Thoracic|ERA Congress|American Transplant|EASL|Cardiology|ANZSN|ESOT|Asian Society|CHEST")


class ISCFSExtractor(Meeting):
    """The fee page is still that of the congress of 2025; the new one is taken once it names the year."""
    SOCIETY, SPECIALTY, ORGANISER = "ISCFS", "Plastic Surgery", "International Society of Craniofacial Surgery"
    KNOWN_EVENTS = re.compile(r"\d+[ap]m UTC")
    KNOWN = re.compile(r"2025")
    LISTING_URL = "https://www.iscfs.org/events/iscfs-2027-rotterdam-the-netherlands/"
    VENUE = LISTING_URL
    TITLE, ABOUT = "ISCFS Congress {year}", "The congress theme"
    DAYS = re.compile(r"22nd Congress, taking place (?P<when>\w+ \d+\u2013\d+, 20\d\d)")
    CITY, COUNTRY, HALL = "Rotterdam", "Netherlands", "De Doelen"


class WorldSleepExtractor(Meeting):
    """Registration and its prices are on the member site, which asks for a browser check."""
    SOCIETY, SPECIALTY, ORGANISER = "World Sleep Society", "Sleep Medicine", "World Sleep Society"
    LISTING_URL = "https://worldsleepsociety.org/congress"
    VENUE = LISTING_URL
    TITLE, ABOUT = "World Sleep Congress {year}", "In a city known for innovation"
    DAYS = re.compile(r"Montreal, Canada over (?P<when>\w+ \d+ \u2013 \d+, 20\d\d)")
    CITY, COUNTRY, HALL = "Montreal", "Canada", "Palais des congr\u00e8s de Montr\u00e9al"


class AESExtractor(Listed):
    SOCIETY, SPECIALTY, ORGANISER = "AES", "Neurology", "American Epilepsy Society"
    LISTING_URL = "https://aesnet.org/AES-annual-meeting/general-information/future-meetings"
    COUNTRY = "United States"
    ROW = re.compile(r"^(?P<title>20\d\d)\n(?P<when>\w+\.? \d+ ?- ?(?:\w+\.? )?\d+)\n(?P<city>[^\n,]+), [A-Z]{2}$", re.M)

    def title(self, m: "re.Match[str]", start: str) -> str:
        return "American Epilepsy Society Annual Meeting"

    def day(self, m: "re.Match[str]") -> str:
        return f"{m['when'].replace('.', '')}, {m['title']}"
