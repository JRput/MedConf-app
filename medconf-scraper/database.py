# database.py
"""Database layer - all Supabase read/write operations."""

import logging
from supabase import create_client
import money
import centre_charge
import location
import description_boilerplate
import description_quality
from config import SUPABASE_URL, SUPABASE_KEY
from datetime import datetime, date, timedelta
from typing import Optional, List, Dict, Any

logger = logging.getLogger(__name__)

# Initialize Supabase client
supabase = create_client(SUPABASE_URL, SUPABASE_KEY)


def get_active_sources() -> List[Dict[str, Any]]:
    """Fetch all active sources from the scraper registry."""
    response = supabase.table("scraper_sources").select("*").eq("active", True).execute()
    return response.data


def update_source_status(source_id: int, status: str) -> None:
    """Update a source's last_scraped_at and last_status after a run."""
    supabase.table("scraper_sources").update({
        "last_scraped_at": datetime.utcnow().isoformat(),
        "last_status": status
    }).eq("id", source_id).execute()


def get_last_success_at(source_id: int):
    """Timestamp (aware UTC datetime) of the source's most recent successful run, or None."""
    from datetime import datetime, timezone
    rows = (
        supabase.table("scraper_logs")
        .select("run_started_at")
        .eq("source_id", source_id)
        .eq("status", "success")
        .order("run_started_at", desc=True)
        .limit(1)
        .execute()
        .data
        or []
    )
    if not rows or not rows[0].get("run_started_at"):
        return None
    ts = datetime.fromisoformat(rows[0]["run_started_at"].replace("Z", "+00:00"))
    return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)


def get_recent_log_statuses(source_id: int, limit: int = 2) -> List[str]:
    """Statuses of a source's most recent scraper_logs rows, newest first."""
    rows = (
        supabase.table("scraper_logs")
        .select("status")
        .eq("source_id", source_id)
        .order("run_started_at", desc=True)
        .limit(limit)
        .execute()
        .data
        or []
    )
    return [r["status"] for r in rows]


def get_conference_by_source_url(source_url: str) -> Optional[Dict[str, Any]]:
    """Check if a conference with this source URL already exists."""
    # pricing_tiers(id) is embedded so callers can tell "no fees stored"
    # without a second query (scraper self-heal for opt-in sources).
    response = (supabase.table("conferences").select("*, pricing_tiers(id)")
                .eq("source_url", source_url).execute())
    return response.data[0] if response.data else None


# ---- location normalisation (UX Brief A section 4): every write passes through location.normalise ----
_COUNTRY_COLUMN: Dict[str, bool] = {}
_LOCATION_KEYS = ("city", "region", "country", "venue_name", "event_format", "conference_name")
_REASON_PREFIX = {"city": "city_", "venue_name": "venue_", "region": "region_", "country": "country_",
                  "event_format": "format_"}


def _country_column_exists(table: str) -> bool:
    """True when `<table>.country` exists (migration 20261204000002 applied). Probed once per
    process; until the migration lands the scraper simply does not write `country`."""
    if table in _COUNTRY_COLUMN:
        return _COUNTRY_COLUMN[table]
    try:
        supabase.table(table).select("country").limit(1).execute()
        _COUNTRY_COLUMN[table] = True
    except Exception as e:  # noqa: BLE001
        text = f"{getattr(e, 'code', '')} {e}"
        # only the undefined-column error means "the migration has not landed"; any other error mentioning
        # the word "country" (a timeout, an RLS message) must not switch the column off for the process
        if any(m in text for m in ("42703", "PGRST204", "does not exist")):
            _COUNTRY_COLUMN[table] = False
            logger.warning(f"{table}.country column not found ({type(e).__name__}); country will not be written this run")
        else:
            logger.warning(f"country column probe on {table} failed ({type(e).__name__}); skipping country this call")
            return False
    return _COUNTRY_COLUMN[table]


