"""OR-TC (owner Q4, 2026-12-10): an event TITLE that says "Conference & Exhibition" is not an exhibitor section.

The fee rules read the word "exhibition" as an exhibitor / sponsor charge (FEE_SPONSOR on a label, an 'other' section on a
heading), so the delegate tickets of an event titled "... Conference & Exhibition" were refused or left unconfirmed. Real
exhibitor / sponsor headings and labels must still be refused.
"""
from __future__ import annotations

import fee_rules as fr

CONF = {"conference_name": "Global Health Conference & Exhibition 2027", "start_date": "2027-05-10", "end_date": "2027-05-12"}

# the page as text lines: the event title is the only heading above the ticket rows (no separate "Registration" heading)
TITLE_ONLY_PAGE = """Global Health Conference & Exhibition 2027
Standard delegate £450
Student delegate £150
"""

# a real exhibitor section on the same page: its rows must still be refused
EXHIBITOR_PAGE = """Global Health Conference & Exhibition 2027
Registration fees
Standard delegate £450
Exhibitor packages
Standard exhibition stand 3x3 m £4,500
"""


def test_title_phrase_is_not_a_sponsor_label():
    for lab in ("Annual Conference & Exhibition · Delegate", "Conference and Exhibition Delegate rate",
                "Congress & Exhibition 2027 · Member", "Exhibition & Conference · Non-member"):
        assert fr.deny_reason(lab) is None, lab
        ok, code, _ = fr.label_verdict(lab)
        assert ok, (lab, code)


def test_real_exhibitor_and_sponsor_labels_are_still_refused():
    for lab in ("Exhibitor packages", "Exhibition stand", "Exhibition space · 3x3", "Sponsorship", "Gold Package · Exhibitor",
                "Conference & Exhibition stands", "Conference & Exhibition packages", "Conference & Exhibition sponsorship",
                "Exhibition & Conference sponsorship", "Trade exhibition booth", "Exhibitor registration"):
        d = fr.deny_reason(lab)
        assert d and d[0] == fr.FEE_SPONSOR, (lab, d)


def test_title_heading_does_not_make_the_ticket_section_an_exhibitor_section():
    kept, rejected = fr.scan_ticket_amounts(TITLE_ONLY_PAGE, conf=CONF)
    assert {t["price_gbp"] for t in kept} == {450.0, 150.0}, (kept, rejected)
    assert not [r for r in rejected if r[1] == fr.FEE_NOT_TICKET_SECTION]


def test_section_of_skips_a_title_heading_and_keeps_real_exhibitor_headings():
    pos = TITLE_ONLY_PAGE.index("£450")
    assert fr.section_of(TITLE_ONLY_PAGE, pos)[0] is None          # not 'other'
    for heading in ("Exhibitor packages", "Exhibition stand", "Sponsorship", "Exhibition", "Conference & Exhibition stands"):
        page = f"{heading}\nStandard delegate £450\n"
        assert fr.section_of(page, page.index("£450"))[0] == "other", heading


def test_exhibitor_rows_on_the_same_page_are_refused_and_the_ticket_kept():
    kept, rejected = fr.scan_ticket_amounts(EXHIBITOR_PAGE, conf=CONF)
    assert {t["price_gbp"] for t in kept} == {450.0}, (kept, rejected)
    assert any(r[0]["price_gbp"] == 4500.0 for r in rejected)


def test_other_non_ticket_protections_unchanged_next_to_a_title_phrase():
    # the title phrase must not unlock hotels, dinners, refunds, deposits or travel grants
    for lab, code in (("Conference & Exhibition · Hotel room per night", fr.FEE_HOTEL),
                      ("Conference & Exhibition gala dinner", fr.FEE_SOCIAL),
                      ("Conference & Exhibition cancellation fee", fr.FEE_REFUND_ADMIN),
                      ("Conference & Exhibition deposit", fr.FEE_DEPOSIT),
                      ("Conference & Exhibition travel grant", fr.FEE_TRAVEL_GRANT)):
        d = fr.deny_reason(lab)
        assert d and d[0] == code, (lab, d)
