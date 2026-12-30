"""
fire_specialty_alerts.py

Runs daily (02:29 UTC) via GitHub Actions, after the main scrape cron, so it
sees any events the scrape just added.

For each opted-in user (notification_preferences.email_new_conferences=true —
despite the name, the Settings switch "In-app alerts for new events") it
builds ONE in-app notification per run with up to three kinds of section
(UX brief E section 3, one notification per user per run):

  1. Specialty: conferences/courses whose specialty matches the user's
     specialty (and each of user_profiles.extra_specialties when that column
     exists — tolerated when absent), created after the per-user watermark
     user_profiles.last_specialty_alert_at, not archived, and not non-clinical
     (`conferences.is_non_clinical`) unless that specialty is
     leadership-management (UX brief A section 2).
  2. "From societies you follow" (public.user_follows): live directory events
     of a followed society created after BOTH the watermark and the moment the
     user followed it; non-clinical events excluded unless the user's
     specialty is leadership-management.
  3. "Your saved searches" (public.saved_searches): live directory events
     matching the saved search with EXACTLY the directory's filters, created
     after the watermark, the search's creation and its last alert. The
     search's stored query (the directory's normalised URL params) is turned
     into the directory's filter spec by directory_filter_spec() below — a
     port of medconf-website/src/lib/directory-filter-spec.ts — and applied
     to the same `directory_events` view. Both implementations run the shared
     vectors in medconf-website/src/lib/__tests__/fixtures/saved-search-vectors.json
     (vitest + test_e3_alerts.py), so drift fails CI. A query the port cannot
     read exactly (unknown parameter, bad value, no filter...) is SKIPPED and
     logged with the 8-character user id only — never widened, never guessed.

Each notification row records `conference_ids` (every id counted across all
sections, de-duplicated) so the website can hide the row once all of its
events are deleted or archived (UX brief A section 1), and `sections` (jsonb,
migration 20261214000000) so the website can link each section to its
filtered directory. A notification with only one specialty section keeps the
original shape ("3 new Cardiology events", body = up to three names) so the
existing link contract holds; anything else is titled "N new events for you".

Since W6 onboarding, `user_profiles.specialty` stores a canonical PARENT
SLUG from medconf-website/src/lib/taxonomy/specialties.ts (e.g. "oncology").
specialty_taxonomy.py expands the stored value (slug, or a legacy raw label)
into every raw value under that parent and this module queries with `.in_()`.

When anything fires, the watermark advances to NOW() and the saved searches
that contributed get last_alerted_at = NOW(). Idempotent in the absence of
new data. Tables / columns that are not deployed yet (user_follows,
saved_searches, user_profiles.extra_specialties, notifications.sections) are
treated as empty / absent; any OTHER read failure stops the run before a
single write (so no watermark moves past events that were never checked).

Follows and saved searches re-check events created in the last LOOKBACK_DAYS (7) days
(never before the follow / search itself) and drop ids already in the user's recent
notifications.conference_ids, so events whose fields are filled after the scrape are still
caught and nothing is alerted twice. A user with no notification_preferences row counts as
opted in; only email_new_conferences = false opts out.

In-app only — no emails. The run log is public (public repository): user
ids are printed as 8 characters, and no saved-search name, query or society
choice is ever printed.

Usage:
  python fire_specialty_alerts.py                  # normal run (writes)
  python fire_specialty_alerts.py --dry-run         # no inserts/updates, just prints what would happen
  python fire_specialty_alerts.py --explain-specialty oncology   # print the raw values a slug expands to, then exit
"""

import argparse
import calendar
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from urllib.parse import parse_qsl

from dotenv import load_dotenv

from specialty_taxonomy import (
    TaxonomyLoadError,
    canonical_parent,
    parent_label,
    raw_values_for,
    raw_values_for_profile_specialty,
)

