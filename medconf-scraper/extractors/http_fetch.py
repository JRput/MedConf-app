# extractors/http_fetch.py
"""Shared HTTP-fetch helper with a Playwright fallback for bot-blocked sources.

Some sources (Resus, BTOG) 403/429/503/202 or serve a bot-challenge page when
fetched via httpx from a datacenter IP (GitHub Actions runners), while
working fine from a home IP or a real browser. fetch_html() tries httpx
first (cheap, no browser needed) and — only when the response looks
blocked — falls back to the extractor's already-launched Playwright browser,
so listings/details still resolve in CI.

Playwright caveat: the fallback ALWAYS opens a brand-new browser context
(and a page in it) and closes both afterwards. It never navigates a page
the caller is still using (e.g. the detail page `extract_detail` is
mid-way through parsing), so it's safe to call from both
list_shells_override() (which owns the browser outright) and
extract_detail() (whose `page` is already parked on the event's detail
URL). A fresh context is used rather than `page.context.new_page()`
because BrowserController's page comes from `Browser.new_page()`, whose
implicit context only supports a single page.
"""

import re
import time
from typing import Any, Optional

import httpx

import safe_fetch

from logger import logger
from browser import looks_like_challenge, has_content_shape

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
DEFAULT_HEADERS = {
    "User-Agent": DEFAULT_USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-GB,en;q=0.9",
}

# Treat these as "the site refused us", not "the page really is empty".
_BLOCKED_STATUSES = {403, 429, 503, 202}

# A real listing/detail page is never this short; a 200 this small is
# almost always an interstitial or an error page dressed as 200.
_MIN_PLAUSIBLE_BODY_LEN = 500


# Registry of fetch problems seen by fetch_html in this process, so
# scrape_source can tell "0 cards because blocked/unreachable" from "0 cards,
# extractor broken" even when no BrowserController was passed in.
#   blocked     - the site answered but refused us (403/429/503/challenge)
#   unreachable - no HTTP response at all on any attempt (timeout, DNS, reset), or (OB-T1) a server error:
#                 a 5xx / a redirect to the site's own error page (never a 404 / 410: that page is gone)
last_fetch_problem: dict = {"blocked": 0, "unreachable": 0, "url": {}}

# Per-call scratch: what the browser fallback saw (+ the final URL of the httpx answer, after redirects).
_attempt: dict = {"nav_error": False, "saw_body": False, "final_url": None, "landed_url": None, "server_error": None}


# OB-T1 (owner 2026-12-12, Level 2): a site that answers with a SERVER ERROR is unreachable, not gone. A 5xx status, or a
# redirect that lands on the site's own SERVER-ERROR page, says nothing about whether the event page exists (RCSEng run
# 48995308655: /sitemap.xml and the course pages 302 -> /server-error?aspxerrorpath=<path> answering 500, while the page
# layout was unchanged). Only HTTP 404 / 410 means gone. Error-page URL patterns (only judged on a URL we were REDIRECTED
# to, never on the URL we asked for): a path segment server-error / servererror / server_error / error / errors /
# error-page (optionally .html / .aspx / .php / .htm), a numeric 5xx segment that is the whole path (/500.html) or follows
# an error segment (/errors/503), or the ASP.NET `aspxerrorpath=` query parameter.
# NOT unreachable (Level 2): a redirect to a NOT-FOUND page (a segment page-not-found / pagenotfound / not-found / notfound /
# 404, e.g. RCSEd's dead course URLs 302 -> /errors/page-not-found answering 200, re-read 2026-12-12): that is the site's own
# "this page does not exist" answer - it falls through to the read as before (RCSEd's extractor flags it as its error
# template; elsewhere the degraded-read check refuses it), it is never treated as a server error.
_ERROR_SEGMENT_RX = re.compile(r"^(?:server[-_]?error|error|errors|error[-_]page)(?:\.(?:html?|aspx?|php))?$", re.I)
_SERVER_CODE_SEGMENT_RX = re.compile(r"^5\d\d(?:\.(?:html?|aspx?|php))?$")
_NOT_FOUND_SEGMENT_RX = re.compile(r"^(?:page[-_]?not[-_]?found|not[-_]?found|404)(?:\.(?:html?|aspx?|php))?$", re.I)

# OB-T1: own-page URLs whose read tonight was unreachable in the sense above (scraper.py / llm_agent.py read this per row).
unreachable_answers: list = []


