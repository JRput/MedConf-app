"""Structured-data census (Brief F7): which active sources publish machine-readable event data that their
extractor ignores?

For every ACTIVE source in `scraper_sources` it probes (read-only database, polite network):
  * robots.txt via `robots_gate` (a disallowed probe is recorded as refused, never fetched);
  * the listing page: <link rel=alternate> RSS / Atom / iCal, the `api.w.org` REST root, JSON-LD Events;
  * WordPress REST (`/wp-json/wp/v2/types` + event-like custom post types, first 100 items of each);
  * The Events Calendar (`/wp-json/tribe/events/v1/events`), first page;
  * the YourMembership RSS path (`/resource/rss/events.rss`) for YourMembership sites;
  * JSON-LD Event on up to 2 stored live event pages (`conferences.source_url` / `booking_url`);
  * whether the extractor (and its bases) already uses wp-json / ld+json / tribe / rss / ical / an API (AST string
    literals only: docstrings and comments do not count).
A page behind a bot challenge is recorded as `blocked` and left alone: no workaround, no retry, and nothing but the
YourMembership feed path is tried on that host.

Politeness: <= 1 request/second per host (`extractors.structured`), explicit timeouts, `--max-minutes` wall-clock cap
(the run stops cleanly and marks `capped`), resumable output (one JSON file, saved after every source; a re-run
skips sources already probed unless `--force`). Hosts listed in an extractor's FORBIDDEN_HOSTS are never fetched.

  ./.venv/bin/python -m tools.structured_census                 # probe all active sources (resumes)
  ./.venv/bin/python -m tools.structured_census --only 53,159   # selected ids
  ./.venv/bin/python -m tools.structured_census --compare 53,159,160   # 20-row field-by-field vs stored rows
  ./.venv/bin/python -m tools.structured_census --report-only   # rewrite the .md from the .json

Writes reports/accuracy/structured_census.{json,md}. Never writes to the database.
"""
from __future__ import annotations

import argparse
import ast
import datetime as dt
import inspect
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent          # medconf-scraper/
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv  # noqa: E402

load_dotenv(ROOT / ".env")

import robots_gate  # noqa: E402
from extractors import EXTRACTOR_REGISTRY, structured as st  # noqa: E402

REPORT_DIR = ROOT.parent / "reports" / "accuracy"
JSON_PATH = REPORT_DIR / "structured_census.json"
MD_PATH = REPORT_DIR / "structured_census.md"

_SKIP_MODULES = {"extractors.base", "extractors.fallback", "extractors.http_fetch", "extractors.structured"}
_USE_PATTERNS = {
    "wp_json": re.compile(r"wp-json|wp/v2|rest_route"),
    "jsonld": re.compile(r"ld\+json|json-?ld|application/ld", re.I),
    "tribe": re.compile(r"tribe/events|tribe_events|tribe-events", re.I),
    "rss": re.compile(r"\.rss|/rss|rss\+xml|/feed/?|atom\+xml", re.I),
    "ical": re.compile(r"\.ics\b|\bical\b|[?&]ical=|text/calendar|webcal", re.I),
    "api": re.compile(r"/api/|graphql|_next/data|__NUXT|\.json\b|admin-ajax|odata", re.I),
}
# Extractors whose string literals show an API but only for a side task, checked by hand (the grep cannot tell):
# {source_id: {kind: why it does not count as "the extractor reads this for listing/detail"}}.
PARTIAL_USE: Dict[int, Dict[str, str]] = {
    53: {"wp_rest": "wp-json events/pages are read only by description_page_text (description rewrite); listing and detail still come from HTML"},
}


# ── extractor usage (AST string literals, docstrings excluded) ───────────────

def _code_literals(source: str) -> List[str]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    doc_ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
                    and isinstance(body[0].value.value, str):
                doc_ids.add(id(body[0].value))
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in doc_ids:
            out.append(node.value)
    return out


def extractor_usage(source_id: int) -> dict:
    cls = EXTRACTOR_REGISTRY.get(source_id)
    if cls is None:
        return {"class": None, "modules": [], "uses": {}, "evidence": {}, "forbidden_hosts": [], "fallback": True}
    mods, seen = [], set()
    for k in inspect.getmro(cls):
        m = getattr(k, "__module__", "")
        if m.startswith("extractors.") and m not in _SKIP_MODULES and m not in seen:
            seen.add(m)
            mods.append(m)
    uses = {k: False for k in _USE_PATTERNS}
    evidence: Dict[str, List[str]] = defaultdict(list)
    for m in mods:
        try:
            src = inspect.getsource(sys.modules[m])
        except (OSError, TypeError, KeyError):
            continue
        for lit in _code_literals(src):
            for key, rx in _USE_PATTERNS.items():
                if rx.search(lit):
                    uses[key] = True
                    if len(evidence[key]) < 2:
                        evidence[key].append(f"{m.split('.')[-1]}: {lit.strip()[:80]!r}")
    return {"class": cls.__name__, "modules": mods, "uses": uses, "evidence": dict(evidence),
            "forbidden_hosts": list(getattr(cls, "FORBIDDEN_HOSTS", ()) or ()), "fallback": False}


# ── database (read-only) ────────────────────────────────────────────────────

def _client():
    import supabase
    return supabase.create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])


def load_sources(client) -> List[dict]:
    return client.table("scraper_sources").select("id,source_name,base_url,society,default_event_type") \
        .eq("active", True).order("id").execute().data


