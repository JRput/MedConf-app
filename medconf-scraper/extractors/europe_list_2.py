"""Masterlist v2, second European round, continued: more yearly congresses on sites of their own, then the societies with a list
of several events. Overseas events of other bodies on such a list are left out; those held in the UK are kept."""
import re
from datetime import date
from typing import Any, Dict, List, Optional

from logger import logger

from . import fee_pictures
from .europe_congresses import amount
from .europe_list_1 import SiteReader, blocks, grid, heading
from .event_site import FeeRead, page_lines, plain, tier
from .main_list_1 import links
from .main_list_3 import days, spot
from .society_reader import SocietyReader, whole
from .uk_list_2 import between
from .world_societies import DrawnReader, mark, place


def said(lines: List[str], first: str) -> str:
    return next((ln for ln in lines if ln.startswith(first)), "")


def with_tail(tiers: List[Dict[str, Any]], tail: str) -> List[Dict[str, Any]]:
    return [dict(t, tier_label=f"{t['tier_label']} \u00b7 {tail}") if t["price_gbp"] else t for t in tiers]


# ---- one congress, one site ------------------------------------------------------------------------------------------
class VASExtractor(SiteReader):
    SOCIETY, SPECIALTY, ORGANISER = "VAS", "Vascular Surgery", "Vascular Access Society"
    LISTING_URL = "https://vas2027.org/"
    TITLE, FEES, VENUE = "International Congress of the Vascular Access Society (VAS {year})", LISTING_URL + "registration/", LISTING_URL + "the-venue/"
    DAYS = re.compile(r"Belgrade, Serbia \| (?P<when>\w+ \d+-\d+, 20\d\d)")
    CITY, COUNTRY, HALL = "Belgrade", "Serbia", "Sava Center"

    def words(self, lines: List[str]) -> str:
        return said(lines, "The scientific program of VAS")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        lines = page_lines(html)
        part = between(lines, r"^Registration Fee Type$", r"VAT is included")
        got = grid(blocks(part[4:], 2), [heading(" ".join(part[i:i + 2]), start) for i in (0, 2)])
        return with_tail(got, "incl. 20% VAT") if "20% VAT is included." in lines else got


class EPCExtractor(SiteReader):
    """Dinner, run and changes of a booking are extras; the ticket table ends where they begin."""
    SOCIETY, SPECIALTY, ORGANISER = "EPC", "Gastroenterology", "European Pancreatic Club"
    LISTING_URL = "https://epc2027.eu/"
    TITLE, FEES, VENUE = "Annual Meeting of the European Pancreatic Club {year}", LISTING_URL + "registration/", LISTING_URL + "general-information/"
    DAYS = re.compile(r"taking place from (?P<when>\w+ \d+\w\w to \w+ \d+\w\w, 20\d\d)")
    CITY, COUNTRY, HALL = "Stockholm", "Sweden", "Strawberry Fields Venue at Quality Hotel Strawberry Arena"
    ADDRESS = "R\u00e5sta Strandv\u00e4g 1, 169 79 Solna"
    KNOWN = re.compile(r"(?i)congress dinner|\brun against|amendment request|re-print|^€ (?:95|10),00$")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        part = between(page_lines(html), r"^Congress Ticket$", r"^Congress ticket: Extras$")
        heads = [heading("Early bird until " + part[1].removeprefix("Valid until "), start), ("Normal", False, None)] if part[1:2] and part[1].startswith("Valid until") else []
        return with_tail(grid(blocks(part[4:], 2), heads), "incl. VAT") if heads else []


class EPOSExtractor(SiteReader):
    SOCIETY, SPECIALTY, ORGANISER = "EPOS", "Paediatrics", "European Paediatric Orthopaedic Society"
    LISTING_URL = "https://epos2027.org/"
    TITLE = "EPOS Annual Meeting {year}"
    DAYS = re.compile(r"\nIstanbul, (?P<when>\d+ ?\u2013 ?\d+ \w+ 20\d\d)\n")
    CITY, COUNTRY = "Istanbul", "Turkey"

    def words(self, lines: List[str]) -> str:
        return said(lines, "It is our privilege to invite you")


