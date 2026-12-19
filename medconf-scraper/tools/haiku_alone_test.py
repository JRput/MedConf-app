"""Haiku-alone pricing test (Rai, 19 Dec 2026). TEST BRANCH ONLY, never merged. READ-ONLY: reads events and stored
prices from the database, lets Claude Haiku 5.5 find each event's ticket prices on the web by itself, and writes a
results file. Nothing is saved to MedConf and no switch changes.

Haiku starts at the event's own page and may open any page with Anthropic's web fetch tool (pages are opened by
Anthropic's servers; PDFs included), open a page in a real browser here (pages that need JavaScript), and search the
web as a last resort. Every price must come with the page address and the exact line copied from it; the script
checks that line against the text Haiku was actually given for that page.

Hard stop: after every reply the cost is added up from the reply's own usage figures (tokens at Haiku's prices, $0.01
per web search, web fetch has no extra charge). Before every new request the total is checked; at STOP_AT_USD the run
stops and keeps what it has. Per event: at most 8 pages (web fetch + browser), about 20K tokens each, 3 searches.

  python -m tools.haiku_alone_test --mode trial --out reports/haiku_alone      # 10 events
  python -m tools.haiku_alone_test --mode full --out reports/haiku_alone       # all events (+ 20 repeats)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

MODEL = "claude-haiku-5-5"
# Haiku 5.5 prices (USD per token); a request whose prompt is over 100K tokens is charged the long-context rate
IN_USD, OUT_USD = 0.10 / 1e6, 0.50 / 1e6
IN_LONG_USD, OUT_LONG_USD = 0.50 / 1e6, 2.50 / 1e6
CACHE_READ_FACTOR, CACHE_WRITE_FACTOR = 0.1, 1.25
SEARCH_USD = 0.01
STOP_AT_USD = float(os.environ.get("HAIKU_TEST_STOP_AT_USD", "4.50"))
MAX_PAGES, MAX_SEARCHES, PAGE_TOKENS = 8, 3, 20_000
MAX_ROUNDS = 12
BROWSER_TEXT_CHARS = 60_000
N_CONTROLS, N_REPEATS, N_TRIAL = 20, 20, 10

HERE = os.path.dirname(os.path.abspath(__file__))
EVENTS_FILE = os.path.join(HERE, "haiku_alone", "events.json")

PROMPT = """You are checking the registration prices for ONE event for a medical conference directory.

Event: {name}
Dates: {dates}
Format: {fmt}
Organiser: {society} ({site})
Event page: {url}

HOW TO LOOK
1. Open the event page and read all of it, including tabs and drop-down sections (Registration, Fees, Pricing, Tickets, Book).
2. If the prices are missing or incomplete there, open the organiser's links about registration, fees, pricing, tickets or booking: sub-pages on the same site, the official booking site (for example Eventbrite or a congress booking platform), and fee PDFs or registration brochures.
3. If a page looks empty or unfinished because it needs a browser, open it with the open_in_browser tool.
4. Only if none of that finds the prices, search the web for the organiser's own or official booking page. Never use listing sites, resellers, news items or old copies.
5. You may open at most {max_pages} pages in total, so choose the links most likely to show prices.

CHECK IT IS THIS EVENT
Same name, same year and dates, and the same date when a course runs several times. Ignore prices for other years, other courses on the same booking site, and packages for other events.

GIVE EVERY PRICE AS ITS OWN ROW
- each category the page names: member, non-member, fellow, consultant, trainee or registrar, SAS, nurse or allied health, student, retired, low/middle-income country, group;
- each rate period: early bird, standard, late, on-site, with the deadline date if shown;
- each format: in person, online/virtual, hybrid, on demand;
- each length: full event, one day (say which day), half day, single session;
- a course on several dates at different prices: one row per date;
- a free ticket: amount 0, with the word printed ("Free", "No charge");
- a ticket that includes membership or lunch is still a ticket;
- a "from" price or a price range: give it as printed and set "range": true;
- prices shown in two currencies: give the one the page says you pay in;
- when the page shows a current price AND a later or full price for the same ticket (for example "$1,495 $2,995", or a crossed-out price), give each as its own row with its rate period ("current", "full rate").

VAT
If both figures are shown (for example "£295 + VAT (£354)"), give the price INCLUDING VAT. If it says "+ VAT" with no total, give the amount and set "vat": "plus VAT". Never work out VAT or convert a currency yourself.

