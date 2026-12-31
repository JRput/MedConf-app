"""Haiku pricing step (Rai, 19 Dec 2026). TEST BRANCH: built and dry-run only; nothing here writes to MedConf.

The free nightly scrape is unchanged (map / reader first, then the safety checks). Once a week (Sunday) this step takes
the events the free scrape could not price properly and asks Claude Haiku 5.5 to find their ticket prices:

  1. Pick the events (select_candidates) from the NIGHTLY results, cheapest database reads only:
       flagged      an open admin flag that ticks pricing (event or whole society)        -> straight to browsing
       failing      the nightly pricing flag (nothing proven / stored kept unconfirmed) open 3+ nights -> browsing
       unproven     that nightly flag raised in the last 7 days
       non_ticket   a stored price whose label the live fee rules refuse (dinner, exhibitor ...)
       copied       the same set of amounts stored on 3+ differently named events of a source (a copied fee table)
       problem      one of the 22 sources the 19 Dec checks found wrong (PROBLEM_SOURCES) -> straight to browsing
     Left out: sources that publish no prices (unless flagged) and events Haiku already checked whose nightly page read
     is unchanged (the haiku_pricing_checks record, re-checked after 8 weeks or a new admin flag).
  2. The free map / reader read runs again on the event page. An event whose read is now complete needs no Haiku.
  3. 'mapped first': Haiku reads ONLY the pages the map read (no web tools, about a tenth of a cent). When its answer is
     complete and every price passes the checks below, that is the answer.
  4. Otherwise Haiku browses: web fetch (pages and PDFs, opened by Anthropic), a real browser here for pages that need
     JavaScript, web search only as a last resort. At most 8 pages and 3 searches per event.
  5. The save gate (gate): every price is checked on the page it came from, fetched again HERE (not as Haiku saw it):
     the copied line must be on that page and hold the amount; the live fee rules drop non-ticket rows; the live data
     contract (data_contract.check_tiers, the same evidence rules as the nightly write) must accept the price on that
     page. Then: Haiku found nothing -> stored prices stay (never deleted); an unproven or refused price, an answer Haiku
     itself calls incomplete, fewer prices than stored, or a disagreement with a complete free read -> stored prices stay
     and the event is flagged for a person; otherwise the Haiku set would be saved (through database.py at go-live).

Cost: every reply's own usage is added up (Haiku 5.5 token prices, $0.01 per web search, web fetch has no extra charge)
and checked before every new request; the run stops at STOP_AT_USD (default $9.50 of the $10 weekly cap; one event can run a few pence past the stop).
"""
from __future__ import annotations

import json
import os
import re
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, Dict, Iterable, List, Optional, Tuple
from urllib.parse import urlparse

try:  # table rows, hidden tabs and page links (requirements.txt); the runner refuses to start without it
    from bs4 import BeautifulSoup
except ImportError:  # pragma: no cover - checked by tools/haiku_pricing_run.py
    BeautifulSoup = None

MODEL = "claude-haiku-5-5"
# Haiku 5.5 prices (USD per token); a request whose prompt is over 100K tokens is charged the long-context rate
IN_USD, OUT_USD = 0.10 / 1e6, 0.50 / 1e6
IN_LONG_USD, OUT_LONG_USD = 0.50 / 1e6, 2.50 / 1e6
CACHE_READ_FACTOR, CACHE_WRITE_FACTOR = 0.1, 1.25
SEARCH_USD = 0.01
WEEKLY_CAP_USD = 10.00             # Rai 27 Dec 2026: the weekly run should finish its whole list (was $5)
STOP_AT_USD = float(os.environ.get("HAIKU_PRICING_STOP_AT_USD", "9.50"))
MAX_PAGES, MAX_SEARCHES, PAGE_TOKENS, MAX_ROUNDS = 8, 3, 20_000, 12
MAPPED_TEXT_CHARS = 80_000          # step 3: the mapped pages' text Haiku is given (about 20K tokens)
BROWSER_TEXT_CHARS = 60_000

# the 22 sources whose stored prices the 19 Dec checks found wrong or missing (SPOTCHECKS.md, 77 events)
PROBLEM_SOURCES = frozenset({1, 9, 12, 25, 52, 59, 65, 74, 77, 79, 83, 87, 88, 90, 102, 111, 117, 118, 122, 131, 161, 172})
# sources that publish no reachable prices (round-2 research): left off the Sunday list unless an admin flags one
NO_PRICE_SOURCES = frozenset({61, 171, 39, 56, 85, 64, 12, 18})
# Never sent to Haiku, even when flagged (Haiku browses with Anthropic's web fetch, an AI crawler):
# ERS (60): both ERS hosts' robots.txt disallow AI crawlers (ClaudeBot), and channel.ersnet.org disallows every
# address with a "?" (flag review thread, 22 Dec 2026). The site's robots rules are respected.
# The rest: sites whose terms or robots.txt do not allow automated readers, wholly or on the pages that hold the prices
# (IAS, ACOG, AAO, DDW, AUA, AAN, AAD, CNS, BSPED, IMCAS, ESGE, EHA, Diabetes UK). Keep in step with the owner's list in
# medconf-website/src/lib/admin/restricted-sources.ts (a test compares them).
HAIKU_SKIP_SOURCES = frozenset({43, 60, 90, 96, 105, 106, 140, 141, 142, 150, 157, 162, 165, 169})
# Events Rai decided show no price and link to the organiser (ERS academy / virtual school, 22 Dec 2026)
HAIKU_SKIP_EVENTS = frozenset({3617, 2669, 4230, 4231, 4638, 5994})
FAILING_NIGHTS = 3
COPIED_MIN_EVENTS = 3

UNPROVEN_DAYS = 7                   # a nightly pricing flag raised in the last week puts the event on the Sunday list
MEMO_TABLE = "haiku_pricing_checks"  # go-live migration 20261220000000 (not applied yet)
MEMO_MAX_DAYS = 56                  # an unchanged page is still re-checked after 8 weeks

REASON_ORDER = ("flagged", "failing", "unproven", "non_ticket", "copied", "problem", "asked")
BROWSE_REASONS = frozenset({"flagged", "failing", "problem"})

_RULES = """GIVE EVERY PRICE AS ITS OWN ROW
- each category the page names: member, non-member, fellow, consultant, trainee or registrar, SAS, nurse or allied health, student, retired, low/middle-income country, group;
- each rate period: early bird, standard, late, on-site, with the deadline date if shown;
- each format: in person, online/virtual, hybrid, on demand;
- each length: full event, one day (say which day), half day, single session;
- a course on several dates at different prices: one row per date;
- a free ticket: amount 0, with the word printed ("Free", "No charge");
- a ticket that includes membership or lunch is still a ticket;
- a "from" price or a price range: give it as printed and set "range": true;
- prices shown in two currencies: give the one the page says you pay in;
- a price table whose columns have no headings, when the page lists the rate periods with their dates in order (for example "Early Bird: 9 November", "Standard: 23 December", "Onsite: 17 May"): give one row per column, taking the periods in that order, and put each period's end date in early_bird_deadline for the early rate; never keep only the first column;
- when the page shows a current price AND a later or full price for the same ticket (for example "$1,495 $2,995", or a crossed-out price), give each as its own row with its rate period ("current", "full rate").

VAT
If both figures are shown (for example "£295 + VAT (£354)"), give the price INCLUDING VAT. If it says "+ VAT" with no total, give the amount and set "vat": "plus VAT". Never work out VAT or convert a currency yourself.

LEAVE OUT
Hotels and accommodation; dinners and social events; accompanying persons, spouses and guests' social programmes; exhibitor, sponsor and advertising packages; press, media and influencer passes; free passes that need an application or approval (for example "Provider & Payer Connect"); membership fees on their own; refunds, cancellation or admin charges, booking or card fees; deposits; instalments or payment plans (give the full price once, not each instalment); travel grants and bursaries; exam fees; charges paid by course centres; optional extras and workshops sold separately (lunch, pre-conference or cadaver workshops), unless the event itself IS that workshop or course; donations; prices for other events or years; a "usually £X" or "was £X" price shown only for comparison, with no date when it applies.

ANSWER
When you have finished, reply with ONLY this JSON (no other text):
{{"status": "prices" | "none_published" | "sign_in_needed" | "could_not_open",
  "complete": true | false,
  "reason": "one sentence",
  "tiers": [{{"label": "ticket type · category · rate period, in the page's own words",
             "amount_text": "the amount exactly as printed, with its currency",
             "currency": "3-letter code",
             "amount": number,
             "vat": "included" | "plus VAT" | "not mentioned",
             "range": false,
             "early_bird_deadline": "YYYY-MM-DD or null",
             "page": "the address of the page this price is on",
             "quote": "the exact line or table row copied from that page, at most 200 characters"}}]}}
"complete" is true only when you are sure these are ALL the ticket prices of this event. If no price is published, or it is behind a sign-in, say so in status/reason with the page where you saw that, and give "tiers": []. Never guess."""

