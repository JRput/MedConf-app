# extractors/structured.py
"""Structured data first (Brief F7): read the data a site already publishes in machine form.

`read_structured(base_url, page_url=None)` walks, in order:

    1. WordPress REST       /wp-json/wp/v2/types  -> event-like custom post types -> /wp-json/wp/v2/<rest_base>
    2. The Events Calendar  /wp-json/tribe/events/v1/events
    3. Feeds                <link rel=alternate> (RSS / Atom / iCal) on the page, the YourMembership
                            /resource/rss/events.rss path, common .ics paths
    4. schema.org Event     JSON-LD on `page_url` (@graph, arrays, nested offers, Place / VirtualLocation,
                            eventAttendanceMode)
    5. nothing found        -> `StructuredResult.use_html is True` ("read the HTML as before")

and returns the first source that yields events as NORMALISED dicts (see `NORMALISED_KEYS`):

    title, start, end (ISO as published; date-only stays date-only), start_date, end_date (YYYY-MM-DD),
    url, venue, address, city, country, online (True only for online-only), attendance_mode
    ('online' | 'in_person' | 'hybrid' | None), offers [{name, price, currency}], description (plain text),
    modified (last-modified when the source gives one), status, id, kind, extra {}

Rules this module keeps (the same as every fetch in the project):
  * network goes through the project's fetch path: `extractors.http_fetch.DEFAULT_HEADERS` (the default
    browser-style agent, NEVER a custom User-Agent) and its httpx client choice (`safe_fetch.SafeClient`
    in safe mode); only the `Accept` header is changed to ask for JSON / XML / iCal;
  * every URL, redirect hops included, is checked with `robots_gate.allowed` and spaced per host
    (`MIN_INTERVAL`, `robots_gate.pace` for Crawl-delay); hosts in `FORBIDDEN_HOSTS` (and the caller's
    `forbidden_hosts`) are never fetched;
  * explicit timeouts and a body size cap; a challenge page / 403 / 429 / 503 / 202 is reported as
    `blocked` and NOT retried, bypassed or fallen back to a browser;
  * pure parsers (`parse_*`) take text and never touch the network, so tests use saved fixtures.

Nothing here writes to the database, and no extractor imports it yet (migrations are a later ticket).
"""
from __future__ import annotations

import html as _html
import json
import re
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urljoin, urlparse
from xml.etree import ElementTree as ET

import httpx

import robots_gate
import safe_fetch
from logger import logger

from .http_fetch import DEFAULT_HEADERS

NORMALISED_KEYS = (
    "title", "start", "end", "start_date", "end_date", "url", "venue", "address", "city", "country",
    "online", "attendance_mode", "offers", "description", "modified", "status", "id", "kind", "extra",
)

# Hosts whose terms forbid automated access; never fetched by this module (same rule as an
# extractor's FORBIDDEN_HOSTS, enforced here as well so a caller cannot forget it).
FORBIDDEN_HOSTS: Tuple[str, ...] = ("dukpc.diabetes.org.uk",)

REQUEST_TIMEOUT = 20.0       # rationale: one slow API must not hold a nightly source past its 140 s budget
MIN_INTERVAL = 1.0           # rationale: <= 1 request per second per host (project politeness rule)
MAX_BODY_BYTES = 6_000_000   # rationale: a 100-item WP page with block markup is ~2 MB; 6 MB is a runaway
MAX_REDIRECTS = 4
TOTAL_TIMEOUT = 30.0         # rationale: the per-read timeout alone lets a host that trickles one byte every 19 s hold a fetch for minutes;
                             # 30 s is the whole budget of one fetch (all redirect hops + the body)
WP_PER_PAGE = 100
WP_MAX_PAGES = 3             # rationale: 300 newest items per type is plenty to judge / read an events type
TRIBE_PER_PAGE = 50
TRIBE_MAX_PAGES = 4
RSS_ITEM_CAP = 500

_ACCEPT_JSON = "application/json, */*;q=0.5"
_ACCEPT_XML = "application/rss+xml, application/atom+xml, text/calendar, application/xml;q=0.9, text/xml;q=0.9, */*;q=0.5"
_ACCEPT_HTML = DEFAULT_HEADERS["Accept"]

# WordPress core / plugin types that are never events.
_WP_BUILTIN = {
    "post", "page", "attachment", "nav_menu_item", "wp_block", "wp_template", "wp_template_part",
    "wp_global_styles", "wp_navigation", "wp_font_family", "wp_font_face", "revision", "customize_changeset",
    "oembed_cache", "user_request", "custom_css", "wp_pattern_category", "elementor_library", "e-landing-page",
    "acf-field-group", "acf-field", "shop_order", "product", "shop_coupon",
}
_EVENT_LIKE = re.compile(
    r"(?i)(^|[-_ ])(events?|conferences?|congress(?:es)?|meetings?|courses?|webinars?|workshops?|symposi(?:a|um)|"
    r"seminars?|programmes?|programs?|trainings?|masterclass(?:es)?|summits?|calendar)([-_ ]|$)")
_EVENT_LIKE_LOOSE = re.compile(r"(?i)event|conference|congress|webinar|workshop|symposi|masterclass|summit")
_NOT_EVENT_TYPE = re.compile(r"(?i)(^|[-_ ])(speakers?|sponsors?|exhibitors?|venues?|organi[sz]ers?|tickets?|"
                             r"orders?|attendees?|registrations?|categories|tags?|reports?|recordings?|minutes?)([-_ ]|$)")


# ── result types ────────────────────────────────────────────────────────────

@dataclass
class Resp:
    status: Optional[int] = None
    text: str = ""
    headers: Dict[str, str] = field(default_factory=dict)
    url: str = ""
    blocked: bool = False          # the site refused / challenged us (not "empty")
    refused: str = ""              # why we did not ask: 'robots' | 'forbidden_host' | 'bad_url' | 'private_host'
    error: str = ""                # transport error text


