"""Masterlist v2, European societies: congresses with a site of their own and a ticket table by booking date."""
import re
from datetime import date, timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urljoin

from . import event_site
from .event_site import FeeRead, page_lines, plain, tier
from .main_list_1 import links
from .main_list_3 import about, days
from .society_reader import day_first, SocietyReader, day_in, phase, tables, whole
from .world_societies import mark, place
from .world_societies_2 import after

_WHEN = re.compile(r"(?i)^(?:up to|until|till|before|by|from|as of|after)\b")


# ---- one ticket table, several booking periods ---------------------------------------------------------------------------
def amount(cell: str, currency: str) -> Optional[float]:
    """One price: "\u20ac 1 080", "EUR 435", "500 \u20ac (413 \u20ac excl. VAT)" (what is paid), "\u20ac free", "Complimentary"."""
    text = re.sub(r"\([^()]*excl[^()]*VAT\)", "", plain(cell), flags=re.I).strip(" *")
    if re.fullmatch(r"(?i)(?:\u20ac ?|EUR ?)?(?:free(?: of charge)?|complimentary)", text):
        return 0.0
    text = re.sub(r"(?<=\d)[ \u00a0\u202f](?=\d{3}\b)", "", text)
    text = re.sub(r"\b(\d{1,3})\.(\d{3})(?:,00)?(?!\d)", r"\1\2", text)                          # "1.000,00" as printed on the Continent
    got = event_site._price(text, currency)
    return got[0] if got and got[1] == currency else None


def period(cell: str, start: date, first: bool) -> Tuple[str, bool, Optional[str]]:
    """A price column: "Early (until 19 May*)", "Late Registration from 22 April"; or days alone: "Until 5 May 2027" (the first is the early price)."""
    text = re.sub(r"\b(\d\d)\.(\d\d)\.(20\d\d)\b", lambda m: date(int(m[3]), int(m[2]), int(m[1])).strftime("%-d %B %Y"), re.sub(r"(?<=\d(?:st|nd|rd|th)) of (?=[A-Z])", " ", plain(cell).replace("*", "").strip()))
    if _WHEN.match(text) or re.match(r"\d", text):
        last = day_in(text, start) if first else None
        return text[:1].upper() + text[1:], first, last.isoformat() if last else None
    return phase(text, start)


def rate_table(table: str, start: date, currency: str = "EUR", vat: int = 0, group: str = "", skip: Optional[re.Pattern] = None,
               who: Callable[[str], str] = event_site.label) -> List[Dict[str, Any]]:
    """Every row of a table whose columns are booking periods, or nothing at all when one cell cannot be read. `vat`: the page
    prints its prices without it, and they are stored with it. `skip`: rows that are no ticket to this meeting."""
    rows = [r for r in event_site._grid(table) if any(plain(c) for c in r)]
    if rows and (len(rows[0]) < len(rows[-1]) or len(rows[0]) > 2 and len({plain(c) for c in rows[0]} - {""}) == 1):
        rows = rows[1:]                                          # a title row above the headings ("REGISTRATION FEE")
    width = max((len(r) for r in rows), default=0)
    keep = [j for j in range(width) if j == 0 or any(plain(r[j]) for r in rows if len(r) == width)]
    rows = [[r[j] for j in keep] if len(r) == width else r for r in rows]                        # a column left empty for the looks
    if len(rows) < 2:
        return []
    heads = [period(c, start, i == 0) for i, c in enumerate(rows[0][1:])]
    if not heads or len({h[0] for h in heads}) != len(heads) or not all(h[0] for h in heads):
        return []
    out = []
    for r in rows[1:]:
        if skip and skip.search(plain(r[0])):
            continue
        name = re.sub(r"\s*\*+", "", who(r[0])).strip()
        if len(r) != len(rows[0]) or not name:
            return []
        for cell, (when, early, last) in zip(r[1:], heads):
            if plain(cell) in ("", "-", "\u2013", "N/A"):
                continue
            price = amount(cell, currency)
            if price is None:
                return []
            out.append(tier([group, name, when, f"incl. {vat}% VAT" if vat and price else ""], round(price * (1 + vat / 100), 2), currency, early, last))
    return out


