"""Masterlist v2, fourth round, third part: societies outside Europe whose meetings come from June to September. See world_list_1."""
import re
from datetime import date
from typing import Any, Dict, List, Optional

from . import event_site
from .event_site import FeeRead, page_lines, plain, tier
from .main_list_3 import days
from .society_reader import tables, whole
from .world_list_1 import Also, Listed, Meeting, Page, rates, rows_of
from .world_societies import DrawnReader


class ADHDExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "WFADHD", "Psychiatry", "World Federation of ADHD"
    KNOWN = re.compile(r"reactivation fee|last congress")
    LISTING_URL = "https://www.adhd-congress.org/"
    TITLE, FEES = "World Congress on ADHD {year}", LISTING_URL + "registration/individual-registration"
    VENUE = LISTING_URL + "abstract-submission/abstract-submission-guidelines"
    DAYS = re.compile(r"\n(?P<when>\d+ \u2013 \d+ \w+ 20\d\d)\n")
    CITY, COUNTRY, HALL, CURRENCY = "Cape Town", "South Africa", "Cape Town International Convention Centre", "EUR"
    ABOUT = "The 11th World Congress on ADHD will take place"
    SKIP = re.compile(r"Press Registration")
    who = staticmethod(lambda cell: re.sub(r"\s*\d\)$", "", plain(cell)))


class WSPCHSExtractor(Listed):
    SOCIETY, SPECIALTY, ORGANISER = "WSPCHS", "Cardiothoracic Surgery", "World Society for Pediatric and Congenital Heart Surgery"
    LISTING_URL = "https://wspchs.org/events/category/scientific-meetings/"
    ROW = re.compile(r"^(?P<title>[^\n]{12,})\n(?P<when>\d+ \w+(?: 20\d\d)? - \d+ \w+ 20\d\d)\n(?P<hall>[^\n,]+), [^\n]+\n(?P<city>[^\n,]+), (?P<country>[^\n]+)$", re.M)


class ISPRMExtractor(Listed):
    """The congress sites refuse automated visits, so only what the society's calendar says."""
    SOCIETY, SPECIALTY, ORGANISER = "ISPRM", "Rehabilitation Medicine", "International Society of Physical and Rehabilitation Medicine"
    LISTING_URL = "https://isprm.org/prm-events-calendar/"
    PLACES = (("https://isprm.org/events/isprm2027-congress/", "Bali", "Indonesia"), ("https://isprm.org/events/isprm2028-milan-italy/", "Milan", "Italy"))

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        text, out = "\n".join(page_lines(html)), []
        for url, city, land in self.PLACES:
            year = re.search(r"isprm(20\d\d)", url)[1]
            m = re.search(rf"ISPRM{year}[^\n]*{city}[^\n]*\n(?:[^\n]*\n){{0,2}}?(\d+ - \d+ [A-Z]{{3}})\n", text, re.I)
            start, end = days(f"{m[1].title()} {year}") if m else (None, None)
            if start and start >= today.isoformat():
                out.append({"title": f"ISPRM World Congress {year}", "booking_url": url, "start_date": start, "end_date": end, "hall": "", "city": city, "country": land})
        return out or None


class ISPDExtractor(Meeting):
    """The conference page itself asks for a browser check, so its prices can't be read."""
    SOCIETY, SPECIALTY, ORGANISER = "ISPD Prenatal", "Obstetrics & Gynaecology", "International Society for Prenatal Diagnosis"
    KNOWN_EVENTS = re.compile(r"Conference Website")
    LISTING_URL = "https://www.ispdhome.org/"
    TITLE = "ISPD International Conference on Prenatal Diagnosis and Therapy {year}"
    DAYS = re.compile(r"Conference in Calgary and Online, (?P<when>\d+-\d+ \w+ 20\d\d)")
    CITY, COUNTRY = "Calgary", "Canada"

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().read(shell, html, url, out)
        out["event_format"] = "hybrid"
        return None


class ASMExtractor(Listed):
    SOCIETY, SPECIALTY, ORGANISER = "ASM", "Microbiology", "American Society for Microbiology"
    LISTING_URL = "https://asm.org/events"
    COUNTRY = "United States"
    ROW = re.compile(r"^(?P<title>[^\n]+)\n(?P<when>[A-Z]\w+\.? \d+ - (?:[A-Z]\w+\.? )?\d+, 20\d\d)\n\|\nEvent\n(?P<hall>McCormick[^\n]*)?(?P<city>[^\n]*)$", re.M)
    LANDS = {"NV": "United States"}
    KNOWN = re.compile(r"^\$(?:225|250|275|425|450|475|35|125)$|\| \$\d\d$")                  # workshops and other extras
    PAGES = {"Microbe": Page("https://asm.org/events/asm-microbe", about="For four days in Chicago", fees="https://asm.org/events/asm-microbe/registration", tables=("",))}

    def title(self, m: "re.Match[str]", start: str) -> str:
        name = re.sub(r"^The ", "", m["title"].strip())
        return name if "ASM" in name else f"ASM {name}"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = super().list_events(html, today)
        for s in out or []:
            s["city"] = "Chicago" if s["hall"].startswith("McCormick") else s["city"].split(",")[0]
        return out


