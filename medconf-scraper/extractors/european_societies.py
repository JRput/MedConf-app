"""Three European societies with a small calendar of their own and one large congress:

EPNS (epns.info): `/meetings/` is a table of dates, topics, places and links; one star marks an EPNS event. The congress has a
site of its own (epns-congress.com) whose registration page prints every fee as "from EUR 725" under a ticket heading.
EFIC (europeanpainfederation.eu): the congress lives under `/efic<year>/`, with a three-phase fee table in euros. The calendar
holds other bodies' meetings: the ones in the UK and Ireland are taken, found month by month (its data feed is closed to robots).
EBMT (ebmt.org): `/events` shows the annual meeting and the educational meetings; every event page has a small table with
date, city and country."""
import re
from datetime import date
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

from . import event_site
from .event_site import FeeRead, page_lines, plain, tier
from .society_reader import SocietyReader, day_in, fee_grid, phase, span, tables, whole


# ---- EPNS ----------------------------------------------------------------------------------------------------------------
class EPNSExtractor(SocietyReader):
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "EPNS", "Paediatric Neurology", "European Paediatric Neurology Society", "EUR"
    LISTING_URL = "https://www.epns.info/meetings/"
    CONGRESS = "https://epns-congress.com/"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        if "denotes EPNS event" not in plain(html):
            return None
        towns = {}                                                             # the meetings table can leave the town out
        for ln in page_lines(self.get("https://www.epns.info/educational-events/")):
            m = re.match(r"Next Course: ([A-Z][\w -]+), ([A-Z][\w ]+)(?:,| \u2013) (\d.*20\d\d)$", ln)
            if m and span(m[3])[0]:
                towns[span(m[3])] = f"{m[1]}, {m[2]}"
        out = []
        for row in event_site._ROW_RE.findall(html):
            cells = [c for _a, c in event_site._CELL_RE.findall(row)]
            if len(cells) != 4:
                continue
            topic, start_end = plain(cells[1]), span(plain(cells[0]))
            title = re.sub(r"[\s*]+$", "", topic)
            # one star, or a star forgotten on a meeting that carries the society's name
            if not start_end[0] or not (len(re.findall(r"\*", topic)) == 1 or title.startswith("EPNS ")):
                self.left_out += [start_end] if start_end[0] else []            # another body's meeting
                continue
            link = re.search(r'href="([^"]+)"', cells[3])
            s = {"title": title, "booking_url": link[1] if link else self.LISTING_URL, "start_date": start_end[0], "end_date": start_end[1],
                 "place": plain(cells[2])}
            if "," not in s["place"] and towns.get(start_end, "").endswith(", " + s["place"]):
                s["place"] = towns[start_end]
            if re.search(r"(?i)\bEPNS Congress\b", title):
                home = plain(re.search(r"(?is)<title>(.*?)</title>", self.get(self.CONGRESS) or "<title></title>")[1])
                if start_end[0] in span(home.split("|")[1] if home.count("|") else ""):
                    s["booking_url"] = self.CONGRESS
                s["source_url"] = f"{s['booking_url']}#{start_end[0][:4]}"      # the congress site is reused for the next edition
            else:
                s["source_url"] = s["booking_url"].split("#")[0] + "#" + re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
            out.append(s)
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["event_format"] = self.ORGANISER, "in_person"
        where = [p.strip() for p in shell["place"].split(",")]
        out["region"] = where[-1]
        if len(where) > 1:
            out["city"] = where[0]
        if url != self.CONGRESS:
            lines = page_lines(html)
            where = next((ln for ln in lines if re.match(r"Location: .+, " + re.escape(out["region"]) + "$", ln)), "")
            if where:
                out["venue_name"] = where[10:].split(",")[0]
            if any("Hybrid:" in ln and span(ln.split("\u00b7")[0])[0] == shell["start_date"] for ln in lines):
                out["event_format"] = "hybrid"                                 # "11-15 September 2029 \u00b7 Hybrid: Stockholm, ..."
            return None                                                        # no course has published a fee yet
        if any(ln.startswith("CCIB") for ln in page_lines(html)):
            out["venue_name"] = "CCIB, Barcelona International Convention Centre"
        page_url = self.CONGRESS + "registration/"
        out["organiser_url"] = page_url
        lines = page_lines(self.get(page_url))
        if not any(shell["start_date"][:4] in ln for ln in lines[:3]):
            return None
        read = self.congress_fees(lines, date.fromisoformat(shell["start_date"]))
        if any("Virtual" in t["tier_label"] for t in read):
            out["event_format"] = "hybrid"
        return whole(read, page_url)

    @staticmethod
    def congress_fees(lines: List[str], start: date) -> List[Dict[str, Any]]:
        """category / 'Congress Ticket In-person until 23.02.2027, CET' / 'from EUR 725 EPNS members 1' / ... The heading above
        the first ticket line is the category; footnote signs go."""
        tiers, who, ticket = [], "", None
        for i, ln in enumerate(lines):
            m = re.match(r"^(Congress Ticket In-person|Day Ticket Virtual)(?: (until|from) (\d\d)\.(\d\d)\.(20\d\d), CET)?$", ln)
            p = re.match(r"^from EUR ([\d,]+)(?: (EPNS members|non-members|per person)(?: ?\d)?)?$", ln)
            if m:
                if not re.match(r"(?i)from EUR|Congress Ticket|Day Ticket", lines[i - 1]):
                    who = re.sub(r"\s*[\u00b9\u00b2\u00b3\u2074\u2075]+$", "", lines[i - 1])
                early = m[2] == "until"
                ticket = (m[1], "Early bird" if early else "Regular" if m[2] else "", early, f"{m[5]}-{m[4]}-{m[3]}" if early else None)
            elif p and ticket:
                group = {"EPNS members": "EPNS members", "non-members": "Non-members", "per person": "Per person"}.get(p[2] or "", "")
                tiers.append(tier([who, group, ticket[0], ticket[1]], float(p[1].replace(",", "")), "EUR", ticket[2], ticket[3]))
            elif not p:
                ticket = None if ticket and ln.startswith("[") else ticket
        return tiers


