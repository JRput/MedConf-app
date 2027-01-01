"""Where other organisers sell the tickets of events that a society's calendar only announces: the calendar names the days, the
price stands on the organiser's page. Each site here was looked at by hand and has a reader of its own; a site that is not here is
not read, and `self_check.unopened_fees` names the link. A price counts only where that page shows the event's own days."""
from __future__ import annotations

import re
from datetime import date
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple
from urllib.parse import urljoin

from . import event_site
from .event_site import page_lines, plain, tier
from .main_list_1 import ld_events, links


class Sold(NamedTuple):
    tiers: List[Dict[str, Any]]
    url: str
    full: str = ""                                                # the line that says these days are fully booked


Open = Callable[..., str]                                        # open(url) or open(url, "text that is there once the page is drawn")
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")


def _price(text: str, currency: str) -> Optional[float]:
    got = event_site._price(text, currency)
    return got[0] if got and got[1] == currency else None


def _on_page(text: str, start: date) -> bool:
    """The first day of the event, however it is written: "9 Feb 2027", "March 1 - 2, 2027", "12th May 2027"."""
    month = start.strftime("%B")
    mon = rf"(?:{month}|{month[:3]})"
    return bool(re.search(rf"(?i)\b{start.day}(?:st|nd|rd|th)?(?: ?[-\u2013] ?\d+)? ?(?:st|nd|rd|th)? {mon} {start.year}\b|\b{mon} {start.day}(?: ?[-\u2013] ?(?:{'|'.join(_MONTHS)})?[a-z]* ?\d+)?, {start.year}\b", text))


def _sorg(open_: Open, url: str, start: date, title: str) -> Optional[Sold]:
    lines = page_lines(open_(url))
    if not any(ln.startswith("Date: ") and _on_page(ln, start) for ln in lines) or "Course fee" not in lines:
        return None
    out: List[Dict[str, Any]] = []
    name = ""
    for ln in lines[lines.index("Course fee") + 1:][:20]:
        if ln.startswith(("*", "Organi")):
            break
        one = re.fullmatch(r"(.+?) \u2013 ([\d,.]+ ?\u20ac)", ln)
        amount = _price(one[2] if one else ln, "EUR")
        if amount is None:
            if name:
                return None                                      # two names and no price between them: not the list we know
            name = ln.rstrip(":")
            continue
        label = one[1] if one else name
        until = re.search(r"\((?:discount )?until ([A-Z][a-z]+) (\d+), (20\d\d)\)", label)
        last = date(int(until[3]), _MONTHS.index(until[1][:3].lower()) + 1, int(until[2])).isoformat() if until else None
        label = re.sub(r"(?i) fee$", "", re.sub(r"\s*\(.*\)$", "", label))
        out.append(tier([label], amount, "EUR", label.lower().startswith("early"), last))
        name = ""
    return Sold(out, url) if out and not name else None


def _greater_manchester(open_: Open, url: str, start: date, title: str) -> Optional[Sold]:
    for table in event_site._TABLE_RE.findall(open_(url)):
        for row in event_site._grid(table):
            cells = [plain(c) for c in row]
            if len(cells) >= 4 and cells[0] == start.strftime("%d/%m/%Y") and _price(cells[3], "GBP"):
                return Sold([tier(["Course fee"], _price(cells[3], "GBP") or 0, "GBP")], url)
    return None


def _medico_legal(open_: Open, url: str, start: date, title: str) -> Optional[Sold]:
    url = "https://nationalmedicolegalconference.com/delegate-pass"
    lines = page_lines(open_(url, 'text="Select Your Pass"'))
    if not any(_on_page(ln, start) for ln in lines):
        return None
    out = []
    for i, ln in enumerate(lines):
        net = re.fullmatch(r"\u00a3([\d,]+) ?\+ ?VAT", ln)
        if net and i > 1:
            out.append(tier([lines[i - 2], "incl. 20% VAT"], round(float(net[1].replace(",", "")) * 1.2, 2), "GBP"))
    return Sold(out, url) if out and all("Pass" in t["tier_label"] for t in out) else None


def _surgcompdent(open_: Open, url: str, start: date, title: str) -> Optional[Sold]:
    url = "https://surgcompdent.com/"
    lines = page_lines(open_(url, 'text="Register Interest"'))
    a = next((i for i, ln in enumerate(lines) if ln.lower() == f"{start.year} course dates"), -1)
    listed = lines[a + 1:a + 12] if a >= 0 else []
    if not any(m.upper() == start.strftime("%b").upper() and d == str(start.day) for m, d in zip(listed, listed[1:])):
        return None
    net = re.search(r"\u00a3([\d,]+) ex VAT", " ".join(lines[a:a + 16]))
    return Sold([tier(["Course fee", "incl. 20% VAT"], round(float(net[1].replace(",", "")) * 1.2, 2), "GBP")], url) if net else None


