"""American Diabetes Association (ADA) professional meetings, source 168.

professional.diabetes.org/meetings is a small Drupal 10 page (server-rendered, no bot protection) that presents the ADA's three
annual professional meetings as colour blocks: an <h2> title plus one paragraph that carries the dates and, for most, the city
("taking place from February 5-7, 2027, in Houston, Texas"). There is no event list markup, so the listing is read with a
deterministic walk over the <h2> blocks; a block without a parsable upcoming date (ADA Meeting News, Institute of Learning, a
resources tile) is not an event and is skipped with a log line.

Rows (all `conference`, USD, specialty "Diabetes & Endocrinology"):
- Scientific Sessions: own page /scientific-sessions (dates, venue "Walter E. Washington Convention Center", abstract deadline),
  fee grid on its own sub-page /scientific-sessions/registration-information (two <table class="ada-table"> grids: in-person and
  on-demand-only, columns Early bird / Advance / Final with a date row), late-breaking window on /scientific-sessions/abstracts.
- Diabetes Technology Meeting: own page /meetings/diabetes-technology-meeting (save-the-date only: dates, no venue, no fees yet).
- Clinical Update Conference: no own page on this host; the only link is the registration app corereg.cmrus.com/adacuc2027/
  (Blazor SPA, sign-in required before any fee is shown, so fees stay absent: never log in). The row's source_url is the listing
  anchor `meetings#clinical-update-conference` (a #fragment marks it a shared page, so discovery does not run on it), its booking_url is
  the registration link, and its facts come from the listing paragraph.

ADA's terms are copyright-only (no automation clause): only facts are stored (names, dates, venue, fees, links); descriptions are
built from those facts, never copied prose. Public community events (Tour de Cure, Step Out, diabetes.org) are not on this
listing; any such link found is logged and ignored. robots.txt (Drupal default) allows these paths; filter query strings and /search
are never fetched, and every sub-page goes through robots_gate.allowed().
"""
import html as html_lib
import re
from datetime import date
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

import robots_gate
from logger import logger

from .base import BaseExtractor
from .http_fetch import fetch_html
from .tribe_events import html_to_lines

HOST = "professional.diabetes.org"
ROOT = "https://" + HOST
LISTING_URL = ROOT + "/meetings"
SOCIETY = "ADA"
SPECIALTY = "Diabetes & Endocrinology"
COUNTRY = "United States"

_MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"])}
_MON = "|".join(_MONTHS)
_DASH = r"\s*[-–—]\s*"
_COMMUNITY_RE = re.compile(r"(?i)tour[- ]?de[- ]?cure|step[- ]?out|\bdiabetes\.org/(?:community|get-involved|events)")
_H2_RE = re.compile(r"(?is)<h2\b[^>]*>(.*?)</h2>")
_HREF_RE = re.compile(r'(?is)<a\b[^>]*?href="([^"#][^"]*|#[^"]*)"')


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("\xa0", " ").replace("\u200b", " ")).strip()


def _iso(y: int, m: int, d: int) -> Optional[str]:
    try:
        return date(y, m, d).isoformat()
    except ValueError:
        return None


def parse_date_span(text: str) -> Tuple[Optional[str], Optional[str]]:
    """First 'Month D-D, YYYY' / 'Month D - Month D, YYYY' / 'Month D, YYYY' in text -> (start, end) ISO. Pure."""
    t = _clean(text)
    m = re.search(rf"(?i)\b({_MON})\s+(\d{{1,2}}){_DASH}(\d{{1,2}}),?\s+(20\d\d)\b", t)
    if m:
        mo = _MONTHS[m.group(1).lower()]
        y = int(m.group(4))
        return _iso(y, mo, int(m.group(2))), _iso(y, mo, int(m.group(3)))
    m = re.search(rf"(?i)\b({_MON})\s+(\d{{1,2}}){_DASH}({_MON})\s+(\d{{1,2}}),?\s+(20\d\d)\b", t)
    if m:
        y = int(m.group(5))
        return _iso(y, _MONTHS[m.group(1).lower()], int(m.group(2))), _iso(y, _MONTHS[m.group(3).lower()], int(m.group(4)))
    m = re.search(rf"(?i)\b({_MON})\s+(\d{{1,2}}),?\s+(20\d\d)\b", t)
    if m:
        d = _iso(int(m.group(3)), _MONTHS[m.group(1).lower()], int(m.group(2)))
        return d, d
    return None, None


