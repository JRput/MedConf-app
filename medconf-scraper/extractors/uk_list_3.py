"""Masterlist v2, UK and Ireland, second round (priority 2), second half: the British Society of Echocardiography, BSNR, BSPR, BSSR,
the FFLM, IDSI, ISEH, REaSoN, SEA UK, SSA, SRT, UKBCG, UKNOS and UKCS."""
import json
import re
from datetime import date
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

from . import event_site
from .event_site import FeeRead, page_lines, plain, tier
from .main_list_1 import day, ld_events, links
from .main_list_3 import about, days, spot
from .society_reader import SocietyReader, day_in, span, tables, whole
from .uk_list_2 import _POUNDS, _UK, OneMeetingReader, between, pounds
from .world_societies import mark, place


def after_line(lines: List[str], rx: str, n: int = 1) -> str:
    """The n-th line after the first that matches."""
    i = next((i for i, ln in enumerate(lines) if re.search(rx, ln)), None)
    return lines[i + n] if i is not None and i + n < len(lines) else ""


class BSEchoExtractor(SocietyReader):
    """Its list has a card for each event; the event page gives "When", "Where" and a small fee table. Exams, the accreditation
    clinics that go with them, and the workshop an American society runs are left out."""
    SOCIETY, SPECIALTY, ORGANISER = "BSE", "Cardiology", "British Society of Echocardiography"
    LISTING_URL = "https://www.bsecho.org/iCore/Events/Events_List.aspx"
    KNOWN_EVENTS = re.compile(r"(?i)accreditation clinic|\bexam(?:ination)?s?$|written exam|practical (?:exam|assessment)|exam (?:sitting|week)|heart tank|annual general meeting")
    LEFT_KEYS = re.compile(r"EventKey=(?:CXG|PXG|PXH|WXG|REG)\d")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        rows = re.findall(r'(?s)<a id="[^"]*_ResultLink"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html)
        for at, name in dict.fromkeys(rows):
            url, title = urljoin(self.LISTING_URL, event_site._html.unescape(at)), plain(name)
            left = self.LEFT_KEYS.search(url)
            when = after_line(page_lines(self.get(url)), r"^When$")
            got = [f"{y}-{m}-{d}" for d, m, y in re.findall(r"(\d\d)/(\d\d)/(20\d\d)", when)] or [f"{y}-{int(m):02d}-{int(d):02d}" for m, d, y in re.findall(r"\b(\d+)/(\d+)/(20\d\d) \d+:\d\d [AP]M", when)]
            if re.search(r"\d [AP]M", when):                             # the browser is given "1/25/2027 10:00 AM"
                got = [f"{y}-{int(m):02d}-{int(d):02d}" for m, d, y in re.findall(r"\b(\d+)/(\d+)/(20\d\d)", when)]
            if left:
                self.left_out += [(got[0], got[-1])] if got else []
            elif not got:
                self.unread.append(f"{title}: day not read")
            else:
                title = title if "BSE" in title or "Midlands" in title or "Morphology" in title else f"BSE {title[0].lower()}{title[1:]}" if title.startswith(("Exam", "Inter")) else f"BSE {title}"
                out.append({"title": title if got[0][:4] in title else f"{title} ({got[0][:4]})", "booking_url": url, "start_date": got[0], "end_date": got[-1]})
        return out if rows else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines, text = page_lines(html), " ".join(page_lines(html))
        at = after_line(lines, r"^Where$")
        if re.search(r"(?i)\bzoom\b|\bwebinar\b", f"{at} {shell['title']}") or re.search(r"(?i)\b(?:online|virtual) (?:course|via)\b|(?:held|hosted) (?:online|virtually|via zoom)|(?:via|on) zoom", text):
            out["event_format"] = "online"
        elif at and at != "UNITED KINGDOM":
            m = re.match(r"(.+?) ([A-Z]{4,}(?: [A-Z]{4,})*)(?: ([A-Z]{1,2}\d[\dA-Z]? \d[A-Z]{2}))? (UNITED KINGDOM|IRELAND)$", at)
            if m:
                name = re.split(r" (?=\d+ [A-Z]|Eccles St)", m[1])[0]
                place(out, name, m[2].title(), "Ireland" if m[4] == "IRELAND" else _UK)
                out["venue_address"] = f"{m[1]}, {m[2].title()}" + (f" {m[3]}" if m[3] else "")
        ours = "organised by an external provider" not in text
        out.update(organiser_name=self.ORGANISER if ours else "", organiser_url=url, description=about(between(lines, r"^Yammer$", r"^When$"), re.compile(r"(?i)purchase order|registrations? will|on demand access|booking terms|external provider|log ?in|click ")))
        if "On demand" in lines and "In person" in lines:
            out["event_format"] = "hybrid"
            return whole(self.two_ways(lines, shell["start_date"]), url)
        per_day = re.search(rf"costs? {_POUNDS} per (day|person)(?: with a minimum of (\d) days)?", text)
        if per_day:
            return whole([tier([f"Per day (minimum {per_day[3]} days)" if per_day[3] else "Per day" if per_day[2] == "day" else "Course fee"], pounds(per_day[1]), "GBP")], url)
        got = [(who, m[1]) for who, cost in zip(lines, lines[1:]) for m in [re.fullmatch(_POUNDS, cost)] if m and re.fullmatch(r"(?i)(?:non[- ])?member", who)]
        beside = re.search(rf" Member Non-member Webinar {_POUNDS} {_POUNDS} ", text)                        # the same table, lying on its side
        got = got or ([("Member", beside[1]), ("Non-member", beside[2])] if beside else [])
        return whole([tier([who.capitalize().replace("Non member", "Non-member")], pounds(cost), "GBP") for who, cost in got], url) if len(got) == text.count("\u00a3") else None

    @staticmethod
    def two_ways(lines: List[str], start: str) -> List[Dict[str, Any]]:
        """"Member - early bird", then the price in the hall and the one for the recording; the early price's last day stands beside it."""
        out, until = [], None
        for i, ln in enumerate(lines[:-2]):
            m = re.fullmatch(r"(Member|Non-member) - (early bird|standard|late)", ln)
            got = [re.fullmatch(_POUNDS, x) for x in lines[i + 1:i + 3]]
            if not m or not all(got):
                continue
            if m[2] == "early bird" and not until:
                until = span(re.sub(r"^\w+day ", "", lines[i + 3]))[0]
            for how, cost in zip(("In person", "On demand"), got):
                early = m[2] == "early bird"
                out.append(tier([m[1], how, m[2].capitalize()], pounds(cost[1]), "GBP", early, until if early else None))
        return out if len(out) == 12 and until else []


class BSNRExtractor(SocietyReader):
    """A table: day and hour, title, place. The coming ones are the monthly grand rounds, online."""
    SOCIETY, SPECIALTY, ORGANISER = "BSNR", "Radiology", "British Society of Neuroradiologists"
    LISTING_URL = "https://bsnr.org.uk/events/"
    ABOUT_ON_PAGE = False

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        rows = re.findall(r'(?s)<td data-label="Dates">\s*(\d\d)/(\d\d)/(20\d\d).*?</td>\s*<td data-label="Title">\s*<a href="([^"]+)">(.*?)</a>\s*</td>\s*<td data-label="Location">(.*?)</td>', html)
        return [{"title": re.sub(r", UK$|, Northern Ireland$", "", plain(t)) + f" ({y})", "booking_url": u, "start_date": f"{y}-{m}-{d}", "end_date": f"{y}-{m}-{d}", "at": plain(at)}
                for d, m, y, u, t, at in rows if f"{y}-{m}-{d}" >= today.isoformat()] if rows else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        if shell["at"].lower() == "online":
            out["event_format"] = "online"
        else:
            name, _address, town = spot(shell["at"])
            place(out, name, town, _UK)
        out.update(organiser_name=self.ORGANISER, organiser_url=next((u for t, u in links(html, url) if t.startswith("Grand Rounds")), url),
                   description=next((ln for ln in page_lines(html) if ln.startswith("Hosted by ")), ""))
        return None


class BSPRExtractor(SocietyReader):
    """The annual meeting is a line on the home page; courses of others are news. The European congress in Harrogate is on the
    site from the ESPR itself."""
    SOCIETY, SPECIALTY, ORGANISER = "BSPR", "Radiology", "British Society of Paediatric Radiology"
    LISTING_URL = "https://www.bspr.co.uk/"
    KNOWN_EVENTS = re.compile(r"(?i)\bESPR\b|forum meeting|selected charit")
    KNOWN = re.compile(r"(?i)conference dinner")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        text, out = " ".join(page_lines(html)), []
        m = re.search(r"next BSPR Annual Scientific Meeting will be held in ([A-Z][a-z]+) on the (\d+)-(\d+)\w* ([A-Z][a-z]+) (20\d\d)", text)
        if m:
            start, end = span(f"{m[2]} {m[4]} {m[5]}")[0], span(f"{m[3]} {m[4]} {m[5]}")[0]
            site = next((u for t, u in links(html, self.LISTING_URL) if t.startswith("Click here for the conference")), self.LISTING_URL)
            out.append({"title": f"BSPR Annual Scientific Meeting {m[5]}", "booking_url": site, "source_url": f"{self.LISTING_URL}#asm-{m[5]}", "start_date": start, "end_date": end, "town": m[1]})
        for t, u in dict.fromkeys(links(html, self.LISTING_URL)):
            run = re.search(r",? (\d+)-(\d+)(?:st|nd|rd|th) ([A-Z][a-z]+) (20\d\d)$", t) if "/news/" in u and not self.KNOWN_EVENTS.search(t) else None
            if run:
                start, end = (span(f"{d} {run[3]} {run[4]}")[0] for d in (run[1], run[2]))
                title = re.sub(r", In- ?Person$", "", t[:run.start()])
                out.append({"title": f"{title} ({run[4]})", "booking_url": u, "start_date": start, "end_date": end, "town": ""})
        return out if out or "British Society of Paediatric Radiology" in text else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        if shell["town"]:
            place(out, "", shell["town"], _UK)
            out.update(organiser_name=self.ORGANISER, organiser_url=url)
            self.ABOUT_ON_PAGE = False                           # programme, tickets and venue still say "to follow"
            return None
        if "GOSH" in shell["title"]:
            place(out, "Great Ormond Street Hospital", "London", _UK)
        out.update(organiser_name="", organiser_url=next((u for t, u in links(html, url) if re.search(r"(?i)click here|here", t) and "bspr.co.uk" not in u), url), description=next((ln for ln in lines if ln.startswith("Join us for")), ""))
        return None


class BSSRExtractor(SocietyReader):
    """The next meeting stands above "Past Events". Tickets are sold on ti.to, whose page is drawn by scripts."""
    SOCIETY, SPECIALTY, ORGANISER = "BSSR", "Radiology", "British Society of Skeletal Radiologists"
    LISTING_URL = "https://bssr.org.uk/events/"
    KNOWN = re.compile(r"(?i)per night|dinner|members' meal|^\u00a3(?:50|70)$")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        top = html.split('id="pastEvents"')
        if len(top) != 2:
            return None
        out = []
        for m in re.finditer(r'<h1[^>]*>([^<]*)</h1><span[^>]*>([^<]*)</span><p[^>]*>([^<]*)</p><a[^>]*href="(/events/[^"]+)"', top[0].replace("<!-- -->", "")):
            title, first = plain(m[1]), days(plain(m[2]).replace(",", ""))[0]
            run = days(plain(m[3])[len(title):].strip())
            if not first:
                self.unread.append(f"{title}: day not read")
                continue
            out.append({"title": title if first[:4] in title else f"{title} ({first[:4]})", "booking_url": urljoin(self.LISTING_URL, m[4]), "start_date": first, "end_date": run[1] if run[0] == first else first})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        shop = next((u for _t, u in links(html, url) if re.match(r"https?://(?:www\.)?ti\.to/", u)), "")
        tab = self.page or getattr(getattr(self, "browser", None), "page", None)
        sold = page_lines(event_site.shown(shop, tab, ".tito-price")) if shop else []
        out.update(organiser_name=self.ORGANISER, organiser_url=shop or url, description=about(lines, re.compile(r"(?i)allocated|sincere thanks|abstract submission|guest speakers")))
        name, address, town = spot(next((ln for ln in sold[:8] if re.search(r"[A-Z]{1,2}\d+ \d[A-Z]{2}$", ln)), ""))
        if town:
            place(out, "Surgeons Quarter, Mission Hall" if "Mission Hall" in address else name, town, _UK)
            out["venue_address"] = address
        elif "Surgeons Quarter, Edinburgh" in " ".join(lines):
            place(out, "Surgeons Quarter", "Edinburgh", _UK)
        got = [(who, m[1]) for who, cost in zip(sold, sold[1:]) for m in [re.fullmatch(_POUNDS, cost)] if m and not re.search(r"(?i)dinner", who)]
        tiers = []
        for who, cost in got:
            m = re.fullmatch(r"(.+?) \((?:Members only|(Non Members|Members|Student) price)\)", who)
            if not m:
                return None                                       # not the ticket names we know
            part = re.sub(r"^(Day [\d &]+) - BSSR (Refresher Course)$", r"\2 \1", m[1])
            tiers.append(tier([{"Non Members": "Non-member", "Student": "Student"}.get(m[2] or "", "Member"), part], pounds(cost), "GBP"))
        return whole(tiers, shop)


class FFLMExtractor(SocietyReader):
    """The events shelf of its shop, several pages, the coming ones first. Kept: its own, and other bodies' with a place in the UK;
    other bodies' webinars and the congress in The Hague are left out."""
    SOCIETY, SPECIALTY, ORGANISER = "FFLM", "Forensic & Legal Medicine", "Faculty of Forensic & Legal Medicine"
    LISTING_URL = "https://fflm.ac.uk/product-category/events/"
    KNOWN_EVENTS = re.compile(r"(?i)Institute for Addressing Strangulation Webinar|International Academy of Legal Medicine|poster competition|medal|recordings|subcommittee meeting")
    OLDER_PAGES = re.compile(r"product-category/events/page/")               # `list_events` goes on until a page has no coming event
    KNOWN = re.compile(r"(?i)gala dinner|per individual module|^\u00a3 ?(?:77|545|666|198|231|100|125)\.00$|^CPD Points: \d+$")          # with the dinner; last year's recordings; points still "pending"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, page, n = [], html, 1
        while page and n < 12:
            cards = re.findall(r'(?s)<li class="product [^"]*?(product-type-\w+)[^"]*">\s*<a href="([^"]+)".*?<h2[^>]*>(.*?)</h2>(.*?)</li>', page)
            if not cards and n == 1:
                return None
            coming = 0
            for kind, url, name, rest in cards:
                title, said = plain(name), [plain(p) for p in re.findall(r"(?s)<p>(.*?)</p>", rest)]
                start, end = days(" - ".join(x for x in said[0].split(" - ") if x)) if said and " - " not in said[0] else self.run(said[0]) if said else (None, None)
                if not start:
                    if today.year <= int((re.findall(r"20\d\d", title) or ["0"])[-1]):
                        self.unread.append(f"{title}: day not read")
                    continue
                if end < today.isoformat():
                    continue
                coming += 1
                at = said[1] if len(said) > 1 and said[1] != "More" else ""
                external = kind == "product-type-external" and "FFLM" not in title
                if self.KNOWN_EVENTS.search(title) or external and (not at or at == "Virtual") and "FMERSA" not in title:
                    self.left_out.append((start, end))
                    continue
                full = title.replace("FFLM Course in", "FFLM Course in")
                mon = f"{date.fromisoformat(start):%B %Y}" if "Course in General Forensic Medicine" in title else start[:4]
                out.append({"title": full if start[:4] in full else f"{full} ({mon})", "booking_url": url, "start_date": start, "end_date": end, "at": at})
            if not coming:
                break
            n += 1
            page = self.get(f"{self.LISTING_URL}page/{n}/")
            if not page:
                self.unread.append(f"page {n} of the events was not read")
        return out

    @staticmethod
    def run(text: str):
        a, b = text.split(" - ")[:2]
        return days(a)[0], days(b)[0]

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        head = next((i for i, ln in enumerate(lines) if ln.startswith("Home / ")), 0)
        lines = lines[head + 1:next((i for i, ln in enumerate(lines) if i > head and ln in ("Quick links", "Booking Form", "*Required")), len(lines))]
        text = " ".join(lines)
        ours = "Type: Internal" in lines or shell["title"].startswith("FFLM")
        at = between(lines, r"^Location$", r"^Type:")
        venue = shell["at"] if shell["at"] not in ("", "Virtual") else ""
        said = re.search(r"(?:Venue|Location): (.+?)(?: Further| To book|$)", text)
        if "FMERSA" in shell["title"]:
            place(out, "The Innovation Centre, Manchester University", "Manchester", _UK)
            out.update(event_format="hybrid", event_type="course", organiser_name="Saint Mary's Sexual Assault Referral Centre")
        elif venue:
            where = said[1] if said else ", ".join(x for x in at if x not in (",", "United Kingdom")) or text
            town = next((t for t in ("Templepatrick", "Birmingham", "Manchester", "Edinburgh", "London") if t in where), spot(where)[2])
            place(out, re.sub(rf"^The (?=Bridgewater)|, {town}.*$", "", venue), town, _UK)
            code = [ln for ln in at if re.search(r"[A-Z]{1,2}\d+ \d[A-Z]{2}", ln)]
            if code or said and re.search(r"\d[A-Z]{2}\b", said[1]):
                out["venue_address"] = said[1].strip() if said else ", ".join(x for x in at if x not in (",", "United Kingdom"))
        else:
            out["event_format"] = "online"
        if re.search(r"Virtual attendance will also be available", text) or re.search(r"combines both in.person and remote", text):
            out["event_format"] = "hybrid"
        if ours:
            out["organiser_name"] = self.ORGANISER
        elif "IFAS" in shell["title"]:
            out["organiser_name"] = "Institute for Addressing Strangulation"
        elif "Saint Mary" in shell["title"]:
            out["organiser_name"] = "Saint Mary's Sexual Assault Referral Centre"
        book = next((u for t, u in links(html, url) if "website" in t.lower() and "fflm.ac.uk" not in u or "Manchester & Cheshire" in t), "")
        self.ABOUT_ON_PAGE = False
        out.update(organiser_url=book or url, description=about(lines, re.compile(r"(?i)event will be recorded|remote attendees|sessions will be recorded|to book your place|discounts? |refund|personal device|ticket|multi bo|^FFLM Webinar|:: Manchester")) or next((ln for ln in lines if ln.startswith("Join us for our")), ""))
        given = re.search(r"CPD Points: (\d+)", text)
        if given and "CPD Pending" not in text:
            out["cpd_points"], out["cpd_accredited"] = int(given[1]), True
            event_site.give_evidence(out, url, "own_page", given[0])
        return self.fees(shell, html, lines, url)

    def fees(self, shell: Dict[str, Any], html: str, lines: List[str], url: str) -> Optional[FeeRead]:
        text = re.sub(r"\u00a3 ", "\u00a3", " ".join(lines))
        tiers: List[Dict[str, Any]] = []
        for table in tables(html):                                 # the annual conference: a table for the hall, one for the screen
            grid = [[plain(c) for c in r] for r in event_site._grid(table)]
            if not grid or "FFLM Member" not in grid[0]:
                continue
            how = "Virtual" if tiers else "In person"
            for row in grid[1:]:
                if "Dinner" in row[0]:
                    continue
                for who, cost in zip(grid[0][1:], row[1:]):
                    m = re.fullmatch(_POUNDS, cost)
                    if m:
                        tiers.append(tier([who, how, re.sub(r" (?:May|\w+) 20\d\d$", lambda x: x[0][:-5], row[0])], pounds(m[1]), "GBP"))
        if tiers:
            return whole(tiers, url)
        kinds = re.search(r'data-product_variations="([^"]+)"', html)
        early = re.search(rf"Early bird Ticket {_POUNDS} Charity / Student Ticket {_POUNDS} Standard Ticket {_POUNDS}", text)
        if early:
            return whole([tier(["Early Bird"], pounds(early[1]), "GBP", True), tier(["Charity / student"], pounds(early[2]), "GBP"), tier(["Standard"], pounds(early[3]), "GBP")], url)
        if kinds:
            for v in json.loads(event_site._html.unescape(kinds[1])):
                tiers.append(tier([str(next(iter(v["attributes"].values()), "")).replace("Non Member", "Non-member")], float(v["display_price"]), "GBP"))
            return whole(tiers, url)
        modules = re.search(rf"{_POUNDS} per individual module\. Booking both modules reduces the fees to {_POUNDS}", text)
        if modules:
            return whole([tier(["All delegates", "One module"], pounds(modules[1]), "GBP"), tier(["All delegates", "Both modules"], pounds(modules[2]), "GBP")], url)
        both = re.search(rf"Non-member Price: {_POUNDS} Member Price: {_POUNDS}", text)
        if both:
            return whole([tier(["FFLM member"], pounds(both[2]), "GBP"), tier(["Non-member"], pounds(both[1]), "GBP")], url)
        one = re.search(rf"(?<!ember )Price: {_POUNDS}", text)
        return whole([tier(["All delegates"], pounds(one[1]), "GBP")], url) if one else None


class IDSIExtractor(OneMeetingReader):
    """The home page names the next annual meeting; its page (programme, registration) appears nearer the day."""
    SOCIETY, SPECIALTY, ORGANISER = "IDSI", "Infectious Disease", "Infectious Diseases Society of Ireland"
    LISTING_URL = "https://idsociety.ie/"
    WHEN = re.compile(r"Annual Scientific Meeting (\d.{5,30}? 20\d\d)")
    TITLE, VENUE, CITY, COUNTRY = "IDSI Annual Scientific Meeting", "Metropole Hotel", "Cork", "Ireland"
    ABOUT_ON_PAGE = False


class ISEHExtractor(SocietyReader):
    """Events calendar. The charity run is left out."""
    SOCIETY, SPECIALTY, ORGANISER = "ISEH", "Sports & Exercise Medicine", "Institute of Sport, Exercise & Health"
    LISTING_URL = "https://iseh.co.uk/events"
    KNOWN_EVENTS = re.compile(r"(?i)\brun\b")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        for e in ld_events(html):
            title, start = plain(e.get("name") or ""), day(e.get("startDate"))
            if self.KNOWN_EVENTS.search(title):
                self.left_out.append((start, day(e.get("endDate")) or start))
                continue
            title = title if title.startswith("ISEH") else f"ISEH {title}"
            out.append({"title": title if start[:4] in title else f"{title} ({start[:4]})", "booking_url": e.get("url"), "start_date": start, "end_date": day(e.get("endDate")) or start, "at": e.get("location") or {}})
        return out if out or "tribe-events" in html else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines, at = page_lines(html), shell["at"]
        lines = between(lines, r"All Events$", r"^Add to calendar$")
        if re.search(r"(?i)\bwebinar\b", shell["title"]) or not at:
            out["event_format"] = "online"
        else:
            addr = at.get("address") or {}
            place(out, plain(at.get("name") or ""), addr.get("addressLocality") or "", _UK)
            out["venue_address"] = ", ".join(x for x in (addr.get("streetAddress"), addr.get("addressLocality"), addr.get("postalCode")) if x)
        out.update(organiser_name=self.ORGANISER, organiser_url=next((u for _t, u in links(html, url) if "eventbrite" in u), url), description=about(lines))
        if any(ln.startswith("This event is now sold out") for ln in lines):
            out["is_sold_out"] = True
            event_site.give_evidence(out, url, "own_page", next(ln for ln in lines if ln.startswith("This event is now sold out")))
        return whole([tier(["All delegates"], 0.0, "GBP")], url) if any(re.match(r"This FREE\b", ln) for ln in lines) else None


class REaSoNExtractor(OneMeetingReader):
    """One neonatal meeting a year. Registration page: a box for each ticket (price, who, "Late bird", bed or not, days)."""
    SOCIETY, SPECIALTY, ORGANISER = "REaSoN", "Neonatology", "REaSoN Neonatal Meeting (CFS Events)"
    LISTING_URL = "https://www.reasonmeeting.co.uk/"
    WHEN = re.compile(r"\w+day (\d+)\w* - \w+day (\d+\w* [A-Z][a-z]+ 20\d\d)")
    KNOWN = re.compile(r"(?i)conference dinner ticket")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        m = self.WHEN.search(" ".join(page_lines(html)))
        end = days(m[2])[0] if m else None
        if not end:
            return None
        start = f"{end[:8]}{int(m[1]):02d}"
        return [{"title": f"REaSoN Neonatal Meeting {end[:4]}", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{end[:4]}", "start_date": start, "end_date": end}]

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        at = next((ln for ln in page_lines(self.get(url + "venue/")) if re.search(r"[A-Z]{2}\d \d[A-Z]{2}$", ln) and "Hotel" in ln), "")
        if at:
            place(out, at.split(", ")[0], "Kenilworth" if "Kenilworth" in at else spot(at)[2], _UK)
            out["venue_address"] = at
        if any("hybrid meeting" in ln for ln in lines):
            out["event_format"] = "hybrid"
        fees = url + "registration/"
        out.update(organiser_name=self.ORGANISER, organiser_url=fees, description=next((ln for ln in lines if ln.startswith("REaSoN has evolved")), ""))
        return whole(self.boxes(page_lines(self.get(fees)), shell["start_date"]), fees)

    @staticmethod
    def boxes(lines: List[str], start: str) -> List[Dict[str, Any]]:
        until = next((span(re.sub(r"^.*?: \w+day ", "", ln))[0] for ln in lines if ln.startswith("Early Bird deadline:") and start[:4] in ln), None)
        out = []
        at = [i for i, ln in enumerate(lines) if re.fullmatch(_POUNDS, ln)]
        for i in at:
            box = lines[i + 1:next((k for k in range(i, len(lines)) if lines[k] == "Register"), i)]
            late = next((m for ln in box for m in [re.match(rf"Late bird: {_POUNDS}", ln)] if m), None)
            text = " ".join(box).lower()
            if not late or not until:
                return []
            who = box[0].replace("Nurses and AHP\u2019s", "Nurses and AHPs").replace("Nurses & AHP\u2019s", "Nurses and AHPs")
            stay = "" if "virtual" in text else "accommodation included (Monday)" if "monday night accommodation" in text else "no accommodation"
            parts = [who, "Virtual" if "virtual" in text else "In person", "2 days" if "both days" in text else "1 day", stay]
            out += [tier([*parts, "Early Bird"], pounds(re.fullmatch(_POUNDS, lines[i])[1]), "GBP", True, until), tier([*parts, "Late"], pounds(late[1]), "GBP")]
        return out if len(out) >= 12 else []


class SEAUKExtractor(OneMeetingReader):
    """The annual meeting has a page of its own, linked from the menu; tickets are on BookCPD (drawn by scripts)."""
    SOCIETY, SPECIALTY, ORGANISER = "SEA UK", "Anaesthetics", "Society for Education in Anaesthesia UK"
    LISTING_URL = "https://www.seauk.org/"
    KNOWN = re.compile(r"(?i)registration: \u00a350 to \u00a3160|sponsor")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        for t, u in dict.fromkeys(links(html, self.LISTING_URL)):
            m = re.fullmatch(r"([A-Z][a-z]+) ASM (20\d\d)", t)
            if not m or int(m[2]) < today.year:
                continue
            said = re.search(rf"\w+day (\d+ [A-Z][a-z]+ {m[2]}) \u00b7 (.+?), {m[1]}\b", " ".join(page_lines(self.get(u))))
            start = span(said[1])[0] if said else None
            if start:
                out.append({"title": f"SEA UK Annual Scientific Meeting {m[2]}", "booking_url": u, "start_date": start, "end_date": start, "venue": said[2], "town": m[1]})
            else:
                self.unread.append(f"{t}: day not read")
        return out if out or "SEAUK" in plain(html) else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        place(out, shell["venue"], shell["town"], _UK)
        shop = next((u for _t, u in links(html, url) if "bookcpd.com/events/" in u), "")
        shop = shop.split("#")[0]
        out.update(organiser_name=self.ORGANISER, organiser_url=shop or url, description=about(lines))
        tab = self.page or getattr(getattr(self, "browser", None), "page", None)
        page = event_site.shown(shop, tab, ".ticket-title") if shop else ""
        sold = page_lines(page)
        d = date.fromisoformat(shell["start_date"])
        if f"{d.day} {d:%b %Y}" not in sold:
            return None
        given = next((ln for ln in sold if re.fullmatch(r"\d+ CPD Points", ln)), "")
        if given:
            out["cpd_points"], out["cpd_accredited"] = int(given.split()[0]), True
            event_site.give_evidence(out, shop, "own_page", given)              # the booking page is for this one meeting (day checked above)
        got = re.findall(r'(?s)class="my-0 ticket-title"[^>]*>(.*?)</h6>.*?ticket-price"[^>]*>(.*?)</p>', page)
        tiers = []
        for who, cost in got:
            m = re.search(r"(\d[\d,]*\.\d\d) ?GBP", plain(cost))
            if re.search(r"(?i)sponsor|exhibit|stand\b|package", plain(who)):
                continue
            if not m:
                return None
            tiers.append(tier([plain(who)], pounds(m[1]), "GBP"))
        return whole(tiers, shop)


class SSAExtractor(SocietyReader):
    """Cards under "Upcoming events": a name and its day."""
    SOCIETY, SPECIALTY, ORGANISER = "SSA", "Addiction Psychiatry", "Society for the Study of Addiction"
    LISTING_URL = "https://www.addiction-ssa.org/events/"
    ABOUT_ON_PAGE = False

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines = page_lines(html)
        if "Upcoming events" not in lines or "Past events" not in lines:
            return None
        part, out = between(lines, r"^Upcoming events$", r"^Past events$"), []
        for name, when in zip(part, part[1:]):
            start, end = days(when)
            if start and not days(name)[0]:
                title = f"SSA {name} {start[:4]}"
                own = next((u for t, u in links(html[html.find("Upcoming events"):html.find("Past events")], self.LISTING_URL) if t == name), "")
                out.append({"title": title, "booking_url": own or self.LISTING_URL, "source_url": own or f"{self.LISTING_URL}#{mark(title, start)}", "start_date": start, "end_date": end})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out.update(organiser_name=self.ORGANISER, organiser_url=url)
        return None


class SRTExtractor(OneMeetingReader):
    SOCIETY, SPECIALTY, ORGANISER = "SRT", "Radiology", "Society of Radiologists in Training"
    LISTING_URL = "https://www.thesrt.co.uk/coming-soon"
    WHEN = re.compile(r"Annual SRT Conference SAVE THE DATE (\d.{3,25}? 20\d\d)")
    TITLE, VENUE, CITY = "SRT Annual Conference", "Harbour Hotel", "Southampton"
    ABOUT_ON_PAGE = False                                         # so far only the rules for abstracts
    OTHERS = "https://www.thesrt.co.uk/events"
    # other bodies' meetings on its list that are on the site from their own calendar, or belong to a society with a reader of its own;
    # of the BNMS meetings (several days) it gives only the first day
    LISTED = re.compile(r"BSIR|VITALS|RCR|RSM|BSSR|BSCI|BSPR|BMUS|BSUR|BSTI|BSHNI|BSER|BSNR|BNMS")
    KNOWN_EVENTS = re.compile(LISTED.pattern + r"|\b(?:ESSR|ECR|RSNA|ESR|ESNR|ESPR|EANM|SIR|CIRSE)\b")          # and the congresses overseas
    HOSTS = (("BIR|Artificial Intelligence Congress|SPECT-CT Symposium", "British Institute of Radiology"), ("King's PET-CT", "King's College London"))

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        """Its own conference, then the UK meetings of others that only this list gives (name, first day, a line about it, a link)."""
        out = super().list_events(html, today) or []
        for m in re.finditer(r"(?s)<h2\b[^>]*>(.*?)</h2>(.*?)<a\b[^>]*href=\"(http[^\"]+)\"", self.get(self.OTHERS)):
            name, rest = plain(m[1]).replace("\u2019", "'"), page_lines(m[2])
            start, _end = days(rest[0]) if rest else (None, None)
            if not start or start < today.isoformat():
                continue
            host = next((h for rx, h in self.HOSTS if re.search(rx, name)), "")
            if self.LISTED.search(re.sub(r"BIR/BSHNI", "BIR", name)) or not host:
                self.left_out.append((start, start))
                continue
            title = name if start[:4] in name else f"{name} {start[:4]}"
            for_days = re.search(r"\bover (two|three|four|five) days\b", " ".join(rest))
            last = date.fromisoformat(start).toordinal() + (("two", "three", "four", "five").index(for_days[1]) + 1 if for_days else 0)
            out.append({"title": title, "booking_url": self.OTHERS, "source_url": f"{self.OTHERS}#{mark(title, start)}", "start_date": start,
                        "end_date": date.fromordinal(last).isoformat(), "by": host,
                        "book": re.sub(r"&amp;", "&", m[3]), "about": " ".join(rest[1:]), "text": " ".join(rest)})
        return out or None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        if not shell.get("by"):
            return super().read(shell, html, url, out)
        out.update(organiser_name=shell["by"], organiser_url=shell["book"], description="" if re.match(r"(?i)save the date", shell["about"]) else shell["about"])
        if "running live and online" in shell["about"]:
            out["event_format"] = "online"
        elif re.match(r"https://www\.mybir\.org\.uk/", shell["book"]):                                                      # the BIR's page is drawn by scripts; its overview has "Venue: NCVO, London"
            lines = page_lines(event_site.shown(shell["book"], self.page, "text=Event Overview"))
            day_ = f"{date.fromisoformat(shell['start_date']):%-d %B %Y}"
            at = next((m for m in (re.match(r"Venue: ([^,]+), ([A-Z][A-Za-z' -]+)$", ln) for ln in lines) if m), None)
            if at and any(ln.startswith("Date: ") and ln.endswith(" " + day_) for ln in lines):
                place(out, at[1].strip(), at[2].strip(), _UK)
        return None

    def check(self, out: Dict[str, Any], own: str) -> Optional[List[Any]]:
        return super().check(out, own) if out.get("organiser_name") == self.ORGANISER else []      # a line on a list: nothing more to find


class UKBCGExtractor(OneMeetingReader):
    SOCIETY, SPECIALTY, ORGANISER = "UKBCG", "Breast Oncology", "UK Breast Cancer Group"
    LISTING_URL = "https://ukbcg.org/"
    WHEN = re.compile(r"next UKBCG Annual Meeting will take place on (\d.{3,30}? 20\d\d)")
    TITLE, VENUE, CITY = "UKBCG Annual Meeting", "Novotel London West", "London"
    ABOUT_ON_PAGE = False


class UKNOSExtractor(SocietyReader):
    """Its calendar lists the world's meetings: kept are its own two days and other bodies' in the UK that are not on the site from
    their own society (ABN, RCOphth). The form for its own days carries the fees."""
    SOCIETY, SPECIALTY, ORGANISER = "UKNOS", "Ophthalmology", "UK Neuro-Ophthalmology Society"
    LISTING_URL = "https://uknos.com/events/"
    KNOWN = re.compile(r"(?i)sold out for three years|to a sold-out audience|over-subscribed|^International Students House, 229|^Old Divinity School")      # the last: the 2026 symposium's hall
    NO_PRICES_AT = re.compile(r"eventscribe\.net")                 # the American meeting on the same list; it asks for a human check
    FORM = "https://forms.otocular.com/f/uknos-{}-registration?embed"
    KNOWN_EVENTS = re.compile(r"(?i)ABN Annual Meeting|RCOphth Annual Congress|NANOS|EAN Congress|ISCEV|EUNOS|Japanese|CNOF")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        rows = re.findall(r'(?s)<li class="ev([^"]*)"[^>]*>.*?<time datetime="(20\d\d-\d\d-\d\d)">(.*?)</time>\s*<small>(.*?)</small>.*?<h3><a href="([^"]+)"[^>]*>(.*?)</a></h3>\s*<p>(.*?)</p>(.*?)</li>', html)
        for own, start, run, month, url, name, at, rest in rows:
            title, where = re.sub(r"(\d) (st|nd|rd|th)\b", r"\1\2", plain(re.sub(r"</?sup[^>]*>", "", name))), re.sub(r" \u00b7 .*$", "", plain(at))
            last = re.fullmatch(r"\d+\u2013(\d+)", plain(run))
            end = f"{start[:8]}{int(last[1]):02d}" if last else start
            if self.KNOWN_EVENTS.search(title) or not re.search(r"United Kingdom$|^IET Birmingham", where):
                self.left_out.append((start, end))
                continue
            who = re.search(r"Organised by (.+)", plain(rest))
            shell = {"title": title if start[:4] in title else f"{title} ({start[:4]})", "booking_url": url.split("#")[0], "start_date": start, "end_date": end, "at": where,
                     "own": "uknos" in own, "by": re.sub(r"\s*(?:UKNOS|Meeting|Course|Congress)$", "", who[1]) if who else ""}
            if shell["own"]:
                shell["source_url"] = f"{url.split('#')[0]}#{mark(shell['title'], start)}"
            else:                                                # the organiser's site also carries last year's: known by this list
                shell.update(booking_url=self.LISTING_URL, source_url=f"{self.LISTING_URL}#{mark(shell['title'], start)}", book=url)
            out.append(shell)
        return out if rows else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        name, address, town = spot(shell["at"])
        if shell["at"].startswith("IET Birmingham"):
            name, town = "IET Austin Court", "Birmingham"
        place(out, name, town or ("London" if ", London," in shell["at"] else ""), _UK)
        self.ABOUT_ON_PAGE = False
        if not shell["own"]:
            out.update(organiser_name=re.sub(r" \([A-Z]+\)$", "", shell["by"]), organiser_url=shell["book"])
            return self.birmingham(page_lines(self.get(shell["book"])), shell) if "birminghamneuro" in shell["book"] else None
        training = "Training Day" in shell["title"]
        lines, form = page_lines(html), self.FORM.format(shell["start_date"][:4])
        out.update(venue_address=address, organiser_name=self.ORGANISER, organiser_url=f"https://uknos.com/{shell['start_date'][:4]}_registration/",
                   description=next((ln for ln in lines if ln.startswith("The 3rd annual UKNOS" if training else "Speakers ")), "") if training else "")
        rows = re.findall(r"\| ([A-Z][\w/ ]+?) \| \u00a3(\d+) \| \u00a3(\d+) \| \u00a3(\d+) \|", self.get(form).replace("\\n", "\n"))
        if len(rows) != 4:
            return None
        return whole([tier([who, name], float(cost), "GBP") for who, *costs in rows
                      for name, cost in ((("Training day", costs[1]) if training else ("Conference", costs[0])), ("Conference and training day", costs[2]))], form)

    @staticmethod
    def birmingham(lines: List[str], shell: Dict[str, Any]) -> Optional[FeeRead]:
        """Three boxes (each day, both days), each with three lines of who and price. Only while the page is about this year's course."""
        boxes = {"Afferent Course": "Afferent Course (day 1)", "Efferent Course": "Efferent Course (day 2)", "Combined Discounted Rate": "Both days"}
        if "Course fees and combined discounted rates" not in lines or not any(re.search(rf"\b{shell['start_date'][:4]}\b", ln) for ln in lines[:12]):
            return None
        out, box = [], ""
        for ln in lines[lines.index("Course fees and combined discounted rates"):]:
            box, m = boxes.get(ln, box), re.fullmatch(r"(.+?) " + _POUNDS, ln)
            if box and m:
                out.append(tier([re.sub(r"^(?:Other h|H)ealthcare professionals \(.*", "Other healthcare professionals", m[1]), box], pounds(m[2]), "GBP"))
        return whole(out, shell["book"]) if len(out) == 9 else None


class UKCSExtractor(OneMeetingReader):
    """A Wild Apricot site: the meeting's introduction page is in the menu ("UKCS 2027 Intro"). The fees on the workshops page are
    for the workshops of the first day; delegate fees are not out yet."""
    SOCIETY, SPECIALTY, ORGANISER = "UKCS", "Urology", "United Kingdom Continence Society"
    LISTING_URL = "https://www.ukcs.uk.net/"
    KNOWN = re.compile(r"(?i)early rate \u00a3")
    KNOWN_EVENTS = re.compile(r"(?i)conference workshops")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, seen = [], False
        for t, u in dict.fromkeys(links(html, self.LISTING_URL)):
            m = re.fullmatch(r"UKCS (20\d\d) Intro", t)
            if not m:
                continue
            seen = True
            lines = page_lines(self.get(u))
            i = next((i for i, ln in enumerate(lines) if re.fullmatch(rf"\d+\w* to \d+\w* [A-Z][a-z]+ {m[1]}", ln)), None)
            start, end = days(lines[i].replace(" to ", " - ")) if i else (None, None)
            if start:
                out.append({"title": f"UKCS Annual Scientific Meeting {m[1]}", "booking_url": u, "start_date": start, "end_date": end, "at": lines[i - 1]})
            else:
                self.unread.append(f"{t}: day not read")
        return out if seen else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        name, _, town = shell["at"].rpartition(", ")
        place(out, name, town, _UK)
        out.update(organiser_name=self.ORGANISER, organiser_url=url, description=next((ln for ln in page_lines(html) if ln.startswith("Our theme")), ""))
        return None