def is_error_page_url(url: Optional[str]) -> bool:
    """True when `url` is a site's SERVER-ERROR page by the patterns above (a not-found page is not; pure - the redirect
    condition is the caller's)."""
    if not url or not isinstance(url, str):
        return False
    try:
        from urllib.parse import urlparse
        p = urlparse(url)
    except ValueError:
        return False
    segs = [s for s in (p.path or "").split("/") if s]
    if any(_NOT_FOUND_SEGMENT_RX.match(s) for s in segs):
        return False
    if "aspxerrorpath=" in (p.query or "").lower():
        return True
    for i, s in enumerate(segs):
        if _ERROR_SEGMENT_RX.match(s):
            return True
        if _SERVER_CODE_SEGMENT_RX.match(s) and (len(segs) == 1 or (i > 0 and _ERROR_SEGMENT_RX.match(segs[i - 1]))):
            return True
    return False


def _norm_url(u: Optional[str]) -> str:
    try:
        from urllib.parse import urlparse
        p = urlparse(u or "")
        return f"{(p.hostname or '').lower().removeprefix('www.')}{(p.path or '').rstrip('/')}?{p.query or ''}"
    except ValueError:
        return str(u or "")


# This server answers a browser with "500" and the whole page, and the plain reader with "200": its 500 says nothing. In a real
# outage the page names no event, and a read without an event changes nothing that is stored.
ANSWERS_500_WITH_THE_PAGE = {"www.diabetes.ca"}


def _host(url: Optional[str]) -> str:
    from urllib.parse import urlparse
    return urlparse(url or "").netloc


def unreachable_answer(status: Optional[int], requested_url: Optional[str], final_url: Optional[str]) -> Optional[str]:
    """OB-T1: why an HTTP answer is 'unreachable' (a server error, not a gone page), or None. HTTP 404 / 410 is never
    unreachable (gone). A 5xx status always is; an error-page URL only when the request was redirected there."""
    if status in (404, 410):
        return None
    if isinstance(status, int) and 500 <= status <= 599 and _host(final_url or requested_url) not in ANSWERS_500_WITH_THE_PAGE:
        return f"HTTP {status}" + (f" at {final_url}" if final_url and final_url != requested_url else "")
    if final_url and _norm_url(final_url) != _norm_url(requested_url) and is_error_page_url(final_url):
        return f"redirected to the site's error page {final_url}"
    return None


def note_unreachable_answer(url: str, reason: str, browser: Any = None) -> None:
    """Register an unreachable answer (5xx / error-page redirect) for `url`: the source-level `unreachable` counter (a
    0-card listing becomes 'unreachable', tolerated) and the per-URL list the detail read checks."""
    _record_problem("unreachable", url, browser)
    if len(unreachable_answers) < 500:
        unreachable_answers.append((url, reason))
    logger.warning(f"http_fetch: {url} unreachable ({reason}); treated as a server error, not as a gone page")


def unreachable_seen(url: Optional[str], since: int = 0) -> Optional[str]:
    """The reason recorded for `url` (same host + path) at index >= `since` of `unreachable_answers`, else None."""
    key = _norm_url(url).split("?")[0]
    for u, why in unreachable_answers[since:]:
        if _norm_url(u).split("?")[0] == key:
            return why
    return None


def _capture(url: str, body: Optional[str]) -> Optional[str]:
    """Fix wave 3 (C2): hand a page this call returns to the evidence capture of a data-contract detail extraction
    (evidence.record_page; a no-op when nothing is capturing). Returns `body` unchanged."""
    if body:
        try:
            import evidence
            evidence.record_page(url, body)
        except Exception:  # noqa: BLE001
            pass
    return body


def reset_blocks() -> None:
    last_fetch_problem["blocked"] = 0
    last_fetch_problem["unreachable"] = 0
    last_fetch_problem["url"] = {}
    del unreachable_answers[:]


def note_unreachable(url: str, exc: BaseException, browser: Any = None) -> bool:
    """For extractors that drive the Playwright page themselves: register a
    navigation timeout / connection failure so a 0-card listing is reported as
    `unreachable` (tolerated) instead of `failed`. CoSRH 2026-10-14: a 30 s
    Page.goto timeout on the runner turned group D red. Returns True if noted."""
    msg = f"{type(exc).__name__}: {exc}"
    if re.search(r"(?i)timeout|net::ERR_|ECONNRESET|ECONNREFUSED|ENOTFOUND|getaddrinfo|Name or service|navigation", msg):
        _record_problem("unreachable", url, browser)
        return True
    return False


