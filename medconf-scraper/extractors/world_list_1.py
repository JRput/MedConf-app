"""Masterlist v2, fourth round: international societies of priority 2. Most keep one yearly meeting: when and where it is stands on one
page, the prices in a table on another. `rates` reads the usual table of these sites, all of it or nothing."""
import re
from collections import Counter
from datetime import date, timedelta
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

from . import event_site
from .europe_congresses import amount
from .europe_list_1 import SiteReader
from .event_site import FeeRead, page_lines, plain, tier
from .main_list_1 import links
from .main_list_3 import days
from .society_reader import SocietyReader, in_reach, tables, whole
from .world_societies import DrawnReader, mark, place

_MONTH = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.?"
_US_DAY = re.compile(rf"\b(\d\d?)/(\d\d?)/(20\d\d|\d\d)\b|\b({_MONTH}) (\d\d?)(?:st|nd|rd|th)?\b(?:,? (20\d\d))?|\b(\d\d?)(?:st|nd|rd|th)? ({_MONTH})(?:,? (20\d\d))?")
_ON = re.compile(rf"(?i)\s*(?:[(|:,]|\b(?:ends?|until|thru|through|on or before|on or after|before|by|after|begins?|starts?|starting|from|closes|open)\b|\b{_MONTH}\s*\d|\d).*$")
MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}


def us_days(text: str, start: date) -> List[date]:
    """Every day named, month first as in America ("11/16/26 \u2013 1/5/27", "December 17, 2026"); without a year, the last one before the meeting."""
    out = []
    text = re.sub(rf"\b(\d\d?)({_MONTH})(20\d\d)\b", r"\1 \2 \3", text)                                     # "5Feb2027"
    text = re.sub(r"(?<![\d/])(\d\d?)/(\d\d?)(?![\d/])", lambda m: f"{date(2000, int(m[1]), 1):%B} {m[2]}" if 0 < int(m[1]) < 13 else m[0], text)      # "thru 2/19"
    for m in _US_DAY.finditer(text):
        try:
            if m[1]:
                out.append(date(2000 + int(m[3]) % 100, int(m[1]), int(m[2])))
                continue
            month, day, year = MONTHS[(m[4] or m[8])[:3].lower()], int(m[5] or m[7]), m[6] or m[9]
            got = date(int(year) if year else start.year, month, day)
            out.append(got if year or got <= start else date(start.year - 1, month, day))
        except ValueError:
            continue
    return out


Column = Tuple[str, bool, Optional[str]]


def column(text: str, start: date, last: bool, alone: bool = False) -> Column:
    """A price column: its name, whether it is a cheaper time that ends, and the day it ends."""
    text = re.sub(r"[*\u2020\u2021]+", "", text).strip()
    text = re.sub(r"(?i)\bon/before\b", "On or before", text)
    text = re.sub(r"(?i)^register (?=on |before|from|until|\d)", "", text)
    name = re.sub(r"(?i)\s*\b(?:registration|prices?|pricing|rates?|fees?|deadline|(?:for )?all registrants)\b\.?", "", _ON.sub("", text)).strip(" -\u2013:*") or text[:1].upper() + text[1:]
    name = re.sub(r"(?i)\s+register$", "", name)
    name = name.title() if name.isupper() and len(name) > 4 else name
    told = us_days(text, start)
    if told and re.search(r"(?i)(?<!or )\bbefore\b", text):
        told[-1] -= timedelta(days=1)
    opens = bool(re.search(r"(?i)\b(?:after|begins?|starting|starts?|from)\b", text)) and len(told) < 2 or re.search(r"\d ?\+|[-\u2013] ?$", text)
    ends = told[-1] if told and not opens else None
    early = bool(re.search(r"(?i)\b(?:early|advanced?|super)\b", text)) or bool(ends and not last and not re.search(r"(?i)regular|standard|full|late|on.?site|final", name))
    if alone:
        name = "" if re.fullmatch(r"(?i)(?:final|amount|cost|price|fee|rate|total|registration)?", name) else name
    return name, early, ends.isoformat() if early and ends and ends < start else None


NONE = re.compile(r"(?i)^(?:n/?a|not available|[-\u2013\u2014\u2022]*|closed|x|sold out|tbd|tba|not applicable|expired|not offered)$")


