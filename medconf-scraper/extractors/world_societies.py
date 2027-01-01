"""International societies brought over from the rejected list, first set: the European Skull Base Society (London 2027), ISICEM and
its smaller meetings, the ACTRIMS Forum, GRAPPA, the Fetal Medicine Foundation, the American Pediatric Surgical Association, the
Canadian Fertility and Andrology Society, Sports Medicine Australia, GA2LEN, ANZSPED and EVRS."""
import logging
import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin

import location

from . import event_site
from .event_site import FeeRead, page_lines, plain, tier
from .society_reader import SocietyReader, day_in, span, tables, whole, with_year

logger = logging.getLogger(__name__)


def mark(title: str, start: str) -> str:
    """The #part that tells two events on one page apart."""
    name = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return name if name.endswith(start[:4]) else f"{name}-{start[:4]}"


def place(out: Dict[str, Any], venue: str = "", city: str = "", country: str = "") -> None:
    out["event_format"] = "in_person"
    out.update({k: v for k, v in (("venue_name", venue), ("city", city), ("region", country)) if v})


def money_of(cell: str, currency: str) -> Optional[float]:
    if re.fullmatch(r"(?i)free|complimentary", plain(cell).strip(" *")):
        return 0.0
    got = event_site._price(cell, currency)
    return got[0] if got and got[1] == currency else None


class DrawnReader(SocietyReader):
    """A site whose pages are filled in by scripts (the plain page holds the menus' data at most): addresses that match `DRAWN`
    are opened in the browser and read once the content itself is there, not only the page's frame: `SELECTORS` names it for
    each kind of page, `SELECTOR` for the rest."""
    DRAWN = re.compile(r".")
    SELECTOR = "h1"
    SELECTORS: Tuple[Tuple[str, str], ...] = ()
    OWN_NAME = False                                              # True: the browser gives its own name, not a desktop browser's

    SCROLL = False                                                # True: what is read loads only when it is scrolled into view

    def drawn(self, url: str, selector: str) -> str:
        page = self.page or getattr(getattr(self, "browser", None), "page", None)
        html = event_site.shown(url, page, selector, **({"user_agent": None} if self.OWN_NAME else {}), **({"scroll": True} if self.SCROLL else {}))
        self._opened = {**getattr(self, "_opened", {}), url: html}
        return html

    def get(self, url: str) -> str:
        if not self.DRAWN.match(url):
            return super().get(url)
        return self.drawn(url, next((sel for part, sel in self.SELECTORS if url.endswith(part)), self.SELECTOR))