def _record_problem(kind: str, url: str, browser: Any) -> None:
    last_fetch_problem[kind] += 1
    last_fetch_problem["url"][kind] = url
    if kind == "blocked" and browser is not None and hasattr(browser, "challenged_count"):
        browser.challenged_count += 1
        browser.last_challenge_url = url


def _finish_failed(url: str, browser: Any, httpx_blocked: bool) -> None:
    """Every attempt failed. Blocked if any HTTP-level refusal or challenge
    page was seen; otherwise (only transport errors) unreachable. OB-T1: a 503 whose body was no challenge and whose
    browser retry saw no challenge either is a server error -> unreachable."""
    if _attempt.get("server_error") and not _attempt["saw_body"]:
        note_unreachable_answer(url, _attempt["server_error"], browser)
        return
    kind = "blocked" if (httpx_blocked or _attempt["saw_body"]) else "unreachable"
    _record_problem(kind, url, browser)


def _landed_unreachable(url: str, result: Optional[str], browser: Any) -> Optional[str]:
    """OB-T1: a browser fallback that landed on the site's error page (a redirect) returns nothing."""
    why = unreachable_answer(None, url, _attempt.get("landed_url")) if result else None
    if why:
        note_unreachable_answer(url, why, browser)
        return None
    return result


def _looks_blocked(status_code: int, body: Optional[str]) -> Optional[str]:
    """Return a reason string if the response looks like a bot block, else None."""
    if status_code in _BLOCKED_STATUSES:
        return f"status {status_code}"
    if status_code == 200:
        if looks_like_challenge(body):
            return "challenge markers in body"
        if len(body or "") < _MIN_PLAUSIBLE_BODY_LEN:
            return f"suspiciously short 200 body ({len(body or '')} chars)"
    return None


def body_text(resp: Any) -> str:
    """The page as text. Old sites send Windows letters without saying so in the reply; read as UTF-8 their "\u00f6" is lost
    ("Sch\ufffdnbrunn"): then the page's own charset, or Windows-1252, is used."""
    if getattr(resp, "charset_encoding", None) or not isinstance(getattr(resp, "content", None), (bytes, bytearray)):
        return resp.text
    raw = bytes(resp.content)
    text = raw.decode("utf-8", errors="replace")
    lost = text.count("\ufffd")
    if not lost or sum(ord(c) > 127 for c in text) > 2 * lost:
        return resp.text                                                 # UTF-8, perhaps with a stray broken letter
    named = re.search(rb"""(?i)<meta[^>]+charset=["']?([\w-]+)""", raw[:4096])
    code = named[1].decode("ascii").lower() if named else "cp1252"
    if code in ("utf-8", "utf8"):
        return resp.text
    try:
        return raw.decode("cp1252" if code in ("iso-8859-1", "latin1") else code, errors="replace")
    except LookupError:
        return raw.decode("cp1252", errors="replace")


def _fetch_httpx(url: str, headers: dict, timeout: float):
    """Returns (status_code, body) or (None, None) on a transport-level failure."""
    try:
        _Client = safe_fetch.SafeClient if safe_fetch.enabled() else httpx.Client
        with _Client(timeout=timeout, follow_redirects=True, headers=headers) as c:
            resp = c.get(url)
            try:
                _attempt["final_url"] = str(resp.url)
            except Exception:  # noqa: BLE001
                _attempt["final_url"] = None
            return resp.status_code, body_text(resp)
    except Exception as e:
        logger.warning(f"http_fetch: httpx GET {url} failed: {e!r}")
        return None, None


def final_url(url: str, *, timeout: float = 15.0) -> Optional[str]:
    """EV-FX1: the final URL of `url` after redirects, from ONE HEAD request with the scraper's normal agent
    (DEFAULT_HEADERS), robots.txt honoured (robots_gate.allowed + Crawl-delay pacing). None when unknown: not http(s),
    robots disallows it, safe-fetch mode (hop-validated GET only), a transport failure, or a final answer >= 400 (a
    blocked / gone / erroring address says nothing about where the page moved). Never raises."""
    if not isinstance(url, str) or not url.lower().startswith(("http://", "https://")) or safe_fetch.enabled():
        return None
    try:
        import robots_gate
        if not robots_gate.allowed(url):
            return None
        robots_gate.pace(url)
    except Exception:  # noqa: BLE001
        return None
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True, headers=dict(DEFAULT_HEADERS)) as c:
            resp = c.head(url)
    except Exception as e:  # noqa: BLE001
        logger.info(f"http_fetch: HEAD {url} failed: {type(e).__name__}")
        return None
    if resp.status_code >= 400:
        return None
    try:
        return str(resp.url)
    except Exception:  # noqa: BLE001
        return None


