"""Masterlist v2, second European round: societies whose yearly congress has a site of its own. Each reader names the lines that
give the days, the hall and the ticket table; a fact that is not on the page is left empty, and a page that no longer reads
as expected fails loudly instead of keeping last year's."""
import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin

from .event_site import FeeRead, page_lines, plain, tier
from .europe_congresses import CongressReader, amount, period
from .main_list_1 import links
from .main_list_3 import days
from .society_reader import SocietyReader, tables, whole
from .uk_list_2 import between
from .world_societies import mark, place

Head = Tuple[str, bool, Optional[str]]


# ---- a ticket table read cell by cell --------------------------------------------------------------------------------
def heading(text: str, start: date, first: bool = False) -> Head:
    """A price column's heading: "Early Registration from 30/09/2026 to 08/02/2027", "EARLY Within 1 July 2027 (EEST)"."""
    text = re.sub(r"\b(\d\d?)[/.](\d\d?)[/.]((?:20)?\d\d)\b", lambda m: f"{int(m[1])} {date(2000, int(m[2]), 1):%B} 20{m[3][-2:]}", text)
    name, early, last = period(re.sub(r"(?i)\bwithin\b", "until", text), start, first)
    return re.sub(r"(?i)\s+(?:registration|fee|price)s?$", "", name).strip(), early, last


def blocks(lines: List[str], width: int, currency: str = "EUR") -> List[Tuple[List[str], List[float]]]:
    """(the lines that name a ticket, its `width` prices), ticket by ticket; [] when one of them has another number of prices."""
    out: List[Tuple[List[str], List[float]]] = []
    names: List[str] = []
    prices: List[float] = []
    for ln in [*lines, ""]:
        cost = amount(ln, currency) if ln else None
        if cost is not None:
            prices.append(cost)
            continue
        if prices:
            if len(prices) != width or not names:
                return []
            out.append((names, prices))
            names, prices = [], []
        names.append(ln)
    return out


def clean(name: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"(?<= )-(?=[A-Z])", "- ", re.sub(r"\s*\*[*-]*", "", name))).strip(" :")


def grid(rows: List[Tuple[List[str], List[float]]], heads: List[Head], currency: str = "EUR", skip: Optional[re.Pattern] = None) -> List[Dict[str, Any]]:
    """Tickets from `blocks`: one price all along is one ticket, without a booking period."""
    out = []
    for names, prices in rows:
        parts = [clean(n) for n in names]
        if skip and skip.search(parts[-1]):
            continue
        if len(prices) > 1 and len(set(prices)) == 1:
            out.append(tier(parts, prices[0], currency))
        else:
            out += [tier([*parts, h[0]], p, currency, h[1], h[2]) for h, p in zip(heads, prices)]
    return out


# ---- a congress whose site says everything in fixed words ------------------------------------------------------------------
class SiteReader(CongressReader):
    """`DAYS` finds the line with the days (group "when") on the home page; `CITY` must stand on that page as well, so that next
    year's congress in another town is not given this year's. `HALL` is kept only while the venue page says so."""
    DAYS: re.Pattern
    CITY = COUNTRY = HALL = ADDRESS = ""

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        text = "\n".join(page_lines(html))
        found = self.DAYS.search(text)
        start, end = days(found["when"].strip()) if found else (None, None)
        return (start, end, self.CITY, self.COUNTRY) if start and self.CITY in text else (None, None, "", "")

    def hall(self, lines: List[str]) -> Tuple[str, str]:
        text = " ".join(lines).lower()
        return (self.HALL, self.ADDRESS if self.ADDRESS.split(",")[0].lower() in text else "") if self.HALL.lower() in text else ("", "")


