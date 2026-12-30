"""Masterlist v2, main list, UK and Ireland: ACAMH, BAPS, BGCS, BOMSS, BSACI, BSCI, CGDent, CPsychI, ILAE British Branch, IAD, IDA,
the Oxford Ophthalmological Congress and UKISCRS."""
import re
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

import location
from . import event_site
from .event_site import FeeRead, page_lines, plain, tier
from .main_list_1 import day, ld_events, links
from .main_list_3 import _POSTCODE, about, days, spot
from .society_reader import SocietyReader, banded_grid, day_in, in_reach, tables, whole, see_also
from .world_societies import mark, money_of, place
from .world_societies_2 import after

_UK, _IE = "United Kingdom", "Ireland"
_STREET = re.compile(r"(?i)\d|\b(?:lane|road|street|avenue|dock|square|way)$")


def said(text: str) -> Tuple[Optional[str], Optional[str]]:
    """`days` for a sentence: "Thursday 7 th & Friday 8 th October 2027", "Thursday 10th and Friday 11th June 2027"."""
    text = re.sub(r"(?<=\d) (?=(?:st|nd|rd|th)\b)", "", plain(text))
    return days(re.sub(r"(?<=\d)((?:st|nd|rd|th)?) and (?=(?:[A-Z][a-z]+day,? )?\d)", r"\1 & ", text))


def hall(at: str) -> Tuple[str, str, str]:
    """"The Education Centre, Northwick Park Hospital, Watford Road, London, HA1 3UJ" -> name (with the house it is in), address, town."""
    name, address, town = spot(at)
    parts = [p.strip() for p in re.sub(rf"[\s,]*{_POSTCODE}\b.*", "", at).split(",")]
    more = next((p for p in parts[1:2] if name and p != town and not _STREET.search(p) and location.is_known_place(p) is False), "")
    if name.isdigit():
        return f"{name} {', '.join(p for p in parts[1:] if p != town)}".strip(), at, town
    return (f"{name.strip()}, {more}" if more and re.match(r"(?i)the .*(?:room|centre|suite|theatre)$", name) else name.strip()), address, town


def the_page(html: str, title: str = "") -> List[str]:
    """The lines from the page's own heading on (its words, or the last line that repeats the event's name)."""
    lines = page_lines(html)
    return lines[next((i + 1 for i in range(len(lines) - 1, -1, -1) if title and lines[i] == title), 0):]


# ---- child and adolescent mental health ---------------------------------------------------------------------------------
class ACAMHExtractor(SocietyReader):
    """A list over several pages, everything online. Each event page has one ticket table: "EARLY BIRD \u00a399 ... \u00a3129 after 8 January
    2027" or "EARLY BIRD \u00a349 (until 11/01/27 then \u00a369)"."""
    SOCIETY, SPECIALTY, ORGANISER = "ACAMH", "Child and Adolescent Psychiatry", "Association for Child and Adolescent Mental Health"
    ROOT = "https://www.acamh.org"
    LISTING_URL = ROOT + "/events/"
    ABOUT_ON_PAGE = False
    EARLY = re.compile(r"(?i)early bird \u00a3 ?(\d+)\b.*?(?:\(until (\d\d)/(\d\d) ?/(\d\d),? then \u00a3 ?(\d+)|\u00a3 ?(\d*) after (\d{1,2} [a-z]+ 20\d\d))")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        for n in range(1, 12):
            page = html if n == 1 else self.get(f"{self.LISTING_URL}page/{n}/")
            part = re.search(r'(?s)<ul class="event-list">(.*?)</ul>', page)
            rows = re.findall(r'(?s)<li>\s*<div class="img-block">(.*?)</li>', part[1] if part else "")
            if not page or (n == 1 and not rows):
                self.unread.append(f"list page {n} not read")
            if not rows:
                break
            for row in rows:
                when, name = re.search(r'datetime="(20\d\d-\d\d-\d\d)"', row), re.search(r'(?s)<h3><a href="([^"]+)">(.*?)</a>', row)
                if not when or not name:
                    self.unread.append(f"list row not read: {plain(row)[:90]}")
                    continue
                kind, words = re.search(r"(?s)<dt>Event type</dt>\s*<dd>(.*?)</dd>", row), re.search(r"(?s)</h3>\s*<p>(.*?)</p>", row)
                url = name[1]
                last = self.last_session(self.get(url)) if kind and "session" in plain(kind[1]) and re.search(r"[2-9]", plain(kind[1])) else ""
                out.append({"title": plain(name[2]), "booking_url": url, "start_date": when[1], "end_date": last or when[1],
                            "kind": plain(kind[1]) if kind else "", "about": plain(words[1]) if words else ""})
            if f"/events/page/{n + 1}/" not in page:
                break
        return out or None

    @staticmethod
    def last_session(html: str) -> str:
        found = re.findall(r"Session \d: (\d\d)/(\d\d)/(\d\d)\b", plain(html))
        return "20{2}-{1}-{0}".format(*found[-1]) if found else ""

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"], out["description"] = self.ORGANISER, url, shell["about"]
        if re.search(r"(?i)live stream|online|webinar", plain(html)):
            out["event_format"] = "online"
        out["event_type"] = "conference" if "conference" in shell["kind"].lower() else "course" if "course" in shell["kind"].lower() else "workshop"
        tiers: List[Dict[str, Any]] = []
        for table in tables(html):
            grid = [[plain(c) for c in row] for row in event_site._grid(table)]
            if not grid or grid[0] != ["Ticket Type", "Price"]:
                continue
            for who, cell in (row for row in grid[1:] if len(row) == 2):
                who = re.sub(r"\s*/\s*", " / ", who)
                early = self.EARLY.search(cell)
                if early:
                    said = re.search(r"Book by (\d+)(?:st|nd|rd|th)? ([A-Z][a-z]+ 20\d\d) to secure the early.bird price", plain(html))
                    until = f"{said[1]} {said[2]}" if said and early[7] and early[7][:-4] == f"{said[1]} {said[2][:-4]}" else early[7]      # last year's year is left in some rows
                    last = f"20{early[4]}-{early[3]}-{early[2]}" if early[2] else (day_in(until, date.fromisoformat(shell["start_date"])) or "")
                    tiers.append(tier([who, "Early Bird"], float(early[1]), "GBP", True, str(last) or None))
                    if early[5] or early[6]:                     # "\u00a3 after 14 April 2027": the later price was forgotten
                        tiers.append(tier([who, "Standard"], float(early[5] or early[6]), "GBP"))
                    continue
                flat = re.fullmatch(r"(?:(free)|\u00a3 ?(\d+(?:\.\d\d)?))(?: \(Join now and save\))?", cell, re.I)
                if not flat:
                    return None                                  # half a ticket table is no ticket table
                tiers.append(tier([who], 0.0 if flat[1] else float(flat[2]), "GBP"))
            return whole(tiers, url)
        return None


