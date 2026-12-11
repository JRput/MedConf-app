# extractors/advance_he.py
"""
Advance HE (UK higher-education leadership / teaching / governance body) —
event extractor. Source 53.

Brief F7 ("structured data first"): every event is read from the site's own public WordPress
REST API, not from HTML pages. advance-he.ac.uk answers a Cloudflare "Just a moment" challenge
(HTTP 403) to a plain request on /events/ and on every event page, while /wp-json answers 200
with robots.txt `Disallow:` empty. This extractor therefore needs no browser, no ALT_PROFILE
rotation and no challenge workaround: the old listing walk (`?query-10-page=N`, 6 per page) and the
per-page HTML detail read are gone.

Listing  GET /wp-json/wp/v2/events?per_page=100&page=N   (paged; stop on an empty page / HTTP 400,
         which WordPress answers for a page past the end). Each item carries `title`, `link` (the
         event's own page = source_url = booking_url) and `content.rendered`, whose
         "event-details" block holds, exactly as the page's own block does:
             "Event type"   -> Conference / Aurora / Member Benefit Event ...
             "Event times"  -> one `.event-details__schedule-datetime` row per session
                               ("Wed 2 Dec 2026 – Wed 2 Dec 2026") plus data-session JSON
                               {start,end,loc} (epoch seconds) on most items
             "Event prices" -> <table><tr><td>product</td><td>ticket</td><td>£N</td>
             "Event summary" (programmes), then the page body prose.
         The API has NO structured date field (`acf` is empty): dates are read from the block's
         text rows with the extractor's own helpers (Europe/London).

Programme pages (/programmes-events/, /programme-events/) are ordinary WordPress pages whose banner
carries the page H1 and the "<date>, <venue>" line; the `events` item for them holds only the
block. The matching record is read from /wp-json/wp/v2/pages?slug=... (same host, same API, no
challenge) for the H1 (CMS item titles are internal: "GCPD ... 2027", "Strategic Leadership
Programme 22") and for the venue / city line. If that record cannot be read the event is left OUT of
the nightly listing (its stored row is untouched; correct beats complete) rather than stored with a
CMS title and a default "online" format.

Not in the API (so NULL, never guessed): a venue / city for /events/ webinars, the booking
portal price outside the block. Past events (the API lists them all) are dropped here.

Many events are not medical (governance, surveys, leadership). They are kept:
the provider is on the masterlist for healthcare educators. Specialty is
limited to "Medical Education" / "Leadership & Management" (or a clinical
one only when the shared classifier finds it in the title).
"""

import re
import json
import html as _htmlmod
from datetime import date, datetime, timezone
from typing import Dict, Any, Optional, Callable, List, Tuple
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from playwright.sync_api import Page

import fee_rules
from .base import BaseExtractor
from .specialty_classifier import classify_specialty
from .description_text import cut_at_sentence
from .structured import Fetcher, normalise_wp_item, html_to_text
from logger import logger


API_ORIGIN = "https://advance-he.ac.uk"
EVENTS_API_URL = API_ORIGIN + "/wp-json/wp/v2/events"
PAGES_API_URL = API_ORIGIN + "/wp-json/wp/v2/pages"
API_PER_PAGE = 100       # WordPress maximum
API_MAX_PAGES = 8        # rationale: 141 items today (2 pages); 800 is a runaway, not growth
PAGE_BATCH = 8           # slugs per pages request: a programme page record is ~100 KB of block markup
_EVENT_FIELDS = "id,date,modified,modified_gmt,status,slug,link,title,content"
_PAGE_FIELDS = "slug,link,title,content"
_PROGRAMME_ROOTS = ("programmes-events", "programme-events")
_LONDON = ZoneInfo("Europe/London")

_H1_FIRST_RE = re.compile(r"<h1[^>]*>(.*?)</h1>", re.DOTALL)
_DT_ROW_RE = re.compile(r'class="event-details__schedule-datetime">(.*?)</p>', re.DOTALL)
_SESSION_RE = re.compile(r'data-session="([^"]+)"')
_TYPE_RE = re.compile(r'Event type</h2>\s*<p>(.*?)</p>', re.DOTALL)
_PRICE_TABLE_RE = re.compile(r'Event prices</h2>.*?<table>(.*?)</table>', re.DOTALL)

_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_DATE_TXT_RE = re.compile(r"(\d{1,2})\s+([A-Za-z]{3})[a-z]*\s+(20\d{2})")

_ONLINE_RE = re.compile(r"\b(webinar|online|virtual|zoom|microsoft teams)\b", re.I)
_SOLD_OUT_RE = re.compile(r"sold out|fully booked|event (?:is )?full|waiting list", re.I)