def _has_expected_content(page: Any, body: str, expect_selector: Optional[str]) -> bool:
    """Sanity check that a browser-fetched page is real, not a challenge page
    with no recognisable marker (dermamedical.co.uk, ~80 kB)."""
    if expect_selector:
        try:
            return page.query_selector(expect_selector) is not None
        except Exception:
            return False
    return has_content_shape(body)


def _landed(page: Any) -> None:
    """FW5 (H-2): remember the URL the browser actually LANDED on (after redirects / JS navigation), for the evidence capture."""
    try:
        u = getattr(page, "url", None)
        _attempt["landed_url"] = u if isinstance(u, str) and u.startswith(("http://", "https://")) else None
    except Exception:  # noqa: BLE001
        _attempt["landed_url"] = None


def _poll_stable_body(page: Any, url: str, wait_s: float, expect_selector: Optional[str] = None) -> Optional[str]:
    """Poll `page` until it shows a stable, challenge-free body.

    A challenge interstitial (BTOG's SiteGround 202, seen on CI 2026-09-20)
    resolves by JS-redirecting to the real page, so content() can throw
    "page is navigating" mid-redirect — swallow that and keep polling.
    """
    body = None
    deadline = time.time() + wait_s
    while True:
        try:
            page.wait_for_load_state("load", timeout=5000)
            body = page.content()
        except Exception:
            body = None
        if body and not looks_like_challenge(body) and _has_expected_content(page, body, expect_selector):
            if expect_selector:                                          # it may have been drawn after `body` was taken
                try:
                    body = page.content() or body
                except Exception:  # noqa: BLE001
                    pass
            _landed(page)
            return body
        if time.time() >= deadline:
            break
        page.wait_for_timeout(1000)
    if body:
        _attempt["saw_body"] = True
        logger.warning(f"http_fetch: {url} still showing a challenge/empty-shell page after {wait_s:.0f}s")
    return None


def _fetch_via_own_page(url: str, page: Any, wait_s: float = 20.0, expect_selector: Optional[str] = None) -> Optional[str]:
    """Navigate the caller's OWN page to `url` and return its HTML. Only for
    callers that own the page outright (listing phase). On CI 2026-09-21 the
    scraper's long-lived main page cleared BTOG's challenge while a fresh
    context did not, so BTOG's listing uses this path."""
    try:
        page.goto(url, wait_until="load", timeout=30000)
        return _poll_stable_body(page, url, wait_s, expect_selector)
    except Exception as e:
        _attempt["nav_error"] = True
        logger.warning(f"http_fetch: own-page fetch of {url} failed: {e}")
        return None


def _fetch_via_browser(url: str, page: Any, wait_s: float = 20.0, expect_selector: Optional[str] = None,
                       user_agent: Optional[str] = DEFAULT_USER_AGENT, scroll: bool = False) -> Optional[str]:
    """Fetch `url` in a brand-new context+page on `page`'s Browser, waiting
    briefly for a challenge interstitial to auto-resolve. Never touches
    `page` itself.

    NOTE: `page.context.new_page()` is not usable here — when a page comes
    from `Browser.new_page()` (the shortcut BrowserController uses), its
    context was created implicitly for exactly one page and Playwright
    refuses a second one ("Please use browser.new_context()"). So we go
    one level up to `page.context.browser` and open a fresh context there.
    """
    new_context = None
    new_page = None
    try:
        new_context = page.context.browser.new_context(user_agent=user_agent)
        new_page = new_context.new_page()
        new_page.set_default_timeout(30000)
        new_page.goto(url, wait_until="load", timeout=30000)
        if scroll:                                                       # parts of the page that load only when they come into view
            for _ in range(14):
                new_page.mouse.wheel(0, 700)
                new_page.wait_for_timeout(500)
        return _poll_stable_body(new_page, url, wait_s, expect_selector)
    except Exception as e:
        _attempt["nav_error"] = True
        logger.warning(f"http_fetch: Playwright fetch of {url} failed: {e}")
        return None
    finally:
        if new_page is not None:
            try:
                new_page.close()
            except Exception:
                pass
        if new_context is not None:
            try:
                new_context.close()
            except Exception:
                pass


