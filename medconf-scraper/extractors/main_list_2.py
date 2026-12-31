"""Masterlist v2, main list, meetings before May 2027, the United States and worldwide: AAAAI, AAHPM, ACP, ASCPT, IPNA
and SSH (IMSH)."""
import re
from collections import Counter
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from . import event_site
from .event_site import FeeRead, page_lines, plain, tier
from .main_list_1 import day, ld_events
from .society_reader import day_first, SocietyReader, day_in, in_reach, span, tables, whole
from .world_societies import mark, money_of, place
from .world_societies_2 import after

_USA = "United States"
_STATE_RE = r"(?:[A-Z]{2}|[A-Z][a-z]+(?: [A-Z][a-z]+)?)"


class EditionsReader(SocietyReader):
    """A society whose pages describe the next meeting and only name the days and towns of the ones after it: a later meeting
    gets those, and none of the next one's fees, abstract dates or self-check notes."""
    CURRENCY = "USD"
    MEETING = ""                                                 # how the pages name an edition ("Annual Meeting"), with the year on either side
    later = False

    def check(self, out: Dict[str, Any], own: str) -> Optional[List[Tuple[str, str]]]:
        later, self.later = self.later, False
        return [] if later else super().check(out, own)

    @classmethod
    def edition(cls, html: str) -> str:
        """The year the page names most often with the meeting."""
        named = Counter(a or b for a, b in re.findall(rf"(20\d\d) (?:{cls.MEETING})|(?:{cls.MEETING}) (20\d\d)", plain(html)))
        return named.most_common(1)[0][0] if named else ""

    @classmethod
    def abstract_page(cls, event: Dict[str, Any], url: str, html: str) -> str:
        return "" if "" < cls.edition(html) < str(event.get("start_date"))[:4] else html

    def shells(self, rows: List[Dict[str, Any]], url: str, today: date) -> List[Dict[str, Any]]:
        """Rows of {title, start_date, end_date, hall, city}: the next one has its pages, the others are known by a #year. Those
        more than four years ahead wait (`in_reach`)."""
        rows = [r for r in sorted(rows, key=lambda r: r["start_date"]) if today.isoformat() <= (r["end_date"] or r["start_date"]) and in_reach(r["start_date"], today)]
        return [{**r, "booking_url": url, "source_url": f"{url}#{r['start_date'][:4]}", "next": i == 0} for i, r in enumerate(rows)]

    def basics(self, shell: Dict[str, Any], url: str, out: Dict[str, Any], about: str) -> str:
        """Organiser, place and a plain sentence; the year of the meeting."""
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        place(out, shell.get("hall", ""), shell["city"], _USA)
        self.later, year = not shell["next"], shell["start_date"][:4]
        out["description"] = f"The {year} {about} of the {self.ORGANISER}, in {shell['city']}."
        return year


def fees(tables_: List[str], heads: Tuple[str, ...], start: date, prefix: Tuple[str, ...] = ()) -> List[List[Any]]:
    """[label parts, column, amount] of the ticket table whose price columns start with `heads`: every price, or nothing."""
    for t in tables_:
        grid = event_site._grid(t)
        at = next((i for i, r in enumerate(grid) if len(r) > len(heads) and all(plain(c).startswith(h) for c, h in zip(r[1:], heads))), None)
        if at is None:
            continue
        rows = []
        for r in grid[at + 1:]:
            for h, c in zip(heads, r[1:]):
                amount = money_of(c, "USD")
                if amount is None:
                    if plain(c).startswith("Contact"):
                        continue                                 # "Contact meetings@...": no price is published for it
                    return []
                rows.append([[*prefix, re.sub(r"\*+", "", event_site.label(r[0])).strip()], h, amount])
        return rows
    return []


