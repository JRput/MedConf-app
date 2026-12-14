"""Ticket-prices-only fee rules (Brief F3 "Fees - ticket prices only", owner 2026-12-05).

A price is stored only when it is an EVENT TICKET / REGISTRATION price:
  1. its label names a ticket category (delegate, consultant / standard / full rate, trainee / resident /
     registrar / concession, student, nurse / AHP, member / non-member, full / day / virtual registration,
     early / late / standard rate, ... - CATEGORY_RX) or is a row of the event's own registration table
     (a label carrying a fee noun - fee / rate / price / ticket / pass / registration - inside a fee
     section, or a pricing-table grid row), AND
  2. it is not on the deny-list (the second net, DENY_RULES): hotels / accommodation / "minute walk from
     the venue", dinners / gala / social tickets (unless the event itself is social), refund /
     administration / cancellation charges, deposits, sponsor / exhibitor / badge packages, membership /
     subscriptions, exam fees, charges to course centres (centre_charge.py), travel grants / bursaries /
     awards, per-day add-ons that are extras, side charges (parking, manuals, ...), other years' prices, AND
  3. its amount sits in the registration / fees section of an own_page / STRONG text (section_of).

Pure: standard library + money.py + centre_charge.py. No network, no database.

API (stable; data_contract.check_tiers and wave-2 callers):

    deny_reason(text, *, social_event=False) -> (code, matched_text) | None
    label_verdict(label, *, social_event=False, event_years=None) -> (ok, code|None, detail)
        The label rules (1) + (2) + other-year. ok=True means "a ticket category, nothing denied".
    section_of(text, pos, headings=()) -> ('fee' | 'other' | None, heading_line | None)
        The nearest REAL heading above `pos` (<= 40 lines up) that is a fee heading or a non-fee
        heading ("Hotels", "Sponsorship", "Registration Cancellation Policy", "Other registration fees").
        Fix wave 3 (H1): a line is a real heading only when it is one of `headings` (the page's main-content
        h1-h6, evidence.main_headings) or - headings unknown - a heading-shaped line that is NOT part of a menu run
        (MENU_RUN_MIN consecutive short heading-shaped lines: "Membership / Awards / Press / Travel grants" is site
        navigation, not a section). A fee word on the amount's OWN line ("Cost: £200 per course", "Fee:",
        "Price:", "Registration:") wins over any heading: the line itself says what the amount is.
        None = no heading found; callers then need a fee word on the amount's own line.
    ticket_tiers_from_text(lines_text, *, conf=None, event_years=None, social_event=None,
                           include_evidence=True) -> List[dict]
        THE REPLACEMENT for extractors/discovery.py `_money_sweep(lines_text)`: same input (the page
        as text lines) and the same tier dict shape ({tier_label, price_gbp, currency, is_early_bird,
        early_bird_deadline}), but only ticket prices per the rule above. Extra keys:
        `evidence_text` (<= 200 chars, the line the amount was read from; omitted when
        include_evidence=False) and the grid metadata below on rows of a multi-price grid. Keys that
        start with "_" are contract metadata: writers must not send them to the database
        (database.insert_pricing_tiers already builds an explicit column dict).
    scan_ticket_amounts(lines_text, ...) -> (kept, rejected)  same scan, also returning
        [(tier_like_dict, reason_code, detail)] for every amount that was refused (for reports).
    check_grid(tiers) -> [(tier, reason_code, detail)]  the grid label-alignment rule (set level). Session-aware
        (fix wave 3, H2): tiers of DIFFERENT course sessions (`session_id`, else `_session_idx`) never conflict - an
        RCSEng course charges "Course fee" £799 in Harrogate and £760 in Eastbourne.

Sponsor / industry rates (owner, BTOG worked example in Brief F3: "3 genuine prices" on a page that also lists
"Non-sponsors industry rate" and sponsor packages): a label naming a sponsor / exhibitor / sponsorship is refused
(FEE_SPONSOR). FW8 (foreman, 2026-12-09): a NEGATED form ("Non-sponsors industry rate", "Industry (non-sponsor)", "not a
sponsor") names a delegate who is NOT a sponsor - a genuine industry ticket, kept ("Sponsor industry rate" stays refused).
A plain category word such as "Industry" in a delegate grid ("Member Industry") is a ticket category and is kept.
FW8 (LOW-1): a level package that BUNDLES passes or sponsor benefits ("Silver Package: 2 conference passes, logo on
website", "Gold level - 4 complimentary registrations") and a meeting / seminar SLOT ("Breakfast meeting slot") are sponsor
products, refused.

Grid metadata (the keys a grid parser - pricing_tables.py after its T9 fix, ESMO, this module - puts on
every tier read from one multi-price table; the contract checks alignment only when they are present,
plus the always-on "one label, two prices for the same timeframe" rule):
    GRID_ID        "_grid_id"        str, identifies one parsed table (e.g. "<url>#table-2")
    GRID_ROWS      "_grid_rows"      int, number of price-bearing category rows the parser saw in that table
    GRID_COLS      "_grid_cols"      int, number of price columns
    GRID_ROW       "_grid_row"       int, 0-based index of this tier's row among the price rows
    GRID_ROW_LABEL "_grid_row_label" str, the row header cell text of this tier's row
    GRID_COL_LABEL "_grid_col_label" str, the column header text of this tier's column
Alignment verdicts (whole grid rejected): GRID_LABEL_CONFLICT (one label -> two prices in the same
timeframe), GRID_ROW_COUNT_MISMATCH (distinct row labels != _grid_rows, or more tiers than
_grid_rows x _grid_cols), GRID_LABEL_NOT_OWN_ROW (a tier_label that does not carry its own
_grid_row_label - the ESMO IO 2026 row-883 shift).
"""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

import money
from centre_charge import is_centre_charge_text

__all__ = [
    "FEE_REASON_CODES", "CATEGORY_RX", "FEE_NOUN_RX", "DENY_RULES", "deny_reason", "label_verdict",
    "section_of", "ticket_tiers_from_text", "scan_ticket_amounts", "check_grid", "event_years_of", "event_start_of",
    "is_price_scope_note", "RATE_WINDOW_DAYS", "label_is_sentence", "segment_is_sentence", "label_is_fragment", "narrative_amount_only",
    "split_multi_price", "sentence_ticket_label", "not_ticket_charge",
    "GRID_ID", "GRID_ROWS", "GRID_COLS", "GRID_ROW", "GRID_ROW_LABEL", "GRID_COL_LABEL", "SWEEP_MIN_AMOUNT",
]

# ---------------------------------------------------------------- reason codes (rule: F3 fees)
FEE_LABEL_NOT_TICKET = "fee_label_not_ticket"        # label names no ticket category / no fee noun
FEE_HOTEL = "fee_hotel"                              # hotel / accommodation / "minute walk from the venue"
FEE_SOCIAL = "fee_social"                            # dinner / gala / social ticket (event not social)
FEE_REFUND_ADMIN = "fee_refund_admin"                # refund / administration / cancellation charges
FEE_DEPOSIT = "fee_deposit"                          # deposits
FEE_SPONSOR = "fee_sponsor"                          # sponsor / exhibitor / badge / agency packages
FEE_MEMBERSHIP = "fee_membership"                    # membership / subscription
FEE_EXAM = "fee_exam"                                # exam / assessment / application fees
FEE_CENTRE_CHARGE = "fee_centre_charge"              # charge to course centres (centre_charge.py)
FEE_TRAVEL_GRANT = "fee_travel_grant"                # grants / bursaries / scholarships / awards
FEE_PER_DAY_EXTRA = "fee_per_day_extra"              # per-day add-ons that are extras
FEE_SIDE_CHARGE = "fee_side_charge"                  # parking / manuals / postage / visa / insurance
FEE_OTHER_EDITION = "fee_other_edition"              # label / section names another year
FEE_NOT_TICKET_SECTION = "fee_not_ticket_section"    # amount sits under a non-fee heading / no fee context
FEE_GRID_COLUMNS_UNKNOWN = "fee_grid_columns_unknown"  # multi-price row whose column names cannot be read
GRID_LABEL_CONFLICT = "grid_label_conflict"
GRID_ROW_COUNT_MISMATCH = "grid_row_count_mismatch"
GRID_LABEL_NOT_OWN_ROW = "grid_label_not_own_row"
# RD2 (owner decisions 2026-12-11, rules B / C) - both are specific rules: the label / amount itself shows the tier is no ticket
FEE_LABEL_SENTENCE = "fee_label_sentence"            # a ` · ` segment of the label is a page sentence, not a ticket category
FEE_NARRATIVE_AMOUNT = "fee_narrative_amount"        # the amount was read from narrative text ("£14.7bn"), not a fee line

FEE_REASON_CODES = (
    FEE_LABEL_NOT_TICKET, FEE_HOTEL, FEE_SOCIAL, FEE_REFUND_ADMIN, FEE_DEPOSIT, FEE_SPONSOR, FEE_MEMBERSHIP,
    FEE_EXAM, FEE_CENTRE_CHARGE, FEE_TRAVEL_GRANT, FEE_PER_DAY_EXTRA, FEE_SIDE_CHARGE, FEE_OTHER_EDITION,
    FEE_NOT_TICKET_SECTION, FEE_GRID_COLUMNS_UNKNOWN, GRID_LABEL_CONFLICT, GRID_ROW_COUNT_MISMATCH,
    GRID_LABEL_NOT_OWN_ROW, FEE_LABEL_SENTENCE, FEE_NARRATIVE_AMOUNT,
)

GRID_ID, GRID_ROWS, GRID_COLS = "_grid_id", "_grid_rows", "_grid_cols"
GRID_ROW, GRID_ROW_LABEL, GRID_COL_LABEL = "_grid_row", "_grid_row_label", "_grid_col_label"

SWEEP_MIN_AMOUNT = 5.0          # same floor as discovery's sweep: "£1" footnotes / codes are no fee
SECTION_LOOKBACK_LINES = 40     # Level 2: how far above an amount its section heading may sit
LABEL_MAX = 200