def parse_place(text: str) -> Dict[str, Any]:
    """'... in Houston, Texas.' / '... in Washington, D.C., June 18-21, 2027 at the Walter E. Washington Convention Center'
    -> city / venue_name / region / event_format. Only an explicit 'in <City>, <State>' phrase counts. Pure."""
    t = _clean(text)
    out: Dict[str, Any] = {}
    m = re.search(r"\bin ([A-Z][A-Za-z.\-]+(?: [A-Z][A-Za-z.\-]+)?),\s*(D\.C\.|[A-Z][a-z]+(?: [A-Z][a-z]+)?)(?=[.,;]|\s|$)", t)
    if m:
        city, state = m.group(1), m.group(2)
        out["city"] = f"{city}, {state}" if state == "D.C." else city
        out["region"] = COUNTRY
        out["event_format"] = "in_person"
    v = re.search(r"\bat the ([A-Z][\w.'’&\- ]+? (?:Convention Center|Convention Centre|Conference Center|Center|Centre|Hotel))\b", t)
    if v and out:
        out["venue_name"] = v.group(1).strip()
    elif out:
        city = out["city"].split(",")[0]
        h = re.search(r"\bheld at the ([A-Z][\w.'\u2019&\- ]{3,60}?)(?:,|\.| in )", t) or \
            re.search(rf"20\d\d\s+([A-Z][\w.'\u2019&\- ]{{3,60}}?)\s+{re.escape(city)},\s*[A-Z]", t)
        if h:
            out["venue_name"] = h.group(1).strip()
    return out


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def parse_listing(html: str, today: Optional[date] = None) -> List[Dict[str, Any]]:
    """Colour blocks of /meetings -> shells (upcoming dated meetings only). Pure; skipped blocks are logged."""
    today = today or date.today()
    main = html or ""
    i, j = main.find("<main"), main.rfind("</main>")
    if i >= 0:
        main = main[i:j if j > i else len(main)]
    main = re.sub(r"(?is)<(script|style|svg)\b.*?</\1>", " ", main)
    hrefs = [h.replace("&amp;", "&") for h in _HREF_RE.findall(html or "")]
    for h in hrefs:
        if _COMMUNITY_RE.search(h):
            logger.info(f"ADA: community/public link excluded (not a professional meeting): {h[:100]}")
    heads = list(_H2_RE.finditer(main))
    shells: List[Dict[str, Any]] = []
    for k, m in enumerate(heads):
        title = _clean(re.sub(r"<[^>]+>", " ", m.group(1)))
        chunk = main[m.end():heads[k + 1].start() if k + 1 < len(heads) else len(main)]
        text = " ".join(html_to_lines(chunk))
        if _COMMUNITY_RE.search(title) or _COMMUNITY_RE.search(text[:400]):
            logger.info(f"ADA: community event excluded: {title!r}")
            continue
        start, end = parse_date_span(text)
        if not title or not start:
            logger.info(f"ADA: block {title!r} has no dated meeting: skipped")
            continue
        if (end or start) < today.isoformat():
            logger.info(f"ADA: block {title!r} is past ({start}): skipped")
            continue
        if re.search(r"(?i)\bcancel", text[:300]):
            continue
        year = start[:4]
        full = f"ADA {title} {year}" if year not in title else f"ADA {title}"
        # the block's own register link (external registration app) if it has one
        reg = None
        for h in re.findall(r'(?is)<a\b[^>]*?href="([^"]+)"[^>]*>(.*?)</a>', chunk):
            if re.search(r"(?i)register|registration", re.sub(r"<[^>]+>", " ", h[1])) and h[0].startswith("http"):
                reg = h[0].replace("&amp;", "&")
                break
        own = None
        for h in hrefs:
            p = urlparse(urljoin(LISTING_URL, h))
            if p.netloc == HOST and not p.query and _slug(p.path.rstrip("/").rsplit("/", 1)[-1]) == _slug(title) and \
                    p.path.count("/") <= 2:
                own = f"{ROOT}{p.path.rstrip('/')}"
                break
        shells.append({"title": full, "listing_title": title, "start_date": start, "end_date": end,
                       "booking_url": own or f"{LISTING_URL}#{_slug(title)}", "own_page": bool(own), "register_url": reg,
                       "category": "conference", "listing_text": text[:900], **parse_place(text)})
    return shells


