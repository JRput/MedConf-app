"""Tier 2 adaptive explorer — exhaustive page exploration when quick fixers
return null.

Mission: never declare "source genuinely missing" without proof. Tier 1
fixers are fast heuristics (regex, known patterns). When they fail, we
escalate here. The explorer:

  1. INVENTORY — enumerate the page surface
       - all tabs found via shadow-DOM walk (already in fetcher)
       - all same-domain anchor links (programme/registration/venue/etc)
       - all images near "fee" / "price" / "£" / "$" / "€" text
  2. WALK every surface — collect tab snapshots, sub-page text, image OCR
  3. EXTRACT — LLM with the full multi-surface context
  4. AUDIT TRAIL — record WHERE we looked so the verdict is provable

The verdict shape:
  {
    "field": "pricing",
    "value": <extracted value> | None,
    "method": "tab:Fees" | "subpage:/fees" | "image_ocr" | "llm_full_context" | "not_found",
    "audit_trail": {
        "tabs_visited": ["Overview","Fees","CPD"],
        "subpages_fetched": ["/fees", "/programme"],
        "images_ocred": 4,
        "total_text_chars": 18432,
        "llm_reasoning": "Found '£190 RCR members' under tab 'Fees' on main page."
    }
  }

A None value with audit_trail = AUDITABLE failure. A future Claude session
can re-verify by walking the same trail.
"""

from __future__ import annotations
import html as _html
import json
import logging
import os
import re
from dataclasses import dataclass, asdict, field
from typing import Any, Callable, Optional
from urllib.parse import urljoin, urlparse

import httpx

import money
import safe_fetch

logger = logging.getLogger(__name__)


@dataclass
class AuditTrail:
    tabs_visited: list = field(default_factory=list)
    subpages_fetched: list = field(default_factory=list)
    images_ocred: int = 0
    image_selections: list = field(default_factory=list)  # {src, rule(s), size} per image sent to vision
    total_text_chars: int = 0
    llm_reasoning: str = ""
    notes: list = field(default_factory=list)


@dataclass
class ExploreResult:
    field: str
    value: Any
    method: str
    audit_trail: AuditTrail
    found: bool
    # Tier 3: external page the value was found on (organiser/booking URL patch)
    external_url: Optional[str] = None
    # Side findings the runner may patch (e.g. {"abstract_status": {...}} found
    # on a nav page while hunting for fees).
    extras: dict = field(default_factory=dict)
    # Provenance of the value: the page it was read from and how sure we are it is THIS
    # event's. identity is "own_page" (the row's own page) or "strong" (a page that passed
    # the fail-closed identity gate / is the row's organiser_url or booking_url). None = unknown
    # and the runner refuses to write it.
    evidence_url: Optional[str] = None
    evidence_identity: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "evidence_url": self.evidence_url,
            "evidence_identity": self.evidence_identity,
            "extras": self.extras,
            "field": self.field,
            "value": self.value,
            "method": self.method,
            "found": self.found,
            "external_url": self.external_url,
            "audit_trail": asdict(self.audit_trail),
        }


# Sub-pages worth trying for fee/abstract/cpd info, ordered by typical hit rate
COMMON_SUBPAGE_SUFFIXES = (
    "/fees", "/pages/fees", "/fees-and-how-to-book",
    "/tickets", "/registration", "/registration-and-fees",
    "/abstracts", "/pages/abstracts", "/call-for-abstracts",
    "/pages/Late-Abstracts", "/abstract-submission",
    "/programme", "/agenda", "/sessions",
)

# Hosts where sub-page guessing is a waste (Salesforce LWC, plain WordPress events)
SKIP_SUBPAGE_GUESS_DOMAINS = (
    "my.rcr.ac.uk",
    "engage.rcgp.org.uk",
    "rcem.ac.uk",
)

# Junk external hosts to never follow (site dev credits, social, etc)
JUNK_EXTERNAL_HOSTS = (
    "rouge-media.com", "facebook.com", "twitter.com", "x.com",
    "linkedin.com", "youtube.com", "instagram.com", "tiktok.com",
    "google.com", "doubleclick.net", "googletagmanager.com",
    "wordpress.com", "wp.org", "wpengine.com", "cloudflare.com",
    "addthis.com", "sharethis.com",
)

# Hosts blocked ONLY as exact host or registered-domain suffix ("." + host),
# never as a substring: "x.com" used to block confex.com / dropbox.com / box.com
# and "google.com" blocked Google Forms.
_JUNK_PATH_EXCEPTIONS = {"google.com": ("/forms",)}


def is_junk_external(url_or_host: str) -> bool:
    """True when the URL's host IS (or is a subdomain of) a junk host."""
    s_ = (url_or_host or "").strip()
    pu = urlparse(s_ if "//" in s_ else "//" + s_)
    host = (pu.hostname or "").lower()
    path = pu.path or ""
    for j in JUNK_EXTERNAL_HOSTS:
        if host == j or host.endswith("." + j):
            if any(path.startswith(pre) for pre in _JUNK_PATH_EXCEPTIONS.get(j, ())):
                return False
            return True
    return False


# Link text keywords that suggest "the real event page is here"
EXTERNAL_FOLLOW_TEXT_RE = re.compile(
    r"(register|book\s+now|book\s+here|more\s+info|find\s+out\s+more|"
    r"learn\s+more|view\s+course|course\s+(?:details?|page)|module\s+details?|"
    r"official(?:\s+(?:website|page))?|programme\s+(?:details?|page)|"
    r"event\s+(?:page|website)|conference\s+website|"
    r"visit\s+(?:the\s+)?(?:event|conference)|hosted\s+by|"
    r"book\s+(?:online|event|tickets?|your|a\s+place|your\s+place)|"
    r"(?:further|full|more)\s+(?:details|information)|buy\s+tickets?|get\s+tickets?|"
    r"tickets?\s+(?:here|available)|reserve\s+(?:a\s+)?(?:place|seat))",
    re.I,
)
# Hosts whose anchors are event-registration links even with generic text.
TICKETING_HOST_RE = re.compile(
    r"(eventbrite|cvent|eventsair|regonline|ticketsource|oxfordabstracts|"
    r"ticketlight|tickettailor|eventzilla|bookwhen|gotowebinar|zoom\.us/webinar|"
    r"onlineregistrationform|congressbooking|conferencecare|cmevents|"
    r"exordo|eventsforce|conftool|whova|(?:^|\.)ti\.to(?:$|[/:])|eventscase|bizzabo|hopin|"
    r"trybooking|humanitix)", re.I)


# Generic anchor text ("here", "this link", a bare URL...) that says nothing
# on its own; only followed when the SURROUNDING sentence is about
# registration / fees / the organiser (BSH: "Further details and
# registration can be found <a>here</a>").
GENERIC_ANCHOR_RE = re.compile(
    r"^\s*(?:click\s+)?(?:here|this\s+(?:link|page|website|site)|"
    r"(?:the\s+)?(?:event\s+|conference\s+|organiser'?s?\s+)?(?:website|web\s*page|page|site|link)|"
    r"(?:visit\s+)?(?:the\s+)?website|link|read\s+more|visit|"
    r"(?:https?://|www\.)\S+|[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/\S*)?)\s*[.:>»]*\s*$",
    re.I,
)
EXTERNAL_CONTEXT_RE = re.compile(
    r"(register|registration|book|booking|fees?|prices?|cost|tickets?|programme|"
    r"further\s+details|more\s+information|organis(?:ed|er)|hosted\s+by)",
    re.I,
)
_CHROME_BLOCK_RE = re.compile(
    r"<(nav|header|footer|aside|script|style)\b.*?</\1\s*>", re.I | re.S,
)
_ANCHOR_RE = re.compile(r"""<a\b[^>]*?href=["']([^"']+)["'][^>]*>(.{0,400}?)</a>""", re.I | re.S)
_CONTEXT_CHARS = 200
_MARK = "\x00LINK\x00"


def _anchor_context(html: str, start: int, end: int) -> str:
    """Tag-stripped text within +-_CONTEXT_CHARS of the anchor at html[start:end]."""
    window = html[max(0, start - 800): end + 800]
    rel = start - max(0, start - 800)
    window = window[:rel] + _MARK + window[rel + (end - start):]
    # Block-level tags are hard boundaries: context stays inside the same
    # paragraph / list item / cell as the anchor.
    window = re.sub(r"</?(?:p|li|ul|ol|div|br|h[1-6]|tr|td|th|section|article)\b[^>]*>",
                    "\x01", window, flags=re.I)
    text = _html.unescape(re.sub(r"<[^>]+>", " ", window))
    text = re.sub(r"[ \t\r\n]+", " ", text)
    i = text.find(_MARK)
    if i < 0:
        return ""
    before = text[max(0, i - _CONTEXT_CHARS): i].split("\x01")[-1]
    after = text[i + len(_MARK): i + len(_MARK) + _CONTEXT_CHARS].split("\x01")[0]
    return before + " " + after


def find_external_event_links(
    html: str, base_url: str, limit: int = 4,
) -> list[tuple[str, str]]:
    """External (cross-domain) anchors that probably lead to the official
    event page. Returns (url, link_text) tuples, best first.

    Two ways to qualify:
      1. The anchor TEXT matches EXTERNAL_FOLLOW_TEXT_RE (register, more info...)
         -- highest priority.
      2. The anchor text is generic ("here", "this link", a bare URL, the
         external domain) AND the surrounding +-200 chars mention
         registration / fees / organiser -- lower priority. Anchors inside
         nav/header/footer/aside blocks are ignored for this rule.

    Used as a Tier 3 fallback when same-domain exploration found no fees
    (aggregator sites linking out to the real host, e.g. BOPA -> Royal
    Marsden, BSH -> RCPSG). Caller MUST still apply identity-token +
    LLM event-match gates before extracting from these pages.
    """
    host = urlparse(base_url).netloc.lower()
    # Spans of site chrome: generic anchors inside them never qualify.
    chrome_spans = [(m.start(), m.end()) for m in _CHROME_BLOCK_RE.finditer(html)]

    def in_chrome(pos: int) -> bool:
        return any(a <= pos < b for a, b in chrome_spans)

    explicit: list[tuple[str, str]] = []
    contextual: list[tuple[str, str]] = []
    seen: set = set()
    for m in _ANCHOR_RE.finditer(html):
        href = m.group(1).strip()
        text = _html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))
        text = re.sub(r"\s+", " ", text).strip()
        if not href or href.startswith("#") or href.startswith("javascript:"):
            continue
        href = _html.unescape(href)
        if href.startswith("//"):
            href = "https:" + href
        if not href.startswith("http"):
            continue
        parsed = urlparse(href)
        # Image-only buttons have no text: only a ticketing-platform host
        # makes them worth following.
        if not text and not TICKETING_HOST_RE.search(parsed.netloc or ""):
            continue
        if not parsed.netloc:
            continue
        ext_host = parsed.netloc.lower()
        # Skip same-domain (handled by find_same_domain_anchors)
        if ext_host == host or ext_host.endswith("." + host) or host.endswith("." + ext_host):
            continue
        # Skip junk hosts
        if is_junk_external(href):
            continue
        clean = href.split("#")[0]
        if clean in seen:
            continue
        if EXTERNAL_FOLLOW_TEXT_RE.search(text) or (
                TICKETING_HOST_RE.search(ext_host) and not in_chrome(m.start())):
            seen.add(clean)
            explicit.append((clean, text[:80]))
        elif (GENERIC_ANCHOR_RE.match(text) or ext_host.replace("www.", "") in text.lower()):
            if in_chrome(m.start()):
                continue
            ctx = _anchor_context(html, m.start(), m.end())
            if EXTERNAL_CONTEXT_RE.search(ctx):
                seen.add(clean)
                contextual.append((clean, text[:80]))
    return (explicit + contextual)[:limit]


def outside_event_path(base_url: str, url: str) -> bool:
    """True when `url` is a same-site page that lives OUTSIDE the event page's
    own section. An event detail page sits at depth >= 3 (e.g. rcpsych.ac.uk/
    events/conferences/detail/2026/10/15/<slug>); a registration page of a
    different event (/events/congress/international-congress-2026/registration)
    shares the host but not the parent directory. Homepage-level events
    (depth < 3) scope the whole site, so nothing is 'outside' for them."""
    try:
        b, u = urlparse(base_url), urlparse(url)
    except Exception:  # noqa: BLE001
        return False
    if b.netloc.lower() != u.netloc.lower():
        return False
    bparts = [x for x in b.path.split("/") if x]
    if len(bparts) < 3:
        return False
    parent = "/" + "/".join(bparts[:-1]) + "/"
    return not (u.path.rstrip("/") + "/").startswith(parent)


def identity_match_strength(identity_tokens: set, text: str) -> tuple:
    """(matched_tokens, strong) — strong when >= 2 tokens match and one of
    them is distinctive (>= 7 letters). Used instead of the LLM for pages
    outside the event's own path: 2026-10-14 a free RCPsych webinar received
    the International Congress fee grid from /events/congress/.../registration."""
    tl = (text or "").lower()
    matched = [t for t in identity_tokens if t in tl]
    strong = len(matched) >= 2 and any(len(t) >= 7 for t in matched)
    return matched, strong


def find_same_domain_anchors(html: str, base_url: str, limit: int = 25) -> list[str]:
    """Extract candidate same-domain URLs from HTML that LOOK relevant.

    Two passes:
      1. Direct keyword match: fee/abstract/programme/registration/cost
      2. Conference-subsite shapes: "latest-conference", "annual",
         "conference-YYYY" — these often host year-specific event sub-sites
         with rich fee + abstract content (e.g. BOPA's /latest-conference-2026/).
    """
    host = urlparse(base_url).netloc.lower()
    keywords_rx = re.compile(
        r"(fees?|tickets?|abstract|programme|agenda|registration|prices?|cost|"
        r"submission|booking|cpd|latest[-/]conference|annual[-/]conference|"
        r"conference[-/]\d{4}|symposium[-/]\d{4}|congress[-/]\d{4}|"
        r"\d{4}[-/]conference|"
        r"-latest|/latest|annual|summit)",
        re.I,
    )
    candidates: list[str] = []
    seen: set = set()
    for m in re.finditer(r"""href=["']([^"']+)["']""", html):
        href = m.group(1).strip()
        if not href or href.startswith("#") or href.startswith("javascript:"):
            continue
        try:
            absolute = urljoin(base_url, href)
        except Exception:
            continue
        parsed = urlparse(absolute)
        if parsed.netloc and parsed.netloc.lower() != host:
            continue
        # Only the #fragment is dropped: /register.aspx?eventid=55 is a page.
        clean = absolute.split("#")[0]
        if clean in seen:
            continue
        if not keywords_rx.search(clean.split("?")[0]):
            continue
        seen.add(clean)
        candidates.append(clean)
        if len(candidates) >= limit:
            break
    return candidates


_REG_LINK_RE = re.compile(
    r"\b(?:registration|register|fees?|pricing|prices?|rates?|tickets?|book(?:ing)?|costs?|"
    r"attend(?:ing)?|delegate\s+(?:information|info|rates?|fees?)|"
    r"how\s+to\s+(?:book|register)|"
    # non-English labels (ES FR DE IT NL)
    r"inscripci[o\u00f3]n|inscription|anmeldung|registrierung|tarifs?|kosten|geb[u\u00fc]hren|"
    r"iscrizione|quote|preise|inschrijving|tarieven)\b", re.I)
_REG_LINK_NEG_RE = re.compile(r"newsletter|subscribe|unsubscribe|log\s?in|sign\s?in|privacy|cookie", re.I)


def find_registration_links(html: str, base_url: str, limit: int = 3) -> list[tuple[str, str]]:
    """Same-host links whose anchor text OR href says registration/fees/
    pricing/tickets/booking, nav links included (flagship microsites keep
    "Registration" in the nav). Returns [(absolute_url, link_text)], deduped,
    capped. Other-host links are never returned (external follow is a
    separate, identity-gated tier)."""
    host = urlparse(base_url).netloc.lower().removeprefix("www.")
    self_url = base_url.split("#")[0].rstrip("/")
    out: list[tuple[str, str]] = []
    seen: set = set()
    for m in re.finditer(r'<a\b[^>]*?href=["\']([^"\']+)["\'][^>]*>(.*?)</a\s*>', html or "", re.I | re.S):
        href = m.group(1).strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        text = re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()
        absolute = urljoin(base_url, href)
        pu = urlparse(absolute)
        if pu.scheme not in ("http", "https") or pu.netloc.lower().removeprefix("www.") != host:
            continue
        clean = absolute.split("#")[0]
        if clean.rstrip("/") == self_url or clean in seen:
            continue
        if _REG_LINK_NEG_RE.search(text) or _REG_LINK_NEG_RE.search(pu.path):
            continue
        if not (_REG_LINK_RE.search(text[:80]) or _REG_LINK_RE.search(pu.path.replace("-", " ").replace("_", " "))):
            continue
        seen.add(clean)
        out.append((clean, text[:60]))
        if len(out) >= limit:
            break
    return out