def _normalise_location(row: Dict[str, Any], table: str, label: str, base: Optional[Dict[str, Any]] = None,
                        title_key: str = "conference_name") -> Dict[str, Any]:
    """Return the location columns to write for `row` (a dict shaped like the table's row).

    `base` is the stored row for an update (the normaliser sees merged values). Only columns that are
    present in `row` or whose normalised value differs from `base` are returned. Every changed column
    is logged at INFO with its reason codes."""
    include_country = _country_column_exists(table)
    merged = {**(base or {}), **row}
    patch, res = location.normalise_row(merged, include_country=include_country, title_key=title_key)
    out: Dict[str, Any] = {}
    for col in ("city", "region", "country", "venue_name", "event_format"):
        if col == "country" and not include_country:
            continue
        new = getattr(res, col)
        if col in row or col in patch:
            out[col] = new
        before = (merged.get(col) or None)
        if before != (new or None):
            why = [r for r in res.reasons if r.startswith(_REASON_PREFIX[col])] or ["normalised"]
            logger.info(f"location {table} {label}: {col} {before!r} -> {new!r} [{', '.join(why)}]")
    return out


def _drop_boilerplate_description(data: Dict[str, Any], label: str) -> None:
    """Site-wide marketing / chrome text is not an event intro: write NULL instead (the repair tool's nulls
    must not come back on the next scrape). Shared by every insert/update path."""
    desc = data.get("description")
    if isinstance(desc, str) and not desc.strip():
        data["description"] = desc = None       # "" and None are the same "no text" for the gate (extractors vary)
    if isinstance(desc, str) and description_boilerplate.is_boilerplate(desc):
        logger.info(f"description {label}: boilerplate rejected, written as NULL ({desc[:80]!r})")
        data["description"] = None
        data["_desc_blanked"] = True    # popped by _apply_description_quality; a refused (not rewrite-blanked) text


_DESC_QUALITY_COLUMN: Dict[str, bool] = {}
_DESC_COLS = "conference_name,start_date,end_date,city,venue_name,description,source_id"
REFUSED = "refused"     # a text the insert/update gate refused: fillable by the CHECKED fill-empty fixer / rewrite tool


def _description_quality_column_exists() -> bool:
    """True when conferences.description_quality exists (migration 20261205000006 applied); probed once
    per process. Until then the scraper simply does not write the code."""
    if "conferences" in _DESC_QUALITY_COLUMN:
        return _DESC_QUALITY_COLUMN["conferences"]
    try:
        supabase.table("conferences").select("description_quality").limit(1).execute()
        _DESC_QUALITY_COLUMN["conferences"] = True
    except Exception as e:  # noqa: BLE001
        text = f"{getattr(e, 'code', '')} {e}"
        if any(m in text for m in ("42703", "PGRST204", "does not exist")):
            _DESC_QUALITY_COLUMN["conferences"] = False
            logger.warning("conferences.description_quality column not found; the code will not be written this run")
        else:
            logger.warning(f"description_quality probe failed ({type(e).__name__}); skipping the code this call")
            return False
    return _DESC_QUALITY_COLUMN["conferences"]


_SOCIETY_BY_SOURCE: Dict[Any, Optional[str]] = {}


def _society_for(source_id: Any) -> Optional[str]:
    """The source's society code (its own organiser for the other_event check); cached, None on any failure."""
    if source_id is None:
        return None
    if source_id not in _SOCIETY_BY_SOURCE:
        try:
            rows = supabase.table("scraper_sources").select("society").eq("id", source_id).limit(1).execute().data
            _SOCIETY_BY_SOURCE[source_id] = (rows[0].get("society") if rows else None)
        except Exception:  # noqa: BLE001
            return None
    return _SOCIETY_BY_SOURCE[source_id]


def _check_text(text: Any, row: Dict[str, Any]):
    try:
        soc = _society_for(row.get("source_id"))
        return description_quality.check_description(
            text, organiser=[soc] if soc else (), title=str(row.get("conference_name") or ""), start_date=row.get("start_date"),
            end_date=row.get("end_date"), city=row.get("city"), venue_name=row.get("venue_name"),
            strict_style=True)
    except Exception as e:  # noqa: BLE001 - the check must never lose a scrape
        logger.warning(f"description quality check failed ({type(e).__name__}: {e}); text written as extracted")
        return None


