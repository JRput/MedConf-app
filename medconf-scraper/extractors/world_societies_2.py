"""International societies brought over from the rejected list, second set: ASSH (hand surgery), the ASVS congress, ESNR,
EuroTransplant, the IAPD congress, the ISSHP congress, ACOEM, UGSA, UENPS (jENS), the European Knee Society (World Arthroplasty
Congress) and ASGE."""
import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from . import event_site
from .event_site import FeeRead, page_lines, plain, tier
from .society_reader import SocietyReader, day_in, fee_grid, span, tables, whole, see_also
from .world_societies import DrawnReader, mark, money_of, place


def after(lines: List[str], heading: str) -> int:
    """The place of the line after the one that reads exactly `heading`; 0 when it is not there."""
    return next((i + 1 for i, ln in enumerate(lines) if ln.rstrip(" :") == heading), 0)


def other_year(event: Dict[str, Any], html: str, words: str) -> bool:
    """A page about one named edition ("2027 Annual Meeting"), and it is not this event's."""
    year, named = str(event.get("start_date"))[:4], re.search(rf"(20\d\d) (?:{words})", plain(html))
    return bool(named) and named[1] != year


class ASSHExtractor(DrawnReader):
    """Salesforce pages, drawn by scripts. Meetings: a page with this and later years; the next one has a page of its own."""
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "ASSH", "Orthopaedics", "American Society for Surgery of the Hand", "USD"
    ROOT = "https://www.assh.org"
    LISTING_URL = ROOT + "/annualmeeting/general-information/future-annual-meetings"
    MEETING, COURSES = ROOT + "/annualmeeting", ROOT + "/s/education/courses-events"
    KNOWN_EVENTS = re.compile(r"(?i)journal club|hong kong|comprehensive review|programming begins|^congress passes|^body content")      # members' webinar, another society, a year-long online course
    SELECTORS = (("/courses-events", "div.event-card-item"), ("/rates", "text=/Registration Rates/"), ("", "text=/Annual Meeting of the ASSH/"))

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        for i, ln in enumerate(lines[:-1]):
            m = re.match(r"(.+?, 20\d\d)\s*[\u2013-]\s*([A-Z][\w. ]+), [A-Z]{2}$", lines[i + 1])
            start, end = span(m[1]) if m and re.fullmatch(r"\d+\w\w Annual Meeting of the ASSH", ln) else (None, None)
            if start:
                out.append({"title": ln, "booking_url": self.LISTING_URL if out else self.MEETING, "source_url": f"{self.MEETING}#{start[:4]}",
                            "start_date": start, "end_date": end, "city": m[2]})
        if not out:
            return None
        cards = [page_lines(c) for c in re.split(r'(?=<div class="[^"]*event-card-item")', self.get(self.COURSES))[1:]]
        if not cards:
            self.unread.append("courses and events page: no entries read")
        for c, html_card in zip(cards, re.split(r'(?=<div class="[^"]*event-card-item")', self.get(self.COURSES))[1:]):
            start, end = span(re.sub(r" to ", " - ", c[1].split(" | ")[0])) if len(c) > 2 else (None, None)
            link = re.search(r'href="([^"]*/s/education/event/[^"]+)"', html_card)
            if start and link and not self.KNOWN_EVENTS.search(c[0]) and "Annual Meeting" not in c[0]:
                url = link[1] if link[1].startswith("http") else self.ROOT + link[1]
                out.append({"title": c[0], "booking_url": plain(url).replace(" ", "%20"), "start_date": start, "end_date": end, "where": c[2]})
        return out

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """A table of closing days by kind of proposal: only the row for papers and posters is the call for abstracts."""
        if other_year(event, html, r"ASSH Annual Meeting|Annual Meeting|Abstract"):
            return ""
        lines = page_lines(html)
        row = next((b for a, b in zip(lines, lines[1:]) if a == "Information on Scientific Paper and Scientific ePoster Abstracts" and re.search(r"20\d\d$", b)), "")
        return f"<h1>{event.get('conference_name')}</h1><p>Abstract submission deadline: {row}</p>" if row else html

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"] = self.ORGANISER
        if "where" in shell:
            if re.search(r"(?i)online|webinar|virtual", shell["where"]):
                out["event_format"] = "online"
            else:
                place(out, shell["where"], "", "United States")
            return None
        place(out, city=shell["city"], country="United States")
        out["organiser_url"] = self.LISTING_URL if url == self.LISTING_URL else self.MEETING + "/registration"
        out["description"] = f"The {shell['title'].replace('ASSH', self.ORGANISER)}, in {shell['city']}."
        if url == self.LISTING_URL:
            return None
        lines = page_lines(self.get(self.MEETING))
        at = lines.index(shell["title"]) if shell["title"] in lines else None
        m = re.match(rf"(.+?) [\u2013-] (.+, {shell['city']}, [A-Z]{{2}} \d{{5}})$", lines[at + 2]) if at is not None else None
        if m and shell["start_date"][:4] in lines[at + 1]:
            out["venue_name"], out["venue_address"] = m[1], m[2]
        fees_url = self.MEETING + "/registration/rates"
        self.get(fees_url)                                       # "available on this page in Spring 2027": the self-check says when prices appear
        return None


