"""Tests for fee_rules.py (Brief F3 "Fees - ticket prices only" + deny-list + grid alignment).
Fixtures: test_fixtures/contract/ (trimmed public organiser pages fetched 2026-12-08; stored production
tiers in rows.json, read-only)."""
import json
import os

import pytest

import fee_rules as fr

F = os.path.join(os.path.dirname(__file__), "test_fixtures", "contract")


def text(name):
    with open(os.path.join(F, name), encoding="utf-8") as fh:
        return fh.read()


ROWS = json.load(open(os.path.join(F, "rows.json"), encoding="utf-8"))
CONF = {r["id"]: r for r in ROWS["rows"]}
BTOG = CONF[1628]
ESMO_IO = CONF[883]


# ---- the sweep that replaces discovery._money_sweep ------------------------------------------

def test_btog_1628_sweep_keeps_the_owners_five_ticket_prices():
    """Owner ruling 2026-12-09: BTOG's ticket set is £600 full, £330 concession, £330 non-profit / patient group, £220 per
    day (a day registration is a ticket) and £360 +VAT per day industry (non-sponsor); hotels, the £85 dinner, the £25
    refund / admin charge and the £770 sponsor rate are not tickets."""
    kept, rejected = fr.scan_ticket_amounts(text("btog_1628_page.txt"), conf=BTOG)
    assert sorted((t["price_gbp"], t["tier_label"].split()[0]) for t in kept) == [
        (220.0, "Per"), (330.0, "Concessionary"), (330.0, "Non-profit"), (360.0, "Non-sponsors"), (600.0, "Full")]
    assert all(t["currency"] == "GBP" and t["evidence_text"] for t in kept)
    by = {t["price_gbp"]: t for t in kept}
    assert by[220.0]["tier_label"] == "Per day charge for concessionary and full rate"
    assert "£220 per day" in by[220.0]["evidence_text"] and "£360 +VAT per day" in by[360.0]["evidence_text"]
    codes = {(t["price_gbp"], c) for t, c, _d in rejected}
    assert (85.0, fr.FEE_SOCIAL) in codes                    # Conference Dinner (all)
    assert (770.0, fr.FEE_SPONSOR) in codes and (360.0, fr.FEE_SPONSOR) not in codes   # sponsor rate refused, non-sponsor kept
    assert (275.0, fr.FEE_SPONSOR) in codes                  # the sponsor / agency per-day continuation rows
    assert (25.0, fr.FEE_REFUND_ADMIN) in codes              # "minus a £25 administration charge"
    assert (300.0, fr.FEE_TRAVEL_GRANT) in codes             # scholarship covering a fee
    hotel = {p for p, c in codes if c == fr.FEE_HOTEL}
    assert {120.0, 123.0, 105.0} <= hotel                    # "6 minute walk from the conference venue"
    assert not {p for p, _c in codes} & {220.0, 330.0, 600.0}


def test_btog_sweep_shape_matches_money_sweep():
    kept = fr.ticket_tiers_from_text(text("btog_1628_page.txt"), conf=BTOG, include_evidence=False)
    for t in kept:
        assert {"tier_label", "price_gbp", "currency", "is_early_bird", "early_bird_deadline"} <= set(t)
        assert "evidence_text" not in t


def test_esmo_io_2026_grid_read_with_its_own_row_and_column_labels():
    kept, rejected = fr.scan_ticket_amounts(text("esmo_io_2026_registration.txt"), conf=ESMO_IO)
    assert len(kept) == 27                                    # 9 categories x 3 timeframes
    by = {t["tier_label"]: t for t in kept}
    assert by["ESMO Member · Early registration"]["price_gbp"] == 495.0
    assert by["ESMO Member Industry · Full registration"]["price_gbp"] == 950.0
    assert by["Non-Member Industry · Late registration"]["price_gbp"] == 1150.0
    assert by["ESMO Member · Early registration"]["early_bird_deadline"] == "2026-10-14"
    assert by["ESMO Member · Early registration"]["is_early_bird"] is True
    assert by["ESMO Member · Late registration"]["early_bird_deadline"] is None
    assert {t[fr.GRID_ROWS] for t in kept} == {9} and {t[fr.GRID_COLS] for t in kept} == {3}
    assert fr.check_grid(kept) == []
    refused = {t["price_gbp"]: c for t, c, _d in rejected}
    assert refused[115.0] == fr.FEE_SPONSOR                   # "Industry satellite badge" (Other registration fees)
    assert 300.0 in refused                                   # "Third Party Media" badge