def rates(table: str, start: date, currency: str = "USD", group: str = "", skip: Optional[re.Pattern] = None,
          who: Callable[[str], str] = event_site.label, heads: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """Tickets of a table whose first column names them and whose other columns are booking periods (or kinds of ticket). Rows that run
    across the whole table name a group; columns without any price (credits, notes) are left aside. One cell with an unknown
    text makes the whole table unread. `skip`: rows that are no ticket to this meeting."""
    def price(c: str) -> Optional[float]:
        c = re.sub(r"(?i)^[a-z /-]*\b(?:rate|price|fee):\s*", "", plain(c))
        return amount(re.sub(r"(?i)\b(?:US|CA|AU|NZ|CDN|USD|CAD|AUD)(?=\s*\$)|(?<=\d)\s*(?:USD|CAD|AUD)\b|\+ ?(?:GST|HST|tax)\b.*$", "", c).strip(), currency)

    def band(r: List[str]) -> bool:
        said = {plain(c) for c in r if plain(c)}
        return len(said) == 1 and sum(bool(plain(c)) for c in r) in (1, len(r), len(r) - 1, len(r) - 2, len(r) - 3) and price(next(iter(said))) is None
    rows = [r for r in event_site._grid(table) if any(plain(c) for c in r)]
    priced = [r for r in rows if len(r) > 1 and any(price(c) is not None for c in r[1:])]
    if not priced:
        return []
    width = len(priced[0])
    cols = [j for j in range(1, width) if any(len(r) == width and price(r[j]) is not None for r in priced)]
    over = [r for r in rows[:rows.index(priced[0])] if len(r) == width and not band(r)]
    rows = rows[rows.index(over[-1]):] if over else rows                    # what runs across above the headings is the table's title
    text = heads or [" ".join(dict.fromkeys(plain(r[j]) for r in over if plain(r[j]))) for j in cols]
    named = [column(t, start, k == len(cols) - 1, len(cols) == 1) for k, t in enumerate(text)]
    if len(named) != len(cols) or len({n[0].lower() for n in named}) != len(named):
        return []
    out: List[Dict[str, Any]] = []
    outer, above = group, False                                             # "AM-Only Paid" straight above "Member": a group within a group
    for i, r in enumerate(rows):
        if band(r):
            said = re.sub(r"(?i)\s*\b(?:rates?|prices?|pricing|fees?|registration|paid|categor(?:y|ies))\b", "", next(plain(c) for c in r if plain(c))).strip(" :*-\u2013")
            if not above and i + 1 < len(rows) and band(rows[i + 1]):
                outer, group, above = said, "", True
            else:
                group, above = re.sub(r"\b(?:NON-)?MEMBERS?\b", lambda m: m[0].capitalize(), said) or group, False
            continue
        if r in over or skip and skip.search(" ".join(map(plain, r[:cols[0]]))):
            continue
        name = " \u00b7 ".join(dict.fromkeys(n for n in map(who, r[:cols[0]]) if n)) if len(r) == width else ""
        if not name:
            return []
        for j, (when, early, last) in zip(cols, named):
            cost = price(r[j])
            if cost is None:
                if NONE.match(plain(r[j]).strip(" *")):
                    continue
                return []
            out.append(tier([outer if outer != group else "", group if group.lower() not in name.lower() else "", name, when], cost, currency, early, last))
    return out


def rows_of(text: str, row: re.Pattern, periods: Sequence[Tuple[str, str]], start: date, currency: str = "USD",
            who: Optional[Callable[[str], str]] = None) -> List[Dict[str, Any]]:
    """Tickets laid out as lines instead of a table. `row`: groups "who" (and "group"), then "a", "b", ... for the prices, one for each
    of `periods` = (its name, how to find its last day on the page: a pattern with one group, or ""). `who`: how its name is written."""
    heads = []
    for k, (name, until) in enumerate(periods):
        m = re.search(until, text, re.M) if until else None
        last = (us_days(m[1], start) or [None])[-1] if m else None
        if until and not last:
            return []
        heads.append((name, bool(until) and k < len(periods) - 1 and not re.search(r"(?i)regular|standard", name), last.isoformat() if last and last < start else None))
    out, group = [], ""
    for m in row.finditer(text):
        g = m.groupdict()
        group = (g.get("group") or "").strip() or group
        for k, (name, early, last) in zip("abcde", heads):
            if g.get(k) is not None:
                said = re.sub(r"(?i)^free$", "0", g[k].strip())
                cost = amount(f"{currency} {said}" if re.fullmatch(r"\d[\d,]*(?:\.\d\d)?", said) else said, currency)
                if cost is None:
                    return []
                out.append(tier([group, (who or str)(g["who"].strip(" *\u2020:-\u2013")), name], cost, currency, early, last if early else None))
    return out


def short(cell: str) -> str:
    """The ticket's name where the cell goes on to say who may buy it: what is set in bold, or stands before the first break."""
    m = re.search(r"(?is)<(strong|b)\b[^>]*>(.*?)</\1>", cell)
    name = plain(m[2]) if m and plain(m[2]) else plain(re.split(r"(?i)<br\s*/?>|</p>|</div>", cell)[0])
    return name.strip(" *\u2020:")


def first_line(cell: str) -> str:
    """"Member Categories / Includes Trainee Affiliate, ...": the part before the explanation."""
    return re.split(r"\s+(?:Includes?\b|Only\b|\()", plain(cell))[0].strip(" *:")


def prices(html: str, start: date, currency: str, names: Sequence[Optional[str]] = ("",), skip: Optional[re.Pattern] = None, who: Callable[[str], str] = event_site.label,
           rows: Optional[re.Pattern] = None, periods: Sequence[Tuple[str, str]] = (), upto: str = "") -> List[Dict[str, Any]]:
    """The tickets of a page: laid out as lines (`rows`, see rows_of) or in tables. `names`: a heading for each table with prices, in their
    order; None = not a ticket table. `upto`: where the tickets end and extras begin, inside a table."""
    if rows:
        return rows_of("\n".join(page_lines(html)), rows, periods or (("", ""),), start, currency, who if who is not event_site.label else None)
    priced = [t for t in tables(html) if re.search(r"[$\u20ac\u00a3\u00a5]\s?\d|\b(?:USD|CAD|AUD|NZD|EUR|SGD|JPY|CHF)\b", plain(t))]
    out: List[Dict[str, Any]] = []
    for name, t in zip(names, priced):
        if name is None:
            continue
        if upto and upto in t:
            t = t[:t.rfind("<tr", 0, t.index(upto))]
        got = rates(t, start, currency, name, skip, who)
        if not got:
            return []
        out += got
    return out if len(priced) >= len(names) else []


class Also(NamedTuple):
    """One more event of the same society, on a page of its own. `find`: where its days stand there (group "when")."""
    url: str
    find: str
    title: str                                                           # "{year}" is filled in
    city: str = ""
    hall: str = ""
    country: str = "United States"
    kind: str = "conference"
    form: str = "in_person"
    about: str = ""                                                      # how the sentence that describes it begins


class Meeting(SiteReader):
    """One yearly meeting of a society outside Europe; `DAYS`, `CITY` and the rest as in SiteReader. `TABLES`: the headings over its price tables,
    in their order, or "" where the one table needs none. `ABOUT`: how the sentence that describes it begins."""
    CURRENCY = "USD"
    COUNTRY = "United States"
    TABLES: Tuple[str, ...] = ("",)
    SKIP: Optional[re.Pattern] = None
    ABOUT = ""
    ABOUT_AT = ""                                                        # the page that sentence is on, when not the first
    ROWS: Optional[re.Pattern] = None                                    # prices laid out as lines: see rows_of
    PERIODS: Tuple[Tuple[str, str], ...] = ()
    UPTO = ""
    LATER: Optional[re.Pattern] = None                                   # its later meetings: groups "when", "city" and, where given, "hall" and "land"
    LATER_AT = ""                                                        # the page they are on, when not the first
    ALSO: Tuple[Also, ...] = ()
    who = staticmethod(event_site.label)

    def more_events(self, html: str, today: date) -> List[Dict[str, Any]]:
        out = []
        at = self.LATER_AT or self.LISTING_URL
        for m in self.LATER.finditer("\n".join(page_lines(self.get(at) if self.LATER_AT else html))) if self.LATER else ():
            start, end = days(m["when"])
            if start and in_reach(start, today) and not (self.LATER_AT and start[:4] == str(today.year)):       # this year's is the meeting itself
                out.append({"title": self.TITLE.format(year=start[:4]), "booking_url": at, "source_url": f"{at}#{start[:4]}", "start_date": start, "end_date": end,
                            "city": m["city"].strip(), "country": m.groupdict().get("land") or self.COUNTRY, "hall": (m.groupdict().get("hall") or "").strip()})
        for k, a in enumerate(self.ALSO):
            m = re.search(a.find, "\n".join(page_lines(self.get(a.url))), re.M)
            start, end = days(m["when"]) if m else (None, None)
            if not start:
                self.unread.append(f"no day read for {a.title} ({a.url})")
            elif start >= today.isoformat() and in_reach(start, today):
                out.append({"title": a.title.format(year=start[:4]), "booking_url": a.url, "source_url": a.url if [b.url for b in self.ALSO].count(a.url) == 1 else f"{a.url}#{start}", "start_date": start, "end_date": end,
                            "city": a.city, "country": a.country, "hall": a.hall, "also": k})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        self.KNOWN = type(self).KNOWN
        return super().read(shell, html, url, out)

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, shell.get("hall") or "", shell.get("city") or "", shell.get("country") or "")
        self.ABOUT_ON_PAGE = False
        if shell.get("also") is None:
            self.KNOWN = re.compile(r".")                                # the page a later meeting is named on speaks of this year's prices and abstracts
            return None
        a = self.ALSO[shell["also"]]
        page = self.get(a.url)
        out.update(event_type=a.kind, event_format=a.form, organiser_url=a.url, description=next((ln for ln in page_lines(page) if a.about and ln.startswith(a.about)), ""))
        return self.also_fees(a, page, date.fromisoformat(shell["start_date"]))

    def also_fees(self, a: Also, page: str, start: date) -> Optional[FeeRead]:
        return None

    def words(self, lines: List[str]) -> str:
        self.ABOUT_ON_PAGE = False
        lines = page_lines(self.get(self.ABOUT_AT)) if self.ABOUT_AT else lines
        return next((ln for ln in lines if self.ABOUT and ln.startswith(self.ABOUT)), "")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        return prices(html, start, self.CURRENCY, self.TABLES, self.SKIP, self.who, self.ROWS, self.PERIODS, self.UPTO)