# ---- EFIC ----------------------------------------------------------------------------------------------------------------
class EFICExtractor(SocietyReader):
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "EFIC", "Pain Management", "European Pain Federation EFIC", "EUR"
    ROOT = "https://europeanpainfederation.eu"
    OTHER_FEES = re.compile(r"(?i)British Pain Society.{0,40}\bOne-Day Meeting\b.{0,30}")          # sold on the same page
    LISTING_URL = ROOT + "/efic2027/"
    NO_PRICES_AT = re.compile(r"painandneuromodulationlondon\.com")               # read by organiser_fees; other meetings' fees stand there too

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """Once the late-breaking round is open, "ABSTRACT SUBMISSION DEADLINE" is its deadline; the page's title keeps the main one."""
        if "LATE-BREAKING ABSTRACT SUBMISSION IS NOW OPEN" not in plain(html):
            return html
        main = re.search(r"(?i)<title>[^<]*Deadline (\d+ [A-Z][a-z]+ 20\d\d)", html)
        late = re.search(r"ABSTRACT SUBMISSION DEADLINE: (\d+ [A-Z][a-z]+ 20\d\d)", plain(html))
        return f"<h1>{event.get('conference_name')}</h1>" + "".join(f"<p>{what}: {m[1]}</p>" for what, m in (
            ("Abstract submission deadline", main), ("Late-breaking abstract submission deadline", late)) if m)

    def list_shells_override(self) -> Optional[List[Dict[str, Any]]]:
        for year in (date.today().year, date.today().year + 1, date.today().year + 2):
            self.LISTING_URL = f"{self.ROOT}/efic{year}/"
            if self.get(self.LISTING_URL):
                got = super().list_shells_override()
                if got:
                    self.verified_empty = None
                    return got + self.calendar(date.today())
        return []

    def calendar(self, today: date) -> List[Dict[str, Any]]:
        """The UK and Irish meetings of the next 12 months on the federation's calendar. The British Pain Society's own meeting
        is left to that society's reader."""
        links: Dict[str, None] = {}
        for n in range(13):
            y, m = divmod(today.year * 12 + today.month - 1 + n, 12)
            links.update(dict.fromkeys(re.findall(rf'href="({self.ROOT}/event/[\w%-]+/)"', self.get(f"{self.ROOT}/events/month/{y}-{m + 1:02d}/"))))
        out = []
        for link in links:
            page = self.get(link)
            fact = {k: plain(v[1]) if v else "" for k in ("tribe-venue", "tribe-locality", "tribe-country-name", "tribe-organizer")
                    for v in [re.search(rf'(?is)<(?:li|span) class="[^"]*\b{k}"[^>]*>(.*?)</(?:li|span)>', page)]}
            days = re.findall(r'class="tribe-events-abbr tribe-events-(?:start|end)-date[^"]*" title="(\d{4}-\d\d-\d\d)"', page)
            title = re.search(r'(?is)<h1[^>]*class="tribe-events-single-event-title"[^>]*>(.*?)</h1>', page)
            if not days or not title or fact["tribe-country-name"] not in ("United Kingdom", "Ireland") or "British Pain Society" in fact["tribe-organizer"]:
                continue
            site = re.search(r'(?is)tribe-events-event-url tribe-events-meta-value">\s*<a href="(https?://[^"]+)"', page)
            out.append({"title": plain(title[1]), "booking_url": link, "start_date": days[0], "end_date": days[-1], "fact": fact,
                        "website": site[1] if site else ""})
        return out

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        year = self.LISTING_URL.rstrip("/")[-4:]
        lines = page_lines(self.get(self.LISTING_URL + "registration/")) or page_lines(html)
        for ln in lines:
            m = re.match(r"^(\d.*?20\d\d) \| (.+)$", ln)
            if m and span(m[1])[0] and span(m[1])[0].startswith(year):
                return [{"title": f"EFIC Congress {year} - Pain in Europe", "booking_url": self.LISTING_URL, "start_date": span(m[1])[0],
                         "end_date": span(m[1])[1], "place": m[2]}]
        return None

    def organiser_fees(self, shell: Dict[str, Any]) -> Optional[FeeRead]:
        """The London and Aberdeen pain meetings share one long page, one stretch per meeting, each headed by its dates."""
        site = shell.get("website") or ""
        lines, ours, tiers = page_lines(self.get(site)) if "painandneuromodulationlondon.com" in site else [], False, []
        for ln in lines:
            start = span(ln)[0] if re.match(r"\d{1,2}(?: \w{3,9})? ?[-\u2013] ?\d{1,2} \w{3,9} 20\d\d", ln) else None
            ours = start == shell["start_date"] if start else ours
            m = re.match(r"(?i)((?:early bird |regular |late )?registration fee) \((until|from) (\d\d)\.(\d\d)\.(\d\d)\): \u00a3([\d,]+(?:\.\d\d)?)", ln)
            if ours and m:
                early = m[2].lower() == "until"
                tiers.append(tier(["Delegate", "Early bird" if early else "Standard"], float(m[6].replace(",", "")), "GBP", early,
                                  f"20{m[5]}-{m[4]}-{m[3]}" if early else None))
        return whole(tiers, site) if tiers else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        if shell.get("fact"):
            fact = shell["fact"]
            out.update(event_format="in_person", venue_name=fact["tribe-venue"], city=fact["tribe-locality"], region=fact["tribe-country-name"],
                       organiser_url=shell["website"],
                       organiser_name=fact["tribe-organizer"].title().replace(" And ", " and ") if fact["tribe-organizer"].isupper() else fact["tribe-organizer"])
            return self.organiser_fees(shell)                                  # the calendar prints no fees
        out["organiser_name"], out["event_format"] = self.ORGANISER, "in_person"
        year = shell["start_date"][:4]
        full = re.search(rf"EFIC Congress {year}\s*[-\u2013]\s*(Pain in Europe [IVXL]+)", plain(html))
        if full:
            out["conference_name"] = f"EFIC Congress {year} - {full[1]}"
        out["venue_name"], out["city"] = [x.strip() for x in shell["place"].rsplit(",", 1)] if "," in shell["place"] else ("", shell["place"])
        out["description"] = next((ln for ln in page_lines(html) if len(ln) > 120 and "pain" in ln.lower() and ln.count("-->") == 0 and "." in ln), None)
        page_url = url + "registration/"
        out["organiser_url"] = page_url
        # the page also sells another society's one-day meeting in a second, single-column table
        page = re.sub(r'(?is)<a class="efic27-elig".*?</a>|<span class="efic27-badge".*?</span>', "", self.get(page_url))
        for t in event_site._TABLE_RE.finditer(page):
            if re.search(r"(?i)<caption>[^<]*registration fees by category", t.group(0)):
                return whole(fee_grid(t.group(1), date.fromisoformat(shell["start_date"]), "EUR"), page_url)
        return None