class ASVSExtractor(SocietyReader):
    """The congress of the Asian Society for Vascular Surgery: a site of its own that changes with every edition."""
    SOURCE_TYPE = "single_congress"
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "ASVS", "Vascular Surgery", "Asian Society for Vascular Surgery", "USD"
    ROOT = "https://asvs2027.pages.dev"
    LISTING_URL = ROOT + "/"
    KNOWN_EVENTS = re.compile(r"(?i)^congress venue")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines = page_lines(html)
        for i, ln in enumerate(lines[:-1]):
            m = re.fullmatch(r"Event Date (.+ 20\d\d)", ln)
            start, end = span(m[1]) if m else (None, None)
            number = re.search(r"(\d+)th Congress of the Asian Society for Vascular Surgery \(ASVS (20\d\d)\)", " ".join(lines[:i]))
            if start and number and number[2] == start[:4]:
                return [{"title": f"{number[1]}th Congress of the Asian Society for Vascular Surgery (ASVS {number[2]})", "booking_url": self.LISTING_URL,
                         "start_date": start, "end_date": end, "at": lines[i + 1]}]
        return None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, self.ROOT + "/registration-fees"
        venue, _, rest = shell["at"].partition(", ")
        *_, city, country = ["", ""] + rest.split(", ")
        place(out, venue, city, country)
        out["description"] = next((ln for ln in page_lines(html) if ln.startswith("On behalf of the")), "")
        address = next((ln for ln in page_lines(self.get(self.ROOT + "/venue")) if ln.startswith("Address: ") and city in ln), "")
        out["venue_address"] = address[9:].rstrip(".") or rest
        self.get(self.ROOT + "/registration-fees")               # "Current fees are unavailable": the self-check says when they appear
        return None