def edition(page: str) -> int:
    """The year a page is about: of this year and the later ones, the one it names most often."""
    said = Counter(y for y in re.findall(r"\b20\d\d\b", plain(page)) if int(y) >= date.today().year)
    return int(said.most_common(1)[0][0]) if said else 0


class Page(NamedTuple):
    """The page of one event of a society that has several. `at`: its address; `says`: what must stand there before anything is taken from
    it, else the page belongs to the year it names most often (next year's edition may use the same address); `about`: how the sentence that describes the event begins; the rest as in Meeting."""
    at: str = ""
    says: str = ""
    about: str = ""
    fees: str = ""
    tables: Optional[Tuple[Optional[str], ...]] = None
    rows: Optional[re.Pattern] = None
    periods: Tuple[Tuple[str, str], ...] = ()
    skip: Optional[re.Pattern] = None
    upto: str = ""
    hall: str = ""
    address: str = ""
    city: str = ""
    country: str = ""
    form: str = ""                                                       # "online" or "hybrid", where the page says so
    who: Callable[[str], str] = event_site.label
    currency: str = ""


class Listed(SocietyReader):
    """A society whose own list gives each event's name, days and place: `ROW`, with the groups "title", "when" and, where given, "hall",
    "city", "country". `OWN`: names of its own events where the list holds others' too. `PAGES`: what more the page of an event tells."""
    CURRENCY = "USD"
    COUNTRY = ""
    ROW: re.Pattern
    OWN: Optional[re.Pattern] = None
    PAGES: Dict[str, Page] = {}
    ONLINE = re.compile(r"(?i)^(?:online|virtual|webinar|zoom)\b")
    LANDS = {"USA": "United States", "US": "United States", "U.S.A.": "United States", "UK": "United Kingdom", "UAE": "United Arab Emirates", "The Netherlands": "Netherlands", "Korea": "South Korea"}

    def title(self, m: "re.Match[str]", start: str) -> str:
        return m["title"].strip()

    def day(self, m: "re.Match[str]") -> str:
        return m["when"]

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, seen = [], 0
        for m in self.ROW.finditer("\n".join(page_lines(html))):
            start, end = days(self.day(m))
            if not start:
                self.unread.append(f"no day read for {m['title'][:60]}: {m['when'][:40]}")
                continue
            seen += 1
            title, g = self.title(m, start), {k: (v or "").strip(" ,") for k, v in m.groupdict().items()}
            if self.OWN and not self.OWN.search(m["title"] if "title" in m.groupdict() else title):
                self.left_out.append((start, end or start))
                continue
            if not in_reach(start, today) or not title:
                continue
            title = title if re.search(r"20\d\d|\b'\d\d\b", title) else f"{title} {start[:4]}"
            out.append({"title": title, "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{mark(title, start)}", "start_date": start, "end_date": end,
                        "hall": g.get("hall") or "", "city": g.get("city") or "", "country": g.get("country") or ""})
        return out if seen else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        start, self.ABOUT_ON_PAGE = date.fromisoformat(shell["start_date"]), False
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        spec = next((p for k, p in self.PAGES.items() if re.search(k, shell["title"])), Page())
        page = self.get(spec.at) if spec.at else ""
        if spec.at and not (spec.says.format(year=start.year) in plain(page) if spec.says else edition(page) == start.year):
            self._opened[spec.at] = ""                                      # the page is still, or already, about another edition
            spec, page = Page(), ""
        hall, city, land = shell["hall"] or spec.hall, shell["city"] or spec.city, shell["country"] or spec.country or self.COUNTRY
        if spec.form == "online" or self.ONLINE.search(hall or city or "in person"):
            out["event_format"] = "online"
        else:
            place(out, hall, city, self.LANDS.get(land, land))
            if spec.form:
                out["event_format"] = spec.form
            if spec.address and spec.address.split(",")[0].lower() in plain(page or html).lower():
                out["venue_address"] = spec.address
        if not page:
            return None
        out["organiser_url"] = spec.at
        out["description"] = next((ln for ln in page_lines(page) if spec.about and ln.startswith(spec.about)), "")
        if spec.fees:
            page, out["organiser_url"] = self.get(spec.fees), spec.fees
            if edition(page) != start.year:
                self._opened[spec.fees] = ""
                return None
        if spec.tables is None and spec.rows is None:
            return None
        return whole(prices(page, start, spec.currency or self.CURRENCY, spec.tables or ("",), spec.skip, spec.who, spec.rows, spec.periods, spec.upto), spec.fees or spec.at)