def test_resus_centre_charge_never_a_tier():
    kept, rejected = fr.scan_ticket_amounts(text("resus_nlsr_page.txt"))
    assert kept == []
    assert {c for _t, c, _d in rejected} == {fr.FEE_CENTRE_CHARGE}


def test_plain_one_price_event_kept_rcgp_1654():
    kept = fr.ticket_tiers_from_text(text("rcgp_1654_page.txt"), conf=CONF[1654])
    assert [(t["price_gbp"], t["currency"]) for t in kept] == [(175.0, "GBP")]


def test_sweep_needs_a_fee_section_or_fee_word():
    assert fr.ticket_tiers_from_text("Our history\nWe raised £5,000 for charity in 2025.") == []
    kept = fr.ticket_tiers_from_text("Course fee\n£150")
    assert [(t["tier_label"], t["price_gbp"]) for t in kept] == [("Course fee", 150.0)]


def test_sweep_other_year_section():
    _k, rej = fr.scan_ticket_amounts("Registration fees 2025\nDelegate\t£300",
                                     conf={"conference_name": "X Congress 2027", "start_date": "2027-05-01"})
    assert [c for _t, c, _d in rej] == [fr.FEE_OTHER_EDITION]


def test_sweep_social_event_keeps_its_dinner_tickets():
    page = "Tickets\nDinner ticket\t£65"
    assert fr.ticket_tiers_from_text(page, conf={"conference_name": "Annual Conference 2027"}) == []
    kept = fr.ticket_tiers_from_text(page, conf={"conference_name": "Christmas Dinner 2026"})
    assert [t["price_gbp"] for t in kept] == [65.0]


# ---- label rules (one real or brief-named example per deny code) ------------------------------

@pytest.mark.parametrize("label,code", [
    ("minute walk from the conference", fr.FEE_HOTEL),                                   # BTOG 1628
    ("Hotel rate per night", fr.FEE_HOTEL),
    ("Conference Dinner (all)", fr.FEE_SOCIAL),                                         # BTOG 1628
    ("Registration · EDI Conference Meal (excl. Vat) – 14 April 2027 only use if delegate ticket bought separately · Member",
     fr.FEE_SOCIAL),                                                                    # conference 2432
    ("administration charge", fr.FEE_REFUND_ADMIN),                                     # BTOG 1628
    ("Cancellation fee", fr.FEE_REFUND_ADMIN),
    ("Deposit", fr.FEE_DEPOSIT),
    ("Sponsor industry rate", fr.FEE_SPONSOR),                                          # BTOG 1628
    ("Exhibition stand 3x2m", fr.FEE_SPONSOR),
    ("Annual membership subscription", fr.FEE_MEMBERSHIP),
    ("Examination entry fee", fr.FEE_EXAM),
    ("Course fees are decided locally by the course centre; Resuscitation Council UK only charges the course centre "
     "GBP 31.57 per candidate registration", fr.FEE_CENTRE_CHARGE),                    # Resus, 10 live courses
    ("Travel grant", fr.FEE_TRAVEL_GRANT),
    ("Workshop per day", fr.FEE_PER_DAY_EXTRA),                                        # owner 2026-12-09: an extra
    ("Optional workshop add-on", fr.FEE_PER_DAY_EXTRA),
    ("Car parking", fr.FEE_SIDE_CHARGE),
    ("Delegate rate 2025", fr.FEE_OTHER_EDITION),
    ("the annual conference", fr.FEE_LABEL_NOT_TICKET),                                # BTOG 1628 refund sentence
    ("Prices in brackets include VAT)", fr.FEE_LABEL_NOT_TICKET),                      # conference 4089
    ("Press Representatives", fr.FEE_LABEL_NOT_TICKET),                                # ESMO IO "Free of charge"
])
def test_label_rejections(label, code):
    ok, got, detail = fr.label_verdict(label, event_years={"2027"})
    assert not ok and got == code, (label, got, detail)


