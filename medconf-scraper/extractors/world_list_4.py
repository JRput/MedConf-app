"""Masterlist v2, fourth round, fourth part: societies outside Europe whose meetings come from October on, or that name no first month. See world_list_1."""
import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from .europe_congresses import amount
from .event_site import FeeRead, _grid, page_lines, plain, tier
from .main_list_3 import days
from .society_reader import in_reach, tables, whole
from .world_list_1 import Listed, Meeting, Page, rates, rows_of, us_days

STATES = {s: "United States" for s in ("AZ", "CA", "D.C.", "DC", "FL", "KY", "LA", "MD", "NV", "OR", "TX", "California", "Florida")}


class CTOSExtractor(Listed):
    SOCIETY, SPECIALTY, ORGANISER = "CTOS", "Oncology", "Connective Tissue Oncology Society"
    KNOWN_EVENTS = re.compile(r"Madrid|APMSTS")
    LISTING_URL = "https://www.ctos.org/Meeting/FutureMeetings.aspx"
    ROW = re.compile(r"^(?P<title>CTOS) 20\d\d\n(?P<when>[A-Z]\w+ \d+ - (?:[A-Z]\w+ )?\d+, 20\d\d)\n(?P<hall>[^\n]+)\n(?P<city>[^\n,]+),(?:[^\n,]+,)? (?P<country>[^\n,]+)$", re.M)
    LANDS = STATES

    def title(self, m: "re.Match[str]", start: str) -> str:
        return "CTOS Annual Meeting"


class SFPExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "SFP", "Sexual & Reproductive Health", "Society of Family Planning"
    LISTING_URL = FEES = "https://societyfp.org/learning/annual-meeting/"
    TITLE, CITY = "Society of Family Planning Annual Meeting {year}", "Philadelphia"
    DAYS = re.compile(r"\n(?P<when>[A-Z]\w+ \d+\s?[-\u2013]\s?(?:[A-Z]\w+ )?\d+, 20\d\d) \| Philadelphia, PA")
    KNOWN = re.compile(r"(?i)processing fee|half day pre-conference workshop|\$5k")


class IAASMExtractor(Listed):
    SOCIETY, SPECIALTY, ORGANISER = "IAASM", "Occupational Medicine", "International Academy of Aviation and Space Medicine"
    KNOWN_EVENTS = re.compile(r"^\d+ \| \w+day, ")
    LISTING_URL = "https://www.iaasm.org/about-us/international-congress"
    SITE, HALL = "https://www.icasm2027.com/", "Century City Conference Centre"
    ROW = re.compile(r"^(?P<title>ICAS?M) 20\d\d will be held in (?P<city>[^\n,]+), (?P<country>[^\n,]+), (?P<when>\d+ ?- ?\d+ \w+ 20\d\d)", re.M)

    def title(self, m: "re.Match[str]", start: str) -> str:
        return {"ICASM": "International Congress of Aviation and Space Medicine", "ICAM": "International Congress of Aerospace Medicine"}[m["title"]]

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        here = shell["start_date"].startswith("2027")
        super().read({**shell, "hall": self.HALL} if here and self.HALL in plain(self.get(self.SITE)) else shell, html, url, out)
        if not here:
            return None
        out["organiser_url"], text = self.SITE + "registration", "\n".join(page_lines(self.get(self.SITE + "registration")))
        m = re.search(r"Early Bird Registration\nCloses (\d+ \w+ 20\d\d)\n(\S+)\nStandard Registration\n[^\n]+\n(\S+)\nOn-site Registration\n[^\n]+\n(\S+)\n(Undergraduate medical students)\n[^\n]+\n(\S+)", text)
        return whole([tier([name], amount(cost, "EUR"), "EUR", name == "Early Bird", days(m[1])[0] if name == "Early Bird" else None) for name, cost in (("Early Bird", m[2]), ("Standard", m[3]), ("On-site", m[4]), (m[5], m[6]))],
                     self.SITE + "registration") if m else None


class ANZSCTSExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "ANZSCTS", "Cardiothoracic Surgery", "Australian and New Zealand Society of Cardiac and Thoracic Surgeons"
    KNOWN_EVENTS = re.compile(r"SCTS|APCEC|STS Annual|ISHLT|EACTS|AATS|ESTS|CSANZ|Heart Valve Society|IASLC|ISMICS|RACS|TOGA|Society of Thoracic Surgeons|Aotearoa|ASCVTS")
    LISTING_URL = "https://anzscts.org/events/anzscts-asm-2027/"
    VENUE = LISTING_URL
    TITLE = "ANZSCTS Annual Scientific Meeting {year}"
    DAYS = re.compile(r"When (?P<when>\d+\u2013\d+ \w+ 20\d\d) Where QT Queenstown")
    CITY, COUNTRY, HALL = "Queenstown", "New Zealand", "QT Queenstown"


class TOSExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "TOS", "Diabetes & Endocrinology", "The Obesity Society"
    KNOWN = re.compile(r"Breakfast|^\$\d+$|PricingIcon|up to 19 CME|^\$[\d,]+$|Pricing_OW")
    LISTING_URL, FEES = "https://obesityweek.org/", "https://obesityweek.org/pricing/"
    VENUE = LISTING_URL
    TITLE, CITY, HALL = "ObesityWeek {year}", "Orlando", "Orange County Convention Center"
    DAYS = re.compile(r"\n(?P<when>[A-Z]\w+ \d+\s?[-\u2013]\s?\d+, 20\d\d),? in Orlando, Florida")
    ABOUT = "The Obesity Society\u2019s annual meeting brings"

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        """Until spring the page shows the prices of the meeting just over."""
        return super().tickets(html, start) if f"ObesityWeek {start.year} Conference Registration" in plain(html) else []