class NAEMSPExtractor(Meeting):
    """Each cell of its price table holds the member's and the non-member's price, in the first column also those for one and two days."""
    SOCIETY, SPECIALTY, ORGANISER = "NAEMSP", "Emergency Medicine", "National Association of EMS Physicians"
    KNOWN_EVENTS = re.compile(r"Annual Meeting Program|EMS on the Hill")
    LISTING_URL = "https://naemsp.org/2027-annual-meeting/"
    TITLE, FEES, VENUE = "NAEMSP Annual Meeting {year}", LISTING_URL, "https://web.cvent.com/event/dba7d375-5e46-49b1-bc17-6aedb52c897f/summary"
    CITY, HALL, ADDRESS = "Austin", "JW Marriott Austin", "110 East 2nd Street"

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        found = re.findall(r"^\w+day, (January \d+, 20\d\d)$", "\n".join(page_lines(self.get(self.LISTING_URL + "2027-annual-meeting-program/"))), re.M)
        return (days(found[0])[0], days(found[-1])[0], self.CITY, self.COUNTRY) if found else (None, None, "", "")

    def words(self, lines: List[str]) -> str:
        said = next((ln for ln in page_lines(self.get(self.VENUE)) if "Annual Meeting is a forum" in ln), "")
        return said[said.find("NAEMSP\u2019s Annual Meeting is a forum"):].replace("\u200e", "") if said else ""

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        rows = [r for t in tables(html) for r in event_site._grid(t)]
        heads = [column(plain(c), start, i == 2) for i, c in enumerate(rows[0][1:])] if rows else []
        out = []
        for r in rows[2:]:
            for cell, (when, early, last) in zip(r[1:], heads):
                got = re.findall(r"\$(\d+) \u2013 (Member|Non[-_]Member|Single Day \u2013 ALL|2-Day \u2013 ALL)", plain(cell))
                if len(got) != plain(cell).count("$") or not got:
                    return []
                for cost, kind in got:
                    alone = "ALL" in kind                         # "Single and 2-day rates stay the same throughout registration dates"
                    kind = {"Non_Member": "Non-Member"}.get(kind, kind.replace(" \u2013 ALL", ""))
                    out.append(tier([plain(r[0]), kind, "" if alone else when], float(cost), "USD", early and not alone, last))
        return out


class CrohnsColitisExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "Crohn's & Colitis", "Gastroenterology", "Crohn\u2019s & Colitis Foundation and American Gastroenterological Association"
    KNOWN = re.compile(r"^(?:US)?\$(?:680|720|110)(?:\.00)?\b")
    KNOWN_EVENTS = re.compile(r"Digital Conference|^Onsite")
    LISTING_URL = "https://crohnscolitiscongress.org/registration-rates-2/"
    TITLE, FEES, VENUE = "Crohn\u2019s & Colitis Congress {year}", LISTING_URL, LISTING_URL
    DAYS = re.compile(r"in-person attendance (?P<when>\w+ \d+\u2013\d+, 20\d\d), at the")
    CITY, HALL = "New Orleans", "Hyatt Regency New Orleans"
    SKIP = re.compile(r"^(?:Exhibitor Attendee|Spouse/Guest|HPEC/NSAC/REC)")
    who = staticmethod(short)

    def words(self, lines: List[str]) -> str:
        return next((ln for ln in page_lines(self.get("https://www.crohnscolitiscongress.org/")) if "has brought together the brightest minds" in ln), "")


class NANSExtractor(Meeting):
    """Five tables: the whole meeting, the Friday, the Saturday, and two courses before it, which are extras on top."""
    SOCIETY, SPECIALTY, ORGANISER = "NANS", "Pain Medicine", "North American Neuromodulation Society"
    KNOWN = re.compile(r"up to [\d.]+ CME")
    KNOWN_EVENTS = re.compile(r"Networking Meeting")
    LISTING_URL = "https://www.nans.org/overview/"
    TITLE, FEES, VENUE = "NANS Annual Meeting {year}", "https://www.nans.org/registration/", LISTING_URL
    DAYS = re.compile(r"(?P<when>\w+ \d+\u2013\d+, 20\d\d) \| Caesars Palace")
    CITY, HALL, ABOUT = "Las Vegas", "Caesars Palace", "Each year, the NANS Annual Meeting brings together"
    TABLES = ("Full conference", "Friday only", "Saturday only", None, None)
    SKIP = re.compile(r"^Guest")
    ALSO = (Also("https://www.nans.org/neural-interfaces/", r"^(?P<when>\w+ \d+\u2013\d+, 20\d\d)\nArlington, Virginia$", "Neural Interfaces {year}", "Arlington", about="Neural Interfaces is where clinicians"),)
    LATER = re.compile(r"NANS 20\d\d: (?P<when>\w+ \d+-\d+, 20\d\d), (?P<city>[A-Z][\w ]+)")
    OTHER_FEES = re.compile(r"Pre-Conference Course Fees$")

    def who(self, cell: str) -> str:                                              # noqa: D102 - the page explains its short forms
        name = re.sub(r"\bNon-Mem\.", "Non-Member", re.sub(r"\bNon-Phys\.", "Non-Physician", plain(cell))).replace(" \u2013 ", " \u00b7 ")
        return re.sub(r"(?<! \u00b7) (?=(?:Non-)?Member$)", " \u00b7 ", name)


class AAFSExtractor(SocietyReader):
    """The academy names its conferences five years ahead on one page; the coming one has pages of its own."""
    SOCIETY, SPECIALTY, ORGANISER = "AAFS", "Pathology", "American Academy of Forensic Sciences"
    KNOWN = re.compile(r"^(?:US)?\$(?:615|165|300|40)(?:\.00)?\b")
    KNOWN_EVENTS = re.compile(r"Letters of Invitation|Eastern Time")
    LISTING_URL = "https://www.aafs.org/meetings-and-conferences"
    FEES = "https://www.aafs.org/attendees/pricing"
    CURRENCY = "USD"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        for m in re.finditer(r"(\d+\w\w) AAFS Annual Scientific Conference\s+([^|\n]+), (\w[\w ]+) \| (\w+ \d+-\d+, 20\d\d) \u2014 ([^\n]+?)(?=\n|\d\d\w\w AAFS|$)", "\n".join(page_lines(html))):
            start, end = days(m[4])
            if start and in_reach(start, today):
                out.append({"title": f"AAFS Annual Scientific Conference {start[:4]}", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{start[:4]}", "start_date": start, "end_date": end,
                            "city": m[2].strip(), "hall": m[5].strip(), "no": m[1]})
        return out or None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, shell["hall"], shell["city"], "United States")
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        year, main = shell["start_date"][:4], self.get("https://www.aafs.org/annual-conference")
        if f"AAFS {year}" not in plain(main):
            self.ABOUT_ON_PAGE = False
            return None
        out["organiser_url"] = self.FEES
        out["description"] = ""
        table = next((t for t in tables(self.get(self.FEES)) if "Registration Type" in plain(t) and "$" in plain(t)), "")
        return whole(rates(table, date.fromisoformat(shell["start_date"]), skip=re.compile("^Spouse"), who=first_line), self.FEES)


