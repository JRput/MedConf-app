"""Masterlist v2, fourth round, second part: societies outside Europe whose meetings come from February to May. Built from
`Meeting` (one yearly meeting) and `Listed` (a society's own list of events) of world_list_1."""
import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from . import event_site
from .event_site import FeeRead, page_lines, plain, tier
from .main_list_3 import days
from .society_reader import tables, whole
from .world_list_1 import Also, Listed, Meeting, Page, prices, rates, us_days
from .world_societies import place


class CDSExtractor(Meeting):
    """The meeting's own site asks for a human check, so its prices can't be read."""
    SOCIETY, SPECIALTY, ORGANISER = "CDS", "Dentistry", "Chicago Dental Society"
    LISTING_URL = "https://www.cds.org/event/midwinter-meeting-2027/"
    TITLE, VENUE = "Chicago Dental Society Midwinter Meeting {year}", LISTING_URL
    DAYS = re.compile(r"(?P<when>\w+ \d+, 20\d\d - \w+ \d+, 20\d\d) All Day Event 2301 S\. Indiana")
    CITY = "Chicago"
    KNOWN_EVENTS = re.compile(r"(?i)branch|regional|special events")


class PIDSExtractor(Listed):
    """Its list also shows meetings of others (Edwards symposium, PAS, IDWeek)."""
    SOCIETY, SPECIALTY, ORGANISER = "PIDS", "Infectious Disease", "Pediatric Infectious Diseases Society"
    LISTING_URL = "https://pids.org/meeting-events/"
    COUNTRY = "United States"
    KNOWN_EVENTS = re.compile(r"Edwards|PAS 20|IDWeek")
    ROW = re.compile(r"^(?P<title>[^\n]+)\n(?P<when>\w+\. ?\d+ \u2013 (?:\w+\. )?\d+, 20\d\d)\n", re.M)
    OWN = re.compile(r"PIDS|Stewardship Conference")
    KNOWN = re.compile(r"\$1,000|\$(?:189|199)")
    PAGES = {"St. Jude": Page("https://pids.org/event/2027-st-jude-pids-pediatric-infectious-diseases-research-conference/", about="This unique conference features", city="Memphis", form="hybrid"),
             "Stewardship": Page("https://pids.org/event/17th-annual-international-pediatric-antimicrobial-stewardship-conference/", about="The 17th Annual International Pediatric", city="Columbus", form="hybrid")}

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().read(shell, html, url, out)
        at = out["organiser_url"]
        if at != url and "There is no fee associated with registering." in plain(self.get(at)):
            return whole([tier(["All delegates"], 0.0, "USD")], at)
        return None


class WMSExtractor(Listed):
    """Member electives, exam candidates' courses and webinars on its list are left out. Prices show only after a sign-in."""
    SOCIETY, SPECIALTY, ORGANISER = "WMS", "Emergency Medicine", "Wilderness Medical Society"
    LISTING_URL = "https://wms.org/Shared_Content/Events/Events_List.aspx"
    COUNTRY = "United States"
    KNOWN_EVENTS = re.compile(r"DiMM|DiDMM|Candidate|Elective|BreckWild|Exhibit|Abstracts|Expanding|Diving Medicine Session|MedSail|Virtual|(?i:webinar)")
    ROW = re.compile(r"^(?P<title>[^\n]+)\n[^\n]+\nWhen: (?P<when>\w+ \d+ - \w+ \d+, 20\d\d)\nWhere: ?(?P<city>[A-Z][\w ]+?)(?:,? (?P<country>[A-Z]{2}))?$", re.M)
    OWN = re.compile(r"Conference In-Person|Medical Director Course")
    LANDS = {s: "United States" for s in ("CO", "WA", "UT")}
    KNOWN = re.compile(r"\$(?:50|100) USD service fee|Keystone|Breckenridge")
    PAGES = {"Winter": Page("https://wms.org/WMS/Attend/Conferences/27-Winter-Conference/Master_Winter_2027.aspx", about="Join us for the", hall="Keystone Convention Center", form="hybrid"),
             "Summer": Page("https://wms.org/summer27", about="Immerse yourself in the world", hall="Skamania Lodge", form="hybrid"),
             "Director": Page("https://wms.org/WMS/Attend/Conferences/SC27/Master_Summer_2027.aspx?7aa807e6ee61=14", about="The Wilderness EMS Medical Director training is",
                              rows=re.compile(r"Price: (?P<a>\$\d+) per (?P<who>person)"))}

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        fees = super().read(shell, html, url, out)
        return fees._replace(tiers=[{**t, "tier_label": "Course fee"} for t in fees.tiers]) if fees and fees.tiers else fees

    def title(self, m: "re.Match[str]", start: str) -> str:
        return "WMS " + re.sub(r"^20\d\d WMS | In-Person$", "", m["title"])