@pytest.mark.parametrize("label", [
    "Full rate", "Student", "Standard", "ESMO Member · Early registration", "Non-Member Industry · Late registration",
    "RCR member resident doctors* -", "Consultant", "Trainee / SAS", "Nurses and AHPs", "One-day registration",
    "Virtual registration", "Delegate (includes lunch and conference dinner)", "Non-profit and patient group rate",
    "In person · Member: Low Income · Regular · excl. 22% VAT", "Course fee",
])
def test_ticket_labels_allowed(label):
    ok, code, detail = fr.label_verdict(label, event_years={"2026", "2027"})
    assert ok, (label, code, detail)


# ---- per-day amounts (owner ruling 2026-12-09): a day registration is a ticket; only extras charged per day are not -----

@pytest.mark.parametrize("label", [
    "Per day charge",                                                    # BTOG 1628 as stored
    "Per day charge for concessionary and full rate",                    # BTOG 1628 page row
    "Non-sponsors industry rate", "Day registration (per day)", "Day rate", "Day pass", "Delegate rate per day",
    "Concessionary rate per day", "Full rate - per day", "Member per day", "Non-member · per day", "Industry rate per day",
    "Trainee per day", "Student - per day", "Per day registration", "Per day rate",
])
def test_per_day_registration_categories_are_tickets(label):
    for in_table in (False, True):
        ok, code, detail = fr.label_verdict(label, event_years={"2027"}, in_fee_table=in_table)
        assert ok, (label, in_table, code, detail)


@pytest.mark.parametrize("label", [
    "Workshop per day", "Per day workshop", "Optional workshop add-on", "Per day add-on", "Per day supplement",
    "Additional day", "Extra night", "Extra day (optional)", "Optional lunch (per day)", "Member · All categories · Optional lunch (per day)",
    "Lunch per day", "Per day lunch", "Catering per day", "Conference dinner per day", "Car parking per day",
    "Accommodation per day", "Hotel per night", "Masterclass per day",
])
def test_per_day_extras_stay_refused(label):
    for in_table in (False, True):
        ok, code, detail = fr.label_verdict(label, event_years={"2027"}, in_fee_table=in_table)
        assert not ok and code in (fr.FEE_PER_DAY_EXTRA, fr.FEE_SOCIAL, fr.FEE_SIDE_CHARGE, fr.FEE_HOTEL), (label, code)


# ---- a booking-deadline year is not another edition (FW9, review finding) ----------------------------------------

@pytest.mark.parametrize("label", [
    "Early bird (until 31 December 2026)", "Early bird · until 31 Dec 2026 · Member", "Early registration (ends 15 November 2026)",
    "Early bird - deadline 30/11/2026", "Early rate before 1 December 2026", "Early booking by 31st December 2026",
    "Super early bird (book by December 2026)",
])
def test_early_bird_deadline_year_is_not_another_edition(label):
    ok, code, detail = fr.label_verdict(label, event_years={"2027"})
    assert ok, (label, code, detail)


@pytest.mark.parametrize("label,years", [
    ("2025 registration rates", {"2026"}), ("Delegate rate 2025", {"2027"}), ("Registration fees 2026 · Member", {"2027"}),
    ("Early bird 2026 (until 31 December 2026)", {"2027"}),           # the edition year itself is named outside the deadline
    ("Early bird (until 31 December 2024)", {"2027"}),                 # a deadline two years before the event: another edition
])
def test_genuine_other_edition_labels_still_refused(label, years):
    ok, code, detail = fr.label_verdict(label, event_years=years)
    assert not ok and code == fr.FEE_OTHER_EDITION, (label, code, detail)


