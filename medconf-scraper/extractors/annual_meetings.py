"""Three societies whose calendar is one annual meeting: the British and Irish Hypertension Society (bihs.org.uk), the American
Clinical Neurophysiology Society (acns.org) and the American Geriatrics Society (meeting.americangeriatrics.org)."""
import re
from datetime import date
from typing import Any, Dict, List, Optional

from . import event_site
from .event_site import FeeRead, page_lines, plain, tier
from .society_reader import SocietyReader, day_in, fee_grid, span, tables, whole


class BIHSExtractor(SocietyReader):
    """`/events/calendar/date/<year>?view=year` lists a year's events. World congresses of other societies are on it too; only
    BIHS's own are taken. Next year's page keeps saying "check back" until fees open, usually in late January."""
    KNOWN_EVENTS = re.compile(r"(?i)world hypertension congress")
    SOCIETY, SPECIALTY, ORGANISER = "BIHS", "Cardiology", "British and Irish Hypertension Society"
    ROOT = "https://bihs.org.uk"

    @property
    def LISTING_URL(self) -> str:                                            # noqa: N802
        return f"{self.ROOT}/events/calendar/date/{date.today().year}?view=year"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        pages = [html, self.get(f"{self.ROOT}/events/calendar/date/{today.year + 1}?view=year")]
        out, known = [], False
        for page in pages:
            known = known or "view=year" in page or "date_row" in page
            for c in re.split(r'(?=<div class="date_row)', page)[1:]:
                link = re.search(r'(?is)<a href="(/events/\d+/[^"]+)">(.*?)</a>', c)
                when = re.search(r'(?is)<div class="col-sm-4">(.*?)</div>', c)
                if not link or not when or not re.search(r"(?i)\bBIHS\b|\bBritish (?:and|&) Irish Hypertension\b", plain(link[2])):
                    continue
                m = re.match(r"(\d+ \w+) ([\d:APM]+)(?: \u2013 (\d+ \w+) [\d:APM]+)? (20\d\d)$", plain(when[1]))
                if m:
                    out.append({"title": plain(link[2]), "booking_url": self.ROOT + link[1], "start_date": span(f"{m[1]} {m[4]}")[0],
                                "end_date": span(f"{m[3] or m[1]} {m[4]}")[0]})
        return out if known else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"] = self.ORGANISER
        lines = page_lines(html)
        text = " ".join(lines)
        year = shell["start_date"][:4]
        m = re.search(rf"\bheld (?:at ([A-Z][^,.]+), |in )([A-Z][a-z]+)\b", text)
        if m:
            out["venue_name"], out["city"], out["event_format"] = m[1], m[2], "in_person"
        early = next((day_in(ln, date.fromisoformat(shell["start_date"])) for ln in lines if ln.startswith("Early Bird Closes")), None)
        tiers = []
        for i, ln in enumerate(lines):
            p = re.fullmatch(r"(Early Bird|Late Purchase) (.+? ticket) - \u00a3(\d+)", ln)
            who = next((x for x in reversed(lines[:i]) if re.match(r"(?:Non-)?Member - ", x)), None)
            if p and who and (early is None or str(early.year) == year):
                tiers.append(tier([who.replace(" - ", " \u00b7 ", 1), p[2], p[1]], float(p[3]), "GBP", p[1] == "Early Bird",
                                  early.isoformat() if early else None))
        return whole(tiers, url)