class ICOHExtractor(SocietyReader):
    """The commission's list of its own congresses; the world congress also has a site of its own, whose prices open only after a country is picked."""
    SOCIETY, SPECIALTY, ORGANISER = "ICOH", "Occupational Medicine", "International Commission on Occupational Health"
    KNOWN = re.compile(r"22 May 2026")
    LISTING_URL = "https://www.icohweb.org/site/events.asp"
    KNOWN_EVENTS = re.compile(r"(?i)webinar|ICOH 2033|Mumbai")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        for i, ln in enumerate(lines[:-1]):
            m = re.fullmatch(r"(\d.* 20\d\d) - (.+), ([^,]+), ([^,]+)", ln)
            if m and days(m[1])[0]:
                site = next((x for x in lines[i + 1:i + 14] if re.search(r"(?i)^website: ", x)), "")
                site = site.split(": ", 1)[1].strip() if site else ""
                out.append({"title": re.sub(r"^ICOH (20\d\d) - (.+)$", r"\2 (ICOH \1)", lines[i + 1]), "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{mark(lines[i + 1][:60], days(m[1])[0])}",
                            "start_date": days(m[1])[0], "end_date": days(m[1])[1], "hall": m[2], "city": m[3], "country": m[4], "site": site if site.startswith("http") or not site else "https://" + site,
                            "text": next((x for x in lines[i + 2:i + 8] if len(x) > 150), "")})
        return out or None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, shell["hall"], shell["city"], shell["country"])
        out["organiser_name"], out["organiser_url"], out["description"] = self.ORGANISER, shell["site"] or url, shell["text"]
        self.ABOUT_ON_PAGE = False
        return None


class SARExtractor(Meeting):
    """Its tickets are sold after a sign-in, so no prices can be read."""
    SOCIETY, SPECIALTY, ORGANISER = "SAR", "Radiology", "Society of Abdominal Radiology"
    LISTING_URL = "https://abdominalradiology.org/annual-meeting/"
    TITLE, VENUE = "SAR Annual Meeting {year}", LISTING_URL
    DAYS = re.compile(r"(?P<when>\w+ \d+\u2013(?:\w+ )?\d+, 20\d\d) \u00b7 ")
    CITY, HALL, ABOUT = "Carlsbad", "Omni La Costa", "Join abdominal imaging professionals"
    LATER = re.compile(r"20\d\d Annual Meeting\n(?P<when>\w+ \d+\u2013(?:\w+ )?\d+, 20\d\d)\n(?P<hall>.+)\n(?P<city>[^,\n]+), \w+")


class SHEAExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "SHEA", "Infectious Disease", "Society for Healthcare Epidemiology of America"
    KNOWN = re.compile(r"per car")
    LISTING_URL = "https://sheaspring.org/"
    TITLE, FEES, VENUE = "SHEA Spring Conference {year}", LISTING_URL + "attendees/registration/", LISTING_URL + "hotel-and-travel/"
    DAYS = re.compile(r"Washington, DC \| (?P<when>\w+ \d+ \u2013 (?:\w+ )?\d+, 20\d\d)")
    CITY, ABOUT = "Washington, DC", "The 2027 Spring Conference"


class SCDAExtractor(Meeting):
    """The ticket form gives its prices only after a choice of membership and ticket."""
    SOCIETY, SPECIALTY, ORGANISER = "SCDA", "Special Care Dentistry", "Special Care Dentistry Association"
    KNOWN = re.compile(r"\$145\b")
    LISTING_URL = "https://www.scdacon.org/"
    FORM = "https://scda.regfox.com/scda-con-2027-portland"
    TITLE, VENUE = "SCDA Educational Conference {year}", LISTING_URL
    CITY, HALL, ADDRESS = "Portland", "Portland Marriott Downtown Waterfront", "1401 SW Naito Parkway"

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        start, end = next((days(ln) for ln in page_lines(self.get(self.FORM))[:12] if days(ln)[0]), (None, None))
        return (start, end, self.CITY, self.COUNTRY) if start and self.CITY in plain(html) else (None, None, "", "")

    def words(self, lines: List[str]) -> str:
        return next((ln for ln in lines if ln.startswith("Through the theme")), "")


# ---- three societies that meet together each spring (Combined Otolaryngology Spring Meetings), with one registration page --------
COSM = "https://cosm.md/registration-information/"


class AtCosm(DrawnReader):
    """The joint meeting's site answers a browser under its own name only."""
    DRAWN, SELECTOR, OWN_NAME = re.compile(r"https://cosm\.md/"), "table", True


def cosm(page: str, code: str, start: date) -> List[Dict[str, Any]]:
    """One society's rows of the shared price table, under the heading "AHNS | AHNS Early | AHNS Late", and the tickets to the whole week."""
    out, head, mine = [], [], False
    for t in tables(page):
        rows = [[plain(c) for c in r] for r in event_site._grid(t)]
        if rows[:1] and len(rows[0]) == 3 and "EARLY REGISTRATION" in rows[0][1]:
            head = [column(rows[0][1].title(), start, False), column(rows[0][2].title(), start, True)]
            for r in rows[1:]:
                if r[1].endswith(" Early"):
                    mine = r[0] == code
                elif mine:
                    cost = [amount(c, "USD") for c in r[1:]]
                    if None in cost:
                        return []
                    out += [tier([code, r[0], h[0]], c, "USD", h[1], h[2]) for h, c in zip(head, cost)]
        elif rows[:1] and rows[0][:2] == ["COSM Categories", "Fee"]:
            out += [tier(["All COSM meetings", re.sub(r"\s*\(.*", "", r[0])], amount(r[1], "USD") or 0, "USD") for r in rows[1:] if re.match(r"Medical Student|Trainees|Advanced|Allied|Active", r[0])]
    return out if any(x["tier_label"].startswith(code) for x in out) else []