PAGE_SIZE = 1000  # PostgREST caps a response at 1000 rows; page with .range()
IN_CHUNK = 200  # ids per .in_() filter (URL length)
NON_CLINICAL_SPECIALTY = "leadership-management"
MAX_EXTRA_SPECIALTIES = 3  # UX brief E section 1
MAX_SECTION_NAMES = 3
# Follows / saved searches re-check events created in this look-back window (events whose price / region /
# abstract fields are filled after the 01:41 scrape only match later) and skip ids already alerted to the user.
LOOKBACK_DAYS = 7
# notifications_sections_check caps pg_column_size(sections) at 16 kB: bound what goes in.
MAX_NAME_CHARS = 120
MAX_KEY_CHARS = 500
MAX_KEY_ITEMS = 20
DIRECTORY_COLS = "id, conference_name, event_type, society, created_at"


def _supabase():
    from supabase import create_client
    load_dotenv()
    url = os.environ["SUPABASE_URL"]
    key = os.environ["SUPABASE_KEY"]  # service role bypasses RLS to write notifications
    return create_client(url, key)


def short_id(uid) -> str:
    """First 8 characters of a user id: enough to follow a log, not to identify (the run log is public)."""
    return str(uid)[:8]


# ---------------------------------------------------------------------------------------------------------------
# Saved-search filter spec: Python port of medconf-website/src/lib/directory-filter-spec.ts directoryFilterSpec()
# and saved-searches.ts savedSearchProblem(). Shared vectors: saved-search-vectors.json (see module docstring).
# ---------------------------------------------------------------------------------------------------------------

SEARCH_FORMATS = {"in_person", "online", "hybrid"}
SEARCH_TYPES = {"conference", "course", "workshop", "degree"}
SEARCH_PRESETS = {"this-month", "next-3-months", "this-year"}
SEARCH_PRICES = {"free", "under-100", "100-300", "300-500", "over-500"}
SEARCH_SCOPES = {"uk", "international", "online"}
SEARCH_FLAGS = {"nonclinical", "cpd", "abstractsOpen", "abstractsOpening", "earlybird"}
SEARCH_CSV_KEYS = {"format", "type", "specialty", "region", "countries", "society"}
SEARCH_ALLOWED_KEYS = {"q", "datePreset", "dateFrom", "dateTo", "scope", "price"} | SEARCH_CSV_KEYS | SEARCH_FLAGS
SEARCH_QUERY_MAX = 2000
_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_PRINTABLE_ASCII = re.compile(r"^[!-~]+$")


