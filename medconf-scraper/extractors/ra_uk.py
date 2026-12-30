"""Regional Anaesthesia UK (ra-uk.org): the course list `/courses` (approved courses run by hospitals, each with a date tile, a
place and a "Book Now" link) and the society's own Annual Scientific Meeting under `/asm`.

RA-UK's course pages name one date and seldom a price. Where RA-UK links the course's own booking page, that page is read
for the last day and the fee, but only when it states the date RA-UK gives. The meeting page's heading still says "2026"
while its date line says 2027, so the title takes its year from the date."""
import re
from datetime import date
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin, urlparse

from . import event_site
from .event_site import FeeRead, page_lines, plain, tier
from .society_reader import SocietyReader, day_in, span, whole

ROOT = "https://ra-uk.org"
_POSTCODE_RE = re.compile(r",?\s*\b[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}\b")
_PRICE = r"\u00a3\s?(\d[\d,]*(?:\.\d\d)?)"


def _gbp(s: str) -> float:
    return float(s.replace(",", ""))


def place(raw: str) -> Dict[str, str]:
    """'Ashlar House, 23 Eastern Way, Bury Saint Edmunds, IP32 7AB' -> venue and city; the city is the last part."""
    parts = [p.strip() for p in _POSTCODE_RE.sub("", raw).split(",") if p.strip()]
    if not parts:
        return {}
    city = parts[-1].replace("Bury Saint Edmunds", "Bury St Edmunds")
    if len(parts) == 1 and "|" in raw:                                         # two sites, no town named after a comma
        found = re.search(r"\bLondon\b", raw)
        return {"venue_name": re.sub(r"\s*\|\s*", " and ", raw), "city": found[0] if found else ""}
    rest = [p for p in parts[:-1] if p != city and not re.match(r"\d", p)]
    venue = ", ".join(rest[:1] + [p for p in rest[1:] if re.search(r"Hospital|University", p)][:1])
    return {"venue_name": venue, "city": city}


# ---- booking pages RA-UK links to ----------------------------------------------------------------------------------------
def _southtees(html: str, lines: List[str], start: date, out: Dict[str, Any]) -> List[Dict[str, Any]]:
    days = next((span(b) for a, b in zip(lines, lines[1:]) if a == "Date:"), (None, None))
    if days[0] != start.isoformat():
        return []
    out["end_date"] = days[1]
    if any(ln.startswith("Fully booked") for ln in lines):
        out["is_sold_out"] = True
    return []                                                                  # the same two fees are on RA-UK's own page


def _esrac(html: str, lines: List[str], start: date, out: Dict[str, Any]) -> List[Dict[str, Any]]:
    days = next((span(ln) for ln in lines if re.match(r"\d.*20\d\d in\b", ln)), (None, None))
    if days[0] != start.isoformat():
        return []
    out["end_date"] = days[1]
    plans = re.findall(r'(?is)lae-tagline[^>]*>(.*?)</p>\s*<h3[^>]*lae-plan-name[^>]*>(.*?)</h3>.*?lae-plan-price[^>]*>(.*?)</h4>', html)
    got = [(plain(when), plain(name), re.fullmatch(_PRICE, plain(price))) for when, name, price in plans]
    return [tier([name.replace("Day ", "Days ", 1)], _gbp(p[1]), "GBP") for when, name, p in got if p and str(start.year) in when]


def _scope(html: str, lines: List[str], start: date, out: Dict[str, Any]) -> List[Dict[str, Any]]:
    when = next((b for a, b in zip(lines, lines[1:]) if a == "DATE"), "")
    fee = next((m for m in (re.fullmatch(r"Fee " + _PRICE, ln) for ln in lines) if m), None)
    return [tier(["Candidate"], _gbp(fee[1]), "GBP")] if fee and span(when)[0] == start.isoformat() else []


_BOOKING = {"events.southtees.nhs.uk": _southtees, "esrac.co.uk": _esrac, "scopeanaesthesia.uk": _scope}