# ---- surgery ------------------------------------------------------------------------------------------------------------
class BAPSExtractor(SocietyReader):
    """One page of events; most are other bodies' and link to their own booking page (Eventbrite: hall and address are read there,
    prices are not, it shows the lowest and highest only). Left out: what the site has from its organiser, and symposia abroad."""
    SOCIETY, SPECIALTY, ORGANISER = "BAPS", "Paediatric Surgery", "British Association of Paediatric Surgeons"
    ROOT = "https://www.baps.org.uk"
    LISTING_URL = ROOT + "/events/"
    ABOUT_ON_PAGE = False
    KNOWN_EVENTS = re.compile(r"(?i)\bSRS annual|RCSEd|international symposium of pa?ediatric surgery")
    FORBIDDEN_HOSTS = ("surgicalresearch.org.uk",)               # asks visitors for a human check

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """The home page gives the closing day of the coming congress, without its year; the congress page does not."""
        home, first = "https://www.baps.org.uk/", date.fromisoformat(str(event.get("start_date")))
        if "Congress" not in str(event.get("conference_name")):
            return html
        if url.rstrip("/") != home.rstrip("/"):
            return see_also(html, home)
        lines = page_lines(html)
        dates = re.compile(rf"{first.day}(?:st|nd|rd|th)\b.* {first:%B} {first.year}$")
        at = next((n for n, ln in enumerate(lines) if dates.match(ln) and lines[n + 1:n + 2] and lines[n + 1].startswith("Abstract submission")), None)
        row = re.match(r"Abstract submission is OPEN and closes at .*?((?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day), (\d+)(?:st|nd|rd|th) ([A-Z][a-z]+)\.?$", lines[at + 1]) if at is not None else None
        if not row:
            return ""
        year = next((y for y in (first.year, first.year - 1) if f"{datetime.strptime(f'{row[2]} {row[3]} {y}', '%d %B %Y'):%A}" == row[1]), None)
        return f"<h1>{event.get('conference_name')}</h1><p>Abstract submission deadline: {row[2]} {row[3]} {year}</p>" if year else ""

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: Dict[str, Dict[str, Any]] = {}
        rows = re.findall(r'(?s)<article class="article[^"]*event[^"]*">(.*?)</article>', html)
        for row in rows:
            name = re.search(r'(?s)<h\d[^>]*>\s*<a href="([^"]+)"[^>]*>(.*?)</a>', row)
            where, words = re.search(r"(?s)</h\d>\s*<p[^>]*>(.*?)</p>", row), re.search(r'(?s)class="article__excerpt">(.*?)</div>', row)
            line = plain(where[1]) if where else ""
            cut = re.search(r",? ?\b(\d{1,2}(?:st|nd|rd|th) [A-Z][a-z]+ 20\d\d.*)$", line)
            start, end = days(cut[1]) if cut else (None, None)
            if not name or not start:
                self.unread.append(f"list entry not read: {plain(row)[:90]}")
                continue
            title, link = plain(name[2]), re.sub(r"\??#.*$|\?$", "", event_site._html.unescape(name[1]))
            if self.KNOWN_EVENTS.search(title):
                self.left_out.append((start, end))
                continue
            congress = re.fullmatch(r"(\d+)(st|nd|rd|th) Congress, \w+", title)
            title = f"BAPS {congress[1]}{congress[2]} Congress {start[:4]}" if congress else title
            shell = {"title": title, "start_date": start, "end_date": end, "at": line[:cut.start()], "about": plain(words[1]) if words else ""}
            if link.startswith(self.ROOT):
                shell["booking_url"] = link
            else:
                shell.update(booking_url=self.LISTING_URL, source_url=f"{self.LISTING_URL}#{mark(title, start)}", book=link)
            out.setdefault(shell.get("source_url") or link, shell)
        return list(out.values()) if rows else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        name, address, town = spot(shell["at"])
        if "book" in shell:
            out["organiser_url"] = shell["book"]
            sold = next((e for e in ld_events(self.get(shell["book"])) if day(e.get("startDate")) == shell["start_date"]), {}) if "eventbrite.co.uk/e/" in shell["book"] else {}
            at, post = sold.get("location") or {}, (sold.get("location") or {}).get("address") or {}
            if post.get("addressLocality") == town:
                parts = [p.strip() for p in (post.get("streetAddress") or "").split(",") if p.strip()]
                name = at.get("name") or ""
                name = f"{name}, {parts[0]}" if parts and "hospital" in parts[0].lower() and "hospital" not in name.lower() else name
                address = ", ".join(dict.fromkeys(parts))
            out["description"] = shell["about"] if len(shell["about"]) > 60 else ""
        else:
            lines = page_lines(html)
            i = next((i for i, ln in reversed(list(enumerate(lines))) if ln.startswith(shell["at"]) and days(re.split(r", (?=\d)", ln)[-1])[0] == shell["start_date"]), 0)
            if i and not re.search(r"(?i)[ap]m\b|^[A-Z][a-z]{2}$|^\d", lines[i - 1]):
                name = re.sub(r"\s*\([A-Z]+\)$", "", lines[i - 1]) + (f", {name}" if name else "")
            out["organiser_url"], out["organiser_name"] = url, self.ORGANISER if "Congress" in shell["title"] else ""
            out["description"] = next((ln for ln in lines[i:i + 6] if re.match(r"(?i)join us\b", ln)), "")
        place(out, name, town, _UK)
        out["venue_address"], out["_location_authoritative"] = address, True
        return None