class CRAExtractor(Listed):
    """The meeting's site gives the prices of the meeting and, next to them, those of the online review course."""
    SOCIETY, SPECIALTY, ORGANISER = "CRA", "Rheumatology", "Canadian Rheumatology Association"
    LISTING_URL = "https://rheum.ca/events/"
    CURRENCY, COUNTRY = "CAD", "Canada"
    FEES = "https://asm.rheum.ca/registration/"
    KNOWN_EVENTS = re.compile(r"EULAR|GCOM|(?i:rounds)")
    KNOWN = re.compile(r"(?i)\$10,000|savings|SAVE|\$460|Early bird deadline")
    ROW = re.compile(r"^20\d\d (?P<title>CRA RheumReview|Annual Scientific Meeting)\n(?P<when>\w+ \d+[^\n]*)\n(?!Registration)?(?P<hall>(?:Hotel|Hyatt|Fairmont|Sheraton|Westin)[^\n]*)?", re.M)
    WHO = {"CRA Member \u2013 Regular": "CRA Member", "CRA Member \u2013 Trainee": "CRA Trainee Member", "Residents/Students/Post Docs": "", "AHPA Member": "", "Non-member (non-industry)": ""}

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        for i, ln in enumerate(lines[:-3]):
            m = re.fullmatch(r"(20\d\d) (CRA RheumReview|Annual Scientific Meeting)", ln)
            if not m:
                continue
            start, end = days(re.sub(r" @ [\d:]+ [ap]m(?: - [\d:]+ [ap]m)?", "", lines[i + 1]) + ("" if re.search(r"20\d\d", lines[i + 1]) else f", {m[1]}"))
            if not start or start[:4] != m[1]:
                self.unread.append(f"no day read for {ln}: {lines[i + 1][:60]}")
                continue
            hall = lines[i + 2] if re.match(r"Hyatt|Hotel|Fairmont|Sheraton|Westin|Delta", lines[i + 2]) else ""
            at = lines[i + 3] if hall else ""
            out.append({"title": f"CRA {m[2].replace('CRA ', '')} {m[1]}", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{m[2].split()[-1].lower()}-{m[1]}", "start_date": start, "end_date": end,
                        "hall": "Online" if "RheumReview" in ln else hall, "city": next((c for c in ("Vancouver", "Montreal", "Toronto", "Calgary", "Ottawa", "Halifax", "Winnipeg") if c in f"{hall} {at}"), ""), "country": ""})
        return out or None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().read(shell, html, url, out)
        page, start = self.get(self.FEES), date.fromisoformat(shell["start_date"])
        if f"After Feb 5, {start.year}" not in plain(page):
            self._opened[self.FEES] = ""
            return None
        out["organiser_url"], got = self.FEES, []
        text = "\n".join(page_lines(page))
        for who, name in self.WHO.items():
            i = text.find("\n" + who + "\n")
            part = text[i + len(who) + 2:] if i >= 0 else ""
            early, late = re.search(r"Early Bird: (\$[\d,]+)", part), re.search(r"After (\w+ \d+, 20\d\d): (\$[\d,]+)", part)
            if not early or not late:
                return None
            review = re.match(r"\n(?:SAVE\n50%\*\*\n)?\$([\d,]+)\n\$([\d,]+)", part[late.end():])
            last = us_days(late[1], start)[0]
            if "RheumReview" in shell["title"]:
                if not review:
                    return None
                got += [tier([name or who, "Early Bird"], float(review[1].replace(",", "")), "CAD", True, "2026-12-11" if "December 11, 2026" in plain(html) else None), tier([name or who, "Regular"], float(review[2].replace(",", "")), "CAD")]
            else:
                got += [tier([name or who, w], float(c.replace(",", "").strip("$")), "CAD", e, last.isoformat() if e else None) for w, c, e in (("Early Bird", early[1], True), ("Regular", late[2], False))]
        self.sibling_prices = [float(a.replace(",", "")) for a in re.findall(r"\$([\d,]+)", text)]
        return whole(got, self.FEES)


class IDFExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "IDF", "Diabetes & Endocrinology", "International Diabetes Federation"
    LISTING_URL = "https://idf2027.org/"
    TITLE, FEES, VENUE = "IDF World Diabetes Congress {year}", LISTING_URL + "registration", LISTING_URL
    DAYS = re.compile(r"\n(?P<when>\d+-\d+ \w+ 20\d\d)\nSingapore EXPO")
    CITY, COUNTRY, HALL, CURRENCY = "Singapore", "Singapore", "Singapore EXPO", "EUR"
    ABOUT = "The International Diabetes Federation (IDF) World Diabetes Congress"
    KNOWN = re.compile(r"(?i)% off|per person|early rate =|standard rate =|\$150|up to \d+ CME|expected 17 CME|by 30 September$")
    ROWS = re.compile(r"^(?P<who>[A-Z][a-z][\w -]+?)(?: \(\d\))?\n(?P<a>\d{2,3})\n(?P<b>\d{2,3})\n(?P<c>\d{2,3})$", re.M)
    PERIODS = (("Early", r"\nEarly rate\n(.+)\n"), ("Standard", ""), ("One day", ""))


class APHNExtractor(Meeting):
    """Its prices show only after a choice of country group on the booking site."""
    SOCIETY, SPECIALTY, ORGANISER = "APHN", "Palliative Medicine", "Asia Pacific Hospice Palliative Care Network and Palliative Care Australia"
    KNOWN = re.compile(r"booking fee|^\$?[\d,.]+$")
    LISTING_URL = "https://aphc27opcc.com/"
    TITLE = "Asia Pacific Hospice and Oceanic Palliative Care Conference {year}"
    DAYS = re.compile(r"Join us in Adelaide from (?P<when>\d+\u2013\d+ \w+ 20\d\d)")
    CITY, COUNTRY, CURRENCY = "Adelaide", "Australia", "AUD"
    ABOUT = "The Asia Pacific Hospice and Oceanic"