class UnsupportedSearch(ValueError):
    """A stored query the port cannot match exactly like the directory; `reason` is a fixed code (safe to log)."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _is_parent_slug(slug: str) -> bool:
    try:
        return canonical_parent(slug) == slug
    except TaxonomyLoadError:
        return False


def saved_search_problem(query) -> Optional[str]:
    """Same rules and reason codes as savedSearchProblem() in medconf-website/src/lib/saved-searches.ts."""
    if not isinstance(query, str) or not query or len(query) > SEARCH_QUERY_MAX \
            or not _PRINTABLE_ASCII.match(query) or query.startswith("?"):
        return "bad_query"
    seen = set()
    narrowing = False
    for key, value in parse_qsl(query, keep_blank_values=True):
        if key not in SEARCH_ALLOWED_KEYS:
            return "unknown_param"
        if key in seen:
            return "repeated_param"
        seen.add(key)
        if not value.strip():
            return "empty_value"
        if key in SEARCH_CSV_KEYS:
            items = [s.strip() for s in value.split(",")]
            if any(not s for s in items):
                return "empty_value"
            if key == "format" and any(s not in SEARCH_FORMATS for s in items):
                return "bad_value"
            if key == "type" and any(s not in SEARCH_TYPES for s in items):
                return "bad_value"
            if key == "specialty" and any(not _is_parent_slug(s) for s in items):
                return "bad_value"
        elif key in SEARCH_FLAGS:
            if value != "1":
                return "bad_value"
        elif key == "datePreset":
            if value not in SEARCH_PRESETS:
                return "bad_value"
        elif key in ("dateFrom", "dateTo"):
            if not _ISO_DATE.match(value):
                return "bad_value"
        elif key == "scope":
            if value not in SEARCH_SCOPES:
                return "bad_value"
        elif key == "price":
            if value not in SEARCH_PRICES:
                return "bad_value"
        if key != "nonclinical":
            narrowing = True
    if "datePreset" in seen and ("dateFrom" in seen or "dateTo" in seen):
        return "preset_with_dates"
    if not narrowing:
        return "no_filter"
    return None


def _last_day_of_month(year: int, month: int) -> date:
    """month may run past 12 (rolls into the next year), like new Date(y, m + k, 0) in JavaScript."""
    year += (month - 1) // 12
    month = (month - 1) % 12 + 1
    return date(year, month, calendar.monthrange(year, month)[1])


def resolve_date_preset(preset: str, today: date) -> tuple:
    """Port of resolveDatePreset() (directory-filter-spec.ts), with the server in UTC as on Vercel."""
    if preset == "this-month":
        return today.isoformat(), _last_day_of_month(today.year, today.month).isoformat()
    if preset == "next-3-months":
        return today.isoformat(), _last_day_of_month(today.year, today.month + 2).isoformat()
    if preset == "this-year":
        return today.isoformat(), date(today.year, 12, 31).isoformat()
    raise UnsupportedSearch("bad_value")


def _pg_quote(v: str) -> str:
    return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'


def region_or_filter(regions: list) -> str:
    q = [_pg_quote(r) for r in regions]
    return f"region.in.({','.join(q)}),location_regions.ov.{{{','.join(q)}}}"


def directory_filter_spec(query: str, today: date) -> list:
    """The directory's filter operations for a stored saved-search query (raises UnsupportedSearch)."""
    problem = saved_search_problem(query)
    if problem:
        raise UnsupportedSearch(problem)
    p = dict(parse_qsl(query, keep_blank_values=True))

    def csv(key):
        v = p.get(key)
        return [s.strip() for s in v.split(",") if s.strip()] if v else []

    fmt, typ, spec_slugs = csv("format"), csv("type"), csv("specialty")
    region, countries, society = csv("region"), csv("countries"), csv("society")
    raw_specialty = []
    for slug in spec_slugs:
        raw_specialty.extend(raw_values_for(slug))

    ops = []
    if fmt:
        ops.append(["in", "event_format", fmt])
    if typ:
        ops.append(["in", "event_type", typ])
    if raw_specialty:
        ops.append(["in", "specialty", raw_specialty])
    if region:
        ops.append(["or", region_or_filter(region)])
    if p.get("scope"):
        ops.append(["eq", "place_scope", p["scope"]])
    if countries:
        ops.append(["in", "country", countries])
    if p.get("nonclinical") != "1":
        ops.append(["eq", "is_non_clinical", False])
    if society:
        ops.append(["in", "society", society])
    if p.get("cpd") == "1":
        ops.append(["eq", "cpd_accredited", True])
    if p.get("abstractsOpen") == "1":
        ops.append(["eq", "abstract_open", True])
    if p.get("abstractsOpening") == "1":
        ops.append(["eq", "abstract_opening_soon", True])
    if p.get("earlybird") == "1":
        ops.append(["gte", "next_early_bird_deadline", today.isoformat()])
        ops.append(["lte", "next_early_bird_deadline", (today + timedelta(days=14)).isoformat()])

    if p.get("datePreset"):
        d_from, d_to = resolve_date_preset(p["datePreset"], today)
    else:
        d_from, d_to = p.get("dateFrom"), p.get("dateTo")
    if d_to:
        ops.append(["lte", "start_date", d_to])
    if d_from:
        ops.append(["or", f"end_date.gte.{d_from},and(end_date.is.null,start_date.gte.{d_from})"])

    if p.get("price"):
        ops.append(["eq", "price_band", p["price"]])
    q = (p.get("q") or "").strip()
    if q:
        ops.append(["fts", "search_vector", q])
    return ops