class AAAAIExtractor(EditionsReader):
    """The annual meeting's own site, reused every year: coming years on one page, fees by member and non-member, and Discovery,
    the society's basic-science conference alongside it, with a page and fees of its own."""
    SOCIETY, SPECIALTY, MEETING = "AAAAI", "Allergy & Immunology", "AAAAI Annual Meeting"
    ORGANISER = "American Academy of Allergy, Asthma & Immunology"
    ROOT = "https://annualmeeting.aaaai.org"
    LISTING_URL = ROOT + "/attendee/future-dates-locations"
    DISCOVERY, FEES = ROOT + "/attendee/discovery-program", ROOT + "/attendee/registration-information"
    KNOWN = re.compile(r"(?i)processing fee|Applicable Annual Meeting|guest")
    OTHER_FEES = re.compile(r"Hotels")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        rows = []
        for ln in page_lines(html):
            m = re.fullmatch(rf"(20\d\d): ([A-Z][a-z]+ \d.{{2,20}}?) in ([A-Z][\w .]+), {_STATE_RE}", ln)
            start, end = span(f"{m[2]}, {m[1]}") if m else (None, None)
            if start:
                rows.append({"title": f"AAAAI Annual Meeting {m[1]}", "start_date": start, "end_date": end, "city": m[3]})
        if not rows:
            return None
        out = self.shells(rows, self.LISTING_URL, today)
        for ln in page_lines(self.get(self.DISCOVERY)):
            m = re.fullmatch(rf"([A-Z][a-z]+ \d.{{2,20}}?20\d\d) in ([A-Z][\w .]+), {_STATE_RE}", ln)
            start, end = span(m[1]) if m else (None, None)
            if start:
                out.append({"title": f"AAAAI Discovery {start[:4]}: basic science conference", "booking_url": self.DISCOVERY, "source_url": f"{self.DISCOVERY}#{start[:4]}",
                            "start_date": start, "end_date": end, "city": m[2], "next": True})
                break
        else:
            self.unread.append("Discovery: no days read")
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        year = self.basics(shell, url, out, "annual meeting")
        if self.later:
            return None
        info = self.get(self.ROOT + "/attendee/general-information")
        lines = page_lines(info)
        at = next((i for i, ln in enumerate(lines[:-2]) if f"{shell['city']}, " in lines[i + 2] and re.search(r"\d{5}$", lines[i + 2]) and "Convention Center" in ln), None)
        self._opened.pop(self.ROOT + "/attendee/general-information", None)                      # read; the rest is airports and shuttles
        if at is not None:
            out["venue_name"], out["venue_address"] = lines[at], f"{lines[at + 1]}, {lines[at + 2]}"
        if url == self.DISCOVERY:
            out["description"] = next((ln for ln in page_lines(html) if "stand-alone event" in ln), "")
            for t in tables(html):
                grid = event_site._grid(t)
                if [plain(c) for c in grid[0][1:2]] != ["Discovery Only"]:
                    continue
                tiers = []
                for r in grid[1:]:
                    who = re.sub(r"\*| with letters verifying.*", "", event_site.label(r[0]))
                    alone, both = money_of(r[1], "USD"), re.fullmatch(r"(\$\d+) Combined Total", plain(r[2]))
                    if alone is None:
                        return None
                    tiers += [tier([who, "Discovery only"], alone, "USD")] + ([tier([who, f"Discovery and {year} Annual Meeting"], money_of(both[1], "USD"), "USD")] if both else [])
                return whole(tiers, url)
            return None
        out["organiser_url"], start = self.FEES, date.fromisoformat(shell["start_date"])
        page, tiers = self.get(self.FEES), []
        for name in ("AAAAI Members", "Non-Members"):
            table = [t for t in tables(page) if plain(event_site._grid(t)[0][0]) == name]
            got = fees(table, ("On or before", "After"), start, (name,))
            until = day_in(plain(event_site._grid(table[0])[0][1]), start) if table else None
            if not got or not until or str(until.year) not in (year, str(int(year) - 1)):
                return None
            tiers += [tier([*who, "Early" if h == "On or before" else "Standard"], amount, "USD", h == "On or before", until.isoformat() if h == "On or before" else None)
                      for who, h, amount in got]
        return whole(tiers, self.FEES)