class EUFEMEDExtractor(SiteReader):
    SOCIETY, SPECIALTY, ORGANISER = "EUFEMED", "Clinical Pharmacology", "European Federation for Exploratory Medicines Development"
    LISTING_URL = "https://www.eufemed.eu/event/eufemed-conference-2027/"
    TITLE, FEES, VENUE = "EUFEMED Conference {year}", LISTING_URL, LISTING_URL
    DAYS = re.compile(r"\n\U0001f4c5 (?P<when>\d+ ?\u2013 ?\d+ \w+ 20\d\d)\n")
    CITY, COUNTRY, HALL, ADDRESS = "Strasbourg", "France", "Hilton Strasbourg", "1 Av. Herrenschmidt, 67000 Strasbourg"

    def words(self, lines: List[str]) -> str:
        return said(lines, "From a hands-on pre-workshop")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        return fee_pictures.tickets(html, self.FEES, start)                                    # the table is a picture


class ESPAExtractor(SiteReader):
    """The days are on the society's own home page; the congress site has them too, but not yet the town."""
    SOCIETY, SPECIALTY, ORGANISER = "ESPA", "Anaesthetics", "European Society for Paediatric Anaesthesiology"
    LISTING_URL = "https://www.euroespa.com/"
    TITLE = "ESPA Congress {year}"
    DAYS = re.compile(r"will take place in Riga, Latvia, from (?P<when>\d+ \w+ to \d+ \w+ 20\d\d)")
    CITY, COUNTRY = "Riga", "Latvia"
    KNOWN_EVENTS = re.compile(r"(?i)iapa|volt|world critical care|EEG bootcamp|world pediatrics|PREM4|pediatric neurosurgery|full calendar|^(?:Start|End):")
    ABOUT_ON_PAGE = False

    def congress(self, shell: Dict[str, Any], html: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        fees = super().congress(shell, html, out)
        out["description"], out["organiser_url"] = "", "https://www.espacongress.com/"
        return fees

    NEWS = re.compile(r"(?:announce the|details of the) (?P<name>.+?)(?: \([A-Z]+\))?, (?:which will take|taking) place on (?:[A-Z][a-z]+day, )?(?P<when>\d.+? 20\d\d),? "
                      r"(?:in (?P<town>[A-Z]\w+), (?P<country>\w+), at the (?P<hall>[^.,]+)|at (?P<uk>The [^.,]+?)(?: in Chelsea)?, London)\.")

    def more_events(self, html: str, today: date) -> List[Dict[str, Any]]:
        """The news on the home page: a symposium the society announces as its own, and a study day in the UK."""
        out, at = [], [(t, u) for t, u in links(html, self.LISTING_URL) if t]
        for ln in page_lines(html):
            m = self.NEWS.search(ln)
            start, end = days(m["when"]) if m else (None, None)
            url = next((u for t, u in at if m["name"] in t), "") if start else ""
            if url:
                out.append({"title": f"{m['name']} {start[:4]}", "booking_url": url, "start_date": start, "end_date": end or start, "city": m["town"] or "London",
                            "country": m["country"] or "United Kingdom", "hall": (m["hall"] or m["uk"]).strip(), "own": bool(m["town"])})
        return out

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["venue_name"], out["organiser_name"] = shell["hall"], self.ORGANISER if shell["own"] else ""
        lines = page_lines(html)
        out["description"] = said(lines, "Following the success") or said(lines, "The study day will")
        out["venue_address"] = (said(lines, "Venue: ").split(", ", 1) + [""])[1]
        cost = re.fullmatch(r"Registration fee: \u00a3(\d+) standard rate", said(lines, "Registration fee: "))
        return whole([tier(["Standard rate"], float(cost[1]), "GBP")], url) if cost else None


class ICSExtractor(DrawnReader, SiteReader):
    """The ticket prices are filled in by a script."""
    SOCIETY, SPECIALTY, ORGANISER = "ICS Continence", "Urology", "International Continence Society"
    LISTING_URL = "https://www.ics.org/2027/about"
    TITLE, FEES = "Annual Meeting of the International Continence Society (ICS {year})", "https://www.ics.org/2027/register"
    DRAWN, SELECTOR = re.compile(r".+/register$"), "td.border-top-1.strong"
    DAYS = re.compile(r"taking place from (?P<when>\d+ ?\u2013 ?\d+ \w+ 20\d\d)")
    CITY, COUNTRY = "Florence", "Italy"
    KNOWN_EVENTS = re.compile(r"^ICS 20\d\d Florence")
    KNOWN = re.compile(r"(?i)workshop|forum|annual dinner|gold pass|industry|guest")

    def words(self, lines: List[str]) -> str:
        return said(lines, "Join us in Florence")

    def tickets(self, html: str, start: date) -> List[Dict[str, Any]]:
        lines, out = page_lines(html), []
        for group, first, last in (("", r"^Registration$", r"^Discounted Registration$"), ("Discounted (nurses, allied health, early career)", r"^Discounted Registration$", r"^Optional Extras$")):
            part = between(lines, first, last)
            at = part.index("Early") if "Early" in part else 0
            if [part[i] for i in range(at, min(at + 6, len(part)), 2)] != ["Early", "Standard", "On site"]:
                return []
            heads = [heading(f"Early until {part[at + 1].removeprefix('Until ')} {start.year}", start), ("Standard", False, None), ("On site", False, None)]
            for names, prices in blocks([ln for ln in part[at + 6:]], 3):
                name = next((n.replace(" Best value!", "") for n in names if re.match(r"(?:Non )?ICS Members|From Low", n)), "")
                out += grid([([n for n in (group, name) if n], prices)], heads) if name else [{}]
        return out if len(out) == 15 and all(out) else []


class ESPNExtractor(SiteReader):
    """Of the meetings in 2028 only the first day is given: they are read once the last day is there too."""
    SOCIETY, SPECIALTY, ORGANISER = "ESPN", "Paediatrics", "European Society for Paediatric Nephrology"
    LISTING_URL = "https://www.espn-online.org/next-events/"
    TITLE, VENUE = "ESPN Annual Meeting {year}", LISTING_URL
    DAYS = re.compile(r"ESPN Annual Meeting\n(?P<when>\d+-\d+ [A-Z]+ 20\d\d)\n")
    CITY, COUNTRY, HALL = "Florence", "Italy", "Palazzo dei Congressi"
    KNOWN_EVENTS = re.compile(r"(?i)ESPN Research Conference|60th ESPN")
    ABOUT_ON_PAGE = False


class EUNOSExtractor(SocietyReader):
    """Its own course and the UK events on its list."""
    SOCIETY, SPECIALTY, ORGANISER = "EUNOS", "Neurology", "European Neuro-Ophthalmology Society"
    LISTING_URL = "https://www.eunos.eu/Upcoming-events"
    KNOWN_EVENTS = re.compile(r"(?i)NANOS|\bEVER\b|UKNOS|Birmingham Neuro")                   # the British ones come from UKNOS itself

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        lines, at = page_lines(html), {t: u for t, u in links(html, self.LISTING_URL) if "/event-" in u}
        heads = [i for i, ln in enumerate(lines[:-1]) if lines[i + 1] in ("Start", "When")]
        for i, stop in zip(heads, [*heads[1:], len(lines)]):
            part = lines[i:stop]
            start, end = days(part[2])[0], days(part[part.index("End") + 1])[0] if "End" in part else None
            where = part[part.index("Location") + 1] if "Location" in part else ""
            own, (name, address, town) = where == "Ljubljana", spot(where)
            if not start or not where:
                self.unread.append(f"{part[0]}: day or place not read")
            elif self.KNOWN_EVENTS.search(part[0]):
                self.left_out.append((start, end or start))
            elif own or re.search(r"\b[A-Z]{1,2}\d\w? ?\d[A-Z]{2}\b", where):
                town = town or next((t for t in ("Birmingham", "London") if t in where), "")
                out.append({"title": f"{part[0]} ({start[:4]})", "booking_url": at.get(part[0]) or self.LISTING_URL, "source_url": at.get(part[0]) or f"{self.LISTING_URL}#{mark(part[0], start)}",
                            "start_date": start, "end_date": end or start, "own": own, "hall": "" if own else name, "address": address, "town": "Ljubljana" if own else town})
            else:
                self.left_out.append((start, end or start))
        return out if heads else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, shell["hall"], shell["town"], "Slovenia" if shell["own"] else "United Kingdom")
        out["venue_address"] = shell["address"]
        if shell["own"]:
            out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        return None


