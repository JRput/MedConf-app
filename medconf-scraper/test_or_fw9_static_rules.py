"""OR-FW9: three false positives of the STATIC fee rules (data_contract.tier_static_reason + fee_rules) that would remove
genuine stored ticket prices - in tools/cleanup_stored_junk.py (static rules only) and at the data-contract switch-on.

1. fee_other_edition on a RATE DEADLINE ("Advance (from 21 December 2026)" on a 2027 event, "Early Bird 21st December 2026
   midnight") or a membership-seniority date ("Emeritus Members 1 (all who joined before 1/1/2015)"). A genuine other
   edition ("June 2025 Course", "A TCT 2026 Special Offer") and a "deadline" AFTER the event's start (ACPGBI #1969
   "Late Registration 16 June 2027" on a row dated 2026-12-11) stay refused.
2. fee_hotel on a registration that EXCLUDES accommodation ("In-person: no accommodation") or is the hotel-block discounted
   registration rate (IDWeek). Real hotel / residential rows stay refused.
3. fee_label_not_ticket on a STORED tier whose label is only a VAT / "all fees" / "covers all programme fees" scope
   sentence: not proof the price is wrong -> kept. A NEW tier with such a label stays refused. Basket lines, km bands and
   discount notes stay refused.

Labels are verbatim from the stored rows (reports/accuracy/switchon_preflight/junk_dry.json; conference rows read 2026-12-11).
"""
from __future__ import annotations

import pytest

import data_contract as dc
import fee_rules
from evidence import EvidenceText as E


def ctx(sid=None, corpus=(), **kw):
    return dc.ContractContext(sid, "tool:test", today="2026-12-11", corpus=list(corpus), **kw)


def tier(label, amount, cur="USD", **kw):
    return {"tier_label": label, "price_gbp": amount, "currency": cur, **kw}


def conf(cid, name, start, end, event_type="conference"):
    return {"id": cid, "conference_name": name, "start_date": start, "end_date": end, "event_type": event_type}


HIMSS = conf(4221, "HIMSS Global Health Conference & Exhibition 2027", "2027-04-05", "2027-04-08")
BSACI = conf(3548, "BSACI Global Allergy Online Symposium 2027", "2027-01-22", "2027-01-22")
ASH_NA = conf(3431, "Highlights of ASH in North America 2027 (Chicago)", "2027-01-15", "2027-01-16")
ASH_AP = conf(3435, "Highlights of ASH in Asia-Pacific 2027", "2027-02-12", "2027-02-13")
ACPGBI = conf(1969, "4th International Conference on Advances in Gastroenterology and Hepatology", "2026-12-11", "2026-12-11")
BAPRAS = conf(2763, "MY Plastic Surgery Course Essential Plastic Surgery Skills for Residents", "2027-06-17", "2027-06-18", "course")
TCT = conf(2943, "TCT 2027", "2027-10-18", "2027-10-21")
THT = conf(2944, "THT 2028", "2028-03-06", "2028-03-08")
ESE = conf(3994, "41st ESE Postgraduate Training Course - Porto, Portugal 2027", "2027-01-28", "2027-01-31", "course")
IDWEEK = conf(2228, "IDWeek 2027", "2027-10-06", "2027-10-09")
RCSED = conf(4065, "FUTURE LEADERS PROGRAMME FOR SURGEONS AND DENTISTS (FLP)", None, None, "course")
BMFMS = conf(4089, "The Patient Safety Incident Response Framework in Maternity Services", "2027-02-10", "2027-02-10")
ESTRO = conf(4313, "ESTRO IMPACT 2027", "2027-12-05", "2027-12-06")
CROWNE = conf(3209, "41st Congress of the Hellenic Society of Intraocular Implant and Refractive Surgery", "2027-03-04", "2027-03-06")
CARDIO = conf(3324, "9th International Conference Cardiology & Cardiovascular Diseases", "2027-04-09", "2027-04-10")
BAUS = conf(3886, "Core Urology Course 2027", "2027-01-12", "2027-01-15", "course")
BAUS2 = conf(3887, "FRCS Urol Revision Course Part 2 (March)", "2027-03-01", "2027-03-05", "course")
RCOG = conf(3945, "RCOG Scottish Senior Staff Conference", "2027-01-29", "2027-01-30")
ESMO = conf(1043, "ESMO Advanced Course on the Evolving Role of Radiotherapy", "2027-03-01", "2027-03-02", "course")
WGO = conf(1968, "16th World Gastroenterology, IBD, Hepatology Conference", "2027-03-01", "2027-03-02")


