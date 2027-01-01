"""Masterlist v2, UK and Ireland, the nine societies whose site rules restrict copying (added on the owner's decision of
31 December 2026: days, place, prices and a link only): BADS, BSSPD, BAGP, BCIG, BES, BSGM, BSACP, BACPR and the SSM."""
import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin

import location
from . import event_site
from .event_site import FeeRead, page_lines, plain, tier
from .main_list_1 import day, ld_events, links
from .main_list_3 import LightMediaReader, days, spot
from .society_reader import SocietyReader, day_in, span, whole
from .uk_list_2 import _POUNDS, _UK, between, pounds
from .world_societies import money_of, place


class BADSExtractor(SocietyReader):
    """The society's conference has a page named after it in the menu, and one Register page; the Events page holds other bodies' days."""
    SOCIETY, SPECIALTY, ORGANISER = "BADS", "General Surgery", "British Association of Day Surgery"
    LISTING_URL = "https://www.bads.co.uk/events/"
    REGISTER = "https://www.bads.co.uk/conference/register/"
    KNOWN_EVENTS = re.compile(r"(?i)operating theatres conference|conference registration")            # the society only speaks there
    KNOWN = re.compile(r"(?i)\u00a3100 \+ VAT on joint|per year")                # an offer for joint days; the membership
    ABOUT_ON_PAGE = False

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        own = next(((m[1], u) for t, u in links(html, self.LISTING_URL) for m in [re.fullmatch(r"BADS Conference (20\d\d)", t)] if m), None)
        if own:
            lines = page_lines(self.get(own[1]))
            when = next((ln.split(" | ") for ln in lines if re.match(r"\d.{3,30} 20\d\d \| ", ln) and span(ln.split(" | ")[0])[0]), None)
            if not when:
                self.unread.append(f"BADS Conference {own[0]}: day not read")
            else:
                start, end = span(when[0])
                out.append({"title": f"BADS Annual Conference {own[0]}", "booking_url": own[1], "start_date": start, "end_date": end, "at": when[1], "own": True})
        for at, name, card in re.findall(r'(?s)<a class="event[^"]*" href="([^"]+)" title="([^"]+)">(.*?)</a>', html):
            got = [plain(p) for p in re.findall(r"(?s)<p>(.*?)</p>", card)]
            start, end = span(got[0]) if got else (None, None)
            if start:
                name = re.sub(r"^The Annual National Conference", "Perioperative Association Annual National Conference", plain(name))
                out.append({"title": name if start[:4] in name else f"{name} ({start[:4]})", "booking_url": urljoin(self.LISTING_URL, at), "start_date": start, "end_date": end, "at": got[1] if len(got) > 1 else "", "own": False})
            else:
                self.unread.append(f"{plain(name)}: day not read")
        return out if "Upcoming Events" in plain(html) else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        at = re.sub(r",? and online$", "", shell["at"])
        if re.fullmatch(r"(?i)online|virtual.*", at):
            out["event_format"] = "online"
        else:
            name, address, town = spot(at)
            place(out, name, town, _UK)
            out["venue_address"] = address
            if at != shell["at"]:
                out["event_format"] = "hybrid"
        lines = page_lines(html)
        if not shell["own"]:
            by = next((m[1] for ln in lines for m in [re.match(r"(?:The )?(.+?) invites? you to", ln)] if m), "")
            by = by.replace("Assocation", "Association")            # misspelt on the page
            out.update(organiser_name=by, organiser_url=url)
            return None
        out.update(organiser_name=self.ORGANISER, organiser_url=self.REGISTER)
        page = page_lines(re.sub(r"</?(?:span|strong|b|em)\b[^>]*>", "", self.get(self.REGISTER)))            # "SAS G<span>rade</span>"
        return whole(self.prices(page, shell["start_date"]), self.REGISTER) if any(f"BADS Conference {shell['start_date'][:4]}" in ln for ln in page) else None

    @staticmethod
    def prices(lines: List[str], start: str) -> List[Dict[str, Any]]:
        """"BADS Members: \u00a3270 early bird / \u00a3300 regular" under the line that says for whom; all of it, or nothing."""
        part, out, group = between(lines, r"^Conference Registration Fees$", r"^Become a BADS member$"), [], ""
        until = next((day_in(ln, date.fromisoformat(start)) for ln in part if ln.startswith("Early bird rates are available until")), None)
        for ln in part:
            m = re.fullmatch(rf"(?:(BADS Members|Non-members): )?{_POUNDS} early bird / {_POUNDS} regular", ln)
            if not m:
                group = ln if "\u00a3" not in ln else ""
                continue
            if not group:
                return []
            for name, early, cost in (("Early bird", True, m[2]), ("Regular", False, m[3])):
                out.append(tier([group, m[1] or "", name], pounds(cost), "GBP", early, until.isoformat() if early and until else None))
        return out if len(out) == sum(ln.count("\u00a3") for ln in part) and until else []