def llm_classify_anchors(
    *, html: str, base_url: str, field: str,
    event_title: str, llm_call: Callable[[str], Optional[str]],
    limit: int = 10,
) -> list[str]:
    """Safety-net anchor discovery for unusual URL shapes. Ask the LLM to
    pick same-domain anchors most likely to host {field} content,
    including link TEXT (e.g. "Latest Conference 2026" → /latest-conference-2026/).
    Returns absolute URLs."""
    host = urlparse(base_url).netloc.lower()
    anchors: list[tuple[str, str]] = []
    seen: set = set()
    for m in re.finditer(r"""<a[^>]+href=["']([^"']+)["'][^>]*>([^<]{1,120})</a>""", html):
        href = m.group(1).strip()
        text = re.sub(r"\s+", " ", m.group(2)).strip()
        if not href or not text or href.startswith("#") or href.startswith("javascript:"):
            continue
        try:
            absolute = urljoin(base_url, href)
        except Exception:
            continue
        parsed = urlparse(absolute)
        if parsed.netloc and parsed.netloc.lower() != host:
            continue
        clean = absolute.split("#")[0]
        if clean in seen or clean == base_url.split("#")[0]:
            continue
        seen.add(clean)
        anchors.append((clean, text[:80]))
        if len(anchors) >= 80:
            break
    if not anchors:
        return []
    lines = "\n".join(f"{u}  ←  {t}" for u, t in anchors[:80])
    prompt = (
        f"You're locating {field} information for a medical event titled "
        f"\"{event_title}\". From these same-domain links, pick AT MOST {limit} "
        f"URLs most likely to contain {field} (e.g. registration fees, abstract "
        f"deadlines). Reply with one URL per line, no commentary.\n\n{lines}"
    )
    raw = llm_call(prompt)
    if not raw:
        return []
    chosen: list[str] = []
    for line in raw.splitlines():
        url = line.strip().split()[0] if line.strip() else ""
        if url.startswith("http") and url in seen:
            chosen.append(url)
        if len(chosen) >= limit:
            break
    return chosen


# Per-process budget for vision calls. 2026-09-26: on ACPGBI (no fee tables
# anywhere) the pricing explorer sent every sponsor logo / photo on every
# event page to the vision model — 489 calls in one run, 40+ min, and a
# rate-limit hazard for the nightly --all run. Fee tables are rare images;
# a source that needs more than this per run is being fed the wrong images.
VISION_IMAGE_BUDGET = int(os.environ.get("REMEDIATOR_VISION_BUDGET", "15"))
# Wall-clock cap as well: a hanging vision call costs a full timeout even
# at one attempt, and 2026-09-29/30 showed image count alone doesn't bound
# the run. Once exceeded, no more images are sent this process.
VISION_TIME_BUDGET_S = int(os.environ.get("REMEDIATOR_VISION_TIME_BUDGET_S", "720"))
_vision_images_sent = 0
_vision_seconds = 0.0


def vision_time_left() -> bool:
    return _vision_seconds < VISION_TIME_BUDGET_S


def _note_vision_time(seconds: float) -> None:
    global _vision_seconds
    _vision_seconds += seconds

def find_money_images(html: str, base_url: str, limit: int = 8, *,
                      strict: bool = False, trail: Optional["AuditTrail"] = None) -> list[str]:
    """Find <img> sources that plausibly show a fee table (see
    remediator/image_scan.py for the rules): images under a fee/registration
    heading block, images with money words within ~600 chars, or substantial
    images whose alt/src mention fee|price|rate|regist. `data:image/*;base64,`
    sources pass through unchanged (vision takes data URLs). Images under 120px
    are skipped, larger images come first, and sponsor logos/photos/icons are
    skipped by name. Capped by `limit` and the process-wide vision budgets.
    strict=True keeps only fee-heading images (main event page). The rule that
    selected each image is recorded in `trail.image_selections`."""
    global _vision_images_sent
    from .image_scan import select_fee_images
    remaining = VISION_IMAGE_BUDGET - _vision_images_sent
    if not vision_time_left():
        logger.warning(
            f"vision time budget exhausted ({VISION_TIME_BUDGET_S}s this run) — "
            f"skipping image pricing for {base_url}"
        )
        return []
    if remaining <= 0:
        logger.warning(
            f"vision budget exhausted ({VISION_IMAGE_BUDGET} images this run) — "
            f"skipping image pricing for {base_url}"
        )
        return []
    chosen = select_fee_images(html, base_url, strict=strict)[: min(limit, remaining)]
    for c in chosen:
        info = {"image": c.label(), "page": base_url, "rules": list(c.rules),
                "size": f"{c.width or '?'}x{c.height or '?'}"}
        logger.info(f"explorer: vision candidate {info}")
        if trail is not None:
            trail.image_selections.append(info)
    _vision_images_sent += len(chosen)
    return [c.src for c in chosen]


def usable_vision_tiers(vtiers: list, trail: Optional["AuditTrail"] = None) -> list:
    """Drop vision tiers whose currency could not be determined (null) —
    never guess GBP. Logged and noted on the trail."""
    keep = [t for t in (vtiers or []) if t.get("currency")]
    dropped = len(vtiers or []) - len(keep)
    if dropped:
        msg = f"vision: dropped {dropped} tier(s) with unknown currency (not guessing GBP)"
        logger.warning(msg)
        if trail is not None:
            trail.notes.append(msg)
    return keep


EXPLORER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
)


# --- Run-level fetch layer -------------------------------------------------
# Profiling sources 33/37 (2026-10-03): every event re-fetched the site
# homepage and the same handful of "membership / awards / cpd" anchors, plus
# 6 guessed per-event suffixes (almost all 404), with a 25 s timeout each and
# no memory of failures. All fetches now go through one per-process cache
# (successes AND failures), a per-host circuit breaker for hosts that keep
# timing out, and a hard deadline the runner sets for the current source.
FETCH_CACHE: dict = {}
_host_slow_hits: dict = {}
HOST_BREAKER_THRESHOLD = int(os.environ.get("REMEDIATOR_HOST_BREAKER", "3"))
# Max network fetches (cache misses) one explorer call may make.
EXPLORE_MAX_FETCHES = int(os.environ.get("REMEDIATOR_EXPLORE_MAX_FETCHES", "10"))
# Max wall-clock seconds one explorer call may spend.
EXPLORE_MAX_SECONDS = float(os.environ.get("REMEDIATOR_EXPLORE_MAX_SECONDS", "90"))
# Max LLM event-identity checks one explorer call may make. Profiled on
# source 33: 56 of 53+ text calls (81 s of 206 s) were these checks, mostly
# re-judging the same site-wide pages (membership, awards, CPD) per event.
EXPLORE_MAX_LLM_CHECKS = int(os.environ.get("REMEDIATOR_EXPLORE_MAX_LLM_CHECKS", "2"))
# Separate fetch allowance for the external-link tier (page + registration hop).
EXPLORE_EXTERNAL_FETCHES = int(os.environ.get("REMEDIATOR_EXPLORE_EXTERNAL_FETCHES", "5"))
EVENT_MATCH_CACHE: dict = {}
FETCH_TIMEOUT_S = float(os.environ.get("REMEDIATOR_FETCH_TIMEOUT_S", "12"))

_source_deadline: Optional[float] = None  # epoch seconds; None = unlimited
fetch_stats = {"network": 0, "cache_hits": 0, "network_seconds": 0.0, "breaker_skips": 0}


def set_source_deadline(deadline: Optional[float]) -> None:
    """Runner sets this at the start of each source (and clears it after)."""
    global _source_deadline
    _source_deadline = deadline


def get_source_deadline() -> Optional[float]:
    return _source_deadline


def source_time_up() -> bool:
    import time as _t
    return _source_deadline is not None and _t.time() >= _source_deadline


def reset_fetch_state() -> None:
    _ROOT_MICROSITE_CACHE.clear()
    FETCH_CACHE.clear()
    DOCUMENT_TEXTS.clear()
    EVENT_MATCH_CACHE.clear()
    RENDER_CACHE.clear()
    _host_slow_hits.clear()
    for k in fetch_stats:
        fetch_stats[k] = 0 if k != "network_seconds" else 0.0


class ExploreBudget:
    """Per-explorer-call cap on network fetches and wall-clock time."""

    def __init__(self, max_fetches: Optional[int] = None):
        import time as _t
        self._t = _t
        self.started = _t.time()
        self.fetches = 0
        self.llm_checks = 0
        self.max_fetches = EXPLORE_MAX_FETCHES if max_fetches is None else max_fetches

    def exhausted(self) -> bool:
        return (
            source_time_up()
            or self.fetches >= self.max_fetches
            or (self._t.time() - self.started) >= EXPLORE_MAX_SECONDS
        )

    def fetch(self, url: str, **kw) -> tuple[Optional[str], Optional[str]]:
        """Budget-aware fetch. Cache hits are free; misses count."""
        if url in FETCH_CACHE:
            return fetch_page_text_and_html(url, **kw)
        if self.exhausted():
            return None, None
        self.fetches += 1
        return fetch_page_text_and_html(url, **kw)


def fetch_page_text_and_html(url: str, *, timeout: float = FETCH_TIMEOUT_S) -> tuple[Optional[str], Optional[str]]:
    """Return (text_only, raw_html) — text stripped of tags, html for anchor scanning.
    Cached per process (failures included), host-circuit-broken, and
    refused once the source deadline has passed."""
    import time as _t
    if url in FETCH_CACHE:
        fetch_stats["cache_hits"] += 1
        return FETCH_CACHE[url]
    if source_time_up():
        return None, None
    host = urlparse(url).netloc.lower()
    if _host_slow_hits.get(host, 0) >= HOST_BREAKER_THRESHOLD:
        fetch_stats["breaker_skips"] += 1
        return None, None
    t0 = _t.time()
    result: tuple[Optional[str], Optional[str]] = (None, None)
    try:
        # Safe mode: every hop address-checked and IP-pinned. This is the ONE
        # fetch path for every followed URL (external-link tier, registration
        # sub-pages, nav pages, promoted-pattern replays, /fees guesses), so
        # all of those tiers stay enabled and are checked here.
        _Client = safe_fetch.SafeClient if safe_fetch.enabled() else httpx.Client
        with _Client(timeout=timeout, follow_redirects=True,
                     headers={"User-Agent": EXPLORER_UA, "Accept": "text/html,application/xhtml+xml"}) as c:
            r = c.get(url)
            r.raise_for_status()
            html = r.text
            # Order matters: unescape BEFORE whitespace normalization so
            # &nbsp;/&pound; entities become \xa0/£ and \s+ can collapse
            # \xa0 into normal spaces. Doing whitespace normalize first
            # would leave \xa0 embedded and break downstream regex.
            text = re.sub(r"<[^>]+>", " ", html)
            text = _html.unescape(text)
            text = re.sub(r"\s+", " ", text).strip()
            # Cap at 200k — matches the fetcher's cap. 25k truncation
            # broke abstract detection on BTOG (content at offset 148k).
            result = (text[:200000], html)
    except httpx.HTTPStatusError as e:
        # A 404/403 is a fast, definitive answer — not a slow host.
        logger.warning(f"explorer: fetch failed for {url}: HTTP {e.response.status_code}")
    except Exception as e:
        # Timeouts / connection errors: these are what burn the clock.
        _host_slow_hits[host] = _host_slow_hits.get(host, 0) + 1
        logger.warning(f"explorer: fetch failed for {url}: {type(e).__name__}")
    fetch_stats["network"] += 1
    fetch_stats["network_seconds"] += _t.time() - t0
    FETCH_CACHE[url] = result
    return result


# --- External-page fee extraction (flat text) -------------------------------
# Fetched text is whitespace-collapsed, so the line-based sweep only sees
# "label-word £N" shapes. External registration pages typically render
# "Medical Students - £10 Nurses - £35 ..." or "Regular $ 799 Price Until ...".
# Amounts are read by `money.find_amounts` (any currency form, prefix or suffix,
# European decimals); there is no private symbol table here any more.
_FLAT_FEE_CTX_RE = re.compile(
    r"(registration|register|pricing|prices?|fees?|tickets?|delegate|rates?|early\s*bird|book\s+your)", re.I)
_FLAT_LABEL_JUNK_RE = re.compile(
    r"\b(budget|under|over|refund|holding|sponsor\w*|exhibit\w*|donat\w*|up\s+to|"
    r"administrative|charge|deposit|subscription)\b", re.I)
_FLAT_NOISE_RE = re.compile(
    r"(price\s+until\b[^A-Za-z]*(?:[A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4})?|\bselect\b|\bpay\s+now\b|"
    r"\badd\s+to\s+(?:cart|basket)\b|\bper\s+(?:person|delegate)\b)", re.I)


_FLAT_CARD_BREAK_RE = re.compile(r"register\s+now|registration\s+pricing|[{};]", re.I)
_FLAT_ROLE_RE = re.compile(
    r"(member|student|delegate|consultant|trainee|nurse|doctor|registrar|fellow|resident|"
    r"early|standard|regular|concession|industry|speaker|listener|visitor|attendee|physician)", re.I)
_PRICE_FIRST_RE = re.compile(r"^\s*[-\u2013\u2014]\s*[A-Za-z]")

# D4-ACP (2026-12-14, ACPGBI #2880 "1 Day Student \u00a3500", "Whole Event Consultant \u00a380"): the flat sweep and the inline text
# sweep both pair an amount with the words BEFORE it. A page that writes a qualifier AFTER each price - its currency code
# ("\u00a3270 (GBP)", "\u00a3270 GBP Early Bird" when the code is not read as part of the amount) or what the price buys
# ("\u00a3270 for 1 Day", "\u00a3550 for the whole event") - has that qualifier glued to the NEXT price's label ("for 1 Day Consultant
# Early Bird", "GBP Early Bird"), so labels and amounts drift apart. Such a page cannot be read with certainty by a
# label-before reader: it is refused (correct beats complete); markup tables / matrix grids are unaffected.
_PRICE_TAIL_RE = re.compile(
    r"^[\s\-\u2013\u2014:|,/*]*(?:"
    r"\(?\s*(?:" + "|".join(sorted(money.KNOWN_CODES)) + r")\s*\)?(?![A-Za-z])"
    r"|(?i:for\s+(?:\d+|one|two|three|four|five|six|seven|a|each)\s+(?:full\s+|half\s+)?(?:days?|nights?|sessions?|modules?)\b)"
    r"|(?i:for\s+(?:the\s+)?(?:whole|full|entire|complete)\s+(?:event|congress|meeting|course|conference|programme|program|week)\b)"
    r")")
_PRICE_TAIL_GAP = 120          # the flat sweep's label window: a qualifier further from the next price is not glued to it


def _price_tail_layout(text: str) -> Optional[str]:
    """The qualifier written right after a price and before the next price's label ("for 1 Day", "GBP") when the page
    writes its prices that way, else None. See _PRICE_TAIL_RE."""
    if not text:
        return None
    try:
        found = money.find_amounts(text)
    except Exception:  # noqa: BLE001
        return None
    for a, b in zip(found, found[1:]):
        gap = text[a.span[1]:b.span[0]]
        if len(gap) > _PRICE_TAIL_GAP:
            continue
        m = _PRICE_TAIL_RE.match(gap)
        if m and re.search(r"[A-Za-z]{3}", gap[m.end():]):      # words follow the qualifier: they would be glued to it
            return m.group(0).strip(" -\u2013\u2014:|,/*")
    return None


def _flat_text_price_sweep(text: str, max_tiers: int = 40) -> list:
    """Tiers from flattened text where each price is preceded by its label
    ("Label - £N", "Label $ N"). Needs >=2 distinct labelled prices and a
    fee-context word shortly before the first one; sponsor budgets, refunds
    and holding fees are rejected. Never guesses a currency: the amount's
    own symbol / ISO code decides (`money.find_amounts`)."""
    if not text or len(text) < 20:
        return []
    if _price_tail_layout(text):
        return []                   # D4-ACP: qualifiers follow the prices - labels would drift onto the next amount
    tiers: list = []
    seen: set = set()
    prev_end = 0
    first_start = None
    for m in money.find_amounts(text):
        m_start, m_end = m.span
        raw = text[max(prev_end, m_start - 120): m_start]
        prev_end = m_end
        # Card layouts: a "REGISTER NOW" button, or leaked CSS/JS braces, end
        # the previous card; the label is only what follows.
        raw = _FLAT_CARD_BREAK_RE.split(raw)[-1]
        label = _FLAT_NOISE_RE.sub(" ", raw)
        # a sentence / heading boundary ends the previous context
        label = re.split(r"[:.!?]\s+|\s{2,}", label)[-1] if re.search(r"[:.!?]\s", label) else label
        # leading deadline dates ("Ends: April 5, 2027 Speaker ...") are not part of the label
        label = re.sub(r"^\W*(?:(?:ends?|until|by|before|from|valid)\b\W*)?(?:[A-Z][a-z]{2,8}\.?\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}|\d{1,2}(?:st|nd|rd|th)?\s+[A-Z][a-z]{2,8}\.?,?\s+\d{4})\W*", "", label)
        label = re.sub(r"\s+", " ", label).strip(" -\u2013\u2014:|,/*$\u00a3\u20ac")
        if not re.fullmatch(r"[A-Za-z0-9 ,/&()'\u2019.+\-\u2013]+", label):
            continue  # script/JSON residue, not a fee label
        # leading digits-only/price residue e.g. "- Medic / Nurse" is price-first: skip
        if len(label) < 3 or len(label) > 90 or not re.search(r"[A-Za-z]{3}", label):
            continue
        if _FLAT_LABEL_JUNK_RE.search(label):
            continue
        # "Day pass £20 - Medic / Nurse": the label FOLLOWS the price. Mixed
        # label orders mislabel tiers, so refuse the whole page.
        if (_PRICE_FIRST_RE.match(text[m_end: m_end + 6])
                and not re.search(r"[-\u2013\u2014:|]\s*$", raw)):
            return []
        price = m.amount
        if m.high is not None or not m.currency:
            continue  # a range is not one fee; a currency the text does not state is never guessed
        if price <= 0 or not money.plausible(price, m.currency):
            continue
        if first_start is None:
            first_start = m_start
        key = (label.lower(), price)
        if key in seen:
            continue
        seen.add(key)
        tiers.append({
            "tier_label": label[:200], "price_gbp": price,
            "currency": m.currency,
            "is_early_bird": "early" in label.lower(), "early_bird_deadline": None,
        })
        if len(tiers) > max_tiers:
            return []
    if len(tiers) < 2 or first_start is None:
        return []
    role_hits = sum(1 for t in tiers if _FLAT_ROLE_RE.search(t["tier_label"]))
    if not (_FLAT_FEE_CTX_RE.search(text[max(0, first_start - 1500): first_start + 300]) or role_hits >= 2):
        return []
    return tiers