class BGCSExtractor(SocietyReader):
    """A block for each event with its page. Left out: the HIPEC course (the site has it from BASO) and the Bristol and RCR course."""
    SOCIETY, SPECIALTY, ORGANISER = "BGCS", "Gynaecological Oncology", "British Gynaecological Cancer Society"
    NO_PRICES_AT = re.compile(r"eventbrite\.")                # shows the lowest and highest price only
    ROOT = "https://www.bgcs.org.uk"
    LISTING_URL = ROOT + "/events/"
    ABOUT_ON_PAGE = False
    KNOWN_EVENTS = re.compile(r"(?i)\bHIPEC\b|Bristol and RCR")
    KNOWN = re.compile(r"(?i)surgical video workshop|discounted rate of|administration fee|\u00a365\.00 \+ VAT|april 2026|NOW CLOSED|^\w+day \d+\w* \w+ \u2013 \u00a3|per night|occupancy")      # an add-on, the dinner, hotel rooms, and what is left of last year's page
    MENU = re.compile(r"(?i)^(?:in this section|on these pages) you will find")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        blocks, out = re.split(r'(?=<section class="grid-x grid-margin-x event-block)', html)[1:], []
        for block in blocks:
            name = re.search(r"(?s)<h3>(.*?)</h3>\s*<p>(.*?)</p>", block)
            when = re.search(r'(?s)events-block-day">(.*?)</span>\s*<span class="events-block-month-year">(.*?)</span>', block)
            url = next((u for _t, u in links(block, self.ROOT) if "/event/" in u), "")
            start, end = days(f"{plain(when[1])} {plain(when[2])}") if when else (None, None)
            if not name or not start or not url:
                self.unread.append(f"event block not read: {plain(block)[:90]}")
                continue
            title = plain(name[1])
            if self.KNOWN_EVENTS.search(title):
                self.left_out.append((start, end))
                continue
            line = next((ln for ln in page_lines(self.get(url)) if days(re.split(r" \| |, (?=[A-Z])", ln)[0])[0] == start and len(ln) < 70), "")     # the block holds one month: "30 June - 2 July" shows here only
            first, last = days(re.split(r" \| |, (?=[A-Z])", line)[0]) if line else (start, end)
            if last[:7] > first[:7]:
                self.left_out.append((last[:8] + first[8:],) * 2)         # the home page says "30 - 2 July", which reads as 30 July
            out.append({"title": title if "BGCS" in title or not re.match(r"Annual Scientific", title) else f"BGCS {title}", "booking_url": url, "start_date": first, "end_date": last, "at": plain(name[2])})
        return out if blocks else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        text = " ".join(lines)
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        out["description"] = about(lines[next((i for i, ln in enumerate(lines) if days(re.split(r" \| |, (?=[A-Z])", ln)[0])[0] == shell["start_date"]), 0):], self.MENU) \
            or next((ln for ln in lines if ln.startswith("We are delighted to invite")), "")
        if re.match(r"(?i)virtual", shell["at"]):
            out["event_format"] = "online"
            free = re.search(r"\bThis is a FREE virtual meeting\b|\bfree half-day virtual event\b", text)
            return whole([tier(["All delegates"], 0.0, "GBP")], url) if free else None
        at = after(lines, "Venues")
        if at and re.search(r"\bNE1\b", " ".join(lines[at:at + 4])):
            place(out, f"{lines[at]}, {lines[at + 1]}", "Newcastle upon Tyne", _UK)
        else:
            held = re.search(r"\bat (IET Austin Court), (Cambridge Street), Birmingham\b", text)
            name, _address, town = spot(shell["at"])
            place(out, held[1] if held else name, town, _UK)
            out["venue_address"] = f"{held[2]}, Birmingham" if held else ""
        out["_location_authoritative"] = True
        book = next((u for _t, u in links(html, self.ROOT) if u.endswith("/main-registration")), "")
        page = self.get(book) if book else ""
        if f"ASM {shell['start_date'][:4]}" not in plain(page):
            return None                                          # the courses are booked on Eventbrite, which shows the lowest and highest price only
        start = date.fromisoformat(shell["start_date"])
        got = [banded_grid(t, start, "GBP") for t in tables(page) if "Registration Type" in plain(t)]
        return whole([x for part in got for x in part] if all(got) else [], book)


class BOMSSExtractor(SocietyReader):
    """The annual meeting: a page of its own (days, abstracts, registration link), and a calendar entry that names the hall (and
    gives a wrong last day). The prices stand at the top of the registration page only ("REGISTER HERE")."""
    SOURCE_TYPE = "single_congress"
    SOCIETY, SPECIALTY, ORGANISER = "BOMSS", "General Surgery", "British Obesity and Metabolic Specialist Society"
    ROOT = "https://bomss.org"
    LISTING_URL = ROOT + "/events/"
    ABOUT_ON_PAGE = False

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        own, out = sorted({u for _t, u in links(html, self.ROOT) if re.fullmatch(re.escape(self.ROOT) + r"/asm-20\d\d/", u)}), []
        for url in own:
            year = url[-5:-1]
            line = next((ln for ln in page_lines(self.get(url)) if days(ln)[0] and days(ln)[0][:4] == year and re.match(r"\w+day \d+\w* \w+ - ", ln)), "")
            if line:
                out.append({"title": f"BOMSS Annual Scientific Meeting {year}", "booking_url": url, "start_date": days(line)[0], "end_date": days(line)[1]})
            elif int(year) >= today.year:
                self.unread.append(f"no days on {url}")
        return out if own else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(self.get(url.replace("/asm-", "/event/asm-")))
        out["organiser_name"] = self.ORGANISER
        out["organiser_url"] = next((u for t, u in links(html + self.get(url), url) if t.upper() == "REGISTER HERE"), url)
        at = after(lines, "Venue")
        if at and lines[at] == "Manchester Central":
            place(out, lines[at], "Manchester", _UK)
        elif at and not re.search(r"[\u00ab\u00bb]|@", lines[at]):
            name, address, town = hall(lines[at])
            place(out, name, town, _UK)
        book = out["organiser_url"]
        fees = self.get(book) if book != url else ""
        if shell["start_date"][:4] not in " ".join(page_lines(fees)[:3]):       # the page names its meeting and the year at the top
            return None
        return whole(next((t for t in (banded_grid(x, date.fromisoformat(shell["start_date"]), "GBP") for x in tables(fees)) if t), []), book)