def apply_filter_spec(q, ops: list):
    """Apply spec operations to a postgrest-py builder exactly as supabase-js applies them on the website."""
    for op in ops:
        kind, col = op[0], op[1]
        if kind == "in":
            q = q.in_(col, op[2])
        elif kind == "eq":
            v = op[2]
            q = q.eq(col, ("true" if v else "false") if isinstance(v, bool) else v)
        elif kind == "gte":
            q = q.gte(col, op[2])
        elif kind == "lte":
            q = q.lte(col, op[2])
        elif kind == "or":
            q = q.or_(col)
        elif kind == "fts":
            # supabase-js textSearch(col, text, {type: 'websearch', config: 'english'}) -> col=wfts(english).text
            q = q.filter(col, "wfts(english)", op[2])
        else:  # pragma: no cover - the spec only produces the kinds above
            raise UnsupportedSearch("bad_op")
    return q


# ---------------------------------------------------------------------------------------------------------------
# Titles and bodies
# ---------------------------------------------------------------------------------------------------------------

def _noun(count: int, kinds: set) -> str:
    if len(kinds) == 1:
        kind = next(iter(kinds))
        if kind == "course":
            return "course" if count == 1 else "courses"
        if kind == "workshop":
            return "workshop" if count == 1 else "workshops"
        return "conference" if count == 1 else "conferences"
    return "event" if count == 1 else "events"


def _format_title(count: int, specialty: str, kinds: set) -> str:
    """Title shown in the bell + notifications list for a specialty-only alert.

    `kinds` is the set of event_type values present in the matched rows
    ({'conference','course','workshop'} subset). Pure batches use the
    specific noun; mixed batches collapse to 'events'.
    """
    return f"{count} new {specialty} {_noun(count, kinds)}"


def _format_body(rows: list, specialty: str) -> str:
    """Small subtitle that shows up under the title in the bell row.

    Lists up to 3 names; appends '+N more' beyond that so the row stays compact.
    """
    names = [r["conference_name"] for r in rows[:3]]
    head = ", ".join(names)
    if len(rows) > 3:
        head += f" + {len(rows) - 3} more"
    return head


def _section_line(section: dict) -> str:
    names = ", ".join(section["names"])
    more = section["count"] - len(section["names"])
    if more > 0:
        names += f" + {more} more"
    if section["kind"] == "society":
        head = f"From societies you follow ({', '.join(section['key'])})"
    elif section["kind"] == "saved_search":
        head = f"Your saved search “{section['label']}”"
    else:
        head = section["label"]
    return f"{head}: {names}"


def _clip(text, limit: int) -> str:
    text = str(text)
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _public_key(key):
    if isinstance(key, list):
        return [_clip(k, MAX_NAME_CHARS) for k in key[:MAX_KEY_ITEMS]]
    return _clip(key, MAX_KEY_CHARS)


def build_notification(sections: list) -> Optional[dict]:
    """title / body / conference_ids / sections for one user's run, or None when nothing matched."""
    sections = [s for s in sections if s["rows"]]
    if not sections:
        return None
    ids, rows = [], []
    seen = set()
    for s in sections:
        for r in s["rows"]:
            if r["id"] not in seen:
                seen.add(r["id"])
                ids.append(r["id"])
                rows.append(r)
    kinds = {r.get("event_type") or "conference" for r in rows}
    public = []
    for s in sections:
        item = {
            "kind": s["kind"],
            "label": _clip(s["label"], MAX_NAME_CHARS),
            "key": _public_key(s["key"]),
            "count": len(s["rows"]),
            "names": [_clip(r["conference_name"], MAX_NAME_CHARS) for r in s["rows"][:MAX_SECTION_NAMES]],
        }
        if s.get("id"):
            item["id"] = s["id"]
        public.append(item)

    only = sections[0]
    if len(sections) == 1 and only["kind"] == "specialty" and len(only["key"]) == 1:
        # Original shape: the website resolves the specialty from the title for the link.
        title = _format_title(len(ids), only["label"], kinds)
        body = _format_body(rows, only["label"])
    else:
        title = f"{len(ids)} new {_noun(len(ids), kinds)} for you"
        body = "\n".join(_section_line(p) for p in public)
    return {"title": title, "body": body, "conference_ids": ids, "sections": public}


# ---------------------------------------------------------------------------------------------------------------
# Reads
# ---------------------------------------------------------------------------------------------------------------