@dataclass
class StructuredResult:
    kind: str = "html"             # wp_rest | tribe | rss | ical | jsonld | html
    events: List[dict] = field(default_factory=list)
    endpoint: str = ""             # URL that yielded `events`
    use_html: bool = True          # True -> no usable structured data; read the HTML
    blocked: bool = False          # a probe was refused / challenged (see tried)
    tried: List[dict] = field(default_factory=list)   # [{kind, url, status, count, note}]
    total: Optional[int] = None    # the API's own total when it reports one


# ── fetch layer ─────────────────────────────────────────────────────────────

_last_hit: Dict[str, float] = {}


def reset() -> None:
    _last_hit.clear()


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def _is_forbidden(url: str, extra: Tuple[str, ...] = ()) -> bool:
    h = _host(url)
    return any(h == f or h.endswith("." + f) for f in (*FORBIDDEN_HOSTS, *(x.lower() for x in extra)))


def _space(url: str) -> None:
    """<= 1 request/second per host (+ the host's Crawl-delay, capped by robots_gate)."""
    h = _host(url)
    last = _last_hit.get(h)
    if last is not None:
        wait = MIN_INTERVAL - (time.monotonic() - last)
        if wait > 0:
            time.sleep(wait)
    robots_gate.pace(url)
    _last_hit[h] = time.monotonic()


def _private_host(url: str) -> bool:
    """True when the host is localhost, an IP literal or resolves to a non-public address (loopback, RFC 1918, link-local, ...).
    Applied to EVERY hop, including URLs the site itself supplied (next_rest_url, rest_root, feed alternates, redirects) - a
    hostile page must not point the nightly runner at its own network (security review V1b L4). A host that does not resolve at
    all is let through: the fetch then fails on its own and nothing was reached."""
    ok, why = safe_fetch.check_url_safe(url)
    return (not ok) and why not in ("unresolvable host", "scheme not http/https", "no hostname", "no url", "unparseable url")


class Fetcher:
    """GET with the project's default headers, robots gate, spacing, private-address refusal and redirects checked hop by hop,
    all inside one wall-clock deadline (`total_timeout`)."""

    def __init__(self, forbidden_hosts: Tuple[str, ...] = (), check_robots: bool = True,
                 timeout: float = REQUEST_TIMEOUT, total_timeout: float = TOTAL_TIMEOUT):
        self.forbidden_hosts = tuple(forbidden_hosts)
        self.check_robots = check_robots
        self.timeout = timeout
        self.total_timeout = total_timeout

    def _refuse(self, url: str) -> str:
        p = urlparse(url)
        if p.scheme not in ("http", "https") or not p.netloc:
            return "bad_url"
        if _is_forbidden(url, self.forbidden_hosts):
            return "forbidden_host"
        if _private_host(url):
            return "private_host"
        if self.check_robots and not robots_gate.allowed(url):
            return "robots"
        return ""

    def get(self, url: str, accept: str = _ACCEPT_HTML) -> Resp:
        headers = {**DEFAULT_HEADERS, "Accept": accept}      # default agent; only Accept differs
        cur = url
        deadline = time.monotonic() + self.total_timeout
        for _hop in range(MAX_REDIRECTS + 1):
            why = self._refuse(cur)
            if why:
                logger.info(f"structured: not fetching {cur} ({why})")
                return Resp(url=cur, refused=why)
            if time.monotonic() >= deadline:
                return Resp(url=cur, error="deadline")
            _space(cur)
            try:
                if safe_fetch.enabled():
                    with safe_fetch.SafeClient(timeout=self.timeout) as c:
                        r = c.get(cur)
                    return self._finish(cur, r.status_code, r.text, {})
                with httpx.Client(timeout=self.timeout, follow_redirects=False, headers=headers) as c:
                    with c.stream("GET", cur) as r:
                        if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                            cur = urljoin(cur, r.headers["location"])
                            continue
                        chunks, size = [], 0
                        for ch in r.iter_bytes():
                            size += len(ch)
                            if size > MAX_BODY_BYTES:
                                return Resp(status=r.status_code, url=cur, error="body too large")
                            if time.monotonic() >= deadline:
                                logger.warning(f"structured: GET {cur} exceeded the {self.total_timeout:.0f} s deadline")
                                return Resp(status=r.status_code, url=cur, error="deadline")
                            chunks.append(ch)
                        enc = r.encoding or "utf-8"
                        text = b"".join(chunks).decode(enc, errors="replace")
                        return self._finish(cur, r.status_code, text, dict(r.headers))
            except Exception as e:  # noqa: BLE001
                logger.warning(f"structured: GET {cur} failed: {type(e).__name__}")
                return Resp(url=cur, error=type(e).__name__)
        return Resp(url=cur, error="too many redirects")

    @staticmethod
    def _finish(url: str, status: int, text: str, headers: Dict[str, str]) -> Resp:
        hdr = {k.lower(): v for k, v in headers.items()}
        # A JSON/XML body is legitimately short; only the status and challenge markers decide "blocked".
        blocked = status in (403, 429, 503, 202) or (status == 200 and _challenge_marker(text))
        return Resp(status=status, text=text, headers=hdr, url=url, blocked=blocked)


def _challenge_marker(text: str) -> bool:
    from browser import looks_like_challenge
    head = (text or "").lstrip()[:1]
    if head in ("{", "[", "<") and not re.match(r"(?i)<!doctype html|<html", (text or "").lstrip()[:20]):
        return False                      # JSON / XML / iCal bodies are never a challenge page
    return bool(looks_like_challenge(text))


# ── small helpers ───────────────────────────────────────────────────────────

def _txt(v: Any) -> str:
    return v.strip() if isinstance(v, str) else ""


