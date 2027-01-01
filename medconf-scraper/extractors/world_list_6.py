"""Masterlist v2, fourth round, sixth part: societies outside Europe whose site rules restrict copying and that the owner added by name on
1 January 2027; July on, and the calendars that run through the year. See world_list_1."""
import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from . import event_site
from .europe_congresses import amount
from .event_site import FeeRead, page_lines, plain, tier
from .main_list_1 import links
from .main_list_3 import days
from .society_reader import in_reach, tables, whole
from .world_list_1 import Also, Listed, Meeting, Page, rates, rows_of
from .world_societies import place

THREE = r"\n(?P<a>{0})\n(?P<b>{0})\n(?P<c>{0})(?=\n)"


class ASHMExtractor(Listed):
    """The calendar marks the society's own meetings "ASHM Event" and everybody else's "Sector Event"."""
    SOCIETY, SPECIALTY, ORGANISER = "ASHM", "Sexual & Reproductive Health", "Australasian Society for HIV, Viral Hepatitis and Sexual Health Medicine"
    KNOWN_EVENTS = re.compile(r"^Sector")
    LISTING_URL = "https://ashm.org.au/conferences/calendar/"
    COUNTRY, CURRENCY = "Australia", "AUD"
    ROW = re.compile(r"^(?P<kind>ASHM|Sector) Event\n(?P<title>[^\n]+)\n(?P<when>\d+ - \d+ (?:\w+ )?20\d\d|\d+ \w+ - \d+ \w+ 20\d\d)\n(?P<hall>[^\n,(]+)(?P<city>[^\n]*)$", re.M)
    TOWN = re.compile(r"\b(Sydney|Melbourne|Hobart|Wollongong|Brisbane|Adelaide|Perth|Darwin|Canberra|Cairns|Auckland|Wellington)\b")
    VH, JOINT, DEADLY = "https://hepatitis.org.au/", "https://www.hivsrh.conference.org.au/", "https://ashm.org.au/initiatives/deadly-sex-nsw/"
    PAGES = {"Viral Hepatitis": Page(VH, about="The Australasian Viral Hepatitis Conference is heading"),
             "HIV&AIDS": Page(JOINT, about="The Australasian HIV&AIDS Conference will be held"),
             "Reproductive Health": Page(JOINT, about="The Australasian Sexual and Reproductive Health Conference will run"),
             "Deadly Sex": Page(DEADLY, about="Participants will also have the chance")}
    KNOWN = re.compile(r"(?i)late booking fee|discount")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, seen = [], 0
        for m in self.ROW.finditer("\n".join(page_lines(html))):
            start, end = days(m["when"])
            if not start:
                self.unread.append(f"no day read for {m['title'][:60]}: {m['when']}")
                continue
            seen += 1
            if m["kind"] != "ASHM":
                self.left_out.append((start, end or start))
                continue
            title, towns = re.sub(r"^\d+\w\w ", "", m["title"].strip()), list(dict.fromkeys(self.TOWN.findall(m["hall"] + m["city"])))
            title = title if re.search(r"20\d\d", title) else f"{title} {start[:4]}"
            if not in_reach(start, today):
                continue
            both = len(towns) > 1                                           # "Optimising Care": one day in each of two cities
            title = title if "ASHM" in title or "Australasian" in title else f"ASHM {title}"
            for day, last, town in ((start, start, towns[0]), (end, end, towns[1])) if both else ((start, end, towns[0] if towns else ""),):
                name = f"{title} ({town})" if both else title
                out.append({"title": name, "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')}", "start_date": day, "end_date": last,
                            "hall": "" if both else m["hall"].replace("The Hotel", "Hotel").strip(), "city": town, "country": self.COUNTRY})
        return out if seen else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().read(shell, html, url, out)
        start = date.fromisoformat(shell["start_date"])
        if "Deadly Sex" in shell["title"] and "is free to attend" in plain(self.get(self.DEADLY)):
            return whole([tier(["Free to attend"], 0.0, "AUD", False, None)], self.DEADLY)
        if "Viral Hepatitis" not in shell["title"]:
            return None
        fees = self.VH + "registration/"
        text, got = "\n".join(page_lines(self.get(fees))), []
        last = re.search(r"Early bird registration deadline: (\d+ \w+ 20\d\d)", text)
        rows = re.findall(r"^(?:(Member|Non-member|Student) )?([Ee]arly bird|[Ss]tandard): (\$[\d,]+)$", text, re.M)
        if not last or len(rows) != 8 or days(last[1])[0][:4] != str(start.year):
            return None
        for who, when, cost in rows:
            early = when.lower() == "early bird"
            got.append(tier([who or "Day Registration", "Early Bird" if early else "Standard"], amount(cost, "AUD"), "AUD", early, days(last[1])[0] if early else None))
        return whole(got, fees)