# ---------------------------------------------------------------- allow-list
CATEGORY_RX = re.compile(
    r"\b(?:delegates?|attendees?|participants?|consultants?|standard|regular|full[- ]?(?:rate|fee|price|registration|delegate|"
    r"conference|congress|meeting|course|ticket|pass|programme|package|attendance)|trainees?|residents?|registrars?|"
    r"concession(?:s|ary|al)?|students?|undergraduates?|postgraduates?|nurses?|nursing|ahps?|allied\s+health|midwi(?:fe|ves)|"
    r"pharmacists?|physio(?:therapist)?s?|members?|non[- ]?members?|fellows?|associates?|doctors?|physicians?|surgeons?|"
    r"gps?|general\s+practitioners?|sas|specialists?|juniors?|foundation|fy[12]|core\s+trainees?|st\d|ct\d|retired|emeritus|"
    r"early[- ]?(?:bird|career|registration|rate|fee|booking)|late\s+(?:registration|rate|fee|booking)|on[- ]?site|"
    r"advance(?:d)?\s+(?:registration|rate|booking)|day\s+(?:rate|registration|ticket|pass|delegate|attendance)|"
    # FW9 (owner ruling 2026-12-09): a day registration written "per day" first ("Per day charge", BTOG 1628) is a ticket
    r"per[- ]day\s+(?:charges?|rates?|fees?|registrations?|delegates?|tickets?|pass(?:es)?|attendance)|"
    r"(?:one|two|three|half|full|single|\d)[- ]day|virtual|online|in[- ]person|hybrid|on[- ]demand|livestream|"
    r"non[- ]?profit|academic|academia|industry|commercial|patient\s+(?:advocates?|representatives?|groups?)|lmic|"
    r"developing\s+countr(?:y|ies)|healthcare\s+professionals?|hcps?|scientists?|researchers?|clinicians?|dentists?|"
    r"psychologists?|radiographers?|sonographers?|paramedics?|technicians?|practitioners?|pre[- ]cct|post[- ]cct|"
    r"(?:course|conference|congress|meeting|delegate|workshop|symposium|registration|attendance)\s+(?:fees?|rates?|prices?)|"
    r"study\s+day|individual|group\s+(?:rate|booking|registration))\b", re.I)
FEE_NOUN_RX = re.compile(r"\b(?:fees?|rates?|prices?|tickets?|pass(?:es)?|packages?|registration|costs?|tariffs?)\b", re.I)

# ---------------------------------------------------------------- deny-list (second net), in priority order
DENY_RULES: List[Tuple[str, "re.Pattern[str]"]] = [
    (FEE_HOTEL, re.compile(
        r"\b(?:hotels?|accommodation|b\s?&\s?b|bed\s+and\s+breakfast|per\s+night|nights?|room\s+rates?|"
        r"(?:single|double|twin)\s+(?:room|occupancy)|\d+\s*minutes?\s+walk|minute\s+walk|walk\s+from\s+the\s+(?:conference|venue)|"
        r"check[- ]in|check[- ]out|"
        # OA apply 2026-12-12 (live wrong prices: ARRS #2928 "exclusive block rate of" $299 = hotel room rate; AACR #1137
        # "resort fee" $20): hotel block / resort charges
        r"resort\s+fees?|(?:hotel|room)\s+blocks?|block\s+rates?|hotel\s+rates?)\b", re.I)),
    (FEE_REFUND_ADMIN, re.compile(
        r"\b(?:refunds?|refundable|cancell?ations?|cancel|administration\s+(?:charges?|fees?)|admin(?:istrative)?\s+(?:charges?|fees?)|"
        r"handling\s+(?:charges?|fees?)|transfer\s+fees?|substitutions?|name\s+changes?|change\s+fees?|no[- ]shows?|"
        r"non[- ]attendance|late\s+payment|penalt\w+|processing\s+fees?|booking\s+fees?)\b|"
        # Q1 (2026-12-14, ACEP 2563-2567 / CRF 2943-2944): "nonrefundable" written as one word, and a label that ENDS in a
        # deduction ("Full conference registration, less the" $75 cancellation fee): the amount after "less the" / "minus"
        # is the charge kept back from a refund, never the ticket price
        r"\bnonrefundable\b|\b(?:less|minus)(?:\s+(?:the|an?|any|our))?\s*[:\-–—]?\s*$", re.I)),
    # Q1: a card pre-authorisation hold ("A preauthorization hold of US $100", CRF) is a deposit, not a ticket
    (FEE_DEPOSIT, re.compile(r"\bdeposits?\b|\bpre[- ]?authori[sz]\w*|\bauthori[sz]ation\s+holds?\b|"
                             r"\b(?:card|credit[- ]card)\s+holds?\b|\bholds?\s+of\b", re.I)),
    # owner review 2026-12-11: "stand-alone" / "standalone" is a registration qualifier, not an exhibition stand (PCR #3415)
    (FEE_SPONSOR, re.compile(
        r"\b(?:sponsors?|sponsorship|sponsored|exhibit(?:s|or|ors|ion|ions|ing)?|booths?|stands?(?![\s-]*alone)|stand\s+space|advertis\w*|"
        r"satellite\s+symposi\w*|badges?|partner(?:ship)?\s+packages?|industry\s+symposi\w*|agenc(?:y|ies))\b|"
        # FW6 (H-3): sponsor / exhibitor levels ("Bronze Level Price", "Gold Package", "Platinum Sponsor") - a metal / gem
        # LEVEL word followed by a level / package / sponsor noun; "Gold member" / "Silver early-bird" stay tickets
        r"\b(?:bronze|silver|gold|platinum|diamond|titanium|emerald|ruby|sapphire|copper|pewter|crystal)\s+"
        r"(?:level|package|tier|sponsor\w*|partner\w*|supporter|exhibit\w*|status)s?\b"
        # FW7: the lookahead sees past a composite-label separator ("Silver Level \u00b7 Member" is a member ticket)
        r"(?!\s*(?:[\u00b7|:/,\-\u2013\u2014]\s*)?(?:members?|delegates?|attendees?|registrations?|rates?|tickets?|pass(?:es)?)\b)|"
        # symposium SLOTS sold to industry ("Lunch Symposium Price" $15,000; "Breakfast symposium"); an evening symposium
        # may be the event itself, a workshop slot may be a delegate's choice - neither is denied here
        r"\b(?:lunch(?:time|eon)?|breakfast)\s+symposi\w*|"
        r"\b(?:symposi(?:um|a)|speaking|presentation|product\s+theat(?:re|er)|industry\s+(?:session|workshop))\s+slots?\b|"
        # FW8 (LOW-1): a meeting / seminar / briefing SLOT sold to industry ("Breakfast meeting slot"); a breakfast meeting
        # TICKET stays a ticket (FW7)
        r"\b(?:meetings?|seminars?|briefings?|lectures?|talks?)\s+slots?\b|"
        r"\bproduct\s+theat(?:re|er)s?\b|"
        r"\b(?:bag\s+inserts?|delegate\s+bag\s+\w+|lanyards?|tote\s+bags?|charging\s+stations?|branding\s+(?:package|opportunit\w*))\b",
        re.I)),
    (FEE_MEMBERSHIP, re.compile(
        r"\b(?:membership(?:\s+(?:fees?|rates?|subscriptions?|dues|categories))?|subscriptions?|annual\s+dues|joining\s+fees?|"
        r"renew(?:al|als)?)\b", re.I)),
    (FEE_EXAM, re.compile(
        r"\b(?:exam(?:ination)?s?\s+(?:fees?|entry|charges?)|re-?sits?|entry\s+fees?|assessment\s+fees?|application\s+fees?)\b", re.I)),
    (FEE_TRAVEL_GRANT, re.compile(
        r"\b(?:grants?|bursar(?:y|ies)|scholarships?|stipends?|travel\s+awards?|awards?|prizes?|honorari(?:um|a)|salary)\b|"
        # FW5 (H-3): a travel-distance band ("Up to 100 km", "101 > 399 km", "over 400 miles") is a travel grant / allowance
        # row (ESMO preceptorship travel-support table), never a ticket
        r"\b\d+\s*(?:km|kms|kilomet(?:re|er)s?|miles?)\b", re.I)),
    # FW9 (owner ruling 2026-12-09): a per-day amount for a registration category is a day TICKET ("Per day charge for
    # concessionary and full rate" £220, "Non-sponsors industry rate £360 +VAT per day", "Day registration", "Member per
    # day"); only an optional EXTRA charged per day is refused here: an add-on / supplement, an additional / extra day or
    # night, an optional workshop / session / lunch, or a workshop / masterclass / lunch / catering item priced per day
    # (the item heads its label segment or follows "per day"). Dinners, parking, accommodation per day are refused by
    # FEE_SOCIAL / FEE_SIDE_CHARGE / FEE_HOTEL. A bare leading "Per day ..." label is no longer refused on its own.
    (FEE_PER_DAY_EXTRA, re.compile(
        r"\bper[- ]day\s+(?:supplements?|add[- ]?ons?|extras?)\b|\badd[- ]?ons?\b|"
        r"\bsupplements?\b|\badditional\s+(?:days?|nights?|workshops?|sessions?)\b|\bextra\s+(?:days?|nights?)\b|"
        r"\boptional\s+(?:workshops?|sessions?|extras?|lunch(?:es)?|catering|refreshments|masterclass(?:es)?)\b|"
        r"(?:^|[\u00b7|])\W*(?:workshops?|masterclass(?:es)?|lunch(?:es)?|catering|refreshments)\b[^\u00b7|\n]{0,40}?\bper[- ]day\b|"
        r"\bper[- ]day\s+(?:workshops?|masterclass(?:es)?|lunch(?:es)?|catering|refreshments)\b", re.I)),
    (FEE_SIDE_CHARGE, re.compile(
        r"\b(?:parking|car\s+park|postage|shipping|visas?|insurance|manuals?|textbooks?|certificate\s+fees?|shuttles?|"
        r"transport)\b|"
        # FW6 (H-3): publication / paper / article charges ("Paper Publication" $300, "Article processing charge")
        r"\b(?:paper|article|manuscript|abstract|poster|journal)\s+(?:publications?|processing|printing|submission\s+(?:fees?|charges?))\b|"
        r"\bpublication\s+(?:fees?|charges?|costs?|packages?)\b|\b(?:article|author)\s+processing\s+charges?\b|"
        # a certificate sold on its own ("Certificate (Mandatory)", "Printed certificate", "CME certificate"): never a
        # certificate COURSE / programme ("Certificate course fee", "Certificate in Medical Education")
        r"^\W*(?:(?:cme|cpd|attendance|participation|hard[- ]?copy|printed|paper|e-?|digital|additional)\s+)?certificates?\b"
        r"(?!\s*(?:course|programme|program|in\b|of\s+(?:higher|advanced|postgraduate)))|"
        r"\b(?:cme|cpd|attendance|participation|printed|hard[- ]?copy)\s+certificates?\b(?!\s*(?:course|programme|program|in\b))|"
        # CME / CPD credits sold as an add-on: the whole label ("30 CME/CPD Credits" $300) or a credit FEE ("CME Credit Fee ·
        # Member-in-Training", ARVO); a ticket that names its credits ("Package A (30 CME Credits)", "CPD points Delegate
        # fees") is still a ticket
        r"^\W*(?:\d+(?:\.\d+)?\s*)?(?:cme|cpd|cne|ce|moc)(?:\s*/\s*(?:cme|cpd|cne|ce|moc))*\s+(?:credits?|points?|hours?|units?|"
        r"accreditation|certificates?)(?:\s+(?:fees?|charges?|prices?|costs?|add[- ]?ons?|options?))?\W*$|"
        r"\b(?:cme|cpd|cne|moc)\s+(?:credits?|points?|hours?|accreditation)\s+(?:fees?|charges?|add[- ]?ons?|options?|supplements?)\b",
        re.I)),
    (FEE_SOCIAL, re.compile(
        r"\b(?:dinners?|gala|banquet|social\s+(?:events?|programme|tickets?|evening)|drinks\s+reception|reception\s+tickets?|"
        r"(?<!third )party|ball|lunch(?:eon)?\s+tickets?|accompanying\s+(?:persons?|guests?)|guest\s+tickets?|meals?|excursions?|tours?|"
        # OA apply 2026-12-12 (AACR #1137 "for adults and" $65): adult / child tickets are guest or excursion prices
        r"for\s+(?:adults?|children|kids)\b|"
        # FW6: a breakfast sold on its own ("Breakfast ( - Per Day)"); "Delegate (breakfast included)" is an inclusion
        # FW7: a breakfast SEMINAR / meeting / session is an event a ticket admits to ("Delegate - Breakfast Seminar",
        # "Breakfast meeting ticket"), not a meal
        r"breakfasts?(?!\s+(?:seminars?|meetings?|sessions?|lectures?|briefings?|talks?|clubs?|workshops?|masterclass\w*|"
        r"symposi\w*|forums?|courses?|webinars?|updates?)\b))\b",
        re.I)),
]
# FW7: a lunch / breakfast symposium or a metal-level package is a sponsor product UNLESS the label says it is a
# delegate's ticket ("Lunch symposium delegate", "Lunchtime symposium registration", "Gold package (full congress +
# workshop)") and carries no sponsor / slot wording ("Lunch symposium slot", "Lunch Symposium Price", "Gold Package \u00b7
# Exhibitor" stay refused). Checked on the label after inclusion notes are stripped, so "Platinum Package (includes stand
# + 2 delegate passes)" is still a sponsor package.
_MEAL_SYMPOSIUM_RX = re.compile(r"^(?:lunch(?:time|eon)?|breakfast)\s+symposi\w*$", re.I)
_LEVEL_PACKAGE_RX = re.compile(r"^(?:bronze|silver|gold|platinum|diamond|titanium|emerald|ruby|sapphire|copper|pewter|crystal)"
                               r"\s+(?:package|tier|level)s?$", re.I)