class RAUKExtractor(SocietyReader):
    SOCIETY, SPECIALTY, ORGANISER = "RA-UK", "Anaesthetics", "Regional Anaesthesia UK"
    NO_PRICES_AT = re.compile(r"ra-uk\.org/courses/")         # other courses, named beside this one
    LISTING_URL = ROOT + "/courses"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        if "Filter By Course Type" not in html:
            return None
        out = []
        for c in html.split("text-primary fw-bold mb-1")[1:]:
            link = re.search(r'(?is)href="(/courses/[^"]+)"[^>]*>(.*?)</a>', c)
            day = re.search(r">\s*(\d\d)\.(\d\d)\.(20\d\d)\s*<", c)
            if link and day:
                out.append({"title": plain(link[2]), "booking_url": ROOT + link[1], "start_date": f"{day[3]}-{day[2]}-{day[1]}"})
        asm = page_lines(self.get(ROOT + "/asm"))
        at = next((i for i, ln in enumerate(asm) if ln == "calendar_month"), None)
        if at:
            a, b = span(re.sub(r"(\d)(?:st|nd|rd|th)\s*&\s*(\d+)(?:st|nd|rd|th)", r"\1-\2", asm[at + 1]))
            if a:
                out.append({"title": f"RA-UK Annual Scientific Meeting {a[:4]}", "booking_url": ROOT + "/asm", "source_url": f"{ROOT}/asm#{a[:4]}",
                            "start_date": a, "end_date": b})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        if "Other Courses" in lines:
            lines = lines[: lines.index("Other Courses")]
        at = next((i for i, ln in enumerate(lines) if ln == "location_on"), None)
        if at is not None:
            out.update(place(lines[at + 1]))
        out["event_format"] = "in_person"
        start = date.fromisoformat(shell["start_date"])
        if url == ROOT + "/asm":
            return self._asm(start, out)
        text = html.split("Other Courses")[0]
        link = re.search(r'(?is)<a\b[^>]*href="(https?://[^"]+)"[^>]*>\s*(?:<[^>]+>\s*)*(?:Book Now|https?://)', text)
        tiers = self._own_fees(lines, start)
        if link:
            out["organiser_url"] = link[1]
            reader = _BOOKING.get(re.sub(r"^www\.", "", urlparse(link[1]).netloc))
            page = self.get(link[1]) if reader else ""
            if page:
                more = reader(page, page_lines(page), start, out)
                if more and not tiers:
                    return whole(more, link[1])
        return whole(tiers, url)

    @staticmethod
    def _own_fees(lines: List[str], start: date) -> List[Dict[str, Any]]:
        text = "\n".join(lines)
        m = re.search(rf"(?i)Early Registration until ([^\u2013\n]+) \u2013 {_PRICE} per candidate", text)
        n = re.search(rf"(?i)^{_PRICE} per candidate from (.+)$", text, re.M)
        if m and n:
            last = day_in(m[1], start)
            return [tier(["Per candidate", "Early"], _gbp(m[2]), "GBP", True, last.isoformat() if last else None),
                    tier(["Per candidate", "Standard"], _gbp(n[1]), "GBP")]
        m = re.search(rf"(?i)Early bird price {_PRICE} \(until end of (\w+)\), full price {_PRICE}", text)
        if m:
            last = day_in(f"30 {m[2]}", start)
            return [tier(["Early bird"], _gbp(m[1]), "GBP", True, last.isoformat() if last else None), tier(["Full price"], _gbp(m[3]), "GBP")]
        return []

    def _asm(self, start: date, out: Dict[str, Any]) -> Optional[FeeRead]:
        """`/asm/register`: three headed lists of "category: price" lines, valid only when the page names the event's year."""
        url = ROOT + "/asm/register"
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        lines = page_lines(self.get(url))
        if not any(f"RA-UK {start.year}" in ln for ln in lines):
            return None
        points = next((m for m in (re.match(r"(\d+) CPD Points Accredited", ln) for ln in lines) if m), None)
        if points:
            out["cpd_points"], out["cpd_accredited"] = int(points[1]), True
            event_site.give_evidence(out, url, "strong", points[0])
        name, early, last, tiers = "", False, None, []
        for ln in lines:
            m = re.fullmatch(rf"(.+?):\s*{_PRICE}", ln)
            if re.match(r"(?i)early bird rates", ln):
                day = day_in(ln, start)
                name, early, last = "Early bird", True, day.isoformat() if day else None
            elif re.match(r"(?i)standard rates", ln):
                name, early, last = "Standard", False, None
            elif re.match(r"(?i)online registration", ln):
                name, early, last = "Online", False, None
                out["event_format"] = "hybrid"
            elif re.match(r"(?i)cancellation", ln):
                break
            elif m and name:
                who = re.sub(r"(?i)\s+online$", "", m[1])
                tiers.append(tier([who, name], _gbp(m[2]), "GBP", early, last))
        return whole(tiers, url)

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """The meeting has a small site of its own under `/asm/` whose pages do not repeat its name: the nightly abstract reader
        gets them headed with it. Dates that do not fit this year's meeting are still refused there."""
        if not (url.startswith(ROOT + "/asm/") and str(event.get("source_url")).startswith(ROOT + "/asm")):
            return html
        name = event.get("conference_name")
        body = re.sub(r"(?is)<title\b.*?</title>|<h1\b.*?</h1>", "", html)
        return f"<title>{name}</title><h1>{name}</h1>{body}"
