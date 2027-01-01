"""Masterlist v2, European societies that list several events of their own on one page."""
import re
from html import escape
from datetime import date
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urljoin

from .europe_congresses import CongressReader, amount, line_table, one_year, rate_lines, rate_table, renamed
from .event_site import FeeRead, page_lines, plain, tier
from .main_list_1 import links
from .main_list_3 import about, days
from .society_reader import SocietyReader, banded_grid, day_in, in_reach, tables, whole, see_also
from .world_societies import mark, place
from .world_societies_2 import after


def _town(at: str) -> Tuple[str, str]:
    """"Prague, Czech republic" -> town, country."""
    city, _, country = at.partition(", ")
    return city, {"Czech republic": "Czech Republic"}.get(country, country)


def abstract_links(html: str) -> str:
    """Only the links to a site's abstract pages: for a page whose own words must not be read, so that those pages are still found."""
    return "".join(a for a in re.findall(r"(?is)<a\b[^>]*>.*?</a>", html) if "abstract" in a.lower())


# ---- EAACI -------------------------------------------------------------------------------------------------------------------
class EAACIExtractor(CongressReader):
    """The Events page shows its meetings as cards; each has pages of its own for tickets, hall and abstracts. The winter school
    takes only people whose abstract was accepted, and an international event is somebody else's."""
    SOCIETY, SPECIALTY, ORGANISER = "EAACI", "Allergy & Immunology", "European Academy of Allergy and Clinical Immunology"
    LISTING_URL = "https://eaaci.org/events/"
    SOURCE_TYPE = "listing"
    ABOUT_ON_PAGE = False
    KNOWN = re.compile(r"(?i)dinner|cancel|refund|hotel|travel grant|scholarship")
    KNOWN_EVENTS = re.compile(r"(?i)winter school|international|global eaaci")

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """Each meeting has its own part of the site."""
        own = str(event.get("booking_url") or "").split("#")[0]
        return html if "/events/" not in own and url.startswith(own) else ""

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: Dict[str, Dict[str, Any]] = {}
        cards = re.split(r'(?=<div class="card-date">)', html)[1:]
        for card in cards:
            f = {k: plain(m[1]) if m else "" for k, m in ((k, re.search(p, card, re.S)) for k, p in (
                ("day", r'card-date__day">(.*?)</span>'), ("year", r'card-date__year">(.*?)</span>'), ("at", r'<span class="p5">(.*?)</span>'),
                ("kind", r'card-info_context[^>]*>(.*?)</span>'), ("name", r"<h3[^>]*>(.*?)</h3>"), ("full", r"<h5[^>]*>(.*?)</h5>")))}
            link = re.search(r'<a href="([^"]+)"[^>]*>\s*View This Event', card)
            start, end = days(f"{f['day']} {f['year']}")
            if not start or not link or end < today.isoformat():
                continue
            if "International" in f["kind"] or "Winter School" in f["kind"]:
                self.left_out.append((start, end))
                continue
            city, country = _town(f["at"])
            out[link[1]] = {"title": f["full"] if f["full"].startswith(f["name"].split(" ")[0]) else f"{f['full']} ({f['name'].split(' ')[0]})", "booking_url": link[1],
                            "start_date": start, "end_date": end, "city": city, "country": country}
        return list(out.values()) if cards else None

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        year = shell["start_date"][:4]
        out["description"] = f"{shell['title']}, {shell['city']}: a meeting of the {self.ORGANISER}."
        found = {a.split("#")[0] for _t, a in links(html, url) if a.startswith(url)}
        for page in (a for a in found if re.search(r"/(?:congress-)?venue(?:-\d)?/$", a)):
            self.hall_of(page_lines(self.get(page)), out)
        fees = url + "registration/registration/"
        lines = page_lines(self.get(fees))
        out["organiser_url"] = fees
        a = after(lines, "Physical Attendance Fee")
        b = next((i for i, ln in enumerate(lines) if i > a and ln == "General Terms and Conditions"), 0)
        first = next((i for i, ln in enumerate(lines[a:b], a) if re.match(r"EAACI Member\b", ln)), 0)
        if not a or not first or not any(year in ln for ln in lines[:a]):
            return None
        start, heads = date.fromisoformat(shell["start_date"]), []
        for name, until in re.findall(r"(Extra Early|Early|Standard|Late|Onsite) Fee(?: \d\b)?(?: until (\d+ \w+))?", " ".join(lines[a:first])):
            last = day_in(until, start) if until and "Early" in name else None
            heads.append((name, "Early" in name, last.isoformat() if last else None))
        vat = re.search(r"A (\d+)% VAT will be added to registration fees for non-members", " ".join(lines[:a]))
        return whole(line_table(lines[first:b], heads, vat={"Non Member": int(vat[1])} if vat else None), fees)

    @staticmethod
    def hall_of(lines: List[str], out: Dict[str, Any]) -> None:
        """"Address: hall, street, 00520 Helsinki, Finland (Southern Entrance)."; the hall may stand in the line above instead."""
        at = next((i for i, ln in enumerate(lines) if re.match(r"Address: .*\b\d{5} [A-Z]", ln)), 0)
        if at:
            address = re.sub(r"\s*\([^()]*\)\.?$", "", lines[at][9:]).strip(" .")
            above = re.search(r"will take place at (?:the )?([A-Z].+?)\.?$", lines[at - 1])
            name = above[1] if above else address.split(", ")[0]
            out["venue_name"], out["venue_address"] = name, address if above else address[len(name) + 2:]


