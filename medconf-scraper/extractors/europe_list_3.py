"""Masterlist v2, second European round, the end: schools and academies whose list holds several courses of their own."""
import re
from datetime import date
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin

from .europe_congresses import amount
from .europe_list_1 import SiteReader
from .europe_list_2 import said
from .event_site import FeeRead, page_lines, plain, tier
from .main_list_1 import links
from .main_list_3 import days
from .society_reader import SocietyReader, whole
from .uk_list_2 import between
from .world_societies import mark, place

_ORDINAL = re.compile(r"(?<=\d) (?=(?:st|nd|rd|th)\b)")


class EAPExtractor(SiteReader):
    """The congress site refuses automated readers: read is the academy's own page about it, which gives the days and the town."""
    SOCIETY, SPECIALTY, ORGANISER = "EAP", "Paediatrics", "European Academy of Paediatrics"
    LISTING_URL = "https://eapaediatrics.eu/eap-2027-10th-congress-mastercourse-from-nose-to-lungs-20-23-may-2027-barcelona-spain/"
    TITLE = "European Academy of Paediatrics Congress and Mastercourse (EAP {year})"
    DAYS = re.compile(r"\| (?P<when>\d+ \u2013 \d+ \w+ 20\d\d), Barcelona, Spain\n")
    CITY, COUNTRY = "Barcelona", "Spain"

    def words(self, lines: List[str]) -> str:
        return said(lines, "The 10th EAP Congress and Mastercourse")


class EAEDExtractor(SocietyReader):
    """The page of future meetings says which are open and which are for members only: read are the open ones with a town. The spring
    meeting has its own page, and its booking form shows the prices."""
    SOCIETY, SPECIALTY, ORGANISER = "EAED", "Dentistry", "European Academy of Esthetic Dentistry"
    LISTING_URL = "https://www.eaed.org/meetings/future-meetings"
    KNOWN_EVENTS = re.compile(r"(?i)limassol|bilbao|location tbd")
    KNOWN = re.compile(r"(?i)^fee: .*per person|welcome rec")                                    # evenings out

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        part = between(page_lines(html), r"^NEXT meetings$", r"^Partner$")
        rows = [(i, m) for i, ln in enumerate(part) for m in [re.fullmatch(r"(.+?) \((\w[\w ]*)\), (.+20\d\d)", ln)] if m]
        for i, m in rows:
            start, end = days(m[3])
            near = [ln for ln in part[max(0, i - 1):i + 3] if ln == "open meeting" or ln.startswith("Closed meeting")]
            if not start:
                self.unread.append(f"{m[0]}: day not read")
            elif part[max(0, i - 1)].startswith("Closed meeting") or m[1].startswith("Location"):
                self.left_out.append((start, end))
            elif near:
                page = next((u for t, u in links(html, self.LISTING_URL) if re.search(rf"/{m[1].lower()}-{start[:4]}$", u)), "")
                page = page if page and "Page Not Found" not in plain(self.get(page)) else ""
                town = {"Napoli": "Naples"}.get(m[1], m[1])
                out.append({"title": f"EAED Spring Meeting {town} {start[:4]}", "booking_url": page or self.LISTING_URL, "source_url": page or f"{self.LISTING_URL}#{m[1].lower()}-{start[:4]}", "start_date": start, "end_date": end,
                            "town": town, "country": m[2], "site": page})
        return out if rows else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, "", shell["town"], shell["country"])
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        self.ABOUT_ON_PAGE = False
        if not shell["site"]:
            return None
        lines = page_lines(html)
        if "Our meeting will be hosted at the President Wilson hotel" in " ".join(lines):
            out["venue_name"] = "President Wilson Hotel"
        out["description"] = said(lines, "The meeting will take place from")
        form = next((u for t, u in links(html, url) if t == "Register"), "")
        fee = between(page_lines(self.get(form)), r"^Please select the registration fee", r"^Upload Confirmation$") if form else []
        got, name = [], ""
        for i, ln in enumerate(fee):
            name = fee[i - 1] if ln == "FULL" and i else name                             # "Affiliate", "FULL", "AMOUNT", "EUR", "300.00"
            if ln == "AMOUNT" and fee[i + 1:i + 2] == ["EUR"] and re.fullmatch(r"[\d,]+\.\d\d", (fee[i + 2:i + 3] or [""])[0]):
                got.append(tier([name], float(fee[i + 2].replace(",", "")), "EUR"))
        return whole(got, form) if len(got) == fee.count("AMOUNT") else None