def _apply_description_quality(data: Dict[str, Any], label: str, stored: Optional[Dict[str, Any]] = None) -> None:
    """Quality gate on the description about to be written. `stored` = the stored row for an update
    (None on insert; the merged row supplies title/dates/place to the check).

    A NEW text with a HARMFUL reason (description_quality.NULL_ON_NO_GOOD) is never written: insert stores NULL,
    update leaves the stored text untouched (key removed from `data`). `too_thin` and `contains_logistics` are
    stored as extracted WITH their code (foreman decision 2026-12-05: a thin or logistics-bearing text beats nothing).
    description_quality always describes the text actually stored: 'ok' or the reason code. Only rows the
    scraper writes anyway are touched; the code write is skipped when the column does not exist."""
    deliberate = bool(data.pop("_desc_blanked", False))
    if "description" not in data:
        return
    stored_q = stored.get("description_quality") if stored is not None else None
    if stored is not None and stored_q in (description_quality.REWRITTEN, description_quality.BLANKED_WRONG_INFO):
        # a rewritten text is changed only by the rewrite tool / restore; a wrong-information blank never refills
        logger.info(f"description {label}: stored row is {stored_q}, scraped text not written")
        data.pop("description")
        return
    if stored is not None and not (stored.get("description") or "").strip() and stored_q == description_quality.BLANKED:
        # deliberately blanked ('no prose today'): refilled ONLY by a text that passes the strict check with
        # no reason at all and is not junk; anything else leaves the blank
        new_t = data.get("description")
        ok_new = False
        if isinstance(new_t, str) and new_t.strip():
            merged_b = {**stored, **{k: v for k, v in data.items() if k in _DESC_COLS and k != "description"}}
            res_b = _check_text(new_t, merged_b)
            ok_new = res_b is not None and not res_b.reason
            if ok_new:
                try:
                    from description_rewrite import _is_junk_text
                    ok_new = not _is_junk_text(new_t, merged_b)
                except Exception:  # noqa: BLE001
                    ok_new = False
        if not ok_new:
            logger.info(f"description {label}: stored row is deliberately blanked, new text not written")
            data.pop("description")
            return
    if not isinstance(data["description"], str) or not data["description"].strip():
        # an explicit NULL / blank write is not a "new text": write it as asked. 'refused' when a harmful
        # text was refused (boilerplate list); a plain empty extraction stays 'empty'. Both stay fillable;
        # 'blanked' is reserved for the rewrite tool / trial (see description_quality.BLANKED).
        code = REFUSED if deliberate else "empty"
        if _description_quality_column_exists():
            data["description_quality"] = code
            data["description_checked_at"] = datetime.utcnow().isoformat()
        return
    merged = {**(stored or {}), **{k: v for k, v in data.items() if k in _DESC_COLS and k != "description"}}
    res = _check_text(data.get("description"), merged)
    if res is None:
        return
    code = res.reason or "ok"
    stored_text = (stored.get("description") or "").strip() if stored is not None else ""
    kept = _check_text(stored_text, merged) if (res.reason and stored_text) else None
    if kept is not None and not kept.reason:
        # a failing new text (any reason) never replaces a stored text that checks OK
        logger.info(f"description {label}: new text fails ({res.reason}), stored text kept {str(data.get('description'))[:80]!r}")
        data.pop("description")
        code = "ok"
    elif res.reason in description_quality.NULL_ON_NO_GOOD:
        logger.info(f"description {label}: refused ({res.reason}: {res.detail}) {str(data.get('description'))[:80]!r}")
        if stored is None:
            data["description"] = None
            code = REFUSED
        else:
            data.pop("description")
            kept = kept if kept is not None else _check_text(stored.get("description"), merged)
            code = (kept.reason or "ok") if kept is not None else None
    if code and _description_quality_column_exists():
        data["description_quality"] = code
        data["description_checked_at"] = datetime.utcnow().isoformat()


def insert_conference(data: Dict[str, Any]) -> int:
    """Insert a new conference record. Returns the new ID."""
    _drop_boilerplate_description(data, f"new {str(data.get('conference_name', ''))[:40]!r}")
    try:
        _apply_description_quality(data, f"new {str(data.get('conference_name', ''))[:40]!r}")
    except Exception as e:  # noqa: BLE001
        logger.warning(f"description quality gate failed on insert ({type(e).__name__}: {e}); written as extracted")
    try:
        data.update(_normalise_location(data, "conferences", f"new {str(data.get('conference_name', ''))[:40]!r}"))
    except Exception as e:  # noqa: BLE001 - never lose a scrape over the normaliser
        logger.warning(f"location normaliser failed on insert ({type(e).__name__}: {e}); row written as extracted")
    response = supabase.table("conferences").insert(data).execute()
    return response.data[0]["id"]


