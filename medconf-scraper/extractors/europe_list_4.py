"""Masterlist v2, second European round, the seven societies whose site rules restrict copying, added on the owner's decision of
31 December 2026: days, place, prices and a link, robots.txt followed as everywhere. What an event is about is kept to one sentence."""
import re
from datetime import date
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin

from .europe_congresses import amount
from .europe_list_1 import SiteReader, blocks, grid, heading
from .europe_list_2 import said
from .event_site import FeeRead, page_lines, plain, tier
from .main_list_1 import links
from .main_list_3 import days
from .society_reader import SocietyReader, whole
from .uk_list_2 import between
from .world_societies import mark, place


class ERASExtractor(SocietyReader):
    """The list holds the past as well as the coming: read are the society's own world congresses from now on."""
    SOCIETY, SPECIALTY, ORGANISER = "ERAS", "Anaesthetics", "Enhanced Recovery After Surgery (ERAS) Society"
    LISTING_URL = "https://erassociety.org/events/"
    KNOWN_EVENTS = re.compile(r"(?i)prehabilitation and perioperative medicine")                # another body's congress, overseas

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        own = {u for _t, u in links(html, self.LISTING_URL) if (m := re.search(r"/event/\d+(?:st|nd|rd|th)-eras-world-congress-.*?(20\d\d)", u)) and int(m[1]) >= today.year}
        for url in sorted(own):
            lines = page_lines(self.get(url))
            title = next((ln for ln in lines if re.match(r"\d+\w\w ERAS World Congress\b", ln)), url)
            text = " ".join(lines)
            told = re.search(r"World Congress\.? (\d+(?:\w\w)? ?- ?\d+\w\w \w+ 20\d\d), (\w+)", title)              # "13th ERAS World Congress 2nd-4th June 2027, Berlin."
            start, end = days(told[1]) if told else (None, None)
            if start and start < today.isoformat():
                continue
            shown = re.search(r"(\w+ \d+, 20\d\d) \W* ?(\w+ \d+, 20\d\d)", text)
            if not start or shown and (days(shown[1])[0], days(shown[2])[0]) != (start, end):
                self.unread.append(f"{title}: days not read, or two different ones on its page")
                continue
            at = re.search(rf", \d{{4,5}} {told[2]}, (\w+)", text)
            out.append({"title": f"{re.match(r'.+?World Congress', title)[0]} {start[:4]}", "booking_url": url, "start_date": start, "end_date": end, "town": told[2], "country": at[1] if at else ""})
        return out if "ERAS\u00ae Society Events" in plain(html) else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, "", shell["town"], shell["country"])
        out["organiser_name"], out["organiser_url"], self.ABOUT_ON_PAGE = self.ORGANISER, url, False
        return None


class EuroELSOExtractor(SiteReader):
    """The days before the main congress and the workshop with ESICM are extras on top of it."""
    SOCIETY, SPECIALTY, ORGANISER = "EuroELSO", "Intensive Care Medicine", "European Extracorporeal Life Support Organization"
    LISTING_URL = "https://www.euroelso-congress.com/"
    SITE = "https://euroelso-congress.com/"
    TITLE, FEES, VENUE = "EuroELSO Congress {year}", SITE + "online-registration/", SITE + "general-information/good-to-know/"
    DAYS = re.compile(r"EuroELSO Congress in Vienna, taking place from (?P<when>\w+ \d+\w\w to \w+ \d+\w\w, 20\d\d)")
    CITY, COUNTRY, HALL = "Vienna", "Austria", "Austria Center Vienna"
    KNOWN = re.compile(r"EUR 85/person|^(?:Non )?Member: EUR \d+$")
    OTHER_FEES = re.compile(r"Pre-Congress \d+ ?- ?\d+ \w+ 20\d\d")

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """The page for abstracts has a second tab, a journal's call for manuscripts with a closing day of its own. "Important Dates"
        prints all its days first and their meanings after, so none of them can be told apart there."""
        if "/important-dates" in url:
            return ""
        tab = re.search(r"(?i)<h\d\b[^>]*>\s*Call for Manuscripts\b", html)
        return html[:tab.start()] if tab and "abstract" in url else html

    def words(self, lines: List[str]) -> str:
        return said(lines, "The programme will combine")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        part = between(page_lines(html), r"^Main Congress \d.*20\d\d$", r"^Pre-Congress \d.*20\d\d$")
        heads = [heading(ln, start) for ln in part[1:6:2]]
        got = grid(blocks(part[6:], 3), heads) if part[0:5:2] == ["Registration fees"] * 3 else []
        return [dict(t, tier_label=f"Main congress \u00b7 {t['tier_label']}") for t in got]