class EBAExtractor(SocietyReader):
    """The days are on the events page; the congress town is on the home page. The burn association's conference is held in the UK."""
    SOCIETY, SPECIALTY, ORGANISER = "EBA", "Plastic Surgery", "European Burns Association"
    LISTING_URL = "https://www.euroburn.org/event/"
    ABOUT_ON_PAGE = False

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        lines, home = page_lines(html), "\n".join(page_lines(self.get("https://www.euroburn.org/")))
        rows = [i for i, ln in enumerate(lines[:-1]) if re.fullmatch(r"\d+ \w{3} 20\d\d(?: - \d+ \w{3} 20\d\d)?", ln)]
        for i, stop in zip(rows, [*rows[1:], len(lines)]):
            start, end = days(lines[i])
            title, text = lines[i + 1], " ".join(lines[i + 1:stop])
            uk = title.startswith("British Burn Association")
            town = "Newcastle upon Tyne" if uk and " in Newcastle" in text else "Antwerp" if "Antwerp" in text or f"{title}\n{int(start[8:])}-{int((end or start)[8:])} September 20" in home and "Antwerp - Belgium" in home else ""
            page = next((u for t, u in links(html, self.LISTING_URL) if u.startswith(self.LISTING_URL) and u != self.LISTING_URL and re.sub(r"[^a-z0-9]+", "-", title.lower()) in u), "")
            if not town:
                self.unread.append(f"{title}: town not read")
                continue
            out.append({"title": f"{title} ({start[:4]})", "booking_url": page or self.LISTING_URL, "source_url": f"{page or self.LISTING_URL}#{mark(title, start)}", "start_date": start, "end_date": end or start, "town": town, "uk": uk})
        return out if rows else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, "", shell["town"], "United Kingdom" if shell["uk"] else "Belgium")
        out["organiser_name"], out["organiser_url"] = "British Burn Association" if shell["uk"] else self.ORGANISER, url
        return None


