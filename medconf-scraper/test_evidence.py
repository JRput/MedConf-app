"""Tests for evidence.py (Brief F3 "show the evidence"). Fixtures: test_fixtures/contract/ (trimmed public
organiser pages fetched 2026-12-08, no personal data)."""
import os
from datetime import date

import pytest

import evidence as ev
from evidence import EvidenceText as E

F = os.path.join(os.path.dirname(__file__), "test_fixtures", "contract")


def page(name, identity="own_page", kind="page", url=None):
    with open(os.path.join(F, name), encoding="utf-8") as fh:
        return E(url or f"https://example.org/{name}", identity, kind, fh.read())


# ---- date formats real pages use -------------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    ("12 January 2027", [(2027, 1, 12)]),
    ("12 Jan 2027", [(2027, 1, 12)]),
    ("12th January", [(None, 1, 12)]),
    ("January 12, 2027", [(2027, 1, 12)]),
    ("Jan. 12 2027", [(2027, 1, 12)]),
    ("2027-01-12", [(2027, 1, 12)]),
    ("12-Jan-2027", [(2027, 1, 12)]),
    ("12–13 January 2027", [(2027, 1, 12), (2027, 1, 13)]),
    ("Wednesday 3rd to Friday 5th March 2027", [(2027, 3, 3), (2027, 3, 5)]),        # BTOG 1628
    ("12 January – 14 February 2027", [(2027, 1, 12), (2027, 2, 14)]),
    ("February 28-March 3, 2027", [(2027, 2, 28), (2027, 3, 3)]),                    # AACR IO
    ("on 12 and 13 January 2027", [(2027, 1, 12), (2027, 1, 13)]),                   # RCGP 1654 description
    ("Thu, 10 Jun 2027, 09:00", [(2027, 6, 10)]),                                    # ATOM 1934
    ("Tuesday, January 19, 2027", [(2027, 1, 19)]),
])
def test_scan_dates_formats(text, expected):
    got = sorted((y, m, d) for y, m, d, _s, _e in ev.scan_dates(text))
    assert got == sorted(expected)


def test_scan_dates_numeric_both_orders_and_two_digit_year():
    got = {(y, m, d) for y, m, d, _s, _e in ev.scan_dates("12/01/2027")}
    assert got == {(2027, 1, 12), (2027, 12, 1)}
    got = {(y, m, d) for y, m, d, _s, _e in ev.scan_dates("Deadline 12.01.27")}
    assert (2027, 1, 12) in got


def test_scan_dates_ignores_times_and_codes():
    assert ev.scan_dates("Registration Drop-in 18:00 – 20:00") == []
    assert ev.scan_dates("Company Number: 9816385") == []


# ---- helpers ------------------------------------------------------------------------------

def test_fold_keeps_length_and_strips_accents():
    t = "Kraków, Lincoln’s Inn Fields"
    f = ev.fold(t)
    assert len(f) == len(t) and f.startswith("krakow ") and "lincoln s inn fields" in f


def test_text_from_html_lines_and_no_script():
    html = "<h2>Fees</h2><script>var x=1</script><table><tr><td>Member</td><td>£120</td></tr></table><p>A</p>"
    t = ev.text_from_html(html)
    assert "var x" not in t and "Fees" in t and "Member\t£120" in t.replace(" \t", "\t")


# ---- places -------------------------------------------------------------------------------

ATOM_DATES = ["2027-06-10", "2027-06-11"]


def test_atom_footer_address_is_not_evidence_for_venue_or_city():
    """ATOM 1934: the stored RCR address / London sit only in the page footer, with no location label."""
    corpus = [page("atom_1934_page.txt")]
    assert ev.find("venue_name", "Royal College of Radiologists, 63 Lincoln's Inn Fields", corpus, event_dates=ATOM_DATES) is None
    assert ev.find("city", "London", corpus, event_dates=ATOM_DATES) is None


def test_atom_real_place_is_evidenced_next_to_its_label():
    e = ev.find("city", "Bristol", [page("atom_1934_page.txt")], event_dates=ATOM_DATES)
    assert e is not None and e.label.lower().startswith("location") and "Bristol" in e.snippet
    assert len(e.snippet) <= ev.SNIPPET_MAX and e.identity == "own_page"


def test_venue_in_header_block_next_to_event_dates():
    """AACR IO 2027: "February 28-March 3, 2027 / JW Marriott Los Angeles L.A. Live" - no 'venue' word,
    but the venue sits next to the event's own dates (title / dates / venue header)."""
    corpus = [page("aacr_io_2027_page.txt")]
    e = ev.find("venue_name", "JW Marriott Los Angeles L.A. Live", corpus, event_dates=["2027-02-28", "2027-03-03"])
    assert e is not None and e.label == "2027-02-28"
    assert ev.find("venue_name", "JW Marriott Los Angeles L.A. Live", corpus, event_dates=[]) is None


def test_linc_city_contradicting_page_has_no_evidence():
    """LINC 3319: stored city Liverpool; the page says Leipzig, Germany."""
    corpus = [page("linc_3319_page.txt")]
    assert ev.find("city", "Liverpool", corpus, event_dates=["2027-01-26"]) is None
    assert ev.find("city", "Leipzig", corpus, event_dates=["2027-01-26"]) is not None


def test_city_next_to_evidenced_venue():
    corpus = [E("u", "own_page", "page", "Our partners\nHilton Metropole\nBirmingham\nContact")]
    assert ev.find("city", "Birmingham", corpus) is None
    assert ev.find("city", "Birmingham", corpus, near=["Hilton Metropole"]) is not None