class ESNRExtractor(DrawnReader):
    """An Angular site. The home page shows every upcoming event with its number (the calendar page opens on the annual meetings
    only); the event's page has the dates, the fee table and, under a tab, the venue."""
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "ESNR", "Radiology", "European Society of Neuroradiology", "EUR"
    ROOT = "https://www.esnr.org"
    LISTING_URL = ROOT + "/"
    SELECTORS = (("&Venue", 'h4.course-tab-title:text-is("Venue") ~ * .display_container'), ("esnr.org/", "div.course-slide[data-event-id]"))
    # the frame ("Back to ...") is there before the event: wait for its dates and, where it has tabs, for the open tab's text
    _DATED = '.course-detail:has(.course-info-box:nth-child(2):has-text("20"))'
    SELECTOR = f"{_DATED}:not(:has(.course-subnav-item)), {_DATED}:has(.course-subcontent .display_container)"
    KNOWN_EVENTS = re.compile(r"(?i)recordings")                 # recordings of a past event, sold until spring
    KNOWN = re.compile(r"(?i)recording|modular exam fee|lowered by")      # the diploma's exam is another body's

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        found = dict(re.findall(r'(?is)<h3[^>]*>\s*<a\b[^>]*data-event-id="(\d+)"[^>]*>(.*?)</a>', html))
        out = []
        for number, name in found.items():
            title, url = plain(name), f"{self.ROOT}/all_events/{number}"
            if self.KNOWN_EVENTS.search(title):
                continue
            lines = page_lines(self.get(url))
            at = next((i for i, ln in enumerate(lines[:-2]) if ln == title and re.search(r"20\d\d", lines[i + 1])), None)
            start, end = span(lines[at + 1]) if at is not None else (None, None)
            if not start:
                self.unread.append(f"{title}: no dates read on {url}")
                continue
            out.append({"title": title, "booking_url": url, "start_date": start, "end_date": end, "at": lines[at + 2]})
        return out if found else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        page = self.get(url)
        town = re.fullmatch(r"([A-Z][\w\u00c0-\u017f. -]+?) ?, ([A-Z][\w ]+)", shell["at"])
        if re.search(r"(?i)online", shell["at"]):
            out["event_format"] = "online"
        elif town:
            place(out, city=town[1], country=town[2])
            if re.search(r"(?i)>\s*Venue\s*<", page):
                tab = re.split(r'(?i)class="course-tab-title[^"]*"[^>]*>\s*Venue\s*</h\d>', self.get(f"{url}#v&Venue"))      # the address with which the tab opens
                out.update(self.hall(page_lines(tab[1])) if len(tab) == 2 else {})
        out["description"] = next((ln for ln in page_lines(page) if len(ln) > 120 and "cookies" not in ln), "")
        return self.fees(page, date.fromisoformat(shell["start_date"]), url)

    @staticmethod
    def hall(lines: List[str]) -> Dict[str, str]:
        """The Venue tab: the hall's name and, up to its post code, the address; or a text about the hall, then "Address:"."""
        after_address = after(lines, "Address")
        at = after_address if lines and after_address and len(lines[0]) > 100 else 0
        last = next((i for i in range(at + 1, min(at + 6, len(lines))) if re.search(r"\b\d{4,5}\b", lines[i]) and len(lines[i]) < 120), None)
        if not last or len(lines[at]) > 90:
            return {}
        name = lines[at].title() if lines[at].isupper() else lines[at]
        street = [ln for ln in lines[at + 1:last + 1] if len(ln) < 120]
        return {"venue_name": name, "venue_address": re.sub(r"^Address: ", "", ", ".join(street)).replace(" , ", ", ")}

    def fees(self, page: str, start: date, url: str) -> Optional[FeeRead]:
        """Fee tables lying on their side: the categories are the columns, "Early Fee" and "Regular Fee" the rows. A price struck
        through is the old one; a second table (with the hands-on day) has its own heading; some prices come without the VAT."""
        page = re.sub(r"(?is)<(s|del|strike)\b[^>]*>.*?</\1>", " ", page)
        text = re.sub(r"(\d) (st|nd|rd|th)\b", r"\1\2", " ".join(page_lines(page)))
        until = next((day_in(m[1], start) for m in [re.search(r"Early (?:Fee|Bird Rate|Bird Deadline) ?: ?(?:before and on )?(\d+\w\w ?\w+,? 20\d\d)", text)] if m), None)
        vat = re.search(r"rates above do not include VAT \(currently (\d+)%", text)
        parts = re.split(r"(?i)(?=<table\b)", page)
        found = [(plain(parts[i])[-90:], parts[i + 1]) for i in range(len(parts) - 1) if re.search(r"(?i)early fee", plain(parts[i + 1].split("</table")[0]))]
        if not found or not until:
            return None
        tiers = []
        for before, part in found:
            rows = [[plain(c) for c in r] for r in event_site._grid(tables(part)[0]) if any(plain(c) for c in r)]
            group = re.search(r"Registration Rates ?([^:]*?) ?:?$", before.strip())
            what = re.sub(r"\s*\+\s*", " and ", group[1].strip()).replace("Hands-on", "hands-on day") if group else ""
            if len(found) > 1 and not what:
                return None
            for r in rows[1:]:
                m = re.fullmatch(r"(Early|Regular|Late|Onsite) Fee", r[0])
                if not m or len(r) != len(rows[0]):
                    return None
                for who, cell in zip(rows[0][1:], r[1:]):
                    amount = money_of(cell, "EUR")
                    if amount is None or not who:
                        return None
                    who, early = re.sub(r"\s*/\s*", "/", who.replace("&", "and")), m[1] == "Early"
                    amount = round(amount * (1 + int(vat[1]) / 100), 2) if vat else amount
                    tiers.append(tier([what, who, m[1], f"incl. {vat[1]}% VAT" if vat else ""], amount, "EUR", early, until.isoformat() if early else None))
        student = re.search(r"Medical students can register for a special fee of (\d+ ?\u20ac)", text)
        if student:
            tiers.append(tier(["Medical students"], money_of(student[1], "EUR"), "EUR"))
        return whole(tiers, url)


class EurotransplantExtractor(SocietyReader):
    """One annual meeting; the site is reused, and keeps the last meeting's programme until the next one is out."""
    SOURCE_TYPE = "single_congress"
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "Eurotransplant", "Transplantation", "Eurotransplant", "EUR"
    ROOT = "https://annualmeeting.eurotransplant.org"
    LISTING_URL = ROOT + "/"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        m = re.search(r"EuroTransplant Annual Meeting, taking place on (\d[^.]{6,30}? 20\d\d)", " ".join(page_lines(html)))
        start, end = span(m[1]) if m else (None, None)
        return [{"title": f"EuroTransplant Annual Meeting {start[:4]} (ETAM)", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{start[:4]}",
                 "start_date": start, "end_date": end}] if start else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        year = shell["start_date"][:4]
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, self.ROOT + "/registration"
        out["event_format"] = "in_person"
        page = self.get(self.ROOT + "/venue")
        lines = page_lines(page)
        at = after(lines, "Address")
        town = re.fullmatch(r"(\d{4} ?[A-Z]{2}) ([A-Z]\w+)", lines[at + 2]) if at and at + 2 < len(lines) else None
        if town and f"Venue {year}" in " ".join(lines):
            place(out, lines[at], town[2], "Netherlands")
            out["venue_address"] = f"{lines[at + 1]}, {town[0]}"
        self.get(self.ROOT + "/registration")                    # "not yet possible": the self-check says when prices appear
        return None