LEAVE OUT
Hotels and accommodation; dinners and social events; accompanying persons, spouses and guests' social programmes; exhibitor, sponsor and advertising packages; press, media and influencer passes; free passes that need an application or approval (for example "Provider & Payer Connect"); membership fees on their own; refunds, cancellation or admin charges, booking or card fees; deposits; instalments or payment plans (give the full price once, not each instalment); travel grants and bursaries; exam fees; charges paid by course centres; optional extras and workshops sold separately (lunch, pre-conference or cadaver workshops), unless the event itself IS that workshop or course; donations; prices for other events or years.

ANSWER
When you have finished, reply with ONLY this JSON (no other text):
{{"status": "prices" | "none_published" | "sign_in_needed" | "could_not_open",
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
If no price is published, or it is behind a sign-in, say so in status/reason with the page where you saw that, and give "tiers": []. Never guess."""

BROWSER_TOOL = {
    "name": "open_in_browser",
    "description": ("Open a web page in a real browser (runs JavaScript) and return its visible text and links. Use it "
                    "only when a page opened with web_fetch looks empty or unfinished because it needs a browser."),
    "input_schema": {"type": "object", "properties": {"url": {"type": "string", "description": "full https address"}},
                     "required": ["url"], "additionalProperties": False},
}


class Budget:
    def __init__(self, stop_at: float):
        self.stop_at, self.usd, self.calls = stop_at, 0.0, 0
        self.tokens_in = self.tokens_out = self.searches = self.fetches = 0

    def add(self, usage) -> float:
        g = lambda k: int(getattr(usage, k, 0) or 0)  # noqa: E731
        tin, tout = g("input_tokens"), g("output_tokens")
        cr, cw = g("cache_read_input_tokens"), g("cache_creation_input_tokens")
        stu = getattr(usage, "server_tool_use", None)
        searches = int(getattr(stu, "web_search_requests", 0) or 0) if stu else 0
        fetches = int(getattr(stu, "web_fetch_requests", 0) or 0) if stu else 0
        long_ctx = (tin + cr + cw) > 100_000
        rin, rout = (IN_LONG_USD, OUT_LONG_USD) if long_ctx else (IN_USD, OUT_USD)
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
    pass


_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def _redact(s: str) -> str:
    return _EMAIL.sub("redacted@example.invalid", s or "")


def _squash(s: str) -> str:
    s = (s or "").replace("\u00a0", " ").replace("\u2009", " ").replace("\u202f", " ")
    return re.sub(r"\s+", " ", s).strip().lower()


def _text_of_block_content(c) -> str:
    """The text Haiku was given for one web_fetch result (plain text or PDF title only)."""
    try:
        if getattr(c, "type", "") == "web_fetch_result":
            doc = getattr(c, "content", None)
            src = getattr(doc, "source", None)
            data = getattr(src, "data", None)
            if getattr(src, "type", "") == "text" and isinstance(data, str):
                return data
            return ""                                   # PDF (base64) - quote checked as 'pdf'
    except Exception:  # noqa: BLE001
        pass
    return ""


def _fetch_results(content_blocks) -> List[Dict[str, Any]]:
    out = []
    for b in content_blocks:
        if getattr(b, "type", "") == "web_fetch_tool_result":
            c = getattr(b, "content", None)
            url = getattr(c, "url", None) or ""
            err = getattr(c, "error_code", None)
            doc = getattr(c, "content", None)
            src = getattr(doc, "source", None)
            out.append({"url": url, "error": err, "kind": "pdf" if getattr(src, "type", "") == "base64" else "text",
                        "text": _text_of_block_content(c)})
    return out


class Browser:
    def __init__(self):
        self._pw = self._browser = None

    def text(self, url: str) -> str:
        import safe_fetch
        try:
            safe_fetch.check_url_safe(url)
        except Exception as e:  # noqa: BLE001
            return f"REFUSED: {e}"
        if self._browser is None:
            from playwright.sync_api import sync_playwright
            self._pw = sync_playwright().start()
            self._browser = self._pw.chromium.launch()
        ctx = self._browser.new_context()
        try:
            p = ctx.new_page()
            p.goto(url, wait_until="domcontentloaded", timeout=45_000)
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
                return f"REFUSED after redirect: {e}"
            links = p.eval_on_selector_all(
                "a[href]", "els => els.slice(0, 400).map(e => [e.innerText.trim().slice(0, 80), e.href])")
            seen, lines = set(), []
            for t, h in links:
                if h.startswith("http") and h not in seen:
                    seen.add(h)
                    lines.append(f"- {t or '(no text)'}: {h}")
                if len(lines) >= 150:
                    break
            return (f"PAGE: {p.url}\n\nTEXT:\n{last[:BROWSER_TEXT_CHARS]}\n\nLINKS:\n" + "\n".join(lines))
        except Exception as e:  # noqa: BLE001
            return f"COULD NOT OPEN: {type(e).__name__}: {str(e)[:200]}"
        finally:
            try:
                ctx.close()
            except Exception:  # noqa: BLE001
                pass

    def close(self):
        try:
            if self._browser is not None:
                self._browser.close()
            if self._pw is not None:
                self._pw.stop()
        except Exception:  # noqa: BLE001
            pass


def _final_json(text: str) -> Optional[dict]:
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:  # noqa: BLE001
        return None


def read_event(client, ev: dict, budget: Budget, browser: Browser) -> dict:
    """One event, Haiku alone. Returns the answer, the pages it opened and the cost."""
    site = ""
    try:
        site = urlparse(ev.get("source_url") or "").netloc
    except Exception:  # noqa: BLE001
        pass
    dates = ev.get("start_date") or "date unknown"
    if ev.get("end_date") and ev.get("end_date") != ev.get("start_date"):
        dates += f" to {ev['end_date']}"
    prompt = PROMPT.format(name=ev.get("conference_name") or "?", dates=dates, fmt=ev.get("event_format") or "not stated",
                           society=ev.get("society") or "?", site=site or "?", url=ev.get("source_url") or "?",
                           max_pages=MAX_PAGES)
    tools = [
        {"type": "web_fetch_20250910", "name": "web_fetch", "max_uses": MAX_PAGES, "max_content_tokens": PAGE_TOKENS},
        {"type": "web_search_20250305", "name": "web_search", "max_uses": MAX_SEARCHES},
        BROWSER_TOOL,
    ]
    messages: List[dict] = [{"role": "user", "content": prompt}]
    pages: List[dict] = []
    browser_pages = 0
    t0, usd0 = time.monotonic(), budget.usd
    final_text, stop = "", None
    for _round in range(MAX_ROUNDS):
        if budget.exhausted():
            raise StopRun(f"budget reached: ${budget.usd:.2f}")
        # streamed: the SDK refuses a long non-streamed request (max_tokens 24000 for big fee tables)
        with client.messages.stream(model=MODEL, max_tokens=24000, tools=tools, messages=messages,
                                    output_config={"effort": "low"}) as stream:
            r = stream.get_final_message()
        budget.add(r.usage)
        pages.extend(_fetch_results(r.content))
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
                if len(pages) >= MAX_PAGES:
                    txt = "REFUSED: page limit reached; answer with what you have."
                else:
                    browser_pages += 1
                    txt = browser.text(url)
                    pages.append({"url": url, "error": None, "kind": "browser", "text": txt})
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": txt})
            if not results:
                break
            messages.append({"role": "user", "content": results})
            continue
        final_text = "".join(getattr(b, "text", "") for b in r.content if getattr(b, "type", "") == "text")
        break
    answer = _final_json(final_text)
    return {"answer": answer, "raw_tail": _redact(final_text[-1500:]) if answer is None else "", "stop": stop,
            "pages": pages, "seconds": round(time.monotonic() - t0, 1), "usd": round(budget.usd - usd0, 5)}


def _loose(s: str) -> str:
    """Text for a forgiving quote check: lower case, letters and digits only (table bars, dots, commas, spaces and
    currency symbols dropped), so "| Member | £495 |" matches "Member £495" and "€ 1.220" matches "€1.220"."""
    return re.sub(r"[^a-z0-9]", "", _squash(s))


def _rules_refuse(label: str, quote: str, amount) -> str:
    """The live non-ticket rules (fee_rules.deny_reason) on the row's label (and the label plus its quote): '' = kept."""
    try:
        import fee_rules
        amt = float(amount) if amount is not None else None
        for text in (label, f"{label} {quote}"):
            r = fee_rules.deny_reason(text or "", amount=amt)
            if r:
                return f"{r[0]}: {r[1]}"
    except Exception:  # noqa: BLE001
        return ""
    return ""


def check_rows(answer: Optional[dict], pages: List[dict], organiser_hosts: List[str]) -> List[dict]:
    """Each price: is its quote on the page it names (as Haiku got it), is the amount in the quote, which site."""
    out = []
    by_url = {}
    for p in pages:
        by_url.setdefault((p.get("url") or "").rstrip("/"), []).append(p)
    all_text = _squash(" ".join(p.get("text") or "" for p in pages))
    for t in (answer or {}).get("tiers") or []:
        if not isinstance(t, dict):
            continue
        url = str(t.get("page") or "").rstrip("/")
        quote, amt = _squash(str(t.get("quote") or "")), _squash(str(t.get("amount_text") or ""))
        got = by_url.get(url, [])
        if any(p.get("kind") == "pdf" for p in got):
            quote_ok = "pdf (not checkable here)"
        elif got:
            txt = _loose(" ".join(p.get("text") or "" for p in got))
            lq = _loose(quote)
            quote_ok = "yes" if lq and lq in txt else ("elsewhere" if lq and lq in _loose(all_text) else "no")
        else:
            lq = _loose(quote)
            quote_ok = "elsewhere" if lq and lq in _loose(all_text) else "page not opened"
        host = urlparse(url).netloc.lower()
        out.append({**{k: t.get(k) for k in ("label", "amount_text", "currency", "amount", "vat", "range",
                                               "early_bird_deadline", "page")},
                    "quote": _redact(str(t.get("quote") or ""))[:300],
                    "quote_on_page": quote_ok,
                    "refused_by_rules": _rules_refuse(str(t.get("label") or ""), str(t.get("quote") or ""), t.get("amount")),
                    "amount_in_quote": bool(amt) and amt.replace(" ", "") in quote.replace(" ", ""),
                    "site": "organiser" if any(host.endswith(h) for h in organiser_hosts if h) else "other"})
    return out


def _sb():
    from supabase import create_client
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])