class CSSANZExtractor(Meeting):
    """The society's own list holds members' evenings and other bodies' meetings; its spring meeting of 2027 is part of this congress."""
    SOCIETY, SPECIALTY, ORGANISER = "CSSANZ", "Colorectal Surgery", "Colorectal Surgical Society of Australia and New Zealand"
    KNOWN_EVENTS = re.compile(r"JC Nth|EXTERNAL EVENT|ARGANZ|Tripartite|Prato|RESTRICTED EVENT")
    LISTING_URL = "https://www.cssanz.org/Event.aspx?EventKey=APFCP27&WebsiteKey=d4c31fa4-467a-4959-b48b-cae3ea93e516"
    VENUE = LISTING_URL
    TITLE, ABOUT = "Asia Pacific Federation of Coloproctology Congress {year}", "Bringing together colorectal specialists"
    DAYS = re.compile(r"When:\n(?P<when>\d+\u2013\d+ \w+ 20\d\d)\b")
    CITY, COUNTRY, HALL = "Sydney", "Australia", "International Convention Centre Sydney"


class SNOExtractor(Listed):
    SOCIETY, SPECIALTY, ORGANISER = "SNO", "Oncology", "Society for Neuro-Oncology"
    LISTING_URL = "https://www.soc-neuro-onc.org/"
    FUTURE = LISTING_URL + "meetings-education/sno-annual-meetings"
    COUNTRY = "United States"
    ROW = re.compile(r"^(?P<title>[^\n]{12,})\n(?P<when>[A-Z]\w+ \d+(?:-\d+)?, 20\d\d)\n(?P<city>[A-Z][^\n,]+), (?:FL|AZ|CA|Florida|California)$", re.M)
    LATER = re.compile(r"^20\d\d\n(?P<city>[^\n,]+), [A-Z.]+\n(?P<when>[A-Z]\w+ \d+-\d+, 20\d\d)$", re.M)
    PAGES = {"Pediatric": Page(LISTING_URL + "meetings-education/eano-sno-joint-meeting-on-pediatric-neuro-oncology", about="The Society for Neuro-Oncology (SNO) and the European"),
             "CNS Metastases": Page(LISTING_URL + "meetings-education/2027-sno-asco-cns-metastases-conference", about="The Society for Neuro-Oncology (SNO), in collaboration")}

    def title(self, m: "re.Match[str]", start: str) -> str:
        return "SNO Annual Meeting & Education Day" if "Annual Meeting" in m["title"] else re.sub(r"^20\d\d ", "", m["title"]).strip()

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = super().list_events(html, today)
        for m in self.LATER.finditer("\n".join(page_lines(self.get(self.FUTURE)))) if out else ():
            start, end = days(m["when"])
            if start and in_reach(start, today) and not any(s["start_date"] == start for s in out):
                out.append({"title": f"SNO Annual Meeting & Education Day {start[:4]}", "booking_url": self.FUTURE, "source_url": f"{self.FUTURE}#{start[:4]}", "start_date": start, "end_date": end,
                            "hall": "", "city": m["city"], "country": self.COUNTRY})
        return out


class WFSAExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "WFSA", "Anaesthetics", "World Federation of Societies of Anaesthesiologists"
    LISTING_URL = "https://wfsahq.org/our-work/world-congress/"
    TITLE = "World Congress of Anaesthesiologists {year}"
    DAYS = re.compile(r"\d+\w\w WCA 20\d\d \u2013 Vancouver, Canada, (?P<when>\d+-\d+ \w+ 20\d\d)")
    CITY, COUNTRY = "Vancouver", "Canada"


class INSExtractor(Listed):
    """The calendar sets a star before the society's own congresses, and gives each event's days and place above its name."""
    SOCIETY, SPECIALTY, ORGANISER = "INS", "Pain Medicine", "International Neuromodulation Society"
    KNOWN = re.compile(r"savings of|bank|handling fee")
    KNOWN_EVENTS = re.compile(r"NANS|Symposium")
    LISTING_URL = "https://www.neuromodulation.com/events-calendar"
    CURRENCY = "EUR"
    ROW = re.compile(r"^(?P<when>[A-Z]\w+\.? \d+-\d+,? 20\d\d)\n(?P<city>[^\n,]+),(?:[^\n,]+,)? (?P<country>[^\n,]+)\n(?P<title>[^\n]+)$", re.M)
    OWN = re.compile(r"^\*")
    PAGES = {"e-INS": Page("https://e-ins.org/", about="Join us Brussels", fees="https://e-ins.org/register/", tables=("",)),
             "World Congress": Page("https://2028.ins-congress.com/", about="Connect with neuromodulators")}

    def title(self, m: "re.Match[str]", start: str) -> str:
        return "e-INS Congress" if "e-INS" in m["title"] else "INS World Congress"


class ISRSExtractor(Meeting):
    """Its congress of June 2028 in Toronto has no days yet."""
    SOCIETY, SPECIALTY, ORGANISER = "ISRS", "Clinical Oncology", "International Stereotactic Radiosurgery Society"
    LISTING_URL = "https://isrs-cns-summit.org/"
    TITLE, VENUE, ABOUT = "ISRS CNS Summit {year}", LISTING_URL + "venue-information", "As a continuation of the previous"
    DAYS = re.compile(r"ISRS CNS Summit 20\d\d \| (?P<when>\w+ \d+-\d+, 20\d\d) \| Geneva")
    CITY, COUNTRY, HALL, ADDRESS = "Geneva", "Switzerland", "F\u00e9d\u00e9ration des Entreprises Romandes (FER) Gen\u00e8ve", "98, rue de Saint-Jean, 1201 Gen\u00e8ve"


class AAAPExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "AAAP Addiction", "Psychiatry", "American Academy of Addiction Psychiatry"
    KNOWN_EVENTS = re.compile(r"Part \d")
    LISTING_URL = "https://www.aaap.org/training-events/annual-meeting/"
    VENUE = LISTING_URL
    TITLE = "AAAP Annual Meeting and Scientific Symposium {year}"
    DAYS = re.compile(r"in Washington, DC at the JW Marriott from (?P<when>\w+ \d+-\d+, 20\d\d)")
    CITY, HALL = "Washington", "JW Marriott"