class WPAExtractor(Listed):
    SOCIETY, SPECIALTY, ORGANISER = "WPA", "Psychiatry", "World Psychiatric Association"
    LISTING_URL = "https://www.wpanet.org/upcoming-congresses-events"
    HOME = "https://www.wpanet.org/"
    KNOWN_EVENTS = re.compile(r"(?i)nominations|webinar|geneva prize|Taipei")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        text, home, out = "\n".join(page_lines(html)), "\n".join(page_lines(self.get(self.HOME))), []
        for m in re.finditer(r"^(\w{3}) (20\d\d)\n(\d+ - \d+)\n(\d+th World Congress of Psychiatry)\n[^\n]+\n([^\n,]+), ([^\n]+)$", text, re.M):
            start, end = days(f"{m[3]} {m[1]} {m[2]}")
            if start and start >= today.isoformat():
                out.append({"title": f"{m[4]} {m[2]}", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{m[2]}", "start_date": start, "end_date": end, "hall": "", "city": m[5], "country": m[6].replace("Colombie", "Colombia")})
        for m in re.finditer(r"^(WPA Regional Congress[^\n]*)\n[^\n]+\n([^\n,]+), ([^\n]+)\n(\d+ \w{3} 20\d\d)-(\d+ \w{3} 20\d\d)$", home, re.M):
            start, end = days(m[4])[0], days(m[5])[0]
            if start and start >= today.isoformat():
                out.append({"title": f"WPA Regional Congress {m[3]} {start[:4]}", "booking_url": self.HOME, "source_url": f"{self.HOME}#regional-{start}", "start_date": start, "end_date": end, "hall": "", "city": m[2], "country": m[3]})
        return out or None


class ANZAHPEExtractor(Meeting):
    """The price lists run down the page: three prices under each ticket; workshops and dinners follow."""
    SOCIETY, SPECIALTY, ORGANISER = "ANZAHPE", "Medical Education", "Australian and New Zealand Association for Health Professional Educators"
    LISTING_URL = "https://www.anzahpeconference.com.au/call-for-abstracts"
    TITLE, FEES = "ANZAHPE Annual Conference {year}", "https://www.anzahpeconference.com.au/register-here"
    DAYS = re.compile(r"held in Sydney, Australia from the (?P<when>\d+ - \d+ \w+ 20\d\d)")
    CITY, COUNTRY, CURRENCY = "Sydney", "Australia", "AUD"
    KNOWN = re.compile(r"^\$(?:195|95|265|135|90|180)$")
    LINE = re.compile(r"^(Registration (?:Full|Day)[^\n]*)\n(ANZAHPE Member[^\n]*\n)?\$(\d+)\n\$(\d+)\n\$(\d+)$", re.M)

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        text, out = "\n".join(page_lines(html)), []
        m = re.search(r"Earlybird\nBefore (\d+ \w+ 20\d\d)\nStandard\nBefore (\d+ \w+ 20\d\d)\nLate\nAfter", text)
        if not m or m[1][-4:] != str(start.year):
            return []
        early = date.fromisoformat(days(m[1])[0]).toordinal() - 1                 # "before 5 May" = until the 4th
        for who, more, *cost in self.LINE.findall(text):
            who = re.sub(r"\*\d", "", re.sub(r"^Registration (Full|Day) ?- ?", r"\1 registration - ", who) + more.strip()).strip(" -")
            who = re.sub(r"\s+-\s+", " \u00b7 ", who).replace("incl. ANZAHPE Membership", "including ANZAHPE membership").replace("nations/delegates", "nations / delegates")
            out += [tier([who, n], float(c), "AUD", n == "Early Bird", date.fromordinal(early).isoformat() if n == "Early Bird" else None) for n, c in zip(("Early Bird", "Standard", "Late"), cost)]
        return out


class IOISExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "IOIS", "Ophthalmology", "International Ocular Inflammation Society"
    LISTING_URL = "https://iois.info/"
    TITLE, FEES = "IOIS Congress {year}", LISTING_URL + "page.php?edi_id=1699"
    DAYS = re.compile(r"Mark your calendar now: (?P<when>\d+\u2013\d+ \w+ 20\d\d)\.")
    CITY, COUNTRY, CURRENCY, UPTO = "Fukuoka", "Japan", "EUR", "REGISTRATION FEE FOR LOCAL DELEGATES"
    ABOUT = "IOIS is heading to Japan."
    KNOWN = re.compile(r"(?i)EUR (?:80|85|125|200)\b|gala|local|JPY|accompany")
    who = staticmethod(lambda cell: re.sub(r"^- |\*", "", plain(cell)).replace(" - ", " \u00b7 "))

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        got = super().tickets(html, start) if f"July 9, {start.year}" in plain(html) else []
        return [{**t, "tier_label": re.sub(r"^IOIS 4-days INTERNATIONAL CONGRESS \u00b7 ", "", t["tier_label"]).replace("BEFORE", "Before").replace("AFTER", "After")} for t in got if "uveitis course" not in t["tier_label"]]


class SNISExtractor(Listed):
    SOCIETY, SPECIALTY, ORGANISER = "SNIS", "Radiology", "Society of NeuroInterventional Surgery"
    LISTING_URL = "https://snisonline.org/meetings/"
    COUNTRY = "United States"
    KNOWN = re.compile(r"Waiting List")
    ROW = re.compile(r"^(?P<title>[^\n]+)\n(?P<when>\w+ \d+ - \w+ \d+, 20\d\d)\n(?P<hall>The Broadmoor|Prince Waikiki Hotel|[^\n]+?) (?P<city>Colorado Springs|Honolulu|[A-Z][a-z]+), (?P<country>[A-Z]{2})$", re.M)
    LANDS = {"CO": "United States", "HI": "United States"}

    def title(self, m: "re.Match[str]", start: str) -> str:
        return re.sub(r"^20\d\d ", "", m["title"])

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        """The winter summit has a booking form for each way to attend."""
        super().read(shell, html, url, out)
        forms = re.findall(r'(?is)<a\b[^>]*href="(https://members\.snisonline\.org/ap/Events/Register/\w+)"[^>]*>(?:\s|<[^>]+>)*(In-Person|Virtual) Attendee Registration', html)
        if "Summit" not in shell["title"] or len({w for _, w in forms}) != 2:
            return None
        got = []
        for at, way in dict.fromkeys(forms):
            page = page_lines(event_site.shown(at, self.page or getattr(getattr(self, "browser", None), "page", None), "text=/\\$\\d{2,}/"))       # scripts fill the prices in
            if not any("Summit" in ln and shell["start_date"][:4] in ln for ln in page):
                return None
            rows = re.findall(r"^([A-Z][^\n]*?) Registration\n\$([\d,]+)$", "\n".join(page), re.M)
            if not rows:
                return None
            got += [tier([re.sub(rf" {way}$", "", who), way], float(cost.replace(",", "")), "USD") for who, cost in rows]
        out["event_format"] = "hybrid"
        return whole(got, forms[0][0])


class ADLMExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "ADLM", "Pathology", "Association for Diagnostics & Laboratory Medicine"
    LISTING_URL = "https://meeting.myadlm.org"
    TITLE = "ADLM Annual Meeting {year}"
    DAYS = re.compile(r"is being held in Chicago, IL, USA, (?P<when>\w+ \d+-\d+, 20\d\d)")
    CITY, ABOUT = "Chicago", "ADLM 2027 unites"


class AIDHExtractor(DrawnReader, Meeting):
    """Each ticket stands on one line with its price, under a heading for the time or the kind of ticket."""
    DRAWN, SELECTOR, OWN_NAME = re.compile(r"https://digitalhealth\.org\.au/"), "h1, h2", True             # an ordinary request gets "520"
    SOCIETY, SPECIALTY, ORGANISER = "AIDH", "Digital Health", "Australasian Institute of Digital Health"
    KNOWN = re.compile(r"SANE|\$14\b|Lila|Rachel")
    LISTING_URL = "https://digitalhealth.org.au/hic/"
    TITLE, FEES, VENUE = "HIC{year}: Health, Innovation and Community Conference", LISTING_URL + "register/", LISTING_URL
    DAYS = re.compile(r"\n(?P<when>\d+ \u2013 \d+ \w+ 20\d\d) \| BCEC Brisbane", re.I)
    CITY, COUNTRY, CURRENCY = "Brisbane", "Australia", "AUD"
    HALL = "BCEC Brisbane"

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        got = super().read(shell, html, url, out)
        if out.get("venue_name") == self.HALL:
            out["venue_name"] = "Brisbane Convention & Exhibition Centre"
        return got

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        lines, out, group, last = page_lines(html), [], "", None
        names = {"Early Bird": "Early Bird", "Standard": "Standard", "SINGLE DAY": "Single day", "STUDENTS": "Students", "SPEAKER": "Speaker"}
        for ln in lines:
            group = names.get(ln, "" if ln == "GROUP MEMBER" else group)
            m = re.match(r"Until (\d+ \w+ 20\d\d)", ln)
            last = days(m[1])[0] if m and group == "Early Bird" else last
            m = re.fullmatch(r"((?:AIDH |Non-)?Member)? ?\$([\d,]+)", ln)
            if m and group:
                out.append(tier([group if group != "Early Bird" else "", m[1] or "", "Early Bird" if group == "Early Bird" else ""], float(m[2].replace(",", "")), "AUD", group == "Early Bird", last if group == "Early Bird" else None))
        return out if last and last[:4] == str(start.year) else []


class CSANZExtractor(Listed):
    """Its list spreads each day over three lines and gives the first day only; an event's page has both days and the hall."""
    SOCIETY, SPECIALTY, ORGANISER = "CSANZ", "Cardiology", "Cardiac Society of Australia and New Zealand"
    KNOWN = re.compile(r"\$600-\$900")
    LISTING_URL = "https://www.csanz.edu.au/Shared_Content/Events/Event-Listing.aspx"
    COUNTRY = "Australia"
    AT = "https://www.csanz.edu.au/EventDetail?EventKey="
    KEYS = (("Nurse Practitioner", "NPS{y}"), ("Congenital Echocardiography", "APCEC20{y}"), ("Pulse Field", "PFA20{y}"), ("Indigenous", "ICHC20{y}"), ("ECHO ASIA", "ECHOASIA{y}"), ("Adult Congenital", "ANZACHD{y}"))
    ROW = re.compile(r"^(?P<d>\d\d)\n(?P<m>[A-Z][a-z]{2})\n(?P<y>20\d\d)\n\d+:\d\d [ap]m ?-?(?:\n\d+:\d\d [ap]m)?[ \n](?P<city>[A-Z][\w ]+)\n(?:Education|Conference|Scientific Meeting)\n(?P<title>[^\n]+)$", re.M)
    ABOUT = {"Nurse": "The popular annual Nurse Practitioner", "Echocardiography": "CSANZ is pleased to endorse the Australasian", "Pulse": "This Summit will bring together", "Indigenous": "", "ECHO": "This year's program will bring", "Adult": ""}

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        for m in self.ROW.finditer("\n".join(page_lines(html))):
            start, name = days(f"{m['d']} {m['m']} {m['y']}")[0], m["title"].strip()
            key = next((k for w, k in self.KEYS if w in name), "")
            if not start or not key:
                self.unread.append(f"an event without a known page: {name[:60]} {m['d']} {m['m']} {m['y']}")
                continue
            url = self.AT + key.format(y=start[2:4])
            page = "\n".join(page_lines(self.get(url)))
            two = re.search(r"(\d+ \w+ 20\d\d) to\n\w+day, (\d+ \w+ 20\d\d)\n", page)
            end = days(two[2])[0] if two and days(two[1])[0] == start else start
            if start >= today.isoformat():
                out.append({"title": name if re.search(r"20\d\d", name) else f"{name} {start[:4]}", "booking_url": url, "start_date": start, "end_date": end, "hall": "", "city": m["city"].strip(), "country": "New Zealand" if m["city"].strip() in ("Auckland", "Wellington", "Christchurch") else ""})
        return out or None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        text = "\n".join(page_lines(html))
        m = re.search(r"\nVenue: ([^\n]+)\n", text) or re.search(r"\$\d+-\$\d+\n[^\n]+\n(Harry Perkins Institute of Medical Research)\n", text) or re.search(r"at the (Adelaide Convention Centre)", text)
        super().read({**shell, "hall": m[1] if m else ""}, html, url, out)
        starts = next((a for k, a in self.ABOUT.items() if k in shell["title"]), "")
        out["description"] = next((ln for ln in page_lines(html) if starts and ln.startswith(starts)), "")
        return None


class ADSExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "ADS", "Diabetes & Endocrinology", "Australian Diabetes Society"
    KNOWN_EVENTS = re.compile(r"Advancements and Technologies Summit")
    LISTING_URL = "https://diabetescongress.com.au/"
    TITLE, VENUE = "Australasian Diabetes Congress {year}", LISTING_URL
    DAYS = re.compile(r"at the Adelaide Convention Centre, (?P<when>\w+ \d+ - \d+, 20\d\d)")
    CITY, COUNTRY, HALL, ABOUT, FEES = "Adelaide", "Australia", "Adelaide Convention Centre", "We are delighted to host the", LISTING_URL + "registration"
    KNOWN = re.compile(r"^\$(?:75|150|85)$|^(?:US)?\$(?:225|255|440)(?:\.00)?\b|Registration fee|\$88\b|Earlybird .until")                                        # dinner and reception tickets

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        text, out = "\n".join(page_lines(html)), []
        m = re.search(r"Super Earlybird : [^\n]+ - (\d+ \w+ 20\d\d)\nEarlybird : [^\n]+ - (\d+ \w+ 20\d\d)\n", text)
        found = [t for t in tables(html) if re.search(r"Member Rates", plain(t))]
        if not m or days(m[2])[0][:4] != str(start.year) or len(found) != 2:
            return []
        for t in found:
            t = re.sub(r"(?is)<tr\b.*?</tr>", lambda r: "" if re.search(r"Earlybird ?:", plain(r[0])) else r[0], t)
            got = rates(t, start, "AUD", "Non-Member" if "Non-Member" in plain(t) else "Member", heads=[f"Super Earlybird until {m[1]}", f"Earlybird until {m[2]}", "Standard"])
            if not got:
                return []
            out += got
        return out


class IFSOExtractor(Listed):
    """The world congresses, and the chapter meetings that have sites of their own. The European chapter's is listed from another source."""
    SOCIETY, SPECIALTY, ORGANISER = "IFSO", "General Surgery", "International Federation for the Surgery of Obesity and Metabolic Disorders"
    LISTING_URL = "https://www.ifso.com/world-congress/"
    LATER = re.compile(r"^(?P<title>[XVI]+ World Congress)\nIFSO (?P<city>[A-Z\u00c0-\u00dd ]+) 20\d\d\n[^\n]+\n(?P<when>\d+-\d+ \w+ 20\d\d)$", re.M)
    LANDS = {"Paris": "France", "Seoul": "South Korea", "S\u00e3o Paulo": "Brazil", "Barcelona": "Spain"}
    KNOWN_EVENTS = re.compile(r"(?i)IFSO (?:barcelona|s\u00e3o paulo)|EC & EASO")
    CHAPTERS = (("https://ifsoapc2027.com/", "IFSO Asia Pacific Chapter Meeting & OBES Congress", re.compile(r"(\d+ \w+ \u2013 \d+ \w+ 20\d\d) \| Singapore"), "Singapore", "Singapore"),
                ("https://www.ifsomenac2027.com/index.php", "IFSO Middle East and North Africa Chapter Congress", re.compile(r"(?i)Manama[^\n]{0,80}?((?:\d+\w* ?(?:-|\u2013|to) ?)?\d+\w* (?:of )?\w+,? 20\d\d)"), "Manama", "Bahrain"))

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        for m in self.LATER.finditer("\n".join(page_lines(html))):
            start, end = days(m["when"])
            city = m["city"].title()
            if start and start >= today.isoformat():
                at = f"https://ifso{start[:4]}.org/" if start[:4] == "2027" else self.LISTING_URL
                out.append({"title": f"IFSO World Congress {start[:4]}", "booking_url": at, "source_url": at if at != self.LISTING_URL else f"{at}#{start[:4]}", "start_date": start, "end_date": end, "hall": "", "city": city, "country": self.LANDS.get(city, "")})
        for url, name, when, city, land in self.CHAPTERS:
            m = when.search("\n".join(page_lines(self.get(url))))
            start, end = days(m[1]) if m else (None, None)
            if start and start >= today.isoformat():
                out.append({"title": f"{name} {start[:4]}", "booking_url": url, "start_date": start, "end_date": end, "hall": "", "city": city, "country": land})
            elif not m:
                self.unread.append(f"no day read for {name}")
        return out or None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().read(shell, html, url, out)
        out["description"] = next((ln for ln in page_lines(html) if re.match(r"Join us (?:for|in) .{60}|This landmark gathering", ln)), "")
        start = date.fromisoformat(shell["start_date"])
        if shell["city"] == "Singapore":
            fees, until, row = url + "registration/", r"EARLY BIRD\nUntil (\w+ \d+, 20\d\d)", r"^\*{0,2} ?(?P<who>[A-Z][^\n$]+)\n(?P<a>\$ \d+)\n(?P<b>\$ \d+)$"
            periods, extra = (("Early Bird", until), ("Regular", "")), r"^(?P<who>[A-Z][^\n]+)\n(?P<a>\d+ USD)$"
        elif shell["city"] == "Manama":
            fees, until, row = "https://www.ifsomenac2027.com/registration.php", r"Early Bird \(Until (\d+ ?\w\w \w+ 20\d\d)\)", r"^(?P<who>[A-Z][^\n]+)\n(?P<a>USD [\d.]+)\n(?P<b>USD [\d.]+)\n(?P<c>USD [\d.]+)$"
            periods, extra = (("Early Bird", until), ("Regular", ""), ("On-site", "")), r"^(?P<who>[A-Z][^\n]+)\n(?P<a>USD \d+)$"
        else:
            return None
        text = re.sub(r"(?<=\d) (?=(?:st|nd|rd|th) )", "", "\n".join(page_lines(self.get(fees)))).replace("| ", " / ")
        out["organiser_url"] = fees
        got = rows_of(text, re.compile(row, re.M), periods, start)
        shop = [tier(["Workshop", re.sub(r" \(\d+\w\w \w+ 20\d\d\)", "", m["who"])], float(m["a"].replace("USD", "")), "USD") for m in re.finditer(extra, text, re.M)]
        return whole(got + shop, fees) if got else None


class WAMLExtractor(Meeting):
    """The booking page shows the early prices only."""
    SOCIETY, SPECIALTY, ORGANISER = "WAML", "Forensic & Legal Medicine", "World Association for Medical Law"
    KNOWN_EVENTS = re.compile(r"RFP|Pre-Congress")
    LISTING_URL = "https://wafml.memberlodge.org/Program-and-Abstract-Information-2027"
    TITLE, FEES, VENUE = "World Congress on Medical Law {year}", "https://wafml.wildapricot.org/event-6450326", LISTING_URL
    HOME = "https://wafml.memberlodge.org/"
    DAYS = re.compile(r"\n(?P<when>\d+ \u2013 \d+ \w+ 20\d\d)\nThe Capital on the Park")
    CITY, COUNTRY, HALL, ADDRESS = "Sandton", "South Africa", "The Capital on the Park", "101 Katherine Street"

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        text = "\n".join(page_lines(html))
        m = re.search(r"early registration deadline for our (20\d\d) Congress is (\w+ \d+, 20\d\d)", plain(self.get(self.HOME)))
        if f"24 Aug {start.year}" not in text or not m or m[1] != str(start.year):
            return []
        return [tier([w.replace(" Non Member", " Non-Member"), "Early Bird"], float(c), "USD", True, days(m[2])[0]) for w, c in re.findall(r"^(.+?) \(EARLY BIRD FEE\)(?: - REQUEST CODE)? \u2013 \$([\d.]+)$", text, re.M)]


class APLARExtractor(Listed):
    SOCIETY, SPECIALTY, ORGANISER = "APLAR", "Rheumatology", "Asia Pacific League of Associations for Rheumatology"
    KNOWN = re.compile(r"Venue: Kuala")
    LISTING_URL = "https://aplar.org/events/29th-asia-pacific-league-of-associations-for-rheumatology-congress/"
    COURSE = "https://aplar.org/events/aplar-short-course-vasculitis-foundation-course-2027/"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, text = [], "\n".join(page_lines(html))
        m = re.search(r"Dates: (\d+\w* \u2013 \d+\w* \w+ 20\d\d)\nVenue: ([^\n,]+), (\w+)", text)
        start, end = days(re.sub(r"(?<=\d)(?:st|nd|rd|th)", "", m[1])) if m else (None, None)
        if not start:
            self.unread.append("no day read for the congress")
            return None
        if start >= today.isoformat():
            out.append({"title": f"Asia-Pacific League of Associations for Rheumatology Congress (APLAR {start[:4]})", "booking_url": self.LISTING_URL, "start_date": start, "end_date": end, "hall": "", "city": m[2], "country": m[3]})
        m = re.search(r"APLAR Short Course: ([^\n]+)\nDuration: (\d+ \w+ 20\d\d) \u2013 (\d+ \w+ 20\d\d)", "\n".join(page_lines(self.get(self.COURSE))))
        start, end = (days(m[2])[0], days(m[3])[0]) if m else (None, None)
        if start and start >= today.isoformat():
            out.append({"title": f"APLAR Short Course: {m[1]}", "booking_url": self.COURSE, "start_date": start, "end_date": end, "hall": "Online", "city": "", "country": ""})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().read(shell, html, url, out)
        if shell["hall"] == "Online":
            out["event_type"] = "course"
            out["description"] = next((ln for ln in page_lines(html) if ln.startswith("To provide rheumatologists")), "")
        return None


class SICOTExtractor(Meeting):
    """The prices on its page are still those of last year's congress."""
    SOCIETY, SPECIALTY, ORGANISER = "SICOT", "Trauma & Orthopaedics", "International Society of Orthopaedic Surgery and Traumatology"
    LISTING_URL = "https://sicot-congress.org"
    TITLE = "SICOT Orthopaedic World Congress {year}"
    DAYS = re.compile(r"\n(?P<when>\d+ - \d+ \w+ 20\d\d) \u2506 ISTANBUL")
    CITY, COUNTRY, ABOUT = "Istanbul", "Turkey", "Istanbul, T\u00fcrkiye\u2019s captivating"


class IHSExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "IHS", "Neurology", "International Headache Society"
    LISTING_URL = "https://ihc2027.org/"
    TITLE, VENUE = "International Headache Congress (IHC {year})", LISTING_URL + "venue/"
    DAYS = re.compile(r"Athens, Greece \u00b7 (?P<when>\d+\u2013\d+ \w+ 20\d\d)")
    CITY, COUNTRY, ABOUT = "Athens", "Greece", "It is our distinct honour and pleasure"


class SRSExtractor(Listed):
    """Spine Next takes its guests by application only."""
    SOCIETY, SPECIALTY, ORGANISER = "SRS", "Trauma & Orthopaedics", "Scoliosis Research Society"
    LISTING_URL = "https://www.srs.org/Meetings-Conferences"
    HOME, SITE = "https://www.srs.org/", "https://www.srs.org/Meetings-Conferences/"
    ROW = re.compile(r"^(?P<title>[^\n]+)\n(?P<city>[A-Z][\w ]+), (?:[A-Z]\w+, )?(?P<country>[A-Z]\w+)\n(?P<when>\w{3} \d+, 20\d\d - \w{3} \d+, 20\d\d)$", re.M)
    KNOWN_EVENTS = re.compile(r"Spine Next")
    KNOWN = re.compile(r"(?i)DKK|\$195\+\+|per night")
    PAGES = {"Regional Scientific": Page(SITE + "Regional-Scientific-Meeting/RSM-2027", about="Please join us March", tables=("",)),
             "IMAST": Page(SITE + "IMAST/IMAST2027", about="Please join us April", tables=("",)),
             "Annual Meeting": Page(SITE + "Annual-Meeting/62nd-Annual-Meeting", about="Please join us September"),
             "Nijmegen": Page("https://www.srs.org/SRS-Events/Spine-Deformity-Solutions-A-Hands-On-Course-Nijmegen-2027", says="Nijmegen {year}")}

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        got = (super().list_events(html, today) or []) + (super().list_events(self.get(self.HOME), today) or [])
        once = {s["title"]: s for s in got if "Spine Next" not in s["title"]}
        return list(once.values()) or None

    def title(self, m: "re.Match[str]", start: str) -> str:
        name = re.sub(r"^20\d\d ", "", m["title"])
        return name if "SRS" in name or "IMAST" in name else "SRS " + name


class AASTExtractor(Meeting):
    """Its page gives the first day; the last one is not published yet."""
    SOCIETY, SPECIALTY, ORGANISER = "AAST", "General Surgery", "American Association for the Surgery of Trauma"
    KNOWN_EVENTS = re.compile(r"Forms Due|Applications Close|ROBO-TRACS|Grand Rounds")
    LISTING_URL = "https://www.aast.org/annual-meeting/program"
    TITLE, VENUE = "Annual Meeting of AAST & Clinical Congress of Acute Care Surgery {year}", LISTING_URL
    DAYS = re.compile(r"\(times tbc\)\n(?P<when>\w+ \d+, 20\d\d)\n")
    CITY, HALL = "Chicago", "Hyatt Regency Chicago"
    SUMMIT = "https://www.aast.org/education/pss.html"

    def more_events(self, html: str, today: date) -> List[Dict[str, Any]]:
        text = "\n".join(page_lines(self.get(self.SUMMIT)))
        m = re.search(r"Practical Surgery Summit\n(\w+ \d+ - \d+, 20\d\d)\nPhoenix, Arizona", text)
        start, end = days(m[1]) if m else (None, None)
        return [{"title": f"AAST Practical Surgery Summit {start[:4]}", "booking_url": self.SUMMIT, "start_date": start, "end_date": end, "city": "Phoenix", "country": "United States", "hall": "Hyatt Regency Phoenix" if "Hyatt Regency Phoenix" in text else ""}] if start else []


class AAPPerioExtractor(Meeting):
    """The meeting of the year has a site of its own; the later ones are listed by the academy."""
    SOCIETY, SPECIALTY, ORGANISER = "AAP Periodontology", "Dentistry", "American Academy of Periodontology"
    KNOWN = re.compile(r"^(?:US)?\$(?:182|195|200)(?:\.00)?\b|^Course Fee")
    LISTING_URL = "https://www.perio.org/ce-meetings/future-aap-annual-meetings/"
    TITLE, FEES, VENUE = "American Academy of Periodontology Annual Meeting {year}", "https://am2027.perio.org/registration/", "https://am2027.perio.org/"
    DAYS = re.compile(r"Annual Meeting\n(?P<when>\w+ \d+ \u2013 \d+, 20\d\d)\nBoston")
    CITY, ABOUT, ABOUT_AT = "Boston", "Connect with periodontal colleagues", FEES
    LATER = re.compile(r"Annual Meeting\n(?P<when>\w+ \d+ \u2013 \d+, 20\d\d)\n(?P<city>Denver|Nashville)$", re.M)
    ROWS = re.compile(r"^(?!Spouse)(?P<who>[A-Z][^\n$]+)\n(?P<a>\$\d+)\n(?P<b>\$\d+)\n(?P<c>\$\d+)$", re.M)
    PERIODS = (("Early Bird", r"Early bird:\n(.+ 20\d\d)\n"), ("Advance", r"Advance:\n(.+ 20\d\d)\n"), ("On-site", ""))


class ANAExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "ANA", "Neurology", "American Neurological Association"
    KNOWN_EVENTS = re.compile(r"UPMC|Neurologist|Dec \d+, 2026 -")
    LISTING_URL = "https://myana.org/meetings/future-annual-meeting-dates/"
    TITLE, VENUE = "ANA Annual Meeting {year}", LISTING_URL
    DAYS = re.compile(r"\n(?P<when>\w+ \d+ \u2013 \d+, 20\d\d)\nOpening Symposium: [^\n]+\nChicago Marriott")
    CITY, HALL = "Chicago", "Chicago Marriott Downtown Magnificent Mile"
    LATER = re.compile(r"^(?P<when>\w+ \d+\u2013\d+, 20\d\d)\nOpening Symposium: [^\n]+\n(?P<hall>The Westin (?P<city>Boston) Seaport District)$", re.M)


class ISSExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "ISS", "Radiology", "International Skeletal Society"
    LISTING_URL = "https://internationalskeletalsociety.com/upcoming-meetings/2027-annual-meeting/"
    TITLE, VENUE = "ISS Annual Meeting {year}", LISTING_URL
    DAYS = re.compile(r"\n(?P<when>\w+ \d+-\d+, 20\d\d)\nBeurs van Berlage")
    CITY, COUNTRY, HALL = "Amsterdam", "Netherlands", "Beurs van Berlage"


class AAOMExtractor(Listed):
    """Its joint meeting with the European society, and the oncology symposium booked at Baptist Health."""
    SOCIETY, SPECIALTY, ORGANISER = "AAOM", "Dentistry", "American Academy of Oral Medicine"
    LISTING_URL = "https://www.aaom.com/other-events"
    ROW = re.compile(r"^(?P<title>20\d\d [^\n]+)\n(?P<when>[A-Z][a-z]+ \d+[^\n]*20\d\d)\n(?:Baptist Health\n)?(?P<city>[A-Z][\w ]+), (?P<country>[A-Z]\w+)$", re.M)
    LANDS = {"Florida": "United States"}
    KNOWN_EVENTS = re.compile(r"Category: |Beyond Histology|Save the date")
    KNOWN = re.compile(r"\$1\.00")
    PAGES = {"Oral Oncology": Page("https://cmeonline.baptisthealth.net/oraloncology", about="This symposium will explore", hall="Hilton Miami Dadeland", tables=("",))}

    def title(self, m: "re.Match[str]", start: str) -> str:
        name = re.sub(r"^20\d\d ", "", m["title"])
        return "AAOM / " + name if "AAOM" not in name else name

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        got = super().read(shell, html, url, out)
        return got._replace(tiers=[{**t, "is_early_bird": False, "early_bird_deadline": None} for t in got.tiers]) if got else got      # its columns are groups of people


class ISDEExtractor(Meeting):
    """Registration opens in March."""
    SOCIETY, SPECIALTY, ORGANISER = "ISDE", "Gastroenterology", "International Society for Diseases of the Esophagus"
    LISTING_URL = "https://isde-congress.net/"
    TITLE, VENUE = "ISDE World Congress for Esophageal Diseases {year}", LISTING_URL
    DAYS = re.compile(r"taking place (?P<when>\w+ \d+\u2013\d+, 20\d\d), in Utrecht")
    LATER_AT = "https://isde-congress.net/bid_guidelines/"
    LATER = re.compile(r"^(?P<when>\w+ \d+-\d+, 20\d\d) \u2013 (?P<city>[^\n,]+), (?P<land>\w+)$", re.M)
    CITY, COUNTRY, HALL, ABOUT = "Utrecht", "Netherlands", "Royal Jaarbeurs", "It is my great pleasure to invite you to the 23rd ISDE"


class APHPBAExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "A-PHPBA", "General Surgery", "Asian-Pacific Hepato-Pancreato-Biliary Association"
    LISTING_URL = "https://www.aphpba2027.com/"
    TITLE, VENUE = "A-PHPBA Congress {year}", LISTING_URL
    DAYS = re.compile(r"\n(?P<when>\w+ \d+ - \d+, 20\d\d)\nBEXCO")
    CITY, COUNTRY, HALL = "Busan", "South Korea", "BEXCO"
    KNOWN_EVENTS = re.compile(r"(?i)terms|content|accounts")


class ICOIExtractor(Listed):
    SOCIETY, SPECIALTY, ORGANISER = "ICOI", "Dentistry", "International Congress of Oral Implantologists"
    LISTING_URL = "https://www.icoi.org/upcoming-events/"
    ROW = re.compile(r"^(?P<title>[^\n]+)\nDate: (?P<when>\w+ \d+(?:-\d+)?,? 20\d\d)\nLocation: (?P<city>[^\n,]+), (?P<country>[^\n]+)$", re.M)
    LANDS = {"California": "United States", "CA": "United States", "FL": "United States", "NY": "United States", "NJ": "United States"}
    KNOWN_EVENTS = re.compile(r"(?i)poster presentations|20(?:22|23|24|25)")
    KNOWN = re.compile(r"(?i)hotel|per night|room|accompan|guest|Omni|^Location: |Location: (?:Palm Springs|San Jose|Orlando)")
    PAGES = {"Central America": Page("https://www.icoi.org/central-america-symposium-san-jose-costa-rica/", tables=("",)),
             "Winter Implant": Page("https://www.icoi.org/winter-implant-symposium-palm-springs/", says="Feb 4\u20136, {year}", about="Achieving osseointegration", tables=("",), hall="Omni Rancho Las Palmas Resort & Spa", address="41000 Bob Hope Dr., Rancho Mirage",
                                    who=lambda cell: re.sub(r" (?:Faculty credentials|Proof of full-time status) required$", "", plain(cell)))}

    def title(self, m: "re.Match[str]", start: str) -> str:
        name = re.sub(r" with (?:Prof\. )?Dr\. .+$", "", re.sub(r"^\d+\w\w Annual ", "", m["title"]))
        return name if "ICOI" in name else f"ICOI Course: {name}"

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        got = super().read(shell, html, url, out)
        if shell["title"].startswith("ICOI Course"):
            out["event_type"] = "course"
        if not got:
            return got
        member = "" if any("ICOI Member" in t["tier_label"] for t in got.tiers) else ", ICOI Member"
        for t in got.tiers:
            who, _, when = t["tier_label"].partition(" \u00b7 ")
            t["tier_label"] = who if who == "Non-Member" else f"{who}{member} \u00b7 {when.replace('AFTER', 'After').replace('FEB', 'Feb').replace('DEC', 'Dec')}"
        return got


class IMSExtractor(Listed):
    SOCIETY, SPECIALTY, ORGANISER = "IMS", "Haematology", "International Myeloma Society"
    LISTING_URL = "https://www.myelomasociety.org/events/"
    KNOWN = re.compile(r"(?i)membership|IEC-Pricing")                       # a picture from 2023 without a year on it
    ROW = re.compile(r"^(?P<title>[^\n]+)\n(?P<when>[A-Z]\w+ \d+ - (?:[A-Z]\w+ )?\d+, 20\d\d)\n- (?P<place>[^\n]+)$", re.M)
    PLACES = {"Boston": "United States", "Beijing": "China", "Brussels": "Belgium", "New Delhi": "India"}
    HALLS = ("Boston Marriott Long Wharf", "Renaissance Beijing Wangfujing Hotel")
    PAGES = {"Beijing": Page("https://www.myelomasociety.org/events/educational-workshop-in-beijing-china/", about="Join us for a dynamic",
                             rows=re.compile(r"^(?P<who>Member|Nonmember|Trainee|Industry)\n(?P<a>\d+ USD|Free)\n(?:\d+ USD|Free)$", re.M), periods=(("", ""),)),        # the second price is for the recordings
             "Immune Effector": Page("https://www.myelomasociety.org/events/8th-immune-effector-cell-therapies-in-multiple-myeloma-workshop/")}

    def title(self, m: "re.Match[str]", start: str) -> str:
        name = re.sub(r"^\d+\w\w (?:Annual )?", "", m["title"])
        return "IMS " + ("Annual Meeting & Exposition" if name.startswith("Meeting & Exp") else name)

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = super().list_events(html, today)
        places = {m["title"]: m["place"] for m in self.ROW.finditer("\n".join(page_lines(html)))}
        for s in out or []:
            at = next((p for t, p in places.items() if s["title"].replace("IMS ", "").rsplit(" 20", 1)[0] in t), "")
            s["city"] = next((c for c in self.PLACES if c in at), "")
            s["country"], s["hall"] = self.PLACES.get(s["city"], ""), next((h for h in self.HALLS if h in at), "")
        return out


class CSACIExtractor(Listed):
    """The society names 13 to 17 October for its meeting; the calendar entry leaves out the day before the sessions."""
    SOCIETY, SPECIALTY, ORGANISER = "CSACI", "Allergy & Immunology", "Canadian Society of Allergy and Clinical Immunology"
    LISTING_URL = "https://www.csaci.ca/events/"
    COUNTRY = "Canada"
    MEETING, WOMEN = "https://www.csaci.ca/event/2027-csaci-annual-scientific-meeting/", "https://www.csaci.ca/event/16104/"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        text, out = "\n".join(page_lines(html)), []
        m = re.search(r"(20\d\d) CSACI Annual Scientific Meeting (\w+ \d+ - \d+, 20\d\d) Come join us in (St\. John's)", text)
        start, end = days(m[2]) if m else (None, None)
        if start and start >= today.isoformat():
            out.append({"title": f"CSACI Annual Scientific Meeting {start[:4]}", "booking_url": self.MEETING if start[:4] == "2027" else self.LISTING_URL, "start_date": start, "end_date": end, "hall": "", "city": m[3], "country": ""})
        m = re.search(r"Women in Allergy 20\d\d Join Us on \w+ (\w+ \d+, 20\d\d)", text)
        start = days(m[1])[0] if m else None
        if start and start >= today.isoformat():
            out.append({"title": f"Women in Allergy {start[:4]}", "booking_url": self.WOMEN if start[:4] == "2027" else self.LISTING_URL, "source_url": f"{self.LISTING_URL}#women-in-allergy-{start[:4]}", "start_date": start, "end_date": start, "hall": "", "city": "", "country": ""})
        return out or None


class AAPLExtractor(Listed):
    SOCIETY, SPECIALTY, ORGANISER = "AAPL", "Medical Leadership", "American Association for Physician Leadership"
    LISTING_URL = "https://www.physicianleaders.org/pages/events"
    COUNTRY = "United States"
    FEES = "https://www.physicianleaders.org/products/2027-annual-leadership-conference"
    KNOWN = re.compile(r"^Sold out$")                                               # a word of the shop's own template
    ROW = re.compile(r"^(?P<when>\w+ \d+-\d+, 20\d\d)\n(?P<city>[A-Z][A-Z ]+)(?:, [A-Z]{2})?\n\w+ \d+-\d+\n(?P<title>[^\n]+)$", re.M)
    PAGES = {"Annual Leadership": Page(FEES, about="Join AAPL in Arizona")}

    LATER = "https://www.physicianleaders.org/pages/conference"
    CAPSTONE = "https://www.physicianleaders.org/pages/credentials-cpe-capstone"

    def title(self, m: "re.Match[str]", start: str) -> str:
        return re.sub(r"^20\d\d ", "", m["title"])

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = super().list_events(html, today)
        runs = re.findall(r"^(\w+ \d+ ?- ?\d+, 20\d\d) Live Online$", "\n".join(page_lines(self.get(self.CAPSTONE))), re.M)
        for start, end in [days(r) for r in runs] if out else []:                 # the list shows the next run only
            if start and start >= today.isoformat() and start not in {e["start_date"] for e in out}:
                out.append({"title": f"AAPL Certified Physician Executive (CPE) Capstone {start[:4]}", "booking_url": self.CAPSTONE, "source_url": "", "start_date": start, "end_date": end, "hall": "", "city": "LIVE ONLINE", "country": ""})
        for e in out or []:
            if "Capstone" in e["title"] and e["start_date"] != "2027-04-22":      # that run was stored without its day
                e["title"] = f"AAPL Certified Physician Executive (CPE) Capstone ({date.fromisoformat(e['start_date']):%B %Y})"
                e["source_url"] = f"{self.LISTING_URL}#capstone-{e['start_date']}"
        m = re.search(r"the Annual Leadership Conference returns to The (Westin Kierland Resort) in (Scottsdale) (\w+ \d+-\d+, 20\d\d)", plain(self.get(self.LATER)))
        start, end = days(m[3]) if m else (None, None)
        if out and start and start not in {e["start_date"] for e in out}:
            out.append({"title": f"AAPL Annual Leadership Conference {start[:4]}", "booking_url": self.LATER, "source_url": f"{self.LATER}#{start[:4]}", "start_date": start, "end_date": end, "hall": m[1], "city": m[2], "country": ""})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        self.KNOWN = re.compile(r".") if (shell.get("booking_url") or "").startswith(self.LATER + "#") else type(self).KNOWN      # that page shows the prices of the year before
        online = shell["city"].startswith("LIVE ONLINE")
        super().read({**shell, "city": "" if online else shell["city"].title(), "hall": "Online" if online else shell.get("hall") or ""}, html, url, out)
        if "Annual Leadership" not in shell["title"]:
            out["event_type"] = "course"
            page = self.get(self.CAPSTONE) if "Capstone" in shell["title"] else ""
            fee = re.search(r"a \$([\d,]+) tuition is due \d+ days prior to the event", plain(page))
            if not fee or not any(days(w)[0] == shell["start_date"] for w in re.findall(r"(\w+ \d+ ?- ?\d+, 20\d\d) Live Online", plain(page))):
                return None
            self.KNOWN = re.compile(r"^Application Fee: ")
            out["organiser_url"] = self.CAPSTONE
            told = re.search(r"Capstone program, you will be awarded (\d+) AMA PRA Category 1 CME Credits", plain(page))
            if told:
                out["cpd_points"], out["cpd_accredited"] = int(told[1]), True
                event_site.give_evidence(out, self.CAPSTONE, "strong", told[0])
            return whole([tier(["Tuition"], float(fee[1].replace(",", "")), "USD")], self.CAPSTONE)
        year, out_tiers = shell["start_date"][:4], []
        t = next((t for t in tables(self.get(self.FEES)) if "Registration Type" in plain(t)), "")
        m = re.search(r"Preview Rate Ends (\w+\. \d+) Early Bird [^|]*?\u2013 (\w+ \d+) Advanced [^|]*?\u2013 (\w+\. \d+) Standard", plain(t))
        if m and f"{year} AAPL Annual Leadership Conference" in plain(self.get(self.FEES)):
            out_tiers = rates(t, date.fromisoformat(shell["start_date"]), "USD", heads=[f"{n} until {d}, {year}" for n, d in zip(("Preview Rate", "Early Bird", "Advanced"), m.groups())] + ["Standard"])
        return whole(out_tiers, self.FEES)


class ASDSExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "ASDS", "Dermatology", "American Society for Dermatologic Surgery"
    LISTING_URL = "https://www.asds.net/AnnualMeeting"
    TITLE = "ASDS Annual Meeting {year}"
    CITY = "Chicago"
    LATER = re.compile(r"^20\d\d ASDS Annual Meeting - (?P<city>National Harbor|Chicago)\n(?P<when>\w+\. \d+[\u2013-]\d+, 20\d\d)\n(?P<hall>[^\n]+)$", re.M)
    ALSO = (Also("https://www.asds.net/Education/In-Person-Courses/Resident-Cosmetic-Symposium", r"^Date: (?P<when>\w+day, \w+ \d+ - \w+day, \w+ \d+, 20\d\d)\nLocation: Thompson Dallas", "ASDS Premier Annual Resident Cosmetic Symposium {year}", "Dallas", "Thompson Dallas", kind="course", about="The ASDS Premier Annual Resident"),
            Also("https://www.asds.net/Education/In-Person-Courses/Resident-Workshop-Energy-Based-Devices", r"^Date: (?P<when>\w+\. \d+, 20\d\d)\nLocation: Ardmore, PA", "ASDS Resident Workshop: Energy-Based Devices {year}", "Ardmore", kind="course", about="This exclusive workshop provides"),
            Also("https://www.asds.net/medical-professionals/education/live-courses/advanced-injection-techniques", r"^Date: (?P<when>\w+day, \w+\. \d+, 20\d\d)\nLocation: Capital Laser and Skin Care", "ASDS Advanced Injection Techniques Course {year}", "Chevy Chase", "Capital Laser and Skin Care", kind="course", about="This exclusive in-person workshop"))
    KNOWN = re.compile(r"Scholarships of up to")
    KNOWN_EVENTS = re.compile(r"Pre-Conference|AAD Booth|Course Description|^Premier Annual|^Resident Workshop")
    DAYS = re.compile(r"ASDS Annual Meeting in Chicago, Illinois, on (?P<when>\w+\. \d+\u2013\d+, 20\d\d)")

    def also_fees(self, a: Also, page: str, start: date) -> Optional[FeeRead]:
        out = []
        for who, early, cost, last in re.findall(r"^(ASDS [\w :-]*?)( Early Bird)?: \$([\d,]+)(?: \((?:early bird pricing ends (\w+ \d+)|[^)]*)\))?$", "\n".join(page_lines(page)), re.M):
            out.append(tier([who.replace(" Registration Rate", "").strip(), "Early Bird" if early else "Regular" if "Early Bird:" in page else ""], float(cost.replace(",", "")), "USD", bool(early), days(f"{last}, {start.year}")[0] if last else None))
        return whole(out, a.url) if out else None


class APHRSExtractor(Listed):
    SOCIETY, SPECIALTY, ORGANISER = "APHRS", "Cardiology", "Asia Pacific Heart Rhythm Society"
    LISTING_URL = "https://www.aphrs.org/"
    PLACES = (("Scientific Session", re.compile(r"APHRS 20\d\d Taipei: [^\n]+\nSave the Date! (\d+-\d+ \w+ 20\d\d)"), "https://aphrs2027.com", "Taipei", "Taiwan"),
              ("Summit", re.compile(r"APHRS Summit 20\d\d: Shenzhen, China\n(\d+-\d+ \w+ 20\d\d)"), "https://www.aphrs.org/meetings/aphrs-summit-meeting-arrhythmia-symposium/701-aphrs-summit-2027-shenzhen-china", "Shenzhen", "China"))
    KNOWN_EVENTS = re.compile(r"(?i)observership|immersion|call for speakers|THRS|APPCS|EHRA|Heart Rhythm 2027|Japanese Heart|CSANZ")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        text, out = "\n".join(page_lines(html)), []
        for name, when, url, city, land in self.PLACES:
            m = when.search(text)
            start, end = days(m[1]) if m else (None, None)
            if start and start >= today.isoformat() and start[:4] in url:
                out.append({"title": f"APHRS {name} {start[:4]}", "booking_url": url, "start_date": start, "end_date": end, "hall": "", "city": city, "country": land})
        return out or None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().read(shell, html, url, out)
        out["description"] = next((ln for ln in page_lines(html) if ln.startswith("The APHRS Summit") and "will be held" in ln), "")
        return None


class HSANZExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "HSANZ", "Haematology", "Haematology Society of Australia and New Zealand"
    LISTING_URL = "https://apsth.bloodconference.com/"
    TITLE, VENUE = "Blood {year} combined with APSTH", LISTING_URL
    DAYS = re.compile(r"hosting APSTH and Blood in Adelaide, Australia, from (?P<when>\d+\u2013\d+ \w+ 20\d\d)")
    CITY, COUNTRY, HALL, ABOUT = "Adelaide", "Australia", "Adelaide Convention Centre", "We are very excited to be hosting APSTH"


class ACRRMExtractor(Meeting):
    """Each ticket has a row for the early and one for the standard price. The page holds its tables twice, the second time for phones."""
    SOCIETY, SPECIALTY, ORGANISER = "ACRRM", "General Practice", "Australian College of Rural and Remote Medicine"
    LISTING_URL = "https://rma.acrrm.org.au/"
    TITLE, FEES, VENUE = "Rural Medicine Australia {year}", LISTING_URL + "rma27/rma27-registration/", LISTING_URL
    DAYS = re.compile(r"\n(?P<when>\d+\u201330 October 20\d\d|\d+\u2013\d+ \w+ 20\d\d)\nCairns Convention Centre")
    CITY, COUNTRY, HALL = "Cairns", "Australia", "Cairns Convention Centre"
    KNOWN = re.compile(r"(?i)guest|dinner|breakfast|networking|^\$(?:130|49|115|60|220)$")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        m = re.search(r"Early bird closes\n\w+ (\w+ \d+ 20\d\d)", "\n".join(page_lines(self.get(self.LISTING_URL))))
        last, out = days(re.sub(r" (20\d\d)$", r", \1", m[1]))[0] if m else None, {}
        if not last or last[:4] != str(start.year):
            return []
        for t in tables(html):
            for when, who, cost in re.findall(r"(?m)^(Early bird|Standard) (?:\u2013 )?([^\n]+)\n\$([\d,]+)$", "\n".join(page_lines(t))):
                one = "One day \u00b7 " if who in ("delegate", "registrar") and re.search(r"(?m)^(?:Early bird|Standard) \u2013 ", "\n".join(page_lines(t))) else ""
                who = who.replace(" \u2013 full conference", "")
                label = one + (who[0].upper() + who[1:])
                early = when == "Early bird"
                out[(label, when)] = tier([label, when.replace("bird", "Bird")], float(cost.replace(",", "")), "AUD", early, last if early else None)
        return list(out.values())