_TICKET_WORDING_RX = re.compile(r"\b(?:delegates?|attendees?|participants?|registrations?|tickets?|pass(?:es)?|admission|"
                                r"entry)\b", re.I)
_ACCESS_WORDING_RX = re.compile(r"\b(?:delegates?|attendees?|participants?|registrations?|tickets?|pass(?:es)?|admission|"
                                r"(?:full\s+)?(?:congress|conference|meeting|course)(?:\s+access)?|access)\b", re.I)
# FW8 (LOW-1): what a sponsor package bundles - a COUNT of passes / registrations ("2 conference passes", "4 complimentary
# registrations"), complimentary registrations, logo / website / branding benefits. A delegate's package names its access
# without a count ("Gold package (full congress + workshop)", kept).
_SPONSOR_BUNDLE_RX = re.compile(
    r"\b\d+\s*x?\s*(?:complimentary\s+|free\s+|full\s+)?(?:(?:conference|congress|meeting|course|delegate|exhibitor|staff)\s+)?"
    r"(?:pass(?:es)?|registrations?|delegates?|tickets?|places?|badges?|seats?)\b|"
    r"\bcomplimentary\s+(?:(?:conference|congress|meeting|delegate|full)\s+)?(?:pass(?:es)?|registrations?|tickets?|places?|delegates?)\b|"
    r"\blogos?\b|\b(?:on|website)\s+(?:the\s+)?(?:website|listing)\b|\bwebsite\s+listing\b|\backnowledg\w*|"
    r"\brecognition\b|\bsignage\b|\bbanners?\b",
    re.I)
# FW8 (foreman): "non-sponsor(s)", "non sponsor", "not a sponsor", "no sponsor" negate the sponsor word that follows
_NEGATED_RX = re.compile(r"(?:\bnon[\s-]?|\bnot\s+(?:an?\s+)?|\bno\s+)$", re.I)
_NEGATABLE_RX = re.compile(r"^(?:sponsors?|sponsorship|sponsored|exhibit(?:s|or|ors|ing)?)$", re.I)
_SPONSOR_SLOT_WORDING_RX = re.compile(r"\b(?:slots?|sponsor\w*|exhibit\w*|stands?(?![\s-]*alone)|booths?|industry|satellite|partner\w*|"
                                      r"supporters?|advertis\w*|compan(?:y|ies)|corporate|branding)\b",
                                      re.I)


def _sponsor_match_is_ticket(match: str, text: str) -> bool:
    """FW7: the FEE_SPONSOR match `match` (in the stripped label `text`) is a delegate's ticket, not a sponsor product."""
    m = " ".join(match.split())
    if _SPONSOR_SLOT_WORDING_RX.search(text) or _SPONSOR_BUNDLE_RX.search(text):
        return False
    if _MEAL_SYMPOSIUM_RX.match(m):
        return bool(_TICKET_WORDING_RX.search(text))
    if _LEVEL_PACKAGE_RX.match(m):
        return bool(_ACCESS_WORDING_RX.search(text))
    return False
# "Delegate (includes lunch and dinner)" / "incl. conference dinner" / "Delegate (meals included)" / "Full delegate rate
# with dinner": an inclusion note is not the item priced (fix wave 3, M4: 'included' and a trailing "with <meal>" too).
_MEAL_WORDS = r"(?:(?:the\s+)?(?:conference\s+|congress\s+|course\s+|gala\s+|networking\s+|welcome\s+)?(?:dinners?|lunch(?:es)?|meals?|" \
              r"refreshments|catering|breakfasts?|buffet))"
_INCLUDES_RX = re.compile(
    r"\((?:[^)]*?\b(?:incl\.?|includes?|included|including|inclusive|with)\b[^)]*)\)|"
    r"\b(?:incl\.?|includes?|including|inclusive\s+of)\b[^·;|\n]*|"
    r"(?<=\w)\s+(?:and|with|\+|&)\s+" + _MEAL_WORDS + r"(?:\s+(?:and|&|,)\s+" + _MEAL_WORDS + r")*(?:\s+included)?\b|"
    r"\b" + _MEAL_WORDS + r"\s+(?:is\s+|are\s+)?included\b|"
    # FW5 (LOW c): "Trainee - accommodation included" / "Delegate, hotel included": an inclusion, the ticket is priced
    r"\b(?:accommodation|hotel(?:\s+(?:stay|room|nights?))?|lodging|(?:\d+\s+)?nights?(?:'|\s+of)?\s+accommodation)\s+"
    r"(?:is\s+|are\s+)?included\b",
    re.I)
# "Early / Late / Standard booking fee" is the ticket price of that booking window (fix wave 3, M4), not an
# administration charge; a bare "booking fee" still is.
_WINDOW_BOOKING_RX = re.compile(
    r"\b(?:super[\s-]+)?(?:early|late|standard|regular|advance|normal|full|on[\s-]?site|final)[\s-]+(?:bird[\s-]+)?booking\s+(fees?)\b",
    re.I)
_YEAR_RX = re.compile(r"(?<![0-9])(20\d\d)(?![0-9])")
# FW6 (H-3): a basket line, not a ticket category ("Subtotal", "Total", "VAT", "Discount", "Amount due")
_BASKET_LINE_RX = re.compile(
    r"^\W*(?:sub[- ]?total|grand\s+total|total(?:\s+(?:amount|price|cost|due|payable|to\s+pay))?|tax(?:es)?|vat|"
    r"(?:sales\s+)?tax\s+amount|discount|coupon|voucher|amount\s+(?:due|payable|paid)|balance(?:\s+due)?)\W*$", re.I)
# "Prices in brackets include VAT)", "All fees are shown in EUR": a note about the prices, not a ticket category
_NOTE_RX = re.compile(r"^\W*(?:all\s+)?(?:prices?|fees?|rates?|costs?|amounts?)\b[^\u00b7|]*\b(?:include|includes|including|"
                      r"exclude|excludes|excluding|are|is|shown|quoted|subject|apply|applies)\b", re.I)

# OR-FW5: a note / remark line ("Note: Current Datathon participants are eligible for an additional €100 discount ...", ESICM
# #2765) or an extra discount offered to a group is a statement about the prices, never a ticket category
_NOTE_LINE_RX = re.compile(r"^\W*(?:please\s+)?(?:note|n\.\s?b\.?|nb|important|remark|disclaimer)\b\s*[:\-\u2013\u2014!]|"
                           r"\beligible\s+for\s+(?:an?\s+)?(?:additional|extra|further)\b|"
                           r"\b(?:additional|extra|further)\s+(?:discounts?|reductions?|savings?)\b", re.I)


def _strip_includes(text: str) -> str:
    return _INCLUDES_RX.sub(" ", text or "")


# OR-FW9 (owner rule: a stored ticket is removed only when a specific rule shows it is wrong): two REGISTRATION qualifiers
# that name a hotel without pricing one - a registration that EXCLUDES accommodation ("In-person: no accommodation · ESE
# member", ESE #3994) and the hotel-block discounted registration rate ("Registration · Member · Advance · Hotel-block
# discount", IDWeek #2228: the delegate who books in the congress hotel block pays less for REGISTRATION). Level 2: the
# phrase is read as a qualifier only when the rest of the text still names a ticket category / registration word; it is
# removed on its own (the negation covers its own phrase only: "No accommodation · Hotel room · Single" stays a hotel row).
# Residential packages ("Registration · BAUS Member - 3 night Accommodation"), "Registration with accommodation", hotel names
# ("REGISTRATION · CROWNE PLAZA HOTEL") and room rows stay refused (FEE_HOTEL).
_HOTEL_QUALIFIER_RX = re.compile(
    r"\b(?:no|without|excluding|excl\.?|exclusive\s+of|not\s+including)\s+(?:any\s+)?(?:accommodation|hotel|lodging)\b"
    r"(?!\s+(?:rooms?|rates?|nights?|stays?|packages?|bookings?|costs?|prices?)\b)|"
    r"\b(?:accommodation|hotel)\s+(?:is\s+|are\s+)?not\s+included\b|"
    r"\bhotel[\s-]+block\s+discount(?:ed)?(?:\s+(?:rates?|registration|prices?))?\b", re.I)
_REG_WORD_RX = re.compile(r"\b(?:registrations?|tickets?|pass(?:es)?|admission)\b", re.I)