def _part(v: Any) -> str:
    """A location part, or '' when it is only punctuation (JSON-LD generators emit ',' for an empty address)."""
    t = _txt(v)
    return t if re.search(r"\w", t) else ""


def html_to_text(fragment: str) -> str:
    if not fragment:
        return ""
    t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", fragment)
    t = re.sub(r"(?i)<br\s*/?>|</(p|li|tr|div|h[1-6]|ul|ol|table)>", "\n", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = _html.unescape(t).replace("\xa0", " ")
    lines = [re.sub(r"[ \t\r]+", " ", ln).strip() for ln in t.split("\n")]
    return "\n".join(ln for ln in lines if ln)


def _as_list(v: Any) -> list:
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def _date_part(s: Optional[str]) -> Optional[str]:
    if not s:
        return None
    m = re.match(r"\s*(\d{4})-(\d{2})-(\d{2})", s)
    if not m:
        return None
    try:
        date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"


def _norm_iso(s: Any) -> Optional[str]:
    """ISO-ish string as published ('2026-12-08 09:00:00' -> '2026-12-08T09:00:00'); None when not a date."""
    if not isinstance(s, str) or not _date_part(s):
        return None
    s = s.strip()
    return re.sub(r"^(\d{4}-\d{2}-\d{2}) (?=\d)", r"\1T", s)


def _price(v: Any) -> Optional[float]:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "")
    if not s:
        return None
    if re.fullmatch(r"(?i)free|no charge|complimentary", s):
        return 0.0
    m = re.fullmatch(r"[^\d-]*(-?\d+(?:\.\d+)?)[^\d]*", s)
    return float(m.group(1)) if m else None


_SYMBOL_CODE = {"£": "GBP", "€": "EUR", "$": "USD", "US$": "USD", "A$": "AUD", "C$": "CAD", "CHF": "CHF", "HK$": "HKD", "S$": "SGD"}


def _currency(v: Any) -> Optional[str]:
    s = _txt(v)
    if not s:
        return None
    if re.fullmatch(r"[A-Za-z]{3}", s):
        return s.upper()
    return _SYMBOL_CODE.get(s)


def _blank_event(kind: str) -> dict:
    return {"title": None, "start": None, "end": None, "start_date": None, "end_date": None, "url": None,
            "venue": None, "address": None, "city": None, "country": None, "online": None,
            "attendance_mode": None, "offers": [], "description": None, "modified": None, "status": None,
            "id": None, "kind": kind, "extra": {}}


def _finish_event(ev: dict) -> dict:
    ev["start_date"] = ev["start_date"] or _date_part(ev["start"])
    ev["end_date"] = ev["end_date"] or _date_part(ev["end"])
    return ev


# ── schema.org Event JSON-LD ────────────────────────────────────────────────

_LD_RE = re.compile(r"<script\b[^>]*type\s*=\s*[\"']?application/(?:ld\+json|json\+ld)[\"']?[^>]*>(.*?)</script>",
                    re.I | re.S)
_ATTENDANCE = (("online", "onlineeventattendancemode"), ("in_person", "offlineeventattendancemode"),
               ("hybrid", "mixedeventattendancemode"))


def _ld_blocks(html: str) -> List[Any]:
    out = []
    for raw in _LD_RE.findall(html or ""):
        raw = raw.strip()
        raw = re.sub(r"^<!--|-->$", "", raw).strip()
        raw = re.sub(r"^//<!\[CDATA\[|//\]\]>$|^<!\[CDATA\[|\]\]>$", "", raw).strip()
        if not raw:
            continue
        try:
            out.append(json.loads(raw, strict=False))
        except ValueError:
            try:
                out.append(json.loads(_html.unescape(raw), strict=False))
            except ValueError:
                logger.debug("structured: unparseable JSON-LD block skipped")
    return out


def _is_event_type(t: Any) -> bool:
    return any(isinstance(x, str) and re.search(r"(?i)(^|[:/#])\w*Event$", x) and not re.search(r"(?i)series$", x)
               for x in _as_list(t))


def _walk_ld(node: Any, out: List[dict], depth: int = 0, seen: Optional[set] = None) -> None:
    if depth > 8:
        return
    seen = seen if seen is not None else set()
    if isinstance(node, list):
        for x in node:
            _walk_ld(x, out, depth + 1, seen)
        return
    if not isinstance(node, dict):
        return
    if id(node) in seen:
        return
    seen.add(id(node))
    if _is_event_type(node.get("@type")):
        out.append(node)
    for key in ("@graph", "itemListElement", "item", "subEvent", "subEvents", "event", "events", "mainEntity",
                "mainEntityOfPage", "hasPart"):
        if key in node:
            _walk_ld(node[key], out, depth + 1, seen)


def _ld_place(loc: Any) -> dict:
    """location (Place / VirtualLocation / PostalAddress / string / list) -> {venue,address,city,country,virtual}."""
    res = {"venue": None, "address": None, "city": None, "country": None, "virtual": False, "virtual_url": None,
           "region": None, "postcode": None}
    for item in _as_list(loc):
        if isinstance(item, str):
            if res["venue"] is None and _part(item):
                res["venue"] = item.strip()
            continue
        if not isinstance(item, dict):
            continue
        types = [str(t).lower() for t in _as_list(item.get("@type"))]
        if any(t.endswith("virtuallocation") for t in types):
            res["virtual"] = True
            res["virtual_url"] = _txt(item.get("url")) or _txt(item.get("name")) or None
            continue
        if res["venue"] is None and _part(item.get("name")):
            res["venue"] = _part(item["name"])
        addr = item.get("address", item if any(t.endswith("postaladdress") for t in types) else None)
        for a in _as_list(addr):
            if isinstance(a, str):
                res["address"] = res["address"] or (_part(a) or None)
            elif isinstance(a, dict):
                res["address"] = res["address"] or _part(a.get("streetAddress")) or None
                res["city"] = res["city"] or _part(a.get("addressLocality")) or None
                res["region"] = res["region"] or _part(a.get("addressRegion")) or None
                res["postcode"] = res["postcode"] or _part(a.get("postalCode")) or None
                c = a.get("addressCountry")
                if isinstance(c, dict):
                    c = c.get("name") or c.get("@id")
                res["country"] = res["country"] or (_part(c) or None)
    return res