class WHSExtractor(SocietyReader):
    """The summit in Berlin every October (also online) and the regional meeting, each announced in one sentence."""
    SOCIETY, SPECIALTY, ORGANISER = "WHS", "Public Health", "World Health Summit"
    LISTING_URL = "https://www.worldhealthsummit.org/events/annual-whs"
    REGIONAL = "https://www.worldhealthsummit.org/events/regional-meetings/hong-kong-china"

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        m = re.search(r"next annual Summit will take place from (\w+ \d+[\u2013-]\d+, 20\d\d), in Berlin( and online)?", " ".join(page_lines(html)))
        if not m:
            return None
        start, end = days(m[1])
        out.append({"title": f"World Health Summit {start[:4]}", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{start[:4]}", "start_date": start, "end_date": end,
                    "town": "Berlin", "country": "Germany", "format": "hybrid" if m[2] else "in_person"})
        r = re.search(r"Regional Meeting 20\d\d, Hong Kong, China, will take place from (\w+ \d+) to (\d+), (20\d\d)", " ".join(page_lines(self.get(self.REGIONAL))))
        if r:
            start, end = days(f"{r[1]}-{r[2]}, {r[3]}")
            out.append({"title": f"World Health Summit Regional Meeting {r[3]}", "booking_url": self.REGIONAL, "source_url": f"{self.REGIONAL}#{r[3]}", "start_date": start, "end_date": end,
                        "town": "Hong Kong", "country": "Hong Kong", "format": "in_person"})
        else:
            self.unread.append(f"regional meeting not read: {self.REGIONAL}")
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, "", shell["town"], shell["country"])
        out["event_format"] = shell["format"]
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        lines = page_lines(html)
        site = f"https://whshongkong{shell['start_date'][:4]}.com/en/"
        if shell["town"] == "Hong Kong" and site in html:
            top = page_lines(self.get(site))[:20]
            i = top.index("Hong Kong, China") if "Hong Kong, China" in top else 0
            out["organiser_url"], out["venue_name"] = site, top[i - 1] if i and "Centre" in top[i - 1] else ""
        out["description"] = said(lines, "The Annual Summit in Berlin is") or said(lines, "The World Health Summit Regional Meeting")
        return None


