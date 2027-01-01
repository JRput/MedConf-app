"""Masterlist v2, fifth round (priority 3): mostly small societies and regional groups. Each event has a page, or a line on one, where its
days stand in fixed words; `Ev` says where, and what more that page tells. An event whose days can no longer be read is reported, and
its town, hall and prices are taken only while they still stand on the page, so that next year's edition is not given this year's."""
import re
from collections import Counter
from datetime import date
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple

from . import event_site
from .europe_congresses import amount
from .event_site import FeeRead, page_lines, plain, tier
from .main_list_3 import days
from .sellers import ld_events
from .society_reader import day_in, in_reach, whole
from .world_list_1 import prices, us_days
from .world_societies import DrawnReader, mark, place


class Ev(NamedTuple):
    """`title`: "{year}" is filled in. `find`: where its days stand (group "when"; "month" or "end" when they stand apart). `at`: its page, when not the listing. `hall`, `address`,
    `city`: kept while they stand on its page or on `where`. `about`: how the sentence that describes it begins, on its page or on
    `about_at`. `fees`: the page with the prices, when not its own; the rest as in world_list_1.prices. `year`: what must stand on the fees page
    ("{year}" filled in), where it does not name the event's year more often than another. `book`: where to register. `lines`: all of them are found, or none is taken; an amount they do not name is flagged by the self-check."""
    title: str
    find: str
    at: str = ""
    city: str = ""
    hall: str = ""
    address: str = ""
    country: str = ""
    kind: str = ""
    form: str = ""
    about: str = ""
    about_at: str = ""
    where: str = ""
    fees: str = ""
    tables: Optional[Tuple[Optional[str], ...]] = None
    rows: str = ""
    periods: Tuple[Tuple[str, str], ...] = ()
    skip: str = ""
    upto: str = ""
    who: Callable[[str], str] = event_site.label
    year: str = ""
    book: str = ""
    currency: str = ""
    lines: Tuple[Tuple[str, ...], ...] = ()                               # prices in running text: (ticket, where its price stands: a pattern with one group, where given its last day: another)
    cpd: str = ""                                                         # where its CPD points stand, when not in the usual words (one group)
    offers: bool = False                                                  # its tickets stand in the page's data for search engines


def in_words(text: str, lines: Tuple[Tuple[str, ...], ...], start: date, currency: str) -> List[Dict[str, Any]]:
    """Tickets whose prices stand in running text, each found by a pattern of its own: all of them, or nothing."""
    out = []
    for name, find, *until in lines:
        m, by = re.search(find, text, re.M), re.search(until[0], text, re.M) if until else None
        said = re.sub(r"(?i)^(?:free|free of charge|no charge|complimentary)$", "0", m[1].strip()) if m else ""
        cost = amount(f"{currency} {said}" if re.fullmatch(r"\d[\d,]*(?:\.\d\d)?", said) else said, currency)
        said = re.sub(r"\b(\d\d?)[./](\d\d?)[./](?:20)?(\d\d)\b", lambda d: f"{int(d[1])} {date(2000, int(d[2]), 1):%B} 20{d[3]}", in_english(by[1])) if by else ""       # "31.12.26"
        last = day_in(said, start) or (us_days(said, start) or [None])[-1] if by else None
        if cost is None or until and not last:
            return []
        net = re.search(r"incl\. (\d+)% VAT", name)                                           # the page prints it without the VAT; the site shows prices with it
        cost = round(cost * (1 + int(net[1]) / 100), 2) if net else cost
        out.append(tier(name.split(" | "), cost, currency, bool(last) or "early" in name.lower(), last.isoformat() if last and last < start else None))
    return out


def on_offer(page: str, start: date) -> List[Dict[str, Any]]:
    """Every ticket a page names in its data for search engines; "until 5th February '27" in a name is its last day."""
    found = [e.get("offers") for e in ld_events(page) if str(e.get("startDate"))[:10] == start.isoformat()]
    out = []
    for o in (found[0] if len(found) == 1 and isinstance(found[0], list) else []):
        name = re.sub(r"\u2019(\d\d)\b|'(\d\d)\b", r"20\1\2", " ".join(plain(str(o.get("name") or "")).split()))
        by = re.search(r"(?i)\b(?:until|by|ends?) (?:midnight )?(?:on )?(\d\d?(?:st|nd|rd|th)? [a-z]+(?: 20\d\d)?)", name)
        last = day_in(by[1], start) if by else None
        if not name or o.get("price") in (None, "") or by and not last:
            return []
        out.append(tier([re.sub(r"(?i) (?:rate|price)? ?\b(?:until|by|ends?) .*$", "", name) if by else name], float(o["price"]), o.get("priceCurrency") or "GBP", bool(last) or "early" in name.lower(), last.isoformat() if last and last < start else None))
    return out


def about_year(html: str) -> int:
    """Of this year and the next four, the one a page's text names most often."""
    now = date.today().year
    said = Counter(y for y in re.findall(r"\b20\d\d\b", "\n".join(page_lines(html))) if now <= int(y) < now + 5)
    return int(said.most_common(1)[0][0]) if said else 0


_MONTHS = {m: n for n, said in enumerate(("janvier|januar|gennaio|enero|janeiro", "f\u00e9vrier|februar|febbraio|febrero|fevereiro", "mars|m\u00e4rz|marzo|mar\u00e7o", "avril|aprile|abril", "mai|maggio|mayo|maio", "juin|juni|giugno|junio|junho",
            "juillet|juli|luglio|julio|julho", "ao\u00fbt|agosto", "septembre|settembre|septiembre|setembro", "octobre|oktober|ottobre|octubre|outubro", "novembre|noviembre|novembro", "d\u00e9cembre|dezember|dicembre|diciembre|dezembro"), 1) for m in said.split("|")}