def _external_page_tiers(text: Optional[str], html: Optional[str],
                         trail: Optional["AuditTrail"] = None,
                         lines: Optional[str] = None) -> tuple[list, str]:
    """Fee tiers from a fetched external/registration page: matrix fee grid,
    line sweep, plain fee tables, then the flat-text sweep. `lines` is the
    newline-structured text (rendered innerText) when available.
    Returns (tiers, method)."""
    from .fixers.pricing import _text_pricing_sweep
    from .fee_matrix import parse_fee_matrix, html_to_lines
    try:
        grid = parse_fee_matrix(lines or (html_to_lines(html) if html else ""))
    except Exception as e:  # never let a parser bug sink the page
        logger.debug(f"explorer: fee matrix parse failed: {e}")
        grid = []
    if grid:
        return grid, "matrix"
    tail = _price_tail_layout(text or "")
    if tail:
        # D4-ACP: the inline sweep reads the same label-before window as the flat sweep, so it drifts the same way on
        # a page that writes "£270 for 1 Day" / "£270 (GBP)": neither text sweep is used; a markup fee table still is.
        logger.info(f"explorer: prices followed by a qualifier ({tail!r}) - text sweeps refused, label order uncertain")
        if trail is not None:
            trail.notes.append(f"price_tail_layout: {tail!r} - text sweeps refused")
        tt = _plain_table_tiers(html, trail)
        return (tt, "table") if tt else ([], "")
    t = _text_pricing_sweep(text or "")
    flat = _flat_text_price_sweep(text or "")
    # The inline sweep can glue several prices into one junk label; the
    # flat sweep wins when it recovers more (cleanly labelled) tiers.
    if t and len(flat) <= len(t) and not any("\n" in x["tier_label"] for x in t):
        return t, "text"
    tt = _plain_table_tiers(html, trail)
    if tt:
        return tt, "table"
    if flat:
        return flat, "flat"
    return [], ""


_DATE_FMT = ("%-d %B %Y", "%d %B %Y", "%B %-d", "%-d %B", "%B %-d, %Y", "%-d %b %Y")


def _text_has_start_date(row: dict, text: str) -> bool:
    """The row's start date written out in `text` (any of _DATE_FMT)."""
    low = (text or "").lower()
    sd = (row.get("start_date") or "")[:10]
    if not (low and sd):
        return False
    import datetime as _dt
    try:
        d = _dt.date.fromisoformat(sd)
    except ValueError:
        return False
    for f in _DATE_FMT:
        try:
            if d.strftime(f).lower() in low:
                return True
        except ValueError:
            pass
    return False


def external_identity_ok(row: dict, text: str) -> bool:
    """Loose identity gate for an external page that the event's OWN page
    linked explicitly (the link is the main identity evidence): accept on any
    distinctive title token (>=4 letters, or an acronym/number token such as
    "crsm" / "2026 annual") or on the event start date written out."""
    low = (text or "").lower()
    if not low:
        return False
    title = (row.get("conference_name") or "").lower()
    weak = {"the", "and", "for", "with", "from", "event", "course", "conference", "training",
            "annual", "meeting", "online", "live", "webinar", "series", "international"}
    toks = {t for t in re.findall(r"[a-z0-9]{4,}", title) if t not in weak and not t.isdigit()}
    toks |= {t for t in re.findall(r"\b[a-z]{3}\b", title) if t not in weak and t.isalpha()
             and re.search(rf"\b{t.upper()}\b", row.get("conference_name") or "")}
    if any(t in low for t in toks):
        return True
    sd = (row.get("start_date") or "")[:10]
    if sd:
        try:
            import datetime as _dt
            d = _dt.date.fromisoformat(sd)
            for f in _DATE_FMT:
                try:
                    if d.strftime(f).lower() in low:
                        return True
                except ValueError:
                    pass
        except ValueError:
            pass
    return False


def _plain_table_tiers(html: Optional[str], trail: Optional["AuditTrail"] = None) -> list:
    """Plain-number <table> fee grids (pricing_tables parser). Currency must
    be detected from the table/heading; tiers without one are dropped, never
    defaulted to GBP."""
    if not html:
        return []
    try:
        from extractors.pricing_tables import parse_pricing_tables
        return usable_vision_tiers(parse_pricing_tables(html, default_currency="", max_tiers=40), trail)
    except Exception as e:
        logger.debug(f"explorer: pricing_tables pass failed: {e}")
        return []


PDF_FETCH_TIMEOUT_S = float(os.environ.get("REMEDIATOR_PDF_TIMEOUT_S", "15"))
PDF_MAX_TIERS = 40
# Space is deliberately NOT a thousands mark here: "Day 1 350" is a label and 350,
# not 1350 (no currency marker on the line).
_PLAIN_FEE_LINE_RE = re.compile(r"^(?P<label>[A-Za-z][^\d$£€|]{2,100}?)[\s.:|\-]*(?P<price>\d{1,3}(?:[',.]\d{3})+(?:[.,]\d{1,2})?|\d{2,5}(?:[.,]\d{1,2})?)\s*$")
PDF_CACHE: dict = {}
# Brief F wave-1 fix 6: text of the documents (PDFs) that passed document_gate + document_text_gate AND produced the fee
# tiers of a result. The runner hands them to the data contract as STRONG sub-page evidence (kind 'subpage'); a document
# that was refused by either gate, or from which no tier was read, never lands here.
DOCUMENT_TEXTS: dict = {}
_PDF_TIERS_NOTE_RE = re.compile(r"^pdf_tiers: \d+ from (\S+)")


def documents_used(trail: "AuditTrail") -> dict:
    """{url: text} of the gated documents whose text the value of this explore result was read from."""
    out = {}
    for n in getattr(trail, "notes", None) or []:
        m = _PDF_TIERS_NOTE_RE.match(str(n))
        if m and m.group(1) in DOCUMENT_TEXTS:
            out[m.group(1)] = DOCUMENT_TEXTS[m.group(1)]
    return out


def _fetch_document_text(url: str, trail: "AuditTrail") -> Optional[str]:
    """Download a PDF/DOCX (15 s timeout, 8 MB cap, cached) and return its text.
    Safe mode: PDF only, hop-validated fetch with the cap enforced while
    streaming, parsed in a subprocess; links inside documents are never followed."""
    from .pdf_text import document_to_text, PDF_MAX_BYTES
    if url in PDF_CACHE:
        return PDF_CACHE[url]
    text: Optional[str] = None
    if safe_fetch.enabled():
        from .pdf_text import pdf_to_text_isolated
        if urlparse(url).path.lower().endswith(".docx"):
            trail.notes.append(f"docx_skipped_safe_mode: {url}")
        else:
            import time as _t
            verdict, _final, body, _enc, _st = safe_fetch.fetch_validated(
                url, safe_fetch.check_url_safe, max_bytes=PDF_MAX_BYTES + 1,
                deadline=_t.monotonic() + PDF_FETCH_TIMEOUT_S)
            if verdict != "ok":
                trail.notes.append(f"pdf_fetch_failed: {url} ({verdict})")
            elif len(body) > PDF_MAX_BYTES:
                trail.notes.append(f"pdf_skipped_too_large: {url}")
            elif not body.startswith(b"%PDF"):
                trail.notes.append(f"pdf_skipped_not_pdf: {url}")
            else:
                text = pdf_to_text_isolated(body)
                if not text:
                    trail.notes.append(f"pdf_no_text: {url}")
        PDF_CACHE[url] = text
        return text
    try:
        with httpx.Client(timeout=PDF_FETCH_TIMEOUT_S, follow_redirects=True,
                          headers={"User-Agent": EXPLORER_UA}) as c:
            r = c.get(url)
            r.raise_for_status()
            if len(r.content) > PDF_MAX_BYTES:
                trail.notes.append(f"pdf_skipped_too_large: {url}")
            else:
                text = document_to_text(r.content, url)
    except Exception as e:
        trail.notes.append(f"pdf_fetch_failed: {url} ({type(e).__name__})")
    PDF_CACHE[url] = text
    return text


def _tiers_from_document_text(text: str, trail: "AuditTrail") -> list:
    """Run the text sweep and the plain-number parser over extracted document
    text. Every tier needs a label and a detected currency; years/page numbers
    are not prices; capped at PDF_MAX_TIERS."""
    from .fixers.pricing import _text_pricing_sweep
    # "Consultant: £40 + VAT" -> drop the tax/unit suffix so line patterns match.
    text = re.sub(r"(?im)([£$€]\s*[\d,]+(?:\.\d+)?)\s*(?:\+|plus|incl?\.?|excl?\.?|ex\.?)?\s*(?:VAT|GST|tax)\b.*$", r"\1", text)
    tiers = []
    for t in _text_pricing_sweep(text):
        # Inline sweep can span a line break; keep only the label's own line.
        label = (t.get("tier_label") or "").split("\n")[-1].strip()
        if len(re.findall(r"[A-Za-z]", label)) >= 3 and not any(
                x["tier_label"].lower() == label.lower() and x["price_gbp"] == t["price_gbp"] for x in tiers):
            tiers.append({**t, "tier_label": label})
    if not tiers:
        # Plain-number fee lines ("Member  450") -> pseudo table for the
        # shared parser. Needs a currency word/code somewhere in the document.
        from extractors.pricing_tables import parse_pricing_tables
        currency = money.detect_currency(text[:20000])
        rows = []
        for line in text.splitlines():
            m = _PLAIN_FEE_LINE_RE.match(line.strip())
            if not m:
                continue
            label, price_raw = m.group("label").strip(" .:|-"), m.group("price")
            if re.fullmatch(r"(19|20)\d\d", price_raw) or len(re.findall(r"[A-Za-z]", label)) < 3:
                continue  # year / page-number-ish
            amount = money.parse_number(price_raw, currency)
            if amount is None or not money.plausible(amount, currency):
                continue
            price = f"{amount:.2f}"
            if re.search(r"(?i)\b(page|tel|phone|fax|postcode|room|floor)\b", label):
                continue
            rows.append(f"<tr><td>{_html.escape(label)}</td><td>{price}</td></tr>")
        if currency and rows:
            tiers = parse_pricing_tables(
                f"<h3>Registration fees {currency}</h3><table>{''.join(rows)}</table>",
                default_currency="", max_tiers=PDF_MAX_TIERS)
    tiers = [t for t in usable_vision_tiers(tiers, trail)
             if (t.get("tier_label") or "").strip() and t.get("price_gbp")]
    return tiers[:PDF_MAX_TIERS]


def _follow_fee_document(html: Optional[str], base_url: str, budget: "ExploreBudget",
                         trail: "AuditTrail", row: Optional[dict] = None):
    """At most one fee-ish PDF/DOCX per event. Returns (tiers, url, method) or None.
    Records `pdf_followed: <url>` in the trail."""
    if not html or any(str(n).startswith("pdf_followed:") for n in trail.notes):
        return None
    from .pdf_text import find_fee_documents, document_text_gate
    for url, _text in find_fee_documents(html, base_url, limit=2, row=row):
        if budget.exhausted():
            return None
        budget.fetches += 1
        text = _fetch_document_text(url, trail)
        if not text or len(text.strip()) < 40:
            trail.notes.append(f"pdf_followed: {url}")
            trail.notes.append(f"pdf_no_text_layer (scanned?): {url}")
            continue
        ok, why = document_text_gate(text, row)
        if not ok:
            trail.notes.append(f"pdf_rejected: {url} ({why})")
            continue
        trail.notes.append(f"pdf_followed: {url}")
        trail.total_text_chars += len(text)
        tiers = _tiers_from_document_text(text, trail)
        if tiers:
            from urllib.parse import unquote
            name = unquote(urlparse(url).path.rsplit("/", 1)[-1])
            trail.notes.append(f"pdf_tiers: {len(tiers)} from {url}")
            DOCUMENT_TEXTS[url] = text
            return _found(tiers, url, f"pdf:{name}", base_url, html)
        return None  # one document per event
    return None


def _rendered_fee_tiers(url: str, html: Optional[str], trail: "AuditTrail"):
    """Fee grids loaded by JavaScript (Scientex registration forms fetch their
    prices from an XHR) are absent from the static HTML. When a registration/
    fees page yielded nothing statically but is script-driven, render it once
    and run the matrix/sweep detectors on the rendered innerText.
    Returns (tiers, method) or ([], "")."""
    if source_time_up() or html is None or not re.search(r"<script\b", html, re.I):
        return [], ""
    note = f"rendered_fee_retry: {url}"
    if note in trail.notes:
        return [], ""
    trail.notes.append(note)
    r_text, r_html, _links = render_page(url)
    if not r_text:
        return [], ""
    return _external_page_tiers(re.sub(r"[ \t\r\f\v]+", " ", r_text).replace("\n", " "), r_html or html, trail, lines=r_text)


# --- Ticketing hosts: a source of fees, not a stop --------------------------
_HOLDING_FEE_RE = re.compile(r"holding\s+fee|booking\s+deposit|fully\s+refund|refundable|refunded", re.I)


def _is_non_fee_text(s_: str) -> bool:
    from .signals import NON_FEE_CONTEXT_RE
    from centre_charge import is_centre_charge_text
    return bool(s_) and bool(NON_FEE_CONTEXT_RE.search(s_) or _HOLDING_FEE_RE.search(s_)
                             or is_centre_charge_text(s_))


def _amount_contexts(text: str):
    """[(match, is_non_fee)] for every currency amount in `text`. The context of
    an amount is the stretch BEFORE it back to the previous amount or sentence
    end, and the stretch AFTER it up to the next amount or sentence end."""
    ms = money.find_amounts(text or "")
    out = []
    for i, m in enumerate(ms):
        m_start, m_end = m.span
        prev_end = ms[i - 1].span[1] if i else 0
        next_start = ms[i + 1].span[0] if i + 1 < len(ms) else len(text)
        before = text[max(prev_end, m_start - 60): m_start]
        before = re.split(r"[.!?]\s", before)[-1]
        after = text[m_end: min(next_start, m_end + 120)]
        after = re.split(r"[.!?](?:\s|$)", after)[0]
        out.append((m, _is_non_fee_text(before) or _is_non_fee_text(after)))
    return out


def _non_fee_amount_values(text: str) -> set:
    """Numeric values the page itself calls a holding fee / deposit / refundable.
    An Eventbrite offer of exactly that amount IS the holding fee (RCPath
    "The Consultant Files": AggregateOffer 10.0 = the 10 GBP refundable hold)."""
    vals = set()
    for m, nonfee in _amount_contexts(text):
        if nonfee:
            if m.amount > 0 and money.plausible(m.amount, m.currency):
                vals.add(m.amount)
    return vals


def _strip_non_fee_amounts(text: str) -> str:
    """Remove amounts that sit in a holding-fee / deposit / refundable context
    (RCPath Eventbrite: "£10 holding fee ... fully refunded"). The context of
    an amount is the stretch BEFORE it back to the previous amount or sentence
    end, and the stretch AFTER it up to the next amount or sentence end."""
    if not text:
        return text
    out, last = [], 0
    for m, nonfee in _amount_contexts(text):
        if nonfee:
            out.append(text[last:m.span[0]])
            last = m.span[1]
    out.append(text[last:])
    return "".join(out)


def _ld_event_nodes(html: str):
    """Yield every JSON-LD dict that carries `offers`."""
    def walk(n):
        if isinstance(n, list):
            for x in n:
                yield from walk(x)
        elif isinstance(n, dict):
            if "offers" in n:
                yield n
            for v in n.values():
                if isinstance(v, (dict, list)):
                    yield from walk(v)
    for m in re.finditer(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script\s*>',
                         html or "", re.I | re.S):
        try:
            data = json.loads(_html.unescape(m.group(1)).strip())
        except Exception:
            continue
        yield from walk(data)