class EACDExtractor(SiteReader):
    SOCIETY, SPECIALTY, ORGANISER = "EACD", "Paediatrics", "European Academy of Childhood-onset Disability"
    LISTING_URL = "https://eacd2027.com/"
    TITLE, FEES, VENUE = "EACD Annual Meeting {year}", LISTING_URL + "registration/", LISTING_URL + "conference-venue/"
    DAYS = re.compile(r"(?P<when>\d\d? ?- ?\d\d? \w+ 20\d\d) \| ")
    CITY, COUNTRY, HALL = "Athens", "Greece", "Megaron Athens International Conference Centre"
    KNOWN_EVENTS = re.compile(r"(?i)^EACD 20\d\d Conference$")                                    # the congress itself
    KNOWN = re.compile(r"\$ ?150\b")

    def words(self, lines: List[str]) -> str:
        return next((ln for ln in page_lines(self.get(self.LISTING_URL + "welcome-address/")) if ln.startswith("On behalf of the Organizing Committee, we are")), "")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        part = between(page_lines(html), r"^Registration type$", r"^Registration type$")
        rows = blocks(part[3:], 3)
        said = {"Non Member Hinary": "Non Member (Hinari countries)", "EACD Member Hinary": "EACD Member (Hinari countries)", "Day Ticket + Non Member": "Day Ticket \u00b7 Non Member",
                "Day Ticket / EACD Member": "Day Ticket \u00b7 EACD Member", "Day ticket / Parents/Families": "Day Ticket \u00b7 Parents/Families"}
        return grid([([said.get(n, n) for n in names], p) for names, p in rows], [heading(h, start) for h in part[:3]])


class ECPCAExtractor(SiteReader):
    SOCIETY, SPECIALTY, ORGANISER = "ECPCA", "Plastic Surgery", "European Cleft Palate Craniofacial Association"
    LISTING_URL = "https://ecpca2027.com/ECPCA2027/welcome"
    TITLE, FEES, VENUE = "ECPCA Congress {year}", LISTING_URL.replace("welcome", "registration"), LISTING_URL.replace("welcome", "meeting-information/venue")
    DAYS = re.compile(r"ECPCA Congress \| Barcelona, (?P<when>.+ 20\d\d)")
    CITY, COUNTRY, HALL, ADDRESS = "Barcelona", "Spain", "Palau de Congressos de Catalunya", "Avda. Diagonal, 661-671, Les Corts"

    def words(self, lines: List[str]) -> str:
        return next((ln for ln in lines if ln.startswith("Cleft and craniofacial care is")), "")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        part = between(page_lines(html), r"^Category$", r"^\*+$")
        return grid(blocks(part[3:], 3), [heading(h, start) for h in part[:3]])


class EVERExtractor(SiteReader):
    SOCIETY, SPECIALTY, ORGANISER = "EVER", "Ophthalmology", "European Association for Vision and Eye Research"
    LISTING_URL = "https://evercongress.org/"
    TITLE, FEES, VENUE = "EVER Congress {year}", LISTING_URL + "registration/", LISTING_URL
    DAYS = re.compile(r"\n(?P<when>\d\d? ?- ?\d\d? \w+ 20\d\d)\n")
    CITY, COUNTRY, HALL = "Athens", "Greece", "Megaron International Conference Centre"
    KNOWN = re.compile(r"(?i)administration expenses|industry \(sponsors\)")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        part = between(page_lines(html), r"^REGISTRATION FEES$", r"^\W*$")
        part = part[:part.index("EARLY", 1)] if "EARLY" in part[1:] else part             # then the same table again, for phones
        at = next((i for i, ln in enumerate(part) if ln.startswith("Member")), 0)
        heads = [heading(" ".join(part[i:i + 2]), start) for i in (0, 2, 4)] if at == 7 else []
        return grid(blocks(part[at:], 3), heads, skip=re.compile(r"(?i)sponsors")) if heads else []


class EMNExtractor(SiteReader):
    """The site is addressed by year. The exhibitors' badge gives no way into the sessions."""
    SOCIETY, SPECIALTY, ORGANISER = "EMN", "Haematology", "European Myeloma Network"
    LISTING_URL = "https://www.emn2027.com/"
    TITLE, FEES, VENUE = "European Myeloma Network Meeting (EMN{year})", LISTING_URL + "registration", LISTING_URL + "congress-venue"
    DAYS = re.compile(r"take place in W\u00fcrzburg, Germany, from (?P<when>.+?20\d\d)")
    CITY, COUNTRY, HALL, ADDRESS = "W\u00fcrzburg", "Germany", "Congress Centrum W\u00fcrzburg", "Pleichertorstra\u00dfe 5, 97070 W\u00fcrzburg"
    KNOWN = re.compile(r"(?i)extra fee|name change|^exhibitor")

    def words(self, lines: List[str]) -> str:
        return next((ln for ln in lines if ln.startswith("The scientific program of EMN")), "")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        got = [re.fullmatch(r"(.+?)\*? (\u20ac ?[\d.,]+)", ln) for ln in between(page_lines(html), r"^Registration Categories Fee$", r"^The registration fee includes:$")]
        return [tier([m[1]], amount(m[2], "EUR"), "EUR") for m in got if m[1] != "Exhibitor"] if all(got) else []