class ESPUExtractor(SocietyReader):
    """The calendar marks the society's own events; "related" ones are other bodies', all overseas but one that is listed from its
    own organiser. The congress has a site of its own."""
    SOCIETY, SPECIALTY, ORGANISER = "ESPU", "Urology", "European Society for Paediatric Urology"
    LISTING_URL = "https://www.espu.org/events/"
    KNOWN_EVENTS = re.compile(r"(?i)^Congress dates: |NARUS|PedNeo|Evelina|ICCS|SAMIS|Pediatric Urology Intensive Course|webinar")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        part = between(lines, r"^Upcoming Events$", r"^View Full Calendar$")
        rows = [(part[i], part[i + 1], part[i + 2]) for i in range(len(part) - 2) if re.fullmatch(r"\d\d/\d\d/20\d\d", part[i + 2])]
        at = {t: u for t, u in links(html, self.LISTING_URL)}
        site = re.search(r"Official web site: (https://congress(20\d\d)\.espu\.org)", " ".join(lines))
        for kind, title, day in rows:
            first = "-".join(reversed(day.split("/")))
            if "Related" in kind or first < today.isoformat():
                self.left_out.append((first, first))
                continue
            congress = bool(re.search(r"\bESPU Congress$", title))
            url = (site[1] + "/" if site and site[2] == first[:4] else "") if congress else at.get(title, "")
            text = "\n".join(page_lines(self.get(url))) if url else ""
            m = re.search(r"\nCongress : (\w+ \d+-\d+ (?:st|nd|rd|th) , 20\d\d)", text) if congress else re.search(r"\nFrom \w+day (\d+ \w+ 20\d\d)\nTo \w+day (\d+ \w+ 20\d\d)\n", text)
            start, end = (None, None) if not m else days(re.sub(r" (?:st|nd|rd|th) ,", ",", m[1])) if congress else (days(m[1])[0], days(m[2])[0])
            if start != first:
                self.unread.append(f"{title}: the calendar and the event's page differ, or the page was not read")
                continue
            town = re.search(r" - 20\d\d - (\w+), (\w+)\n", text) if congress else re.search(r"\nLocation .*, \d{5} (\w+) \u2013 (\w+)\n", text)
            out.append({"title": f"{title} {start[:4]}", "booking_url": url, "start_date": start, "end_date": end, "town": town[1] if town else "", "country": town[2] if town else "", "congress": congress})
        return out if rows else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, "", shell["town"], shell["country"])
        out["organiser_name"], out["organiser_url"], self.ABOUT_ON_PAGE = self.ORGANISER, url, False
        lines = page_lines(html)
        if shell["congress"]:
            hall = page_lines(self.get(url + "practical-information/congress-venue/"))
            if said(hall, "The Mediterranean Conference Centre (MCC)"):
                out["venue_name"], out["venue_address"] = "Mediterranean Conference Centre", said(hall, "Address: ").removeprefix("Address: MCC, ")
            self.get(url + "registration/")                                                       # opens on 1 January 2027: until then no prices
            return None
        m = re.match(r"Location ([^,]+, [^,]+), (Via .+?) \u2013 \w+$", said(lines, "Location "))
        if m:
            out["venue_name"], out["venue_address"] = m[1], m[2]
        out["description"] = said(lines, "Posterior urethral valves (PUV) are") if "Urethral" in shell["title"] else ""
        rows = [re.fullmatch(r"(.+?) \u20ac ?(\d+)", ln) for ln in between(lines, r"^Registration Fees$", r"^The registration fee includes")]
        return whole([tier([m[1]], float(m[2]), "EUR") for m in rows], url) if rows and all(rows) else None