def _strip_hotel_qualifiers(text: str) -> str:
    rest = _HOTEL_QUALIFIER_RX.sub(" ", text or "")
    if rest == (text or ""):
        return text or ""
    return rest if (CATEGORY_RX.search(rest) or _REG_WORD_RX.search(rest)) else (text or "")

# OR-TC (owner Q4, 2026-12-10): "Conference & Exhibition" / "Congress and Exhibition" is an event TITLE (the event has an
# exhibition alongside it), not an exhibitor section; it must not turn the ticket rows under that title into sponsor /
# exhibitor charges. The phrase is read as a title only when no exhibitor-product word follows it ("Conference &
# Exhibition stands", "... packages", "... space", "... booking" stay refused); sponsor / exhibitor / stand / booth words
# elsewhere in the label or heading still refuse as before ("Exhibitor packages", "Exhibition stand", "Sponsorship").
_EVENT_NOUN = r"(?:conferences?|congress(?:es)?|meetings?|symposi(?:um|a)|summit|forum|convention|expo|show)"
_TITLE_EXHIBITION_RX = re.compile(
    r"\b" + _EVENT_NOUN + r"\s*(?:&|&amp;|and|\+|/)\s*(?:the\s+)?(?:trade\s+)?exhibitions?\b"
    r"(?!\s*(?:stands?|space|spaces|packages?|opportunit\w*|prospectus|booking|booths?|floor|plan|sales|sponsor\w*|"
    r"exhibitors?)\b)|"
    r"\b(?:trade\s+)?exhibitions?\s*(?:&|&amp;|and|\+|/)\s*" + _EVENT_NOUN + r"\b"
    r"(?!\s*(?:sponsor\w*|packages?|stands?|space|booking)\b)", re.I)


def _strip_title_exhibition(text: str) -> str:
    return _TITLE_EXHIBITION_RX.sub(" ", text or "")



# FR2 (owner review 2026-12-11): "Member (2027 membership required)" (ESICM #2765, EUR 350) is a TICKET whose membership words
# are an eligibility QUALIFIER, not a membership fee. Only the qualifier phrase is removed, and only when the rest of the text
# still names a ticket category ("Member"); "2027 Membership", "Membership fee", "Join ESICM - membership" stay refused.
_MEMBERSHIP_QUALIFIER_RX = re.compile(
    r"(?:\b(?:valid|current|active)\s+)?(?:\b20\d\d\s+)?\bmembership\s+(?:is\s+|are\s+)?(?:required|needed|necessary|mandatory)\b|"
    r"\b(?:requires?|requiring|needs?)\s+(?:a\s+|an\s+)?(?:(?:valid|current|active)\s+)?(?:20\d\d\s+)?membership\b|"
    r"\bvalid\s+(?:20\d\d\s+)?membership\b(?!\s+(?:fees?|rates?|subscriptions?|dues|categories)\b)|"
    r"\bmembership\s+must\s+be\s+(?:valid|current|active)\b", re.I)
_MEMBERSHIP_SALE_RX = re.compile(
    r"\b(?:join(?:ing)?|become|renew(?:al|ing)?|apply(?:ing)?|application|dues|annual|subscriptions?|associate|fellowship)\b|"
    r"\bmembership\s+(?:fees?|rates?|categories)\b|\(\s*(?:valid|current)\s+membership\s*\)", re.I)
_MEMBER_CATEGORY_RX = re.compile(r"\b(?:non[- ]?)?members?\b(?!hip)", re.I)


def _strip_membership_qualifiers(text: str) -> str:
    rest = _MEMBERSHIP_QUALIFIER_RX.sub(" ", text or "")
    if rest == (text or ""):
        return text or ""
    if _MEMBERSHIP_SALE_RX.search(rest):          # FR6-b M2: a membership SALES row is not a ticket with a qualifier
        return text or ""
    return rest if _MEMBER_CATEGORY_RX.search(rest) else (text or "")


# FR6 (owner review 2026-12-11, Vascular Society #3325): "Registration · Free (refundable deposit)" is a FREE ticket whose
# place is secured by a deposit that is handed back - the parenthetical is a qualifier, the amount is 0. Only the exact
# parenthetical "(refundable deposit ...)" / "(fully refundable deposit ...)" is removed, and only when the rest of the label
# is a free word plus a registration / ticket / attendance word and the amount is 0 (or not given). A bare "Refundable
# deposit", "Deposit", "Registration - Deposit" or a priced "(refundable deposit)" label keeps its deny code.
_REFUNDABLE_DEPOSIT_QUALIFIER_RX = re.compile(r"\(\s*(?:fully\s+)?refundable\s+deposit[^()]{0,60}\)", re.I)
_FREE_WORD_RX = re.compile(r"\bfree\b|(?<![\w.])[£$€]\s?0(?:\.0+)?(?![\d.])", re.I)


def _strip_refundable_deposit_qualifier(text: str, amount: Optional[float]) -> str:
    if amount is None or amount != 0:        # M1: no amount known = not proven free = refused
        return text or ""
    rest = _REFUNDABLE_DEPOSIT_QUALIFIER_RX.sub(" ", text or "")
    if rest == (text or ""):
        return text or ""
    return rest if (_FREE_WORD_RX.search(rest) and _REG_WORD_RX.search(rest)) else (text or "")


def deny_reason(text: str, *, social_event: bool = False, amount: Optional[float] = None) -> Optional[Tuple[str, str]]:
    """(reason code, matched words) when `text` (a label, or a label plus its line) is a non-ticket
    charge on the deny-list; None otherwise. Centre charges first (centre_charge.py, the Resus rule)."""
    if not text:
        return None
    if is_centre_charge_text(text):
        return FEE_CENTRE_CHARGE, "charge to the course centre"
    t = _WINDOW_BOOKING_RX.sub(lambda m: m.group(0)[: m.start(1) - m.start(0)] + "rate", text)   # "Early booking rate"
    t = _strip_includes(t)
    t = _strip_title_exhibition(t)
    t = _strip_hotel_qualifiers(t)
    t = _strip_membership_qualifiers(t)
    t = _strip_refundable_deposit_qualifier(t, amount)
    for code, rx in DENY_RULES:
        if code == FEE_SOCIAL and social_event:
            continue
        if code == FEE_SPONSOR:
            for m in rx.finditer(t):
                if _NEGATABLE_RX.match(m.group(0)) and _NEGATED_RX.search(t[max(0, m.start() - 12):m.start()]):
                    continue                 # FW8: "non-sponsor" / "not a sponsor" is the delegate who is NOT a sponsor
                if not _sponsor_match_is_ticket(m.group(0), t):
                    return code, m.group(0)
            continue
        m = rx.search(t)
        if m:
            return code, m.group(0)
    return None


def event_years_of(conf: Optional[dict]) -> Set[str]:
    """Years that belong to the event: start / end year + any 20xx year in its own title."""
    out: Set[str] = set()
    conf = conf or {}
    for k in ("start_date", "end_date"):
        y = str(conf.get(k) or "")[:4]
        if y.isdigit():
            out.add(y)
    out.update(_YEAR_RX.findall(str(conf.get("conference_name") or "")))
    return out


def event_start_of(conf: Optional[dict]) -> Optional[date]:
    """OR-FW9: the event's first day (conf['start_date'] as an ISO date), None when unknown / not a date."""
    v = (conf or {}).get("start_date")
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v or "")[:10])
    except ValueError:
        return None


# FW9 (review finding): a year that is part of a booking deadline ("Early bird (until 31 December 2026)" on a 2027 event,
# "ends 15 Nov 2026", "deadline 30/11/2026", "book by December 2026") dates the booking window, not another edition.
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_DEADLINE_YEAR_RX = re.compile(
    r"\b(?:until|till|by|before|ends?|ending|closes?|closing|deadlines?|expires?|up\s+to)\b[\s:]*"
    r"(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day,?\s+)?(?:the\s+)?"
    r"(?:\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?" + _MONTH + r",?\s+|" + _MONTH + r"\s+(?:\d{1,2}(?:st|nd|rd|th)?,?\s+)?|"
    r"\d{1,2}[/.\-]\d{1,2}[/.\-])?(20\d\d)(?![0-9])", re.I)


# OR-FW9: a date in a RATE-WINDOW phrase ("Advance (from 21 December 2026)", "Early Bird 21st December 2026 midnight",
# "Late Registration 16 June 2027", "until 12/11/2026") dates a price window of THIS edition when it falls on or before the
# event's start and no more than RATE_WINDOW_DAYS before it (Level 2: ~18 months - registration for an annual congress
# opens 9-15 months ahead; a window dated after the start, or older than that, is another edition's). Needs a day- or
# month-precise date and the event's start: a bare year ("2025 rates", "Delegate 2026") is never a window. A numeric
# d/m/y date must be in the window under every valid reading (d/m and m/d). The FW9 year rule (_DEADLINE_YEAR_RX) is kept
# as it was; this rule only ADDS accepted windows.
RATE_WINDOW_DAYS = 548
_TF_WORD = (r"(?:(?:super[\s-]+)?early(?:[\s-]*bird)?|advance[d]?|standard|regular|normal|late|final|on[\s-]?site|from|after|"
            r"before|until|till|through|thru|by|ends?|ending|closes?|closing|deadlines?|expires?|valid\s+(?:until|to|through)|"
            r"up\s+to)")
_TF_FILLER = r"(?:[\s\-\u2013\u2014:(]+(?:registration|rate|fee|booking|price|pricing|deadline|period|ends?|until|till|by|before|from|closes?|on|the))*"
_MONTH_CAP = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_RATE_WINDOW_RX = re.compile(
    r"\b" + _TF_WORD + _TF_FILLER + r"[\s\-\u2013\u2014:(,]*(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day,?\s+)?(?:the\s+)?"
    r"(?:(?P<d1>\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<m1>" + _MONTH_CAP + r"),?\s+(?P<y1>20\d\d)|"
    r"(?P<m2>" + _MONTH_CAP + r")\s+(?P<d2>\d{1,2})(?:st|nd|rd|th)?,?\s+(?P<y2>20\d\d)|"
    r"(?P<m3>" + _MONTH_CAP + r"),?\s+(?P<y3>20\d\d)|"
    r"(?P<a4>\d{1,2})[/.\-](?P<b4>\d{1,2})[/.\-](?P<y4>20\d\d))(?![0-9])", re.I)
_MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
# OR-FW9: membership seniority ("Emeritus Members 1 (all who joined before 1/1/2015)", ASH #3431) names a year that is no
# edition at all
_SENIORITY_RX = re.compile(
    r"\b(?:joined|joining)\s+(?:the\s+\w+\s+)?(?:on\s+or\s+)?(?:before|after|since|prior\s+to|from|in)\s+"
    r"[^\u00b7|()]{0,25}?(?<![0-9])20\d\d(?![0-9])|\bmembers?\s+since\s+[^\u00b7|()]{0,25}?(?<![0-9])20\d\d(?![0-9])", re.I)