class AAEMExtractor(Listed):
    """The list gives the first day only; the assembly's last day stands in its text."""
    SOCIETY, SPECIALTY, ORGANISER = "AAEM", "Emergency Medicine", "American Academy of Emergency Medicine"
    LISTING_URL = "https://www.aaem.org/education/events/"
    COUNTRY = "United States"
    KNOWN_EVENTS = re.compile(r"(?i)town hall|happy hour|webinar")
    ROW = re.compile(r"^(?P<title>[^\n]+)\n(?P<when>\d+ \w+ 20\d\d)\n(?P<text>[^\n]+)$", re.M)
    OWN = re.compile(r"Assembly|Educational Day|Residents")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = super().list_events(html, today)
        text = "\n".join(page_lines(html))
        for s in out or []:
            said = next((m["text"] for m in self.ROW.finditer(text) if s["title"].startswith(m["title"]) or m["title"] in s["title"]), "")
            m = re.search(r"taking place (\w+ \d+-\d+, 20\d\d), in ([A-Z][\w ]+), ", said)
            if m and days(m[1])[0] == s["start_date"]:
                s["end_date"], s["city"] = days(m[1])[1], m[2]
            s["hall"] = "Online" if "Virtual Event" in said else ""
            s["said"] = said
        return out

    def title(self, m: "re.Match[str]", start: str) -> str:
        return ("" if "AAEM" in m["title"] else "AAEM ") + m["title"]

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().read(shell, html, url, out)
        m = re.search(r"(?:Join emergency physicians|We are thrilled|The American Academy of Emergency Medicine \(AAEM\) invites).+", shell["said"])
        out["description"] = m[0] if m and m[0].endswith(".") else ""
        year = shell["start_date"][:4]
        site = f"https://www.aaem.org/aaem{year[2:]}/"                       # the assembly has a site of its own, named after the year
        home = plain(self.get(site)) if shell["title"].endswith("Scientific Assembly " + year) else ""
        m = re.search(rf"AAEM{year[2:]} will be held \w+, (\w+ \d+)\u2013\w+, \w+ \d+, {year}, at the ([A-Z][\w ]+?) on the ", home)
        if not m or days(f"{m[1]}, {year}")[0] != shell["start_date"]:
            return None
        place(out, m[2], shell["city"], self.COUNTRY)
        fees = site + "registration-information/"
        out["organiser_url"] = fees
        return whole(prices(self.get(fees), date.fromisoformat(shell["start_date"]), "USD", ("", "One-Day Pass")), fees)


class IPEGExtractor(Meeting):
    """The fees are a PDF form."""
    SOCIETY, SPECIALTY, ORGANISER = "IPEG", "Paediatric Surgery", "International Pediatric Endosurgery Group"
    LISTING_URL = "https://ipeg2027naples.com/congress-details/"
    TITLE, VENUE = "IPEG Annual Congress for Endosurgery in Children {year}", LISTING_URL
    CITY, COUNTRY, HALL, ADDRESS = "Naples", "Italy", "Royal Continental Hotel", "Via Partenope 38, 80121 Naples"
    DAYS = re.compile(r"Date: (?P<when>.+ 20\d\d)")
    ABOUT, ABOUT_AT = "The 36th IPEG Meeting will focus", "https://ipeg2027naples.com"
    FORM = re.compile(r'href="([^"]+registration-fees[^"]*\.pdf)"')
    KNOWN = re.compile(r"Dinner|^\u20ac|VAT incl")

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        return super().when(re.sub(r" \(\w+day\)", "", html))

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().read(shell, html, url, out)
        form, start = self.FORM.search(html), date.fromisoformat(shell["start_date"])
        text = "\n".join(page_lines(self.get(form[1]))) if form else ""
        m = re.search(r"Early Bird\n\d+ \w+ 20\d\d \u2013\n(\d+ \w+ 20\d\d)\nLate\n[^\n]+\n\d+ \w+ 20\d\d\n(.+?)\nPre-Congress Courses Fees\n(.+)$", text, re.S)
        if not m or str(start.year) not in m[1]:
            return None
        last, got = days(m[1])[0], []
        cell = r"\u20ac[\d.]+ \(\u20ac([\d.]+) VAT incl\.\)"                                  # the price with VAT is the one shown
        for part, row, names in ((m[2], rf"(.+?) {cell} {cell} {cell}(?:\n|$)", ("Early Bird", "Late", "On-site")), (m[3], rf"(.+?)[ \n]{cell}{cell}(?:\n|$)", ("Late", "Early Bird"))):
            for r in re.finditer(row, part, re.S):
                who = re.sub(r"\s+", " ", r[1].split("20" + str(start.year)[2:] + "\n")[-1]).strip(" *")
                if "Dinner" in who:
                    who = re.sub(r"^.*VAT incl\.\) ", "", who)
                who = re.sub(r" \(IPEG or ESPES or SICP\)", "", who).replace("*", "").replace(" \u2013 ", " - ")
                if len(names) == 2 and r[2] == r[3]:                       # the robotics class: "member" at 950 both times, non-members at 150 and 180; a slip in the form
                    continue
                got += [tier(["Pre-Congress Course" if len(names) == 2 else "", who, n], float(c), "EUR", n == "Early Bird", last if n == "Early Bird" else None) for n, c in sorted(zip(names, r.groups()[1:]), key=lambda x: x[0] != "Early Bird")]
        return whole(got, form[1]) if len(got) > 17 else None


class AMMIExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "AMMI Canada", "Infectious Disease", "Association of Medical Microbiology and Infectious Disease Canada and CACMID"
    LISTING_URL = "https://ammi-cacmidconference.ca/"
    TITLE, VENUE = "AMMI Canada \u2013 CACMID Annual Conference {year}", LISTING_URL
    DAYS = re.compile(r"\n(?P<when>\w+ \d+ \u2013 \d+, 20\d\d)\n")
    CITY, COUNTRY, HALL = "Calgary", "Canada", "Calgary TELUS Convention Centre"
    ABOUT = "The AMMI Canada"


class ILTSExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "ILTS", "Transplantation", "International Liver Transplantation Society"
    KNOWN_EVENTS = re.compile(r"Host City")
    LISTING_URL = "https://ilts-congress.org/"
    TITLE, FEES = "ILTS Annual Congress {year}", "https://mcicanada.swoogo.com/ilts-congress-2027"
    DAYS = re.compile(r"Montreal, Canada, (?P<when>\w+ \d+\u2013\d+, 20\d\d)")
    CITY, COUNTRY = "Montreal", "Canada"
    ABOUT = "The scientific program will span"
    SKIP = re.compile(r"Sponsor/Industry")
    KNOWN = re.compile(r"\$1,(?:300|500|800)\.00|^\$(?:100|125|150|175|200|250|300|350|375|450)\.00|name change|\$1,000")
    CONSENSUS = "https://mcicanada.swoogo.com/ilts-consensus-2027/registration"
    who = staticmethod(lambda cell: re.sub(r"\s*\*Discounted.*$| Rate$", "", plain(cell)).replace(" - ", " \u00b7 "))

    def more_events(self, html: str, today: date) -> List[Dict[str, Any]]:
        m = re.search(r"(?m)^([A-Z]+ \d+ - \d+, 20\d\d) \| ROME, ITALY$", "\n".join(page_lines(self.get(self.CONSENSUS.replace("/registration", "")))))
        start, end = days(m[1].title()) if m else (None, None)
        return [{"title": f"ILTS Consensus Conference {start[:4]}", "booking_url": self.CONSENSUS, "start_date": start, "end_date": end, "city": "Rome", "country": "Italy"}] if start else []

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().other(shell, html, url, out)
        lines = page_lines(self.get(self.CONSENSUS.replace("registration", "venue")))
        if "Roma Eventi Fontana di Trevi" in lines:
            out["venue_name"], out["venue_address"] = "Roma Eventi Fontana di Trevi", "Piazza della Pilotta, 4"
        text = "\n".join(page_lines(html))
        got = re.findall(r"^(Member|Non-Member)\n\$(\d+)\n\$(\d+)$", text, re.M)
        m = re.search(r"Regular Rate\nAvailable until (\d+ \w+ 20\d\d)\nOnsite Rate", text)
        return whole([tier([w, n], float(c), "USD", n == "Regular", days(m[1])[0] if n == "Regular" else None) for w, a, b in got for n, c in (("Regular", a), ("Onsite", b))] if m and len(got) == 2 else [], url)


class AACEExtractor(Meeting):
    """Booked outside the official hotel block, each price is 200 dollars higher."""
    SOCIETY, SPECIALTY, ORGANISER = "AACE", "Diabetes & Endocrinology", "American Association of Clinical Endocrinology"
    LISTING_URL = "https://2027.aace.com/"
    TITLE, FEES, VENUE = "AACE Annual Meeting {year}", LISTING_URL + "pricing", LISTING_URL
    DAYS = re.compile(r"\n(?P<when>\w+ \d+ \u2013 \d+, 20\d\d)\n")
    CITY, HALL = "San Diego", "Marriott Marquis San Diego Marina"
    KNOWN = re.compile(r"\$200 increase|additional fee|\u2014 \$\d+$")


class ASNRExtractor(Listed):
    SOCIETY, SPECIALTY, ORGANISER = "ASNR", "Radiology", "American Society of Neuroradiology"
    KNOWN = re.compile(r"^(?:US)?\$(?:150|70|35|100|50)(?:\.00)?\b|administrative fee|Occupancy|^(?:Member|Member-in-Training/Jr\. Member|Non-Member): ")
    LISTING_URL = "https://www.asnr.org/future-events/"
    COUNTRY = "United States"
    COURSE = "https://www.asnr.org/comprehensive-neuroradiology-course/"
    KNOWN_EVENTS = re.compile(r"(?i)webinar|ASNR 2026")
    ROW = re.compile(r"^(?P<title>[^\n]*(?P<year>20\d\d)[^\n]*)\n(?P<when>\d+ - \d+ \w+)\n", re.M)
    FEES = "https://www.asnr.org/ashnr-asnr-2027-joint-annual-meeting/ashnr-asnr-2027-joint-annual-meeting-registration/"
    PAGES = {"Joint": Page("https://www.asnr.org/events/ashnr-asnr-2027-joint-annual-meeting/", fees=FEES, hall="Hilton San Diego Bayfront", city="San Diego", upto="Optional Add-Ons", tables=("",),
                           who=lambda c: re.split(r"\s+(?:\(your choice\)|Access to|Full access|\(Friday)", plain(c))[0]),
             "ASNR 2028": Page("https://www.asnr.org/events/asnr-2028-annual-meeting/", hall="Sheraton Centre Toronto", city="Toronto", country="Canada"),
             "ASNR 2029": Page("https://www.asnr.org/events/asnr-2029-annual-meeting/", hall="Caesars Palace", city="Las Vegas"),
             "ASSR": Page("https://www.asnr.org/events/american-society-of-spine-radiology-assr-2027-annual-symposium/", hall="Ritz Carlton San Francisco", city="San Francisco")}

    def day(self, m: "re.Match[str]") -> str:
        return f"{m['when']} {m['year']}"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        """The winter course is not among the future events, only on the home page."""
        out = super().list_events(html, today)
        m = re.search(r"^Comprehensive Neuroradiology Course\n(\w+ \d+-\d+, 20\d\d)\n([A-Z][a-z]+)$", "\n".join(page_lines(self.get("https://www.asnr.org/"))), re.M)
        start, end = days(m[1]) if m else (None, None)
        if out and start and start >= today.isoformat():
            out.append({"title": f"ASNR Comprehensive Neuroradiology Course {start[:4]}", "booking_url": self.COURSE, "source_url": self.COURSE, "start_date": start, "end_date": end, "hall": "", "city": m[2], "country": ""})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        if "Comprehensive" not in shell["title"]:
            return super().read(shell, html, url, out)
        year, hotel = shell["start_date"][:4], "\n".join(page_lines(self.get("https://www.asnr.org/cnc-hotel-and-travel/")))
        at = re.search(rf"{year} Comprehensive Neuroradiology Course Hotel[^\n]*\nHotel Information\n([^\n]+)\n(\d+ [^\n]+)\n", hotel)
        super().read({**shell, "hall": at[1] if at else ""}, html, url, out)
        fees = "https://www.asnr.org/cnc-registration/"
        out["event_type"], out["organiser_url"] = "course", fees
        if at:
            out["venue_address"] = f"{at[2]}, {shell['city']}"
        out["description"] = next((ln for ln in page_lines(self.get(self.COURSE)) if ln.startswith("The Comprehensive Neuroradiology Course is a")), "")
        text = "\n".join(page_lines(self.get(fees)))
        part = re.search(rf"{year} Comprehensive Neuroradiology Course Registration\n.*?\nIn-Person\n(.*?)\nOn Demand.*?\nRegister by (\w+ \d+, 20\d\d)\. Prices increase", text, re.S)
        if not part:
            return None
        return whole([tier([who, "Early"], float(cost.replace(",", "")), "USD", True, days(part[2])[0]) for who, cost in re.findall(r"^([^\n:]+): \$([\d,]+)$", part[1], re.M)], fees)


