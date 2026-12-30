# scraper.py
"""Main scraper function — ties together the agent, validator, DB.

Implements the Phase-6 incremental architecture:
  1. Walk listing pages (paginated, deterministic — no LLM).
  2. For each shell, compute a listing-content hash.
  3. If an existing conference row has the same hash, skip detail extraction
     entirely (just bump last_seen_at). Otherwise navigate to the detail page
     and run the per-source extractor.

This keeps weekly cycles cheap: typically ~10–30 of ~425 events change
between runs, so we save ~95% of LLM calls compared to a full re-fetch.
"""

import hashlib
import json
import math
import os
import re
import time
from datetime import datetime, timezone, date, timedelta
from typing import Dict, Any, List, Optional

import extractors
from extractors import http_fetch
from llm_agent import AgentLoop, AIBudget
from validator import validate_conference
from database import (
    get_conference_by_source_url,
    insert_conference,
    update_conference,
    insert_pricing_tiers,
    tiers_have_provenance,
    delete_pricing_tiers,
    delete_course_sessions,
    insert_course_sessions,
    bump_last_seen,
    session_places,
    get_course_centres,
    replace_course_centres,
    replace_course_sessions,
    replace_pricing_tiers,
    clear_confirmed_flags,
)
from logger import logger
import description_scrape
import data_contract
import evidence as evidence_mod
import freshness
from shape import ShapeRecorder, LayoutUnknown