def _safe_date(y: int, m: int, d: int) -> Optional[date]:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _in_rate_window(m: "re.Match[str]", start: date) -> bool:
    lo = start - timedelta(days=RATE_WINDOW_DAYS)
    g = m.groupdict()
    if g.get("y4"):
        y, a, b = int(g["y4"]), int(g["a4"]), int(g["b4"])
        reads = {x for x in (_safe_date(y, b, a), _safe_date(y, a, b)) if x is not None}
        return bool(reads) and all(lo <= x <= start for x in reads)
    for k in ("1", "2"):
        if g.get("y" + k):
            d = _safe_date(int(g["y" + k]), _MONTHS[g["m" + k][:3].lower()], int(g["d" + k]))
            return d is not None and lo <= d <= start
    if g.get("y3"):
        y, mo = int(g["y3"]), _MONTHS[g["m3"][:3].lower()]
        first = date(y, mo, 1)
        last = (date(y + (mo == 12), mo % 12 + 1, 1) - timedelta(days=1))
        return first <= start and last >= lo
    return False


def _other_year(text: str, years: Optional[Iterable[str]], start: Optional[date] = None) -> Optional[str]:
    ys = set(years or ())
    if not ys:
        return None
    text = _SENIORITY_RX.sub(" ", text or "")
    if start is not None:
        text = _RATE_WINDOW_RX.sub(lambda m: " " if _in_rate_window(m, start) else m.group(0), text)
    nums = sorted(int(y) for y in ys if str(y).isdigit())
    if nums:
        # Level 2 (FW9): a deadline year counts as the event's own booking window only from the year before the event's
        # first year up to its last year ("until 31 December 2024" on a 2027 event is still another edition)
        lo, hi = nums[0] - 1, nums[-1]
        text = _DEADLINE_YEAR_RX.sub(lambda m: " " if lo <= int(m.group(1)) <= hi else m.group(0), text)
    for y in _YEAR_RX.findall(text):
        if y not in ys:
            return y
    return None


# RD2 rule B (owner decision 2026-12-11): a tier label is a short ticket category, never a page sentence. BSH #4060 / #4061
# ("Join us for a clinically focused ... study day ... The programme will include: ...", "This study day has been designed
# specifically for Clinical Nurse Specialists ... and will explore ..."), FPH #4072 ("The case for change is strong. Local
# authorities in England spent a record · member"). Judged per ` · ` segment (Level 2, measured on all 6,360 live tiers
# 2026-12-11): a segment is a sentence when it has at least SENTENCE_MIN_WORDS words AND a lower-case finite verb / auxiliary
# (is, are, will, has, been ... - lower-case only, so the month "May" and "Can$" never count) AND a second sentence signal:
# a sentence boundary inside it ("strong. Local"), a subject / object pronoun or determiner of running text (we, us, our,
# you, your, they, their, this, these, there) or SENTENCE_LONG_WORDS words. Long real categories carry no verb ("Members ·
# Level 1: consultant, allied specialty consultant and pharma representative · ex VAT", "Industry representative
# (non-exhibitor) - (pharmaceutical companies or commercial entities which are not sponsoring ...)" has "are" but no second
# signal); two merged categories ("Student and Foundation Doctor Associate Fee. Allied Healthcare Professional Fee (one
# day only)") have a boundary but no verb. A VAT / "all fees" scope note keeps its OR-FW9 treatment (is_price_scope_note).
SENTENCE_MIN_WORDS = 10
SENTENCE_LONG_WORDS = 20
_SENTENCE_VERB_RX = re.compile(r"(?<![\w$£€])(?:is|are|was|were|will|would|has|have|had|been|can|could|shall|should|must|"
                               r"does|do)(?![\w$])")
_SENTENCE_PRONOUN_RX = re.compile(r"(?<![\w$])(?:[Ww]e|[Uu]s|[Oo]ur|[Yy]ou|[Yy]our|[Tt]hey|[Tt]heir|[Tt]his|[Tt]hese|"
                                  r"[Tt]here)(?![\w$])")
_SENTENCE_BOUNDARY_RX = re.compile(r"[a-z]{2,}[.!?]\s+[A-Z][a-z]")


def segment_is_sentence(segment: str) -> bool:
    """RD2 rule B: one ` · ` segment of a tier label reads as a sentence of page text (see above)."""
    seg = re.sub(r"\s+", " ", str(segment or "")).strip()
    if len(seg.split()) < SENTENCE_MIN_WORDS or not _SENTENCE_VERB_RX.search(seg):
        return False
    return bool(_SENTENCE_BOUNDARY_RX.search(seg) or _SENTENCE_PRONOUN_RX.search(seg)
                or len(seg.split()) >= SENTENCE_LONG_WORDS)


# FX1 L1 (Level 2): a prose FRAGMENT cut off before its amount - "There is a registration fee of", "The course fee is",
# "Places are available at" - is no ticket category either: it ends in a dangling of / is / are / at, and it opens with
# "There is/are" or puts a fee noun right before that word. Real categories never end that way. It is judged on the READ
# path only (label_verdict with in_fee_table=False - data_contract.check_tiers, which then relabels the amount from its
# fee line - and the page sweep, which relabels it itself); a STORED tier (data_contract.tier_static_reason judges with
# in_fee_table=True) is not made static junk by its fragment label: the label does not show the AMOUNT wrong, and 9 live
# tiers (ISUOG #2525 EUR 750/870/940/670, BOA #4277 GBP 400/700 ...) have no evidence_text to relabel from (Level 3 guard).
_DANGLING_FRAGMENT_RX = re.compile(
    r"^(?:there\s+(?:is|are|will\s+be)\b.*|.*\b(?:fees?|rates?|costs?|prices?|charges?|tickets?|registration|places?|"
    r"available)(?:\s+\w+){0,1})\s+(?:of|is|are|at)\s*[:\-\u2013]?$", re.I)


def segment_is_fragment(segment: str) -> bool:
    """FX1 L1: one ` · ` segment of a tier label is a prose fragment ending in a dangling preposition / verb (see above)."""
    seg = re.sub(r"\s+", " ", str(segment or "")).strip()
    return len(seg.split()) >= 3 and bool(_DANGLING_FRAGMENT_RX.match(seg))


def label_is_fragment(label: str) -> Optional[str]:
    """FX1 L1: the first ` · ` segment of `label` that is a dangling prose fragment, else None (scope notes excepted)."""
    lab = re.sub(r"\s+", " ", str(label or "")).strip()
    if not lab or is_price_scope_note(lab):
        return None
    for seg in lab.split(" \u00b7 "):
        if segment_is_fragment(seg):
            return seg
    return None


def label_is_sentence(label: str) -> Optional[str]:
    """The first ` · ` segment of `label` that is a page sentence (RD2 rule B), else None. A VAT / currency / "all fees"
    scope note (is_price_scope_note) is never judged here: it keeps its OR-FW9 treatment."""
    lab = re.sub(r"\s+", " ", str(label or "")).strip()
    if not lab or is_price_scope_note(lab):
        return None
    for seg in lab.split(" \u00b7 "):
        if segment_is_sentence(seg):
            return seg
    return None


def narrative_amount_only(text: Optional[str], amount: Optional[float]) -> bool:
    """RD2 rule C (stored tiers): `text` (a tier's stored evidence_text) shows `amount` ONLY as a narrative magnitude
    ("£14.7bn", "€2 million") and never as an amount money.find_amounts reads (a fee line). No text / no amount -> False
    (nothing shows it wrong)."""
    if not text or amount is None:
        return False
    try:
        a = float(amount)
    except (TypeError, ValueError):
        return False
    if not any(abs(m.amount - a) < 0.005 for m in money.magnitude_amounts(text)):
        return False
    return not any(abs(m.amount - a) < 0.005 or (m.high is not None and abs(m.high - a) < 0.005)
                   for m in money.find_amounts(text, context=text))


# ---------------------------------------------------------------- VP1: one tier per price, short labels from fee lines
# (owner answer 2026-12-11 on sentence-label tiers: "never delete a genuine price because its label was bad").
#
# split_multi_price (Level 2: the split lives HERE, shared by the RCPsych extractor and the page sweep): a run of
# currency-bearing amounts where EVERY amount carries its own short qualifier - parenthesised right after it ("£175
# (1-day), £350 (2-day), £395 (whole event)", RCPsych #1752) or plain words up to a separator ("£490 whole event/£265
# per single day") - and consecutive pairs are joined only by a separator (, ; / | and or). Anything else (a qualifier
# with digits or more than QUALIFIER_MAX_WORDS words, a missing separator, a repeated qualifier, mixed currencies) ->
# None: the caller keeps its old reading.
QUALIFIER_MAX_WORDS = 5
_QUAL_PAREN_RX = re.compile(r"\s*\(\s*([^()\d]{2,40}?|\d+[\s-]*(?:days?|nights?|hours?|sessions?|modules?)[^()\d]{0,20}?)\s*\)")
_QUAL_WORDS_RX = re.compile(r"\s*((?:[A-Za-z][A-Za-z'\-]*)(?:\s+[A-Za-z][A-Za-z'\-]*){0,4})")
_QUAL_SEP_RX = re.compile(r"\s*(?:[,;/|]|\band\b|\bor\b)\s*(?:\band\b|\bor\b)?\s*", re.I)


def _tidy_qualifier(q: str) -> str:
    q = " ".join(str(q or "").strip(" \t,;/|()").split())
    q = re.sub(r"(?i)\b(\d+)[\s-]*(day|night|hour|session|module)s?\b",
               lambda m: f"{m.group(1)} {m.group(2).lower()}" + ("" if m.group(1) == "1" else "s"), q)
    return q[:1].upper() + q[1:] if q[:1].isalpha() else q


# FX1 M1 (Level 2 word list): charges that are not ticket prices even inside a fee sentence or as a multi-price qualifier - a
# late / booking / admin / handling / processing / card / payment surcharge, the hire of a room / venue / space, and a part
# payment (deposit, balance, instalment). "Late registration fee" / "late booking rate" (a registration window) are not
# matched; the deny-list (deny_reason) still runs first.
_NOT_TICKET_CHARGE_RX = re.compile(
    r"\b(?:late|booking|admin\w*|handling|processing|transaction|card|payment|service|postage)\s+(?:booking\s+)?"
    r"(?:fees?|charges?|surcharges?)\b|\bsurcharges?\b|"
    r"\b(?:room|venue|space|hall|suite|facilit(?:y|ies)|equipment)\s+hire\b|\bhire\s+(?:rates?|fees?|charges?|costs?)\b|"
    r"\bdeposits?\b|\binstal(?:l)?ments?\b|\bpart[- ]payments?\b|"
    r"(?:^|\(\s*|\b(?:the|remaining|outstanding|final)\s+)balance\b(?!\s+(?:of\s+)?(?:care|training|disorders?|"
    r"and|&|in|between|sheet))|\bbalance\s+(?:due|payable|of\s+[£$€])", re.I)