class IAPDExtractor(SocietyReader):
    """The society's Congress page links the next congress's own site (iapd<year>.org); national societies' events are left out."""
    SOCIETY, SPECIALTY, CURRENCY = "IAPD", "Dentistry", "EUR"
    ORGANISER = "International Association of Paediatric Dentistry"
    LISTING_URL = "https://iapdworld.org/congress-3/upcoming-congress-events/"
    KNOWN = re.compile(r"(?i)accompanying person")
    KNOWN_EVENTS = re.compile(r"ANZSPD|EAPD")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        site = re.search(r'href="(https://(?:www\.)?iapd(20\d\d)\.org)/?"', html)
        if not site:
            return [] if any(ln == "Congress / Events" for ln in page_lines(html)) else None
        lines = page_lines(self.get(site[1] + "/"))
        head, days, town = (next((x for x in (re.search(p, " ".join(lines[:60])) for p in [rx]) if x), None)
                            for rx in (r"(\d+)(?:st|nd|rd|th) IAPD Congress", r"Dates ?: (\w+ \d+ ?- ?\d+ 20\d\d)", r"Location ?: ([A-Z]\w+), ([A-Z]\w+)"))
        start, end = span(days[1]) if days else (None, None)
        if not (head and town and start and start[:4] == site[2]):
            self.unread.append(f"congress site {site[1]}: name, days or town not read")
            return []
        return [{"title": f"{head[0]} ({site[2]})", "booking_url": site[1] + "/", "start_date": start, "end_date": end, "city": town[1], "country": town[2]}]

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"] = self.ORGANISER
        place(out, city=shell["city"], country=shell["country"])
        lines = page_lines(html)
        at = after(lines, "Congress Venue")
        street = next((i for i in range(at, min(at + 4, len(lines))) if re.match(r"\d[\d-]* ", lines[i])), None) if at else None
        if street and shell["city"] in lines[street]:
            out["venue_name"], out["venue_address"] = " ".join(lines[at:street]), lines[street]
        out["description"] = next((ln for ln in lines if ln.startswith("On behalf of the International Association")), "")
        out["organiser_url"] = fees_url = url.split("#")[0] + "registration/"
        found = [t for t in tables(self.get(fees_url)) if "Early fee" in plain(t) and "IAPD Member" in plain(t)]
        if len(found) != 1:
            return None
        grid = re.sub(r"(?is)<!--.*?-->|<tr\b(?:(?!</tr).)*?Accompanying Person.*?</tr>", "", found[0])     # a guest's ticket
        return whole(fee_grid(grid, date.fromisoformat(shell["start_date"]), "EUR", lambda c: re.sub(r" fee$", "", event_site.label(c))), fees_url)


class ISSHPExtractor(SocietyReader):
    """The home page announces the next congress; its page is on the organising hospital's site."""
    SOCIETY, SPECIALTY, CURRENCY = "ISSHP", "Obstetrics & Gynaecology", "AUD"
    ORGANISER = "International Society for the Study of Hypertension in Pregnancy"
    LISTING_URL = "https://isshp.org/"
    KNOWN = re.compile(r"(?i)conference dinner")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines = page_lines(html)
        link = re.search(r'href="(https://mercyperinatal\.com/event/isshp(20\d\d))"', html)
        when = next((s for s in (span(ln) for ln in lines if len(ln) < 60) if s[0] and link and s[0][:4] == link[2]), None)
        town = next((m for m in (re.fullmatch(r"([A-Z][\w ]+), ([A-Z][\w ]+)", ln) for ln in lines) if m), None)
        if not link:
            return [] if any(ln == "News & Events" for ln in lines) else None
        if not when or not town:
            return None
        return [{"title": f"ISSHP World Congress {link[2]}", "booking_url": link[1], "start_date": when[0], "end_date": when[1], "city": town[1], "country": town[2]}]

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"] = self.ORGANISER
        place(out, city=shell["city"], country=shell["country"])
        lines = page_lines(html)
        where = next((ln for ln in lines if re.search(rf", {shell['city']}, {shell['country']}", ln)), "")
        if where:
            out["venue_name"], _, out["venue_address"] = where.partition(", ")
        ticket = re.search(r'href="(https://events\.humanitix\.com/[^"]+)"', html)
        out["organiser_url"] = ticket[1] if ticket else url
        start, tiers, early, last = date.fromisoformat(shell["start_date"]), [], False, None
        at = next((i for i, ln in enumerate(lines) if re.match(rf"ISSHP {start.year} is priced as follows", ln)), None)
        for ln in lines[at + 1:at + 9] if at is not None else []:
            until = re.search(r"(?i)available until ([a-z]+ \d+)", ln)
            if until:
                early, last = True, day_in(f"{until[1]}", start)
            elif re.search(r"(?i)^after ", ln):
                early, last = False, None
            ln = re.sub(r"(?i)^(?:available until|after) [a-z]+ \d+\w\w\.? ", "", ln)
            m = re.fullmatch(r"(Early Bird: )?([A-Z][\w /]+): (\$\d[\d,]*)(?: AUD)?", ln)
            if not m or "Dinner" in m[2]:
                break
            if bool(m[1]) != early:
                return None                                      # a heading not understood
            tiers.append(tier([m[2], "Early Bird" if early else "Standard"], float(m[3][1:].replace(",", "")), "AUD", early, last.isoformat() if last else None))
        return whole(tiers, url) if any(t.get("is_early_bird") for t in tiers) and len(tiers) % 2 == 0 else None


