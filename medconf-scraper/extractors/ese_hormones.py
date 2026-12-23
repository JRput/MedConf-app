"""European Society of Endocrinology (ese-hormones.org): Umbraco site, "Events & Key Dates" listing rendered by a Vue app from a JSON API.

The listing page `/education-and-training/events-key-dates/` shows 9 cards a page; the cards come from
`POST /umbraco/api/searchapi/search` with `{"filters":[],"pageNumber":N,"filterConfigurationId":"9081","rootNodeIds":[8010],
"resultsPerPage":50,"orderByDescending":false}` and answer `{TotalItemCount, Results[], TotalPages}`; one result is
`{Name, Url, Description, TagGroupContentType[], TagGroupFocusArea[], EventStartDate{Day,Month,Year}, EventEndDate, Location}` and the
default (no filter) result is the upcoming events only. The API is called from inside the loaded listing page (same origin, same
cookies as a visitor's browser), so no challenge is replayed. If it fails, no shell is returned (never a DOM guess).

Relevance: patient forums, awareness days and key-date/deadline entries are for patients or administration and are dropped (logged);
clinician courses, congresses, webinars and external (endorsed) meetings stay. Detail `/<slug>/`: an intro, optional fee grid
(`pricing_tables`), a REGISTER link to the registrar and a "Website" link for external events.

Three of its fee and abstract pages are not on the event page (22 Dec 2026): ESE's own congress (ECE) has a small site of
its own on ese-hormones.org with "Registration", "Abstracts and Posters" and "Venue and Travel" pages; endorsed meetings are only
announced and link the organiser's site ("event website", "Find out more"), whose registration page carries the fees. Both are
followed with extractors/event_site.py, one hop from ESE's own link, and only for prices, abstracts and venue the ESE page lacks.
"""
import html as html_lib
import json
import re
from datetime import date
from typing import Any, Callable, Dict, List, Optional

import location
import money
import robots_gate
from logger import logger

from . import event_site
from .abstract_classifier import classify_submission
from .base import BaseExtractor
from .http_fetch import fetch_html
from .pricing_tables import parse_pricing_tables
from .specialty_classifier import classify_specialty
from .tribe_events import html_to_lines
from .description_text import cut_at_sentence

ROOT = "https://www.ese-hormones.org"
LISTING_URL = ROOT + "/education-and-training/events-key-dates/"
API_PATH = "/umbraco/api/searchapi/search"
SOCIETY = "ESE"
DEFAULT_SPECIALTY = "Diabetes & Endocrinology"
PAGE_SIZE = 50
MAX_PAGES = 6

_JS_SEARCH = """async ([n, size]) => {
  const r = await fetch('%s', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({filters: [], pageNumber: n, filterConfigurationId: '9081', rootNodeIds: [8010],
                          resultsPerPage: size, orderByDescending: false})});
  return await r.text();
}""" % API_PATH

_DROP_TYPES = {"patient forums", "awareness days", "deadlines", "key dates"}
_ONLINE_RE = re.compile(r"(?i)\b(online|virtual|webinar)\b")
_HYBRID_RE = re.compile(r"(?i)\bhybrid\b|in[- ]person\b[^.]{0,40}\band (?:also )?online|in[- ]person or online|online and in[- ]person")
_CTA_RE = re.compile(r"(?i)regist|website|more information|event website|book|find out more")
# the organiser's own site (never a sign-in or booking form)
_SITE_TEXT_RE = re.compile(r"(?i)\bwebsite\b|\bfind out more\b|\bmore information\b")
_FORM_URL_RE = re.compile(r"(?i)login|signin|civicrm|m-anage|deskonline|register\?|/ssp/")
_ECE_SITE_RE = re.compile(r"(?i)^/education-and-training/european-congress-of-endocrinology/ece-(20\d\d)/$")
# "Early Bird deadline: 25 May 2027" / "Deadline for applications" is no abstract deadline
_OTHER_DEADLINE_RE = re.compile(r"(?i)\bearly[ -]?bird\b|\bregistration (?:deadline|will|closes)\b|\bapplications?\b")
_CALL_OPENS_RE = re.compile(r"(?i)\b((?:abstract|poster|case)[^.]{0,40}\bsubmissions?) will open in ([A-Z][a-z]+ 20\d\d)\b")
_COURSE_RE = re.compile(r"(?i)\bthis (?:[a-z]+-day |online |live )?course\b")
_VENUE_AT_RE = re.compile(r"\bwill take place (?:in [A-Z][^.]{0,40} )?at (?:the )?([A-Z][^.,(]{3,70}?)\s*(?:[.,(]|$)")
_FEE_LINE_RE = re.compile(r"^([A-Z][^:\u20ac]{3,80}?)\*?:\s*\u20ac\s?(\d[\d,]*(?:\.\d{2})?)$")