class EAAExtractor(SocietyReader):
    """A table of events, most of them other bodies' and overseas. Kept: the academy's own schools and its course before the endocrine
    congress; its examination is not an event to attend."""
    SOCIETY, SPECIALTY, ORGANISER = "EAA", "Urology", "European Academy of Andrology"
    LISTING_URL = "https://www.andrologyacademy.net/upcoming-events"
    OWN = re.compile(r"\bEAA\b.*(?:School|Course)|\bEAA-NYRA School")
    BUDAPEST = "https://eaaschool.eu/"
    GENETICS = "https://andrologyacademy.net/eaa-school-in-genetics"
    KNOWN_EVENTS = re.compile(r".")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        rows = [[plain(c) for c in re.findall(r"(?s)<td[^>]*eventlist_col[^>]*>(.*?)</td>", r)] + re.findall(r'class="ev_link_row"\s+href="([^"]+)"', r) for r in re.findall(r"(?s)<tr\b.*?</tr>", html)]
        rows = [r for r in rows if len(r) == 5]
        for title, first, last, at, page in rows:
            start, end = days(first)[0], days(last)[0]
            if not start:
                self.unread.append(f"{title}: day not read")
            elif not self.OWN.search(title):
                self.left_out.append((start, end or start))
            else:
                town, _, country = at.partition(", ")
                out.append({"title": title if start[:4] in title else f"{title} {start[:4]}", "booking_url": urljoin(self.LISTING_URL, page), "start_date": start, "end_date": end or start, "town": town, "country": country})
        return out if rows else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, "", shell["town"], shell["country"])
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        self.ABOUT_ON_PAGE = False
        if "Budapest School" in shell["title"]:
            return self.budapest(shell, out)
        if "Genetics" not in shell["title"]:
            return None
        lines = page_lines(self.get(self.GENETICS))
        start = date.fromisoformat(shell["start_date"])
        if not any(days(ln)[0] == shell["start_date"] for ln in lines if re.fullmatch(r"\d+-\d+ \w+ 20\d\d", ln)):
            self.unread.append(f"the course's page is about another year: {self.GENETICS}") if hasattr(self, "unread") else None
            return None
        out["organiser_url"] = self.GENETICS
        hall = said(lines, "Course venue: Conference Centre of Andrology Clinic")
        out["venue_name"] = "Conference Centre of Andrology Clinic, Tartu University Hospital" if hall else ""
        out["venue_address"] = said(lines, "Address: ").removeprefix("Address: ")
        out["description"] = said(lines, "EAA School in Genetics aims to offer")
        got = [(m[1], amount(m[2], "EUR")) for ln in lines for m in [re.fullmatch(r"((?:Non-)?EAA members): (\d+ EUR)", ln)] if m]
        return whole([tier([who], cost, "EUR") for who, cost in got], self.GENETICS) if len(got) == 2 and start else None

    def budapest(self, shell: Dict[str, Any], out: Dict[str, Any]) -> Optional[FeeRead]:
        """The school's own site: two columns, "Early fees", "Payment latest on", its last day, and "Standard fees", "Payment after"."""
        if not any(shell["start_date"][:4] in ln for ln in page_lines(self.get(self.BUDAPEST))[:1]):
            return None
        lines = page_lines(self.get(self.BUDAPEST + "registration.htm"))
        out["organiser_url"] = self.BUDAPEST + "registration.htm"
        if "The course is sold out" in lines:
            out["is_sold_out"] = True
        part = between(lines, r"^Early fees$", r"^Payment deadline")
        until = days(part[1])[0] if len(part) > 6 and part[0] == "Payment latest on" and part[2] == "Standard fees" else None
        rows = part[5:]
        got = [(who, amount(a, "EUR"), amount(b, "EUR")) for who, a, b in zip(rows[::3], rows[1::3], rows[2::3])]
        if not until or len(rows) % 3 or any(None in r for r in got):
            return None
        return whole([t for who, a, b in got for t in (tier([who, "Early"], a, "EUR", True, until), tier([who, "Standard"], b, "EUR"))], self.BUDAPEST + "registration.htm")