def test_sweep_deadline_year_in_the_fee_heading_is_not_another_edition():
    conf = {"conference_name": "X Congress 2027", "start_date": "2027-05-01"}
    kept, rej = fr.scan_ticket_amounts("Early bird registration until 31 December 2026\nDelegate\t£300", conf=conf)
    assert [t["price_gbp"] for t in kept] == [300.0], rej
    _k, rej = fr.scan_ticket_amounts("Registration fees 2026\nDelegate\t£300", conf=conf)
    assert [c for _t, c, _d in rej] == [fr.FEE_OTHER_EDITION]


def test_table_row_category_allowed_only_inside_a_fee_table():
    assert fr.label_verdict("Patient advocates")[0]            # named category
    assert not fr.label_verdict("Charity partners")[0]
    assert fr.label_verdict("Charity partners", in_fee_table=True)[0]


def test_deny_reason_ignores_inclusion_notes():
    assert fr.deny_reason("Delegate (incl. conference dinner)") is None
    assert fr.deny_reason("Conference dinner") == (fr.FEE_SOCIAL, "dinner")


def test_section_of():
    t = "Registration Rates\nStudent\t£100\nHotels\nPremier Inn\t£90"
    assert fr.section_of(t, t.index("£100"))[0] == "fee"
    assert fr.section_of(t, t.index("£90")) == ("other", "Hotels")
    assert fr.section_of("Delegate £20", 9) == (None, None)


# ---- grid label alignment (set level) ---------------------------------------------------------

def test_esmo_io_883_stored_misaligned_set_rejected_whole():
    stored = [t for t in ROWS["tiers"] if t["conference_id"] == 883]
    bad = fr.check_grid(stored)
    assert len(bad) == len(stored) and {c for _t, c, _d in bad} == {fr.GRID_LABEL_CONFLICT}


def _grid(rows, labels=None, n_rows=None):
    out = []
    for i, (row, prices) in enumerate(rows):
        for col, p in zip(("Early", "Late"), prices):
            out.append({"tier_label": f"{(labels or {}).get(i, row)} · {col}", "price_gbp": p, "currency": "EUR",
                        fr.GRID_ID: "t1", fr.GRID_ROWS: n_rows or len(rows), fr.GRID_COLS: 2,
                        fr.GRID_ROW: i, fr.GRID_ROW_LABEL: row, fr.GRID_COL_LABEL: col})
    return out


def test_grid_aligned_passes():
    assert fr.check_grid(_grid([("Member", (100, 120)), ("Non-member", (150, 180))])) == []


def test_grid_row_count_mismatch():
    bad = fr.check_grid(_grid([("Member", (100, 120)), ("Non-member", (150, 180))], n_rows=3))
    assert len(bad) == 4 and {c for _t, c, _d in bad} == {fr.GRID_ROW_COUNT_MISMATCH}


def test_grid_label_not_own_row():
    """The row-883 shift: every price carries the previous row's label."""
    bad = fr.check_grid(_grid([("Member", (100, 120)), ("Non-member", (150, 180))], labels={0: "Registration fee", 1: "Member"}))
    assert bad and {c for _t, c, _d in bad} == {fr.GRID_LABEL_NOT_OWN_ROW}


def test_same_label_two_prices_same_timeframe_conflict_without_metadata():
    tiers = [{"tier_label": "Member", "price_gbp": 100, "currency": "GBP"},
             {"tier_label": "Member", "price_gbp": 140, "currency": "GBP"},
             {"tier_label": "Student", "price_gbp": 50, "currency": "GBP"}]
    assert len(fr.check_grid(tiers)) == 3
    tiers[1]["early_bird_deadline"] = "2027-01-31"           # a different timeframe is not a conflict
    assert fr.check_grid(tiers) == []


def test_reason_codes_are_unique_snake_case():
    assert len(set(fr.FEE_REASON_CODES)) == len(fr.FEE_REASON_CODES)
    assert all(c == c.lower() and " " not in c for c in fr.FEE_REASON_CODES)