def _ld_offers(node: Any) -> List[dict]:
    out: List[dict] = []
    for o in _as_list(node):
        if not isinstance(o, dict):
            continue
        nested = o.get("offers")
        if nested:                                   # AggregateOffer.offers / Offer wrapping Offers
            out.extend(_ld_offers(nested))
            continue
        types = [str(t).lower() for t in _as_list(o.get("@type"))]
        cur = _currency(o.get("priceCurrency"))
        spec = o.get("priceSpecification")
        for sp in _as_list(spec):
            if isinstance(sp, dict):
                cur = cur or _currency(sp.get("priceCurrency"))
                if o.get("price") is None and sp.get("price") is not None:
                    o = {**o, "price": sp.get("price")}
        price = _price(o.get("price"))
        if price is None and any(t.endswith("aggregateoffer") for t in types):
            price = _price(o.get("lowPrice"))
        if price is None and not _txt(o.get("name")):
            continue
        item = {"name": _txt(o.get("name")) or _txt(o.get("category")) or None, "price": price, "currency": cur}
        if o.get("highPrice") is not None and _price(o.get("highPrice")) is not None:
            item["high_price"] = _price(o.get("highPrice"))
        for src, dst in (("validFrom", "valid_from"), ("validThrough", "valid_through"), ("availability", "availability")):
            if o.get(src):
                item[dst] = str(o[src]).rsplit("/", 1)[-1] if src == "availability" else str(o[src])
        out.append(item)
    return out


def _ld_status(s: Any) -> Optional[str]:
    t = _txt(s).rsplit("/", 1)[-1].lower().replace("event", "")
    return {"scheduled": "scheduled", "cancelled": "cancelled", "postponed": "postponed",
            "rescheduled": "rescheduled", "movedonline": "moved_online"}.get(t)


def normalise_ld_event(node: dict, page_url: str = "") -> dict:
    ev = _blank_event("jsonld")
    ev["title"] = html_to_text(_txt(node.get("name")) or _txt(node.get("headline"))) or None
    ev["start"] = _norm_iso(node.get("startDate"))
    ev["end"] = _norm_iso(node.get("endDate"))
    url = _txt(node.get("url")) or _txt(node.get("@id"))
    ev["url"] = urljoin(page_url, url) if url else (page_url or None)
    ev["id"] = _txt(node.get("@id")) or None
    pl = _ld_place(node.get("location"))
    ev["venue"], ev["address"], ev["city"], ev["country"] = pl["venue"], pl["address"], pl["city"], pl["country"]
    if pl["region"]:
        ev["extra"]["region"] = pl["region"]
    if pl["postcode"]:
        ev["extra"]["postcode"] = pl["postcode"]
    if pl["virtual_url"]:
        ev["extra"]["virtual_url"] = pl["virtual_url"]
    mode_raw = _txt(node.get("eventAttendanceMode")).rsplit("/", 1)[-1].lower()
    mode = next((m for m, k in _ATTENDANCE if mode_raw == k), None)
    if mode is None:
        if pl["virtual"] and (pl["venue"] or pl["city"] or pl["address"]):
            mode = "hybrid"
        elif pl["virtual"]:
            mode = "online"
    ev["attendance_mode"] = mode
    ev["online"] = True if mode == "online" else (False if mode in ("in_person", "hybrid") else None)
    ev["offers"] = _ld_offers(node.get("offers"))
    ev["description"] = html_to_text(_txt(node.get("description"))) or None
    ev["modified"] = _txt(node.get("dateModified")) or None
    ev["status"] = _ld_status(node.get("eventStatus"))
    return _finish_event(ev)


def parse_jsonld_events(html: str, page_url: str = "") -> List[dict]:
    """All schema.org Event nodes on a page (any nesting, any Event subtype), normalised and de-duplicated."""
    nodes: List[dict] = []
    for blk in _ld_blocks(html):
        _walk_ld(blk, nodes)
    out, seen = [], set()
    for n in nodes:
        ev = normalise_ld_event(n, page_url)
        key = (ev["title"], ev["start"], ev["url"])
        if key in seen:
            continue
        seen.add(key)
        out.append(ev)
    return out


# ── WordPress REST ──────────────────────────────────────────────────────────

def parse_wp_types(data: Any) -> List[dict]:
    """/wp-json/wp/v2/types -> event-like custom post types [{slug, rest_base, name}] (built-ins dropped)."""
    out = []
    if not isinstance(data, dict):
        return out
    for slug, t in data.items():
        if not isinstance(t, dict) or slug in _WP_BUILTIN:
            continue
        rest_base = _txt(t.get("rest_base")) or slug
        if "(?P<" in rest_base or "/" in rest_base:        # sub-resources such as font-faces
            continue
        name = _txt(t.get("name"))
        hay = " ".join((slug, rest_base, name))
        if _NOT_EVENT_TYPE.search(slug) or _NOT_EVENT_TYPE.search(rest_base):
            continue
        if _EVENT_LIKE.search(hay) or _EVENT_LIKE_LOOSE.search(slug + " " + rest_base):
            out.append({"slug": slug, "rest_base": rest_base, "name": name})
    return out


_WP_DATE_KEYS = re.compile(r"(?i)(^|[_-])(start|begin|from)([_-]?(date|time|datetime|at))?$|^(event[_-]?)?(start|date)(s)?$")
_WP_END_KEYS = re.compile(r"(?i)(^|[_-])(end|to|finish)([_-]?(date|time|datetime|at))?$|^event[_-]?end")