class ESBSExtractor(DrawnReader):
    """The society's Events page is running text; its own congress has a site of its own that changes with every edition, and
    whose pages have meaningless addresses ("new-page-3"), so they are found by their menu names."""
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "ESBS", "Neurosurgery", "European Skull Base Society", "EUR"
    LISTING_URL = "https://www.esbs.eu/new-page-7"
    DRAWN, SELECTOR = re.compile(r"https://(?:www\.esbs20\d\d\.eu|queensquareskullbasemasterclass\.com)/"), 'a[href$="/registration"]'   # the congress site's menu
    SELECTORS = ((".com/register", 'text="Select your tickets"'), (".com/venues", 'text="Open in Google Maps"'))                         # the London course's site
    ABSTRACT_LINKS = re.compile(r"Registration")                               # its "Important dates" stand on that page
    KNOWN = re.compile(r"Black Tie Dinner|^£100$")                              # an extra of the London course
    HEAD_RE = re.compile(r"^(.{8,120}?),? (\d{1,2})(?:ST|ND|RD|TH)?\s*-\s*(\d{1,2})(?:ST|ND|RD|TH)? ([A-Z]{3,9}) (20\d\d), (LONDON)\b.*$", re.I)

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines = page_lines(html)
        if not any(ln.strip("\u200b ") == "EVENTS" for ln in lines):
            return None
        site = re.search(r'href="(https://www\.esbs(20\d\d)\.eu)(?:/home)?/?"', html)
        out = []
        if site:
            menu = self.get(site[1] + "/home")
            head = re.search(r"(\d+)th Congress of the European Skull Base Society will be held in ([A-Z]\w+), ([A-Z][\w ]+?), (from \d+ to \d+ \w+ 20\d\d)",
                             " ".join(page_lines(menu)))
            if not head or head[4][-4:] != site[2]:
                return None
            pages = {plain(t).strip("\u200b "): urljoin(site[1], u) for u, t in re.findall(r'(?is)<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', menu)}
            start, end = span(head[4])
            out.append({"title": f"{head[1]}th Congress of the European Skull Base Society (ESBS {site[2]})", "booking_url": site[1] + "/home",
                        "start_date": start, "end_date": end, "city": head[2], "country": head[3], "pages": pages})
        for i, ln in enumerate(lines):
            m = self.HEAD_RE.match(ln)
            if m and "ESBS" not in m[1]:                                  # a UK course on the society's page, run by somebody else
                start, end = span(f"{m[2]} - {m[3]} {m[4].title()} {m[5]}")
                title = re.sub(r"\b(Of|And|The|In)\b(?!^)", lambda x: x[0].lower() if x.start() else x[0], m[1].title())
                own = next((re.search(r"(?i)official website:\s*(\S+\.\w+)", x)[1] for x in lines[i:i + 7] if re.search(r"(?i)official website:\s*\S+\.\w+", x)), "")
                if start:
                    out.append({"title": title, "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{mark(title, start)}", "start_date": start,
                                "end_date": end, "city": "London", "country": "United Kingdom", "own": f"https://{own}/" if own and "://" not in own else own,
                                "about": next((x for x in lines[i + 1:i + 3] if len(x) > 80), "")})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, city=shell["city"], country=shell["country"])
        if "pages" not in shell:
            out["organiser_url"], out["description"] = shell["own"], shell["about"]
            return self.masterclass(shell, out) if "queensquareskullbasemasterclass.com" in shell["own"] else None
        out["organiser_name"] = self.ORGANISER
        pages = shell["pages"]
        found = page_lines(self.get(pages["Venue"])) if "Venue" in pages else []
        at = next((i for i, ln in enumerate(found) if ln.startswith("The congress will be held at")), None)
        if at is not None and shell["city"] in " ".join(found[at + 1:at + 5]):
            out["venue_name"], out["venue_address"] = found[at + 1], ", ".join(found[at + 2:at + 5])
        out["organiser_url"] = pages.get("Register")
        fees_url = pages.get("Registration")
        page = self.get(fees_url) if fees_url else ""
        start = date.fromisoformat(shell["start_date"])
        grid = [t for t in tables(page) if "Full congress badges" in plain(t)]
        early_day = next((day_in(ln, start) for ln in page_lines(page) if ln.startswith("Early bird registration deadline")), None)
        if len(grid) != 1 or not early_day or not 0 < (start - early_day).days < 300:
            return None
        tiers, group = [], ""
        for row in event_site._grid(grid[0]):
            name, amount = plain(row[0]), money_of(row[-1], "EUR")
            if amount is None:
                group = {"Full congress badges": "Full congress", "Other": "Full congress", "Day badges": "Day ticket"}.get(name, "")
                continue
            if not group:
                continue                                                 # the dinner, under its own heading
            m = re.fullmatch(r"(.+?)(?: - (early|late) fee(?: - until (.+))?)?", name)
            early = m[2] == "early"
            last = day_in(m[3], start) if early and m[3] else early_day if early else None
            tiers.append(tier([group, m[1], f"{m[2].capitalize()} fee" if m[2] else ""], amount, "EUR", early, last.isoformat() if last else None))
        return whole(tiers, fees_url)

    def masterclass(self, shell: Dict[str, Any], out: Dict[str, Any]) -> Optional[FeeRead]:
        """The London course's own site: a line per day with its place, and the ticket with the price that follows it."""
        days = lambda lines: any(span(ln.partition(" · ")[0].replace("\u2013", "-")) == (shell["start_date"], shell["end_date"]) for ln in lines)     # noqa: E731
        url = shell["own"] + "venues"
        lines = page_lines(self.get(url))
        at = [lines[i + 1:i + 3] for i, ln in enumerate(lines[:-2]) if re.match(r"Day (?:One|Two|Three) · ", ln)]
        if days(lines) and at and all("London" in a[1] for a in at):
            out["venue_name"] = " and ".join(a[0] for a in at)
            out["venue_address"] = "; ".join(a[1] for a in at)
            event_site.give_evidence(out, url, "strong", f"Venue: {out['venue_name']}\nAddress: {out['venue_address']}")
        url = shell["own"] + "register"
        lines = page_lines(self.get(url))
        i = next((i for i, ln in enumerate(lines) if ln == "Early Bird Ticket"), None)
        then = re.search(r"early bird price until \w+ 20\d\d \((£[\d,]+) thereafter\)", lines[i + 1]) if i is not None and i + 2 < len(lines) else None
        early, late = (money_of(lines[i + 2], "GBP"), money_of(then[1], "GBP")) if then else (None, None)
        if not days(lines) or early is None or late is None or not early < late:
            return None
        return whole([tier(["Three-day course", "Early bird"], early, "GBP", True), tier(["Three-day course", "Standard"], late, "GBP")], url)


