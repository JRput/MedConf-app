"""VP1 (owner 2026-12-11): fee tables read cell by cell with each cell's own currency; a multi-price line becomes one tier
per price with its qualifier (RCPsych #1752); a sentence label over a REAL fee line keeps the price under a short ticket
label (#4028, RCSEd WADE #1519/#1520, BSH #4060/#4061) - only amounts that are not fees stay refused. Real live lines
(evidence_text of the stored tiers, read-only select 2026-12-12). No network, no database.
"""
from __future__ import annotations

import os
from datetime import date

import data_contract as dc
import evidence
import fee_rules
from evidence import EvidenceText as E
from extractors.pricing_tables import parse_pricing_tables

HERE = os.path.dirname(__file__)
TODAY = date(2026, 12, 12)

RCPSYCH_1752 = [
    ("Evening lecture fee", "£65"),
    ("Non-member/allied health professional fee", "£200 (1-day), £400 (2-day), £445 (whole event)"),
    ("Consultant member fee", "£175 (1-day), £350 (2-day), £395 (whole event)"),
    ("Residents in Higher Training/SAS Psychiatrist/Affiliate Members fee", "£165 (1-day), £330 (2-day), £375 (whole event)"),
    ("Residents in Core Training/Subsided/Retired Members fee", "£150 (1-day), £300 (2-day), £345 (whole event)"),
    ("Medical Students/Foundation Doctor Associate fee", "£80 (1-day), £160 (2-day), £205 (whole event)"),
]
RCPSYCH_PAGE = "Faculty of Medical Psychotherapy Annual Conference 2027\nFees\n" + "\n".join(
    f"{a}\t{b}" for a, b in RCPSYCH_1752)
CONF_1752 = {"id": 1752, "source_id": 27, "conference_name": "Faculty of Medical Psychotherapy Annual Conference 2027",
             "start_date": "2027-04-14", "end_date": "2027-04-15",
             "source_url": "https://www.rcpsych.ac.uk/events/conferences/detail/2027/04/14/x"}

LABEL_4028 = "To attend this course, there is a registration fee of"
PAGE_4028 = ("European Board of Hand Surgery (EBHS) Diploma Preparation Course\nIt will be running on the afternoon before "
             "the BSSH Instructional Course\nTo attend this course, there is a registration fee of £100. Register here\n"
             "Programme - European Board of Hand Surgery (EBHS)")
CONF_4028 = {"id": 4028, "source_id": 116, "conference_name": "European Board of Hand Surgery (EBHS) Diploma Preparation Course",
             "start_date": "2027-03-10", "end_date": "2027-03-10", "source_url": "https://www.bssh.ac.uk/about/events/4913/x"}

LABEL_WADE = ("For those booking the full WADE Series, a discounted rate of for Surgical Anatomy of the Limbs is available on "
              "request.")
PAGE_WADE = ("Surgical Anatomy of the Limbs: A Study Day (MRCS Level - Wade) (Online)\nHow much will this course cost?\n"
             "Costs £95.00 Course Fee\nFor those booking the full WADE Series, a discounted rate of £85.00 for Surgical "
             "Anatomy of the Limbs is available on request. Please contact us.")
CONF_WADE = {"id": 1519, "source_id": 28, "conference_name": "Surgical Anatomy of the Limbs: A Study Day (MRCS Level - Wade)",
             "start_date": "2027-02-06", "end_date": "2027-02-06",
             "source_url": "https://services.rcsed.ac.uk/events-courses/surgical-anatomy-of-the-limbs-a-study-day-mrcs-level-wade/"}

BSH_LABEL = ("Join us for a clinically focused and highly interactive study day dedicated to the management of complex MPN "
             "(myeloproliferative neoplasm) cases. The programme will include: Management of challenging")


def ctx(sid, page, url):
    return dc.ContractContext(sid, "scraper", today=TODAY, corpus=[E(url, "own_page", "page", page)])


def tier(label, price, cur="GBP", **kw):
    return {"tier_label": label, "price_gbp": price, "currency": cur, **kw}


# ---------------------------------------------------------------- (1) tables cell by cell
def test_iusti_table_unchanged_and_all_eur():
    tiers = parse_pricing_tables(open(os.path.join(HERE, "fixtures", "iusti_2026_fees.html")).read(), default_currency="")
    assert len(tiers) == 48 and {t["currency"] for t in tiers} == {"EUR"}
    member = [t["price_gbp"] for t in tiers if t["tier_label"].startswith("Registration Fees · IUSTI Member ·")]
    assert member == [550.0, 600.0, 700.0]