def _wp_meta_dates(item: dict) -> Tuple[Optional[str], Optional[str], dict]:
    """Start/end taken from `acf` / `meta` custom-field dicts when their keys say start/end and values are dates."""
    start = end = None
    found: dict = {}
    for container in ("acf", "meta", "metadata"):
        d = item.get(container)
        if not isinstance(d, dict):
            continue
        for k, v in d.items():
            s = None
            if isinstance(v, str):
                s = _norm_iso(v)
                if s is None and re.fullmatch(r"\d{8}", v):
                    s = f"{v[:4]}-{v[4:6]}-{v[6:]}" if _date_part(f"{v[:4]}-{v[4:6]}-{v[6:]}") else None
            if not s:
                continue
            if _WP_END_KEYS.search(k):
                end = end or s
                found[f"{container}.{k}"] = s
            elif _WP_DATE_KEYS.search(k):
                start = start or s
                found[f"{container}.{k}"] = s
    return start, end, found


def _custom_type_slugs(data: Any) -> List[str]:
    """Every non-built-in post type slug (what the site registers, event-like or not)."""
    if not isinstance(data, dict):
        return []
    return sorted(k for k in data if k not in _WP_BUILTIN and isinstance(data[k], dict))


def normalise_wp_item(item: dict, type_slug: str = "") -> dict:
    ev = _blank_event("wp_rest")
    title = item.get("title")
    ev["title"] = html_to_text(title.get("rendered") if isinstance(title, dict) else _txt(title)) or None
    ev["url"] = _txt(item.get("link")) or None
    ev["id"] = str(item["id"]) if item.get("id") is not None else None
    mg = _txt(item.get("modified_gmt"))
    ev["modified"] = (mg + "Z") if mg else (_txt(item.get("modified")) or None)
    ev["status"] = _txt(item.get("status")) or None
    content = item.get("content")
    content_html = content.get("rendered") if isinstance(content, dict) else ""
    excerpt = item.get("excerpt")
    excerpt_html = excerpt.get("rendered") if isinstance(excerpt, dict) else ""
    ev["description"] = html_to_text(excerpt_html or content_html) or None
    start, end, found = _wp_meta_dates(item)
    ev["start"], ev["end"] = start, end
    ev["extra"] = {"type": type_slug, "content_html": content_html or "", "published": _txt(item.get("date")) or None,
                   "date_fields": found, "acf": item.get("acf") if isinstance(item.get("acf"), dict) else None}
    return _finish_event(ev)


# ── The Events Calendar (Tribe) ─────────────────────────────────────────────

def parse_tribe(data: Any) -> Tuple[List[dict], Optional[int], Optional[str]]:
    """/wp-json/tribe/events/v1/events -> (events, total_pages, next_rest_url)."""
    if not isinstance(data, dict):
        return [], None, None
    out = []
    for e in data.get("events") or []:
        if not isinstance(e, dict):
            continue
        ev = _blank_event("tribe")
        ev["title"] = html_to_text(_txt(e.get("title"))) or None
        ev["start"], ev["end"] = _norm_iso(e.get("start_date")), _norm_iso(e.get("end_date"))
        if e.get("all_day") is True:
            ev["start"], ev["end"] = _date_part(ev["start"]), _date_part(ev["end"])
        ev["url"] = _txt(e.get("url")) or None
        ev["id"] = str(e["id"]) if e.get("id") is not None else None
        ev["modified"] = _txt(e.get("modified_utc")) or _txt(e.get("modified")) or None
        ev["status"] = _txt(e.get("status")) or None
        v = e.get("venue")
        if isinstance(v, dict):            # an event with no venue serialises as []
            ev["venue"] = html_to_text(_txt(v.get("venue"))) or None
            ev["address"] = _txt(v.get("address")) or None
            ev["city"] = _txt(v.get("city")) or None
            ev["country"] = _txt(v.get("country")) or None
            if v.get("stateprovince") or v.get("province"):
                ev["extra"]["region"] = _txt(v.get("stateprovince") or v.get("province"))
            if v.get("zip"):
                ev["extra"]["postcode"] = _txt(v["zip"])
        cost, cd = _txt(e.get("cost")), e.get("cost_details") if isinstance(e.get("cost_details"), dict) else {}
        cur = _currency(cd.get("currency_code")) or _currency(cd.get("currency_symbol")) \
            or _currency(_txt(e.get("cost"))[:1] if _txt(e.get("cost"))[:1] in _SYMBOL_CODE else None)
        values = [v2 for v2 in _as_list(cd.get("values")) if v2 not in (None, "")]
        for val in values:
            p = _price(val)
            if p is not None:
                ev["offers"].append({"name": None, "price": p, "currency": cur})
        if not ev["offers"] and cost:
            p = _price(cost)
            if p is not None:
                ev["offers"].append({"name": None, "price": p, "currency": cur})
        ev["description"] = html_to_text(_txt(e.get("description")) or _txt(e.get("excerpt"))) or None
        site = _txt(e.get("website"))
        ev["extra"].update({"website": site or None, "cost": cost or None,
                            "categories": [c.get("name") for c in _as_list(e.get("categories")) if isinstance(c, dict)],
                            "description_html": _txt(e.get("description"))})
        blob = " ".join([ev["title"] or "", ev["venue"] or ""])
        if re.search(r"(?i)\b(online|virtual|webinar|zoom|teams)\b", blob) and not ev["city"]:
            ev["attendance_mode"], ev["online"] = "online", True
        elif ev["city"] or ev["venue"]:
            ev["attendance_mode"], ev["online"] = "in_person", False
        out.append(_finish_event(ev))
    tp = data.get("total_pages")
    return out, (int(tp) if isinstance(tp, (int, str)) and str(tp).isdigit() else None), _txt(data.get("next_rest_url")) or None