class ENETSExtractor(SiteReader):
    SOCIETY, SPECIALTY, ORGANISER = "ENETS", "Oncology", "European Neuroendocrine Tumor Society"
    LISTING_URL = "https://enetsconference.org/"
    TITLE, FEES, VENUE = "Annual ENETS Conference {year}", LISTING_URL + "registration.html", LISTING_URL + "venue.html"
    DAYS = re.compile(r"\n(?P<when>\d\d? ?- ?\d\d? \w+ 20\d\d) \| Milan, Italy")
    CITY, COUNTRY, HALL, ADDRESS = "Milan", "Italy", "Allianz MiCo", "North Wing, Gate 6, Lodovico Scarampo 38, 20148 Milan"
    KNOWN = re.compile(r"(?i)per name change|administration fee")

    def words(self, lines: List[str]) -> str:
        return next((ln for ln in lines if ln.startswith("Prepare for an exceptional programme")), "")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        part = between(page_lines(html), r"^24th Annual ENETS Conference|^\d+\w\w Annual ENETS Conference \u2013", r"^All ticket prices include")
        at = next((i for i, ln in enumerate(part) if ln.startswith("Members")), 0)
        top = " ".join(part[:at])
        early = re.search(r"Early Fee \(Full Access\) [\d.]+ - (\d\d\.\d\d\.20\d\d) Late Fee \(Full Access\) .+ Video-on-Demand Ticket \*\* .+ Day Pass \*\*\* ", top + " ")
        if not early:
            return []
        heads = [heading(f"Early fee until {early[1]}", start), ("Late", False, None), ("Video on demand", False, None), ("Day pass", False, None)]
        out = []
        for names, prices in blocks(part[at:], 4):
            who = clean(names[0]).replace("Members - Reduced Fee", "Members \u00b7 Reduced fee").replace("Non-Members", "Non-members")
            out += [tier([who, h[0]], p, "EUR", h[1], h[2]) for h, p in zip(heads, prices)]
        return out


class EACTAICExtractor(SocietyReader):
    """The Events page names the coming congress and echo course; each has a page of its own, addressed by year, with its fees."""
    SOCIETY, SPECIALTY, CURRENCY = "EACTAIC", "Anaesthetics", "EUR"
    ORGANISER = "European Association of Cardiothoracic Anaesthesiology and Intensive Care"
    LISTING_URL = "https://www.eactaic.org/events"
    KNOWN_EVENTS = re.compile(r"(?i)patient blood management")                                  # samples left in the site's calendar
    KNOWN = re.compile(r"(?i)handling fee")
    HOSTS = {"Milan, Italy": ("Milan", "Italy"), "Berlin, Germany": ("Berlin", "Germany")}

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        pages = list(dict.fromkeys(u.rstrip("/") + "/" for _t, u in links(html, self.LISTING_URL) if re.search(r"eactaic\.org/[\w-]+-20\d\d/?$", u)))
        for i, ln in enumerate(lines[:-2]):
            start, end = days(lines[i + 2]) if ln == "Upcoming" else (None, None)
            if not start:
                continue
            title, course = lines[i + 1], "course" in lines[i + 1].lower()
            page = next((u for u in pages if start[:4] in u and ("course" in u) == course), "")
            if page:
                out.append({"title": f"EACTAIC {title}" if course else f"{title} {start[:4]}", "booking_url": page, "start_date": start, "end_date": end})
            else:
                self.unread.append(f"{title}: no page of its own")
        return out or None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines, start = page_lines(html), date.fromisoformat(shell["start_date"])
        out.update(organiser_name=self.ORGANISER, organiser_url=url)
        at = next((i for i, ln in enumerate(lines) if ln == "Location"), 0)
        town = re.fullmatch(r"([A-Z][\w ]+), ([A-Z][\w ]+)", lines[at + 1]) if at else None
        if town:
            place(out, re.sub(r" - University Medical Center$", " \u2013 University Medical Center", lines[at + 2]) if "Charit\u00e9" in lines[at + 2] else "", town[1], town[2])
        if "course" in shell["title"].lower():
            part = between(lines, r"^Category \(VAT \d+% Included\)$", r"^Registration fee includes")
            heads = [heading(f"{part[i]} until {part[i + 1].split(' - ')[-1]}", start) for i in (0, 2)] if len(part) > 4 else []
            return whole(grid(blocks([ln for ln in part[4:] if ln != "COMBINED FEES"], 2), heads), url)
        part = between(lines, r"^Category$", r"^\* For members")
        heads = [heading(" ".join(re.sub(r"^.* - (?=\d)", "until ", x) for x in part[i:i + 2]), start) for i in (0, 2, 4)]
        out_, kind = [], ""
        for names, prices in blocks(part[6:], 3):
            kind = names[0] if len(names) > 1 else kind
            out_ += grid([([kind, names[-1]], prices)], heads)
        return whole(out_, url)