class ACNSExtractor(SocietyReader):
    SOURCE_TYPE = "single_congress"
    KNOWN_EVENTS = re.compile(r"(?i)networking|CNP Discovery")                # evening parts of the meeting
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "ACNS", "Neurology", "American Clinical Neurophysiology Society", "USD"
    ROOT = "https://www.acns.org"
    LISTING_URL = ROOT + "/"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        links = sorted(set(re.findall(r'href="((?:https://www\.acns\.org)?/meetings/annual-meeting-and-courses/(20\d\d)-annual-meeting--courses)"', html)),
                       key=lambda x: x[1])
        out = []
        for path, year in links:
            home = path if path.startswith("http") else self.ROOT + path
            m = re.search(r"will be held \w+, (\w+) (\d+) through \w+, (\w+) (\d+), (20\d\d), in ([A-Z][\w .]+), ([A-Z]\w+)",
                          " ".join(page_lines(self.get(home + "/registration"))))
            if m and m[5] == year:
                venue = re.search(rf"([A-Z][^|<>\n]{{3,60}}) \| {re.escape(m[6])}, {m[7]}", "\n".join(page_lines(html)))
                out.append({"title": f"ACNS {year} Annual Meeting & Courses", "booking_url": home, "start_date": span(f"{m[2]} {m[1]} {year}")[0],
                            "end_date": span(f"{m[4]} {m[3]} {year}")[0], "city": m[6], "venue": venue[1].strip() if venue else ""})
        return out if links else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out.update(organiser_name=self.ORGANISER, event_format="in_person", venue_name=shell["venue"], city=shell["city"], region="United States")
        page_url = url + "/registration"
        out["organiser_url"] = page_url
        page = self.get(page_url)
        if shell["start_date"][:4] not in plain(page):
            return None
        start = date.fromisoformat(shell["start_date"])
        found = [t for t in tables(page) if "Full Registration" in plain(t)]

        def who(cell: str) -> str:
            return re.sub(r"[\u2666*]|\s+(?=,)", "", event_site.label(cell).replace("\u2666", "")).replace("RRC", "Reduced Rate Country").strip()
        tiers = fee_grid(found[0], start, "USD", who) if len(found) == 1 else []
        for t in tiers:
            t["tier_label"] = re.sub(r"\bFull$", "Full registration", t["tier_label"])
        return whole(tiers, page_url)

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """The nightly abstract reader gets the "Important Dates" table one row a line: read as running text, each date falls
        beside the next row's heading."""
        found = [t for t in tables(html) if "Abstract Submission Deadline" in plain(t)] if url.rstrip("/").endswith("abstracts") else []
        if len(found) != 1:
            return html
        name = event.get("conference_name")
        rows = [[plain(c) for c in r] for r in event_site._grid(found[0])]
        return f"<title>{name}</title><h1>{name}</h1>" + "".join(f"<p>{r[0]}: {r[1]}</p>" for r in rows if len(r) == 2)


class AGSMeetingExtractor(SocietyReader):
    """One site, reused every year. Pre-conference sessions are sold on top of the meeting and are not tickets to it."""
    SOURCE_TYPE = "single_congress"
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "AGS", "Geriatric Medicine", "American Geriatrics Society", "USD"
    ROOT = "https://meeting.americangeriatrics.org"
    OTHER_FEES = re.compile(r"(?i)pre-?conference sessions?:?")
    LISTING_URL = ROOT

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        text = " ".join(page_lines(html))
        m = re.search(r"held at the ([A-Z][\w ]+?) in ([A-Z]\w+), ([A-Z]{2}) on (\w+) (\d+)\s*[-\u2013]\s*(\d+), (20\d\d)", text)
        if not m:
            return None
        return [{"title": f"AGS {m[7]} Annual Scientific Meeting", "booking_url": self.ROOT, "source_url": f"{self.ROOT}/#{m[7]}", "venue": m[1], "city": m[2],
                 "start_date": span(f"{m[5]} {m[4]} {m[7]}")[0], "end_date": span(f"{m[6]} {m[4]} {m[7]}")[0]}]

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out.update(organiser_name=self.ORGANISER, event_format="in_person", venue_name=shell["venue"], city=shell["city"], region="United States")
        page_url = self.ROOT + "/registration"
        out["organiser_url"] = page_url
        page = self.get(page_url)
        start = date.fromisoformat(shell["start_date"])
        found = [t for t in tables(page) if "CATEGORY" in plain(t) and "Early Registration" in plain(t) and str(start.year) in plain(t)]
        if len(found) != 1:
            return None
        tiers = fee_grid(found[0], start, "USD")
        for t in tiers:
            t["tier_label"] = t["tier_label"].replace("Ags ", "AGS ")
        day = re.search(r"One-Day Rate: \$(\d+)", " ".join(page_lines(page)))
        if tiers and day:
            tiers.append(tier(["One-day rate"], float(day[1]), "USD"))
        return whole(tiers, page_url)