def rate_lines(lines: List[str], heads: Dict[str, Tuple[str, bool, Optional[str]]], currency: str = "EUR", group: str = "",
               names: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    """The same table printed as blocks, one per booking period: a line of `heads`, then each ticket and its price on one or two lines."""
    out, head, name = [], None, ""
    for ln in lines:
        if ln in heads:
            head, name = heads[ln], ""
            continue
        both = re.fullmatch(r"(.+?) ((?:\u20ac|EUR) ?[\d.,]+|[\d.,]+ ?(?:\u20ac|EUR))", ln)
        who, price = (both[1], amount(both[2], currency)) if both else (name, amount(ln, currency))
        if price is not None and who and head:
            who = who.strip(" *")
            out.append(tier([group, (names or {}).get(who, who), head[0]], price, currency, head[1], head[2]))
            name = ""
        elif price is None:
            name = ln if head else ""
    return out


def line_table(lines: List[str], heads: List[Tuple[str, bool, Optional[str]]], currency: str = "EUR", group: str = "", vat: Optional[Dict[str, int]] = None,
               tail: str = "") -> List[Dict[str, Any]]:
    """The same table printed cell by cell: a ticket's name, then one price for each of `heads`. [] when a ticket has another
    number of prices than there are headings, because then nobody can tell which is missing."""
    out, i = [], 0
    while i < len(lines):
        name, prices, j = lines[i], [], i + 1
        while j < len(lines) and amount(lines[j], currency) is not None:
            prices.append(amount(lines[j], currency))
            j += 1
        if amount(name, currency) is not None or len(prices) != len(heads):
            return []
        name = re.sub(r"\s*\d$|\*+$", "", name).strip()
        add = (vat or {}).get(name, 0)
        out += [tier([group, name, h[0], f"incl. {add}% VAT" if add else tail], round(p * (100 + add) / 100, 2), currency, h[1], h[2]) for h, p in zip(heads, prices)]
        i = j
    return out


def renamed(tiers: List[Dict[str, Any]], names: Dict[str, str]) -> List[Dict[str, Any]]:
    """Tickets whose printed name does not say that it is one ("Younger than 35"): the ticket-name check would refuse them."""
    return [dict(t, tier_label=next((new + t["tier_label"][len(old):] for old, new in names.items() if t["tier_label"].startswith(old + " \u00b7 ")), t["tier_label"]))
            for t in tiers]


# ---- one congress on a site of its own -----------------------------------------------------------------------------------
class CongressReader(SocietyReader):
    """The site says once when and where its congress is (`when`), keeps the hall on one page (`hall`) and the ticket prices on
    another (`tickets`). A new edition on the same address is a new event: the year is part of what it is known by."""
    SOURCE_TYPE = "single_congress"
    CURRENCY = "EUR"
    TITLE = ""
    FEES = VENUE = ""

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        """(first day, last day, town, country) from the home page."""
        raise NotImplementedError

    def hall(self, lines: List[str]) -> Tuple[str, str]:
        return "", ""

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        return []

    def more_events(self, html: str, today: date) -> List[Dict[str, Any]]:
        return []

    def words(self, lines: List[str]) -> str:
        return about(lines)

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        start, end, city, country = self.when(html)
        if not start:
            return None
        return [{"title": self.TITLE.format(year=start[:4]), "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{start[:4]}", "start_date": start,
                 "end_date": end, "city": city, "country": country, "main": True}] + self.more_events(html, today)

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        place(out, city=shell.get("city") or "", country=shell.get("country") or "")
        out["_location_authoritative"] = True
        return self.congress(shell, html, out) if shell.get("main") else self.other(shell, html, url, out)

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        return None

    def congress(self, shell: Dict[str, Any], html: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        year = shell["start_date"][:4]
        html = html or self.get(self.LISTING_URL)
        out["description"] = self.words(page_lines(html))
        if self.VENUE:
            lines = page_lines(html if self.VENUE == self.LISTING_URL else self.get(self.VENUE))
            out["venue_name"], out["venue_address"] = self.hall(lines)
        if not self.FEES:
            return None
        page = self.get(self.FEES)
        out["organiser_url"] = self.FEES
        if year not in plain(page):
            return None                                          # the price page is still about another edition, or not up yet
        return whole(self.tickets(page, date.fromisoformat(shell["start_date"])), self.FEES)


def one_year(event: Dict[str, Any], html: str) -> str:
    """For the abstract dates of a site that is used again for the next congress."""
    return html if str(event.get("start_date"))[:4] in plain(html) else ""


class EAHADExtractor(CongressReader):
    """The society's Events page is mostly other societies' meetings and webinars for its members; its congress has its own site."""
    SOCIETY, SPECIALTY, ORGANISER = "EAHAD", "Haematology", "European Association for Haemophilia and Allied Disorders"
    LISTING_URL = "https://eahadcongress.com/"
    TITLE, FEES, VENUE = "EAHAD Congress {year}", LISTING_URL + "register/", LISTING_URL + "venue/"
    KNOWN = re.compile(r"(?i)networking evening|do not include applicable vat|name change|handling fee|^EUR (?:60|35)\.00$")
    ADD_ONS = re.compile(r"(?i)networking evening")

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        lines = page_lines(html)
        i = next((i for i, ln in enumerate(lines[1:20], 1) if days(ln)[0] and ", " in lines[i - 1]), 0)
        return (*days(lines[i]), *lines[i - 1].split(", ", 1)) if i else (None, None, "", "")

    def words(self, lines: List[str]) -> str:
        return next((ln for ln in lines if ln.startswith("Throughout the")), "")

    def hall(self, lines: List[str]) -> Tuple[str, str]:
        site = next((re.search(r"will take place at the ([A-Z]\w+)", ln) for ln in lines if "will take place at the" in ln), None)
        at = next((i for i, ln in enumerate(lines[:-2]) if re.fullmatch(r"\d{4} [A-Z]\w+", ln)), 0)
        return (f"The {site[1]}, {lines[at - 2]}", f"{lines[at - 1].rstrip(' ,')}, {lines[at]}") if site and at > 1 else ("", "")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        vat = re.search(r"(?i)do not include applicable vat \((\d+)%\)", plain(html))
        table = next((t for t in tables(html) if "Registration Types" in plain(t)), "")
        # "Until 31.01.2026 / From 01.02.2027": the last day before the next price, with last year's number left standing
        table = re.sub(r"Until 31\.01\.\d{4}(?=.{0,400}?From 01\.02\.(\d{4}))", r"Until 31.01.\1", table, flags=re.S)
        return rate_table(table, start, vat=int(vat[1]), skip=self.ADD_ONS) if vat else []


class ECNPExtractor(CongressReader):
    """The Meetings page lists the congresses and the smaller meetings. The next congress has pages of its own, addressed by year;
    a meeting nobody can apply for any more is left out."""
    SOCIETY, SPECIALTY, ORGANISER = "ECNP", "Psychiatry", "European College of Neuropsychopharmacology"
    ROOT = "https://www.ecnp.eu"
    LISTING_URL = ROOT + "/meetings/"
    KNOWN = re.compile(r"(?i)group registration|excluding VAT|fees below exclude")
    OTHER_FEES = re.compile(r"Registration fees in-person participation")
    KNOWN_EVENTS = re.compile(r"(?i)workshop on clinical research|galenos|early career workshop|on-demand")
    PAGES = {"ECNP Roadmap Meeting": "/meetings/roadmap-meeting-on-precision-psychiatry/", "ECNP New Frontiers Meeting": "/meetings/new-frontiers-meeting/",
             "ECNP Early Career Workshop": "/meetings/early-career-workshop/", "ECNP GALENOS Workshop": "/meetings/galenos-workshop/",
             "ECNP Workshop": "/meetings/workshop-on-clinical-research-methods/"}

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """The congress pages carry their year in the address; the other pages speak of every meeting."""
        mine = re.search(r"/congress(20\d\d)\b", url)
        if mine:
            return html if mine[1] == str(event.get("start_date"))[:4] and "Congress" in str(event.get("conference_name")) else ""
        return html if url.split("#")[0].rstrip("/") == str(event.get("booking_url")).split("#")[0].rstrip("/") != ECNPExtractor.LISTING_URL.rstrip("/") else ""

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        for name, when in zip(lines, lines[1:]):
            row = re.fullmatch(r"(\d.+? 20\d\d) \| ([A-Z][\w ]+), (?:The )?([A-Z][\w ]+?)(, and virtually)?", when)
            start, end = days(row[1]) if row else (None, None)
            if not start or (end or start) < today.isoformat():
                continue
            congress = re.fullmatch(r"(\d+\w\w) ECNP Congress (20\d\d)", name)
            shell = {"title": name if congress else f"{name} {start[:4]}", "start_date": start, "end_date": end, "city": row[2], "country": row[3], "main": bool(congress)}
            topic = next((ln[7:].strip() for ln in lines[lines.index(when):][:3] if ln.startswith("Topic: ")), "")
            if congress:
                own = f"{self.ROOT}/congress{start[:4]}/"
                there = f"/congress{start[:4]}/" in html
                shell.update(booking_url=own if there else self.LISTING_URL, own=there)
                if not there:
                    shell["source_url"] = f"{self.LISTING_URL}#{mark('ecnp congress', start)}"
            else:
                page = self.PAGES.get(name)
                if not page:
                    self.unread.append(f"meeting without a known page: {name}")
                    continue
                text = plain(self.get(self.ROOT + page))
                if re.search(r"(?i)(?:application is closed|no longer possible to (?:submit an abstract|apply \.))", text):
                    self.left_out.append((start, end or start))
                    continue
                shell.update(title=f"{shell['title']}: {topic}" if topic else shell["title"], booking_url=self.ROOT + page, source_url=f"{self.ROOT}{page}#{start[:4]}")
            out.append(shell)
        return out or None

    def congress(self, shell: Dict[str, Any], html: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        year, lines = shell["start_date"][:4], page_lines(html)
        if not shell["own"]:
            at = after(lines, shell["title"])
            hall = next((ln[7:] for ln in lines[at:at + 4] if ln.startswith("Venue: ")), "")
            out["venue_name"], out["organiser_url"] = hall, self.LISTING_URL
            out["description"] = f"The {shell['title'].rsplit(' ', 1)[0]}, {shell['city']}, {year}: the annual congress of the {self.ORGANISER}."
            return None
        own = f"{self.ROOT}/congress{year}/"
        out["description"] = next((ln for ln in lines if ln.startswith("As ECNP celebrates")), "") or about(lines)
        hall = page_lines(self.get(own + "practical/congress-venue/"))
        at = next((i + 1 for i, ln in enumerate(hall) if ln.endswith("will take place at:")), 0)
        if at:
            out["venue_name"], out["venue_address"] = hall[at], ", ".join(hall[at + 1:at + 3])
        out["event_format"] = "hybrid"
        out["organiser_url"] = fees = own + "registration/registration-fees/"
        return whole(self.tickets(self.get(fees), date.fromisoformat(shell["start_date"])), fees)

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        vat = re.search(r"(?i)fees below exclude (\d+)% VAT", plain(html))
        found = [t for t in tables(html) if "\u20ac" in plain(t)]
        if not vat or len(found) != 4:
            return []
        out: List[Dict[str, Any]] = []
        for t, who, there in zip(found, ("Non-member", "ECNP member", "Non-member", "ECNP member"), (True, True, False, False)):
            if not there and who.lower().replace("-", " ") not in plain(t).lower().replace("-", " "):
                return []
            name = lambda cell: re.sub(r"(?i)^regular$", "Regular delegate", re.split(r" For individuals", event_site.label(cell))[0])      # noqa: E731
            got = rate_table(t, start, vat=int(vat[1]) if there else 0, group=f"{who} \u00b7 {'In person' if there else 'Virtual'}", who=name)
            if not there:
                got = [dict(x, tier_label=x["tier_label"].replace(" \u00b7 Virtual \u00b7 ", " \u00b7 ", 1).replace(who, f"{who}", 1) + " \u00b7 excl. VAT") for x in got]
            if not got:
                return []
            out += got
        return out

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        out["description"] = next((ln for ln in lines if len(ln) > 100 and re.search(r"(?i)\bmeeting\b", ln) and not re.search(r"(?i)cookie|on-demand viewing", ln)), "")
        text = plain(html)
        out["event_format"] = "hybrid" if re.search(r"(?i)\bvirtually\b|hybrid format", text) else "in_person"
        out["organiser_url"] = fees = url.split("#")[0] + "how-to-attend/"
        page = page_lines(self.get(fees))
        at = after(page, "Registration fees virtual participation")
        rows = page[at:at + 8]
        if not at or rows[:2] != ["ECNP member", "Non member"] or [rows[2], rows[5]] != ["Industry / Corporate", "Academic / Non-profit"]:
            return None
        tiers = []
        for who, a, b in ((rows[2], *rows[3:5]), (rows[5], *rows[6:8])):
            for kind, cell in (("ECNP member", a), ("Non-member", b)):
                price = amount(cell, "EUR")
                if price is None:
                    return None
                tiers.append(tier([kind, who, "Virtual participation", "excl. VAT"], price, "EUR"))
        return whole(tiers, fees)                                # in person is by application, and that has closed


class EFPExtractor(CongressReader):
    """Two meetings with pages of their own: the Perio Master Clinic (the News & Events menu names the coming one) and EuroPerio."""
    SOCIETY, SPECIALTY, ORGANISER = "EFP", "Dentistry", "European Federation of Periodontology"
    ROOT = "https://www.efp.org"
    LISTING_URL = ROOT + "/news-events/"
    KNOWN = re.compile(r"(?i)may be subject to change")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        for url in dict.fromkeys(a for _t, a in links(html + self.get(self.ROOT + "/europerio/"), self.LISTING_URL)):
            clinic, big = re.search(r"/international-perio-master-clinic-(20\d\d)/$", url), re.search(r"/europerio/europerio\d+/$", url)
            if not clinic and not big:
                continue
            if clinic and int(clinic[1]) < today.year:
                continue
            page = page_lines(self.get(url))
            if clinic:
                at = next((i for i, ln in enumerate(page[:-1]) if days(re.sub(r"^(\w+ \d+) - (\w+ \d+), (20\d\d)$", r"\1, \3 - \2, \3", ln))[0] and " | " in page[i + 1]), 0)
                first = re.fullmatch(r"(\w+ \d+) - (\w+ \d+), (20\d\d)", page[at]) if at else None
                start, end = (days(f"{first[1]}, {first[3]}")[0], days(f"{first[2]}, {first[3]}")[0]) if first else days(page[at]) if at else (None, None)
                city, country = page[at + 1].split(" | ") if start else ("", "")
                title = f"International Perio Master Clinic {clinic[1]}"
            else:
                line = next((m for ln in page for m in [re.match(r"Join us from (\w+) (\d+)-(\d+), (20\d\d) in (\w+), (\w+) for (EuroPerio\d+)", ln)] if m), None)
                start, end = days(f"{line[2]}-{line[3]} {line[1]} {line[4]}") if line else (None, None)
                city, country, title = (line[5], line[6], f"{line[7]} ({line[4]})") if line else ("", "", url)
            if not start:
                self.unread.append(f"{title}: its day was not read")
            elif end >= today.isoformat():
                out.append({"title": title, "booking_url": url, "start_date": start, "end_date": end, "city": city, "country": country, "clinic": bool(clinic)})
        return out or None

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        out["description"] = about(lines[1:], re.compile(r"(?i)took place|newsletter|^the latest news|^the EFP's work")) or next((ln for ln in lines if ln.startswith("Join us from")), "")
        if not shell["clinic"]:
            return None
        out["organiser_url"] = fees = url + "registration/"
        start, tiers = date.fromisoformat(shell["start_date"]), []
        for t in tables(self.get(fees)):
            got = rate_table(t, start)
            if not got:
                return None
            tiers += got
        return whole(tiers, fees)


class ESPENExtractor(CongressReader):
    """The home page shows its days in a picture; its own summary (what search engines get) says them in words."""
    SOCIETY, SPECIALTY, ORGANISER = "ESPEN", "Gastroenterology", "European Society for Clinical Nutrition and Metabolism"
    LISTING_URL = "https://espencongress.com/"
    TITLE, FEES, VENUE = "ESPEN Congress {year}", LISTING_URL + "registration/", LISTING_URL + "congress-venue-transportation/"
    KNOWN = re.compile(r"(?i)LLL|^EUR (?:55|75|100|125)$|10% discount|modules")
    OTHER_FEES = re.compile(r"LLL Courses Registration Fees")

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        said = re.search(r"taking place (\d+)[\u2013-](\d+) (\w+ 20\d\d) in (\w+), ([\w\u00fc]+)", html.replace("\\u2013", "-").replace("\\u00fc", "\u00fc"))
        return (*days(f"{said[1]}-{said[2]} {said[3]}"), said[4], said[5]) if said else (None, None, "", "")

    def words(self, lines: List[str]) -> str:
        return next((ln for ln in lines if ln.startswith("On behalf of the organising committee")), "")

    def hall(self, lines: List[str]) -> Tuple[str, str]:
        at = next((i for i, ln in enumerate(lines) if re.match(r"\d{5} ", ln)), 0)
        return (lines[at - 2], f"{lines[at - 1]}, {lines[at]}") if at > 1 else ("", "")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        got = rate_table(next((t for t in tables(html) if plain(t).startswith("Categories")), ""), start)
        out_vat = "VAT Excluded" in page_lines(html)
        return [dict(t, tier_label=t["tier_label"] + " \u00b7 excl. VAT") for t in got] if out_vat else got


class ESOExtractor(CongressReader):
    """The conference has its own part of the society's site and says its days only in a list that still names last year ("19-21 May
    2026: ESOC 2027"); the day the abstracts may be published (its first) confirms them. The society's calendar gives the rest."""
    SOCIETY, SPECIALTY, ORGANISER = "ESO", "Neurology", "European Stroke Organisation"
    ROOT = "https://eso-stroke.org"
    LISTING_URL = ROOT + "/events/"
    ABOUT_ON_PAGE = False
    KNOWN = re.compile(r"(?i)handling fee|will be charged|joint membership|excl\. VAT|\u20ac 190\b|\u20ac 215\b|\u20ac 250\b")
    KNOWN_EVENTS = re.compile(r"(?i)endorsed|train the trainer|headache|biostroke|lisbon stroke|winter school|life after stroke")

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """The conference's pages are not about the workshops, and the other way round."""
        part = re.search(r"/esoc(20\d\d)/", url)
        if "ESOC" in str(event.get("conference_name")):
            return html if part and part[1] == str(event.get("start_date"))[:4] else ""
        return "" if part else html

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        rows = [r for r in re.split(r'(?=<div class="em-event em-item)', html)[1:]]
        if not rows:
            return None
        out: List[Dict[str, Any]] = []
        for row in rows:
            name = re.search(r'(?s)<h3 class="em-item-title">\s*<a href="([^"]+)">(.*?)</a>', row)
            when = re.search(r"(\d\d)/(\d\d)/(20\d\d)(?: - (\d\d)/(\d\d)/(20\d\d))?", plain(row))
            if not name or not when:
                continue
            start = f"{when[3]}-{when[2]}-{when[1]}"
            end = f"{when[6]}-{when[5]}-{when[4]}" if when[4] else start
            if end < today.isoformat():
                continue
            if "/categories/eso-event/" not in row:
                self.left_out.append((start, end))
                continue
            title = re.sub(r'["\u201c\u201d]', "", plain(name[2])).strip()
            out.append({"title": title if start[:4] in title else f"{title} ({start[:4]})", "booking_url": name[1], "start_date": start, "end_date": end})
        for year in range(today.year + (today.month > 6), today.year + 3):       # it is held in May
            url = f"{self.ROOT}/esoc{year}/"
            if url not in html:
                continue
            lines = page_lines(self.get(url + f"general-information/a-z-esoc-{year}/"))
            line = next((m for ln in lines for m in [re.fullmatch(rf"(\d+-\d+ \w+) 20\d\d: ESOC {year}", ln)] if m), None)
            start, end = days(f"{line[1]} {year}") if line else (None, None)
            lifted = re.search(r"embargo will be lifted on (\d+ \w+ 20\d\d)", plain(self.get(url + "abstracts/")))
            if not start or not lifted or days(lifted[1])[0] != start:
                self.unread.append(f"ESOC {year}: its days are not said clearly")
            elif end >= today.isoformat():
                out.append({"title": f"European Stroke Organisation Conference (ESOC) {year}", "booking_url": url, "start_date": start, "end_date": end, "main": True})
        return out

    def congress(self, shell: Dict[str, Any], html: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        url, year, lines = shell["page_url"], shell["start_date"][:4], page_lines(html)
        out["description"] = next((ln for ln in lines if ln.startswith("We are delighted to invite you to ESOC")), "")
        there = page_lines(self.get(f"{url}general-information/a-z-esoc-{year}/"))
        at, land = after(there, "Conference Venue"), re.search(rf"ESOC {year} in (\w+), (\w+)", out["description"])
        if at and re.fullmatch(r"\d{4} \w+", there[at + 2]):
            out["venue_name"], out["venue_address"] = there[at], f"{there[at + 1]}, {there[at + 2]}"
        if land:
            out["city"], out["region"] = land[1], land[2]
        out["organiser_url"] = fees = url + "registration/"
        return whole(self.tickets(self.get(fees), date.fromisoformat(shell["start_date"])), fees)

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        vat = re.search(r"excl\. VAT\. Registration fees are subject to (\d+) ?% \w+ VAT", plain(html))
        table = next((t for t in tables(html) if "ESO Member" in plain(t)), "")
        # one row names the same ticket twice ("Trainee Non-Member - Trainee Non-Member") at a third price: nobody can tell whose it is
        return rate_table(table, start, vat=int(vat[1]), skip=re.compile(r"(?i)^educational sessions|(\btrainee \(.+?\) non-member).+\1"), who=self.who) if vat else []

    @staticmethod
    def who(cell: str) -> str:
        name = plain(cell).replace(" \u2013 ", ", ")
        return "Registration for a Stroke Support Organization (SSO)" if name.startswith("Stroke Support") else name

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        out["description"] = about(lines)
        if "webinar" in shell["title"].lower():
            out["event_format"], out["event_type"] = "online", "workshop"
            page = self.ROOT + "/educational-webinars/"
            if "Participation is free and open to all for the live webinars" in plain(self.get(page)):
                return whole([tier(["All delegates"], 0.0, "EUR")], page)
        elif "Edinburgh Stroke Research Workshop" in shell["title"]:
            out["city"], out["region"] = "Edinburgh", "Scotland"
        return None


class EAHPBAExtractor(CongressReader):
    """A site made with a page builder; the browser cannot open it, an ordinary request can."""
    SOCIETY, SPECIALTY, ORGANISER = "E-AHPBA", "General Surgery", "European-African Hepato-Pancreato-Biliary Association"
    ROOT = "https://www.eahpbacongress.org"
    LISTING_URL = ROOT + "/"
    TITLE, FEES, VENUE = "E-AHPBA Congress {year}", ROOT + "/registration", LISTING_URL
    KNOWN = re.compile(r"\u20ac(?:425|375)|LMIC")

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        row = next((m for ln in page_lines(html) for m in [re.fullmatch(r"(\d+ ?[\u2013-] ?\d+ \w+ 20\d\d) \| (\w+) \| (\w+)", ln)] if m), None)
        return (*days(row[1]), row[2], row[3]) if row else (None, None, "", "")

    def words(self, lines: List[str]) -> str:
        at = next((i for i, ln in enumerate(lines) if ln.startswith("Join us for the")), None)
        return "" if at is None else f"{lines[at]} {lines[at + 1]}."

    def hall(self, lines: List[str]) -> Tuple[str, str]:
        at = next((i for i, ln in enumerate(lines) if i and re.match(r"(?i)congresspl.*\d{5} \w+", ln)), 0)
        name = lines[at - 1].replace("CC H Hamburg", "CCH Hamburg") if at else ""
        return (name, lines[at].title()) if at else ("", "")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        table = next((t for t in tables(html) if "inc VAT" in plain(t)), "")
        last = re.search(r"End of early registration (\d+ \w+ 20\d\d)", plain(self.get(self.ROOT + "/important-dates")))
        until, out = days(last[1])[0] if last else None, []
        for r in event_site._grid(table)[1:]:
            row, price = re.fullmatch(r"(.+?) - (Early bird|Standard)", plain(r[0])), amount(r[-1], "EUR")
            if row and row[1].startswith("LMIC"):
                continue                                         # both its prices stand in one cell, the next cell is empty
            if not row or price is None:
                return []
            early = row[2] == "Early bird"
            out.append(tier([re.sub(r"^Allied Heath Professionals?$", "Allied Health Professional", row[1]), row[2], "incl. VAT"], price, "EUR", early, until if early else None))
        return out


class ECCNExtractor(CongressReader):
    """The congress of the neurophysiology federation's European chapter, on a part of the federation's site."""
    SOCIETY, SPECIALTY, ORGANISER = "ECCN", "Neurology", "Europe, Middle East and Africa Chapter of the International Federation of Clinical Neurophysiology"
    LISTING_URL = "https://eccn.ifcn.info/"
    TITLE, FEES = "European Congress of Clinical Neurophysiology (ECCN) {year}", LISTING_URL + "registration/register-for-eccn"
    KNOWN = re.compile(r"(?i)^\u20ac (?:60|80|120|160|180|240|360)$|sponsor|exhibitor|gala|teaching course|workshop|cancel|refund|administrat")

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        return day_first(html, event, r"Congress Registration OPEN")

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        row = next((m for ln in page_lines(html) for m in [re.fullmatch(r"([A-Z]\w+), ([A-Z]\w+) (\d+-\d+ \w+ 20\d\d)", ln)] if m), None)
        return (*days(row[3]), row[1], row[2]) if row else (None, None, "", "")

    def words(self, lines: List[str]) -> str:
        return next((ln for ln in lines if ln.startswith("On behalf of the Organising Committee")), "")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        table = next((t for t in tables(html) if "Delegate" in plain(t)), "")
        return rate_table(table, start, skip=re.compile(r"(?i)sponsor|exhibitor"))


class PReSExtractor(CongressReader):
    SOCIETY, SPECIALTY, ORGANISER = "PReS", "Rheumatology", "Paediatric Rheumatology European Society"
    ROOT = "https://www.pres.eu"
    LISTING_URL = ROOT + "/pres2027/"
    TITLE, FEES, VENUE = "PReS Congress {year}", LISTING_URL + "registration.html", LISTING_URL + "congress-information.html"
    KNOWN = re.compile(r"(?i)dinner|cancel|refund|administrat|name change|group")

    def words(self, lines: List[str]) -> str:
        return f"The yearly congress of the {self.ORGANISER}."          # its pages say nothing about it but the day and the hall

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        row = re.search(r"PReS 20\d\d Congress (\d+ \w+) - (\d+ \w+ 20\d\d)", plain(html))
        start, end = (days(f"{row[1]} {row[2][-4:]}")[0], days(row[2])[0]) if row else (None, None)
        at = re.search(r"Congress will take place at the .+?, (\w+), (\w+)\.", plain(self.get(self.VENUE)))
        return start, end, at[1].replace("\u0130", "I") if at else "", at[2] if at else ""

    def hall(self, lines: List[str]) -> Tuple[str, str]:
        at = next((m for ln in lines for m in [re.search(r"Congress will take place at the (.+?),", ln)] if m), None)
        return (at[1], "") if at else ("", "")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        got = next((got for t in tables(html) if "\u20ac" in plain(t) or "EUR" in plain(t) for got in [rate_table(t, start)] if got), [])
        patient = "Patient / ENCA / Patient organization representative"
        return renamed(got, {patient: patient + " registration"})


class EFCSExtractor(CongressReader):
    """The society's site only announces its congress, which has a site of its own; the prices stand on the booking form."""
    SOCIETY, SPECIALTY, ORGANISER = "EFCS", "Pathology", "European Federation of Cytology Societies"
    LISTING_URL = "https://cytology2027.eu/"
    TITLE, VENUE = "European Congress of Cytology {year}", LISTING_URL + "city-of-porto/"
    FEES = "https://form.adriacongrex.online/registration-form-47th-european-congress-of-cytology-porto-10-13-october-2027"
    KNOWN = re.compile(r"(?i)hotel|dinner|cancel|refund|declare")

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        said = re.search(r"to (\w+) for the \d+\w\w European Congress of Cytology, taking place from (?:\w+ )?(\d+) to (?:\w+ )?(\d+ \w+ 20\d\d)", plain(html))
        return (*days(f"{said[2]} - {said[3]}"), said[1], "Portugal" if said[1] == "Porto" else "") if said else (None, None, "", "")

    def words(self, lines: List[str]) -> str:
        return next((ln for ln in lines if "European Congress of Cytology, taking place" in ln), "")

    def hall(self, lines: List[str]) -> Tuple[str, str]:
        name = next((m[1] for ln in lines for m in [re.search(r"20\d\d at the (.+? Congress Centre)", ln)] if m), "")
        return name, ""

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        lines = page_lines(html)
        a = after(lines, "REGISTRATION FEES")
        b = next((i for i, ln in enumerate(lines) if ln.startswith("Slide seminars")), 0)
        first = next((i for i, ln in enumerate(lines[a:b], a) if ln.startswith("Delegate")), 0)
        said = " ".join(lines[a:first])
        when = re.fullmatch(r"Early Bird from [\w ]+ to (\w+ \d+\w* 20\d\d) Regular Fee from ([\w ]+?) to (\w+ \d+\w* 20\d\d) From (\w+ \d+\w* 20\d\d) and onsite", said)
        if not first or not when:
            return []
        until = day_in(when[1], start)
        tax = "incl. 23% VAT" if "23% VAT (tax)" in lines[b:] else ""
        return renamed(line_table(lines[first:b], [("Early", True, until.isoformat() if until else None), (f"Until {when[3]}", False, None), (f"From {when[4]} and onsite", False, None)], tail=tax), {"Cytotechnologist": "Cytotechnologist registration"})


class ECTMIHExtractor(CongressReader):
    """The federation's own site opens no events page of its own; its congress has this site."""
    SOCIETY, SPECIALTY, ORGANISER = "FESTMIH", "Infectious Disease", "Federation of European Societies for Tropical Medicine and International Health"
    LISTING_URL = "https://ectmih2027.eu/"
    TITLE, FEES, VENUE = "European Congress on Tropical Medicine and International Health (ECTMIH) {year}", LISTING_URL + "registration/", LISTING_URL + "general-information/"
    KNOWN = re.compile(r"(?i)academy|travel grant|dinner|cancel|refund")
    KNOWN_EVENTS = re.compile(r"(?i)EDCTP|ESCMID|academy")         # other bodies' meetings it recommends

    def words(self, lines: List[str]) -> str:
        return next((ln for ln in lines if ln.startswith("The European Congress on Tropical Medicine")), "")

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        row = next((m for ln in page_lines(html) for m in [re.fullmatch(r"(\w+), (\w+) \| (\d+-\d+ \w+ 20\d\d)", ln)] if m), None)
        return (*days(row[3]), row[1], row[2]) if row else (None, None, "", "")

    def hall(self, lines: List[str]) -> Tuple[str, str]:
        at = after(lines, "Venue")
        while at and at < len(lines) - 1 and "Centre" not in lines[at]:
            at += after(lines[at:], "Venue") or len(lines)
        return (lines[at], re.sub(r"\s+", " ", lines[at + 1])) if 0 < at < len(lines) - 1 else ("", "")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        lines = page_lines(html)
        a, b = after(lines, "Registration Fees\u200b") or after(lines, "Registration Fees"), after(lines, "Daily Tickets\u200b") or after(lines, "Daily Tickets")
        if not a or not b or lines[a] != "VAT Included" or lines[b] != "VAT Included":
            return []
        early = day_in(next((ln for ln in lines[a:b] if ln.startswith("Until")), ""), start)
        heads = {"Early Bird": ("Early bird", True, early.isoformat() if early else None), "Regular": ("Regular", False, None), "Late Registration": ("Late", False, None)}
        names = {"LMICs Member": "Member from a low- or middle-income country"}
        full, daily = rate_lines(lines[a:b], heads, names=names), rate_lines(lines[b:], heads, group="Daily ticket", names=names)
        return [dict(t, tier_label=t["tier_label"] + " \u00b7 incl. VAT") for t in full + daily] if len(full) == 15 else []


class ESSOExtractor(CongressReader):
    """Its courses are on the society's site, the congress has its own; the course list is the listing."""
    SOCIETY, SPECIALTY, ORGANISER = "ESSO", "Surgical Oncology", "European Society of Surgical Oncology"
    ROOT = "https://www.essoweb.org"
    LISTING_URL = ROOT + "/courses/"
    SOURCE_TYPE = "listing"
    CONGRESS = "https://esso46.essoweb.org/"
    ABOUT_ON_PAGE = False
    KNOWN = re.compile(r"(?i)abstract submission will open|CME vs |administrative fee|cancel|refund|hotel|night|single room|double room|breakfast")
    KNOWN_EVENTS = re.compile(r"(?i)waiting list|\bfull\b|oesophagectomy|exam|EBSQ|webinar")

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """Only the congress takes abstracts."""
        return one_year(event, html) if "Congress" in str(event.get("conference_name")) and "esso4" in url else ""

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        for url in dict.fromkeys(a for _t, a in links(html, self.LISTING_URL) if re.search(r"/courses-and-webinars/[^/]+/$", a)):
            lines = page_lines(self.get(url))
            at = next((i for i, ln in enumerate(lines) if re.fullmatch(r"\d\d(?:\.\d\d)?-\d\d\.\d\d\.20\d\d", ln)), 0)
            state = next((ln[8:] for ln in lines if ln.startswith("Status: ")), "")
            if not at:
                if state:
                    self.unread.append(f"course without a day: {url}")
                continue
            row = re.fullmatch(r"(\d\d)(?:\.(\d\d))?-(\d\d)\.(\d\d)\.(20\d\d)", lines[at])
            start, end = f"{row[5]}-{row[2] or row[4]}-{row[1]}", f"{row[5]}-{row[4]}-{row[3]}"
            if end < today.isoformat():
                continue
            if state in ("Full", "Closed", "Waiting list") or "Application is now closed." in lines:
                self.left_out.append((start, end))
                continue
            title = lines[0].split(" | ")[0]
            city, _, country = lines[at + 1 + (lines[at + 1] == "Where")].partition(", ")
            out.append({"title": f"{title} ({row[5]})", "booking_url": url, "source_url": f"{url}#{start[:7]}", "start_date": start, "end_date": end,
                        "city": city, "country": re.sub(r"^The ", "", country)})
        home = page_lines(self.get(self.CONGRESS))
        at = next((i for i, ln in enumerate(home) if re.fullmatch(r"\d+-\d+ \w+ 20\d\d", ln)), 0)
        if at:
            start, end = days(home[at])
            city, _, country = home[at + 1].partition(", ")
            out.append({"title": f"ESSO Congress {start[:4]}", "booking_url": self.CONGRESS, "start_date": start, "end_date": end, "city": city, "country": country, "main": True})
        else:
            self.unread.append("ESSO congress: its days were not read")
        return out or None

    def congress(self, shell: Dict[str, Any], html: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        out["description"] = next((ln for ln in lines if ln.startswith("On behalf of the European Society")), "")
        out["organiser_url"] = fees = self.CONGRESS + "registration/"
        page = page_lines(self.get(fees))
        starts = [i for i, ln in enumerate(page) if ln == "Early fees"]
        if len(starts) != 2 or page[starts[0] - 2:starts[0]] != ["Members", "Non-Members"]:
            return None
        start, tiers = date.fromisoformat(shell["start_date"]), []
        for who, a, b in (("ESSO member", starts[0], starts[1]), ("Non-member", starts[1], len(page))):
            last = day_in(page[a + 1], start)
            heads = {"Early fees": ("Early", True, last.isoformat() if last else None), "Standard fees": ("Standard", False, None), "Late & Onsite fees": ("Late and onsite", False, None)}
            tiers += rate_lines(page[a:b], heads, group=who, names={"Physicians Reduced": "Physicians, reduced rate"})
        # the day ticket stands under the last period, but it has one price
        tiers = [dict(t, tier_label=t["tier_label"].replace(" \u00b7 Late and onsite", "")) if "One day registration" in t["tier_label"] else t for t in tiers]
        return whole(tiers, fees) if len(tiers) == 20 else None

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        at = next((i for i, ln in enumerate(lines) if re.fullmatch(r"Level \d", ln)), 0)
        out["description"], out["event_type"] = next((ln for ln in lines[at:] if len(ln) > 100), "") if at else "", "course"
        a, b = after(lines, "Registration fees"), next((i for i, ln in enumerate(lines) if ln.startswith("Before applying, please read")), 0)
        v = next((i + 1 for i, ln in enumerate(lines) if i > b and ln == "Venue"), 0)
        there = lines[v:next((i for i, ln in enumerate(lines[v:], v) if ln == "accommodation"), v)] if v else []
        if there and there[0] != "TBC":
            two = there[0].endswith(")") and re.search(r"20\d\d\)$", there[0])                   # "Theoretical part (3 and 5 February 2027)": two places
            there = there[1:next((i for i, ln in enumerate(there) if i and re.search(r"20\d\d\)$", ln)), None)] if two else there
            digits = next((i for i, ln in enumerate(there) if re.search(r"\d", ln)), len(there))
            out["venue_name"], out["venue_address"] = ", ".join(there[:max(1, min(digits, 2))]), ", ".join(there[max(1, min(digits, 2)):]) if len(there) > 1 else ""
            if len(there) == 1 and " \u2013 " in there[0]:
                out["venue_name"], out["venue_address"] = there[0].split(" \u2013 ", 1)
        if not a or not b or lines[a:a + 2] != ["For members", "For non-members"]:
            return None
        return whole(self.course_fees(lines[a + 2:b]), url)

    @staticmethod
    def course_fees(rows: List[str]) -> List[Dict[str, Any]]:
        """Name, price and sometimes a note ("Online", "Partial attendance: theoretical part only") for each ticket. Tickets without
        "Member" in the name come as two equal blocks, the members' first."""
        got: List[Tuple[str, float, str]] = []
        for i, ln in enumerate(rows):
            price = amount(ln, "EUR")
            if price is not None and i:
                note = rows[i + 1] if i + 1 < len(rows) and (i + 2 >= len(rows) or amount(rows[i + 2], "EUR") is None) else ""
                got.append((re.sub(r"(?i) fee$", "", rows[i - 1]), price, note))
        if len(got) < 2 or len(got) % 2:
            return []
        half = len(got) // 2
        named = all(re.search(r"(?i)member", n) for n, _p, _t in got)
        if not named and [n for n, _p, _t in got[:half]] != [n for n, _p, _t in got[half:]]:
            return []
        out = []
        for i, (name, price, note) in enumerate(got):
            who = re.sub(r"(?i)^non-member$", "Non-member", re.sub(r"^ESSO Member$", "ESSO member", name)) if named else "ESSO member" if i < half else "Non-member"
            out.append(tier([who, "" if named else name, note.replace("&", "and")], price, "EUR"))
        return out
