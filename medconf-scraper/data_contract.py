"""MedConf data contract - the ONE rule set every writer of `conferences`, `pricing_tiers` and
`course_sessions` runs (Brief F3; board MISSION_BOARD_DATA_ACCURACY.md "Fixed design" 1-3).

Pure: standard library + money / evidence / fee_rules / location / description_quality /
description_boilerplate / centre_charge and the two SQL-mirrored rule files under extractors/ (loaded by
path, so importing this module never imports the extractor package, the database client or the network).
Nothing here reads or writes the database. "Correct beats complete": every rule removes or refuses a
value; none invents one (the only values it SETS are the recomputed classification, `abstract_open=False`
after its deadline is refused, `event_format='online'` from location.py's shared marker rule, and the
evidence fields of kept tiers).

=====================================================================================================
API (stable - wave 2 wires database.py / scraper / remediator / tools to exactly this)
=====================================================================================================

CONTRACT_VERSION: str            bumped on ANY rule change; T4b folds it into `detail_hash`, so a rule
                                 change re-checks every row once.
contract_on(source_id) -> bool   THE switch (board design 1). Reads env DATA_CONTRACT_SOURCES on every
                                 call: unset / "" -> False; "all" -> True; else comma-separated ints. A malformed
                                 value ("14;17", "14,x") raises SwitchMalformed (logged once): never silently off.
validate_switch() -> None        the same check, for main.py to fail a run before it starts.

ContractContext(source_id, writer, today=date.today(), corpus=[], field_policy={}, authoritative=set(),
                source_facts={}, is_on_demand=None, sessions=None, flagged=set(), methods={})
    writer        'scraper' | 'remediator' | 'refresh' | 'description_writer' | 'tool:<name>' (else ValueError)
    corpus        [evidence.EvidenceText(url, identity 'own_page'|'strong', kind 'page'|'subpage'|'structured',
                  text)] - the event's own page text, STRONG sub-page texts, extractor-supplied structured
                  text. Dicts with the same keys are accepted. Other identities are ignored.
    field_policy  the extractor's FIELD_POLICY (e.g. Resus {"pricing": "centre_set_no_candidate_fee"}):
                  binding for EVERY writer. "pricing": any value except "" / "allowed" / "default" -> every
                  tier rejected - except a ROW-SCOPED policy (FW8, ROW_SCOPED_PRICING): "centre_set_no_candidate_fee"
                  covers a centre-run row (schedule_type local_centres / sessions / none_published) whole; on any
                  other row a tier passes it only when its evidence shows the society's own direct-sale wording
                  (RCUK Learning Portal purchase / "course costs £35") - Resus Anaphylaxis Essentials £35, BLSi £80.
                  Any conference column with "none" / "not_published" / "never" -> that column is NULL.
    authoritative fields the source's extractor owns: only writer 'scraper' may change them.
    source_facts  {"abstract_deadline_counts": {"YYYY-MM-DD": n live events of this source carrying it}}
                  (computed by the caller from the DB; the count may include this row).
    is_on_demand  overrides the row's flag (on-demand rows: start_date = access deadline).
    sessions      the course_sessions as they will be stored (course rules: multi-city parent, online
                  format with in-person sessions, finished-on-insert).
    flagged       fields the contract refused earlier on this row: the remediator may write (fill, change
                  OR null) only fields that are NULL or flagged (F4; `abstract_open` False with no abstract deadline / note
                  counts as NULL - `remediator_value_unset`); every other remediator write to a non-NULL
                  column is REMEDIATOR_OVERWRITE (bookkeeping columns - evidence, timestamps, region / country,
                  location_* - are exempt).
    methods       {field: method} for field_evidence ('extractor'|'structured'|'discovery'|'remediator'|
                  'vision'|'llm'); default from writer / corpus kind.
    identity_titles / society_tokens / listing_hosts   FW5 (M-3, LOW e): the stored + listing titles identity is judged on
                  (never the page-derived name), the source's society tokens (never enough to identify an event) and the
                  source's listing host(s) (url_listing_page).
    .page_read    True when the corpus holds an own_page text.
    .identifies_event(title)  fix wave 3 (C1): True when an own_page text identifies THIS event and is not degraded
                  (evidence.degraded_reason is None: no bot-check / cookie wall, at least MIN_PAGE_TEXT_CHARS, at least
                  half of the title's distinctive words). Only then are KEPT (unchanged) evidence fields re-judged, and
                  only then may a stored value be nulled because the page lacks it ("a page that clearly identifies the
                  event and lacks the value"); otherwise the stored value is kept. NEW values always need evidence.

check_conference(patch, existing, ctx) -> ConferenceVerdict
    Judges the row AS IT WILL BE STORED ({**existing, **patch}).
    .row          the patch to write. A rejected field is either REMOVED from the patch (the existing value
                  stays: used when the existing value passes the same rule, and for writer-discipline
                  rules) or SET TO None. Per rule below: "keep-old" = removed if the old value passes,
                  else None; "null" = None; "removed" = old value always stays.
                  Also carries is_non_clinical (and event_type 'degree') recomputed every write.
    .rejections   [Rejection(field, reason_code, old_value, new_value, detail)]
    .reject_row / .reject_reason   True + code when the whole row must not be written.
    .evidence     {field: {text, url, identity, method, at}} for conferences.field_evidence
                  (venue_name, city, abstract_deadline, cpd_points when evidenced this write; method 'sessions' = a
                  course's parent venue / city named by every future session that names one - session_evidence).
    .classification {"is_non_clinical": bool, "is_degree": bool}
    .flags        OR-TA: [Rejection(field, STORED_VALUE_KEPT_UNCONFIRMED, stored, proposed, why)] - stored values KEPT
                  although this write could not confirm them (nothing changes: no quarantine copy; database.py logs,
                  counts and persists them in public.contract_flags).

OR-TA - NEW values vs STORED values on EVERY field (owner rule 2026-12-10, BRIEF_F_DATA_ACCURACY.md): a stored value changes
only when (a) this write brings a different value WITH evidence, or (b) a specific rule (SPECIFIC_RULE_CODES) shows it is
wrong. Missing evidence alone never removes it: a kept value without evidence -> flag; a new unevidenced value beside a
stored one -> the new value is refused (copied, old_value = the stored one), the stored one stays, flagged; with nothing
stored a new unevidenced value is refused as before. _Work.reject enforces it centrally: a code outside SPECIFIC_RULE_CODES
never NULLs a stored value. database.update_conference adds the null guard (an extractor None over a stored value) and,
OR-FW3, refuses a proposal its location normaliser empties (NORMALISER_REFUSED; the stored value stays). OR-FW3: a stored True
of STORED_TRUE_FIELDS becomes False only on positive evidence (abstract_open: a closed call on the page, a past deadline, a
deadline refused by a specific rule; is_sold_out / cpd_accredited: an identified page without the wording; is_on_demand /
is_flagship: an authoritative extractor) - else kept, flagged.

check_tiers(tiers, conf, ctx) -> TierVerdict
    .kept         tiers to store; each a copy with currency normalised, `evidence_text` (<= 200 chars) set
                  and evidence_url / evidence_identity = the page the evidence was FOUND on (FW8: always - a pre-set
                  value is only a hint: candidates on that page are tried first, so a tier read on a fee sub-page is
                  recorded with that sub-page, never with the booking URL it may have been stamped with).
    .rejected     [(tier, reason_code, detail)]
    .field_rejections  [(tier_label, field, reason_code, detail)] (an early-bird deadline set to None on a
                  kept tier).
    `conf` is the conference row as stored (title, dates, source_url ...). Pricing is all-or-nothing per
    grid: see fee_rules.check_grid.

tier_static_reason(tier, conf, ctx) -> (reason_code, detail) | None   fix wave 3 (C2b): the rules a STORED tier must
    pass with no page evidence at all - FIELD_POLICY pricing, currency, amount sanity, centre charge, label deny-list /
    other edition / a label that is no ticket even as a table row. database.replace_pricing_tiers removes a stored tier
    only for one of these (or when a kept new set replaces it), never because tonight's read missed its evidence.
EVIDENCE_MISS_CODES      the tier codes that only say "our read did not find it" (FEE_NO_EVIDENCE, FEE_NOT_TICKET_SECTION).

check_sessions(sessions, conf, ctx) -> SessionVerdict(.kept, .rejected=[(session, reason_code, detail)])

describes_event_strict(text, row) -> description_quality.DescribesResult
    describes_event + the row-1654 gap: a sentence that only says when / where the event is (dates,
    venue, place names, an event-kind word) does NOT describe the event ('venue_or_date_only').
    WIRING (wave 2, not done here): description_backup._describes() must call this instead of
    description_quality.describes_event; tools/description_safety_net.py (Q.describes_event, line ~74),
    tools/description_full_run.py and description_quality.trim_for_publish's final check should too.

title_is_navigation(title) -> bool;  url_problem(url, row) -> reason_code | None;
edition_years(title) -> set[int];  ALL_REASON_CODES (tuple of every code below and in fee_rules).

=====================================================================================================
Reason codes, by rule (value-handling in brackets)
=====================================================================================================
Writer discipline:  DESCRIPTION_WRONG_WRITER (removed: a non-NULL description from any writer but
                    'description_writer'; callers keep passing page text to the writer as source text),
                    REMEDIATOR_OVERWRITE (removed; F4),
                    AUTHORITATIVE_FIELD (removed), FIELD_POLICY (null), FEE_POLICY (tier rejected).
Titles / URLs:      TITLE_NAVIGATION (reject_row), TITLE_FROM_URL (removed: a proposed title that is the title-cased slug
                    of the row's own URL never replaces a stored title - OB-T1 B), URL_NOT_HTTP / URL_DOCUMENT / URL_OTHER_EDITION
                    (keep-old) on booking_url, organiser_url; URL_LISTING_PAGE (removed: the source's listing page never
                    replaces a stored link to the event's own page / site on another host - FW5 LOW e).
Dates:              DATE_NOT_ISO, DATE_OUT_OF_WINDOW (-1..+4 years of today), DATE_START_AFTER_END
                    (end_date) (all keep-old), DATE_TITLE_YEAR_MISMATCH (start_date + end_date; refuses only a NEW /
                    CHANGED date - a stored date always stays ('removed'); never for a course or a webinar / webcast,
                    whose title year names a cohort / programme year: Advance HE 2364 "Advance HE surveys 2027 -
                    December webinar" on 2026-12-15);
                    DATE_FINISHED_ON_INSERT (reject_row; never for on-demand).
Sessions:           SESSION_DATE_NOT_ISO, SESSION_START_AFTER_END, SESSION_OUT_OF_WINDOW, SESSION_FINISHED,
                    SESSION_OUTSIDE_COURSE_WINDOW, COURSE_CARRY_IN, URL_* on a session booking_url (session
                    rejected / its booking_url set to None).
Location / format:  LOCATION_FORMAT_FROM_TEXT (event_format set 'online' by location.normalise's shared
                    marker rule), LOCATION_MARKER_VENUE (venue/city that is only an online marker such as
                    "Location Online": null), LOCATION_ONLINE_WITH_VENUE ('online' + a physical place: when the
                    place is on an own_page / strong text and the format is not this write's new value, the
                    format goes (keep-old); otherwise the venue / city go (null) - OR-FW5: a STORED venue / city only
                    when the event positively says it is online (_says_online: its title, or an own_page / STRONG main
                    content without face-to-face wording; "book online" is not); else the stored place stays, flagged,
                    a new place beside it and a new 'online' are refused), COURSE_CARRY_IN (local_centres / none_published course:
                    dates, venue, city null; 'online' null unless its own page says online),
                    COURSE_MULTI_CITY_PARENT (future sessions in > 1 city: parent venue/city null),
                    COURSE_ONLINE_WITH_SESSIONS (in-person sessions: 'online' keep-old),
                    LOCATION_FOOTER_ADDRESS (OR-TA: the stored venue / city is printed on the event's own page only in its
                    footer / registered-office lines AND the page states another place under a place label: null).
                    A null an extractor writes is attributed to the rule that justifies it (COURSE_CARRY_IN /
                    COURSE_MULTI_CITY_PARENT), never the generic 'nulled'.
Evidence:           NO_EVIDENCE (venue_name, city, abstract_deadline, cpd_points; refuses a NEW value - OR-TA: a stored value is
                    never removed for it, it is flagged STORED_VALUE_KEPT_UNCONFIRMED; fees use FEE_NO_EVIDENCE). Setting
                    NULL never needs evidence. A course's own future sessions evidence its parent venue / city.
Abstracts:          ABSTRACT_AFTER_START, ABSTRACT_SITEWIDE (same date on >= SITEWIDE_DEADLINE_MIN events of
                    the source and not on this event's own page - OR-FW5: nor on a STRONG sub-page that names this
                    event (evidence.identifies_event)) (keep-old; abstract_open -> False - FW5 LOW b: also when
                    only an abstract_deadline_note is left, unless an own_page / STRONG text shows an open call; a new note
                    of that write is then refused).
CPD:                CPD_OUT_OF_RANGE - OR-FW1: a value <= 0 / not a number (a specific rule: keep-old). Over CPD_MAX_PER_DAY x
                    days (a course with future sessions: its longest single future session) the value needs its CPD label on
                    the own page: evidenced -> kept; unevidenced NEW -> refused (CPD_OUT_OF_RANGE, keep-old); unevidenced
                    STORED -> kept, flagged 'over N per day' (a cap cannot prove a value wrong).
Descriptions:       DESCRIPTION_BOILERPLATE, DESCRIPTION_QUALITY (description_quality harmful reason),
                    DESCRIPTION_NOT_DESCRIBING (describes_event_strict) (keep-old).
Classification:     CLASSIFICATION_RECOMPUTED (event_type set from the degree rule).
Fees (check_tiers): FEE_NO_CURRENCY, FEE_AMOUNT_IMPLAUSIBLE, FEE_NO_PROVENANCE, FEE_NO_EVIDENCE,
                    FEE_FREE_BESIDE_PAID (OR-FW8: a GENERIC Free / £0 tier - 'Registration · Free', 'Free' - is refused
                    when the same kept set holds a paid tier; distinctive 'Members · Free' stays),
                    EARLY_BIRD_NO_EVIDENCE / EARLY_BIRD_AFTER_START (deadline set to None) + fee_rules codes
                    (fee_label_not_ticket, fee_hotel, fee_social, fee_refund_admin, fee_deposit, fee_sponsor,
                    fee_membership, fee_exam, fee_centre_charge, fee_travel_grant, fee_per_day_extra,
                    fee_side_charge, fee_other_edition, fee_not_ticket_section, grid_label_conflict,
                    grid_row_count_mismatch, grid_label_not_own_row).
"""

from __future__ import annotations

import importlib.util
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple
from urllib.parse import urlsplit

import evidence as _evidence
import fee_rules
import money
from evidence import EvidenceText

CONTRACT_VERSION = "2026-12-12.2"   # wave OB (owner 2026-12-12 evening): server-error / 5xx reads are unreachable (no proposals), no title from the URL over a stored title (title_from_url), hub cancelled only when the whole course is cancelled and no upcoming session remains, series discount on request labelled and never the from price, BSH booking page fee. Before (.1) waves OA + VP (owner 2026-12-12): one currency per number + cell-by-cell tables, sentence labels on real fee lines relabelled (never deleted), multi-price lines split, whole venue + venue_address, fuller stored venue kept unless moved, town-only venue removed, full city names. Before (.7) wave RD2 (owner decisions 2026-12-11): specialty fill-only, sentence labels / narrative amounts refused, notice values are no place, country never contradicts the city, format never blanked. Before (.6): membership-required qualifier, free + refundable deposit (amount 0 only), membership sale rows refused (.5: "stand-alone" is no exhibition stand)
# 2026-12-11.2 OR-FW7: generic free tier same-line rule; net size / £0 / note lines; online statement; own-slug remainder
# 2026-12-11.1 OR-FW5: online-with-venue / site-wide abstract / free tier / note line; stored-price net
# 2026-12-10.4 OR-FW4: a closed-call line counts only on an identified own page / for this edition
# 2026-12-10.3 OR-FW3: a normaliser-refused proposal / a default False never replaces a stored value
# 2026-12-10.2 OR-FW1: CPD cap never removes a stored value; footer rule needs a different labelled city
# 2026-12-10.1 OR-TA: stored-value rule on every field, session evidence, course CPD length, footer-address rule
# 2026-12-09.7 FW10: readers fixed (BTOG cell lines, RCSEng member / bundle prices, EANM UCG pass tabs) - extracted payloads change
# 2026-12-09.4 FW7: stored tiers judged only when their evidence page was read tonight; fee-rule ticket exemptions (breakfast seminar, delegate symposium, level/package access)
# 2026-12-09.3 FW6: fee deny additions (sponsor levels, slots, publication, certificates, CME add-ons, basket lines), empty-parse stored-tier evidence, main-content chrome rule