def static(t, c):
    return dc.tier_static_reason(t, c, ctx(c.get("id")))


# ---------------------------------------------------------------- 1. rate deadlines / membership seniority

HIMSS_LABELS = [
    "Conference Plus Pass · HIMSS Members · Advance (from 21 December 2026)",
    "Conference Plus Pass · Non-Members · Advance (from 21 December 2026)",
    "Conference Plus Pass · Government · Advance (from 21 December 2026)",
    "Executive Plus Pass · Qualified Providers · HIMSS Members · Advance (from 21 December 2026)",
    "Executive Plus Pass · Qualified Providers · Non-Members · Advance (from 21 December 2026)",
    "Executive Plus Pass · Qualified Providers · Government · Advance (from 21 December 2026)",
    "Conference Pass · General Admission · HIMSS Members · Advance (from 21 December 2026)",
    "Conference Pass · General Admission · Non-Members · Advance (from 21 December 2026)",
    "Conference Pass · General Admission · Government · Advance (from 21 December 2026)",
    "Preconference Only · Advance (from 21 December 2026)",
]


@pytest.mark.parametrize("label", HIMSS_LABELS)
def test_himss_advance_from_date_is_a_rate_window_not_an_edition(label):
    assert static(tier(label, 1495), HIMSS) is None
    ok, code, _ = fee_rules.label_verdict(label, event_years=fee_rules.event_years_of(HIMSS),
                                          event_start=fee_rules.event_start_of(HIMSS))
    assert code != fee_rules.FEE_OTHER_EDITION


BSACI_LABELS = [
    "Registration fees: · BSACI Member · Early Bird 21st December 2026 midnight",
    "Registration fees: · BSACI non-member · Early Bird 21st December 2026 midnight",
    "Registration fees: · Partnership Member (AAAAI, WAO, EAACI, DGAKI) · Early Bird 21st December 2026 midnight",
]


@pytest.mark.parametrize("label", BSACI_LABELS)
def test_bsaci_early_bird_deadline_is_a_rate_window(label):
    assert static(tier(label, 65, "GBP"), BSACI) is None


ASH_LABELS = [
    ("Registration · Emeritus Members 1 (all who joined before 1/1/2015) · Advance", 0),
    ("Registration · Emeritus Members 1 (all who joined before 1/1/2015) · Late/Onsite", 0),
    ("Registration · Emeritus Members 2 (all who joined after 1/1/2015) · Advance", 200),
    ("Registration · Emeritus Members 2 (all who joined after 1/1/2015) · Late/Onsite", 225),
]


@pytest.mark.parametrize("label,amount", ASH_LABELS)
@pytest.mark.parametrize("row", [ASH_NA, ASH_AP])
def test_ash_joined_before_after_is_membership_seniority(label, amount, row):
    assert static(tier(label, amount), row) is None


@pytest.mark.parametrize("label", [
    "Registration · Academic/Clinician · Late Registration 16 June 2027",
    "Registration · Virtual Pass · Late Registration 16 June 2027",
])
def test_acpgbi_late_deadline_after_the_stored_start_stays_refused(label):
    # the row is dated 2026-12-11: a "late registration" date six months AFTER it is no rate window of this row
    assert static(tier(label, 799), ACPGBI)[0] == fee_rules.FEE_OTHER_EDITION