def test_each_cell_keeps_its_own_currency():
    html = ("<h3>Registration fees (EUR)</h3><table><tr><th>Category</th><th>Early</th><th>Late</th></tr>"
            "<tr><td>Delegate</td><td>130€</td><td>250 €</td></tr>"
            "<tr><td>UK trainee</td><td>£50</td><td>£80</td></tr></table>")
    got = [(t["tier_label"].split(" · ", 1)[1], t["price_gbp"], t["currency"]) for t in parse_pricing_tables(html)]
    assert got == [("Delegate · Early", 130.0, "EUR"), ("Delegate · Late", 250.0, "EUR"),
                   ("UK trainee · Early", 50.0, "GBP"), ("UK trainee · Late", 80.0, "GBP")]


def test_a_bare_dollar_cell_takes_the_tables_named_dollar():
    html = "<h3>Registration fees (AUD)</h3><table><tr><td>Delegate</td><td>$500</td></tr></table>"
    assert [(t["price_gbp"], t["currency"]) for t in parse_pricing_tables(html)] == [(500.0, "AUD")]


def test_iusti_sweep_never_labels_a_price_with_a_cut_off_header():
    """The page sweep read only the last three of IUSTI's four header names for its later rows and stored 1200 EUR as
    'REGULAR'. A header the window cut off is unreadable now: no row of that grid gets a column label."""
    text = evidence.text_from_html(open(os.path.join(HERE, "fixtures", "iusti_2026_fees.html")).read())
    kept, _rej = fee_rules.scan_ticket_amounts(text)
    assert not [t for t in kept if " · " in t["tier_label"]]


# ---------------------------------------------------------------- (4) multi-price lines
def test_split_multi_price_reads_each_qualifier():
    sp = fee_rules.split_multi_price("£175 (1-day), £350 (2-day), £395 (whole event)")
    assert [(m.amount, q) for m, q in sp] == [(175.0, "1 day"), (350.0, "2 days"), (395.0, "Whole event")]
    sp = fee_rules.split_multi_price("£50 (1 day) or £90 (2 days)")
    assert [(m.amount, q) for m, q in sp] == [(50.0, "1 day"), (90.0, "2 days")]
    for t in ("£100", "£250 members £300 non-members", "£200 early bird until 1 May, £300 thereafter",
              "£100 (members), €120 (non-members)", "£100 (x), £120 (x)"):
        assert fee_rules.split_multi_price(t) is None, t


def test_rcpsych_1752_fee_cells_give_one_tier_per_price():
    from extractors.rcpsych import RCPsychExtractor

    class _Page:
        def evaluate(self, _js):
            return [{"label": a, "priceText": b} for a, b in RCPSYCH_1752]

    tiers = RCPsychExtractor._extract_pricing(object.__new__(RCPsychExtractor), _Page())
    got = [(t["tier_label"], t["price_gbp"]) for t in tiers]
    assert ("Evening lecture fee", 65.0) in got
    assert [g for g in got if g[0].startswith("Consultant member fee")] == [
        ("Consultant member fee · 1 day", 175.0), ("Consultant member fee · 2 days", 350.0),
        ("Consultant member fee · Whole event", 395.0)]
    assert len(got) == 16 and all("£" not in lab for lab, _p in got)
    out = dc.check_tiers(tiers, CONF_1752, ctx(27, RCPSYCH_PAGE, CONF_1752["source_url"]))
    assert len(out.kept) == 16, out.rejected


def test_rcpsych_slash_cells_keep_their_old_labels():
    from extractors.rcpsych import RCPsychExtractor

    class _Page:
        def evaluate(self, _js):
            return [{"label": "Delegate", "priceText": "£490 whole event/£265 per single day"}]

    tiers = RCPsychExtractor._extract_pricing(object.__new__(RCPsychExtractor), _Page())
    assert [(t["tier_label"], t["price_gbp"]) for t in tiers] == [("Delegate · whole event", 490.0),
                                                                  ("Delegate · per single day", 265.0)]


def test_page_sweep_splits_the_1752_line():
    kept, _rej = fee_rules.scan_ticket_amounts(RCPSYCH_PAGE, conf=CONF_1752)
    got = [(t["tier_label"], t["price_gbp"]) for t in kept if t["tier_label"].startswith("Consultant member fee")]
    assert got == [("Consultant member fee · 1 day", 175.0), ("Consultant member fee · 2 days", 350.0),
                   ("Consultant member fee · Whole event", 395.0)]