def sectioned(rows: List[Tuple[List[str], List[float]]]) -> List[Tuple[List[str], List[float]]]:
    """A heading over several tickets ("Full conference", then "Regular fee", "Student fee") put before each of them."""
    out, head = [], ""
    for names, prices in rows:
        head = names[0] if len(names) > 1 else head
        out.append(([head, names[-1]] if head else [names[-1]], prices))
    return out


class ECASExtractor(SiteReader):
    """The fees stand on the congress office's booking form. It does not say how much VAT comes on top."""
    SOCIETY, SPECIALTY, ORGANISER = "ECAS", "Cardiology", "European Cardiac Arrhythmia Society"
    LISTING_URL = "https://ecas-heartrhythm.org/annual-congress/"
    TITLE, VENUE = "ECAS Annual Congress {year}", LISTING_URL
    DAYS = re.compile(r"Annual Congress \u2013 (?P<year>20\d\d) \| Rome, Italy\n(?P<when>[A-Z]\w+ \d+ ?- ?\d+, 20\d\d)")
    CITY, COUNTRY, HALL, ADDRESS = "Rome", "Italy", "A. Roma Lifestyle Hotel", "Via Giorgio Zoega 59, Rome"

    @property
    def FEES(self) -> str:                                                                     # noqa: N802
        return f"https://acx.events/ecas{self._year}"
    _year = ""

    def congress(self, shell: Dict[str, Any], html: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        self._year = shell["start_date"][:4]
        return super().congress(shell, html, out)

    def words(self, lines: List[str]) -> str:
        return next((ln for ln in lines if ln.startswith("Once again this year, the conference program")), "")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        part = [re.sub(r" \(VAT not included\)$|\*+$", "", ln) for ln in between(page_lines(html), r"^REGISTRATION FEES$", r"^\*\*free only")]
        first = re.fullmatch(r"before (\w+) (\d+)\w\w, (20\d\d)", part[0]) if part else None
        if not first:
            return []
        last = date.fromordinal(days(f"{first[2]} {first[1]} {first[3]}")[0] and date.fromisoformat(days(f"{first[2]} {first[1]} {first[3]}")[0]).toordinal() - 1)
        heads = [("Early", True, last.isoformat()), ("Late", False, None)]
        rows = blocks([re.sub(r" \u2013 Justification required$", "", ln) for ln in part[2:] if not ln.startswith("*Only under")], 2)
        got = grid([([n[-1].capitalize().replace("ecas", "ECAS").replace("Ecas", "ECAS")], p) for n, p in rows if n[-1] not in ("FACULTY MEMBERS",)], heads)
        return [dict(t, tier_label=t["tier_label"] + " \u00b7 excl. VAT") if t["price_gbp"] else t for t in got]


class EDAExtractor(SiteReader):
    SOCIETY, SPECIALTY, ORGANISER = "EDA", "Geriatrics", "European Delirium Association"
    LISTING_URL = "https://edaconference2027.be/"
    TITLE, FEES, VENUE = "European Delirium Association Conference {year}", LISTING_URL + "registration/", LISTING_URL + "venue/"
    DAYS = re.compile(r"\n(?P<when>\d+ ?- ?\d+ \w+ 20\d\d)\nConference dates\n")
    CITY, COUNTRY, HALL, ADDRESS = "Leuven", "Belgium", "Campus Gasthuisberg", "Herestraat 49, 3001 Leuven"
    KNOWN = re.compile(r"(?i)dinner")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        part = between(page_lines(html), r"^Conference rates$", r"^Fee info:$")
        heads = [heading(" ".join(part[i:i + 2]).replace("(", ""), start) for i in (0, 2)]
        return grid(sectioned(blocks(part[4:], 2)), heads)


class IALMExtractor(SiteReader):
    """Prices are printed without the VAT that is added to all of them."""
    SOCIETY, SPECIALTY, ORGANISER = "IALM", "Pathology", "International Academy of Legal Medicine"
    LISTING_URL = "https://ialm2027.org/"
    TITLE, FEES, VENUE = "Congress of the International Academy of Legal Medicine {year}", LISTING_URL + "registration/", LISTING_URL
    DAYS = re.compile(r"\nFrom (?P<when>\d+ ?- ?\d+ \w+ 20\d\d), experts")
    CITY, COUNTRY, HALL = "The Hague", "Netherlands", "World Forum"
    KNOWN = re.compile(r"(?i)dinner ticket")

    def words(self, lines: List[str]) -> str:
        return next((ln for ln in lines if ln.startswith("The 2027 IALM will offer")), "")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        lines = page_lines(html)
        vat = re.search(r"All registration fees are subject to (\d+)% VAT", " ".join(lines))
        part = between(lines, r"^Registration type$", r"^Dinner ticket$")
        at = next((i for i, ln in enumerate(part) if ln == "IALM Member"), 0)
        early = re.search(r"Early bird registration Deadline: (\d+ \w+ 20\d\d)", " ".join(part[:at]))
        if not vat or not early or [ln for ln in part[:at] if len(ln) < 7] != ["Early", "Late", "Onsite"]:
            return []
        add = 1 + int(vat[1]) / 100
        got = grid(blocks(part[at:], 3), [("Early bird", True, days(early[1])[0]), ("Late", False, None), ("Onsite", False, None)])
        return [dict(t, tier_label=f"{t['tier_label']} \u00b7 incl. {vat[1]}% VAT", price_gbp=round(t["price_gbp"] * add, 2)) for t in got]


class ESSRExtractor(SiteReader):
    """Thursday is for workshops, each with a ticket of its own; the prices kept are those of the congress."""
    SOCIETY, SPECIALTY, ORGANISER = "ESSR", "Radiology", "European Society of Musculoskeletal Radiology"
    LISTING_URL = "https://www.bergen2027.essr.org/"
    TITLE, FEES, VENUE = "ESSR Annual Meeting {year}", LISTING_URL + "registration", LISTING_URL
    DAYS = re.compile(r"Annual Meeting in Bergen, Norway, from (?P<when>\w+ \d+ ?- ?\d+, 20\d\d)")
    CITY, COUNTRY, HALL = "Bergen", "Norway", "Grieghallen"
    KNOWN = re.compile(r"(?i)gala dinner|workshop|pre-?course")

    def hall(self, lines: List[str]) -> Tuple[str, str]:
        return ("Grieghallen", "") if any("congress centre \u201cGrieghallen\u201d" in ln for ln in lines) else ("", "")

    def words(self, lines: List[str]) -> str:
        return next((ln for ln in lines if ln.startswith("The theme of the educational programme")), "")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        out, head = [], None
        part = between(page_lines(html), r"^Congress Registration Fees$", r"^Registration will open soon$|^HOTEL")
        for ln in part:
            when = re.match(r"(Early Bird|Regular) Registration \((?:incl )?(\w+ \d+)", ln)
            row = re.match(r"(.+?) (?:\(.*?\) )?\u2026\.{0,3}\.* EUR ([\d.]+),", ln)
            if when:
                early = when[1] == "Early Bird"
                head = (when[1], early, days(f"{when[2]} {start.year}")[0] if early else None)
            elif row and head and "dinner" not in row[1].lower():
                out.append(tier([row[1], head[0]], amount(row[2], "EUR") or float(row[2]), "EUR", head[1], head[2]))
        return out if len(out) % 2 == 0 and len(out) // 2 == len({t["tier_label"].rsplit(" \u00b7 ", 1)[0] for t in out}) else []


class ESAExtractor(SiteReader):
    """The address carries the town and the year. Honorary and senior members are tickets like the others; the gala dinner is an extra."""
    SOCIETY, SPECIALTY, ORGANISER = "ESA Surgical", "General Surgery", "European Surgical Association"
    LISTING_URL = "https://alicante2027.europeansurgicalassociation.org/"
    TITLE, FEES, VENUE = "European Surgical Association Annual Meeting {year}", LISTING_URL + "register/", LISTING_URL
    DAYS = re.compile(r"Alicante \u00b7 (?P<when>\d+ ?\u2013 ?\d+ \w+ 20\d\d)")
    CITY, COUNTRY, HALL, ADDRESS = "Alicante", "Spain", "ADDA, Auditorio de la Diputaci\u00f3n de Alicante", "Paseo de Campoamor, Alicante"
    KNOWN = re.compile(r"(?i)gala dinner|abstract booklet|^EUR (?:150|181)")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        lines, out = page_lines(html), []
        for name, first, early in (("Early bird", r"^Early-bird fee until ", True), ("Regular", r"^Regular fee until ", False), ("Late / onsite", r"^Late / onsite fee as of ", False)):
            said = next((ln for ln in lines if re.match(first, ln)), "")
            part = between(lines, first, r"^(?:Regular fee until|Late / onsite fee as of|Printed abstract booklet)")
            rows = blocks(part[3:], 2) if part[:1] == ["Category"] and "incl. VAT (21%)" in part[2] else []
            if not rows:
                return []
            last = days(said.split("until ")[-1])[0] if early else None
            out += [tier([n[-1], name, "incl. 21% VAT" if p[1] else ""], p[1], "EUR", early, last) for n, p in rows if "Dinner" not in n[-1]]
        return out


class EAMSExtractor(SiteReader):
    """The congress site is used every year. The booking page shows today's price, the regular one and the last early day."""
    SOCIETY, SPECIALTY, ORGANISER = "EAMS", "Anaesthetics", "European Airway Management Society"
    LISTING_URL = "https://eac.eamshq.net/"
    TITLE, FEES, VENUE = "European Airway Management Congress {year}", LISTING_URL + "register", LISTING_URL + "venue"
    DAYS = re.compile(r"\n(?P<when>\d+ ?\u2013 ?\d+ \w+ 20\d\d) Berlin, Germany\n")
    CITY, COUNTRY, HALL, ADDRESS = "Berlin", "Germany", "DRK Kliniken Berlin Westend", "Spandauer Damm 130 14050 Berlin"
    KNOWN_EVENTS = re.compile(r"(?i)workshops & pre-congress")
    KNOWN = re.compile(r"^(?:Net|VAT 19 %) ")                                                     # the sample booking under the prices

    def words(self, lines: List[str]) -> str:
        return next((ln for ln in lines if re.match(r"From \d+ to \d+ \w+ 20\d\d, ", ln)), "")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        out, lines = [], page_lines(html)
        vat = re.search(r"All prices include (\d+) % German VAT", " ".join(lines))
        tail = f"incl. {vat[1]}% VAT" if vat else ""
        for name, cost, until in zip(lines, lines[1:], lines[2:]):
            m = re.fullmatch(r"(\u20ac[\d.,]+)(?: Regular: (\u20ac[\d.,]+))?", cost)
            if m and m[2] and until.startswith("Early bird until "):
                out += [tier([name, "Early bird", tail], amount(m[1], "EUR"), "EUR", True, until[17:]), tier([name, "Regular", tail], amount(m[2], "EUR"), "EUR")]
            elif m and not m[2]:
                out.append(tier([name, tail], amount(m[1], "EUR"), "EUR"))
        return out


class EACPTExtractor(SiteReader):
    """The congress site names place and month; the society's own page has the days."""
    SOCIETY, SPECIALTY, ORGANISER = "EACPT", "Clinical Pharmacology", "European Association for Clinical Pharmacology and Therapeutics"
    LISTING_URL = "https://eacpt.org/category/meetings/upcoming-meetings/"
    TITLE, VENUE = "EACPT Congress {year}", "https://eacpt2027.org/"
    DAYS = re.compile(r"city of Lille from (?P<when>\d+ ?\u2013 ?\d+ \w+ 20\d\d)")
    CITY, COUNTRY, HALL, ADDRESS = "Lille", "France", "Lille Grand Palais", "1 Bd des Cit\u00e9s Unies, 59777 Lille"
    KNOWN_EVENTS = re.compile(r"(?i)EACPT ?202[0-6]")
    OLDER_PAGES = re.compile(r"eacpt\.org/page/")

    def congress(self, shell: Dict[str, Any], html: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        fees = super().congress(shell, html, out)
        if out.get("venue_name"):
            out["organiser_url"] = self.VENUE
        return fees


class EHMSGExtractor(SiteReader):
    SOCIETY, SPECIALTY, ORGANISER = "EHMSG", "Gastroenterology", "European Helicobacter and Microbiota Study Group"
    LISTING_URL = "https://www.workshop.ehmsg.org/"
    TITLE = "International Workshop of the European Helicobacter and Microbiota Study Group {year}"
    VENUE = LISTING_URL + "venue"
    DAYS = re.compile(r"\n(?P<when>\w+ \d+ ?- ?\d+, 20\d\d)\nAthens, Greece\n")
    CITY, COUNTRY, HALL, ADDRESS = "Athens", "Greece", "Eugenides Foundation", "387 Syngrou Avenue, 175 64 Palaio Faliro"

    def words(self, lines: List[str]) -> str:
        return next((ln for ln in lines if ln.startswith("The EHMSG Workshop brings together")), "")


class ESNMExtractor(SiteReader):
    SOCIETY, SPECIALTY, ORGANISER = "ESNM", "Gastroenterology", "European Society of Neurogastroenterology and Motility"
    LISTING_URL = "https://neurogastro2027.org/"
    TITLE, VENUE = "NeuroGASTRO {year}", LISTING_URL + "the-venues/"
    DAYS = re.compile(r"taking place at Campus Gasthuisberg from (?P<when>\d+ ?\u2013 ?\d+ \w+ 20\d\d)")
    CITY, COUNTRY, HALL, ADDRESS = "Leuven", "Belgium", "Campus Gasthuisberg", "Herestraat 49, 3000 Leuven"

    def words(self, lines: List[str]) -> str:
        return next((ln for ln in lines if ln.startswith("The scientific programme will feature")), "")


class ESCEOExtractor(SiteReader):
    SOCIETY, SPECIALTY = "ESCEO", "Rheumatology"
    ORGANISER = "European Society for Clinical and Economic Aspects of Osteoporosis, Osteoarthritis and Musculoskeletal Diseases"
    LISTING_URL = "https://wco-iof-esceo.org/"
    TITLE = "World Congress on Osteoporosis, Osteoarthritis and Musculoskeletal Diseases (WCO-IOF-ESCEO) {year}"
    FEES, VENUE = LISTING_URL + "register", LISTING_URL
    DAYS = re.compile(r"will be held in the beautiful city of Vienna, Austria, from (?P<when>\w+ \d+ ?- ?\d+, 20\d\d)")
    CITY, COUNTRY, HALL = "Vienna", "Austria", "VIECON Center"

    def words(self, lines: List[str]) -> str:
        return next((ln for ln in lines if ln.startswith("We look forward to welcoming you to Vienna")), "")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        """Under each ticket's name three headings, each with its price below. The journalists' free badge is not a ticket."""
        lines = page_lines(html)
        part = between(lines, r"^From April 4 th , 2027 and On site$", r"^All registration fees include Tax")
        vat = next((m[1] for ln in lines for m in [re.search(r"include Tax for all categories \((\d+)% VAT\)", ln)] if m), "")
        out: List[Dict[str, Any]] = []
        for at in range(0, len(part), 7):
            name, *cells = part[at:at + 7]
            said = [ln.split(" ")[0] for ln in cells[::2]]
            prices = [0.0 if c == "FREE" else amount(c, "EUR") for c in cells[1::2]]
            if said != ["Early", "Pre-Registration", "From"] or None in prices:
                return []
            if name.startswith("PRESS"):
                continue
            early = re.search(r"Until (.+?)\)", cells[0])
            name = re.sub(r"\*+", "", name)
            name = {"REGULAR REGISTRATION": "Regular", "STUDENT": "Student", "PRECCO MEMBERS": "PRECCO members"}.get(name, name.replace("ONE-DAY REGISTRATION", "One day").replace("COMMITTEE OF CORPORATE ADVISORS", "Committee of Corporate Advisors")
                    .replace("COMMITTEE OF SCIENTIFIC ADVISORS", "Committee of Scientific Advisors").replace("SCIENTIFIC ADVISORY BOARD", "Scientific Advisory Board").replace("NON-PRECCO MEMBERS", "non-PRECCO members")
                    .replace("PRECCO MEMBERS", "PRECCO members").replace("NO ABSTRACT SUBMITTED", "no abstract submitted").replace("WITH ABSTRACT SUBMITTED", "with abstract submitted").replace("CNS MEMBER", "CNS member"))
            heads = [("Early", True, days(re.sub(r"(?<=\d) (?=th|st|nd|rd)| (?=,)", "", early[1]))[0]), ("Pre-registration", False, None), ("From 4 April and onsite", False, None)]
            out += [dict(t, tier_label=f"{t['tier_label']} \u00b7 incl. {vat}% VAT") if vat and t["price_gbp"] else t for t in grid([([name], prices)], heads)]
        return out


class EBJISExtractor(SocietyReader):
    """A list of days, names and towns, mostly of other bodies. Kept: the society's own meetings and what is held in the UK."""
    SOCIETY, SPECIALTY, CURRENCY = "EBJIS", "Orthopaedics", "EUR"
    ORGANISER = "European Bone & Joint Infection Society"
    LISTING_URL = "https://ebjis.org/event-calendar/"
    OWN = re.compile(r"The (\d+\w\w) Annual Meeting of the European Bone (?:&|and) Joint Infection Society")
    KNOWN = re.compile(r"^Price: EUR")                                                            # social evening
    KNOWN_EVENTS = re.compile(r"(?i)infection academy|WCO-IOF|wrocl|FIS international|oxford bone infection")                 # Oxford comes from the BIA

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        rows = [(lines[i][1:].strip(), lines[i + 1], lines[i + 2]) for i in range(len(lines) - 2) if lines[i].startswith("\U0001f552")]
        for when, name, at in rows:
            start, end = days(when)
            own, uk = self.OWN.search(name), at.endswith((", UK", ", United Kingdom"))
            if not start:
                self.unread.append(f"{name}: day not read")
            elif not (own or uk) or (uk and re.search(r"FIS |Oxford Bone Infection", name)):
                self.left_out.append((start, end or start))
            else:
                title = f"EBJIS Annual Meeting {start[:4]}" if own else re.sub(r"^The ", "", name)
                site = f"https://ebjis.org/ebjis{start[:4]}/" if own and f"/ebjis{start[:4]}" in html else ""
                out.append({"title": title if start[:4] in title else f"{title} ({start[:4]})", "booking_url": site or self.LISTING_URL, "source_url": site or f"{self.LISTING_URL}#{mark(title, start)}",
                            "start_date": start, "end_date": end, "town": at.split(", ")[0], "country": "United Kingdom" if uk else at.split(", ")[-1], "own": bool(own), "site": site})
        return out if rows else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        hall = address = ""
        self.ABOUT_ON_PAGE = bool(shell["site"])                                                # the list itself describes no event
        if shell["site"]:
            part = between(page_lines(self.get(shell["site"] + "general-information/")), r"^Venue$", r"^Getting from|^Directions")
            if len(part) >= 3 and re.match(r"\d{4} ", part[2]):
                hall, address = part[0], ", ".join(part[1:3])
        place(out, hall, shell["town"], shell["country"])
        out["venue_address"] = address
        if shell["own"]:
            out.update(organiser_name=self.ORGANISER, organiser_url=shell["site"] or self.LISTING_URL)
        return None