class AUGSExtractor(Meeting):
    """The meeting of 2027 is held together with the International Urogynecological Association and is listed here only."""
    SOCIETY, SPECIALTY, ORGANISER = "AUGS", "Obstetrics & Gynaecology", "American Urogynecologic Society"
    KNOWN = re.compile(r"On-Demand Bundle|^Workshops \$|Group Rate|CME Hours|^\$(?:100|125|99|259)\b")
    KNOWN_EVENTS = re.compile(r"SAFE Exam|Fellows Hands-On Course$")
    LISTING_URL = "https://www.augs.org/annual-meeting/"
    TITLE, CITY, ABOUT = "AUGS/IUGA Scientific Meeting {year}", "Boston", "The American Urogynecologic Society (AUGS) and International"
    DAYS = re.compile(r"Scientific Meeting\n(?P<when>\w+ \d+-\d+, 20\d\d)\nHybrid \| Boston")
    LATER = re.compile(r"^AUGS \d+\w\w Annual Meeting (?P<when>\w+ \d+-\d+, 20\d\d)\s(?P<city>[^\n,]+), \w+$", re.M)

    ALSO = (Also("https://www.augs.org/urogynecology-a-comprehensive-review-course/", r"Comprehensive Review Course\n(?P<when>\w+ \d+-\d+, 20\d\d)\nVirtual", "AUGS Urogynecology: A Comprehensive Review Course {year}", "", "", "", "course", "online", "The annual Urogynecology"),
            Also("https://www.augs.org/urogynecology-for-the-advanced-practice-provider/", r"Advanced Practice Provider\n(?P<when>\w+ \d+-\d+, 20\d\d)\nWashington, DC", "AUGS Urogynecology for the Advanced Practice Provider {year}", "Washington", "Washington Marriott at Metro Center", "United States", "course", "hybrid", "The AUGS Advanced Practice Provider"),
            Also("https://www.augs.org/fellows-hands-on-course/", r"Hands-On Course\n(?P<when>\w+ \d+-\d+, 20\d\d)\nTampa, Florida", "AUGS Fellows Hands-On Course {year}", "Tampa", "Center for Advanced Medical Learning and Simulation (CAMLS)", "United States", "course", "in_person", "This 2-day hands-on cadaver course"))

    def more_events(self, html: str, today: date) -> List[Dict[str, Any]]:
        return [s if "also" in s else {**s, "title": f"AUGS Annual Meeting {s['start_date'][:4]}"} for s in super().more_events(html, today)]

    def also_fees(self, a: Also, page: str, start: date) -> Optional[FeeRead]:
        """The review course names the delegates down the side, the other one the booking periods."""
        table = next((t for t in tables(page) if "Non-Member" in plain(t) and "$" in plain(t)), "")
        rows = [[plain(c) for c in r] for r in event_site._grid(table)] if table else []
        out = []
        for r in rows[1:]:
            cost = [amount(c, "USD") for c in r[1:3]]
            if len(r) != 3 or len(set(r)) == 1:                                       # notes across the whole table: workshops, the recording
                continue
            if None in cost:
                return None
            early = days(r[0].split("Deadline:")[1])[0] if "Deadline:" in r[0] else None
            name = re.sub(r"\s*Deadline:.*", "", r[0])
            out += [tier([w, name] if "arly" in rows[1][0] else [name, w], c, "USD", bool(early), early) for w, c in zip(("Member", "Non-Member"), cost)]
        return whole(out, a.url) if out else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        got = super().read(shell, html, url, out)
        if "IUGA" in shell["title"] and "Hybrid | Boston" in plain(html):
            out["event_format"] = "hybrid"
        return got


class WAOExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "WAO", "Allergy & Immunology", "World Allergy Organization"
    LISTING_URL = "https://worldallergy.org/"
    TITLE, ABOUT = "World Allergy Congress {year}", "In collaboration with the"
    DAYS = re.compile(r"World Allergy Congress \(WAC\) 20\d\d\n(?P<when>\d+-\d+ \w+ 20\d\d)\nFlorian")
    CITY, COUNTRY = "Florian\u00f3polis", "Brazil"


class ISHExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "ISH", "Cardiology", "International Society of Hypertension"
    SITE = "https://www.ish2027.org.cn/en/web/index/40417"
    LISTING_URL, FEES = SITE, SITE + "_3519186"
    TITLE, ABOUT = "ISH Scientific Meeting {year}", "This meeting marks a significant milestone"
    DAYS = re.compile(r"Shanghai Meeting Date\n(?P<when>\d+ ?[-\u2013] ?\d+ \w+,? 20\d\d)")
    CITY, COUNTRY = "Shanghai", "China"
    ROWS = re.compile(r"\n(?P<who>(?!Gala|Accompanying)[^\n]+)\n(?P<a>USD \d+) /\nRMB \d+\n(?P<b>USD \d+) /\nRMB \d+\n(?P<c>USD \d+) /\nRMB \d+(?=\n)")
    PERIODS = (("Early Bird", r"Early Bird\nUntil (\d+ \w+,? ?20\d\d)"), ("Regular", ""), ("Late & Onsite", ""))
    KNOWN = re.compile(r"(?i)RMB|accompanying|dinner|^USD 100\b")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        return super().tickets(html.replace("\u2011", "-"), start)                 # its "Non-Exhibitor" has a hyphen of its own, and then reads as an exhibitor


class WSPIDExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "WSPID", "Infectious Disease", "World Society for Pediatric Infectious Diseases"
    LISTING_URL = "https://wspid2027.com/"
    TITLE, ABOUT = "World Congress of the World Society for Pediatric Infectious Diseases {year}", "The 15th World Congress of the World Society"
    DAYS = re.compile(r"Official WSPID 20\d\d Congress Dates: (?P<when>\d+-\d+ \w+ 20\d\d)")
    CITY, COUNTRY = "Mexico City", "Mexico"


class WSCExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "World Stroke Organization", "Neurology", "World Stroke Organization"
    HOME = "https://www.worldstrokecongress.org/"
    LISTING_URL = "https://worldstrokecongress.org/general-information/"
    VENUE = LISTING_URL
    TITLE = "World Stroke Congress {year}"
    DAYS = re.compile(r"Conference Date:\n(?P<when>\w+ \d+-\d+, 20\d\d)")
    CITY, COUNTRY, HALL, ADDRESS = "Rio de Janeiro", "Brazil", "Riocentro", "Av. Salvador Allende, 6555"

    def words(self, lines: List[str]) -> str:
        self.ABOUT_ON_PAGE = False
        return next((ln for ln in page_lines(self.get(self.HOME)) if re.match(r"Join the 19 ?th World Stroke Congress", ln)), "")


class AAHKSExtractor(Meeting):
    """The autumn meeting's site is still that of 2026; it is taken once it names the next one's days."""
    SOCIETY, SPECIALTY, ORGANISER = "AAHKS", "Trauma & Orthopaedics", "American Association of Hip and Knee Surgeons"
    KNOWN_EVENTS = re.compile(r"Efficiency in Arthroplasty|Journal Club|Traumaplasty|Highlights from the")
    LISTING_URL = FEES = "https://www.aahks.org/aahks-spring-meeting/"
    VENUE = LISTING_URL
    TITLE = "AAHKS Spring Meeting {year}"
    DAYS = re.compile(r"Spring Meeting\n(?P<when>\w+ \d+ \u2013 \w+ \d+, 20\d\d)\nJW Marriott Essex House")
    CITY, HALL, ABOUT = "New York", "JW Marriott Essex House New York", "The 2027 AAHKS Spring Meeting will be held"
    ROWS = re.compile(r"\n(?P<who>[A-Z][^\n$]+?) \u2013 (?P<a>\$[\d,.]+)")
    KNOWN = re.compile(r"(?i)^guest")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        return [t for t in super().tickets(html, start) if not t["tier_label"].startswith("Guest")]