__all__ = [
    "CONTRACT_VERSION", "contract_on", "ContractContext", "Rejection", "ConferenceVerdict", "TierVerdict",
    "SessionVerdict", "check_conference", "check_tiers", "check_sessions", "describes_event_strict",
    "title_is_navigation", "url_problem", "edition_years", "ALL_REASON_CODES", "EvidenceText",
    "remediator_value_unset", "tier_static_reason", "EVIDENCE_MISS_CODES", "validate_switch", "SwitchMalformed",
    "SPECIFIC_RULE_CODES", "STORED_VALUE_KEPT_UNCONFIRMED", "NULL_GUARD_EXEMPT", "session_evidence", "session_place_value",
    "CPD_MAX_PER_DAY", "SITEWIDE_DEADLINE_MIN", "WINDOW_YEARS_BACK", "WINDOW_YEARS_AHEAD", "WRITERS",
]

# ---------------------------------------------------------------- constants (Level 2, see the T2 report)
CPD_MAX_PER_DAY = 10            # owner default (brief F3 "configurable")
SITEWIDE_DEADLINE_MIN = 5       # brief F3: the same abstract deadline on >= 5 events of one source
WINDOW_YEARS_BACK = 1           # brief F3: event within -1 ... +4 years of today
WINDOW_YEARS_AHEAD = 4
WRITERS = ("scraper", "remediator", "refresh", "description_writer", "abstract_reader")
ENV_SWITCH = "DATA_CONTRACT_SOURCES"
NO_VALUE_POLICIES = frozenset({"none", "not_published", "never"})
EVIDENCE_FIELDS = ("venue_name", "venue_address", "city", "abstract_deadline", "cpd_points")   # VP2: venue_address like the venue
# columns a remediator / non-owner may write without them counting as "a value the extractor wrote"
_BOOKKEEPING = frozenset({
    "remediation_attempted_at", "updated_at", "last_seen_at", "last_detail_at", "last_detail_attempt_at",
    "last_detail_outcome", "detail_hash", "field_evidence", "venue_evidence_url", "venue_evidence_identity",
    "abstract_evidence_url", "abstract_evidence_identity", "description_quality", "description_checked_at",
    "listing_hash", "is_non_clinical", "region", "country", "location_count", "location_regions",
    "location_sample", "location_region_counts", "archived",
})

# ---------------------------------------------------------------- reason codes
# writer discipline / policy
DESCRIPTION_WRONG_WRITER = "description_wrong_writer"
REMEDIATOR_OVERWRITE = "remediator_overwrite"
AUTHORITATIVE_FIELD = "authoritative_field"
FIELD_POLICY = "field_policy"
FEE_POLICY = "fee_policy"
# titles / urls
TITLE_NAVIGATION = "title_navigation"
TITLE_FROM_URL = "title_from_url"      # OB-T1 B: a title built from the row's own URL never replaces a stored title
URL_NOT_HTTP = "url_not_http"
URL_DOCUMENT = "url_document"
URL_OTHER_EDITION = "url_other_edition"
URL_LISTING_PAGE = "url_listing_page"
# dates
DATE_NOT_ISO = "date_not_iso"
DATE_OUT_OF_WINDOW = "date_out_of_window"
DATE_START_AFTER_END = "date_start_after_end"
DATE_TITLE_YEAR_MISMATCH = "date_title_year_mismatch"
DATE_FINISHED_ON_INSERT = "date_finished_on_insert"
# sessions
SESSION_DATE_NOT_ISO = "session_date_not_iso"
SESSION_START_AFTER_END = "session_start_after_end"
SESSION_OUT_OF_WINDOW = "session_out_of_window"
SESSION_FINISHED = "session_finished"
SESSION_OUTSIDE_COURSE_WINDOW = "session_outside_course_window"
# location / format / course carry-ins
LOCATION_FORMAT_FROM_TEXT = "location_format_from_text"
LOCATION_MARKER_VENUE = "location_marker_venue"
LOCATION_ONLINE_WITH_VENUE = "location_online_with_venue"
COURSE_CARRY_IN = "course_carry_in"
COURSE_MULTI_CITY_PARENT = "course_multi_city_parent"
COURSE_ONLINE_WITH_SESSIONS = "course_online_with_sessions"
LOCATION_FOOTER_ADDRESS = "location_footer_address"
# RD2 rule D (owner 2026-12-11): a venue / city that is only a notice ("RECORDING ONLY", "TBC", "Sold out") or a single lower-case
# word ("royal") is no place: a NEW one is refused; a STORED one goes only when the write itself empties it (the stored-junk
# clean-up tool) - recorded under this code. A specific rule (Level 2): such a value is shown wrong as a place by itself.
LOCATION_NOTICE_VALUE = "location_notice_value"
# RD2 rule E: a country that names another country than the stored / landed city (ISUOG #2531 London + Belgium) is refused
# (database._country_follows_city: the stored country stays, flagged). Not a specific rule (it never removes a value).
LOCATION_COUNTRY_CONFLICT = "location_country_conflict"
# RD2 rule E: database.py's location normaliser replaced / emptied a STORED region / country (its own holding-table entry, so
# every such change has a recorded reason). Bookkeeping copy, not a specific rule.
LOCATION_NORMALISED = "location_normalised"
# VP2 (owner 2026-12-11, "Venue - full and clear"). A specific rule each (a stored value goes): a venue that is only a town /
# region / country (ACEP #2562 "Irving, Texas" with city Irving) is no venue; a shortened / town-only proposal over a stored venue
# the event's venue context no longer names (it names another place, or the page announces a change) takes the stored venue
# with it; a stored address goes with the venue it belonged to.
LOCATION_CITY_AS_VENUE = "location_city_as_venue"
LOCATION_VENUE_MOVED = "location_venue_moved"
LOCATION_ADDRESS_OF_OLD_VENUE = "location_address_of_old_venue"
# VP2 refusals (the stored value stays; the proposal is copied): a shortened / contained venue or city while the stored full
# value is still in tonight's venue context (or there is no venue context to show a move); an address whose venue did not land.
LOCATION_KEPT_FULLER = "location_kept_fuller"
LOCATION_ADDRESS_WITHOUT_VENUE = "location_address_without_venue"
# RD2 rule F: event_format is 'in_person' | 'online' | 'hybrid' | NULL; any other NEW value is refused (the stored one stays)
FORMAT_INVALID = "format_invalid"
# RD2 rule A (owner 2026-12-11): specialty is FILL-ONLY for every source and writer until the owner decides the specialty
# review: a write may fill an empty specialty, a change of a stored one is refused and copied as a refused proposal. Owner
# restores (tools/restore_quarantine.py -> database.restore_conference_values) bypass the contract and still write it.
SPECIALTY_FILL_ONLY = "specialty_fill_only"
EVENT_FORMATS = frozenset({"in_person", "online", "hybrid"})
# evidence
NO_EVIDENCE = "no_evidence"
# OR-TA (owner rule 2026-12-10): a stored value this write could not confirm stays unchanged and is flagged with this code
# (ConferenceVerdict.flags; database.record_contract_flag persists it in public.contract_flags). Never a removal.
STORED_VALUE_KEPT_UNCONFIRMED = "stored_value_kept_unconfirmed"
# OR-FW3: database.update_conference's location normaliser emptied a NEW value (a Kontent dict as a venue ...): the proposal
# is refused and copied, the stored value stays (flagged). Not a specific rule.
NORMALISER_REFUSED = "normaliser_refused"
# abstracts
ABSTRACT_AFTER_START = "abstract_after_start"
ABSTRACT_SITEWIDE = "abstract_sitewide"
# cpd
CPD_OUT_OF_RANGE = "cpd_out_of_range"
# descriptions
DESCRIPTION_BOILERPLATE = "description_boilerplate"
DESCRIPTION_QUALITY = "description_quality"
DESCRIPTION_NOT_DESCRIBING = "description_not_describing"
# classification
CLASSIFICATION_RECOMPUTED = "classification_recomputed"
# fees (check_tiers; the label / section / grid codes live in fee_rules)
FEE_NO_CURRENCY = "fee_no_currency"
FEE_AMOUNT_IMPLAUSIBLE = "fee_amount_implausible"
FEE_NO_PROVENANCE = "fee_no_provenance"
FEE_NO_EVIDENCE = "fee_no_evidence"
# OR-FW8 (N1, Level 2): set-level - the directory lists an event by its LOWEST tier, so a generic £0 beside paid rates makes a
# priced event read "Free" (109 events, 2026-10-27). A generic Free tier is a statement that the whole event is free; it
# cannot stand beside a paid ticket.
FEE_FREE_BESIDE_PAID = "fee_free_beside_paid"
EARLY_BIRD_NO_EVIDENCE = "early_bird_no_evidence"
EARLY_BIRD_AFTER_START = "early_bird_after_start"

CONTRACT_REASON_CODES = (
    DESCRIPTION_WRONG_WRITER, REMEDIATOR_OVERWRITE, AUTHORITATIVE_FIELD, FIELD_POLICY, FEE_POLICY,
    TITLE_NAVIGATION, TITLE_FROM_URL, URL_NOT_HTTP, URL_DOCUMENT, URL_OTHER_EDITION, URL_LISTING_PAGE,
    DATE_NOT_ISO, DATE_OUT_OF_WINDOW, DATE_START_AFTER_END, DATE_TITLE_YEAR_MISMATCH, DATE_FINISHED_ON_INSERT,
    SESSION_DATE_NOT_ISO, SESSION_START_AFTER_END, SESSION_OUT_OF_WINDOW, SESSION_FINISHED,
    SESSION_OUTSIDE_COURSE_WINDOW,
    LOCATION_FORMAT_FROM_TEXT, LOCATION_MARKER_VENUE, LOCATION_ONLINE_WITH_VENUE, COURSE_CARRY_IN,
    COURSE_MULTI_CITY_PARENT, COURSE_ONLINE_WITH_SESSIONS, LOCATION_FOOTER_ADDRESS, LOCATION_NOTICE_VALUE,
    LOCATION_COUNTRY_CONFLICT, LOCATION_NORMALISED, FORMAT_INVALID, SPECIALTY_FILL_ONLY,
    LOCATION_CITY_AS_VENUE, LOCATION_VENUE_MOVED, LOCATION_ADDRESS_OF_OLD_VENUE, LOCATION_KEPT_FULLER,
    LOCATION_ADDRESS_WITHOUT_VENUE,
    NO_EVIDENCE, ABSTRACT_AFTER_START, ABSTRACT_SITEWIDE, CPD_OUT_OF_RANGE,
    DESCRIPTION_BOILERPLATE, DESCRIPTION_QUALITY, DESCRIPTION_NOT_DESCRIBING, CLASSIFICATION_RECOMPUTED,
    FEE_NO_CURRENCY, FEE_AMOUNT_IMPLAUSIBLE, FEE_NO_PROVENANCE, FEE_NO_EVIDENCE, FEE_FREE_BESIDE_PAID,
    EARLY_BIRD_NO_EVIDENCE, EARLY_BIRD_AFTER_START, STORED_VALUE_KEPT_UNCONFIRMED, NORMALISER_REFUSED,
)
ALL_REASON_CODES = CONTRACT_REASON_CODES + fee_rules.FEE_REASON_CODES

# OR-TA (owner rule 2026-12-10, BRIEF_F "NEW values vs STORED values"): the ONLY codes that may remove or change a STORED
# conference value - each is a specific rule showing the stored value is wrong (an online marker used as a place, a course
# carry-in, a multi-city course parent, online-with-venue, a registered-office / footer address, a site-wide or after-start
# abstract deadline, a malformed / out-of-window / title-year date, a document / listing / other-edition URL, an impossible CPD
# value, the source's FIELD_POLICY, the recomputed classification). Missing evidence (NO_EVIDENCE) is NOT here: it flags a
# stored value (STORED_VALUE_KEPT_UNCONFIRMED), it never removes one. Used by _Work.reject (a non-member code never nulls a
# stored value) and by database.update_conference (an extractor None over a stored value lands only when one of these codes
# nulled that field in the same write). Writer-discipline codes never remove anything (mode 'removed'), so they are not here.
SPECIFIC_RULE_CODES = frozenset({
    LOCATION_MARKER_VENUE, LOCATION_ONLINE_WITH_VENUE, LOCATION_FOOTER_ADDRESS, LOCATION_FORMAT_FROM_TEXT,
    LOCATION_NOTICE_VALUE, COURSE_CARRY_IN, COURSE_MULTI_CITY_PARENT, COURSE_ONLINE_WITH_SESSIONS,
    LOCATION_CITY_AS_VENUE, LOCATION_VENUE_MOVED, LOCATION_ADDRESS_OF_OLD_VENUE,
    ABSTRACT_SITEWIDE, ABSTRACT_AFTER_START,
    DATE_NOT_ISO, DATE_OUT_OF_WINDOW, DATE_START_AFTER_END, DATE_TITLE_YEAR_MISMATCH,
    URL_NOT_HTTP, URL_DOCUMENT, URL_OTHER_EDITION, URL_LISTING_PAGE,
    CPD_OUT_OF_RANGE, FIELD_POLICY, CLASSIFICATION_RECOMPUTED,
    DESCRIPTION_BOILERPLATE, DESCRIPTION_QUALITY, DESCRIPTION_NOT_DESCRIBING,
})
# OR-TA Level 2: non-bookkeeping columns a scraper write may still clear with an explicit None (database.update_conference's
# null guard skips them): `schedule_type` is derived from the session list itself ('sessions' with no session left describes
# nothing), not a fact read off the page.
NULL_GUARD_EXEMPT = frozenset({"schedule_type"})


# ---------------------------------------------------------------- the switch

class SwitchMalformed(ValueError):
    """DATA_CONTRACT_SOURCES holds something that is not "", "all" or comma-separated source ids (LOW d: loud, never
    silently off)."""


_SWITCH_LOGGED: Set[str] = set()


def _switch_ids(raw: str) -> Set[int]:
    ids: Set[int] = set()
    bad = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue                                  # "14," / "14, 17" are fine
        if part.isdigit():
            ids.add(int(part))
        else:
            bad.append(part)
    if bad or not ids:
        msg = (f"{ENV_SWITCH}={raw!r} is malformed (expected '', 'all' or comma-separated source ids; "
               f"bad part(s): {bad or [raw]})")
        if raw not in _SWITCH_LOGGED:
            _SWITCH_LOGGED.add(raw)
            import logging
            logging.getLogger("medconf-scraper").error(msg)
        raise SwitchMalformed(msg)
    return ids


def validate_switch() -> None:
    """Raise SwitchMalformed when DATA_CONTRACT_SOURCES is malformed (main.py calls this before a run)."""
    raw = (os.environ.get(ENV_SWITCH) or "").strip()
    if raw and raw.lower() != "all":
        _switch_ids(raw)


def contract_on(source_id) -> bool:
    """THE switch (board design 1): env DATA_CONTRACT_SOURCES, read on every call.
    unset / "" -> False; "all" -> True; else a comma-separated list of source ids. Malformed -> SwitchMalformed."""
    raw = (os.environ.get(ENV_SWITCH) or "").strip()
    if not raw:
        return False
    if raw.lower() == "all":
        return True
    ids = _switch_ids(raw)
    try:
        sid = int(source_id)
    except (TypeError, ValueError):
        return False
    return sid in ids


# ---------------------------------------------------------------- helpers: rule modules loaded by path