class BSSPDExtractor(SocietyReader):
    """The annual conference has a page of its own under Events. The journal club and the practice viva day are for members only."""
    SOCIETY, SPECIALTY, ORGANISER = "BSSPD", "Dentistry", "British Society of Prosthodontics"
    LISTING_URL = "https://www.bsspd.org/Events.aspx"
    KNOWN_EVENTS = re.compile(r"(?i)journal club|viva|programme$")
    KNOWN = re.compile(r"(?i)pre-conference workshop|conference dinner|late booking fee|for trainees\)")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, seen = [], False
        for t, u in dict.fromkeys(links(html, self.LISTING_URL)):
            m = re.match(r"Annual Conference (20\d\d)\b", t)
            if not m or any(s["booking_url"] == u for s in out):
                continue
            seen = True
            lines = page_lines(self.get(u))
            when = next((ln for ln in lines if ln.startswith("Dates:")), "")
            start, end = days(re.sub(r" to (?=\w+day )", " - ", when[6:].strip()))
            if start:
                out.append({"title": f"BSSPD Annual Conference {m[1]}", "booking_url": u, "start_date": start, "end_date": end,
                            "at": next((ln[6:].strip() for ln in lines if ln.startswith("Venue:")), "")})
            else:
                self.unread.append(f"{t}: day not read")
        return out if seen or "Conferences and events" in plain(html) else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        name, address, town = spot(shell["at"])
        place(out, name, town, _UK)
        rates = next((u for t, u in links(html, url) if t.startswith("Rates and book online")), "")
        out.update(venue_address=address, organiser_name=self.ORGANISER, organiser_url=rates or url)
        return whole(self.packages(page_lines(self.get(rates)), shell["start_date"][:4]), rates) if rates else None

    @staticmethod
    def packages(lines: List[str], year: str) -> List[Dict[str, Any]]:
        """"2027 Conference - Friday only (non-members): \u00a3390.00". Workshops the day before and the dinner are extras."""
        out, seen = [], 0
        for ln in between(lines, r"member packages$", r"^Book now$"):
            m = re.fullmatch(rf"(.+?): {_POUNDS}", ln)
            if not m or re.search(r"(?i)workshop|dinner", m[1]):
                continue
            seen += 1
            got = re.fullmatch(rf"{year} (?:(Full conference) attendance|Conference \u2013 (Thursday|Friday|Saturday) only) \((.+)\)", m[1])
            if got:
                who = got[3].replace("DCPs", "DCP").replace(" rate", "")
                who = {"BSSPD members": "BSSPD member", "non-members": "Non-member"}.get(who, re.sub(r"^(.+) (BSSPD member|non-member)$", lambda x: f"{x[2][0].upper()}{x[2][1:]} \u00b7 {x[1]}", who))
                out.append(tier([who, got[1] or f"{got[2]} only"], pounds(m[2]), "GBP"))
        return out if len(out) == seen else []


class _LightMedia(LightMediaReader):
    def where(self, shell: Dict[str, Any], lines: List[str], out: Dict[str, Any]) -> None:
        super().where(shell, lines, out)
        if not shell["at"] and re.search(r"(?i)webinar", shell["title"]):
            out["event_format"] = "online"
        elif out.get("venue_name") and re.search(r"(?i)hybrid", shell["title"]):
            out["event_format"] = "hybrid"