class AAHPMExtractor(EditionsReader):
    """The annual assembly (with HPNA): coming years on About Assembly, fees as price boxes. The research symposium the day
    before and public webinars have pages of their own; the calendar's community meetings are part of the assembly."""
    SOCIETY, SPECIALTY, MEETING = "AAHPM", "Palliative Medicine", "Annual Assembly"
    ORGANISER = "American Academy of Hospice and Palliative Medicine"
    ROOT = "https://aahpm.org/education-events"
    LISTING_URL = ROOT + "/annual-assembly/about-assembly/"
    FEES, SYMPOSIUM = ROOT + "/annual-assembly/reg-info/", ROOT + "/live-events/state-of-the-science-meeting/"
    CALENDAR = "https://aahpm.org/calendar"
    KNOWN = re.compile(r"(?i)administrative fee|workshop rate|community meeting|\$ ?(?:520|300)$")
    KNOWN_EVENTS = re.compile(r"(?i)community meeting|\bSIG\b|forum meeting")
    NO_PRICES_AT = re.compile(r"/annual-assembly/reg-info/")  # the assembly's fees, linked from the symposium's page too

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, rows = page_lines(html), []
        at = after(lines, "Upcoming Assemblies")
        for i in range(at, min(at + 40, len(lines) - 2)) if at else ():
            start, end = span(lines[i]) if len(lines[i]) < 30 else (None, None)
            where = re.fullmatch(rf"([A-Z][\w .]+), {_STATE_RE}", lines[i + 2])
            if start and where:
                rows.append({"title": f"AAHPM & HPNA Annual Assembly {start[:4]}", "start_date": start, "end_date": end, "hall": lines[i + 1], "city": where[1]})
        if not rows:
            return None
        out = self.shells(rows, self.LISTING_URL, today)
        nxt = out[0] if out else None
        text = " ".join(page_lines(self.get(self.SYMPOSIUM)))
        m = re.search(r"Explore the ([A-Z][a-z]+ \d+) pre-conference symposium", text)
        if nxt and m and f"The {nxt['start_date'][:4]} State of the Science Symposium" in text:
            day1, _ = span(f"{m[1]}, {nxt['start_date'][:4]}")
            out.append({**nxt, "title": f"State of the Science Symposium {day1[:4]} (AAHPM & HPNA)", "booking_url": self.SYMPOSIUM, "source_url": f"{self.SYMPOSIUM}#{day1[:4]}",
                        "start_date": day1, "end_date": day1})
        else:
            self.unread.append("State of the Science Symposium: day not read")
        calendar = self.get(self.CALENDAR)
        if nxt:                                                  # the hall's street address stands with the meetings held in it
            m = re.search(re.escape(nxt["hall"]) + r" (\d[^,]{5,60}, " + re.escape(nxt["city"]) + r", [A-Z][a-z]+)", plain(calendar))
            for s in out:
                s["address"] = m[1] if m and s.get("hall") == nxt["hall"] else ""
        for e in ld_events(calendar):
            name = plain(event_site._html.unescape(e.get("name") or ""))
            about = plain(event_site._html.unescape(e.get("description") or ""))
            if "webinar" in about.lower() and not self.KNOWN_EVENTS.search(name) and day(e.get("startDate")):
                out.append({"title": f"{name} (AAHPM webinar)", "booking_url": e["url"], "start_date": day(e["startDate"]), "end_date": day(e["startDate"]), "webinar": about})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        if "webinar" in shell:
            out.update(organiser_name=self.ORGANISER, organiser_url=url, event_format="online", event_type="workshop", description=re.sub(r"\s*\[(?:\u2026|&hellip;)\]$", "\u2026", shell["webinar"]))
            return None
        year = self.basics(shell, url, out, "annual assembly")
        out["venue_address"] = shell.get("address", "")
        if self.later:
            return None
        if url == self.SYMPOSIUM:
            out["description"] = next((ln for ln in page_lines(html) if ln.startswith("The State of the Science Symposium brings")), "")
            return None                                          # its fee is not published
        out["organiser_url"], start = self.FEES, date.fromisoformat(shell["start_date"])
        lines = page_lines(self.get(self.FEES))
        a, one, call, stop = (next((i for i, ln in enumerate(lines) if ln == h), 0) for h in ("Full Conference Rates", "One Day Rates", "On-Call Rates", "Cancellation Policy"))
        m = re.search(r"prices will increase after \w+, (\w+ \d+, 20\d\d)", " ".join(lines[a:one]))
        until = day_in(m[1], start) if m else None
        if not (0 < a < one < call < stop) or not until or f"The {year} Annual Assembly" not in " ".join(lines[:a]):
            return None
        tiers, who = [], ""
        for i in range(a, stop - 1):
            if re.fullmatch(r"[A-Z][A-Z &]*(?:MEMBER|PHYSICIAN|NURSE|INTERPROFESSIONAL|TRAINING|STUDENT|RATE)[A-Z &]*", lines[i]):
                who = lines[i].capitalize().replace("Aahpm & hpna", "AAHPM & HPNA")
            amount = money_of(lines[i + 1].replace("$ ", "$"), "USD") if re.fullmatch(r"\$ [\d,]+", lines[i + 1]) else None
            if amount is None or who.endswith("rate"):
                continue                                         # workshops are an addition to the assembly ticket
            if i < one and lines[i] in ("Early Bird Rate", "Standard Rate"):
                early = lines[i].startswith("Early")
                tiers.append(tier([who, lines[i][:-5]], amount, "USD", early, until.isoformat() if early else None))
            elif i > one:
                tiers.append(tier([who, "One day" if i < call else "On-Call (recordings)"], amount, "USD"))
            else:
                return None
        return whole(tiers, self.FEES)