_LEADERSHIP_KW = (
    "leadership", "leading", "leader", "management", "governance", "governor", "governing",
    "board", "aurora", "diversifying", "women", "inclusive", "inclusion", "equality",
    "diversity", "surveys", "clerks", "secretaries", "mentor", "athena",
    "financial", "audit", "strategic",
)


_UK_REGIONS = {
    "london": "London", "manchester": "North West England", "liverpool": "North West England",
    "leeds": "Yorkshire and the Humber", "sheffield": "Yorkshire and the Humber",
    "york": "Yorkshire and the Humber", "newcastle": "North East England",
    "birmingham": "West Midlands", "coventry": "West Midlands", "bristol": "South West England",
    "exeter": "South West England", "bath": "South West England", "cardiff": "Wales", "swansea": "Wales",
    "edinburgh": "Scotland", "glasgow": "Scotland", "aberdeen": "Scotland", "dundee": "Scotland",
    "belfast": "Northern Ireland", "dublin": "Ireland", "cambridge": "East of England",
    "norwich": "East of England", "oxford": "South East England", "brighton": "South East England",
    "southampton": "South East England", "reading": "South East England", "leicester": "East Midlands",
    "nottingham": "East Midlands", "derby": "East Midlands", "loughborough": "East Midlands",
}


def _infer_region(city: str) -> Optional[str]:
    c = (city or "").lower()
    for k, v in _UK_REGIONS.items():
        if k in c:
            return v
    return None