def _api_date(o: Any) -> Optional[str]:
    try:
        return date(int(o["Year"]), int(o["Month"]), int(o["Day"])).isoformat()
    except (KeyError, TypeError, ValueError):
        return None


def parse_results(payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    """API payload -> [{title, url, start_date, end_date, location, types, description}]. Pure."""
    out = []
    for r in (payload or {}).get("Results") or []:
        start = _api_date(r.get("EventStartDate"))
        if not r.get("Name") or not r.get("Url") or not start:
            continue
        end = _api_date(r.get("EventEndDate"))
        out.append({"title": html_lib.unescape(r["Name"]).strip(), "url": ROOT + r["Url"], "start_date": start,
                    "end_date": end if end and end != start else None, "location": (r.get("Location") or "").strip() or None,
                    "types": [t.get("name", "") for t in (r.get("TagGroupContentType") or [])],
                    "description": (r.get("Description") or "").strip() or None})
    return out


def is_relevant(types: List[str]) -> bool:
    return not any(t.strip().lower() in _DROP_TYPES for t in types or [])


def split_location(raw: Optional[str]) -> Dict[str, Any]:
    """'Annecy, France' / 'ALFÂNDEGA DO PORTO, Porto, Portugal' / 'Online' -> venue/city/region/format. Pure."""
    parts = [p.strip() for p in (raw or "").split(",") if p.strip()]
    if not parts:
        return {}
    if len(parts) == 1:
        return {"event_format": "online"} if _ONLINE_RE.search(parts[0]) else {"event_format": "in_person", "city": parts[0][:80]}
    out: Dict[str, Any] = {"event_format": "in_person", "region": parts[-1][:80], "city": parts[-2][:80]}
    if len(parts) > 2:
        out["venue_name"] = ", ".join(parts[:-2])[:200]
    return out


_MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"])}
_EARLY_DEADLINE_RE = re.compile(
    r"(?i)early[ -]?bird\s+deadline\s*:?\s*(?:(?:mon|tues?|wednes|thurs?|fri|satur|sun)day\s+)?(\d{1,2})\s+(%s)\s+(20\d\d)" % "|".join(_MONTHS))


def _cell_lines(cell_html: str) -> List[str]:
    return [re.sub(r"[\u200b\xa0\s]+", " ", l).strip() for l in html_to_lines(cell_html)]


def parse_fee_grid(html: str, page_text: str = "") -> List[Dict[str, Any]]:
    """The ESE two-header-row fee grid: row 1 = categories ('ESE member', 'Non-member'), row 2 = timeframes ('Before / After Early Bird
    deadline'), then one row per attendance mode ('In-person ...', 'Online') with one price per column. -> one tier per price, label
    `Mode · Category · Timeframe`, early-bird columns flagged with the page's 'Early Bird deadline: <date>'. Pure; [] when no grid."""
    tiers: List[Dict[str, Any]] = []
    dm = _EARLY_DEADLINE_RE.search(page_text or "")
    deadline = None
    if dm:
        try:
            deadline = date(int(dm.group(3)), _MONTHS[dm.group(2).lower()], int(dm.group(1))).isoformat()
        except ValueError:
            deadline = None
    for tm in re.finditer(r"(?is)<table\b.*?</table>", html or ""):
        rows = [[_cell_lines(c) for c in re.findall(r"(?is)<t[dh]\b[^>]*>(.*?)</t[dh]>", tr)]
                for tr in re.findall(r"(?is)<tr\b[^>]*>(.*?)</tr>", tm.group(0))]
        rows = [r for r in rows if r]
        first = next((i for i, r in enumerate(rows) if sum(1 for c in r[1:] if money.parse_amount(" ".join(c))) >= 2), None)
        if first is None or first == 0 or first > 2:
            continue
        n = len(rows[first]) - 1
        heads = [[" ".join(c) for c in r][-n:] for r in rows[:first] if len(r) >= n]
        if not heads or any(len(h) != n for h in heads):
            continue
        for r in rows[first:]:
            if len(r) != n + 1 or not r[0]:
                continue
            mode = r[0][0]
            for j in range(n):
                m = money.parse_amount(" ".join(r[1 + j]))
                if m is None or not m.currency or m.high is not None or m.amount <= 0:
                    continue
                parts = []
                for h in heads:
                    if h[j] and h[j] not in parts:
                        parts.append(h[j])
                early = any(re.match(r"(?i)before early", p) for p in parts)
                tiers.append({"tier_label": " · ".join([mode] + parts)[:200], "price_gbp": m.amount, "currency": m.currency,
                              "is_early_bird": early, "early_bird_deadline": deadline if early else None})
    return tiers


def fee_lines(lines: List[str]) -> List[Dict[str, Any]]:
    """Fees printed as "ESE Member: €145" lines, under "Early Bird Deadline (until Monday 4 January 2027 …)" and "After Early Bird
    Deadline (…)" headings when the price changes. [] when two lines give one ticket two prices. Pure."""
    tiers: List[Dict[str, Any]] = []
    when, deadline = "", None
    for ln in lines:
        h = re.match(r"(?i)(after |before )?early bird deadline\s*\((.{6,60})\)$", ln)
        if h:
            late = (h.group(1) or "").lower() == "after "
            d = None if late else event_site.one_date(re.sub(r"(?i)\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b|\d\d:\d\d.*$", " ", h.group(2)))
            when, deadline = ("After early bird", None) if late else ("Early bird", d.isoformat() if d else None)
            continue
        m = _FEE_LINE_RE.match(ln)
        if not m or re.search(r"(?i)accommodation|service|dinner|grant", m.group(1)):
            continue
        who = re.sub(r"(?i)^(school \+ symposium|symposium) registration fee ", lambda k: k.group(1)[:1].upper() + k.group(1)[1:] + " \u00b7 ", m.group(1)).strip()
        tiers.append(event_site.tier([who, when], float(m.group(2).replace(",", "")), "EUR", when == "Early bird", deadline))
    prices: Dict[str, float] = {}
    if any(prices.setdefault(t["tier_label"].lower(), t["price_gbp"]) != t["price_gbp"] for t in tiers):
        return []
    return tiers


def banner_place(line: str) -> Dict[str, Any]:
    """'… (KSBMR 2027) May 27–29, 2027 | Grand Walkerhill Seoul, Korea' -> venue and city, when the listing gives no place."""
    m = re.search(r"20\d\d\s*\|\s*([A-Z][^|,]{3,60}?) ([A-Z][a-z]+), ([A-Z][A-Za-z ]{3,30})$", line or "")
    if not m or not location.is_known_place(m.group(2)):
        return {}
    country = {"Korea": "South Korea"}.get(m.group(3), m.group(3))
    return {"event_format": "in_person", "venue_name": f"{m.group(1)} {m.group(2)}", "city": m.group(2), "region": country}


def abstract_fields(lines: List[str], start_iso: Optional[str]) -> Dict[str, Any]:
    """Abstract status from the event page's own text lines (one line per cell keeps 'Abstract Submission Deadline' next to its date).
    Open only with a future deadline or explicit open wording; a programme with no date gives a note. Pure."""
    try:
        start = date.fromisoformat(start_iso) if start_iso else None
    except ValueError:
        start = None
    for ln in lines:
        m = _CALL_OPENS_RE.search(ln)
        if m:
            return {"abstract_open": False, "abstract_deadline_note": f"{m.group(1)}s open in {m.group(2)}".replace("ss open", "s open")}
    for i, ln in enumerate(lines[:-1]):
        m = re.match(r"Deadline: (?:[A-Z][a-z]+day )?(\d{1,2} [A-Z][a-z]+ 20\d\d)\b", lines[i + 1])
        d = event_site.one_date(m.group(1)) if m and re.match(r"(?i)submit your (?:abstract|case study|case)\b", ln) else None
        if d:
            return {"abstract_open": d >= date.today(), "abstract_deadline": d.isoformat()}
    lines = [l for l in lines if not _OTHER_DEADLINE_RE.search(l) or re.search(r"(?i)abstract submissions?\b.{0,20}\b(?:deadline|open)", l)]
    is_open, deadline, note = classify_submission("\n".join(lines), date.today(), start)
    out: Dict[str, Any] = {}
    if deadline:
        out["abstract_open"], out["abstract_deadline"] = is_open, deadline.isoformat()
    elif note:
        out["abstract_open"], out["abstract_deadline_note"] = is_open, note
    return out


class EseHormonesExtractor(BaseExtractor):

    SOURCE_TYPE = "api_feed"
    OWN_ABSTRACT_VERDICT = True

    def _search(self, page, n: int) -> Optional[Dict[str, Any]]:
        try:
            txt = page.evaluate(_JS_SEARCH, [n, PAGE_SIZE])
            return json.loads(txt)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"ESE: search API page {n} failed: {e}")
            return None

    def list_shells_override(self) -> Optional[List[Dict[str, Any]]]:
        b = getattr(self, "browser", None)
        if b is None or not robots_gate.allowed(ROOT + API_PATH):
            logger.warning("ESE: no browser or API disallowed; no shells")
            return []
        try:
            b.navigate(LISTING_URL)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"ESE: listing navigation failed: {e}")
            return []
        today = date.today().isoformat()
        rows: List[Dict[str, Any]] = []
        api_ok = False
        total_items = None
        for n in range(1, MAX_PAGES + 1):
            payload = self._search(b.page, n)
            if payload is None:
                break
            api_ok = True
            total_items = payload.get("TotalItemCount", total_items)
            got = parse_results(payload)
            rows.extend(got)
            if n >= int(payload.get("TotalPages") or 1) or not payload.get("Results"):
                break
        shells: List[Dict[str, Any]] = []
        seen = set()
        for r in rows:
            if r["url"] in seen:
                continue
            seen.add(r["url"])
            if r["start_date"] < today:
                logger.info(f"ESE: dropped {r['title']!r} (start {r['start_date']})")
                continue
            if not is_relevant(r["types"]):
                logger.info(f"ESE: dropped {r['title']!r} (not clinician CPD: {r['types']})")
                continue
            shells.append({"title": r["title"], "booking_url": r["url"], "start_date": r["start_date"], "end_date": r["end_date"],
                           "venue_raw": r["location"], "description": r["description"], "_types": r["types"]})
        logger.info(f"ESE: {len(shells)} kept of {len(rows)} listed (API total {total_items})")
        if api_ok and total_items == 0:
            self.verified_empty = "ESE events API answered with zero upcoming events"
        return shells

    def extract_detail(self, page, shell: Dict[str, Any], llm_call: Callable[[str], Optional[str]]) -> Dict[str, Any]:
        url = shell.get("booking_url") or ""
        html = ""
        try:
            html = page.content() if page is not None else ""
        except Exception:
            html = ""
        if "<h1" not in html:
            html = fetch_html(url, browser=getattr(self, "browser", None), loaded_page=page) or html
        title = shell.get("title") or ""
        out: Dict[str, Any] = {"society": SOCIETY}
        out.update(split_location(shell.get("venue_raw")))

        m = re.search(r'(?is)(?:<h1[^>]*>|<span class=["\']text-6xl[^"\']*["\']>)(.*?)</(?:h1|span)>(.*?)(?:>\s*Published\b|<footer)', html)
        body = m.group(2) if m else ""
        lines = [l for l in html_to_lines(re.sub(r"\s*\n\s*", " ", body))]
        body_text = " ".join(lines)
        if _HYBRID_RE.search(body_text) and out.get("event_format") == "in_person":
            out["event_format"] = "hybrid"

        desc = shell.get("description") if len(shell.get("description") or "") >= 60 else None
        desc = desc or next((l for l in lines if len(l) >= 60 and re.match(r"[A-Za-z\"'(0-9]", l)
                             and not re.match(r"(?i)^(save the date|registration|warning|early bird)", l)), None)
        if desc:
            if len(desc) > 400:
                cut = desc[:400]
                idx = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
                desc = cut[:idx + 1] if idx >= 150 else cut_at_sentence(desc, 400)
            out["description"] = desc

        event_site.own_verdict(self, event_site.FeeRead([], event_site.NONE))
        tiers = parse_fee_grid(body, body_text) if body else []
        said = [] if tiers else fee_lines(lines)
        if tiers:
            out["pricing_tiers"] = tiers
        elif said:
            self.PRICING_READER_ONLY = True
            event_site.set_tiers(out, said, url, "own_page")
        elif body:
            tiers = parse_pricing_tables(body, default_currency="")
            free = None if tiers else event_site.free_line(lines)
            if tiers:
                out["pricing_tiers"] = tiers
            elif free:
                self.PRICING_READER_ONLY = True
                event_site.set_tiers(out, [event_site.tier(["Registration", "Free"], 0, "EUR")], url, "own_page")
                event_site.give_evidence(out, url, "own_page", free + ".")

        org = None
        for am in re.finditer(r"""(?is)<a\b[^>]*href=["'](https?://[^"']+)["'][^>]*>(.*?)</a>""", body):
            href, txt = html_lib.unescape(am.group(1)), re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", am.group(2))).strip()
            if _CTA_RE.search(txt) and not href.startswith(ROOT) and "mailto:" not in href:
                org = href
                break
        if org:
            out["organiser_url"] = org

        if re.search(r"(?i)\bEACCME\b", body_text):
            out["cpd_accredited"] = True
        out.update(abstract_fields(lines, shell.get("start_date")))
        opens = next((l for l in lines if _CALL_OPENS_RE.search(l)), None)
        if opens and out.get("abstract_open") is False:
            event_site.give_evidence(out, url, "own_page", opens)
        if out.get("abstract_deadline"):
            said = next((i for i, l in enumerate(lines) if re.match(r"(?i)submit your (?:abstract|case)", l)), None)
            if said is not None:
                event_site.give_evidence(out, url, "own_page", "Abstract submission. " + " ".join(lines[said:said + 2]))
        specialty = classify_specialty(title)
        out["specialty"] = specialty if specialty and specialty not in ("Research", "Medical Education") else DEFAULT_SPECIALTY

        if re.search(r"(?i)\bschool\b", title) or (_COURSE_RE.search(" ".join(lines[:4]))
                                                    and not re.search(r"(?i)\b(?:congress|meeting|symposium|conference|forum)\b", title)):
            out["event_type"] = "course"
            out["_evidence"] = ["event_type"]
        if not out.get("city") and not out.get("event_format"):
            out.update(next((p for p in (banner_place(l) for l in lines[:4]) if p), {}))
        self._own_venue(out, lines, url)
        self._own_venue(out, event_site.page_lines(html), url)     # a venue section below the page's first news card
        self._follow(out, body, url, shell)
        return out

    # ---- pages one hop from ESE's own link ---------------------------------
    def _own_venue(self, out: Dict[str, Any], lines: List[str], url: str, identity: str = "own_page") -> None:
        """'ESE Summer School 2027 will take place at Tyrolean Education Institute Grillhof (…)' in the Venue section."""
        if out.get("venue_name"):
            return
        for i, ln in enumerate(lines):
            if ln not in ("Venue", "Venue and travel", "Venue and Travel"):
                continue
            named = re.compile(rf"^([^,]{{4,70}}), {re.escape(out.get('city') or '-')}, {re.escape(out.get('region') or '-')}$")
            m = next((m for x in lines[i + 1:i + 4] for m in (_VENUE_AT_RE.search(x), named.match(x)) if m), None)
            if m:
                out["venue_name"] = m.group(1).strip()
                event_site.give_evidence(out, url, identity, "Venue: " + ", ".join(
                    x for x in (out["venue_name"], out.get("city"), out.get("region")) if x))
                return

    def _follow(self, out: Dict[str, Any], body: str, url: str, shell: Dict[str, Any]) -> None:
        start = date.fromisoformat(shell["start_date"]) if shell.get("start_date") else None
        if start is None:
            return
        for m in re.finditer(r"""(?is)<a\b[^>]*href=["']([^"'#]+)["'][^>]*>(.*?)</a>""", body):
            href = html_lib.unescape(m.group(1)).strip()
            ece = _ECE_SITE_RE.match(href.replace(ROOT, ""))
            if ece and int(ece.group(1)) == start.year:
                self._ece_site(out, ROOT + href.replace(ROOT, ""), start)
                return
            if (href.startswith("http") and not href.startswith(ROOT) and _SITE_TEXT_RE.search(event_site.plain(m.group(2)))
                    and not _FORM_URL_RE.search(href)):
                if not out.get("pricing_tiers"):
                    self._organiser_fees(out, href, start)
                return

    def _get(self, url: str) -> Optional[str]:
        return event_site.get(url, getattr(self, "browser", None))

    def _ece_site(self, out: Dict[str, Any], site: str, start: date) -> None:
        """ECE's own pages, at fixed addresses under the congress page the event page links."""
        out["organiser_url"] = site
        reg = self._get(site + "registration/")
        read = event_site.fee_tables(reg or "", start)
        event_site.own_verdict(self, read)
        if read.tiers:
            event_site.set_tiers(out, read.tiers, site + "registration/", "strong")
            if any("ece@home" in t["tier_label"].lower() for t in read.tiers) and any("in-person" in t["tier_label"].lower() for t in read.tiers):
                out["event_format"] = "hybrid"
                out["_evidence"] = sorted(set(out.get("_evidence") or []) | {"event_format"})
        lines = event_site.page_lines(self._get(site + "abstracts-and-posters/") or "")
        for ln in lines:
            m = re.match(r"(?i)abstract submission deadline\s*[-\u2013:]\s*(?:[a-z]+day )?(\d{1,2} [A-Z][a-z]+ 20\d\d)\b", ln)
            d = event_site.one_date(m.group(1)) if m else None
            if d and d < start:
                out.update(abstract_open=d >= date.today(), abstract_deadline=d.isoformat())
                out.pop("abstract_deadline_note", None)
                event_site.give_evidence(out, site + "abstracts-and-posters/", "strong", ln)
                break
        self._own_venue(out, event_site.page_lines(self._get(site + "general-information/venue-and-travel/") or ""),
                        site + "general-information/venue-and-travel/", "strong")

    def _organiser_fees(self, out: Dict[str, Any], site: str, start: date) -> None:
        """The fees on the organiser's site: on the linked page itself, else on its registration page. The page must name the year."""
        home = self._get(site)
        if not home:
            return
        pages = [(site, home)]
        read = event_site.read_pages(pages, start) if str(start.year) in " ".join(event_site.page_lines(home)) else None
        if read is None or not read.tiers:
            links = event_site.registration_links(home, site)
            for n in range(event_site.MAX_PAGES):
                if n >= len(links):
                    break
                page = self._get(links[n])
                read = event_site.read_pages([(links[n], page)], start) if page else read
                if read and read.state != event_site.NONE:
                    break
                # a "How to register" page may only ask who you are (KSBMR: "International" -> the fee table): its links go next
                more = [u for u in event_site.registration_links(page or "", links[n]) if u not in links and u.rstrip("/") != site.rstrip("/")]
                links[n + 1:n + 1] = more
        if read:
            event_site.own_verdict(self, read)
        if read and read.tiers:
            event_site.set_tiers(out, read.tiers, read.url, "strong")