# ---- EBMT ----------------------------------------------------------------------------------------------------------------
class EBMTExtractor(SocietyReader):
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "EBMT", "Haematology", "European Society for Blood and Marrow Transplantation", "EUR"
    ROOT = "https://www.ebmt.org"
    LISTING_URL = ROOT + "/events"
    ANNUAL = ROOT + "/annual-meeting"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        cards = re.split(r"(?=<article\b)", html)[1:]
        out = []
        for c in cards:
            link, title = re.search(r'href="(/events/[^"?#]+)"', c), re.search(r"(?is)<h\d[^>]*>(.*?)</h\d>", c)
            # the printed day, not the attribute: that is in UTC and falls on the day before
            days = [d for d in (span(plain(x))[0] for x in re.findall(r"(?is)<time\b[^>]*>(.*?)</time>", c)) if d]
            if link and title and days:
                place = re.search(r"(?is)</time>\s*/\s*([^<]+)<", c)
                out.append({"title": plain(title[1]), "booking_url": self.ROOT + link[1], "start_date": days[0], "end_date": days[-1],
                            "place": plain(place[1]) if place else ""})
        have = {s["start_date"][:4] for s in out if re.search(r"(?i)annual meeting", s["title"])}
        return (out + [s for s in self.later() if s["start_date"][:4] not in have]) if out else None

    def later(self) -> List[Dict[str, Any]]:
        """Annual meetings of the years after next: no card yet, only a name, a "Date:" and a "City:" line on an overview page."""
        url = self.ROOT + "/annual-meeting-educational-events"
        lines, out = page_lines(self.get(url)), []
        for name, when, city in zip(lines, lines[1:], lines[2:]):
            start, end = span(when[5:].strip().replace("\u2013", "-")) if re.fullmatch(r"\d+(?:st|nd|rd|th) Annual Meeting of the EBMT", name) and when.startswith("Date:") else (None, None)
            if start:
                out.append({"title": name, "booking_url": url, "source_url": f"{url}#{start[:4]}", "start_date": start, "end_date": end, "later": True,
                            "place": city[5:].strip() if city.startswith("City:") and "announced" not in city else ""})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        start = date.fromisoformat(shell["start_date"])
        out["organiser_name"], out["event_format"] = self.ORGANISER, "in_person"
        if shell.get("later"):
            out["city"], _, out["region"] = shell["place"].partition(", ")
            return None                                                        # the overview page describes the meetings of every year
        lines = page_lines(html)
        fact = {a.rstrip(":"): b for a, b in zip(lines, lines[1:]) if a in ("City:", "Country:")}
        where = [p.strip() for p in shell["place"].split(",")] if shell["place"] else []
        out["city"] = fact.get("City") or (where[0] if where else "")
        out["region"] = fact.get("Country") or (where[1] if len(where) > 1 else "")
        if re.search(r"(?i)annual meeting", shell["title"]):
            return self._annual(start, out)
        text = " ".join(lines)
        for i, ln in enumerate(lines):
            if ln == "Meeting venue":
                out["venue_name"] = lines[i + 1]
        m = re.search(r"Join us in-person at the ([A-Z][^.]{3,60}?) in " + re.escape(out["city"] or "-"), text)
        if m and not out.get("venue_name"):
            out["venue_name"] = m[1]
        reg = re.search(r'(?is)href="(https://(?:myeha\.ehaweb\.org|eu\.eventscloud\.com)/[^"]+)"', html)
        if reg:
            out["organiser_url"] = reg[1].replace("&amp;", "&")
        return whole(self.fee_blocks(lines, start), url)

    @staticmethod
    def fee_blocks(lines: List[str], start: date) -> List[Dict[str, Any]]:
        """'Early fee (until 9 December 2026; 23:59 CET)' over lines like 'Nurses - Non-member: \u20ac 125'."""
        tiers, head = [], None
        for ln in lines:
            if re.match(r"(?i)^\w+ fee \(", ln):
                head = phase(ln, start)
                continue
            m = re.fullmatch(r"(.{3,80}?):\s*\u20ac\s?([\d,]+)", ln)
            if m and head:
                tiers.append(tier([re.sub(r"\s*\u2013\s*", " \u00b7 ", m[1]), head[0]], float(m[2].replace(",", "")), "EUR", head[1], head[2]))
            elif head:
                head = None
        return tiers

    def _annual(self, start: date, out: Dict[str, Any]) -> Optional[FeeRead]:
        """The fee table is printed as a picture and again as text in the page's FAQ: a role column and seven price columns whose
        headings run over several lines. Roles that pay the same in all seven columns share one row."""
        about = page_lines(self.get(self.ANNUAL + "/about"))
        venue = next((ln.split(":", 1)[1].strip() for ln in about if ln.startswith(f"EBMT {start.year} Venue:")), None)
        if venue:
            out["venue_name"] = venue
        url = self.ANNUAL + "/register"
        out["organiser_url"] = url
        page = self.get(url)
        if f"EBMT {start.year}" not in plain(page):
            return None
        for t in tables(page):
            grid = [r for r in event_site._grid(t) if any(plain(c) for c in r)]
            if len(grid) < 5 or plain(grid[0][0]) != "Role" or not re.search(r"(?i)member fee", plain(grid[0][1])):
                continue
            heads = []
            for c in grid[0][1:]:
                h = plain(c)
                mode = "In person" if h.startswith("In-person") else "Virtual"
                name = re.search(r"(EBMT Member|Early Bird|General|Last Chance) Fee", h)
                if not name:
                    return None
                early = name[1] == "Early Bird"
                last = day_in(h, start) if early else None
                heads.append((mode, name[1], early, last.isoformat() if last else None))
            same: Dict[tuple, List[str]] = {}
            for r in grid[1:]:
                if len(r) != len(heads) + 1:
                    return None
                prices = tuple(event_site._price(c, "EUR") for c in r[1:])
                if any(p is None and plain(c).lower() != "not available" for p, c in zip(prices, r[1:])):
                    return None
                same.setdefault(prices, []).append(re.sub(r"\s*\*+$", "", plain(r[0])).replace("Data Manages", "Data Managers"))
            tiers = [tier([" / ".join(who), mode, name], p[0], "EUR", early, last)
                     for prices, who in same.items() for p, (mode, name, early, last) in zip(prices, heads) if p]
            if any(t["tier_label"].count("Virtual") for t in tiers):
                out["event_format"] = "hybrid"
            return whole(tiers, url)
        return None