_MISSING_MARKERS = ("PGRST205", "PGRST204", "42P01", "42703", "does not exist", "Could not find")


def _is_missing(exc: Exception) -> bool:
    """A table / column that is not deployed yet (the migration is applied separately from the code)."""
    text = f"{exc!r} {exc}"
    return any(m in text for m in _MISSING_MARKERS)


def _ts(value) -> Optional[datetime]:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _latest(*values) -> Optional[datetime]:
    parsed = [v for v in (_ts(x) for x in values) if v]
    return max(parsed) if parsed else None


def _wants_non_clinical(specialty: str) -> bool:
    """True when the user's own specialty is the non-clinical parent (slug or legacy label)."""
    try:
        return (canonical_parent(specialty) or specialty).strip().lower() == NON_CLINICAL_SPECIALTY
    except TaxonomyLoadError:
        return specialty.strip().lower() == NON_CLINICAL_SPECIALTY


def _fetch_matches(sb, specialty: str, raw_values: list, watermark: Optional[str]) -> list:
    """Every live matching conference (id, name, type), newest first, paged past the 1000-row cap."""
    out: list = []
    start = 0
    while True:
        q = sb.table("conferences") \
            .select("id, conference_name, event_type, created_at") \
            .eq("archived", False)
        if not _wants_non_clinical(specialty):
            q = q.eq("is_non_clinical", False)
        if raw_values:
            # specialty is a canonical slug (or a legacy raw label that
            # mapped to one) — match every raw value under that parent,
            # e.g. "oncology" -> ["Oncology","Clinical Oncology",...].
            q = q.in_("specialty", raw_values)
        else:
            # Unmapped value — not a known slug and not in the
            # raw->canonical map (e.g. a brand-new raw specialty the
            # scraper just introduced, before specialties.ts has been
            # updated for it). Fall back to the original substring
            # match rather than silently matching nothing.
            q = q.ilike("specialty", specialty)
        if watermark:
            q = q.gt("created_at", watermark)
        page = q.order("created_at", desc=True).order("id", desc=True) \
            .range(start, start + PAGE_SIZE - 1).execute().data or []
        out.extend(page)
        if len(page) < PAGE_SIZE:
            return out
        start += PAGE_SIZE


def _fetch_directory(sb, ops: list, after: Optional[datetime]) -> list:
    """Live directory_events rows matching `ops`, created after `after`, newest first, paged."""
    out: list = []
    start = 0
    while True:
        q = apply_filter_spec(sb.table("directory_events").select(DIRECTORY_COLS), ops)
        if after:
            q = q.gt("created_at", after.isoformat())
        page = q.order("created_at", desc=True).order("id", desc=True) \
            .range(start, start + PAGE_SIZE - 1).execute().data or []
        out.extend(page)
        if len(page) < PAGE_SIZE:
            return out
        start += PAGE_SIZE


def _paged_in(sb, table: str, cols: str, col: str, ids: list, extra=None, order=None) -> list:
    """`.in_()` chunks, each paged with .range() under a STABLE order (a page boundary must not skip / repeat rows)."""
    order = tuple(order or (col,))
    out: list = []
    for i in range(0, len(ids), IN_CHUNK):
        chunk = ids[i:i + IN_CHUNK]
        start = 0
        while True:
            q = sb.table(table).select(cols).in_(col, chunk)
            if extra:
                q = extra(q)
            for o in order:
                q = q.order(o)
            page = q.range(start, start + PAGE_SIZE - 1).execute().data or []
            out.extend(page)
            if len(page) < PAGE_SIZE:
                break
            start += PAGE_SIZE
    return out


def _load_optional(label: str, fn):
    """Rows from a table/column that may not be deployed yet: (rows, available). Other failures propagate."""
    try:
        return fn(), True
    except Exception as e:  # noqa: BLE001
        if _is_missing(e):
            print(f"{label} not available yet ({type(e).__name__}); that section is skipped this run.")
            return [], False
        raise