def _royal_marsden(open_: Open, url: str, start: date, title: str) -> Optional[Sold]:
    """Its study days: a list of all of them, a page for each, the ticket kinds on ti.to."""
    if url.rstrip("/").endswith("/studydays"):
        words = set(re.findall(r"[a-z]{4,}", title.lower()))
        day = f"{start.day:02d} {start:%B %Y}"
        for item in re.findall(r"(?s)<li>\s*<h2>.*?</li>", open_(url)):
            link = re.search(r'(?s)<h2><a href="([^"]+)"[^>]*>(.*?)</a>', item)
            if link and re.search(rf"Start: \d\d:\d\d, {day}", plain(item)) and len(words & set(re.findall(r"[a-z]{4,}", plain(link[2]).lower()))) >= max(1, 0.5 * len(words)):
                url = urljoin(url, link[1])
                break
        else:
            return None
    page = open_(url)
    lines = page_lines(page)
    text = " ".join(lines)
    if not re.search(rf"Start: \d\d:\d\d, {start.day:02d} {start:%B %Y}", text):
        return None
    shop = next((u for _t, u in links(page, url) if re.match(r"https?://(?:www\.)?ti\.to/", u)), "")
    if shop:
        sold = page_lines(open_(shop))
        if any(_on_page(ln, start) for ln in sold):
            got = [(sold[i - 1], _price(ln, "GBP")) for i, ln in enumerate(sold) if i and _price(ln, "GBP")]
            if got:
                return Sold([tier([name], amount or 0, "GBP") for name, amount in got], shop)
    fee = re.search(r"Price: (\u00a3[\d,.]+)", text)
    amount = _price(fee[1].rstrip("."), "GBP") if fee else None
    return Sold([tier(["Standard rate"], amount, "GBP")], url) if amount else None          # "£0.00" stands there until the price is set


def _aortic_summit(open_: Open, url: str, start: date, title: str) -> Optional[Sold]:
    url = "https://easummit.org.uk/registration"
    page = open_(url)
    lines = page_lines(page)
    vat = "incl. 20% VAT" if any("All prices in GBP, inclusive of 20% VAT" in ln for ln in lines) else ""
    if not any(_on_page(ln, start) or re.fullmatch(rf"{start.day}\u2013\d+ {start:%B %Y}", ln) for ln in lines):
        return None
    for table in event_site._TABLE_RE.findall(page):
        grid = [[plain(c) for c in row] for row in event_site._grid(table)]
        until = re.search(r"Early bird \d+ \w+ 20\d\d \u2013 (\d+) (\w{3})\w* (20\d\d)", " ".join(grid[0])) if grid else None
        if not until or [c for c in grid[0][2:]] != ["Standard", "Late"]:
            continue
        last, out = date(int(until[3]), _MONTHS.index(until[2].lower()) + 1, int(until[1])).isoformat(), []
        for row in grid[1:]:
            amounts = [_price(c, "GBP") for c in row[1:]]
            if len(row) != 4 or None in amounts:
                return None
            if "Sponsor Representative" not in row[0]:           # an extra badge for a sponsor, not a ticket on sale
                out += [tier([row[0], name], amount or 0, "GBP", name == "Early Bird", last) for name, amount in zip(("Early Bird", "Standard", "Late"), amounts)]
        return Sold([dict(t, tier_label=f"{t['tier_label']} \u00b7 {vat}") if vat else t for t in out], url)
    return None


def _cardiac_ct(open_: Open, url: str, start: date, title: str) -> Optional[Sold]:
    url, out = "https://cardiacctacademy.com/register", []
    lines = page_lines(open_(url))
    for i, ln in enumerate(lines[:-3]):
        amount = _price(lines[i + 1], "GBP")
        if amount and re.search(rf"next course is from {start.day}\b.* {start:%B %Y}", " ".join(lines[i + 2:i + 4])):
            out.append(tier([re.sub(r" CT Academy$", "", ln)], amount, "GBP"))
    return Sold(out, url) if out else None


def _kalsi(open_: Open, url: str, start: date, title: str) -> Optional[Sold]:
    """Each course on offer: its price ("\u00a33,700 or 4 monthly payments of \u00a3930"), then its name with the days."""
    lines = page_lines(open_(url))
    for fee, name in zip(lines, lines[1:]):
        whole_fee = re.match(r"(\u00a3[\d,]+)(?: or \d+ monthly payments of \u00a3[\d,]+)?$", fee)
        if whole_fee and _on_page(name, start):
            return Sold([tier(["Course fee"], _price(whole_fee[1], "GBP") or 0, "GBP")], url)
    return None


def _papworth(open_: Open, url: str, start: date, title: str) -> Optional[Sold]:
    """The tickets on sale now: a name, then its price ("\u00a3 160.00"). The day stands without its year, which the page gives elsewhere."""
    lines = page_lines(open_(url))
    if f"{start:%d. %B} @ " not in " ".join(lines) + " " or f"{start.year}" not in " ".join(lines) or "Tickets" not in lines:
        return None
    out = []
    rest = lines[lines.index("Tickets") + 1:]
    for name, sign, fee in zip(rest, rest[1:], rest[2:]):
        if name == "Event Cost":
            break
        amount = _price("\u00a3" + fee, "GBP") if sign == "\u00a3" else None
        if amount:
            kind, _, who = name.partition(" \u2013 ")
            out.append(tier([who or kind, kind.capitalize() if who else ""], amount, "GBP"))
    return Sold(out, url) if out else None