def load_events(mode: str) -> List[dict]:
    spec = json.load(open(EVENTS_FILE, encoding="utf-8"))
    sb = _sb()
    listed = spec["events"]
    exclude = set(spec["wrong_or_unclear_ids"]) | set(spec.get("unclear_sample_ids") or []) | {e["id"] for e in listed}
    cols = "id,source_id,conference_name,start_date,end_date,event_format,source_url,organiser_url,booking_url,archived"
    # controls: priced live events from the same 22 sources, not listed wrong or unclear (checked right on 19 Dec)
    sources = sorted({e["source_id"] for e in listed if e["group"] == "problem"})
    controls = []
    per_source = max(1, -(-N_CONTROLS // len(sources)))
    for sid in sources:
        rows = (sb.table("conferences").select("id").eq("source_id", sid).eq("archived", False)
                .order("start_date").limit(60).execute().data or [])
        ids = [r["id"] for r in rows if r["id"] not in exclude]
        if not ids:
            continue
        priced = {t["conference_id"] for t in (sb.table("pricing_tiers").select("conference_id")
                                               .in_("conference_id", ids).execute().data or [])}
        for i in [x for x in ids if x in priced][:per_source]:
            controls.append({"id": i, "source_id": sid, "group": "control",
                             "truth_note": "stored prices checked right on the organiser page (Mac, 19 Dec)"})
    controls = controls[:N_CONTROLS]
    allev = listed + controls
    ids = [e["id"] for e in allev]
    rows = {r["id"]: r for r in (sb.table("conferences").select(cols).in_("id", ids).execute().data or [])}
    srcs = {r["id"]: r for r in (sb.table("scraper_sources").select("*")
                                 .in_("id", sorted({e["source_id"] for e in allev})).execute().data or [])}
    tiers: Dict[int, list] = {}
    for t in (sb.table("pricing_tiers").select("conference_id,tier_label,price_gbp,currency")
              .in_("conference_id", ids).execute().data or []):
        tiers.setdefault(t["conference_id"], []).append([t["tier_label"], t["price_gbp"], t["currency"]])
    out = []
    for e in allev:
        r = rows.get(e["id"])
        if not r:
            continue
        s = srcs.get(e["source_id"]) or {}
        out.append({**e, **r, "society": s.get("society") or s.get("name") or s.get("source_name"),
                    "source_name": s.get("name") or s.get("source_name") or s.get("society"),
                    "base_url": s.get("base_url") or s.get("url"), "stored": tiers.get(e["id"], [])})
    pick, seen = [], set()
    for e in out:                           # the trial: 10 events spread over different sources and groups
        key = (e["group"], e["source_id"])
        if key not in seen and len(pick) < N_TRIAL:
            seen.add(key)
            pick.append(e)
    if mode == "trial":
        return pick
    return pick + [e for e in out if e not in pick]


def _hosts(ev: dict) -> List[str]:
    hs = []
    for u in (ev.get("source_url"), ev.get("organiser_url"), ev.get("booking_url"), ev.get("base_url")):
        h = urlparse(u or "").netloc.lower()
        if h.startswith("www."):
            h = h[4:]
        if h:
            hs.append(h)
    return sorted(set(hs))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("trial", "full", "ids"), required=True)  # full = trial first, then the rest if on budget
    ap.add_argument("--out", required=True)
    ap.add_argument("--ids", default="", help="--mode ids: comma-separated conference ids (re-run of chosen events)")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    import anthropic
    client = anthropic.Anthropic(max_retries=3)
    budget = Budget(STOP_AT_USD)
    browser = Browser()
    events = load_events("full" if a.mode == "ids" else a.mode)
    if a.mode == "ids":
        want = [int(x) for x in a.ids.split(",") if x.strip()]
        events = [e for i in want for e in events if e["id"] == i]
    plan = [(e, 1) for e in events]
    if a.mode == "full":
        plan += [(e, 2) for e in events[:: max(1, len(events) // N_REPEATS)][:N_REPEATS]]
    print(f"Haiku-alone test ({a.mode}): {len(events)} events, {len(plan)} reads, stop at ${STOP_AT_USD:.2f}", flush=True)
    path = os.path.join(a.out, f"{a.mode}_results.jsonl")
    stopped = ""
    with open(path, "w", encoding="utf-8") as f:
        for n, (ev, run) in enumerate(plan, 1):
            if a.mode == "full" and n == N_TRIAL + 1:
                per_read = budget.usd / N_TRIAL
                projected = budget.usd + per_read * (len(plan) - N_TRIAL)
                print(f"TRIAL DONE: {N_TRIAL} reads cost ${budget.usd:.3f} (${per_read:.4f} each); "
                      f"projected total ${projected:.2f}", flush=True)
                if projected > STOP_AT_USD:
                    stopped = f"stopped after the trial: projected ${projected:.2f} is over ${STOP_AT_USD:.2f}"
                    break
            if budget.exhausted():
                stopped = f"stopped before read {n}: total ${budget.usd:.2f}"
                break
            try:
                res = read_event(client, ev, budget, browser)
            except StopRun as e:
                stopped = f"stopped during read {n}: {e}"
                break
            except Exception as e:  # noqa: BLE001
                res = {"answer": None, "error": f"{type(e).__name__}: {str(e)[:200]}", "pages": [], "seconds": 0,
                       "usd": 0}
            rows = check_rows(res.get("answer"), res.get("pages") or [], _hosts(ev))
            rec = {"id": ev["id"], "run": run, "group": ev["group"], "source_id": ev["source_id"],
                   "source": ev.get("source_name"), "event": ev.get("conference_name"), "url": ev.get("source_url"),
                   "truth_note": ev.get("truth_note"), "stored": ev.get("stored"),
                   "status": (res.get("answer") or {}).get("status"),
                   "reason": _redact(str((res.get("answer") or {}).get("reason") or ""))[:300],
                   "tiers": rows, "pages_opened": [{"url": p.get("url"), "kind": p.get("kind"), "error": p.get("error")}
                                                   for p in res.get("pages") or []],
                   "stop": res.get("stop"), "error": res.get("error"), "raw_tail": res.get("raw_tail"),
                   "seconds": res.get("seconds"), "usd": res.get("usd")}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            print(f"[{n}/{len(plan)}] {ev['id']} run {run} {rec['status']} {len(rows)} price(s) "
                  f"{rec['seconds']}s ${rec['usd']:.4f} total ${budget.usd:.3f}", flush=True)
    browser.close()
    done = sum(1 for _ in open(path, encoding="utf-8"))
    summary = {"mode": a.mode, "reads_done": done, "reads_planned": len(plan),
               "usd_total": round(budget.usd, 4), "api_calls": budget.calls, "tokens_in": budget.tokens_in,
               "tokens_out": budget.tokens_out, "web_searches": budget.searches, "web_fetches": budget.fetches,
               "stopped": stopped}
    json.dump(summary, open(os.path.join(a.out, f"{a.mode}_summary.json"), "w"), indent=1)
    print("SUMMARY " + json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