def _specialty_slugs(primary: Optional[str], extras) -> list:
    """The user's specialty values to alert on: primary first, then up to 3 extra parent slugs, no duplicates."""
    out, seen = [], set()
    values = [primary] + list(extras or [])[:MAX_EXTRA_SPECIALTIES]
    for v in values:
        if not isinstance(v, str) or not v.strip() or v.strip().lower() == "other":
            continue
        try:
            key = canonical_parent(v) or v
        except TaxonomyLoadError:
            key = v
        if key.lower() in seen:
            continue
        seen.add(key.lower())
        out.append(v)
    return out


# ---------------------------------------------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------------------------------------------

def _specialty_section(sb, values: list, watermark: Optional[str], uid: str) -> Optional[dict]:
    rows, labels, keys, seen = [], [], [], set()
    for specialty in values:
        try:
            raw_values = raw_values_for_profile_specialty(specialty)
        except TaxonomyLoadError as e:
            # Don't let a missing/stale specialties.json take down the whole
            # cron run for every user — fall back to the pre-W2a behaviour.
            print(f"  user {short_id(uid)}: taxonomy unavailable ({type(e).__name__}); falling back to raw ilike match")
            raw_values = []
        matched = _fetch_matches(sb, specialty, raw_values, watermark)
        try:
            label = parent_label(specialty) or specialty
            slug = canonical_parent(specialty) or specialty
        except TaxonomyLoadError:
            label, slug = specialty, specialty
        if matched:
            labels.append(label)
            keys.append(slug)
        for r in matched:
            if r["id"] not in seen:
                seen.add(r["id"])
                rows.append(r)
    if not rows:
        return None
    return {"kind": "specialty", "label": ", ".join(labels), "key": keys, "rows": rows}


def _society_section(sb, follows: list, watermark, wants_nc: bool, window_start=None, alerted=None) -> Optional[dict]:
    """`window_start` given = look-back mode: events created since max(follow, window_start) minus `alerted` ids;
    otherwise the plain watermark bound."""
    if not follows:
        return None
    bound = {}
    for f in follows:
        bound[f["society_code"]] = _latest(window_start if window_start else watermark, f.get("created_at"))
    ops = [["in", "society", sorted(bound)]]
    if not wants_nc:
        ops.append(["eq", "is_non_clinical", False])
    earliest = min((b for b in bound.values() if b), default=None) if all(bound.values()) else None
    rows = []
    for r in _fetch_directory(sb, ops, earliest):
        b = bound.get(r.get("society"))
        created = _ts(r.get("created_at"))
        if r["id"] in (alerted or ()):
            continue
        if b is None or (created and created > b):
            rows.append(r)
    if not rows:
        return None
    codes = []
    for r in rows:
        if r.get("society") not in codes:
            codes.append(r.get("society"))
    return {"kind": "society", "label": "From societies you follow", "key": codes, "rows": rows}