def _num(v, currency: Optional[str] = None) -> Optional[float]:
    """Structured-data price (JSON-LD / Eventbrite) -> float via `money.parse_number`
    ("1.500,00" = 1500, "95,50" = 95.5, "1,200" = 1200). Numbers pass through. 0 <
    value <= the per-currency cap, else None."""
    try:
        if isinstance(v, str):
            v = v.strip()
            # schema.org prices are dot-decimal ("1500.50"); anything else goes through money
            f = float(v) if re.fullmatch(r"\d+(?:\.\d+)?", v) else money.parse_number(v, currency)
            if f is None:
                return None
        else:
            f = float(v)
    except (TypeError, ValueError):
        return None
    return f if 0 < f <= money.max_amount(currency) else None


def _offer_tiers(offers, default_label: str) -> list:
    out: list = []
    seen: set = set()

    def add(label: str, price, cur):
        cur = money.normalize_currency(cur)
        p_ = _num(price, cur)
        if p_ is None or not cur:
            return          # currency comes from the offer, never defaulted
        label = re.sub(r"\s+", " ", str(label or default_label)).strip()[:200] or default_label
        if _is_non_fee_text(label):
            return
        key = (label.lower(), p_, cur)
        if key in seen:
            return
        seen.add(key)
        out.append({"tier_label": label, "price_gbp": p_, "currency": cur,
                    "is_early_bird": "early" in label.lower(), "early_bird_deadline": None})

    for o in (offers if isinstance(offers, list) else [offers]):
        if not isinstance(o, dict):
            continue
        ctx = " ".join(str(o.get(k) or "") for k in ("name", "description", "category"))
        if _is_non_fee_text(ctx):
            continue
        typ = str(o.get("@type") or "")
        if "AggregateOffer" in typ:
            nested = o.get("offers")
            if nested:
                out.extend(x for x in _offer_tiers(nested, default_label)
                           if (x["tier_label"].lower(), x["price_gbp"], x["currency"]) not in seen)
                continue
            lo, hi = o.get("lowPrice"), o.get("highPrice")
            cur = o.get("priceCurrency")
            nm = o.get("name") or default_label
            if _num(lo) is not None and _num(hi) is not None and _num(lo) != _num(hi):
                add(f"{nm} (from)", lo, cur)
                add(f"{nm} (up to)", hi, cur)
            else:
                add(nm, lo if _num(lo) is not None else hi, cur)
        else:
            add(o.get("name"), o.get("price"), o.get("priceCurrency"))
    return out


def _eventbrite_inline_tiers(html: str) -> list:
    """Eventbrite's server data lists ticket classes as ...,"display_name":"X",
    ...,"cost":{"currency":"GBP","major_value":"45.00",...}. Only the "cost"
    object is read (never "fee" / "tax" / "actual_cost")."""
    out: list = []
    seen: set = set()
    for m in re.finditer(r'"cost"\s*:\s*(\{[^{}]*\})', html or ""):
        try:
            c = json.loads(m.group(1))
        except Exception:
            continue
        cur = money.normalize_currency(c.get("currency"))
        price = _num(c.get("major_value"), cur)
        if price is None or not cur:
            continue
        back = (html or "")[max(0, m.start() - 700): m.start()]
        names = re.findall(r'"(?:display_name|name)"\s*:\s*"([^"]{1,120})"', back)
        label = names[-1] if names else "Ticket"
        if _is_non_fee_text(label):
            continue
        key = (label.lower(), price, cur)
        if key not in seen:
            seen.add(key)
            out.append({"tier_label": label, "price_gbp": price, "currency": cur,
                        "is_early_bird": "early" in label.lower(), "early_bird_deadline": None})
    return out


def _ticketing_tiers(row: dict, text: Optional[str], html: Optional[str],
                     trail: Optional["AuditTrail"] = None) -> tuple:
    """(tiers, how) from a ticketing-host page: JSON-LD offers, Eventbrite
    inline ticket data, else the rendered text with holding-fee / deposit /
    refundable amounts removed. The tiers belong to the row only when the page
    (or the JSON-LD event) passes the identity check: a title/token match
    (`external_identity_ok`) AND, when the event states a start date, the same
    date as the row (a different occurrence is a different event)."""
    page_ok = external_identity_ok(row, text or "")
    held = _non_fee_amount_values(text or "")      # holding fee / deposit amounts named on the page
    want_date = (row.get("start_date") or "")[:10]
    for node in _ld_event_nodes(html or ""):
        name = str(node.get("name") or "")
        if name and not external_identity_ok(row, name):
            continue
        if not name and not page_ok:
            continue
        sd = str(node.get("startDate") or "")[:10]
        if sd and want_date and re.fullmatch(r"\d{4}-\d{2}-\d{2}", sd) and sd != want_date:
            if trail is not None:
                trail.notes.append(f"ticketing_date_mismatch: {sd} != {want_date}")
            continue
        tiers = [t for t in _offer_tiers(node.get("offers"), "Ticket") if t["price_gbp"] not in held]
        if tiers:
            return tiers, "jsonld"
    if not page_ok:
        return [], ""
    inline = [t for t in _eventbrite_inline_tiers(html or "") if t["price_gbp"] not in held]
    if inline:
        return inline, "inline"
    clean = _strip_non_fee_amounts(text or "")
    html_arg = None if clean != (text or "") else html   # tables may still hold the stripped amounts
    tiers, how = _external_page_tiers(clean, html_arg, trail)
    tiers = [t for t in tiers if not _is_non_fee_text(t.get("tier_label", ""))]
    return (tiers, f"text_{how}") if tiers else ([], "")


def ticketing_host_tiers(row: dict, text: Optional[str], html: Optional[str],
                         trail: Optional["AuditTrail"] = None) -> list:
    return _ticketing_tiers(row, text, html, trail or AuditTrail())[0]


def _subpage_identity(row: dict, url: str, html: Optional[str], text: Optional[str],
                      shell_titles=()) -> tuple:
    """(verdict, reason) from the scrape-time fail-closed page identity check.
    Any error is REJECTED (fail closed)."""
    try:
        from extractors.discovery import page_identity, own_paths
        v, why = page_identity(row, url, html or "", text or "", own=own_paths(row),
                               shell_titles=list(shell_titles or ()))
        v = str(v).upper()
        # Single-event relaxation: a WEAK same-host page counts as the event's own ONLY on a
        # dedicated congress host — the source's one live row AND a root-path source_url
        # (ddw.org/, ukio.org.uk/ ...). A society site that happens to hold one live row
        # (rcog.org.uk/careers-and-training/.../course) gets no relaxation: its membership
        # or course pages are site-wide (verifier repro 2026-10-30).
        src = row.get("source_url") or ""
        if (v == "WEAK" and row.get("_single_event_site") and src
                and urlparse(src).path in ("", "/")
                and _same_site_as_row(row, url, src)):
            return "STRONG", "single_event_site"
        return v, why
    except Exception:
        return "REJECTED", "identity_error"


PROVENANCE_IDENTITIES = ("own_page", "strong")


class _Found(tuple):
    """(tiers, url, method) with `.page`: the HTML page the tiers were read from
    (for a document, the page that linked it). Unpacks exactly like the plain tuple."""
    page: Optional[str] = None
    html: Optional[str] = None
    text: Optional[str] = None


def _found(tiers, url: str, method: str, page: Optional[str], html: Optional[str] = None,
           text: Optional[str] = None) -> "_Found":
    f = _Found((tiers, url, method))
    f.page, f.html, f.text = page, html, text
    return f


def _norm_page_url(u: Optional[str]) -> str:
    """scheme-less, www-less, fragment-less, trailing-slash-less form for URL equality."""
    p = urlparse(str(u or "").strip())
    host = p.netloc.lower().removeprefix("www.")
    if not host:
        return ""
    return host + (p.path or "").rstrip("/") + (("?" + p.query) if p.query else "")


_ROOT_MICROSITE_CACHE: dict = {}


def _organiser_root_is_this_event(row: dict, organiser_url: str, page_url: str, html, text) -> bool:
    """True when the row's organiser_url is a bare-host congress microsite whose ROOT page is
    itself about this event (identity_match_strength strong). Cached per (url, title)."""
    key = (organiser_url, row.get("conference_name"))
    if key in _ROOT_MICROSITE_CACHE:
        return _ROOT_MICROSITE_CACHE[key]
    root_text, root_html = None, None
    if _norm_page_url(page_url) == _norm_page_url(organiser_url):
        root_html = html
        root_text = text or (_html.unescape(re.sub(r"<[^>]+>", " ", html)) if html else None)
    if not root_text:
        try:
            root_text, root_html = fetch_page_text_and_html(organiser_url)
        except Exception:
            root_text = root_html = None
    ok = False
    if root_text:
        # the ROOT must be about this event: its main heading / <title> equals or contains the
        # row title, or it carries the row's start date. Token density alone is not enough.
        from extractors.discovery import _norm, _has, _main_headings
        title_n = _norm(row.get("conference_name"))
        _tm = re.search(r"<title\b[^>]*>(.*?)</title\s*>", root_html or "", re.I | re.S)
        heads = _main_headings(root_html or "") + ([_tm.group(1)] if _tm else [])
        ok = (bool(title_n) and any(_has(_norm(h), title_n) for h in heads)) \
            or _text_has_start_date(row, " ".join(heads) + " " + (root_text or "")[:500])
        _ROOT_MICROSITE_CACHE[key] = ok
    return ok


def external_evidence(row: Optional[dict], page_url: str, base_url: str, html: Optional[str] = None,
                      text: Optional[str] = None, *, gated: bool = True, via_own_page: bool = False):
    """(evidence_url, identity) for a page that is not the row's own page, or None.

    Accepted: a same-site page (`gated=True`: the caller already ran `_subpage_identity` and it
    was STRONG), or an external page for which the scrape-time `page_identity` returns STRONG
    with the row's organiser_url / booking_url counted as own paths. Guards:
      - a declared URL owns its children only through `own_paths` (a listing that is an ancestor
        of the row's own URL owns nothing), and a child page reached only through a declared path
        must NAME the row title in its heading / body unless the declared URL slug is the event's;
      - "the page IS the declared link" counts only for a declared URL with a non-root path
        (a bare host owns nothing) and never when page_identity REJECTS the page;
      - a ticketing-host page reached from the row's own page (`via_own_page`) is strong when its
        heading / <title> CONTAINS the row title;
      - a dedicated microsite (bare-host organiser_url on a different host than the source) gets
        the single-event relaxation (WEAK -> strong) only when its ROOT page is about this event.
    A different host, other-edition path, another event's heading or a generic page stays out."""
    if gated and _same_site_as_row(row, page_url, base_url):
        return page_url, "strong"
    if not row or not page_url:
        return None
    try:
        from extractors.discovery import (page_identity, own_paths, _own_path, _under_own_path,
                                          _norm, _has, _all_headings, _host)
        declared = [u for u in (row.get("organiser_url"), row.get("booking_url")) if u]
        real_own = list(own_paths(row))
        declared_own = []
        for d in declared:
            o = _own_path(d)
            if o and o not in real_own and o in own_paths({**row, "booking_url": d}):
                declared_own.append(o)          # a listing ancestor of the row's own URL is dropped
        if not text and html:
            text = _html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))).strip()
        verdict, why = page_identity(row, page_url, html or "", text or "", own=real_own + declared_own,
                                     shell_titles=list(row.get("_shell_titles") or ()))
        verdict = str(verdict).upper()
        title_n = _norm(row.get("conference_name"))
        heads_n = [_norm(h) for h in _all_headings(html or "")]
        title_in_heading = bool(title_n) and any(_has(h, title_n) for h in heads_n)
        title_in_body = bool(title_n) and _has(_norm((text or "")[:250_000]), title_n)
    except Exception:
        return None
    if verdict == "REJECTED":
        return None
    n = _norm_page_url(page_url)
    if verdict == "STRONG":
        if why == "own_path" and _under_own_path(page_url, declared_own) \
                and not _under_own_path(page_url, real_own):
            # strong only through a declared (organiser / booking) path: the page must name the event
            toks = re.findall(r"[a-z0-9]{5,}", (row.get("conference_name") or "").lower())
            slug_match = any(any(t in o[1] for t in toks)
                             for o in declared_own if _under_own_path(page_url, [o]))
            if not (title_in_heading or title_in_body or slug_match):
                return None
        return page_url, "strong"
    # ---- WEAK from here
    # exception: the page IS a declared link with a non-root path
    if n and any(_own_path(d) and _norm_page_url(d) == n for d in declared):
        return page_url, "strong"
    # (a) ticketing host reached from the row's own page: heading / <title> contains the title
    if via_own_page and TICKETING_HOST_RE.search(urlparse(page_url).netloc or "") and title_in_heading:
        return page_url, "strong"
    # (b) dedicated congress microsite
    org = (row.get("organiser_url") or "").strip()
    if org and not _own_path(org) and _host(org) and _host(org) == _host(page_url) \
            and _host(org) != _host(row.get("source_url") or base_url):
        if _organiser_root_is_this_event(row, org, page_url, html, text):
            return page_url, "strong"
    return None


def _price_in_text(price, text: str) -> bool:
    try:
        fm = f"{float(price):.2f}"
    except (TypeError, ValueError):
        return False
    whole, frac = fm.split(".")
    flat = re.sub(r"(?<=\d)[,\u202f\u00a0](?=\d{3}\b)", "", text or "")
    pat = rf"(?<![\d.]){whole}(?:\.{frac[0]}{frac[1]}?)?(?!\d)" if frac != "00" else rf"(?<![\d.]){whole}(?:\.00?)?(?!\d)"
    return re.search(pat, flat) is not None


def _locate_evidence(tiers: list, sources: list):
    """Which provenance-eligible page the tiers came from: (url, identity) of the source whose
    text carries the most tier prices (>= 1), or None. `sources` = [(url, identity, text)]."""
    best, best_n = None, 0
    for url, ident, text in sources:
        n = sum(1 for t in tiers if _price_in_text(t.get("price_gbp"), text))
        if n > best_n:
            best, best_n = (url, ident), n
    return best


def _same_site_as_row(row: Optional[dict], url: str, base_url: str) -> bool:
    if not row:
        return False
    def _h(u: str) -> str:
        return urlparse(u or "").netloc.lower().removeprefix("www.")
    host = _h(row.get("source_url") or base_url)
    return bool(host) and _h(url) == host


def _follow_registration_subpages(html: str, base_url: str, budget: "ExploreBudget",
                                  trail: "AuditTrail", limit: int = 2, row: Optional[dict] = None):
    """On an external event site, fetch up to `limit` same-host registration/
    fees links and run the text sweep then the (budgeted) image pass on each.
    Returns (tiers, url, method) or None. Records `external_subpage_followed`."""
    from .fixers.pricing import _text_pricing_sweep as _sweep
    for url, text in find_registration_links(html, base_url, limit=limit):
        if budget.exhausted():
            trail.notes.append("explore_budget_exhausted: stopped external sub-page walk")
            return None
        sub_text, sub_html = budget.fetch(url)
        if not sub_text:
            continue
        if _same_site_as_row(row, url, base_url):
            _v, _why = _subpage_identity(row, url, sub_html, sub_text,
                                         (row or {}).get("_shell_titles"))
            if _v != "STRONG":
                trail.notes.append(f"subpage_rejected: {url} ({_why})")
                continue
        trail.subpages_fetched.append(url)
        trail.total_text_chars += len(sub_text)
        trail.notes.append(f"external_subpage_followed: {url} ({text})")
        tiers = _sweep(sub_text)
        if tiers:
            trail.notes.append(f"external_subpage_text: {len(tiers)} tiers from {url}")
            return _found(tiers, url, "text", url, sub_html, sub_text)
        tt = _plain_table_tiers(sub_html, trail)
        if tt:
            trail.notes.append(f"external_subpage_table: {len(tt)} tiers from {url}")
            return _found(tt, url, "table", url, sub_html, sub_text)
        _pdf = _follow_fee_document(sub_html, url, budget, trail, row=row)
        if _pdf:
            return _pdf
        rt, how = _rendered_fee_tiers(url, sub_html, trail)
        if rt:
            trail.notes.append(f"external_subpage_rendered_{how}: {len(rt)} tiers from {url}")
            return _found(rt, url, f"rendered_{how}", url, sub_html, sub_text)
        if sub_html and vision_time_left() and not source_time_up():
            images = find_money_images(sub_html, url, limit=4, trail=trail)
            if images:
                try:
                    from vision import extract_pricing_from_images
                    import time as _t
                    _t0 = _t.time()
                    vt = usable_vision_tiers(
                        extract_pricing_from_images(images, stop_at=get_source_deadline()), trail)
                    _note_vision_time(_t.time() - _t0)
                    trail.images_ocred += len(images)
                    if vt:
                        trail.notes.append(f"external_subpage_vision: {len(vt)} tiers from {url}")
                        return _found(vt, url, "vision", url, sub_html, sub_text)
                except Exception as e:
                    trail.notes.append(f"external_subpage_vision_failed: {e}")
    return None


# --- Nav-page follow (microsites whose fees sit under "General Info") --------
NAV_MAX_PAGES = 3
NAV_MAX_LINKS = 24
NAV_SCAN_LINKS = 150   # anchors classified before ranking: position must not matter
NAV_FETCH_ALLOWANCE = int(os.environ.get("REMEDIATOR_EXPLORE_NAV_FETCHES", "5"))
# Reduced allowance for sources NOT flagged detail_is_multipage (Level 2, X2).
NAV_UNFLAGGED_ALLOWANCE = 2
NAV_RENDER_WAIT_MS = int(os.environ.get("REMEDIATOR_NAV_RENDER_WAIT_MS", "4000"))
_NAV_SKIP_RE = re.compile(
    r"\b(?:privacy|contact|home|news|sponsor\w*|exhibit\w*|gallery|cookies?|terms|"
    r"log\s?in|sign\s?in|member\s+area|newsletter|press|media)\b", re.I)