class BAGPExtractor(_LightMedia):
    """The gynaecological pathologists. Left out: the course the site has from the BSCCP."""
    SOCIETY, SPECIALTY, ORGANISER = "BAGP", "Pathology", "British Association of Gynaecological Pathologists"
    ROOT, CALENDAR = "https://www.thebagp.org", "/events/calendar/date/{}/"
    LISTING_URL = ROOT + "/events/"
    KNOWN_EVENTS = re.compile(r"(?i)basic cervical histopathology")


class BCIGExtractor(_LightMedia):
    """The calendar holds the monthly webinars and the yearly meeting. Left out: makers' product presentations."""
    SOCIETY, SPECIALTY, ORGANISER = "BCIG", "ENT", "British Cochlear Implant Group"
    ROOT, CALENDAR = "https://www.bcig.org.uk", "/events/calendar/date/{}?view=year"
    LISTING_URL = ROOT + "/events"
    KNOWN_EVENTS = re.compile(r"(?i)osia\b")

    NOT_ABOUT = re.compile(r"(?i)accommodation|accessib|induction hearing|travelling|airport|breastfeed|dinner|parking|breakfast|booking|please (?:note|find)|look forward to welcoming|abstract submissions")

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        fees = super().read(shell, html, url, out)
        said = next((m[1] for ln in self.tab(html) for m in [re.search(r"The dates are (\d[^.]*? 20\d\d)", ln)] if m), "")
        start, end = days(said) if said else (None, None)        # the calendar row has the first day only
        if start == shell["start_date"] and end:
            out["end_date"] = end
        return fees

    def shows(self, page: str, year: int) -> bool:
        return bool(re.search(rf"<h\d[^>]*>\s*{year}\s*</h\d>", page))

    def fees(self, shell: Dict[str, Any], html: str, url: str, lines: List[str]) -> Optional[FeeRead]:
        if shell["title"].startswith("BCIG Webinar"):
            said = any(ln.startswith("BCIG Free Monthly Webinars") for ln in page_lines(self.get(self.ROOT + "/")))
            return whole([tier(["All delegates"], 0.0, "GBP")], self.ROOT + "/") if said else None
        out: Dict[Any, Dict[str, Any]] = {}
        for t in self.tickets(html, shell["start_date"]):          # "DO NOT BOOK Only Host to Book" are the hosts' own places
            who, _, when = t["tier_label"].rpartition(" \u00b7 ")
            who = re.sub(r"\s+", " ", re.sub(r" ?[-\u2013](?= ?\d)|\(No Dinner\)", " ", who)).strip()       # "No Dinner": the plain day ticket, but the word reads as a dinner's price
            if who and "DO NOT BOOK" not in who:
                name = {"Early Bird booking Available now": "Early Bird", "Late booking": "Late"}.get(when, when)
                same = out.pop((who, "Early Bird"), None) if name == "Late" else None
                if same and same["price_gbp"] == t["price_gbp"]:
                    out[(who, "")] = tier([who], t["price_gbp"], "GBP")          # one price all along
                    continue
                if same:
                    out[(who, "Early Bird")] = same
                out[(who, name)] = tier([who, name], t["price_gbp"], "GBP", name == "Early Bird", None)
        return whole(list(out.values()), url)