def load_live_rows(client) -> Dict[int, List[dict]]:
    rows: Dict[int, List[dict]] = defaultdict(list)
    start = 0
    while True:
        chunk = client.table("conferences").select(
            "id,source_id,conference_name,start_date,end_date,venue_name,city,country,event_format,source_url,booking_url,"
            "organiser_url,description,event_type").eq("archived", False).order("id").range(start, start + 999).execute().data
        for r in chunk:
            rows[r["source_id"]].append(r)
        if len(chunk) < 1000:
            break
        start += 1000
    return rows


def load_tiers(client, conference_ids: List[int]) -> Dict[int, List[dict]]:
    out: Dict[int, List[dict]] = defaultdict(list)
    for i in range(0, len(conference_ids), 150):
        part = conference_ids[i:i + 150]
        data = client.table("pricing_tiers").select("conference_id,tier_label,price_gbp,currency,is_early_bird") \
            .in_("conference_id", part).execute().data
        for t in data:
            out[t["conference_id"]].append(t)
    return out


# ── probing ─────────────────────────────────────────────────────────────────

def _host(u: str) -> str:
    return (urlparse(u).hostname or "").lower()


def _origin(u: str) -> str:
    p = urlparse(u)
    return f"{p.scheme}://{p.netloc}"


def _stats(events: List[dict]) -> dict:
    today = dt.date.today().isoformat()
    n = len(events)
    f = lambda k: sum(1 for e in events if e.get(k))   # noqa: E731
    return {"count": n, "with_start": f("start_date"), "future": sum(1 for e in events if (e.get("end_date") or e.get("start_date") or "") >= today),
            "with_end": f("end_date"), "with_venue": f("venue"), "with_city": f("city"), "with_country": f("country"),
            "with_offers": f("offers"), "with_description": f("description"), "with_url": f("url"),
            "sample_titles": [e["title"] for e in events[:3] if e.get("title")]}


def _extra_hosts(base_url: str, rows: List[dict]) -> List[str]:
    """Hosts (other than base) carrying >= 30 % of the source's live event URLs (max 1)."""
    base = _host(base_url)
    c = Counter(_host(r["source_url"]) for r in rows if r.get("source_url"))
    n = sum(c.values()) or 1
    return [h for h, k in c.most_common(3) if h and h != base and k / n >= 0.3][:1]


def _looks_yourmembership(html: str, cls_name: Optional[str], modules: List[str]) -> bool:
    return bool(re.search(r"ymaws\.com|YourMembership|event_list\.asp", html or "")) or "community_calendar" in " ".join(modules)