class AAOMPExtractor(Meeting):
    """Its prices show only after signing in."""
    SOCIETY, SPECIALTY, ORGANISER = "AAOMP", "Pathology", "American Academy of Oral and Maxillofacial Pathology"
    LISTING_URL = "https://www.aaomp.org/AAOMP/AAOMP/Events/Annual_Meeting/2027/2027_AnnualMeeting.aspx"
    VENUE = LISTING_URL
    TITLE = "AAOMP Annual Meeting {year}"
    DAYS = re.compile(r"ANNUAL MEETING\n(?P<when>\w+ \d+-\d+, 20\d\d)\nThe Westin New Orleans")
    CITY, HALL, ADDRESS = "New Orleans", "The Westin New Orleans", "100 Iberville Street, New Orleans, LA 70130"


class AAOMRExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "AAOMR", "Radiology", "American Academy of Oral and Maxillofacial Radiology"
    LISTING_URL = "https://www.aaomr.org/AAOMR/Events/2027/2027-Annual-Meeting.aspx"
    VENUE = LISTING_URL
    TITLE = "AAOMR Annual Session {year}"
    DAYS = re.compile(r"ANNUAL MEETING\n(?P<when>\w+ \d+-\d+, 20\d\d)\nThe Westin Las Vegas")
    CITY, HALL, ADDRESS = "Las Vegas", "The Westin Las Vegas Hotel & Spa", "160 E. Flamingo Road, Las Vegas, NV 89109"


class ACGExtractor(Listed):
    """Schools and regional courses are sold side by side on one page: the first table with prices is the school's, the second the course's."""
    SOCIETY, SPECIALTY, ORGANISER = "ACG", "Gastroenterology", "American College of Gastroenterology"
    LISTING_URL = "https://gi.org/education/educational-resources/?topic=Meeting"
    COUNTRY = "United States"
    ROW = re.compile(r"^(?P<title>[^\n]*(?:20\d\d|Series)[^\n]*)\n(?:(?P<city>[A-Z .]+), (?P<country>[A-Z]{2}), )?(?P<when>[A-Z]{3,} \d+ ?- ?\d+, 20\d\d)$", re.M)
    LANDS = STATES
    KNOWN = re.compile(r"(?i)hotel|resort fee|per night|plus tax|special meeting rate|^\$\d+ \$\d+$")
    SAID = (("Registration Fees (", "Regular ("), ("EARLY BIRD", "Early Bird"), ("REG.", "Regular"))
    PAGES = {"Western Regional": Page("https://gi.org/2027-western/", about="Led by Course Directors Aaron", tables=("Functional GI & Motility Disorders School", "Western Regional Postgraduate Course"), hall="Mandalay Bay Resort"),
             "ACG/FGS": Page("https://gi.org/2027acg-fgs/", about="Mark your calendars", tables=("Esophagus School", "ACG/FGS Spring Symposium"), hall="Signia Hilton Naples Grande Beach Resort"),
             "ACG/LGS": Page("https://gi.org/2027-acg-lgs/", about="Mark Your Calendar", tables=("Obesity and Metabolic Disorders School", "ACG/LGS Regional Postgraduate Course"), hall="The Higgins Hotel New Orleans"),
             "Eastern School": Page("https://gi.org/2027acgeasternschoolseries/", about="Bring your entire practice", hall="The Crystal City Marriott")}

    def title(self, m: "re.Match[str]", start: str) -> str:
        return re.sub(r"^(?:Meeting: )?(?:20\d\d )?(?=ACG)|^(ACG) 20\d\d", r"\1", m["title"]).replace("ACG\u2019s", "ACG").replace("ACG's", "ACG").strip()

    def day(self, m: "re.Match[str]") -> str:
        return m["when"].title()

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = super().list_events(html, today)
        for s in out or []:
            s["city"] = s["city"].title().replace("Dc", "DC")
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        got = super().read(shell, html, url, out)
        out["event_type"] = "conference" if "Annual" in shell["title"] else "course"
        page = self.PAGES["Eastern School"].at
        if "Eastern School" in shell["title"]:
            text, found = "\n".join(page_lines(self.get(page))), [t for t in tables(self.get(page)) if "Two Course Bundle" in plain(t)]
            ends = re.search(r"Early Bird Registration Fees \(BEFORE (\d+/\d+/\d+)\)", text)
            if not ends or len(found) != 2 or str(date.fromisoformat(shell["start_date"]).year) not in text:
                return None
            start, tiers = date.fromisoformat(shell["start_date"]), []
            last = us_days(ends[1], start)[0]
            last = date.fromordinal(last.toordinal() - 1).isoformat()
            for early, t in zip((True, False), found):
                t = re.sub(r"(?is)<(del|s|strike)\b[^>]*>.*?</\1>", "", t)                 # the bundle's crossed-out sum
                part = rates(t, start, "USD")
                if not part:
                    return None
                tiers += [{**p, "tier_label": p["tier_label"] + (" \u00b7 Early Bird" if early else " \u00b7 Regular"), "is_early_bird": early, "early_bird_deadline": last if early else None} for p in part]
            got = whole(tiers, page)
        if not got:
            return got
        return got._replace(tiers=[{**t, "tier_label": self.member(t["tier_label"])} for t in got.tiers])

    @classmethod
    def member(cls, label: str) -> str:
        for a, b in cls.SAID:
            label = label.replace(a, b)
        label = re.sub(r"Regular \([^)]*\)", "Regular", label)
        if "Non-Member Type" in label:
            return label.replace("Non-Member Type", "Non-Member")
        parts = label.split(" \u00b7 ")
        return " \u00b7 ".join(parts[:-2] + ["ACG Member"] + parts[-2:])