class ESASOExtractor(SocietyReader):
    """Cards: title, day, words, teaching language, town and fee. A course with a page of its own has the full fee list there; where that
    list and the card's fee differ, no price is kept. Left out: online courses and courses without a day."""
    SOCIETY, SPECIALTY, ORGANISER = "ESASO", "Ophthalmology", "European School for Advanced Studies in Ophthalmology"
    LISTING_URL = "https://www.esaso.org/cme-courses/"
    ABOUT_ON_PAGE = False
    PLACES = {"Madrid, Spain": ("Madrid", "Spain"), "Buenos Aires, Argentina": ("Buenos Aires", "Argentina"), "Modena, Italy": ("Modena", "Italy"), "Timisoara, Romania": ("Timisoara", "Romania"),
              "Humanitas University, Milan": ("Milan", "Italy"), "Reggio Emilia, Italy": ("Reggio Emilia", "Italy"), "Ravenna - Venice": ("Ravenna", "Italy"), "Lugano, Switzerland": ("Lugano", "Switzerland"), "Lugano": ("Lugano", "Switzerland")}
    KNOWN = re.compile(r"(?i)3[35]00 CHF|^fully booked$|^venue: ")                                 # the other cards of the list

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        lines, pages = page_lines(html), links(html, self.LISTING_URL)
        ends = [i for i, ln in enumerate(lines) if ln.startswith("Tuition Fee:")]
        first = 0
        for stop in ends:
            card, first = lines[first:stop + 1], stop + 1
            at = next((i for i, ln in enumerate(card) if re.match(r"(?:\U0001f4c5 ?)?\d+ ?(?: \w+ )?- ?\d+ \w+ 20\d\d$", ln)), None)
            where = re.sub(r"[^\w ,.-]", "", next((ln[7:] for ln in card if ln.startswith("Venue: ")), "")).strip()
            if at is None or where == "eLOS":
                continue                                                                # no day yet, or an online course to take any time
            heads = [ln for ln in card[:at] if not re.search(r"Reviews in the last|seats? rem", ln)]
            title = re.sub(r"(?i) course$", "", heads[-1]) + " Course" if "Forum" not in heads[-1] else heads[-1]
            start, end = days(card[at].lstrip("\U0001f4c5 "))
            town = self.PLACES.get(where)
            if not town:
                self.unread.append(f"{title}: place not known ({where})")
                continue
            page = ""
            if "More information" in card or "Learn more" in card:                       # the link belongs to the card whose words come before it
                word = "more information" if "More information" in card else "learn more"
                chunk = html[html.find(card[at + 1][:40]):]
                hit = next((u for t, u in links(chunk[:chunk.find("Tuition Fee") if "Tuition Fee" in chunk else 9000], self.LISTING_URL) if t.lower() == word), "")
                page = hit if hit.startswith("https://www.esaso.org/") else ""
            name = re.sub(r"^(Decoding Uveitis)\b.*", r"\1", title)
            out.append({"title": f"{name} {start[:4]}", "booking_url": page or self.LISTING_URL, "source_url": f"{page or self.LISTING_URL}#{mark(title, start)}", "start_date": start, "end_date": end,
                        "town": town[0], "country": town[1], "where": where, "fee": card[-1][12:].strip(), "page": page, "full": "Fully booked" in card, "text": next((ln for ln in card[at + 1:] if len(ln) > 60), "")})
        for e in out:                                                                    # the forum's own page has its days: a day more than the card
            if "Forum" in e["title"] and e["page"]:
                when = next((ln[6:] for ln in page_lines(self.get(e["page"])) if re.match(r"Date: \d+-\d+ \w+ 20\d\d$", ln)), "")
                if when and days(when)[1] == e["end_date"]:
                    e["start_date"] = days(when)[0]
        return out if ends else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        place(out, "Humanitas University" if shell["where"].startswith("Humanitas") else "", shell["town"], shell["country"])
        out["organiser_name"], out["organiser_url"], out["description"] = self.ORGANISER, url, shell["text"]
        out["is_sold_out"] = shell["full"] or None
        m = re.fullmatch(r"(\d+) (CHF|\$)", shell["fee"])
        card = tier(["Tuition fee"], float(m[1]), "USD" if m[2] == "$" else "CHF") if m else None
        if not shell["page"]:
            return whole([card], self.LISTING_URL) if card else None
        lines = page_lines(html)
        if "Improve Human Lab" in " ".join(lines):
            out["venue_name"] = "Improve Human Lab"
        part = between(lines, r"^(?:Early Bird )?Tuition Fees$", r"^Accomodation|^Select the preferred")
        got = [(re.sub(r" \(.*\)$", "", m[1]), float(m[2])) for ln in part for m in [re.fullmatch(r"([^:]+): (\d+) CHF", ln)] if m]
        if not got or (card and card["price_gbp"] not in [c for _, c in got]):
            return None
        return whole([tier([re.sub(r" ?\+ ?", " + ", who), "Early bird" if "Early Bird Tuition Fees" in lines else ""], c, "CHF", "Early Bird Tuition Fees" in lines) for who, c in got], url)