class AAOMSExtractor(Listed):
    """The list leaves the year out of the days of the running year; the month heading above has it. Left out: webinars and the advocacy day."""
    SOCIETY, SPECIALTY, ORGANISER = "AAOMS", "Oral and Maxillofacial Surgery", "American Association of Oral and Maxillofacial Surgeons"
    KNOWN = re.compile(r"^\$\d+$")
    LISTING_URL = "https://www.aaoms.org/events"
    EVENT = "https://aaoms.org/events/"
    COUNTRY = "United States"
    ROW = re.compile(r"^(?P<title>[^\n]+)\n(?P<from>[A-Z]\w+ \d+)(?:, (?P<y>20\d\d))?(?: @ [^\n-]+)? - (?P<to>(?:[A-Z]\w+ )?\d+)(?:, 20\d\d)?(?: @ [^\n]+)?\n(?P<hall>[^\n]+)\n(?P<street>\d+ [^\n,]+|[^\n,]+ \d+), (?P<city>[^\n,]+), [A-Z]{2}, United States$", re.M)
    MONTH = re.compile(r"^(?:January|February|March|April|May|June|July|August|September|October|November|December) (20\d\d)$", re.M)
    PRICES = EVENT + "oms-coding-essentials-medical-and-dental-procedures-and-diagnoses-2027/"
    PAGES = {"Annual Meeting": Page(EVENT + "{year}-annual-meeting/"), "Implant": Page(EVENT + "{year}-dental-implant-conference/")}
    COURSES = {"Practice Priorities": "Practice Priorities", "Coding Essentials": "OMS Coding Essentials", "Medical Emergencies": "APME"}

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        text, out, seen = "\n".join(page_lines(html)), [], 0
        for m in self.ROW.finditer(text):
            heads = self.MONTH.findall(text[:m.start("from")])
            year = m["y"] or (heads[-1] if heads else "")
            to = m["to"] if " " in m["to"] else f"{m['from'].split()[0]} {m['to']}"
            start, end = days(f"{m['from']}, {year}")[0], days(f"{to}, {year}")[0]
            if not start or not end:
                self.unread.append(f"no day read for {m['title'][:60]}")
                continue
            seen += 1
            if re.search(r"(?i)webinar|day on the hill", m["title"]) or m["title"] == "AAOMS Practice Essentials":
                self.left_out.append((start, end))                          # the umbrella over the three courses of the same two days
                continue
            if in_reach(start, today):
                name = re.sub(r"^(?:20\d\d|\d+\w\w) ", "", m["title"])
                out.append({"title": f"AAOMS {re.sub(r', Scientific Sessions and Exhibition|^OMS |  ?[(][A-Z]+[)]$', '', name)} {start[:4]}", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{start}-{re.sub(r'[^a-z]+', '-', name.lower())[:40]}",
                            "start_date": start, "end_date": end, "hall": re.split(r", (?=JW|OMNI|Grand Hyatt)", m["hall"])[0], "city": m["city"], "country": self.COUNTRY, "street": m["street"]})
        return out if seen else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().read({**shell, "title": "\0"}, html, url, out)
        out["venue_address"] = f"{shell['street']}, {shell['city']}"
        name = next((v for k, v in self.COURSES.items() if k in shell["title"]), "")
        out["event_type"] = "course" if name or "Course" in shell["title"] else "conference"
        if "Anesthesia Assistants Review" in shell["title"]:
            return self.assistants(shell, out)
        if not name or not shell["start_date"].startswith("2027"):
            return None
        text = "\n".join(page_lines(self.get(self.PRICES)))
        m = re.search(rf"^{re.escape(name)}\n(\$[\d,]+)\n(\$[\d,]+)\n(\$[\d,]+)$", text, re.M)
        if not m or "Member rate\nNon-member rate\nResident rate" not in text:
            return None
        out["organiser_url"] = self.PRICES
        return whole([tier([who], amount(m[i], "USD"), "USD", False, None) for i, who in enumerate(("Member", "Non-member", "Resident"), 1)], self.PRICES)

    def assistants(self, shell: Dict[str, Any], out: Dict[str, Any]) -> Optional[FeeRead]:
        """Its prices stand on the registration form, a PDF."""
        own = self.EVENT + "anesthesia-assistants-review-course-aarc/"
        form = next((u for t, u in links(self.get(own), own) if t == "PDF registration form" and u.startswith("https://aaoms.org/")), "")
        text = "\n".join(page_lines(self.get(form))) if form else ""
        start, end = (date.fromisoformat(shell[k]) for k in ("start_date", "end_date"))
        if not re.search(rf"{start:%b}\w*\.? {start.day} ?\u2013 ?{end.day}, {start.year}", text):
            return None
        out["organiser_url"] = own
        return whole([tier([m[1]], float(m[2].replace(",", "")), "USD") for m in re.finditer(r"^\u2610 +([^\n$]*staff[^\n$]*?)\*? +\$([\d,]+)$", text, re.M)], form)


class AABBExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "AABB", "Haematology", "Association for the Advancement of Blood & Biotherapies"
    KNOWN_EVENTS = re.compile(r"27EL|On-Demand|CE Credits")
    LISTING_URL = "https://www.aabb.org/annual-meeting"
    TITLE, CITY = "AABB Annual Meeting {year}", "Anaheim"

    def when(self, html: str):
        m = re.search(r"the (20\d\d) Annual Meeting, taking place (\w+ \d+-\d+), in (Anaheim), CA", plain(html))
        return (*days(f"{m[2]}, {m[1]}"), m[3], self.COUNTRY) if m else (None, None, "", "")


class HotTopicsExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "Nemours", "Neonatology", "Nemours Children's Health"
    LISTING_URL = "https://hottopicsinneonatology.nemours.org/"
    VENUE = LISTING_URL
    TITLE, CITY, HALL, ABOUT = "Hot Topics in Neonatology {year}", "Washington", "Marriott Marquis", "Hot Topics in Neonatology \u00ae is where"
    DAYS = re.compile(r"happening from (?P<when>\w+ \d+-\d+, 20\d\d), at the Marriott Marquis")


class RNZCGPExtractor(Meeting):
    """The college's own list holds short evening courses by other providers; its conference is announced on the first page."""
    SOCIETY, SPECIALTY, ORGANISER = "RNZCGP", "General Practice", "Royal New Zealand College of General Practitioners"
    KNOWN_EVENTS = re.compile(r"Skin Cancer|Red Flags")
    LISTING_URL = "https://www.rnzcgp.org.nz/"
    TITLE, ABOUT = "RNZCGP Conference for General Practice {year}", "GP27: Conference for General Practice"
    DAYS = re.compile(r"Conference for General Practice will take place (?P<when>\d+\u2013\d+ \w+ 20\d\d) in Wellington")
    CITY, COUNTRY = "Wellington", "New Zealand"


class WCPGHANExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "FISPGHAN", "Gastroenterology", "Federation of International Societies of Paediatric Gastroenterology, Hepatology and Nutrition"
    LISTING_URL = "https://wcpghan2028.com/"
    VENUE = LISTING_URL
    TITLE, ABOUT = "World Congress of Paediatric Gastroenterology, Hepatology and Nutrition {year}", "WCPGHAN 2028 is the premier"
    DAYS = re.compile(r"Brisbane, Australia from (?P<when>\d+\w\w \w+ to \d+\w\w \w+ 20\d\d)")
    CITY, COUNTRY, HALL = "Brisbane", "Australia", "Brisbane Convention & Exhibition Centre"