class ESMINTExtractor(SocietyReader):
    """The society's list, days always as "From:" and "To:". Kept: its congress, its courses and the stroke school it runs with two
    other societies; left out: webinars for members only and other bodies' meetings overseas."""
    SOCIETY, SPECIALTY, ORGANISER = "ESMINT", "Radiology", "European Society of Minimally Invasive Neurological Therapy"
    LISTING_URL = "https://www.esmint.eu/events/"
    PAGES = {"ECMINT": "https://www.esmint.eu/ecmint/", "EXMINT": "https://www.esmint.eu/education/exmint/", "ESMINT": "https://www.esmint.eu/congress/"}
    NAMES = {"ECMINT": "European Course in Minimally Invasive Neurological Therapy (ECMINT)", "EXMINT": "European Stroke Course in Minimally Invasive Neurological Therapy (EXMINT)"}
    KNOWN_EVENTS = re.compile(r"(?i)^members-only|webinar|ABC-?WIN|European Stroke Organisation Conference|^EDSI|^EDNI|Vice-Congress President")
    KNOWN = re.compile(r"^\u20ac ?[\d.]+$|examination fee|^\u00a3(?:950|650|400)$")             # exams, courses that are over

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        rows = [i for i in range(1, len(lines) - 3) if lines[i].startswith("From: ") and lines[i + 1].startswith("To: ")]
        more = re.findall(r'(?s)<a\b[^>]*href="([^"]+)"[^>]*>(?:\s|<[^a/][^>]*>)*See details', html)
        for n, i in enumerate(rows):
            title, at = lines[i - 1], lines[i + 2]
            first, last = (re.search(r"(\d\d)/(\d\d)/(20\d\d)", lines[i + k]) for k in (0, 1))
            start, end = (f"{m[3]}-{m[2]}-{m[1]}" if m else "" for m in (first, last))
            own = re.search(r"\b(ECMINT|EXMINT) \d+\.\d|\b(ESMINT) Congress\b|\bStroke Winter School\b", title)
            if not start or not end:
                self.unread.append(f"{title}: day not read")
            elif not own or title.startswith("Members-only"):
                self.left_out.append((start, end))
            else:
                kind = own[1] or own[2] or ""
                town, _, country = at.partition(", ")
                number = re.search(r"\d+\.\d", title)
                name = f"{self.NAMES[own[1]]} {number[0]}{f' {town}' if own[1] == 'EXMINT' else ''}" if own[1] else re.sub(r" 20\d\d$", "", title)
                url = self.PAGES.get(kind, self.LISTING_URL)
                out.append({"title": f"{name} {start[:4]}", "booking_url": url, "source_url": url + "#" + mark(own[0] + (f" {town}" if own[1] == "EXMINT" else ""), start), "start_date": start, "end_date": end,
                            "town": town, "country": country or {"Oxford": "United Kingdom"}.get(town, ""), "kind": kind, "number": number[0] if number else "", "about": lines[i + 3], "site": more[n] if len(more) == len(rows) else ""})
        return out if rows else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, "", shell["town"], shell["country"])
        out["organiser_name"], out["organiser_url"], self.ABOUT_ON_PAGE = self.ORGANISER, url, False
        out["description"] = shell["about"] if len(shell["about"]) > 60 and not shell["about"].startswith("See") else ""
        if not shell["kind"]:                                                                    # the stroke school: a page of the clinic that holds it
            out["event_type"], out["organiser_url"] = "course", shell["site"] or url
            page = " ".join(page_lines(self.get(shell["site"]))) if shell["site"] else ""
            if "sitem-insel AG Freiburgstrasse 3 3010 Bern" in page:
                out["venue_name"], out["venue_address"] = "sitem-insel", "Freiburgstrasse 3, 3010 Bern"
            fee = re.search(r"Participants are required to pay a fee of CHF (\d+) to help cover the costs of accommodation", page) if f"February {shell['start_date'][:4]}" in page else None
            return whole([tier(["Registration fee", "accommodation included"], float(fee[1]), "CHF")], shell["site"]) if fee else None
        lines, text = page_lines(html), " ".join(page_lines(html))
        code = f"{shell['kind']} {shell['number']}"
        if shell["kind"] == "ECMINT":
            told = said(lines, code + ": ").removeprefix(code + ": ").split(" \u2013 ")
            if days(told[0]) != (shell["start_date"], shell["end_date"]):
                self.unread.append(f"{code}: the list and the course's page differ") if hasattr(self, "unread") else None
                return None
            out["description"] = f"{told[1]}. {out['description']}" if len(told) > 1 else out["description"]
            m = re.search(r"ECMINT Onsite Venue (St Anne\u2019s College), (Woodstock Road), Oxford (OX2 6HS)", text)
            if m:
                out["venue_name"], out["venue_address"] = m[1].replace("\u2019", "'"), f"{m[2]}, Oxford {m[3]}"
            if "The online option is primarily for those" in text:
                out["event_format"] = "hybrid"
            fees = between(lines, r"^Registration fees$", r"^\* According")
            if fees and re.search(rf"(?<![\d.]){re.escape(shell['number'])}(?![\d.])", fees[0]):    # "Courses 6.3 & 6.4": the prices of those two only
                return whole([tier(["Registration fee", re.sub(r"\*.*", "", n[-1])], p[0], "GBP") for n, p in blocks(fees[2:], 1, "GBP")], url)
        elif shell["kind"] == "EXMINT":
            m = re.search(re.escape(code) + r" will take place at (OREA Hotel Pyramida Praha), ([^.]+?), Czech Republic", text)
            if m and shell["town"] == "Prague":
                out["venue_name"], out["venue_address"] = m[1], m[2]
        return None