# (rank, regex) - lower rank first. Fees often hide under General/Practical Info.
_NAV_FEE_RANKS = (
    (0, re.compile(r"\b(?:registration|register|fees?|pricing|prices?|costs?|rates?|tickets?|"
                   r"delegate\s+(?:information|info|rates?|fees?)|book(?:ing)?)\b", re.I)),
    (1, re.compile(r"\b(?:general\s+info(?:rmation)?|practical(?:\s+info(?:rmation)?)?)\b", re.I)),
    (2, re.compile(r"\b(?:info(?:rmation)?|participants?|delegates?|attend\w*|venue)\b", re.I)),
)
_NAV_ABSTRACT_RE = re.compile(
    r"\b(?:abstracts?|call\s+for\s+(?:papers|abstracts|posters)|submissions?|posters?)\b", re.I)

RENDER_CACHE: dict = {}
_render_browser = None


# Rendering runs on ONE dedicated worker thread: Playwright's sync API refuses
# to start inside a thread that already has a running event loop, and
# remediator.fetcher's PageCache (its 403 fallback) leaves one on the caller's
# thread. The browser object must also stay on the thread that created it.
from concurrent.futures import ThreadPoolExecutor as _TPE
_RENDER_POOL = _TPE(max_workers=1, thread_name_prefix="explorer-render")


def close_render_browser() -> None:
    """Shut the lazily-started Playwright used for JS-rendered nav sites."""
    try:
        _RENDER_POOL.submit(_close_render_browser_impl).result(timeout=30)
    except Exception:
        _close_render_browser_impl()


def _close_render_browser_impl() -> None:
    global _render_browser
    if _render_browser is not None:
        try:
            _render_browser.close()
        except Exception:
            pass
        _render_browser = None


def render_page(url: str) -> tuple[Optional[str], Optional[str], list]:
    """Rendered-DOM fetch for JS sites (Wix etc.): (innerText, outer HTML,
    [(abs_url, text, in_nav)]). Cached per run. (None, None, []) on failure or
    once the source deadline has passed. Runs on the render worker thread."""
    if safe_fetch.enabled():
        return None, None, []  # safe mode: no browser
    if url in RENDER_CACHE:
        return RENDER_CACHE[url]
    if source_time_up():
        return None, None, []
    try:
        return _RENDER_POOL.submit(_render_page_impl, url).result(timeout=120)
    except Exception as e:
        logger.warning(f"explorer: rendered fetch failed for {url}: {type(e).__name__}: {e}")
        return None, None, []


def _render_page_impl(url: str) -> tuple[Optional[str], Optional[str], list]:
    global _render_browser
    result: tuple = (None, None, [])
    try:
        if _render_browser is None:
            from browser import BrowserController
            _render_browser = BrowserController()
            _render_browser.launch()
            import atexit
            atexit.register(close_render_browser)
        b = _render_browser
        b.navigate(url)
        b.page.wait_for_timeout(NAV_RENDER_WAIT_MS)
        text = b.page.evaluate("() => document.body.innerText || ''") or ""
        html = b.page.content()
        raw = b.page.evaluate(
            """() => [...document.querySelectorAll('a[href]')].map(a => [a.href,
                 (a.innerText || a.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 80),
                 !!a.closest('nav, header, [role=navigation]')])""") or []
        links = [(h, t, bool(n)) for h, t, n in raw]
        result = (text[:200000], html, links)
    except Exception as e:
        logger.warning(f"explorer: rendered fetch failed for {url}: {type(e).__name__}: {e}")
    RENDER_CACHE[url] = result
    return result


def static_nav_links(html: str, base_url: str) -> list:
    """Anchors from raw HTML as [(abs_url, text, in_nav)] (nav/header anchors flagged)."""
    out: list = []
    if not html:
        return out
    nav_spans = [(m.start(), m.end()) for m in re.finditer(
        r"<(nav|header)\b.*?</\1\s*>", html, re.I | re.S)]
    for m in _ANCHOR_RE.finditer(html):
        href = m.group(1).strip()
        if not href or href.startswith(("#", "javascript:", "mailto:", "tel:")):
            continue
        text = re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()
        in_nav = any(a <= m.start() < b for a, b in nav_spans)
        out.append((urljoin(base_url, href), text[:80], in_nav))
    return out


def prioritise_nav_links(links: list, base_url: str, *, need_abstract: bool = True,
                         max_pages: int = NAV_MAX_PAGES,
                         max_links: int = NAV_MAX_LINKS) -> list:
    """Top-level nav links worth fetching: [(url, text, kind)] with kind
    "fees" or "abstract". Same host only, at most `max_links` considered
    (nav-contained first), privacy/contact/home/news/sponsor/gallery skipped.
    Fee-ish pages (registration|fees|general info|practical|information|
    participants|attend|venue) come before abstract/call-for-papers pages;
    one abstract slot is reserved so a long fee list cannot crowd it out."""
    host = urlparse(base_url).netloc.lower().removeprefix("www.")
    self_url = base_url.split("#")[0].rstrip("/")
    nav = [l for l in links if l[2]] or list(links)
    seen: set = set()
    cands: list = []
    for url, text, _in_nav in nav:
        pu = urlparse(url)
        if pu.scheme not in ("http", "https") or pu.netloc.lower().removeprefix("www.") != host:
            continue
        clean = url.split("#")[0]   # query strings are part of the page identity
        if clean.rstrip("/") == self_url or clean in seen:
            continue
        seen.add(clean)
        if not text and not pu.path.strip("/"):
            continue
        cands.append((clean, text))
        if len(cands) >= NAV_SCAN_LINKS:
            break
    fees: list = []
    abstracts: list = []
    for url, text in cands:
        path = urlparse(url).path.replace("-", " ").replace("_", " ")
        if not urlparse(url).path.strip("/") or _NAV_SKIP_RE.search(text) or _NAV_SKIP_RE.search(path):
            continue
        rank = next((r for r, rx in _NAV_FEE_RANKS if rx.search(text)), None)
        if rank is not None:
            fees.append((rank, url, text))
        elif _NAV_ABSTRACT_RE.search(text):
            if need_abstract:
                abstracts.append((url, text))
        else:
            rank = next((r for r, rx in _NAV_FEE_RANKS if rx.search(path)), None)
            if rank is not None:
                fees.append((rank, url, text))
            elif need_abstract and _NAV_ABSTRACT_RE.search(path):
                abstracts.append((url, text))
    fees.sort(key=lambda x: x[0])  # stable
    fees = fees[:max_links]       # rank first, THEN cap: link position no longer matters
    abstracts = abstracts[:max_links]
    chosen = [(u, t, "fees") for _, u, t in fees[:max_pages - 1 if abstracts else max_pages]]
    chosen += [(u, t, "abstract") for u, t in abstracts[:max(1, max_pages - len(chosen))]]
    for _, u, t in fees[len(chosen):]:
        if len(chosen) >= max_pages:
            break
        if all(u != c[0] for c in chosen):
            chosen.append((u, t, "fees"))
    return chosen[:max_pages]


def _nav_abstract_status(row: dict, text: str) -> Optional[dict]:
    """classify_submission on a nav page -> abstract_status patch dict (only
    when it finds a deadline or an explicit programme state)."""
    if not text or not re.search(r"abstract|poster|call for papers", text, re.I):
        return None
    from datetime import date
    from extractors.abstract_classifier import classify_submission
    start = None
    try:
        start = date.fromisoformat(str(row.get("start_date"))[:10])
    except (ValueError, TypeError):
        pass
    is_open, deadline, note = classify_submission(text, date.today(), start)
    if deadline:
        return {"abstract_open": bool(is_open), "abstract_deadline": deadline.isoformat(),
                "abstract_deadline_note": None}
    return None


def nav_has_discovery_words(html: str, base_url: str) -> bool:
    """True when the page's own nav/header links carry a fee / abstract / venue
    word (gate for the reduced nav walk on sources not flagged multipage)."""
    for _u, text, in_nav in static_nav_links(html or "", base_url):
        if not in_nav or not text:
            continue
        if any(rx.search(text) for _r, rx in _NAV_FEE_RANKS) or _NAV_ABSTRACT_RE.search(text):
            return True
    return False


def _follow_nav_pages(row: dict, html: str, base_url: str, trail: "AuditTrail",
                      extras: dict, llm_call=None, fetch_allowance: Optional[int] = None,
                      own_site: bool = False):
    """Microsite fallback: no registration-named link, so follow up to 3 of
    the site's top-level nav pages (General Info / Practical / Abstracts ...).
    Runs every fee detector on each page and the abstract classifier on
    abstract pages (result lands in extras["abstract_status"]).
    Returns (tiers, url, method) or None. Own small fetch allowance."""
    if not html or any(str(n).startswith("nav_page_followed:") for n in trail.notes):
        return None
    budget = ExploreBudget(max_fetches=NAV_FETCH_ALLOWANCE if fetch_allowance is None else fetch_allowance)
    need_abs = not row.get("abstract_deadline")
    rendered = False
    picks = prioritise_nav_links(static_nav_links(html, base_url), base_url, need_abstract=need_abs)
    if not picks and not budget.exhausted():
        budget.fetches += 1
        r_text, r_html, r_links = render_page(base_url)
        rendered = bool(r_links)
        picks = prioritise_nav_links(r_links, base_url, need_abstract=need_abs)
        trail.notes.append(f"nav_links_rendered: {len(r_links)} links, {len(picks)} picked")
    found = None
    for url, text, kind in picks:
        if budget.exhausted():
            trail.notes.append("explore_budget_exhausted: stopped nav-page walk")
            break
        if kind == "fees" and found:
            continue
        if kind == "abstract" and "abstract_status" in extras:
            continue
        budget.fetches += 1
        _t = None
        if rendered:
            p_lines, p_html, _l = render_page(url)
        else:
            _t, p_html = fetch_page_text_and_html(url)
            p_lines = None
        flat = re.sub(r"\s+", " ", p_lines) if p_lines else (_t or "")
        if not (flat or p_html):
            continue
        if own_site and _same_site_as_row(row, url, base_url):
            _v, _why = _subpage_identity(row, url, p_html, flat, row.get("_shell_titles"))
            if _v != "STRONG":
                trail.notes.append(f"subpage_rejected: {url} ({_why})")
                continue
        trail.subpages_fetched.append(url)
        trail.total_text_chars += len(flat or "")
        trail.notes.append(f"nav_page_followed: {url} ({text})")
        if need_abs and "abstract_status" not in extras:
            ab = _nav_abstract_status(row, flat or "")
            if ab:
                extras["abstract_status"] = ab
                # provenance of the side finding: the runner refuses to write it without this
                if _same_site_as_row(row, url, base_url) and own_site:
                    _aev = (url, "strong")          # passed _subpage_identity above
                else:
                    _aev = external_evidence(row, url, base_url, p_html, flat, gated=False)
                if _aev:
                    extras["abstract_status_evidence"] = {"url": _aev[0], "identity": _aev[1]}
                else:
                    trail.notes.append(f"provenance_rejected: {url} (nav abstract page)")
                trail.notes.append(
                    f"nav_abstract: deadline {ab['abstract_deadline']} open={ab['abstract_open']} from {url}")
        if kind == "fees" and not found:
            tiers, how = _external_page_tiers(flat, p_html, trail, lines=p_lines)
            if tiers:
                trail.notes.append(f"nav_{how}: {len(tiers)} tiers from {url}")
                found = _found(tiers, url, f"nav_{how}", url, p_html, flat)
                continue
            _pdf = _follow_fee_document(p_html, url, budget, trail, row=row)
            if _pdf:
                found = _pdf       # .page = this nav page (the document's linking page)
                found.text = flat
                continue
            if not rendered:
                rt, how = _rendered_fee_tiers(url, p_html, trail)
                if rt:
                    trail.notes.append(f"nav_rendered_{how}: {len(rt)} tiers from {url}")
                    found = _found(rt, url, f"nav_rendered_{how}", url, p_html, flat)
                    continue
            if p_html and vision_time_left() and not source_time_up():
                images = find_money_images(p_html, url, limit=4, trail=trail)
                if images:
                    try:
                        from vision import extract_pricing_from_images
                        import time as _t2
                        _t0 = _t2.time()
                        vt = usable_vision_tiers(
                            extract_pricing_from_images(images, stop_at=get_source_deadline()), trail)
                        _note_vision_time(_t2.time() - _t0)
                        trail.images_ocred += len(images)
                        if vt:
                            trail.notes.append(f"nav_vision: {len(vt)} tiers from {url}")
                            found = _found(vt, url, "nav_vision", url, p_html, flat)
                    except Exception as e:
                        trail.notes.append(f"nav_vision_failed: {e}")
    return found


SUBPAGE_TEXT_PAGE_CAP = 6000
SUBPAGE_TEXT_TOTAL_CAP = 20000


def explore_for_pricing(
    *,
    row: dict,
    page_text: str,
    page_html: Optional[str],
    base_url: str,
    llm_call: Callable[[str], Optional[str]],
) -> ExploreResult:
    """Pricing-specific exploration. Returns ExploreResult; side findings
    (abstract status from a nav page) ride on `result.extras`."""
    extras: dict = {}
    res = _explore_for_pricing(row=row, page_text=page_text, page_html=page_html,
                               base_url=base_url, llm_call=llm_call, extras=extras)
    res.extras = extras
    return res


def _llm_tiers_to_schema(parsed_tiers) -> list:
    """LLM tier dicts -> our tier schema. The currency must be a valid code (or symbol /
    name `money.normalize_currency` knows); a tier without one is DROPPED and logged,
    never defaulted to GBP. Amounts over the per-currency cap are dropped too."""
    out_tiers: list = []
    for t in parsed_tiers or []:
        if not isinstance(t, dict):
            continue
        try:
            price = float(t.get("price"))
        except (TypeError, ValueError):
            continue
        label = str(t.get("tier_label", "")).strip()[:200]
        if not label or price <= 0:
            continue
        from centre_charge import is_centre_charge_text
        if is_centre_charge_text(label):
            logger.info("explorer: llm centre-charge tier dropped")
            continue
        cur = money.normalize_currency(t.get("currency"))
        if not cur:
            logger.warning("explorer: llm tier %r dropped: no valid currency (%r); not defaulting to GBP",
                           label[:60], t.get("currency"))
            continue
        if not money.plausible(price, cur):
            logger.warning("explorer: llm tier %r dropped: %s %s over the plausible cap", label[:60], cur, price)
            continue
        out_tiers.append({
            "tier_label": label,
            "price_gbp": price,
            "currency": cur,
            "is_early_bird": bool(t.get("is_early_bird")),
            "early_bird_deadline": t.get("early_bird_deadline"),
        })
    return out_tiers