class AustralianOrthopaedicExtractor(Listed):
    """The branches' yearly scientific meetings. Left out: registrars' paper days and other societies' meetings."""
    SOCIETY, SPECIALTY, ORGANISER = "AOA Australia", "Trauma & Orthopaedics", "Australian Orthopaedic Association"
    LISTING_URL = "https://www.aoa.org.au/events"
    COUNTRY = "Australia"
    KNOWN = re.compile(r"^\$(?:235|80|60)\.00$")                            # invited speakers, drinks evenings
    ROW = re.compile(r"^(?P<when>\d+(?:-\d+)? \w+ 20\d\d)\n(?P<place>[^\n]+)\n(?P<title>[^\n]+)$", re.M)
    OWN = re.compile(r"^(?:20\d\d|\d+\w\w) ?AO(?:R)?A\b.*(?:Annual Scientific Meeting|ASM)$|Medico-Legal")
    TOWNS = {"Mantra Lorne": "Lorne", "Peppers Noosa": "Noosa", "Gold Coast": "Gold Coast", "Darling Harbour": "Sydney", "Sydney": "Sydney", "Launceston": "Launceston", "Perth": "Perth", "Adelaide": "Adelaide"}

    def title(self, m: "re.Match[str]", start: str) -> str:
        return re.sub(r"^AOA\b", "Australian Orthopaedic Association", re.sub(r"^(?:20\d\d|\d+\w\w) ?", "", m["title"])).replace("ASM", "Annual Scientific Meeting")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = super().list_events(html, today)
        at = {days(m["when"])[0] + self.title(m, ""): m["place"] for m in self.ROW.finditer("\n".join(page_lines(html))) if days(m["when"])[0]}
        for s in out or []:
            place = at[s["start_date"] + s["title"][:-5]]
            s["city"] = next((v for k, v in self.TOWNS.items() if k in place), "")
            s["hall"] = place.split(", ")[0] if place.split(", ")[0] not in (s["city"], "") else ""
        return out

    TICKET = re.compile(r"^(?P<who>[A-Z][^\n$]+)\n\$(?P<a>[\d,]*\.\d\d)$", re.M)
    NO_TICKET = re.compile(r"(?i)cocktail|drinks|dinner|accompanying|invited speakers")

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().read(shell, html, url, out)
        named = re.sub(r"^Australian Orthopaedic Association", "AOA", shell["title"][:-5])
        own = next((u for t, u in links(html, self.LISTING_URL) if "/detail/" in u and named in t.replace("ASM", "Annual Scientific Meeting")), "")
        page = self.get(own) if own else ""
        if not page or days(next((b for a, b in zip(page_lines(page), page_lines(page)[1:]) if a == "When:"), ""))[0] != shell["start_date"]:
            return None
        out["organiser_url"] = own
        out["description"] = next((ln for ln in page_lines(page) if len(ln) > 100 and re.search(r"meeting", ln, re.I)), "")
        book = next((u for t, u in links(page, own) if u.startswith(own + "/") and re.search(r"(?i)regist", t)), "")
        found = [(m["who"], m["a"]) for m in self.TICKET.finditer("\n".join(page_lines(self.get(book))))] if book else []
        return whole([tier([who], float("0" + a.replace(",", "")), "AUD") for who, a in found if not self.NO_TICKET.search(who)], book)