@pytest.mark.parametrize("label,row", [
    ("Registration Fees · June 2025 Course · Early bird", BAPRAS),
    ("Registration Fees · June 2025 Course · After early bird", BAPRAS),
    ("A TCT 2026 Special Offer Take advantage of this", TCT),
    ("A TCT 2026 Special Offer Take advantage of this", THT),
])
def test_genuine_other_editions_stay_refused(label, row):
    assert static(tier(label, 500, "GBP"), row)[0] == fee_rules.FEE_OTHER_EDITION


@pytest.mark.parametrize("label", [
    "Member · Early bird (until 31 December 2024)",          # far before the 2027 event: another edition's window
    "Member · Advance (from 21 December 2024)",
    "Member · Early Bird 21st December 2028 midnight",       # after the event
    "Member · 2025 rates",
    "Delegate 2026",                                         # a bare year is never a deadline
])
def test_rate_window_is_bounded_by_the_event_start(label):
    assert static(tier(label, 100), HIMSS)[0] == fee_rules.FEE_OTHER_EDITION


def test_rate_window_without_a_start_keeps_the_year_rule():
    row = conf(1, "Some Meeting", None, None)
    assert static(tier("Member · Advance (from 21 December 2026)", 100), row) is None   # no years known: nothing to compare


def test_numeric_date_both_readings_must_be_in_the_window():
    row = conf(7, "Summer Meeting 2027", "2027-06-01", "2027-06-02")      # window opens 548 days earlier: 2025-11-30
    assert static(tier("Member · Early bird 12/12/2025", 100), row) is None
    assert static(tier("Member · Early bird 15/1/2027", 100), row) is None          # only one valid reading: 15 Jan 2027
    # 1 Dec 2025 or 12 Jan 2025? both readings must fall inside the window; 12 Jan 2025 is too early
    assert static(tier("Member · Early bird 1/12/2025", 100), row)[0] == fee_rules.FEE_OTHER_EDITION


def test_scan_ticket_amounts_uses_the_rate_window():
    text = "Registration fees\nBSACI Member Early Bird 21st December 2026 midnight £65"
    kept, rejected = fee_rules.scan_ticket_amounts(text, conf=BSACI)
    assert [t["price_gbp"] for t in kept] == [65.0], rejected


# ---------------------------------------------------------------- 2. registration qualifiers that name a hotel

ESE_LABELS = [
    "In-person: no accommodation · ESE member · Before Early Bird deadline",
    "In-person: no accommodation · ESE member · After Early Bird deadline",
    "In-person: no accommodation · ESE member reduced rates · Before Early Bird deadline",
    "In-person: no accommodation · Non-member · After Early Bird deadline",
]


@pytest.mark.parametrize("label", ESE_LABELS)
def test_ese_registration_without_accommodation_is_a_ticket(label):
    assert static(tier(label, 265, "EUR"), ESE) is None


IDWEEK_LABELS = [
    "Registration · Member · Advance (Before August 1) · Hotel-block discount",
    "Registration · Member · Regular (Aug 1 - Sep 18) · Hotel-block discount",
    "Registration · Member Trainee · Onsite (Sep 19 - Nov 30) · Hotel-block discount",
    "Registration · Nonmember · Advance (Before August 1) · Hotel-block discount",
    "Registration · Nonmember Trainee · Regular (Aug 1 - Sep 18) · Hotel-block discount",
]


@pytest.mark.parametrize("label", IDWEEK_LABELS)
def test_idweek_hotel_block_discounted_registration_is_a_ticket(label):
    assert static(tier(label, 850), IDWEEK) is None