class ACOEMExtractor(SocietyReader):
    """The annual conference (AOHC), this and later years, and the live webinars. The conference's own site (eventscribe.net)
    refuses automated readers: linked, not read."""
    SOCIETY, SPECIALTY, CURRENCY = "ACOEM", "Occupational Medicine", "USD"
    ORGANISER = "American College of Occupational and Environmental Medicine"
    ROOT = "https://acoem.org"
    LISTING_URL = ROOT + "/American-Occupational-Health-Conference-(AOHC)/Future-Conferences"
    HOME, WEBINARS = ROOT + "/American-Occupational-Health-Conference-(AOHC)/AOHC-Home", ROOT + "/Learning/Webinars"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        for i, ln in enumerate(lines[:-2]):
            m, (start, end) = re.fullmatch(r"AOHC (20\d\d)", ln), span(lines[i + 1])
            at = re.fullmatch(r"(.+?) ?, ([A-Z][\w. ]+), ([A-Z]{2})", lines[i + 2])
            if m and start and at:
                out.append({"title": f"American Occupational Health Conference (AOHC) {m[1]}", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{m[1]}",
                            "start_date": start, "end_date": end, "venue": at[1], "city": at[2]})
        if not out:
            return None
        page = self.get(self.WEBINARS)
        lines = page_lines(page)
        if "Upcoming Webinars" not in lines:
            self.unread.append("webinars page not read")
        for i, ln in enumerate(lines):
            m = re.match(r"Live Webinar Date: (.+)", ln)
            start, end = span(m[1]) if m else (None, None)
            if start:
                title = lines[i - 1]
                stop = next((j for j in range(i + 1, len(lines)) if re.match(r"Live Webinar Date|Webinar Recordings", lines[j])), len(lines))
                link = re.search(rf'(?is)href="([^"]+)"[^>]*>(?:\s|<[^>]+>)*{re.escape(title)}', event_site._html.unescape(page))
                out.append({"title": title, "booking_url": self.WEBINARS, "source_url": f"{self.WEBINARS}#{mark(title, start)}", "start_date": start, "end_date": end,
                            "webinar": lines[i + 1:stop], "register": link[1] if link else ""})
        return out

    @staticmethod
    def event_type(title: str) -> str:
        return "conference" if "Conference" in title else "workshop"

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"] = self.ORGANISER
        if "webinar" in shell:
            text = " ".join(shell["webinar"])
            out["event_format"], out["organiser_url"] = "online", shell["register"] or url
            out["description"] = f"{shell['title']}: a live webinar of the {self.ORGANISER}."
            credit = re.search(r"Available for ([\d.]+) AMA PRA Category 1 Credit", text)
            if credit and float(credit[1]).is_integer():
                out["cpd_points"], out["cpd_accredited"] = int(float(credit[1])), True
                event_site.give_evidence(out, url, "own_page", credit[0])
            free, paid = re.search(r"free webinar for ACOEM members", text), re.search(r"Non-members can participate for a (\$\d+) fee", text)
            return whole([tier(["ACOEM member"], 0.0, "USD"), tier(["Non-member"], money_of(paid[1], "USD"), "USD")], url) if free and paid else None
        year = shell["start_date"][:4]
        place(out, shell["venue"], shell["city"], "United States")
        out["description"] = f"The {year} American Occupational Health Conference, the annual meeting of the {self.ORGANISER}, at the {shell['venue']}."
        own = re.search(rf'href="(https://aohc{year}\.[^"]+)"', self.get(self.HOME))
        out["organiser_url"] = own[1] if own else url
        return None