class BESExtractor(_LightMedia):
    """The robots file closes the calendar pages of other years: read are the events page (it opens on the running year) and the
    events the home page announces."""
    SOCIETY, SPECIALTY, ORGANISER = "BES", "Dentistry", "British Endodontic Society"
    ROOT, CALENDAR = "https://britishendodonticsociety.org.uk", ""
    LISTING_URL = ROOT + "/events/?yearview=all"

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        fees = super().read(shell, html, url, out)
        out["organiser_name"] = self.ORGANISER                 # nothing of other bodies on this calendar but notices, which say so
        return fees

    def where(self, shell: Dict[str, Any], lines: List[str], out: Dict[str, Any]) -> None:
        """A notice without a place in its heading: "Brighton Dome Corn Exchange!", with the days in the next line."""
        said = next((ln.rstrip("! ") for ln, after in zip(lines, lines[1:]) if re.match(r"(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day \d", after)
                     and location.is_known_place(ln.split(" ")[0])), "") if not shell["at"] else ""
        super().where(shell, lines, out)
        if said and out.get("event_format") != "online":
            place(out, said, said.split(" ")[0], _UK)
            out["_location_authoritative"] = True

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        if not self.shows(html, today.year):
            return None
        out = self.rows(html)
        home = self.get(self.ROOT + "/")
        if not home:
            self.unread.append("home page not read")
        for at in dict.fromkeys(re.findall(r"""href=["']((?:https://britishendodonticsociety\.org\.uk)?/events/\d+/[^"'/?#]+)""", home)):
            url = urljoin(self.ROOT, at)
            if any(s["booking_url"] == url for s in out):
                continue
            page = self.get(url)
            lines = self.tab(page)
            start, end = days(lines[0]) if lines else (None, None)
            title = plain(next(iter(re.findall(r"(?s)<h1[^>]*>(.*?)</h1>", page)), ""))
            if not start or not title:
                self.unread.append(f"event on the home page not read: {url}")
                continue
            out.append({"title": title if start[:4] in title else f"{title} ({start[:4]})", "booking_url": url, "start_date": start, "end_date": end, "at": lines[1] if re.search(r"\d,|[A-Z]\d+ ?\d[A-Z]{2}\b", lines[1]) else ""})
        return out