def not_ticket_charge(text: str) -> Optional[str]:
    """FX1 M1: the surcharge / hire / part-payment words of `text`, else None."""
    m = _NOT_TICKET_CHARGE_RX.search(str(text or ""))
    return m.group(0) if m else None


def split_multi_price(text: str) -> Optional[List[Tuple["money.Money", str]]]:
    """[(Money, qualifier)] for a multi-price run (see above), else None. FX1 M1: None when a qualifier is a part payment /
    surcharge (not_ticket_charge) or on the deny-list ("£100 (refundable deposit), £300 (balance)")."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    found = [m for m in money.find_amounts(t, context=t) if m.currency and m.high is None]
    if len(found) < 2 or len({m.currency for m in found}) > 1:
        return None
    out: List[Tuple[money.Money, str]] = []
    for n, mny in enumerate(found):
        last = n + 1 == len(found)
        tail = t[mny.span[1]: len(t) if last else found[n + 1].span[0]]
        q = _QUAL_PAREN_RX.match(tail) or _QUAL_WORDS_RX.match(tail)
        if not q:
            return None
        rest = tail[q.end():]
        if not last and not _QUAL_SEP_RX.fullmatch(rest):
            return None
        if last and rest.strip() and not re.match(r"\s*(?:[.;,|]|$)", rest):
            return None
        qual = _tidy_qualifier(q.group(1))
        if not re.search(r"[A-Za-z]{2}", qual) or len(qual.split()) > QUALIFIER_MAX_WORDS:
            return None
        if not_ticket_charge(qual) or deny_reason(qual, amount=mny.amount):
            return None
        out.append((mny, qual))
    if len({q.lower() for _m, q in out}) != len(out):
        return None
    return out


# sentence_ticket_label (Level 2): the short ticket label of an amount that sits in a FEE LINE - a fee noun phrase right
# next to the amount ("there is a registration fee of £100" -> "Registration fee"; "A £25 registration fee will apply" ->
# "Registration fee"; "a discounted rate of £85.00" -> "Discounted rate"), qualified by a "for those booking/attending
# <Named Thing>" clause of the same sentence ("Full WADE Series booking · Discounted rate"). None when the amount has no
# fee phrase beside it (narrative / statistic), or the sentence names a denied charge (hotel, deposit, dinner ...): those
# amounts stay refused.
_FEE_HEAD_NOUNS = {"fee", "fees", "rate", "rates", "price", "prices", "cost", "costs", "charge", "charges", "ticket",
                   "tickets", "registration", "pass", "tariff"}
_PHRASE_STOP = {"a", "an", "the", "there", "is", "are", "was", "this", "that", "these", "our", "your", "their", "its", "of",
                "for", "to", "with", "and", "or", "will", "be", "which", "who", "per", "at", "on", "in", "from", "by",
                "it", "we", "you", "they", "as", "if", "all", "any", "each", "has", "have", "apply", "applies", "only",
                "just", "also", "then", "plus", "excl", "incl", "including", "inc", "vat"}
_CONNECT_BEFORE = {"of", "is", "are", "will", "be", "at", "just", "only", "from", "costs", "cost", "of:", "=", ":", "-",
                   "\u2013", "\u2014"}
_SENT_BOUNDARY_RX = re.compile(r"[.!?](?=\s+[A-Z(\"'])|[\n\t]")
_FOR_WHO_RX = re.compile(
    r"\b(?i:for|to)\s+(?i:those|delegates|participants|attendees|anyone|people|candidates|members|trainees|everyone)\s+"
    r"(?i:who\s+(?:are\s+)?)?((?i:book(?:ing|s)?|attend(?:ing|s)?|register(?:ing|s)?))\s+(?i:for\s+|on(?:to)?\s+)?"
    r"(?i:the\s+|all\s+)?((?:(?i:full|whole|complete|entire)\s+)?[A-Z][\w'-]*(?:\s+[A-Z][\w'-]*){0,4})")
_FOR_WHO_NOUN = {"book": "booking", "attend": "attendance", "register": "registration"}


def _words(s: str) -> List[str]:
    return re.findall(r"[A-Za-z][A-Za-z'\-]*|[:=\-\u2013\u2014]", s)


def _phrase(words: List[str]) -> Optional[str]:
    """`words` end with a fee head noun (after the caller trimmed connectors): the noun + up to two modifiers before it."""
    if not words or words[-1].lower() not in _FEE_HEAD_NOUNS:
        return None
    out = [words[-1]]
    for w in reversed(words[:-1][-2:]):
        if w.lower() in _PHRASE_STOP or not w[:1].isalpha():
            break
        out.insert(0, w)
    ph = " ".join(out).lower()
    return ph[:1].upper() + ph[1:]


def sentence_ticket_label(text: str, amount: float, currency: Optional[str] = None) -> Optional[str]:
    """The short ticket label of `amount` in `text` (see above), else None."""
    t = re.sub(r"[ \u00a0]+", " ", str(text or ""))
    try:
        a = float(amount)
    except (TypeError, ValueError):
        return None
    for m in money.find_amounts(t, context=t):
        if m.high is not None or abs(m.amount - a) > 0.005 or (currency and m.currency and m.currency != currency):
            continue
        bounds = [x.end() for x in _SENT_BOUNDARY_RX.finditer(t, 0, m.span[0])]
        s0 = bounds[-1] if bounds else 0
        nb = _SENT_BOUNDARY_RX.search(t, m.span[1])
        s1 = nb.start() + 1 if nb else len(t)
        sentence = t[s0:s1]
        if deny_reason(sentence, amount=a) or not_ticket_charge(sentence):
            continue                       # FX1 M1: a surcharge / hire / part payment is no ticket price
        before = _words(t[s0:m.span[0]])
        while before and before[-1].lower() in _CONNECT_BEFORE:
            before.pop()                   # "fee of", "rate is", "Costs" (a verb before the amount)
        ph = _phrase(before)
        if ph is None:
            after = _words(re.sub(r"^\s*(?:\+\s*VAT|\(\s*(?:incl|excl|inc|ex)\.?\s*VAT\s*\))", "", t[m.span[1]:s1], flags=re.I))[:4]
            for k in range(min(3, len(after))):
                if after[k].lower() in _FEE_HEAD_NOUNS:
                    if all(w.lower() not in _PHRASE_STOP and w[:1].isalpha() for w in after[:k]):
                        e = k
                        while e + 1 < len(after) and after[e + 1].lower() in _FEE_HEAD_NOUNS:
                            e += 1             # "registration fee"
                        ph = _phrase(after[:e + 1])
                    break
        if ph is None:
            continue
        who = _FOR_WHO_RX.search(t[s0:m.span[0]])
        if who:
            verb = re.sub(r"(?:ing|s)$", "", who.group(1).lower())
            thing = who.group(2)
            cond = f"{thing[:1].upper()}{thing[1:]} {_FOR_WHO_NOUN.get(verb, who.group(1).lower())}"
            ph = f"{cond} \u00b7 {ph}"
            # OB3: a whole-series discount that is only available on request is a rate for the SERIES, never the course fee;
            # its label says so ("Full WADE series rate, on request") and every "from" price ignores it.
            sm = re.match(r"(?i:(?:full|whole|complete|entire)\s+)?(.+?)\s+(?i:series)$", thing)
            if sm and re.search(r"\bon\s+request\b", sentence, re.I):
                ph = f"Full {sm.group(1)} series rate, on request"
        ok, _code, _d = label_verdict(ph, amount=a, in_fee_table=True)
        if ok:
            return ph
    return None


def label_verdict(label: str, *, social_event: bool = False, event_years: Optional[Iterable[str]] = None,
                  in_fee_table: bool = False, event_start: Optional[date] = None,
                  amount: Optional[float] = None) -> Tuple[bool, Optional[str], str]:
    """(ok, reason code, detail) for one tier label. Order: deny-list, other year, ticket category.
    `in_fee_table`: the label is a row of a registration table (grid metadata / fee section) - a label
    that only carries a fee noun ("Non-profit and patient group rate") is then the event's own category."""
    lab = re.sub(r"\s+", " ", str(label or "")).strip()
    if len(re.findall(r"[A-Za-z]", lab)) < 3:
        return False, FEE_LABEL_NOT_TICKET, "label has no words"
    d = deny_reason(lab, social_event=social_event, amount=amount)
    if d:
        return False, d[0], f"label names '{d[1]}'"
    if _BASKET_LINE_RX.search(lab):
        return False, FEE_LABEL_NOT_TICKET, f"'{lab[:60]}' is a basket line, not a ticket category"
    y = _other_year(lab, event_years, event_start)
    if y:
        return False, FEE_OTHER_EDITION, f"label names {y}"
    core = _strip_includes(lab)
    if _NOTE_RX.search(lab) or _NOTE_LINE_RX.search(lab):
        return False, FEE_LABEL_NOT_TICKET, f"'{lab[:60]}' is a note about prices, not a category"
    sent = label_is_sentence(lab) or (None if in_fee_table else label_is_fragment(lab))   # FX1 L1: read path only
    if sent:
        return False, FEE_LABEL_SENTENCE, f"'{sent[:60]}' is a page sentence, not a ticket category"
    if CATEGORY_RX.search(core):
        return True, None, ""
    if FEE_NOUN_RX.search(core):
        return True, None, ""
    if in_fee_table and len(re.findall(r"[A-Za-z]", core)) >= 3 and not re.search(r"\b(?:the|this|our)\s+\w+\s*$", core, re.I):
        return True, None, ""
    return False, FEE_LABEL_NOT_TICKET, f"'{lab[:60]}' names no ticket category"


# OR-FW9 (Level 2, owner rule "missing evidence flags, never removes"): a STORED tier whose label is only a sentence about the
# scope of the prices ("Prices in brackets include VAT)", BMFMS #4089; "All fees are in euros and include Danish VAT (25%).",
# ESTRO #4313; "including VAT. This covers all programme fees, learning materials and day-delegate hospitality ...", RCSEd
# #4065) lost its category when it was read, but nothing in that label says the AMOUNT is not the event's fee - the static
# rules keep it (data_contract.tier_static_reason); a complete read replaces it. A NEW tier with such a label stays refused
# (label_verdict is unchanged: correct beats complete). Never a scope note: a basket line ("Subtotal", "Total", "VAT"), a
# label that starts with the tax itself ("VAT at 20% ...", "Plus VAT"), a discount / surcharge / deposit / per-night line, a
# label with any deny-list word anywhere (inclusions are NOT stripped here: "All fees include VAT · Gala dinner"), fewer
# than four words.
_SCOPE_NOTE_RX = re.compile(
    r"\b(?:vat|gst|sales\s+tax|taxes)\b|\ball\s+(?:\w+\s+){0,2}(?:fees|prices|rates|costs)\b|"
    r"\bcovers?\s+(?:all\s+)?(?:\w+\s+){0,2}(?:fees?|costs?)\b|\b(?:prices?|fees?|rates?)\s+(?:are\s+)?(?:shown|quoted|listed|given)\s+in\b|"
    r"\bin\s+(?:euros?|pounds?|sterling|(?:us\s+)?dollars?)\b", re.I)