# ── RSS / Atom ──────────────────────────────────────────────────────────────

def _xml_prolog_has_doctype(text: str) -> bool:
    """True when the prolog (everything before the first element) holds a DOCTYPE / any other `<!` declaration, or is not
    well-formed enough to tell. Walks the prolog token by token (XML declaration, processing instructions, comments,
    whitespace) instead of looking at the first N characters, so a long comment cannot push a DOCTYPE out of sight
    (security review V1b L3)."""
    pos, n = 0, len(text)
    while pos < n:
        ch = text[pos]
        if ch in " \t\r\n\ufeff":
            pos += 1
        elif text.startswith("<?", pos):
            end = text.find("?>", pos + 2)
            if end < 0:
                return True
            pos = end + 2
        elif text.startswith("<!--", pos):
            end = text.find("-->", pos + 4)
            if end < 0:
                return True
            pos = end + 3
        elif text.startswith("<!", pos):
            return True                                  # DOCTYPE (or ENTITY / anything else declared up front)
        elif ch == "<":
            return False                                 # the first element: the prolog is clean
        else:
            return True                                  # text before the root element: not XML
    return True


def _safe_xml(text: str) -> Optional[ET.Element]:
    """Parse untrusted XML; refuse DOCTYPE / ENTITY declarations (billion-laughs, XXE) anywhere in the prolog."""
    head = (text or "").lstrip("\ufeff \t\r\n")
    if not head or _xml_prolog_has_doctype(head):
        return None
    try:
        return ET.fromstring(head)
    except ET.ParseError:
        return None


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower() if isinstance(tag, str) else ""


def _child_text(el: ET.Element, *names: str) -> Optional[str]:
    for c in el:
        if _local(c.tag) in names and (c.text or "").strip():
            return c.text.strip()
    return None


def _rfc_date(s: Optional[str]) -> Optional[str]:
    if not s:
        return None
    try:
        d = parsedate_to_datetime(s)
        return d.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        return _norm_iso(s)


def parse_rss(text: str, feed_url: str = "") -> List[dict]:
    """RSS 2.0 / Atom -> events.

    The item date is the EVENT start only on feeds known to carry it (YourMembership 'Community Calendar':
    pubDate is the start, midnight US time = 05:00 GMT, so only the date is kept) or when the item has an explicit
    start element (ev:startdate / xCal dtstart / event:startdate). On any other feed pubDate is the
    publication time and goes to `extra['published']`, `start` stays None."""
    root = _safe_xml(text)
    if root is None:
        return []
    channel_title = ""
    for c in root.iter():
        if _local(c.tag) in ("title",) and (c.text or "").strip():
            channel_title = c.text.strip()
            break
    ym = "resource/rss/events" in (feed_url or "") or channel_title.lower() == "community calendar"
    items = [e for e in root.iter() if _local(e.tag) in ("item", "entry")][:RSS_ITEM_CAP]
    out = []
    for it in items:
        ev = _blank_event("rss")
        ev["title"] = html_to_text(_child_text(it, "title") or "") or None
        link = _child_text(it, "link")
        if not link:                                         # Atom
            for c in it:
                if _local(c.tag) == "link" and c.attrib.get("href") and c.attrib.get("rel", "alternate") == "alternate":
                    link = c.attrib["href"]
                    break
        ev["url"] = urljoin(feed_url, link) if link else None
        ev["id"] = _child_text(it, "guid", "id")
        desc = _child_text(it, "description", "summary", "content", "encoded")
        ev["description"] = html_to_text(desc or "") or None
        pub = _child_text(it, "pubdate", "published", "updated", "date")
        explicit_start = _child_text(it, "startdate", "dtstart", "start")
        explicit_end = _child_text(it, "enddate", "dtend", "end")
        ev["modified"] = _rfc_date(_child_text(it, "updated"))
        if explicit_start:
            ev["start"], ev["end"] = _norm_iso(explicit_start) or _rfc_date(explicit_start), \
                _norm_iso(explicit_end) or _rfc_date(explicit_end)
        elif pub and ym:
            d = _rfc_date(pub)
            ev["start"] = _date_part(d)
            ev["extra"]["start_from"] = "pubDate"
        elif pub:
            ev["extra"]["published"] = _rfc_date(pub)
        cats = [(c.text or "").strip() for c in it if _local(c.tag) == "category" and (c.text or "").strip()]
        if cats:
            ev["extra"]["categories"] = cats
        out.append(_finish_event(ev))
    return out


# ── iCal ────────────────────────────────────────────────────────────────────

def _ical_unescape(s: str) -> str:
    return re.sub(r"\\([nN,;\\])", lambda m: "\n" if m.group(1) in "nN" else m.group(1), s)


def _ical_dt(value: str, params: Dict[str, str], is_end: bool = False) -> Optional[str]:
    v = value.strip()
    m = re.fullmatch(r"(\d{4})(\d{2})(\d{2})(?:T(\d{2})(\d{2})(\d{2})?(Z)?)?", v)
    if not m:
        return None
    y, mo, d, hh, mi, ss, z = m.groups()
    try:
        day = date(int(y), int(mo), int(d))
    except ValueError:
        return None
    if hh is None:                                           # DATE value; DTEND is exclusive (RFC 5545 3.8.2.2)
        if is_end:
            day = day - timedelta(days=1)
        return day.isoformat()
    return f"{day.isoformat()}T{hh}:{mi}:{ss or '00'}{'Z' if z else ''}"