class BSGMExtractor(SocietyReader):
    """Cards: a day and a title, on this site or on that of one of its member groups (same layout). Kept are events in the UK and online;
    the place is under "Event location". Left out: events overseas, and the festival the site has from the RCPath."""
    SOCIETY, SPECIALTY, ORGANISER = "BSGM", "Clinical Genetics", "British Society for Genetic Medicine"
    LISTING_URL = "https://bsgm.org.uk/events/"
    KNOWN_EVENTS = re.compile(r"(?i)festival of genomics|gordon research")
    KNOWN = re.compile(r"(?i)accommodation|purchase dinner")
    ABOUT_ON_PAGE = False
    SANGER = "https://coursesandconferences.wellcomeconnectingscience.org/our-events/conferences/"
    OWN = {"www.clingensoc.org": "Clinical Genetics Society", "www.agnc.org.uk": "Association of Genetic Nurses and Counsellors"}

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        cards = re.findall(r'(?s)<a href="([^"]+)" class="event-item">.*?<p class="date">(.*?)</p>.*?<h3 class="card-title">(.*?)</h3>', html)
        for at, when, name in cards:
            title, (start, end) = plain(name), span(plain(when))
            if self.KNOWN_EVENTS.search(title):
                self.left_out += [(start, end)] if start else []
            elif start:
                page = page_lines(self.get(urljoin(self.LISTING_URL, at)))
                run = [span(ln)[0] for ln in page if re.fullmatch(r"\d+(?:st|nd|rd|th) [A-Z][a-z]+ 20\d\d", ln)]
                last = max([d for d in run if d and start <= d <= day_after(start, 14)] or [start])
                site, start, last = self.moved(title, next((ln for a, ln in zip(page, page[1:]) if a == "Website link"), ""), start, last)
                out.append({"title": title if start[:4] in title else f"{title} ({start[:4]})", "booking_url": urljoin(self.LISTING_URL, at), "start_date": start, "end_date": last, "site": site})
            else:
                self.unread.append(f"{title}: day not read")
        return out if cards else None

    def moved(self, title: str, site: str, start: str, last: str) -> Tuple[str, str, str]:
        """The Sanger Institute keeps its own list of conferences. One it has put off since has a new address there and new days, and
        the calendar here still shows the old ones: the organiser's own page is right."""
        if not site.startswith(self.SANGER.split("/our-events")[0]):
            return site, start, last
        page = self.get(self.SANGER)
        at = next((u for t, u in links(page, self.SANGER) if t == title), "")
        lines = page_lines(page)
        when = span(lines[lines.index(title) + 1]) if at and title in lines[:-1] else (None, None)
        if not when[0]:
            return site, start, last
        self.left_out += [(start, last)]                                  # the old days, still on the calendar here
        return at, when[0], when[1]

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        at = " ".join(between(lines, r"^Event location$", r"^(?:Submit an event|Contact details)$"))
        if re.match(r"(?i)online|virtual|zoom", at):
            out["event_format"] = "online"
        elif at:
            at = re.sub(r"\s*,(?:\s*,)*\s*", ", ", at).strip(" ,")
            name, address, town = spot(at)
            town = town or next((t for t in ("London", "Hinxton") if t in at), "")
            place(out, "The Great Hall, King's College London" if re.match(r"The Great Hall, King.s College London", at) else name, town, _UK)
            out["venue_address"] = address
        text = " ".join(lines)
        by = re.search(r"This event is being organised by the ([A-Z][\w ]+?) for the (\w+)", text)
        said = next((ln.split(":", 1)[1].strip() for ln in lines if ln.startswith("Event organiser:")), "")
        ours = next((name for host, name in self.OWN.items() if host in url), "") if not re.search(r"^Submit an event$", "\n".join(lines), re.M) else ""
        out["organiser_name"] = said or ("Prenatal Genomics Group" if by and "Prenatal Genomics Group" in text else ours)
        out["organiser_url"] = next((u for t, u in links(html, url) if t == "event page" or "my.bsgm.org.uk/item" in u), url)
        rates = self.rates(lines, shell["start_date"])
        if rates:
            return whole(rates, url)
        site = shell.get("site") or ""
        if site.startswith("https://") and url == shell["booking_url"]:                       # another body's event: its own page is the way in, and has the fee
            site = re.sub(r"[?&]utm.*$|\?aff=.*$", "", site)
            page = self.get(site)
            if page and "404 page not found" not in plain(page):        # a dead link stays out
                out["organiser_url"] = site
            fee = next((m[1] for ln in page_lines(page) for m in [re.match(rf"Cost: An? {_POUNDS} registration fee applies", ln)] if m), "")
            if fee:
                return whole([tier(["Registration fee"], pounds(fee), "GBP")], site)
            if site.startswith(self.SANGER.split("/our-events")[0]):
                got = self.sanger(page_lines(page), shell["start_date"])
                if got:
                    out["event_format"] = "hybrid" if any("Virtual" in t["tier_label"] for t in got) else out.get("event_format")
                    return whole(got, site)
        got = [(m[1], m[2]) for ln in lines for m in [re.fullmatch(rf"(.+?) - {_POUNDS}", ln)] if m]
        return whole([tier([who], pounds(cost), "GBP") for who, cost in got], url) if got and len(got) == sum(bool(re.search(r"\u00a3\d", ln)) for ln in lines) else None

    @staticmethod
    def sanger(lines: List[str], start: str) -> List[Dict[str, Any]]:
        """In person: names over three amounts, "Early-bird (until 28 June)", "Standard (until 26 July)", "Late (27 July-23 August)"; the bed on
        campus is an extra. Virtual: name, amount; free for delegates from poorer countries."""
        part = between(lines, r"^In-person registration fees:$", r"^Onsite accommodation")
        cols = [(part[i], part[i + 1]) for i in range(0, 6, 2)] if len(part) >= 6 else []
        if [c[0] for c in cols] != ["Early-bird", "Standard", "Late"]:
            return []
        until = day_in(cols[0][1].strip("()").replace("until ", "") + " " + start[:4], date.fromisoformat(start))
        out: List[Dict[str, Any]] = []
        rows = part[6:]
        for i in range(0, len(rows), 4):
            cost = [money_of(x, "GBP") for x in rows[i + 1:i + 4]]
            if len(cost) != 3 or None in cost or not until:
                return []
            if len(set(cost)) == 1:
                out.append(tier(["In person", rows[i]], cost[0], "GBP"))
                continue
            for (name, _), amount in zip(cols, cost):
                early = name == "Early-bird"
                out.append(tier(["In person", rows[i], name], amount, "GBP", early, until.isoformat() if early else None))
        rows = between(lines, r"^Virtual Registration$", r"^Virtual registration fee includes")
        rows = rows[1:] if rows[:1] == ["Fee"] else []
        for who, cost in zip(rows[::2], rows[1::2]):
            amount = 0.0 if cost == "Free" else money_of(cost, "GBP")
            if amount is None:
                return []
            out.append(tier(["Virtual", who.replace("LMICs*", "low- and middle-income countries")], amount, "GBP"))
        return out

    @staticmethod
    def rates(lines: List[str], start: str) -> List[Dict[str, Any]]:
        """"Early-Bird Rates: Until 10 January 2027", then "CGS Main Meeting: \u00a3150 members | \u00a3175 non-members"; the dinner is an extra."""
        out: List[Dict[str, Any]] = []
        name, until = "", None
        for ln in lines:
            head = re.match(r"(Early-Bird|Standard) Rates: (?:Until|From) (.+)$", ln)
            row = re.fullmatch(r"\u2022\s*([^:\u00a3]+): (\u00a3.+)", ln)
            if head:
                name, until = head[1].replace("-B", " B").replace("Early bird", "Early Bird"), day_in(head[2], date.fromisoformat(start)) if head[1][0] == "E" else None
                if name.startswith("Early") and not until:
                    return []
            elif row and name:
                for cost, who in re.findall(rf"{_POUNDS} (members|non-members|for all delegates)", row[2]):
                    out.append((row[1].strip(), {"members": "Member", "non-members": "Non-member"}.get(who, "All delegates"), name, pounds(cost), until))
        same = {(m, w) for m, w, n, c, _ in out for m2, w2, n2, c2, _ in out if (m, w, c) == (m2, w2, c2) and n != n2}            # one price all along
        return [tier([m, w, "" if (m, w) in same else n], c, "GBP", bool(u) and (m, w) not in same, u.isoformat() if u and (m, w) not in same else None)
                for m, w, n, c, u in out if (m, w) not in same or n == "Standard"]