class AHNSExtractor(AtCosm):
    SOCIETY, SPECIALTY, ORGANISER = "AHNS", "Otolaryngology", "American Head & Neck Society"
    KNOWN = re.compile(r"Group Rate|^\$\d+$")
    LISTING_URL = "https://www.ahns.info/meetings/"
    CURRENCY = "USD"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        for m in re.finditer(r"^(AHNS .*?(20\d\d)[^\n]*)\n(\w+ \d+-\d+), 20\d\d(?: \(Pre-Courses[^)]*\))?(?: \||\n) ?([^\n]+)", re.sub(r"(?<=Hyatt Regency Atlanta), Atlanta", ", Atlanta", "\n".join(page_lines(html))), re.M):
            start, end = days(f"{m[3]}, {m[2]}")
            hall, town = m[4].rsplit(", ", 2)[0], m[4].rsplit(", ", 2)[1] if m[4].count(", ") > 1 else ""
            if "Seattle" in hall:
                hall, town = "Seattle Convention Center", "Seattle"
            if start and in_reach(start, today):
                out.append({"title": m[1], "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{mark(m[1], start)}", "start_date": start, "end_date": end, "hall": hall, "city": town})
        return out or None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, shell["hall"], shell["city"], "United States")
        out["organiser_name"], out["organiser_url"], self.ABOUT_ON_PAGE = self.ORGANISER, url, False
        if "COSM" in shell["title"] and shell["city"] == "Seattle":
            out["venue_address"] = "705 Pike Street"
            return whole(cosm(self.get(COSM), "AHNS", date.fromisoformat(shell["start_date"])), COSM)
        return None


class ANSExtractor(AtCosm, Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "ANS", "Otolaryngology", "American Neurotology Society"
    KNOWN_EVENTS = re.compile(r"FAB FRIDAY|COSM 20\d\d")
    KNOWN = re.compile(r"^\$\d+$")
    LISTING_URL = "https://www.americanneurotologysociety.com/ans-spring-meeting-2027-seattle"
    TITLE, FEES, VENUE = "ANS Spring Meeting at COSM {year}", COSM, "https://www.american-rhinologic.org/upcoming-ars-meetings"
    DAYS = re.compile(r"(?P<when>April \d+[-\u2013]\d+, 20\d\d)")
    CITY, HALL = "Seattle", "Seattle Convention Center"

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        return cosm(html, self.SOCIETY, start)


class ARSExtractor(AtCosm):
    SOCIETY, SPECIALTY, ORGANISER = "ARS", "Otolaryngology", "American Rhinologic Society"
    LISTING_URL = "https://www.american-rhinologic.org/upcoming-ars-meetings"
    WINTER = "https://cvent.me/WEbD1n"
    KNOWN = re.compile(r"(?i)guest ticket|^\$(?:50|250|300)\.00$|^\$\d+$|Changes to \$300")
    CURRENCY = "USD"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        for m in re.finditer(r"^(20\d\d [^\n]+|\d+\w\w Annual Meeting of the ARS)\n(\w+ \d+ ?- ?\d+, 20\d\d)\n([^\n]+)\n([^\n,]+), (\w\w|Puerto Rico)$", "\n".join(page_lines(html)), re.M):
            start, end = days(m[2])
            title = re.sub(r"^20\d\d ", "", m[1]).replace("ARS at COSM", "ARS Spring Meeting at COSM") + f" {start[:4]}"
            out.append({"title": title, "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{mark(title, start)}", "start_date": start, "end_date": end,
                        "hall": m[3], "city": m[4], "country": "United States"})
        return out or None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, shell["hall"], shell["city"], shell["country"])
        out["organiser_name"], out["organiser_url"], self.ABOUT_ON_PAGE = self.ORGANISER, url, False
        if "COSM" in shell["title"]:
            return whole(cosm(self.get(COSM), "ARS", date.fromisoformat(shell["start_date"])), COSM)
        if "Winter Sinus" in shell["title"] and shell["start_date"].startswith("2027"):
            text, out["organiser_url"] = "\n".join(page_lines(self.get(self.WINTER))), self.WINTER
            tiers = []
            for m in re.finditer(r"^([^\n$]+)\n(\$[\d,.]+)\nChanges to (\$[\d,.]+) after \w+, (\w+ \d+, 20\d\d)$", text, re.M):
                if m[1] != "Faculty":
                    tiers += [tier([m[1], "Early"], amount(m[2], "USD"), "USD", True, days(m[4])[0]), tier([m[1], "Regular"], amount(m[3], "USD"), "USD", False, None)]
            free = re.search(r"^(Residents[^\n]+)\nComplimentary$", text, re.M)
            return whole(tiers + ([tier([free[1]], 0.0, "USD", False, None)] if free else []), self.WINTER) if len(tiers) == 8 else None
        return None


class SCAExtractor(SocietyReader):
    """Each meeting has a page of its own. The symposium of the day before the annual meeting is sold alone or together with it."""
    SOCIETY, SPECIALTY, ORGANISER = "SCA", "Anaesthetics", "Society of Cardiovascular Anesthesiologists"
    KNOWN = re.compile(r"Late Breaking|^\$(?:1,606\.50|1,908|832\.50|1,134|2,299|2,600|999|1,245|1,285|1,565|1,230|1,345|585|705|1,910|2,210|885|1,185)\b")
    LISTING_URL = "https://scahq.org/meetings-and-events/"
    KNOWN_EVENTS = re.compile(r"EACTAIC|(?i:webinar)")
    CURRENCY = "USD"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        for url in sorted({u.split("#")[0] for _t, u in links(html, self.LISTING_URL) if re.search(r"/upcoming-event/(?:sca|thoracic)[\w-]+-20\d\d/$", u)}):
            page = self.get(url)
            m = re.search(r"Date: (\w+ \d+, 20\d\d)(?: - (\w+ \d+, 20\d\d))?\s+(?:Time: .{3,20}?\s+)?(?:Venue: (.+?)\s+Venue Google|Event Type)", " ".join(page_lines(page)))
            if not m:
                self.unread.append(f"no day read on {url}")
                continue
            title = next(t for w, t in (("echo", "SCA Echo"), ("thoracic", "Thoracic Anesthesia Symposium and Workshops"), ("annual", "SCA Annual Meeting & Workshops")) if w in url)
            out.append({"title": f"{title} {m[1][-4:]}", "booking_url": url, "start_date": days(m[1])[0], "end_date": days(m[2] or m[1])[0], "hall": m[3] or ""})
        return out or None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        town = next((c for c in ("Nashville", "Las Vegas") if c in shell["hall"]), "")
        place(out, shell["hall"], town, "United States" if town else "")
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        out["description"] = next((ln for ln in page_lines(html) if re.match(r"Get ready for four|The program will highlight|Our goal remains", ln)), "")
        start, got = date.fromisoformat(shell["start_date"]), []
        names = ("In person and virtual", None, None, None) if "Echo" in shell["title"] else ("",)
        for name, t in zip(names, [t for t in tables(html) if "$" in plain(t)]):
            got += rates(t, start, "USD", name) if name is not None else []
        return whole(got, url)