_ABROAD = re.compile(r"(?i)\b(\d{1,2})(?:er)?\.? (?:de )?(" + "|".join(_MONTHS) + r")\b(?: de(?= 20\d\d))?")


def in_english(text: str) -> str:
    """"31 janvier 2027", "5 de marzo de 2027" and "15/01/2027", "15.1.2027" (day first) with the English name of the month."""
    text = _ABROAD.sub(lambda m: f"{m[1]} {date(2000, _MONTHS[m[2].lower()], 1):%B}", text)
    return re.sub(r"(?<![\d/.])(\d\d?)([/.])(\d\d?)\2(20\d\d)\b", lambda m: f"{int(m[1])} {date(2000, int(m[3]), 1):%B} {m[4]}" if 0 < int(m[3]) < 13 else m[0], text)


def tidy(text: str) -> str:
    """Days as written by hand, made readable for `days`: "26 th April", "Saturday 26 and Sunday 27 June 2027", "8.00am, 23rd Sep, 2027 - 5.00pm, 25th Sep, 2027"."""
    text = re.sub(r"(?i)\b\d\d?(?:[.:]\d\d)? ?[ap]m\b,?", "", re.sub(r"(?<=\d) (?:al?|au|e|y|et) (?=\d)", " - ", in_english(" ".join(text.split()))))
    text = re.sub(r"(?<=\d)(st|nd|rd|th) of (?=[A-Z])", r"\1 ", text)
    text = re.sub(r"(?<=\d) (?=(?:st|nd|rd|th)\b)", "", text)
    text = re.sub(r"(?i)\b(?:mon|tues|wednes|thurs|fri|satur|sun)day,? ", "", text)
    text = re.sub(r"(?<=[a-z]), (?=20\d\d)", " ", text)
    return " ".join(re.sub(r"(?<=\d)(st|nd|rd|th)?(?: and | to | & )(?=\d)", r"\1 - ", text).split())


class Several(DrawnReader):
    DRAWN = re.compile(r"(?!)")                                           # set it for the pages that are filled in by scripts
    COUNTRY = "United Kingdom"
    EVENTS: Tuple[Ev, ...] = ()

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, seen = [], 0
        at = [e.at or self.LISTING_URL for e in self.EVENTS]
        for k, e in enumerate(self.EVENTS):
            page = html if at[k] == self.LISTING_URL else self.get(at[k])
            m = re.search(e.find, "\n".join(page_lines(page)), re.M)
            said = m.groupdict() if m else {}
            start, end = days(tidy(" ".join([said[k] for k in ("when", "month") if said.get(k)] + [f"- {said.get('end')}"] * bool(said.get("end")) + [str(said.get("year"))] * bool(said.get("year"))))) if m else (None, None)
            if not start:
                self.unread.append(f"no day read for {e.title} ({at[k]})")
                continue
            seen += 1
            if in_reach(start, today):
                title = e.title.format(year=start[:4], short=start[2:4])
                alone = at.count(at[k]) == 1 and at[k] != self.LISTING_URL and start[:4] in at[k]
                out.append({"title": title, "booking_url": at[k], "source_url": at[k] if alone else f"{at[k]}#{mark(e.title.format(year='', short='').strip(), start)}",
                            "start_date": start, "end_date": end, "ev": k})
        return out if seen else None

    def event(self, shell: Dict[str, Any]) -> Ev:
        return self.EVENTS[shell["ev"]]

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        e, start = self.event(shell), date.fromisoformat(shell["start_date"])
        self.ABOUT_ON_PAGE = False
        page = html or self.get(url)
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, e.book or url
        said = re.sub(r"\s+", " ", plain(page + (self.get(e.where) if e.where else ""))).lower()
        here = [x if x.split(",")[0].lower() in said else "" for x in (e.hall, e.address, e.city)]
        if e.form == "online":
            out["event_format"] = "online"
        else:
            place(out, here[0], e.city if here[2] or here[0] else "", e.country or self.COUNTRY)
            if here[1]:
                out["venue_address"] = e.address
            if e.form:
                out["event_format"] = e.form
        if e.kind:
            out["event_type"] = e.kind
        if e.about:
            out["description"] = next((ln for ln in page_lines(self.get(e.about_at) if e.about_at else page) if ln.startswith(e.about)), "")
        given = re.search(e.cpd, "\n".join(page_lines(page)), re.M) if e.cpd else None
        if given:
            out["cpd_points"], out["cpd_accredited"] = int(given[1]), True
            event_site.give_evidence(out, url, "own_page", given[0])
        if e.tables is None and not e.rows and not e.lines and not e.offers:
            return None
        paid = self.get(e.fees) if e.fees else page
        if not (e.year.format(year=start.year) in plain(paid) if e.year else about_year(paid) == start.year):
            self.unread.append(f"{e.title}: the page with the prices is not about {start.year} ({e.fees or url})")
            return None
        if e.fees:
            out["organiser_url"] = e.book or e.fees
        return whole(self.tickets(e, paid, start), e.fees or url)

    def tickets(self, e: Ev, page: str, start: date) -> List[Dict[str, Any]]:
        if e.offers:
            return on_offer(page, start)
        if e.lines:
            return in_words("\n".join(page_lines(page)), e.lines, start, e.currency or self.CURRENCY)
        if (e.country or self.COUNTRY) != "United States":
            page = in_english(page)
        got = prices(page, start, e.currency or self.CURRENCY, e.tables or ("",), re.compile(e.skip) if e.skip else None, e.who,
                      re.compile(e.rows, re.M) if e.rows else None, e.periods, e.upto)
        half = len(got) // 2
        return got[:half] if half and got[:half] == got[half:] else got                       # a page may carry its price list twice, for wide and narrow screens