def parse_ical(text: str) -> List[dict]:
    """VEVENTs of an iCalendar feed. Line folding, TEXT escapes, VALUE=DATE (exclusive DTEND) handled."""
    if not text or "BEGIN:VCALENDAR" not in text[:4000].upper() and "BEGIN:VEVENT" not in text.upper():
        return []
    lines: List[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    out, cur = [], None
    for ln in lines:
        u = ln.strip().upper()
        if u == "BEGIN:VEVENT":
            cur = {}
            continue
        if u == "END:VEVENT":
            if cur is not None:
                out.append(cur)
            cur = None
            continue
        if cur is None or ":" not in ln:
            continue
        head, _, value = ln.partition(":")
        name, *plist = head.split(";")
        params = {p.split("=", 1)[0].upper(): p.split("=", 1)[1] for p in plist if "=" in p}
        cur.setdefault(name.upper(), (value, params))
    events = []
    for c in out:
        ev = _blank_event("ical")
        g = lambda k: c[k][0] if k in c else None   # noqa: E731
        ev["title"] = _ical_unescape(g("SUMMARY") or "").strip() or None
        if "DTSTART" in c:
            ev["start"] = _ical_dt(*c["DTSTART"])
        if "DTEND" in c:
            ev["end"] = _ical_dt(c["DTEND"][0], c["DTEND"][1], is_end=True)
        ev["url"] = (g("URL") or "").strip() or None
        ev["id"] = (g("UID") or "").strip() or None
        loc = _ical_unescape(g("LOCATION") or "").strip()
        ev["venue"] = loc or None
        ev["description"] = html_to_text(_ical_unescape(g("DESCRIPTION") or "")) or None
        ev["modified"] = _ical_dt(g("LAST-MODIFIED") or "", {}) if g("LAST-MODIFIED") else None
        st = (g("STATUS") or "").strip().lower()
        ev["status"] = {"confirmed": "scheduled", "cancelled": "cancelled", "tentative": "tentative"}.get(st)
        cats = _ical_unescape(g("CATEGORIES") or "").strip()
        if cats:
            ev["extra"]["categories"] = [x.strip() for x in cats.split(",") if x.strip()]
        if re.search(r"(?i)\b(online|virtual|webinar|zoom|teams)\b", loc):
            ev["attendance_mode"], ev["online"] = "online", True
        events.append(_finish_event(ev))
    return events


# ── discovery of feeds on a page ────────────────────────────────────────────

_LINK_TAG_RE = re.compile(r"<link\b[^>]*>", re.I)
_ATTR_RE = re.compile(r"""([a-zA-Z:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""")
_ANCHOR_FEED_RE = re.compile(r"""href\s*=\s*["']([^"']*(?:\.ics|[?&]ical=1|[?&]outlook-ical=1|webcal:|/ical/?|/feed/?)(?:[?#][^"']*)?)["']""", re.I)


def find_alternates(html: str, page_url: str) -> Dict[str, List[str]]:
    """{'rss': [...], 'atom': [...], 'ical': [...], 'rest_root': [...]} from <link rel=...> and obvious anchors."""
    found: Dict[str, List[str]] = {"rss": [], "atom": [], "ical": [], "rest_root": []}

    def add(kind: str, href: str) -> None:
        href = urljoin(page_url, _html.unescape(href.strip()).replace("webcal://", "https://").replace("webcal:", "https:"))
        if href not in found[kind]:
            found[kind].append(href)

    for tag in _LINK_TAG_RE.findall(html or ""):
        attrs = {m.group(1).lower(): (m.group(2) if m.group(2) is not None else m.group(3)) for m in _ATTR_RE.finditer(tag)}
        rel, typ, href = (attrs.get("rel") or "").lower(), (attrs.get("type") or "").lower(), attrs.get("href")
        if not href:
            continue
        if "api.w.org" in rel:
            add("rest_root", href)
        elif "alternate" in rel:
            if "rss" in typ:
                add("rss", href)
            elif "atom" in typ:
                add("atom", href)
            elif "calendar" in typ or typ.endswith("ics"):
                add("ical", href)
    for href in _ANCHOR_FEED_RE.findall(html or ""):
        if re.search(r"(?i)\.ics|ical|webcal", href):
            add("ical", href)
    return found


# ── orchestration ───────────────────────────────────────────────────────────

def _origin(url: str) -> str:
    p = urlparse(url)
    return f"{p.scheme}://{p.netloc}"


def _json(resp: Resp) -> Any:
    if resp.status != 200 or not resp.text:
        return None
    try:
        return json.loads(resp.text)
    except ValueError:
        return None


def _note(tried: List[dict], kind: str, url: str, resp: Optional[Resp], count: int = 0, note: str = "") -> None:
    tried.append({"kind": kind, "url": url, "status": resp.status if resp else None, "count": count,
                  "note": note or (("refused:" + resp.refused) if resp and resp.refused else
                                   ("blocked" if resp and resp.blocked else (resp.error if resp and resp.error else "")))})


def read_wp_rest(origin: str, fetcher: Fetcher, tried: List[dict], rest_root: Optional[str] = None,
                 max_pages: int = WP_MAX_PAGES) -> Tuple[List[dict], Dict[str, Any]]:
    """Walk event-like custom post types. Returns (events, info{types, totals})."""
    root = (rest_root or origin + "/wp-json/").rstrip("/") + "/"
    url = root + "wp/v2/types"
    r = fetcher.get(url, _ACCEPT_JSON)
    types = parse_wp_types(_json(r))
    _note(tried, "wp_types", url, r, len(types))
    info: Dict[str, Any] = {"types": types, "totals": {}, "custom_types": _custom_type_slugs(_json(r))}
    if not types:
        return [], info
    events: List[dict] = []
    for t in types:
        got = 0
        for page in range(1, max_pages + 1):
            u = f"{root}wp/v2/{t['rest_base']}?per_page={WP_PER_PAGE}&page={page}&orderby=date&order=desc"
            rr = fetcher.get(u, _ACCEPT_JSON)
            data = _json(rr)
            if not isinstance(data, list):
                _note(tried, "wp_rest", u, rr, 0)
                break
            items = [normalise_wp_item(i, t["slug"]) for i in data if isinstance(i, dict)]
            events.extend(items)
            got += len(items)
            total = rr.headers.get("x-wp-total")
            if total and total.isdigit():
                info["totals"][t["slug"]] = int(total)
            _note(tried, "wp_rest", u, rr, len(items))
            tp = rr.headers.get("x-wp-totalpages")
            if len(items) < WP_PER_PAGE or (tp and tp.isdigit() and page >= int(tp)):
                break
    return events, info


def read_tribe(origin: str, fetcher: Fetcher, tried: List[dict], max_pages: int = TRIBE_MAX_PAGES) -> Tuple[List[dict], Optional[int]]:
    events: List[dict] = []
    total = None
    url = f"{origin}/wp-json/tribe/events/v1/events?per_page={TRIBE_PER_PAGE}&start_date=" + date.today().isoformat()
    for _ in range(max_pages):
        r = fetcher.get(url, _ACCEPT_JSON)
        evs, _tp, nxt = parse_tribe(_json(r))
        d = _json(r)
        if isinstance(d, dict) and d.get("total") is not None and total is None:
            total = int(d["total"]) if str(d["total"]).isdigit() else None
        _note(tried, "tribe", url, r, len(evs))
        events.extend(evs)
        if not nxt or not evs:
            break
        url = nxt
    return events, total


def _read_feed(url: str, fetcher: Fetcher, tried: List[dict], kind_hint: str) -> List[dict]:
    r = fetcher.get(url, _ACCEPT_XML)
    evs: List[dict] = []
    if r.status == 200 and r.text:
        if "BEGIN:VCALENDAR" in r.text[:2000] or "BEGIN:VEVENT" in r.text[:5000]:
            evs = parse_ical(r.text)
        else:
            evs = parse_rss(r.text, r.url or url)
    _note(tried, kind_hint, url, r, len(evs))
    return evs


_YM_RSS_PATH = "/resource/rss/events.rss"
_COMMON_ICAL = ("/?ical=1", "/events/?ical=1", "/calendar.ics", "/events.ics", "/events/ical/")


def read_structured(base_url: str, page_url: Optional[str] = None, *, fetcher: Optional[Fetcher] = None,
                    forbidden_hosts: Tuple[str, ...] = (), page_html: Optional[str] = None,
                    probe_common_paths: bool = False, order: Tuple[str, ...] = ("wp_rest", "tribe", "feed", "jsonld")) -> StructuredResult:
    """Return the first structured source that yields events; `use_html` True when none does.

    `base_url`  site origin (any URL on the host); `page_url` the listing / event page for <link rel=alternate>
    and JSON-LD (defaults to base_url); `page_html` pre-fetched HTML of `page_url` (saves a request).
    `probe_common_paths` additionally tries the YourMembership RSS path and common .ics paths (the census sets it).
    Never raises; a refusal or block is recorded in `.tried` / `.blocked` and never retried."""
    f = fetcher or Fetcher(forbidden_hosts=forbidden_hosts)
    origin = _origin(base_url)
    page_url = page_url or base_url
    tried: List[dict] = []
    res = StructuredResult(tried=tried)
    html = page_html
    alts: Dict[str, List[str]] = find_alternates(page_html, page_url) if page_html else \
        {"rss": [], "atom": [], "ical": [], "rest_root": []}

    def need_page() -> str:
        nonlocal html, alts
        if html is None:
            r = f.get(page_url, _ACCEPT_HTML)
            _note(tried, "page", page_url, r, 0)
            html = r.text if r.status == 200 else ""
            if r.blocked:
                res.blocked = True
        alts = find_alternates(html, page_url)
        return html

    def done(kind: str, events: List[dict], endpoint: str, total: Optional[int] = None) -> StructuredResult:
        res.kind, res.events, res.endpoint, res.use_html, res.total = kind, events, endpoint, False, total
        res.blocked = res.blocked or any(t.get("note") == "blocked" for t in tried)
        return res

    for step in order:
        if step == "wp_rest":
            evs, info = read_wp_rest(origin, f, tried, rest_root=(alts["rest_root"] or [None])[0])
            if evs:
                return done("wp_rest", evs, origin + "/wp-json/wp/v2/" + info["types"][0]["rest_base"],
                            sum(info["totals"].values()) or None)
        elif step == "tribe":
            evs, total = read_tribe(origin, f, tried)
            if evs:
                return done("tribe", evs, origin + "/wp-json/tribe/events/v1/events", total)
        elif step == "feed":
            if html is None:
                need_page()
            urls = [("rss", u) for u in alts["rss"]] + [("rss", u) for u in alts["atom"]] + [("ical", u) for u in alts["ical"]]
            if probe_common_paths:
                urls += [("rss", origin + _YM_RSS_PATH)] + [("ical", origin + p) for p in _COMMON_ICAL]
            seen = set()
            for hint, u in urls:
                if u in seen or _is_wp_comment_feed(u):
                    continue
                seen.add(u)
                evs = _read_feed(u, f, tried, hint)
                evs = [e for e in evs if e.get("start") or hint == "ical"]
                if evs:
                    return done(evs[0]["kind"], evs, u)
        elif step == "jsonld":
            if html is None:
                need_page()
            evs = parse_jsonld_events(html or "", page_url)
            _note(tried, "jsonld", page_url, None, len(evs), "from page" if html else "no page html")
            if evs:
                return done("jsonld", evs, page_url)
    res.blocked = res.blocked or any(t.get("note") == "blocked" for t in tried)
    return res


def _is_wp_comment_feed(u: str) -> bool:
    return bool(re.search(r"/comments/feed/?", u, re.I))