class SCMRExtractor(SocietyReader):
    """The list marks the society's own meetings and courses ("SCMR Events"); journal clubs and webinars are left out."""
    SOCIETY, SPECIALTY, ORGANISER = "SCMR", "Cardiology", "Society for Cardiovascular Magnetic Resonance"
    LISTING_URL = "https://scmr.org/event-calendar/"
    KNOWN_EVENTS = re.compile(r"(?i)webinar|journal club|endorsed|ASCI")
    NO_PRICES_AT = re.compile(r"eventscribe\.net|asci2027\.org")      # the menu's big meetings; both ask for a browser check
    REVIEW = "https://scmr.org/cmr-board-review-course-2027/"
    TAIPEI = "https://scmr.org/scmr-trs-joint-cmr-level-1-hybrid-course/"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        text, out = "\n".join(page_lines(html)), []
        for m in re.finditer(r"^([^\n]+)\n(\w+ \d+, 20\d\d) - (\w+ \d+, 20\d\d) Location: ([^\n]+)\nSCMR Events$", text, re.M):
            start = days(m[2])[0]
            title = m[1] if re.search(r"20\d\d", m[1]) else f"{m[1]} {start[:4]}"
            out.append({"title": title, "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{mark(title, start)}", "start_date": start, "end_date": days(m[3])[0], "at": m[4]})
        return out or None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        at, self.ABOUT_ON_PAGE = shell["at"], False
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        if at == "Online":
            out["event_format"] = "online"
        else:
            town, _, land = at.split(" /")[0].partition(", ")
            town = re.sub(r" DC$", "", town)
            place(out, "", town, {"USA": "United States", "": "Taiwan" if town == "Taipei" else ""}.get(land.strip(), land.strip()))
            if "Online" in at:
                out["event_format"] = "hybrid"
        if "Board" in shell["title"]:
            page = self.get(self.REVIEW)
            if days(next((ln for ln in page_lines(page) if re.match(r"(?:Dates )?\w+ \d+ ?[-\u2013] ?\d+, 20\d\d", ln)), "").replace("Dates ", ""))[0] == shell["start_date"]:
                out["organiser_url"] = self.REVIEW
                out["description"] = next((ln for ln in page_lines(page) if "two-day course offers" in ln), "")
                cost = re.findall(r"(?:SCMR )?(Members|Non-Members): \$(\d+)", " ".join(page_lines(page)))
                return whole([tier([w], float(c), "USD") for w, c in cost] if len(cost) == 2 else [], self.REVIEW)
        if "TRS Joint" in shell["title"]:
            text = "\n".join(page_lines(self.get(self.TAIPEI)))
            start = date.fromisoformat(shell["start_date"])
            if re.search(rf"{start:%B} {start.day}, ?{start.year}", text):
                out["organiser_url"], out["event_type"] = self.TAIPEI, "course"
                out["description"] = next((ln for ln in text.split("\n") if ln.startswith("Attend the Online and In-Person")), "")
                hall = re.search(r"^Venue: For the In-Person Hands-on Course\n([^\n]+)\n(No\. \d+, [^\n,]+)", text, re.M)
                if hall:
                    out["venue_name"], out["venue_address"] = hall[1], hall[2]
                cost = re.findall(r"^(Online and In-Person Hands-on Courses|Online Course) \| [^\n]+\nFee: USD (\d+)$", text, re.M)
                return whole([tier([w], float(c), "USD") for w, c in cost] if len(cost) == 2 else [], self.TAIPEI)
        return None


class ISHLTExtractor(Meeting):
    """The fees page still holds last year's tables below this year's."""
    SOCIETY, SPECIALTY, ORGANISER = "ISHLT", "Transplantation", "International Society for Heart and Lung Transplantation"
    KNOWN = re.compile(r"Exhibitor|^\$[\d,.]+$")
    LISTING_URL = "https://www.ishlt.org/annual-meeting"
    TITLE, FEES, VENUE = "ISHLT Annual Meeting & Scientific Sessions {year}", LISTING_URL + "/registration", LISTING_URL
    DAYS = re.compile(r"Annual Meeting: (?P<when>\d+ \u2013 \d+ \w+, 20\d\d)")
    CITY, COUNTRY, HALL = "Sydney", "Australia", "International Convention Centre Sydney"
    SKIP = re.compile(r"Exhibit|Friends & Family")
    ABOUT = "Join your international multidisciplinary colleagues"
    KNOWN_EVENTS = re.compile(r"PVRI|SOMECI|Academy|(?i:webinar)|Preconference|Affiliate Request")


class CUGHExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "CUGH", "Public Health", "Consortium of Universities for Global Health"
    LISTING_URL = "https://www.cugh.org/events"
    TITLE = "CUGH Annual Conference {year}"
    DAYS = re.compile(r"Featured Event\n(?P<when>\w+ \d+, 20\d\d \u2014 \w+ \d+, 20\d\d)\n")
    CITY, COUNTRY = "Lima", "Peru"


class STFMExtractor(Listed):
    """Three conferences a year, each with a page that lists its prices in boxes: "$695 / By April 1 / $795 / After April 1"."""
    SOCIETY, SPECIALTY, ORGANISER = "STFM", "General Practice", "Society of Teachers of Family Medicine"
    LISTING_URL = "https://stfm.org/conferences/generalinformation/future-dates/"
    COUNTRY = "United States"
    KNOWN_EVENTS = re.compile(r"(?i)webinar|cohort|fellowship|auction|call for|survey|theme issue|conference website|research posters")
    ROW = re.compile(r"^(?P<when>\w+ \d+\u2013(?:\w+ )?\d+, 20\d\d)(?: \([^)]+\))? \| (?P<hall>[^|]+) \| (?P<city>[^,]+), (?P<country>[A-Z]{2})$", re.M)
    BOX = re.compile(r"^(?P<who>[A-Z][^\n$]+)\nEarly Bird\n(?P<a>\$[\d,]+)\nBy \w+ \d+\n(?P<b>\$[\d,]+)\nAfter", re.M)
    _ENDS = (("Early Bird", r"\nBy (\w+ \d+)\n"), ("Regular", ""))
    LANDS = {"QC": "Canada"}
    PAGES = {"Spring": Page("https://stfm.org/conferences/annual/registration/", rows=BOX, periods=_ENDS),
             "Student": Page("https://www.stfm.org/conferences/mse/overview/", about="Registration for the ", rows=BOX, periods=_ENDS),
             "Quality": Page("https://stfm.org/conferences/cpqi/overview/", about="Come be on the leading edge")}

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        text, self._heads = "\n".join(page_lines(html)), []
        self._heads = [(m.start(), m[0]) for m in re.finditer(r"^(?:Annual Spring Conference|Conference on [^\n|]+)$", text, re.M)]
        out = super().list_events(html, today)
        for s in out or []:
            s["country"] = {"QC": "Canada"}.get(s["country"], "United States")
            s["hall"] = re.sub(r"\bMarriot\b", "Marriott", s["hall"])
        return out

    def title(self, m: "re.Match[str]", start: str) -> str:
        name = next((t for at, t in reversed(self._heads) if at < m.start()), "")
        return f"STFM {name}" if name else ""