def _paediatric_glaucoma(open_: Open, url: str, start: date, title: str) -> Optional[Sold]:
    """"Registration Rates" are the early ones (its notice calls them so, without a last day); the later ones stand below as "Standard"."""
    url = "https://www.ukpgs.org.uk/register"
    text = " ".join(page_lines(open_(url)))
    now = re.search(r"Registration Rates Trainee Grade = (\u00a3\d+) Consultant Grade = (\u00a3\d+)", text)
    later = re.search(r"Standard registration rate: Consultant = (\u00a3\d+), Trainee level = (\u00a3\d+)", text)
    if not now or not later or not _on_page(text, start):
        return None
    rows = (("Trainee grade", now[1], later[2]), ("Consultant grade", now[2], later[1]))
    return Sold([t for who, a, b in rows for t in (tier([who, "Early Bird"], _price(a, "GBP") or 0, "GBP", True), tier([who, "Standard"], _price(b, "GBP") or 0, "GBP"))], url)


def _humanitix(open_: Open, url: str, start: date, title: str) -> Optional[Sold]:
    """Its pages carry the whole ticket list for search engines; the visible page only says "Register"."""
    event = next((e for e in ld_events(open_(url)) if (e.get("startDate") or "")[:10] == start.isoformat()), None)
    out, now = [], date.today().isoformat()
    for o in (event or {}).get("offers") or []:
        name = plain(event_site._html.unescape(o.get("name") or ""))
        if o.get("@type") != "Offer" or not name or re.search(r"(?i)dinner|lunch|donation", name) or "SoldOut" in (o.get("availability") or ""):
            continue
        last = (o.get("availabilityEnds") or "")[:10]
        if (last and last < now) or not isinstance(o.get("price"), (int, float)):      # no longer on sale
            continue
        early = bool(re.search(r"(?i)early[ -]?bird", name))
        name = re.sub(r"(?i)\s*-?\s*early[ -]?bird\s*", "", name)
        out.append(tier([name, "Early Bird"] if early else [name], float(o["price"]), o["priceCurrency"], early, last or None if early else None))
    return Sold(out, url) if out else None


def _trybooking(open_: Open, url: str, start: date, title: str) -> Optional[Sold]:
    """It names the dearest and the cheapest ticket only; the list with the names opens after a day is chosen."""
    page = open_(url)
    event = next((e for e in ld_events(page) if isinstance(e.get("offers"), dict) and e["offers"].get("lowPrice")), None)
    if not event or start.isoformat() not in re.findall(r'"(?:first|last)SessionEventStartDate":"(\d{4}-\d\d-\d\d)T', page):
        return None
    low, high, money = float(event["offers"]["lowPrice"]), float(event["offers"].get("highPrice") or 0), event["offers"]["priceCurrency"]
    return Sold([tier(["Lowest ticket price" if high > low else "Ticket"], low, money)] + ([tier(["Highest ticket price"], high, money)] if high > low else []), url)


SELLERS: Tuple[Tuple[str, Callable[[Open, str, date, str], Optional[Sold]]], ...] = (
    (r"https://www\.sorg-group\.com/en/courses/(?!webschool)[a-z0-9]", _sorg),
    (r"https://eshop\.greatermanchester\.ac\.uk/short-courses/", _greater_manchester),
    (r"https://nationalmedicolegalconference\.com", _medico_legal),
    (r"https://(?:www\.)?surgcompdent\.com", _surgcompdent),
    (r"https://www\.royalmarsden\.nhs\.uk/(?:studydays|HNTOncology)", _royal_marsden),
    (r"https://(?:www\.)?easummit\.org\.uk", _aortic_summit),
    (r"https://www\.ukpgs\.org\.uk", _paediatric_glaucoma),
    (r"https://www\.amardipkalsi\.co\.uk/", _kalsi),
    (r"https://online\.royalpapworth\.nhs\.uk/event/", _papworth),
    (r"https://cardiacctacademy\.com", _cardiac_ct),
    (r"https://events\.humanitix\.com/[a-z0-9]", _humanitix),
    (r"https://www\.trybooking\.com/(?:au|nz|uk)/event/\d", _trybooking),
)


def ask(open_: Open, urls: List[str], start: str, title: str) -> Tuple[Optional[Sold], str]:
    """(what the first of these links that leads to a known seller sells, the seller's link that gave no price)."""
    asked = ""
    for url in dict.fromkeys(urls):
        reader = next((r for at, r in SELLERS if re.match(at, url)), None)
        if reader:
            got = reader(open_, url, date.fromisoformat(start), title)
            if got and got.tiers:
                return got, ""
            if not url.endswith("/studydays"):                   # a list: days that are not on it yet are no failed read
                asked = asked or url
    return None, asked