def update_conference(conference_id: int, data: Dict[str, Any]) -> None:
    """Update an existing conference record with changed fields.

    Location columns: when the change set touches the place, the stored place columns are read once
    and the merged row goes through location.normalise (Level-2 rule: the normaliser sees stored + new
    values; it writes a location column only when the key is in `data` or its value changes)."""
    _drop_boilerplate_description(data, f"id={conference_id}")
    if "description" in data:
        try:
            cols = _DESC_COLS + (",description_quality" if _description_quality_column_exists() else "")
            rows = supabase.table("conferences").select(cols).eq("id", conference_id).limit(1).execute().data
            _apply_description_quality(data, f"id={conference_id}", rows[0] if rows else {})
        except Exception as e:  # noqa: BLE001
            data.pop("_desc_blanked", None)
            logger.warning(f"description quality gate failed on update id={conference_id} ({type(e).__name__}: {e}); written as extracted")
    if any(k in data for k in _LOCATION_KEYS):
        try:
            cols = "city,region,venue_name,event_format,conference_name"
            if _country_column_exists("conferences"):
                cols += ",country"
            rows = supabase.table("conferences").select(cols).eq("id", conference_id).limit(1).execute().data
            if rows:
                data.update(_normalise_location(data, "conferences", f"id={conference_id}", base=rows[0]))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"location normaliser failed on update id={conference_id} ({type(e).__name__}: {e}); written as extracted")
    data["updated_at"] = datetime.utcnow().isoformat()
    supabase.table("conferences").update(data).eq("id", conference_id).execute()


PROVENANCE_IDENTITIES = ("own_page", "strong")


def tiers_have_provenance(tiers: List[Dict[str, Any]]) -> bool:
    """True when EVERY tier carries an evidence_url and an evidence_identity in
    PROVENANCE_IDENTITIES (the write boundary rule; mirrors the RPCs' provenance_rejected)."""
    return all(
        t.get("evidence_url") and t.get("evidence_identity") in PROVENANCE_IDENTITIES
        for t in tiers
    )


_CENTRE_CHARGE_TEXT_KEYS = ("tier_label", "notes", "evidence", "evidence_text", "evidence_snippet", "description")


def _is_centre_charge_tier(tier: Dict[str, Any]) -> bool:
    """True when any text of the tier (label / notes / evidence) is an RCUK-style per-candidate
    charge to centres or says course fees are set locally (centre_charge.is_centre_charge_text)."""
    return any(isinstance(tier.get(k), str) and centre_charge.is_centre_charge_text(tier[k])
               for k in _CENTRE_CHARGE_TEXT_KEYS)


def insert_pricing_tiers(conference_id: int, tiers: List[Dict[str, Any]]) -> None:
    """Insert pricing tier rows for a conference.

    Each tier may carry a `session_id` (UUID string) to scope it to one
    course_sessions row. Pass it through if present; conference-flat tiers
    leave it null.

    PROVENANCE: every tier must carry `evidence_url` + `evidence_identity`
    (own_page | strong). A batch with any tier lacking them is dropped whole
    (logged `provenance_rejected`, no write). Rows are stamped written_by='scraper'.

    CENTRE CHARGE: a tier whose label/notes/evidence text is a charge to training centres
    (not a candidate fee) is dropped here, whatever path produced it (logged: id + count)."""
    if tiers:
        kept = [t for t in tiers if not _is_centre_charge_tier(t)]
        if len(kept) != len(tiers):
            logger.warning(f"insert_pricing_tiers: conference {conference_id}: dropped "
                           f"{len(tiers) - len(kept)} centre-charge tier(s)")
        tiers = kept
    if tiers and not tiers_have_provenance(tiers):
        bad = [t.get("tier_label") for t in tiers
               if not (t.get("evidence_url") and t.get("evidence_identity") in PROVENANCE_IDENTITIES)]
        logger.warning(f"provenance_rejected insert_pricing_tiers: conference {conference_id} "
                       f"batch of {len(tiers)} tier(s) dropped; no evidence_url/identity on {bad[:5]!r}")
        return
    rows = []
    for t in tiers:
        cur = money.normalize_currency(t.get("currency"))
        if cur is None:
            # Never default to GBP: a tier whose currency is unknown is worse than no tier.
            logger.warning(f"insert_pricing_tiers: conference {conference_id} tier "
                           f"{t.get('tier_label')!r} has no valid currency ({t.get('currency')!r}) - refused")
            continue
        row = {
            "conference_id": conference_id,
            "tier_label": t["tier_label"],
            "price_gbp": t["price_gbp"],
            "currency": cur,
            "is_early_bird": t.get("is_early_bird", False),
            "early_bird_deadline": t.get("early_bird_deadline"),
            "evidence_url": t["evidence_url"],
            "evidence_identity": t["evidence_identity"],
            "written_by": "scraper",
        }
        if t.get("session_id"):
            row["session_id"] = t["session_id"]
        rows.append(row)

    if rows:
        supabase.table("pricing_tiers").insert(rows).execute()


