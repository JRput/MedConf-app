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
from datetime import datetime, timezone, date
from typing import Dict, Any, Optional

from extractors import http_fetch
from llm_agent import AgentLoop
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
)
from logger import logger
import description_scrape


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
        r = (supabase.table("course_sessions").select("start_date,end_date,city,region")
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


def _place_summary(places: list) -> Dict[str, Any]:
    """Multi-location rule over future-session places [{city, region}]: more than one distinct
    city -> parent venue/city/region NULL + the four location_* columns; one city -> keep the
    parent place, location_count 1 (+ its region when known); none -> {} (leave unchanged)."""
    def norm(c):
        return " ".join(c.split()).casefold() if isinstance(c, str) and c.strip() else None
    cities: Dict[str, Dict[str, Any]] = {}
    session_regions = []
    for p in places:
        k = norm(p.get("city"))
        if p.get("region"):
            session_regions.append(p["region"])
        if k:
            c = cities.setdefault(k, {"label": " ".join(p["city"].split()), "n": 0, "regions": []})
            c["n"] += 1
            if p.get("region"):
                c["regions"].append(p["region"])
    if not cities:
        return {}
    regions = sorted(set(session_regions))
    # A city counts as a location only when the gazetteer gave it a canonical region or it recurs on
    # >= 2 sessions: one junk "city" ('Venue TBC') must not turn a one-town course into '2 locations'.
    cities = {k: c for k, c in cities.items() if c["regions"] or c["n"] >= 2}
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


def scrape_source(source: Dict[str, Any]) -> Dict[str, Any]:
    """
    Phase-6 multi-page incremental scrape for a single source.

    Returns a summary dict for logging.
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
    skipped_unchanged = 0
    seen_bumped = 0
    skipped_error_pages = 0
    desc_stats = description_scrape.new_stats()     # description counters (logged at the end, never in `summary`)

    http_fetch.reset_blocks()
    agent = AgentLoop(source)

    try:
        agent.open_browser()

        # --- Phase A: walk all listing pages ---
        shells = agent.list_shells()
        agent.shells = shells            # lets discovery recognise pages shared by several shells
        summary["conferences_found"] = len(shells)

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
                    f"source unreachable, no HTTP response ({where}); "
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
        redetailed = 0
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
                if ex and _stale_without_pricing(ex, refresh_days):
                    stale_rows.append(ex)
            stale_rows.sort(key=_hook_sort_key)
            hook_cap = _hook_cap(_ext)
            hook_allowed_ids = {r["id"] for r in stale_rows[:hook_cap]}
            logger.info(f"Source {source['id']}: {len(stale_rows)} tier-less stale rows; "
                        f"re-detailing {len(hook_allowed_ids)} this run (cap {hook_cap})")

        for i, shell in enumerate(shells, start=1):
            if i % 25 == 0:
                logger.info(f"  Progress: {i}/{len(shells)} (skipped unchanged: {skipped_unchanged}, "
                            f"inserted: {summary['conferences_inserted']}, updated: {summary['conferences_updated']})")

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
            if (existing and existing.get("listing_hash") == new_hash
                    and not needs_refresh_for_pending_fields and not always_redetail):
                try:
                    bump_last_seen(existing["id"])
                    seen_bumped += 1
                    skipped_unchanged += 1
                    desc_stats.fast_skipped += 1
                except Exception as e:
                    logger.warning(f"  bump_last_seen failed for id={existing['id']}: {e}")
                continue

            # Slow path: new event OR listing changed → fetch detail page and re-extract
            merged = agent.extract_detail_for_shell(shell)
            redetailed += 1
            page_html = merged.pop("_page_html", None)      # the page the browser already held (description_scrape)
            page_url = merged.pop("_page_url", None)
            sessions_confirmed_empty = merged.pop("_sessions_confirmed_empty", False) is True
            detail_failed = merged.pop("_detail_failed", False) is True
            if merged.pop("_detail_error_page", False) is True and not existing:
                # The event page is the site's own error page: the shell alone is not worth a row.
                skipped_error_pages += 1
                logger.warning(f"  {shell.get('title', '?')[:50]}: skipped: event page is an error page "
                               f"({booking_url})")
                continue
            if detail_failed and always_redetail and existing:
                # Course hub: a failed/challenged detail fetch carries only shell data. Writing it
                # would null dates/city/format and reset event_type; just record that we saw the row.
                logger.warning(f"  {shell.get('title', '?')[:50]}: detail fetch failed; stored row kept "
                               f"(last_seen bumped only)")
                try:
                    bump_last_seen(existing["id"])
                    seen_bumped += 1
                except Exception as e:
                    logger.warning(f"  bump_last_seen failed for id={existing['id']}: {e}")
                continue
            location_authoritative = (merged.pop("_location_authoritative", False) is True
                                      or merged.get("schedule_type") is not None)
            specialty_authoritative = merged.pop("_specialty_authoritative", False) is True
            merged.pop("_invitation_only", None)      # display-only hint, not a column
            walk_incomplete = merged.pop("_walk_incomplete", False) is True
            centres_in = merged.pop("_centres", None)
            centres_complete = merged.pop("_centres_complete", False) is True
            evidence = set(merged.pop("_evidence", None) or [])
            evidence_aware = bool(merged.pop("_evidence_aware", False))
            disc = merged.pop("_discovery_evidence", None)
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

            # Validate before insert/update
            validation = validate_conference(merged)
            if not validation["valid"]:
                summary["errors_encountered"] += 1
                msg = f"Validation failed for '{merged.get('conference_name', '?')}': {validation.get('warnings')}"
                logger.warning(msg)
                if not summary["error_details"]:
                    summary["error_details"] = msg
                continue

            cleaned = validation["data"]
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
                    loc_fields = _place_summary(session_places(future_sessions))
                    cleaned.update(loc_fields)
                    location_forced |= set(loc_fields)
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
                    loc_fields = _place_summary([{"city": x.get("city"), "region": x.get("region")}
                                                 for x in stored_future])
                    cleaned.update(loc_fields)
                    location_forced |= set(loc_fields)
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

            try:
                if existing:
                    # Update only changed fields (cheaper, less log noise)
                    if keep_stored or (refresh_days and (via_hook or evidence_aware)):
                        # A hook-only re-detail (listing unchanged), or an extractor that
                        # reports its own evidence (ESMO), must never erase stored
                        # location/type data when the page yields nothing. Any other
                        # re-detail (the listing changed, self-heal) keeps plain semantics,
                        # so a real move in-person -> online or a cleared deadline lands.
                        changes = _non_destructive_changes(existing, cleaned, evidence)
                        if keep_stored:
                            # a page that yielded nothing must not flip stored True flags to the validator's False defaults
                            for k in ("cpd_accredited", "is_on_demand", "is_flagship", "is_sold_out"):
                                if existing.get(k) is True and changes.get(k) is False:
                                    changes.pop(k)
                    else:
                        changes = {k: v for k, v in cleaned.items() if existing.get(k) != v}
                    if changes:
                        update_conference(existing["id"], changes)
                    conference_id = existing["id"]
                    summary["conferences_updated"] += 1
                else:
                    conference_id = insert_conference(cleaned)
                    summary["conferences_inserted"] += 1

                # ---- Sessions (course_sessions) ----
                # For course rows: delete-and-reinsert sessions every detail
                # re-fetch so the table mirrors the source page. Then map any
                # per-session pricing tiers to the new session UUIDs.
                idx_to_session_id: Dict[int, str] = {}
                if (sessions is not None and not sessions and not sessions_confirmed_empty
                        and (always_redetail or (via_hook and existing))):
                    # Course hubs (re-read nightly) and hook-only re-details: an empty list is not
                    # proof the page has no sessions (parse miss, layout change), so keep what is
                    # stored unless the extractor confirmed it. Other re-details mirror the list.
                    logger.warning(f"  {cleaned.get('conference_name', '?')[:50]}: no sessions parsed and "
                                   f"not confirmed empty; kept stored sessions (delete skipped)")
                elif sessions is not None:
                    delete_course_sessions(conference_id)
                    inserted = insert_course_sessions(conference_id, future_sessions)
                    # Pair returned rows with input order (insert preserves order
                    # in PostgREST) — gives us per-row UUIDs to wire into pricing.
                    for src, dst in zip(future_sessions, inserted):
                        if "_idx" in src and dst.get("id"):
                            idx_to_session_id[src["_idx"]] = dst["id"]
                if centres_to_store:
                    n = replace_course_centres(conference_id, centres_to_store)
                    logger.info(f"  {cleaned.get('conference_name', '?')[:50]}: {n} course centres stored")
                elif centres_in is not None:
                    logger.warning(f"  {cleaned.get('conference_name', '?')[:50]}: centre walk "
                                   f"{'complete but empty' if centres_complete else 'incomplete'}; "
                                   f"kept stored centres")
                if unarchive_note:
                    logger.info(f"  {unarchive_note}")

                # ---- Pricing tiers (with optional session_id wiring) ----
                if not tiers and refresh_days and existing and existing.get("pricing_tiers"):
                    logger.info(f"  {cleaned.get('conference_name', '?')[:50]}: no tiers parsed; "
                                f"kept {len(existing['pricing_tiers'])} stored tier(s) (delete skipped)")
                if (tiers or not (refresh_days or keep_stored)) and not tiers_rejected:
                    # opted-in sources never wipe stored fees on an empty parse
                    delete_pricing_tiers(conference_id)
                if tiers:
                    for t in tiers:
                        sidx = t.pop("_session_idx", None)
                        if sidx is not None and sidx in idx_to_session_id:
                            t["session_id"] = idx_to_session_id[sidx]
                    insert_pricing_tiers(conference_id, tiers)
                description_scrape.on_detail(    # never raises; stores the page text, flag-gated description
                    conference_id, cleaned=cleaned, existing=existing, html=page_html, url=page_url,
                    source=source, prices=description_scrape.prices_from_tiers(tiers), stats=desc_stats)
            except Exception as db_error:
                summary["errors_encountered"] += 1
                msg = f"DB error for '{cleaned.get('conference_name', '?')}': {db_error}"
                logger.warning(msg)
                if not summary["error_details"]:
                    summary["error_details"] = msg

        # Status determination
        produced = (summary["conferences_inserted"]
                    + summary["conferences_updated"]
                    + skipped_unchanged)
        if produced > 0:
            summary["status"] = "success" if summary["errors_encountered"] == 0 else "partial"
        else:
            summary["status"] = "failed" if summary["errors_encountered"] > 0 else "partial"

        logger.info(
            f"Source {source['id']}: status={summary['status']}, found={summary['conferences_found']}, "
            f"inserted={summary['conferences_inserted']}, updated={summary['conferences_updated']}, "
            f"skipped (unchanged)={skipped_unchanged}, errors={summary['errors_encountered']}"
            + (f", re-detailed={redetailed} (course hub)" if always_redetail else "")
            + (f", skipped (error page)={skipped_error_pages}" if skipped_error_pages else "")
        )

    except Exception as e:
        summary["status"] = "failed"
        summary["error_details"] = str(e)
        summary["errors_encountered"] += 1
        logger.exception(f"Source {source['id']}: scrape_source crashed")
    finally:
        agent.close_browser()
        description_scrape.report(desc_stats, source["id"])

    summary["run_ended_at"] = datetime.utcnow().isoformat()
    return summary