def day_after(start: str, n: int) -> str:
    return date.fromordinal(date.fromisoformat(start).toordinal() + n).isoformat()


class BSACPExtractor(SocietyReader):
    """A WordPress calendar: each event as a record for search engines. Fees are behind the booking form; the page gives the members' discount."""
    SOCIETY, SPECIALTY, ORGANISER = "BSACP", "Obstetrics & Gynaecology", "British Society of Abortion Care Providers"
    LISTING_URL = "https://bsacp.org.uk/events/"
    KNOWN = re.compile(r"(?i)\u00a325 off")
    KNOWN_EVENTS = re.compile(r"(?i)annual general meeting")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        pages = [html, self.get(self.LISTING_URL + "list/")]             # the first address now and then answers with something else
        for e in [e for p in pages for e in ld_events(p)]:
            if any(s["booking_url"] == e.get("url") for s in out):
                continue
            title, start = re.sub(r"\s*\|\s*", ", ", plain(plain(e.get("name") or ""))), day(e.get("startDate"))
            if self.KNOWN_EVENTS.search(title):
                self.left_out += [(start, start)] if start else []
            elif start and e.get("url"):
                out.append({"title": title if start[:4] in title else f"{title} ({start[:4]})", "booking_url": e["url"], "start_date": start, "end_date": day(e.get("endDate")) or start,
                            "at": plain(((e.get("location") or {}) if isinstance(e.get("location"), dict) else {}).get("name") or "")})
        return out if out or any("tribe-events-view" in p for p in pages) else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        at = " ".join(between(lines, r"^VENUE$", r"^(?:ORGANISERS?|Add to calendar)$")) or shell["at"]
        if re.match(r"(?i)online|virtual|zoom|(?:ms )?teams", at):
            out["event_format"] = "online"
        elif at:
            name, address, town = spot(at)
            place(out, name, town, _UK)
            out["venue_address"] = address
        out.update(organiser_name=self.ORGANISER, organiser_url=url)
        return None