class ICRSExtractor(SocietyReader):
    """The calendar gives first days only; the last day is on the event's own page. An event whose page has no last day yet waits."""
    SOCIETY, SPECIALTY, ORGANISER = "ICRS", "Orthopaedics", "International Cartilage Regeneration & Joint Preservation Society"
    LISTING_URL = "https://cartilage.org/events/"
    SITES = {"19th World Congress": ("https://cartilage.org/icrs2027/", r"Rotterdam/Netherlands \| (\d+ ?- ?\d+ \w+ 20\d\d)", "Rotterdam", "Netherlands"),
             "Focus Meeting": ("https://cartilage.org/icrs-focus-meeting-istanbul2027/", r"will be held on (\d+[\u2013-]\d+ \w+ 20\d\d) at Ac\u0131badem University", "Istanbul", "Turkey")}
    KNOWN_EVENTS = re.compile(r".")                                                        # below its own three: events of other bodies, all overseas

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        own = between(lines, r"^ICRS Official Events$", r"^(?:Other|Partner|Endorsed|ICRS Endorsed).*|^Past")
        heads = [i for i in range(1, len(own)) if own[i] == "When?"]
        for i in heads:
            title = own[i - 1]
            start = days(own[i + 1])[0]
            site = next((v for k, v in self.SITES.items() if k in title), None)
            page = self.get(site[0]) if site else ""
            m = re.search(site[1], " ".join(page_lines(page))) if page else None
            first, last = days(m[1]) if m else (None, None)
            if site and first != start:
                self.unread.append(f"{title}: the calendar and the event's page differ, or the page was not read")
            elif site:
                name = "ICRS World Congress" if "Congress" in title else "ICRS Focus Meeting: Alignment and Joint Preservation"
                out.append({"title": f"{name} {start[:4]}", "booking_url": site[0], "start_date": first, "end_date": last, "town": site[2], "country": site[3], "congress": "Congress" in title})
            else:
                self.left_out.append((start, start))
        return out if heads else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        hall = address = ""
        if shell["congress"]:
            part = between(page_lines(self.get(url + "congress-venue/")), r"^Venue Address:$", r"^The Netherlands$")
            hall, address = (part[0], ", ".join(part[1:])) if len(part) == 3 else ("", "")
        elif "Ac\u0131badem University" in " ".join(lines):
            hall = "Ac\u0131badem University"
        place(out, hall, shell["town"], shell["country"])
        out["venue_address"] = address
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        out["description"] = said(lines, "We are confident that") or said(lines, "This meeting has been designed as")
        fees = url + "registration/"                                                           # both tables are pictures
        return whole(fee_pictures.tickets(self.get(fees), fees, date.fromisoformat(shell["start_date"])), fees)