class UGSAExtractor(SocietyReader):
    """The annual scientific meeting; its pages (registration, venue, abstracts) are in the meeting's own menu."""
    SOCIETY, SPECIALTY, CURRENCY = "UGSA", "Obstetrics & Gynaecology", "AUD"
    ORGANISER = "Urogynaecological Society of Australasia"
    LISTING_URL = "https://ugsa.com.au/event/"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines = page_lines(html)
        if "Upcoming Events" not in lines:
            return None
        out = []
        for i, ln in enumerate(lines[:-1]):
            m = re.fullmatch(r"UGSA (20\d\d) Annual Scientific Meeting", ln)
            at = re.match(r"Join us at the (.+?) from (.+? 20\d\d) for", lines[i + 1]) if m else None
            start, end = span(at[2]) if at else (None, None)
            link = re.search(rf'href="(https://ugsa\.com\.au/event/{m[1]}_?asm/?)"', html) if m else None
            if start and link:
                out.append({"title": ln, "booking_url": link[1], "start_date": start, "end_date": end, "venue": at[1], "about": lines[i + 1]})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["description"] = self.ORGANISER, shell["about"]
        city = re.search(r"join us in ([A-Z]\w+) for the UGSA", " ".join(page_lines(html)))
        place(out, shell["venue"], city[1] if city else "", "Australia" if city and city[1] != "Auckland" else "")
        menu = {plain(t): u for u, t in re.findall(r'(?is)<a\b[^>]*href="(https://ugsa\.com\.au/event/20\d\d[^"]*)"[^>]*>(.*?)</a>', html)}
        fees_url = menu.get("Registration")
        out["organiser_url"] = fees_url or url
        page = self.get(fees_url) if fees_url else ""
        start, lines = date.fromisoformat(shell["start_date"]), page_lines(page)
        until = next((day_in(ln.split(".")[0], start) for ln in lines if re.match(r"Early ?bird ticket sales close", ln, re.I)), None)
        found = [event_site._grid(t) for t in tables(page) if "Registration Type" in plain(t)]
        if len(found) != 1 or not until or not any("AUD and inclusive of" in ln for ln in lines) or [plain(c) for c in found[0][0][1:]] != ["Earlybird", "Full"]:
            return None
        tiers = []
        for r in found[0][1:]:
            prices = [money_of(c, "AUD") for c in r[1:]]
            if len(prices) != 2 or None in prices:
                return None
            who = re.sub(r" - Full Conference Registration$", "", plain(r[0]))
            tiers += [tier([who, "Earlybird"], prices[0], "AUD", True, until.isoformat()), tier([who, "Full price"], prices[1], "AUD")]
        return whole(tiers, fees_url)


class UENPSExtractor(DrawnReader):
    """Events the society organises itself; its congress (jENS) has a site of its own that answers a browser only."""
    SOCIETY, SPECIALTY, CURRENCY = "UENPS", "Neonatology", "EUR"
    ORGANISER = "Union of European Neonatal and Perinatal Societies"
    LISTING_URL = "https://www.uenps.eu/events/"
    CONGRESS = "https://www.mcascientificevents.eu/jens/"
    SELECTOR = "text=/21|20\\d\\d/"                              # both sites give a plain request less than they give a browser
    OWN_NAME = True                                               # the congress site answers a browser under its own name only
    SELECTORS = (("uenps.eu/events/", "p.post-role-uenps"), ("/venue/", 'text="Congress Venue"'), ("/registration-info/", 'text="Category"'))
    KNOWN = re.compile(r"(?i)5% off|pre-congress course|networking dinner|parents association")
    KNOWN_EVENTS = re.compile(r"(?i)^\W*supported by")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        rows = re.split(r'(?=<p class="post-role-uenps")', html)[1:]
        out = []
        for r in rows:
            part = {k: plain((re.search(rf'(?is)<p class="post-{k}"[^>]*>(.*?)</p>', r) or ["", ""])[1]) for k in ("role-uenps", "title", "loc", "date")}
            link = re.search(r'(?is)<a class="blue-btn" href="([^"]+)"', r)
            days = re.findall(r"(\d\d)/(\d\d)/(20\d\d)", part["date"])
            if not part["role-uenps"].startswith("Organized") or not days or not link or "-".join(days[-1][::-1]) < today.isoformat():
                continue
            iso = ["-".join(d[::-1]) for d in days]
            url, start, end = link[1], iso[0] if len(iso) == 2 else None, iso[-1]
            if url.startswith(self.CONGRESS):                    # the society's page gives the last day only
                start, last = next((s for s in (span(ln) for ln in page_lines(self.get(self.CONGRESS + "welcome/")) if len(ln) < 60) if s[0]), (None, None))
                start = start if last == end else None
                url = self.CONGRESS + "welcome/"
            if not start:
                self.unread.append(f"{part['title']}: first day not read")
                continue
            town = re.fullmatch(r"([A-Z][\w\u00c0-\u017f ]+), ([A-Z][\w ]+)", part["loc"])
            out.append({"title": f"{part['title'].replace(chr(8211) + ' ', '- ')} ({start[:4]})" if start[:4] not in part["title"] else part["title"], "booking_url": url,
                        "source_url": f"{url}#{start[:4]}", "start_date": start, "end_date": end, "city": town[1] if town else "", "country": town[2] if town else ""})
        return out if rows else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"] = self.ORGANISER
        place(out, city=shell["city"], country=shell["country"])
        if not url.startswith(self.CONGRESS):
            return None
        lines = page_lines(self.get(self.CONGRESS + "venue/"))
        at = next((i for i, ln in enumerate(lines[:-2]) if re.search(r"\d{5}$", lines[i + 1]) and shell["city"].upper() in lines[i + 2].upper()), None)
        if at is not None:
            out["venue_name"], out["venue_address"] = lines[at], f"{lines[at + 1]} {shell['city']}"
            self._opened.pop(self.CONGRESS + "venue/", None)      # read; the rest of that page is a hotel booking form with room rates
        out["organiser_url"] = fees_url = self.CONGRESS + "registration-info/"
        lines = page_lines(self.get(fees_url))
        year = shell["start_date"][:4]
        at, stop = after(lines, "Category"), after(lines, "Add-ons")
        if not at or not stop or not any(year in ln for ln in lines[:at]) or not [re.sub(r"\W+", " ", x).strip().lower() for x in lines[at:at + 2]] == ["regular fee vat incl", "regular fee vat excl"]:
            return None
        tiers, rest = [], lines[at + 2:stop - 1]
        for i in range(0, len(rest), 3):                         # category / with VAT / without
            who, gross, net = (rest[i:i + 3] + ["", ""])[:3]
            gross, net = money_of(gross, "EUR"), money_of(net, "EUR")
            if gross is None or net is None or not net < gross < net * 1.3:
                return None
            tiers.append(tier([who.strip(" *"), "Regular"], gross, "EUR"))
        return whole(tiers, fees_url)


