"""British Geriatrics Society (bgs.org.uk, Drupal). `/events` shows every upcoming event as one card with a start and an end
date. Each event page has a header (title, location link, "Register for Event"), a "Venue:" line and a "Cost to attend" table
with a member and a non-member price per day, VAT included. The same table is repeated under "FAQs"; only the first is read.
"10% early bird" is a rule without a printed price, so no early price is stored."""
import re
from datetime import date
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

from . import event_site
from .event_site import FeeRead, plain
from .society_reader import SocietyReader, fee_grid, span, tables, whole

ROOT = "https://www.bgs.org.uk"


def _day(block: str, which: str) -> Optional[str]:
    m = re.search(rf'(?is){which}-date-time-wrapper">\s*<div class="day">(\d+)</div>\s*<div class="month">(\w+)</div>\s*<div class="year">(\d+)<', block)
    return span(f"{m[1]} {m[2]} {m[3]}")[0] if m else None


def category(cell: str) -> str:
    """'Senior Doctors / Consultants and equivalent ... / Cost per day ...' -> the first line(s) that name who pays."""
    head = re.split(r"(?i)<ul\b", cell)[0]
    lines = [plain(x) for x in re.split(r"(?i)<br\s*/?>|</p>|</div>", head) if plain(x)]
    first = re.sub(r"(?i)^(?:standard|registration|subsidised|student & retired) rate:\s*(?:standard ticket price)?\s*", "", lines[0]) if lines else ""
    first = (first or (lines[1] if len(lines) > 1 else "")).replace("( ", "(").replace("Students/ Retired", "Students / Retired")
    # a second line is an explanation ("Specialty Doctors, Registrars, ...") unless it is a group of its own
    return first + (" / Healthcare Professionals" if lines[1:2] == ["Healthcare Professionals"] else "")


class BGSExtractor(SocietyReader):
    SOCIETY, SPECIALTY, ORGANISER = "BGS", "Geriatric Medicine", "British Geriatrics Society"
    LISTING_URL = ROOT + "/events"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        cards = [c for c in re.split(r"(?=<div data-history-node-id=)", html) if "node--type-event" in c[:400]]
        out = []
        for c in cards:
            link = re.search(r'(?is)<a href="([^"#?]+)" class="card-link">', c)
            title = re.search(r"(?is)<h2[^>]*>(.*?)</h2>", c)
            if link and title and _day(c, "start"):
                out.append({"title": plain(title[1]), "booking_url": urljoin(ROOT, link[1]), "start_date": _day(c, "start"),
                            "end_date": _day(c, "end") or _day(c, "start")})
        return out if cards else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"] = self.ORGANISER
        full = re.search(r"(?is)<h1[^>]*>(.*?)</h1>", html)                    # the listing cuts long titles short
        if full and plain(full[1]).startswith(shell["title"].rstrip(". ")):
            out["conference_name"] = plain(full[1])
        summary = re.search(r"(?is)field--name-civi-event-summary[^>]*>(.*?)</div>", html)
        if summary and len(plain(summary[1])) >= 50:
            out["description"] = plain(summary[1])
        body = re.split(r"(?i)>\s*Related Events\s*<", html)[0]
        text = " ".join(event_site.page_lines(body))
        if re.search(r"(?i)\bwebinar\b", shell["title"]):
            out["event_format"] = "online"
        else:
            out["event_format"] = "hybrid" if re.search(r"(?i)in[- ]person (?:or|and) online", text) else "in_person"
            link = re.search(r'(?is)field--name-field-location-link.*?<a\b[^>]*>(.*?)</a>', body)
            line = re.search(r"(?is)Venue:\s*((?:<[^>]+>|[^<]){3,400}?)</h\d>", body)
            named = [plain(m[1]) for m in (link, line) if m]
            # "IET, Austin Court" in the header, "IET Austin Court, Birmingham" in the text: the one that ends in a city
            best = next((v for v in named if re.search(r",\s*(?!Austin Court)[A-Z][a-z]+$", v)), named[0] if named else "")
            m = re.match(r"^(.*?),?\s+(\w+)$", best)
            if m:
                out["venue_name"], out["city"] = m[1].strip(" ,"), m[2]
        reg = re.search(r'(?is)href="(/confirm-career-stage\?event_id=\d+)"', body)
        if reg:
            out["organiser_url"] = urljoin(ROOT, reg[1])
        matrix = body.find("event-pricing-matrix")
        found = tables(body[matrix:])[:1] if matrix > 0 else []
        tiers = fee_grid(found[0], date.fromisoformat(shell["start_date"]), "GBP", category) if found else []
        for t in tiers:
            t["tier_label"] = re.sub(r"\s+Fee per day$", "" if out["event_format"] == "online" else " \u00b7 Per day", t["tier_label"])
        return whole(tiers, url)

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """`/abstracts` is one table of closing dates for every BGS meeting: the nightly abstract reader gets this meeting's row
        only, found by the meeting's day, or nothing. Other pages pass through."""
        if not url.rstrip("/").endswith("bgs.org.uk/abstracts"):
            return html
        for t in tables(html):
            for r in event_site._grid(t):
                cells = [plain(c) for c in r]
                day = str(event.get("start_date"))[:10]                        # the table may leave the meeting's year out
                if len(cells) == 6 and span(cells[4] if re.search(r"20\d\d", cells[4]) else f"{cells[4]} {day[:4]}")[0] == day:
                    name = event.get("conference_name")
                    return f"<title>{name}</title><h1>{name}</h1><p>Abstract closing date: {re.sub(r'(?i)^closes:', '', cells[2]).strip()}</p>"
        return ""