# ---- EHS ---------------------------------------------------------------------------------------------------------------------
class EHSExtractor(CongressReader):
    """The Events page names each event under its days. "Endorsed" ones are other bodies' and are left out."""
    SOCIETY, SPECIALTY, ORGANISER = "EHS", "General Surgery", "European Hernia Society"
    ROOT = "https://europeanherniasociety.eu"
    LISTING_URL = ROOT + "/events/"
    SOURCE_TYPE = "listing"
    ABOUT_ON_PAGE = False
    KNOWN = re.compile(r"(?i)no.?show|cancel|refund|excluding VAT|excl\. VAT|dinner|hotel|night|party|zoo")
    KNOWN_EVENTS = re.compile(r"(?i)endorsed|surgical innovation summit|webinar|join us in")
    OWN = re.compile(r"^EHS\b")

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """Only the congress takes abstracts; its front page still carries an old closing day beside the right one, the abstracts page does not."""
        if "Congress" not in str(event.get("conference_name")) or f"/ehs{str(event.get('start_date'))[:4]}" not in url:
            return ""
        return html if "/abstracts" in url else abstract_links(html)

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines = page_lines(html)
        a, b = after(lines, "Upcoming events"), next((i for i, ln in enumerate(lines) if ln == "Past events"), 0)
        if not a or b <= a:
            return None
        found, out = {t: u for t, u in reversed(links(html, self.ROOT)) if t}, []
        for when, name in zip(lines[a:b], lines[a + 1:b]):
            start, end = days(when) if re.match(r"\d", when) and not re.match(r"\d+\w\w ", when) else (None, None)
            if not start or end < today.isoformat():
                continue
            if not self.OWN.match(name) or "ndorsed" in name:
                self.left_out.append((start, end))
                continue
            url = found.get(name)
            if not url:
                self.unread.append(f"{name}: no page")
                continue
            title = re.sub(r"^EHS (20\d\d) (.+), (\w+)$", r"EHS \1 \2", name)
            if start[:4] not in title:
                title = f"{title} ({start[:4]})"
            out.append({"title": title, "booking_url": url, "start_date": start, "end_date": end, "city": (re.findall(r", (\w+)$", name) or [""])[0]})
        return out

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines, year, start = page_lines(html), shell["start_date"][:4], date.fromisoformat(shell["start_date"])
        if "Congress" in shell["title"]:
            return self.annual(lines, html, url, year, start, out)
        out["event_type"] = "course"
        said = next((i for i, ln in enumerate(lines) if len(ln) > 100 and i > (after(lines, "General Information") or 0) and not re.search(r"(?i)cookies", ln)), 0)
        out["description"] = lines[said] if said else ""
        at = after(lines, "Address")
        if at:
            rows = lines[at:at + 3]
            lab = next((m[1] for ln in lines for m in [re.search(r"facilitated in the (.+?Centre)\b", ln)] if m), "")
            town = next((m for ln in rows for m in [re.fullmatch(r"(.+?), (Manchester|London|\w+), ([A-Z]{1,2}\d+ \d[A-Z]{2}), United Kingdom", ln)] if m), None)
            if town:
                out["venue_name"], out["venue_address"], out["city"], out["region"] = lab or rows[0].strip(" ,"), f"{rows[0].strip(' ,')}, {town[1]}, {town[3]}", town[2], "England"
            elif re.match(r"F-\d{5} \w+", rows[2]):
                out["venue_name"], out["venue_address"], out["city"], out["region"] = rows[0], f"{rows[1]}, {rows[2].title()}", rows[2].split(" ")[1].title(), "France"
        one = re.search(r"Only for EHS Members\b.*?Including VAT \((\d+)%\): (\d+) EUR", " ".join(lines))
        if one:
            return whole([tier(["EHS member", f"incl. {one[1]}% VAT"], float(one[2]), "EUR")], url)
        return whole(self.study_days(lines, start), url)

    @staticmethod
    def study_days(lines: List[str], start: date) -> List[Dict[str, Any]]:
        """"Category | Early bird (Until 1 December 2026 23:59 CEST) | Regular fee (From ...)", in parts headed by what is attended.
        A ticket with one price has it in both periods; the free ones need a code."""
        a, b = after(lines, "Registration fees"), after(lines, "Definition of category") - 1
        if not a or b <= a or lines[a:a + 2] != ["Category", "Early bird"] or lines[a + 3] != "Regular fee":
            return []
        last = day_in(re.sub(r"\d\d:\d\d \w+", "", lines[a + 2]), start)
        heads = [("Early bird", True, last.isoformat() if last else None), ("Regular", False, None)]
        out, group, i, rows = [], "", 0, lines[a + 5:b]
        while i < len(rows):
            name, prices, j = rows[i], [], i + 1
            while j < len(rows) and re.match(r"\u20ac ?\d", rows[j]):
                prices.append((amount(re.sub(r"\(.*", "", rows[j]), "EUR"), "Code required" in rows[j]))
                j += 1
            if not prices:
                group = f"{group} {name}" if group and i and rows[i - 1] in group else name
            elif len(prices) == 2:
                out += [tier([re.sub(r",? \d[-\d]* \w+ 20\d\d$|,$", "", group), name, h[0]], p[0], "EUR", h[1], h[2]) for h, p in zip(heads, prices)]
            else:
                out.append(tier([re.sub(r",? \d[-\d]* \w+ 20\d\d$|,$", "", group), name + (" (code required)" if prices[0][1] else "")], prices[0][0], "EUR"))
            i = j
        return [dict(t, tier_label=t["tier_label"].replace("HANDS-ON COURSE + Conference access", "Hands-on course and conference")) for t in out]

    def annual(self, lines: List[str], html: str, url: str, year: str, start: date, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["description"] = next((ln for ln in lines if len(ln) > 100 and year in ln and "bstract" not in ln and "ookies" not in ln), "")
        own = f"{self.ROOT}/ehs{year}/"
        if own not in html:
            out["region"] = (re.findall(r"in \w+, (\w+), from", out["description"]) or [""])[0]
            return None
        at = next((i for i, ln in enumerate(lines) if days(ln)[0] == start.isoformat()), 0)
        if at:
            out["city"], out["region"] = _town(lines[at + 1])
        hall, foot = after(lines, "Venue"), next((i for i, ln in enumerate(lines) if ln == "Google Maps"), 0)
        rows = [ln.strip(" ,") for ln in lines[hall:foot] if not ln.startswith("www.")] if 0 < hall < foot < hall + 9 else []
        street = next((i for i, ln in enumerate(rows) if re.search(r" \d+$", ln)), 0)
        if street:
            out["venue_name"], out["venue_address"] = " ".join(rows[max(0, street - 2):street]), ", ".join(rows[street:])
        out["organiser_url"] = fees = own + "registration-hotel/"
        page = self.get(fees)
        return whole(next((got for t in tables(page) if "\u20ac" in plain(t) for got in [rate_table(t, start, who=self.who)] if got), []), fees)

    @staticmethod
    def who(cell: str) -> str:
        name = plain(cell)
        return "Registration for hernia patients" if name.lower().startswith("hernia patient") else name


# ---- AEPC --------------------------------------------------------------------------------------------------------------------
class AEPCExtractor(SocietyReader):
    """A calendar with its own meetings and other bodies'. Its courses are booked with the hospital that holds them."""
    SOCIETY, SPECIALTY, ORGANISER = "AEPC", "Cardiology", "Association for European Paediatric and Congenital Cardiology"
    NO_PRICES_AT = re.compile(r"aepccpetcourse")              # its fees are a picture
    LISTING_URL = "https://www.aepc.org/events"
    ANNUAL = "https://www.aepc.org/aepc-annual-meeting"
    CURRENCY = "EUR"
    KNOWN = re.compile(r"(?i)dinner|cancel|refund")
    KNOWN_EVENTS = re.compile(r"(?i)utrecht|vienna|japanese|UFCE|webinar")
    OWN = re.compile(r"\bAEPC\b|Association for European Paediatric")

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        if "/aepc-annual-meeting" in url:                          # its "Call for Bids ... is now open" is for towns, not for abstracts
            return ""
        return html if url.split("#")[0].rstrip("/") == str(event.get("booking_url")).split("#")[0].rstrip("/") else ""

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        rows, out = re.split(r'(?=<div class="event-list__item">)', html)[1:], []
        for row in rows:
            f = {k: plain(m[1]).strip(" .") if m else "" for k, m in ((k, re.search(p, row, re.S)) for k, p in (
                ("name", r"<h3>(.*?)</h3>"), ("date", r'<p class="date">(.*?)</p>'), ("place", r'<p class="place">(.*?)</p>'), ("venue", r'<p class="venue">(.*?)</p>')))}
            link = re.search(r'<a href="([^"]+)" class="head-link"', row)
            when = re.fullmatch(r"(\w+) (\d+)-(\d+), (20\d\d)", f["date"])
            if not link or not when:
                continue
            start = days(f"{when[2]} {when[1]} {when[4]}")[0]
            first, last = date.fromisoformat(start), int(when[3])
            end = first.replace(day=last) if last >= first.day else date(first.year + first.month // 12, first.month % 12 + 1, last)      # "Sep 30-1"
            if end < today:
                continue
            city, country = _town(f["place"])
            if not self.OWN.search(f["name"]) and country not in ("United Kingdom", "UK", "Ireland"):
                self.left_out.append((start, end.isoformat()))
                continue
            out.append({"title": re.sub(r"^AEPC genetics & basic science teaching course", "AEPC Genetics & Basic Science Teaching Course", f["name"]),
                        "booking_url": urljoin(self.LISTING_URL, link[1]), "start_date": start, "end_date": end.isoformat(), "city": city, "country": country, "venue": f["venue"]})
        for s in out:
            if s["start_date"][:4] not in s["title"]:
                s["title"] += f" ({s['start_date'][:4]})"
        return out + self.later_meetings(today, {s["start_date"] for s in out}) if rows else None

    def later_meetings(self, today: date, have: set) -> List[Dict[str, Any]]:
        """The annual meetings the calendar does not list yet: name, days and place stand under each other on a page of their
        own. One with a month only ("May 2029") waits for its days."""
        lines, out = page_lines(self.get(self.ANNUAL)), []
        if not any(ln.startswith("AEPC 20") for ln in lines):
            self.unread.append(f"annual meetings not read ({self.ANNUAL})")
        for name, when, where in zip(lines, lines[1:], lines[2:]):
            m = re.match(r"AEPC (20\d\d) - (\d+\w\w Annual Meeting of the Association for European Paediatric and Congenital Cardiology)$", name)
            start, end = days(when) if m else (None, None)
            if start and start[:4] == m[1] and start not in have and end >= today.isoformat() and in_reach(start, today):
                city, country = _town(where)
                out.append({"title": f"{m[2]} - AEPC {m[1]}", "booking_url": self.ANNUAL, "source_url": f"{self.ANNUAL}#{m[1]}", "start_date": start, "end_date": end,
                            "city": city, "country": country, "later": True})
        return out

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["organiser_name"], out["organiser_url"], out["_location_authoritative"] = self.ORGANISER, url, True
        if shell.get("later"):
            place(out, "", shell["city"], shell["country"])
            out["description"] = f"The {shell['start_date'][:4]} annual meeting of the {self.ORGANISER}, in {shell['city']}."
            return None
        name, _, rest = shell["venue"].partition(", ")
        place(out, name if name != shell["city"] else "", shell["city"], shell["country"])
        if rest:
            out["venue_address"] = rest
        lines, start = page_lines(html), date.fromisoformat(shell["start_date"])
        top = next((i for i, ln in enumerate(lines) if re.fullmatch(r"\w+ \d+-\d+, 20\d\d", ln)), 0)
        body = lines[top + 1:next((i for i, ln in enumerate(lines) if ln == "back to homepage"), len(lines))]
        out["description"] = about(body) or next((ln for ln in body if start.strftime("%B %Y") in ln and len(ln) > 60), "")
        if "Course" in shell["title"] or "course" in shell["title"]:
            out["event_type"] = "course"
        booked = next((a.split("?")[0] for _t, a in links(html, url) if "sjdhospitalbarcelona.org" in a and "/trainings/" in a), "")
        if booked:
            out["event_format"], out["organiser_url"] = "hybrid", booked
            return whole(self.hospital(page_lines(self.get(booked)), start), booked)
        form = next((a for t, a in links(html, url) if "registration form" in t.lower() and a.endswith(".pdf")), "")
        if form:
            until = re.search(r"[Ee]arly registration period extended until (\d+ \w+ 20\d\d)", " ".join(body))
            return whole(self.form_fees(page_lines(self.get(form)), start, until[1] if until else ""), form)
        return None

    @staticmethod
    def hospital(lines: List[str], start: date) -> List[Dict[str, Any]]:
        """The hospital's two options, each: its name, the full price, "Residents: 120 \u20ac" lines, then "Enroll" and its days."""
        out = []
        for i, ln in enumerate(lines):
            kind = re.match(r"(ON.?SITE|ONLINE)\s?[.-] ?AEPC", ln)
            end = next((j for j in range(i, min(i + 9, len(lines))) if lines[j] == "Enroll"), 0)
            if not kind or not end or not lines[end + 1].startswith("Dates ") or days(lines[end + 1][6:].split(" - ")[0].replace(start.strftime(" %y"), start.strftime(" %Y")))[0] != start.isoformat():
                continue
            where = "Online" if kind[1] == "ONLINE" else "In person"
            full = amount(lines[i + 1], "EUR")
            if full is None:
                return []
            out.append(tier(["Full rate", where], full, "EUR"))
            for row in lines[i + 2:end]:
                cut = re.fullmatch(r"(.+?) ?: (\d+ \u20ac)", row)
                if not cut:
                    return []
                out.append(tier([cut[1], where], amount(cut[2], "EUR"), "EUR"))
        return out

    @staticmethod
    def form_fees(lines: List[str], start: date, until: str) -> List[Dict[str, Any]]:
        """"Standard fee \u20ac 350 \u20ac 400" under "Early bird until ... Regular until ...". The page may have put off the early date."""
        head = next((m for ln in lines for m in [re.search(r"Early bird until (\d+ \w+ 20\d\d) Regular until (\d+ \w+ 20\d\d)", ln)] if m), None)
        last, out = day_in(until or head[1], start) if head else None, []
        for ln in lines:
            row = re.fullmatch(r"(.+?) (\u20ac \d+) (\u20ac \d+)", ln)
            if head and row and row[1][:1].isupper():               # a wrapped line repeats the end of a ticket's name
                out += [tier([row[1], "Early bird"], amount(row[2], "EUR"), "EUR", True, last.isoformat()), tier([row[1], "Regular"], amount(row[3], "EUR"), "EUR")]
        return out


# ---- EAPD --------------------------------------------------------------------------------------------------------------------
class EAPDExtractor(CongressReader):
    """The home page announces its two meetings in one line each: "The 15th EAPD Interim Seminar, April 8-10 2027 , Belgrade, Serbia"."""
    SOCIETY, SPECIALTY, ORGANISER = "EAPD", "Dentistry", "European Academy of Paediatric Dentistry"
    LISTING_URL = "https://www.eapd.eu/"
    SOURCE_TYPE = "listing"
    ABOUT_ON_PAGE = False
    LINE = re.compile(r"The (\d+\w\w) (EAPD (?:Interim Seminar|Congress)[\w ]*?) ?, (\w+) (\d+-\d+),? (20\d\d) ?,? (\w+), (\w+)")

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        site = re.search(rf"https://(?:www\.)?eapd\w*{str(event.get('start_date'))[:4]}\.\w+/", html)
        return see_also(html, site[0] + "abstract-submission-2/") if site and "eapd.eu" in url else html

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: Dict[str, Dict[str, Any]] = {}
        for text, url in links(html, self.LISTING_URL):
            row = self.LINE.fullmatch(text.strip())
            if row:
                start, end = days(f"{row[4]} {row[3]} {row[5]}")
                if start and end >= today.isoformat():
                    out.setdefault(f"{row[2]} {start}", {"title": f"{row[1]} {row[2]} {row[5]}", "booking_url": url, "start_date": start, "end_date": end, "city": row[6], "country": row[7]})
        return list(out.values()) or None

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["description"] = f"{shell['title']}, {shell['city']}, {shell['country']}: a meeting of the {self.ORGANISER}."
        year = shell["start_date"][:4]
        site = next((m[0] for _t, u in links(html, url) for m in [re.match(rf"https://(?:www\.)?eapd\w*{year}\.\w+/", u)] if m), "")
        if not site:
            return None
        lines = page_lines(self.get(site))                                       # the meeting's own site, behind a picture in the post
        first = date.fromisoformat(shell["start_date"])
        if not any(re.match(rf"{first.day} ?- ?\d+ {first:%B} {year}$", ln, re.I) for ln in lines):
            return None
        out["organiser_url"] = site + "register/"
        hall = next((ln for ln in lines if ln.endswith(f", {shell['city']}, {shell['country']}")), "")
        if hall:
            out["venue_name"] = hall.split(",")[0]
        page = self.get(out["organiser_url"])
        fees = next((t for t in map(lambda t: banded_grid(t, first, "EUR"), tables(page)) if t), [])
        # the price table still ends "early" on 3 January; the key dates and the booking form give the later day
        last = next((m for a, b in zip(lines, lines[1:]) if a.lower() == "early bird registration deadline" for m in [re.fullmatch(r"(\d+)/(\d+)/(20\d\d)", b)] if m), None)
        for t in fees:
            if last and t["tier_label"].endswith("Early"):
                t["early_bird_deadline"] = f"{last[3]}-{int(last[2]):02d}-{int(last[1]):02d}"
        return whole(fees, out["organiser_url"])


# ---- EAPC --------------------------------------------------------------------------------------------------------------------
class EAPCExtractor(CongressReader):
    """The palliative care society's congress pages. Tickets are sold on Glue Up, which checks for a human: linked, never read."""
    SOCIETY, SPECIALTY, ORGANISER = "EAPC", "Palliative Medicine", "European Association for Palliative Care"
    ROOT = "https://eapcnet.eu"
    LISTING_URL = ROOT + "/congress"
    SOURCE_TYPE = "listing"
    ABOUT_ON_PAGE = False
    KNOWN = re.compile(r"(?i)rover ticket")
    KNOWN_EVENTS = re.compile(r"(?i)webinar|archive|rescheduling|important announcement regarding")

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """The same table gives the days by which authors must register: those rows, a name and then its day, are no abstract dates."""
        if f"/congress/{str(event.get('start_date'))[:4]}" not in url:
            return ""
        lines, out = page_lines(html), []
        for i, ln in enumerate(lines):
            before = lines[i - 1] if i else ""
            if before.startswith("Abstract submission deadline (") and days(ln)[0]:                  # its remarks part the name from the day
                out.append(f"<p>Abstract submission deadline: {escape(ln)}</p>")
            elif not re.search(r"(?i)\bregister|presenter|presenting|congress in \w+, \d|^abstract submission deadline \(|can edit their submission", ln) and "authors to register" not in before:
                out.append(f"<p>{escape(ln)}</p>")
        # the address says whose page it is; its title ("Abstract Submission 2027 - EAPC") doesn't say it the way the reader asks
        return f"<title>{escape(str(event.get('conference_name') or ''))}</title>" + "\n".join(out) + abstract_links(html)

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        out: List[Dict[str, Any]] = []
        for year in (today.year, today.year + 1):
            own = f"{self.ROOT}/congress/{year}/"
            if own not in html and f"/congress/{year}-congress" not in html and year == today.year:
                continue
            said = re.search(rf"EAPC {year} Congress in (\w+), (\d+ ?[-\u2013] ?\d+ \w+ {year})", plain(self.get(own + f"abstract-submission-{year}/")))
            start, end = days(said[2]) if said else (None, None)
            if start and end >= today.isoformat():
                out.append({"title": f"EAPC World Congress {year}", "booking_url": own, "start_date": start, "end_date": end, "city": said[1], "country": "Scotland" if said[1] == "Glasgow" else "", "main": True})
            elif not said and own in html:                      # no link yet to the year after: nothing to read
                self.unread.append(f"EAPC congress {year}: its days were not read")
        for no, city, country, when in re.findall(r"The (\d+\w\w) World Congress will take place in (\w+), (\w+), (\d+-\d+ \w+ 20\d\d)", plain(html)):
            start, end = days(when)
            if start and start[:4] not in [s["start_date"][:4] for s in out]:
                out.append({"title": f"EAPC World Congress {start[:4]}", "booking_url": self.LISTING_URL, "source_url": f"{self.LISTING_URL}#{mark('eapc world congress', start)}",
                            "start_date": start, "end_date": end, "city": city, "country": country})
        return out or None

    def congress(self, shell: Dict[str, Any], html: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        year = shell["start_date"][:4]
        lines = page_lines(html)
        out["description"] = next((ln for ln in lines if ln.startswith("The EAPC World Congress is")), "").replace("palliative c are", "palliative care")
        hall = re.search(r"will take place in the (.+?), one of", plain(self.get(f"{self.ROOT}/congress/{year}-congress/venue-{year}/")))
        if hall:
            out["venue_name"] = hall[1]
        out["organiser_url"] = f"{self.ROOT}/congress/{year}/registration-{year}/"
        return None

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["description"] = f"{shell['title']}, {shell['city']}: the congress of the {self.ORGANISER}."
        return None


# ---- EASO --------------------------------------------------------------------------------------------------------------------
class EASOExtractor(CongressReader):
    """The congress has a site of its own. easo.org asks browsers to prove they are not a robot, so its webinars and courses are not read."""
    SOCIETY, SPECIALTY, ORGANISER = "EASO", "Diabetes & Endocrinology", "European Association for the Study of Obesity"
    LISTING_URL = "https://eco2027.org/"
    FORBIDDEN_HOSTS = ("easo.org",)
    TITLE = "European Congress on Obesity (ECO) {year}"
    KNOWN = re.compile(r"(?i)handling fee|taxi|exhibitor|cancel|refund|hotel")

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        return one_year(event, html)

    def when(self, html: str) -> Tuple[Optional[str], Optional[str], str, str]:
        m = next((m for ln in page_lines(html) for m in [re.search(r"European Congress on Obesity \| (\d+\W\d+ \w+ 20\d\d) - (\w[\w ]+), (\w[\w ]+)$", ln)] if m), None)
        return (*days(m[1]), m[2], m[3]) if m else (None, None, "", "")

    def congress(self, shell: Dict[str, Any], html: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        url, start = self.LISTING_URL, date.fromisoformat(shell["start_date"])
        out["description"] = f"{shell['title']}, {shell['city']}: the yearly congress of the {self.ORGANISER}."
        hall = page_lines(self.get(url + "?p=venue"))
        at = next((i + 1 for i, ln in enumerate(hall) if ln.upper() == "THE VENUE" and i + 3 < len(hall) and re.match(r"\d{5} ", hall[i + 3])), 0)
        if at:
            out["venue_name"], out["venue_address"] = hall[at], f"{hall[at + 1]}, {hall[at + 2]}"
        out["organiser_url"] = fees = url + "?p=registration"
        page = self.get(fees)
        table = next((t for t in tables(page) if f"ECO{start.year}" in plain(t).replace(" ", "")), "")
        got = rate_table(table, start, skip=re.compile(r"^Exhibitor$")) if "VAT is not applicable" in plain(page) else []
        return whole(got, fees)


# ---- ESVS --------------------------------------------------------------------------------------------------------------------
class ESVSExtractor(SocietyReader):
    """The workshops page shows the society's own courses as picture cards; partner meetings come lower down, in another shape.
    A course page gives day, format, hall and, in one sentence, both prices. The annual meeting is listed by the Vascular Society."""
    SOCIETY, SPECIALTY, ORGANISER = "ESVS", "Vascular Surgery", "European Society for Vascular Surgery"
    LISTING_URL = "https://esvs.org/events-esvs/"
    CURRENCY = "EUR"
    KNOWN = re.compile(r"(?i)cancel|refund|hotel|/night|euro|sold out|get tickets")
    KNOWN_EVENTS = re.compile(r"(?i)aortic summit|find your algorithm|EWMA|VEITH|annual meeting|ultrasound course|clinical practice guidelines|Lisbon|SAVA|Luxexpo")

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        cards, out = re.findall(r'(?s)<a\b[^>]*esvs-event-card[^>]*>.*?</a>', html), []
        for card in cards:
            url = re.search(r'href="([^"]+)"', card)
            name = re.search(r'(?s)esvs-event-card__title">(.*?)</div>', card)
            lines = page_lines(self.get(url[1])) if url and name else []
            at = after(lines, "Date")
            start, end = days(lines[at]) if at else (None, None)
            if not start:
                self.unread.append(f"{plain(name[1]) if name else card[:80]}: its day was not read")
                continue
            if end < today.isoformat():
                continue
            if "Tickets are no longer available" in lines:
                self.left_out.append((start, end))
                continue
            title = re.sub(r"^[A-Z][A-Z\d]\d+ (?:\u2013 )?|!", "", plain(name[1])).replace(" \u2013 20", " 20").strip()
            out.append({"title": title if start[:4] in title else f"{title} ({start[:4]})", "booking_url": url[1], "start_date": start, "end_date": end})
        rows = page_lines(html)                                  # lower down, partners' meetings: "8 January 2027", "- 9 January 2027", ..., name
        have = {s["start_date"] for s in out} | {a for a, _b in self.left_out}
        for i, ln in enumerate(rows):
            start = days(ln)[0] if re.fullmatch(r"\d+ \w+ 20\d\d", ln) else None
            if start and start >= today.isoformat() and start not in have:
                last = days(rows[i + 1][2:])[0] if rows[i + 1].startswith("- ") else None
                if any(self.KNOWN_EVENTS.search(x) for x in rows[i:i + 8]):
                    self.left_out.append((start, last or start))
        return out if cards else None

    def read(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        lines = page_lines(html)
        out["organiser_name"], out["organiser_url"], out["_location_authoritative"] = self.ORGANISER, url, True
        place(out)
        at, foot = after(lines, "Level"), next((i for i, ln in enumerate(lines) if ln == "Tickets" or ln.startswith("Sign up for the ESVS")), len(lines))
        body = lines[at:foot]
        aim = next((m[1] for ln in body for m in [re.match(r"(?:Programme description|Objectives?|Course description): (.+)", ln)] if m), "")
        out["description"] = aim or next((ln for ln in body if len(ln) > 60 and not re.search(r"\bMD\b|\bPhD\b|^In collaboration with|guided by|tutors", ln)), "")
        if "Journal Club" in shell["title"]:
            out["event_format"], out["event_type"] = "online", "workshop"
            return None
        out["event_type"] = "course"
        hall = next((re.sub(r"^Venue[^:]*?: ", "", ln.replace(" :", ":")) for ln in body if ln.startswith("Venue")), "")
        self.hall(hall, " ".join(body[:4]), out)
        both = re.search(r"\u20ac ?([\d,.]+) for ESVS members and \u20ac ?([\d,.]+) for non-members", " ".join(body))
        if not both:
            return None
        member, other = (float(re.sub(r"[,.](?=\d{3})", "", p).rstrip(",.")) for p in both.groups())
        return whole([tier(["ESVS member"], member, "EUR"), tier(["Non-member"], other, "EUR")], url)

    @staticmethod
    def hall(text: str, first: str, out: Dict[str, Any]) -> None:
        for city, country in (("Copenhagen", "Denmark"), ("Zagreb", "Croatia"), ("Warsaw", "Poland"), ("Groningen", "Netherlands"), ("Brescia", "Italy")):
            if city in text or f"{city}, {country}" in first:
                out["city"], out["region"] = city, country
                break
        name = re.match(r"(?:The )?(Copenhagen Academy for Medical Education and Simulation|DoubleTree by Hilton(?: Brescia)?|DoktorA Medical Centre|University Medical Centre Groningen \(UMCG\) Skills Centre)", text)
        if name:
            out["venue_name"] = name[1]
        street = re.search(r"(Ryesgade 53B|39 Mokra Str\., 03-562 Warsaw|UI grada Vucovara, 269A, 10000 Zagreb|Hanzeplein 1, 9700RB, Groningen)", text)
        if street:
            out["venue_address"] = street[1].replace("UI grada", "Ul. grada")


# ---- ESH ---------------------------------------------------------------------------------------------------------------------
class ESHExtractor(CongressReader):
    """The society's page names this year's meeting and the next ones; the meeting has its own site, where only the fees of the
    current booking period are up. That page also still carries last year's list under another VAT rate."""
    SOCIETY, SPECIALTY, ORGANISER = "ESH", "Cardiology", "European Society of Hypertension"
    LISTING_URL = "https://www.eshonline.org/meetingsevents/annual-meeting/"
    SOURCE_TYPE = "listing"
    CONGRESS = "https://eshannualmeetings.eu/"
    ABOUT_ON_PAGE = False
    KNOWN = re.compile(r"(?i)abstract submission opens")
    KNOWN_EVENTS = re.compile(r"(?i)satellite|summer school|related|2030|world hypertension congress")
    NEXT = re.compile(r"(20\d\d) \u2013 (Joint ISH-ESH Meeting \u2013 )?(\w+) (\d+) ?\u2013 ?(\d+), (20\d\d) (\w+) \(([\w ]+)\)")

    @staticmethod
    def abstract_page(event: Dict[str, Any], url: str, html: str) -> str:
        """The page also gives the closing day for sponsored sessions and for the meetings after this one."""
        if "eshannualmeetings.eu" in url:                                        # its own list of dates mixes both calls in one line
            return see_also(f"<h1>{event.get('conference_name')}</h1>", "https://www.eshonline.org/meetingsevents/annual-meeting/")
        lines = page_lines(html)
        at = after(lines, "KEY DATES")
        if not at or str(event.get("start_date"))[:4] not in lines[at - 2]:
            return ""
        return f"<h1>{event.get('conference_name')}</h1>" + "".join(f"<p>{ln.replace('Late Breaker', 'Late-breaking abstract')}</p>" for ln in lines[at:at + 6] if "sponsored" not in ln)

    def list_events(self, html: str, today: date) -> Optional[List[Dict[str, Any]]]:
        lines, out = page_lines(html), []
        for ln in lines:
            m = self.NEXT.fullmatch(ln)
            if not m:
                continue
            start, end = days(f"{m[4]}-{m[5]} {m[3]} {m[6]}")
            if not start or end < today.isoformat() or not in_reach(start, today):
                continue
            now = f"{m[3]} {m[4]} \u2013 {m[5]}, {m[6]} \u2013 {m[7]}" in " ".join(lines)
            out.append({"title": f"Joint ISH-ESH Meeting {m[6]}" if m[2] else f"ESH Annual Meeting {m[6]}", "booking_url": self.CONGRESS if now else self.LISTING_URL,
                        "source_url": f"{self.CONGRESS if now else self.LISTING_URL}#{m[6]}", "start_date": start, "end_date": end, "city": m[7],
                        "country": "Scotland" if m[7] == "Glasgow" else m[8], "main": now})
        return out or None

    def congress(self, shell: Dict[str, Any], html: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        year, start = shell["start_date"][:4], date.fromisoformat(shell["start_date"])
        lines = page_lines(html)
        out["description"] = next((ln for ln in lines if ln.startswith("We are delighted to invite you") and year in ln), "") or next((ln for ln in lines if ln.startswith("Join us in") and year in ln), "")
        out["organiser_url"] = fees = self.CONGRESS + "registration/"
        page = page_lines(self.get(fees))
        at = next((i for i, ln in enumerate(page) if ln.startswith("REGISTRATION FEES - Until") and year in ln), 0)
        end = next((i for i, ln in enumerate(page) if i > at and ln == "REGISTER HERE"), 0)
        vat = re.search(r"Local VAT ([\d,.]+)% INCLUDED", page[at + 1]) if at else None
        if not vat or not end:
            return None
        last = day_in(page[at], start)
        rows = [re.sub(r"^[A-Z]{3,}.*", lambda m: m[0] if amount(m[0], "EUR") is not None else re.sub(r"\bEsh\b", "ESH", m[0].capitalize()), ln) for ln in page[at + 2:end]]
        got = rate_lines(["Early"] + rows, {"Early": (f"Until {last.strftime('%-d %B %Y')}", True, last.isoformat())})
        got = renamed(got, {"Younger than 35": "Participant younger than 35", "Low- and middle-income countries": "Participant from low- and middle-income countries"})
        return whole([dict(t, tier_label=t["tier_label"] + f" \u00b7 incl. {vat[1].replace(',', '.')}% VAT") for t in got], fees)

    def other(self, shell: Dict[str, Any], html: str, url: str, out: Dict[str, Any]) -> Optional[FeeRead]:
        out["description"] = f"{shell['title']}, {shell['city']}: a meeting of the {self.ORGANISER}."
        return None