class ASCCPExtractor(Listed):
    """The meeting of April 2027 is announced without its days; the online courses can be started at any time and are left out."""
    SOCIETY, SPECIALTY, ORGANISER = "ASCCP", "Obstetrics & Gynaecology", "American Society for Colposcopy and Cervical Pathology"
    LISTING_URL = "https://cvent.me/zdREMM"
    HOME = "https://www.asccp.org/"
    COUNTRY = "United States"
    ROW = re.compile(r"^(?P<hall>[^\n]*(?:Hotel|Marriott)[^\n]*)\n(?P<when>\w+ \d+-\d+, 20\d\d)\n(?P<city>[^\n,]+), [A-Z]{2}$", re.M)
    COURSE = re.compile(r"^(?P<title>[^\n]*Course[^\n]*In Person[^\n]*)\n(?P<when>\w+ \d+, 20\d\d)\n(?P<hall>[^\n,]+), (?P<city>[^\n,]+), [A-Z]{2}$", re.M)
    KNOWN = re.compile(r"/ night|for a \$\d+ savings|^Abstract Submissions")

    def title(self, m: "re.Match[str]", start: str) -> str:
        return "ASCCP Annual Meeting"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = super().list_events(html, today)
        home = self.get(self.HOME) if out is not None else ""
        for m in self.COURSE.finditer("\n".join(page_lines(home))):
            link = next((a[1] for a in re.finditer(r'href="(https://www\.asccp\.org/events-calendar/[^"]*in-person[^"]*)"', home)), "")
            page = "\n".join(page_lines(self.get(link))) if link else ""
            told = re.search(r"^(\w+ \d+, 20\d\d) - (\w+ \d+, 20\d\d)$", page, re.M)
            if told and days(told[1])[0] >= today.isoformat():
                name = re.sub(r"\s*\u2013 In Person", "", m["title"]).strip()
                out.append({"title": f"ASCCP {name}", "booking_url": link, "source_url": link, "start_date": days(told[1])[0], "end_date": days(told[2])[0], "hall": m["hall"], "city": m["city"], "country": self.COUNTRY})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().read(shell, html, url, out)
        if "Course" not in shell["title"]:
            return None
        out["event_type"], page = "course", self.get(shell["booking_url"])
        out["description"] = next((ln for ln in page_lines(page) if ln.startswith("This evidence-based course is designed")), "")
        priced = [t for t in tables(page) if "$" in plain(t)]
        return whole(rates(priced[0], date.fromisoformat(shell["start_date"])), shell["booking_url"]) if len(priced) == 1 else None


class ASMBSExtractor(Listed):
    SOCIETY, SPECIALTY, ORGANISER = "ASMBS", "General Surgery", "American Society for Metabolic and Bariatric Surgery"
    KNOWN = re.compile(r"Opioid")
    LISTING_URL = "https://asmbs.org/professional-development/meetings-of-interest/"
    COUNTRY = "United States"
    ROW = re.compile(r"^The (?P<title>ASMBS (?:Annual|Weekend) Meeting) 20\d\d\n(?P<when>[A-Z]\w+ \d+ \u2013 (?:[A-Z]\w+ )?\d+, 20\d\d)\n(?P<hall>[^\n]+)\n(?P<city>[^\n,]+), [A-Z]{2}$", re.M)
    PAGES = {"Annual Meeting 2027": Page("https://asmbs.org/professional-development/annual-meeting/", about="The future of metabolic and bariatric surgery starts here")}


class ASPNExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "ASPN", "Nephrology", "American Society of Pediatric Nephrology"
    LISTING_URL = "https://aspneph.org/2027-annual-meeting/program-schedule/"
    FEES = "https://aspneph.org/2027-annual-meeting/registration/"
    TITLE, CITY = "ASPN Annual Meeting {year}", "New Orleans"
    DAYS = re.compile(r"New Orleans, LA, (?P<when>\w+ \d+-\d+, 20\d\d)")
    ABOUT, ABOUT_AT = "Register for ASPN", FEES
    KNOWN = re.compile(r"(?i) off |administrative fee")
    SETS = re.compile(r"\n(?P<who>(?:Regular|Affiliate)? ?(?:Member|Non.Member))\n(?P<a>\$\d+)\n(?P<b>\$\d+)\n(?P<c>\$\d+)(?=\n)")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        text = "\n".join(page_lines(html)).replace("\u2011", "-")
        periods = (("Early-Bird", r"Early-Bird through (\w+ \d+, 20\d\d)"), ("Standard Rate", r"Standard Rate (\w+ \d+ to \w+ \d+, 20\d\d)"), ("Late Rate", ""))
        cut = text.find("\nPreconference workshop\n")
        main, extra = rows_of(text[:cut], self.SETS, periods, start), rows_of(text[cut:], self.SETS, (("Early-Bird", ""), ("Standard Rate", ""), ("Late Rate", "")), start)
        one = re.search(r"\nTrainee\b[^\n]*\n(\$\d+) same price at every stage", text)
        if cut < 0 or len(main) != 12 or len(extra) != 6 or not one:
            return []
        ends = {t["tier_label"].split(" \u00b7 ")[-1]: t for t in main}
        extra = [{**t, "tier_label": "Preconference Workshop \u00b7 " + t["tier_label"], **{k: ends[t["tier_label"].split(" \u00b7 ")[-1]][k] for k in ("is_early_bird", "early_bird_deadline")}} for t in extra]
        return main + [tier(["Trainee"], amount(one[1], "USD"), "USD", False, None)] + extra


class APOAExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "APOA", "Trauma & Orthopaedics", "Asia Pacific Orthopaedic Association"
    LISTING_URL = FEES = "https://apoa2027.org"
    VENUE = LISTING_URL
    TITLE = "APOA Congress {year}"
    DAYS = re.compile(r"Taipei, Taiwan \| (?P<when>\d+ - \d+ \w+ 20\d\d)")
    CITY, COUNTRY, HALL, ABOUT = "Taipei", "Taiwan", "Taipei Marriott Hotel", "This congress offers"
    KNOWN = re.compile(r"(?i)regular until|on-site from|^(?:200|120|50) USD$")     # companions, gala dinner and workshops

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        """Each box names the price of today large and the later ones small, so what it shows changes through the year."""
        text, out = "\n".join(page_lines(html)), []
        for who in ("APOA Member", "APOA Non-Member", "PG Student / Resident / Nurse"):
            box = re.search(rf"\n{who}\n(.*?)\nRegister Now", text, re.S)
            early = re.search(r"(\d+ USD)(?:\n| - )Early bird until (\d+\w* \w+ 20\d\d)", box[1]) if box else None
            later = [re.search(rf"(\d+ USD)(?:\n| - ){name}", box[1]) if box else None for name in ("Regular", "On-site")]
            if not later[0]:
                return []
            last = days(re.sub(r"(?<=\d)(?:st|nd|rd|th)", "", early[2]))[0] if early else None
            out += [tier([who, name], amount(m[1], "USD"), "USD", name == "Early Bird", last if name == "Early Bird" else None) for name, m in (("Early Bird", early), ("Regular", later[0]), ("On-site", later[1])) if m]
        return out


class APSSExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "APSS", "Trauma & Orthopaedics", "Asia Pacific Spine Society"
    KNOWN = re.compile(r"\(USD")
    LISTING_URL = "https://apss-appos2027.org/congress-overview.html"
    VENUE = LISTING_URL
    FEES = "https://apss-appos2027.org/international.html"
    TITLE = "APSS-APPOS Congress {year}"
    CITY, COUNTRY, HALL, CURRENCY = "Kyoto", "Japan", "Kyoto International Conference Center", "JPY"

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        m = re.search(r"Dates\n(\w+ \d+) \(\w+\) \u2013 (\d+) \(\w+\), (20\d\d)", "\n".join(page_lines(html)))
        return (*days(f"{m[1]}-{m[2]}, {m[3]}"), self.CITY, self.COUNTRY) if m else (None, None, "", "")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        text = "\n".join(page_lines(html))
        m = re.search(r"Early Registration\n[^\n]+ - (\w+ \d+, 20\d\d)", text)
        priced = [t for t in tables(html) if "JPY" in plain(t)]
        if not m or len(priced) != 1:
            return []
        return rates(re.sub(r"\(USD [\d,]+\)", "", priced[0]), start, "JPY", heads=[f"Early until {m[1]}", "Regular"])


class ACEMExtractor(Listed):
    """The list also holds other bodies' events and workshops for its own supervisors."""
    SOCIETY, SPECIALTY, ORGANISER = "ACEM", "Emergency Medicine", "Australasian College for Emergency Medicine"
    LISTING_URL = "https://acem.org.au/Events"
    ROW = re.compile(r"^Event\n(?P<title>[^\n]+)\n(?:[^\n]{100,}\n)?\W*\n?(?P<country>(?!International)[A-Z][^\n\d]+)\n(?P<when>\d+ \w+ 20\d\d\n-\n\d+ \w+ 20\d\d)$", re.M)
    LANDS = {**{s: "Australia" for s in ("Queensland", "Victoria", "Tasmania", "New South Wales", "South Australia", "Western Australia", "Northern Territory", "ACT")}, "Aotearoa New Zealand": "New Zealand"}
    KNOWN_EVENTS = re.compile(r"(?i)RCEM|^International|^Tasmania|^-")
    LIB = "https://acem.org.au/events-library/"
    PAGES = {"Rural and Remote": Page(LIB + "regional-rural-and-remote-emergency-medicine-conference-2027/", about="This year's theme", hall="Hotel Grand Chancellor Hobart", address="1 Davey St", city="Hobart"),
             "Research Symposium": Page(LIB + "research-symposium-2027/", about="The two-day, in-person symposium", hall="Hillstone St Lucia", city="Brisbane"),
             "New Zealand": Page(LIB + "aotearoa-new-zealand-emergency-medicine-conference-2027/", about="Join more than 100 delegates", hall="Rendezvous Heritage Hotel Queenstown", city="Queenstown"),
             "Queensland Autumn": Page(LIB + "acem-queensland-autumn-symposium-2027/", about="On behalf of", hall="Brisbane Convention & Exhibition Centre", city="Brisbane")}

    def title(self, m: "re.Match[str]", start: str) -> str:
        name = re.sub(r"^\d+\w\w ", "", m["title"].strip())
        return name if "ACEM" in name else f"ACEM {name}"

    def day(self, m: "re.Match[str]") -> str:
        return m["when"].replace("\n", " ")

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        got = super().read(shell, html, url, out)
        if "Course" in shell["title"]:
            out["event_type"] = "course"
        return got


class ASAExtractor(Meeting):
    """Its exam evenings are for trainees sitting the college's exam and are left out."""
    SOCIETY, SPECIALTY, ORGANISER = "ASA Australia", "Anaesthetics", "Australian Society of Anaesthetists"
    LISTING_URL, FEES = "https://asansc.com.au/", "https://asansc.com.au/registration/"
    VENUE = LISTING_URL
    TITLE = "ASA National Scientific Congress {year}"
    DAYS = re.compile(r"\n(?P<when>\d+-\d+ \w+ 20\d\d)\nAnnual Scientific Meeting")
    CITY, COUNTRY, HALL, CURRENCY, ABOUT = "Kyoto", "Japan", "Kyoto International Conference Center", "AUD", "Our theme, Kaizen"
    KNOWN = re.compile(r"(?i)cancellation fee|\$A[\d,]+")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        t = next((t for t in tables(html) if re.search(r"Registration category", plain(t))), "")
        heads = re.findall(r"(Early Bird|Standard|Late) NSC 20\d\d Registration Fee from (\d+ \w+ 20\d\d)", plain(t))
        if len(heads) != 3:
            return []
        last = date.fromordinal(date.fromisoformat(days(heads[1][1])[0]).toordinal() - 1)
        return rates(t.replace("$A", "$"), start, "AUD", heads=[f"Early Bird until {last:%B} {last.day}, {last.year}", "Standard", "Late"])