_HEAD = """You are checking the registration prices for ONE event for a medical conference directory.

Event: {name}
Dates: {dates}
Format: {fmt}
Organiser: {society} ({site})
Event page: {url}
"""

PROMPT_BROWSE = _HEAD + """
HOW TO LOOK
1. Open the event page and read all of it, including tabs and drop-down sections (Registration, Fees, Pricing, Tickets, Book).
2. If the prices are missing or incomplete there, open the organiser's links about registration, fees, pricing, tickets or booking: sub-pages on the same site, the official booking site (for example Eventbrite or a congress booking platform), and fee PDFs or registration brochures.
3. If a page looks empty or unfinished because it needs a browser, open it with the open_in_browser tool.
4. Only if none of that finds the prices, search the web for the organiser's own or official booking page. Never use listing sites, resellers, news items or old copies.
5. You may open at most {max_pages} pages in total, so choose the links most likely to show prices.

CHECK IT IS THIS EVENT
Same name, same year and dates, and the same date when a course runs several times. Ignore prices for other years, other courses on the same booking site, and packages for other events.

""" + _RULES

PROMPT_MAPPED = _HEAD + """
Below is the text of the organiser's page(s) where this event's prices are published. Read ONLY these pages; you cannot open others.
Check it is this event (same name, year and dates). If the prices continue somewhere else (a booking site, a PDF, another tab you were not given), set "complete": false.

{pages}

""" + _RULES

BROWSER_TOOL = {
    "name": "open_in_browser",
    "description": ("Open a web page in a real browser (runs JavaScript) and return its visible text and links. Use it "
                    "only when a page opened with web_fetch looks empty or unfinished because it needs a browser."),
    "input_schema": {"type": "object", "properties": {"url": {"type": "string", "description": "full https address"}},
                     "required": ["url"], "additionalProperties": False},
}


# ---------------------------------------------------------------------------------------------------------------- cost
class Budget:
    """Running cost from each reply's usage; exhausted() is checked before every request."""

    def __init__(self, stop_at: float = STOP_AT_USD):
        self.stop_at, self.usd, self.calls = stop_at, 0.0, 0
        self.tokens_in = self.tokens_out = self.searches = self.fetches = 0

    def add(self, usage) -> float:
        g = lambda k: int(getattr(usage, k, 0) or 0)  # noqa: E731
        tin, tout = g("input_tokens"), g("output_tokens")
        cr, cw = g("cache_read_input_tokens"), g("cache_creation_input_tokens")
        stu = getattr(usage, "server_tool_use", None)
        searches = int(getattr(stu, "web_search_requests", 0) or 0) if stu else 0
        fetches = int(getattr(stu, "web_fetch_requests", 0) or 0) if stu else 0
        rin, rout = (IN_LONG_USD, OUT_LONG_USD) if (tin + cr + cw) > 100_000 else (IN_USD, OUT_USD)
        usd = tin * rin + cr * rin * CACHE_READ_FACTOR + cw * rin * CACHE_WRITE_FACTOR + tout * rout + searches * SEARCH_USD
        self.usd += usd
        self.calls += 1
        self.tokens_in += tin + cr + cw
        self.tokens_out += tout
        self.searches += searches
        self.fetches += fetches
        return usd

    def exhausted(self) -> bool:
        return self.usd >= self.stop_at


class StopRun(Exception):
    """The weekly cap is reached: the run stops and keeps what it has."""


# ------------------------------------------------------------------------------------------------------------- helpers
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def redact(s: str) -> str:
    return _EMAIL.sub("redacted@example.invalid", s or "")


def _squash(s: str) -> str:
    s = (s or "").replace("\u00a0", " ").replace("\u2009", " ").replace("\u202f", " ")
    return re.sub(r"\s+", " ", s).strip().lower()


def loose(s: str) -> str:
    """Forgiving text for a quote check: lower case, letters and digits only."""
    return re.sub(r"[^a-z0-9]", "", _squash(s))


def _host(u: str) -> str:
    h = urlparse(u or "").netloc.lower()
    return h[4:] if h.startswith("www.") else h


def _key(u: str) -> str:
    p = urlparse(u or "")
    return f"{_host(u)}{(p.path or '/').rstrip('/')}" + (f"?{p.query}" if p.query else "")


def final_json(text: str) -> Optional[dict]:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:  # noqa: BLE001
        return None


def _dates(ev: dict) -> str:
    d = ev.get("start_date") or "date unknown"
    if ev.get("end_date") and ev.get("end_date") != ev.get("start_date"):
        d += f" to {ev['end_date']}"
    return d


def _head_fields(ev: dict) -> dict:
    return {"name": ev.get("conference_name") or "?", "dates": _dates(ev), "fmt": ev.get("event_format") or "not stated",
            "society": ev.get("society") or "?", "site": _host(ev.get("source_url") or "") or "?",
            "url": ev.get("source_url") or "?"}


def rows_text(html: str) -> str:
    """The page's whole text from its HTML, hidden tabs and drop-downs included (a real browser's visible text leaves
    them out), one table row per line with its cells tab-separated - how the scraper's fee tables read."""
    if not html:
        return ""
    try:
        soup = BeautifulSoup(html, "html.parser")
        for bad in soup(["script", "style", "noscript", "template", "svg"]):
            bad.decompose()
        for tr in soup.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
            tr.replace_with(soup.new_string("\n" + "\t".join(c for c in cells if c) + "\n"))
        text = soup.get_text("\n")
        return re.sub(r"\n\s*\n+", "\n", text).strip()
    except Exception:  # noqa: BLE001
        return ""