_SCOPE_NOTE_NOT_RX = re.compile(
    r"^\W*(?:plus\s+|\+\s*|add\s+)?(?:vat|gst|tax(?:es)?)\b|\b(?:discounts?|reductions?|reduced|savings?|off|surcharges?|"
    r"supplements?|deposits?|refunds?|eligible|per\s+(?:night|day|person|room))\b", re.I)


def is_price_scope_note(label: str) -> bool:
    """OR-FW9: `label` is only a VAT / currency / "all fees" / "covers all programme fees" sentence (see above)."""
    lab = re.sub(r"\s+", " ", str(label or "")).strip()
    if len(lab.split()) < 4 or _BASKET_LINE_RX.search(lab) or _SCOPE_NOTE_NOT_RX.search(lab):
        return False
    if is_centre_charge_text(lab) or any(rx.search(lab) for _code, rx in DENY_RULES):
        return False
    return bool(_NOTE_RX.search(lab) or _SCOPE_NOTE_RX.search(lab))


# ---------------------------------------------------------------- sections
_FEE_HEAD_RX = re.compile(r"\b(?:registration|fees?|rates?|pricing|prices?|tickets?|costs?|booking|delegates?|tariffs?)\b", re.I)
_OTHER_HEAD_RX = re.compile(
    r"^\W*(?:hotels?|accommodation)\b|\b(?:hotels|accommodation|where\s+to\s+stay|travel|sponsor\w*|exhibit\w*|dinners?|"
    r"social|gala|cancell?ations?|refunds?|polic(?:y|ies)|terms|membership|grants?|bursar\w*|scholarship\w*|awards?|"
    r"parking|visas?|insurance|funding|press|media|badges?|other\s+registration\s+fees)\b", re.I)


MENU_RUN_MIN = 3                # Level 2 (H1): this many consecutive short heading-shaped lines are a menu, not sections
_MENU_ITEM_MAX_WORDS = 4
# a fee word right before the amount on its own line: the line says what the amount is (H1)
_OWN_LINE_FEE_RX = re.compile(
    r"\b(?:costs?|fees?|prices?|pricing|registration|tickets?|rates?|charges?)\b\s*(?:\([^)]{0,40}\))?\s*[:\-\u2013\u2014]?\s*"
    r"(?:[A-Z]{3}\s*)?$", re.I)


def own_line_fee_word(before: str) -> bool:
    """True when the text on the amount's own line, right before it, ends in a fee word ("Cost:", "Course fee",
    "Registration -")."""
    return bool(_OWN_LINE_FEE_RX.search(before or ""))


def _is_heading(line: str) -> bool:
    s = line.strip()
    if not s or len(s) > 70 or len(s.split()) > 9 or not re.search(r"[A-Za-z]{3}", s):
        return False
    if s.endswith((".", "?", "!")):
        return False
    try:
        if money.find_amounts(s, context=s):
            return False
    except Exception:  # noqa: BLE001
        return False
    return True


def _menu_item(line: str) -> bool:
    return _is_heading(line) and len(line.split()) <= _MENU_ITEM_MAX_WORDS


def _in_menu_run(lines: Sequence[str], j: int) -> bool:
    """lines[j] sits in a run of >= MENU_RUN_MIN consecutive short heading-shaped lines (site navigation)."""
    if not _menu_item(lines[j]):
        return False
    a = j
    while a - 1 >= 0 and _menu_item(lines[a - 1]):
        a -= 1
    b = j
    while b + 1 < len(lines) and _menu_item(lines[b + 1]):
        b += 1
    return b - a + 1 >= MENU_RUN_MIN


def _norm_heading(text: str) -> str:
    try:
        import evidence
        return evidence.norm_heading(text)
    except Exception:  # noqa: BLE001
        return " ".join(re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).split())


def _real_heading(lines: Sequence[str], j: int, headings: Optional[set]) -> bool:
    ln = lines[j]
    if not _is_heading(ln):
        return False
    if headings:
        return _norm_heading(ln) in headings
    return not _in_menu_run(lines, j)


def _section_from_lines(lines: Sequence[str], i: int, headings: Optional[Iterable[str]] = None
                        ) -> Tuple[Optional[str], Optional[str]]:
    hs = {h for h in (headings or ()) if h} or None
    for j in range(i - 1, max(-1, i - 1 - SECTION_LOOKBACK_LINES), -1):
        ln = lines[j]
        if not _real_heading(lines, j, hs):
            continue
        if _OTHER_HEAD_RX.search(_strip_title_exhibition(ln)):
            return "other", ln.strip()
        if _FEE_HEAD_RX.search(ln):
            return "fee", ln.strip()
    return None, None


def section_of(text: str, pos: int, headings: Optional[Iterable[str]] = None) -> Tuple[Optional[str], Optional[str]]:
    """See module docstring. `pos` is a character offset into `text`; `headings` the page's real headings
    (evidence.main_headings keys) when known."""
    t = text or ""
    i = t.count("\n", 0, max(0, pos))
    lines = t.split("\n")
    ls = t.rfind("\n", 0, max(0, pos)) + 1
    if own_line_fee_word(t[ls:max(0, pos)]):
        return "fee", lines[i].strip() if i < len(lines) else None
    return _section_from_lines(lines, i, headings)


# ---------------------------------------------------------------- the sweep
_COL_RX = re.compile(
    r"(?<![A-Za-z])((?:super[\s-]+)?(?:early|late|full|standard|regular|on-?site|advance|final|reduced)(?:[\s-]*bird)?"
    r"(?:\s+(?:registration|rate|fee|price|booking))?|(?:non[- ]?)?members?)(?![A-Za-z])", re.I)
_UNTIL_RX = re.compile(r"\b(?:until|by|before|up\s+to|ends?|deadline)\b", re.I)
_TIDY_RX = re.compile(r"^[\s\-–—:|,/*()\t]+|[\s\-–—:|,/*(\t]+$")


def _tidy(s: str) -> str:
    s = re.sub(r"\*+", "", s or "")
    s = re.sub(r"[ \t]+", " ", s)
    return _TIDY_RX.sub("", s).strip()


def _amounts(line: str, head: str) -> list:
    try:
        return [m for m in money.find_amounts(line, context=head)]
    except Exception:  # noqa: BLE001
        return []


def _first_date(text: str) -> Optional[str]:
    try:
        import evidence
        for y, mo, d, _s, _e in evidence.scan_dates(text):
            if y:
                return date(y, mo, d).isoformat()
    except Exception:  # noqa: BLE001
        return None
    return None


GRID_HEADER_LINES = 12          # Level 2: a grid header spans at most this many lines
GRID_MAX_ROWS = 60              # ... above at most this many data rows of the same grid


def _columns(lines: Sequence[str], i: int, head: str, k: int) -> Optional[List[Tuple[str, Optional[str]]]]:
    """Column names (+ early deadline) of the grid row lines[i] with k amounts: the header text between the
    section heading and the first data row above. None when exactly k names cannot be read."""
    hdr: List[str] = []
    # VP1: the 12-line window counts HEADER lines only - the grid's earlier data rows are skipped without using it up (up
    # to GRID_MAX_ROWS). A header the window cut off (no boundary reached) is unreadable: on IUSTI's 16-row grid the
    # later rows saw only the last three of the four header names and labelled 1200 EUR "REGULAR".
    j, data_rows, closed = i - 1, 0, False
    while j >= 0:
        ln = lines[j]
        if _amounts(ln, head):
            if hdr:
                closed = True
                break
            data_rows += 1                 # an earlier data row of the same grid
            if data_rows > GRID_MAX_ROWS:
                return None
            j -= 1
            continue
        if _is_heading(ln) and _FEE_HEAD_RX.search(ln) and not _COL_RX.search(re.sub(r"(?i)registration\s+fees?", "", ln)):
            closed = True
            break
        if len(hdr) >= GRID_HEADER_LINES:
            return None
        hdr.insert(0, ln)
        j -= 1
    if not closed and j >= 0:
        return None
    text = "\n".join(hdr)
    ms = [m for m in _COL_RX.finditer(text)]
    if len(ms) != k:
        return None
    out = []
    for n, m in enumerate(ms):
        tail = text[m.end(): ms[n + 1].start() if n + 1 < len(ms) else len(text)]
        name = _tidy(m.group(1))
        early = re.search(r"(?i)early|advance|super", name) is not None
        dl = _first_date(tail) if (early and _UNTIL_RX.search(tail)) else None
        out.append((name, dl))
    return out


def _label_before(line: str, start: int) -> str:
    return _tidy(line[:start])