class ANZANExtractor(Listed):
    SOCIETY, SPECIALTY, ORGANISER = "ANZAN", "Neurology", "Australian and New Zealand Association of Neurologists"
    KNOWN_EVENTS = re.compile(r"Amyloidosis|Japanese|NOSA")
    LISTING_URL = "https://www.anzan.org.au/standalonepages/conferences.asp"
    COUNTRY = "Australia"
    ROW = re.compile(r"^(?P<title>(?:ESA|ANZAN) [A-Z ]*COURSE) - (?P<when>[A-Z][^\n]*20\d\d)$", re.M)
    NAMES = {"ESA CLINICAL EPILEPSY COURSE": "ESA Clinical Epilepsy Course", "ANZAN EEG COURSE": "ANZAN EEG Course"}
    LINES = {"Epilepsy": "The Clinical Epilepsy Course is", "EEG": "The EEG Course is"}

    def title(self, m: "re.Match[str]", start: str) -> str:
        return self.NAMES.get(m["title"], m["title"])

    def day(self, m: "re.Match[str]") -> str:
        told = re.findall(r"(\d+)\w\w", m["when"])
        month = re.search(r"([A-Z]+) 20\d\d", m["when"])
        return f"{told[0]}{'-' + told[1] if len(told) > 1 else ''} {month[1].title()} {m['when'][-4:]}"

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        here = re.search(r"will be held at (Westmead Hospital), (Sydney)", plain(html))
        shell = {**shell, "hall": here[1] if here else "", "city": here[2] if here else ""}
        super().read(shell, html, url, out)
        about = next((v for k, v in self.LINES.items() if k in shell["title"]), "\0")
        out["event_type"], out["description"] = "course", next((ln for ln in page_lines(html) if ln.startswith(about)), "")
        return None


class ANZSNExtractor(Meeting):
    """The society's congress of 2027 in Hobart is announced without its days."""
    SOCIETY, SPECIALTY, ORGANISER = "ANZSN", "Nephrology", "Australian and New Zealand Society of Nephrology"
    KNOWN_EVENTS = re.compile(r"Symposia EOIs|ANZSN Congress 2027")
    LISTING_URL = FEES = "https://anzsnevents.com/anzsn-dnt-2027/"
    VENUE = LISTING_URL
    WEEKEND = "https://anzsnevents.com/2027-anzsn-trainee-weekend/"
    TITLE = "ANZSN Dialysis, Nephrology and Transplantation Workshop {year}"
    DAYS = re.compile(r"ANZSN DNT sessions on \w+ (?P<when>\d+ \w+ \u2013 \w+ \d+ \w+ 20\d\d)")
    CITY, COUNTRY, HALL, CURRENCY, ABOUT = "Kingscliff", "Australia", "Mantra on Salt Beach", "AUD", "Kidney Care at the Cross Roads"
    KNOWN = re.compile(r"(?i)ticket|dinner|reception|accommodation|per night|room|trainee weekend")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        full, day = ([t for t in tables(html) if re.search(rx, plain(t)) and "$" in plain(t)] for rx in (r"Registration Type Early Bird", r"Day Only"))
        if len(full) != 1 or len(day) != 1:
            return []
        out = rates(full[0], start, "AUD", "Full Registration", heads=self.heads(plain(full[0])))
        cost = re.findall(r"Day Only \u2013 (Early Bird|Standard) \$([\d,]+)", plain(day[0]))
        if not out or len(cost) != 2:
            return []
        last = next(t["early_bird_deadline"] for t in out if t["is_early_bird"])
        return out + [tier(["Day Only", n], amount("$" + c, "AUD"), "AUD", n == "Early Bird", last if n == "Early Bird" else None) for n, c in cost]

    @staticmethod
    def heads(text: str) -> List[str]:
        m = re.search(r"Closes (\d+ \w+ 20\d\d)", text)
        return [f"Early Bird until {m[1]}" if m else "Early Bird", "Standard"]

    def more_events(self, html: str, today: date) -> List[Dict[str, Any]]:
        text = plain(self.get(self.WEEKEND))
        m = re.search(r"Trainee Weekend, taking place from (\d+) to (\d+ \w+ 20\d\d) at (RACV City Club), (Melbourne)", text)
        start, end = days(f"{m[1]}-{m[2]}") if m else (None, None)
        return [{"title": f"ANZSN Trainee Weekend {start[:4]}", "booking_url": self.WEEKEND, "source_url": self.WEEKEND, "start_date": start, "end_date": end, "hall": m[3], "city": m[4],
                 "country": "Australia"}] if start and start >= today.isoformat() else []


class ANZSPMExtractor(Listed):
    SOCIETY, SPECIALTY, ORGANISER = "ANZSPM", "Palliative Medicine", "Australian and New Zealand Society of Palliative Medicine"
    LISTING_URL = "https://anzspm.imiscloud.com/Web/Events/Upcoming-events.aspx"
    ROW = re.compile(r"^(?P<title>[^\n]+?) (?P<when>\d\d/\d\d/\d\d) \d\d/\d\d/\d\d (?P<city>Newtown|Queenstown|Wellington|Auckland|Christchurch|Sydney|Melbourne|Brisbane|Adelaide|Perth|Hobart|Canberra|Darwin|Dunedin|Hamilton) (?P<about>[^\n]+)$", re.M)
    NZ = ("Queenstown", "Wellington", "Auckland", "Christchurch", "Dunedin", "Hamilton")

    def title(self, m: "re.Match[str]", start: str) -> str:
        return m["title"] if "ANZSPM" in m["title"] else "ANZSPM " + re.sub(r" - " + m["city"] + "$", f", {m['city']}", m["title"])

    def day(self, m: "re.Match[str]") -> str:
        d, mo, y = m["when"].split("/")
        return f"{int(d)} {date(2000, int(mo), 1):%B} 20{y}"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = super().list_events(html, today)
        for s in out or []:
            if "2-day" in s["title"]:                                       # the list gives only the first day
                s["end_date"] = date.fromordinal(date.fromisoformat(s["start_date"]).toordinal() + 1).isoformat()
            s["country"] = "New Zealand" if s["city"] in self.NZ else "" if s["city"] == "Newtown" else "Australia"        # there is a Newtown in both
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().read(shell, html, url, out)
        out["event_type"] = "course"
        return None