def _compute_listing_hash(shell: Dict[str, Any]) -> str:
    """
    SHA-256 of the listing-level fields that signal "something might have
    changed and we should re-fetch detail". Order matters — keep it stable.
    """
    parts = [
        str(shell.get("title") or ""),
        str(shell.get("start_date") or ""),
        # end_date added 2026-10-03: API-fed listings carry it, and without it
        # a corrected end date could never trigger a re-extract.
        str(shell.get("end_date") or ""),
        str(shell.get("start_time") or ""),
        "1" if shell.get("is_sold_out") else "0",
        str(shell.get("location_hint") or ""),
        # Description text changes signal listing-level updates worth re-reading
        (shell.get("description_hint") or "")[:300],
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def _synthesise_source_url(source: Dict[str, Any], conf: Dict[str, Any]) -> str:
    """Fallback when an extracted conference has no booking/source URL."""
    name = conf.get("conference_name") or "unknown"
    start = conf.get("start_date") or ""
    city = conf.get("city") or ""
    venue = conf.get("venue_name") or ""
    h = hashlib.md5(f"{name}|{start}|{city}|{venue}".encode()).hexdigest()[:8]
    slug = name.lower().replace(" ", "-").replace("/", "-")[:40].strip("-")
    return f"{source['base_url']}#{slug}-{h}"


def _stale_without_pricing(existing: dict, days: int) -> bool:
    """True when the row has no pricing tiers and its last detail scrape is
    older than `days` (or never happened). Needs `pricing_tiers` embedded by
    get_conference_by_source_url; absent key => unknown => False (no churn)."""
    tiers = existing.get("pricing_tiers")
    if tiers is None or tiers:
        return False
    last = existing.get("last_detail_at")
    if not last:
        return True
    try:
        ts = datetime.fromisoformat(str(last).replace("Z", "+00:00"))
    except ValueError:
        return True
    if ts.tzinfo is not None:
        ts = ts.astimezone(timezone.utc).replace(tzinfo=None)
    return (datetime.utcnow() - ts).days >= days


# Tier-less stored rows are re-detailed (through the same discovery engine) once
# their last detail scrape is this old. Every extractor gets it; an extractor opts
# out with REFRESH_DETAIL_WHEN_NO_PRICING_DAYS = None, or tunes it with another int.
DEFAULT_REFRESH_DETAIL_WHEN_NO_PRICING_DAYS = 7
# Tier-less rows re-detailed per run, per source (oldest dated first; never-detailed rows
# last). An extractor may set its own HOOK_REDETAIL_CAP (ESMO: 10). FV6 load cap: 10 -> 5.
HOOK_REDETAIL_CAP_PER_RUN = 5


def _hook_cap(extractor) -> int:
    cap = getattr(extractor, "HOOK_REDETAIL_CAP", None)
    return cap if isinstance(cap, int) and not isinstance(cap, bool) and cap >= 0 else HOOK_REDETAIL_CAP_PER_RUN


def _hook_sort_key(row: dict):
    """Oldest dated detail first; rows never detailed (last_detail_at NULL) after every
    dated row, so the same never-detailed rows cannot take the whole cap every night."""
    last = row.get("last_detail_at")
    return (not last, str(last or ""))
_PROTECTED_KEYS = ("event_format", "event_type")


def _non_destructive_changes(existing: dict, cleaned: dict, evidence=()) -> dict:
    """Changed keys for a re-detail of a stored row that must not erase data.

    Drops a new None/empty value when the stored value is non-empty, never
    moves event_format/event_type away from a stored value, and never
    downgrades is_flagship True -> False -- EXCEPT for keys in `evidence`
    (set by the extractor from Kontent / the page / its title rule), which
    may overwrite: that is how a wrong stored value gets corrected.
    """
    changes = {}
    for k, v in cleaned.items():
        old = existing.get(k)
        if old == v:
            continue
        if k in evidence:
            changes[k] = v
            continue
        empty = v is None or v == "" or v == [] or v == {}
        if empty and old not in (None, "", [], {}):
            continue
        if k in _PROTECTED_KEYS and old:
            continue
        if k == "is_flagship" and old is True and not v:
            continue
        changes[k] = v
    return changes


def _future_sessions(sessions: list, today: str) -> list:
    """Sessions that have not started yet (start_date >= today, ISO strings); past ones are never stored."""
    return [s for s in sessions if str(s.get("start_date") or "") >= today]


def _stored_future_sessions(course_id) -> list:
    """Stored course_sessions of a course starting today or later, with their place
    ([] on any read error)."""
    try:
        from database import supabase
        r = (supabase.table("course_sessions").select("start_date,end_date,city,region,venue_name")
             .eq("course_id", course_id).gte("start_date", date.today().isoformat()).execute())
        return list(r.data or [])
    except Exception as e:  # noqa: BLE001
        logger.warning(f"  stored sessions read failed for course {course_id}: {e}")
        return []


def _session_parent_fields(future: list) -> Dict[str, Any]:
    """Parent course dates derived from its future sessions: start = earliest session start,
    end = latest session end (or its start). Empty dict when there is no future session."""
    if not future:
        return {}
    starts = [str(s["start_date"]) for s in future]
    ends = [str(s.get("end_date") or s["start_date"]) for s in future]
    return {"start_date": min(starts), "end_date": max(ends + starts)}


# Structural fields a course-hub extractor can mark authoritative (RDISP D2b). On the
# keep-stored-sessions path they are written as extracted, an explicit None included.
_STRUCTURAL_KEYS = ("event_format", "venue_name", "city", "region", "country", "schedule_type")
LOCATION_SUMMARY_KEYS = ("location_count", "location_regions", "location_sample", "location_region_counts")
_CENTRE_KEYS = ("town", "region", "country")


def _ranked(values) -> list:
    """Distinct non-empty values, most frequent first, ties alphabetical."""
    counts: Dict[str, int] = {}
    for v in values:
        if v:
            counts[v] = counts.get(v, 0) + 1
    return [v for v, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]


def _norm_place(c):
    return " ".join(c.split()).casefold() if isinstance(c, str) and c.strip() else None


def _session_cities(places: list) -> tuple:
    """({folded city: {label, n, regions}}, sorted session regions, any city named at all) over future-session places
    [{city, region}]. A city counts as a location only when the gazetteer gave it a canonical region or it recurs on
    >= 2 sessions: one junk "city" ('Venue TBC') must not turn a one-town course into '2 locations'."""
    cities: Dict[str, Dict[str, Any]] = {}
    session_regions = []
    for p in places:
        k = _norm_place(p.get("city"))
        if p.get("region"):
            session_regions.append(p["region"])
        if k:
            c = cities.setdefault(k, {"label": " ".join(p["city"].split()), "n": 0, "regions": []})
            c["n"] += 1
            if p.get("region"):
                c["regions"].append(p["region"])
    named = bool(cities)
    cities = {k: c for k, c in cities.items() if c["regions"] or c["n"] >= 2}
    return cities, sorted(set(session_regions)), named


def _session_parent_place(places: list, venues: list) -> Dict[str, Any]:
    """OR-TA (owner Q1, 2026-12-10): the parent place of a course derived from its future sessions when they name exactly
    ONE city (after _session_cities' junk filter): {city} plus `venue_name` when every future session that names a venue names
    the same one (never invented). {} otherwise. No region (OR-FW1 N2): database.py's normaliser derives it from the city
    that actually lands (a city the contract refuses takes no region with it). The data contract evidences the result from
    the same sessions (data_contract.session_evidence) - a city a junk session contradicts is not evidenced."""
    cities, _regions, _named = _session_cities(places)
    named = [v for v in venues if isinstance(v, str) and v.strip()]
    vs = [data_contract.session_place_value(v) for v in named]
    if len(cities) != 1 or None in vs:
        return {}                                   # several cities, or a session held online: no parent place from them
    c = next(iter(cities.values()))
    out: Dict[str, Any] = {"city": c["label"]}
    if vs and len({v.casefold() for v in vs}) == 1:
        out["venue_name"] = vs[0]
    return out


def _derive_session_place(cleaned: dict, existing: Optional[dict], places: list, venues: list) -> Dict[str, Any]:
    """_session_parent_place for a course row, never over a specific rule's null: not for an online course, nor for a
    local-centres / no-dates course (their parent place is NULL by rule), nor when the sessions span several cities."""
    eff = lambda k: cleaned.get(k) if k in cleaned else (existing or {}).get(k)   # noqa: E731
    if eff("event_type") != "course" or eff("event_format") == "online":
        return {}
    if eff("schedule_type") in ("local_centres", "none_published"):
        return {}
    return _session_parent_place(places, venues)


def _place_summary(places: list) -> Dict[str, Any]:
    """Multi-location rule over future-session places [{city, region}]: more than one distinct
    city -> parent venue/city/region NULL + the four location_* columns; one city -> keep the
    parent place, location_count 1 (+ its region when known); none -> {} (leave unchanged)."""
    cities, regions, named = _session_cities(places)
    if not named:
        return {}
    if len(cities) <= 1:
        return {"location_count": 1, "location_regions": regions or None,
                "location_sample": None, "location_region_counts": None}
    per_region: Dict[str, int] = {}
    for c in cities.values():
        r = (_ranked(c["regions"]) or [None])[0]
        if r:
            per_region[r] = per_region.get(r, 0) + 1
    for r in regions:
        per_region.setdefault(r, 1)    # a region seen only on city-less sessions still counts once
    sample = sorted(cities.values(), key=lambda c: (-c["n"], c["label"]))[:3]
    return {"venue_name": None, "city": None, "region": None,
            "location_count": len(cities), "location_regions": regions or None,
            "location_sample": [c["label"] for c in sample],
            "location_region_counts": {r: per_region[r] for r in sorted(per_region)} or None}


def _centre_summary(centres: list) -> Dict[str, Any]:
    """Location columns of a local-centres course from its centres [{town, region}]: the count is the
    number of centres; the parent place is NULL. {} when there are none."""
    if not centres:
        return {}
    regions = [c.get("region") for c in centres if c.get("region")]
    return {"venue_name": None, "city": None, "region": None,
            "location_count": len(centres), "location_regions": sorted(set(regions)) or None,
            "location_sample": _ranked(c.get("town") for c in centres)[:3] or None,
            "location_region_counts": ({r: regions.count(r) for r in sorted(set(regions))} or None)}


def _clean_centres(raw) -> list:
    """Centres reduced to town/region/country (a name, organiser, email or phone never survives);
    rows without a town are dropped."""
    out = []
    for c in raw or []:
        if isinstance(c, dict) and isinstance(c.get("town"), str) and c["town"].strip():
            out.append({k: (c.get(k).strip() if isinstance(c.get(k), str) else c.get(k)) or None
                        for k in _CENTRE_KEYS})
    return out


# =====================================================================================================
# Brief F (data accuracy): freshness schedule, detail hash, AI budget, evidence corpus, contract-aware
# writes, seen / un-archive on re-read, shape fingerprints. Everything below the switch
# `data_contract.contract_on(source_id)` is used only for sources it names; for every other source the
# scrape is the pre-Brief-F one (same decisions, same database calls). Shape fingerprints are measured
# for every source (board design 1: measurement runs everywhere).
# =====================================================================================================

FRESHNESS_MAX_SECONDS_DEFAULT = 600.0      # env FRESHNESS_MAX_SECONDS: wall clock for freshness-only re-reads
FRESHNESS_OFFLIST_MAX_DEFAULT = 30         # env FRESHNESS_OFFLIST_MAX: due rows not on today's listing, per run
AI_CALLS_PER_SOURCE_DEFAULT = 40           # env AI_CALLS_PER_SOURCE
AI_CALLS_RECHECK_DEFAULT = 500             # env AI_CALLS_RECHECK (--recheck-all: "a generous cap")
RECHECK_ARCHIVED_DAYS = 90                 # --recheck-all also re-reads rows archived in the last 90 days
NO_DESCRIPTION_DAYS = 21                   # a society reader's event this new is read again nightly until its description is written
MISMATCH_LOOKBACK_DAYS = 2                 # accuracy mismatches younger than this are re-read tonight

# Keys that do not describe the event page (bookkeeping / derived / written by another writer) and so never
# change the detail hash. `description` is source text for the description writer (the contract refuses a
# scraper-written description; its own page fingerprint drives it) and is LLM text that varies run to run.
DETAIL_HASH_VOLATILE = frozenset({
    "listing_hash", "last_seen_at", "last_detail_at", "last_detail_attempt_at", "last_detail_outcome",
    "detail_hash", "updated_at", "created_at", "archived", "description", "remediation_attempted_at",
})

# The per-source shape fingerprint of the current process, handed to finish_shape() by main / scheduler
# (kept out of the summary dict, which goes to scraper_logs as is).
SHAPES: Dict[int, ShapeRecorder] = {}
_SHAPE_RUN_ID: Optional[str] = None


def _env_int(name: str, default: int) -> int:
    try:
        v = int(str(os.environ.get(name, "")).strip())
        return v if v >= 0 else default
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        v = float(str(os.environ.get(name, "")).strip())
        return v if v >= 0 else default
    except ValueError:
        return default


def _db(name: str):
    """A database.py function looked up at call time (the Brief F API lands in database.py separately)."""
    import database
    return getattr(database, name)


def detail_hash(payload: Dict[str, Any], fingerprint: Optional[Any] = None) -> str:
    """sha256(CONTRACT_VERSION + canonical JSON of the extracted payload incl. tiers and sessions), with the
    volatile keys and every `_`-prefixed top-level key left out. A contract rule change re-checks every row.
    `fingerprint` (fix wave 3, C1): the contract's verdict on tonight's evidence corpus (`_verdict_fingerprint`) - a
    page that changes what the contract can evidence changes the hash, so the row is re-judged even when the
    extracted values are the same."""
    body = {k: v for k, v in (payload or {}).items()
            if k not in DETAIL_HASH_VOLATILE and not str(k).startswith("_")}
    canon = json.dumps(body, sort_keys=True, default=str, separators=(",", ":"), ensure_ascii=False)
    if fingerprint is not None:
        canon += "\n" + json.dumps(fingerprint, sort_keys=True, default=str, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256((data_contract.CONTRACT_VERSION + "\n" + canon).encode("utf-8")).hexdigest()


def _verdict_fingerprint(cleaned: dict, existing: Optional[dict], tiers: list, ctx) -> list:
    """The contract's rejection set for this read: [(field, code)] of check_conference + [(label, price, currency, code)]
    of check_tiers + the evidenced fields. Pure and deterministic (codes, never details or dates)."""
    out: list = []
    try:
        v = data_contract.check_conference(dict(cleaned), dict(existing) if existing else None, ctx)
        out += sorted([r.field, r.reason_code] for r in v.rejections)
        out.append(sorted(v.evidence))
    except Exception as e:  # noqa: BLE001 - a fingerprint that cannot be made only costs a re-judge
        out.append(f"conference:{type(e).__name__}")
    try:
        conf = {**(existing or {}), **cleaned}
        tv = data_contract.check_tiers([dict(t) for t in tiers or []], conf, ctx)
        out += sorted([str(t.get("tier_label")), str(t.get("price_gbp")), str(t.get("currency")), code]
                      for t, code, _d in tv.rejected)
        out.append(len(tv.kept))
    except Exception as e:  # noqa: BLE001
        out.append(f"tiers:{type(e).__name__}")
    return out


def _degraded_read(page_html: Optional[str], titles, own_texts=(), ignore=()) -> Optional[str]:
    """Fix wave 3 (C1): why the event's own page as read tonight is not a usable read of THIS event, or None.
    'challenge' (a bot-check / interstitial: browser.looks_like_challenge on the HTML, or challenge text that does not
    name the event), 'thin_page' (visible body text under evidence.MIN_PAGE_TEXT_CHARS), 'not_this_event' (the body names
    none of the title's distinctive words: a cookie wall, a JS shell, another event's page). Judged on the BODY (the
    <title> of a JS shell names the event while its body is empty). `own_texts`: other texts of the event's OWN page the
    extractor read this run (captured fetches of the own URL, e.g. the rendered innerText): one usable own-page text is
    enough. No own-page text at all (an API-fed extractor) -> None: the contract itself then refuses no kept value
    (ContractContext.identifies_event).
    FW5: `titles` are the stored title and the listing title only (M-3: never the name the extractor read off the page);
    `ignore` the source's society tokens (a society name alone never identifies); the MAIN content (evidence.main_text: nav /
    footer / site header removed) is judged (M-1: a title + "Loading..." + menu render is 'thin_page'). `own_texts` items may
    be (text, html) pairs."""
    titles = [t for t in titles if t]

    def judge(text: str, main: Optional[str] = None) -> Optional[str]:
        reasons = [evidence_mod.degraded_reason(text, t, main_text=main, ignore=ignore) for t in titles]
        if not reasons:
            base = main if main is not None else text
            return "thin_page" if len(base.strip()) < evidence_mod.MIN_PAGE_TEXT_CHARS else None
        if any(r is None for r in reasons):
            return None
        return "challenge" if "challenge" in reasons else reasons[0]

    found = []
    if page_html:
        try:
            from browser import looks_like_challenge
            challenged = looks_like_challenge(page_html)
        except Exception:  # noqa: BLE001
            challenged = False
        r = "challenge" if challenged else judge(evidence_mod.body_text(page_html), evidence_mod.main_text(page_html))
        if r is None:
            return None
        found.append(r)
    for t in own_texts or ():
        if isinstance(t, (tuple, list)):
            text, html = (t[0] or ""), (t[1] if len(t) > 1 else "")
            r = judge(text, evidence_mod.main_text(html) if html else None)
        else:
            r = judge(t or "")
        if r is None:
            return None
        found.append(r)
    if not found:
        return None
    return "challenge" if "challenge" in found else found[0]


def _main_h1(html: str) -> str:
    """FW5 (H-2): the first non-empty <h1> of the page's main content (site chrome removed); '' when there is none.
    FW6: the chrome rule is evidence.strip_chrome (a <header> is chrome when it holds a <nav> or is a site header outside
    the content; footers / asides inside <main> / <article> stay), in one linear pass (LOW 2); an <h1> that is only a logo
    image gives its alt / title text (LOW 1: a declared congress site whose h1 is its logo)."""
    if not html:
        return ""
    for t in evidence_mod.h1_texts(html):
        if t:
            return t
    return ""


def _same_host_as(url, urls) -> bool:
    from urllib.parse import urlsplit

    def host(u):
        try:
            h = (urlsplit(u).hostname or "").lower()
        except ValueError:
            return ""
        return h[4:] if h.startswith("www.") else h
    h = host(url)
    return bool(h) and any(host(u) == h for u in (urls or ()) if u)


def _captured_corpus(captured, row: dict, own_urls, declared_urls=(), *, shell_titles=(), shared_urls=(),
                     ignore=()) -> list:
    """Fix wave 3 (C2): the pages the extractor fetched itself (evidence.capture_pages), each with its identity:
      own_page  the URL is the event's own page (shell booking URL, the page the browser landed on, the stored source_url);
      strong    extractors/discovery.page_identity is STRONG for the row, or the URL sits strictly under the event's own
                page path (<event>/registration, /key-dates, /abstracts, /venue) and page_identity did not REJECT it, or
                it is the event site the extractor read from the own page (`declared_urls`: organiser_url / booking_url
                the extractor emitted) - or a page under that site's path - whose page names the event and is not
                rejected (ACEP microsite, EANM congress site);
      dropped   everything else (a REJECTED page: another edition / another event; a WEAK page).
    Level 2 (recorded in the fix-wave-3 report).
    FW5 (H-2): a declared page counts only when its MAIN <h1> names the event (a heading / <title> elsewhere does not) with
    at least one distinctive token (society tokens `ignore` alone never do); a bare-host declared URL (a homepage) may count
    itself but never roots its whole host; a URL shared by >= 2 live rows of the source (`shared_urls`: url keys) is never a
    declared event site and roots nothing; page_identity gets the source's other titles (`shell_titles`), so a page naming another event of the source is
    REJECTED. Each text carries its main content (evidence.main_text) for place evidence (H-1)."""
    if not captured:
        return []
    try:
        from extractors import discovery
    except Exception as e:  # noqa: BLE001
        logger.warning(f"  evidence: captured pages ignored (discovery unavailable: {type(e).__name__})")
        return []
    own_keys = {_url_key(u) for u in own_urls if u}
    own_paths = [p for p in (discovery._own_path(u) for u in own_urls if u) if p]
    shared = {k for k in (shared_urls or ()) if k}
    declared = [u for u in declared_urls if u and _url_key(u) not in own_keys and _url_key(u) not in shared]
    declared_keys = {_url_key(u) for u in declared}
    title = row.get("conference_name")
    others = [t for t in (shell_titles or ()) if t]

    def fields(c):
        if isinstance(c, dict):
            return c.get("url"), c.get("text"), c.get("html") or "", c.get("kind") or "page"
        return getattr(c, "url", None), getattr(c, "text", None), getattr(c, "html", "") or "", getattr(c, "kind", "page") or "page"

    def names_event(html, text):
        # FW5 (H-2): a declared site page must name the event in its MAIN <h1> (a congress / society site mentions every
        # course of its society in menus, side headings and its <title>)
        h1 = _main_h1(html)
        return bool(h1) and evidence_mod.identifies_event(h1, title, ignore) is True

    # declared roots (the event site the extractor read from the own page) that name the event: their sub-pages inherit.
    # FW5: never a whole host - a bare-host declared URL roots nothing.
    roots = []
    for c in captured:
        url, text, html, _k = fields(c)
        if url and text and _url_key(url) in declared_keys and names_event(html, text):
            p = discovery._own_path(url)
            if p:
                roots.append(p)
    out = []
    for c in captured:
        url, text, html, kind = fields(c)
        if not url or not text:
            continue
        heads = evidence_mod.main_headings(html) if html else ()
        main = evidence_mod.main_text(html) if html else None
        if _url_key(url) in own_keys:
            out.append(evidence_mod.EvidenceText(url, "own_page", "structured" if kind == "structured" else "page", text,
                                                 heads, main, column_headers=getattr(c, "map_page", False) is True))
            continue
        if getattr(c, "map_page", False) is True and _same_host_as(url, own_urls):
            # Pricing fix (Dec 2026): the fee page the source's reviewed pricing map names, on the event page's own host
            # (ESGO: congress.esgo.org/attend/registration/ for the congress home page). The map, not page_identity,
            # ties it to the event; a page on another host still goes through the rules below.
            out.append(evidence_mod.EvidenceText(url, "strong", "subpage", text, heads, main, column_headers=True))
            continue
        try:
            verdict, why = discovery.page_identity(row, url, html, text, own=own_paths, shell_titles=others)
        except Exception as e:  # noqa: BLE001
            verdict, why = discovery.REJECTED, f"identity error {type(e).__name__}"
        if verdict == discovery.REJECTED:
            logger.info(f"  evidence: captured {url} dropped ({why})")
            continue
        strong = verdict == discovery.STRONG or discovery._under_own_path(url, own_paths)
        if _url_key(url) in shared and not discovery._under_own_path(url, own_paths):
            # FW5 (H-2): a URL several rows of the source declare (a society / school homepage) is never STRONG for one
            strong, why = False, "shared_declared_url"
        elif not strong and why == "other_shell_in_body":
            pass                    # FW5 (H-2): the page names another event of this source: never a declared event site
        elif not strong:
            if _url_key(url) in declared_keys:
                strong = names_event(html, text)
            elif any(discovery._under_own_path(url, [(h, p)]) for h, p in roots):
                strong = True
            elif any(discovery._under_own_path(url, [p]) for p in
                     (discovery._own_path(u) for u in declared) if p):
                strong = names_event(html, text)
            why = "declared_event_site" if strong else why
        if not strong:
            logger.info(f"  evidence: captured {url} dropped ({why})")
            continue
        out.append(evidence_mod.EvidenceText(url, "strong", "structured" if kind == "structured" else "subpage", text,
                                             heads, main))
    return out


def _fees_read_incomplete(disc) -> bool:
    """FW7: discovery's evidence trail records a fee / registration candidate it could not read (contract rows only)."""
    try:
        from extractors import discovery
        return discovery.fees_read_incomplete(disc)
    except Exception:  # noqa: BLE001 - an unreadable trail says nothing
        return False


def _empty(v) -> bool:
    return v is None or v == "" or v == [] or v == {}


def _contract_changes(existing: dict, cleaned: dict, allow_null=()) -> dict:
    """Changed keys for a listing-triggered re-read of a data-contract row: like the plain path, but an EMPTY
    value never replaces a stored one (a fetch / parse miss is not proof the value is gone - the ACEP venue loss,
    investigations item 1). Clearing a stored value that the page no longer shows is the contract's job: it
    re-judges kept evidence fields against the page text. Keys in `allow_null` (derived summaries) may clear."""
    out = {}
    for k, v in cleaned.items():
        old = existing.get(k)
        if old == v:
            continue
        if _empty(v) and not _empty(old) and k not in allow_null:
            continue
        out[k] = v
    return out


def _existing_row(existing: Optional[dict]) -> dict:
    """The stored row without the embedded pricing_tiers(id) list (a lookup artefact, not a column)."""
    return {k: v for k, v in (existing or {}).items() if k != "pricing_tiers"}


def _evidence_corpus(page_html, page_url, booking_url, disc_texts, ev_texts) -> list:
    """Brief F3 corpus: the event's own page (own_page), STRONG discovery sub-pages, extractor-supplied texts."""
    corpus = []
    if page_html:
        try:
            text = evidence_mod.text_from_html(page_html)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"  evidence: own page text failed ({type(e).__name__})")
            text = ""
        if text.strip():
            corpus.append(evidence_mod.EvidenceText(page_url or booking_url or "", "own_page", "page", text,
                                                    evidence_mod.main_headings(page_html),
                                                    evidence_mod.main_text(page_html)))
    for t in disc_texts or []:
        if isinstance(t, dict) and t.get("text"):
            corpus.append(evidence_mod.EvidenceText(t.get("url") or "", t.get("identity") or "strong",
                                                    t.get("kind") or "subpage", t["text"]))
    for t in ev_texts or []:
        try:
            if isinstance(t, dict):
                url, ident, kind, text = t.get("url"), t.get("identity"), t.get("kind"), t.get("text")
            else:
                url, ident, kind, text = t
            if text:
                corpus.append(evidence_mod.EvidenceText(url or "", ident or "", kind or "structured", text))
        except (TypeError, ValueError):
            logger.warning("  evidence: malformed _evidence_texts entry ignored")
    return corpus


def _future_found(cleaned: dict, future_sessions: list, stored_future: list, today_iso: str) -> Optional[str]:
    """Why the page now shows the event in the future (un-archive), or None."""
    if future_sessions:
        return f"{len(future_sessions)} future sessions on the page"
    if stored_future:
        return f"{len(stored_future)} stored future sessions"
    if cleaned.get("is_on_demand"):
        d = cleaned.get("start_date")
        return f"on-demand until {d}" if d and str(d) >= today_iso else None
    d = cleaned.get("end_date") or cleaned.get("start_date")
    return f"page dates it {d}" if d and str(d) >= today_iso else None


def _readable_url(row: dict) -> Optional[str]:
    """The stored URL a row can be re-read from (its source_url, the lookup key): http(s), no #fragment."""
    u = str(row.get("source_url") or "")
    return u if u.lower().startswith(("http://", "https://")) and "#" not in u else None


def _url_key(u) -> Optional[str]:
    """host (without www.) + path (no trailing slash, no query/fragment), lower-cased: the same page."""
    from urllib.parse import urlsplit
    try:
        p = urlsplit(str(u or "").strip())
    except ValueError:
        return None
    host = (p.hostname or "").lower().removeprefix("www.")
    return f"{host}{p.path.rstrip('/').lower()}" if host else None


def _host_of(u) -> str:
    from urllib.parse import urlsplit
    try:
        return (urlsplit(str(u or "").strip()).hostname or "").lower().removeprefix("www.")
    except ValueError:
        return ""


def _name_key(name) -> str:
    return " ".join(str(name or "").lower().split())


def _source_rows(source_id: int, *, archived: bool = False, updated_since: Optional[str] = None) -> List[dict]:
    """Stored conferences of one source (live, or archived since `updated_since`) with `next_session_date` and
    `next_early_bird_deadline` attached (read-only; paged past the 1000-row cap)."""
    from database import supabase
    today = date.today().isoformat()
    rows: List[dict] = []
    offset, page = 0, 1000
    while True:
        q = supabase.table("conferences").select("*").eq("source_id", source_id).eq("archived", archived)
        if updated_since:
            q = q.gte("updated_at", updated_since)
        batch = q.order("id").range(offset, offset + page - 1).execute().data or []
        rows += batch
        if len(batch) < page:
            break
        offset += page
    by_id = {r["id"]: r for r in rows}
    ids = list(by_id)
    for k in range(0, len(ids), 200):
        chunk = ids[k:k + 200]
        for t in (supabase.table("pricing_tiers").select("conference_id,early_bird_deadline")
                  .in_("conference_id", chunk).gte("early_bird_deadline", today).execute().data or []):
            r = by_id.get(t.get("conference_id"))
            d = t.get("early_bird_deadline")
            if r is not None and d and (not r.get("next_early_bird_deadline") or d < r["next_early_bird_deadline"]):
                r["next_early_bird_deadline"] = d
        for sx in (supabase.table("course_sessions").select("course_id,start_date")
                   .in_("course_id", chunk).gte("start_date", today).execute().data or []):
            r = by_id.get(sx.get("course_id"))
            d = sx.get("start_date")
            if r is not None and d and (not r.get("next_session_date") or d < r["next_session_date"]):
                r["next_session_date"] = d
    return rows


def _mismatch_ids(source_id: int) -> set:
    try:
        import accuracy_store
        from database import supabase
        since = datetime.now(timezone.utc) - timedelta(days=MISMATCH_LOOKBACK_DAYS)
        return set(accuracy_store.mismatch_row_ids(supabase, since, source_ids=[source_id]).get(source_id, []))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Source {source_id}: accuracy mismatch lookup failed ({type(e).__name__}); none queued")
        return set()


# OB-T1 (Level 2): the source run is 'unreachable' when MORE THAN HALF of its detail reads (and at least one) met a server
# error (5xx / a redirect to the site's error page). A minority of such reads leaves the run's status as it is.
UNREACHABLE_SHARE = 0.5
HUB_CANCEL_KEPT_FLAG = "hub_cancel_notice_kept_live_sessions"   # OB-T1 C (Level 2): contract_flags code, field 'archived'
# D3-T1 (owner 2026-12-13): rows whose own-page read this process found a cancellation notice (kept live, cancel_notice set,
# flagged). main.py logs one "CANCEL NOTICE source N #id '<title>' (<sentence>)" line per row in its run summary.
CANCEL_NOTICES: List[Dict[str, Any]] = []
# D4-BRK (owner 2026-12-14): one entry per source run whose labels the cancellation-label brake HELD (more than 3 events in
# one run): {source_id, n, live, limit, sentences, events: [{conference_id,
# title}], taken_down: [{conference_id, title, notice}], error}. main.py prints "CANCEL NOTICE HELD - possible site-wide
# notice: ..." lines from it.
CANCEL_NOTICE_HOLDS: List[Dict[str, Any]] = []
# The labels the current scrape_source() run would show, decided once at its end (_cancel_brake_close). None = no run open:
# _apply_cancel_notice then writes at once (as D3).
_CANCEL_BUFFER: Optional[Dict[str, Any]] = None


def _apply_cancel_notice(source: dict, conference_id: Any, existing: Optional[dict], notice: str, booking_url: Optional[str],
                         title: str, cx: Optional["_ContractRun"]) -> None:
    """D3-T1: after a SUCCESSFUL read of the event's own page - `notice` = the sentence it found (the row stays live, its
    cancel_notice is set and flagged) or '' (a complete read with no notice: a stored notice and its flag are cleared). Never
    called for a failed / blocked / unreachable / AI-deferred read (the stored notice is kept). Never touches `archived`.
    Contract on or off. Never raises.
    D4-BRK: inside a scrape_source() run a found notice is BUFFERED and written (or held) when the run ends
    (_cancel_brake_close); a clear is written at once, as before."""
    try:
        stored = existing.get("cancel_notice") if existing is not None and "cancel_notice" in existing else (
            None if existing is None else "unknown")
        ctx = cx.ctx(corpus=[], authoritative=(), sessions=[]) if cx is not None else None
        text = _db("cancel_notice_text")(notice)
        buf = _CANCEL_BUFFER if (_CANCEL_BUFFER is not None and _CANCEL_BUFFER.get("source_id") == source["id"]) else None
        if text:
            new = stored == "unknown" or _db("cancel_notice_text")(stored) != text
            name = (existing or {}).get("conference_name") or title
            item = {"ctx": ctx, "conference_id": conference_id, "notice": text, "booking_url": booking_url,
                    "stored": stored, "name": name, "title": title, "new": bool(new)}
            if buf is not None:
                buf["items"].pop(conference_id, None)
                buf["items"][conference_id] = item          # one label per event; the run's last read wins
                buf.setdefault("cleared", {}).pop(conference_id, None)
                return
            _show_cancel_notice(source, item)
        elif existing is not None:
            if buf is not None:
                buf["items"].pop(conference_id, None)       # a later complete read of the same row found no notice
                buf.setdefault("cleared", {})[conference_id] = True
            if stored not in (None, "unknown"):
                logger.info(f"  {title}: cancellation notice gone from the own page; cleared #{conference_id}")
            _db("set_cancel_notice")(ctx, conference_id, None, source_id=source["id"], stored=stored)
            if buf is None:
                _db("close_cancel_holds")(source["id"], [conference_id])     # FIX2 (NEW-4)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"  cancel_notice not applied for id={conference_id}: {type(e).__name__}: {e}")


def _show_cancel_notice(source: dict, item: Dict[str, Any]) -> None:
    """D3-T1's write of one found notice outside a scrape run (unchanged): set + flag it, list it."""
    _db("set_cancel_notice")(item["ctx"], item["conference_id"], item["notice"], source_id=source["id"],
                             booking_url=item["booking_url"], stored=item["stored"])
    _note_shown_notice(source, item)


def _note_shown_notice(source: dict, item: Dict[str, Any]) -> None:
    """List a written label for main.py's CANCEL NOTICE lines and log it (D3-T1 wording)."""
    cid, text = item["conference_id"], item["notice"]
    CANCEL_NOTICES.append({"source_id": source["id"], "conference_id": cid, "title": item["name"],
                           "notice": text, "new": item["new"]})
    logger.warning(f"  {item['title']}: cancellation notice kept live + flagged #{cid} ({text!r})"
                   + (" [new]" if item["new"] else ""))


def _cancel_brake_open(source: Dict[str, Any]) -> None:
    """D4-BRK: start buffering the run's cancellation labels (no database access)."""
    global _CANCEL_BUFFER
    _CANCEL_BUFFER = {"source_id": source["id"], "items": {}}


def _cancel_brake_close(source: Dict[str, Any], summary: Dict[str, Any]) -> None:
    """D4-BRK: decide the run's labels through database.decide_cancel_notices - the ONE per-source decision (fix wave 1:
    H1 same-sentence labels already shown / held count, H2 held / rejected labels are neither shown nor counted, H3
    owner-approved labels never count and are never taken down). Under the limit each label is written exactly as D3 did.
    Over it none is shown (bar owner-approved ones): they are held for the owner (tools/held_changes.py approve --source N
    --field cancel_notice), the source's shown labels with a held sentence are taken down, and the run reports a possible
    site-wide notice. Never raises; never touches `archived`."""
    global _CANCEL_BUFFER
    buf, _CANCEL_BUFFER = _CANCEL_BUFFER, None
    if not buf or buf.get("source_id") != source["id"]:
        return
    if buf.get("cleared"):
        # FIX2 (NEW-4): rows whose complete read found no notice tonight - their open label holds are closed first, so
        # they stop counting before tonight's decision (one read of the source's open label holds)
        try:
            _db("close_cancel_holds")(source["id"], list(buf["cleared"]))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Source {source['id']}: open label holds not closed ({type(e).__name__})")
    if not buf.get("items"):
        return
    items = list(buf["items"].values())
    sid = source["id"]
    try:
        res = _db("decide_cancel_notices")(sid, items, writer="scraper")
    except Exception as e:  # noqa: BLE001 - never a label without the decision
        logger.error(f"Source {sid}: cancellation-label decision failed ({type(e).__name__}: {e}); no label written")
        res = {"shown": [], "dropped": [], "hold": {
            "n": len(items), "proposed": len(items), "standing": 0, "pending": 0, "live": 0, "limit": 0,
            "sentences": list(dict.fromkeys(i["notice"] for i in items)),
            "events": [{"conference_id": i["conference_id"], "title": i["name"]} for i in items],
            "taken_down": [], "error": f"decision failed ({type(e).__name__})"}}
    for item in res.get("shown") or []:
        _note_shown_notice(source, item)
    for item in res.get("dropped") or []:
        logger.info(f"  {item['title']}: cancellation label already held / rejected by the owner; not shown "
                    f"#{item['conference_id']}")
    if not res.get("hold"):
        return
    hold = {"source_id": sid, **res["hold"]}
    CANCEL_NOTICE_HOLDS.append(hold)
    logger.warning(f"Source {sid}: cancellation-label brake: {hold['n']} label(s) (proposed tonight {hold['proposed']}, "
                   f"already shown with the same sentence {hold['standing']}, already held {hold['pending']}; live "
                   f"{hold['live']}, limit {hold['limit']}) - none shown, held for the owner; {len(hold['taken_down'])} "
                   f"shown label(s) taken down" + (f"; ERROR {hold['error']}" if hold.get("error") else ""))
    part = f"CANCEL NOTICE HELD {hold['n']} of {hold['live']} live (possible site-wide notice)"
    old = summary.get("error_details")
    summary["error_details"] = part + (f" | {old}" if old else "")


def source_unreachable(unreachable_reads: int, detail_reads: int) -> bool:
    return unreachable_reads > 0 and unreachable_reads > detail_reads * UNREACHABLE_SHARE


class _Counters:
    def __init__(self):
        self.skipped_unchanged = 0
        self.seen_bumped = 0
        self.skipped_error_pages = 0
        self.redetailed = 0
        self.foreign_skipped = 0
        self.deduped = 0                    # EV-D7: new events folded into their stored row instead of inserted
        self.unreachable_reads = 0          # OB-T1: detail reads whose own page answered 5xx / redirected to an error page
        self.unreachable_url = None


class _ContractRun:
    """Per-source state of a data-contract scrape: the freshness plan, the AI budget, the shared source facts
    and the outcome counters. Built only when data_contract.contract_on(source_id)."""

    def __init__(self, source: dict, agent, recheck_all: bool = False, today: Optional[date] = None):
        self.source = source
        self.sid = source["id"]
        self.agent = agent
        self.recheck_all = recheck_all
        self.describes = bool(getattr(extractors.EXTRACTOR_REGISTRY.get(source.get("id")), "DESCRIBES_ITS_EVENTS", False))
        self.today = today or date.today()
        ext = getattr(agent, "extractor", None)
        self.extractor = ext
        st = getattr(ext, "SOURCE_TYPE", None)
        self.source_type = "course_hub" if getattr(ext, "ALWAYS_REDETAIL", False) is True else st
        self.field_policy = dict(getattr(ext, "FIELD_POLICY", None) or {})
        self.ai = AIBudget(_env_int("AI_CALLS_RECHECK", AI_CALLS_RECHECK_DEFAULT) if recheck_all
                           else _env_int("AI_CALLS_PER_SOURCE", AI_CALLS_PER_SOURCE_DEFAULT))
        agent.ai_budget = self.ai
        self.wall_limit = None if recheck_all else _env_float("FRESHNESS_MAX_SECONDS", FRESHNESS_MAX_SECONDS_DEFAULT)
        self.offlist_max = None if recheck_all else _env_int("FRESHNESS_OFFLIST_MAX", FRESHNESS_OFFLIST_MAX_DEFAULT)
        try:
            self.source_facts = dict(_db("source_facts")(self.sid) or {})
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Source {self.sid}: source_facts unavailable ({type(e).__name__}: {e})")
            self.source_facts = {}
        self.mismatch_ids: set = set()
        self.reasons: Dict[int, str] = {}          # id -> due reason (rows read tonight by the plan)
        self.due_ids: set = set()                  # every due row (planned + deferred)
        self.plan_rows: List[dict] = []            # rows planned tonight, plan order
        self.deferred_plan = 0
        self.done_ids: set = set()
        self.failed_ids: set = set()
        self.unreadable = 0
        self.offlist_capped = 0
        self.deferred_wall = 0
        self.unchanged = 0
        self.rejected = 0
        self.layout_unknown = 0
        self.self_checks: Dict[str, list] = {}     # event URL -> what its pages show and the read did not return
        self.unarchived: List[int] = []
        self.dup_skipped: List[int] = []
        self.outcomes: Dict[str, int] = {}
        self.live_index: Optional[Dict[Any, int]] = None   # None = unknown: un-archiving refused (fail closed)
        # EV-D7 insert guard: the source's live rows at run start (None = unknown: no guard, insert as before), the URL keys of
        # today's listing, and the rows a new address was folded into tonight (their off-listing re-read is skipped)
        self.live_rows: Optional[Dict[Any, dict]] = None
        self.listed_keys: set = set()
        self.deduped_ids: set = set()
        # EV-FX1: the per-run M3 redirect cache (row id -> final URL of its stored address, None = unknown) + its request count
        self.redirect_cache: Dict[Any, Optional[str]] = {}
        self.redirect_probes = 0
        self.redirect_capped = 0
        # FW5 (M-3 / H-2 / LOW e): the source's society tokens, listing host, every event title it lists (live rows + tonight's
        # shells) and which declared (organiser / booking) URLs several of its rows share
        self.society = evidence_mod.society_tokens(source.get("society"), source.get("source_name"), source.get("name"))
        self.listing_hosts = {h for h in (_host_of(source.get("base_url")),) if h}
        self.titles: List[str] = []
        self._declared: Dict[str, set] = {}

    def note_declared(self, key, url) -> None:
        """Count one row / shell (`key`) declaring `url` as its organiser / booking site (FW5 H-2)."""
        k = _url_key(url)
        if k and key is not None:
            self._declared.setdefault(k, set()).add(str(key))

    def note_titles(self, titles) -> None:
        for t in titles or ():
            if t and t not in self.titles:
                self.titles.append(t)

    def shared_urls(self, row_key) -> set:
        """Declared URL keys that at least one OTHER row / shell of the source declares too (FW5 H-2: >= 2 rows)."""
        me = str(row_key)
        return {k for k, ids in self._declared.items() if ids - {me}}

    def index_live(self, live: List[dict]) -> None:
        idx: Dict[Any, int] = {}
        self.note_titles([r.get("conference_name") for r in live])
        self.live_rows = {r["id"]: r for r in live if r.get("id") is not None}
        for r in live:
            key = _url_key(r.get("source_url")) or r.get("id")
            for u in {r.get("organiser_url"), r.get("booking_url")}:
                if u and _url_key(u) != _url_key(r.get("source_url")):
                    self.note_declared(key, u)
            k = _url_key(r.get("source_url"))
            if k:
                idx[("url", k)] = r["id"]
            if r.get("conference_name") and r.get("start_date"):
                idx[("name", _name_key(r["conference_name"]), str(r["start_date"])[:10])] = r["id"]
        self.live_index = idx

    def duplicate_of(self, row: dict, cleaned: Optional[dict] = None) -> Optional[int]:
        """The id of ANOTHER live row of this source that is the same event (same page, or same title and start
        date): an archived row must never be un-archived next to it (BTOG 842 is the archived twin of 1628).
        Returns -1 when the live index is unknown (fail closed)."""
        if self.live_index is None:
            return -1
        rid = row.get("id")
        c = cleaned or {}
        keys = [("url", _url_key(row.get("source_url")))]
        for name, start in ((c.get("conference_name"), c.get("start_date")),
                            (row.get("conference_name"), row.get("start_date"))):
            if name and start:
                keys.append(("name", _name_key(name), str(start)[:10]))
        for k in keys:
            other = self.live_index.get(k)
            if other is not None and other != rid:
                return other
        return None

    # ---- planning
    def wants_description(self, row: dict) -> bool:
        """A society reader's event of the last NO_DESCRIPTION_DAYS days that still has no description: read again in the
        nightly run, the only run that writes descriptions (owner decision 2026-12-06). Its first read is made by
        scrape-new-sources.yml, without them, and an unchanged event otherwise waits up to a week."""
        if not self.describes or (row.get("description") or "").strip() or not description_scrape.at_scrape_on():
            return False
        made = str(row.get("created_at") or "")[:10]
        return made >= (self.today - timedelta(days=NO_DESCRIPTION_DAYS)).isoformat()

    def build_plan(self) -> None:
        if self.recheck_all:
            live = _source_rows(self.sid)
            self.index_live(live)
            since = (datetime.utcnow() - timedelta(days=RECHECK_ARCHIVED_DAYS)).isoformat()
            arch = []
            for r in _source_rows(self.sid, archived=True, updated_since=since):
                dup = self.duplicate_of(r)
                if dup:
                    self.dup_skipped.append(r["id"])
                    logger.info(f"Source {self.sid}: archived {r['id']} is the same event as live {dup}: not re-read")
                else:
                    arch.append(r)
            self.plan_rows = live + arch
            for r in self.plan_rows:
                self.reasons[r["id"]] = "recheck"
            self.due_ids = set(self.reasons)
            logger.info(f"Source {self.sid}: --recheck-all: {len(live)} live + {len(arch)} archived "
                        f"(last {RECHECK_ARCHIVED_DAYS} days) rows due, no budgets")
            return
        self.mismatch_ids = _mismatch_ids(self.sid)
        live = _source_rows(self.sid)
        self.index_live(live)
        n_far = n_daily = n_mismatch = 0
        for r in live:
            eb = r.get("next_early_bird_deadline")
            reason = freshness.due_reason(r, self.source_type, self.today, near_deadline=eb,
                                          mismatch_ids=self.mismatch_ids)
            if reason == "weekly_rolling" and self.wants_description(r):
                reason = freshness.NO_DESCRIPTION
            r[freshness.DUE_KEY] = reason
            if reason == freshness.NO_DESCRIPTION:
                n_daily += 1
            elif freshness.is_far(r, self.source_type, self.today, eb):
                n_far += 1
            elif reason in freshness.DAILY_REASONS:
                n_daily += 1
            if reason == "mismatch":
                n_mismatch += 1
        budget = _env_int("FRESHNESS_MAX_ROWS", -1)
        if budget < 0:
            budget = freshness.default_budget(n_far, n_daily, n_mismatch)
        p = freshness.plan(live, n_far, budget)
        self.plan_rows = p.do
        self.reasons = {r["id"]: r[freshness.DUE_KEY] for r in p.do}
        self.due_ids = set(self.reasons) | {r["id"] for r in p.deferred}
        self.deferred_plan = len(p.deferred)
        logger.info(f"Source {self.sid}: freshness plan: live={len(live)} far={n_far} daily={n_daily} "
                    f"mismatch={n_mismatch} budget={budget} planned={len(p.do)} {p.counts()} "
                    f"deferred={len(p.deferred)}")

    def planned(self, row_id) -> bool:
        return row_id in self.reasons

    def priority(self, existing: Optional[dict]) -> int:
        """Queue order (AI budget): new events, then near-term (daily / mismatch), then the rest."""
        if not existing:
            return 0
        reason = self.reasons.get(existing.get("id"))
        if reason in freshness.DAILY_REASONS or reason == "mismatch":
            return 1
        if reason == "recheck" and not freshness.is_far(existing, self.source_type, self.today,
                                                         existing.get("next_early_bird_deadline")):
            return 1
        return 2

    # ---- per-row helpers
    def challenges(self) -> int:
        fp = http_fetch.last_fetch_problem
        # An extractor that never navigates the browser (DETAIL_NAVIGATION False, API-fed detail) is judged on its own
        # result: the browser's counter belongs to whatever page an earlier step left there, not to this read.
        navigates = getattr(getattr(self.agent, "extractor", None), "DETAIL_NAVIGATION", True) is not False
        browser_n = int(getattr(getattr(self.agent, "browser", None), "challenged_count", 0) or 0) if navigates else 0
        return browser_n + int(fp.get("blocked") or 0)

    def nav_challenges(self) -> int:
        """Challenges met by the browser's own navigations (BrowserController.nav_challenged_count) - C1: a rise during
        one read means a page of that read was an interstitial. 0 for an extractor that never navigates."""
        navigates = getattr(getattr(self.agent, "extractor", None), "DETAIL_NAVIGATION", True) is not False
        if not navigates:
            return 0
        return int(getattr(getattr(self.agent, "browser", None), "nav_challenged_count", 0) or 0)

    def mark(self, conference_id, outcome: str, dh: Optional[str] = None, seen: bool = True, fresh: bool = True) -> None:
        self.outcomes[outcome] = self.outcomes.get(outcome, 0) + 1
        try:
            if fresh:
                _db("mark_detail_read")(conference_id, outcome, dh, seen=seen)
            else:   # LOW e: an AI-deferred read keeps its old last_detail_at, so it is read first next night
                _db("mark_detail_read")(conference_id, outcome, dh, seen=seen, fresh=False)
        except Exception as e:  # noqa: BLE001
            logger.warning(f"  mark_detail_read failed for id={conference_id}: {type(e).__name__}: {e}")

    def ctx(self, *, corpus, authoritative, sessions, identity_titles=()):
        return data_contract.ContractContext(
            source_id=self.sid, writer="scraper", today=self.today, corpus=corpus,
            field_policy=self.field_policy, authoritative=set(authoritative or ()),
            source_facts=self.source_facts, sessions=sessions,
            identity_titles=[t for t in identity_titles if t], society_tokens=set(self.society),
            listing_hosts=set(self.listing_hosts))

    def stats(self) -> Dict[str, Any]:
        due = len(self.due_ids)
        done = len(self.done_ids & self.due_ids)
        failed = len(self.failed_ids & self.due_ids)
        out = {"freshness_due": due, "freshness_done": done, "freshness_failed": failed,
               "freshness_deferred": max(0, due - done - failed),
               "freshness_deferred_wall": self.deferred_wall, "freshness_offlist_capped": self.offlist_capped,
               "freshness_unreadable": self.unreadable, "detail_unchanged": self.unchanged,
               "contract_rejected": self.rejected, "unarchived": len(self.unarchived),
               "archived_duplicates_kept_archived": len(self.dup_skipped),
               "layout_unknown": self.layout_unknown, "recheck_all": self.recheck_all,
               "detail_outcomes": dict(self.outcomes)}
        out.update(self.ai.stats())
        return out


def _fast_path(existing: dict, cnt: _Counters, desc_stats) -> None:
    try:
        bump_last_seen(existing["id"])
        cnt.seen_bumped += 1
        cnt.skipped_unchanged += 1
        desc_stats.fast_skipped += 1
    except Exception as e:
        logger.warning(f"  bump_last_seen failed for id={existing['id']}: {e}")


def _detail_and_write(agent, source, shell, booking_url, new_hash, existing, *, via_hook, refresh_days,
                      always_redetail, summary, cnt: _Counters, desc_stats, rec: ShapeRecorder,
                      cx: Optional[_ContractRun] = None, on_listing: bool = True,
                      freshness_only: bool = False) -> str:
    """The slow path for one shell: fetch the detail page, run the extractor, validate, write. With `cx` None
    this is exactly the pre-Brief-F loop body (same decisions, same database calls). Returns an outcome code."""
    if cx is not None:
        cx.ai.start_row()
        chal0 = cx.challenges()
        nav0 = cx.nav_challenges()
    try:
        merged = agent.extract_detail_for_shell(shell)
    except LayoutUnknown as e:          # a parser met an unknown layout and nothing caught it: count it, keep going
        merged = {"_detail_failed": True, "_layout_unknown": str(e)[:200] or "layout unknown",
                  "conference_name": shell.get("title"), "booking_url": shell.get("booking_url"),
                  "source_url": shell.get("booking_url"), "pricing_tiers": []}
    cnt.redetailed += 1
    ai_deferred = cx.ai.end_row() if cx is not None else False
    # OB-T1: a server error (5xx / a redirect to the site's error page) on the event's own page; a listing placeholder title
    # (built from the URL); a course hub kept although its page shows a cancelled notice (upcoming sessions still listed)
    unreachable = merged.pop("_detail_unreachable", None)
    title_from_url = merged.pop("_title_from_url", False) is True
    hub_cancel_kept = merged.pop("_hub_cancel_kept", None)
    cancel_notice = merged.pop("_cancel_notice", None)       # D3-T1: None = own page not read; '' = read, no notice
    # Brief F private keys (absent for data-contract-off sources unless an extractor emits them): never stored
    layout = merged.pop("_layout_unknown", None)
    for sig in merged.pop("_header_signatures", None) or []:
        rec.note_header(sig)
    checked = merged.pop("_self_check", None)                # extractors/self_check.py: None = not checked tonight
    if checked is not None and cx is not None:
        cx.self_checks[booking_url] = checked
    disc_texts = merged.pop("_discovery_texts", None) or []
    ev_texts = merged.pop("_evidence_texts", None) or []
    specialty_v2 = merged.pop("_specialty_v2", False) is True
    title = str(shell.get("title") or "?")[:50]
    if layout:
        rec.detail_failed(f"{title}: layout unknown: {layout} ({booking_url})")
        rec.add_stat("layout_unknown")
        if cx is not None:
            cx.layout_unknown += 1
        logger.error(f"  {title}: parser met an unknown layout ({layout}) on {booking_url}; row kept")
    elif unreachable:
        # OB-T1: a server error is no sign of a layout change - counted apart, never as a failed parse
        rec.add_stat("details_unreachable")
    elif merged.get("_detail_failed") is True:
        rec.detail_failed(f"{title}: detail fetch failed ({booking_url})")
    else:
        rec.detail_parsed({k: v for k, v in merged.items() if not str(k).startswith("_")})
    if isinstance(merged.get("sessions"), list):
        rec.add_sessions(len(merged["sessions"]))

    page_html = merged.pop("_page_html", None)      # the page the browser already held (description_scrape)
    page_url = merged.pop("_page_url", None)
    captured = merged.pop("_captured_pages", None) or []     # pages the extractor fetched itself (contract sources)
    sessions_confirmed_empty = merged.pop("_sessions_confirmed_empty", False) is True
    detail_failed = merged.pop("_detail_failed", False) is True
    error_page = merged.pop("_detail_error_page", False) is True
    if unreachable:
        # OB-T1 (owner 2026-12-12): "unreachable" for this row - no detail proposals at all, the stored row is kept whole,
        # never 'error_page' (a server error is not a gone page). Stored outcome 'failed' (the column's vocabulary); a row
        # still on today's listing is seen. A shell with no stored row is not inserted (nothing was read).
        cnt.unreachable_reads += 1
        cnt.unreachable_url = cnt.unreachable_url or booking_url
        if not existing:
            logger.warning(f"  {title}: skipped: own page unreachable ({unreachable}); nothing inserted ({booking_url})")
            return "unreachable_skipped"
        if cx is not None:
            cx.mark(existing["id"], "failed", None, seen=False)
            cx.failed_ids.add(existing["id"])
            cx.outcomes["unreachable"] = cx.outcomes.get("unreachable", 0) + 1
        logger.warning(f"  {title}: own page unreachable ({unreachable}); stored row kept, nothing proposed "
                       f"({booking_url})")
        if on_listing:
            try:
                bump_last_seen(existing["id"])          # still on today's listing: seen
                cnt.seen_bumped += 1
            except Exception as e:
                logger.warning(f"  bump_last_seen failed for id={existing['id']}: {e}")
        return "unreachable"
    if detail_failed and title_from_url and not existing:
        # OB-T1 B: the shell's title is a placeholder built from the URL; a failed read gives no real title -> no new row
        logger.warning(f"  {title}: skipped: detail read failed and the only title is built from the URL ({booking_url})")
        return "title_placeholder_skipped"
    if hub_cancel_kept and cx is not None and existing:
        try:
            _db("record_contract_flag")(cx.ctx(corpus=[], authoritative=(), sessions=[]), existing["id"], "archived",
                                        HUB_CANCEL_KEPT_FLAG, f"{hub_cancel_kept} ({booking_url})"[:500],
                                        source_id=source["id"])
        except Exception as e:  # noqa: BLE001
            logger.warning(f"  hub-cancel flag not recorded for id={existing['id']}: {type(e).__name__}: {e}")
    if cx is not None and existing and (error_page or detail_failed or layout):
        # Data contract: a failed read never writes. The stored row is kept whole (the ACEP venue loss came
        # from a failed read writing NULLs); only the attempt is recorded.
        outcome = "error_page" if error_page else ("blocked" if cx.challenges() > chal0 else "failed")
        cx.mark(existing["id"], outcome, None, seen=False)
        cx.failed_ids.add(existing["id"])
        logger.warning(f"  {title}: detail read {outcome}; stored row kept ({booking_url})")
        if on_listing and not error_page:
            try:
                bump_last_seen(existing["id"])          # still on today's listing: seen
                cnt.seen_bumped += 1
            except Exception as e:
                logger.warning(f"  bump_last_seen failed for id={existing['id']}: {e}")
        return outcome
    if cx is not None and existing:
        # Fix wave 3 (C1): a read that did not raise but is not a read of THIS event (challenge / cookie wall / partial
        # render / another page) is treated like a failed one: nothing is written, nothing deleted, the row is kept.
        # FW5 (M-3): the stored title and the listing title only - never the name the extractor read off this page
        titles = [existing.get("conference_name"), shell.get("title")]
        own_keys = {_url_key(u) for u in (booking_url, page_url, existing.get("source_url")) if u}
        own_texts = [(getattr(c, "text", ""), getattr(c, "html", "") or "") for c in captured
                     if not isinstance(c, dict) and _url_key(getattr(c, "url", None)) in own_keys]
        degraded = _degraded_read(page_html, titles, own_texts, ignore=cx.society)
        if degraded is None and cx.nav_challenges() > nav0:
            degraded = "challenge_during_read"
        if degraded:
            outcome = "blocked" if degraded.startswith("challenge") else "failed"
            cx.mark(existing["id"], outcome, None, seen=False)
            cx.failed_ids.add(existing["id"])
            cx.outcomes["degraded_" + degraded] = cx.outcomes.get("degraded_" + degraded, 0) + 1
            logger.warning(f"  {title}: own page not usable ({degraded}); read counted {outcome}, stored row kept "
                           f"({booking_url})")
            if on_listing and outcome == "failed":
                try:
                    bump_last_seen(existing["id"])          # still on today's listing: seen
                    cnt.seen_bumped += 1
                except Exception as e:
                    logger.warning(f"  bump_last_seen failed for id={existing['id']}: {e}")
            return outcome
    if (existing and cancel_notice is not None and not ai_deferred
            and not (error_page or detail_failed or layout)):
        # D3-T1: a successful read of the own page sets (notice found) or clears (no notice) the row's cancel_notice -
        # before the unchanged / no-write paths below, so a notice is reported every night it is on the page
        _apply_cancel_notice(source, existing["id"], existing, cancel_notice, booking_url, title, cx)
    if error_page and not existing:
        # The event page is the site's own error page: the shell alone is not worth a row.
        cnt.skipped_error_pages += 1
        logger.warning(f"  {shell.get('title', '?')[:50]}: skipped: event page is an error page "
                       f"({booking_url})")
        return "error_page_skipped"
    if detail_failed and always_redetail and existing:
        # Course hub: a failed/challenged detail fetch carries only shell data. Writing it
        # would null dates/city/format and reset event_type; just record that we saw the row.
        logger.warning(f"  {shell.get('title', '?')[:50]}: detail fetch failed; stored row kept "
                       f"(last_seen bumped only)")
        try:
            bump_last_seen(existing["id"])
            cnt.seen_bumped += 1
        except Exception as e:
            logger.warning(f"  bump_last_seen failed for id={existing['id']}: {e}")
        return "failed"
    location_authoritative = (merged.pop("_location_authoritative", False) is True
                              or merged.get("schedule_type") is not None)
    specialty_authoritative = merged.pop("_specialty_authoritative", False) is True
    merged.pop("_invitation_only", None)      # display-only hint, not a column
    merged.pop("_organiser_not_from_page", None)   # organiser-hook hint (llm_agent), not a column
    walk_incomplete = merged.pop("_walk_incomplete", False) is True
    centres_in = merged.pop("_centres", None)
    centres_complete = merged.pop("_centres_complete", False) is True
    evidence = set(merged.pop("_evidence", None) or [])
    evidence_aware = bool(merged.pop("_evidence_aware", False))
    disc = merged.pop("_discovery_evidence", None)
    # FW7 (NEW-H1): discovery could not read a fee / registration candidate tonight (fetch failed / timed out). Used ONLY as
    # the contract tier write's `partial_read` below (never the ALWAYS_REDETAIL keep-stored rule above it)
    fee_read_incomplete = _fees_read_incomplete(disc)
    # Pricing fix (Dec 2026): a source on PRICING_MAP_SOURCES / PRICING_COMPARE_SOURCES. An incomplete pricing-step read
    # keeps the stored tiers exactly like an incomplete discovery fee read; the compare line goes to the run log
    if merged.pop("_pricing_read_incomplete", False) is True:
        fee_read_incomplete = True
    map_complete = merged.pop("_pricing_map_complete", False) is True
    map_none = merged.pop("_pricing_map_none", False) is True
    map_ai = merged.pop("_pricing_map_ai", False) is True
    pricing_unproven = merged.pop("_pricing_unproven", False) is True
    pmap_info = merged.pop("_pricing_map", None)
    if pmap_info:
        logger.info(f"  pricing_map {merged.get('conference_name', '?')[:50]!r}: "
                    f"{json.dumps(pmap_info, default=str)[:2000]}")
    if disc and (disc.get("filled") or disc.get("deferred") or disc.get("evidence")):
        logger.info(f"  discovery_evidence {merged.get('conference_name', '?')[:50]!r}: "
                    f"{json.dumps(disc, default=str)[:1500]}")

    # Detect whether the SOFT (LLM-dependent) fields succeeded. We use
    # these as the proxy for "the LLM call worked" — they're the parts
    # most likely to fail under rate-limit pressure. If they're both
    # null, leave listing_hash NULL so the next scrape retries. Other
    # fields like pricing/format come from deterministic HTML parsing
    # and don't tell us anything about LLM health.
    detail_succeeded = bool(
        merged.get("description")
        or merged.get("specialty")
    )

    # Stamp the row with source_id, hash (only if detail succeeded),
    # timestamps, and a canonical source_url
    merged["source_id"] = source["id"]
    merged["listing_hash"] = new_hash if detail_succeeded else None
    now_iso = datetime.utcnow().isoformat()
    merged["last_seen_at"] = now_iso
    merged["last_detail_at"] = now_iso if detail_succeeded else None
    if not merged.get("source_url"):
        merged["source_url"] = booking_url
    if cx is not None and existing and not on_listing:
        # re-read from its stored URL (not on today's listing): keep the row's key, never stamp a listing hash
        merged["source_url"] = existing.get("source_url") or merged["source_url"]
        merged.pop("listing_hash", None)

    # Validate before insert/update
    validation = validate_conference(merged)
    if not validation["valid"]:
        summary["errors_encountered"] += 1
        msg = f"Validation failed for '{merged.get('conference_name', '?')}': {validation.get('warnings')}"
        logger.warning(msg)
        if not summary["error_details"]:
            summary["error_details"] = msg
        if cx is not None and existing:
            cx.mark(existing["id"], "failed", None, seen=False)
            cx.failed_ids.add(existing["id"])
        return "invalid"

    cleaned = validation["data"]
    payload = dict(cleaned) if cx is not None else None      # the extracted payload, before derived fields
    tiers = cleaned.pop("pricing_tiers", []) or []
    tiers_rejected = False
    if tiers and not tiers_have_provenance(tiers):
        # write boundary: a batch without own_page/strong evidence is never written,
        # and the stored tiers are left alone (no delete either)
        tiers_rejected = True
        logger.warning(f"  provenance_rejected: {cleaned.get('conference_name', '?')[:50]!r} "
                       f"{len(tiers)} tier(s) carry no evidence_url/identity - dropped, stored tiers kept")
        tiers = []
    # course_sessions is a sidecar payload, not a conferences column
    sessions = cleaned.pop("sessions", None)
    dedupe_from = None                     # EV-D7: the stored address of the row this new event was folded into
    if not existing and cx is not None:
        twin, rule = _dedupe_twin(source, cx, cleaned, sessions, booking_url, always_redetail)
        if twin is not None:
            if error_page or detail_failed or layout:
                logger.warning(f"DEDUPE source {source['id']}: #{twin['id']} kept; failed read of '{title}' not inserted "
                               f"({booking_url})")
                return "dedupe_failed_read"
            existing = twin
            dedupe_from = twin.get("source_url")
            cx.deduped_ids.add(twin["id"])
            new_addr = cleaned.get("source_url") or booking_url
            if cx.live_rows is not None and twin["id"] in cx.live_rows:
                cx.live_rows[twin["id"]]["source_url"] = new_addr
            logger.info(f"  dedupe ({rule}): #{twin['id']} {dedupe_from} -> {new_addr}")
            if cancel_notice is not None and not ai_deferred:
                _apply_cancel_notice(source, twin["id"], twin, cancel_notice, booking_url, title, cx)
    today_iso = date.today().isoformat()
    future_sessions: list = []
    unarchive_note = None
    location_forced: set = set()      # derived location keys that overwrite stored values
    if sessions is not None:
        # Course sessions are the schedule of record: the parent spans the future
        # sessions, and only a future session un-archives it (the validator's
        # archived=False default must not un-archive a finished course).
        future_sessions = _future_sessions(sessions, today_iso)
        cleaned.update(_session_parent_fields(future_sessions))
        if future_sessions:
            places = session_places(future_sessions)
            loc_fields = _place_summary(places)
            cleaned.update(loc_fields)
            location_forced |= set(loc_fields)
            if cx is not None:
                # OR-TA (contract-on sources only): one session city -> the parent's city (+ its one venue)
                cleaned.update(_derive_session_place(cleaned, existing, places,
                                                     [x.get("venue_name") for x in future_sessions]))
            if not cleaned.get("schedule_type"):
                cleaned["schedule_type"] = "sessions"
                location_forced.add("schedule_type")
            cleaned["archived"] = False
            if existing and existing.get("archived"):
                unarchive_note = (f"un-archived course {existing['id']}: "
                                  f"{len(future_sessions)} future sessions")
        elif existing:
            cleaned["archived"] = bool(existing.get("archived"))
    elif always_redetail and existing and existing.get("archived"):
        # Course hub row without a session list: the page's own date decides (the validator's
        # archived=False default must not un-archive a past row, nor leave a re-dated one archived).
        key = "start_date" if cleaned.get("is_on_demand", existing.get("is_on_demand")) else "end_date"
        dated = (cleaned.get(key) or cleaned.get("start_date")
                 or existing.get(key) or existing.get("start_date"))
        if dated and str(dated) >= today_iso:
            cleaned["archived"] = False
            unarchive_note = f"un-archived {existing['id']}: page now dates it {dated}"
        else:
            cleaned["archived"] = True

    if sessions is not None and tiers:
        # A per-session tier whose session was dropped (past, or list not stored) must not
        # fall through as a course-level tier: that would duplicate the fee.
        kept_idx = {x["_idx"] for x in future_sessions if "_idx" in x}
        tiers = [t for t in tiers
                 if t.get("_session_idx") is None or t["_session_idx"] in kept_idx]

    # Course hub that keeps its stored sessions (empty unconfirmed list, sessions omitted after an
    # incomplete walk, or a page that yielded no soft fields): the stored schedule stays the
    # truth, so the parent row's dates come from it and the write is non-destructive.
    keep_stored = False
    stored_future: list = []
    if always_redetail and existing:
        no_list = sessions is None or (not sessions and not sessions_confirmed_empty)
        stored_future = _stored_future_sessions(existing["id"]) if no_list else []
        if stored_future:
            keep_stored = True
            cleaned.update(_session_parent_fields(stored_future))
            places = [{"city": x.get("city"), "region": x.get("region")} for x in stored_future]
            loc_fields = _place_summary(places)
            cleaned.update(loc_fields)
            location_forced |= set(loc_fields)
            if cx is not None:
                cleaned.update(_derive_session_place(cleaned, existing, places,
                                                     [x.get("venue_name") for x in stored_future]))
            cleaned["archived"] = False
            evidence |= {"start_date", "end_date"}
            if existing.get("archived"):
                unarchive_note = (f"un-archived course {existing['id']}: "
                                  f"{len(stored_future)} stored future sessions")
        elif sessions is not None and no_list:
            keep_stored = True
        elif not detail_succeeded or walk_incomplete:
            keep_stored = True

    # Sessions have run out (any source, hub or not): the multi-location summary and the 'sessions'
    # schedule type describe sessions that no longer exist. local_centres / none_published rows
    # (schedule set elsewhere, not by sessions) are never touched here.
    if existing and sessions is not None and not future_sessions and not stored_future:
        eff_type = cleaned["schedule_type"] if "schedule_type" in cleaned else existing.get("schedule_type")
        if eff_type == "sessions":
            stale = {k: None for k in LOCATION_SUMMARY_KEYS}
            stale["schedule_type"] = None
            cleaned.update(stale)
            location_forced |= set(stale)

    # Local-centre courses (dates set by centres): centres from a COMPLETE non-empty walk replace the
    # stored ones; a partial or empty read keeps what is stored (never wipes) and the summary is
    # derived from the stored rows.
    centres_to_store: list = []
    if centres_in is not None:
        incoming = _clean_centres(centres_in)
        if centres_complete and incoming:
            centres_to_store = incoming
            summary_src = incoming
        elif existing:
            summary_src = _clean_centres(get_course_centres(existing["id"]))
        else:
            summary_src = []
        loc_fields = _centre_summary(summary_src)
        cleaned.update(loc_fields)
        location_forced |= set(loc_fields)

    if location_authoritative:
        evidence |= {k for k in _STRUCTURAL_KEYS if k in cleaned}
    if specialty_authoritative and "specialty" in cleaned:
        evidence.add("specialty")
    evidence |= location_forced

    ctx = None
    dh = None
    future = None
    if cx is not None:
        payload["sessions"] = future_sessions if sessions is not None else None
        future = _future_found(cleaned, future_sessions, stored_future, today_iso)
        cleaned.pop("last_detail_at", None)          # bookkeeping: database.mark_detail_read stamps it
        authoritative = set()
        if location_authoritative:
            authoritative |= {k for k in _STRUCTURAL_KEYS if k in cleaned}
        if specialty_authoritative:
            authoritative.add("specialty")
        id_row = {**_existing_row(existing), **{k: v for k, v in cleaned.items() if v not in (None, "")}}
        corpus = _evidence_corpus(page_html, page_url, booking_url, disc_texts, ev_texts)
        row_key = _url_key((existing or {}).get("source_url") or booking_url)
        for u in {cleaned.get("organiser_url"), cleaned.get("booking_url")}:
            if u and _url_key(u) not in (row_key, _url_key(booking_url)):
                cx.note_declared(row_key, u)
        corpus += _captured_corpus(
            captured, id_row,
            own_urls=[booking_url, page_url, (existing or {}).get("source_url"), cleaned.get("source_url")],
            declared_urls=[cleaned.get("organiser_url"), cleaned.get("booking_url")],
            shell_titles=[t for t in cx.titles if _name_key(t) not in
                          {_name_key((existing or {}).get("conference_name")), _name_key(shell.get("title")),
                           _name_key(cleaned.get("conference_name"))}],
            shared_urls=cx.shared_urls(row_key), ignore=cx.society)
        ctx = cx.ctx(corpus=corpus, authoritative=authoritative,
                     sessions=(future_sessions if sessions is not None else (stored_future or None)),
                     identity_titles=([existing.get("conference_name"), shell.get("title")] if existing else []))
        dh = detail_hash(payload, _verdict_fingerprint(cleaned, _existing_row(existing) if existing else None,
                                                       tiers, ctx))
        if existing:
            was_archived = bool(existing.get("archived"))
            no_write = None
            dup = cx.duplicate_of(existing, cleaned) if was_archived and future else None
            if was_archived and not future:
                no_write = "archived_no_future"   # an archived row whose page shows nothing ahead: nothing to write
            elif dup:
                # the page is ahead, but another live row already IS this event: un-archiving would duplicate it
                no_write = "archived_duplicate"
                cx.dup_skipped.append(existing["id"])
                logger.warning(f"  {title}: archived {existing['id']} not un-archived: "
                               + (f"same event as live {dup}" if dup > 0 else "live rows unknown (fail closed)"))
            elif (not was_archived and existing.get("detail_hash") == dh
                    and existing["id"] not in cx.mismatch_ids and not dedupe_from):
                no_write = "unchanged"
            if no_write:
                new_lh = cleaned.get("listing_hash")
                if on_listing and new_lh and new_lh != existing.get("listing_hash"):
                    # bookkeeping only: without it a changed listing card would re-trigger this read every night
                    try:
                        update_conference(existing["id"], {"listing_hash": new_lh}, ctx=ctx,
                                          existing=_existing_row(existing))
                    except Exception as e:  # noqa: BLE001
                        logger.warning(f"  listing_hash update failed for id={existing['id']}: {e}")
                cx.mark(existing["id"], "ok", dh if no_write == "unchanged" else None,
                        seen=True if no_write == "unchanged" else on_listing)
                cx.done_ids.add(existing["id"])
                cnt.skipped_unchanged += 1            # a successful read with nothing to write
                if no_write == "unchanged":
                    cx.unchanged += 1
                    # OR-FW2: a re-read that writes nothing still re-confirms the values it returned equal to the stored row
                    clear_confirmed_flags(existing["id"], source["id"],
                                          [k for k, v in cleaned.items() if not _empty(v) and existing.get(k) == v])
                    description_scrape.on_detail(    # never raises; stores the page text (own fingerprint decides)
                        existing["id"], cleaned=cleaned, existing=existing, html=page_html, url=page_url,
                        source=source, prices=description_scrape.prices_from_tiers(tiers), stats=desc_stats)
                return no_write
            if ai_deferred:
                # AI budget spent: this re-read keeps the stored soft fields (never nulls or replaces them
                # with a no-AI guess); a deterministic specialty (v2 / extractor-authoritative) still lands.
                cleaned.pop("description", None)
                if not (specialty_authoritative or specialty_v2):
                    cleaned.pop("specialty", None)

    try:
        if existing:
            # Update only changed fields (cheaper, less log noise)
            if keep_stored or (refresh_days and (via_hook or evidence_aware)) or (cx is not None and freshness_only):
                # A hook-only re-detail (listing unchanged), or an extractor that
                # reports its own evidence (ESMO), must never erase stored
                # location/type data when the page yields nothing. Any other
                # re-detail (the listing changed, self-heal) keeps plain semantics,
                # so a real move in-person -> online or a cleared deadline lands.
                # (Data contract: a freshness-only re-read is held to the same rule.)
                changes = _non_destructive_changes(existing, cleaned, evidence)
                if keep_stored:
                    # a page that yielded nothing must not flip stored True flags to the validator's False defaults
                    for k in ("cpd_accredited", "is_on_demand", "is_flagship", "is_sold_out"):
                        if existing.get(k) is True and changes.get(k) is False:
                            changes.pop(k)
            elif cx is not None:
                changes = _contract_changes(existing, cleaned, allow_null=evidence)
            else:
                changes = {k: v for k, v in cleaned.items() if existing.get(k) != v}
            if cx is not None and existing.get("archived") and changes.get("archived") is False:
                changes.pop("archived")                  # un-archived below, through the contract (logged)
            if dedupe_from is not None:
                # EV-D7: the row moves to the address the listing links now (whatever the change rule above kept)
                new_addr = cleaned.get("source_url") or booking_url
                if new_addr and new_addr != existing.get("source_url"):
                    changes["source_url"] = new_addr
            # OR-FW1 (N1): the values tonight's read returned unchanged re-confirm (clear) their kept-unconfirmed flags
            confirmed = (sorted(k for k, v in cleaned.items()
                                if k not in changes and not _empty(v) and existing.get(k) == v) if cx is not None else [])
            if changes:
                if cx is not None:
                    update_conference(existing["id"], changes, ctx=ctx, existing=_existing_row(existing),
                                      confirmed=confirmed)
                else:
                    update_conference(existing["id"], changes)
            elif cx is not None and confirmed:
                # OR-FW2: nothing to write - still clear the open flags of re-confirmed non-evidence fields (cache only)
                clear_confirmed_flags(existing["id"], source["id"], confirmed)
            conference_id = existing["id"]
            summary["conferences_updated"] += 1
            if dedupe_from is not None:
                cnt.deduped += 1
                rec.set_stat("dedupe_updates", cnt.deduped)
                logger.info(f"DEDUPE source {source['id']}: #{conference_id} updated instead of inserting "
                            f"'{str(cleaned.get('conference_name') or title)[:80]}'")
        else:
            if cx is not None:
                conference_id = insert_conference(cleaned, ctx=ctx)
                if conference_id is None:
                    cx.rejected += 1
                    cx.outcomes["rejected"] = cx.outcomes.get("rejected", 0) + 1
                    logger.warning(f"  {title}: new row refused by the data contract (quarantined)")
                    return "rejected"
            else:
                conference_id = insert_conference(cleaned)
            summary["conferences_inserted"] += 1
            if cancel_notice and conference_id is not None and not (error_page or detail_failed or layout):
                _apply_cancel_notice(source, conference_id, None, cancel_notice, booking_url, title, cx)
        conf_row = None
        if cx is not None:
            conf_row = {**_existing_row(existing), **cleaned, "id": conference_id}

        # ---- Sessions (course_sessions) ----
        # For course rows: delete-and-reinsert sessions every detail
        # re-fetch so the table mirrors the source page. Then map any
        # per-session pricing tiers to the new session UUIDs.
        idx_to_session_id: Dict[int, str] = {}
        carried: list = []
        if (sessions is not None and not sessions and not sessions_confirmed_empty
                and (always_redetail or (via_hook and existing))):
            # Course hubs (re-read nightly) and hook-only re-details: an empty list is not
            # proof the page has no sessions (parse miss, layout change), so keep what is
            # stored unless the extractor confirmed it. Other re-details mirror the list.
            logger.warning(f"  {cleaned.get('conference_name', '?')[:50]}: no sessions parsed and "
                           f"not confirmed empty; kept stored sessions (delete skipped)")
        elif sessions is not None:
            if cx is not None:
                # fix wave 3: judged first; an identical schedule writes nothing; the result is aligned with the input
                # (None = refused), and the tiers of replaced sessions come back as `carried` (they cascade on delete)
                inserted, carried = replace_course_sessions(conference_id, future_sessions, ctx=ctx, conf=conf_row)
            else:
                delete_course_sessions(conference_id)
                inserted = insert_course_sessions(conference_id, future_sessions)
            # Pair returned rows with input order (insert preserves order
            # in PostgREST) — gives us per-row UUIDs to wire into pricing.
            for src, dst in zip(future_sessions, inserted):
                if "_idx" in src and dst and dst.get("id"):
                    idx_to_session_id[src["_idx"]] = dst["id"]
        if centres_to_store:
            n = replace_course_centres(conference_id, centres_to_store)
            logger.info(f"  {cleaned.get('conference_name', '?')[:50]}: {n} course centres stored")
        elif centres_in is not None:
            logger.warning(f"  {cleaned.get('conference_name', '?')[:50]}: centre walk "
                           f"{'complete but empty' if centres_complete else 'incomplete'}; "
                           f"kept stored centres")
        if unarchive_note and cx is None:
            logger.info(f"  {unarchive_note}")

        # ---- Pricing tiers (with optional session_id wiring) ----
        if not tiers and refresh_days and existing and existing.get("pricing_tiers"):
            logger.info(f"  {cleaned.get('conference_name', '?')[:50]}: no tiers parsed; "
                        f"kept {len(existing['pricing_tiers'])} stored tier(s) (delete skipped)")
        if cx is not None:
            # fix wave 3 (C2b / H2): check_tiers BEFORE any delete; a per-session tier whose session was not stored is
            # dropped (never a course-level duplicate). FW8 owner rule 2026-12-09: stored tiers are replaced only after a
            # COMPLETE read (database.replace_pricing_tiers), so every call passes the walk state as `partial_read`
            tiers = [t for t in tiers if t.get("_session_idx") is None or t["_session_idx"] in idx_to_session_id]
            for t in tiers:
                sidx = t.pop("_session_idx", None)
                if sidx is not None:
                    t["session_id"] = idx_to_session_id[sidx]
            if map_complete and not tiers_rejected:
                # pricing fix (Dec 2026): a complete read of the mapped place owns this event's prices
                replace_pricing_tiers(conference_id, tiers, ctx=ctx, conf=conf_row, carried=carried,
                                      partial_read=walk_incomplete or fee_read_incomplete, map_owned=True,
                                      map_none=map_none, map_ai=map_ai)
            elif not tiers_rejected and (tiers or carried or not (refresh_days or keep_stored)):
                # FW8: an incomplete fee walk (extractor `_walk_incomplete` / a failed discovery fee fetch) keeps the stored
                # tiers unchanged and flagged; tonight's kept tiers wait for a complete read
                replace_pricing_tiers(conference_id, tiers, ctx=ctx, conf=conf_row, carried=carried,
                                      partial_read=walk_incomplete or fee_read_incomplete)
            elif existing or carried:
                # no tiers to judge tonight (empty parse on a non-destructive source / a batch without provenance).
                # FW8 owner rule 2026-12-09 (supersedes FW5 / FW6 here): purge_only never removes a stored tier - the
                # stored set stays unchanged and is flagged `stored_tiers_kept_unconfirmed`; carried session tiers are
                # re-inserted. Old junk goes in the one-off clean-up (tools/cleanup_stored_junk.py), not nightly
                replace_pricing_tiers(conference_id, [], ctx=ctx, conf=conf_row, carried=carried, purge_only=True,
                                      partial_read=walk_incomplete or fee_read_incomplete)
            tiers_written = True
            if pricing_unproven and not (existing and existing.get("pricing_tiers")) and not carried:
                # 18 Dec 2026: a switched-on source's event that neither the pricing step nor the reader could prove a
                # price for, with none stored: no price shown (organiser link), and flagged for a look
                _db("record_contract_flag")(ctx, conference_id, "pricing_tiers", "pricing_unproven",
                                            "no price proven by the pricing step or the reader")
        else:
            tiers_written = False
        if not tiers_written and (tiers or not (refresh_days or keep_stored)) and not tiers_rejected:
            # opted-in sources never wipe stored fees on an empty parse
            delete_pricing_tiers(conference_id)
        if tiers and not tiers_written:
            for t in tiers:
                sidx = t.pop("_session_idx", None)
                if sidx is not None and sidx in idx_to_session_id:
                    t["session_id"] = idx_to_session_id[sidx]
            insert_pricing_tiers(conference_id, tiers)
        if cx is not None:
            if existing and existing.get("archived") and future:
                reason = unarchive_note or f"re-read of {existing['id']}: {future}"
                try:
                    if _db("unarchive_conference")(existing["id"], reason, ctx):
                        cx.unarchived.append(existing["id"])
                        logger.info(f"  un-archived {existing['id']} ({reason})")
                except Exception as e:  # noqa: BLE001
                    logger.warning(f"  unarchive failed for id={existing['id']}: {type(e).__name__}: {e}")
            cx.mark(conference_id, "ok", None if ai_deferred else dh, seen=True, fresh=not ai_deferred)
            if existing:
                cx.done_ids.add(existing["id"])
        description_scrape.on_detail(    # never raises; stores the page text, flag-gated description
            conference_id, cleaned=cleaned, existing=existing, html=page_html, url=page_url,
            source=source, prices=description_scrape.prices_from_tiers(tiers), stats=desc_stats)
    except Exception as db_error:
        summary["errors_encountered"] += 1
        msg = f"DB error for '{cleaned.get('conference_name', '?')}': {db_error}"
        logger.warning(msg)
        if not summary["error_details"]:
            summary["error_details"] = msg
        return "db_error"
    return "written"


def _shell_decision(source, shell, existing_cache, refresh_days, hook_allowed_ids, always_redetail):
    """(booking_url, new_hash, existing, via_hook, listing_trigger): the pre-Brief-F skip-or-extract rule."""
    booking_url = shell.get("booking_url") or _synthesise_source_url(source, shell)
    new_hash = _compute_listing_hash(shell)

    if refresh_days and booking_url in existing_cache:
        existing = existing_cache[booking_url]
    else:
        try:
            existing = get_conference_by_source_url(booking_url)
        except Exception as e:
            logger.warning(f"  Lookup failed for {booking_url[:60]}: {e}")
            existing = None

    # Fast path: nothing changed at the listing level → just confirm
    # presence. BUT: the listing hash is computed from listing-card
    # fields only, so when a source later publishes details on the
    # event detail page (e.g. RCGP filling in the Primary venue
    # closer to the event date), the hash stays the same and the row
    # would never get re-extracted. To make incremental scrapes
    # SELF-HEALING for late-published detail data, force a re-fetch
    # whenever key detail-page fields are still pending:
    #   - event_format unknown (couldn't determine in-person vs online)
    #   - in-person event but venue or city not yet known
    # Online events with venue/city deliberately null fast-skip as
    # before — those nulls are correct, not pending.
    fmt = (existing or {}).get("event_format") if existing else None
    needs_refresh_for_pending_fields = bool(existing) and (
        fmt is None
        or (fmt == "in_person" and not (existing.get("venue_name") and existing.get("city")))
    )
    # Opt-in hook (see pre-pass above): a capped, oldest-first set of
    # stale tier-less rows is re-detailed even when the hash matches.
    # `via_hook`: this re-detail exists ONLY because of the hook (listing
    # unchanged, no self-heal need), so it is held to the non-destructive rule.
    via_hook = False
    if existing and refresh_days and not needs_refresh_for_pending_fields and not always_redetail:
        needs_refresh_for_pending_fields = existing["id"] in hook_allowed_ids
        via_hook = needs_refresh_for_pending_fields and existing.get("listing_hash") == new_hash
    listing_trigger = not (existing and existing.get("listing_hash") == new_hash
                           and not needs_refresh_for_pending_fields and not always_redetail)
    return booking_url, new_hash, existing, via_hook, listing_trigger


def _row_owner_elsewhere(source: Dict[str, Any], existing: Optional[Dict[str, Any]]) -> Any:
    """OR-FW10 (owner rule 2026-12-11): an existing row belongs to its stored source_id. Returns that other source's id when
    `existing` is owned by a source other than the one being scraped, else None (no row, no owner stored, or our own row).
    Strict for every owner state: an inactive owner or an archived row is not adopted either (only the owner source - or an
    owner decision - moves a row; adoption would need a scraper_sources lookup per hit and would contradict the
    database.update_conference refusal of a source_id change, which holds for every caller)."""
    if not existing:
        return None
    owner = existing.get("source_id")
    if owner is None or str(owner) == str(source.get("id")):
        return None
    return owner


def _skip_foreign_row(source: Dict[str, Any], booking_url: str, existing: Optional[Dict[str, Any]], cnt: "_Counters",
                      rec: Optional[ShapeRecorder] = None) -> bool:
    """True when this source's shell for `booking_url` matched a row owned by another source: nothing is read, written or
    marked seen for it; one INFO line names both sources and the row."""
    owner = _row_owner_elsewhere(source, existing)
    if owner is None:
        return False
    cnt.foreign_skipped += 1
    logger.info(f"Source {source.get('id')}: {str(booking_url)[:90]} is row {existing.get('id')} owned by source "
                f"{owner}; this source's shell for it is skipped (a row changes only on its own source's read)")
    if rec is not None:
        rec.set_stat("foreign_rows_skipped", cnt.foreign_skipped)
    return True


# EV-D7 (owner 2026-12-14), simplified NT-1 (owner night 2026-12-14): a site that moves its pages (RCPCH courses: the old
# address answers 301 to the new one, the listing links only the new one) must not get a second row. Before a contract-on
# scrape INSERTS a row, _dedupe_twin looks for the stored live row of the SAME source whose OLD address now REDIRECTS to the
# new row's address; exactly one -> that row is updated instead (its source_url moves to the new address; every field
# change still goes through the data contract) and one line is logged:
#   DEDUPE source N: #old updated instead of inserting '<title>'
# The ONLY fold rule (owner's standing rule: act only on unambiguous evidence - the redirect IS the evidence):
#   M3 old address redirects here: a live row of this source that is NOT on tonight's listing, with the same start_date
#      (the probe filter only), whose stored source_url answers (HEAD, redirects followed, the scraper's normal agent,
#      robots honoured: http_fetch.final_url) with a final URL equal to the new row's address. One request per row per run,
#      cached on the run, at most DEDUPE_REDIRECT_CAP requests per source per run (Level 2: 25). Format / time / place
#      differences are NOT grounds to insert a copy: they are field updates the data contract judges.
# Removed by NT-1: the title + start-date fold (M2) and the "landed on a stored address" rule (M1). Same-source rows with
# the same title key and start date are listed nightly by coverage_report.py as "Possible duplicates" for the owner and
# are never merged automatically.
# Safety (any one -> no match, the row is inserted as before):
#   S1 same source only (live rows of this source; the fresh row is checked against OR-FW10 _row_owner_elsewhere), live only;
#   S2 exactly one candidate (two or more stored = ambiguous, logged); a row already folded tonight is never folded again;
#   S3 the candidate's own address is NOT on today's listing (both addresses listed = two listed events);
#   S4 course hubs (ALWAYS_REDETAIL) and courses with sessions (tonight's read has sessions, or the candidate has a future
#      session / a sessions or local-centres schedule);
#   S6 the candidate is unchanged since run start (fresh lookup by its stored URL, still live, same id);
#   S7 a failed / error / unknown-layout read never updates the candidate; the copy is not inserted either.
# Contract-off sources keep their pre-Brief-F behaviour byte for byte (the switch rule; production runs DATA_CONTRACT_SOURCES=all).
DEDUPE_SESSION_SCHEDULES = ("sessions", "local_centres")
DEDUPE_REDIRECT_CAP = 25


def _resolve_final_url(url: str) -> Optional[str]:
    """The final URL of `url` after redirects (one HEAD through http_fetch.final_url), None when unknown."""
    from extractors import http_fetch
    return http_fetch.final_url(url)


def _redirect_twins(source: dict, cx, rows: List[dict], new_url: str, sd: str, own_keys: set) -> List[dict]:
    """M3: live rows of this source off tonight's listing, dated `sd`, whose stored address now redirects to `new_url`."""
    cache = getattr(cx, "redirect_cache", None)
    target = _url_key(new_url)
    if cache is None or not target or not sd:
        return []
    out: List[dict] = []
    for r in sorted(rows, key=lambda r: str(r.get("id"))):
        k = _url_key(r.get("source_url"))
        if str(r.get("start_date") or "")[:10] != sd or not k or k == target or k in own_keys or k in cx.listed_keys:
            continue
        url = _readable_url(r)
        if not url:
            continue
        rid = r.get("id")
        if rid not in cache:
            if cx.redirect_probes >= DEDUPE_REDIRECT_CAP:
                cx.redirect_capped += 1
                if cx.redirect_capped == 1:
                    logger.info(f"DEDUPE source {source.get('id')}: redirect checks capped at {DEDUPE_REDIRECT_CAP} this run")
                continue
            cx.redirect_probes += 1
            try:
                cache[rid] = _resolve_final_url(url)
            except Exception as e:  # noqa: BLE001
                logger.info(f"DEDUPE source {source.get('id')}: redirect check of #{rid} failed ({type(e).__name__})")
                cache[rid] = None
        fin = cache.get(rid)
        if fin and _url_key(fin) == target:
            out.append(r)
    return out


def _dedupe_twin(source: dict, cx: Optional["_ContractRun"], cleaned: dict, sessions, booking_url: str,
                 always_redetail: bool) -> tuple:
    """(row, rule) of the stored live row whose old address redirects to this new event, or (None, why-not).
    See the EV-D7 / NT-1 block above: the redirect is the only fold rule."""
    if cx is None:
        return None, "contract_off"
    if always_redetail:
        return None, "course_hub"
    if cx.live_rows is None:
        return None, "live_rows_unknown"
    new_url = cleaned.get("source_url") or booking_url
    own_keys = {_url_key(booking_url), _url_key(new_url)}
    sd = str(cleaned.get("start_date") or "")[:10]
    if not sd:
        return None, "no_date"
    if isinstance(sessions, list) and sessions:
        return None, "course_sessions"             # S4, checked before any redirect request
    cands = _redirect_twins(source, cx, list(cx.live_rows.values()), new_url, sd, own_keys)
    if not cands:
        return None, "none"
    if len(cands) > 1:
        logger.info(f"DEDUPE source {source.get('id')}: {len(cands)} live rows redirect to "
                    f"'{str(cleaned.get('conference_name'))[:60]}' ({sorted(r.get('id') for r in cands)}); inserted as new")
        return None, "ambiguous"
    twin = cands[0]
    rule = "old_address_redirects"
    if twin.get("id") in (getattr(cx, "deduped_ids", None) or set()):
        return None, "already_folded"
    if _url_key(twin.get("source_url")) in cx.listed_keys:
        return None, "both_listed"
    if twin.get("next_session_date") or twin.get("schedule_type") in DEDUPE_SESSION_SCHEDULES:
        return None, "course_sessions"
    try:
        fresh = get_conference_by_source_url(twin.get("source_url"))
    except Exception as e:  # noqa: BLE001
        logger.warning(f"DEDUPE source {source.get('id')}: lookup of #{twin.get('id')} failed ({type(e).__name__}); inserted as new")
        return None, "lookup_failed"
    if not fresh or fresh.get("id") != twin.get("id") or fresh.get("archived"):
        return None, "changed"
    if _row_owner_elsewhere(source, fresh) is not None:
        return None, "foreign"
    for k in ("next_session_date", "next_early_bird_deadline"):
        if twin.get(k) and k not in fresh:
            fresh[k] = twin[k]
    return fresh, rule


def scrape_source(source: Dict[str, Any], recheck_all: bool = False) -> Dict[str, Any]:
    """
    Phase-6 multi-page incremental scrape for a single source.

    Returns a summary dict for logging.

    Data-contract sources (data_contract.contract_on(source id), Brief F) also get the freshness schedule
    (due rows re-read even when the listing is unchanged, due rows off today's listing re-read from their
    stored URL), the detail hash, the AI budget, contract-checked writes with their evidence corpus, and
    seen / un-archive on re-read. `recheck_all=True` (main.py --recheck-all, contract sources only): every
    live row and every row archived in the last 90 days is due, with no budgets.
    """
    summary = {
        "source_id": source["id"],
        "run_started_at": datetime.utcnow().isoformat(),
        "run_ended_at": None,
        "status": "pending",
        "conferences_found": 0,
        "conferences_inserted": 0,
        "conferences_updated": 0,
        "errors_encountered": 0,
        "error_details": None,
    }
    # Tracked locally for visibility — not stored in scraper_logs schema
    cnt = _Counters()
    desc_stats = description_scrape.new_stats()     # description counters (logged at the end, never in `summary`)
    contract = data_contract.contract_on(source["id"])
    rec = ShapeRecorder(source["id"])                # F6 shape fingerprint, every source (stored by finish_shape)
    rec.source_label = f"{source.get('source_name') or ''} ({source.get('base_url') or ''})".strip()
    SHAPES[source["id"]] = rec
    if recheck_all and not contract:
        summary["status"] = "failed"
        summary["error_details"] = "--recheck-all refused: the data contract is off for this source"
        summary["run_ended_at"] = datetime.utcnow().isoformat()
        logger.error(f"Source {source['id']}: {summary['error_details']}")
        return summary

    http_fetch.reset_blocks()
    agent = AgentLoop(source)
    cx: Optional[_ContractRun] = None
    _brake_open(source)                              # RD4: changes to existing rows are staged until _brake_close
    _cancel_brake_open(source)                       # D4-BRK: the run's cancellation labels are decided at its end

    try:
        agent.open_browser()

        # --- Phase A: walk all listing pages ---
        shells = agent.list_shells()
        agent.shells = shells            # lets discovery recognise pages shared by several shells
        summary["conferences_found"] = len(shells)
        rec.add_shells(len(shells))

        if not shells:
            fp = http_fetch.last_fetch_problem
            challenged = (getattr(agent.browser, "challenged_count", 0) or 0) + fp["blocked"]
            if challenged > 0:
                # Intermittent runner-IP block, not a broken extractor. Record
                # it loudly (WARNING + 'blocked' status) but let main decide
                # whether the streak is long enough to fail the group.
                summary["status"] = "blocked"
                where = getattr(agent.browser, "last_challenge_url", None) or fp["url"].get("blocked")
                summary["error_details"] = (
                    f"blocked by anti-bot challenge ({where}); "
                    "No event cards extracted from listing"
                )
                logger.warning(f"Source {source['id']} ({source.get('source_name')}): "
                               f"BLOCKED by anti-bot challenge, no cards extracted")
            elif fp["unreachable"] > 0:
                # Only transport failures (timeout/DNS/reset), never an HTTP
                # response: a transient outage, tolerated like 'blocked'.
                summary["status"] = "unreachable"
                where = fp["url"].get("unreachable")
                summary["error_details"] = (
                    f"source unreachable, no HTTP response or a server error ({where}); "
                    "No event cards extracted from listing"
                )
                logger.warning(f"Source {source['id']} ({source.get('source_name')}): "
                               f"UNREACHABLE ({where}), no cards extracted")
            elif getattr(getattr(agent, "extractor", None), "verified_empty", None):
                # The extractor proved from the site's own payload that there
                # is nothing to list (ESTRO 2026-10-12: events API returns no
                # published upcoming congresses). A real result, not a miss.
                why = agent.extractor.verified_empty
                summary["status"] = "success"
                summary["error_details"] = f"listing verified empty: {why}"
                rec.set_stat("verified_empty", True)
                logger.warning(f"Source {source['id']} ({source.get('source_name')}): "
                               f"listing verified EMPTY ({why}); 0 events is the site's answer")
            else:
                summary["status"] = "failed"
                summary["error_details"] = "No event cards extracted from listing"
            summary["run_ended_at"] = datetime.utcnow().isoformat()
            return summary

        logger.info(f"Source {source['id']}: starting incremental processing of {len(shells)} shells")

        # --- Phase B: for each shell, decide skip-or-extract ---
        # Re-detail hook (REFRESH_DETAIL_WHEN_NO_PRICING_DAYS, default 7 for every
        # extractor, None opts out): look up all rows once so tier-less stale rows
        # can be ranked oldest-first and capped per run.
        _ext = getattr(agent, "extractor", None)
        refresh_days = (getattr(_ext, "REFRESH_DETAIL_WHEN_NO_PRICING_DAYS",
                                DEFAULT_REFRESH_DETAIL_WHEN_NO_PRICING_DAYS)
                        if _ext is not None else None)
        # Course hubs (ALWAYS_REDETAIL is True): shells carry no dates, so the listing hash
        # never moves while the session tables do -> re-detail every shell every run.
        always_redetail = getattr(_ext, "ALWAYS_REDETAIL", False) is True
        if always_redetail:
            logger.info(f"Source {source['id']}: course hub: re-detailing all {len(shells)} shells")
        existing_cache: Dict[str, Any] = {}
        hook_allowed_ids: set = set()
        if refresh_days:
            stale_rows = []
            for sh in shells:
                bu = sh.get("booking_url") or _synthesise_source_url(source, sh)
                try:
                    ex = get_conference_by_source_url(bu)
                except Exception as e:
                    logger.warning(f"  Lookup failed for {bu[:60]}: {e}")
                    ex = None
                existing_cache[bu] = ex
                if ex and _row_owner_elsewhere(source, ex) is None and _stale_without_pricing(ex, refresh_days):
                    stale_rows.append(ex)
            stale_rows.sort(key=_hook_sort_key)
            hook_cap = _hook_cap(_ext)
            hook_allowed_ids = {r["id"] for r in stale_rows[:hook_cap]}
            logger.info(f"Source {source['id']}: {len(stale_rows)} tier-less stale rows; "
                        f"re-detailing {len(hook_allowed_ids)} this run (cap {hook_cap})")

        common = dict(refresh_days=refresh_days, always_redetail=always_redetail, summary=summary, cnt=cnt,
                      desc_stats=desc_stats, rec=rec)
        if contract:
            cx = _ContractRun(source, agent, recheck_all=recheck_all)
            try:
                cx.build_plan()
            except Exception as e:  # noqa: BLE001 - no plan tonight: listing triggers only, never a lost scrape
                logger.error(f"Source {source['id']}: freshness plan failed ({type(e).__name__}: {e}); "
                             f"only listing-triggered reads tonight")
                rec.set_stat("freshness_plan_error", f"{type(e).__name__}: {e}"[:200])
            _contract_loop(agent, source, shells, cx, existing_cache, hook_allowed_ids, common)
        else:
            for i, shell in enumerate(shells, start=1):
                if i % 25 == 0:
                    logger.info(f"  Progress: {i}/{len(shells)} (skipped unchanged: {cnt.skipped_unchanged}, "
                                f"inserted: {summary['conferences_inserted']}, updated: {summary['conferences_updated']})")
                booking_url, new_hash, existing, via_hook, listing_trigger = _shell_decision(
                    source, shell, existing_cache, refresh_days, hook_allowed_ids, always_redetail)
                if _skip_foreign_row(source, booking_url, existing, cnt, rec):
                    continue
                if not listing_trigger:
                    _fast_path(existing, cnt, desc_stats)
                    continue
                # Slow path: new event OR listing changed → fetch detail page and re-extract
                _detail_and_write(agent, source, shell, booking_url, new_hash, existing, via_hook=via_hook,
                                  **common)

        # Status determination
        produced = (summary["conferences_inserted"]
                    + summary["conferences_updated"]
                    + cnt.skipped_unchanged)
        if produced > 0:
            summary["status"] = "success" if summary["errors_encountered"] == 0 else "partial"
        else:
            summary["status"] = "failed" if summary["errors_encountered"] > 0 else "partial"
        if source_unreachable(cnt.unreachable_reads, cnt.redetailed):
            # OB-T1 (Level 2): most of tonight's own-page reads met a server error -> the run is 'unreachable' (tolerated,
            # main.py's 3-consecutive rule applies) and its shape fingerprint is recorded as unreachable, not as a layout change
            summary["status"] = "unreachable"
            old = summary.get("error_details")
            summary["error_details"] = (f"own pages unreachable (server error / error page): {cnt.unreachable_reads} of "
                                        f"{cnt.redetailed} detail reads ({cnt.unreachable_url})" + (f" | {old}" if old else ""))
            logger.warning(f"Source {source['id']} ({source.get('source_name')}): UNREACHABLE - {cnt.unreachable_reads} of "
                           f"{cnt.redetailed} detail reads met a server error; stored rows kept")
        rec.set_stat("details_unreachable", cnt.unreachable_reads)

        logger.info(
            f"Source {source['id']}: status={summary['status']}, found={summary['conferences_found']}, "
            f"inserted={summary['conferences_inserted']}, updated={summary['conferences_updated']}, "
            f"skipped (unchanged)={cnt.skipped_unchanged}, errors={summary['errors_encountered']}"
            + (f", re-detailed={cnt.redetailed} (course hub)" if always_redetail else "")
            + (f", skipped (error page)={cnt.skipped_error_pages}" if cnt.skipped_error_pages else "")
        )
        if cx is not None:
            st = cx.stats()
            logger.info(
                f"Source {source['id']}: freshness due={st['freshness_due']} done={st['freshness_done']} "
                f"failed={st['freshness_failed']} deferred={st['freshness_deferred']} "
                f"(wall clock {st['freshness_deferred_wall']}, off-listing cap {st['freshness_offlist_capped']}, "
                f"unreadable {st['freshness_unreadable']}); ai_due={st['ai_due']} ai_done={st['ai_done']} "
                f"ai_deferred={st['ai_deferred']} (calls {st['ai_calls']}/{st['ai_limit']}); "
                f"unchanged={st['detail_unchanged']} contract_rejected={st['contract_rejected']} "
                f"un-archived={st['unarchived']} {cx.unarchived[:20]}")

    except Exception as e:
        summary["status"] = "failed"
        summary["error_details"] = str(e)
        summary["errors_encountered"] += 1
        logger.exception(f"Source {source['id']}: scrape_source crashed")
    finally:
        _cancel_brake_close(source, summary)         # D4-BRK: show the labels, or hold them all (possible site-wide notice)
        _brake_close(source, summary)                # RD4: write / hold the staged changes, report the braked fields
        agent.close_browser()
        description_scrape.report(desc_stats, source["id"])
        if cx is not None and cx.self_checks:
            _self_check_close(source, cx, getattr(getattr(agent, "extractor", None), "events_missed", None) or [])
        if cx is not None:
            for k, v in cx.stats().items():
                rec.set_stat(k, v)

    summary["run_ended_at"] = datetime.utcnow().isoformat()
    return summary


def _self_check_close(source: Dict[str, Any], cx: "_ContractRun", events_missed: list) -> None:
    """Masterlist v2 readers: flag what the pages show and the read did not return (extractors/self_check.py). Never a value."""
    try:
        n = _db("save_self_checks")(cx.ctx(corpus=[], authoritative=(), sessions=[]), source["id"], cx.self_checks, events_missed)
        logger.info(f"Source {source['id']}: SELF-CHECK {len(cx.self_checks)} event(s) checked, {n} open flag(s)")
    except Exception as e:  # noqa: BLE001 - a check never costs the scrape
        logger.warning(f"Source {source['id']}: self-check not saved ({type(e).__name__}: {e})")


def _brake_open(source: Dict[str, Any]) -> None:
    """RD4 mass-change brake: open the source's session (database.brake_begin; no database access)."""
    try:
        _db("brake_begin")(source["id"], writer="scraper")
    except Exception as e:  # noqa: BLE001
        logger.error(f"Source {source['id']}: mass-change brake not opened ({type(e).__name__}: {e})")


def _brake_close(source: Dict[str, Any], summary: Dict[str, Any]) -> None:
    """RD4: flush the session (database.brake_end logs one 'BRAKE source N <field>: ...' line per braked field) and put the
    held COUNTS at the front of the run's scraper_logs error_details, where the source health page shows them. Counts only:
    the repo and its Actions logs are public."""
    try:
        rep = _db("brake_end")() or {}
    except Exception as e:  # noqa: BLE001
        logger.error(f"Source {source['id']}: mass-change brake flush failed ({type(e).__name__}: {e})")
        return
    parts = [f"{b['field']} {b['held']} held (live {b['live']}, limit {b['limit']})"
             for b in rep.get("braked") or [] if b.get("held")]
    if rep.get("errors"):
        parts.append(f"{rep['errors']} change(s) not applied: brake error")
    if parts:
        old = summary.get("error_details")
        summary["error_details"] = "BRAKE " + "; ".join(parts) + (f" | {old}" if old else "")


def _contract_loop(agent, source, shells, cx: _ContractRun, existing_cache, hook_allowed_ids, common) -> None:
    """Phase B for a data-contract source: today's listing triggers + the freshness plan, processed in queue
    order (new -> near-term -> rest) so the AI budget serves them first; due rows that are not on today's
    listing are re-read from their stored URL (capped)."""
    cnt: _Counters = common["cnt"]
    summary = common["summary"]
    refresh_days, always_redetail = common["refresh_days"], common["always_redetail"]
    items: List[dict] = []
    listed: set = set()
    cx.note_titles([sh.get("title") for sh in shells])
    for sh in shells:
        key = _url_key(sh.get("booking_url"))
        for u in {sh.get("organiser_url")}:
            if u and key and _url_key(u) != key:
                cx.note_declared(key, u)
    cx.listed_keys = {k for k in (_url_key(sh.get("booking_url") or _synthesise_source_url(source, sh)) for sh in shells) if k}
    for idx, shell in enumerate(shells):
        booking_url, new_hash, existing, via_hook, listing_trigger = _shell_decision(
            source, shell, existing_cache, refresh_days, hook_allowed_ids, always_redetail)
        listed.add(booking_url)
        if _skip_foreign_row(source, booking_url, existing, cnt, common["rec"]):
            continue
        due = bool(existing) and cx.planned(existing.get("id"))
        if not listing_trigger and not due:
            _fast_path(existing, cnt, common["desc_stats"])
            continue
        items.append({"prio": cx.priority(existing), "idx": idx, "shell": shell, "booking_url": booking_url,
                      "new_hash": new_hash, "existing": existing, "via_hook": via_hook, "on_listing": True,
                      "freshness_only": not listing_trigger})
    k = 0
    for row in cx.plan_rows:
        if row.get("source_url") in listed:
            continue
        url = _readable_url(row)
        if not url:
            cx.unreadable += 1
            continue
        if cx.offlist_max is not None and k >= cx.offlist_max:
            cx.offlist_capped += 1
            continue
        k += 1
        try:
            existing = get_conference_by_source_url(row["source_url"]) or row
        except Exception as e:  # noqa: BLE001
            logger.warning(f"  Lookup failed for {url[:60]}: {e}")
            existing = row
        for key in ("next_session_date", "next_early_bird_deadline"):
            if row.get(key) and key not in existing:
                existing[key] = row[key]
        shell = {"title": row.get("conference_name") or "", "booking_url": url}
        items.append({"prio": cx.priority(existing), "idx": len(shells) + k, "shell": shell, "booking_url": url,
                      "new_hash": None, "existing": existing, "via_hook": False, "on_listing": False,
                      "freshness_only": True})
    items.sort(key=lambda it: (it["prio"], it["idx"]))
    logger.info(f"Source {cx.sid}: {len(items)} detail reads queued ("
                f"{sum(1 for it in items if not it['existing'])} new, "
                f"{sum(1 for it in items if it['freshness_only'] and it['on_listing'])} due on the listing, "
                f"{sum(1 for it in items if not it['on_listing'])} due off the listing)")
    fresh_seconds = 0.0
    for n, it in enumerate(items, start=1):
        if n % 25 == 0:
            logger.info(f"  Progress: {n}/{len(items)} (skipped unchanged: {cnt.skipped_unchanged}, "
                        f"inserted: {summary['conferences_inserted']}, updated: {summary['conferences_updated']})")
        existing = it["existing"]
        if not it["on_listing"] and existing and existing.get("id") in cx.deduped_ids:
            # EV-D7: tonight's listing read already updated this row at its new address; a re-read from the old stored URL
            # (queued before that) would move source_url back
            logger.info(f"  #{existing.get('id')}: already updated tonight at its new address; old-address re-read skipped")
            continue
        if it["freshness_only"] and cx.wall_limit is not None and fresh_seconds >= cx.wall_limit:
            cx.deferred_wall += 1
            if it["on_listing"] and existing:
                _fast_path(existing, cnt, common["desc_stats"])
            continue
        t0 = time.monotonic()
        _detail_and_write(agent, source, it["shell"], it["booking_url"], it["new_hash"], existing,
                          via_hook=it["via_hook"], cx=cx, on_listing=it["on_listing"],
                          freshness_only=it["freshness_only"], **common)
        if it["freshness_only"]:
            fresh_seconds += time.monotonic() - t0


# ---------------------------------------------------------------- shape fingerprints (Brief F6)

def _shape_run_id() -> str:
    global _SHAPE_RUN_ID
    if _SHAPE_RUN_ID is None:
        gh = os.environ.get("GITHUB_RUN_ID")
        if gh:
            _SHAPE_RUN_ID = f"scrape-gh{gh}-{os.environ.get('GITHUB_RUN_ATTEMPT', '1')}"
        else:
            _SHAPE_RUN_ID = "scrape-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return _SHAPE_RUN_ID


def finish_shape(summary: Dict[str, Any], *, client=None, history=None, run_id: Optional[str] = None) -> Dict[str, Any]:
    """Store this run's shape fingerprint for `summary["source_id"]` (once per source per run) and apply its
    alarms: always logged as ERROR naming the source and its listing; for a data-contract source an alarm on a
    run that read its listing (status success / partial, not 'verified empty') turns the run 'failed' with the
    alarm text in error_details (the group goes red). Blocked / unreachable / verified-empty runs are stored but
    never turned red by a shape alarm (they have their own rules). Never raises; returns `summary`."""
    sid = summary.get("source_id")
    rec = SHAPES.pop(sid, None)
    if rec is None:
        return summary
    try:
        rec.set_stat("status", summary.get("status"))
        if client is None and history is None:
            from database import supabase as client
        alarms = rec.store(run_id or _shape_run_id(), client, history=history)
    except Exception as e:  # noqa: BLE001
        logger.warning(f"Source {sid}: shape fingerprint not stored ({type(e).__name__}: {e})")
        return summary
    if not alarms:
        return summary
    where = getattr(rec, "source_label", "") or f"source {sid}"
    text = "; ".join(alarms)
    logger.error(f"Source {sid} {where}: SHAPE ALARM (possible website layout change): {text}")
    verified_empty = "verified empty" in str(summary.get("error_details") or "")
    if data_contract.contract_on(sid) and summary.get("status") in ("success", "partial") and not verified_empty:
        old = summary.get("error_details")
        summary["status"] = "failed"
        summary["error_details"] = f"shape alarm: {text}" + (f" | {old}" if old else "")
    return summary