def _explore_for_pricing(
    *,
    row: dict,
    page_text: str,
    page_html: Optional[str],
    base_url: str,
    llm_call: Callable[[str], Optional[str]],
    extras: dict,
) -> ExploreResult:
    trail = AuditTrail()
    trail.total_text_chars = len(page_text or "")
    accumulated_text = (page_text or "")[:8000]
    accumulated_tiers: list = []
    budget = ExploreBudget()
    _sub_chars = [0]
    # provenance-eligible pages whose text feeds the final LLM pass: (url, identity, text)
    evidence_sources: list = [(base_url, "own_page", page_text or "")]

    def _accumulate(url: str, txt: Optional[str], identity: Optional[str] = None) -> None:
        """Feed the final LLM pass the text of each identity-checked sub-page
        (6 000 chars per page, 20 000 in total)."""
        nonlocal accumulated_text
        if txt and identity in PROVENANCE_IDENTITIES:
            evidence_sources.append((url, identity, txt))
        room = SUBPAGE_TEXT_TOTAL_CAP - _sub_chars[0]
        if not txt or room <= 0:
            return
        piece = txt[:min(SUBPAGE_TEXT_PAGE_CAP, room)]
        _sub_chars[0] += len(piece)
        accumulated_text += f"\n\n--- SUB-PAGE {url} ---\n{piece}"

    identity_tokens: set = set()  # filled by the sub-page block; Tier 3 must not NameError without it
    external_seen: Optional[str] = None  # last external page fetched (organiser_url retry hint)

    # 1. Inventory: tabs already in page_text (fetcher expanded them).
    # If text contains £/$/€, try regex sweep first
    from .fixers.pricing import _text_pricing_sweep
    tiers = _text_pricing_sweep(page_text or "")
    if tiers:
        trail.llm_reasoning = "Found prices via text regex sweep on main page (tabs already expanded by fetcher)."
        trail.notes.append(f"regex_sweep_main: {len(tiers)} tiers")
        return ExploreResult(
            field="pricing", value=tiers, method="tab_text_regex",
            audit_trail=trail, found=True,
            evidence_url=base_url, evidence_identity="own_page",
        )

    # 1b. Main-page fee image: only an image sitting under this page's own
    # fee/registration heading (strict) — not site-wide promo banners.
    if page_html and vision_time_left() and not source_time_up():
        images = find_money_images(page_html, base_url, limit=2, strict=True, trail=trail)
        if images:
            try:
                from vision import extract_pricing_from_images
                import time as _t
                _t0 = _t.time()
                vtiers = usable_vision_tiers(
                    extract_pricing_from_images(images, stop_at=_source_deadline), trail)
                _note_vision_time(_t.time() - _t0)
                trail.images_ocred += len(images)
                if vtiers:
                    trail.llm_reasoning = (
                        f"Found prices via vision LLM on {len(images)} fee-heading image(s) "
                        f"on the main event page.")
                    trail.notes.append(f"vision_main_page: {len(vtiers)} tiers")
                    return ExploreResult(
                        field="pricing", value=vtiers, method="vision_main_page",
                        audit_trail=trail, found=True,
                        evidence_url=base_url, evidence_identity="own_page",
                    )
            except Exception as e:
                trail.notes.append(f"vision_main_page_failed: {e}")

    # 1c. Fee PDF/DOCX linked from the main page.
    _pdf = _follow_fee_document(page_html, base_url, budget, trail, row=row)
    if _pdf:
        ptiers, purl, pmethod = _pdf
        trail.llm_reasoning = f"Found prices in linked fee document {purl}."
        return ExploreResult(field="pricing", value=ptiers, method=pmethod,
                             audit_trail=trail, found=True, external_url=purl,
                             evidence_url=base_url, evidence_identity="own_page")

    # 2. Walk same-domain sub-pages if HTML available
    parsed = urlparse(base_url)
    host = parsed.netloc.lower()
    if page_html and not any(d in host for d in SKIP_SUBPAGE_GUESS_DOMAINS):
        # Discover relevant sub-pages via anchor scanning (smarter than fixed guesses)
        # Explicit registration/fees links on the page (nav included) go
        # BEFORE any guessed suffix or loosely-matched anchor.
        reg_links = find_registration_links(page_html, base_url, limit=3)
        reg_link_text = {u: t for u, t in reg_links}
        anchors = [u for u, _ in reg_links] + find_same_domain_anchors(page_html, base_url, limit=15)
        # Walk homepage too — many sites put fees on a dedicated sub-site
        # (e.g. /latest-conference-2026/) that isn't linked from the
        # individual event page but IS on the homepage.
        try:
            home_url = f"https://{host}/"
            _, home_html = budget.fetch(home_url)
            if home_html:
                home_anchors = find_same_domain_anchors(home_html, home_url, limit=10)
                anchors.extend(home_anchors)
        except Exception:
            pass
        # If keyword filter found very few anchors, ask LLM to classify
        if len(anchors) < 3:
            try:
                llm_anchors = llm_classify_anchors(
                    html=page_html, base_url=base_url, field="registration fees",
                    event_title=row.get("conference_name") or "",
                    llm_call=llm_call, limit=6,
                )
                anchors.extend(llm_anchors)
                trail.notes.append(f"llm_classified_anchors: {len(llm_anchors)}")
            except Exception as e:
                trail.notes.append(f"llm_classify_failed: {e}")
        # Also try common suffixes off the base URL
        # Guessed suffixes are the lowest-value candidates (many CMSs answer 200
        # for any path, each then costing a vision call). When the page links
        # out explicitly (register / book online / ticketing host) the Tier 3
        # external follow is the better use of the budget, so skip the guesses.
        _has_explicit_external = bool(find_external_event_links(page_html, base_url, limit=1))
        seed = base_url.split("?")[0].rstrip("/")
        for suffix in ([] if _has_explicit_external else COMMON_SUBPAGE_SUFFIXES[:6]):
            anchors.append(seed + suffix)
        # CRITICAL: gate to verify any sub-page is actually about THIS event
        # before extracting pricing. Prevents cross-contamination across
        # events on the same domain (e.g. a Geriatric Oncology module
        # accidentally getting fees from a different /latest-conference-2026/
        # sub-site that happens to contain the words "oncology" and "royal").
        event_name = (row.get("conference_name") or "").lower()
        STOPWORDS = {
            "the","a","an","of","and","or","to","for","in","on","at","with",
            "by","from","as","is","are","be","this","that","these","those",
            "course","event","conference","training","module","webinar",
            "study","day","programme","program","update","session","online",
            "uk","london","england","british","national","royal","royale",
            # Society / topic-wide words — these appear on every page of the
            # domain regardless of which event the page is about
            "oncology","pharmacy","medicine","medical","clinical","health",
            "healthcare","school","hospital","trust","nhs","association",
            "society","college","institute","centre","center","faculty",
            "department","group","network","council","board",
            # Year tokens are too common
            "2024","2025","2026","2027","2028",
        }
        identity_tokens = {
            t for t in re.findall(r"[a-z]{4,}", event_name)
            if t not in STOPWORDS
        }
        if not identity_tokens:
            identity_tokens = {t for t in re.findall(r"[a-z]{3,}", event_name)
                               if t not in STOPWORDS}

        def page_matches_event(sub_text: str, url: str) -> bool:
            """Two-stage match. First check ≥1 distinctive token is present —
            cheap rejection. If at least one matches but it's ambiguous,
            ask the LLM to verify."""
            if not identity_tokens:
                return True
            sub_l = sub_text.lower()
            matched = [t for t in identity_tokens if t in sub_l]
            if not matched:
                trail.notes.append(f"skipped_unrelated_zero_tokens: {url}")
                return False
            if outside_event_path(base_url, url):
                # Another section of the same site: no LLM benefit of the
                # doubt — the text itself must name this event distinctly.
                _m, strong = identity_match_strength(identity_tokens, sub_text)
                if not strong:
                    trail.notes.append(f"skipped_outside_event_path: {url} (matched={matched})")
                    return False
                return True
            # If most identity tokens match, accept without LLM call
            if len(matched) >= max(2, len(identity_tokens) // 2):
                return True
            # Ambiguous: 1 of several tokens matched. Ask the LLM —
            # cheap insurance against cross-event contamination.
            cache_key = (url, frozenset(matched))
            if cache_key in EVENT_MATCH_CACHE:
                return EVENT_MATCH_CACHE[cache_key]
            if budget.llm_checks >= EXPLORE_MAX_LLM_CHECKS or source_time_up():
                trail.notes.append(f"llm_event_match_skipped (cap) {url}: treated as no match")
                return False
            budget.llm_checks += 1
            sample = sub_text[:3000]
            prompt = (
                f"You are checking if a web page is about a specific event.\n\n"
                f"EVENT TITLE: {row.get('conference_name')}\n"
                f"EVENT DATE: {row.get('start_date')}\n\n"
                f"Is the page below DESCRIBING that exact event (not a "
                f"different one that shares a domain)? Reply with one word: "
                f"yes or no.\n\n"
                f"PAGE TEXT:\n{sample}"
            )
            raw = llm_call(prompt) or ""
            verdict = raw.strip().lower()[:3]
            ok = verdict.startswith("yes")
            trail.notes.append(
                f"llm_event_match {url}: matched={matched} verdict={verdict!r} ok={ok}"
            )
            if raw:  # don't cache LLM outages as "no"
                EVENT_MATCH_CACHE[cache_key] = ok
            return ok

        seen: set = set()
        for url in anchors:
            if url in seen or url == base_url:
                continue
            seen.add(url)
            if budget.exhausted():
                trail.notes.append("explore_budget_exhausted: stopped sub-page walk")
                break
            sub_text, sub_html = budget.fetch(url)
            if not sub_text:
                continue
            # Fail-closed page identity (same check as scrape-time discovery)
            _v, _why = _subpage_identity(row, url, sub_html, sub_text, row.get("_shell_titles"))
            if _v != "STRONG":
                trail.notes.append(f"subpage_rejected: {url} ({_why})")
                continue
            trail.subpages_fetched.append(url)
            if url in reg_link_text:
                trail.notes.append(f"subpage_followed: {url} ({reg_link_text[url]})")
            trail.total_text_chars += len(sub_text)
            # Event-identity gate — skip if this sub-page isn't about our event
            if not page_matches_event(sub_text, url):
                continue
            _accumulate(url, sub_text, "strong")
            tiers = _text_pricing_sweep(sub_text)
            if tiers:
                trail.llm_reasoning = f"Found prices on sub-page {url} via text regex sweep."
                trail.notes.append(f"regex_sweep_subpage: {len(tiers)} tiers from {url}")
                return ExploreResult(
                    field="pricing", value=tiers, method=f"subpage_text:{urlparse(url).path}",
                    audit_trail=trail, found=True, evidence_url=url, evidence_identity="strong",
                )
            ttiers = _plain_table_tiers(sub_html, trail)
            if ttiers:
                trail.llm_reasoning = f"Found prices in a fee table on sub-page {url}."
                trail.notes.append(f"table_subpage: {len(ttiers)} tiers from {url}")
                return ExploreResult(
                    field="pricing", value=ttiers, method=f"subpage_table:{urlparse(url).path}",
                    audit_trail=trail, found=True, evidence_url=url, evidence_identity="strong",
                )
            _pdf = _follow_fee_document(sub_html, url, budget, trail, row=row)
            if _pdf:
                ptiers, purl, pmethod = _pdf
                trail.llm_reasoning = f"Found prices in fee document {purl} linked from {url}."
                return ExploreResult(field="pricing", value=ptiers, method=pmethod,
                                     audit_trail=trail, found=True, external_url=purl,
                                     evidence_url=url, evidence_identity="strong")
            # Script-driven fee grid on a registration-named page: render it once.
            if url in reg_link_text:
                rtiers, rhow = _rendered_fee_tiers(url, sub_html, trail)
                if rtiers:
                    trail.llm_reasoning = f"Found prices on rendered sub-page {url} via {rhow}."
                    trail.notes.append(f"rendered_{rhow}_subpage: {len(rtiers)} tiers from {url}")
                    return ExploreResult(
                        field="pricing", value=rtiers,
                        method=f"subpage_rendered_{rhow}:{urlparse(url).path}",
                        audit_trail=trail, found=True, evidence_url=url, evidence_identity="strong",
                    )
            # No text prices — collect fee images
            if sub_html:
                images = find_money_images(sub_html, url, limit=6, trail=trail)
                if images:
                    try:
                        from vision import extract_pricing_from_images
                        import time as _t
                        _t0 = _t.time()
                        vtiers = usable_vision_tiers(extract_pricing_from_images(images, stop_at=_source_deadline), trail)
                        _note_vision_time(_t.time() - _t0)
                        trail.images_ocred += len(images)
                        if vtiers:
                            trail.llm_reasoning = f"Found prices via vision LLM on {len(images)} image(s) at {url}."
                            trail.notes.append(f"vision_subpage: {len(vtiers)} tiers from {url}")
                            return ExploreResult(
                                field="pricing", value=vtiers, method=f"vision_subpage:{urlparse(url).path}",
                                audit_trail=trail, found=True, evidence_url=url, evidence_identity="strong",
                            )
                    except Exception as e:
                        trail.notes.append(f"vision_failed_on_{url}: {e}")

    # 2b. Own-site microsite (source flagged detail_is_multipage): same nav
    # fallback as for external sites, only when the walk above found nothing.
    # Level 2 (X2): sources NOT flagged get the same walk, with a reduced
    # allowance, when the nav itself carries a fee / abstract / venue word.
    _flagged = bool(row.get("_detail_is_multipage"))
    _walk_nav = bool(page_html) and not find_registration_links(page_html, base_url, limit=1) and (
        _flagged or nav_has_discovery_words(page_html, base_url))
    if _walk_nav:
        if not _flagged:
            trail.notes.append(f"nav_walk_unflagged: nav has a fee/abstract/venue word; "
                               f"allowance {NAV_UNFLAGGED_ALLOWANCE} fetches")
            logger.info(f"explorer: nav walk on unflagged source {base_url}")
        nav = _follow_nav_pages(row, page_html, base_url, trail, extras, llm_call,
                                fetch_allowance=None if _flagged else NAV_UNFLAGGED_ALLOWANCE,
                                own_site=True)
        if nav:
            ntiers, nav_url, nav_method = nav
            _nev = external_evidence(row, getattr(nav, "page", None) or nav_url, base_url,
                                 getattr(nav, "html", None), getattr(nav, "text", None))
            if _nev is None:
                trail.notes.append(f"provenance_rejected: {getattr(nav, 'page', None) or nav_url}")
            else:
                trail.llm_reasoning = f"Followed nav page {nav_url} of the event microsite. Found prices via {nav_method}."
                return ExploreResult(
                    field="pricing", value=ntiers,
                    method=(nav_method if nav_method.startswith("pdf:") else f"subpage_{nav_method}:{urlparse(nav_url).path}"),
                    audit_trail=trail, found=True, evidence_url=_nev[0], evidence_identity=_nev[1],
                )

    # Note: We deliberately do NOT run vision LLM on the main event page's
    # images here. Doing so picks up unrelated site-wide promo banners (e.g.
    # an org's flagship-conference reg-fee.jpeg appearing as a "register now"
    # banner on every event detail page). Image-based fees only make sense
    # on DEDICATED event sub-pages (handled by vision_subpage above, where
    # the identity-token gate ensures the sub-page is about THIS event).

    # 3. TIER 3 — External-link follow for aggregator sites
    # If the event page links out to an external "Register" / "More info"
    # page (typical when a society lists 3rd-party events — e.g. BOPA
    # listing a Royal Marsden School module), follow it. Same identity
    # gate applies on the external page text.
    organiser = (row.get("organiser_url") or "").strip()
    has_organiser = bool(organiser) and organiser.split("#")[0].rstrip("/") != (row.get("source_url") or base_url).split("#")[0].rstrip("/")
    if page_html or has_organiser:
        # The same-domain walk above routinely burns the whole fetch budget on
        # guessed sub-pages (survey P12: 40+ of 50 rows never reached their
        # external link). Tier 3 gets its own small allowance, still bounded
        # by the per-source deadline.
        budget = ExploreBudget(max_fetches=EXPLORE_EXTERNAL_FETCHES)
        externals = find_external_event_links(page_html or "", base_url, limit=4)
        if has_organiser and organiser not in [u for u, _ in externals]:
            externals.insert(0, (organiser, "organiser_url"))
        for ext_url, link_text in externals:
            if ext_url in (trail.subpages_fetched):
                continue
            if budget.exhausted():
                break
            sub_text, sub_html = budget.fetch(ext_url)
            if not sub_text:
                trail.notes.append(f"external_fetch_failed: {ext_url}")
                continue
            if _same_site_as_row(row, ext_url, base_url):
                _v, _why = _subpage_identity(row, ext_url, sub_html, sub_text, row.get("_shell_titles"))
                if _v != "STRONG":
                    trail.notes.append(f"subpage_rejected: {ext_url} ({_why})")
                    continue
            # Provenance: an external page is eligible only when it IS the row's organiser_url or
            # booking_url (or a gated same-site page); anything else is discarded outright.
            ext_ev = external_evidence(row, ext_url, base_url, sub_html, sub_text, via_own_page=True)
            if ext_ev is None:
                trail.notes.append(f"provenance_rejected: {ext_url}")
                continue
            trail.subpages_fetched.append(ext_url)
            trail.total_text_chars += len(sub_text)
            trail.notes.append(f"external_followed: {ext_url} (link text: {link_text!r})")
            # The event's own page linked here explicitly, so the link is the
            # identity evidence: a loose token/date match is enough. Fall back
            # to the strict gate only when that fails.
            if not (external_identity_ok(row, sub_text)
                    or (identity_tokens and page_matches_event(sub_text, ext_url))):
                trail.notes.append(f"external_identity_rejected: {ext_url}")
                continue
            external_seen = external_seen or ext_url
            _accumulate(ext_url, sub_text, ext_ev[1])
            # Ticketing hosts (Eventbrite, Exordo, ...) are a SOURCE of fees: read
            # JSON-LD offers / inline ticket data / the sanitised page text.
            _ticketing = bool(TICKETING_HOST_RE.search(urlparse(ext_url).netloc or ""))
            if _ticketing:
                tk_tiers, tk_how = _ticketing_tiers(row, sub_text, sub_html, trail)
                if tk_tiers:
                    logger.info(f"explorer: ticketing host {ext_url} -> {len(tk_tiers)} tiers via {tk_how}")
                    trail.notes.append(f"ticketing_{tk_how}: {len(tk_tiers)} tiers from {ext_url}")
                    trail.llm_reasoning = (f"Followed ticketing link {link_text!r} to {ext_url}. "
                                           f"Found prices via {tk_how}.")
                    return ExploreResult(
                        field="pricing", value=tk_tiers,
                        method=f"ticketing_{tk_how}:{urlparse(ext_url).netloc}",
                        audit_trail=trail, found=True, external_url=ext_url,
                        evidence_url=ext_ev[0], evidence_identity=ext_ev[1],
                    )
                # Nothing usable on the ticket page: its sub-links are marketing pages
                # (eventbrite.co.uk/l/sell-tickets), and its holding fees / deposits are
                # not fees, so no generic text sweep, image pass or two-hop follow.
                trail.notes.append(f"ticketing_no_fee_found: {ext_url}")
                continue
            # External text regex sweep + fee tables + flat "Label - £N" text
            tiers, _how = _external_page_tiers(sub_text, sub_html, trail)
            if tiers:
                trail.llm_reasoning = (
                    f"Followed external link {link_text!r} to {ext_url} "
                    f"(aggregator-style listing). Found prices via {_how} extraction."
                )
                trail.notes.append(f"external_{_how}: {len(tiers)} tiers from {ext_url}")
                return ExploreResult(
                    field="pricing", value=tiers,
                    method=f"external_{'text' if _how == 'text' else _how}:{urlparse(ext_url).netloc}",
                    audit_trail=trail, found=True, external_url=ext_url,
                    evidence_url=ext_ev[0], evidence_identity=ext_ev[1],
                )
            # External page might also have fee images
            if sub_html:
                images = find_money_images(sub_html, ext_url, limit=4, trail=trail)
                if images:
                    try:
                        from vision import extract_pricing_from_images
                        import time as _t
                        _t0 = _t.time()
                        vtiers = usable_vision_tiers(extract_pricing_from_images(images, stop_at=_source_deadline), trail)
                        _note_vision_time(_t.time() - _t0)
                        trail.images_ocred += len(images)
                        if vtiers:
                            trail.llm_reasoning = (
                                f"Followed external link {link_text!r} to {ext_url}. "
                                f"Found prices via vision LLM on {len(images)} image(s)."
                            )
                            trail.notes.append(
                                f"external_vision: {len(vtiers)} tiers from {ext_url}"
                            )
                            return ExploreResult(
                                field="pricing", value=vtiers,
                                method=f"external_vision:{urlparse(ext_url).netloc}",
                                audit_trail=trail, found=True, external_url=ext_url,
                                evidence_url=ext_ev[0], evidence_identity=ext_ev[1],
                            )
                    except Exception as e:
                        trail.notes.append(f"external_vision_failed: {e}")
            _pdf = _follow_fee_document(sub_html, ext_url, budget, trail, row=row)
            if _pdf:
                ptiers, purl, pmethod = _pdf
                trail.llm_reasoning = f"Followed external link to {ext_url}; fees in linked document {purl}."
                return ExploreResult(field="pricing", value=ptiers, method=pmethod,
                                     audit_trail=trail, found=True, external_url=ext_url,
                                     evidence_url=ext_ev[0], evidence_identity=ext_ev[1])
            # Two-hop: the external congress site keeps fees on its own
            # "Registration" sub-page. Same-host, max 2, shared fetch caps.
            if sub_html:
                hop = _follow_registration_subpages(sub_html, ext_url, budget, trail, limit=2, row=row)
                hop_ev = external_evidence(row, getattr(hop, "page", None) or hop[1], base_url,
                                           getattr(hop, "html", None), getattr(hop, "text", None)) if hop else None
                if hop and hop_ev is None:
                    trail.notes.append(f"provenance_rejected: {getattr(hop, 'page', None) or hop[1]}")
                if hop and hop_ev:
                    htiers, hop_url, hop_method = hop
                    trail.llm_reasoning = (
                        f"Followed external link {link_text!r} to {ext_url}, then its "
                        f"registration sub-page {hop_url}. Found prices via {hop_method}.")
                    return ExploreResult(
                        field="pricing", value=htiers,
                        method=(hop_method if hop_method.startswith("pdf:")
                                else f"external_subpage_{hop_method}:{urlparse(hop_url).netloc}"),
                        audit_trail=trail, found=True, external_url=ext_url,
                        evidence_url=hop_ev[0], evidence_identity=hop_ev[1],
                    )
            # No registration-named link anywhere: fees often sit under a nav
            # page such as "General Info" (Wix congress microsites).
            if sub_html:
                # own_site=True: the gate inside checks per URL, so a same-host organiser page
                # cannot lead the nav walk to another event's fees (verifier 2026-10-30)
                nav = _follow_nav_pages(row, sub_html, ext_url, trail, extras, llm_call, own_site=True)
                nav_ev = external_evidence(row, getattr(nav, "page", None) or nav[1], base_url,
                                           getattr(nav, "html", None), getattr(nav, "text", None)) if nav else None
                if nav and nav_ev is None:
                    trail.notes.append(f"provenance_rejected: {getattr(nav, 'page', None) or nav[1]}")
                if nav and nav_ev:
                    ntiers, nav_url, nav_method = nav
                    trail.llm_reasoning = (
                        f"Followed external link {link_text!r} to {ext_url}, then nav page "
                        f"{nav_url}. Found prices via {nav_method}.")
                    return ExploreResult(
                        field="pricing", value=ntiers,
                        method=(nav_method if nav_method.startswith("pdf:") else f"external_{nav_method}:{urlparse(nav_url).netloc}"),
                        audit_trail=trail, found=True, external_url=ext_url,
                        evidence_url=nav_ev[0], evidence_identity=nav_ev[1],
                    )

    # 4. LLM with full context: ask if anywhere we've collected mentions money
    title = row.get("conference_name") or ""
    context = accumulated_text
    if not context:
        trail.llm_reasoning = "No page text available."
        return ExploreResult(
            field="pricing", value=None, method="not_found",
            audit_trail=trail, found=False, external_url=external_seen,
        )
    prompt = f"""You are looking for REGISTRATION FEES for a medical event.

EVENT: {title}

I have searched the main event page (with all tabs expanded) and {len(trail.subpages_fetched)} sub-page(s). The accumulated text follows.

If there is ANY registration-fee information (member rates, non-member rates, day passes, etc), extract it as JSON:
{{"tiers": [{{"tier_label": "...", "price": <number>, "currency": "<ISO 4217 code the page states, or null>", "is_early_bird": false, "early_bird_deadline": null}}, ...], "reasoning": "where you found it"}}

Currency: use the code the page states ({money.prompt_symbol_table()}). If the page does not state a currency, use null; never assume GBP.

If you genuinely see NO fee information anywhere, respond with:
{{"tiers": [], "reasoning": "what you DID see — be specific about what sections were present (e.g. 'page has Overview, Programme, Speakers tabs but no Fees section')"}}

Do not invent prices. If a price is approximate or ranged, capture both bounds.

PAGE TEXT:
{context}
"""
    raw = llm_call(prompt)
    if not raw:
        trail.llm_reasoning = "LLM call failed (rate limit or 5xx)."
        return ExploreResult(
            field="pricing", value=None, method="not_found",
            audit_trail=trail, found=False, external_url=external_seen,
        )
    try:
        # Strip code fences
        s = raw.strip()
        if s.startswith("```"):
            parts = s.split("```")
            if len(parts) >= 3:
                s = parts[1]
                if s.startswith("json"):
                    s = s[4:]
                s = s.strip()
        m = re.search(r"\{.*\}", s, re.DOTALL)
        if m:
            s = m.group(0)
        parsed = json.loads(s)
    except Exception as e:
        trail.llm_reasoning = f"LLM JSON parse failed: {e}"
        return ExploreResult(
            field="pricing", value=None, method="not_found",
            audit_trail=trail, found=False, external_url=external_seen,
        )
    trail.llm_reasoning = parsed.get("reasoning", "")[:300]
    parsed_tiers = parsed.get("tiers", [])
    if not parsed_tiers:
        return ExploreResult(
            field="pricing", value=None, method="not_found",
            audit_trail=trail, found=False, external_url=external_seen,
        )
    out_tiers = _llm_tiers_to_schema(parsed_tiers)
    if not out_tiers:
        return ExploreResult(
            field="pricing", value=None, method="not_found",
            audit_trail=trail, found=False, external_url=external_seen,
        )
    # The tiers came out of text accumulated from several pages: carry the evidence of the
    # provenance-eligible page whose text actually holds their prices; none -> discard.
    _lev = _locate_evidence(out_tiers, evidence_sources)
    if _lev is None:
        trail.notes.append("provenance_rejected: llm_full_context tiers not locatable on any eligible page")
        return ExploreResult(
            field="pricing", value=None, method="not_found",
            audit_trail=trail, found=False, external_url=external_seen,
        )
    return ExploreResult(
        field="pricing", value=out_tiers, method="llm_full_context",
        audit_trail=trail, found=True, evidence_url=_lev[0], evidence_identity=_lev[1],
    )


_ABSTRACT_PAGE_RE = re.compile(
    r"abstract|call\s+for\s+(?:papers?|posters?|cases?|submissions?|abstracts?)|"
    r"(?:paper|poster|case|abstract)\s+submissions?|submit\s+(?:a\s+|your\s+)?(?:paper|poster|case)", re.I)
_ABSTRACT_LINK_RE = re.compile(
    r"abstracts?|call\s+for\s+(?:papers?|posters?|cases?|submissions?|abstracts?)|"
    r"(?:paper|poster|case)\s+submissions?|submissions?|posters?|submit\s+(?:a\s+|your\s+)?(?:paper|poster|case)",
    re.I)
_ABSTRACT_LINK_NEG_RE = re.compile(r"newsletter|subscribe|log\s?in|sign\s?in|privacy|cookie|sponsor|exhibit", re.I)


def find_abstract_links(html: str, base_url: str, limit: int = 4) -> list:
    """Same-host anchors (nav / menus included) whose TEXT or path says
    abstracts / call for papers, posters, cases / submissions. Query strings
    kept, fragments dropped. [(absolute_url, text)]."""
    host = urlparse(base_url).netloc.lower().removeprefix("www.")
    self_url = base_url.split("#")[0].rstrip("/")
    out: list = []
    seen: set = set()
    for url, text, _nav in static_nav_links(html or "", base_url):
        pu = urlparse(url)
        if pu.scheme not in ("http", "https") or pu.netloc.lower().removeprefix("www.") != host:
            continue
        clean = url.split("#")[0]
        if clean.rstrip("/") == self_url or clean in seen:
            continue
        path = pu.path.replace("-", " ").replace("_", " ")
        if _ABSTRACT_LINK_NEG_RE.search(text) or _ABSTRACT_LINK_NEG_RE.search(path):
            continue
        if not (_ABSTRACT_LINK_RE.search(text[:80]) or _ABSTRACT_LINK_RE.search(path)):
            continue
        seen.add(clean)
        out.append((clean, text[:60]))
        if len(out) >= limit:
            break
    return out


def explore_for_abstract_status(
    *,
    row: dict,
    page_text: str,
    page_html: Optional[str],
    base_url: str,
    llm_call: Callable[[str], Optional[str]],
) -> ExploreResult:
    """Abstract-specific exploration. Same pattern: heuristics first, then
    sub-page walk, then LLM with full context."""
    trail = AuditTrail()
    trail.total_text_chars = len(page_text or "")
    budget = ExploreBudget()
    from .fixers.abstract import fix_abstract_status

    # 1. Standard fixer on the main page
    val, method = fix_abstract_status(row, page_text or "", llm_call)
    if val and method != "no_abstract_mention":
        trail.llm_reasoning = f"Main-page abstract fixer succeeded via {method}."
        trail.notes.append(f"main_fixer: {method}")
        return ExploreResult(
            field="abstract_status", value=val, method=f"main:{method}",
            audit_trail=trail, found=True,
            evidence_url=base_url, evidence_identity="own_page",
        )
    if val:
        # The MAIN page not naming abstracts is not proof: keep looking (sub-pages,
        # nav links, the organiser site) and only fall back to "closed" at the end.
        trail.notes.append("main_fixer: no_abstract_mention (not final; exploring sub-pages)")

    # 2. Walk same-domain sub-pages
    parsed = urlparse(base_url)
    host = parsed.netloc.lower()
    abstract_links: list = []          # discovered abstract / call-for links (nav included)
    reached: set = set()               # of those, the ones actually read
    reached_with_word: list = []       # reached pages that talk about abstracts but gave no status
    if page_html and not any(d in host for d in SKIP_SUBPAGE_GUESS_DOMAINS):
        abstract_links = find_abstract_links(page_html, base_url)
        anchors = [u for u, _ in abstract_links] + find_same_domain_anchors(page_html, base_url, limit=15)
        for u, t in abstract_links:
            trail.notes.append(f"abstract_link_found: {u} ({t})")
        seed = base_url.split("?")[0].rstrip("/")
        for suffix in ("/abstracts", "/pages/abstracts", "/call-for-abstracts",
                       "/pages/Late-Abstracts", "/abstract-submission",
                       "/abstract-info"):
            anchors.append(seed + suffix)
        seen: set = set()
        for url in anchors:
            if url in seen or url == base_url:
                continue
            seen.add(url)
            if budget.exhausted():
                trail.notes.append("explore_budget_exhausted: stopped sub-page walk")
                break
            is_doc = urlparse(url).path.lower().endswith(".pdf")
            sub_html = None
            if is_doc:
                if budget.exhausted():
                    trail.notes.append("explore_budget_exhausted: stopped sub-page walk")
                    break
                budget.fetches += 1
                sub_text = _fetch_document_text(url, trail)
            else:
                sub_text, sub_html = budget.fetch(url)
            if not sub_text:
                continue
            if not is_doc:
                # Fail-closed page identity, exactly as pricing: STRONG or nothing is used
                _v, _why = _subpage_identity(row, url, sub_html, sub_text, row.get("_shell_titles"))
                if _v != "STRONG":
                    trail.notes.append(f"subpage_rejected: {url} ({_why})")
                    continue
            logger.info(f"explorer: abstract page read {url}")
            trail.subpages_fetched.append(url)
            trail.total_text_chars += len(sub_text)
            reached.add(url)
            # "Call for papers / posters / cases / submissions" pages count even
            # without the literal word "abstract".
            if not _ABSTRACT_PAGE_RE.search(sub_text):
                continue
            val, method = fix_abstract_status(row, sub_text, llm_call)
            if not val:
                reached_with_word.append(url)
            if val:
                trail.llm_reasoning = f"Sub-page abstract fixer succeeded at {url} via {method}."
                trail.notes.append(f"subpage_fixer: {url} → {method}")
                # a document inherits the page it was linked from (the event's own page)
                return ExploreResult(
                    field="abstract_status", value=val,
                    method=f"subpage:{urlparse(url).path}", audit_trail=trail, found=True,
                    evidence_url=(base_url if is_doc else url),
                    evidence_identity=("own_page" if is_doc else "strong"),
                )

    # 2b. One external-organiser hop (EANM stub -> the congress's own site).
    external_unreached = False
    organiser = (row.get("organiser_url") or "").strip()
    src = (row.get("source_url") or base_url or "").split("#")[0].rstrip("/")
    if (organiser.startswith("http") and organiser.split("#")[0].rstrip("/") != src
            and not is_junk_external(organiser)):
        ebudget = ExploreBudget(max_fetches=3)
        o_text, o_html = ebudget.fetch(organiser)
        if not o_text:
            external_unreached = True
            trail.notes.append(f"abstract_external_fetch_failed: {organiser}")
        elif not external_identity_ok(row, o_text):
            trail.notes.append(f"abstract_external_identity_rejected: {organiser}")
        else:
            trail.subpages_fetched.append(organiser)
            trail.total_text_chars += len(o_text)
            logger.info(f"explorer: abstract external organiser page followed {organiser}")
            trail.notes.append(f"abstract_external_followed: {organiser}")
            o_pages = [(organiser, o_text, o_html)]
            o_links = find_abstract_links(o_html or "", organiser, limit=2)
            for u, t in o_links:
                pt, _ph = ebudget.fetch(u)
                if pt:
                    trail.subpages_fetched.append(u)
                    trail.notes.append(f"abstract_external_page_followed: {u} ({t})")
                    o_pages.append((u, pt, _ph))
                else:
                    external_unreached = True
            for u, pt, ph in o_pages:
                if not _ABSTRACT_PAGE_RE.search(pt):
                    continue
                val2, method2 = fix_abstract_status(row, pt, llm_call)
                if val2:
                    # eligible only when this page IS the row's organiser_url / booking_url
                    _aev = external_evidence(row, u, base_url, ph, pt, gated=False)
                    if _aev is None:
                        trail.notes.append(f"provenance_rejected: {u}")
                        reached_with_word.append(u)
                        continue
                    trail.llm_reasoning = f"Organiser-site abstract fixer succeeded at {u} via {method2}."
                    return ExploreResult(field="abstract_status", value=val2,
                                         method=f"external:{urlparse(u).netloc}:{method2}",
                                         audit_trail=trail, found=True, external_url=u,
                                         evidence_url=_aev[0], evidence_identity=_aev[1])
                reached_with_word.append(u)

    # 3. LLM with full context for explicit-closed wording
    title = row.get("conference_name") or ""
    context = (page_text or "")[:8000]
    if not _ABSTRACT_PAGE_RE.search(context):
        # The MAIN page not naming abstracts proves nothing while a discovered
        # abstract / call-for link (or PDF) was not read: report "unknown".
        unreached = [u for u, _ in abstract_links if u not in reached]
        unreached = unreached or ([organiser] if external_unreached else [])
        if not page_html or unreached or reached_with_word:
            why = ("no page HTML to look for links" if not page_html else
                   f"{len(unreached)} abstract link(s) not reached" if unreached else
                   "abstract page(s) read but status unparsed")
            trail.llm_reasoning = f"Main page has no abstract wording but {why}: status unknown."
            trail.notes.append(f"abstract_unknown: {why}")
            logger.info(f"explorer: abstract status unknown for row {row.get('id')}: {why}")
            return ExploreResult(
                field="abstract_status", value=None,
                method="unknown_unreached" if (unreached or not page_html) else "unknown_unparsed",
                audit_trail=trail, found=False,
            )
        trail.llm_reasoning = "No 'abstract' mention in fetched text — likely no abstract programme."
        # Every discovered abstract / call-for link was read; set closed
        return ExploreResult(
            field="abstract_status", value={"abstract_open": False},
            method="no_abstract_anywhere", audit_trail=trail, found=True,
            evidence_url=base_url, evidence_identity="own_page",
        )

    prompt = f"""You are looking for abstract-submission status for a medical conference.

EVENT: {title}

Read the page text. Determine:
- Is there an abstract submission programme at all?
- If yes: are submissions OPEN or CLOSED right now?
- If OPEN: what is the deadline date? (Format YYYY-MM-DD)

Reply ONLY with JSON:
{{"status": "open" | "closed" | "no_programme", "deadline": "YYYY-MM-DD" | null, "reasoning": "where you found it"}}

PAGE TEXT:
{context}
"""
    raw = llm_call(prompt)
    if not raw:
        trail.llm_reasoning = "LLM call failed."
        return ExploreResult(
            field="abstract_status", value=None, method="not_found",
            audit_trail=trail, found=False,
        )
    try:
        s = raw.strip()
        if s.startswith("```"):
            parts = s.split("```")
            if len(parts) >= 3:
                s = parts[1].lstrip("json").strip()
        m = re.search(r"\{.*\}", s, re.DOTALL)
        if m:
            s = m.group(0)
        parsed = json.loads(s)
    except Exception as e:
        trail.llm_reasoning = f"LLM parse failed: {e}"
        return ExploreResult(
            field="abstract_status", value=None, method="not_found",
            audit_trail=trail, found=False,
        )
    trail.llm_reasoning = parsed.get("reasoning", "")[:300]
    status = parsed.get("status", "")
    deadline = parsed.get("deadline")
    if status == "no_programme":
        return ExploreResult(
            field="abstract_status", value={"abstract_open": False},
            method="llm_no_programme", audit_trail=trail, found=True,
            evidence_url=base_url, evidence_identity="own_page",
        )
    if status == "closed":
        result = {"abstract_open": False}
        if deadline and re.match(r"^\d{4}-\d{2}-\d{2}$", deadline):
            result["abstract_deadline"] = deadline
        return ExploreResult(
            field="abstract_status", value=result,
            method="llm_closed", audit_trail=trail, found=True,
            evidence_url=base_url, evidence_identity="own_page",
        )
    if status == "open":
        result = {"abstract_open": True}
        if deadline and re.match(r"^\d{4}-\d{2}-\d{2}$", deadline):
            from datetime import date
            if deadline < date.today().isoformat():
                result["abstract_open"] = False
            result["abstract_deadline"] = deadline
        else:
            result["abstract_deadline_note"] = "see event page for details"
        return ExploreResult(
            field="abstract_status", value=result,
            method="llm_open", audit_trail=trail, found=True,
            evidence_url=base_url, evidence_identity="own_page",
        )
    return ExploreResult(
        field="abstract_status", value=None, method="not_found",
        audit_trail=trail, found=False,
    )


# --- Venue explorer ----------------------------------------------------------
_VENUE_LINK_RE = re.compile(
    r"\b(?:venue|location|travel|getting\s+(?:there|here|to)|how\s+to\s+(?:find\s+us|get\s+(?:there|here)|reach)|"
    r"find\s+us|directions?|accommodation|hotels?|maps?)\b", re.I)
_VENUE_LINK_NEG_RE = re.compile(
    r"newsletter|subscribe|log\s?in|sign\s?in|privacy|cookie|site\s*map|sitemap|sponsor|exhibit", re.I)
VENUE_MAX_PAGES = 3

_COUNTRY_RE = re.compile(
    r"(?:UK|U\.K\.|United Kingdom|England|Scotland|Wales|Northern Ireland|Ireland|USA|U\.S\.A\.|US|United States|"
    r"Germany|France|Spain|Italy|Netherlands|Belgium|Switzerland|Austria|Portugal|Sweden|Norway|Denmark|Finland|"
    r"Canada|Australia|Singapore|Hong Kong|Japan|China|India|Brazil|Greece|Poland|Czech Republic)", re.I)
_VENUE_NAME_WORD_RE = re.compile(
    r"(?i)\b(?:cent(?:re|er)|hall|hotel|convention|congress|arena|auditorium|university|college|campus|palais|messe|"
    r"resort|theatre|theater|institute|academy|stadium|pavilion|expo|exhibition|hospital|suite|lab|house|museum|"
    r"school|clinic|building|forum|park)\b")
_UK_POSTCODE_TAIL_RE = re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]?\s?\d[A-Z]{2}\b")
_STATE_ZIP_RE = re.compile(r"^[A-Z]{2}(?:\s+\d{5}(?:-\d{4})?)?$")