class CAEPExtractor(Meeting):
    """The third column of its price table is what a member saves."""
    SOCIETY, SPECIALTY, ORGANISER = "CAEP", "Emergency Medicine", "Canadian Association of Emergency Physicians"
    LISTING_URL = "https://www.caepconference.ca/registration-2027"
    TITLE, FEES, VENUE = "CAEP Annual Conference {year}", LISTING_URL, "https://www.caepconference.ca/venue-information"
    CITY, COUNTRY, HALL, CURRENCY = "Halifax", "Canada", "Halifax Convention Centre", "CAD"
    DAYS = re.compile(r"(?P<when>20\d\d annual conference in Halifax, Nova Scotia, \w+ \d+-\d+)")
    ABOUT, ABOUT_AT = "The CAEP Annual Conference is a premier event", "https://www.caepconference.ca"
    KNOWN = re.compile(r"\$200 credit card")

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        m = re.search(r"(20\d\d) annual conference in Halifax, Nova Scotia, (\w+ \d+-\d+)", " ".join(page_lines(html)))
        return (*days(f"{m[2]}, {m[1]}"), self.CITY, self.COUNTRY) if m else (None, None, "", "")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        t = next((t for t in tables(html) if "Member Savings" in plain(t)), "")
        rows = [[plain(c) for c in r] for r in event_site._grid(t)]
        got = [(r[0], n, re.fullmatch(r"\$([\d,]+)", r[j])) for r in rows[1:] for j, n in ((1, "Member"), (2, "Non-Member"))]
        self.sibling_prices = [float(r[3].strip("$").replace(",", "")) for r in rows[1:]]
        return [tier([re.sub(r" \((Full|Daily)\)", lambda m: f" \u00b7 {m[1]} registration", w), n], float(m[1].replace(",", "")), "CAD") for w, n, m in got] if got and all(m for _w, _n, m in got) else []


class ISSLSExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "ISSLS", "Trauma & Orthopaedics", "International Society for the Study of the Lumbar Spine"
    LISTING_URL = "https://www.issls.org/2027-annual-meeting"
    TITLE, VENUE = "ISSLS Annual Meeting {year}", LISTING_URL
    DAYS = re.compile(r"Date: (?P<when>\w+ \d+-\d+, 20\d\d)")
    CITY, COUNTRY, HALL = "Montr\u00e9al", "Canada", "Palais Des Congr\u00e8s De Montr\u00e9al"
    NEXT = "https://www.issls.org/2028-annual-meeting"

    def more_events(self, html: str, today: date) -> List[Dict[str, Any]]:
        m = re.search(r"Annual Meeting will be held in ([A-Z]\w+), ([A-Z]\w+)\nDate: (.+ 20\d\d)\nVenue: (.+)", "\n".join(page_lines(self.get(self.NEXT))))
        start, end = days(m[3]) if m else (None, None)
        return [{"title": self.TITLE.format(year=start[:4]), "booking_url": self.NEXT, "start_date": start, "end_date": end, "city": m[1], "country": m[2], "hall": m[4]}] if start else []