class ESHaematologyExtractor(SocietyReader):
    """Cards, newest first; the older conferences follow on the same page. Members of the partner societies get 20% off the prices given."""
    SOCIETY, SPECIALTY, ORGANISER = "ESH Haematology", "Haematology", "European School of Haematology"
    LISTING_URL = "https://www.esh.org/conferences"
    OLDER_PAGES = re.compile(r"_page=")
    ABOUT_ON_PAGE = False
    KNOWN_EVENTS = re.compile(r"^#ESH")                                                         # news about its own conferences

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        cards = re.split(r'class="conf_hub-card-info-w"[^>]*>', html)[1:]
        for card in cards:
            lines, page = page_lines(card), re.search(r'href="(/conferences/[^"]+)"', card)
            when = next((ln for ln in lines if re.fullmatch(r"[A-Z][a-z]+ \d+ ?- ?(?:[A-Z][a-z]+ )?\d+, 20\d\d", ln)), "")
            start, end = days(when)
            name = re.search(r'(?s)class="conf_card-h2[^"]*">(.*?)</div>', card)
            if not start or not name or not page:
                if re.search(r"\b20(?:2[7-9]|3\d)\b", " ".join(lines[:8])):
                    self.unread.append(f"card not read: {' | '.join(lines[:5])[:120]}")
                continue
            title = _ORDINAL.sub("", re.sub(r"\s+", " ", plain(re.sub(r"<br\s*/?>|</p>", " ", name[1]))).strip())
            title = re.split(r" \u2013 (?=How translational)", title)[0]
            title = re.sub(r"\b(Workshop|Conference) (?=[A-Z])", r"\1: ", title)
            if title.startswith("MULTIPLE MYELOMA"):
                title = "Translational Research Conference: Multiple Myeloma"
            town, _, country = lines[0].partition(", ")
            out.append({"title": f"{'' if title.startswith('ESH') else 'ESH '}{title} {start[:4]}", "booking_url": urljoin(self.LISTING_URL, page[1]), "start_date": start, "end_date": end, "town": re.sub(r" \(.*", "", town), "country": country})
        return out if cards else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = [t for ln in page_lines(html) for t in [re.sub(r"[\u200d\u2060]", "", ln).strip()] if t]
        hall = between(lines, r"^Venue$", r"^(?:https?:|www\.|Accommodation|PROGRAMME|Contact|Travel)")[:4]
        place(out, hall[0] if len(hall) > 1 and re.search(r"\d", " ".join(hall[1:])) else "", shell["town"], shell["country"])
        out["venue_address"] = ", ".join(ln.strip(" ,") for ln in hall[1:]) if out.get("venue_name") else ""
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        at = next((i for i, ln in enumerate(lines) if re.match(r"ABOUT THE (?:CONFERENCE|WORKSHOP|MEETING)", ln)), None)
        out["description"] = " ".join(ln for ln in lines[at + 1:at + 3] if len(ln) > 40) if at is not None else ""
        got = []
        for ln in between(lines, r"^The registration fee for the ESH .+ is ?:$", r"^\*A proof|^This fee includes"):
            m = re.fullmatch(r"\u2022 (\d+)\u20ac (?:for )?(.+?)\s*\*?", ln)
            if m:
                got.append(tier([m[2][0].upper() + m[2][1:]], float(m[1]), "EUR"))
        return whole(got, url) if len(got) == 4 else None