@pytest.mark.parametrize("label,row", [
    ("Accommodation · Friday 29 January 2027", RCOG),
    ("Accommodation (Optional) Room Type Single", CARDIO),
    ("night Double", CARDIO),
    ("REGISTRATION · CROWNE PLAZA HOTEL", CROWNE),
    ("Registration · BAUS Member - 3 night Accommodation", BAUS),
    ("Registration · Non-Member - 4 night Accommodation", BAUS),
    ("Registration · Member - 5 Night Accommodation", BAUS2),
    ("Hotel-block discount", IDWEEK),                       # no registration category beside it
    ("Hotel block rate · Single room", IDWEEK),
    ("No accommodation · Hotel room · Single", ESE),        # the negation covers its own phrase only
    ("Registration with accommodation · Member", ESE),
    ("Member · without accommodation · Gala dinner", ESE),
])
def test_hotel_and_residential_rows_stay_refused(label, row):
    why = static(tier(label, 150, "GBP"), row)
    assert why is not None and why[0] in (fee_rules.FEE_HOTEL, fee_rules.FEE_SOCIAL, fee_rules.FEE_LABEL_NOT_TICKET), why


# ---------------------------------------------------------------- 3. VAT / fee-scope sentence as a stored label

VAT_STORED = [
    (tier("including VAT. This covers all programme fees, learning materials and day-delegate hospitality. "
          "It does not cover travel", 4260, "GBP"), RCSED),
    (tier("Prices in brackets include VAT)", 594, "GBP"), BMFMS),
    (tier("All fees are in euros and include Danish VAT (25%).", 490, "EUR"), ESTRO),
]


@pytest.mark.parametrize("t,row", VAT_STORED)
def test_stored_tier_with_a_vat_scope_label_is_not_removed(t, row):
    assert static(t, row) is None


@pytest.mark.parametrize("t,row", VAT_STORED)
def test_new_tier_with_a_vat_scope_label_stays_refused(t, row):
    amount = f"{t['price_gbp']:,.0f}"
    sym = {"GBP": "£", "EUR": "€"}[t["currency"]]
    page = E("https://example.org/event", "own_page", "page", f"Registration fees\n{t['tier_label']} {sym}{amount}\n")
    v = dc.check_tiers([dict(t)], row, ctx(row.get("id"), corpus=[page]))
    assert not v.kept
    assert v.rejected[0][1] in (fee_rules.FEE_LABEL_NOT_TICKET, dc.FEE_NO_EVIDENCE), v.rejected


@pytest.mark.parametrize("t,row", [
    (tier("Subtotal", 30), WGO),
    (tier("Total", 32), WGO),
    (tier("VAT", 120, "GBP"), BMFMS),
    (tier("101 > 399 km", 150, "EUR"), ESMO),
    (tier("Up to 100 km", 100, "EUR"), ESMO),
    (tier("Note: Current Datathon participants are eligible for an additional €100 discount on all fees", 100, "EUR"), ESTRO),
    (tier("All prices include VAT and a 10% discount", 50, "EUR"), ESTRO),
    (tier("All fees include VAT · Gala dinner", 90, "EUR"), ESTRO),
])
def test_true_non_tickets_stay_removed(t, row):
    assert static(t, row) is not None


def test_contract_version():
    assert dc.CONTRACT_VERSION == "2026-12-11.7"


# owner review 2026-12-11: "stand-alone" is a registration qualifier, not an exhibition stand (PCR #3415's only tiers)
PCR = conf(3415, "PCR Innovators Day", "2027-05-18", "2027-05-18")


@pytest.mark.parametrize("label", [
    "Registration · Innovators Day stand-alone · Physicians, Fellows, NAPs · Early",
    "Registration · Standalone day pass · Delegate",
])
def test_red_stand_alone_is_not_an_exhibition_stand(label):
    assert static(tier(label, 675, "EUR"), PCR) is None


@pytest.mark.parametrize("label", ["Exhibition stand · 3x3m", "Stand space · Shell scheme", "Exhibitor stands"])
def test_guard_exhibition_stands_still_refused(label):
    assert static(tier(label, 2500, "EUR"), PCR)[0] == fee_rules.FEE_SPONSOR