def find_venue_links(html: str, base_url: str, limit: int = VENUE_MAX_PAGES) -> list:
    """Same-site links whose anchor text or URL says venue / location / travel /
    getting there / how to find us / directions / accommodation / hotel / map.
    Links inside the event's own path come first. [(absolute_url, text)]."""
    host = urlparse(base_url).netloc.lower().removeprefix("www.")
    self_url = base_url.split("#")[0].rstrip("/")
    found: list = []
    seen: set = set()
    for url, text, _nav in static_nav_links(html or "", base_url):
        pu = urlparse(url)
        if pu.scheme not in ("http", "https") or pu.netloc.lower().removeprefix("www.") != host:
            continue
        clean = url.split("#")[0]
        if clean.rstrip("/") == self_url or clean in seen:
            continue
        path = pu.path.replace("-", " ").replace("_", " ")
        if _VENUE_LINK_NEG_RE.search(text) or _VENUE_LINK_NEG_RE.search(path):
            continue
        if not (_VENUE_LINK_RE.search(text[:80]) or _VENUE_LINK_RE.search(path)):
            continue
        seen.add(clean)
        found.append((outside_event_path(base_url, clean), len(found), clean, text[:60]))
    found.sort(key=lambda x: (x[0], x[1]))
    return [(u, t) for _o, _i, u, t in found[:limit]]