class ACPExtractor(EditionsReader):
    """The Internal Medicine Meeting has a site of its own, reused every year. A price cell holds both rates: "$899 Early Bird
    $999 after 1/31"."""
    SOURCE_TYPE = "single_congress"
    SOCIETY, SPECIALTY, MEETING, ORGANISER = "ACP", "Internal Medicine", "Internal Medicine Meeting", "American College of Physicians"
    LISTING_URL = "https://annualmeeting.acponline.org/"
    FEES = LISTING_URL + "registration/internal-medicine-meeting-rates"
    OTHER_FEES = re.compile(r"Single Course Rates")
    KNOWN = re.compile(r"through Jan 31|^\$(?:305|1,099|3,010)$")

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        return day_first(html, event, rf"Meeting {str(event.get('start_date'))[:4]} Key Dates")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        for ln in page_lines(html):
            m = re.fullmatch(rf"([A-Z][\w .]+), {_STATE_RE} - ([A-Z][a-z]+ \d.*20\d\d)", ln)
            start, end = span(m[2]) if m else (None, None)
            if start:
                return self.shells([{"title": f"ACP Internal Medicine Meeting {start[:4]}", "start_date": start, "end_date": end, "city": m[1]}], self.LISTING_URL, today)
        return None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        year, lines = self.basics(shell, url, out, "Internal Medicine Meeting"), page_lines(html)
        out["description"] = next((ln for ln in lines if "is the premier conference for" in ln), out["description"])
        at = after(lines, "Convention Center")
        if at:
            out["venue_name"], out["venue_address"] = lines[at], lines[at + 1]
        out["organiser_url"], start, page = self.FEES, date.fromisoformat(shell["start_date"]), self.get(self.FEES)
        m = re.search(r"Early Bird rates are available through (\w+ \d+, 20\d\d)", plain(page))
        until, tiers = day_in(m[1], start) if m else None, []
        if not until or f"Meeting {year}" not in plain(page):
            return None
        for t in tables(page):
            grid = [[plain(c) for c in r] for r in event_site._grid(t)]
            at = next((i for i, r in enumerate(grid) if r[-2:] == ["Standard Access", "Premium Access"]), None)
            if at is None:
                continue
            if grid[0][0] == "Nonmember Rates":
                amounts = [money_of(c, "USD") for c in grid[at + 1]]
                if len(amounts) != 2 or None in amounts:
                    return None
                tiers += [tier(["Nonmember", kind], a, "USD") for kind, a in zip(("Standard Access", "Premium Access"), amounts)]
                continue
            for r in grid[at + 1:]:
                if r[0].startswith("*"):
                    continue
                for kind, cell in zip(("Standard Access", "Premium Access"), r[1:]):
                    both = re.fullmatch(r"(\$[\d,]+) Early Bird (\$[\d,]+) after \d+/\d+", cell)
                    if not both:
                        return None
                    tiers += [tier([r[0], kind, "Early Bird"], money_of(both[1], "USD"), "USD", True, until.isoformat()), tier([r[0], kind, "Regular"], money_of(both[2], "USD"), "USD")]
        return whole(tiers, self.FEES)