# ---- dates --------------------------------------------------------------------------------

def test_registration_deadline_next_to_label():
    corpus = [page("aacr_io_2027_page.txt")]
    e = ev.find("registration_deadline", "2027-01-19", corpus)
    assert e is not None and "January 19, 2027" in e.snippet


def test_aacr_sitewide_abstract_deadline_not_on_event_page():
    for name in ("aacr_io_2027_page.txt", "aacr_eoc_2027_page.txt"):
        assert ev.find("abstract_deadline", "2026-12-07", [page(name)]) is None


def test_date_needs_its_own_label():
    corpus = [E("u", "own_page", "page", "Early registration until:\n\n14 Oct 2026\n\nThe congress runs 14-16 December 2026.")]
    assert ev.find("early_bird_deadline", "2026-10-14", corpus) is not None
    assert ev.find("abstract_deadline", "2026-10-14", corpus) is None


# ---- money --------------------------------------------------------------------------------

def test_amount_next_to_its_label_on_separate_lines():
    corpus = [page("btog_1628_page.txt")]
    e = ev.find("fee", 600, corpus, label_hint="Full rate", currency="GBP")
    assert e is not None and e.match == "amount" and "£600" in e.snippet


def test_distinctive_label_word_must_match():
    """'Non-profit and patient group rate' must not be evidenced by the concessionary £330 line."""
    corpus = [page("btog_1628_page.txt")]
    hits = ev.find_all("fee", 330, corpus, label_hint="Non-profit and patient group rate", currency="GBP")
    assert hits and all("Non-profit" in h.snippet for h in hits)
    assert "Non-profit" in hits[0].source_text[hits[0].pos - 40: hits[0].pos]


def test_grid_row_label_must_be_on_the_row():
    """ESMO IO 883: EUR 495 stored under the header cell 'Registration fee' (row shift) is not evidenced;
    under its own row header 'ESMO Member' it is."""
    corpus = [page("esmo_io_2026_registration.txt", identity="strong", kind="subpage")]
    assert ev.find("fee", 495, corpus, label_hint="Registration fee — Early registration", currency="EUR") is None
    assert ev.find("fee", 495, corpus, label_hint="ESMO Member · Early registration", currency="EUR") is not None
    assert ev.find("fee", 780, corpus, label_hint="ESMO Member Industry · Early registration", currency="EUR") is not None


def test_currency_must_match():
    corpus = [E("u", "own_page", "page", "Delegate fee: €250")]
    assert ev.find("fee", 250, corpus, label_hint="Delegate", currency="EUR") is not None
    assert ev.find("fee", 250, corpus, label_hint="Delegate", currency="GBP") is None


def test_generic_label_single_price_rcgp_1654():
    corpus = [page("rcgp_1654_page.txt")]
    e = ev.find("fee", 175, corpus, label_hint="Standard", currency="GBP")
    assert e is not None and "£175" in e.snippet


def test_free_needs_label():
    corpus = [E("u", "own_page", "page", "Registration fees\nMembers\tFree\nNon-members\t£50")]
    assert ev.find("fee", 0, corpus, label_hint="Members", currency="GBP").match == "free"
    assert ev.find("fee", 0, corpus, label_hint="Students", currency="GBP") is None


# ---- cpd ----------------------------------------------------------------------------------

def test_cpd_needs_unit_on_same_line():
    """ATOM: a 'CPD' nav tab followed by the date day '10' is not '10 CPD points'."""
    assert ev.find("cpd_points", 10, [page("atom_1934_page.txt")]) is None
    corpus = [E("u", "own_page", "page", "This course is approved for 6 CPD credits by the College.")]
    assert ev.find("cpd_points", 6, corpus).label.lower().startswith("cpd")


# ---- identity / structured / null ---------------------------------------------------------

def test_only_own_page_and_strong_count():
    text = "Venue: Hilton Glasgow"
    assert ev.find("venue_name", "Hilton Glasgow", [E("u", "weak", "subpage", text)]) is None
    assert ev.find("venue_name", "Hilton Glasgow", [E("u", "legacy", "page", text)]) is None
    assert ev.find("venue_name", "Hilton Glasgow", [E("u", "strong", "subpage", text)]) is not None
    assert ev.find("venue_name", "Hilton Glasgow", [{"url": "u", "identity": "own_page", "kind": "page", "text": text}])


def test_structured_text_needs_no_label():
    s = '{"venue": {"name": "ICC Wales"}, "price": "450", "currency": "GBP", "startDate": "2027-05-04"}'
    corpus = [E("https://x.org/wp-json/e/1", "own_page", "structured", s)]
    assert ev.find("venue_name", "ICC Wales", corpus).kind == "structured"
    assert ev.find("start_date", "2027-05-04", corpus) is not None
    assert ev.find("fee", 450, corpus, label_hint="Delegate", currency="GBP") is not None


def test_null_never_needs_evidence():
    assert ev.find("venue_name", None, [page("atom_1934_page.txt")]) is None
    assert ev.find_all("city", "", []) == []


def test_as_field_evidence_shape():
    e = ev.find("city", "Bristol", [page("atom_1934_page.txt")], event_dates=ATOM_DATES)
    fe = e.as_field_evidence("extractor", date(2026, 12, 8).isoformat())
    assert set(fe) == {"text", "url", "identity", "method", "at"} and len(fe["text"]) <= 200