def _rule_module(name: str):
    """extractors/<name>.py WITHOUT importing the extractors package (its __init__ imports every extractor
    and, through logger.py, the database client). Reuses the package module when it is already loaded."""
    full = f"extractors.{name}"
    if full in sys.modules:
        return sys.modules[full]
    key = f"_data_contract_rule_{name}"
    if key in sys.modules:
        return sys.modules[key]
    path = Path(__file__).resolve().parent / "extractors" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(key, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[key] = mod
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


# ---------------------------------------------------------------- data classes

@dataclass
class ContractContext:
    source_id: Optional[int]
    writer: str
    today: date = field(default_factory=date.today)
    corpus: List[EvidenceText] = field(default_factory=list)
    field_policy: Dict[str, str] = field(default_factory=dict)
    authoritative: Set[str] = field(default_factory=set)
    source_facts: Dict[str, Any] = field(default_factory=dict)
    is_on_demand: Optional[bool] = None
    sessions: Optional[List[dict]] = None
    flagged: Set[str] = field(default_factory=set)
    methods: Dict[str, str] = field(default_factory=dict)
    identity_titles: List[str] = field(default_factory=list)   # FW5 (M-3): stored title + listing title (never the page's)
    society_tokens: Set[str] = field(default_factory=set)      # FW5 (M-3): evidence.society_tokens of the source
    listing_hosts: Set[str] = field(default_factory=set)       # FW5 (LOW e): host(s) of the source's own listing site

    def __post_init__(self):
        w = str(self.writer or "")
        if w not in WRITERS and not (w.startswith("tool:") and len(w) > 5):
            raise ValueError(f"data_contract: unknown writer {self.writer!r} (one of {WRITERS} or 'tool:<name>')")
        if isinstance(self.today, str):
            self.today = date.fromisoformat(self.today[:10])
        corpus = []
        for e in self.corpus or []:
            if isinstance(e, dict):
                e = EvidenceText(e.get("url") or "", e.get("identity") or "", e.get("kind") or "page", e.get("text") or "",
                                 tuple(e.get("headings") or ()), e.get("main"))
            corpus.append(e)
        self.corpus = corpus
        self.field_policy = dict(self.field_policy or {})
        self.authoritative = set(self.authoritative or ())
        self.flagged = set(self.flagged or ())
        self.source_facts = dict(self.source_facts or {})
        self.methods = dict(self.methods or {})
        self.identity_titles = [str(t) for t in (self.identity_titles or []) if t]
        self.society_tokens = set(self.society_tokens or ())
        self.listing_hosts = {str(h).lower().removeprefix("www.") for h in (self.listing_hosts or ()) if h}

    @property
    def page_read(self) -> bool:
        return any(e.identity == "own_page" and (e.text or "").strip() for e in self.corpus)

    def identifies_event(self, title=None) -> bool:
        """C1: an own_page text that names THIS event and is not degraded (see the module docstring). FW5 (M-3): judged
        against `identity_titles` (the stored title and the listing title) when the caller set them - never the name the
        extractor read off the page - else `title`; society tokens alone never identify; the main content (M-1) counts."""
        titles = list(self.identity_titles) or [title]
        cache = self.__dict__.setdefault("_identifies", {})
        key = "\x00".join(str(t or "") for t in titles)
        if key not in cache:
            cache[key] = any(e.identity == "own_page" and (e.text or "").strip()
                             and _evidence.degraded_reason(e.text, t, main_text=e.main, ignore=self.society_tokens) is None
                             for e in self.corpus for t in titles)
        return cache[key]

    def own_page(self) -> List[EvidenceText]:
        return [e for e in self.corpus if e.identity == "own_page"]


@dataclass(frozen=True)
class Rejection:
    field: str
    reason_code: str
    old_value: Any
    new_value: Any
    detail: str = ""


@dataclass
class ConferenceVerdict:
    row: Dict[str, Any]
    rejections: List[Rejection] = field(default_factory=list)
    reject_row: bool = False
    reject_reason: Optional[str] = None
    evidence: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    classification: Dict[str, bool] = field(default_factory=dict)
    contract_version: str = CONTRACT_VERSION
    # OR-TA: stored values kept although this write could not confirm them - Rejection(field, STORED_VALUE_KEPT_UNCONFIRMED,
    # stored value, proposed value (the stored one when the write did not propose another), why). Nothing changes, so no
    # quarantine copy; database.py logs / counts and persists them (contract_flags). At most one per field.
    flags: List[Rejection] = field(default_factory=list)

    @property
    def rejected_fields(self) -> Set[str]:
        return {r.field for r in self.rejections}

    def codes(self) -> List[str]:
        return [r.reason_code for r in self.rejections] + ([self.reject_reason] if self.reject_reason else [])


@dataclass
class TierVerdict:
    kept: List[Dict[str, Any]] = field(default_factory=list)
    rejected: List[Tuple[Dict[str, Any], str, str]] = field(default_factory=list)
    field_rejections: List[Tuple[str, str, str, str]] = field(default_factory=list)
    contract_version: str = CONTRACT_VERSION


@dataclass
class SessionVerdict:
    kept: List[Dict[str, Any]] = field(default_factory=list)
    rejected: List[Tuple[Dict[str, Any], str, str]] = field(default_factory=list)
    contract_version: str = CONTRACT_VERSION


# ---------------------------------------------------------------- small pure rules

def _date(v) -> Optional[date]:
    if isinstance(v, date):
        return v
    s = str(v or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s[:10]) or (len(s) > 10 and s[10] not in "T "):
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def _shift_years(d: date, n: int) -> date:
    try:
        return d.replace(year=d.year + n)
    except ValueError:                      # 29 February
        return d.replace(year=d.year + n, day=28)


def _in_window(d: date, today: date) -> bool:
    return _shift_years(today, -WINDOW_YEARS_BACK) <= d <= _shift_years(today, WINDOW_YEARS_AHEAD)


_NAV_EXACT = {
    "events", "event", "upcoming events", "past events", "previous events", "event calendar", "events calendar",
    "calendar", "search", "search events", "search results", "results", "view all events", "all events", "load more",
    "show more", "read more", "find out more", "more info", "book now", "register now", "register", "page not found",
    "not found", "404", "error", "access denied", "skip to content", "skip to main content", "home", "menu",
    "navigation", "filter", "filters", "list view", "month view", "day view", "no events found", "events list",
    "event listing", "event list", "courses", "our courses", "training courses", "just a moment", "attention required",
    "sign in", "log in", "login", "cookie settings", "cookies", "news", "news and events", "news events",
    "events search", "upcoming", "whats on", "what s on",
}
_NAV_RX = re.compile(
    r"\b(?:search\s+and\s+views?\s+navigation|views?\s+navigation|events?\s+navigation|"
    r"there\s+(?:are|were)\s+no\s+(?:upcoming\s+)?events|no\s+(?:upcoming\s+)?events\s+(?:found|scheduled)|"
    r"page\s+not\s+found|skip\s+to\s+(?:main\s+)?content|(?:previous|next)\s+events?\s*$)", re.I)


def title_is_navigation(title) -> bool:
    """A listing / navigation / error string stored as an event title ("Events Search and Views Navigation",
    BOPA 13, 60 rows deleted 2026-11-20)."""
    t = re.sub(r"\s+", " ", str(title or "")).strip()
    if not t:
        return True
    k = re.sub(r"[^a-z0-9 ]", " ", t.lower())
    k = re.sub(r"\s+", " ", k).strip()
    if k in _NAV_EXACT:
        return True
    if re.fullmatch(r"(?:page|results?)\s*\d+(?:\s+of\s+\d+)?", k):
        return True
    return bool(_NAV_RX.search(t))


_TITLE_YEAR_RX = re.compile(r"(?<![0-9])(20\d\d)(?:\s*[/\-–]\s*(20\d\d|\d\d))?(?![0-9])")
_YEAR_NOT_EDITION_BEFORE = re.compile(
    r"(?:\bfor|\bexams?|\bexaminations?|\bsittings?|\bdiet|\bintake|\bcohort|\bacademic\s+year|\bsince|\best\.?|"
    r"\bfounded|\bguidelines?|\bupdate\s+on|\bnice|\bpost|\bpre|"
    r"\byear\s+in\s+review)\s*[:(]?\s*$", re.I)     # "year in review 2026" (ERS #6122, held Jan 2027): the year reviewed
_YEAR_NOT_EDITION_AFTER = re.compile(r"^\s*\)?\s*(?:exams?|examinations?|sittings?|intake|cohort|entry|guidelines?|diet)\b", re.I)


def edition_years(title) -> Set[int]:
    """Edition years the title states ("ESOC 2027", "UKITE 2026", "Winter Meeting 2026/27" -> {2026, 2027});
    a year that names an exam sitting / guideline / founding date is not an edition year."""
    t = str(title or "")
    out: Set[int] = set()
    for m in _TITLE_YEAR_RX.finditer(t):
        if _YEAR_NOT_EDITION_BEFORE.search(t[max(0, m.start() - 20):m.start()]) or _YEAR_NOT_EDITION_AFTER.search(t[m.end():]):
            continue
        y1 = int(m.group(1))
        out.add(y1)
        if m.group(2):
            y2 = int(m.group(2)) if len(m.group(2)) == 4 else (y1 // 100) * 100 + int(m.group(2))
            if 0 < y2 - y1 <= 1:
                out.add(y2)
    return out


_DOC_SUFFIXES = (".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt", ".odt", ".rtf")   # = remediator/runner.py
_ARCHIVE_SEGMENTS = frozenset({"past", "previous", "archive", "archives", "history"})          # = discovery.ARCHIVE_SEGMENTS
_YEAR_RX = re.compile(r"(?<![0-9])(20\d\d)(?![0-9])")


def _path_tokens(path: str) -> Set[str]:
    out: Set[str] = set()
    for seg in (x for x in path.split("/") if x):
        out.add(seg)
        out.update(t for t in re.split(r"[-_.]+", seg) if t)
    return out


def url_problem(url, row: Optional[dict] = None) -> Optional[str]:
    """Reason code when a booking / organiser URL must not be stored: not http(s) (URL_NOT_HTTP); a document
    (URL_DOCUMENT, same suffixes as remediator/runner._is_document_url); another edition's page
    (URL_OTHER_EDITION: a 20xx year in the path / query that is not the event's - start / end / title year or a
    year in its own source_url - or a past / previous / archive / history path segment, as
    discovery.url_edition_reason)."""
    s = str(url or "").strip()
    try:
        p = urlsplit(s)
    except ValueError:
        return URL_NOT_HTTP
    if p.scheme.lower() not in ("http", "https") or not p.netloc or re.search(r"\s", s):
        return URL_NOT_HTTP
    path = p.path.lower()
    if path.endswith(_DOC_SUFFIXES):
        return URL_DOCUMENT
    row = row or {}
    own = urlsplit(str(row.get("source_url") or ""))
    allowed = fee_rules.event_years_of(row) | set(_YEAR_RX.findall(own.path.lower() + "?" + own.query.lower()))
    if allowed and any(y not in allowed for y in _YEAR_RX.findall(path + "?" + p.query.lower())):
        return URL_OTHER_EDITION
    own_tokens = _path_tokens(own.path.lower())
    if any(t in _ARCHIVE_SEGMENTS and t not in own_tokens for t in _path_tokens(path)):
        return URL_OTHER_EDITION
    return None


def _host_of(u) -> str:
    try:
        return (urlsplit(str(u or "")).hostname or "").lower().removeprefix("www.")
    except ValueError:
        return ""


def _site_of(host: str) -> str:
    """The registrable site of a host: the last two labels, three under a two-letter country second level (org.uk, ac.uk)."""
    labels = [x for x in (host or "").split(".") if x]
    if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in ("co", "org", "ac", "gov", "nhs", "com", "net", "edu"):
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def _same_url(a, b) -> bool:
    try:
        pa, pb = urlsplit(str(a or "")), urlsplit(str(b or ""))
    except ValueError:
        return False
    return (_host_of(a) and _host_of(a) == _host_of(b)
            and pa.path.rstrip("/").lower() == pb.path.rstrip("/").lower())


def _listing_url_over_event_site(old, new, row: dict, ctx: "ContractContext") -> bool:
    """FW5 (LOW e): True when `new` is the source's listing page for this event (the row's source_url, or a page on the
    source's own listing host) and `old` is a usable http(s) link on ANOTHER host (the event's own page / site)."""
    if old in (None, "") or new in (None, ""):
        return False
    if url_problem(old, row) is not None:
        return False
    ho, hn = _host_of(old), _host_of(new)
    if not ho or not hn or ho == hn or _site_of(ho) == _site_of(hn):
        return False                      # same site (webapps.acep.org -> www.acep.org/indyclass): not "the event's own site"
    listing = set(ctx.listing_hosts) | {_host_of(row.get("source_url"))}
    listing.discard("")
    return (_same_url(new, row.get("source_url")) or hn in listing) and ho not in listing


# ---------------------------------------------------------------- descriptions

def _dq():
    import description_quality
    return description_quality


_PLACE_PHRASE_RX = re.compile(
    r"\b(?:at|in|near|outside|from)\s+((?:the\s+)?[A-Z][\w'’&.-]*(?:(?:\s*,\s*|\s+)(?:(?:of|and|the|on|upon|de|du|&)\s+)?[A-Z][\w'’&.-]*)*)")
_FALLBACK_FILLER = set("""take takes taking place held will be from with also on at in the a an and of to for is are
this that our run runs running hosted event""".split())


def _only_when_where(text: str, row: dict) -> bool:
    """True when, once dates, numbers, the title's words, the venue / city, place-name phrases ("at X", "in Y, Z"),
    event-kind words and filler are removed, NO topical word is left - and the text does state a date or a place.
    Row 1654: "The course takes place at Bedruthan Hotel & Spa in Mawgan Porth, Cornwall, on 12 and 13 January 2027."""
    dq = _dq()
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if not t:
        return False
    spans = [(s, e) for (_y, _m, _d, s, e) in _evidence.scan_dates(t)]
    dated = bool(spans)
    placed = False
    for m in _PLACE_PHRASE_RX.finditer(t):
        spans.append((m.start(1), m.end(1)))
        placed = True
    chars = list(t)
    for s, e in spans:
        for i in range(s, min(e, len(chars))):
            chars[i] = " "
    rest = "".join(chars)
    skip = set()
    for v in (row.get("conference_name"), row.get("venue_name"), row.get("city")):
        skip |= set(_evidence.fold(str(v or "")).split())
    if row.get("venue_name") and _evidence.fold(row["venue_name"]).strip() in _evidence.fold(t):
        placed = True
    filler = set(getattr(dq, "_STOP", set())) | set(getattr(dq, "_FILLER_WORDS", set())) | \
        set(getattr(dq, "_DATEPLACE_FILLER", set())) | _FALLBACK_FILLER
    kind_rx = getattr(dq, "_KIND_RX", None)
    months = r"(?i)^(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|(?:mon|tues|wednes|thurs|fri|satur|sun)day)$"
    topical = 0
    for w in re.findall(r"[A-Za-z][A-Za-z'’-]+", rest):
        lw = _evidence.fold(w).strip()
        if len(lw) < 3 or lw in filler or lw in skip or re.match(months, w):
            continue
        if kind_rx is not None and kind_rx.fullmatch(w):
            continue
        if w[0].isupper() and w.lower() not in {"the", "this", "our"} and not t.startswith(w):
            continue                                   # a proper noun outside a place phrase: a name, not a topic
        topical += 1
    return topical == 0 and (dated or placed)


def describes_event_strict(text, row: Optional[dict] = None):
    """description_quality.describes_event plus the row-1654 rule (see module docstring)."""
    dq = _dq()
    row = row or {}
    res = dq.describes_event(text, row)
    if not res.ok:
        return res
    if _only_when_where(text, row):
        return dq.DescribesResult(False, "venue_or_date_only", "says only where / when the event takes place")
    return res


def _description_problem(text, row: dict) -> Optional[Tuple[str, str]]:
    from description_boilerplate import is_boilerplate
    dq = _dq()
    if is_boilerplate(text):
        return DESCRIPTION_BOILERPLATE, "site-wide boilerplate text"
    q = dq.check_description(text, title=row.get("conference_name") or "", start_date=row.get("start_date"),
                             end_date=row.get("end_date"), city=row.get("city"), venue_name=row.get("venue_name"),
                             strict_style=False, min_words=1)
    if not q.ok and q.reason in dq.NULL_ON_NO_GOOD:
        return DESCRIPTION_QUALITY, f"{q.reason}: {q.detail or ''}"[:160]
    s = describes_event_strict(text, row)
    if not s.ok:
        return DESCRIPTION_NOT_DESCRIBING, f"{s.reason}: {s.detail or ''}"[:160]
    return None


# ---------------------------------------------------------------- check_conference

def _method(ctx: ContractContext, fieldname: str, ev) -> str:
    if fieldname in ctx.methods:
        return ctx.methods[fieldname]
    if ev is not None and ev.kind == "structured":
        return "structured"
    if ctx.writer == "remediator":
        return "remediator"
    if ctx.writer == "description_writer":
        return "llm"
    if ev is not None and ev.kind == "subpage":
        return "discovery"
    return "extractor"


# a local-centres course is 'online' only when its own page says the COURSE is online and nothing face-to-face
_COURSE_ONLINE_RX = re.compile(r"\b(?:fully\s+online|delivered\s+(?:entirely\s+|wholly\s+)?online|online\s+(?:course|programme|only|"
                               r"instructor\s+programme)|virtual\s+(?:course|classroom)|e-?learning\s+(?:course|only)|webinars?)\b", re.I)
_FACE_TO_FACE_RX = re.compile(r"\bface[- ]to[- ]face\b|\bin[- ]person\b|\bcourse\s+centres?\b|\bhands[- ]on\b", re.I)


def _page_says_online(ctx: "ContractContext") -> bool:
    texts = [e.text or "" for e in ctx.own_page()]
    return any(_COURSE_ONLINE_RX.search(t) for t in texts) and not any(_FACE_TO_FACE_RX.search(t) for t in texts)


# OR-FW5 (Level 2): a booking word just before an online phrase ("registration is online only") names how to book
_BOOKING_WORD_RX = re.compile(r"\b(?:regist\w*|book\w*|pay\w*|purchas\w*|submi\w*|apply|applications?|tickets?|order\w*)\b", re.I)
# OR-FW5 (Level 2): the title names the event online as a segment of its own ("AAC Training Days - online", "(Virtual)")
_TITLE_ONLINE_SEGMENT_RX = re.compile(r"(?:^|[-–—|:(\[]\s*)(?:online|virtual)\s*(?:[)\]]|$|[-–—|:])", re.I)
# OR-FW7 (M2, Level 2): of the _COURSE_ONLINE_RX phrases (the set 0d18df5 accepted - never widened, so no stored place goes
# that 0d18df5 kept), only a statement about THIS event counts, never an incidental mention ("Explore our webinars and
# online courses", "Related: FDI webinar series", "also available as an e-learning course afterwards" on FDI #3713 must
# not null the stored Phnom Penh): a noun phrase (webinar, online course, virtual classroom, e-learning course) must be
# singular with a determiner ("this / the / a / an" up to two words before: "Join us for an informative webinar"); no
# phrase may sit beside an aside word (our, related, other, also, explore ...) or before series / recordings / also.
_ONLINE_NOUN_PHRASE_RX = re.compile(r"(?:online\s+(?:course|programme|instructor\s+programme)|virtual\s+(?:course|classroom)|"
                                    r"e-?learning\s+course|webinars?)", re.I)
_ONLINE_DETERMINER_RX = re.compile(r"\b(?:this|the|an?)\s+(?:[\w'-]+\s+){0,2}$", re.I)
_ONLINE_ASIDE_BEFORE_RX = re.compile(r"\b(?:our|related|other|more|upcoming|previous|past|also|explore|browse|see|view|"
                                     r"further|latest)\b", re.I)
_ONLINE_ASIDE_AFTER_RX = re.compile(r"^\W*(?:series|recordings?|library|archive|catalogue|also|afterwards|on[- ]demand)\b", re.I)


def _says_online(w: "_Work") -> bool:
    """OR-FW5 (Level 2): the event POSITIVELY says it is online - its stored title names it online (location.py's shared
    title markers: webinar, e-learning, virtual conference ...; or an 'online' / 'virtual' title segment), or the MAIN content
    (when known; else the text) of an own_page / STRONG page says so (_COURSE_ONLINE_RX; OR-FW7: a statement about THIS event) while no text of those pages has
    face-to-face wording. Only then may rule (e) remove a STORED venue / city; "book online" is no such statement."""
    title = str(w.old.get("conference_name") or w.merged().get("conference_name") or "")
    try:
        import location
        if title and location._TITLE_ONLINE.search(title):
            return True
    except Exception:  # noqa: BLE001
        pass
    if title and _TITLE_ONLINE_SEGMENT_RX.search(title):
        return True
    pages = [e for e in w.ctx.corpus if e.identity in _evidence.IDENTITIES_OK and e.kind != "structured" and (e.text or "").strip()]

    def online(t: str) -> bool:
        # "Registration is online only" / "book online" names how to book, not how the event is held; OR-FW7 (M2): only a
        # statement about THIS event counts - not "our webinars", "webinar series", "also available as"
        for m in _COURSE_ONLINE_RX.finditer(t):
            before = t[max(0, m.start() - 40):m.start()]
            if _BOOKING_WORD_RX.search(before):
                continue
            line_before = t[t.rfind("\n", 0, m.start()) + 1:m.start()]
            if _ONLINE_ASIDE_BEFORE_RX.search(line_before[-60:] + " " + m.group(0)):
                continue
            if _ONLINE_ASIDE_AFTER_RX.search(t[m.end():m.end() + 40]):
                continue
            if _ONLINE_NOUN_PHRASE_RX.fullmatch(m.group(0)) and (
                    m.group(0).lower().endswith("webinars") or not _ONLINE_DETERMINER_RX.search(line_before)):
                continue
            return True
        return False
    return (any(online(e.main if e.main is not None else e.text) for e in pages)
            and not any(_FACE_TO_FACE_RX.search(e.text or "") for e in pages))


class _Work:
    """Mutable state of one check_conference call: the output patch, the old row, rejections, evidence."""

    def __init__(self, patch: Dict[str, Any], old: Dict[str, Any], ctx: ContractContext):
        self.patch, self.old, self.ctx = patch, old, ctx
        self.row: Dict[str, Any] = dict(patch)
        self.rej: List[Rejection] = []
        self.evid: Dict[str, Dict[str, Any]] = {}
        self.flags: Dict[str, Rejection] = {}

    def cur(self, f):
        return self.row[f] if f in self.row else self.old.get(f)

    def merged(self) -> Dict[str, Any]:
        return {**self.old, **self.row}

    def is_new(self, f) -> bool:
        return f in self.patch and f in self.row and self.patch.get(f) != self.old.get(f)

    def note(self, f: str, code: str, old_value, new_value, detail: str = "") -> None:
        self.rej.append(Rejection(f, code, old_value, new_value, detail))

    def flag(self, f: str, detail: str, proposed=None) -> None:
        """OR-TA: the stored value of `f` stays although this write could not confirm it (one flag per field; details join)."""
        o = self.old.get(f)
        prev = self.flags.get(f)
        if prev is not None:
            if detail and detail not in prev.detail:
                self.flags[f] = Rejection(f, STORED_VALUE_KEPT_UNCONFIRMED, o, prev.new_value, f"{prev.detail}; {detail}"[:300])
            return
        self.flags[f] = Rejection(f, STORED_VALUE_KEPT_UNCONFIRMED, o, o if proposed is None else proposed, detail[:300])

    def reject(self, f: str, code: str, detail: str = "", old_ok: Optional[Callable[[Any], bool]] = None,
               mode: str = "keep_old") -> None:
        """mode 'keep_old': drop the field from the patch when the existing value passes `old_ok`, else NULL;
        'null': NULL; 'removed': drop from the patch (the existing value stays, whatever it is).
        OR-TA (owner rule 2026-12-10): only a SPECIFIC_RULE_CODES code may NULL a stored (non-empty) value; any other code
        refuses the new value and keeps the stored one (dropped from the patch), flagged STORED_VALUE_KEPT_UNCONFIRMED."""
        new, o = self.cur(f), self.old.get(f)
        if mode == "removed" or (mode == "keep_old" and f in self.row and o not in (None, "") and o != new
                                 and old_ok is not None and _safe(old_ok, o)):
            self.row.pop(f, None)
        elif o not in (None, "") and code not in SPECIFIC_RULE_CODES:
            self.row.pop(f, None)
            self.flag(f, f"{code}: {detail}" if detail else code, new)
        else:
            self.row[f] = None
        self.note(f, code, o, new, detail)

    def rejected(self, f: str) -> List[Rejection]:
        return [r for r in self.rej if r.field == f]


def remediator_value_unset(field: str, row: Optional[Dict[str, Any]]) -> bool:
    """True when `field` of the stored `row` holds nothing the remediator would be overwriting: NULL / "" - and, for
    `abstract_open`, a False with no abstract_deadline and no abstract_deadline_note (the default of an empty row: there is
    no abstract information that False could be an answer about). A True, or a False beside a deadline / note, is a value."""
    row = row or {}
    v = row.get(field)
    if v in (None, ""):
        return True
    return (field == "abstract_open" and v is False
            and row.get("abstract_deadline") in (None, "") and row.get("abstract_deadline_note") in (None, ""))


def check_conference(patch: Dict[str, Any], existing: Optional[Dict[str, Any]], ctx: ContractContext) -> ConferenceVerdict:
    """See the module docstring. Order: writer discipline -> title -> dates -> URLs -> location / course
    carry-ins -> evidence fields (venue, city, abstract deadline, CPD) -> description -> classification."""
    if not isinstance(ctx, ContractContext):
        raise TypeError("data_contract.check_conference needs a ContractContext (fail closed)")
    w = _Work(dict(patch or {}), dict(existing or {}), ctx)
    is_insert = existing is None

    # ---- 1. writer discipline (F3 descriptions, F4 remediator, FIELD_POLICY, authoritative fields)
    if w.patch.get("description") not in (None, "") and ctx.writer != "description_writer":
        w.reject("description", DESCRIPTION_WRONG_WRITER, f"writer {ctx.writer} may not publish descriptions", mode="removed")
    for f in list(w.patch):
        if f in _BOOKKEEPING or f not in w.row:
            continue
        o = w.old.get(f)
        if (ctx.writer == "remediator" and not remediator_value_unset(f, w.old) and w.patch[f] != o
                and f not in ctx.flagged):
            w.reject(f, REMEDIATOR_OVERWRITE, "the remediator fills only NULL or contract-flagged fields", mode="removed")
        elif f in ctx.authoritative and ctx.writer != "scraper" and w.patch[f] != o:
            w.reject(f, AUTHORITATIVE_FIELD, "the source's extractor owns this field", mode="removed")
    for f, pol in ctx.field_policy.items():
        if f != "pricing" and str(pol).lower() in NO_VALUE_POLICIES and w.cur(f) not in (None, ""):
            w.reject(f, FIELD_POLICY, f"FIELD_POLICY {f}={pol}", mode="null")
    _specialty_fill_only(w)

    title = w.merged().get("conference_name")
    on_demand = bool(ctx.is_on_demand if ctx.is_on_demand is not None else w.merged().get("is_on_demand"))

    # ---- 2. title
    if title_is_navigation(title):
        return _verdict(w, True, TITLE_NAVIGATION)
    if (w.is_new("conference_name") and w.old.get("conference_name") not in (None, "")
            and title_from_own_url(w.patch.get("conference_name"), w.old, w.patch)):
        # OB-T1 B (owner 2026-12-12): never a title built from the URL over a stored title (RCSEng run 48995308655 proposed
        # 39 slug titles from server-error pages). The stored title stays; nothing is flagged (the stored title is not doubted).
        w.reject("conference_name", TITLE_FROM_URL, f"{str(w.patch.get('conference_name'))[:80]!r} is the row's URL slug",
                 mode="removed")
        title = w.merged().get("conference_name")

    # ---- 3. dates
    _date_rules(w, title, on_demand)
    if is_insert and not on_demand:
        last = _last_date(w.cur("start_date"), w.cur("end_date"), ctx.sessions)
        if last is not None and last < ctx.today:
            return _verdict(w, True, DATE_FINISHED_ON_INSERT)

    # ---- 4. URLs
    merged = w.merged()
    for f in ("booking_url", "organiser_url"):
        v = w.cur(f)
        if v in (None, ""):
            continue
        code = url_problem(v, merged)
        if code:
            w.reject(f, code, str(v)[:120], old_ok=lambda o: url_problem(o, merged) is None)
        elif w.is_new(f) and _listing_url_over_event_site(w.old.get(f), v, merged, ctx):
            # FW5 (LOW e): the event's own page / site stays the booking (organiser) link; the source's listing page is
            # not a better one (SAM #2829 amcccon.accpfb.com -> the SAM page; EANM UCG #2250 -> eanm.org/stec_event/...)
            w.reject(f, URL_LISTING_PAGE, f"{str(v)[:80]} is the listing's page; {str(w.old.get(f))[:80]} is the event's own",
                     mode="removed")

    # ---- 5. location / format / course carry-ins
    _location_rules(w)

    # ---- 6. evidence fields
    _evidence_rules(w)
    _address_follows_venue(w)          # VP2: an address never outlives (or lands without) its venue

    # ---- 7. description (only the description writer gets here with a new text)
    if ctx.writer == "description_writer" and w.patch.get("description") not in (None, ""):
        prob = _description_problem(w.patch["description"], w.merged())
        if prob:
            w.reject("description", prob[0], prob[1], old_ok=lambda o: _description_problem(o, w.merged()) is None)

    # ---- 8. OR-FW3: a stored True is not overwritten by a "no information" False
    _stored_true_rules(w)

    # ---- 9. RD2 rule F backstop: the format is never blanked, and only in_person / online / hybrid is stored
    _format_guard(w)

    return _verdict(w, False, None)


def _url_slug_titles(url: Any) -> Set[str]:
    """Title forms a scraper builds from a URL's last path segment ('advanced-trauma-life-support-11e' ->
    'Advanced Trauma Life Support 11e' / 'Advanced Trauma Life Support 11E'), compared case-sensitively."""
    if not isinstance(url, str) or not url:
        return set()
    try:
        from urllib.parse import urlparse, unquote
        segs = [x for x in (urlparse(url).path or "").split("/") if x]
    except ValueError:
        return set()
    if not segs:
        return set()
    words = [x for x in re.split(r"[-_+\s]+", re.sub(r"\.(?:html?|aspx?|php)$", "", unquote(segs[-1]), flags=re.I)) if x]
    if len(words) < 2:
        return set()
    plain = " ".join(words)
    return {" ".join(x.capitalize() for x in words), plain.title(), plain}


def title_from_own_url(title: Any, old: Dict[str, Any], patch: Optional[Dict[str, Any]] = None) -> bool:
    """OB-T1 B: True when `title` is exactly a title-cased slug of the row's own URL (source_url / booking_url, stored or in
    this write). A slug of one word never counts (too likely to be the real name)."""
    if not isinstance(title, str) or not title.strip():
        return False
    t = re.sub(r"\s+", " ", title).strip()
    urls = [(old or {}).get(k) for k in ("source_url", "booking_url")] + [(patch or {}).get(k) for k in ("source_url", "booking_url")]
    return any(t in _url_slug_titles(u) for u in urls)


def _specialty_fill_only(w: "_Work") -> None:
    """RD2 rule A (owner 2026-12-11): a stored non-empty specialty is never changed (nor emptied) by any writer judged here -
    the proposal is refused and copied (SPECIALTY_FILL_ONLY); an empty stored specialty may be filled."""
    o = w.old.get("specialty")
    if "specialty" not in w.row or o in (None, "") or not str(o).strip():
        return
    new = w.row.get("specialty")
    if new is not None and str(new).strip() == str(o).strip():
        return
    w.reject("specialty", SPECIALTY_FILL_ONLY,
             f"specialty is fill-only until the owner's specialty review: {str(o)[:60]!r} kept, {str(new)[:60]!r} refused",
             mode="removed")


def _safe(fn, v) -> bool:
    try:
        return bool(fn(v))
    except Exception:  # noqa: BLE001
        return False


def _last_date(start, end, sessions) -> Optional[date]:
    ds = [d for d in (_date(start), _date(end)) if d]
    for s in sessions or []:
        ds += [d for d in (_date(s.get("start_date")), _date(s.get("end_date"))) if d]
    return max(ds) if ds else None


def _date_rules(w: _Work, title, on_demand: bool) -> None:
    today = w.ctx.today
    for f in ("start_date", "end_date"):
        v = w.cur(f)
        if v in (None, ""):
            continue
        d = _date(v)
        if d is None:
            w.reject(f, DATE_NOT_ISO, f"{v!r} is not YYYY-MM-DD", old_ok=lambda o: _date(o) is not None)
        elif not _in_window(d, today):
            w.reject(f, DATE_OUT_OF_WINDOW, f"{d} outside -{WINDOW_YEARS_BACK}..+{WINDOW_YEARS_AHEAD} years of {today}",
                     old_ok=lambda o: _date(o) is not None and _in_window(_date(o), today))
    sd, ed = _date(w.cur("start_date")), _date(w.cur("end_date"))
    if sd and ed and ed < sd:
        w.reject("end_date", DATE_START_AFTER_END, f"end {ed} before start {sd}",
                 old_ok=lambda o: _date(o) is not None and _date(o) >= sd)
    # LOW b (fix wave 3): the title's edition year refuses only a NEW / CHANGED date (the stored date always stays), and
    # never on a course or a webinar / webcast (a programme / survey / cohort year in the title is not the date).
    ys = edition_years(title)
    sd = _date(w.cur("start_date"))
    changed = w.is_new("start_date") or w.is_new("end_date")
    exempt = (str(w.cur("event_type") or "") == "course"
              or bool(re.search(r"\b(?:webinars?|webcasts?|e-?learning)\b", str(title or ""), re.I)))
    if ys and sd and sd.year not in ys and not on_demand and changed and not exempt:
        detail = f"title year(s) {sorted(ys)} vs start {sd}"
        for f in ("start_date", "end_date"):
            if w.is_new(f):
                w.reject(f, DATE_TITLE_YEAR_MISMATCH, detail, mode="removed")


def _is_marker(text) -> bool:
    if not text:
        return False
    try:
        import location
        return bool(location._is_marker(str(text)))
    except Exception:  # noqa: BLE001
        return bool(re.fullmatch(r"(?i)\s*(?:(?:location|venue|format)\s*[:\-\u2013]?\s*)?(?:online|virtual|webinar|zoom|teams)\s*", str(text)))


def _cpd_days(w: "_Work") -> Tuple[int, bool]:
    """(days, known) of the CPD per-day cap (OR-TA). A course with future sessions: the longest single future session among
    those with both dates; none with an end date -> (1, False). Otherwise start..end; a start alone is one day; no start ->
    (1, False)."""
    if str(w.cur("event_type") or "") == "course":
        future = _future_sessions(w.ctx)
        if future:
            lengths = [max(1, (ed - sd).days + 1) for sd, ed in
                       ((_date(s.get("start_date")), _date(s.get("end_date"))) for s in future) if sd and ed]
            return (max(lengths), True) if lengths else (1, False)
    sdt, edt = _date(w.cur("start_date")), _date(w.cur("end_date"))
    if sdt and edt and edt >= sdt:
        return (edt - sdt).days + 1, True
    return 1, sdt is not None


def _patch_nulls_stored(w: _Work, f: str) -> bool:
    """OR-TA: this write sets a stored (non-empty) `f` to None / "" - the rule that justifies it is recorded against it (the
    quarantine copy then names that rule, not the generic 'nulled')."""
    return f in w.row and w.row[f] in (None, "") and w.old.get(f) not in (None, "")


def _future_sessions(ctx: "ContractContext") -> List[dict]:
    return [s for s in (ctx.sessions or [])
            if (_date(s.get("end_date")) or _date(s.get("start_date")) or date.min) >= ctx.today]


def _fold_value(v) -> str:
    return " ".join(_evidence.fold(str(v or "")).split())


_ONLINE_PLACE_RX = re.compile(r"\b(?:virtual|online|zoom|ms\s+teams|microsoft\s+teams|webinars?|webcasts?|livestream)\b", re.I)


def session_place_value(v) -> Optional[str]:
    """OR-TA: a session's venue / city as a PLACE, or None - an online marker ("Online", "Location Online") or a value naming
    an online meeting ("Virtual - online meeting London") is not a place a parent can take from its sessions."""
    if not isinstance(v, str) or not v.strip() or _is_marker(v) or _ONLINE_PLACE_RX.search(v):
        return None
    return " ".join(v.split())


def session_evidence(field: str, value, sessions: Optional[List[dict]], today: date) -> Optional[Dict[str, Any]]:
    """OR-TA: a course's own session data evidences its parent venue_name / city when EVERY future session that names one
    (an online marker is not a place) names this value (fold-compared, as evidence.py compares: case, accents and punctuation
    ignored) and at least one does. Returns the snippet text ("<n> future sessions: <value>") or None. Sessions carry no
    cpd_points column (supabase_schema.sql course_sessions), so CPD has no session evidence."""
    if field not in ("venue_name", "city") or value in (None, ""):
        return None
    want = _fold_value(value)
    if not want:
        return None
    future = [s for s in (sessions or [])
              if (_date(s.get("end_date")) or _date(s.get("start_date")) or date.min) >= today]
    named = [s.get(field) for s in future if s.get(field) not in (None, "")]
    if any(session_place_value(v) is None for v in named + [s.get("venue_name") for s in future
                                                            if s.get("venue_name") not in (None, "")]):
        return None                                  # a session held online / at a marker 'place' evidences no parent place
    named = [session_place_value(v) for v in named]
    if not named or any(_fold_value(v) != want for v in named):
        return None
    return {"text": f"{len(named)} future session(s): {str(value)[:150]}"}


_INLINE_PLACE_LABEL_RX = re.compile(r"^\W*(?:(?:event|course|conference|meeting|congress)\s+)?(?:venue|location|address|where)"
                                    r"\s*[:\-\u2013]\s*(\S.*)$", re.I)


def _labelled_places(ctx: "ContractContext") -> List[str]:
    """The places the event's own page states under a place label, on the text places are judged on (evidence._place_text:
    main content, registered-office lines blanked): the line under a label-only line ("Location of the event" / "Venue")
    and the rest of a "Venue: ..." / "Location - ..." line."""
    out: List[str] = []
    for e in ctx.own_page():
        lines = [ln.strip() for ln in _evidence._place_text(e).split("\n")]
        for i, ln in enumerate(lines):
            if not ln:
                continue
            m = _INLINE_PLACE_LABEL_RX.match(ln)
            if m:
                out.append(m.group(1))
            elif _evidence._PLACE_LABEL_LINE_RX.match(ln):
                nxt = next((x for x in lines[i + 1:i + 4] if x), "")
                if nxt:
                    out.append(nxt)
    return [p for p in out if len(re.findall(r"[A-Za-z]", p)) >= 3]


def _city_of(text) -> Optional[str]:
    """The city location.normalise resolves `text` (a venue / address line) to, folded; None when it resolves none."""
    try:
        import location
        res = location.normalise(text, None, None, text, None, None)
        return _fold_value(res.city) or None
    except Exception:  # noqa: BLE001
        return None


def _segments(place: str) -> List[str]:
    """The folded place and its comma segments with >= 5 characters and a letter (the venue / street parts of a label)."""
    out = [_fold_value(place)] + [_fold_value(x) for x in str(place or "").split(",")]
    return [x for x in out if len(x) >= 5 and re.search(r"[a-z]", x)]


def _footer_only_place(value, ctx: "ContractContext", stored_city=None, venue_text=None, field: str = "city") -> bool:
    """OR-TA specific rule (owner: "footer or registered-office address"), narrowed by OR-FW1. True only when ALL hold:
    (1) the event's own page prints the stored place, but never where a place can be evidenced - every occurrence sits on a
        registered-office / company-number / head-office / copyright line (evidence._EXCLUDED_PLACE_LINE_RX) or, when the
        page's main content is known, outside it (site footer / nav chrome);
    (2) the page's main content states a place under a place label (_labelled_places), every one of which resolves
        (location.normalise / its gazetteer) to a city DIFFERENT from the stored one - for a city the stored city; for a
        venue the city the stored venue / its footer lines resolve to, else the stored city (SAM #2829: a registered office
        in Eastleigh stored as the venue of a Middlesbrough course whose city is right);
    (3) no footer line that prints the stored place also holds the labelled venue / street text or the row's own venue
        (`venue_text`) - an event at the organiser's own building (RCGP: "Venue / RCGP, 30 Euston Square"; footer
        "30 Euston Square, London NW1 2FB") keeps its London.
    ATOM #1934: footer "The Royal College of Radiologists / 63 Lincoln's Inn Fields / London WC2A 3JW", "Location of the
    event: We The Curious ... Bristol BS1 5DB" -> the stored London / RCR address go. Anything else is not this rule (a
    stored value the page does not confirm is kept, flagged)."""
    want = _fold_value(value)
    if len(want) < 3:
        return False
    rx = re.compile(r"(?<![a-z0-9])" + r"\s+".join(map(re.escape, want.split())) + r"(?![a-z0-9])")
    footer_lines: List[str] = []
    try:
        for e in ctx.own_page():
            if rx.search(_evidence.fold(_evidence._place_text(e))):
                return False                         # printed where a place counts: not a footer value
            text = e.text or ""
            ftext = _evidence.fold(text)
            for m in rx.finditer(ftext):
                ls = text.rfind("\n", 0, m.start()) + 1
                le = text.find("\n", m.end())
                footer_lines.append(text[ls: len(text) if le < 0 else le])
        if not footer_lines:
            return False
        others = _labelled_places(ctx)
        if not others:
            return False
        ffooter = " ".join(_fold_value(x) for x in footer_lines)
        guard = [g for p in others for g in _segments(p)] + (_segments(venue_text) if venue_text else [])
        if any(g in ffooter for g in guard):
            return False                             # the footer line holds the event's own venue: its city is the event's
        labelled = [_city_of(p) for p in others]
        if not labelled or None in labelled:
            return False                             # a labelled place we cannot place proves nothing
        if field == "venue_name":
            ref = _city_of(value) or _city_of(", ".join(footer_lines)) or _fold_value(stored_city)
        else:
            ref = _fold_value(value) or _city_of(", ".join(footer_lines))
        return bool(ref) and all(c != ref for c in labelled)
    except Exception:  # noqa: BLE001 - uncertainty keeps the stored value
        return False


def _location_rules(w: _Work) -> None:
    ctx = w.ctx
    merged = w.merged()
    # (a) location.py's shared rule decides 'online' from marker venues / titles ("Location Online", "webinar")
    try:
        import location
        res = location.normalise(merged.get("venue_name"), merged.get("city"), merged.get("region"), None,
                                 merged.get("event_format"), merged.get("conference_name"),
                                 prior_country=merged.get("country"))
        why = [r for r in res.reasons if r.startswith("format_online")]
        if res.event_format == "online" and merged.get("event_format") != "online" and why:
            w.row["event_format"] = "online"
            w.note("event_format", LOCATION_FORMAT_FROM_TEXT, w.old.get("event_format"), merged.get("event_format"), ",".join(why))
    except Exception:  # noqa: BLE001
        pass
    # (b) a venue / city that is only an online marker is not a place. RD2 rule F (owner 2026-12-11): nor one that OPENS with a
    # marker ("Virtual event, United Kingdom Also of Interest ...", RCPath #4608; "Virtual - online meeting London", RCSEng
    # #533) - the value says the event is virtual. Clearing it makes the format 'online' when no real city remains (a real
    # venue left beside it: 'hybrid'); rule (e) then does not second-guess the format in the same write.
    cleared = False
    for f in ("venue_name", "city"):
        if _virtual_place(w.cur(f)):
            w.reject(f, LOCATION_MARKER_VENUE, f"{str(w.cur(f))[:60]!r} is an online marker, not a place", mode="null")
            cleared = True
    # Level 2: the format follows only when the marker leaves no other place behind it (a real venue -> 'hybrid'; nothing ->
    # 'online'); a marker venue beside a stored real city keeps the stored format (the location normaliser's has_place rule)
    if cleared and w.cur("event_format") not in ("online", "hybrid") and not _real_venue(w.cur("city")):
        if _real_venue(w.cur("venue_name")):
            # RD6 (owner reading of rule F): 'hybrid' only on evidence from THIS read - the marker was read tonight (it is in
            # this write's patch) or the event states online / hybrid now; a stored marker alone keeps the stored format
            marker_now = any(f in w.patch and _virtual_place(w.patch.get(f)) for f in ("venue_name", "city"))
            if marker_now or _online_this_read(w):
                proposed = w.cur("event_format")
                w.row["event_format"] = "hybrid"
                w.note("event_format", LOCATION_FORMAT_FROM_TEXT, w.old.get("event_format"), proposed,
                       "an online marker beside a physical venue: hybrid")
            else:
                _keep_format(w, LOCATION_ONLINE_WITH_VENUE,
                             "a stored online marker beside a physical venue; the event does not say it is online / hybrid")
        else:
            proposed = w.cur("event_format")
            w.row["event_format"] = "online"
            w.note("event_format", LOCATION_FORMAT_FROM_TEXT, w.old.get("event_format"), proposed,
                   "the venue / city is an online marker: online")
    # (b2) RD2 rule D: a notice ("RECORDING ONLY", "TBC", "Sold out") or a single lower-case word ("royal") is no place. A NEW one
    # is refused (the stored value stays); a STORED one goes only when this write itself empties it (the clean-up tool), and
    # that removal is recorded under the rule's code instead of the generic 'nulled'.
    for f in ("venue_name", "city"):
        v = w.cur(f)
        if v not in (None, "") and w.is_new(f) and _notice_value(v):
            w.reject(f, LOCATION_NOTICE_VALUE, f"{str(v)[:60]!r} is a notice / fragment, not a place", mode="removed")
        elif _patch_nulls_stored(w, f) and _notice_value(w.old.get(f)):
            w.note(f, LOCATION_NOTICE_VALUE, w.old.get(f), None, f"stored {str(w.old.get(f))[:60]!r} is a notice, not a place")
    # (b3) VP2 (owner 2026-12-11): never a less detailed venue / city than the stored one unless the event moved; a venue that is
    # only a town / region / country is no venue
    for f in ("venue_name", "venue_address"):
        _vp2_shortened(w, f)
    _vp2_city_shortened(w)
    _city_as_venue_rule(w)
    is_course = str(w.cur("event_type") or "") == "course"
    sched = str(w.cur("schedule_type") or "")
    # (c) a local-centres / no-dates course carries no date, place or 'online' it did not publish
    if is_course and sched in ("local_centres", "none_published"):
        for f in ("start_date", "end_date", "venue_name", "city"):
            if w.cur(f) not in (None, "") or _patch_nulls_stored(w, f):
                w.reject(f, COURSE_CARRY_IN, f"{sched} course publishes no {f}", mode="null")
        if w.cur("event_format") == "online" and not _page_says_online(ctx):
            # RD2 rule F: the format is never blanked - a NEW 'online' is refused, a stored one stays (flagged)
            _keep_format(w, COURSE_CARRY_IN, f"{sched} course: 'online' not on its own page")
    # (d) course with future sessions: > 1 city -> no parent place; in-person sessions -> not 'online'
    future = _future_sessions(ctx)
    if future:
        cities = {_evidence.fold(str(s.get("city"))).strip() for s in future if s.get("city") and not _is_marker(s.get("city"))}
        if len(cities) > 1:
            for f in ("venue_name", "city"):
                if w.cur(f) not in (None, "") or _patch_nulls_stored(w, f):
                    w.reject(f, COURSE_MULTI_CITY_PARENT, f"future sessions in {len(cities)} cities", mode="null")
        in_person = any((s.get("venue_name") and not _is_marker(s.get("venue_name"))) or
                        (s.get("city") and not _is_marker(s.get("city"))) for s in future)
        if in_person and w.cur("event_format") == "online":
            # RD2 rule F (Level 2): a parent course with in-person sessions keeps its stored format, flagged - the sessions are
            # not the parent's venue, so this is not the 'hybrid' case; a NEW 'online' is refused
            _keep_format(w, COURSE_ONLINE_WITH_SESSIONS, "sessions are held at physical venues")
    # (e) online with a physical place. RD2 rule F (owner 2026-12-11) replaces the blanking of the format (14 rows of the
    # 11 Dec recheck): a REAL venue (not a marker / notice / placeholder; a new one only when the page evidences it) beside
    # online evidence FROM THIS READ (RD6, owner reading: the title / page states online, virtual, hybrid or a livestream -
    # _online_this_read; a stored 'online' alone is NOT such evidence) makes the event 'hybrid' and keeps the venue. A stored
    # 'online' beside a real venue with no such statement keeps the stored format, flagged (never hybrid, never NULL). A city with no venue stays as before (OR-FW5: it goes only when the event positively
    # says it is online; otherwise kept, flagged); its format is then kept, flagged - never NULL. A new 'online' the event
    # does not state (booking wording) is refused beside a stored place (OR-FW5), the stored format stays.
    if w.cur("event_format") == "online" and (w.cur("venue_name") or w.cur("city")) and not cleared:
        fmt_new = w.is_new("event_format")
        dates = [w.cur("start_date"), w.cur("end_date")]
        ev_of = {f: _evidence.find(f, w.cur(f), ctx.corpus, event_dates=dates) is not None
                 for f in ("venue_name", "city") if w.cur(f)}
        place_ev = any(ev_of.values())
        says = _says_online(w)
        venue = w.cur("venue_name")
        venue_real = _real_venue(venue) and (not w.is_new("venue_name") or ev_of.get("venue_name", False))
        if venue_real and _online_this_read(w):
            _make_hybrid(w, "a physical venue beside 'online' the event states tonight: the event is hybrid (venue kept)")
        elif place_ev and not fmt_new:
            w.flag("event_format", f"{LOCATION_ONLINE_WITH_VENUE}: a physical city is on the event's page beside 'online'; "
                                   "format kept (never blanked)")
        elif says and not venue_real:
            for f in ("venue_name", "city"):
                if w.cur(f):
                    w.reject(f, LOCATION_ONLINE_WITH_VENUE, "event is online: no physical venue / city", mode="null")
        else:
            why = "'online' beside a place the page does not confirm; the event does not say it is online"
            stored_place = False
            for f in ("venue_name", "city"):
                new, o = w.cur(f), w.old.get(f)
                if not new:
                    continue
                if not w.is_new(f):
                    if not place_ev:                  # an evidenced stored place needs no flag; the new 'online' goes
                        w.flag(f, f"{LOCATION_ONLINE_WITH_VENUE}: {why}")
                    stored_place = True
                elif o not in (None, ""):
                    # a NEW place beside a stored one: the new value is refused, the stored one stays (flagged)
                    w.row.pop(f, None)
                    w.flag(f, f"{LOCATION_ONLINE_WITH_VENUE}: {why}", new)
                    w.note(f, LOCATION_ONLINE_WITH_VENUE, o, new, why)
                    stored_place = True
                else:
                    w.reject(f, LOCATION_ONLINE_WITH_VENUE, "event is online: no physical venue / city", mode="null")
            if stored_place:
                if fmt_new:
                    # a NEW 'online' never sits beside a stored place the event does not show is wrong (the stored format stays)
                    _keep_format(w, LOCATION_ONLINE_WITH_VENUE, why)
                else:
                    # RD6: a stored venue beside a stored 'online' with no statement tonight is not 'hybrid' - kept, flagged
                    w.flag("event_format", f"{LOCATION_ONLINE_WITH_VENUE}: {why}")


# ---------------------------------------------------------------- VP2: venue - full and clear (owner 2026-12-11)
# Level 2 (recorded in data/README.md "VP2"): the event's VENUE CONTEXT is (1) each schema.org Event.location of the own page
# (llm_agent hands it over as an own_page 'structured' text opening with location.STRUCTURED_VENUE_MARK) and (2) each labelled
# venue / address value of an own_page / STRONG text's place text (location.venue_values: "Venue:" / "Location -" / "Where:" /
# "Address:" lines, the block under a label-only "Venue" line, a "held at" clause that is not about the past; lines under a
# past-edition / hotel / travel / contact heading are left out). Never "anywhere on the page" (FR final review: ExCeL listed
# under past congresses / hotels).


def _vp2_context(ctx: "ContractContext") -> List[Tuple[str, str]]:
    """[(kind, whole text)] of the event's venue context ('venue' | 'address'; see the comment above)."""
    cache = ctx.__dict__.setdefault("_vp2", {})
    if "context" in cache:
        return cache["context"]
    out: List[Tuple[str, str]] = []
    try:
        import location
        for e in ctx.corpus:
            if e.identity not in _evidence.IDENTITIES_OK or not (e.text or "").strip():
                continue
            whole = location.structured_whole(e.text) if e.kind == "structured" else None
            if whole:
                out.append(("venue", whole))
                continue
            out += location.venue_context_items(text=_evidence.venue_text(e))
    except Exception:  # noqa: BLE001 - no context: a shorter value is never taken over a stored one
        out = []
    cache["context"] = out
    return out


def _vp2_keep_reason(w: "_Work", f: str, stored) -> Optional[str]:
    """Why the stored (fuller) value stays, or None when the event moved: still in tonight's venue context; or no venue context
    names a place at all (an address line alone shows no move). A change notice naming the stored place always lets it go."""
    if _vp2_change_notice(w.ctx, stored):
        return None
    import location
    items = _vp2_context(w.ctx)
    want = location.place_words(stored)
    if any(want <= location.place_words(v) for _k, v in items):
        return f"the stored {f} is still in tonight's venue context"
    if not any(k == "venue" for k, _v in items):
        return "tonight's page names no venue (structured location / labelled venue line)"
    return None


def _vp2_change_notice(ctx: "ContractContext", stored) -> bool:
    """A line of an own / STRONG page that announces a change of venue (changed, moved, relocated, new venue, no longer,
    previously, ...) and names the stored place: the stored value is never kept on its strength (FR re-review N1)."""
    try:
        import location
        want = location.place_words(stored)
        if not want:
            return False
        for e in ctx.corpus:
            if e.identity not in _evidence.IDENTITIES_OK or e.kind == "structured":
                continue
            for ln in _evidence.venue_text(e).split("\n"):
                if location._VR_CHANGE.search(ln) and want <= location.place_words(ln):
                    return True
    except Exception:  # noqa: BLE001
        return False
    return False


def _country_words(country) -> Set[str]:
    try:
        import location
        d = location._get()
        return {t for k, c in d.country_idx.items() if c == country for t in k.split()} if country else set()
    except Exception:  # noqa: BLE001
        return set()


def _city_venue(w: "_Work", v) -> bool:
    try:
        import location
        return location.is_city_as_venue(v, city=w.cur("city") or w.old.get("city"),
                                         region=w.cur("region") or w.old.get("region"),
                                         country=w.cur("country") or w.old.get("country"))
    except Exception:  # noqa: BLE001
        return False


def _vp2_no_place(v) -> bool:
    """A stored venue that names no place (an online marker, a notice / fragment, a date). Not _real_venue: its placeholder
    pattern takes "Contact ..." / "See ..." names for placeholders (FR re-review N3: Contact Theatre is a real venue)."""
    return not isinstance(v, str) or len(re.findall(r"[A-Za-z]", v)) < 3 or _is_marker(v) or _notice_value(v) or _virtual_place(v)


def _vp2_keep(w: "_Work", f: str, why: str) -> None:
    """The stored value stays; the proposal is refused (copied to the holding table as a refused proposal)."""
    w.reject(f, LOCATION_KEPT_FULLER, f"{str(w.cur(f))[:60]!r} is a shorter form of the stored {str(w.old.get(f))[:80]!r}; "
                                      f"{why}", mode="removed")


def _vp2_shortened(w: "_Work", f: str) -> None:
    """VP2 item 2 (owner 2026-12-11) for venue_name / venue_address: tonight's value is a shortened / contained version of the
    stored one (its words are a proper subset; for the venue also a town-only value or a bare street address over a named
    venue) that LOSES words the row does not keep elsewhere (city, region, country, the other venue column):
      * the stored value is still in tonight's venue context -> kept (LOCATION_KEPT_FULLER);
      * tonight's page shows no venue context at all -> kept (nothing shows a move; Level 2);
      * otherwise (the context names another place, or a line announces a change of venue) the event moved: the new value is
        taken - a town-only value is no venue, so the stored venue goes and nothing replaces it (LOCATION_VENUE_MOVED).
    A value that adds detail, or only moves words into the city / address / country columns (the split), is taken as usual."""
    if f not in w.row or not w.is_new(f):
        return
    new, old = w.cur(f), w.old.get(f)
    if new in (None, "") or old in (None, ""):
        return
    try:
        import location
    except Exception:  # noqa: BLE001
        return
    if f == "venue_name" and (_vp2_no_place(old) or _city_venue(w, old)):
        return                                            # the stored value is no venue itself: nothing fuller to keep
    nw, ow = location.place_words(new), location.place_words(old)
    city_only = f == "venue_name" and _city_venue(w, new)
    street_only = f == "venue_name" and location.is_address_only(new) and not location.is_address_only(old)
    if not ((nw and nw < ow) or city_only or street_only):
        return                                            # a different value (or more detail): the normal path judges it
    lost = ow - nw
    for c in ("city", "region", "country", "venue_name", "venue_address"):
        if c != f:
            lost -= location.place_words(w.cur(c))
    lost -= _country_words(w.cur("country"))
    if not lost and not city_only and not street_only:
        return                                            # nothing lost: the words now live in their own columns
    why = _vp2_keep_reason(w, f, old)
    if why:
        _vp2_keep(w, f, why)
        return
    if city_only:
        w.reject(f, LOCATION_VENUE_MOVED, f"the venue context no longer names {str(old)[:80]!r} and {str(new)[:60]!r} is only "
                                          "a town: the stored venue goes", mode="null")


def _vp2_city_shortened(w: "_Work") -> None:
    """VP2 items 2+3 for the city: tonight's city is a shorter form of the stored one ("Newcastle" for "Newcastle upon Tyne",
    BSR #3272). Kept when the stored city is still in tonight's venue context, when there is no venue context, or when the
    short form still means the stored city (location.city_reading_consistent: no evidence of another reading). A change notice
    naming the stored city, or venue evidence of another reading, lets the new city through."""
    if "city" not in w.row or not w.is_new("city"):
        return
    new, old = w.cur("city"), w.old.get("city")
    if new in (None, "") or old in (None, ""):
        return
    try:
        import location
    except Exception:  # noqa: BLE001
        return
    nw, ow = location.place_words(new), location.place_words(old)
    if not (nw and nw < ow) or _vp2_change_notice(w.ctx, old):
        return
    why = _vp2_keep_reason(w, "city", old)
    if why:
        _vp2_keep(w, "city", why)
    elif location.city_reading_consistent(new, old, [v for _k, v in _vp2_context(w.ctx)]):
        _vp2_keep(w, "city", "the short form still names the stored city (no evidence of another reading)")


def _vp2_town_words_lost(w: "_Work", v) -> Set[str]:
    """The place words of a town-only venue that the row keeps nowhere else (city, region, country, their aliases and the US
    state's postal code: "Park City, UT" with region Utah loses nothing)."""
    try:
        import location
        d = location._get()
    except Exception:  # noqa: BLE001
        return {"?"}
    kept: Set[str] = set()
    for c in ("city", "region", "country"):
        val = w.cur(c) or w.old.get(c)
        kept |= location.place_words(val)
        kept |= _country_words(val)
        if c == "region" and val in d.us_states:
            kept.add(str(d.us_states[val]).lower())
    return location.place_words(v) - kept


def _city_as_venue_rule(w: "_Work") -> None:
    """VP2 item 4 (specific rule): a venue_name that is only a town / region / country is no venue (location.is_city_as_venue).
    A NEW one beside a stored real venue is refused (the comparison above already judged the stored one); otherwise the value
    goes (a stored one with its holding-table copy) and the town fills an empty city."""
    v = w.cur("venue_name")
    if v in (None, "") or not _city_venue(w, v):
        return
    stored = w.old.get("venue_name")
    stored_real = stored not in (None, "") and not _vp2_no_place(stored) and not _city_venue(w, stored)
    detail = f"{str(v)[:60]!r} is only a town / region / country, not a venue"
    if w.is_new("venue_name") and stored_real:
        w.reject("venue_name", LOCATION_CITY_AS_VENUE, detail, mode="removed")
        return
    if not w.is_new("venue_name") and _vp2_town_words_lost(w, v):
        return                    # Level 2: a stored town-only venue goes only when its words are all kept in city / region /
                                  # country ("Hong Kong SAR, China" with no country stays - dry run 2026-12-12)
    w.reject("venue_name", LOCATION_CITY_AS_VENUE, detail, mode="null")
    if w.cur("city") in (None, ""):
        try:
            import location
            town = location.split_venue(v).city
        except Exception:  # noqa: BLE001
            town = None
        if town:
            w.row["city"] = town


def _address_follows_venue(w: "_Work") -> None:
    """VP2: venue_address belongs to its venue. A NEW address whose venue did not land (refused / kept stored / nulled) is
    refused (LOCATION_ADDRESS_WITHOUT_VENUE); a STORED address goes when the venue it belonged to is replaced by a different
    one or removed, and tonight brings no address of its own (LOCATION_ADDRESS_OF_OLD_VENUE, specific)."""
    try:
        import location
    except Exception:  # noqa: BLE001
        return
    if "venue_address" in w.row and w.is_new("venue_address") and w.cur("venue_address") not in (None, ""):
        proposed = w.patch.get("venue_name") if "venue_name" in w.patch else w.old.get("venue_name")
        landed = w.cur("venue_name")
        if landed in (None, "") or _fold_value(landed) != _fold_value(proposed):
            w.reject("venue_address", LOCATION_ADDRESS_WITHOUT_VENUE,
                     f"the address of {str(proposed)[:60]!r}, which did not land", mode="removed")
    stored = w.old.get("venue_address")
    if stored in (None, "") or "venue_address" in w.patch:
        return
    ov, nv = w.old.get("venue_name"), w.cur("venue_name")
    if ov in (None, "") or _fold_value(ov) == _fold_value(nv):
        return
    ow, nw = location.place_words(ov), location.place_words(nv)
    if nv in (None, "") or not (ow <= nw or nw <= ow):
        w.reject("venue_address", LOCATION_ADDRESS_OF_OLD_VENUE,
                 f"the stored address belonged to {str(ov)[:60]!r}; the venue is now {str(nv)[:60]!r}", mode="null")


# RD6 (owner reading of rule F): a statement on THIS read's own / STRONG pages that the event is hybrid or streamed
_HYBRID_STATED_RX = re.compile(
    r"\bhybrid\s+(?:event|meeting|conference|congress|symposium|summit|course|programme|format|edition)\b"
    r"|\blive[- ]?stream(?:ed|ing)?\b"
    r"|\b(?:attend|join(?:\s+us)?|participate)\s+(?:either\s+)?(?:in[- ]person\s+or\s+)?(?:online|virtually)\b"
    r"|\bin[- ]person\s+(?:and|or|&)\s+(?:online|virtual(?:ly)?)\b|\b(?:online|virtual(?:ly)?)\s+(?:and|or|&)\s+in[- ]person\b",
    re.I)
_TITLE_HYBRID_SEGMENT_RX = re.compile(r"(?:^|[-–—|:(\[]\s*)hybrid\s*(?:[)\]]|$|[-–—|:])", re.I)


def _hybrid_stated(w: "_Work") -> bool:
    title = str(w.old.get("conference_name") or w.merged().get("conference_name") or "")
    if title and _TITLE_HYBRID_SEGMENT_RX.search(title):
        return True
    for e in w.ctx.corpus:
        if e.identity not in _evidence.IDENTITIES_OK or e.kind == "structured":
            continue
        t = e.text or ""
        for m in _HYBRID_STATED_RX.finditer(t):
            if _BOOKING_WORD_RX.search(t[max(0, m.start() - 40):m.start()]):
                continue                                  # "register online or in person" names how to book
            return True
    return False


def _online_this_read(w: "_Work") -> bool:
    """RD6 (owner reading of rule F): online evidence from THIS read - the title / page states the event is online
    (_says_online) or hybrid / livestreamed (_hybrid_stated). A stored 'online' alone is not such evidence."""
    return _says_online(w) or _hybrid_stated(w)


def _virtual_place(v) -> bool:
    """RD2 rule F: a venue / city value that is an online marker ("Location Online", "Virtual event", "Zoom") or OPENS with one
    ("Virtual event, United Kingdom Also of Interest ..."). A marker later in the value ("Washington, D.C. & Online") is a
    hybrid place, not this."""
    if not isinstance(v, str) or not v.strip():
        return False
    if _is_marker(v):
        return True
    try:
        import location
        segs = [x for x in location._SPLIT.split(v) if x and x.strip()]
        return len(segs) > 1 and bool(location._is_marker(segs[0]))
    except Exception:  # noqa: BLE001
        return False


def _notice_value(v) -> bool:
    try:
        import location
        return bool(location.is_notice_value(v))
    except Exception:  # noqa: BLE001
        return False


def _real_venue(v) -> bool:
    """RD2 rule F: a venue value that names a physical place - not empty, not an online marker, not a notice / fragment, not a
    placeholder ("TBC", "N/A", "Various")."""
    if not isinstance(v, str) or len(re.findall(r"[A-Za-z]", v)) < 3 or _is_marker(v) or _notice_value(v):
        return False
    try:
        import location
        return not location._PLACEHOLDER.match(" ".join(v.split()))
    except Exception:  # noqa: BLE001
        return True


def _make_hybrid(w: "_Work", detail: str) -> None:
    """RD2 rule F: the merged format becomes 'hybrid' (a specific rule: a physical venue and 'online' cannot both be the whole
    truth). Recorded against event_format under LOCATION_FORMAT_FROM_TEXT (proposed 'online', written 'hybrid') - Level 2: the
    code of the contract SETTING a format, which quarantine._flag_codes excludes, so the remediator never reads this copy as
    "the contract removed the format" and overwrites the 'hybrid'."""
    proposed = w.cur("event_format")
    w.row["event_format"] = "hybrid"
    w.note("event_format", LOCATION_FORMAT_FROM_TEXT, w.old.get("event_format"), proposed,
           f"{LOCATION_ONLINE_WITH_VENUE}: {detail}")


def _keep_format(w: "_Work", code: str, detail: str) -> None:
    """RD2 rule F: the format is never blanked. A NEW value of this write is refused (dropped from the patch: the stored
    format stays, recorded under `code`); a value that IS the stored one stays, flagged."""
    if w.is_new("event_format"):
        w.reject("event_format", code, detail, mode="removed")
    elif w.old.get("event_format") not in (None, ""):
        w.flag("event_format", f"{code}: {detail}")


def _format_guard(w: "_Work") -> None:
    """RD2 rule F backstop (runs last): event_format is 'in_person' | 'online' | 'hybrid' | NULL, and no rule of this write
    moves a stored non-null format to NULL. A new value outside the set is refused; a NULL over a stored value is dropped (the
    stored format stays, flagged) - whichever path produced it."""
    if "event_format" not in w.row:
        return
    v, o = w.row["event_format"], w.old.get("event_format")
    if v in (None, ""):
        if o not in (None, ""):
            w.row.pop("event_format")
            w.flag("event_format", "the format is never blanked: stored value kept")
        return
    if v not in EVENT_FORMATS:
        w.reject("event_format", FORMAT_INVALID, f"{str(v)[:40]!r} is not in_person / online / hybrid", mode="removed")


def _evidence_rules(w: _Work) -> None:
    ctx = w.ctx
    start, end = w.cur("start_date"), w.cur("end_date")
    dates = [d for d in (start, end) if d]
    own = ctx.own_page()

    # FW5 (M-3): the stored title (the listing / existing row), never the name the extractor read off tonight's page
    title = w.old.get("conference_name") or w.merged().get("conference_name")
    identified = ctx.identifies_event(title)

    def judged(f) -> bool:
        return w.cur(f) not in (None, "") and (w.is_new(f) or ctx.page_read)

    def may_refuse(f) -> bool:
        # C1: a KEPT (unchanged) value is refused only on a page that identifies this event and is not degraded; on any
        # other page it stays (its evidence is still recorded when the page shows it)
        return w.is_new(f) or identified

    # abstracts: ISO, deadline <= start, a site-wide deadline only from the event's own page
    if w.cur("abstract_deadline") not in (None, ""):
        ad, sdt = _date(w.cur("abstract_deadline")), _date(start)
        if ad is None:
            w.reject("abstract_deadline", DATE_NOT_ISO, f"{w.cur('abstract_deadline')!r}", old_ok=lambda o: _date(o) is not None)
        elif sdt and ad > sdt:
            w.reject("abstract_deadline", ABSTRACT_AFTER_START, f"deadline {ad} after start {sdt}",
                     old_ok=lambda o: _date(o) is not None and _date(o) <= sdt)
        elif judged("abstract_deadline"):
            counts = ctx.source_facts.get("abstract_deadline_counts") or {}
            n = int(counts.get(ad.isoformat(), 0) or 0)
            if n >= SITEWIDE_DEADLINE_MIN:
                # OR-FW5: the event's own page OR a STRONG sub-page that names this event (ACPGBI #1888: the deadline is
                # printed on its linked call-for-abstracts page) shows the date as this event's own
                mine = own + [e for e in ctx.corpus if e.identity == "strong" and e.kind != "structured"
                              and _evidence.identifies_event(e.text or "", title, ignore=ctx.society_tokens)]
                ev = _evidence.find("abstract_deadline", ad.isoformat(), mine)
                if ev is None and may_refuse("abstract_deadline"):
                    # OR-TA: a NEW site-wide date never takes a different stored deadline with it (the stored one stays
                    # unless it is itself site-wide and off this page)
                    w.reject("abstract_deadline", ABSTRACT_SITEWIDE,
                             f"{ad} is on {n} events of this source and not on this event's own page",
                             old_ok=lambda o: _date(o) is not None and (
                                 int(counts.get(_date(o).isoformat(), 0) or 0) < SITEWIDE_DEADLINE_MIN
                                 or _evidence.find("abstract_deadline", _date(o).isoformat(), mine) is not None))
                elif ev is not None:
                    w.evid["abstract_deadline"] = ev.as_field_evidence(_method(ctx, "abstract_deadline", ev), ctx.today.isoformat())
    # CPD range. OR-FW1 (owner rule: a cap cannot prove a value wrong): only CPD <= 0 / not a number is a specific rule (a
    # stored value goes, a new one is refused). Over the per-day cap (CPD_MAX_PER_DAY x the event's length - a course with
    # future sessions: its LONGEST single future session, not the schedule's span) the value must be printed next to its CPD
    # label on the event's own page (a line or this event's table row): evidenced -> accepted, new or stored; an unevidenced
    # STORED value is kept, flagged 'over N per day'; an unevidenced NEW value is refused (a stored one beside it stays).
    if w.cur("cpd_points") not in (None, ""):
        days, known = _cpd_days(w)
        cap = CPD_MAX_PER_DAY * days
        positive = lambda v: _safe(lambda x: float(x) > 0, v)                      # noqa: E731
        cpd = w.cur("cpd_points")
        if not positive(cpd):
            w.reject("cpd_points", CPD_OUT_OF_RANGE, f"{cpd!r} is not a positive number of points", old_ok=positive)
        elif not _safe(lambda x: float(x) <= cap, cpd) and _evidence.find("cpd_points", cpd, own, title=title) is None:
            why = (f"over {CPD_MAX_PER_DAY} per day: {cpd} points for {days if known else 'an unknown number of'} day(s), "
                   f"not next to its CPD label on the event's own page")
            if w.is_new("cpd_points"):
                w.reject("cpd_points", CPD_OUT_OF_RANGE, why, old_ok=positive)
            else:
                w.flag("cpd_points", why)
    # evidence: venue first (a city may lean on its evidenced venue), then city, abstract deadline, CPD
    is_course = str(w.cur("event_type") or "") == "course"
    for f in EVIDENCE_FIELDS:
        if f in w.evid or not judged(f):
            continue
        opts: Dict[str, Any] = {}
        texts = ctx.corpus
        if f in ("venue_name", "city", "venue_address"):
            opts["event_dates"] = dates
            if f == "city" and "venue_name" in w.evid and w.cur("venue_name"):
                opts["near"] = [w.cur("venue_name")]
            if f == "venue_address" and w.cur("venue_name"):
                opts["near"] = [w.cur("venue_name")]      # VP2: an address block under its venue line
        if f == "cpd_points":
            texts = own                                   # brief F3: CPD points only from the event's own page
            opts["title"] = title                         # OR-TB: a CPD table row must name THIS event (stored title)
        ev = _evidence.find(f, w.cur(f), texts, **opts)
        if ev is not None:
            w.evid[f] = ev.as_field_evidence(_method(ctx, f, ev), ctx.today.isoformat())
            continue
        # OR-TA (owner Q1): a course's own future sessions evidence its parent venue / city
        sess = session_evidence(f, w.cur(f), ctx.sessions, ctx.today) if is_course else None
        if sess is not None:
            w.evid[f] = {**sess, "url": str(w.merged().get("source_url") or ""), "identity": "own_page",
                         "method": "sessions", "at": ctx.today.isoformat()}
            continue
        stored = w.old.get(f)
        # a specific rule, not missing evidence: the page prints the stored place only in its footer / registered-office
        # lines and states another place under a place label (_footer_only_place)
        footer = (f in ("venue_name", "city") and stored not in (None, "") and identified
                  and _footer_only_place(stored, ctx, stored_city=w.old.get("city"),
                                         venue_text=w.cur("venue_name") if f == "city" else None, field=f))
        if footer:
            w.reject(f, LOCATION_FOOTER_ADDRESS, f"{stored!r} is printed only in the page footer / a registered-office line",
                     mode="null")
            continue
        if not w.is_new(f):
            # OR-TA (owner rule 2026-12-10): a stored value is never removed because this read could not confirm it
            w.flag(f, (f"{NO_EVIDENCE}: {stored!r} not found next to its label on an own_page / strong text"
                       + ("" if f != "cpd_points" else " (CPD: own page only)")) if identified
                   else f"{NO_EVIDENCE}: the page read does not identify the event (degraded / another page)")
            continue
        # a NEW value without evidence is refused; a stored value beside it stays, flagged (_Work.reject)
        w.reject(f, NO_EVIDENCE, f"{w.cur(f)!r} not found next to its label on an own_page / strong text")
    # a refused abstract deadline cannot keep the call 'open' on its strength. FW5 (LOW b): nor on the strength of an
    # abstract_deadline_note alone - the note needs its own evidence: an open call written on the event's own page / a STRONG
    # page. Without it abstract_open goes False and a NEW / changed note of this write is refused (the stored note stays).
    ab = w.rejected("abstract_deadline")
    if ab and w.cur("abstract_deadline") in (None, "") and w.cur("abstract_open"):
        if (not w.cur("abstract_deadline_note") or ab[0].reason_code == ABSTRACT_AFTER_START
                or not _open_call_on_page(ctx)):
            w.row["abstract_open"] = False
            w.note("abstract_open", ab[0].reason_code, w.old.get("abstract_open"), True, "abstract deadline refused")
            if w.cur("abstract_deadline_note") and w.is_new("abstract_deadline_note"):
                w.reject("abstract_deadline_note", ab[0].reason_code, "abstract deadline refused; no open call on the page",
                         mode="removed")


_OPEN_CALL_RX = re.compile(
    r"\bcall\s+for\s+(?:abstracts|papers|posters|submissions|proposals)\b|\babstract\s+submissions?\s+(?:is\s+|are\s+)?"
    r"(?:now\s+)?open\b|\bsubmit\s+(?:your|an)\s+abstracts?\b|\babstracts?\s+(?:are\s+|is\s+)?(?:now\s+)?"
    r"(?:open|invited|welcome|being\s+accepted)\b|\bsubmission\s+(?:portal|site)\s+(?:is\s+)?(?:now\s+)?open\b", re.I)
_CALL_CLOSED_RX = re.compile(r"\b(?:closed|has\s+closed|now\s+closed|ended|no\s+longer)\b", re.I)
_CALL_NOT_YET_RX = re.compile(r"\bwill\s+open\s+(?:in|on)\b", re.I)


def _open_call_on_page(ctx: "ContractContext") -> bool:
    """FW5 (LOW b): an own_page / STRONG text says the call for abstracts is open: a line of the MAIN content (when known) of
    at least four words naming a call / submission that does not say it is closed and is not a question (an FAQ "How can I
    submit an abstract?"). A menu item or button ("Call for Papers", "Submit Abstract") is not such a statement. A deadline refused as after the event start never leaves the call
    open (the call text belongs to that deadline)."""
    for e in ctx.corpus:
        if e.identity not in _evidence.IDENTITIES_OK:
            continue
        text = e.main if getattr(e, "main", None) is not None else (e.text or "")
        for ln in text.split("\n"):
            if (len(ln.split()) >= 4 and not ln.rstrip().endswith("?") and _OPEN_CALL_RX.search(ln)
                    and not _CALL_CLOSED_RX.search(ln)):
                return True
    return False


# OR-FW3 (live: ESMO #890 / #1138 abstract_open True -> False with no abstract information on the page). validator.py turns a
# missing boolean into False, so a read that says nothing would flip a stored True. A stored True becomes False only on
# positive evidence (_true_to_false_reason); otherwise it stays, flagged stored_value_kept_unconfirmed.
STORED_TRUE_FIELDS = ("abstract_open", "is_sold_out", "cpd_accredited", "is_on_demand", "is_flagship")
_SOLD_OUT_RX = re.compile(r"\bsold[\s-]*out\b|\bfully[\s-]+booked\b|\bwait(?:ing)?[\s-]*list\b|\bno\s+(?:places|spaces|tickets)\s+"
                          r"(?:left|remaining|available)\b", re.I)
_CPD_WORD_RX = re.compile(r"\b(?:cpd|cme|credits?|ects|ebac|accredit\w*|ama\s+pra)\b", re.I)
_CALL_WORD_RX = re.compile(r"\b(?:abstracts?|call\s+for|submissions?|posters?|papers)\b", re.I)


def _page_lines(ctx: "ContractContext", identities=("own_page", "strong")):
    for e in ctx.corpus:
        if e.identity not in identities:
            continue
        text = e.main if getattr(e, "main", None) is not None else (e.text or "")
        for ln in text.split("\n"):
            yield ln


def _closed_call_on_page(ctx: "ContractContext", title=None, event_years: Optional[Set[int]] = None) -> bool:
    """A line (main content when known) of >= 3 words that names the call and says it is closed ("Abstract submission is now
    closed", "The call for abstracts has closed"); a question (FAQ) does not count. OR-FW4: own_page lines count only when
    the own page identifies THIS event (ctx.identifies_event - a redirect to the society's generic abstracts page does not);
    STRONG lines are identity-gated already. A line naming an edition year that is not the event's ("The 2026 call has
    closed" on a 2027 event) is another edition's call."""
    identities = ("own_page", "strong") if ctx.identifies_event(title) else ("strong",)
    years = set(event_years or ())
    for ln in _page_lines(ctx, identities):
        if len(ln.split()) < 3 or ln.rstrip().endswith("?") or not _CALL_WORD_RX.search(ln) \
                or not _CALL_CLOSED_RX.search(ln):
            continue
        named = {int(y) for y in _YEAR_RX.findall(ln)}
        if named and years and not (named & years):
            continue
        return True
    # the page's own line that a source's reader handed over as evidence: "Poster title submissions will open in January 2027."
    return any(_CALL_WORD_RX.search(ln) and _CALL_NOT_YET_RX.search(ln) for e in ctx.corpus
               if e.kind == "structured" and e.identity in identities for ln in (e.text or "").split("\n"))


def _true_to_false_reason(w: _Work, f: str) -> Optional[str]:
    """Why the stored True of `f` may become False in this write, or None (then it stays)."""
    ctx = w.ctx
    if f == "abstract_open":
        title = w.old.get("conference_name") or w.merged().get("conference_name")
        years = {d.year for d in (_date(w.cur("start_date")), _date(w.cur("end_date"))) if d} | edition_years(title)
        if _closed_call_on_page(ctx, title, years):
            return "the page says the call is closed"
        if any(r.field == "abstract_deadline" and r.reason_code in (ABSTRACT_AFTER_START, ABSTRACT_SITEWIDE) for r in w.rej):
            return "the abstract deadline was refused by a specific rule"
        ad = _date(w.cur("abstract_deadline"))
        if ad is not None and ad < ctx.today:
            return f"the abstract deadline {ad} has passed"
        return None
    if f in ctx.authoritative:
        return "the source's extractor owns this field"
    identified = ctx.identifies_event(w.old.get("conference_name") or w.merged().get("conference_name"))
    if f == "is_sold_out" and identified and not any(_SOLD_OUT_RX.search(ln) for ln in _page_lines(ctx)):
        return "the event's page no longer says sold out"
    if f == "cpd_accredited" and identified and not any(_CPD_WORD_RX.search(ln) for ln in _page_lines(ctx, ("own_page",))):
        return "the event's page names no CPD / credits"
    return None


def _stored_true_rules(w: _Work) -> None:
    for f in STORED_TRUE_FIELDS:
        if w.old.get(f) is not True or f not in w.row or w.row[f] is not False:
            continue
        if _true_to_false_reason(w, f) is not None:
            continue
        w.row.pop(f)                                 # the stored True stays
        w.rej = [r for r in w.rej if r.field != f]   # nothing about it changes: no copy
        w.flag(f, f"{f}: this read gave False without evidence (a 'no information' default); stored True kept", False)


def _verdict(w: _Work, reject_row: bool, reason: Optional[str]) -> ConferenceVerdict:
    merged = w.merged()
    cls = _classify(merged)
    if merged.get("conference_name") is not None:
        w.row["is_non_clinical"] = cls["is_non_clinical"]
        et = merged.get("event_type")
        if cls["is_degree"] and et != "degree":
            w.row["event_type"] = "degree"
            w.note("event_type", CLASSIFICATION_RECOMPUTED, et, "degree", "degree title rule")
        elif not cls["is_degree"] and et == "degree":
            w.row["event_type"] = "course"
            w.note("event_type", CLASSIFICATION_RECOMPUTED, et, "course", "title is not a degree programme")
    # OR-TA: a flag stands only while the stored value is what stays (a later specific rule may have nulled it, evidence found)
    flags = [r for f, r in w.flags.items()
             if (f not in w.row or w.row[f] == w.old.get(f)) and f not in w.evid and w.old.get(f) not in (None, "")]
    return ConferenceVerdict(row=w.row, rejections=w.rej, reject_row=reject_row, reject_reason=reason,
                             evidence=w.evid, classification=cls, flags=flags)


def _classify(merged: dict) -> Dict[str, bool]:
    title = merged.get("conference_name")
    try:
        nc = bool(_rule_module("non_clinical_rule").is_non_clinical(title, merged.get("specialty"), merged.get("event_type")))
    except Exception:  # noqa: BLE001
        nc = bool(merged.get("is_non_clinical"))
    try:
        deg = bool(_rule_module("degree_rule").is_degree_title(title))
    except Exception:  # noqa: BLE001
        deg = merged.get("event_type") == "degree"
    return {"is_non_clinical": nc, "is_degree": deg}


# ---------------------------------------------------------------- check_tiers

_PRICING_ALLOWED = {"", "allowed", "default"}

# FW8 (Level 2): a ROW-SCOPED source pricing policy. The source's FIELD_POLICY stays one value for every writer (scraper,
# remediator, refresh, tools - all read it from the extractor class); the contract judges its scope per row from the row
# as stored and per tier from the tier's own evidence text, so no per-row column is needed:
#   centre_set_no_candidate_fee (Resus 29): candidate fees of centre-run courses are set by the course centres, so a row
#     whose schedule is the centres' (CENTRE_SCHEDULES) never carries a tier. Any other row (RCUK's own products with no
#     centre schedule: Anaphylaxis Essentials, BLSi) may keep a tier only when the text it is evidenced by - the snippet
#     around the amount, stored as evidence_text - shows RCUK's direct-sale wording (_DIRECT_SALE_RX, the same wording
#     extractors/resus.py `_direct_price` reads) and is not a charge to centres (centre_charge.py, still refused everywhere).
#     Anything else (no evidence, a centre's own fee, a stored tier without that evidence text) -> FEE_POLICY, as before.
CENTRE_SCHEDULES = frozenset({"local_centres", "sessions", "none_published"})
ROW_SCOPED_PRICING = frozenset({"centre_set_no_candidate_fee"})
_DIRECT_SALE_RX = re.compile(
    r"\b(?:purchase|buy)\b[^.\n]{0,120}\blearning\s+portal\b|\blearning\s+portal\b[^\n]{0,160}?\bcosts?\s*£\s?\d|"
    r"\bcourse\s+costs\s*£\s?\d|\bcost\s+of\s+the\s+e-?learning\s+course\s+is\s*£\s?\d", re.I)


def _pricing_policy(ctx: "ContractContext", conf: Dict[str, Any]) -> Tuple[Optional[str], bool]:
    """(policy, row_wide): policy None = no pricing policy; row_wide True = every tier of this row is refused; False = a
    ROW_SCOPED_PRICING policy that each tier must pass on its own evidence text (`_direct_sale_text`)."""
    pol = str(ctx.field_policy.get("pricing") or "").lower()
    if pol in _PRICING_ALLOWED:
        return None, False
    if pol in ROW_SCOPED_PRICING and str(conf.get("schedule_type") or "") not in CENTRE_SCHEDULES:
        return pol, False
    return pol, True


def _direct_sale_text(text) -> bool:
    """FW8: the society's own direct-sale wording, not a charge to centres (see ROW_SCOPED_PRICING)."""
    return (isinstance(text, str) and _DIRECT_SALE_RX.search(re.sub(r"\s+", " ", text)) is not None
            and not fee_rules.is_centre_charge_text(text))


def check_tiers(tiers: Iterable[Dict[str, Any]], conf: Optional[Dict[str, Any]], ctx: ContractContext) -> TierVerdict:
    """See the module docstring. Per tier: FIELD_POLICY pricing -> currency -> amount sanity -> provenance ->
    label (deny-list, other year, ticket category) -> evidence next to its label in the registration / fee
    section of an own_page / strong text. Then the set-level grid alignment rule on what is left."""
    if not isinstance(ctx, ContractContext):
        raise TypeError("data_contract.check_tiers needs a ContractContext (fail closed)")
    conf = dict(conf or {})
    tiers = [dict(t) for t in (tiers or [])]
    out = TierVerdict()
    pol, row_wide = _pricing_policy(ctx, conf)
    if pol and row_wide:
        out.rejected = [(t, FEE_POLICY, f"FIELD_POLICY pricing={ctx.field_policy.get('pricing')}") for t in tiers]
        return out
    years = fee_rules.event_years_of(conf)
    social = fee_rules._is_social(conf)
    start = _date(conf.get("start_date"))
    for t in tiers:
        label = re.sub(r"\s+", " ", str(t.get("tier_label") or "")).strip()
        cur = money.normalize_currency(t.get("currency"))
        if cur is None:
            out.rejected.append((t, FEE_NO_CURRENCY, f"currency {t.get('currency')!r}"))
            continue
        try:
            price = float(t.get("price_gbp"))
        except (TypeError, ValueError):
            out.rejected.append((t, FEE_AMOUNT_IMPLAUSIBLE, f"price {t.get('price_gbp')!r}"))
            continue
        if not (price == 0 or (price >= 1 and money.plausible(price, cur))):
            out.rejected.append((t, FEE_AMOUNT_IMPLAUSIBLE, f"{price} {cur}"))
            continue
        ident = t.get("evidence_identity")
        if ident not in (None, "", "own_page", "strong"):
            out.rejected.append((t, FEE_NO_PROVENANCE, f"evidence_identity {ident!r}"))
            continue
        ok, code, detail = fee_rules.label_verdict(label, social_event=social, event_years=years, in_fee_table=False,
                                                   event_start=start, amount=price)
        if not ok and code == fee_rules.FEE_LABEL_SENTENCE:
            # VP1 (owner 2026-12-11): "never delete a genuine price because its label was bad" - the amount keeps a short
            # ticket label read from its own fee line; an amount with no fee phrase beside it stays refused
            short = _sentence_relabel(t, price, cur, ctx)
            if short:
                label = short
                ok, code, detail = fee_rules.label_verdict(label, social_event=social, event_years=years,
                                                           in_fee_table=False, event_start=start, amount=price)
        if not ok and code != fee_rules.FEE_LABEL_NOT_TICKET:
            out.rejected.append((t, code, detail))
            continue
        in_table = bool(t.get(fee_rules.GRID_ID))
        ev, why = _ticket_evidence(t, label, price, cur, ctx, years, social)
        if pol and (ev is None or not _direct_sale_text(ev.snippet)):
            # FW8: a row-scoped policy (Resus) keeps a tier only on the society's own direct-sale evidence
            out.rejected.append((t, FEE_POLICY, f"FIELD_POLICY pricing={ctx.field_policy.get('pricing')}: no direct-sale "
                                                f"wording next to the price"))
            continue
        if ev is None:
            out.rejected.append((t, why[0], why[1]))
            continue
        if not ok:
            sec = "fee" if ev.kind == "structured" else fee_rules.section_of(ev.source_text, ev.pos, ev.headings)[0]
            ok2, code2, detail2 = fee_rules.label_verdict(label, social_event=social, event_years=years,
                                                          in_fee_table=(sec == "fee" or in_table), event_start=start,
                                                          amount=price)
            if not ok2:
                out.rejected.append((t, code2, detail2))
                continue
        k = dict(t)
        k["currency"] = cur
        k["tier_label"] = label
        k["evidence_text"] = ev.snippet
        # FW8 (V5 HIGH-1): the page the evidence was FOUND on, always - never a pre-stamped booking URL, so a later run
        # judges the tier against the page it really came from (database._evidence_page_read)
        k["evidence_url"] = ev.url
        k["evidence_identity"] = ev.identity
        eb = k.get("early_bird_deadline")
        if eb not in (None, ""):
            d = _date(eb)
            if d is None or (start and d > start):
                k["early_bird_deadline"] = None
                out.field_rejections.append((label, "early_bird_deadline", EARLY_BIRD_AFTER_START if d else DATE_NOT_ISO,
                                             f"{eb} vs start {start}"))
            elif _evidence.find("early_bird_deadline", d.isoformat(), ctx.corpus) is None:
                k["early_bird_deadline"] = None
                out.field_rejections.append((label, "early_bird_deadline", EARLY_BIRD_NO_EVIDENCE, f"{eb} not on the page"))
        out.kept.append(k)
    bad = fee_rules.check_grid(out.kept)
    if bad:
        ids = {id(x[0]) for x in bad}
        out.rejected.extend(bad)
        out.kept = [k for k in out.kept if id(k) not in ids]
    free = generic_free_beside_paid(out.kept)
    if free:
        ids = {id(k) for k in free}
        out.rejected.extend((k, FEE_FREE_BESIDE_PAID, f"generic free tier {k.get('tier_label')!r} beside a paid tier")
                            for k in free)
        out.kept = [k for k in out.kept if id(k) not in ids]
    return out


def _is_zero(t: Dict[str, Any]) -> Optional[bool]:
    try:
        return float(t.get("price_gbp")) == 0
    except (TypeError, ValueError):
        return None


def generic_free_beside_paid(tiers: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """OR-FW8 (N1): the GENERIC Free / £0 tiers of a tier set that also holds a paid tier (see FEE_FREE_BESIDE_PAID). Shared
    by check_tiers and database's stored-tier carry. A set of free tiers only, or a distinctive zero label, is untouched."""
    tiers = list(tiers or [])
    if not any(_is_zero(t) is False for t in tiers):
        return []
    return [t for t in tiers if _is_zero(t) and _evidence.is_generic_free_label(t.get("tier_label"))]


EVIDENCE_MISS_CODES = frozenset({FEE_NO_EVIDENCE, fee_rules.FEE_NOT_TICKET_SECTION})


def tier_static_reason(t: Dict[str, Any], conf: Optional[Dict[str, Any]], ctx: ContractContext) -> Optional[Tuple[str, str]]:
    """See the module docstring (C2b). (reason_code, detail) when a stored tier fails a rule that needs no page."""
    conf = dict(conf or {})
    pol, row_wide = _pricing_policy(ctx, conf)
    if pol and (row_wide or not _direct_sale_text(t.get("evidence_text"))):
        return FEE_POLICY, f"FIELD_POLICY pricing={ctx.field_policy.get('pricing')}"
    if money.normalize_currency(t.get("currency")) is None:
        return FEE_NO_CURRENCY, f"currency {t.get('currency')!r}"
    try:
        price = float(t.get("price_gbp"))
    except (TypeError, ValueError):
        return FEE_AMOUNT_IMPLAUSIBLE, f"price {t.get('price_gbp')!r}"
    if not (price == 0 or (price >= 1 and money.plausible(price, money.normalize_currency(t.get("currency"))))):
        return FEE_AMOUNT_IMPLAUSIBLE, f"{price} {t.get('currency')}"
    label = re.sub(r"\s+", " ", str(t.get("tier_label") or "")).strip()
    for k in ("tier_label", "notes", "evidence_text"):
        v = t.get(k)
        if isinstance(v, str) and fee_rules.is_centre_charge_text(v):
            return fee_rules.FEE_CENTRE_CHARGE, "charge to training centres"
    if fee_rules.narrative_amount_only(t.get("evidence_text"), price):
        # RD2 rule C: the stored evidence shows the amount only as a narrative magnitude ("£14.7bn" stored as £14.70)
        return fee_rules.FEE_NARRATIVE_AMOUNT, f"{price} is read from a narrative figure ('...bn / million'), not a fee line"
    ok, code, detail = fee_rules.label_verdict(label, social_event=fee_rules._is_social(conf),
                                               event_years=fee_rules.event_years_of(conf), in_fee_table=True,
                                               event_start=fee_rules.event_start_of(conf), amount=price)
    if not ok:
        if code == fee_rules.FEE_LABEL_NOT_TICKET and fee_rules.is_price_scope_note(label):
            # OR-FW9 (Level 2): a STORED tier labelled only with a VAT / "all fees" scope sentence is not shown wrong by
            # that label - kept (flagged by the nightly accuracy checks; a complete read replaces it). check_tiers still
            # refuses such a label on a NEW tier.
            return None
        if code == fee_rules.FEE_LABEL_SENTENCE and fee_rules.sentence_ticket_label(
                t.get("evidence_text") or "", price, money.normalize_currency(t.get("currency"))):
            # VP1: a sentence label does not show the AMOUNT wrong when its stored evidence is a real fee line - the tier
            # is kept (relabelling is not a removal); the next complete read stores it under the short label check_tiers
            # derives (_sentence_relabel)
            return None
        return code, detail
    return None


def _sentence_relabel(t: Dict[str, Any], price: float, cur: Optional[str], ctx: ContractContext) -> Optional[str]:
    """VP1: the short ticket label (fee_rules.sentence_ticket_label) of `price` from a fee line where it is written on an
    own_page / strong text of this read, else from the tier's own evidence_text; None = no fee line shows it. The tier
    then goes through the normal evidence check under that label."""
    try:
        cands = _evidence.find_all("fee", price, ctx.corpus, label_hint=None, currency=cur)
    except Exception:  # noqa: BLE001
        cands = []
    for ev in cands:
        if ev.kind == "structured":
            continue
        text, pos = ev.source_text, ev.pos
        ls = text.rfind("\n", 0, pos) + 1
        le = text.find("\n", pos)
        short = fee_rules.sentence_ticket_label(text[ls: len(text) if le < 0 else le], price, cur)
        if short:
            return short
    ev_text = t.get("evidence_text")
    return fee_rules.sentence_ticket_label(ev_text, price, cur) if isinstance(ev_text, str) else None


def _ticket_evidence(t, label, price, cur, ctx: ContractContext, years, social, accept: Optional[Callable[[Any], bool]] = None):
    """(Evidence, None) for the first labelled occurrence of the amount that sits in a fee section and is not
    a denied side charge; else (None, (reason_code, detail)). OR-FW5: `accept` (database's stored-price net) may refuse an
    occurrence that passed (a junk page line); the next one is tried."""
    # FW8: the tier's own page (an extractor-declared fee sub-page) is searched first; the evidence found decides the
    # recorded page either way
    declared = t.get("evidence_url")
    corpus = sorted(ctx.corpus, key=lambda e: 0 if declared and _same_url(e.url, declared) else 1) if declared else ctx.corpus
    cands = _evidence.find_all("fee", price, corpus, label_hint=label, currency=cur)
    if not cands:
        return None, (FEE_NO_EVIDENCE, f"{price} {cur} not next to '{label[:40]}' on an own_page / strong text")
    why = None
    for ev in cands:
        if ev.kind == "structured":
            return ev, None
        text, pos = ev.source_text, ev.pos
        ls = text.rfind("\n", 0, pos) + 1
        le = text.find("\n", pos)
        line = text[ls: len(text) if le < 0 else le]
        before = text[ls:pos]
        n_amounts = len([m for m in money.find_amounts(line, context=line) if m.currency])
        d = fee_rules.deny_reason(before, social_event=social, amount=price) if n_amounts <= 1 else None
        if d:
            why = why or (d[0], f"'{d[1]}' next to the amount")
            continue
        sec, heading = fee_rules.section_of(text, pos, ev.headings)
        if sec == "other":
            why = why or (fee_rules.FEE_NOT_TICKET_SECTION, f"under heading '{heading}'")
            continue
        if sec is None and not (fee_rules.FEE_NOUN_RX.search(line) or fee_rules.FEE_NOUN_RX.search(label)
                                or fee_rules.CATEGORY_RX.search(label)):
            why = why or (fee_rules.FEE_NOT_TICKET_SECTION, "no registration / fee heading or fee word")
            continue
        y = fee_rules._other_year(heading or "", years)
        if y:
            why = why or (fee_rules.FEE_OTHER_EDITION, f"section '{heading}' names {y}")
            continue
        if accept is not None and not accept(ev):
            why = why or (FEE_NO_EVIDENCE, "occurrence refused by the caller")
            continue
        return ev, None
    return None, why or (FEE_NO_EVIDENCE, "no usable occurrence")


# ---------------------------------------------------------------- check_sessions

def check_sessions(sessions: Iterable[Dict[str, Any]], conf: Optional[Dict[str, Any]], ctx: ContractContext) -> SessionVerdict:
    """Per session: ISO dates, start <= end, -1..+4 years window, not finished, booking_url http(s) / not a
    document (a bad URL is set to None, the session kept); none at all for a local_centres / none_published
    course (COURSE_CARRY_IN); inside the parent's dates when those are the event's own (schedule_type NULL
    and not a course)."""
    if not isinstance(ctx, ContractContext):
        raise TypeError("data_contract.check_sessions needs a ContractContext (fail closed)")
    conf = dict(conf or {})
    out = SessionVerdict()
    sched = str(conf.get("schedule_type") or "")
    win_start, win_end = _date(conf.get("start_date")), _date(conf.get("end_date"))
    parent_window = (not sched and str(conf.get("event_type") or "") != "course" and win_start and win_end)
    for s in sessions or []:
        s = dict(s)
        sd = _date(s.get("start_date"))
        ed_raw = s.get("end_date")
        ed = _date(ed_raw) if ed_raw not in (None, "") else None
        if sd is None or (ed_raw not in (None, "") and ed is None):
            out.rejected.append((s, SESSION_DATE_NOT_ISO, f"{s.get('start_date')!r} / {ed_raw!r}"))
            continue
        if ed and ed < sd:
            out.rejected.append((s, SESSION_START_AFTER_END, f"{sd} > {ed}"))
            continue
        if not _in_window(sd, ctx.today):
            out.rejected.append((s, SESSION_OUT_OF_WINDOW, str(sd)))
            continue
        if (ed or sd) < ctx.today:
            out.rejected.append((s, SESSION_FINISHED, str(ed or sd)))
            continue
        if sched in ("local_centres", "none_published"):
            out.rejected.append((s, COURSE_CARRY_IN, f"{sched} course publishes no sessions"))
            continue
        if parent_window and not (win_start <= sd <= win_end):
            out.rejected.append((s, SESSION_OUTSIDE_COURSE_WINDOW, f"{sd} outside {win_start}..{win_end}"))
            continue
        if s.get("booking_url"):
            code = url_problem(s["booking_url"], conf)
            if code in (URL_NOT_HTTP, URL_DOCUMENT):
                s["booking_url"] = None
        out.kept.append(s)
    return out