class EKSExtractor(DrawnReader):
    """The Meetings page heads each coming meeting; the World Arthroplasty Congress has a site of its own, drawn by scripts.
    Closed meetings are for members only."""
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "EKS", "Orthopaedics", "European Knee Society", "EUR"
    LISTING_URL = "https://knee-society.com/meetings/"
    CONGRESS = "https://www.worldarthroplastycongress.com"
    DRAWN, SELECTOR = re.compile(re.escape(CONGRESS)), "text=/Arthroplasty Congress/"
    SELECTORS = (("/registration", 'text="Attendee"'), ("/meeting-information", 'text="Address"'))
    KNOWN = re.compile(r"(?i)exhibitor's extra badge|^\u20ac800$|processing fee")
    KNOWN_EVENTS = re.compile(r"(?i)closed meeting")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines = page_lines(html)
        a, b = after(lines, "Future meetings"), after(lines, "Past meetings")
        if not a or b <= a:
            return None
        out = []
        for name, days in zip(lines[a:b - 1], lines[a + 1:b - 1]):
            start, end = span(days.replace(" of ", " "))
            if not start or self.KNOWN_EVENTS.search(name):
                continue
            world = "World Arthroplasty Congress" in name
            out.append({"title": f"{name} (WAC {start[:4]})" if world else f"{name} {start[:4]}" if start[:4] not in name else name, "booking_url": self.CONGRESS if world else self.LISTING_URL,
                        "source_url": f"{self.CONGRESS}/#{start[:4]}" if world else f"{self.LISTING_URL}#{mark(name, start)}", "start_date": start, "end_date": end})
        return out

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        if other_year(event, re.sub(r"WAC (20\d\d)", r"\1 WAC", html), "WAC"):
            return ""
        return html if "Closes:" in html else see_also(html, "https://www.worldarthroplastycongress.com/meeting-information")

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"] = self.ORGANISER
        if url != self.CONGRESS:
            return None
        text = " ".join(page_lines(self.get(url)))
        start = date.fromisoformat(shell["start_date"])
        said = re.search(r"to be held in ([A-Z]\w+), ([A-Z]\w+), on (\w+ \d+\s?[\u2013-]\s?\d+, 20\d\d)", text)
        if not said or span(said[3])[0] != shell["start_date"]:
            return None                                          # the site is another edition's
        place(out, city=said[1], country=said[2])
        out["description"] = (re.search(r"(It is our great pleasure to invite you to the .+?20\d\d ?\.)", text) or ["", ""])[1].replace(" .", ".")
        lines = page_lines(self.get(url + "/meeting-information"))
        at = after(lines, "Address")
        if at > 1 and said[1] in lines[at]:
            out["venue_name"], out["venue_address"] = lines[at - 2], lines[at]
        out["organiser_url"] = fees_url = url + "/registration"
        lines = page_lines(self.get(fees_url))
        at = after(lines, "Category")
        stop = next((i for i, ln in enumerate(lines) if ln.startswith("Exhibitor")), 0)
        heads = lines[at:at + 6]
        if not at or stop < at or heads[::2] != ["Early Bird", "Regular", "Late & Onsite"]:
            return None
        until, tiers, i = day_in(heads[1], start), [], at + 6
        while i < stop:
            who = re.sub(r"\s*\u00b7\s*", ", ", lines[i]).strip(" *")
            if lines[i + 1] == "FREE":
                tiers.append(tier([who], 0.0, "EUR"))
                i += 2
                continue
            prices = [money_of(c, "EUR") for c in lines[i + 1:i + 4]]
            if None in prices or not until:
                return None
            tiers += [tier([who, h], p, "EUR", h == "Early Bird", until.isoformat() if h == "Early Bird" else None) for h, p in zip(heads[::2], prices)]
            i += 4
        return whole(tiers, fees_url)