def _clean(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", _htmlmod.unescape(s)).strip()


def _london(epoch: int) -> datetime:
    return datetime.fromtimestamp(int(epoch), tz=timezone.utc).astimezone(_LONDON)


def _parse_txt_date(txt: str) -> Optional[str]:
    m = _DATE_TXT_RE.search(txt or "")
    if not m:
        return None
    mon = _MONTHS.get(m.group(2).lower())
    if not mon:
        return None
    try:
        return date(int(m.group(3)), mon, int(m.group(1))).isoformat()
    except ValueError:
        return None


class AdvanceHeExtractor(BaseExtractor):

    SOURCE_TYPE = "api_feed"
    # Specialty rules v2 (title-first, menu-proof); read by the pipeline's specialty step.
    SPECIALTY_V2 = True
    DETAIL_NAVIGATION = False      # detail comes from the WP REST item the listing read: the (challenged) page is never loaded

    # ------------------------------------------------------------------ #
    # Network: the project's structured fetcher (default headers only, no agent of our own,
    # robots.txt per hop, <= 1 request/second/host, explicit timeout). A challenge / 403 is
    # reported as blocked and is neither retried nor bypassed.
    # ------------------------------------------------------------------ #
    def _fetch(self) -> Fetcher:
        f = getattr(self, "_fetcher", None)
        if f is None:
            f = self._fetcher = Fetcher()
        return f

    def _get_json(self, url: str):
        """(parsed JSON | None, status text). None for any non-200 / non-JSON answer."""
        r = self._fetch().get(url, "application/json, */*;q=0.5")
        if r.refused:
            return None, f"refused:{r.refused}"
        if r.blocked:
            return None, f"blocked:{r.status}"
        if r.status != 200 or not r.text:
            return None, f"http:{r.status or r.error}"
        try:
            return json.loads(r.text), "ok"
        except ValueError:
            return None, "not-json"

    def _read_events(self) -> Optional[List[Dict[str, Any]]]:
        """Every event item of /wp-json/wp/v2/events, normalised (structured.normalise_wp_item). None when
        the API could not be read at all (blocked / refused / error on page 1)."""
        out: List[Dict[str, Any]] = []
        seen: set = set()
        for page_no in range(1, API_MAX_PAGES + 1):
            url = (f"{EVENTS_API_URL}?per_page={API_PER_PAGE}&page={page_no}&orderby=date&order=desc"
                   f"&_fields={_EVENT_FIELDS}")
            data, why = self._get_json(url)
            if not isinstance(data, list):
                if page_no == 1:
                    logger.warning(f"AdvanceHE: events API unreadable ({why}); no listing this run")
                    return None
                # WordPress answers HTTP 400 rest_post_invalid_page_number past the last page
                break
            if not data:
                break
            for item in data:
                if not isinstance(item, dict) or not item.get("link"):
                    continue
                ev = normalise_wp_item(item, "events")
                if ev["url"] in seen:
                    continue
                seen.add(ev["url"])
                out.append(ev)
            if len(data) < API_PER_PAGE:
                break
        return out

    @staticmethod
    def _programme_path(link: str) -> Optional[List[str]]:
        u = urlparse(link or "")
        if u.netloc != urlparse(API_ORIGIN).netloc:
            return None
        path = u.path.strip("/").split("/")
        return path if len(path) >= 2 and path[0] in _PROGRAMME_ROOTS else None

    def _read_page_records(self, links: List[str]) -> Tuple[Dict[str, Dict[str, Any]], set]:
        """({event link: pages-API record}, {links whose batch could not be read}) for programme-page items.
        A slug is only unique within its parent, so a record is matched on its full path. An event whose page
        has no record maps to nothing (and is NOT in the unreadable set); an unreadable batch puts all of its
        events in the set (the caller leaves them out of this run)."""
        want: Dict[str, str] = {}                    # path -> link
        by_slug: Dict[str, List[str]] = {}
        for link in links:
            path = self._programme_path(link)
            if path:
                want["/".join(path)] = link
                by_slug.setdefault(path[-1], []).append(link)
        slugs = list(by_slug)
        recs: Dict[str, Dict[str, Any]] = {}
        unreadable: set = set()
        for i in range(0, len(slugs), PAGE_BATCH):
            batch = slugs[i:i + PAGE_BATCH]
            url = (f"{PAGES_API_URL}?slug={','.join(batch)}&per_page=100&_fields={_PAGE_FIELDS}")
            data, why = self._get_json(url)
            if not isinstance(data, list):
                logger.warning(f"AdvanceHE: pages API batch unreadable ({why}); {len(batch)} programme pages skipped")
                for sl in batch:
                    unreadable.update(by_slug[sl])
                continue
            for d in data:
                if not isinstance(d, dict):
                    continue
                key = urlparse(str(d.get("link") or "")).path.strip("/")
                if key in want:
                    recs[want[key]] = d
        return recs, unreadable

    @staticmethod
    def _first_h1(page_html: str) -> str:
        for m in _H1_FIRST_RE.finditer(page_html or ""):
            t = _clean(m.group(1))
            if t and t.lower() != "home":
                return t
        return ""

    # ------------------------------------------------------------------ #
    # Listing: the events API (past events are dropped here)
    # ------------------------------------------------------------------ #
    def list_shells_override(self) -> Optional[List[Dict[str, Any]]]:
        today = date.today().isoformat()
        events = self._read_events()
        if events is None:
            return []                       # unreadable API: nothing this run (never the challenged HTML walker)
        parsed = []
        for ev in events:
            content = (ev.get("extra") or {}).get("content_html") or ""
            adv_type, spans, epochs = self._parse_block(content)
            upcoming = [sp for sp in spans if sp[0] >= today]
            if not upcoming:
                continue                    # past, or no session row at all (nothing to date it by)
            parsed.append((ev, content, adv_type, sorted(upcoming), epochs))

        recs, unreadable = self._read_page_records([p[0]["url"] for p in parsed]) if parsed else ({}, set())
        shells: List[Dict[str, Any]] = []
        skipped = 0
        for ev, content, adv_type, upcoming, epochs in parsed:
            link = ev["url"]
            title = ev["title"] or ""
            rec = recs.get(link)
            programme = self._programme_path(link) is not None
            page_html = ""
            if programme:
                if link in unreadable:
                    skipped += 1
                    continue                # pages API unreadable: leave this event's stored row alone
                if rec:
                    page_html = (rec.get("content") or {}).get("rendered") or ""
                    title = self._first_h1(page_html) or title
            if not title:
                continue
            start_iso, end_iso = upcoming[0][0], max(sp[1] or sp[0] for sp in upcoming)
            start_time = None
            if epochs:
                first = _london(sorted(epochs)[0][0])
                if first.date().isoformat() == start_iso and (first.hour or first.minute):
                    start_time = first.strftime("%H:%M")
            shells.append({
                "title": title,
                "booking_url": link,
                "source_url": link,
                "start_date": start_iso,
                "end_date": end_iso,
                "start_time": start_time,
                "is_sold_out": False,
                "_api": {"id": ev.get("id"), "modified": ev.get("modified"), "event_type": adv_type,
                         "spans": upcoming, "content_html": content, "page_html": page_html,
                         "programme": programme, "page_record": bool(rec), "cms_title": ev["title"] or ""},
            })
        logger.info(f"AdvanceHE: {len(shells)} upcoming events from the REST API "
                    f"({len(events)} items, {skipped} programme pages unreadable)")
        return shells

    # ------------------------------------------------------------------ #
    # Description rewrite: the event's page text from the site's own wp-json feed
    # ------------------------------------------------------------------ #
    EVENTS_API = "https://advance-he.ac.uk/wp-json/wp/v2/events"

    PAGES_API = "https://advance-he.ac.uk/wp-json/wp/v2/pages"

    @classmethod
    def description_page_text(cls, row: Dict[str, Any], tools: Any) -> Optional[str]:
        """The event pages answer a Cloudflare challenge to plain HTTP; the feeds that carry the same
        block content do not. `/events/<slug>/` pages: the `events` feed (summary, programme text).
        `/programmes-events/...` and `/programme-events/...` pages (conferences, symposia, governance CPD, leadership
        workshops) are ordinary WordPress pages: the `pages` feed, matched on the page's own path (a slug is only
        unique within its parent). Anything not in a feed falls through to the generic page path (None)."""
        from urllib.parse import urlparse
        path: List[str] = []
        key = None
        for key in ("source_url", "booking_url"):
            path = urlparse(str(row.get(key) or "")).path.strip("/").split("/")
            if path and path[0] in ("events", "programmes-events", "programme-events") and len(path) >= 2:
                break
        else:
            return None
        slug = path[-1]
        if path[0] == "events":
            if len(path) != 2:
                return None
            url = f"{cls.EVENTS_API}?slug={slug}&_fields=slug,link,title,content"
        else:
            url = f"{cls.PAGES_API}?slug={slug}&_fields=slug,link,title,content"
        data = tools.get_json(url)
        want = "/".join(path)
        recs = []
        if isinstance(data, list):
            for d in data:
                if not isinstance(d, dict) or d.get("slug") != slug:
                    continue
                if path[0] != "events" and urlparse(str(d.get("link") or "")).path.strip("/") != want:
                    continue
                recs.append(d)
        if not recs:
            return None
        tools.url = recs[0].get("link") or str(row.get(key))
        tools.how = "extractor:advance_he_feed" if path[0] == "events" else "extractor:advance_he_pages_feed"
        html = (recs[0].get("content") or {}).get("rendered") or ""
        html = re.split(r"Related events", html)[0]
        text = tools.text_of_html(html)
        if len(text) < 160:
            tools.reason = ("feed record has no content beyond event type / times / prices (the page publishes no event text)"
                            if path[0] == "events" else "feed record has no content")
        return text

    # ------------------------------------------------------------------ #
    # Detail: everything comes from the API item the listing already read (no page load)
    # ------------------------------------------------------------------ #
    @staticmethod
    def _parse_block(html: str) -> Tuple[str, List[Tuple[str, str]], List[Tuple[int, int, str]]]:
        """(Advance HE event type, [(start_iso, end_iso)] sorted, [(start_epoch, end_epoch, loc)]) of the
        event-details block in `html` (an API item's content.rendered)."""
        etype_m = _TYPE_RE.search(html or "")
        adv_type = _clean(etype_m.group(1)) if etype_m else ""
        rows = [_clean(r) for r in _DT_ROW_RE.findall(html or "")]
        epochs = []
        for raw in _SESSION_RE.findall(html or ""):
            try:
                j = json.loads(_htmlmod.unescape(raw))
                epochs.append((int(j["start"]), int(j.get("end") or j["start"]), j.get("loc") or ""))
            except Exception:
                continue
        spans: List[Tuple[str, str]] = []
        for r in rows:
            if not _DATE_TXT_RE.findall(r):
                continue
            s_iso = _parse_txt_date(r)
            rest = r.split("–", 1)[1] if "–" in r else (r.split("-", 1)[1] if " - " in r else "")
            e_iso = _parse_txt_date(rest) or s_iso
            if s_iso:
                spans.append((s_iso, e_iso))
        return adv_type, sorted(set(spans)), epochs

    @staticmethod
    def _evidence_plain(html: str) -> str:
        """Plain text of an API content block for the data-contract corpus, with every table row on ONE line
        ('<product> <ticket> £N'): fee_rules reads a fee row as a line."""
        def row(m):
            cells = [_clean(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", m.group(1), re.DOTALL)]
            return "<p>" + " ".join(c for c in cells if c) + "</p>"
        return html_to_text(re.sub(r"<tr[^>]*>(.*?)</tr>", row, html or "", flags=re.DOTALL))

    def extract_detail(
        self,
        page: Page,
        shell: Dict[str, Any],
        llm_call: Callable[[str], Optional[str]],
    ) -> Dict[str, Any]:
        """Built from `shell["_api"]` (the /events item and, for programme pages, the pages-API record).
        `page` is not read: the event's own page sits behind a Cloudflare challenge and nothing here needs it."""
        result: Dict[str, Any] = {}
        api = shell.get("_api") or {}
        content = api.get("content_html") or ""
        title = shell.get("title") or ""
        result["conference_name"] = title
        # `_evidence`: the keys this item positively backs (scraper.py then re-details a stored row non-destructively:
        # a value the API does not carry never erases a stored one, e.g. a city the remediator read off the page).
        evidence = {"conference_name"}
        if not content:
            return result
        link = shell.get("booking_url") or ""
        spans = api.get("spans") or []
        if not spans:
            return result
        adv_type = api.get("event_type") or ""
        result["start_date"] = spans[0][0]
        result["end_date"] = max((sp[1] or sp[0]) for sp in spans)
        evidence.update(("start_date", "end_date"))
        if len(spans) >= 2:
            result["sessions"] = [{
                "start_date": s, "end_date": e if e != s else None, "start_time": None,
                "duration_text": None, "availability_status": "unknown",
                "spots_left": None, "booking_url": None, "notes": None,
            } for s, e in spans]
        if shell.get("start_time"):
            result["start_time"] = shell["start_time"]
            evidence.add("start_time")

        # ---- text blobs ----
        page_html = api.get("page_html") or ""
        _t, _s, epochs = self._parse_block(content)
        venue_loc = next((l for _, _, l in sorted(epochs) if l), "")
        body_text = self._main_text(page_html or content)
        result["event_type"] = self._event_type(adv_type, title, len(spans))
        main_html = re.split(r"Related events", ((page_html + "\n") if page_html else "") + content)[0]
        result.update(self._soft_fields(title, main_html, llm_call))

        # ---- format / venue / city ----
        # A programme page whose record was not found has no banner text: nothing is asserted about the place
        # (the "nothing stated = online" default is for pages whose text we hold).
        if api.get("programme") and not api.get("page_record"):
            logger.info(f"AdvanceHE: no pages-API record for {link}: place left unset")
        else:
            where = self._where(title, adv_type, _clean(venue_loc), body_text, result.get("description") or "")
            basis = where.pop("_basis", "default")
            result.update(where)
            if basis in ("line", "prose"):
                evidence.add("event_format")
            if basis == "line":
                # region is not listed: location.py derives the canonical region from the city on every write
                evidence.update(k for k in ("city", "venue_name") if where.get(k))

        # ---- pricing: the block's price table (ticket rows only), else labelled prose ----
        conf = {"conference_name": title, "start_date": result["start_date"], "end_date": result["end_date"]}
        result["pricing_tiers"] = self._pricing(content, title=title, conf=conf) or self._pricing_prose(body_text, conf=conf)

        # ---- sold out ----
        result["is_sold_out"] = bool(_SOLD_OUT_RE.search(body_text))

        # ---- CPD (only if the page states it) ----
        cm = re.search(r"(\d+(?:\.\d+)?)\s*CPD\s*(?:hours|points|credits)", body_text, re.I)
        if cm:
            result["cpd_points"] = float(cm.group(1))
            result["cpd_accredited"] = True

        # ---- evidence for the data contract (the API item IS the event's own data) ----
        texts = [(link, "own_page", "structured", f"{title}\n{self._evidence_plain(content)}")]
        if page_html:
            texts.append((link, "own_page", "structured", self._evidence_plain(page_html.split("Related events")[0])[:20000]))
        result["_evidence_texts"] = texts
        result["_evidence"] = sorted(evidence)
        return result

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    # ------------------------------------------------------------------ #
    # Where: format, venue, city, region
    # ------------------------------------------------------------------ #
    # Advance HE publishes location in three places, in priority order:
    #   1. rich pages: "<dates> , <Venue>, <City>, UK" or "<dates> , Virtual"
    #      directly under the title (before the Book-now button);
    #   2. data-session "loc" (usually empty);
    #   3. prose: "fully online", "virtual programme", "residential", ...
    # Sparse pages (Elevate panels, roadshows, governor sessions, member
    # webinars) state nothing at all. Those are the sector's online
    # webinars/briefings, so they DEFAULT to "online" (an audit-gate
    # requirement: every row needs an event_format). Only a stated in-person
    # signal flips a row to in_person/hybrid.
    _LINE_RE = re.compile(
        r"20\d{2}\s*,\s*(.{2,90}?)\s+(?:Book now|Book your|Call for|Register|Read the|View the|Apply now)")
    _ONLINE_PROSE_RE = re.compile(
        r"fully online|delivered online|online (?:programme|course|event|workshop|session|conference|webinar)s?"
        r"|virtual (?:programme|course|event|workshop|session|conference)s?|via zoom|on zoom|microsoft teams"
        r"|webinar", re.I)
    _INPERSON_PROSE_RE = re.compile(
        r"residential|in[- ]person|face[- ]to[- ]face", re.I)

    def _where(self, title: str, adv_type: str, loc: str, body_text: str, desc: str) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        flat = re.sub(r"\s+", " ", body_text)
        line = ""
        m = self._LINE_RE.search(flat[:1800])
        if m:
            line = m.group(1).strip(" ,")
        else:
            # No Book-now terminator (e.g. member-benefit forum pages): take the
            # text after "<year>," and cut at the next sentence-like word, but
            # only accept it when it names a known city or online/virtual.
            m2 = re.search(r"20\d{2}\s*,\s*(.{2,90})", flat[:1800])
            if m2:
                cand = re.split(r"\s+(?:The|This|Join|A|An|Our|We|Call|Book|Register)\s", m2.group(1))[0].strip(" ,.")
                if re.search(r"\b(virtual|online)\b", cand, re.I) or any(
                        re.search(rf"\b{k}\b", cand.lower()) for k in _UK_REGIONS):
                    line = cand
        where = loc or line
        if not where:
            dm = re.search(r"Delivery:\s*(.{2,50}?)\s+Event type", flat)
            if dm:
                where = dm.group(1).strip()

        # "In person (Central London)" / "In person" / "Hybrid (London)"
        in_person_label = False
        if where:
            lm = re.match(r"(in[- ]person|face[- ]to[- ]face|hybrid)\b\s*[-–:]?\s*\(?([^)]*)\)?$", where, re.I)
            if lm:
                in_person_label = True
                kind = lm.group(1).lower()
                where = lm.group(2).strip()
                out["_basis"] = "line"
                if kind == "hybrid":
                    out["event_format"] = "hybrid"
                if not where:
                    out.setdefault("event_format", "in_person")
                    return out

        if where:
            if re.search(r"\b(virtual|online|zoom|teams|webinar)\b", where, re.I):
                out["event_format"] = "online"
                out["_basis"] = "line"
                return out
            where = where.strip(" .,")
            parts = [p.strip() for p in where.split(",") if p.strip()]
            parts = [p for p in parts if p.upper() not in ("UK", "UNITED KINGDOM", "ENGLAND", "SCOTLAND", "WALES",
                                                          "NORTHERN IRELAND", "IRELAND")] or parts
            city = venue = None
            low = where.lower()
            known = next((k for k in _UK_REGIONS if re.search(rf"\b{k}\b", low)), None)
            if known:
                city = known.title()
                # drop the trailing segment that carries the city; the rest is the venue
                venue = ", ".join(parts[:-1]) if len(parts) > 1 else where
            elif len(parts) > 1:
                city, venue = parts[-1], ", ".join(parts[:-1])
            if city and len(city) <= 40:
                out["_basis"] = "line"
                out["city"] = city
                reg = _infer_region(city)
                if reg:
                    out["region"] = reg
                if venue and not in_person_label:
                    out["venue_name"] = venue
                out.setdefault("event_format", "in_person")
                return out

        # prose signals (title + summary + body)
        # Template boilerplate on virtual events too: "Event map (in-person events only)".
        flat = re.sub(r"\(?in[- ]person events only\)?", " ", flat, flags=re.I)
        text = f"{title} {desc} {flat}"
        online = bool(self._ONLINE_PROSE_RE.search(text))
        inperson = bool(self._INPERSON_PROSE_RE.search(text))
        out["_basis"] = "prose"
        if re.search(r"\bhybrid\b", text, re.I) or (online and inperson):
            out["event_format"] = "hybrid"
        elif inperson:
            # "In-person modules will take place in the North of England": a macro-region is not one of the
            # canonical UK regions (location.py), so it is NOT stored as `region`.
            out["event_format"] = "in_person"
        elif online:
            out["event_format"] = "online"
        else:
            # Nothing stated anywhere: the sector's sparse member webinars / briefings default to online
            # (audit-gate requirement), but that default is not evidence.
            out["event_format"] = "online"
            out["_basis"] = "default"
        return out

    @staticmethod
    def _main_text(html: str) -> str:
        m = re.search(r"<main.*?</main>", html, re.DOTALL)
        t = m.group(0) if m else html
        t = re.sub(r"<(script|style|nav)[^>]*>.*?</\1>", " ", t, flags=re.DOTALL)
        t = re.sub(r"</(p|h\d|li|div|tr)>", "\n", t)
        t = re.sub(r"<[^>]+>", " ", t)
        t = _htmlmod.unescape(t)
        t = re.sub(r"[ \t\xa0]+", " ", t)
        t = re.split(r"\n\s*Related events", t)[0]
        return re.sub(r"\n\s*\n+", "\n", t).strip()

    @staticmethod
    def _subtitle(body_text: str) -> str:
        m = re.search(r"\d{1,2} \w+ 20\d{2},\s*([^\n]{0,40})", body_text)
        return m.group(1) if m else ""

    @staticmethod
    def _event_type(adv_type: str, title: str, n_sessions: int) -> str:
        t = f"{adv_type} {title}".lower()
        if re.search(r"conference|symposium|forum|summit|network event|awards", t):
            return "conference"
        if re.search(r"webinar|workshop|roadshow|panel|launch event|reviewer training|network", t):
            return "workshop"
        if re.search(r"programme|program|course|aurora|fellowship|training|cohort|leadership|"
                     r"top management|diversifying", t):
            return "course"
        return "conference"

    # The category phrase at the end of a product name ("... 26/27 – Non-Member Ticket"): removed before products are
    # compared, so a two-row Member / Non-Member table is ONE product and keeps the short labels.
    _CAT_TAIL_RE = re.compile(r"[\s\-–:]*\b(?:non[\s-]*)?member(?:s)?(?:\s+ticket)?\s*$", re.I)
    _EARLY_RE = re.compile(r"\(?\s*early[\s-]*(?:bird|booking)\s*\)?|\bEB\b", re.I)

    @classmethod
    def _product_core(cls, product: str) -> str:
        """The product name without its early-booking words and category tail."""
        p = cls._EARLY_RE.sub(" ", product or "")
        p = cls._CAT_TAIL_RE.sub("", re.sub(r"\s+", " ", p).strip())
        return re.sub(r"\s+", " ", p).strip(" -–:")

    @staticmethod
    def _ticket_row_ok(product: str, cat: str, price: float, title: str, conf: Optional[dict]) -> Tuple[bool, str]:
        """Ticket prices only (fee_rules): the row's label must name a ticket and not a dinner / meal / membership /
        exam / grant / side charge, and a positive amount must survive fee_rules.scan_ticket_amounts. The event's own
        title words are removed from the product first ('Awards Ceremony 2026 (paid tickets)' is a ticket, not an award)."""
        prod = product
        if title:
            stems = {w.rstrip("s") for w in re.findall(r"[a-z0-9&]{3,}", title.lower())}
            prod = " ".join(w for w in prod.split() if re.sub(r"[^a-z0-9&]", "", w.lower()).rstrip("s") not in stems)
        prod = re.sub(r"\s+", " ", prod).strip(" -–:()")
        label = f"{prod} · {cat}" if prod else cat
        years = fee_rules.event_years_of(conf or {"conference_name": title})
        ok, code, detail = fee_rules.label_verdict(label, event_years=years, in_fee_table=True, amount=price)
        if not ok:
            return False, f"{code}: {detail}"
        if price >= fee_rules.SWEEP_MIN_AMOUNT:
            kept, rej = fee_rules.scan_ticket_amounts(f"Event prices\n{label} £{price:g}", conf=conf or {"conference_name": title})
            if not kept:
                return False, (rej[0][1] + ": " + rej[0][2]) if rej else "scan: not a ticket line"
        return True, ""

    @classmethod
    def _pricing(cls, html: str, title: str = "", conf: Optional[dict] = None) -> List[Dict[str, Any]]:
        m = _PRICE_TABLE_RE.search(html or "")
        if not m:
            return []
        rows = []
        for tr in re.findall(r"<tr>(.*?)</tr>", m.group(1), re.DOTALL):
            cells = [_clean(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.DOTALL)]
            if len(cells) < 2:
                continue
            pm = re.search(r"[£]\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)", cells[-1])
            if not pm:
                continue
            rows.append((cells[0] if len(cells) >= 3 else "", cells[-2] if len(cells) >= 3 else cells[0],
                         float(pm.group(1).replace(",", ""))))
        kept_rows = []
        for product, cat, price in rows:
            ok, why = cls._ticket_row_ok(product, cat, price, title, conf)
            if ok:
                kept_rows.append((product, cat, price))
            else:
                logger.info(f"AdvanceHE: fee row dropped ({why}): {product[:60]!r} / {cat!r} / {price:g}")
        if not kept_rows:
            return []
        # Products compared WITHOUT their category tail: one product -> short labels ("Registration · Member"); several
        # products (per-day / per-date rows) -> every label names its product, the first row included.
        residuals = {cls._product_core(p).lower() for p, _c, _x in kept_rows}
        multi = len(residuals) > 1
        tiers, seen = [], set()
        for product, cat, price in kept_rows:
            early = bool(cls._EARLY_RE.search(cat + " " + product))
            cat_clean = cls._EARLY_RE.sub("", cat).strip(" -–")
            cat_clean = re.sub(r"\bticket\b", "", cat_clean, flags=re.I).strip(" -–") or cat
            cat_clean = re.sub(r"\s+", " ", cat_clean)
            if re.match(r"non[\s-]*member", cat_clean, re.I):
                cat_clean = "Non-Member"
            elif re.match(r"member", cat_clean, re.I) and len(cat_clean) <= 8:
                cat_clean = "Member"
            prod_part = cls._product_core(product)
            early_part = ["Early Bird"] if early else []
            label = " · ".join((["Registration", prod_part, cat_clean] if (multi and prod_part)
                                else ["Registration", cat_clean]) + early_part)
            if label in seen:
                # Same category sold under several products (per-date / per-cohort rows): name the product.
                label = " · ".join(["Registration", prod_part or product or cat_clean, cat_clean] + early_part)
                if label in seen:
                    continue
            seen.add(label)
            tiers.append({
                "tier_label": label, "price_gbp": price, "currency": "GBP",
                "is_early_bird": early, "early_bird_deadline": None,
                "evidence_text": re.sub(r"\s+", " ", f"{product} {cat} £{price:g}").strip()[:200],
            })
        return tiers

    _PROSE_FEE_RE = re.compile(
        r"(Early[\s-]*bird\s+)?(Non[\s-]*member|Member|Standard|Full)\s+(?:Ticket|Fee|Rate|Price)?\s*:\s*"
        r"£\s*([0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?)", re.I)

    @classmethod
    def _pricing_prose(cls, body_text: str, conf: Optional[dict] = None) -> List[Dict[str, Any]]:
        """Programme pages state fees in prose: 'Member Ticket: £6190
        Non-Member Ticket: £8235'. Only labelled Member/Non-Member style
        amounts are taken, never a bare £ in free text; each must also pass the ticket-price rules."""
        flat = re.sub(r"\s+", " ", body_text or "")
        tiers, seen = [], set()
        for early, cat, amt in cls._PROSE_FEE_RE.findall(flat):
            cat = "Non-Member" if cat.lower().startswith("non") else cat.title()
            label = " · ".join(["Registration", cat] + (["Early Bird"] if early else []))
            if label in seen:
                continue
            price = float(amt.replace(",", ""))
            ok, why = cls._ticket_row_ok("", cat + " Ticket", price, "", conf)
            if not ok:
                logger.info(f"AdvanceHE: prose fee dropped ({why}): {cat!r} {price:g}")
                continue
            seen.add(label)
            tiers.append({"tier_label": label, "price_gbp": price, "currency": "GBP",
                          "is_early_bird": bool(early), "early_bird_deadline": None,
                          "evidence_text": f"{cat} ticket: £{amt}"})
        return tiers

    def _soft_fields(
        self, title: str, main_html: str, llm_call: Callable[[str], Optional[str]],
    ) -> Dict[str, Any]:
        out: Dict[str, Any] = {}
        # Real prose = lines >= 80 chars outside the details/price block.
        sm = re.search(r"Event summary</h2>(.*?)</div>", main_html, re.DOTALL)
        summary = _clean(sm.group(1)) if sm else ""
        prose = ([summary] if len(summary) >= 30 else []) + [p for p in (_clean(x) for x in
                             re.findall(r"<p[ >].*?</p>", re.sub(r"<table.*?</table>", " ", main_html, flags=re.DOTALL),
                                        re.DOTALL))
                 if len(p) >= 60 and "£" not in p
                 and not re.match(r"(Published On|Book|Event (type|times|prices)|Home\b)", p)
                 and "cookie" not in p.lower()]
        text = " ".join(prose)[:3000]
        desc = None
        spec = None
        if len(summary) >= 30:
            desc = summary if len(summary) <= 400 else cut_at_sentence(summary, 400)
        elif len(text) >= 150:
            prompt = f"""Summarise one UK higher-education event. Respond with strict JSON only.

EVENT TITLE: {title}

PAGE TEXT:
{text}

{{"description": "30-50 word summary using only the text above" or null,
 "specialty": one of "Medical Education", "Leadership & Management" or a clinical specialty if the event is clinical}}"""
            raw = llm_call(prompt)
            if raw:
                m = re.search(r"\{.*\}", raw, re.DOTALL)
                if m:
                    try:
                        p = json.loads(m.group(0))
                        desc = (p.get("description") or None)
                        spec = (p.get("specialty") or None)
                    except Exception as e:
                        logger.warning(f"AdvanceHE soft-fields JSON parse failed: {e}")
        if not desc and prose:
            first = prose[0]
            desc = first if len(first) <= 400 else cut_at_sentence(first, 400)
        out["description"] = desc
        # Deterministic title rules win (keeps labels consistent across the
        # catalogue); the LLM only fills in when the title gives no signal.
        det = self._title_specialty(title, v2=self.specialty_v2_active())
        spec = det or spec or "Medical Education"
        out["specialty"] = spec
        return out

    @staticmethod
    def _title_specialty(title: str, v2: bool = False) -> Optional[str]:
        tl = (title or "").lower()
        if any(k in tl for k in _LEADERSHIP_KW):
            return "Leadership & Management"
        # fix wave 3 (M2): v2 only while the data contract is on for Advance HE (the caller passes specialty_v2_active());
        # contract off = the pre-Brief-F v1 call
        return classify_specialty(title, None, v2=v2)