class EUSOBIExtractor(SocietyReader):
    """The congress has an entry in the calendar, each course a page of its own. Left out: the webinars (members only)."""
    SOCIETY, SPECIALTY, ORGANISER = "EUSOBI", "Radiology", "European Society of Breast Imaging"
    LISTING_URL = "https://www.eusobi.org/events/eusobi-2027/"
    ROOT = "https://www.eusobi.org/"
    KNOWN_EVENTS = re.compile(r"(?i)webinar|next course will take place")
    KNOWN = re.compile(r"^(?:EUSOBI|Non) Member: |^(?:Location|Venue): [\w. ]+, \w+$")       # the screening courses' fees of 2026; towns of past editions

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        text = "\n".join(page_lines(html))
        m = re.search(r"\nTime\n(\d+)\. (\w+) (20\d\d) - (\d+)\. (\w+) (20\d\d)", text)
        if not m:
            return None

        def add(name: str, page: str, when: str, town: str, country: str, **more: Any) -> None:
            start, end = days(when)
            if start and start >= today.isoformat():
                out.append({"title": f"{name} ({town}, {date.fromisoformat(start):%B} {start[:4]})" if more.pop("twice", False) else f"{name} {start[:4]}", "booking_url": page, "source_url": f"{page}#{start}", "start_date": start, "end_date": end or start,
                            "town": town, "country": country, **more})
        add("EUSOBI Annual Scientific Meeting", self.LISTING_URL, f"{m[1]} {m[2]} {m[3]} - {m[4]} {m[5]} {m[6]}", "Prague" if "Prague" in text else "", "Czech Republic" if "Prague" in text else "")
        page = self.ROOT + "congress/"
        for year, when, town in re.findall(r"\nEUSOBI (20\d\d)\n([A-Z]+ \d+ ?- ?\d+, 20\d\d)\n([A-Z ]+, [A-Z]{2})\n", "\n".join(page_lines(self.get(page)))):
            if year > m[3] and when.endswith(year):
                country = {"AT": "Austria", "CZ": "Czech Republic", "DE": "Germany", "ES": "Spain", "FR": "France", "IT": "Italy", "NL": "Netherlands", "PT": "Portugal", "UK": "United Kingdom"}.get(town[-2:])
                if not country:
                    self.unread.append(f"congress {year}: country not known: {town}")
                    continue
                add("EUSOBI Annual Scientific Meeting", page, when.title(), town[:-4].title(), country, later=True)
        page = self.ROOT + "us-course/"
        us = "\n".join(page_lines(self.get(page)))
        m = re.search(r"NEXT COURSE \u2013 (.+20\d\d)\n", us)
        if m and "1020 Wien" in us:
            add("EUSOBI Breast Ultrasound Course", page, m[1], "Vienna", "Austria", us=True)
        elif not m:
            self.unread.append(f"next course not read: {page}")
        page = self.ROOT + "mricourse/"
        rows = [re.fullmatch(r"20\d\d\.\d (\w+)/ ?([\w ]+) > (\d+-\d+ \w+ 20\d\d)", ln) for ln in page_lines(self.get(page))]
        for r in rows:
            if r:
                add("EUSOBI Breast MRI Training Course", page, r[3], r[1], r[2], twice=True)
        if not any(rows):
            self.unread.append(f"no course dates read: {page}")
        page = self.ROOT + "screening-course/"
        rows = [re.fullmatch(r"(\d+(?: \w+)? ?- ?\d+ \w+ 20\d\d): (Basic|Advanced) Course", ln) for ln in page_lines(self.get(page))]
        for r in rows:
            if r:
                add("Advanced Breast Cancer Screening Course" if r[2] == "Advanced" else "Breast Cancer Screening Course", page, r[1], "Nijmegen", "Netherlands", twice=True, screening=r[2])
        if not any(rows):
            self.unread.append(f"no course dates read: {page}")
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, "", shell["town"], shell["country"])
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        lines, start = page_lines(html), date.fromisoformat(shell["start_date"])
        if shell.get("screening"):                                                       # its fee list is still headed "Course Fee (2026)"
            part = between(lines, r"^Course Venue$", r"^The Netherlands$")
            if len(part) == 3:
                out["venue_name"], out["venue_address"] = part[0], ", ".join(part[1:])
            out["description"] = said(lines, "During these highly interactive small-scale courses")
            if re.search(r"participants receive a certificate of attendance and 30 CME credits", " ".join(lines)):
                out["cpd_points"], out["cpd_accredited"] = 30, True
        elif shell.get("us"):
            part = between(lines, r"^Course Venue$", r"^Austria$")
            if len(part) == 3:
                out["venue_name"], out["venue_address"] = part[0], ", ".join(part[1:])
            fee = between(lines, r"^Registration Fees$", r"^\* Reduced member")
            fee = fee[fee.index("Registration Fees") + 1:] if "Registration Fees" in fee else fee
            if len(fee) > 2 and fee[0].startswith("until"):
                rows = [([re.sub(r"^EUSOBI Member registration.*", "EUSOBI Member", re.sub(r"^(Non Member|Resident) registration.*", r"\1", n[-1]))], p) for n, p in blocks(fee[2:], 2)]
                return whole(grid(rows, [heading("Early " + fee[0], start), ("Late", False, None)]), url)
        elif url == self.LISTING_URL or shell.get("later"):
            self.ABOUT_ON_PAGE = False
        elif "mricourse" in url:
            out["description"] = said(lines, "Over the course of 1,5 days")
        return None