class TTSExtractor(Listed):
    """The calendar of the society and its official sections, a heading for each year. Each congress has its own site."""
    SOCIETY, SPECIALTY, ORGANISER = "TTS", "Transplantation", "The Transplantation Society"
    KNOWN = re.compile(r"^\$(?:45|100|299)$|^\$305|awards of|\$45|\$100|\$299|up to USD|\$305")
    LISTING_URL = "https://www.tts.org/events/tts-meetings-and-events-calendar"
    NEXT = "https://www.tts2028.org/"
    ROW = re.compile(r"^(?P<title>[^\n]+?) - TTS Official Section Meeting\n(?P<when>[A-Z]\w+ \d+(?:-\d+)?)\n(?P<city>[^\n,]+),(?: [A-Z]{2},)? (?P<country>[^\n,]+)$", re.M)
    YEAR = re.compile(r"^YEAR (20\d\d)$", re.M)
    plain_name = staticmethod(lambda cell: re.sub(r"(?: incl\. 1-year IPTA membership)?(?: -->)?(?: \d)?$", "", plain(cell).strip()))
    MONEY = re.compile(r"(?i)patient and family|exhibitor pass|accompanying|banquet|gala|membership")
    KNOWN = MONEY
    PAGES = {
        "IPTA": Page("http://ipta2027.org/", about="IPTA is a vibrant", fees="http://ipta2027.org/registration-hotel/registration-information"),
        "ISVCA": Page("https://isvca2027.org/", hall="Linkou Chang Gung Memorial Hospital", city="Taoyuan"),
        "CIIRTA": Page("https://ciirta2027.org/congress-venue.html", says="CIIRTA {year}", hall="Happo-en", address="1-1-1 Shirokanedai, Minato-ku, Tokyo 108-0071", fees="https://ciirta2027.org/conference-registration.html", currency="JPY",
                       rows=re.compile(r"\n(?P<who>(?!Exhibitor|Patient|Accompanying)[A-Z][^\n]+)" + THREE.format(r"JPY [\d,]+")), periods=(("Early", r"Until (\w+ \d+, 20\d\d), 23:59"), ("Regular", ""), ("Late / On-site", ""))),
        "IPITA": Page("http://ipita2027.org/registration-hotel/congress-venue", says="Bonaventure", hall="H\u00f4tel Bonaventure Montr\u00e9al", address="900 Rue de la Gaucheti\u00e8re O."),
        "ISODP": Page("https://isodp2027.com/venue/", hall="QEII Centre", address="Broad Sanctuary, Westminster, London SW1P 3EE", fees="https://isodp2027.com/registration/", currency="GBP",
                      rows=re.compile(r"\n(?P<who>Donation volunteer|[A-Z][^\n]{3,80})(?: For people[^\n]*)?" + THREE.format(r"\u00a3[\d,]+")), periods=(("Early Bird", r"Early-bird rates run until (\d+ \w+ 20\d\d)"), ("Standard", ""), ("Late", ""))),
    }

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        text, out = "\n".join(page_lines(html)), []
        heads = [(m.start(), m[1]) for m in self.YEAR.finditer(text)]
        for m in self.ROW.finditer(text):
            year = next((y for at, y in reversed(heads) if at < m.start()), "")
            start, end = days(f"{m['when']}, {year}")
            if not start:
                self.unread.append(f"no day read for {m['title'][:60]}: {m['when']}")
            elif start >= today.isoformat() and in_reach(start, today):
                name = re.sub(r"^\d+\w\w ", "", m["title"])
                name = re.sub(r"(?: 20\d\d)? \((\w+) 20\d\d\)", r" (\1)", name) + f" {start[:4]}"
                out.append({"title": name, "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{name.rsplit('(', 1)[1].split(')')[0].lower()}-{start[:4]}", "start_date": start, "end_date": end,
                            "hall": "", "city": m["city"].replace("Sao Paulo", "S\u00e3o Paulo"), "country": m["country"]})
        m = re.search(r"(International Congress of The Transplantation Society) \(TTS (20\d\d)\) \| (Seoul), Korea \| (\w+ \d+-\d+, 20\d\d)", plain(self.get(self.NEXT)))
        if m:
            start, end = days(m[4])
            out.append({"title": f"{m[1]} (TTS) {m[2]}", "booking_url": self.NEXT, "source_url": self.NEXT, "start_date": start, "end_date": end, "hall": "", "city": m[3], "country": "South Korea"})
        return out if heads else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        if "ISVCA" in shell["title"]:
            shell = {**shell, "city": "Taoyuan"}                            # the calendar names the nearest big city
        got = super().read(shell, html, url, out)
        if "(TTS)" in shell["title"]:
            out["organiser_url"] = self.NEXT
        if "IPTA" in shell["title"] and shell["start_date"].startswith("2027"):
            fees, start, tiers = self.PAGES["IPTA"].fees, date.fromisoformat(shell["start_date"]), []
            if "Francis Marion Hotel where the meeting is taking place" in plain(self.get(self.PAGES["IPTA"].at + "registration-hotel/accommodation")):
                place(out, "Francis Marion Hotel", shell["city"], "United States")
                out["venue_address"] = "387 King St, Charleston"
            for t in tables(self.get(fees)):
                kind = re.match(r"\W*(NON-MEMBER|MEMBER|LMIC)", plain(t))
                if kind:
                    heads = [re.sub(r"\s+", " ", plain(h)) for h in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", t, re.S)[1:4]]
                    tiers += rates(t, start, group={"MEMBER": "Member", "NON-MEMBER": "Non-member", "LMIC": ""}[kind[1]], who=self.plain_name, heads=heads)
            return whole(tiers, fees) if len(tiers) == 30 else None
        if "ISVCA" not in shell["title"]:
            return got
        fees, start = "https://isvca2027.org/registration", date.fromisoformat(shell["start_date"])
        text = "\n".join(page_lines(self.get(fees)))
        row = re.compile(r"\n(?:(?P<group>Members of ISVCA[^\n]*|Non-members)\n)?(?P<who>Regular|Trainee / Allied[^\n]+|LMIC Trainee[^\n]+)" + THREE.format(r"[\d,]+"))
        tiers = rows_of(text, row, (("Early-bird", r"Early-bird\s+By (\w+ \d+, 20\d\d)"), ("Standard", ""), ("Late or on-site", "")), start, "TWD")
        return whole(tiers, fees) if len(tiers) == 18 else None


class CARExtractor(Meeting):
    """The society's own calendar holds other bodies' courses too; its second event of the year is the online day for trainees."""
    SOCIETY, SPECIALTY, ORGANISER = "CAR", "Radiology", "Canadian Association of Radiologists"
    LISTING_URL, FEES = "https://car-asm.ca/", "https://car-asm.ca/register/"
    TRAINEES = "https://car.ca/events/virtual-trainee-day-2027/"
    TITLE, ABOUT = "CAR Annual Scientific Meeting {year}", "It\u2019s time to look ahead to the future of radiology"
    DAYS = re.compile(r"(?P<when>April \d+ ?- ?\d+, 20\d\d) \| Fairmont The Queen Elizabeth")
    CITY, COUNTRY, CURRENCY = "Montreal", "Canada", "CAD"
    KNOWN = re.compile(r"^\$(?:500|650|550)$|administrative fee")         # the workshops of the day before

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        m = self.DAYS.search(plain(html))
        return (*days(re.sub(r" ?- ?", "-", m["when"])), self.CITY, self.COUNTRY) if m else (None, None, "", "")

    def more_events(self, html: str, today: date) -> List[Dict[str, Any]]:
        m = re.search(r"\n(Virtual Trainee Day 20\d\d)\n(\w+ \d+, 20\d\d) \|", "\n".join(page_lines(self.get(self.TRAINEES))))
        start = days(m[2])[0] if m else None
        return [{"title": f"CAR {m[1]}", "booking_url": self.TRAINEES, "source_url": self.TRAINEES, "start_date": start, "end_date": start, "hall": "", "city": "", "country": ""}] if m and start else []

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().other(shell, html, url, out)
        out["event_format"], out["organiser_url"] = "online", self.TRAINEES
        out["description"] = next((ln for ln in page_lines(self.get(self.TRAINEES)) if ln.startswith("This year\u2019s Virtual Trainee Day")), "")
        return None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        got = super().read(shell, html, url, out)
        if "Annual" in shell["title"] and "Fairmont The Queen Elizabeth" in plain(html):
            place(out, "Fairmont The Queen Elizabeth", self.CITY, self.COUNTRY)
        return got

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        table = next((t for t in tables(html) if "One-Day Pass" in plain(t) and str(start.year) in plain(t)), "")
        return rates(table, start, self.CURRENCY, heads=["Early Bird until Feb. 15, 2027", "Regular"]) if "To Feb. 15, 2027" in plain(table) else rates(table, start, self.CURRENCY)


class ICNExtractor(Meeting):
    """The world congress of the neuropathology societies, every four years or so; its next one is in Edinburgh."""
    SOCIETY, SPECIALTY, ORGANISER = "ISN Neuropathology", "Pathology", "International Society of Neuropathology"
    LISTING_URL, VENUE = "https://www.icn2027.com/", "https://www.icn2027.com/venue"
    TITLE, ABOUT = "International Congress of Neuropathology {year}", "The British Neuropathological Society (BNS) is delighted"
    DAYS = re.compile(r"capital from (?P<when>\d+th \u2013 \d+\w\w \w+ 20\d\d)")
    CITY, COUNTRY, HALL, ADDRESS = "Edinburgh", "United Kingdom", "Edinburgh International Conference Centre", "150 Morrison Street, Edinburgh EH3 8EE"