def scan_ticket_amounts(lines_text: str, *, conf: Optional[dict] = None, event_years: Optional[Iterable[str]] = None,
                        social_event: Optional[bool] = None, include_evidence: bool = True
                        ) -> Tuple[List[Dict[str, Any]], List[Tuple[Dict[str, Any], str, str]]]:
    """(kept tiers, [(tier-like, reason code, detail)]) - see ticket_tiers_from_text."""
    raw_lines = [re.sub(r"[  ]+", " ", ln).strip() for ln in (lines_text or "").split("\n")]
    lines = [ln for ln in raw_lines if ln]
    head = (lines_text or "")[:4000]
    years = set(event_years) if event_years is not None else event_years_of(conf)
    start = event_start_of(conf)
    if social_event is None:
        social_event = _is_social(conf)
    kept: List[Dict[str, Any]] = []
    rejected: List[Tuple[Dict[str, Any], str, str]] = []
    grid_rows: Dict[str, int] = {}
    prev_label = ""
    for i, line in enumerate(lines):
        found = [m for m in _amounts(line, head) if m.currency and m.high is None and m.amount >= SWEEP_MIN_AMOUNT]
        if not found:
            prev_label = ""
            continue
        sec, heading = _section_from_lines(lines, i)
        if own_line_fee_word(line[:found[0].span[0]]):
            sec, heading = "fee", line            # H1: the amount's own line names it a fee
        before_first = _label_before(line, found[0].span[0])
        row_label = before_first
        if len(re.findall(r"[A-Za-z]", row_label)) < 3:
            # a continuation row ("£275 +VAT per day" under "Sponsor industry rate   £770 +VAT"), else the short
            # amount-free line just above ("Course fee" / "£150")
            if prev_label:
                row_label = prev_label
            elif i > 0 and len(lines[i - 1]) <= LABEL_MAX and not _amounts(lines[i - 1], head):
                row_label = _tidy(lines[i - 1])
        cols = None
        split = None
        if len(found) >= 2:
            cols = _columns(lines, i, head, len(found))
            if cols is None:
                # VP1: "Consultant member fee £175 (1-day), £350 (2-day), £395 (whole event)" - each price names its own
                # qualifier: one tier per price ("... · 1 day"), not a grid whose column names must be read from above
                sp = split_multi_price(line[found[0].span[0]:])
                if sp and [round(m.amount, 2) for m, _q in sp] == [round(m.amount, 2) for m in found]:
                    split = [q for _m, q in sp]
        for n, mny in enumerate(found):
            ev_text = line[:LABEL_MAX]
            if split is not None:
                col, deadline = split[n], None
                label = f"{row_label} · {col}" if row_label else col
            elif len(found) >= 2:
                if cols is None:
                    d0 = deny_reason(line[:mny.span[0]], social_event=bool(social_event), amount=mny.amount)
                    if d0:
                        rejected.append(({"tier_label": _tidy(row_label)[:LABEL_MAX], "price_gbp": mny.amount,
                                          "currency": mny.currency}, d0[0], f"'{d0[1]}'"))
                        continue
                    rejected.append(({"tier_label": row_label, "price_gbp": mny.amount, "currency": mny.currency},
                                     FEE_GRID_COLUMNS_UNKNOWN, f"{len(found)} prices on one line, column names unreadable"))
                    continue
                col, deadline = cols[n]
                label = f"{row_label} · {col}" if row_label else col
            else:
                col, deadline = None, None
                label = row_label
                if len(re.findall(r"[A-Za-z]", label)) < 3:
                    after = _tidy(line[mny.span[1]:])
                    label = after if len(re.findall(r"[A-Za-z]", after)) >= 3 else label
            label = _tidy(label)[:LABEL_MAX]
            tier = {"tier_label": label, "price_gbp": mny.amount, "currency": mny.currency,
                    "is_early_bird": bool(re.search(r"(?i)\bearly|\badvance|super\s+early", label)),
                    "early_bird_deadline": deadline}
            # deny-list on the label and on the text between the label and the amount (side-charge prose)
            context = line[:mny.span[0]] if len(found) == 1 else row_label
            d = (deny_reason(context, social_event=bool(social_event), amount=mny.amount)
                 or deny_reason(label, social_event=bool(social_event), amount=mny.amount))
            if d:
                rejected.append((tier, d[0], f"'{d[1]}'"))
                continue
            if sec == "other":
                rejected.append((tier, FEE_NOT_TICKET_SECTION, f"under heading '{heading}'"))
                continue
            if sec is None and not (_FEE_HEAD_RX.search(line) or FEE_NOUN_RX.search(label)):
                rejected.append((tier, FEE_NOT_TICKET_SECTION, "no registration / fee heading or fee word"))
                continue
            y = _other_year(heading or "", years, start)
            if y:
                rejected.append((tier, FEE_OTHER_EDITION, f"section '{heading}' names {y}"))
                continue
            if len(found) == 1 and label_is_fragment(label):
                # FX1 L1: "There is a registration fee of" £100 -> the short label of its own fee line
                short = sentence_ticket_label(line, mny.amount, mny.currency)
                if short:
                    tier["tier_label"] = label = short
            ok, code, detail = label_verdict(label, social_event=bool(social_event), event_years=years,
                                             in_fee_table=(sec == "fee"), event_start=start, amount=mny.amount)
            if not ok and code == FEE_LABEL_SENTENCE and len(found) == 1:
                # VP1 (owner 2026-12-11): a page sentence as the label of an amount on a real FEE LINE keeps the price
                # under a short ticket label ("there is a registration fee of £100" -> "Registration fee")
                short = sentence_ticket_label(line, mny.amount, mny.currency)
                if short:
                    tier["tier_label"] = label = short
                    ok, code, detail = label_verdict(label, social_event=bool(social_event), event_years=years,
                                                     in_fee_table=(sec == "fee"), event_start=start, amount=mny.amount)
            if not ok:
                rejected.append((tier, code, detail))
                continue
            if include_evidence:
                tier["evidence_text"] = re.sub(r"\s+", " ", ev_text).strip()
            if len(found) >= 2 and split is None:
                gid = f"sweep:{heading or ''}"
                tier.update({GRID_ID: gid, GRID_ROW_LABEL: row_label, GRID_COL_LABEL: col, GRID_COLS: len(found)})
                if n == 0:
                    grid_rows[gid] = grid_rows.get(gid, 0) + 1
                tier[GRID_ROW] = grid_rows[gid] - 1
            kept.append(tier)
        prev_label = row_label if len(re.findall(r"[A-Za-z]", before_first)) >= 3 else prev_label
    for t in kept:
        if GRID_ID in t:
            t[GRID_ROWS] = grid_rows.get(t[GRID_ID], 0)
    kept, dropped = _drop_conflicts(kept)
    rejected.extend(dropped)
    return _dedupe(kept), rejected


def ticket_tiers_from_text(lines_text: str, *, conf: Optional[dict] = None, event_years: Optional[Iterable[str]] = None,
                           social_event: Optional[bool] = None, include_evidence: bool = True) -> List[Dict[str, Any]]:
    """Replacement for discovery `_money_sweep` (see module docstring)."""
    return scan_ticket_amounts(lines_text, conf=conf, event_years=event_years, social_event=social_event,
                               include_evidence=include_evidence)[0]


def _norm_label(label: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", (label or "").lower())).strip()


def _timeframe(t: dict) -> str:
    return str(t.get("early_bird_deadline") or "")


def _session(t: dict) -> str:
    """The course session a tier belongs to ('' = the whole event). H2: tiers of different sessions never clash."""
    v = t.get("session_id")
    if v in (None, ""):
        v = t.get("_session_idx")
    return "" if v in (None, "") else str(v)


def _drop_conflicts(tiers: List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], List[Tuple[Dict[str, Any], str, str]]]:
    """Same label (+ timeframe) at two prices: the page lists several editions / grids we cannot tell apart -
    keep none of those tiers (discovery `_drop_conflicts`, per label)."""
    prices: Dict[Tuple[str, str, str], set] = {}
    for t in tiers:
        prices.setdefault((_norm_label(t["tier_label"]), _timeframe(t), str(t.get("currency"))), set()).add(float(t["price_gbp"]))
    keep, out = [], []
    for t in tiers:
        k = (_norm_label(t["tier_label"]), _timeframe(t), str(t.get("currency")))
        if len(prices[k]) > 1:
            out.append((t, GRID_LABEL_CONFLICT, f"'{t['tier_label'][:60]}' has {len(prices[k])} prices"))
        else:
            keep.append(t)
    return keep, out


def _dedupe(tiers: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    seen, out = set(), []
    for t in tiers:
        k = (_norm_label(t["tier_label"]), float(t["price_gbp"]), t.get("currency"))
        if k in seen:
            continue
        seen.add(k)
        out.append(t)
    return out


def _is_social(conf: Optional[dict]) -> bool:
    """The event itself is a social event (a dinner / gala / reception): its dinner tickets ARE its tickets."""
    title = str((conf or {}).get("conference_name") or "")
    if not re.search(r"\b(?:dinner|gala|ball|reception|social|party|lunch|breakfast|celebration|banquet|drinks)\b", title, re.I):
        return False
    try:
        from data_contract import _rule_module
        return bool(_rule_module("non_clinical_rule").is_non_clinical_title(title))
    except Exception:  # noqa: BLE001
        return True


# ---------------------------------------------------------------- grid alignment (set level)

def check_grid(tiers: Sequence[Dict[str, Any]]) -> List[Tuple[Dict[str, Any], str, str]]:
    """Grid label-alignment verdicts for a tier SET (rejections; empty list = aligned).
    Always: one label mapping to two different prices for the same timeframe rejects EVERY tier of the
    set (the labels cannot be trusted - ESMO IO row 883). With grid metadata, per _grid_id: distinct
    _grid_row_label count != _grid_rows, more tiers than rows x cols, or a tier_label that does not carry
    its own _grid_row_label rejects every tier of that grid."""
    tiers = list(tiers or [])
    out: List[Tuple[Dict[str, Any], str, str]] = []
    prices: Dict[Tuple[str, str, str], set] = {}
    for t in tiers:
        try:
            p = float(t.get("price_gbp"))
        except (TypeError, ValueError):
            continue
        prices.setdefault((_norm_label(t.get("tier_label")), _timeframe(t), str(t.get("currency")), _session(t)),
                          set()).add(p)
    clash = [k for k, v in prices.items() if len(v) > 1]
    if clash:
        detail = f"label '{clash[0][0][:50]}' has prices {sorted(prices[clash[0]])}"
        sess = {k[3] for k in clash}
        # only the session(s) whose labels clash lose their tiers; another session's grid is not evidence against them
        return [(t, GRID_LABEL_CONFLICT, detail) for t in tiers if _session(t) in sess]
    grids: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for t in tiers:
        if t.get(GRID_ID):
            grids.setdefault((str(t[GRID_ID]), _session(t)), []).append(t)
    for (gid, _sess), ts in grids.items():
        reason = None
        rows_meta = {t.get(GRID_ROWS) for t in ts if t.get(GRID_ROWS) is not None}
        cols_meta = {t.get(GRID_COLS) for t in ts if t.get(GRID_COLS) is not None}
        row_labels = {_norm_label(t.get(GRID_ROW_LABEL)) for t in ts if t.get(GRID_ROW_LABEL)}
        if len(rows_meta) > 1:
            reason = (GRID_ROW_COUNT_MISMATCH, f"grid {gid}: inconsistent _grid_rows {sorted(rows_meta)}")
        elif rows_meta and row_labels and len(row_labels) != next(iter(rows_meta)):
            reason = (GRID_ROW_COUNT_MISMATCH, f"grid {gid}: {len(row_labels)} row labels for {next(iter(rows_meta))} rows")
        elif rows_meta and cols_meta and len(ts) > next(iter(rows_meta)) * max(cols_meta):
            reason = (GRID_ROW_COUNT_MISMATCH, f"grid {gid}: {len(ts)} prices for {next(iter(rows_meta))}x{max(cols_meta)} cells")
        else:
            for t in ts:
                rl = _norm_label(t.get(GRID_ROW_LABEL))
                if rl and rl not in _norm_label(t.get("tier_label")):
                    reason = (GRID_LABEL_NOT_OWN_ROW, f"'{t.get('tier_label')}' is not row '{t.get(GRID_ROW_LABEL)}'")
                    break
        if reason:
            out.extend((t, reason[0], reason[1]) for t in ts)
    return out