class ESCRExtractor(DrawnReader):
    """The calendar is filled in by a script. Kept: the society's own webinars, and the joint congress, which
    has its page. Left out: meetings of other bodies, all overseas."""
    SOCIETY, SPECIALTY, ORGANISER = "ESCR", "Radiology", "European Society of Cardiovascular Radiology"
    LISTING_URL = "https://www.escr.org/events/"
    CONGRESS = "https://www.escr.org/congress-2027"
    DRAWN, SELECTOR = re.compile(r".+/events/$"), ".eventon_list_event"
    ABOUT_ON_PAGE = False
    KNOWN_EVENTS = re.compile(r"(?i)menuires|pcct|erasmus|r\(h\)ome|kardiodiagnostik|jficv|french-speaking")
    KNOWN = re.compile(r"(?i)pre-course|industry workshop|evening event")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        found = re.findall(r'(?s)<script type="application/ld\+json">(.*?)</script>', html)
        rows = [{k: (re.search(rf'"{k}":\s*"([^"]*)"', f) or ["", ""])[1] for k in ("name", "url", "startDate", "endDate")} for f in found if '"startDate"' in f]
        for r in rows:
            r["start"], r["end"] = ("-".join(x.zfill(2) for x in r[k].split("T")[0].split("-")) for k in ("startDate", "endDate"))
            title = plain(r["name"])
            if title.startswith("ESCR Webinar"):
                if r["start"] >= today.isoformat():
                    out.append({"title": title, "booking_url": r["url"], "start_date": r["start"], "end_date": r["end"], "kind": "webinar"})
            else:
                self.left_out.append((r["start"], r["end"]))
        page = self.get(self.CONGRESS)
        when = between(page_lines(page), r"^DATE$", r"^Congress Venue$")
        start, end = days(when[0]) if when else (None, None)
        if start:
            out.append({"title": f"ESTI-ESCR Joint Meeting {start[:4]}", "booking_url": self.CONGRESS, "source_url": f"{self.CONGRESS}#{start[:4]}", "start_date": start, "end_date": end, "kind": "congress"})
        else:
            self.unread.append(f"congress not read: {self.CONGRESS}")
        return out if rows else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        lines = page_lines(html)
        if shell["kind"] == "webinar":
            out["event_format"] = "online"
            return None
        part = between(lines, r"^Congress Venue$", r"^Switzerland$")
        place(out, part[0] if len(part) == 3 else "", "Zurich" if "8006 Zurich" in part else "", "Switzerland")
        out["venue_address"] = ", ".join(part[1:]) if len(part) == 3 else ""
        out["organiser_name"] = "European Society of Cardiovascular Radiology and European Society of Thoracic Imaging"
        out["description"] = said(lines, "Experience the forefront of thoracic")
        fee = between(lines, r"^Please note that all fees are excluding VAT", r"^ADD ON TICKETS$")
        year = date.fromisoformat(shell["start_date"])
        if [ln.split(" ")[0] for ln in fee[1:6:2]] != ["until"] * 3:
            return None
        heads = [heading(f"Early {fee[1]} {year.year}", year), ("Late", False, None), ("Onsite", False, None)]
        return whole(with_tail(grid(blocks(fee[6:], 3), heads), "excl. VAT"), url)


_MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"