class RIMSExtractor(SocietyReader):
    """The list of live education, coming events above past ones. The conference's page sells numbered tickets."""
    SOCIETY, SPECIALTY, ORGANISER = "RIMS", "Rehabilitation Medicine", "Rehabilitation in Multiple Sclerosis"
    LISTING_URL = "https://www.rehabinms.org/main-menu/education/live-education"
    KNOWN_EVENTS = re.compile(r"^Annual Conference 20\d\d$|^Read more about ")
    DINNER = re.compile(r"(?i)dinner|^SIG and/or|^Teaching course only")
    KNOWN = re.compile(r"\u20ac65$|\u20ac60\b")                                                     # dinner, one course by itself, a changed booking

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        own = re.split(r">\s*Past Events\s*<", html)[0]
        part, out = [ln for ln in between(page_lines(own + "<p>Past Events</p>"), r"^Upcoming Events$", r"^Past Events$") if ln != "Search"], []
        urls = re.findall(r"""href=["']([^"']*/meetings-detail-page/[^"']*)["']""", own)               # the page as sent has '...', as drawn "..."
        ends = [i for i, ln in enumerate(part) if ln == "Read more"]
        if len(ends) != len(urls):
            return None
        at = 0
        for i, url in zip(ends, urls):                                                    # title, place and words, "Read more", then the day in three lines
            title = re.sub(r"^Joint In-between SIG .+? - (.+)$", r"\1 (RiMS joint SIG meeting)", part[at])
            start, end = days(" ".join(part[i + 1:i + 4]))
            if start:
                out.append({"title": f"{title} {start[:4]}", "booking_url": url, "start_date": start, "end_date": end, "about": part[at + 1]})
            else:
                self.unread.append(f"{title}: day not read")
            at = i + 4
        return out if len(own) < len(html) else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        text = " ".join(lines)
        out["organiser_name"], out["organiser_url"], self.ABOUT_ON_PAGE = self.ORGANISER, url, False
        if "International Conference" not in shell["title"]:
            return self.meeting(shell, lines, out)
        place(out, "Arts Millennium Building, University of Galway" if re.search(r"Arts Millenn?ium Building, University of Galway", text) else "", "Galway", "Ireland")
        out["description"] = said(lines, "The 2027 Conference will focus on") or said(lines, "Theme: ")
        last = re.search(r"Early Bird Prices: Available until (?:\w+day )?(\d+\w\w \w+ 20\d\d)", text)
        until = days(last[1])[0] if last else None
        part = between(lines, r"^Ticket type$", r"^Live education$")
        rows = [(re.sub(r"^\d+\) ", "", part[i]), amount(part[i + 1], "EUR")) for i in range(1, len(part) - 1, 2)]
        if not rows or any(p is None for _n, p in rows):
            return None
        self.sibling_prices = [p for n, p in rows if self.DINNER.search(n)]
        got = []
        for name, price in rows:
            if not self.DINNER.search(name):
                early, who = name.startswith("Early Bird - "), name.removeprefix("Early Bird - ").removesuffix(" Ticket")
                parts = [x.strip().replace("Regular", "Regular ticket").replace("Professional from", "professional from") for x in who.split(" + ")]
                got.append(tier([" + ".join(p[:1].upper() + p[1:] if i == 0 else p.lower() for i, p in enumerate(parts)), "Early bird" if early else ""], price, "EUR", early, until))
        return whole(got, url)

    def meeting(self, shell: Dict[str, Any], lines: List[str], out: Dict[str, Any]) -> Optional[FeeRead]:
        if any(ln.startswith("The meeting location will be announced") for ln in lines):
            place(out)
        out["description"] = shell["about"] if len(shell["about"]) > 60 else ""
        return None