class ASCPTExtractor(EditionsReader):
    """Coming meetings stand above the past ones on one page. "Advanced" is the price until the meeting opens: the early-bird
    price before it has gone from the page."""
    SOCIETY, SPECIALTY, MEETING = "ASCPT", "Clinical Pharmacology", "ASCPT Annual Meeting|Annual Meeting"
    ORGANISER = "American Society for Clinical Pharmacology and Therapeutics"
    ROOT = "https://www.ascpt.org/Meetings"
    LISTING_URL, FEES = ROOT + "/Past-Annual-Meetings", ROOT + "/Annual-Meeting/Annual-Meeting-Registration"
    KNOWN = re.compile(r"(?i)additional fee|administrative fee|processing fee")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, rows = page_lines(html), []
        a = next((i for i, ln in enumerate(lines) if ln == "Future Annual Meetings"), None)
        b = next((i for i, ln in enumerate(lines) if a and i > a and ln == "Past Annual Meetings"), None)
        if a is None or b is None:
            return None
        for i in range(a, b - 3):
            m, where = re.fullmatch(r"(20\d\d): (\d+\w\w Annual Meeting)", lines[i]), re.fullmatch(r"([A-Z][\w .]+), [A-Z]{2}", lines[i + 3])
            start, end = span(lines[i + 1]) if m else (None, None)
            if start and where:
                rows.append({"title": f"ASCPT {m[1]} Annual Meeting", "start_date": start, "end_date": end, "hall": lines[i + 2].replace("Hilton, New Orleans,", "Hilton New Orleans"), "city": where[1]})
        return self.shells(rows, self.LISTING_URL, today)

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        year = self.basics(shell, url, out, "annual meeting")
        if self.later:
            return None
        out["organiser_url"], page = self.FEES, self.get(self.FEES)
        if f"ASCPT {year} Annual Meeting" not in plain(page):
            return None
        got = fees(tables(page), ("Advanced", "Onsite"), date.fromisoformat(shell["start_date"]))
        return whole([tier([*who, h], amount, "USD") for who, h, amount in got], self.FEES)