def delete_course_sessions(course_id: int) -> None:
    """Remove all course_sessions rows for a course before re-inserting."""
    supabase.table("course_sessions").delete().eq("course_id", course_id).execute()


def insert_course_sessions(course_id: int, sessions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Insert course_sessions rows for a course. Returns the inserted rows so
    the caller can map per-session pricing back to the new UUIDs.

    Strips extractor-private keys (those starting with '_') before insert.
    """
    if not sessions:
        return []
    rows = []
    for s in sessions:
        loc = {"city": s.get("city"), "region": s.get("region"), "venue_name": s.get("venue_name")}
        try:
            loc.update(_normalise_location(loc, "course_sessions", f"course={course_id}", title_key="_none"))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"location normaliser failed on session ({type(e).__name__}: {e}); written as extracted")
        loc.pop("event_format", None)
        loc.update(_fill_session_gaps(loc, f"course={course_id}"))
        rows.append({
            **({"country": loc["country"]} if "country" in loc else {}),
            "course_id": course_id,
            "start_date": s["start_date"],
            "end_date": s.get("end_date"),
            "start_time": s.get("start_time"),
            "duration_text": s.get("duration_text"),
            "availability_status": s.get("availability_status", "unknown"),
            "spots_left": s.get("spots_left"),
            "booking_url": s.get("booking_url"),
            "venue_name": loc.get("venue_name"),
            "city": loc.get("city"),
            "region": loc.get("region"),
            "notes": s.get("notes"),
        })
    response = supabase.table("course_sessions").insert(rows).execute()
    return response.data or []


def _fill_session_gaps(loc: Dict[str, Any], what: str) -> Dict[str, Any]:
    """Fill-only town/region/country gaps of one session place (homonym evidence + curated NHS trusts,
    `location.fill_session_gaps`), so the nightly re-insert keeps what tools/repair_session_locations.py fills.
    A stored value is never overwritten; any failure leaves the place as extracted."""
    try:
        patch, _why = location.fill_session_gaps(loc)
        # country only where the caller's place carries the column (the table may predate it)
        return {c: v for c, v in patch.items()
                if (c in ("city", "region") or (c == "country" and "country" in loc)) and v and not loc.get(c)}
    except Exception as e:  # noqa: BLE001
        logger.warning(f"session gap filler failed on {what} ({type(e).__name__}: {e}); written as extracted")
        return {}


def session_places(sessions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Canonical {city, region} of each session as insert_course_sessions would store it
    (same location normaliser, no logging), so the parent's location summary matches the stored rows."""
    out: List[Dict[str, Any]] = []
    for s in sessions:
        loc = {"city": s.get("city"), "region": s.get("region"), "venue_name": s.get("venue_name")}
        try:
            _, res = location.normalise_row(loc, include_country=False, title_key="_none")
            place = {"city": res.city or None, "region": res.region or None, "venue_name": loc["venue_name"]}
            place.update(_fill_session_gaps(place, "session place"))
            out.append({"city": place["city"], "region": place["region"]})
        except Exception:  # noqa: BLE001 - fall back to the extracted values
            out.append({"city": loc["city"], "region": loc["region"]})
    return out


# course_centres (service-only table, RDISP D2b): ONLY these three columns are ever written -
# never a centre name, organiser, email or phone number.
CENTRE_COLUMNS = ("town", "region", "country")


def get_course_centres(course_id: int) -> List[Dict[str, Any]]:
    """Stored course_centres (town/region/country) of a course; [] on any read error."""
    try:
        r = (supabase.table("course_centres").select(",".join(CENTRE_COLUMNS))
             .eq("course_id", course_id).execute())
        return list(r.data or [])
    except Exception as e:  # noqa: BLE001
        logger.warning(f"course_centres read failed for course {course_id}: {e}")
        return []


def replace_course_centres(course_id: int, centres: List[Dict[str, Any]]) -> int:
    """Replace a course's centres (delete + insert) from a COMPLETE walk. Rows keep only
    CENTRE_COLUMNS; an empty list never wipes. Returns the number of rows inserted."""
    rows = []
    for c in centres or []:
        town = c.get("town").strip() if isinstance(c.get("town"), str) else None
        if not town:
            continue
        row = {"course_id": course_id, "town": town,
               "region": c.get("region") or None, "country": c.get("country") or None}
        assert set(row) == {"course_id", *CENTRE_COLUMNS}, "course_centres row has unexpected keys"
        rows.append(row)
    if not rows:
        return 0
    supabase.table("course_centres").delete().eq("course_id", course_id).execute()
    supabase.table("course_centres").insert(rows).execute()
    return len(rows)


def delete_pricing_tiers(conference_id: int) -> None:
    """Remove all pricing tiers for a conference before re-inserting updated ones."""
    supabase.table("pricing_tiers").delete().eq("conference_id", conference_id).execute()


def _future_session_course_ids() -> set:
    """ids of courses that still have a session starting today or later (paged past the 1000-row cap)."""
    today = date.today().isoformat()
    ids: set = set()
    offset, page = 0, 1000
    while True:
        batch = (supabase.table("course_sessions").select("course_id")
                 .gte("start_date", today).order("course_id").range(offset, offset + page - 1)
                 .execute().data or [])
        ids.update(r["course_id"] for r in batch)
        if len(batch) < page:
            return ids
        offset += page


def _archive_matching(apply_filters) -> int:
    """Archive the not-yet-archived conferences matched by `apply_filters(query)`, EXCEPT any course
    with a session still ahead (its last session decides, not the parent's dates). Candidates are
    read first and archived by id in small chunks (no huge NOT-IN URL). Returns the count archived."""
    protected = _future_session_course_ids()
    candidates: list = []
    offset, page = 0, 1000
    while True:
        batch = (apply_filters(supabase.table("conferences").select("id").eq("archived", False))
                 .order("id").range(offset, offset + page - 1).execute().data or [])
        candidates.extend(r["id"] for r in batch)
        if len(batch) < page:
            break
        offset += page
    ids = [i for i in candidates if i not in protected]
    if len(ids) != len(candidates):
        logger.info(f"archival: kept {len(candidates) - len(ids)} course(s) with future sessions")
    for k in range(0, len(ids), 100):
        supabase.table("conferences").update({
            "archived": True,
            "updated_at": datetime.utcnow().isoformat()
        }).in_("id", ids[k:k + 100]).eq("archived", False).execute()
    return len(ids)


def archive_expired_conferences() -> int:
    """Mark conferences whose end_date has passed as archived.

    On-demand rows are excluded — their start_date IS the access deadline,
    so the archival logic for is_on_demand rows uses start_date instead of
    end_date and is handled in archive_undated_past_conferences below.
    A course with any course_sessions row starting today or later is never archived.
    Returns the number of rows archived.
    """
    today = date.today().isoformat()
    n = _archive_matching(lambda q: q.lt("end_date", today).eq("is_on_demand", False))
    # On-demand rows expire when their start_date (= access deadline) passes
    n += _archive_matching(lambda q: q.lt("start_date", today).eq("is_on_demand", True))
    return n


def archive_stale_conferences(stale_days: int = 14) -> int:
    """
    Archive events that have not been confirmed by a recent scrape (i.e. their
    listing has disappeared from the source). Implements the L3 staleness
    rule from HQ LESSONS #2.

    SOURCE-HEALTH GUARD: only archive rows whose source has completed at
    least one SUCCESSFUL scrape in the stale window. Without this guard, a
    source that fails 14 days straight (e.g. network flakes on rcem.ac.uk,
    Cloudflare-challenged host, matrix job crash) would silently vaporise
    its entire catalogue on day 14 — the stale-detection would fire on
    every row it stopped stamping last_seen_at on.

    Returns the number of rows archived.
    """
    threshold = (datetime.utcnow() - timedelta(days=stale_days)).isoformat()

    # Identify sources with at least one successful scrape in the window.
    # NB: only status == 'success' counts as healthy, so 'failed' and
    # 'blocked' (anti-bot) runs never vouch for a source.
    # Page through the window: PostgREST returns at most 1000 rows per
    # request, and with 100 sources x 14 days the success log is ~1400 rows.
    # On 2026-10-16 the single select stopped at 1000 rows / 86 sources, so
    # the 14 newest (batch 4) were reported "no success in 14 days" and their
    # stale rows were never archived.
    healthy_source_ids: set = set()
    page_size = 1000
    offset = 0
    while True:
        batch = (
            supabase.table("scraper_logs")
            .select("source_id")
            .eq("status", "success")
            .gte("run_started_at", threshold)
            .order("run_started_at")
            .range(offset, offset + page_size - 1)
            .execute()
            .data
            or []
        )
        healthy_source_ids.update(row["source_id"] for row in batch)
        if len(batch) < page_size:
            break
        offset += page_size

    if not healthy_source_ids:
        logger.warning(
            "archive_stale_conferences: NO sources have a successful "
            f"scrape in the last {stale_days} days — skipping archival "
            "sweep entirely to avoid mass-vaporising the catalogue"
        )
        return 0

    unhealthy_all = supabase.table("scraper_sources").select("id").execute().data or []
    unhealthy_source_ids = [
        r["id"] for r in unhealthy_all if r["id"] not in healthy_source_ids
    ]
    if unhealthy_source_ids:
        logger.warning(
            f"archive_stale_conferences: {len(unhealthy_source_ids)} source(s) "
            f"had no success in {stale_days} days — their rows will NOT be "
            f"archived: {sorted(unhealthy_source_ids)}"
        )

    # Only archive rows whose source is healthy AND the row itself is stale
    response = (
        supabase.table("conferences")
        .update({
            "archived": True,
            "updated_at": datetime.utcnow().isoformat(),
        })
        .lt("last_seen_at", threshold)
        .eq("archived", False)
        .in_("source_id", sorted(healthy_source_ids))
        .execute()
    )
    return len(response.data) if response.data else 0


def archive_undated_past_conferences() -> int:
    """Events with no end_date but a start_date that has already passed → archive.

    Excludes on-demand rows whose start_date is the access deadline — those
    are handled by archive_expired_conferences above so we don't get
    duplicate archive sweeps over the same row.
    """
    today = date.today().isoformat()
    return _archive_matching(
        lambda q: q.is_("end_date", "null").lt("start_date", today).eq("is_on_demand", False))


def close_passed_abstract_deadlines() -> int:
    """
    Flip abstract_open = FALSE on rows whose abstract_deadline has passed.

    The scraper extracts abstract_open from the source page's text ("abstracts
    open" etc.), but the source rarely updates that phrasing the moment the
    deadline passes — so without a cleanup pass the directory keeps showing
    closed submissions as still open. The deadline date is the source of
    truth, so this just enforces consistency between the two fields.

    Returns the number of rows updated.
    """
    today = date.today().isoformat()
    response = supabase.table("conferences").update({
        "abstract_open": False,
        "updated_at": datetime.utcnow().isoformat()
    }).eq("abstract_open", True).lt("abstract_deadline", today).eq("archived", False).execute()
    return len(response.data) if response.data else 0


def bump_last_seen(conference_id: int) -> None:
    """Update last_seen_at for a conference confirmed by the current scrape."""
    supabase.table("conferences").update({
        "last_seen_at": datetime.utcnow().isoformat()
    }).eq("id", conference_id).execute()


def update_source_last_full_walk(source_id: int) -> None:
    """Record that we just completed a full multi-page walk of this source."""
    supabase.table("scraper_sources").update({
        "last_full_walk_at": datetime.utcnow().isoformat()
    }).eq("id", source_id).execute()


def insert_scraper_log(log_data: Dict[str, Any]) -> None:
    """Write a scraper run log entry."""
    supabase.table("scraper_logs").insert(log_data).execute()