def _city_from_parts(parts: list) -> Optional[str]:
    """City from a comma-separated place string ("Venue, Street, City POSTCODE").
    A lone part is the venue, never a city."""
    ps = [p.strip() for p in parts if p and p.strip()]
    if len(ps) < 2:
        return None
    popped_region = False
    while len(ps) > 1 and _COUNTRY_RE.fullmatch(ps[-1]):
        ps.pop()
    if len(ps) > 1 and _STATE_ZIP_RE.match(ps[-1]):
        ps.pop()
        popped_region = True
    if len(ps) < 2 and not popped_region:
        return None
    last = _UK_POSTCODE_TAIL_RE.sub("", ps[-1])
    last = re.sub(r"^\d{4,6}\s+", "", last).strip(" ,")
    if not last or len(last) > 40 or re.search(r"\d", last) or not last[0].isalpha():
        return None
    return last


def _clean_place_name(name: str) -> Optional[str]:
    from extractors.tribe_events import sane_venue
    n = re.sub(r"\s+", " ", (name or "")).strip(" ,;")
    if not n or len(n) < 3 or re.match(r"^\d", n) or re.fullmatch(r"-?[\d.,\s]+", n):
        return None
    if re.search(r"\b(?:online|virtual|zoom|webinar|tba|tbc|tbd)\b", n, re.I):
        return None
    return sane_venue(n)


def _place_from_text(q: str, method: str) -> Optional[dict]:
    parts = [x for x in re.split(r"\s*,\s*", q) if x]
    venue = _clean_place_name(parts[0]) if parts else None
    city = _city_from_parts(parts)
    if not venue and not city:
        return None
    return {"venue_name": venue, "city": city, "method": method}


_MAPS_URL_RE = re.compile(r"""["'(]((?:https?:)?//(?:[a-z0-9-]+\.)?(?:google\.[a-z.]+/maps|maps\.google\.[a-z.]+)[^"')\s<>]*)""", re.I)


def _maps_places(h: str):
    from urllib.parse import parse_qs, unquote_plus
    for m in _MAPS_URL_RE.finditer(h or ""):
        url = _html.unescape(m.group(1))
        pu = urlparse(url if url.startswith("http") else "https:" + url)
        qs = parse_qs(pu.query)
        q = (qs.get("q") or qs.get("query") or qs.get("daddr") or [""])[0]
        if not q:
            pm = re.search(r"/maps/place/([^/@?]+)", pu.path)
            q = unquote_plus(pm.group(1)) if pm else ""
        q = q.strip()
        if q:
            yield q


def extract_place_from_html(html: str, base_url: str = "", text: Optional[str] = None) -> Optional[dict]:
    """Venue / city evidence on ONE page (no network): JSON-LD `location`,
    Google-Maps embeds (q= / place/ path), "Venue:/Location:" lines, address
    blocks (extractors.location_evidence). Site chrome (nav/header/footer/
    aside) is excluded, so an organiser's head-office footer never counts.
    Returns {"venue_name","city","method"} or None."""
    if not html:
        return None
    from extractors import location_evidence as le
    # 1. JSON-LD (structured)
    for m in le._LD_RE.finditer(html):
        try:
            data = json.loads(m.group(1).strip())
        except Exception:
            continue
        for loc in le._ld_places(data):
            if not isinstance(loc, dict) or "VirtualLocation" in str(loc.get("@type")):
                continue
            addr = loc.get("address")
            city = addr.get("addressLocality") if isinstance(addr, dict) else None
            name = _clean_place_name(str(loc.get("name") or ""))
            if isinstance(city, str) and (not city.strip() or re.search(r"\d", city)):
                city = None
            if name or city:
                return {"venue_name": name, "city": (city or "").strip() or None, "method": "jsonld_location"}
    body = _CHROME_BLOCK_RE.sub(" ", html)          # nav/header/footer/aside/script/style out
    # 2. Google Maps embeds / links
    for q in _maps_places(body):
        pl = _place_from_text(q, "maps_embed")
        if pl:
            return pl
    # 3. "Venue:" / "Location:" lines
    from .fixers.venue import _heuristic_venue
    lined = re.sub(r"<(?:br|/p|/div|/li|/tr|/h[1-6])\b[^>]*>", "\n", body, flags=re.I)
    plain = _html.unescape(re.sub(r"<[^>]+>", " ", lined))
    plain = "\n".join(re.sub(r"[ \t\r\xa0]+", " ", l).strip() for l in plain.split("\n"))
    cand = _heuristic_venue(plain)
    if cand:
        parts = re.split(r"\s*,\s*", cand.strip())
        # "Berlin, Germany" / "Madrid, Spain": a bare city (+ country), not a venue
        if (len(parts) == 2 and _COUNTRY_RE.fullmatch(parts[1].strip())
                and not _VENUE_NAME_WORD_RE.search(parts[0]) and not re.search(r"\d", parts[0])):
            return {"venue_name": None, "city": parts[0].strip(), "method": "location_city_line"}
        venue = _clean_place_name(cand)
        if venue:
            return {"venue_name": venue, "city": _city_from_parts(parts), "method": "venue_line"}
    # 4. address blocks / venue-keyword lines / "<Venue>, <City>" under the H1
    ev = le.find_location_evidence(body, plain)
    if ev:
        kind, _, val = ev.partition(": ")
        val = val.strip()
        if kind == "address block":
            parts = re.split(r"\s*,\s*", val)
            venue = _clean_place_name(parts[0]) if len(parts) >= 3 and not re.search(r"\d", parts[0]) else None
            city = _city_from_parts(parts)
            if venue or city:
                return {"venue_name": venue, "city": city, "method": "address_block"}
        elif kind == "venue line":
            venue = _clean_place_name(val)
            if venue:
                return {"venue_name": venue, "city": None, "method": "venue_keyword_line"}
        elif kind == "line under h1":
            pl = _place_from_text(val, "under_h1")
            if pl and pl["venue_name"]:
                return pl
    return None


def _strong_event_identity(row: dict, text: str) -> bool:
    """Strict gate for a same-site page OUTSIDE the event's own path: at least
    two distinctive title tokens, one of them 7+ letters (a society name alone,
    as on a head-office "How to find us" page, is not enough)."""
    weak = {"the", "and", "for", "with", "from", "event", "course", "conference", "training", "annual",
            "meeting", "online", "live", "webinar", "series", "international"}
    toks = {t for t in re.findall(r"[a-z]{4,}", (row.get("conference_name") or "").lower()) if t not in weak}
    return identity_match_strength(toks, text)[1] if toks else False


def explore_for_venue(row: dict, html: Optional[str], base_url: str, trail: "AuditTrail",
                      budget: Optional["ExploreBudget"] = None) -> Optional[dict]:
    """Find the venue / city for `row` when the main page's quick fixers failed.
    Reads the main page (JSON-LD, Maps embeds, labelled lines, address blocks),
    then follows up to VENUE_MAX_PAGES same-site venue / travel / location /
    accommodation links (identity-gated when they sit outside the event's own
    path, so a "How to find us" head-office page is never used), then ONE
    external-organiser hop when the row has `organiser_url`.
    Returns {"venue_name","city","method","url"} or None."""
    budget = budget or ExploreBudget()

    def hit(pl: dict, url: str, identity: str) -> dict:
        logger.info(f"explorer: venue found via {pl['method']} at {url}: "
                    f"{pl.get('venue_name')!r} / {pl.get('city')!r}")
        trail.notes.append(f"venue_found: {pl['method']} at {url}")
        return {**pl, "url": url, "identity": identity}

    pl = extract_place_from_html(html or "", base_url)
    if pl:
        return hit(pl, base_url, "own_page")

    pages = 0
    for url, text in find_venue_links(html or "", base_url, limit=VENUE_MAX_PAGES):
        if pages >= VENUE_MAX_PAGES or budget.exhausted():
            trail.notes.append("explore_budget_exhausted: stopped venue-page walk")
            break
        sub_text, sub_html = budget.fetch(url)
        pages += 1
        if not sub_text:
            continue
        trail.subpages_fetched.append(url)
        trail.total_text_chars += len(sub_text)
        # Fail-closed page identity, exactly as pricing: STRONG or the page is not used
        _v, _why = _subpage_identity(row, url, sub_html, sub_text, row.get("_shell_titles"))
        if _v != "STRONG":
            trail.notes.append(f"subpage_rejected: {url} ({_why})")
            continue
        logger.info(f"explorer: venue page followed {url} ({text})")
        trail.notes.append(f"venue_page_followed: {url} ({text})")
        pl = extract_place_from_html(sub_html or "", url)
        if pl:
            return hit(pl, url, "strong")

    organiser = (row.get("organiser_url") or "").strip()
    src = (row.get("source_url") or base_url or "").split("#")[0].rstrip("/")
    if (organiser.startswith("http") and organiser.split("#")[0].rstrip("/") != src
            and not is_junk_external(organiser) and not budget.exhausted()):
        o_text, o_html = budget.fetch(organiser)
        if o_text:
            trail.subpages_fetched.append(organiser)
            trail.total_text_chars += len(o_text)
            if not external_identity_ok(row, o_text):
                trail.notes.append(f"venue_external_identity_rejected: {organiser}")
            else:
                logger.info(f"explorer: venue external organiser page followed {organiser}")
                trail.notes.append(f"venue_external_followed: {organiser}")
                pl = extract_place_from_html(o_html or "", organiser)
                if pl:
                    # the organiser page IS the row's organiser_url -> eligible
                    _oev = external_evidence(row, organiser, base_url, o_html, o_text, gated=False)
                    if _oev:
                        return hit(pl, _oev[0], _oev[1])
                    trail.notes.append(f"provenance_rejected: {organiser}")
                for url, text in find_venue_links(o_html or "", organiser, limit=1):
                    if budget.exhausted():
                        break
                    v_text, v_html = budget.fetch(url)
                    if not v_text:
                        continue
                    trail.subpages_fetched.append(url)
                    trail.notes.append(f"venue_external_page_followed: {url} ({text})")
                    pl = extract_place_from_html(v_html or "", url)
                    if pl:
                        _vev = external_evidence(row, url, base_url, v_html, v_text, gated=False)
                        if _vev is None:
                            trail.notes.append(f"provenance_rejected: {url}")
                            continue
                        return hit(pl, _vev[0], _vev[1])
    return None


def _venue_field_explorer(field_name: str):
    """Runner-facing wrapper: EXPLORERS[field] is called with row / page_text /
    page_html / base_url / llm_call and returns an ExploreResult."""
    def run(*, row: dict, page_text: str, page_html: Optional[str], base_url: str,
            llm_call: Callable[[str], Optional[str]]) -> ExploreResult:
        trail = AuditTrail()
        trail.total_text_chars = len(page_text or "")
        got = explore_for_venue(row, page_html, base_url, trail)
        value = (got or {}).get(field_name)
        if not value:
            trail.llm_reasoning = f"No {field_name} on the main page, venue/travel pages or organiser site."
            return ExploreResult(field=field_name, value=None, method="not_found",
                                 audit_trail=trail, found=False)
        trail.llm_reasoning = f"{field_name} from {got['method']} at {got['url']}."
        return ExploreResult(field=field_name, value=value, method=f"venue_{got['method']}",
                             audit_trail=trail, found=True,
                             evidence_url=got.get("url"), evidence_identity=got.get("identity"))
    return run


EXPLORERS = {
    "pricing": explore_for_pricing,
    "abstract_status": explore_for_abstract_status,
    "venue_name": _venue_field_explorer("venue_name"),
    "city": _venue_field_explorer("city"),
}