def fire_alerts(sb, dry_run: bool = False, today: Optional[date] = None) -> dict:
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()
    today = today or now.date()

    # In-app alerts are ON unless the user switched them off: a missing notification_preferences row counts as
    # opted in (the settings page shows it ON and the Follow / Save toasts promise alerts); only an explicit
    # email_new_conferences = false row opts out. In-app only — no email path here.
    opted_out, start = set(), 0
    while True:
        page = sb.table("notification_preferences") \
            .select("id, email_new_conferences") \
            .eq("email_new_conferences", False) \
            .order("id") \
            .range(start, start + PAGE_SIZE - 1) \
            .execute().data or []
        opted_out.update(u["id"] for u in page if u.get("email_new_conferences") is False)
        if len(page) < PAGE_SIZE:
            break
        start += PAGE_SIZE
    profiles, start = [], 0
    while True:
        page = sb.table("user_profiles") \
            .select("id, specialty, last_specialty_alert_at") \
            .order("id") \
            .range(start, start + PAGE_SIZE - 1) \
            .execute().data or []
        profiles.extend(page)
        if len(page) < PAGE_SIZE:
            break
        start += PAGE_SIZE
    profiles = [p for p in profiles if p.get("id") and p["id"] not in opted_out]
    user_ids = [p["id"] for p in profiles]
    if not user_ids:
        print("No opted-in users.")
        return {"users": 0, "alerts": 0, "matches": 0, "errors": 0, "skipped_searches": 0}

    window_start = now - timedelta(days=LOOKBACK_DAYS)
    # Every read happens before any write: a failure here stops the run with no watermark moved.
    try:
        extras_rows, _ = _load_optional(
            "user_profiles.extra_specialties",
            lambda: _paged_in(sb, "user_profiles", "id, extra_specialties", "id", user_ids),
        )
        follow_rows, _ = _load_optional(
            "user_follows",
            lambda: _paged_in(sb, "user_follows", "user_id, society_code, created_at", "user_id", user_ids,
                               order=("user_id", "society_code")),
        )
        search_rows, _ = _load_optional(
            "saved_searches",
            lambda: _paged_in(sb, "saved_searches", "id, user_id, name, query, created_at, last_alerted_at", "user_id", user_ids,
                               order=("user_id", "id")),
        )
        notif_rows, notif_ok = _load_optional(
            "notifications.conference_ids",
            lambda: _paged_in(sb, "notifications", "user_id, conference_ids, created_at", "user_id", user_ids,
                              extra=lambda q: q.gt("created_at", window_start.isoformat()),
                              order=("user_id", "created_at", "id")),
        )
    except Exception as e:  # noqa: BLE001
        print(f"Could not load users / follows / saved searches ({type(e).__name__}); nothing sent, no watermark moved.")
        return {"users": 0, "alerts": 0, "matches": 0, "errors": 1, "skipped_searches": 0}

    # Ids already alerted to each user inside the window (any section kind) -> never alerted twice across nights.
    alerted_ids: dict = {}
    for r in notif_rows:
        if isinstance(r, dict) and r.get("user_id") and isinstance(r.get("conference_ids"), list):
            alerted_ids.setdefault(r["user_id"], set()).update(i for i in r["conference_ids"] if isinstance(i, int))

    extras = {r["id"]: r.get("extra_specialties") for r in extras_rows if isinstance(r, dict) and r.get("id")}
    follows: dict = {}
    for r in follow_rows:
        if isinstance(r, dict) and r.get("user_id") and isinstance(r.get("society_code"), str):
            follows.setdefault(r["user_id"], []).append(r)
    searches: dict = {}
    for r in search_rows:
        if isinstance(r, dict) and r.get("user_id") and r.get("id"):
            searches.setdefault(r["user_id"], []).append(r)

    users = []
    seen_ids = set()
    for p in profiles:
        uid = p.get("id")
        if not uid or uid in seen_ids:
            continue
        seen_ids.add(uid)
        spec_values = _specialty_slugs(p.get("specialty"), extras.get(uid) if isinstance(extras.get(uid), list) else [])
        if spec_values or follows.get(uid) or searches.get(uid):
            users.append((p, spec_values))
    print(f"Considering {len(users)} opted-in user(s) with a specialty, a followed society or a saved search.")

    alerts_fired = matches_total = errors = skipped = 0
    sections_supported = True

    for p, spec_values in users:
        uid = p["id"]
        watermark = p.get("last_specialty_alert_at")
        wants_nc = any(_wants_non_clinical(v) for v in spec_values)
        sections = []
        contributed_searches = []
        try:
            s = _specialty_section(sb, spec_values, watermark, uid) if spec_values else None
            if s:
                sections.append(s)
            s = _society_section(sb, follows.get(uid, []), watermark, wants_nc,
                                window_start if notif_ok else None, alerted_ids.get(uid, set()))
            if s:
                sections.append(s)
            for ss in sorted(searches.get(uid, []), key=lambda r: str(r.get("created_at") or "")):
                try:
                    ops = directory_filter_spec(ss.get("query"), today)
                except UnsupportedSearch as e:
                    skipped += 1
                    print(f"  user {short_id(uid)}: a saved search was skipped (unsupported: {e.reason})")
                    continue
                except TaxonomyLoadError:
                    skipped += 1
                    print(f"  user {short_id(uid)}: a saved search was skipped (taxonomy unavailable)")
                    continue
                if notif_ok:
                    # look-back mode: the search's own creation still bounds it; dedupe replaces the watermark
                    done = alerted_ids.get(uid, set())
                    rows = [r for r in _fetch_directory(sb, ops, _latest(window_start, ss.get("created_at")))
                            if r["id"] not in done]
                else:
                    rows = _fetch_directory(sb, ops, _latest(watermark, ss.get("created_at"), ss.get("last_alerted_at")))
                if rows:
                    name = (ss.get("name") or "Saved search").strip() or "Saved search"
                    sections.append({"kind": "saved_search", "label": name, "key": ss["query"], "id": ss["id"], "rows": rows})
                    contributed_searches.append(ss["id"])
        except Exception as e:  # noqa: BLE001
            print(f"  user {short_id(uid)}: query failed ({type(e).__name__})")
            errors += 1
            continue

        note = build_notification(sections)
        if not note:
            continue
        matches_total += len(note["conference_ids"])

        if dry_run:
            alerts_fired += 1
            kinds = ", ".join(f"{s['kind']}={s['count']}" for s in note["sections"])
            print(f"  [dry-run] user {short_id(uid)}: would fire one notification with {len(note['conference_ids'])} event(s) ({kinds})")
            continue

        row = {
            "user_id": uid,
            "type": "new_in_specialty",
            "title": note["title"],
            "body": note["body"],
            # No conference_id on a batched alert — the website links each section to its filtered directory.
            "conference_id": None,
            # Every id counted, so the website can drop dead ones.
            "conference_ids": note["conference_ids"],
        }
        try:
            if sections_supported:
                try:
                    sb.table("notifications").insert({**row, "sections": note["sections"]}).execute()
                except Exception as e:  # noqa: BLE001
                    if _is_missing(e) and "sections" in str(e):
                        sections_supported = False
                        print("notifications.sections not available yet; alerts are written without sections.")
                    elif "23514" in str(e) or "notifications_sections_check" in str(e):
                        print(f"  user {short_id(uid)}: sections too large (23514); alert written without sections")
                    else:
                        raise
                    sb.table("notifications").insert(row).execute()
            else:
                sb.table("notifications").insert(row).execute()

            sb.table("user_profiles") \
                .update({"last_specialty_alert_at": now_iso}) \
                .eq("id", uid) \
                .execute()
            if contributed_searches:
                sb.table("saved_searches") \
                    .update({"last_alerted_at": now_iso}) \
                    .in_("id", contributed_searches) \
                    .execute()

            alerts_fired += 1
            kinds = ", ".join(f"{s['kind']}={s['count']}" for s in note["sections"])
            print(f"  user {short_id(uid)}: one notification, {len(note['conference_ids'])} event(s) ({kinds})")
        except Exception as e:  # noqa: BLE001
            print(f"  user {short_id(uid)}: insert failed ({type(e).__name__})")
            errors += 1

    summary = {
        "users": len(users),
        "alerts": alerts_fired,
        "matches": matches_total,
        "errors": errors,
        "skipped_searches": skipped,
    }
    print(f"Done: {summary}")
    return summary


def _parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Query and print what would be fired, but insert no notifications and advance no watermark.",
    )
    parser.add_argument(
        "--explain-specialty",
        metavar="SLUG_OR_LABEL",
        help="Print the raw conferences.specialty values a slug (or legacy raw label) expands to, then exit without touching the DB.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()

    if args.explain_specialty:
        raw_values = raw_values_for_profile_specialty(args.explain_specialty)
        if not raw_values:
            print(f"{args.explain_specialty!r} did not resolve to a known parent slug or raw label.")
            sys.exit(1)
        print(f"{args.explain_specialty!r} expands to {len(raw_values)} raw value(s):")
        for v in sorted(raw_values):
            print(f"  - {v}")
        sys.exit(0)

    sb = _supabase()
    summary = fire_alerts(sb, dry_run=args.dry_run)
    sys.exit(1 if summary["errors"] > 0 else 0)
