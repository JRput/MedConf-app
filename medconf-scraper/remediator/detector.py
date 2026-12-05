"""Detect rows with missing or inaccurate fields.

Returns a list of (conference_row, list_of_gap_field_names) tuples.

Gap detection is conservative — we DON'T treat the following as gaps:
- city / venue_name on online events (correctly null)
- end_date when start_date is present and the event is single-day
- pricing on events with explicit `pricing_genuinely_missing` markers
"""

from __future__ import annotations
import re
from typing import List, Optional, Tuple


# Fields the remediator's fixers target. Order = priority — earlier fields
# usually unlock the later ones (e.g. fixing description helps specialty).
TARGETED_FIELDS = (
    "description",
    "venue_name",
    "city",
    "event_format",
    "cpd_points",
    "specialty",
    "pricing",         # special — checked via pricing_tiers join, not column
    "abstract_status", # special — composite check on abstract_open/deadline
)


def is_online(row: dict) -> bool:
    return (row.get("event_format") or "").lower() == "online"


# Abstract-rule (Level 2, B2 2026-10-27). One rule for detector AND audit:
# conferences and workshops are checked; courses are excluded (625 courses,
# none with abstract info) unless the title itself advertises a call.
_CALL_WORDS_RE = re.compile(
    r"\babstracts?\b|call\s+for\s+(?:papers|posters|submissions|proposals)"
    r"|poster\s+(?:presentations?|sessions?|submissions?)", re.I)


def abstract_applicable(row: dict) -> bool:
    et = row.get("event_type")
    if et == "degree":
        return False
    if et in ("conference", "workshop"):
        return True
    if et == "course":
        return bool(_CALL_WORDS_RE.search(row.get("conference_name") or ""))
    return False


# Pricing: stored-but-useless tiers. ONE label list, identical to the IN (...) list of
# public.remediator_replace_tiers_if_zero_or_generic (a test reads the SQL file and
# asserts equality): only rows that function would replace are ever sent to it.
REPLACE_GENERIC_LABELS = frozenset({"standard", "registration", "registration fee", "fee",
                                    "fees", "price", "course fee", "delegate"})


def _is_generic_label(label) -> bool:
    """Case/space-insensitive exact match, as the SQL function does."""
    return re.sub(r"\s+", " ", (label or "").strip()).lower() in REPLACE_GENERIC_LABELS


def _price_zero(t: dict) -> bool:
    v = t.get("price_gbp")
    try:
        return v is not None and float(v) == 0   # NULL is not 0 (SQL: price_gbp = 0)
    except (TypeError, ValueError):
        return False


def pricing_gap_kind(has_pricing: bool, tiers: Optional[list] = None,
                     page_amount_count: Optional[int] = None) -> Optional[str]:
    """None = no gap; "none" = no tiers; "zero" = every tier is 0;
    "partial" = exactly one tier with a label in REPLACE_GENERIC_LABELS (the SQL rule);
    "advisory" = fewer tiers than amounts on the page but NOT SQL-eligible: never a gap,
    never explored (the RPC would refuse the write).
    `tiers` unknown (None) keeps the old behaviour: any tier = no gap."""
    if not has_pricing:
        return "none"
    if not tiers:
        return None
    if all(_price_zero(t) for t in tiers):
        return "zero"
    if len(tiers) == 1 and _is_generic_label(tiers[0].get("tier_label")):
        return "partial"
    if page_amount_count is not None and page_amount_count > len(tiers):
        return "advisory"
    return None


# Cities that, in the title of an "online" row, suggest a physical event.
_PLACE_RE = re.compile(
    r"\b(?:london|edinburgh|glasgow|manchester|birmingham|leeds|liverpool|bristol|"
    r"cardiff|belfast|newcastle|sheffield|nottingham|oxford|cambridge|dublin|"
    r"paris|berlin|madrid|barcelona|vienna|amsterdam|rome|milan|lisbon|brussels|"
    r"copenhagen|stockholm|geneva|zurich|prague|budapest|athens|istanbul|"
    r"new york|boston|chicago|san francisco|san diego|los angeles|orlando|"
    r"washington|toronto|singapore|hong kong|dubai|sydney|melbourne|tokyo|"
    r"barcelona|munich|hamburg|frankfurt|valencia|florence|nice|lyon)\b", re.I)