class IPNAExtractor(SocietyReader):
    """The three-yearly congress has a site of its own; its fee table (built from boxes, not a table) also holds the nursing
    symposium and the developmental nephrology workshop after it, which are events of their own with their own pages."""
    SOURCE_TYPE = "single_congress"
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "IPNA", "Paediatrics", "International Pediatric Nephrology Association", "USD"
    ROOT = "https://ipna2027.org/"
    LISTING_URL = ROOT
    WORKSHOP, NURSING, FEES = ROOT + "16th_iwdn/", ROOT + "nursing-symposium/", ROOT + "registration-guidelines/"
    NEXT = ROOT + "partner-associations-events/"                                # names the 2029 congress
    KNOWN = re.compile(r"(?i)discount")
    KNOWN_EVENTS = re.compile(r"(?i)pre-congress courses|president welcome")    # the courses are additions to the congress ticket
    KYOTO = ("ICC Kyoto (International Conference Center Kyoto)", "Kyoto", "Japan")

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """The congress's call closed on the date in "Important dates", which stands above its label; the guidelines page now
        carries the later dates of the late-breaking call."""
        if not str(event.get("conference_name")).startswith("IPNA 20") or "/important-dates" not in url and "abstract" not in url:
            return html
        lines = page_lines(html) if "/important-dates" in url else []
        return "".join(f"<p>{b.split(' (IPNA)')[0]}: {a}</p>" for a, b in zip(lines, lines[1:]) if b.startswith("Final abstract submission deadline"))

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines = page_lines(html)
        at = next((i for i, ln in enumerate(lines) if re.fullmatch(r"\d.{3,25}20\d\d, Kyoto, Japan", ln)), None)
        start, end = span(lines[at].split(", Kyoto")[0]) if at is not None else (None, None)
        if not start:
            return None
        year = start[:4]
        out = [{"title": f"IPNA {year}: 21st Congress of the International Pediatric Nephrology Association", "booking_url": self.ROOT, "source_url": f"{self.ROOT}#{year}",
                "start_date": start, "end_date": end}]
        for title, url, rx in ((f"16th International Workshop on Developmental Nephrology (IWDN {year})", self.WORKSHOP, rf"(\d+\s?\u2013\s?\d+ March,? {year}) Venue: Shirankaikan"),
                               (f"IPNA Nursing Symposium {year}: Advancing Pediatric Kidney Care", self.NURSING, rf"will take place on (\d+ \w+ {year}) in Kyoto")):
            m = re.search(rx, " ".join(page_lines(self.get(url))))
            day1, last = span(m[1].replace(",", "")) if m else (None, None)
            if day1:
                out.append({"title": title, "booking_url": url, "start_date": day1, "end_date": last})
            else:
                self.unread.append(f"{title}: days not read")
        m = re.search(r"Joint IPNA-ESPN Meeting \W{0,3}WORLD CONGRESS OF PEDIATRIC NEPHROLOGY\W+When: (\d[\d\s\u2013-]+ \w+ (20\d\d))\W+Where: ([A-Z]\w+), ([A-Z]\w+)", " ".join(page_lines(self.get(self.NEXT))))
        day1, last = span(m[1]) if m else (None, None)
        if day1:
            out.append({"title": f"World Congress of Pediatric Nephrology {m[2]}: Joint IPNA-ESPN Meeting", "booking_url": self.NEXT, "source_url": f"{self.NEXT}#{m[2]}",
                        "start_date": day1, "end_date": last, "where": (m[3], m[4])})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"], lines = self.ORGANISER, self.FEES, page_lines(html)
        if url == self.NEXT:
            place(out, "", *shell["where"])
            out["organiser_url"], out["_location_authoritative"] = url, True
            out["description"] = f"The next world congress, held jointly by the {self.ORGANISER} and the European Society for Paediatric Nephrology, in {shell['where'][0]}."
            return None
        place(out, *self.KYOTO)
        if url == self.WORKSHOP:
            out["venue_name"], own = "Shirankaikan, Kyoto University", lambda n: n.startswith("IWDN - ") and "ACCOMPANYING" not in n
            at = next((i for i, ln in enumerate(lines) if "Yoshidaushinomiyacho" in ln), None)
            out["venue_address"] = lines[at] if at is not None else ""
            out["event_type"] = "workshop"
            out["description"] = next((ln for ln in lines if ln.startswith("The developmental biologists, geneticists")), "")
        else:
            hall = next((ln for ln in page_lines(self.get(self.ROOT + "venue/")) if ln.startswith("Address: ")), "")
            out["venue_address"] = hall[9:].replace(", Japan", "")
            if url == self.NURSING:
                out["event_format"], own = "hybrid", lambda n: n.startswith("NURSING SYMPOSIUM")
                out["description"] = next((ln for ln in lines if ln.startswith("The IPNA Nursing Symposium")), "")
            else:
                own = lambda n: not re.match(r"PRE-CONGRESS|NURSING|ACCOMPANYING|NETWORKING|IWDN", n)   # noqa: E731
                out["description"] = f"The International Pediatric Nephrology Association's congress, in Kyoto: Bridging Tradition and Innovation in Pediatric Nephrology."
        cells: Dict[int, Dict[int, str]] = {}
        for col, row, text in re.findall(r'(?s)dvmd_tm_col_(\d+) dvmd_tm_row_(\d+)\b[^>]*>\s*<div class="dvmd_tm_cdata">(.*?)</div>', self.get(self.FEES)):
            cells.setdefault(int(row), {})[int(col)] = plain(text)
        heads, start = cells.pop(0, {}), date.fromisoformat(shell["start_date"])
        if [heads.get(i, "").split(" ")[0] for i in (1, 2, 3)] != ["EARLY", "REGULAR", "ONSITE"]:
            return None
        until, tiers = day_in(re.search(r"until (.+?)\)", heads[1])[1], start), []
        for _row, c in sorted(cells.items()):
            amounts = [re.fullmatch(r"(\d[\d ]*) USD", c.get(i, "")) for i in (1, 2, 3)]
            if not all(amounts) or not c.get(0):
                return None
            prices = [float(a[1].replace(" ", "")) for a in amounts]
            if not own(c[0]):
                self.sibling_prices += prices
                continue
            who = re.sub(r"^IWDN - |^NURSING SYMPOSIUM.*", "", re.sub(r" ?\(50 USD discount\)", "", c[0])) or "NURSING SYMPOSIUM (in person or online)"
            who = re.sub(r"\b(ipna|iwdn)\b", lambda m: m[1].upper(), who.lower())
            who = who[0].upper() + who[1:]
            tiers += [tier([who, name], p, "USD", name == "Early", until.isoformat() if name == "Early" and until else None) for name, p in zip(("Early", "Regular", "Onsite"), prices)]
        return whole(tiers, self.FEES)