def parse_fee_tables(html: str, today: Optional[date] = None) -> List[Dict[str, Any]]:
    """The ADA registration grids -> USD tiers labelled 'Section . Category . Timeframe'. Pure.

    One table per delivery mode, introduced by a heading or bold sentence ('Full In-Person Meeting Registration ...',
    'On-Demand Only Meeting ...'). Header cells name the timeframes (EARLY BIRD / ADVANCE / FINAL, or 'Early Bird<br>11/4/26-12/10/26');
    the windows are M/D/YY-M/D/YY either inside the header cell or in the first body row (Scientific Sessions). Each other row is a
    category with one price per timeframe. The early-bird deadline is the end of the Early bird window. Layouts seen: Scientific
    Sessions (dates in a body row) and Clinical Update Conference (dates in the header cell)."""
    html = html or ""
    tiers: List[Dict[str, Any]] = []
    seen = set()
    prev_end = 0
    win_re = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{2})\s*[-\u2013\u2014]\s*(\d{1,2})/(\d{1,2})/(\d{2})")

    def _window_end(c: str) -> Optional[str]:
        wm = win_re.search(c)
        return _iso(2000 + int(wm.group(6)), int(wm.group(4)), int(wm.group(5))) if wm else None

    for tm in re.finditer(r"(?is)<table\b[^>]*>(.*?)</table>", html):
        before = _clean(html_lib.unescape(re.sub(r"<[^>]+>", " ", html[prev_end:tm.start()])))[-700:]
        prev_end = tm.end()
        marks = [(m.start(), "On-demand only" if m.group(0).lower().startswith("on") else "In-person")
                 for m in re.finditer(r"(?i)on-?demand only|in-?person", before)]
        section = marks[-1][1] if marks else "Registration"
        rows = [[_clean(html_lib.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<br\s*/?>", " ", c))))
                 for c in re.findall(r"(?is)<t[hd]\b[^>]*>(.*?)</t[hd]>", r)]
                for r in re.findall(r"(?is)<tr\b[^>]*>(.*?)</tr>", tm.group(1))]
        head = next((r for r in rows if sum(1 for c in r if re.search(r"(?i)early|advance|final|regular|late", c)) >= 2), None)
        if not head:
            continue
        frames: Dict[int, str] = {}
        windows: Dict[int, Optional[str]] = {}
        for i, c in enumerate(head):
            if i == 0 or not c:
                continue
            name = re.split(r"\d{1,2}/\d{1,2}/\d{2}", c)[0].strip()
            frames[i] = "Early bird" if re.match(r"(?i)^early bird$", name) else (name.capitalize() if name.isupper() else name)
            windows[i] = _window_end(c)
        body = rows[rows.index(head) + 1:]
        for r in body:
            if len(r) > 1 and not r[0] and all(win_re.search(c) for c in r[1:] if c):
                for i, c in enumerate(r):
                    if i in frames and _window_end(c):
                        windows[i] = _window_end(c)
                break
        for r in body:
            if len(r) < 2 or not r[0]:
                continue
            cat = re.sub(r"\s*/\s*", "/", r[0]).strip()
            for i, cell in enumerate(r):
                if i not in frames or i == 0:
                    continue
                am = re.search(r"([A-Z]{3}|[$\u00a3\u20ac])\s*([\d,]+(?:\.\d{1,2})?)", cell)
                if not am:
                    continue
                cur = {"$": "USD", "\u00a3": "GBP", "\u20ac": "EUR"}.get(am.group(1), am.group(1))
                try:
                    price = float(am.group(2).replace(",", ""))
                except ValueError:
                    continue
                if price <= 0:
                    continue
                early = bool(re.search(r"(?i)early", frames[i]))
                label = " \u00b7 ".join((section, cat, frames[i]))[:120]
                if (label, price) in seen:
                    continue
                seen.add((label, price))
                tiers.append({"tier_label": label, "price_gbp": price, "currency": cur, "is_early_bird": early,
                              "early_bird_deadline": windows.get(i) if early else None})
    return tiers


def parse_abstract_info(text: str, abstracts_text: str = "") -> Dict[str, Any]:
    """Abstract submission status/deadline from the event page text (+ late-breaking window from the abstracts page). Pure."""
    t = _clean(text)
    out: Dict[str, Any] = {}
    m = re.search(rf"(?i)(?:accepted|open|submissions?)[^.]{{0,80}}?until\s+(?:\w+day,?\s+)?({_MON})\s+(\d{{1,2}}),?\s+(20\d\d)", t)
    if m:
        out["abstract_deadline"] = _iso(int(m.group(3)), _MONTHS[m.group(1).lower()], int(m.group(2)))
        out["abstract_open"] = bool(re.search(r"(?i)now open|is open|are open", t))
    a = _clean(abstracts_text)
    lm = re.search(rf"(?i)late[- ]breaking abstract submission\s*({_MON})\s+(\d{{1,2}}),?\s+(20\d\d)\s*[-–—]\s*({_MON})\s+(\d{{1,2}}),?\s+(20\d\d)", a)
    if lm and out.get("abstract_deadline"):
        s = _iso(int(lm.group(3)), _MONTHS[lm.group(1).lower()], int(lm.group(2)))
        e = _iso(int(lm.group(6)), _MONTHS[lm.group(4).lower()], int(lm.group(5)))
        if s and e:
            out["abstract_deadline_note"] = f"Late-breaking abstracts accepted {s} to {e}"
    return out


def _own_links(html: str, base: str, own_path: str) -> List[str]:
    """Same-host links on an event's own page that sit UNDER its own path (its own sub-pages), query strings dropped."""
    found: List[str] = []
    for h in _HREF_RE.findall(html or ""):
        p = urlparse(urljoin(base, h.replace("&amp;", "&")))
        if p.netloc == HOST and not p.query and p.path.startswith(own_path.rstrip("/") + "/"):
            u = f"{ROOT}{p.path.rstrip('/')}"
            if u not in found:
                found.append(u)
    return found


def _describe(title: str, start: Optional[str], end: Optional[str], place: Dict[str, Any]) -> Optional[str]:
    """One factual sentence built from the stored fields (never page prose). Pure."""
    if not start:
        return None
    a, b = date.fromisoformat(start), date.fromisoformat(end or start)
    if a == b:
        when = f"{a.day} {a:%B %Y}"
    elif (a.month, a.year) == (b.month, b.year):
        when = f"{a.day}-{b.day} {a:%B %Y}"
    else:
        when = f"{a.day} {a:%B} - {b.day} {b:%B %Y}"
    where = ", ".join(x for x in (place.get("venue_name"), place.get("city")) if x)
    return f"{title} of the American Diabetes Association, {when}" + (f", {where}" if where else "") + ("" if where.endswith(".") else ".")


class AdaMeetingsExtractor(BaseExtractor):

    def _get(self, url: str, loaded_page: Any = None) -> Optional[str]:
        if not robots_gate.allowed(url):
            logger.info(f"ADA: robots disallows {url}: not fetched")
            return None
        return fetch_html(url, browser=getattr(self, "browser", None), loaded_page=loaded_page)

    def list_shells_override(self) -> Optional[List[Dict[str, Any]]]:
        html = self._get(LISTING_URL)
        if not html:
            logger.warning("ADA: /meetings fetch failed")
            return None
        shells = parse_listing(html)
        logger.info(f"ADA: {len(shells)} upcoming professional meetings: {[s['title'] for s in shells]}")
        return shells

    def extract_detail(self, page, shell: Dict[str, Any], llm_call: Callable[[str], Optional[str]]) -> Dict[str, Any]:
        url = shell.get("booking_url") or ""
        out: Dict[str, Any] = {"society": SOCIETY, "specialty": SPECIALTY, "event_type": "conference", "pricing_tiers": []}
        start, end = shell.get("start_date"), shell.get("end_date")
        place = {k: shell[k] for k in ("city", "region", "venue_name", "event_format") if shell.get(k)}

        if shell.get("own_page"):
            html = self._get(url.split("#")[0], loaded_page=page) or ""
            text = " ".join(html_to_lines(re.sub(r"(?is)<(script|style|svg|nav|header|footer)\b.*?</\1>", " ", html)))
            lead = text[:1800]
            s2, e2 = parse_date_span(lead)
            if s2 and s2 >= date.today().isoformat():
                start, end = s2, e2 or s2
            own_place = parse_place(lead)               # the event's own page overrides the listing's place when it states one
            if own_place and not own_place.get("venue_name"):
                own_place.update({k: v for k, v in parse_place(text[:6000]).items() if k == "venue_name"})
            if own_place:
                place = {**place, **own_place}
            own_path = urlparse(url).path
            subs = _own_links(html, url, own_path)
            reg = next((u for u in sorted(subs, key=len) if re.search(r"registration", u.rsplit("/", 1)[-1])), None)
            absp = next((u for u in sorted(subs, key=len) if re.search(r"/abstracts?$", u)), None)
            abstracts_text = ""
            if absp:
                ah = self._get(absp)
                abstracts_text = " ".join(html_to_lines(ah or "")) if ah else ""
            out.update(parse_abstract_info(text, abstracts_text))
            if reg:
                rh = self._get(reg)
                tiers = parse_fee_tables(rh) if rh else []
                for t in tiers:                          # fees live on the event's own sub-page: that page is the evidence
                    t["evidence_url"], t["evidence_identity"] = reg, "own_page"
                out["pricing_tiers"] = tiers
                if tiers:
                    out["organiser_url"] = url
        else:
            out["organiser_url"] = LISTING_URL

        if shell.get("register_url"):
            out["booking_url"] = shell["register_url"]       # the external registration app; source_url stays the shell url
        out["start_date"], out["end_date"] = start, end or start
        out.update(place)
        out["description"] = _describe(shell["listing_title"], start, end, place)
        return out