class RANZCPExtractor(Listed):
    """The congress has a site of its own, with separate pages for the prices in person and online. Supervisor workshops and courses of other
    bodies on the list are left out."""
    SOCIETY, SPECIALTY, ORGANISER = "RANZCP", "Psychiatry", "Royal Australian and New Zealand College of Psychiatrists"
    KNOWN = re.compile(r"^(?:US)?\$(?:255|510|250|30|655|340|40|220)(?:\.00)?\b")
    LISTING_URL = "https://www.ranzcp.org/events"
    CURRENCY, COUNTRY = "AUD", "Australia"
    ROW = re.compile(r"^(?P<title>[^\n]*\b20\d\d\b[^\n]*)\n(?:[^\n]+\n){1,3}?Location\n(?P<city>[^\n]+)\n(?:Date\n)?(?P<when>\d[^\n]* 20\d\d)$", re.M)
    OWN = re.compile(r"Conference|Congress")
    KNOWN_EVENTS = re.compile(r"(?i)workshop|training|course|monash|webinar|podcast")
    SITE = "https://www.congress.ranzcp.org/"
    LINE = re.compile(r"(?:^|\n)(?P<who>[A-Z(][^$]*?)\n(?P<a>\$[\d,]+)(?:\n(?P<b>\$[\d,]+))?(?=\n|$)")
    PAGES = {"SA Branch": Page("https://www.ranzcp.org/events-learning/ranzcp-sa-branch-conference-2027", about="This year's conference will explore", hall="Crowne Plaza Mawson Lakes", city="Adelaide"),
             "Child": Page("https://www.ranzcp.org/events-learning/faculty-of-child-and-adolescent-psychiatry-2027-conference", about="Beyond the screen: Growing up in a digital world reflects", city="Canberra")}

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = super().list_events(html, today)
        for s in out or []:
            at = s["city"]
            s["hall"] = "InterContinental Adelaide" if at.startswith("InterContinental Adelaide") else ""
            s["city"] = next((c for c in ("Adelaide", "Canberra", "Christchurch", "Melbourne", "Sydney", "Brisbane", "Perth", "Hobart", "Auckland", "Wellington", "Gold Coast", "Cairns", "Darwin") if c in at), "")
            s["country"] = "New Zealand" if "New Zealand" in at or s["city"] in ("Christchurch", "Auckland", "Wellington") else "Australia"
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().read(shell, html, url, out)
        if "SA Branch" in shell["title"]:
            page = self.get(self.PAGES["SA Branch"].at)
            last = re.search(r"Early bird registrations close: \w+ (\d+ \w+ 20\d\d)", plain(page))
            text = re.sub(r"(?m)^(?:Registration Category|Early Bird|Standard)\n", "", "\n".join(page_lines(page)))      # a drawn page repeats the headings in each row
            got = re.findall(r"^(.+)\n\$(\d+)\n\$(\d+)$", text, re.M)
            return whole([tier([w, n], float(c), "AUD", n == "Early Bird", days(last[1])[0] if n == "Early Bird" else None) for w, a, b in got for n, c in (("Early Bird", a), ("Standard", b))] if last else [], out["organiser_url"])
        if "Congress" not in shell["title"]:
            return None
        where = "\n".join(page_lines(self.get(self.SITE + "Venue")))
        if "Te Pae Christchurch" in where and shell["city"] == "Christchurch":
            out["venue_name"], out["venue_address"] = "Te Pae Christchurch Convention Centre", "188 Oxford Terrace"
        out["event_format"], out["organiser_url"] = "hybrid", self.SITE + "inpersonfeesandinclusions"
        page, online = ("\n".join(page_lines(self.get(self.SITE + p))) for p in ("inpersonfeesandinclusions", "virtualfeesandinclusions"))
        last = re.search(r"Early bird fee\n\(on or before\n(\d+ \w+ 20\d\d)\)", page)
        if not last or days(last[1])[0][:4] != shell["start_date"][:4] or "New Zealand Dollars (NZD)" not in page:
            return None
        full, _, day = page[page.index("Standard fee"):].partition("\nDay Registration\n")
        got: List[Dict[str, Any]] = []
        for part, kind in ((full[full.index(")") + 1:], "In person"), (day.partition("Standard Fee")[2].partition("\nPre Congress Workshops\n")[0], "In person \u00b7 One day"), (online.partition("\nVirtual Registration\nFee")[2].partition("VIRTUAL REGISTRATION ENT")[0], "Virtual")):
            for m in self.LINE.finditer(part):
                who = re.sub(r"\s+", " ", m["who"]).strip()
                if who.startswith("Accompanying"):
                    continue
                two = kind == "In person"
                if two != bool(m["b"]):
                    return None
                if any(t["tier_label"] == f"{kind} \u00b7 {who}" for t in got):          # two rows with one name: the second names the wrong days
                    continue
                for name, c in (("Early Bird", m["a"]), ("Standard", m["b"])) if two else (("", m["a"]),):
                    got.append(tier([kind, who, name], float(c.strip("$").replace(",", "")), "NZD", name == "Early Bird", days(last[1])[0] if name == "Early Bird" else None))
        return whole(got, out["organiser_url"])


class SCTExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "SCT", "Research", "Society for Clinical Trials"
    KNOWN = re.compile(r"^\$[\d,]+(?:\.00)?$")
    LISTING_URL = "https://www.sctweb.org/meeting/"
    TITLE, VENUE = "SCT Annual Meeting {year}", LISTING_URL
    DAYS = re.compile(r"\nWhen\n(?P<when>\w+ \d+-\d+, 20\d\d)\nWhere\n")
    CITY, HALL, ABOUT = "Chicago", "Chicago Marriott Downtown Magnificent Mile", "The Annual Meeting of the Society for Clinical Trials is"
    COURSES = "https://www.sctweb.org/virtualCourses.cfm"

    def more_events(self, html: str, today: date) -> List[Dict[str, Any]]:
        out = []
        for m in re.finditer(r"^([^\n]{15,})\n(\w+day, \w+ \d+, 20\d\d)\n\d+:\d\d [ap]m", "\n".join(page_lines(self.get(self.COURSES))), re.M):
            start = days(m[2])[0]
            if start:
                out.append({"title": m[1], "booking_url": self.COURSES, "source_url": f"{self.COURSES}#{start}", "start_date": start, "end_date": start, "city": ""})
        return out

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["event_format"], out["event_type"], lines = "online", "course", page_lines(html)
        out["description"] = next((ln for ln in lines if ln.startswith("This course will briefly")), "")
        got = re.findall(r"(?m)^(.*(?:[Mm]ember|[Ss]tudent).*?)[:\s]+\$(\d+)(?:\.00)?$", "\n".join(lines))
        return whole([tier([w.strip(" :")], float(c), "USD") for w, c in got], url) if got and len(re.findall(r'<h\d', html)) else None


class ASCVTSExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "ASCVTS", "Cardiothoracic Surgery", "Asian Society for Cardiovascular and Thoracic Surgery"
    LISTING_URL = "https://ascvts.org/annual-meeting.html"
    TITLE, CITY, COUNTRY = "ASCVTS Annual Meeting {year}", "Yokohama", "Japan"

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        m = re.search(r"(20\d\d)\.(\d+)\.(\d+)-(\d+)\nYokohama, Japan", "\n".join(page_lines(html)).partition("Past Annual Meetings")[0])
        return (f"{m[1]}-{int(m[2]):02}-{int(m[3]):02}", f"{m[1]}-{int(m[2]):02}-{int(m[4]):02}", self.CITY, self.COUNTRY) if m else (None, None, "", "")

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().read(shell, html, url, out)
        out["organiser_url"] = "https://site2.convention.co.jp/ascvts2027/index.html"
        out["description"], self.ABOUT_ON_PAGE = "", False
        return None


class CPSExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "CPS", "Paediatrics", "Canadian Paediatric Society"
    LISTING_URL = "https://cps.ca/en/annual-conference"
    TITLE, VENUE = "Canadian Paediatric Society Annual Conference {year}", LISTING_URL
    DAYS = re.compile(r"Annual Conference 20\d\d\n(?P<when>\w+ \d+-\d+, 20\d\d)\n")
    LATER_AT = "https://cps.ca/en/annual-conference/future-conferences"
    LATER = re.compile(r"^CPS Annual Conference 20\d\d\n(?P<when>\w+ \d+-\d+, 20\d\d)\n(?P<city>[^\n,]+)$", re.M)
    ALSO = (Also("https://cps.ca/en/cccymh", r"^Canadian Conference on Child & Youth Mental Health 20\d\d\n(?P<when>\w+ \d+-\d+, 20\d\d)\nHilton Toronto", "Canadian Conference on Child & Youth Mental Health {year}", "Toronto", "Hilton Toronto", "Canada", about="Building on the success"),)
    CITY, COUNTRY, HALL = "Victoria", "Canada", "Victoria Conference Centre"
    KNOWN_EVENTS = re.compile(r"(?i)^(?:january|february|march|april) \d+[.,] 20\d\d|upcoming events")      # evening webinars


class SOAPExtractor(Meeting):
    """Its online course runs on two Saturdays a week apart."""
    SOCIETY, SPECIALTY, ORGANISER = "SOAP", "Anaesthetics", "Society for Obstetric Anesthesia and Perinatology"
    LISTING_URL = "https://www.soap.org/2027-annual-meeting"
    TITLE, VENUE = "SOAP Annual Meeting {year}", LISTING_URL
    DAYS = re.compile(r"will be held (?P<when>\w+ \d+ - \w+ \d+, 20\d\d) at")
    CITY, HALL, ABOUT = "Palm Springs", "Westin Rancho Mirage", "As always, our program will feature"
    COURSE = "https://www.soap.org/2027-soap-fundamentals"
    LATER_AT = "https://www.soap.org/future-annual-meetings"
    LATER = re.compile(r"^20\d\d \d+\w\w Annual Meeting\n(?P<when>\w+ \d+-\d+, 20\d\d)\n(?P<hall>[^\n]+)\n(?P<city>[A-Z][\w ]+), Puerto Rico$", re.M)

    def more_events(self, html: str, today: date) -> List[Dict[str, Any]]:
        m = re.search(r"SOAP Fundamentals Virtual Event\n(\w+) (\d+) & (\d+), (20\d\d)\n", "\n".join(page_lines(self.get(self.COURSE))))
        out = [{"title": f"SOAP Fundamentals {m[4]}", "booking_url": self.COURSE, "start_date": days(f"{m[1]} {m[2]}, {m[4]}")[0], "end_date": days(f"{m[1]} {m[3]}, {m[4]}")[0], "city": ""}] if m else []
        later = re.search(r"^Annual Meeting Virtual Highlights Event\n(\w+ \d+-\d+, 20\d\d)$", "\n".join(page_lines(html)), re.M)
        if later:
            start, end = days(later[1])
            out.append({"title": f"SOAP Annual Meeting Virtual Highlights {start[:4]}", "booking_url": self.LISTING_URL, "source_url": self.LISTING_URL + "#virtual-highlights", "start_date": start, "end_date": end, "city": ""})
        return super().more_events(html, today) + out

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        if shell["title"].startswith("SOAP Annual Meeting 20"):
            return super().other(shell, html, url, out)
        if "Highlights" in shell["title"]:
            out["event_format"] = "online"
            return None
        out["event_format"], out["event_type"] = "online", "course"
        out["description"] = next((ln for ln in page_lines(html) if ln.startswith("Now in its fourth year")), "")
        got = re.findall(r"^((?:Middle & Low Income Countries - )?SOAP (?:Member|Non-member))\n\$(\d+)$", "\n".join(page_lines(html)), re.M)
        return whole([tier([w.replace(" - ", " \u00b7 ").replace("SOAP Non-member", "Non-member")], float(c), "USD") for w, c in got] if len(got) == 4 else [], url)


class AAESExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "AAES", "General Surgery", "American Association of Endocrine Surgeons"
    LISTING_URL = "https://www.endocrinesurgery.org/2027-annual-meeting"
    TITLE, VENUE = "AAES Annual Meeting {year}", LISTING_URL
    DAYS = re.compile(r"Scientific Meeting: (?P<when>\w+ \d+-\d+, 20\d\d)")
    CITY, HALL, ADDRESS, ABOUT = "Sacramento", "SAFE Credit Union Convention Center", "1401 K Street", "The AAES Annual Meeting is dedicated"
    KNOWN_EVENTS = re.compile(r"Surgery University|US Course|NASIT|Practicum|Interventional Thyroid")
    FUTURE = "https://www.endocrinesurgery.org/future-meetings"
    LATER = re.compile(r"^Location: (?P<city>[^\n,]+), [A-Z]{2}\n[^\n]+\nDates: (?P<when>[^\n]+)$", re.M)

    def more_events(self, html: str, today: date) -> List[Dict[str, Any]]:
        return [e for e in super().more_events(self.get(self.FUTURE), today) if e["start_date"][:4] not in self.LISTING_URL]


class CICMExtractor(Listed):
    """The college's own courses and the courses its members host; the calendar also shows others' events."""
    SOCIETY, SPECIALTY, ORGANISER = "CICM", "Intensive Care Medicine", "College of Intensive Care Medicine of Australia and New Zealand"
    KNOWN = re.compile(r"^(?:US)?\$(?:605|302|440|305)(?:\.00)?\b")
    KNOWN_EVENTS = re.compile(r"(?i:course|BASIC\b|supervisors|airway|burns|paediatric|update in|12:00 AM|8:00 AM)|8:30 AM")
    LISTING_URL = "https://www.cicm.org.au/Web/Events/CICM-Courses-and-Events.aspx"
    CURRENCY, COUNTRY = "AUD", "Australia"
    ASM = "https://asm.cicm.org.au/"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        page = "\n".join(page_lines(self.get(self.ASM)))
        m = re.search(r"Annual Scientific Meeting, from (\d+\u2013\d+ \w+ 20\d\d)", page)
        start, end = days(m[1]) if m else (None, None)
        if not start:
            self.unread.append("no day read for the annual scientific meeting")
            return None
        return [{"title": f"CICM Annual Scientific Meeting {start[:4]}", "booking_url": self.ASM, "source_url": f"{self.ASM}#{start[:4]}", "start_date": start, "end_date": end, "hall": "", "city": "", "country": ""}]

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines, start = page_lines(html), date.fromisoformat(shell["start_date"])
        shell = {**shell, "hall": "Adelaide Convention Centre", "city": "Adelaide"} if "Adelaide Convention Centre" in lines else shell
        super().read(shell, html, url, out)
        out["description"] = next((ln for ln in lines if ln.startswith("Against the backdrop of")), "")
        fees = self.get(self.ASM + "registration/")
        out["organiser_url"] = self.ASM + "registration/"
        t = next((t for t in tables(fees) if "Registration Type" in plain(t)), "")
        return whole(rates(t, start, "AUD", skip=re.compile(r"ICU Update Only|USIG Symposium Only|Trainee Symposium Only"), heads=self._heads(t)), self.ASM + "registration/") if f"ASM {start.year}" in plain(fees) else None

    @staticmethod
    def _heads(table: str) -> Optional[List[str]]:
        rows = [[plain(c) for c in r] for r in event_site._grid(table)]
        m = re.fullmatch(r"Early Bird Rate closed (.+)", rows[0][2]) if rows and len(rows[0]) == 4 else None
        return [f"Early Bird until {m[1]}", "Standard"] if m else None


class ISMICSExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "ISMICS", "Cardiothoracic Surgery", "International Society for Minimally Invasive Cardiothoracic Surgery"
    KNOWN = re.compile(r"ePoster")
    KNOWN_EVENTS = re.compile(r"20 February 2027")
    LISTING_URL = "https://ismics.org/annual-meeting/"
    TITLE, VENUE = "ISMICS Annual Scientific Meeting {year}", LISTING_URL
    DAYS = re.compile(r"Join us, (?P<when>\d+-\d+ \w+, 20\d\d)")
    CITY, COUNTRY, HALL, ABOUT = "Edinburgh", "United Kingdom", "Edinburgh International Conference Centre", "Edinburgh 2027 is where"
    HOME = "https://ismics.org/"

    def more_events(self, html: str, today: date) -> List[Dict[str, Any]]:
        out = []
        for name, when, city, land in re.findall(r"^(ISMICS 20\d\d Workshop)\n(?:\W*\n)?(\d+-\d+ \w+, 20\d\d)\n(?:\W*\n)?([^\n,]+), ([^\n,]+)$", "\n".join(page_lines(self.get(self.HOME))), re.M):
            start, end = days(when)
            out.append({"title": name, "booking_url": self.HOME, "source_url": f"{self.HOME}#workshop-{start[:4]}", "start_date": start, "end_date": end, "hall": "", "city": city, "country": land})
        return out


class CSOHNSExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "CSOHNS", "Otolaryngology", "Canadian Society of Otolaryngology\u2013Head & Neck Surgery"
    LISTING_URL = "https://csohns.org/st/"
    TITLE, VENUE = "CSOHNS Annual Meeting {year}", LISTING_URL
    DAYS = re.compile(r"(?P<when>\w+ \d+\u2013\d+, 20\d\d) \| St\. John's")
    CITY, COUNTRY, HALL = "St. John's", "Canada", "St. John\u2019s Convention Centre"
    ABOUT = "The formal partnerships that we are building"