class BACPRExtractor(SocietyReader):
    """A Squarespace calendar. "Members Hour" sessions are for members only; prices stand on the members' site, on each event's own page."""
    SOCIETY, SPECIALTY, ORGANISER = "BACPR", "Cardiology", "British Association for Cardiovascular Prevention and Rehabilitation"
    LISTING_URL = "https://www.bacpr.org/forthcoming-events-calendar"
    KNOWN_EVENTS = re.compile(r"(?i)members hour")
    ABOUT_ON_PAGE = False

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out = []
        cards = re.split(r'(?=<h1 class="eventlist-title">)', html)[1:]
        for card in cards:
            m = re.search(r'(?s)<a href="([^"]+)"[^>]*>(.*?)</a>', card)
            got = re.findall(r'<time class="event-(?:date|time-localized-end|meta-heading|time-localized-start)[^"]*" datetime="(20\d\d-\d\d-\d\d)"', card)
            title = plain(m[2]) if m else ""
            if self.KNOWN_EVENTS.search(title):
                self.left_out += [(min(got), max(got))] if got else []
            elif not got:
                self.unread.append(f"{title}: day not read")
            elif max(got) >= today.isoformat():
                out.append({"title": title if got[0][:4] in title else f"{title} ({got[0][:4]})", "booking_url": urljoin(self.LISTING_URL, m[1]), "start_date": min(got), "end_date": max(got),
                            "book": next((u for _t, u in links(card, self.LISTING_URL) if "members.bacpr.org/events/" in u), "")})
        return out if cards else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        where = next((e.get("location") for e in ld_events(html) if isinstance(e.get("location"), dict)), None) or {}
        name, address = plain(where.get("name") or ""), re.sub(r"\s*\n\s*", ", ", where.get("address") or "")
        if name:
            town = spot(address)[2] or next((t for t in ("Belfast", "Birmingham") if t in address), "")
            place(out, re.sub(r" \((.+)\)$", r", \1", name), town, _UK)
            out["venue_address"] = address
        book = shell["book"] or next((u for t, u in links(html, url) if "members.bacpr.org/events/" in u), "")
        out.update(organiser_name=self.ORGANISER, organiser_url=book or url)
        if not book:
            return None
        lines = page_lines(event_site.shown(book, self.page or getattr(getattr(self, "browser", None), "page", None), "tg-event-booking .list-group-item-text"))
        if not any(plain_day(shell["start_date"]) in ln for ln in lines):
            return None                                          # the link still leads to an earlier run of the same seminar
        if "Online" in lines:
            out["event_format"] = "online"
        out["description"] = next((ln for ln in between(lines, r"^Description$", r"^Tutors:$") if len(ln) > 100), "")
        got = dict(m.groups() for a, b in zip(lines, lines[1:]) for m in [re.fullmatch(rf"(.*[Mm]ember.*)\n{_POUNDS}", f"{a}\n{b}")] if m)
        return whole([tier([who], pounds(cost), "GBP") for who, cost in got.items()], book)


def plain_day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%B} {d.year}"


class SSMExtractor(SocietyReader):
    """Upcoming events: the society's own conference, and the public health science conference it runs with others (its own site asks for a browser check, so its fees are not read)."""
    SOCIETY, SPECIALTY, ORGANISER = "SSM", "Public Health", "Society for Social Medicine and Population Health"
    LISTING_URL = "https://www.socsocmed.org.uk/news-and-events/upcoming-events"
    PHS = "https://ukiphs.org/"                            # asks visitors for a browser check: linked, never opened
    NO_PRICES_AT = re.compile(r"ukiphs\.org|hg3conferences")
    KNOWN = re.compile(r"^Location: [A-Z][a-z]+$")
    KNOWN_EVENTS = re.compile(r"(?i)save the date")
    ABOUT_ON_PAGE = False

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: Dict[str, Dict[str, Any]] = {}
        for u in dict.fromkeys(u for _t, u in links(html, self.LISTING_URL) if "/DB/futureevents/" in u):
            lines = page_lines(self.get(u))
            i = next((i for i, ln in enumerate(lines) if re.match(r"\d+ [A-Z][a-z]+ 20\d\d(?: - |$)", ln)), None)
            start, end = span(lines[i]) if i is not None else (None, None)
            if not start:
                self.unread.append(f"{u}: day not read")
                continue
            title = lines[i + 1]
            out[u] = {"title": title if start[:4] in title else f"{title} ({start[:4]})", "booking_url": u, "start_date": start, "end_date": end,
                      "at": next((ln[9:].strip() for ln in lines[i:] if ln.startswith("Location:")), "")}
        return list(out.values()) if out or "Upcoming Events" in plain(html) else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        town, _, venue = shell["at"].partition(", ")
        place(out, venue, town, _UK)
        if "Public Health Science" not in shell["title"]:
            out.update(organiser_name=self.ORGANISER, organiser_url=url)
            return None
        out.update(organiser_name="UK & Ireland Public Health Science Conference", organiser_url=self.PHS)
        return None