# ---- allergy --------------------------------------------------------------------------------------------------------------
class BSACIExtractor(SocietyReader):
    """A calendar table for each year, a table of primary care training days that names the halls, and the conference's own site (it
    still shows the past edition; the next one is a line on its home page). Left out: webinars and Lunch and Learn, for members
    only, and the trainee days while the society calls them a draft programme."""
    SOCIETY, SPECIALTY, ORGANISER = "BSACI", "Allergy & Immunology", "British Society for Allergy and Clinical Immunology"
    ROOT = "https://www.bsaci.org"
    LISTING_URL = ROOT + "/education-and-events/calendar-of-events/"
    CONGRESS = "https://bsaciconference.org/"
    ABOUT_ON_PAGE = False
    KNOWN_EVENTS = re.compile(r"(?i)webinar|lunch and learn|SpR trainee")

    def rows(self, url: str) -> List[List[str]]:
        return [row for table in tables(self.get(url)) for row in event_site._grid(table)]

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        read = 0
        for year in (today.year, today.year + 1):
            if f"calendar-{year}/" not in html:
                continue
            at = {days(plain(r[0])): plain(r[1]) for r in self.rows(f"{self.LISTING_URL}primary-care-allergy-training-programmes-{year}/") if len(r) > 1}
            seen = set()
            for row in self.rows(f"{self.LISTING_URL}calendar-{year}/"):
                start, end = days(f"{plain(row[0])} {year}") if re.match(r"\d", plain(row[0])) and len(row) > 1 else (None, None)
                if not start:
                    if re.match(r"\d", plain(row[0])):
                        self.unread.append(f"calendar row not read: {' '.join(map(plain, row))[:90]}")
                    continue
                read += 1
                title, book = plain(row[1]), next((u.split("?")[0] for _t, u in links(row[2]) if not u.endswith(".pdf")), "") if len(row) > 2 else ""
                if self.KNOWN_EVENTS.search(title):
                    self.left_out.append((start, end))
                    continue
                seen.add((start, end))
                out.append({"title": self.named(title, start), "start_date": start, "end_date": end, "at": at.get((start, end), "") if "Training Day" in title else "", "book": book})
            for (start, end), where in at.items():
                if start and (start, end) not in seen:
                    out.append({"title": self.named("Primary Care Training Day", start), "start_date": start, "end_date": end, "at": where, "book": ""})
        for s in out:
            s.update(booking_url=self.LISTING_URL, source_url=f"{self.LISTING_URL}#{mark(s['title'], s['start_date'])}-{s['start_date'][5:]}")
        line = next((ln for ln in page_lines(self.get(self.CONGRESS)) if re.match(r"(?i)save the date\b.*20\d\d at ", ln)), "")
        start, end = said(line.split(" at ")[0].split(": ")[-1])
        if start:
            out.append({"title": f"BSACI Annual Conference {start[:4]}", "booking_url": self.CONGRESS, "source_url": f"{self.CONGRESS}#{start[:4]}", "start_date": start, "end_date": end,
                        "at": line.split(" at ")[1], "book": ""})
        else:
            self.unread.append("the next annual conference: no days on its home page")
        return out if read else None

    @staticmethod
    def named(title: str, start: str) -> str:
        title = re.sub(r"^[A-Z][a-z]+ (?=Paediatric Grand Round)", "", title)
        return title if title.startswith("BSACI") else f"BSACI {title}"

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, shell["book"] or url
        if url.startswith(self.CONGRESS):
            if re.match(r"ICC,? Wales", shell["at"]):
                place(out, "ICC Wales", "Newport", _UK)
            return None
        if "Training Day" in shell["title"]:
            out["event_type"] = "course"
            if shell["at"]:
                name, address, town = hall(shell["at"])
                place(out, name, town, _UK)
                out["venue_address"] = address
            return None
        if "eventbrite." not in shell["book"]:
            return None
        page = self.get(shell["book"])
        sold = next((e for e in ld_events(page) if day(e.get("startDate")) == shell["start_date"]), {})
        if sold and "Virtual" in str(sold.get("location") or "Virtual"):
            out["event_format"], out["event_type"] = "online", "workshop"
        out["description"] = about(page_lines(page)[after(page_lines(page), "Overview"):])
        costs = {float(o[k]) for o in sold.get("offers") or [] for k in ("lowPrice", "highPrice") if o.get(k) is not None}
        return whole([tier(["All tickets"], 0.0, "GBP")], shell["book"]) if costs == {0.0} else None


# ---- heart imaging ----------------------------------------------------------------------------------------------------------
class BSCIExtractor(SocietyReader):
    """Five pages of boxes, upcoming ones first. The line "Next event date" gives the last day, sometimes a wrong one: the days are read
    from the box's own heading. Courses abroad are left out."""
    SOCIETY, SPECIALTY, ORGANISER = "BSCI", "Cardiology", "British Society of Cardiovascular Imaging"
    ROOT = "https://bsci.org.uk/meetings-and-courses/"
    NO_PRICES_AT = re.compile(r"scct\.org")                  # asks for a human check
    LISTING_URL = ROOT + "meetings/"
    MORE = ("courses-on-cardiac-ct/", "courses-on-cardiac-mri/", "radiographer-courses/", "other-meetings/", "other-courses/")
    ABOUT_ON_PAGE = False
    KNOWN_EVENTS = re.compile(r"(?i)amsterdam|athens|berlin|16-18 June 2027")                    # the home page still gives an older "save the date"; meetings page and programme say 10-11 June
    OTHER_FEES = re.compile(r"(?i)^previous (?:meetings?|courses?)$")
    KNOWN = re.compile(r"(?i)^venue: \w+$|wellcome collection|winchester|2026|amsterdam|was fully booked this year")                 # one page for several events; past meetings further down

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: Dict[str, Dict[str, Any]] = {}
        for page_url in (self.LISTING_URL, *(self.ROOT + m for m in self.MORE)):
            page = html if page_url == self.LISTING_URL else self.get(page_url)
            if "item-content" not in page:
                self.unread.append(f"no boxes on {page_url}")
            for box in re.split(r'(?=<div class="item-content )', page)[1:]:
                if not box.startswith('<div class="item-content upcoming'):
                    continue
                title = plain((re.search(r"(?s)<h2[^>]*>(.*?)</h2>", box) or ["", ""])[1])
                heads = [plain(h) for h in re.findall(r"(?s)<h[2-4][^>]*>(.*?)</h[2-4]>", re.sub(r"(?i)<br\s*/?>", "</h3><h3>", box))[1:]]
                start, end = next((d for d in map(said, heads) if d[0]), (None, None))
                if not title or not start:
                    self.unread.append(f"box not read: {plain(box)[:90]}")
                    continue
                if self.KNOWN_EVENTS.search(plain(box)[:400]):
                    self.left_out.append((start, end))
                    continue
                title = re.sub(r"^BSCI Annual", "BSCI/BSCCT Annual", title)
                title = title if start[:4] in title else f"{title} {start[:4]}"
                lines = page_lines(box)
                out.setdefault(title, {"title": title, "booking_url": page_url, "source_url": f"{page_url}#{mark(title, start)}", "start_date": start, "end_date": end,
                                       "venue": next((h[7:] for h in heads if h.startswith("Venue: ")), ""), "lines": lines, "text": box,
                                       "book": next((u for t, u in links(box) if t.strip(" .").upper() in ("HERE", "REGISTRATION") and u.startswith("https://")), "")})
        return list(out.values())

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = shell["lines"]
        ours = "Annual Scientific Meeting" in shell["title"]
        out["organiser_name"], out["organiser_url"] = self.ORGANISER if ours else "", shell["book"] or url
        out["description"] = about([ln for ln in lines if not re.match(r"(?i)at the end|live cases", ln)])
        if "Academy" in shell["title"]:
            out["event_type"] = "course"
        joined = " ".join(lines)
        if ours:
            held = re.search(r"Join us at (Bush House), (King\u2019s College London)", joined)
            if held:
                place(out, f"{held[1]}, {held[2]}", "London", _UK)
        elif shell["venue"]:
            name, address, town = spot(shell["venue"])
            place(out, name, town, _UK)
            out["_location_authoritative"] = True
        elif "historic Dublin" in joined:
            place(out, "", "Dublin", _IE)
            out["_location_authoritative"] = True
        points = re.search(r"total (\d+) hours CPD|(\d+) CPD (?:points|credits for full attendance)", joined)
        if points:
            out["cpd_points"], out["cpd_accredited"] = int(points[1] or points[2]), True
            event_site.give_evidence(out, url, "own_page", points[0])
        if "yorkshireradiologycourses.co.uk/registration" in shell["book"]:
            own = page_lines(self.get(shell["book"]))
            fee = next((m for ln in own for m in [re.search(r"Course fees held for (20\d\d) - (\u00a3[\d,]+)$", ln)] if m), None)
            if fee and fee[1] == shell["start_date"][:4]:
                return whole([tier(["Course fee"], money_of(fee[2], "GBP"), "GBP")], shell["book"])
        return None


