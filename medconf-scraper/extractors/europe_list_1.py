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