class ERSRhinologyExtractor(SocietyReader):
    """The society's calendar: its congress, and the courses held in the UK. The other courses are held overseas by hospitals."""
    SOCIETY, SPECIALTY, ORGANISER = "ERS Rhinology", "ENT", "European Rhinologic Society"
    LISTING_URL = "https://www.europeanrhinologicsociety.org/events/"
    CONGRESS = "https://ers-isian2027.com/"
    KNOWN = re.compile(r"(?i)tourist card|taxi|-term pass|minimum charge|badge|^645|faculty registration|handling fee")            # on the way to the hall
    KNOWN_EVENTS = re.compile(r".")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        lines, pages = page_lines(html), links(html, self.LISTING_URL)
        rows, year = [], ""
        for i, ln in enumerate(lines[:-2]):                      # the running year is left out of the days: it stands in the month's heading
            year = ln[-4:] if re.fullmatch(r"(?:%s) 20\d\d" % _MONTHS, ln) else year
            m = re.fullmatch(r"((?:%s) \d\d?)(, 20\d\d)?(?: - ((?:%s) \d\d?)(, 20\d\d)?)?" % (_MONTHS, _MONTHS), ln)
            if m and (m[2] or year):
                start = days(f"{m[1]}{m[2] or ', ' + year}")[0]
                end = days(f"{m[3]}{m[4] or m[2] or ', ' + year}")[0] if m[3] else start
                rows.append((i, start, end))
        for i, start, end in rows:
            title, text = lines[i + 1], lines[i + 2]
            uk = re.match(r"(?:(University of \w+) )?(\w+) ?, United Kingdom ", text)
            main = re.match(r"ERS20\d\d Congress$", title)
            if not (uk or main):
                self.left_out.append((start, end))
                continue
            page = next((u for t, u in pages if t == title and "/event/" in u), self.LISTING_URL)
            hall = (uk[1] or "") if uk else ""
            out.append({"title": f"European Rhinologic Society Congress (ERS-ISIAN-IRS {start[:4]})" if main else title if start[:4] in title else f"{title} ({start[:4]})", "booking_url": page, "source_url": page, "start_date": start, "end_date": end,
                        "town": "Seville" if main else hall.rsplit(" ", 1)[-1] if hall else uk[2], "hall": hall, "uk": bool(uk), "text": re.sub(r"^.*?, United Kingdom ", "", text) if uk else text.split("Spain ", 1)[-1]})
        return out if rows else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, shell["hall"], shell["town"], "United Kingdom" if shell["uk"] else "Spain")
        if shell["uk"]:
            return None
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, self.CONGRESS
        if any(ln.startswith("FIBES II Sevilla provides") for ln in page_lines(self.get(self.CONGRESS + "venue/"))):
            out["venue_name"] = "FIBES II Sevilla"
        page = self.get(self.CONGRESS + "registration-fees/")
        lines = page_lines(page)
        if "Early Bird" not in lines:
            logger.warning(f"{self.SOCIETY}: fees not read: {len(page)} characters, begins {' | '.join(lines[:4])[:160]!r}")
        return whole(self.fees(lines, date.fromisoformat(shell["start_date"])), self.CONGRESS + "registration-fees/")

    @staticmethod
    def fees(lines: List[str], start: date) -> List[Dict[str, Any]]:
        """Three lists of the same five tickets: "Early Bird", its last day; "Standard", its days; "Late / Onsite". VAT is in them."""
        if start.strftime("%Y") not in " ".join(lines) or "Registration fees include VAT" not in lines:
            return []
        out: List[Dict[str, Any]] = []
        for name, first, stop in (("Early Bird", r"^Early Bird$", r"^Standard$"), ("Standard", r"^Standard$", r"^Late / Onsite$"), ("Late / Onsite", r"^Late / Onsite$", r"^Faculty Registration$")):
            part = between(lines, first, stop)
            until = days(part[0])[0] if part and name == "Early Bird" else None
            rows = [(who, amount(cost, "EUR")) for who, cost in zip(part, part[1:]) if cost.endswith("\u20ac")]
            if len(rows) != 5 or None in [c for _, c in rows] or (name == "Early Bird" and not until):
                return []
            out += [tier([who, name], cost, "EUR", bool(until), until) for who, cost in rows]
        return out