# ---- dentistry ----------------------------------------------------------------------------------------------------------------
class CGDentExtractor(SocietyReader):
    """Cards with the days in their first sentence. Left out: receptions, lunches, presentations, stands and Q&As, courses that only
    enrolled candidates or award winners can join, and the Birmingham show (the site has it from BSP)."""
    SOCIETY, SPECIALTY, ORGANISER = "CGDent", "Dentistry", "College of General Dentistry"
    LISTING_URL = "https://cgdent.uk/events/"
    ABOUT_ON_PAGE = False
    KNOWN_EVENTS = re.compile(r"(?i)lunch|reception|college medal|presentations of|meet-and-greet|Q&A|advanced orthodontics|foundation trainees|british dental conference|members.? meeting")
    KNOWN = re.compile(r"(?i)over \d+ CPD lectures")
    RESERVED = re.compile(r"(?i)\breserved for (?:successful|enrolled)|not possible to register on this course separately|exclusively to successful|has been CANCELLED")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, seen = [], 0
        for card in re.split(r'(?=<div class="ultp-block-item )', html)[1:]:
            name = re.search(r'(?s)<h3 class="ultp-block-title[^"]*">\s*<a href="([^"]+)"[^>]*>(.*?)</a>', card)
            words = re.search(r'(?s)<div class="ultp-block-excerpt">(.*?)</div>', card)
            text = plain(words[1]) if words else ""
            start, end = days(re.match(r".*?\b20\d\d", text)[0]) if re.match(r".*?\b20\d\d", text) else (None, None)
            if not name or not start:
                self.unread.append(f"card not read: {plain(card)[:90]}")
                continue
            seen += 1
            title = plain(name[2])
            if self.KNOWN_EVENTS.search(title) or self.RESERVED.search(text) or self.RESERVED.search(plain(self.get(name[1]))):
                self.left_out.append((start, end))
                continue
            out.append({"title": title if start[:4] in title else f"{title} ({start[:4]})", "booking_url": name[1], "start_date": start, "end_date": end,
                        "town": next((w for w in re.findall(r"20\d\d,(?: [\d.apm\u2013\u2019-]+,)? ([A-Z][a-z]+)\.", text) if location.is_known_place(w)), "")})
        return out if seen else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        top = next((i for i, ln in enumerate(lines) if "20" in ln and re.search(r"\b20\d\d,", ln) and days(re.match(r".*?20\d\d", ln)[0])[0] == shell["start_date"]), 0)
        lines = lines[top:next((i for i, ln in enumerate(lines) if i > top and re.match(r"(?i)post navigation|subscribe to receive", ln)), len(lines))]
        text = " ".join(lines)
        out["organiser_name"], out["organiser_url"] = "" if "Show" in shell["title"] else self.ORGANISER, url
        at = next((ln for ln in lines[:4] if re.search(rf"{_POSTCODE}$", ln)), "")
        name, address, town = hall(at) if at else ("", "", shell["town"])
        place(out, name, town, _UK)
        out["venue_address"], out["_location_authoritative"] = address, True
        out["description"] = next((ln for ln in lines if ln.startswith("Delegates will have access")), "") or about(lines)
        out["event_type"] = "conference" if "Show" in shell["title"] else "workshop"
        if re.search(r"\bThe lecture is free to attend\b", text):
            return whole([tier(["All attendees"], 0.0, "GBP")], url)
        if re.search(r"\bRegistration for \w+ will be free for all dental professionals\b", text):
            return whole([tier(["Registration for dental professionals"], 0.0, "GBP")], url)
        return None