class CAROExtractor(Listed):
    """The meeting of 2027 in Ottawa is announced without its days."""
    SOCIETY, SPECIALTY, ORGANISER = "CARO", "Clinical Oncology", "Canadian Association of Radiation Oncology"
    KNOWN_EVENTS = re.compile(r"2027 Annual Scientific Meeting")
    LISTING_URL = "https://www.caro-acro.ca/events"
    COUNTRY = "Canada"
    ROW = re.compile(r"^20\d\d (?P<title>CARO-COMP JOINT SCIENTIFIC MEETING|ANNUAL SCIENTIFIC MEETING)\n(?P<when>\w+ \d+-\d+, 20\d\d)\n(?P<hall>[^\n,]+), (?P<city>[^\n,]+), [A-Z]{2}$", re.M)

    def title(self, m: "re.Match[str]", start: str) -> str:
        return "CARO-COMP Joint Scientific Meeting" if "COMP" in m["title"] else "CARO Annual Scientific Meeting"


class CFPCExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "CFPC", "General Practice", "College of Family Physicians of Canada"
    LISTING_URL = "https://fmf.cfpc.ca/hours-location/"
    VENUE = LISTING_URL
    TITLE = "Family Medicine Forum {year}"
    LATER_AT = "https://fmf.cfpc.ca/future-events/"
    LATER = re.compile(r"^(?P<when>\w+ \d+ \u2013 \d+, 20\d\d)\n(?P<city>[^\n,]+), \w+$", re.M)
    DAYS = re.compile(r"FMF 20\d\d (?P<when>\w+ \d+-\d+, 20\d\d)\nLocation: Vancouver Convention Centre")
    CITY, COUNTRY, HALL, ADDRESS = "Vancouver", "Canada", "Vancouver Convention Centre", "1055 Canada Pl, Vancouver, BC, V6C 0C3"


class IACExtractor(Listed):
    SOCIETY, SPECIALTY, ORGANISER = "IAC", "Pathology", "International Academy of Cytology"
    LISTING_URL = "https://www.cytology-iac.org/international-meetings/upcoming-iac-tutorials-and-meetings/"
    ROW = re.compile(r"^(?P<title>[^\n]*(?:20\d\d)[^\n]*)\n(?P<when>[A-Z]\w+ \d+ \u2013 \d+ 20\d\d)\n(?P<about>(?:(?!read more)[^\n]+\n)+)", re.M)
    KNOWN_EVENTS = re.compile(r"European Congress of Cytology|Cells in Session|Webinar")
    PLACES = (("Miami", "Coral Gables", "United States", "Newman Alumni Center"), ("Singapore", "Singapore", "Singapore", "KK Women\u00b4s and Children\u00b4s Hospital"),
              ("Corfu", "Corfu", "Greece", "Ionian University"), ("Suwon", "Suwon", "South Korea", ""))

    def title(self, m: "re.Match[str]", start: str) -> str:
        at = next((c for k, c, *_ in self.PLACES if k in m["title"]), "")
        return "International Congress of Cytology" if "Congress" in m["title"] else f"IAC Tutorial {at}".strip()

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = super().list_events(html, today)
        text = plain(html)
        for s in out or []:
            s["hall"], s["city"], s["country"] = next(((h if h in text else "", c, land) for _, c, land, h in self.PLACES if c in s["title"] or "Congress" in s["title"] and c == "Suwon" and "Suwon" in text), ("", "", ""))
        return out


class ISAPSExtractor(Listed):
    """Endorsed courses are other bodies' own; the prices of the society's show only in the booking form."""
    SOCIETY, SPECIALTY, ORGANISER = "ISAPS", "Plastic Surgery", "International Society of Aesthetic Plastic Surgery"
    LISTING_URL = "https://www.isaps.org/education/events/events-calendar/"
    ROW = re.compile(r"^ISAPS (?:Organized Course|Congress)\n(?P<title>ISAPS [^\n]+)\n[^\n]+\n(?P<when>[A-Z]\w\w \d+ - [A-Z]\w\w \d+ 20\d\d)$", re.M)
    PAGES = {"Face Masters": Page("https://www.isaps.org/education/events/isaps-courses/face-masters-2027/", about="The second of our Face Masters", city="St. Louis", country="United States"),
             "Olympiad": Page("https://www.isaps.org/education/events/olympiad-london-2027/", about="Our biennial ISAPS Olympiad", hall="Intercontinental O2 London", city="London", country="United Kingdom")}

    KNOWN_EVENTS = re.compile(r"(?i)^Date|webinar|journal club|endorsed|CEMAPS")

    def title(self, m: "re.Match[str]", start: str) -> str:
        return re.sub(r", London$", "", m["title"]).strip()

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().read(shell, html, url, out)
        if "Masters" in shell["title"]:
            out["event_type"] = "course"
        return None