def fetch_html(
    url: str,
    *,
    browser: Any = None,
    headers: Optional[dict] = None,
    timeout: float = 30.0,
    reuse_page: bool = False,
    loaded_page: Any = None,
    expect_selector: Optional[str] = None,
) -> Optional[str]:
    """Fetch a URL's HTML, trying httpx first and falling back to a real
    browser when the response looks bot-blocked.

    `browser` may be:
      - a BrowserController (exposes `.page`, a Playwright Page), or
      - a Playwright Page directly, or
      - None — no fallback is attempted; a blocked/failed httpx response
        just returns None.

    Fallback flavour when httpx looks blocked:
      - `loaded_page`: a Page ALREADY showing `url` (extract_detail's `page`)
        — just read its HTML, no navigation.
      - `reuse_page=True`: navigate the browser's own page (listing phase
        only — the caller must own the page).
      - default: a fresh context+page, leaving the caller's page untouched.

    `expect_selector`: optional CSS selector that must match on a browser-fetched
    page for it to count as real (default: page links to >1 place).

    Never raises. Returns None if both paths fail (or if httpx succeeds
    with what looks like a real page, in which case the browser is never
    touched at all).
    """
    req_headers = {**DEFAULT_HEADERS, **(headers or {})}

    httpx_blocked = False
    _attempt.update(nav_error=False, saw_body=False, final_url=None, landed_url=None, server_error=None)
    status, body = _fetch_httpx(url, req_headers, timeout)
    # OB-T1: a 5xx / a redirect to the site's error page is "unreachable" (a server error, never a gone page). A 503 with a
    # challenge body stays on the blocked path below (browser retry), as before.
    unreachable = unreachable_answer(status, url, _attempt.get("final_url")) if status is not None else None
    if safe_fetch.enabled():
        # Safe mode: hop-validated httpx only. No Playwright fallback of any
        # kind (loaded_page / reuse_page / new page): a block or failure is None.
        if unreachable and status not in _BLOCKED_STATUSES:
            note_unreachable_answer(url, unreachable, browser)
            return None
        if status is None or status >= 400 or _looks_blocked(status, body):
            return None
        return _capture(_attempt.get("final_url") or url, body)
    if status is not None:
        reason = _looks_blocked(status, body)
        if reason is None:
            if unreachable:
                # a server error / the site's error page: not a bot block (a browser retry won't help), not gone either
                note_unreachable_answer(url, unreachable, browser)
                return None
            if status >= 400:
                # Genuine error (404, 410, other 4xx) — not a bot block, so a browser
                # retry won't help. Don't hand an error page to the parser.
                logger.warning(f"http_fetch: {url} returned status {status}")
                return None
            return _capture(_attempt.get("final_url") or url, body)
        logger.warning(f"http_fetch: {url} looks blocked via httpx ({reason})")
        httpx_blocked = True
        if unreachable and not looks_like_challenge(body):
            _attempt["server_error"] = unreachable
    else:
        logger.warning(f"http_fetch: {url} httpx transport failure; trying browser fallback")

    if loaded_page is not None:
        logger.warning(f"http_fetch: reading already-loaded browser page for {url}")
        result = _poll_stable_body(loaded_page, url, 20.0, expect_selector)
        if result is None:
            _finish_failed(url, browser, httpx_blocked)
        result = _landed_unreachable(url, result, browser)
        return _capture(_attempt.get("landed_url") or getattr(loaded_page, "url", None) or url, result)

    page = getattr(browser, "page", browser) if browser is not None else None
    if page is not None and reuse_page:
        logger.warning(f"http_fetch: falling back to Playwright (own page) for {url}")
        result = _fetch_via_own_page(url, page, expect_selector=expect_selector)
        if result is None:
            _finish_failed(url, browser, httpx_blocked)
        result = _landed_unreachable(url, result, browser)
        return _capture(_attempt.get("landed_url") or url, result)
    if page is None:
        logger.warning(f"http_fetch: no browser available for {url}; giving up")
        _finish_failed(url, browser, httpx_blocked)
        return None

    logger.warning(f"http_fetch: falling back to Playwright (new page) for {url}")
    result = _fetch_via_browser(url, page, expect_selector=expect_selector,
                                user_agent=req_headers.get("User-Agent", DEFAULT_USER_AGENT))
    if result is None:
        _finish_failed(url, browser, httpx_blocked)
    result = _landed_unreachable(url, result, browser)
    return _capture(_attempt.get("landed_url") or url, result)