def probe_source(src: dict, rows: List[dict], fetcher: st.Fetcher) -> dict:
    sid = src["id"]
    use = extractor_usage(sid)
    rec: Dict[str, Any] = {"id": sid, "name": src["source_name"], "society": src.get("society"), "base_url": src["base_url"],
                           "live_rows": len(rows), "extractor": use, "notes": [], "probed_at": dt.datetime.utcnow().isoformat() + "Z"}
    f = st.Fetcher(forbidden_hosts=tuple(use["forbidden_hosts"]), check_robots=True, timeout=fetcher.timeout)
    host = _host(src["base_url"])
    rec["hosts"] = [host]
    if st._is_forbidden(src["base_url"], tuple(use["forbidden_hosts"])):
        rec["notes"].append("host forbidden by extractor/terms: not fetched")
        rec["skipped"] = "forbidden_host"
        return rec
    tried: List[dict] = []
    # listing page
    page = f.get(src["base_url"], st._ACCEPT_HTML)
    rec["page"] = {"url": src["base_url"], "status": page.status, "blocked": page.blocked, "refused": page.refused,
                   "error": page.error}
    html = page.text if page.status == 200 and not page.blocked else ""
    blocked = page.blocked
    alts = st.find_alternates(html, src["base_url"]) if html else {"rss": [], "atom": [], "ical": [], "rest_root": []}
    rec["page"]["alternates"] = {k: v[:4] for k, v in alts.items()}
    ld_listing = st.parse_jsonld_events(html, src["base_url"]) if html else []
    rec["jsonld_listing"] = _stats(ld_listing)

    # WP REST + tribe (skipped on a challenged host: nothing is probed there but the YourMembership feed path)
    rec["wp_rest"] = {"present": False}
    rec["tribe"] = {"present": False}
    api_open = not blocked and not page.refused
    if blocked and not page.refused:
        # The HTML page is challenged. A different URL on the same host that answers 200 without a challenge is public
        # by definition (plain request, no workaround); if the REST types URL is challenged too, stop here.
        gate = f.get(_origin(src["base_url"]) + "/wp-json/wp/v2/types", st._ACCEPT_JSON)
        api_open = gate.status == 200 and not gate.blocked
        rec["page"]["api_open_while_page_blocked"] = api_open
        if api_open:
            rec["notes"].append("HTML page challenged but /wp-json answers without a challenge")
    if api_open and not page.refused:
        evs, info = st.read_wp_rest(_origin(src["base_url"]), f, tried, rest_root=(alts["rest_root"] or [None])[0], max_pages=1)
        rec["wp_rest"] = {"present": bool(info["types"]) or bool(info["custom_types"]),
                          "event_types": [t["slug"] for t in info["types"]], "custom_types": info["custom_types"][:20],
                          "totals": info["totals"], "stats": _stats(evs), "root": _origin(src["base_url"]) + "/wp-json/"}
        tev, total = st.read_tribe(_origin(src["base_url"]), f, tried, max_pages=1)
        rec["tribe"] = {"present": bool(tev), "total": total, "stats": _stats(tev)}
        for h in _extra_hosts(src["base_url"], rows):
            if st._is_forbidden("https://" + h, tuple(use["forbidden_hosts"])):
                continue
            rec["hosts"].append(h)
            o = "https://" + h
            e2, i2 = st.read_wp_rest(o, f, tried, max_pages=1)
            t2, tot2 = st.read_tribe(o, f, tried, max_pages=1)
            rec["extra_host"] = {"host": h, "wp_event_types": [t["slug"] for t in i2["types"]], "wp_stats": _stats(e2),
                                 "tribe_stats": _stats(t2), "tribe_total": tot2}

    # feeds
    feeds = []
    urls = [("rss", u) for u in alts["rss"][:3] + alts["atom"][:1]] + [("ical", u) for u in alts["ical"][:2]]
    if _looks_yourmembership(html, use["class"], use["modules"]):
        urls.append(("rss", _origin(src["base_url"]) + st._YM_RSS_PATH))
    seen = set()
    for hint, u in urls:
        if u in seen or st._is_wp_comment_feed(u):
            continue
        seen.add(u)
        got = st._read_feed(u, f, tried, hint)
        entry = {"url": u, "kind": got[0]["kind"] if got else hint, "stats": _stats(got)}
        feeds.append(entry)
    rec["feeds"] = feeds

    # JSON-LD on up to 2 stored live event pages
    ld_pages = []
    base_key = src["base_url"].rstrip("/")
    cands = []
    for r in rows:
        for u in (r.get("source_url"), r.get("booking_url")):
            if u and u.rstrip("/") != base_key and u not in [c[0] for c in cands] \
                    and not st._is_forbidden(u, tuple(use["forbidden_hosts"])):
                cands.append((u, r["id"]))
                break
    # spread: first and a middle one, so one odd page cannot decide
    pick = [cands[0]] + ([cands[len(cands) // 2]] if len(cands) > 2 else cands[1:2]) if cands else []
    for u, cid in pick[:2]:
        if blocked:
            break
        r = f.get(u, st._ACCEPT_HTML)
        evs = st.parse_jsonld_events(r.text, u) if r.status == 200 and not r.blocked else []
        ld_pages.append({"url": u, "conference_id": cid, "status": r.status, "blocked": r.blocked, "refused": r.refused,
                         "stats": _stats(evs),
                         "fields": sorted({k for e in evs for k in ("venue", "city", "country", "offers", "end", "description", "attendance_mode")
                                           if e.get(k)}),
                         "offer_sample": (evs[0]["offers"][:3] if evs and evs[0].get("offers") else [])})
        if r.blocked:
            blocked = True
            rec["notes"].append("event page challenged: stopped probing event pages")
    rec["jsonld_pages"] = ld_pages
    rec["blocked"] = blocked
    rec["refused"] = sorted({t["note"] for t in tried if str(t.get("note", "")).startswith("refused:")}
                            | ({"refused:" + page.refused} if page.refused else set()))
    rec["requests"] = len(tried) + 1 + len(ld_pages)
    rec["summary"] = summarise(rec)
    return rec


def summarise(rec: dict) -> dict:
    has: Dict[str, str] = {}
    wp = rec.get("wp_rest", {})
    ws = wp.get("stats", {})
    if wp.get("event_types") and ws.get("count"):
        has["wp_rest"] = f"{'+'.join(wp['event_types'])}: {ws['count']} items (total {sum(wp.get('totals', {}).values()) or '?'}), start dates in {ws['with_start']}"
    if rec.get("tribe", {}).get("present"):
        s = rec["tribe"]["stats"]
        has["tribe"] = f"{s['count']} events (total {rec['tribe'].get('total')}), start {s['with_start']}, venue {s['with_venue']}, offers {s['with_offers']}"
    for fd in rec.get("feeds", []):
        s = fd["stats"]
        if s["count"]:
            has[fd["kind"]] = f"{fd['url']}: {s['count']} items, start dates {s['with_start']}, venue {s['with_venue']}"
    lp = rec.get("jsonld_pages", [])
    n_ld = sum(1 for p in lp if p["stats"]["count"])
    if rec.get("jsonld_listing", {}).get("count"):
        has["jsonld_listing"] = f"{rec['jsonld_listing']['count']} Event nodes on listing page"
    if n_ld:
        fields = sorted({x for p in lp for x in p["fields"]})
        has["jsonld"] = f"Event JSON-LD on {n_ld}/{len(lp)} event pages (fields: {', '.join(fields) or 'dates only'})"
    uses = dict(rec["extractor"].get("uses", {}))
    for kind in PARTIAL_USE.get(rec["id"], {}):
        if kind == "wp_rest":
            uses["wp_json"] = False
    kinds_used = {"wp_rest": uses.get("wp_json"), "tribe": uses.get("tribe"), "rss": uses.get("rss"),
                  "ical": uses.get("ical"), "jsonld": uses.get("jsonld"), "jsonld_listing": uses.get("jsonld")}
    ignored = [k for k in has if not kinds_used.get(k)]
    used = [k for k in has if kinds_used.get(k)]
    # Strength: STRONG = the structured source itself carries event dates; WEAK = it lists the events but the dates
    # are only inside rendered content (needs a per-site content parser); REDUNDANT = the same data as an API the
    # extractor already reads (tribe: its iCal, JSON-LD and WP post type are the same records).
    tribe_covered = bool(uses.get("tribe"))
    strong, weak, redundant = [], [], []
    for k in ignored:
        if k == "wp_rest":
            if tribe_covered and set(wp.get("event_types", [])) <= {"tribe_events", "tec_calendar_embed"}:
                redundant.append("WP tribe_events (tribe API already read)")
            elif ws.get("with_start"):
                strong.append("WP REST events with start dates")
            else:
                weak.append("WP REST event items (dates only inside content.rendered / not in fields)")
        elif k == "tribe":
            strong.append("Tribe API")
        elif k in ("rss", "ical"):
            if any(fd["stats"]["with_start"] for fd in rec.get("feeds", []) if fd["kind"] == k):
                (redundant if tribe_covered else strong).append(f"{k.upper()} feed with event dates" + (" (same records as the tribe API already read)" if tribe_covered else ""))
        elif k == "jsonld":
            dated = [p for p in lp if p["stats"]["with_start"]]
            if not dated:
                weak.append("JSON-LD Event nodes without startDate")
            elif tribe_covered:
                redundant.append("JSON-LD Event (same records as the tribe API already read)")
            else:
                strong.append(f"JSON-LD Event with dates on {len(dated)}/{len(lp)} sampled event pages")
        elif k == "jsonld_listing":
            if rec["jsonld_listing"]["with_start"] and not tribe_covered and "jsonld" not in ignored:
                strong.append("JSON-LD Event on the listing page")
    return {"has": has, "used": used, "ignored": ignored, "candidate": bool(strong), "strong": strong, "weak": weak,
            "redundant": redundant, "why": strong + weak}


# ── comparison vs stored rows ───────────────────────────────────────────────

def _key(url: Optional[str]) -> str:
    u = (url or "").lower().strip()
    m = re.search(r"[?&]id=(\d+)", u)
    if m and "eventdetails" in u:
        return "ym:" + m.group(1)
    u = re.sub(r"^https?://(www\.)?", "", u)
    u = re.sub(r"[?#].*$", "", u)
    return u.rstrip("/")


def _nt(s: Optional[str]) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _contains(a: str, b: str) -> bool:
    """Whole-word containment either way ('annual meeting' in 'ash annual meeting and exposition')."""
    if not a or not b:
        return False
    return f" {a} " in f" {b} " or f" {b} " in f" {a} "


def _price_set(offers: List[dict]) -> List[float]:
    return sorted(round(float(o["price"]), 2) for o in offers if o.get("price") is not None)


def _tier_set(tiers: List[dict]) -> List[float]:
    return sorted(round(float(t["price_gbp"]), 2) for t in tiers if t.get("price_gbp") is not None)


def _cmp(a, b, a_has: bool, b_has: bool) -> str:
    if not a_has and not b_has:
        return "both_missing"
    if not a_has:
        return "structured_missing"
    if not b_has:
        return "stored_missing"
    return "match" if a == b else "mismatch"


def enrich_advance_he(events: List[dict]) -> None:
    """Advance HE's WP items carry the event-details block in content.rendered: read dates and fee rows from it with the
    extractor's own (read-only) helpers, the same way extract_detail does."""
    from extractors import advance_he as ahe
    today = dt.date.today().isoformat()
    for ev in events:
        html = ev["extra"].get("content_html") or ""
        spans = []
        for raw in ahe._DT_ROW_RE.findall(html):
            r = ahe._clean(raw)
            if not ahe._DATE_TXT_RE.findall(r):
                continue
            s = ahe._parse_txt_date(r)
            rest = r.split("–", 1)[1] if "–" in r else ""
            e = ahe._parse_txt_date(rest) or s
            if s:
                spans.append((s, e))
        spans = [sp for sp in spans if (sp[1] or sp[0]) >= today]
        if spans:
            spans.sort()
            ev["start_date"], ev["end_date"] = spans[0][0], max(sp[1] for sp in spans)
            ev["start"], ev["end"] = ev["start_date"], ev["end_date"]
        tiers = ahe.AdvanceHeExtractor._pricing(html)
        ev["offers"] = [{"name": t["tier_label"], "price": t["price_gbp"], "currency": t["currency"]} for t in tiers]
        ev["extra"]["adv_type"] = (re.search(r"Event type</h2>\s*<p>(.*?)</p>", html, re.S) or [None, ""])[1].strip()


def compare(sid: int, events: List[dict], rows: List[dict], tiers: Dict[int, List[dict]], n: int = 20) -> dict:
    by_key = {}
    for e in events:
        by_key.setdefault(_key(e.get("url")), e)
    today = dt.date.today().isoformat()
    live = sorted(rows, key=lambda r: (r.get("start_date") or "9999", r["id"]))
    live = [r for r in live if (r.get("end_date") or r.get("start_date") or "9999") >= today] or live
    matched, unmatched = [], []
    for r in live:
        e = by_key.get(_key(r.get("source_url"))) or by_key.get(_key(r.get("booking_url")))
        (matched if e else unmatched).append((r, e))
    sample = matched[:n]
    fields = {"title": Counter(), "start_date": Counter(), "end_date": Counter(), "venue_or_city": Counter(),
              "fees": Counter(), "description": Counter()}
    detail = []
    for r, e in sample:
        st_tiers = tiers.get(r["id"], [])
        s_title, r_title = _nt(e.get("title")), _nt(r.get("conference_name"))
        title = _cmp(s_title, r_title, bool(s_title), bool(r_title))
        if title == "mismatch" and _contains(s_title, r_title):
            title = "partial"
        s_end, r_start, r_end = e.get("end_date"), r.get("start_date"), r.get("end_date")
        if s_end is None and e.get("start_date") and (r_end in (None, r_start)):
            end = "match" if r_end in (None, r_start) else "structured_missing"      # single-day event: no end needed
        else:
            end = _cmp(s_end, r_end, bool(s_end), bool(r_end))
        s_loc = [_nt(x) for x in (e.get("city"), e.get("venue")) if _nt(x)]
        r_loc = [_nt(x) for x in (r.get("city"), r.get("venue_name")) if _nt(x)]
        if s_loc and r_loc:
            loc = "match" if any(_contains(a, b) for a in s_loc for b in r_loc) else "mismatch"
        else:
            loc = _cmp(None, None, bool(s_loc), bool(r_loc))
        res = {
            "title": title,
            "start_date": _cmp(e.get("start_date"), r.get("start_date"), bool(e.get("start_date")), bool(r.get("start_date"))),
            "end_date": end,
            "venue_or_city": loc,
            "fees": _cmp(sorted(set(_price_set(e.get("offers") or []))), sorted(set(_tier_set(st_tiers))),
                         bool(e.get("offers")), bool(st_tiers)),
            "description": ("both_missing" if not e.get("description") and not r.get("description") else
                            "structured_missing" if not e.get("description") else
                            "stored_missing" if not r.get("description") else "both_present"),
        }
        for k, v in res.items():
            fields[k][v] += 1
        detail.append({"id": r["id"], "title": r["conference_name"], "url": r.get("source_url"), "result": res,
                       "stored": {"start": r.get("start_date"), "end": r.get("end_date"), "prices": _tier_set(st_tiers),
                                  "city": r.get("city")},
                       "structured": {"start": e.get("start_date"), "end": e.get("end_date"), "prices": _price_set(e.get("offers") or []),
                                      "city": e.get("city") or e.get("venue")}})
    stored_keys = {_key(r.get("source_url")) for r in rows} | {_key(r.get("booking_url")) for r in rows}
    not_in_stored = [e for e in events if _key(e.get("url")) not in stored_keys]
    return {"source_id": sid, "structured_events": len(events), "stored_live_rows": len(rows), "compared": len(sample),
            "matched_by_url": len(matched), "stored_not_in_structured": len(unmatched),
            "structured_not_in_stored": len(not_in_stored),
            "structured_not_in_stored_future": sum(1 for e in not_in_stored if (e.get("end_date") or e.get("start_date") or "") >= today),
            "structured_not_in_stored_undated": sum(1 for e in not_in_stored if not (e.get("end_date") or e.get("start_date"))),
            "structured_not_in_stored_sample": [{"title": e["title"], "start": e.get("start_date"), "url": e.get("url")} for e in not_in_stored[:8]],
            "unmatched_sample": [{"id": r["id"], "title": r["conference_name"], "url": r.get("source_url")} for r, _ in unmatched[:8]],
            "fields": {k: dict(v) for k, v in fields.items()}, "rows": detail}


def jsonld_events_for_rows(rows: List[dict], f: st.Fetcher, n: int = 20) -> List[dict]:
    """Fetch each of the first `n` live rows' event pages and read its schema.org Event (the one whose start date equals the
    stored start when the page lists several). The result is shaped like feed events, keyed by the row's own URL."""
    today = dt.date.today().isoformat()
    live = sorted(rows, key=lambda r: (r.get("start_date") or "9999", r["id"]))
    live = [r for r in live if (r.get("end_date") or r.get("start_date") or "9999") >= today] or live
    out, cache = [], {}
    for r in live[:n]:
        url = r.get("source_url") or r.get("booking_url")
        if not url:
            continue
        page_url = re.sub(r"#.*$", "", url)
        if page_url not in cache:
            resp = f.get(page_url, st._ACCEPT_HTML)
            cache[page_url] = st.parse_jsonld_events(resp.text, page_url) if resp.status == 200 and not resp.blocked else []
        evs = cache[page_url]
        pick = next((e for e in evs if e["start_date"] == r.get("start_date")), None) or (evs[0] if evs else None)
        if pick:
            out.append({**pick, "url": url})
    return out


def run_comparison(client, sid: int, src: dict, rows: List[dict], fetcher: st.Fetcher, rec: Optional[dict] = None) -> dict:
    use = extractor_usage(sid)
    f = st.Fetcher(forbidden_hosts=tuple(use["forbidden_hosts"]))
    base = src["base_url"]
    page_html = None
    strong = (rec or {}).get("summary", {}).get("strong", [])
    if sid != 53 and strong and all(x.startswith("JSON-LD") for x in strong):
        events = jsonld_events_for_rows(rows, f)
        tiers = load_tiers(client, [r["id"] for r in rows])
        out = compare(sid, events, rows, tiers)
        out["how"] = "schema.org Event JSON-LD read from each stored live row's own event page (first 20, soonest first)"
        out["blocked"] = False
        out["tried"] = []
        return out
    if sid == 53:                       # Advance HE: the events custom type
        res = st.read_structured("https://advance-he.ac.uk/", fetcher=f, page_html="", order=("wp_rest",))
        events = [e for e in res.events if e["extra"].get("type") == "events"]
        enrich_advance_he(events)
        how = "WP REST /wp-json/wp/v2/events (up to 300 newest) + the event-details block of content.rendered parsed with the extractor's own helpers"
    else:
        res = st.read_structured(base, fetcher=f, probe_common_paths=True, order=("feed", "wp_rest", "tribe", "jsonld"))
        events = res.events
        how = f"{res.kind} {res.endpoint}"
    tiers = load_tiers(client, [r["id"] for r in rows])
    out = compare(sid, events, rows, tiers)
    out["how"] = how
    out["blocked"] = res.blocked
    out["tried"] = res.tried[-6:]
    return out


# Hand-written reading of the 2026-12-08 run (kept here so a regenerated report still carries it; update when re-run).
FINDINGS = [
    "Advance HE (53): the HTML listing and event pages answered a Cloudflare 'Just a moment' challenge (HTTP 403) to a plain request during this "
    "census, while /wp-json/wp/v2/events answered 200 without a challenge. The API lists 141 events (the HTML listing path yields the 93 stored live "
    "rows); in the 20-row comparison start and end dates matched 20/20 and fee amounts 16 of 17 where both sides had fees (one difference: Athena Swan "
    "Ireland 'paid tickets' shows 25.15 in the API against 30 stored). Titles: the API's post title is the CMS title, not the page H1 (2 differ "
    "in wording, 2 contain each other); location is absent in both for 19/20 (the block carries none). Descriptions: the API text is the whole "
    "event-details block, so a description would still need the extractor's own text rules. 12 future-dated API events have no stored row (not "
    "listed by the HTML pagination) and 36 API items have no event-details block at all (programme pages).",
    "EANS (159) and ABN (160): `/resource/rss/events.rss` (301 to cdn.ymaws.com, served without a challenge while the www host and its robots.txt are challenged) "
    "lists 17 and 2 events. Titles and start dates match the stored rows 14/14 and 2/2; the feed has no end date, venue, city or fee, so the detail "
    "page (`EventDetails.aspx`, same Cloudflare-protected host) is still needed for those. The feed lists 1 future event (EANS id 2106075, "
    "2027-03-09) that has no stored row. pubDate is the event START at midnight US time (05:00 GMT): only the date is meaningful.",
    "JSON-LD Event on the event pages is real but thin for four sources: RCSEng (2), ESC (36), ASH (139), IMCAS (157). Start/end dates match the stored "
    "rows on 100 % of rows for RCSEng, ESC and IMCAS and the city on 100 % for ESC and IMCAS (RCSEng's JSON-LD has a city on only 1 of 3 pages); none of the four publishes fees (offers absent); descriptions are present. ASH's "
    "shared 'Highlights' page carries one Event node for several cities, so JSON-LD is wrong for 3 of 8 ASH rows (start/end/city mismatch): do not use "
    "it there without a per-row guard. Most useful as a cross-check (contradiction detector), not as a replacement.",
    "The Events Calendar (tribe) sites: BOPA, BAETS, AANS, AAGL, ESP and IFOS already read the tribe API; their iCal and JSON-LD are the same "
    "records (listed as redundant). No other active source exposes a tribe API.",
    "WordPress REST: 41 of 160 hosts answer /wp-json; only Advance HE, BCS, AACR, SABCS, ESGO, RCOphth, ECR and ViVE have event-like custom types with "
    "items, and none stores the event date in a REST field (acf/meta), so a migration needs a per-site parser of content.rendered (as for Advance HE). "
    "BCS 'event' items include test posts ('Eventsair test'); AACR/SABCS/ESGO 'event' types are sessions/news, not conferences: low value.",
    "Roughly 10 hosts disallow the probed API paths in robots.txt (listed above as 'robots refused'); they were not fetched. Hosts with a plain-request "
    "challenge (12) were left alone; only the REST types URL (and the YourMembership feed path) was tried on them.",
    "Runner access has NOT been probed for any candidate host (workflows untouched). Advance HE, EANS and ABN are all Cloudflare-fronted; a plain "
    "request from this machine cleared their API/feed, a runner IP may not.",
]


# ── report ──────────────────────────────────────────────────────────────────

def _yn(b) -> str:
    return "yes" if b else "-"


def write_report(data: dict) -> None:
    srcs = [data["sources"][k] for k in sorted(data["sources"], key=int)]
    probed = [s for s in srcs if "summary" in s]
    skipped = [s for s in srcs if "summary" not in s]
    def has(s, k): return k in s["summary"]["has"]
    n_wp = [s for s in probed if has(s, "wp_rest")]
    n_tribe = [s for s in probed if has(s, "tribe")]
    n_rss_any = [s for s in probed if any(fd["kind"] == "rss" and fd["stats"]["count"] for fd in s.get("feeds", []))]
    n_rss = [s for s in probed if any(fd["kind"] == "rss" and fd["stats"]["with_start"] for fd in s.get("feeds", []))]
    n_ical = [s for s in probed if any(fd["kind"] == "ical" and fd["stats"]["count"] for fd in s.get("feeds", []))]
    n_ld = [s for s in probed if has(s, "jsonld") or has(s, "jsonld_listing")]
    n_any = [s for s in probed if s["summary"]["has"]]
    n_cand = [s for s in probed if s["summary"]["strong"]]
    n_weak = [s for s in probed if s["summary"]["weak"] and not s["summary"]["strong"]]
    n_red = [s for s in probed if s["summary"]["redundant"] and not s["summary"]["strong"]]
    n_blocked = [s for s in probed if s.get("blocked")]
    wp_present = [s for s in probed if s.get("wp_rest", {}).get("present")]
    L: List[str] = []
    L.append("# Structured-data census (Brief F7)\n")
    L.append(f"Run {data['meta'].get('started', '?')} to {data['meta'].get('finished', '?')} UTC. Read-only: the database was only read; "
             "every request used the project's default browser-style agent (no custom User-Agent), robots.txt was checked on every URL "
             "(including redirect hops), at most 1 request/second per host, challenged pages were left alone (no workaround, no retry).\n")
    if data["meta"].get("capped"):
        L.append("**The wall-clock cap stopped the run before every source was probed; re-run to resume.**\n")
    L.append("## Headline\n")
    L.append(f"- Active sources in scope: {len(srcs)}; probed: {len(probed)}; skipped (host forbidden by its terms): {len(skipped)}.")
    L.append(f"- Listing/host behind a bot challenge on a plain request (left alone): {len(n_blocked)}.")
    L.append(f"- WordPress REST reachable: {len(wp_present)}; with event-like items returned: {len(n_wp)}.")
    L.append(f"- The Events Calendar (tribe) API serving events: {len(n_tribe)}.")
    L.append(f"- RSS/Atom feeds with items: {len(n_rss_any)} (blog/news feeds included); feeds whose items carry event dates: {len(n_rss)}; iCal feed with events: {len(n_ical)}.")
    L.append(f"- schema.org Event JSON-LD (listing or sampled event pages): {len(n_ld)}.")
    L.append(f"- At least one structured source found: {len(n_any)}; of those the extractor already reads that kind of data: "
             f"{sum(1 for s in n_any if s['summary']['used'] and not s['summary']['ignored'])}, ignores at least one kind: {sum(1 for s in n_any if s['summary']['ignored'])}.")
    L.append(f"- STRONG migration candidates (structured source carries event dates and the extractor does not read it): {len(n_cand)}; "
             f"weak (event items exist but the dates are only inside rendered content): {len(n_weak)}; redundant (same records as an API already read): {len(n_red)}.\n")
    blocked_names = ", ".join(f"{x['id']} {x['name'][:28]}" for x in n_blocked) or "none"
    refused_ids = ", ".join(str(x["id"]) for x in probed if x.get("refused")) or "none"
    L.append(f"Challenged on a plain request (left alone): {blocked_names}.")
    L.append(f"Probe URLs refused by robots.txt (not fetched): sources {refused_ids}.\n")
    L.append("Caveats: JSON-LD is judged on up to 2 stored live event pages per source, so a site that adds it only on some templates "
             "can be missed or over-credited; WP REST takes the first 100 items per event-like type; GitHub runner access to every candidate "
             "host must still be probed before any switch (several hosts block the runner IP range, see DIFFICULT_SOURCES.md).\n")

    def table(title, rows, key):
        L.append(f"## {title}\n")
        L.append("| id | source | live rows | what exists | extractor already reads | page challenged on a plain request? |")
        L.append("|---|---|---|---|---|---|")
        for s in rows:
            part = PARTIAL_USE.get(s["id"])
            L.append(f"| {s['id']} | {s['name'][:44]} | {s['live_rows']} | {'; '.join(s['summary'][key])} | "
                     f"{', '.join(k for k, v in s['extractor']['uses'].items() if v) or 'none'}"
                     f"{' (' + list(part.values())[0] + ')' if part else ''} | {_yn(s.get('blocked'))} |")
        L.append("")
    table("Strong candidates (structured data with dates that the extractor does not read)", n_cand, "strong")
    table("Weak candidates (event items exist; dates only inside content, or JSON-LD without dates)", n_weak, "weak")
    table("Redundant (the same records as an API the extractor already reads)", n_red, "redundant")

    L.append("## Findings\n")
    for f_ in FINDINGS:
        L.append(f"- {f_}")
    L.append("")
    comps = data.get("comparisons", {})
    if comps:
        L.append("## Field-by-field comparison with the stored live rows\n")
        L.append("Each structured event is matched to a stored live row by URL; the first 20 matched rows (soonest first) are compared. "
                 "`match` = equal; `partial` = one title contains the other; `mismatch` = both present and different; `structured_missing` = the stored row has it, the structured source does not; "
                 "`stored_missing` = the structured source has it, the stored row does not.\n")
        for sid in sorted(comps, key=int):
            c = comps[sid]
            name = data["sources"].get(sid, {}).get("name", sid)
            L.append(f"### Source {sid} - {name}\n")
            L.append(f"- Structured source: {c['how']}")
            L.append(f"- Structured events {c['structured_events']}; stored live rows {c['stored_live_rows']}; matched by URL {c['matched_by_url']}; "
                     f"compared {c['compared']}; stored rows missing from structured {c['stored_not_in_structured']}; structured events not stored {c['structured_not_in_stored']} "
                     f"(of which dated in the future {c['structured_not_in_stored_future']}, undated {c['structured_not_in_stored_undated']}).")
            L.append("")
            L.append("| field | " + " | ".join(["match", "partial", "mismatch", "structured_missing", "stored_missing", "both_missing", "both_present"]) + " |")
            L.append("|---|---|---|---|---|---|---|---|")
            for fld, cnt in c["fields"].items():
                L.append(f"| {fld} | " + " | ".join(str(cnt.get(k, 0)) for k in ["match", "partial", "mismatch", "structured_missing", "stored_missing", "both_missing", "both_present"]) + " |")
            L.append("")
            bad = [r for r in c["rows"] if any(v in ("mismatch", "structured_missing", "stored_missing") for k, v in r["result"].items() if k != "description")]
            if bad:
                L.append("Rows with any difference (non-description):\n")
                for r in bad[:12]:
                    diffs = {k: v for k, v in r["result"].items() if v in ("mismatch", "structured_missing", "stored_missing") and k != "description"}
                    L.append(f"- {r['id']} {r['title'][:60]!r}: {diffs}; stored {r['stored']} vs structured {r['structured']}")
                L.append("")
            if c["unmatched_sample"]:
                L.append("Stored rows the structured source does not list (sample): " + "; ".join(f"{u['id']} {u['title'][:40]!r}" for u in c["unmatched_sample"][:5]) + "\n")
            if c["structured_not_in_stored_sample"]:
                L.append("Structured events with no stored row (sample): " + "; ".join(f"{u['title'][:40]!r} {u['start']}" for u in c["structured_not_in_stored_sample"][:5]) + "\n")

    L.append("## Per source\n")
    L.append("| id | source | host | WP REST (event types: items) | tribe | RSS | iCal | JSON-LD | extractor reads | blocked |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for s in srcs:
        if "summary" not in s:
            L.append(f"| {s['id']} | {s['name'][:40]} | {_host(s['base_url'])} | skipped: {s.get('skipped')} | | | | | | |")
            continue
        wp = s.get("wp_rest", {})
        wps = (f"{'+'.join(wp['event_types'])}: {wp['stats']['count']}" if wp.get("event_types") else
               ("rest only (types: " + ",".join(wp.get('custom_types', [])[:3]) + ")" if wp.get("present") else "-"))
        rss = sum(fd["stats"]["count"] for fd in s.get("feeds", []) if fd["kind"] == "rss")
        ics = sum(fd["stats"]["count"] for fd in s.get("feeds", []) if fd["kind"] == "ical")
        lpg = [p for p in s.get("jsonld_pages", []) if p["stats"]["count"]]
        ld = (f"{len(lpg)}/{len(s.get('jsonld_pages', []))} pages" if lpg else "-") + (f" +listing {s['jsonld_listing']['count']}" if s["jsonld_listing"]["count"] else "")
        uses = ",".join(k for k, v in s["extractor"]["uses"].items() if v) or "-"
        L.append(f"| {s['id']} | {s['name'][:40]} | {_host(s['base_url'])} | {wps} | {s['tribe']['stats']['count'] if s['tribe'].get('present') else '-'} | "
                 f"{rss or '-'} | {ics or '-'} | {ld} | {uses} | {_yn(s.get('blocked'))} |")
    L.append("")
    MD_PATH.write_text("\n".join(L), encoding="utf-8")


# ── main ────────────────────────────────────────────────────────────────────

def resummarise(data: dict) -> None:
    for rec in data["sources"].values():
        if "summary" in rec:
            rec["summary"] = summarise(rec)


def _load() -> dict:
    if JSON_PATH.exists():
        try:
            return json.loads(JSON_PATH.read_text(encoding="utf-8"))
        except ValueError:
            pass
    return {"meta": {}, "sources": {}, "comparisons": {}}


def _save(data: dict) -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    tmp = JSON_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    tmp.replace(JSON_PATH)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--only", help="comma-separated source ids")
    ap.add_argument("--compare", help="comma-separated source ids to compare field-by-field (needs the structured source to answer)")
    ap.add_argument("--max-minutes", type=float, default=120.0, help="wall-clock cap; stops cleanly and marks capped")
    ap.add_argument("--force", action="store_true", help="re-probe sources already in the json")
    ap.add_argument("--report-only", action="store_true")
    a = ap.parse_args(argv)
    data = _load()
    if a.report_only:
        resummarise(data)
        _save(data)
        write_report(data)
        print(f"wrote {MD_PATH}")
        return 0
    client = _client()
    sources = load_sources(client)
    only = {int(x) for x in a.only.split(",")} if a.only else None
    rows_by_src = load_live_rows(client)
    fetcher = st.Fetcher()
    t0 = time.monotonic()
    data["meta"].setdefault("started", dt.datetime.utcnow().strftime("%Y-%m-%d %H:%M"))
    data["meta"]["capped"] = False
    for src in sources:
        sid = src["id"]
        data["sources"].setdefault(str(sid), {"id": sid, "name": src["source_name"], "base_url": src["base_url"]})
    if not a.compare or a.only:
        for src in sources:
            sid = src["id"]
            if only and sid not in only:
                continue
            if str(sid) in data["sources"] and "probed_at" in data["sources"][str(sid)] and not a.force:
                continue
            if (time.monotonic() - t0) / 60 > a.max_minutes:
                data["meta"]["capped"] = True
                print(f"wall-clock cap reached at source {sid}; stopping (re-run resumes)")
                break
            s0 = time.monotonic()
            try:
                rec = probe_source(src, rows_by_src.get(sid, []), fetcher)
            except Exception as e:  # noqa: BLE001 - one source must not stop the census
                rec = {"id": sid, "name": src["source_name"], "base_url": src["base_url"], "probed_at": dt.datetime.utcnow().isoformat() + "Z",
                       "error": f"{type(e).__name__}: {e}"[:200], "live_rows": len(rows_by_src.get(sid, []))}
            data["sources"][str(sid)] = rec
            _save(data)
            has = list(rec.get("summary", {}).get("has", {})) if "summary" in rec else rec.get("skipped") or rec.get("error")
            print(f"[{sid:>4}] {src['source_name'][:40]:<40} {time.monotonic() - s0:5.1f}s  {has}", flush=True)
    if a.compare:
        by_id = {s["id"]: s for s in sources}
        for sid in (int(x) for x in a.compare.split(",")):
            print(f"comparing {sid} ...", flush=True)
            data["comparisons"][str(sid)] = run_comparison(client, sid, by_id[sid], rows_by_src.get(sid, []), fetcher, data["sources"].get(str(sid)))
            _save(data)
    data["meta"]["finished"] = dt.datetime.utcnow().strftime("%Y-%m-%d %H:%M")
    resummarise(data)
    _save(data)
    write_report(data)
    print(f"wrote {JSON_PATH} and {MD_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