class IDAExtractor(SocietyReader):
    """The Irish dentists' courses: a card and a page for each."""
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "IDA", "Dentistry", "Irish Dental Association", "EUR"
    ROOT = "https://dentist.ie"
    LISTING_URL = ROOT + "/events/"
    ABOUT_ON_PAGE = False
    KNOWN = re.compile(r"(?i)\u20ac(?:650|350) member \||^\u20ac90|\u20ac110 per person|per night|harbour hotel|prices rise by")        # the hands-on courses of the day before (sold apart), golf, dinners, hotels

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, cards = [], re.split(r'(?=<div class="entry-body">)', html)[1:]
        for card in cards:
            name = re.search(r'(?s)<div class="entry-title">\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', card)
            when = re.search(r'(?s)class="item-meta event-date">(.*?)</div>', card)
            if not name:
                self.unread.append(f"card not read: {plain(card)[:90]}")
                continue
            title = plain(name[2])
            start, end = days(plain(when[1])) if when else (None, None)
            if not start:                                        # one card without a day: its page has it
                start, end = next((d for d in map(said, page_lines(self.get(name[1]))) if d[0]), (None, None))
            if not start:
                self.unread.append(f"no day for {title}"[:90])
                continue
            title = re.sub(r"\s*[\u2013-] \d{1,2}(?:st|nd|rd|th) [A-Z][a-z]+ 20\d\d$", "", title)
            title = re.sub(r"^[A-Z ]{6,}(?=:)", lambda m: m[0] if m[0].isupper() and len(m[0]) < 6 else m[0].title().replace("Kiss", "KISS"), title)
            out.append({"title": f"{title} ({start[:4]})", "booking_url": name[1], "start_date": start, "end_date": end})
        home = self.get(self.ROOT + "/")                         # the annual conference has its own page, never a card
        for url in sorted({u for _t, u in links(home, self.ROOT) if re.fullmatch(re.escape(self.ROOT) + r"/ida-annual-conference-20\d\d/", u)}):
            head = next((ln for ln in page_lines(self.get(url)) if ln.startswith("IDA Annual Conference") and "|" in ln), "")
            m = re.search(r"\| ([^|]+), ([A-Z][a-z]+) \| ([A-Z][a-z]+) (\d+)\s*[\u2013-]\s*(\d+)", head)
            if m and days(f"{m[4]} {m[3]} {url[-5:-1]}")[0]:
                out.append({"title": f"IDA Annual Conference {url[-5:-1]}", "booking_url": url, "hall": m[1], "town": m[2],
                            "start_date": days(f"{m[4]} {m[3]} {url[-5:-1]}")[0], "end_date": days(f"{m[5]} {m[3]} {url[-5:-1]}")[0]})
            else:
                self.unread.append(f"annual conference not read: {url}")
        if not home:
            self.unread.append("home page not opened: annual conference not looked for")
        return out if cards else None

    def conference(self, shell: Dict[str, Any], lines: List[str], url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        """Ticket names with their prices on the line below, from "Tickets" to "Social programme"."""
        out["event_type"], year = "conference", shell["start_date"][:4]
        place(out, shell["hall"], shell["town"], _IE)
        out["description"] = next((ln for ln in lines if ln.startswith("The IDA Annual Conference")), "")
        top, end = (next((i for i, ln in enumerate(lines) if ln == word), 0) for word in ("Tickets", "Social programme"))
        until = next((days(f"{m[2]} {m[1]} {year}")[0] for ln in lines[top:end] for m in [re.search(r"Prices rise by \u20ac\d+ after ([A-Z][a-z]+) (\d+)", ln)] if m), None)
        book = lines.index("REGISTER NOW", top, end) if "REGISTER NOW" in lines[top:end] else end
        tiers: List[Dict[str, Any]] = []
        for name, cost in zip(lines[book + 1:end:2], lines[book + 2:end:2]):
            sums = re.findall(r"(\u20ac[\d,]+)(?: (member|non-member)\b)?", cost)
            if not sums and cost != "Free":
                return None
            when = until if re.search(r"until [A-Z]", cost) or len(sums) == 2 else None
            for amount, who in sums or [("", "")]:
                label = [name, {"member": "IDA member", "non-member": "Non-member"}.get(who, ""), f"until {date.fromisoformat(when):%-d %B %Y}" if when else ""]
                tiers.append(tier(label, money_of(amount, "EUR") if amount else 0, "EUR", bool(when), when))
        return whole(tiers, url)

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        if "hall" in shell:
            out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
            return self.conference(shell, lines, url, out)
        top = max((i for i, ln in enumerate(lines) if re.sub(r"\W", "", ln).lower().startswith(re.sub(r"\W", "", re.sub(r" \(20\d\d\)$", "", shell["title"])).lower())), default=0)
        lines = lines[top:next((i for i, ln in enumerate(lines) if i > top and ln.startswith("Unit 2, Leopardstown")), len(lines))]
        out["organiser_name"], out["organiser_url"], out["event_type"] = self.ORGANISER, url, "course"
        out["description"] = about([ln for ln in lines if not ln.isupper()])
        for ln in lines:
            m = re.search(r"(?i)([A-Z][\w ]+(?:, [A-Z][A-Za-z ]+)?), (?:(Dublin) \d+|Co\.? (Cork))\b", re.sub(r"(?i)^.*?20\d\d, |SUITE \d+, ", "", ln.replace("\U0001f4cd Location: ", "")))
            if m:
                name = m[1].title() if m[1].isupper() else m[1]
                place(out, name, (m[2] or m[3]).title(), _IE)
                break
        cost = next((m for ln in lines for m in [re.search(r"Cost: (\u20ac[\d,]+) for IDA members, (\u20ac[\d,]+) for non-IDA members", ln)] if m), None)
        return whole([tier(["IDA members"], money_of(cost[1], "EUR"), "EUR"), tier(["Non-IDA members"], money_of(cost[2], "EUR"), "EUR")], url) if cost else None


# ---- mind and brain ----------------------------------------------------------------------------------------------------------------
class CPsychIExtractor(SocietyReader):
    """The college's tables of events, one page for each kind. Prices show after signing in only. Left out: the faculties' and special
    interest groups' own hourly meetings, which are members' business; conferences and residential meetings stay."""
    SOCIETY, SPECIALTY, ORGANISER, CURRENCY = "CPsychI", "Psychiatry", "College of Psychiatrists of Ireland", "EUR"
    ROOT = "https://irishpsychiatry.ie/courses-events/"
    LISTING_URL = ROOT
    PAGES = ("college-cpd-events/post-graduate-training-events/", "college-cpd-events/faculty-meetings/", "college-cpd-events/special-interest-group-meetings/")
    KEEP = re.compile(r"(?i)conference|residential|symposium|study day|workshop|\bcourse\b|masterclass")
    KNOWN_EVENTS = re.compile(r"(?i)^(?!.*(?:conference|residential|symposium|study day|workshop|\bcourse\b|masterclass)).*(?:facult|special interest|hot topics)")
    ABOUT_ON_PAGE = False

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: Dict[str, Dict[str, Any]] = {}
        for page_url in (self.LISTING_URL, *(self.ROOT + p for p in self.PAGES)):
            page = html if page_url == self.LISTING_URL else self.get(page_url)
            rows = re.findall(r'(?s)<tr class="product.*?</tr>', page)
            if not rows:
                self.unread.append(f"no table on {page_url}")
            for row in rows:
                name = re.search(r'(?s)<h3><a href="([^"]+)">(.*?)</a>', row)
                stamps = [span_day for span_day in (days(x)[0] for x in re.findall(r"[A-Z][a-z]+ \d{1,2}, 20\d\d", plain(row).split("Venue:")[-1])) if span_day]
                if not name or not stamps:
                    self.unread.append(f"row not read: {plain(row)[:90]}")
                    continue
                title, at = plain(name[2]), re.search(r"(?s)<strong>Venue:</strong>(.*?)<span", row)
                if not self.KEEP.search(title):
                    self.left_out.append((stamps[0], stamps[-1]))
                    continue
                words = re.search(r'(?s)<div class="we-subtitle">(.*?)</div>', row)
                out.setdefault(name[1], {"title": title if stamps[0][:4] in title else f"{title} {stamps[0][:4]}", "booking_url": name[1], "source_url": f"{name[1]}#{stamps[0][:4]}",
                                         "start_date": stamps[0], "end_date": stamps[-1], "at": plain(at[1]) if at else "", "about": plain(words[1]) if words else ""})
        return list(out.values())

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"], out["event_type"] = self.ORGANISER, url, "conference"
        out["description"] = shell["about"] if len(shell["about"]) > 60 else ""
        if shell["at"].lower() == "online":
            out["event_format"] = "online"
        elif shell["at"]:
            m = re.fullmatch(r"(.+), (Dublin|Cork|Galway|Limerick)(?: \d+)?", shell["at"])
            place(out, m[1] if m else shell["at"], m[2] if m else "", _IE)
        return None


class ILAEBritishExtractor(SocietyReader):
    """The epilepsy society's grid of its own and neighbours' events. "From: Free" on every page is the site's design, not a price. The
    BPNA conference is left out (the site has it from BPNA); the BSCN course has its fees on BSCN's own page."""
    SOCIETY, SPECIALTY, ORGANISER = "ILAE British Branch", "Neurology", "International League Against Epilepsy, British Branch"
    LISTING_URL = "https://ilaebritish.org.uk/events-grid/"
    ABOUT_ON_PAGE = False
    KNOWN_EVENTS = re.compile(r"(?i)\bBPNA\b")
    KNOWN = re.compile(r"(?i)^from : free$|\bbursary\b|\u20ac(?:5|10|15|20)\.00")                          # the site's donation buttons

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, cards = [], re.split(r'(?=<h2 class="loop-item-title">)', html)[1:]
        for card in cards:
            name = re.search(r'(?s)<a href="([^"]+)"[^>]*>(.*?)</a>', card)
            page = page_lines(self.get(name[1])) if name else []
            start, end = next((said(re.sub(r"^Dates?: ", "", ln)) for ln in page if re.match(r"Dates?: ", ln)), (None, None))
            if not start:
                self.unread.append(f"card not read: {plain(card)[:90]}")
                continue
            title = re.sub(r"^(20\d\d) (.+)$", r"\2 \1", plain(name[2]))
            if self.KNOWN_EVENTS.search(title):
                self.left_out.append((start, end))
                continue
            out.append({"title": title if start[:4] in title else f"{title} {start[:4]}", "booking_url": name[1], "start_date": start, "end_date": end})
        return out if cards else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        at = next((ln.split(": ", 1)[1] for ln in lines if re.match(r"(?:Venue|Location): ", ln)), "")
        name, address, town = spot(at)
        if at == "Cambridge Clare College":
            name, town = "Clare College", "Cambridge"
        if town:
            place(out, name, town, _UK)
            out["venue_address"], out["_location_authoritative"] = address, True
        site = next((ln.split(": ", 1)[1].strip() for ln in lines if ln.startswith("Website: http")), "")
        out["organiser_name"], out["organiser_url"] = "" if site else self.ORGANISER, site or url
        if "bscn.org.uk/event-details" not in site:
            return None
        own = page_lines(self.get(site))
        out["organiser_name"] = "British Society for Clinical Neurophysiology"
        out["description"], i = about(own), next((i for i, ln in enumerate(own) if ln.startswith("Course Fees (In-person")), 0)
        fees = [m for ln in own[i + 1:i + 6] for m in [re.fullmatch(r"\u2022? ?([\w -]+): (\u00a3[\d,]+)", ln)] if m] if i else []
        if fees and shell["start_date"][:4] in " ".join(own):
            stay = "includes four nights' accommodation" if re.search(r"The course fee includes four nights. accommodation", " ".join(own)) else ""
            return whole([tier([m[1], stay], money_of(m[2], "GBP"), "GBP") for m in fees], site)
        return None


# ---- skin and eyes ----------------------------------------------------------------------------------------------------------------
class IADExtractor(SocietyReader):
    """News and meetings share one list: a card counts when its excerpt gives days and a place."""
    SOCIETY, SPECIALTY, ORGANISER = "IAD", "Dermatology", "Irish Association of Dermatologists"
    LISTING_URL = "https://irishdermatologists.ie/events/"
    ABOUT_ON_PAGE = False
    TOWNS = {"Belfast": _UK, "Dublin": _IE, "Galway": _IE, "Cork": _IE, "Limerick": _IE, "Kilkenny": _IE, "Waterford": _IE, "Sligo": _IE, "Killarney": _IE}

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out, cards = [], re.split(r'(?=<h3 class="elementor-post__title">)', html)[1:]
        for card in cards:
            name = re.search(r'(?s)<a href="([^"]+)"[^>]*>(.*?)</a>', card)
            words = re.search(r'(?s)<div class="elementor-post__excerpt">(.*?)</div>', card)
            title, lines = plain(name[2]) if name else "", page_lines(words[1]) if words else []
            when = next((d for d in map(said, lines) if d[0]), (None, None))
            season = re.match(r"(Spring|Autumn|Summer|Winter)\b.*\bMeeting", title)
            if not season:
                continue
            if not when[0]:
                self.unread.append(f"meeting card not read: {plain(card)[:90]}")
                continue
            where = next((m for ln in lines for m in [re.fullmatch(r"(.+?),? (" + "|".join(self.TOWNS) + ")", ln)] if m), None)
            out.append({"title": f"IAD {season[1]} Meeting {when[0][:4]}", "booking_url": name[1], "start_date": when[0], "end_date": when[1],
                        "hall": where[1] if where else "", "town": where[2] if where else ""})
        return out if cards else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, url
        if shell["town"]:
            place(out, shell["hall"], shell["town"], self.TOWNS[shell["town"]])
        return None


class OOCExtractor(SocietyReader):
    """One congress: days on the home page, fees and abstracts on pages of their own. Garden party, dinner and college rooms are priced
    on the fees page too and are not the ticket."""
    SOURCE_TYPE = "single_congress"
    SOCIETY, SPECIALTY, ORGANISER = "OOC", "Ophthalmology", "Oxford Ophthalmological Congress"
    ROOT = "https://www.ooc.uk.com"
    LISTING_URL = ROOT + "/"
    ABOUT_ON_PAGE = False
    KNOWN = re.compile(r"(?i)\u00a3(?:35|80|90|120) per|garden party|self-accredited|75 - 81 High St|venue: exam")
    WHO = (("CONSULTANTS&SASDOCTORS", "Consultants and SAS doctors"), ("TRAINEE,MEDICALSTUDENT,EARLYCAREERRESEARCHER", "Trainees, medical students and early career researchers"),
           ("TRAINEE,MED.STUDENT,ECR", "Trainees, medical students and early career researchers"), ("ALLIEDHEALTHPROFESSIONALS", "Allied health professionals"), ("RETIREDCONSULTANTS", "Retired consultants"))

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """The page says "Abstract submission closed - 14 February 2027" months before that day: it means the last day. One congress only."""
        last = re.search(r"(?i)abstract submission closed? - (\d{1,2} [a-z]+ (20\d\d))", plain(html))
        year = str(event.get("start_date"))[:4]
        if last:
            return f"<h1>Oxford Ophthalmological Congress {year}: abstracts</h1><p>Abstract submission deadline: {last[1]}</p>" if last[2] == year else ""
        return html if year in plain(html) else ""

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines = page_lines(html)
        at = next((i for i, ln in enumerate(lines) if days(ln)[0]), 0)
        number = next((m[0] for ln in lines[:at] for m in [re.search(r"\b\d{3}(?:st|nd|rd|th)$", ln)] if m), "")
        if not at or "Oxford Ophthalmological Congress" not in lines[:at]:
            return None
        start, end = days(lines[at])
        hall_line = lines[at + 1] if at + 1 < len(lines) else ""
        out = [{"title": f"{number} Oxford Ophthalmological Congress {start[:4]}".strip(), "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{start[:4]}",
                "start_date": start, "end_date": end, "hall": hall_line.split(",")[0].title() if "Oxford" in hall_line else ""}]
        for m in (re.match(r"\u2022? ?(20\d\d): (\d.*)$", ln) for ln in lines):             # "Save the dates": the days of later congresses, nothing else yet
            first, last = days(m[2]) if m else (None, None)
            if first and first[:4] == m[1] and first > end:
                if in_reach(first, today):
                    out.append({"title": f"Oxford Ophthalmological Congress {m[1]}", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{m[1]}", "start_date": first, "end_date": last})
                else:
                    self.left_out.append((first, last))
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        html = html if "Ophthalmological" in html else self.get(url)
        lines = page_lines(html)
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, self.ROOT + "/booking"
        if "hall" not in shell:
            out["organiser_url"] = url
            return None
        place(out, shell["hall"], "Oxford", _UK)
        out["venue_address"] = next((ln.strip("\u200b ") for ln in lines if re.search(rf"High St, Oxford {_POSTCODE}", ln)), "")
        until = next((m[1] for ln in lines for m in [re.match(r"(?i)early-bird rate until (\d{1,2} [a-z]+)", ln)] if m), "")
        last = day_in(until.title(), date.fromisoformat(shell["start_date"])) if until else None
        fees = self.ROOT + "/registration"
        rate, who, tiers = "", "", []
        for ln in page_lines(self.get(fees)):
            if re.fullmatch(r"(?i)early-bird rate|standard rate", ln):
                rate, who = "Early Bird" if ln.lower().startswith("early") else "Standard", ""
                continue
            price = re.match(r"(Full congress registration|Day registration \([^)]+\)) - (\u00a3\d+)\b", ln)
            name = dict(self.WHO).get(re.sub(r"\s", "", who))
            if price and rate and name:
                ticket = price[1].replace("Mon., Tues.", "Monday or Tuesday").replace("Wed.", "Wednesday")
                tiers.append(tier([name, ticket, rate], money_of(price[2], "GBP"), "GBP", rate == "Early Bird", last.isoformat() if last and rate == "Early Bird" else None))
            elif price:
                return None
            elif rate and not re.search(r"\u00a3", ln):
                who += ln if len(who) < 60 else ""
            if re.match(r"(?i)OOC garden party", ln):
                rate = who = ""
        return whole(tiers, fees) if len(tiers) == 24 else None


class UKISCRSExtractor(SocietyReader):
    """The home page names the next annual congress; the Cornea & Cataract Day has a programme page and a fees page."""
    SOCIETY, SPECIALTY, ORGANISER = "UKISCRS", "Ophthalmology", "United Kingdom and Ireland Society of Cataract and Refractive Surgeons"
    ROOT = "https://www.ukiscrs.org.uk"
    LISTING_URL = ROOT + "/"
    ABOUT_ON_PAGE = False

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        for i, ln in enumerate(lines[:-2]):
            m, (start, end) = re.fullmatch(r"(\d+(?:st|nd|rd|th)) (?:UKISCRS )?Annual Congress", ln), days(lines[i + 1])
            if m and start:
                hall_name, _, town = lines[i + 2].partition(", ")
                out.append({"title": f"UKISCRS {m[1]} Annual Congress {start[:4]}", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{start[:4]}", "start_date": start,
                            "end_date": end, "hall": hall_name if location.is_known_place(town) else "", "town": town if location.is_known_place(town) else ""})
        programme = next((u for t, u in links(html, self.ROOT) if t in ("C&C Programme", "PROGRAMME")), "")
        page = page_lines(self.get(programme)) if programme else []
        at = next((i for i, ln in enumerate(page) if re.match(r"Cornea & Cataract Day \w+$", ln)), 0)
        when = next(((j, said(page[j])) for j in range(at, min(at + 4, len(page))) if said(page[j])[0]), None) if at else None
        if when:
            out.append({"title": f"UKISCRS Cornea & Cataract Day {when[1][0][:4]}", "booking_url": programme, "start_date": when[1][0], "end_date": when[1][1], "hall": page[when[0] + 1],
                        "town": page[at].split(" ")[-1], "address": page[when[0] + 2], "fees": next((u for t, u in links(html, self.ROOT) if t == "C&C Registration"), "")})
        elif programme:
            self.unread.append(f"no day on {programme}")
        return out or None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"] = self.ORGANISER, shell.get("fees") or url
        place(out, shell["hall"], shell["town"], _UK)
        address = shell.get("address") or ""
        out["venue_address"] = address if re.search(_POSTCODE, address) else ""
        if not shell.get("fees"):
            return None
        lines, group, tiers = page_lines(self.get(shell["fees"])), "", []
        if not any(re.match(rf"Cornea & Cataract Day {shell['start_date'][:4]} Registration", ln) for ln in lines):
            return None
        for ln in lines:
            price = re.fullmatch(r"(.+?) = (\u00a3\d+)", ln)
            if price:
                name = re.sub(r"^Retire ", "Retired ", re.sub(r" rate$", "", price[1]))
                tiers.append(tier([group, name], money_of(price[2], "GBP"), "GBP"))
            elif re.search(r"(?i) level$|^allied health", ln):
                group = re.sub(r"(?i) level$", "", ln)
        return whole(tiers, shell["fees"])