class ISTMExtractor(Listed):
    """The congress is priced by the income tier of the delegate's country, in three tables: early, regular, on site."""
    SOCIETY, SPECIALTY, ORGANISER = "ISTM", "Infectious Disease", "International Society of Travel Medicine"
    LISTING_URL = "https://www.istm.org/events/"
    KNOWN_EVENTS = re.compile(r"Examination|(?i:webinar)|Register for 20\d\d Course")
    ROW = re.compile(r"^(?P<when>\d+(?:-\d+)? \w+ 20\d\d) \| (?P<city>[^,|\n]+)(?:, (?P<country>\w+))?\n(?P<title>[^\n]+)$", re.M)
    OWN = re.compile(r"CISTM|Course")
    COURSE = "https://learning.istm.org/products/2027-virtual-travel-medicine-review-update-course"
    FEES = "https://www.istm.org/cistm20/registration/"
    KNOWN = re.compile(r"Staff")

    def title(self, m: "re.Match[str]", start: str) -> str:
        return m["title"] + (" Congress" if m["title"].startswith("CISTM") else "")

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        super().read(shell, html, url, out)
        start, got = date.fromisoformat(shell["start_date"]), []
        at = self.FEES if "CISTM" in shell["title"] else self.COURSE
        page = self.get(at)
        text = "\n".join(page_lines(page))
        if str(start.year) not in text:
            return None
        out["organiser_url"] = at
        if at == self.COURSE:
            out["description"] = next((ln for ln in page_lines(html) if ln.startswith("The course is designed to review")), "")
            m = re.search(r"Early bird pricing available!\n(.+?)\nRegular Price after (\S+) [^\n]*\n(.+?)\nContinue", text, re.S)
            for part, when in ((m[1], "Early Bird"), (m[3], "Regular")) if m else ():
                last = us_days(m[2], start)[0] - timedelta(days=1)            # "after 01/12/2027 12:59 AM": the 12th is the first dearer day
                for who, cost in re.findall(r"^(.+?) - \$([\d,]+)$", part, re.M):
                    got.append(tier([re.sub(r"\s*(?:Healthcare Professionals?(?: Membership)?|Membership)", " member", who), when], float(cost.replace(",", "")), "USD", when == "Early Bird", last.isoformat() if when == "Early Bird" else None))
            return whole(got, at)
        out["description"] = next((ln for ln in page_lines(html) if ln.startswith("CISTM20 will convene")), "")
        for t in tables(page):
            grid = [[plain(c) for c in r] for r in event_site._grid(t)]
            head = re.match(r"(Early Bird|Regular|Onsite) Rates$", grid[0][0]) if grid and grid[0] else None
            if not head:
                continue
            m = re.search(head[1].replace(" ", "-") + r" Registration Ends: \w+, (\d+ \w+ 20\d\d)", text)
            early = head[1] == "Early Bird"
            for r in grid[1:]:
                for tier_, c in zip(grid[0][1:], r[1:]):
                    cost = amount(c, "USD")
                    if cost is None:
                        return None
                    got.append(tier([re.sub(r"-(?=Medical|Nurses)|(?<=Member)-(?=Retiree|Trainees)", " \u00b7 ", r[0]), tier_, head[1]], cost, "USD", early, days(m[1])[0] if early and m else None))
        return whole(got, at)


class ACPMExtractor(Meeting):
    SOCIETY, SPECIALTY, ORGANISER = "ACPM", "Public Health", "American College of Preventive Medicine"
    KNOWN = re.compile(r"^(?:US)?\$(?:50|175|225|75)(?:\.00)?\b")
    LISTING_URL = "https://pm2027.acpm.org/Call-for-Abstracts"
    TITLE, FEES, VENUE = "Preventive Medicine {year}", "https://pm2027.acpm.org/Register", LISTING_URL
    DAYS = re.compile(r"(?P<when>\w+ \d+-\d+, 20\d\d)\nLoews")
    CITY, HALL = "San Diego", "Loews Coronado Bay Resort"
    UPTO = "Additional Fees"
    ABOUT, ABOUT_AT = "Preventive Medicine is uniquely positioned", "https://pm2027.acpm.org/Home"


class ISMRMExtractor(Listed):
    SOCIETY, SPECIALTY, ORGANISER = "ISMRM", "Radiology", "International Society for Magnetic Resonance in Medicine"
    OLDER_PAGES = re.compile(r"/page/2/")                        # past workshops only
    KNOWN = re.compile(r"November 2027")
    LISTING_URL = "https://www.ismrm.org/meetings-workshops/future-ismrm-meetings/"
    ROW = re.compile(r"^20\d\d \u2022 [^\n]+\n(?P<title>[^\n]*Annual Meeting[^\n]*)\n(?P<when>\d+-\d+ \w+ 20\d\d)\n(?P<city>[^,\n]+), (?:\w\w, )?(?P<country>\w+)$", re.M)
    KNOWN_EVENTS = re.compile(r"(?i)workshop|chapter|endorsed|webinar|virtual meeting|/page/2/|Visit the 20|further page")

    @staticmethod
    def _who(cell: str) -> str:
        name = plain(cell).strip(" *")
        m = re.match(r"([3-6])[- ]Days?\b", name)
        return f"{m[1]} days" if m else "One day" if name == "Fee PER DAY" else name
    PAGES = {"2027": Page("https://www.ismrm.org/27m/registration/", tables=("In person", "In person", "Virtual", "Virtual", "MiniHub London", "In person", "In person"), who=_who)}