# ---------------------------------------------------------------- (3) sentence labels over real fee lines
def test_sentence_ticket_label_reads_the_fee_phrase():
    stl = fee_rules.sentence_ticket_label
    assert stl("To attend this course, there is a registration fee of £100. Register here", 100) == "Registration fee"
    assert stl("A £25 registration fee will apply to help cover costs.", 25) == "Registration fee"
    assert stl(PAGE_WADE, 85) == "Full WADE Series booking · Discounted rate"
    assert stl("Costs £95.00 Course Fee", 95) == "Course fee"
    assert stl("... to arrange the £70 second-day rate.", 70) == "Second-day rate"


def test_sentence_ticket_label_refuses_amounts_that_are_not_fees():
    stl = fee_rules.sentence_ticket_label
    for text, amount in (("Local authorities in England spent a record £14.7bn on children's services", 14.7),
                         ("The conference raised £5,000 in fees for charity.", 5000),
                         ("Hotel rooms are available at a special rate of £120 per night.", 120),
                         ("A deposit of £50 is required to hold your place.", 50),
                         ("Conference dinner tickets cost £60 each.", 60),
                         ("Parking is £25 per day at the hospital.", 25),
                         ("Travel grants of £300 are available to trainees.", 300),
                         ("Over £25 million has been invested in the unit.", 25),
                         # RCGP #1770 / #1655 live evidence: a no-show penalty is no ticket price
                         ("There will however be a £30 non-attendance fee in the event that you do not attend on the day",
                          30),
                         ("There will be a £10 fee in the event of non-attendance or cancellation within 7 working days",
                          10),
                         ("A £40 no-show fee will be charged.", 40)):
        assert stl(text, amount) is None, text


def test_4028_registration_fee_kept_with_a_short_label():
    out = dc.check_tiers([tier(LABEL_4028, 100.0)], CONF_4028, ctx(116, PAGE_4028, CONF_4028["source_url"]))
    assert [(k["tier_label"], k["price_gbp"]) for k in out.kept] == [("Registration fee", 100.0)]
    ev = ("e. It will be running on the afternoon before the BSSH Instructional Course To attend this course, there is a "
          "registration fee of £100. Register here Programme - European Board of Hand Surgery (EBHS)")
    assert dc.tier_static_reason(tier(LABEL_4028, 100.0, evidence_text=ev), CONF_4028, ctx(116, "", "x")) is None


def test_wade_discount_kept_with_a_short_label():
    out = dc.check_tiers([tier("Course Fee", 95.0), tier(LABEL_WADE, 85.0)], CONF_WADE,
                         ctx(28, PAGE_WADE, CONF_WADE["source_url"]))
    assert [(k["tier_label"], k["price_gbp"]) for k in out.kept] == [
        ("Course Fee", 95.0), ("Full WADE Series booking · Discounted rate", 85.0)]
    ev = ("to visualise the limbs in three dimensions. Costs £95.00 Course Fee For those booking the full WADE Series, a "
          "discounted rate of £85.00 for Surgical Anatomy of the Limbs is available on request. Pleas")
    assert dc.tier_static_reason(tier(LABEL_WADE, 85.0, evidence_text=ev), CONF_WADE, ctx(28, "", "x")) is None


def test_bsh_study_day_fee_comes_back_under_a_short_label():
    conf = {"id": 4060, "source_id": 58, "conference_name": "UCLH: Challenges in MPN - Medical",
            "start_date": "2027-02-01", "end_date": "2027-02-01", "source_url": "https://b-s-h.org.uk/x"}
    page = (f"UCLH: Challenges in MPN - Medical\n{BSH_LABEL}\nWe look forward to welcoming you for what promises to be "
            "an informative, practical and engaging day. A £25 registration fee will apply to help cover costs. Lunch "
            "and refreshments will be provided.")
    out = dc.check_tiers([tier(BSH_LABEL, 25.0)], conf, ctx(58, page, conf["source_url"]))
    assert [(k["tier_label"], k["price_gbp"]) for k in out.kept] == [("Registration fee", 25.0)]


def test_sentence_labels_over_non_fee_amounts_stay_refused():
    conf = dict(CONF_4028)
    for line, amount in (("Hotel rooms near the venue are available at a special rate of £120 per night.", 120.0),
                         ("A deposit of £50 is required when you book this course with us today.", 50.0),
                         ("Local authorities in England spent a record £14.7bn on children's services.", 14.7)):
        label = "If you would like to stay overnight, there is a lot of choice and we have arranged this for you"
        page = f"{conf['conference_name']}\nRegistration\n{line}"
        out = dc.check_tiers([tier(label, amount)], conf, ctx(116, page, conf["source_url"]))
        assert not out.kept, line
        why = dc.tier_static_reason(tier(label, amount, evidence_text=line), conf, ctx(116, "", "x"))
        assert why and why[0] in (fee_rules.FEE_LABEL_SENTENCE, fee_rules.FEE_NARRATIVE_AMOUNT), line