# ------------------------------------------------------------------------------------------------------------- browser
class Browser:
    """A real browser for (a) the free map read, (b) Haiku's open_in_browser tool and (c) re-fetching every page a price
    cites. Each page is checked against private / internal addresses before and after redirects (safe_fetch)."""

    def __init__(self):
        self._pw = self._browser = None
        self.cache: Dict[str, Tuple[str, str, str]] = {}    # url key -> (final_url, html, text)

    def _ensure(self):
        if self._browser is None:
            from playwright.sync_api import sync_playwright
            self._pw = sync_playwright().start()
            self._browser = self._pw.chromium.launch()

    def open(self, url: str) -> Tuple[Optional[str], str, str, str]:
        """(final_url, html, text, error) - text is the visible text (table rows one line each, cells tab-separated)."""
        k = _key(url)
        if k in self.cache:
            f, h, t = self.cache[k]
            return f, h, t, ""
        import safe_fetch
        try:
            safe_fetch.check_url_safe(url)
        except Exception as e:  # noqa: BLE001
            return None, "", "", f"refused: {e}"
        if url.lower().split("?")[0].endswith(".pdf"):
            return self._pdf(url)
        self._ensure()
        ctx = self._browser.new_context()
        try:
            p = ctx.new_page()
            resp = p.goto(url, wait_until="domcontentloaded", timeout=45_000)
            ctype = (resp.headers.get("content-type", "") if resp else "").lower()
            if "pdf" in ctype:
                return self._pdf(url)
            last = ""
            for _ in range(8):
                body = p.inner_text("body")
                if body == last:
                    break
                last = body
                p.wait_for_timeout(1000)
            try:
                safe_fetch.check_url_safe(p.url)
            except Exception as e:  # noqa: BLE001
                return None, "", "", f"refused after redirect: {e}"
            html = p.content()
            self.cache[k] = (p.url, html, last)
            return p.url, html, last, ""
        except Exception as e:  # noqa: BLE001
            return None, "", "", f"could not open: {type(e).__name__}: {str(e)[:160]}"
        finally:
            try:
                ctx.close()
            except Exception:  # noqa: BLE001
                pass

    def _pdf(self, url: str) -> Tuple[Optional[str], str, str, str]:
        try:
            import io
            import httpx
            import pypdf
            r = httpx.get(url, timeout=30, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code != 200 or not r.content[:5].startswith(b"%PDF"):
                return None, "", "", f"pdf not readable (HTTP {r.status_code})"
            reader = pypdf.PdfReader(io.BytesIO(r.content[:8_000_000]))
            text = "\n".join((pg.extract_text() or "") for pg in reader.pages[:20])
            self.cache[_key(url)] = (str(r.url), "", text)
            return str(r.url), "", text, ""
        except Exception as e:  # noqa: BLE001
            return None, "", "", f"pdf not readable: {type(e).__name__}"

    def tool_text(self, url: str) -> str:
        """What Haiku's open_in_browser tool returns: visible text plus up to 150 links."""
        f, html, text, err = self.open(url)
        if err:
            return err.upper()
        links = []
        try:
            from urllib.parse import urljoin
            seen = set()
            for a in BeautifulSoup(html or "", "html.parser").find_all("a", href=True):
                h = urljoin(f or url, a["href"])
                if h.startswith("http") and h not in seen:
                    seen.add(h)
                    links.append(f"- {a.get_text(' ', strip=True)[:80] or '(no text)'}: {h}")
                if len(links) >= 150:
                    break
        except Exception:  # noqa: BLE001
            pass
        return f"PAGE: {f}\n\nTEXT:\n{text[:BROWSER_TEXT_CHARS]}\n\nLINKS:\n" + "\n".join(links)

    def close(self):
        try:
            if self._browser is not None:
                self._browser.close()
            if self._pw is not None:
                self._pw.stop()
        except Exception:  # noqa: BLE001
            pass


# ----------------------------------------------------------------------------------------------------------- Haiku calls
def _call(client, budget: Budget, **kw):
    if budget.exhausted():
        raise StopRun(f"weekly cap reached: ${budget.usd:.2f}")
    # streamed: the SDK refuses a long non-streamed request (max_tokens 24000 for big fee tables)
    with client.messages.stream(model=MODEL, max_tokens=24000, output_config={"effort": "low"}, **kw) as stream:
        r = stream.get_final_message()
    budget.add(r.usage)
    return r


def _fetched(content_blocks) -> List[Tuple[str, str]]:
    """(url, text) of every page Anthropic's web fetch gave Haiku (a PDF's text is extracted here)."""
    out = []
    for b in content_blocks:
        if getattr(b, "type", "") != "web_fetch_tool_result":
            continue
        c = getattr(b, "content", None)
        if not getattr(c, "url", None) or getattr(c, "error_code", None):
            continue
        src = getattr(getattr(c, "content", None), "source", None)
        data, text = getattr(src, "data", None), ""
        if getattr(src, "type", "") == "text" and isinstance(data, str):
            text = data
        elif getattr(src, "type", "") == "base64" and isinstance(data, str):
            try:
                import base64
                import io
                import pypdf
                reader = pypdf.PdfReader(io.BytesIO(base64.b64decode(data)[:8_000_000]))
                text = "\n".join((pg.extract_text() or "") for pg in reader.pages[:20])
            except Exception:  # noqa: BLE001
                text = ""
        out.append((c.url, text))
    return out


def read_mapped(client, ev: dict, pages: List[Tuple[str, str]], budget: Budget) -> dict:
    """Step 3: Haiku reads only the given (url, text) pages; no web tools."""
    t0, usd0 = time.monotonic(), budget.usd
    blocks, left = [], MAPPED_TEXT_CHARS
    for url, text in pages:
        if left <= 0:
            break
        chunk = (text or "")[:left]
        left -= len(chunk)
        blocks.append(f"=== PAGE: {url} ===\n{chunk}")
    prompt = PROMPT_MAPPED.format(pages="\n\n".join(blocks), **_head_fields(ev))
    r = _call(client, budget, messages=[{"role": "user", "content": prompt}])
    text = "".join(getattr(b, "text", "") for b in r.content if getattr(b, "type", "") == "text")
    ans = final_json(text)
    return {"step": "mapped", "answer": ans, "stop": r.stop_reason, "opened": [u for u, _ in pages],
            "seen": {_key(u): t for u, t in pages if t},
            "raw_tail": redact(text[-800:]) if ans is None else "",
            "seconds": round(time.monotonic() - t0, 1), "usd": round(budget.usd - usd0, 5)}


def browse(client, ev: dict, budget: Budget, browser: Browser) -> dict:
    """Step 4: Haiku finds the prices on the web by itself (web fetch, the browser tool, web search last)."""
    t0, usd0 = time.monotonic(), budget.usd
    tools = [
        {"type": "web_fetch_20250910", "name": "web_fetch", "max_uses": MAX_PAGES, "max_content_tokens": PAGE_TOKENS},
        {"type": "web_search_20250305", "name": "web_search", "max_uses": MAX_SEARCHES},
        BROWSER_TOOL,
    ]
    messages: List[dict] = [{"role": "user", "content": PROMPT_BROWSE.format(max_pages=MAX_PAGES, **_head_fields(ev))}]
    opened: List[str] = []
    seen: Dict[str, str] = {}
    final_text, stop = "", None
    for _ in range(MAX_ROUNDS):
        r = _call(client, budget, tools=tools, messages=messages)
        for u, t in _fetched(r.content):
            opened.append(u)
            if t:
                seen[_key(u)] = t
        stop = r.stop_reason
        messages.append({"role": "assistant", "content": r.content})
        if stop == "pause_turn":
            continue
        if stop == "tool_use":
            results = []
            for b in r.content:
                if getattr(b, "type", "") != "tool_use" or b.name != "open_in_browser":
                    continue
                url = str((b.input or {}).get("url") or "")
                if len(opened) >= MAX_PAGES:
                    txt = "REFUSED: page limit reached; answer with what you have."
                else:
                    opened.append(url)
                    txt = browser.tool_text(url)
                    f, _h, t, err = browser.open(url)
                    if t and not err:
                        seen[_key(url)] = t
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": txt})
            if not results:
                break
            messages.append({"role": "user", "content": results})
            continue
        final_text = "".join(getattr(b, "text", "") for b in r.content if getattr(b, "type", "") == "text")
        break
    ans = final_json(final_text)
    return {"step": "browse", "answer": ans, "stop": stop, "opened": opened, "seen": seen,
            "raw_tail": redact(final_text[-800:]) if ans is None else "",
            "seconds": round(time.monotonic() - t0, 1), "usd": round(budget.usd - usd0, 5)}


# ---------------------------------------------------------------------------------------------------------- save gate
@dataclass
class GateResult:
    decision: str                                  # see DECISIONS
    tiers: List[Dict[str, Any]] = field(default_factory=list)       # what would be saved
    rows: List[Dict[str, Any]] = field(default_factory=list)        # every Haiku row with its checks
    notes: List[str] = field(default_factory=list)
    corpus: List[Any] = field(default_factory=list)                 # the evidence the contract judged (for the save)


DECISIONS = {
    "would_save": "new prices on an event with none stored",
    "would_replace": "a different, fuller proven set replaces the stored prices",
    "same": "Haiku's proven prices equal the stored amounts: nothing to change",
    "keep_flag": "stored prices stay; the event is flagged for a person",
    "nothing": "Haiku found no price: stored prices stay (never deleted)",
    "would_remove": "Haiku found no ticket price and none of the stored amounts is on the event's own page: the stored "
                    "(copied / wrong) prices would be taken off (kept in quarantine, restorable)",
}

# contract / fee-rule codes that only say a row is not a ticket of this event: the row is dropped, the rest may be saved.
# Any other refusal (no evidence next to the label, unknown category, implausible amount ...) leaves the set unproven.
_NON_TICKET_CODES = frozenset({"fee_hotel", "fee_social", "fee_refund_admin", "fee_deposit", "fee_sponsor",
                               "fee_membership", "fee_exam", "fee_centre_charge", "fee_travel_grant", "fee_per_day_extra",
                               "fee_side_charge", "fee_other_edition", "fee_narrative_amount"})


def _amounts(tiers: Iterable[dict]) -> Optional[Counter]:
    out = Counter()
    for t in tiers:
        try:
            out[(round(float(t.get("price_gbp")), 2), str(t.get("currency") or "").upper())] += 1
        except (TypeError, ValueError):
            return None
    return out


_STOP = frozenset({"the", "and", "for", "per", "rate", "price", "fee", "fees", "ticket", "tickets", "all", "with",
                   "not", "stated", "shown", "period", "standard", "registration", "full", "course", "event"})


def _label_near_amount(label, amount_text, page: str) -> bool:
    """Haiku's quote is not a verbatim line (it joined cells or added words): the amount is on the page and a
    distinctive word of the label is printed within 300 characters of it."""
    words = [w for w in re.findall(r"[a-z]{3,}", str(label or "").lower()) if w not in _STOP]
    at = _squash(str(amount_text or ""))
    sq = _squash(page)
    if not words or not at:
        return False
    for m in re.finditer(re.escape(at), sq):
        near = sq[max(0, m.start() - 300): m.end() + 300]
        if any(re.search(rf"\b{re.escape(w)}", near) for w in words):
            return True
    return False


_FILLER_PART = re.compile(r"(?i)^\s*(?:not stated|not specified|not mentioned|no rate period(?: shown| stated)?|n/?a|none|"
                          r"all (?:categories|delegates|attendees|participants)|unspecified|standard rate not stated)\s*$")


def tidy_label(label: str) -> str:
    """Haiku's filler parts ("not stated", "all categories", "no rate period shown") are not words of the page."""
    parts = [p.strip() for p in re.sub(r"\s+", " ", str(label or "")).split("·")]
    keep = [p for p in parts if p and not _FILLER_PART.match(p)]
    return " · ".join(keep or parts).strip(" ·")


def _to_tier(row: dict) -> Optional[dict]:
    import money
    label = tidy_label(row.get("label"))
    cur = money.normalize_currency(row.get("currency"))
    try:
        amount = float(row.get("amount"))
    except (TypeError, ValueError):
        return None
    if not label or not cur:
        return None
    dl = row.get("early_bird_deadline")
    dl = dl if isinstance(dl, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", dl) else None
    return {"tier_label": label[:120], "price_gbp": round(amount, 2), "currency": cur,
            "is_early_bird": bool(re.search(r"(?i)early", label)), "early_bird_deadline": dl,
            "evidence_text": redact(str(row.get("quote") or ""))[:300], "evidence_url": str(row.get("page") or ""),
            "_from_ai": True}


def gate(ev: dict, answer: Optional[dict], browser: Browser, stored: List[dict], rules_read=None,
         other_titles: Iterable[str] = (), seen: Optional[Dict[str, str]] = None) -> GateResult:
    """The save gate (module docstring, step 5). Fetches every page a price cites, then applies the quote check, the
    live fee rules and the live data contract. Never writes."""
    import fee_rules
    if not answer or answer.get("status") != "prices" or not answer.get("tiers"):
        why = (answer or {}).get("status") or "no answer"
        res = GateResult("nothing", notes=[f"haiku: {why}: {redact(str((answer or {}).get('reason') or ''))[:200]}"])
        if why == "none_published" and stored:
            # 27 Dec (BTS 6006): the free map read found £150 on the page in the same run while Haiku saw no ticket
            # panel. When our own reader found ANY price, Haiku's "none" never removes anything.
            if rules_read is not None and getattr(rules_read, "tiers", None):
                res.decision = "keep_flag"
                res.notes.append(f"the free map read found {len(rules_read.tiers)} price(s) on the page this run: "
                                 "stored prices kept, event flagged")
                return res
            _stored_not_on_page(ev, browser, stored, res)
        return res
    from evidence import CapturedPage
    own_host = _host(ev.get("source_url") or "")
    pages: Dict[str, Optional[List[CapturedPage]]] = {}
    rows, cand = [], []
    for raw in answer.get("tiers") or []:
        if not isinstance(raw, dict):
            continue
        row = {k: raw.get(k) for k in ("label", "amount_text", "currency", "amount", "vat", "range",
                                        "early_bird_deadline", "page")}
        row["quote"] = redact(str(raw.get("quote") or ""))[:300]
        url = str(raw.get("page") or "")
        k = _key(url)
        if url and k not in pages:
            f, html, text, err = browser.open(url)
            if err:
                pages[k] = None
            else:
                # a page Haiku cites on the event page's own site counts like a page the source's pricing map names
                # (strong evidence, a grid price may take its category from its column header); any other site still
                # has to name the event (scraper._captured_corpus -> discovery.page_identity)
                mine = bool(own_host) and _host(f or url) == own_host
                pages[k] = [CapturedPage(url=f or url, text=text, html=html, map_page=mine)]
                hidden = rows_text(html)
                if hidden and loose(hidden) != loose(text):
                    pages[k].append(CapturedPage(url=f or url, text=hidden, html=html, map_page=mine))
        got = pages.get(k)
        lq, la = loose(row["quote"]), loose(str(row.get("amount_text") or ""))
        if _is_zero(raw.get("amount")) and _FREE_WORDS.search(str(row.get("quote") or "")):
            la = loose(_FREE_WORDS.search(str(row["quote"])).group(0))     # "free to attend" is the amount 0
        whole = "\n".join(p.text for p in got or [])
        if (seen or {}).get(k) and (got is None or not la or la not in loose(whole)):
            # the page would not open from here, or opened as something else (a bot check): the copy Anthropic's web
            # fetch gave Haiku is the evidence (fetched by Anthropic's servers, not written by Haiku)
            mine = bool(own_host) and _host(url) == own_host
            got = pages[k] = (got or []) + [CapturedPage(url=url, text=seen[k], html="", map_page=mine)]
            whole = "\n".join(p.text for p in got)
            row["page_copy"] = "web fetch"
        if got is None:
            row["check"] = "page not readable here"
        elif not la or la not in loose(whole):
            row["check"] = "amount not on page"
        elif not (lq and lq in loose(whole)) and not _label_near_amount(row["label"], row.get("amount_text"), whole):
            row["check"] = "quote not on page"
        elif lq and la not in lq and lq in loose(whole):
            row["check"] = "amount not in quote"
        elif row.get("range"):
            row["check"] = "price range (not a single ticket price)"
        elif row.get("vat") == "plus VAT":
            row["check"] = "'+ VAT' with no inclusive total"
        else:
            try:
                amt = float(raw.get("amount") or 0)
            except (TypeError, ValueError):
                amt = None
            deny = fee_rules.deny_reason(row["label"] or "", amount=amt)
            # the label itself names a non-ticket charge: dropped. Only its copied line does (a ticket row that mentions a
            # deposit or a dinner): not proven either way -> a person looks
            deny_line = None if deny else fee_rules.deny_reason(
                f"{row['label'] or ''} {_clause_with(str(raw.get('quote') or ''), str(row.get('amount_text') or ''))}",
                amount=amt)
            row["check"] = (f"non-ticket ({deny[0]})" if deny else
                            f"line mentions a non-ticket charge ({deny_line[0]})" if deny_line else "ok")
        rows.append(row)
        if row["check"] == "ok":
            t = _to_tier(raw)
            if t is None:
                row["check"] = "no currency / amount"
            else:
                cand.append((row, t))
    res = GateResult("keep_flag", rows=rows)
    unproven = [r for r in rows if r["check"] not in ("ok",) and not r["check"].startswith("non-ticket")]
    # the live data contract on what is left, with the re-fetched pages as its evidence
    kept: List[dict] = []
    if cand:
        captured = [p for ps in pages.values() if ps for p in ps]
        own = _own_capture(ev, browser)
        if own is not None and not any(_key(p.url) == _key(own.url) for p in captured):
            captured.insert(0, own)
        verdict, why, res.corpus = _contract(ev, [t for _, t in cand], captured, other_titles,
                                             one_hop=_one_hop_pages(ev, browser, captured, own_host))
        if verdict is None:
            res.notes.append(f"contract check failed: {why}")
            unproven.extend(r for r, _ in cand)
            for r, _ in cand:
                r["check"] = "contract check failed"
        else:
            # check_tiers works on copies: match its kept / refused rows back by label, amount and currency
            def tk(t):
                return (str(t.get("tier_label")), round(float(t.get("price_gbp") or 0), 2), str(t.get("currency")))
            by_key = defaultdict(list)
            for r, t in cand:
                by_key[tk(t)].append((r, t))
            for t in verdict.kept:
                if by_key.get(tk(t)):
                    kept.append(by_key[tk(t)].pop(0)[1])
            for (t, code, detail) in verdict.rejected:
                if not by_key.get(tk(t)):
                    continue
                r, _ = by_key[tk(t)].pop(0)
                r["check"] = f"contract: {code}"
                if code not in _NON_TICKET_CODES:
                    unproven.append(r)
    res.tiers = kept
    if unproven:
        res.notes.append(f"{len(unproven)} price(s) not proven on their page")
        return res
    if not kept:
        res.decision = "nothing"
        res.notes.append("every price was a non-ticket row")
        return res
    a_new, a_old = _amounts(kept), _amounts(stored)
    if rules_read is not None and getattr(rules_read, "complete", False) and rules_read.tiers:
        a_rules = _amounts(rules_read.tiers)
        if a_rules != a_new:
            res.notes.append("disagrees with a complete free read")
            return res
    if a_new == a_old:
        res.decision = "same"
        return res
    if answer.get("complete") is not True:
        # Haiku is unsure the list is whole (often only because a booking page would not open). Every price it gave is
        # proven, so it may fill an empty event, or add to the stored set - never drop a stored price on its word
        res.notes.append("haiku says the list may be incomplete")
        if stored and not all((a_new or Counter())[k] >= n for k, n in (a_old or Counter()).items()):
            return res
    if not stored:
        res.decision = "would_save"
        return res
    # every stored row must be matched by a new row of the same amount, counted row by row: a set that keeps each
    # amount but loses one of two £250 rows (ESHRE 4235, 31 Dec 2026) is a loss, not a relabel
    if ((a_old or Counter()) - (a_new or Counter())) and not _extra_stored_gone(a_new, a_old, pages, ev, browser, res):
        res.notes.append("fewer rows of a stored amount than stored")
        return res
    res.decision = "would_replace"
    return res


_FREE_WORDS = re.compile(r"\b(?:free(?:\s+of\s+charge)?|no\s+charge|no\s+cost|complimentary)\b", re.I)
_CLAUSE_SPLIT = re.compile(r"[;()\[\]|]|\.\s|,\s|\s[-–—]\s|\n")


def _is_zero(v) -> bool:
    try:
        return float(v) == 0
    except (TypeError, ValueError):
        return False


def _clause_with(quote: str, amount_text: str) -> str:
    """The part of a copied line that holds this row's amount ("Free for members (£15 deposit)" -> "Free for members"),
    so a deposit or dinner named elsewhere on the line does not block the ticket price. No match: the whole line."""
    a = loose(amount_text)
    if not a:
        return quote
    parts = [p for p in _CLAUSE_SPLIT.split(quote) if a in loose(p)]
    return parts[0] if len(parts) == 1 else quote


def _extra_stored_gone(a_new, a_old, pages, ev, browser, res) -> bool:
    """The stored set has rows the proven answer lacks (amounts counted row by row). True (replace allowed) when none of
    those amounts is on the pages the answer came from or on the event's own page: they were copied / out of date, not
    prices Haiku missed."""
    extra = {amt for (amt, _cur) in ((a_old or Counter()) - (a_new or Counter()))}
    if not extra:
        return False
    texts = [p.text for ps in pages.values() if ps for p in ps]
    own = _own_capture(ev, browser)
    if own is None:
        return False
    texts.append(own.text + "\n" + (rows_text(getattr(own, "html", "") or "") or ""))
    on_page = _page_amounts("\n".join(texts))
    if extra & on_page:
        return False
    res.notes.append(f"stored amount(s) {sorted(extra)[:6]} not on the event's pages: replaced")
    return True


_NUM_RX = re.compile(r"(?<![\d.,])\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?(?![\d,])|(?<![\d.,])\d+(?:\.\d{1,2})?(?![\d])")


def _page_amounts(text: str) -> set:
    out = set()
    for m in _NUM_RX.findall(text or ""):
        try:
            out.add(round(float(m.replace(",", "")), 2))
        except ValueError:
            pass
    return out


def _structured_amounts(html: str) -> str:
    """Ticket amounts a page carries only in its schema.org data (27 Dec, BTS 6006: the Eventbrite ticket panel had not
    drawn when the page was read, but its Event offers said lowPrice = highPrice = 150 GBP). Returned as text lines
    ("offer 150.0") for the removal check, which must count them as being on the page. Read-only, never a new price."""
    import html as _h
    import json
    out = []

    def walk(o):
        if isinstance(o, dict):
            for k in ("price", "lowPrice", "highPrice"):
                v = o.get(k)
                if isinstance(v, (int, float, str)) and str(v).strip():
                    out.append(f"offer {str(v).strip()}")
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    for raw in re.findall(r"(?is)<script[^>]*application/ld\+json[^>]*>(.*?)</script>", html or ""):
        try:
            walk(json.loads(_h.unescape(raw.strip())))
        except ValueError:
            continue
    return "\n".join(out)


def _stored_not_on_page(ev: dict, browser, stored: List[dict], res: GateResult) -> None:
    """Copied / wrong stored prices (test branch, 19 Dec; Rai: fix the 77 known-wrong events). Haiku looked and found no
    ticket price (none published, or only non-ticket rows). The event's own page is re-fetched (free, no Haiku call); when
    it opens, names the event, and NONE of the stored amounts appears anywhere on it (hidden tabs included), the stored set
    cannot have come from this event's page -> 'would_remove' (go-live: quarantine, restorable). Any stored amount on
    the page, a page that will not open or does not name the event -> stays 'nothing' (stored prices kept)."""
    if not stored:
        return
    src = ev.get("source_url") or ""
    try:
        f, html, text, err = browser.open(src)
    except Exception:  # noqa: BLE001
        return
    whole = "\n".join(t for t in (text, rows_text(html)) if t)
    if err or len(whole) < 300:
        res.notes.append("own page not readable here: stored prices kept")
        return
    try:
        import evidence as evidence_mod
        named = evidence_mod.identifies_event(whole, ev.get("conference_name"))
    except Exception:  # noqa: BLE001
        named = None
    if named is False:
        res.notes.append("own page does not name the event: stored prices kept")
        return
    want = set()
    for t in stored:
        try:
            want.add(round(float(t.get("price_gbp") or 0), 2))
        except (TypeError, ValueError):
            pass

    def found(txt):
        # the stored set counts as "on this page" only when at least half of its different amounts are there: two
        # small numbers (EUR 50 / 100) on a membership page do not make a copied EUR 407 / 605 / 715 table real
        hit = {a for a in want if a and a in _page_amounts(txt)}
        if 0 in want and re.search(r"\bfree\b", txt or "", re.I):
            hit.add(0.0)
        return hit if hit and len(hit) * 2 >= len(want) else set()

    hit = found(whole + "\n" + _structured_amounts(html))
    if hit:
        res.notes.append(f"stored amount(s) {sorted(hit)} are on the event page: stored prices kept")
        return
    # The event's declared booking / organiser page (27 Dec, SCCM 4669: the four Seattle Children's tickets were on the
    # socio.events booking page the SCCM calendar entry links to as "Learn More", and Haiku never opened it). Each one is
    # opened before anything is removed; one that will not open, or is too thin to judge, keeps the stored prices.
    opened, declared_text = {_key(f or src), _key(src)}, []
    for u in _declared_pages(ev):
        if _key(u) in opened:
            continue
        opened.add(_key(u))
        try:
            f2, h2, t2, e2 = browser.open(u)
        except Exception as e:  # noqa: BLE001
            f2, h2, t2, e2 = None, "", "", f"{type(e).__name__}"
        page = "\n".join(x for x in (t2, rows_text(h2)) if x)
        declared_text.append(page)
        if e2 or len(page) < 300:
            res.notes.append(f"booking page {u[:120]} not readable here: stored prices kept")
            return
        hit = found(page + "\n" + _structured_amounts(h2))
        if hit:
            res.notes.append(f"stored amount(s) {sorted(hit)} are on the booking page ({u[:120]}): stored prices kept")
            return
    # the stored prices may sit on a fee / booking page the event page links to (RCOG 'fees-and-how-to-book'): open
    # those (two hops, at most 15 pages, free) before calling the stored prices wrong
    queue = [(u, 1) for u in _fee_links(html, f or src)]
    while queue and len(opened) < 16:
        u, depth = queue.pop(0)
        if _key(u) in opened:
            continue
        opened.add(_key(u))
        try:
            f2, h2, t2, e2 = browser.open(u)
        except Exception:  # noqa: BLE001
            continue
        if e2:
            continue
        hit = found("\n".join(x for x in (t2, rows_text(h2), _structured_amounts(h2)) if x))
        if hit:
            res.notes.append(f"stored amount(s) {sorted(hit)} are on a linked page ({u[:120]}): stored prices kept")
            return
        if depth < 2:
            queue.extend((v, 2) for v in _fee_links(h2, f2 or u) if _host(v) == _host(f2 or u))
    import evidence as evidence_mod
    res.corpus = [evidence_mod.EvidenceText(src, "own_page", "page", whole,
                                            evidence_mod.main_headings(html) if html else (),
                                            evidence_mod.main_text(html) if html else None)]
    where = (f"none of the {len(stored)} stored amount(s) is on the event's own page or the "
             f"{len(opened - {_key(f or src), _key(src)})} fee / booking page(s) it links to or declares")
    # 27 Dec (SCCM 4669, BTS 6006): "Haiku saw no price and the stored amounts were not on the pages as read" was not
    # enough - both times the prices were real and the ticket panel simply had not been read. A removal now also needs
    # PROOF that the stored prices are wrong: the Sunday list found them copied from another event or holding
    # non-ticket rows, or the event's own / booking page says in words that fees are not published yet. Without proof
    # the stored prices stay and the event is flagged for a person.
    proof = _removal_proof(ev, [whole, *declared_text])
    if not proof:
        res.decision = "keep_flag"
        res.notes.append(where + ", but nothing proves them wrong: stored prices kept, event flagged")
        return
    res.decision = "would_remove"
    res.notes.append(f"{where}; proof: {proof}")


_NOT_PUBLISHED_RX = re.compile(
    r"(?i)\b(?:(?:registration|ticket|delegate|course|conference|meeting)?\s*(?:fees?|prices?|pricing|rates?|costs?)"
    r"[^.\n]{0,40}?\b(?:to be (?:announced|confirmed|published)|tba|tbc|coming soon|will be (?:announced|published|"
    r"available|released|confirmed)|(?:are |is )?not yet (?:available|published|announced|confirmed))"
    r"|(?:registration|booking|bookings|tickets?)\s+(?:is |are |will )?(?:not (?:yet )?open|opens? (?:soon|in|on|later))"
    r"|(?:registration|booking|bookings)\s+(?:is |are |has |have )?(?:now )?closed)")


def _removal_proof(ev: dict, texts: List[str]) -> str:
    """Why the stored prices are known to be wrong, or '' when nothing proves it (then they are kept)."""
    reasons = set(ev.get("reasons") or ())
    if "copied" in reasons:
        return "the same price set is stored on another event (copied)"
    if "non_ticket" in reasons:
        return "the stored set holds non-ticket rows"
    for t in texts:
        m = _NOT_PUBLISHED_RX.search(t or "")
        if m:
            return f"page says '{m.group(0).strip()[:80]}'"
    return ""


def _declared_pages(ev: dict) -> List[str]:
    """The event's own booking / organiser addresses (http(s) only), booking first."""
    out = []
    for u in (ev.get("booking_url"), ev.get("organiser_url")):
        u = (u or "").strip()
        if u.startswith(("http://", "https://")) and u not in out:
            out.append(u)
    return out


_FEE_WORDS = re.compile(r"regist|book|fee|ticket|pric|rates?\b|cost|enrol|attend|sign[ -]?up|basket|checkout", re.I)
_A_RX = re.compile(r"""<a\b[^>]*?\bhref\s*=\s*["']([^"'#]+)["'][^>]*>(.*?)</a>""", re.I | re.S)


def _fee_links(html: str, base: str, limit: int = 8) -> List[str]:
    """Links on a page whose address or text names registration, booking, fees, tickets or prices (most likely first)."""
    from urllib.parse import urljoin
    out = []
    for href, inner in _A_RX.findall(html or ""):
        text = re.sub(r"<[^>]+>", " ", inner)
        u = urljoin(base, href.strip())
        if not u.startswith(("http://", "https://")) or u in out:
            continue
        if _FEE_WORDS.search(text) or _FEE_WORDS.search(urlparse(u).path):
            out.append(u)
        if len(out) >= limit:
            break
    return out


_HREF_RX = re.compile(r"""<a\b[^>]*?\bhref\s*=\s*["']([^"'#]+)""", re.I)


def _links(html: str, base: str) -> List[str]:
    from urllib.parse import urljoin
    out = []
    for h in _HREF_RX.findall(html or ""):
        u = urljoin(base, h.strip())
        if u.startswith(("http://", "https://")):
            out.append(u)
    return out


def _one_hop_pages(ev: dict, browser, captured, own_host: str) -> List[Any]:
    """Rai's one-hop rule (test branch, 19 Dec): a cited fee page on ANOTHER site counts as evidence when the event's own
    page links to it - the page itself, or a page under a linked (non-homepage) address on that site (the event site the
    society points to). A linked bare homepage roots nothing; the page must still not be about another event or edition
    (discovery.page_identity REJECTED -> dropped). Returns the captured pages that qualify."""
    from extractors import discovery
    src = ev.get("source_url") or ""
    if not src or not captured:
        return []
    try:
        f, html, _text, err = browser.open(src)
    except Exception:  # noqa: BLE001
        return []
    if err or not html:
        return []
    linked = [u for u in _links(html, f or src) if _host(u) and _host(u) != own_host]
    keys = {_key(u) for u in linked}
    roots = [p for p in (discovery._own_path(u) for u in linked) if p]
    row = {"id": ev.get("id"), "conference_name": ev.get("conference_name"), "start_date": ev.get("start_date"),
           "end_date": ev.get("end_date"), "source_url": src}
    out = []
    for c in captured:
        url = getattr(c, "url", "") or ""
        if not url or _host(url) == own_host:
            continue
        path = "/" + "/".join(x for x in urlparse(url).path.lower().split("/") if x)
        hop = _key(url) in keys or any(_host(url) == h and (path == p or path.startswith(p + "/")) for h, p in roots)
        if not hop:
            continue
        try:
            verdict, _why = discovery.page_identity(row, url, getattr(c, "html", "") or "", c.text, own=[])
        except Exception:  # noqa: BLE001
            verdict = discovery.REJECTED
        if verdict != discovery.REJECTED:
            out.append(c)
    return out


def _own_capture(ev: dict, browser):
    """The event's own page as captured evidence (the contract's own_page: page read + event identified)."""
    from evidence import CapturedPage
    src = ev.get("source_url") or ""
    if not src:
        return None
    try:
        f, html, text, err = browser.open(src)
    except Exception:  # noqa: BLE001
        return None
    if err or not (text or html):
        return None
    return CapturedPage(url=src, text=text or rows_text(html), html=html, map_page=True)


def _contract(ev: dict, tiers: List[dict], captured, other_titles, one_hop=()) -> Tuple[Any, str, list]:
    """data_contract.check_tiers with the re-fetched pages as evidence (scraper._captured_corpus: own page / same-host
    or event-naming pages only). (None, why) when the check itself could not run."""
    try:
        import data_contract
        import database
        import scraper
        row = {"id": ev.get("id"), "conference_name": ev.get("conference_name"), "start_date": ev.get("start_date"),
               "end_date": ev.get("end_date"), "source_url": ev.get("source_url"), "event_format": ev.get("event_format")}
        own = [u for u in (ev.get("source_url"),) if u]
        declared = [u for u in (ev.get("organiser_url"), ev.get("booking_url")) if u]
        corpus = scraper._captured_corpus(list(captured), row, own, declared, shell_titles=list(other_titles))
        if one_hop:
            import evidence as evidence_mod
            have = {(e.url, e.text) for e in corpus}
            for c in one_hop:
                if (c.url, c.text) in have:
                    continue
                html = getattr(c, "html", "") or ""
                corpus.append(evidence_mod.EvidenceText(
                    c.url, "strong", "subpage", c.text, evidence_mod.main_headings(html) if html else (),
                    evidence_mod.main_text(html) if html else None, column_headers=True))
        ctx = data_contract.ContractContext(
            source_id=ev.get("source_id"), writer="tool:haiku_pricing", corpus=corpus,
            field_policy=database.source_field_policy(ev.get("source_id")),
            identity_titles=[t for t in (ev.get("conference_name"),) if t])
        return data_contract.check_tiers(tiers, row, ctx), "", corpus
    except Exception as e:  # noqa: BLE001
        return None, f"{type(e).__name__}: {str(e)[:200]}", []


# --------------------------------------------------------------------------------------------------------- candidates
def _rows(q, page=1000) -> List[dict]:
    out, start = [], 0
    while True:
        data = q.range(start, start + page - 1).execute().data or []
        out.extend(data)
        if len(data) < page:
            return out
        start += page


def load_memo(sb) -> Dict[int, dict]:
    """The 'already checked' record (table haiku_pricing_checks): conference id -> its last Haiku check. No table yet
    (before the go-live migration) = nothing remembered, so every candidate is eligible."""
    try:
        return {int(r["conference_id"]): r for r in _rows(sb.table(MEMO_TABLE).select(
            "conference_id,checked_on,page_hash,decision,haiku_status"))}
    except Exception as e:  # noqa: BLE001
        print(f"haiku memo unavailable ({type(e).__name__}): every candidate is eligible")
        return {}


def memo_skip(c: dict, m: Optional[dict], today: date, flagged_since: Optional[str] = None) -> str:
    """Why an event Haiku already checked is left out this week ('' = read it). Skipped while the nightly page read is
    unchanged (conferences.detail_hash = the hash Haiku saw) and the check is under MEMO_MAX_DAYS old; an admin flag
    raised after the check always gets a new read."""
    if not m:
        return ""
    checked = str(m.get("checked_on") or "")[:10]
    if flagged_since and flagged_since[:10] > checked:
        return ""
    if not checked or checked < (today - timedelta(days=MEMO_MAX_DAYS)).isoformat():
        return ""
    if m.get("page_hash") and c.get("detail_hash") and m["page_hash"] != c["detail_hash"]:
        return ""
    return f"checked {checked} ({m.get('decision') or '?'}), page unchanged"


def record_check(sb, ev: dict, rec: dict, run_id: str, today: Optional[date] = None) -> bool:
    """Go-live only (the runner calls it with --apply): remember this check so the event is not read again until its page
    changes. Service-only table, never a conference / price write."""
    today = today or date.today()
    steps = rec.get("steps") or [{}]
    row = {"conference_id": ev["id"], "source_id": ev["source_id"], "checked_on": today.isoformat(),
           "page_hash": ev.get("detail_hash"), "decision": str(rec.get("decision") or "")[:40],
           "haiku_status": str(steps[-1].get("status") or "")[:40] or None, "usd": round(float(rec.get("usd") or 0), 5),
           "run_id": str(run_id)[:60]}
    try:
        sb.table(MEMO_TABLE).upsert(row, on_conflict="conference_id").execute()
        return True
    except Exception as e:  # noqa: BLE001
        print(f"haiku memo not written for {ev['id']}: {type(e).__name__}")
        return False


def select_candidates(sb, today: Optional[date] = None, sources: Optional[Iterable[int]] = None,
                      ids: Optional[Iterable[int]] = None, memo: Optional[Dict[int, dict]] = None,
                      skipped: Optional[Dict[int, str]] = None) -> List[dict]:
    """The Sunday list: live events whose NIGHTLY result needs Haiku, each with its reasons and mode ('browse' or
    'mapped_first'), most urgent first. Signals: an open admin pricing flag; the nightly pricing flag (nothing proven or
    stored prices kept unconfirmed) - 'failing' when open FAILING_NIGHTS+ nights, else 'unproven' when raised in the last
    UNPROVEN_DAYS; a copied fee table; non-ticket rows; problem sources. Left out: no-price sources (unless flagged) and
    events Haiku already checked whose page is unchanged (memo, see memo_skip; `skipped` gets id -> why). `ids` = a
    hand-picked list: those events are read whatever the signals say (reason 'asked' when none) and the memo is ignored."""
    import fee_rules
    today = today or date.today()
    want_ids = {int(x) for x in ids} if ids else None
    srcs = {s["id"]: s for s in _rows(sb.table("scraper_sources").select("*").eq("active", True))}
    want = set(int(x) for x in sources) if sources else None
    confs = [c for c in _rows(sb.table("conferences").select(
        "id,source_id,conference_name,start_date,end_date,event_format,source_url,organiser_url,booking_url,detail_hash")
        .eq("archived", False))
        if c["source_id"] in srcs and (want is None or c["source_id"] in want)
        and (want_ids is None or c["id"] in want_ids)
        and c["source_id"] not in (40, 1000)
        and (not c.get("start_date") or c["start_date"] >= today.isoformat())]
    ids_live = {c["id"] for c in confs}
    tiers: Dict[int, List[dict]] = defaultdict(list)
    for t in _rows(sb.table("pricing_tiers").select("conference_id,tier_label,price_gbp,currency")):
        if t["conference_id"] in ids_live:
            tiers[t["conference_id"]].append(t)
    reasons: Dict[int, List[str]] = defaultdict(list)
    flagged_on: Dict[int, str] = {}
    # admin flags that tick pricing (an event, or a whole society)
    try:
        for f in _rows(sb.table("event_flags").select("conference_id,society,fields,status,created_at").eq("status", "open")):
            if "pricing" not in (f.get("fields") or []):
                continue
            hit = ([f["conference_id"]] if f.get("conference_id") in ids_live else
                   [c["id"] for c in confs if f.get("society") and (srcs[c["source_id"]].get("society") or "") == f["society"]])
            for i in hit:
                reasons[i].append("flagged")
                flagged_on[i] = max(flagged_on.get(i, ""), str(f.get("created_at") or "9999"))
    except Exception:  # noqa: BLE001 - no flags table: no flag reason
        pass
    # the nightly pricing flag: nothing proven / stored prices kept unconfirmed (Haiku's own flag is not a new signal)
    try:
        cutoff = (today - timedelta(days=FAILING_NIGHTS)).isoformat()
        recent = (today - timedelta(days=UNPROVEN_DAYS)).isoformat()
        for f in _rows(sb.table("contract_flags").select(
                "conference_id,field,reason_code,first_flagged_on,last_flagged_on").eq("field", "pricing_tiers")):
            if f["conference_id"] not in ids_live or f.get("reason_code") == "haiku_unproven":
                continue
            if str(f["last_flagged_on"]) < recent:
                continue
            reasons[f["conference_id"]].append("failing" if str(f["first_flagged_on"]) <= cutoff else "unproven")
    except Exception:  # noqa: BLE001
        pass
    # a copied fee table: one set of amounts on 3+ differently named events of a source
    sig: Dict[Tuple[int, tuple], set] = defaultdict(set)
    for c in confs:
        a = _amounts(tiers.get(c["id"], []))
        if a and len(a) >= 2:
            sig[(c["source_id"], tuple(sorted(a.elements())))].add(c["id"])
    names = {c["id"]: re.sub(r"\W+", " ", (c.get("conference_name") or "").lower()).strip() for c in confs}
    for (_sid, _s), group in sig.items():
        if len({names[i] for i in group}) >= COPIED_MIN_EVENTS:
            for i in group:
                reasons[i].append("copied")
    for c in confs:
        st = tiers.get(c["id"], [])
        if any(fee_rules.deny_reason(str(t.get("tier_label") or ""), amount=float(t.get("price_gbp") or 0))
               for t in st if t.get("price_gbp") is not None):
            reasons[c["id"]].append("non_ticket")
        if c["source_id"] in PROBLEM_SOURCES:
            reasons[c["id"]].append("problem")
    memo = memo or {}
    out = []
    for c in confs:
        if c["source_id"] in HAIKU_SKIP_SOURCES or c["id"] in HAIKU_SKIP_EVENTS:
            if skipped is not None:
                skipped[c["id"]] = "haiku_skip"
            continue
        rs = sorted(set(reasons.get(c["id"], [])), key=REASON_ORDER.index)
        if want_ids is None:
            if not rs:
                continue
            if c["source_id"] in NO_PRICE_SOURCES and "flagged" not in rs:
                continue
            why = memo_skip(c, memo.get(c["id"]), today, flagged_on.get(c["id"]))
            if why:
                if skipped is not None:
                    skipped[c["id"]] = why
                continue
        rs = rs or ["asked"]
        s = srcs[c["source_id"]]
        out.append({**c, "reasons": rs, "mode": "browse" if BROWSE_REASONS & set(rs) else "mapped_first",
                    "society": s.get("society"), "stored": tiers.get(c["id"], [])})
    out.sort(key=lambda e: (REASON_ORDER.index(e["reasons"][0]), e.get("start_date") or "9999"))
    return out


# ------------------------------------------------------------------------------------------------------------- save
APPLY_ENV = "HAIKU_PRICING_APPLY"          # must equal APPLY_OK: set only at go-live, after Rai's typed OK
APPLY_OK = "rai-approved"


def apply_allowed() -> bool:
    return os.environ.get(APPLY_ENV, "") == APPLY_OK


def save(ev: dict, g: GateResult) -> Dict[str, Any]:
    """Go-live step: write one gate decision through database.py (the single writer; contract, quarantine copies and the
    source's mass-change brake all apply). would_save / would_replace -> replace_pricing_tiers with the gate's evidence
    (a Haiku read counts like a complete pricing-map read; fewer prices than stored never replaces); would_remove ->
    the stored set is taken off (each tier copied to quarantine first, restorable); keep_flag -> a pricing contract flag
    for a person (stored prices untouched); same / nothing -> no write."""
    if not apply_allowed():
        raise RuntimeError("saving Haiku prices is not switched on (go-live step, Rai's OK)")
    import database
    sid = ev.get("source_id")
    ctx = database.tool_context("haiku_pricing", sid, corpus=list(g.corpus or []),
                                identity_titles=[t for t in (ev.get("conference_name"),) if t])
    conf = {k: ev.get(k) for k in ("id", "source_id", "conference_name", "start_date", "end_date", "source_url",
                                   "event_format", "organiser_url", "booking_url")}
    if g.decision in ("would_save", "would_replace"):
        return database.replace_pricing_tiers(ev["id"], list(g.tiers), ctx=ctx, conf=conf, map_owned=True, map_ai=True)
    if g.decision == "would_remove":
        return database.replace_pricing_tiers(ev["id"], [], ctx=ctx, conf=conf, map_owned=True, map_none=True)
    if g.decision == "keep_flag":
        ok = database.record_contract_flag(ctx, ev["id"], database.PRICING_FLAG_FIELD, "haiku_unproven",
                                           "; ".join(g.notes)[:500], None, sid)
        return {"flagged": int(bool(ok))}
    return {}