class WFSBPExtractor(SiteReader):
    SOCIETY, SPECIALTY, ORGANISER = "WFSBP", "Psychiatry", "World Federation of Societies of Biological Psychiatry"
    LISTING_URL = "https://www.wfsbp-congress.org/"
    TITLE, FEES, VENUE = "World Congress of Biological Psychiatry (WFSBP {year})", LISTING_URL + "registration/individual-registration", LISTING_URL + "congress-2027/congress-venue"
    DAYS = re.compile(r"World Congress of Biological Psychiatry \| (?P<when>\d+ ?- ?\d+ \w+ 20\d\d) \| ")
    CITY, COUNTRY, HALL, ADDRESS = "Prague", "Czech Republic", "Prague Congress Centre", "5. kv\u011btna 65, Entrance 4, 140 21 Prague 4"
    KNOWN_EVENTS = re.compile(r"^Congress Venue - ")
    KNOWN = re.compile(r"processing fee")

    def words(self, lines: List[str]) -> str:
        return said(lines, "WFSBP 2027 will explore").split(". ")[0]

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        part = between(page_lines(html), r"^Category of registration fees$", r"^\*According")
        rows, i = [], 6
        while i < len(part):
            who, unit, prices = part[i], part[i + 1:i + 2], part[i + 2:i + 5]
            if unit != ["EUR"] or len(prices) != 3 or not all(re.fullmatch(r"\d{2,4}", p) for p in prices):
                return []
            rows.append(([who], [float(p) for p in prices]))
            i += 5
        when = [re.sub(r"(?<=\d) (?=(?:st|nd|rd|th)\b)", "", ln) for ln in part[1:6:2]]
        if len(when) != 3 or not when[0].startswith("until "):
            return []
        early = heading("Early bird " + when[0], start)
        return grid(rows, [early, ("Regular", False, None), ("Late", False, None)])


class ESESExtractor(SocietyReader):
    """The congress site asks visitors for a human check, so it is linked only: read is the society's page of coming meetings."""
    SOCIETY, SPECIALTY, ORGANISER = "ESES", "General Surgery", "European Society of Endocrine Surgeons"
    LISTING_URL = "https://www.eses.cc/article/19/upcoming-meetings-in-endocrine-surgery"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines = page_lines(html)
        out = []
        rows = [i for i in range(1, len(lines)) if re.fullmatch(r".+ 20\d\d \| .+, .+", lines[i])]
        for i in rows:
            when, _, at = lines[i].partition(" | ")
            start, end = days(when)
            if not start or not re.search(r"Conference of ESES", lines[i - 1]):
                self.unread.append(f"{lines[i - 1]}: not read")
                continue
            town, _, country = at.partition(", ")
            out.append({"title": lines[i - 1].replace("ESES", "the European Society of Endocrine Surgeons (ESES)"), "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{mark('eses conference', start)}", "start_date": start, "end_date": end,
                        "town": town, "country": country, "site": next((ln for ln in lines[i + 1:i + 3] if ln.startswith("https://")), "")})
        return out if rows else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, "", shell["town"], shell["country"])
        out["organiser_name"], out["organiser_url"], self.ABOUT_ON_PAGE = self.ORGANISER, shell["site"] or url, False
        return None