class ISICEMExtractor(DrawnReader):
    """The Brussels intensive care symposium and the smaller meetings of the same office. Prices of the symposium itself are
    drawn from an address its robots.txt closes, so it gets the link; the smaller meetings have old-style pages of their own."""
    SOCIETY, SPECIALTY, CURRENCY = "ISICEM", "Intensive Care Medicine", "EUR"
    ORGANISER = "ISICEM"
    ROOT = "https://www.isicem.org"
    LISTING_URL = ROOT + "/events"
    DRAWN = re.compile(r"https://www\.isicem\.org/")
    SELECTORS = (("/events", '[data-ga-event="event_click"]'), ("/practical-info", 'h2:has-text("Where")'))
    DAY = r"<strong>(\d\d)/(\d\d)/(20\d\d)</strong>"
    HEADER = re.compile(r'(?is)<a\b[^>]*data-ga-label="header-nav-register"[^>]*>.*?</a>')
    HEADER_RE = re.compile(r"(\d\d)/(\d\d)/(20\d\d) - (\d\d)/(\d\d)/(20\d\d)\s*([^\W\d][\w -]+?) ?, ([^\W\d][\w -]+?)\s*$")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        cards = re.findall(r'(?is)<a\b[^>]*data-ga-event="event_click"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html)
        out = []
        for link, c in cards:
            m = re.search(rf"([\w' -]+), ([A-Z][\w ]+?) (?:on|from) {self.DAY}(?: to {self.DAY})?", c)
            title = plain((re.search(r"(?is)<h3[^>]*>(.*?)</h3>", c) or ["", ""])[1])
            if not m or not title:
                continue
            start = f"{m[5]}-{m[4]}-{m[3]}"
            out.append({"title": re.sub(r" - (20\d\d)$", r" \1", title), "city": m[1].strip(), "country": m[2], "start_date": start,
                        "end_date": f"{m[8]}-{m[7]}-{m[6]}" if m[6] else start, "booking_url": plain(link),
                        "about": " ".join(page_lines(re.sub(r"(?is)^.*?</h3>|<span.*$", " ", c))), "source_url": f"{self.LISTING_URL}#{mark(title, start)}"})
        when, no = self.header(html)
        if cards and not (when and no):                                  # the header is drawn after the cards, its parts one after the other
            when, no = self.header(home := self.drawn(self.ROOT + "/", 'a[data-ga-label="header-nav-register"][data-ga-value*="ISICEM"]'
                                                               ':has(span:has-text("/20")):has(span:text-matches("^[^,/]+, [^,/]+$"))'))
        if cards and not (when and no):
            self.unread.append(f"the main symposium, in the page header ({self.ROOT}/)")
            logger.warning(f"ISICEM: header not understood in {len(home)} characters: {(self.HEADER.findall(home) or ['no such link'])[0][:900]}")
        if when and no:
            out.append({"title": f"{no[1]}th International Symposium on Intensive Care and Emergency Medicine (ISICEM {when[3]})", "booking_url": self.ROOT + "/",
                        "source_url": f"{self.ROOT}/#{when[3]}", "start_date": f"{when[3]}-{when[2]}-{when[1]}", "end_date": f"{when[6]}-{when[5]}-{when[4]}",
                        "city": when[7], "country": when[8], "about": "", "main": True})
        return out if cards else None

    def header(self, html: str) -> Tuple[Optional[re.Match], Optional[re.Match]]:
        """The symposium's dates and town, and its number."""
        link = next((a for a in self.HEADER.findall(html) if "/20" in a), "")
        text = " ".join(plain(re.sub(r"</span>", " ", link)).split())
        return self.HEADER_RE.search(text), re.search(r"(?is)(\d\d)<sup>(?:th|st|nd|rd)</sup>\s*ISICEM", re.sub(r"&lt;(/?sup)&gt;", r"<\1>", html))

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"] = self.ORGANISER
        place(out, city=shell["city"], country=shell["country"])
        out["description"] = shell["about"] if len(shell["about"]) > 60 else None
        if shell.get("main"):
            practical = self.get(self.ROOT + "/practical-info")
            info = page_lines(practical)
            at = next((i for i, ln in enumerate(info[:-2]) if re.match(r"(?i)where\b", ln)), None)       # Where / In the heart of Brussels / venue / address
            if at is not None and any(re.match(rf"(?i)when\b.*{shell['start_date'][:4]}", ln) for ln in info) and shell["city"] in info[at + 2]:
                out["venue_name"], out["venue_address"] = info[at + 1], info[at + 2]
            out["description"] = next((ln for ln in info if ln.startswith("The objectives of this")), None)
            link = re.search(r'href="([^"]*/register\?event=\d+)"', practical)
            out["organiser_url"] = urljoin(url, link[1]) if link else self.ROOT + "/"
            return None
        lines = page_lines(html)
        for i, ln in enumerate(lines):
            m = re.fullmatch(rf"(.{{5,60}}?) ?, {re.escape(shell['city'])}", ln, re.I)
            if m and any(shell["start_date"][:4] in x for x in lines[max(0, i - 3):i]):                 # "HÔTEL LE PLAZA , BRUSSELS" under the dates
                out["venue_name"] = m[1].title() if m[1].isupper() else m[1]
            elif ln == "LOCATION" and i + 2 < len(lines) and re.match(r"\d{4,5} |.*\d", lines[i + 2]):
                out["venue_name"], out["venue_address"] = lines[i + 1].title(), ", ".join(x.strip(" ,") for x in lines[i + 2:i + 4])
            elif ln == "Lieu" and i + 1 < len(lines) and lines[i + 1].startswith("Site : "):
                out["venue_name"] = lines[i + 1][7:].title()
        return None


class ACTRIMSExtractor(SocietyReader):
    """The Forum's site is reused every year. Fee table: heading cells hold a name and a from-to range."""
    SOURCE_TYPE = "single_congress"
    SOCIETY, SPECIALTY, CURRENCY = "ACTRIMS", "Neurology", "USD"
    ORGANISER = "Americas Committee for Treatment and Research in Multiple Sclerosis"
    ROOT = "https://www.forum.actrims.org"
    LISTING_URL = ROOT + "/"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        m = next((x for x in (re.fullmatch(r"([A-Z][\w ]+), ([A-Z][\w ]+) \| (\w+ \d+ ?- ?\d+, (20\d\d))", ln) for ln in page_lines(html)) if x), None)
        if not m:
            return None
        start, end = span(m[3])
        return [{"title": f"ACTRIMS Forum {m[4]}", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{m[4]}", "start_date": start, "end_date": end,
                 "city": m[1]}]

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        year = shell["start_date"][:4]
        out["organiser_name"] = self.ORGANISER
        place(out, city=shell["city"], country="United States")
        travel = self.get(self.ROOT + "/travel")
        venue = re.search(r"(?is)Forum Venue</h\d>\s*<p[^>]*>\s*<strong>(.*?)</strong>(.*?)</p>", travel)
        if venue and f"Forum {year}" in plain(travel) and shell["city"] in venue[2]:
            out["venue_name"], out["venue_address"] = plain(venue[1]), re.sub(r"\s{2,}", ", ", event_site._html.unescape(re.sub(r"<[^>]+>", "  ", venue[2])).strip())
        credit = re.search(rf"Forum {year}.*?maximum of ([\d.]+) ?\*? ?AMA PRA Category 1", " ".join(page_lines(self.get(self.ROOT + "/ce-information"))))
        if credit and float(credit[1]).is_integer():
            out["cpd_points"], out["cpd_accredited"] = int(float(credit[1])), True
        fees_url = self.ROOT + "/register"
        out["organiser_url"] = fees_url
        page = self.get(fees_url)
        found = [t for t in tables(page) if "Delegate" in plain(t) and "EARLY" in plain(t)]
        if len(found) != 1 or f"Forum {year}" not in plain(page):
            return None
        rows = event_site._grid(found[0])
        heads = [re.fullmatch(r"(EARLY|REGULAR|LATE|ONSITE) (.+? - .+)", plain(c)) for c in rows[0][1:]]
        if not all(heads):
            return None
        start, tiers = date.fromisoformat(shell["start_date"]), []
        for r in rows[1:]:
            who = plain(r[0]).split(":")[0]
            for h, cell in zip(heads, r[1:]):
                amount, early = money_of(cell, "USD"), h[1] == "EARLY"
                last = day_in(h[2], start) if early else None
                if amount is None:
                    return None
                tiers.append(tier([who, h[1].capitalize()], amount, "USD", early, last.isoformat() if last else None))
        return whole(tiers, fees_url)


class GRAPPAExtractor(SocietyReader):
    """Cards on the Events page; most have no page of their own yet. The UK workshop's booking page belongs to a drug company
    and asks who is reading, so it is linked and not opened. Other societies' congresses on the page are left out."""
    SOCIETY, SPECIALTY = "GRAPPA", "Rheumatology"
    ORGANISER = "Group for Research and Assessment of Psoriasis and Psoriatic Arthritis"
    LISTING_URL = "https://www.grappanetwork.org/events/"
    KNOWN_EVENTS = re.compile(r"(?i)^abstract submission|grant submission|Seoul|\bKCR\b")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        cards = re.findall(r'(?is)<article class="custompost-item">(.*?)</article>', html)
        out = []
        for c in cards:
            title, where, when = (plain((re.search(rf"(?is)<{t}\b[^>]*>(.*?)</{t}>", c) or ["", ""])[1]) for t in ("h3", "h2", "p"))
            start, end = span(when)
            if not start or "GRAPPA" not in title:
                continue
            link = re.search(r'(?is)<a href="(https?://[^"]+)"', c)
            uk = bool(re.search(r"\bUK\b", title))
            out.append({"title": title, "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{mark(title, start)}", "start_date": start, "end_date": end,
                        "where": "" if uk else where, "country": "United Kingdom" if uk else "", "link": link[1] if link else "", "who": where if uk else ""})
        return out if cards else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, shell["link"]
        parts = [p.strip() for p in shell["where"].split(",") if p.strip()]
        if parts:
            place(out, city=parts[0], country={"USA": "United States"}.get(parts[-1], parts[-1]))
        elif shell["country"]:
            place(out, country=shell["country"])
        if "HCP" in shell["who"].upper():
            out["description"] = "GRAPPA workshop on psoriasis and psoriatic arthritis for UK healthcare professionals only."
        return None


class FMFExtractor(DrawnReader):
    """A site drawn by scripts. The home page's cards give each course or congress; the congress page has the fee and dates."""
    SOCIETY, SPECIALTY, ORGANISER = "FMF", "Obstetrics & Gynaecology", "The Fetal Medicine Foundation"
    ROOT = "http://fetalmedicine.org/website/"
    LISTING_URL = ROOT + "#/"
    DRAWN, SELECTOR = re.compile(re.escape(LISTING_URL) + "$"), ".carousel-title"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        cards = re.split(r'(?=<h2\b[^>]*class="carousel-title")', html)[1:]
        out = {}
        for c in cards:
            title = plain((re.search(r"(?is)<h2[^>]*>(.*?)</h2>", c) or ["", ""])[1])
            facts = [plain(x) for x in re.findall(r'(?is)<span[^>]*class="(?:sub-)?value"[^>]*>(.*?)</span>', c)]
            start, end = span(facts[0]) if facts else (None, None)
            if title and start and len(facts) >= 2:
                world = "World Congress" in title
                own = f"{self.ROOT}congress?categoryName={title.replace(' ', '%20')}" if world else self.LISTING_URL
                out[title] = {"title": title, "booking_url": own, "start_date": start, "end_date": end, "venue": facts[1], "address": facts[2] if len(facts) > 2 else ""}
                if not world:
                    out[title]["source_url"] = f"{self.ROOT}#{mark(title, start)}"
        for c in re.split(r'(?=<div[^>]*class="webinar-content")', html)[1:]:   # "Upcoming courses": online lectures, no page of their own
            c = re.sub(r"(?i)</?span\b[^>]*>", "", c.split('class="upcoming-card')[0])                 # "H<span>ypertensive"
            lines = page_lines(c)
            when = next((re.search(r"\b\d{1,2} [A-Z][a-z]+ +20\d\d\b", ln) for ln in lines if ln.startswith("Date") and re.search(r"20\d\d", ln)), None)
            start, end = span(re.sub(r"\s+", " ", when[0])) if when else (None, None)
            link = re.search(r'(?is)<a\b[^>]*href="(https://[^"]+)"[^>]*>\s*Register here', c)
            if lines and start and link and "/webinar/" in link[1]:
                title = re.sub(r"^Lecture Series - ", "FMF Lecture Series: ", lines[0])
                by = next((ln for ln in lines if re.match(r"Lecturers?:", ln)), "")
                out[title] = {"title": title, "booking_url": self.LISTING_URL, "source_url": f"{self.ROOT}#{mark(title, start)}", "start_date": start,
                              "end_date": end, "register": plain(link[1]), "about": f"An online lecture of {self.ORGANISER}. {by}.".replace(" .", "")}
        return list(out.values()) if cards else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"] = self.ORGANISER
        if shell.get("register"):
            out.update(event_format="online", organiser_url=shell["register"], description=shell["about"])
            return None
        where = location.split_venue(shell["address"], kind="address")
        place(out, shell["venue"], where.city or "", where.country or "")
        out["venue_address"] = shell["address"]
        page = self.drawn(url, '.registration-info:has-text("\u00a3")') if "congress?" in url else ""
        text = " ".join(page_lines(page))
        if shell["title"] not in text:
            return None
        out["description"] = (re.search(r"About the Congress (.{80,600}?\.) Registration", text) or ["", None])[1]
        fee = re.search(r"Registration fee is (\u00a3\d[\d,]*) which includes coffee and lunches", text)
        return whole([tier(["Attendee registration", "coffee and lunches included"], money_of(fee[1], "GBP"), "GBP")] if fee else [], url)

    @staticmethod
    def event_type(title: str) -> str:
        return "workshop" if "Lecture Series" in title or "Training Program" in title else "course" if re.search(r"(?i)\bcourse\b", title) else "conference"


class APSAExtractor(SocietyReader):
    """One annual meeting. The registration page keeps last year's fees until the new ones are out: every heading names its year."""
    SOURCE_TYPE = "single_congress"
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "APSA", "Paediatric Surgery", "American Pediatric Surgical Association", "USD"
    ROOT = "https://apsapedsurg.org"
    LISTING_URL = ROOT + "/continuing-education/events/annual-meeting/"
    LATER_URL = ROOT + "/continuing-education/events/future-meetings/"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines = page_lines(html)
        for i, ln in enumerate(lines[:-3]):
            start, end = span(lines[i + 1])
            if ln == "APSA Annual Meeting" and start:
                city = re.search(r"Join us in (?:sunny )?([A-Z][\w. ]+?)[!.]", lines[i + 2])
                return self.later(start[:4]) + [{"title": f"APSA Annual Meeting {start[:4]}", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{start[:4]}",
                         "start_date": start, "end_date": end, "city": city[1] if city else "", "venue": lines[i + 3] if city and city[1] in lines[i + 3] else ""}]
        return None

    def later(self, this_year: str) -> List[Dict[str, Any]]:
        """The meetings after the next one: name and year / days / hotel / town, on a page of their own."""
        lines, out = page_lines(self.get(self.LATER_URL)), []
        for i, ln in enumerate(lines[:-3]):
            m = re.fullmatch(r"APSA (20\d\d) Annual Meeting", ln)
            start, end = span(f"{lines[i + 1]}, {m[1]}") if m else (None, None)
            town = re.fullmatch(r"([A-Z][\w. ]+?), [\w. ]+ USA", lines[i + 3])
            if start and town and m[1] > this_year:
                out.append({"title": f"APSA Annual Meeting {m[1]}", "booking_url": self.LATER_URL, "source_url": f"{self.LISTING_URL}#{m[1]}",
                            "start_date": start, "end_date": end, "city": town[1], "venue": lines[i + 2]})
        return out

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """The meeting page and its abstract pages speak of the next meeting only."""
        year, shown = str(event.get("start_date"))[:4], re.search(r"(20\d\d) (?:APSA )?(?:Annual Meeting|Abstract)|Annual Meeting[^.]{0,60}(20\d\d)", plain(html))
        return "" if shown and year not in shown.groups() else html

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        year = shell["start_date"][:4]
        out["organiser_name"] = self.ORGANISER
        place(out, shell["venue"], shell["city"], "United States")
        out["description"] = f"The {year} annual meeting of the {self.ORGANISER}" + (f", at the {shell['venue']}." if shell["venue"] else ".")
        if url == self.LATER_URL:
            out["organiser_url"] = url
            return None
        fees_url = self.ROOT + "/registration/"
        out["organiser_url"] = fees_url
        page = self.get(fees_url)
        found = [t for t in tables(page) if f"{year} Registration Fees" in plain(t) and "Regular Member" in plain(t)]
        self._opened.pop(fees_url, None) if not found else None          # last year's page: nothing on it is this meeting's
        if len(found) != 1:
            return None
        rows, tiers = event_site._grid(found[0]), []
        heads = [re.fullmatch(rf"{year} (In Person|Virtual) (By (.+)|.+ and later)", plain(c)) for c in rows[0][1:]]
        if not all(heads):
            return None
        for r in rows[1:]:
            if plain(r[0]).startswith("Optional"):
                break
            for h, cell in zip(heads, r[1:]):
                amount = money_of(cell, "USD")
                last = day_in(h[3], date.fromisoformat(shell["start_date"])) if h[3] else None
                if amount is not None:
                    tiers.append(tier([event_site.label(r[0]), h[1], "Early" if h[3] else "Regular"], amount, "USD", bool(h[3]), last.isoformat() if last else None))
        return whole(tiers, fees_url)


class CFASExtractor(SocietyReader):
    """The events page mixes the society's own events, its members-only webinars and other bodies' congresses, each with a label:
    "CFAS Events" and events in the UK or Ireland are taken, the dinner is not."""
    SOCIETY, SPECIALTY, CURRENCY = "CFAS", "Sexual & Reproductive Health", "CAD"
    ORGANISER = "Canadian Fertility and Andrology Society"
    ROOT = "https://cfas.ca"
    NO_PRICES_AT = re.compile(r"fertilityconference\.org")    # its robots.txt shuts out AI crawlers: linked, never opened
    LISTING_URL = ROOT + "/en-CA/education/events"
    KNOWN_EVENTS = re.compile(r"(?i)president.s dinner|world congress|ESHRE|ASRM 2027|CNS \d+|BFS|\bwebinar")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        rows = [r for r in re.findall(r"(?is)<li\b[^>]*>(.*?)</li>", html) if "<time" in r and "/education/events/" in r]
        out = []
        for r in rows:
            head = re.search(r'(?is)<h3[^>]*>\s*<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', r)
            when = plain((re.search(r"(?is)<time\b[^>]*>(.*?)</time>", r) or ["", ""])[1])
            facts = [plain(x) for x in re.findall(r'(?is)<span class="wrap-anywhere">(.*?)</span>', r)]
            own = re.search(r">\s*CFAS Events\s*</span>", r)
            where = facts[-1] if len(facts) > 1 else ""
            start, end = span(when)
            if not head or not start or re.search(r"(?i)\bdinner\b", head[2]) or not (own or re.search(r"\b(?:United Kingdom|Ireland)\b", where)):
                continue
            title = plain(head[2])
            out.append({"title": title if start[:4] in title or not own else f"CFAS {title}" if "CFAS" not in title else title, "booking_url": urljoin(self.ROOT, head[1]),
                        "start_date": start, "end_date": end, "where": where, "own": bool(own)})
        return out if rows else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        if shell["own"]:
            out["organiser_name"] = self.ORGANISER
        lines = page_lines(html)
        at = lines.index("Event Location") if "Event Location" in lines else None
        where = lines[at + 1:at + 3] if at is not None else shell["where"].split(",", 1)
        if where and not re.match(r"(?i)tb[acd]\b|zoom|online|be a part", where[0]):
            street = re.fullmatch(r"(\D+?) (\d+ .+)", where[0].strip(" ,")) if len(where) > 1 else None               # "Convention Centre 255 Front Street West"
            place(out, (street[1] if street else where[0]).strip(" ,"), country="Canada" if shell["own"] else "United Kingdom" if "United Kingdom" in shell["where"] else "Ireland")
            if len(where) > 1:
                out["venue_address"] = (f"{street[2]}, " if street else "") + where[1].strip()
                town = location.split_venue(where[1].strip(), kind="address")
                out["city"] = town.city or next((c for c in ("Toronto", "Mississauga", "Vancouver", "Montr\u00e9al", "Calgary", "Ottawa") if c in where[1]), None)
        return None


class SMAExtractor(SocietyReader):
    """Dated entries on the Events page; each has a page with a "Pricing is GST inclusive" block. The "pipeline" list below them
    has months only and is not read."""
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "SMA", "Sports & Exercise Medicine", "Sports Medicine Australia", "AUD"
    LISTING_URL = "https://sma.org.au/events/"
    KNOWN_EVENTS = re.compile(r"(?i)course search")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        heads = list(re.finditer(r'(?is)<h3\b[^>]*>\s*(?:<\w+[^>]*>\s*)*<a href="(https://events\.sma\.org\.au/[^"]+)"[^>]*>(.*?)</a>', html))
        for i, h in enumerate(heads):
            part = html[h.end():heads[i + 1].start() if i + 1 < len(heads) else h.end() + 4000]
            text = " ".join(page_lines(part))
            when = re.search(r"Dates?: ?(.+?20\d\d)", text)
            start, end = span(when[1]) if when else (None, None)
            where = re.search(r"Location: ?(\w[\w ,'-]*?)(?= [A-Z][a-z]+ |$)", text)
            if start:
                out.append({"title": plain(h[2]), "booking_url": h[1], "start_date": start, "end_date": end, "where": where[1] if where else ""})
        return out if "Dates:" in plain(html) or heads else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"] = self.ORGANISER
        lines = page_lines(html)
        if shell["where"].startswith("Online"):
            out["event_format"] = "online"
        elif shell["where"]:
            place(out, city=shell["where"], country="Australia")
        if not any(ln.startswith("Pricing is GST inclusive") for ln in lines):
            return None
        tiers = []
        for ln in lines:
            m = re.fullmatch(r"(?i)([\w /-]*\bticket)s?: ?(free|\$\d[\d,.]*)", ln)
            if m:
                tiers.append(tier([m[1].replace("SMA Ticket", "SMA member ticket").replace("SMA Student", "SMA student member").replace("Non-Member Ticket", "Non-member ticket")],
                                  0.0 if m[2].lower() == "free" else float(m[2][1:].replace(",", "")), "AUD"))
        about = next((i for i, ln in enumerate(lines) if ln == "ABOUT THE EVENT"), None)
        if about is not None:
            out["description"] = next((ln for ln in lines[about + 1:about + 4] if len(ln) > 90), None)
        return whole(tiers, url)

    @staticmethod
    def event_type(title: str) -> str:
        return "conference" if re.search(r"(?i)\bconference\b", title) else "workshop"


class GA2LENExtractor(SocietyReader):
    """Cards on the home page link to pages that each have a layout of their own; the event pages now and then answer with error
    500. Fees are read from the two layouts known today and nothing is guessed from another."""
    SOCIETY, SPECIALTY, CURRENCY = "GA2LEN", "Allergy & Immunology", "EUR"
    ORGANISER = "Global Allergy and Asthma Excellence Network"
    LISTING_URL = "https://global-allergy.network/"
    KNOWN = re.compile(r"(?i)10 HCP registrations|5,000 \u20ac")                   # a package for ten people

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        cards = re.findall(r'(?is)<article class="gm-upcoming__card".*?</article>', html)
        out = []
        for c in cards:
            head = re.search(r'(?is)<h3><a href="([^"]+)">(.*?)</a></h3>', c)
            days = [span(plain(x))[0] for x in re.findall(r"\d{1,2} \w{3} 20\d\d", plain(c.split("gm-upcoming__details")[-1]))[:2]]
            if head and days and all(days):
                title = plain(head[2])
                place_ = re.search(r"(?:[\u2013-] ([A-Z]\w+), (\w+)$|\b(Antalya)$|\bin (\w+) (Italy)\b)", title)
                out.append({"title": re.sub(r" [\u2013-] [A-Z]\w+, \w+$| in \w+ Italy, .*$| \w+$(?<=Antalya)", "", title).strip(), "booking_url": head[1], "start_date": days[0],
                            "end_date": days[-1], "city": next((g for g in (place_.groups() if place_ else ()) if g), ""), "country": self._country(title)})
        return out if cards else None

    @staticmethod
    def _country(title: str) -> str:
        return "T\u00fcrkiye" if "Antalya" in title else "Italy" if "Italy" in title else ""

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"] = self.ORGANISER
        lines = page_lines(html)
        text = " ".join(lines)
        city = {"Padua": "Padua"}.get(shell["city"], shell["city"])
        place(out, city=city, country=shell["country"])
        m = re.search(rf"\bLocation: ([A-Z][\w ]+?) in {city}|\b20\d\d,? ([A-Z][\w ]*Hotel(?: \w+)?),? {shell['country']}", text)
        if m:
            out["venue_name"] = (m[1] or m[2]).strip()
        cards = re.findall(r'(?is)<div class="fee-card"><span>(.*?)</span><strong>(.*?)</strong></div>', html)
        if cards:
            got = [(plain(a), money_of(b, "EUR")) for a, b in cards]
            return whole([tier([a], v, "EUR") for a, v in got], url) if all(v is not None for _a, v in got) else None
        return self.gafa_fees(html, shell["start_date"][:4], url)

    def check(self, out: Dict[str, Any], own: str) -> Any:
        net = [float(t["price_gbp"]) / 1.22 for t in out.get("pricing_tiers") or [] if "VAT" in t["tier_label"]]          # the page prints them without VAT
        self.sibling_prices = [round(x, 2) for x in net]
        return super().check(out, own)

    @staticmethod
    def gafa_fees(html: str, year: str, url: str) -> Optional[FeeRead]:
        """Net prices with the VAT rate in the heading: stored with VAT, like every price on the site."""
        found = [t for t in tables(html) if "HCP" in plain(t) and "Fee" in plain(t)]
        rate = re.search(r"Fee \(VAT (\d+)% \s*[\u2013-] Not included\)", plain(found[0])) if len(found) == 1 else None
        if not rate:
            return None
        gross, note, tiers = 1 + int(rate[1]) / 100, f"incl. {rate[1]}% VAT", []
        for r in event_site._grid(found[0])[1:]:
            names, sums = page_lines(r[0]), re.findall(r"(\d[\d,]*) \u20ac", plain(r[-1]))
            if len(names) != len(sums) or not names:
                return None
            for n, s in zip(names, sums):
                when = re.fullmatch(r"(HCP .+?) \((?:1 ?st call )?(?:(\d\d)\.(\d\d) \u2013 )?(\d\d)\.(\d\d)\)", n)
                early = bool(when) and "Early" in n
                name = f"{when[1]} \u00b7 until {date(int(year), int(when[5]), int(when[4])):%-d %B}" if when and when[2] else when[1] if when else n
                last = date(int(year), int(when[5]), int(when[4])).isoformat() if early else None
                tiers.append(tier([name, note], round(float(s.replace(",", "")) * gross, 2), "EUR", early, last))
        lines = page_lines(html)
        for a, b in zip(lines, lines[1:]):                               # one more ticket, outside the table
            m = re.match(rf"([\d,]+) \u20ac EURO \u2013 \(VAT {rate[1]}% \u2013 Not included\)", b)
            if m and a == "For Industry individual representative":
                tiers.append(tier(["Industry individual representative", note], round(float(m[1].replace(",", "")) * gross, 2), "EUR"))
        return whole(tiers, url)


class ANZSPEDExtractor(SocietyReader):
    """The calendar lists the society's meetings beside other bodies' congresses: its own meetings, online sessions and anything
    in the UK or Ireland are taken. Fees stand behind the booking form of the meetings' own sites; the site itself names the venue."""
    SOCIETY, SPECIALTY, CURRENCY = "ANZSPED", "Paediatric Endocrinology", "AUD"
    ORGANISER = "Australia and New Zealand Society for Paediatric Endocrinology and Diabetes"
    LISTING_URL = "https://anzsped.org/Web/Events/Events_Calendar.aspx"
    KNOWN_EVENTS = re.compile(r"(?i)IMPE|ESPE|PedNeo|Fellows' School")

    @staticmethod
    def event_type(title: str) -> str:
        return "workshop" if "In Focus" in title else SocietyReader.event_type(title)              # half-day online sessions

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        rows = re.split(r'(?=<div class="SearchResultSummary">)', html)[1:]
        out = []
        for r in rows:
            head = re.search(r'(?is)<a\b[^>]*ResultLink"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', r)
            text = plain(re.search(r'(?is)AbstractLabel">(.*?)</span>\s*</div>', r)[1]) if "AbstractLabel" in r else ""
            when, where = re.search(r"When: (.+?20\d\d)", text), re.search(r"Where: (.+)$", text)
            if not head or not when or not where:
                continue
            title, (start, end) = re.sub(r"\s+", " ", plain(head[2])), span(when[1].replace("\u2013", "-"))
            own = "ANZSPED" in text or title.startswith("In Focus")
            if not start or not (own or re.search(r"\b(?:UK|United Kingdom|Ireland)\b", where[1])) or "Fellows" in title:
                continue
            topic = re.match(r"TOPIC: (.+?) When:", text)
            if title.startswith("In Focus"):
                title = "ANZSPED " + title + (f" - {topic[1].rstrip('.')}" if topic else "")
            elif "ANZSPED" not in title and own:
                title = title.replace("Annual Scientific", "ANZSPED Annual Scientific")
            out.append({"title": title, "booking_url": urljoin(self.LISTING_URL, plain(head[1])), "start_date": start, "end_date": end, "where": where[1], "own": own,
                        "about": re.sub(r"\s*When: .*$", "", text)})
        return out if rows else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        if shell["own"]:
            out["organiser_name"] = self.ORGANISER
        if shell["where"].startswith("Online"):
            out["event_format"] = "online"
        else:
            town, _, rest = shell["where"].partition(", ")
            out["_location_authoritative"] = True                         # "Where: Manly, NSW" is a town, not a venue to be read again
            place(out, city=town, country="Australia" if rest in ("VIC", "NSW", "WA", "QLD", "SA", "TAS", "ACT", "NT") else rest)
            venue = re.search(r"\bat (?:the )?(Royal Children's Hospital Melbourne)", shell["about"])
            if venue:
                out["venue_name"] = venue[1]
            if re.search(r"(?i)\bhybrid\b", shell["about"]):
                out["event_format"] = "hybrid"
        site = re.search(r'(?is)<a\b[^>]*href="(https?://(?!anzsped)[^"]+)"[^>]*>\s*CLICK HERE\s*(?:</a>\s*)?to go to conference (?:web)?site\b', html)
        if site:
            out["organiser_url"] = site[1]
            lines = page_lines(self.get(site[1])) if shell["own"] and out.get("city") and not out.get("venue_name") else []
            at = next((i for i, ln in enumerate(lines[:-2]) if ln == "CONFERENCE VENUE"), None)
            name = " ".join(lines[at + 1].split()) if at is not None else ""
            if 5 < len(name) < 80 and out["city"] in " ".join(lines[at + 1:at + 3]) and shell["title"][:4] in " ".join(lines[:at]):
                out["venue_name"] = name
                event_site.give_evidence(out, site[1], "strong", name)
        if len(shell["about"]) > 60 and not shell["about"].startswith("TOPIC"):
            out["description"] = shell["about"]
        return None


class EVRSExtractor(SocietyReader):
    """The full calendar has every activity (the home page only a few); the annual meeting has a site of its own, reused every
    year. Its fee page still says "Registration fees will be published soon" above two amounts: read once that line is gone."""
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "EVRS", "Ophthalmology", "European VitreoRetinal Society", "EUR"
    LISTING_URL = "https://evrsglobal.com/events/list/"
    MEETING = "https://meeting.evrsglobal.com"
    OTHER_FEES = re.compile(r"Registration fees will be published soon\.")          # below it stands the last meeting's table
    KNOWN_EVENTS = re.compile(r"(?i)bridge of light awards 20\d\d$")              # a picture competition; its final is a webinar, read

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        rows = re.findall(r'(?is)<article\b[^>]*class="([^"]*tribe-events-calendar-list__event\b[^"]*)"[^>]*>(.*?)</article>', html)
        out = []
        for kind, c in rows:
            head = re.search(r'(?is)<a\s+href="([^"]+)"[^>]*class="[^"]*event-title-link[^"]*"[^>]*>(.*?)</a>', c)
            when = plain((re.search(r'(?is)<time\b[^>]*event-datetime"[^>]*>(.*?)</time>', c) or ["", ""])[1])
            start, end = span(with_year(re.sub(r"(?i) ?@ ?\d{1,2}:\d\d [ap]m| - \d{1,2}:\d\d [ap]m", "", when), today))
            if not head or not start:
                self.unread.append(f"{plain(head[2]) if head else plain(c)[:60]}: day not read ({when})")
                continue
            title, link = plain(head[2]), head[1]
            shell = {"title": title, "booking_url": link, "start_date": start, "end_date": end, "meeting": link.startswith(self.MEETING)}
            if shell["meeting"]:
                shell["source_url"] = f"{self.MEETING}/#{start[:4]}"
            elif "tribe_events_cat-webinar" not in kind:
                continue
            out.append(shell)
        return out if rows else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"] = self.ORGANISER
        if not shell["meeting"]:
            out["event_format"], out["event_type"] = "online", "workshop"           # the calendar's Webinar category
            return None
        info = page_lines(self.get(self.MEETING + "/information/"))
        at = info.index("Meeting venue") if "Meeting venue" in info else None
        number = shell["title"].split()[0]
        if at is not None and any(f"The {number} EVRS Meeting" in ln for ln in info):
            m = re.fullmatch(r"(.+), (\w+)", info[at + 1])
            if m:
                place(out, m[1], m[2], {"Tunis": "Tunisia"}.get(m[2], ""))
        fees_url = self.MEETING + "/registration/"
        out["organiser_url"] = fees_url
        lines = page_lines(self.get(fees_url))
        if any("fees will be published soon" in ln or "November" in ln for ln in lines):
            return None
        pairs = [(a, money_of(b, "EUR")) for a, b in zip(lines, lines[1:]) if a in ("Daily Fee", "Full Meeting")]
        return whole([tier([a], v, "EUR") for a, v in pairs if v is not None], fees_url)


class ICREExtractor(DrawnReader):
    """The residency education conference of the Royal College of Physicians and Surgeons of Canada; one site, reused every year."""
    SOURCE_TYPE = "single_congress"
    SOCIETY, SPECIALTY, CURRENCY = "ICRE", "Medical Education", "CAD"
    ORGANISER = "Royal College of Physicians and Surgeons of Canada"
    LISTING_URL = "https://icre.royalcollege.ca/en"
    KNOWN_EVENTS = re.compile(r"(?i)\bcall for\b|program administrators|conference information")
    SELECTORS = (("/en", 'h2:has-text("20")'),)

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines = page_lines(html)
        for ln in lines:
            m = re.search(r"(\w+ \d+ ?- ?\d+, (20\d\d)) \| ([A-Z]\w+), Canada", ln)
            if m:
                start, end = span(m[1])
                return [{"title": f"ICRE {m[2]}: International Conference on Residency Education", "booking_url": self.LISTING_URL,
                         "source_url": f"{self.LISTING_URL}#{m[2]}", "start_date": start, "end_date": end, "city": m[3]}]
        return None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, self.LISTING_URL + "/registration"
        place(out, city=shell["city"], country="Canada")
        self.get(self.LISTING_URL + "/registration")                     # "coming soon" until May: the self-check says when fees appear
        return None