class SAEMExtractor(Listed):
    SOCIETY, SPECIALTY, ORGANISER = "SAEM", "Emergency Medicine", "Society for Academic Emergency Medicine"
    KNOWN_EVENTS = re.compile(r"Consensus")
    LISTING_URL = "https://www.saem.org/meetings-and-events/annual-meeting/annual-meeting-navigation/general-information/future-meetings"
    FEES = "https://www.saem.org/annual-meeting/general-information/pricing-and-registration"
    COUNTRY = "United States"
    ROW = re.compile(r"^(?P<title>SAEM)\d\d\n(?P<when>[A-Z]\w+ \d+-\d+, 20\d\d)[^\n]*\n(?P<city>[^\n,]+), [A-Z]{2}\n(?P<hall>[^\n]+)$", re.M)
    PAGES = {"SAEM Annual Meeting 2027": Page(FEES)}
    KNOWN = re.compile(r"(?i)fee will be charged|dinner|breakfast|dodgeball|medwar|pickleball|rams hunt|sonogames|trivia|yoga|^(?:US)?\$(?:75|95|80|25|200|105|250|85)(?:\.00)?\b")

    def title(self, m: "re.Match[str]", start: str) -> str:
        return "SAEM Annual Meeting"

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().read(shell, html, url, out)
        page, start = self.get(self.FEES), date.fromisoformat(shell["start_date"])
        text = "\n".join(page_lines(page))
        m = re.search(r"(\w+ \d+, 20\d\d) \u2014 Early Registration Deadline\n(\w+ \d+, 20\d\d) \u2014 Regular Registration Deadline", text)
        sets = (("", r"Physician \(Member\) \$"), ("PharmERgency (AEMP)", r"Pharmacist/PharmD \(SAEM Member\) \$"))
        found = [[t for t in tables(page) if re.match(rf"\s*{rx}", plain(t))] for _, rx in sets]
        if not m or days(m[1])[0][:4] != str(start.year) or [len(f) for f in found] != [6, 3] or not re.search(r"\nOne-Day Registration Rates\n", text):
            return None
        tiers: List[Dict[str, Any]] = []
        for name, group in (("Full Registration", found[0][:3]), ("PharmERgency (AEMP)", found[1]), ("One Day", found[0][3:])):
            for when, t in zip(("Early Bird", "Regular", "Late"), group):
                part = rates(t, start, "USD", name, skip=re.compile(r"^International"))
                if not part:
                    return None
                early = when == "Early Bird"
                tiers += [{**p, "tier_label": p["tier_label"] + " \u00b7 " + when, "is_early_bird": early, "early_bird_deadline": days(m[1])[0] if early else None} for p in part]
        return whole(tiers, self.FEES)


class SDBPExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "SDBP", "Paediatrics", "Society for Developmental and Behavioral Pediatrics"
    LISTING_URL = "https://sdbp.org/annual-meeting/"
    WINTER = "https://sdbp.org/2027-virtual-winter-conference/"
    TITLE, CITY, ABOUT = "SDBP Annual Meeting {year}", "Washington", "The SDBP Annual Meeting provides"
    DAYS = re.compile(r"Join us in Washington, DC, (?P<when>\w+ \d+-\d+, 20\d\d)")
    PAID = re.compile(r"\n(?P<who>[A-Z][^\n$]+) \u2014 (?P<a>\$\d+)(?=\n)")

    def more_events(self, html: str, today: date) -> List[Dict[str, Any]]:
        m = re.search(r"\n\w+day, (\w+ \d+, 20\d\d) \|", "\n".join(page_lines(self.get(self.WINTER))))
        start = days(m[1])[0] if m else None
        return [{"title": f"SDBP Virtual Winter Conference {start[:4]}", "booking_url": self.WINTER, "source_url": self.WINTER, "start_date": start, "end_date": start}] if start and start >= today.isoformat() else []

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        page, self.ABOUT_ON_PAGE = self.get(self.WINTER), False
        out["event_format"], out["organiser_url"] = "online", self.WINTER
        out["description"] = next((ln for ln in page_lines(page) if ln.startswith("Join the Society for Developmental")), "")
        return whole(rows_of("\n".join(page_lines(page)), self.PAID, (("", ""),), date.fromisoformat(shell["start_date"])), self.WINTER)


class SOGCExtractor(Listed):
    """The days stand without a year in the list, so the year comes from the name; the virtual edition of a meeting is the same meeting."""
    SOCIETY, SPECIALTY, ORGANISER = "SOGC", "Obstetrics & Gynaecology", "Society of Obstetricians and Gynaecologists of Canada"
    LISTING_URL = "https://www.sogc.org/"
    FEES = "https://sogc.org/cme-wc/content/registration-information.aspx"
    COUNTRY, CURRENCY = "Canada", "CAD"
    ROW = re.compile(r"^Register\n(?P<when>[A-Z]\w+ \d+ - (?:[A-Z]\w+ )?\d+)\n(?P<title>[^\n]+)$", re.M)
    OWN = re.compile(r"^(?!.*Virtual)")
    KNOWN = re.compile(r"(?i)administration fee")
    PAGES = {"West/Central": Page("https://sogc.org/cme-wc", about="The SOGC is looking forward", hall="Sheraton Suites Calgary Eau Claire", city="Calgary", form="hybrid"),
             "ALARM": Page("https://www.sogc.org/eventdetail?EventKey=2704CAL", tables=("",), hall="Sheraton Suites Calgary Eau Claire", address="255 Barclay Parade SW", city="Calgary")}

    def title(self, m: "re.Match[str]", start: str) -> str:
        name = re.sub(r" - Calgary - April$", " Course, Calgary", m["title"]).strip()
        return name if "SOGC" in name else f"SOGC {name}"

    def day(self, m: "re.Match[str]") -> str:
        year = re.search(r"20\d\d", m["title"])
        return f"{m['when']}, {year[0]}" if year else m["when"]

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        got = super().read(shell, html, url, out)
        if "ALARM" in shell["title"]:
            out["event_type"] = "course"
            return got
        page, start = self.get(self.FEES), date.fromisoformat(shell["start_date"])
        text = "\n".join(page_lines(page))
        m = re.search(r"early bird discount available until midnight EST on \w+, (\w+ \d+, 20\d\d)", text)
        priced = [t for t in tables(page) if "$" in plain(t)]
        if not m or days(m[1])[0][:4] != str(start.year) or len(priced) != 1:
            return None
        out["organiser_url"] = self.FEES
        group, tiers = "", []
        for row in _grid(priced[0]):
            cells = [re.sub(r" \(in-person and virtual\*\* pricing\)", "", plain(c)) for c in row]
            if len(set(cells)) == 1:
                group = cells[0]
            elif cells[0] and len(cells) == 6:
                for name, cost in (("Early bird", cells[1]), ("Regular", cells[3]), ("Last call", cells[4])):
                    if "$" in cost:
                        tiers.append(tier([group, cells[0], name], amount(cost, "CAD"), "CAD", name == "Early bird", days(m[1])[0] if name == "Early bird" else None))
        return whole(tiers, self.FEES)