class SSHExtractor(EditionsReader):
    """IMSH, the simulation society's meeting, has a new site every year (imsh2027.org); its About page lists the coming years.
    The society's own calendar is closed to automated readers and is not opened."""
    SOCIETY, SPECIALTY, MEETING, ORGANISER = "SSH", "Medical Education", "IMSH", "Society for Simulation in Healthcare"
    LISTING_URL = "https://imsh2027.org/about"
    KNOWN = re.compile(r"(?i)guest pass|forum on simulation|immersive courses|CHSE|accreditation|diamond ball|fun run|\$350")
    KNOWN_EVENTS = re.compile(r"(?i)immersive courses")          # additions to the IMSH ticket

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, rows = page_lines(html), []
        at = after(lines, "Where can I find future IMSH dates?") or next((i + 1 for i, ln in enumerate(lines) if ln.startswith("Where can I find future IMSH dates")), 0)
        for i in range(at, len(lines) - 1, 2) if at else ():
            start, end = span(lines[i])
            where = re.fullmatch(r"([A-Z][\w .]+), [A-Z]{2} - (.+)", lines[i + 1])
            if not start or not where:
                break
            rows.append({"title": f"IMSH {start[:4]}: International Meeting on Simulation in Healthcare", "start_date": start, "end_date": end, "city": where[1], "hall": where[2]})
        if not rows:
            return None
        out = self.shells(rows, self.LISTING_URL, today)
        year = out[0]["start_date"][:4] if out else ""
        site = f"https://imsh{year}.org"
        if out and self.get(site + "/registration"):
            out[0].update(booking_url=site + "/registration", source_url=site + "/registration")
            forum = f"{site}/imsh-{year}-cbe-forum"
            lines = page_lines(self.get(forum))
            m = next((m for m in (re.fullmatch(r"([A-Z][a-z]+ \d.*20\d\d) \| ([A-Z][\w ]+), [A-Z]\w+", ln) for ln in lines) if m), None)
            start, end = span(m[1]) if m else (None, None)
            if start:
                out.append({**out[0], "title": f"IMSH {year} CBE Forum: Consensus Forum on Simulation in Competency-Based Education", "booking_url": forum, "source_url": forum,
                            "start_date": start, "end_date": end})
        elif out:
            self.unread.append(f"{site}: registration page not opened")
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        year = self.basics(shell, url, out, "International Meeting on Simulation in Healthcare (IMSH)")
        if self.later or not url.startswith(f"https://imsh{year}.org/"):
            return None
        page = html if url.endswith("/registration") else self.get(f"https://imsh{year}.org/registration")
        lines = page_lines(page)
        at = next((i for i, ln in enumerate(lines[:-1]) if ln == f"IMSH {year}" and shell["city"] in lines[i + 2]), None)
        if at is not None:
            out["venue_name"], out["venue_address"] = lines[at + 1], lines[at + 2]
        if url.endswith("-cbe-forum"):
            out["organiser_url"] = f"https://imsh{year}.org/registration"
            out["description"] = f"A consensus forum on simulation in competency-based education, held before IMSH {year} in {shell['city']}. It can be booked without attending IMSH."
            m = re.search(r"\(\$(\d+) for IMSH attendees \| \$(\d+) for non-IMSH attendees\)", " ".join(lines))
            self.sibling_prices = [money_of(x, "USD") for t in tables(page) for r in event_site._grid(t) for x in r[1:] if money_of(x, "USD")]
            return whole([tier(["IMSH attendees"], float(m[1]), "USD"), tier(["Non-IMSH attendees"], float(m[2]), "USD")], out["organiser_url"]) if m else None
        start = date.fromisoformat(shell["start_date"])
        got, tiers = fees(tables(page), ("Early Bird", "Regular", "Late & On-site"), start), []
        heads = next((plain(event_site._grid(t)[0][1]) for t in tables(page) if "Early Bird" in plain(t)), "")
        m = re.search(r"\u2013 (\d+)/(\d+)/(20\d\d)", heads)
        until = date(int(m[3]), int(m[1]), int(m[2])).isoformat() if m else None
        if not got or not until:
            return None
        for who, h, amount in got:
            tiers.append(tier([*who, h], amount, "USD", h == "Early Bird", until if h == "Early Bird" else None))
        pass_ = next((r for t in tables(page) for r in event_site._grid(t) if plain(r[0]) == "One-Day Pass"), None)
        if pass_ and money_of(pass_[1], "USD"):
            tiers.append(tier(["One-Day Pass"], money_of(pass_[1], "USD"), "USD"))
        return whole(tiers, url)