class ESOSchoolExtractor(SocietyReader):
    """Catalogue cards with days and town. Kept: courses and masterclasses of a few days. Left out: certificates that run over years, the
    fellowship and leadership programmes and exams. Places go to selected applicants; the fee is the same page's."""
    SOCIETY, SPECIALTY, ORGANISER = "European School of Oncology", "Oncology", "European School of Oncology"
    LISTING_URL = "https://www.eso.net/catalogue/"
    KNOWN_EVENTS = re.compile(r"(?i)certificate|fellowship|improving cancer outcomes|leadership|exam")
    OLDER_PAGES = re.compile(r"\?pg=")
    ABOUT_ON_PAGE = False

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        cards = re.findall(r'(?s)<a href="(/catalogue/detail/\?id=\w+)">\s*<div class="event-date">(.*?)</div>\s*<div class="card-title">(.*?)</div>(.*?)</a>', html)
        for page, when, name, rest in cards:
            start, end = days(plain(when))
            title, at = plain(name), plain(rest)
            if not start or start < today.isoformat():
                continue
            if self.KNOWN_EVENTS.search(title):
                self.left_out.append((start, end))
                continue
            url = urljoin(self.LISTING_URL, page)
            text = "\n".join(page_lines(self.get(url)))
            two = re.search(r"Part 2 \u2013 In-Person Event\n(\d+-\d+ \w+ 20\d\d)", text)
            if two:                                                                      # lectures to watch at home first, then the days there
                start, end = days(two[1])
            town, _, country = at.partition(", ")
            out.append({"title": f"ESO {title} {start[:4]}", "booking_url": url, "start_date": start, "end_date": end, "town": town, "country": country, "hybrid": bool(two)})
        return out if cards else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        text = " ".join(lines)
        hall = re.search(r"at the (Novotel Malta Sliema)|take place at the ([A-Z][\w ]+?), Lisbon", text)
        place(out, (hall[1] or hall[2]) if hall else "", "Sliema" if shell["town"] == "Malta" and hall else shell["town"], shell["country"] or "Malta")
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        at = next((i for i, ln in enumerate(lines) if ln.upper() == "COURSE OVERVIEW"), None)
        out["description"] = lines[at + 1] if at is not None else ""
        cme = re.search(r"has been accredited by the European Accreditation Council.{0,60}? for a maximum of ([\d.]+) European CME credits", text)
        if cme:
            out["cpd_points"], out["cpd_accredited"] = int(float(cme[1])), True
        one = re.search(r"A registration fee of (\d+) EUR will be requested", text)
        two = re.search(r"receive a place with accommodation with a reservation fee of EUR (\d+)\. .*?reservation fee of EUR (\d+) without accommodation", text)
        if one:
            return whole([tier(["Registration fee"], float(one[1]), "EUR")], url)
        return whole([tier(["Registration fee", "accommodation included (first 30 places)"], float(two[1]), "EUR"), tier(["Registration fee", "accommodation not included (30 more places)"], float(two[2]), "EUR")], url) if two else None