class ASGEExtractor(SocietyReader):
    """Two pages carry "Upcoming Events" cards (Education: the next three; Practice Management: a year ahead). The event page has
    the place, the fee table and, for a meeting not yet planned, last year's programme and prices below the "Sign up" button."""
    SOCIETY, SPECIALTY, CURRENCY = "ASGE", "Gastroenterology", "USD"
    NO_PRICES_AT = re.compile(r"public\.asge\.org|passkey")   # its booking system asks for a sign-in before any price; hotel rooms
    ORGANISER = "American Society for Gastrointestinal Endoscopy"
    ROOT = "https://www.asge.org/home"
    LISTING_URL = ROOT + "/education-meetings/education"
    MORE = (ROOT + "/practice-support/courses-conferences",)
    KNOWN = re.compile(r"(?i)^team|for a team rate|associate membership")          # one price for up to five people
    KNOWN_EVENTS = re.compile(r"(?i)digestive disease week|\(ddw")                # the joint congress, a source of its own
    OTHER_FEES = re.compile(r"(?i)^sign up to receive notif")
    CARD_RE = re.compile(r'(?is)<h2 class="item-list__title">\s*<a href="([^"]+)">(.*?)</a>.*?Event Dates:\s*</strong>\s*([^<]+)')

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: Dict[str, Dict[str, Any]] = {}
        for url in (self.LISTING_URL, *self.MORE):
            cards = self.CARD_RE.findall(html if url == self.LISTING_URL else self.get(url))
            if not cards:
                self.unread.append(f"no event cards read on {url}")
            for link, name, days in cards:
                title, (start, end) = plain(name), span(plain(days))
                if start and not self.KNOWN_EVENTS.search(title):
                    link = event_site._html.unescape(link)
                    out[link] = {"title": title, "booking_url": link, "start_date": start, "end_date": end}
        return list(out.values()) or None

    @staticmethod
    def event_type(title: str) -> str:
        return "workshop" if re.search(r"(?i)hangout|toolkit", title) else "course" if "Coding Update" in title else "conference" if "Summit" in title else SocietyReader.event_type(title)

    @classmethod
    def this_year(cls, html: str, start: date) -> List[str]:
        """The page's lines up to where last year's meeting begins."""
        lines = page_lines(html)
        cut = next((i for i, ln in enumerate(lines) if cls.OTHER_FEES.search(ln)), len(lines))
        old = next((i for i, ln in enumerate(lines) for m in [re.match(r"[A-Z][a-z]+ \d+, (20\d\d) \d", ln)] if m and int(m[1]) < start.year), len(lines))
        return lines[:min(cut, old)]

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        start = date.fromisoformat(shell["start_date"])
        out["organiser_name"] = self.ORGANISER
        lines = self.this_year(html, start)
        at = after(lines, "Location")
        where = lines[at] if at and at < len(lines) else ""
        town = re.fullmatch(r"([A-Z][\w. ]+), ([A-Z]\.?[A-Z]\.?)", where)
        if where == "Virtual":
            out["event_format"] = "online"
        elif town:
            place(out, city=town[1], country="United States")
        out["description"] = next((ln for ln in lines[at + 1:] if len(ln) > 120), "") if at else ""
        self.sibling_prices = [float(x.replace(",", "")) for ln in page_lines(html)[len(lines):] for x in re.findall(r"\$(\d[\d,]*)", ln)] if len(lines) < len(page_lines(html)) else []
        if any(re.match(r"Registration is Complimentary", ln) for ln in lines):
            return whole([tier(["Registration"], 0.0, "USD")], url)
        if "Registration Fees" not in lines:
            return None
        found = [t for t in tables(html) if re.search(r"\$\d", t) and "Member" in plain(t)]
        if len(found) != 1:
            return None
        rows = re.split(r"(?i)(?=<tr\b)", found[0])
        teams = [r for r in rows if re.match(r"Team\b", plain(r).strip())]                 # one price for up to five people
        self.sibling_prices += [float(x.replace(",", "")) for r in teams for x in re.findall(r"\$(\d[\d,]*)", plain(r))]
        got = fee_grid("".join(r for r in rows if r not in teams), start, "USD")
        for t in got:
            t["tier_label"] = re.sub(r"\bEurp\b", "EURP recognised unit", t["tier_label"])
        return whole(got, url)