def detect_gaps(
    row: dict,
    has_pricing: bool,
    *,
    expected_specialties: set | None = None,
    tiers: Optional[list] = None,
    page_amount_count: Optional[int] = None,
) -> List[str]:
    """Return list of field names that are gaps for THIS row.

    Context-aware: doesn't flag city/venue on online events, doesn't flag
    pricing if the row is on-demand (where pricing is checked differently).
    """
    gaps: List[str] = []

    # Description: null OR shorter than 60 chars (likely a stub)
    desc = (row.get("description") or "").strip()
    if not desc or len(desc) < 60:
        # A NULL that a quality gate / rewrite checked and blanked on purpose is not a gap to refill
        # (only the DESCRIPTION_REWRITE path touches it); a short stored text stays a gap.
        blanked = not desc and row.get("description_quality") and row.get("description_checked_at")
        if not blanked:
            gaps.append("description")

    # Venue / city — only if format is in-person/hybrid (or not yet set)
    fmt = (row.get("event_format") or "").lower()
    if fmt in ("in_person", "hybrid", ""):
        if not row.get("venue_name"):
            gaps.append("venue_name")
        if not row.get("city"):
            gaps.append("city")

    # Event format unset entirely
    if not row.get("event_format"):
        gaps.append("event_format")
    elif fmt == "online" and not row.get("venue_name") and (
            (row.get("city") or "").strip()
            or _PLACE_RE.search(row.get("conference_name") or "")):
        # "online" row that names a place: the format itself is suspect.
        # Re-check the format, never fetch a venue for it.
        gaps.append("event_format")

    # CPD — only if cpd_accredited is True or unknown
    if row.get("cpd_accredited") is not False and row.get("cpd_points") is None:
        gaps.append("cpd_points")

    # Specialty — null OR not in the expected set for this source's society
    spec = (row.get("specialty") or "").strip()
    if not spec:
        gaps.append("specialty")
    elif expected_specialties and spec not in expected_specialties:
        gaps.append("specialty")  # wrong specialty for this society

    # Pricing — if no pricing rows exist and the row isn't free/known-no-pricing
    if not row.get("is_on_demand") and pricing_gap_kind(
            has_pricing, tiers, page_amount_count) not in (None, "advisory"):
        gaps.append("pricing")

    # Abstract status — flag whenever:
    #   (a) abstract_open=True but there's no supporting deadline/note
    #       (extractor was inconsistent), OR
    #   (b) it's a conference (event_type='conference') and we don't have
    #       deadline info — conferences typically have abstract calls; if
    #       the page genuinely has none, the fixer returns
    #       {"abstract_open": False} and we stop flagging on next run.
    # Courses typically don't have abstracts, so we skip them to avoid wasted
    # LLM calls. Workshops are included since P8 (RCEM workshop-type rows
    # advertised calls for abstracts but were never examined).
    #   (c) P8: the stored note is only a placeholder ("... see page for
    #       submission date") and no deadline is known — re-examine so improved
    #       patterns / link-following can upgrade it. Real notes and closed
    #       notes ("Call for posters — closed") are final.
    note = (row.get("abstract_deadline_note") or "")
    placeholder_note = ("see page for submission date" in note
                        or "see event page for details" in note)
    if row.get("abstract_open") and not row.get("abstract_deadline") \
            and not row.get("abstract_deadline_note"):
        gaps.append("abstract_status")
    elif placeholder_note and not row.get("abstract_deadline") \
            and not row.get("is_on_demand"):
        gaps.append("abstract_status")
    elif abstract_applicable(row) \
            and not row.get("abstract_deadline") \
            and not row.get("abstract_deadline_note") \
            and not row.get("is_on_demand"):
        gaps.append("abstract_status")

    return gaps


def detect_gaps_for_rows(
    rows: List[dict],
    pricing_by_conf: dict,
    *,
    expected_specialties: set | None = None,
) -> List[Tuple[dict, List[str]]]:
    """Batch wrapper. Returns only rows that have at least one gap."""
    out: List[Tuple[dict, List[str]]] = []
    for r in rows:
        tiers = pricing_by_conf.get(r["id"]) or []
        has_pricing = bool(tiers)
        gaps = detect_gaps(r, has_pricing,
                           expected_specialties=expected_specialties,
                           tiers=tiers)
        if gaps:
            if "pricing" in gaps and not r.get("is_on_demand"):
                kind = pricing_gap_kind(has_pricing, tiers)
                if kind in ("zero", "partial"):
                    r = {**r, "_pricing_gap_kind": kind}
            out.append((r, gaps))
    return out


def order_gap_rows(
    gap_rows: List[Tuple[dict, List[str]]],
    *,
    now=None,
    recent_days: float = 3.0,
) -> List[Tuple[dict, List[str]]]:
    """Round-robin ordering for budget-limited runs.

    Never-attempted rows (remediation_attempted_at NULL) first, then oldest
    attempt first (ties by id). Rows attempted within ``recent_days`` sort
    after everything older but are never excluded.
    """
    from datetime import datetime, timezone, timedelta

    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=recent_days)

    def _ts(row):
        v = row.get("remediation_attempted_at")
        if not v:
            return None
        if isinstance(v, datetime):
            d = v
        else:
            d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)

    def key(item):
        row = item[0]
        # Rows that already hold some tiers (zero/partial) rank after rows
        # with no tiers at all, within the same attempt bucket.
        low = 1 if row.get("_pricing_gap_kind") in ("zero", "partial") else 0
        t = _ts(row)
        if t is None:
            return (0, low, 0.0, row.get("id") or 0)
        recent = 1 if t >= cutoff else 0
        return (1 + recent, low, t.timestamp(), row.get("id") or 0)

    return sorted(gap_rows, key=key)
