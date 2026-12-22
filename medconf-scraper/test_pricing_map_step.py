"""Pricing fix (Dec 2026): switch, map and shared pricing step. Offline: pages are inline HTML, fetch is a stub."""
import pytest

import pricing_switch
from extractors.pricing_map import PricingMap
from extractors.pricing_step import read_prices

FEES = """<html><body><h1>Annual Congress 2027</h1>
<h2>Accommodation</h2><table><tr><th>Hotel</th><th>Rate</th></tr><tr><td>Single room</td><td>£150</td></tr></table>
<div class="tabs"><button>Programme</button><button>Registration fees</button></div>
<div class="panel"><h2>Registration fees</h2>
<table><tr><th>Category</th><th>Early</th><th>Standard</th></tr>
<tr><td>Member</td><td>£300</td><td>£400</td></tr>
<tr><td>Non-member</td><td>£450</td><td>£550</td></tr>
<tr><td>Cancellation fee</td><td>£50</td><td>£50</td></tr></table></div>
</body></html>"""


def labels(res):
    return sorted((t["tier_label"], t["price_gbp"], t["currency"]) for t in res.tiers)


# ---- switch ----
@pytest.mark.parametrize("on,cmp,sid,exp_on,exp_cmp", [
    ("", "", 5, False, False), ("all", "", 5, True, False), ("5,7", "", 7, True, False),
    ("5", "5", 5, True, False), ("", "5", 5, False, True), ("x,5", "", 5, False, False)])
def test_switch(monkeypatch, on, cmp, sid, exp_on, exp_cmp):
    monkeypatch.setenv("PRICING_MAP_SOURCES", on)
    monkeypatch.setenv("PRICING_COMPARE_SOURCES", cmp)
    assert pricing_switch.pricing_map_on(sid) is exp_on
    assert pricing_switch.pricing_compare_on(sid) is exp_cmp


# ---- map validation ----
def test_map_validation():
    with pytest.raises(ValueError):
        PricingMap(location="somewhere")
    with pytest.raises(ValueError):
        PricingMap(location="tab")
    with pytest.raises(ValueError):
        PricingMap(location="subpage")
    PricingMap(location="none")


# ---- step ----
def test_none_is_complete_and_empty():
    res = read_prices(PricingMap(location="none"), FEES, "https://x.org/c")
    assert res.complete and res.tiers == []


def test_tab_section_and_ignore():
    pm = PricingMap(location="tab", section="Registration fees", ignore=("cancellation",))
    res = read_prices(pm, FEES, "https://x.org/c")
    assert res.complete
    got = labels(res)
    assert all("Single room" not in l for l, _, _ in got)          # hotel table above the section is not read
    assert all("Cancellation" not in l for l, _, _ in got)
    assert {p for _, p, _ in got} == {300, 400, 450, 550}
    assert all(t["evidence_url"] == "https://x.org/c" and t["evidence_identity"] == "own_page" for t in res.tiers)


def test_missing_section_is_incomplete():
    res = read_prices(PricingMap(location="tab", section="Fees 2027"), FEES, "https://x.org/c")
    assert not res.complete and res.tiers == []


def test_subpage_by_link_text():
    page = '<a href="/congress/fees">Fees</a><a href="https://other.org/fees">Fees elsewhere</a>'
    seen = []

    def fetch(u):
        seen.append(u)
        return FEES
    pm = PricingMap(location="subpage", link_texts=("Fees",), section="Registration fees", ignore=("cancellation",))
    res = read_prices(pm, page, "https://www.x.org/congress", fetch=fetch)
    assert seen == ["https://www.x.org/congress/fees"]
    assert res.complete and len(res.tiers) == 4
    assert all(t["evidence_identity"] == "strong" for t in res.tiers)
    assert res.pages and res.pages[0].url == "https://www.x.org/congress/fees"


def test_subpage_other_site_not_followed():
    pm = PricingMap(location="subpage", url_patterns=("https://tickets.example.com/x",))
    res = read_prices(pm, "<p>x</p>", "https://x.org/c", fetch=lambda u: pytest.fail("fetched"))
    assert not res.complete


def test_subpage_fetch_failure_is_incomplete():
    pm = PricingMap(location="subpage", url_patterns=("{url}/fees",))
    res = read_prices(pm, "<p>x</p>", "https://x.org/c/", fetch=lambda u: None)
    assert not res.complete and res.tiers == []


def test_not_yet_read_formats_are_incomplete():
    res = read_prices(PricingMap(location="pdf", link_texts=("Fees PDF",)), FEES, "https://x.org/c")
    assert not res.complete and res.tiers == []


def test_page_data_offers():
    html = ('<script type="application/ld+json">{"@type":"Event","name":"C","offers":['
            '{"name":"Delegate","price":"250","priceCurrency":"EUR"}]}</script>')
    res = read_prices(PricingMap(location="page_data"), html, "https://x.org/c")
    assert res.complete and labels(res) == [("Registration · Delegate", 250.0, "EUR")]


TABS = """<ul role="tablist"><li><button aria-controls="p1">Programme</button></li>
<li><button aria-controls="p2">Fees &amp; Registration</button></li><li><button aria-controls="p3">Accommodation</button></li></ul>
<div id="p1"><p>Day 1</p></div>
<div id="p2"><table><tr><th>Category</th><th>Fee</th></tr><tr><td>Delegate</td><td>£300</td></tr></table></div>
<div id="p3"><table><tr><th>Room</th><th>Rate</th></tr><tr><td>Single room</td><td>£150</td></tr></table></div>"""


def test_tab_reads_only_the_controlled_panel_and_decodes_entities():
    res = read_prices(PricingMap(location="tab", section="Fees & Registration"), TABS, "https://x.org/c")
    assert res.complete and {t["price_gbp"] for t in res.tiers} == {300}


def test_accordion_details():
    html = ("<details><summary>Registration fees</summary><table><tr><th>Category</th><th>Fee</th></tr>"
            "<tr><td>Delegate</td><td>€200</td></tr></table></details><table><tr><th>Fee</th></tr><tr><td>Dinner</td>"
            "<td>€90</td></tr></table>")
    res = read_prices(PricingMap(location="tab", section="registration  FEES"), html, "https://x.org/c")
    assert res.complete and {t["price_gbp"] for t in res.tiers} == {200}


def test_nothing_parsed_at_the_mapped_place_is_incomplete():
    res = read_prices(PricingMap(location="page"), "<h1>C</h1><p>Fees: see below</p>", "https://x.org/c")
    assert not res.complete and res.tiers == []


def test_shared_fee_page_not_read_yet():
    pm = PricingMap(location="subpage", url_patterns=("{base}/fees",), applies_to="shared")
    res = read_prices(pm, FEES, "https://x.org/c", fetch=lambda u: pytest.fail("fetched"))
    assert not res.complete


def test_never_raises():
    res = read_prices(PricingMap(location="page"), None, "https://x.org/c")
    assert not res.complete


# ---- save rule (database.replace_pricing_tiers, map_owned) ----
from test_fw8_stored_rule import _run, _st, _page, now, removed, unchanged, flags  # noqa: E402
from test_fw5_review_fixes import URL, on, tier  # noqa: E402,F401
import database  # noqa: E402


def test_map_none_removes_stored_prices_with_a_copy(monkeypatch, on):
    """the map says there are no prices on the event's own site: the stored (remediator-found) prices go, copied first"""
    stored = [_st("Delegate", 250, 7, evidence_url=URL + "/other", evidence_identity="strong")]
    sb, res = _run(monkeypatch, stored, proposals=[], map_owned=True, map_none=True)
    assert now(sb) == [] and removed(sb) == {"Delegate": database.REPLACED_BY_CONTRACT}


def test_map_owned_empty_without_map_none_keeps(monkeypatch, on):
    stored = [_st("Delegate", 250, 7)]
    sb, _ = _run(monkeypatch, stored, proposals=[], map_owned=True)
    assert unchanged(sb, stored)


def test_map_owned_does_not_keep_a_wrong_price_still_printed_on_the_page(monkeypatch, on):
    """ACEP-type: a stored cancellation fee is still printed on the page; the map's read replaces it (FW10 keeps it otherwise)"""
    stored = [_st("Full rate", 600, 7), _st("Non-sponsors industry rate", 360, 8)]
    page = _page("Full rate for Drs with CCT: £600", "Non-sponsors industry rate: £360")
    sb, _ = _run(monkeypatch, stored, proposals=[tier("Full rate for Drs with CCT", 600)], corpus=[page], map_owned=True)
    assert now(sb) == [("Full rate for Drs with CCT", 600.0)]


def test_map_owned_still_keeps_on_an_incomplete_read(monkeypatch, on):
    stored = [_st("Delegate", 250, 7)]
    sb, _ = _run(monkeypatch, stored, proposals=[], map_owned=True, partial_read=True)
    assert unchanged(sb, stored)


def test_map_owned_keeps_when_every_proposal_was_refused(monkeypatch, on):
    """the step proposed prices and the contract refused them all: never an empty set from that"""
    stored = [_st("Delegate", 250, 7)]
    sb, _ = _run(monkeypatch, stored, proposals=[tier("Hotel room per night", 120)], map_owned=True, map_none=True)
    assert now(sb) == [("Delegate", 250.0)]


def test_without_map_owned_the_old_rule_holds(monkeypatch, on):
    stored = [_st("Delegate", 250, 7)]
    sb, _ = _run(monkeypatch, stored, proposals=[])
    assert unchanged(sb, stored)


# ---- pilot fixtures (saved live pages, 2026-12-15; reports/pricing_pilot/research_2026-12-15.md) ----
from pathlib import Path  # noqa: E402

from extractors.pricing_maps_draft import PRICING_MAPS  # noqa: E402

_PF = Path(__file__).parent / "test_fixtures" / "pricing_pilot"


def _pilot(sid, url, page, reg, final=None):
    body = (_PF / str(sid) / reg).read_text() if reg else None
    return read_prices(PRICING_MAPS[sid], (_PF / str(sid) / page).read_text(), url,
                       fetch=lambda u: (final or u, body) if body else None)


def test_euretina_hidden_stale_table_is_not_read():
    res = _pilot(86, "https://euretina.org/sfm-2027/", "sfm27.html", "sfm27_registration.html")
    assert res.complete and sorted(t["price_gbp"] for t in res.tiers) == [40, 80, 650]


def test_euretina_redirected_fee_page_is_refused():
    res = _pilot(86, "https://euretina.org/euretinai-2027/", "ai27.html", "ai27_registration.html",
                 final="https://euretina.org/eis23/registration/")
    assert not res.complete and res.tiers == [] and "redirected" in res.notes[-1]


@pytest.mark.parametrize("page,n", [("tat27", 18), ("sarc27", 27)])
def test_esmo_congress_fee_pages_read_in_full(page, n):
    url = {"tat27": "esmo-targeted-anticancer-therapies-congress-2027",
           "sarc27": "esmo-sarcoma-and-rare-cancers-congress-2027"}[page]
    res = _pilot(17, f"https://www.esmo.org/meeting-calendar/{url}", f"{page}.html", f"{page}_registration.html")
    assert res.complete and len(res.tiers) == n and all(t["currency"] == "EUR" for t in res.tiers)


def test_hidden_inactive_tab_panel_is_still_read_when_mapped():
    html = TABS.replace('<div id="p2">', '<div id="p2" hidden>')
    res = read_prices(PricingMap(location="tab", section="Fees & Registration"), html, "https://x.org/c")
    assert res.complete and {t["price_gbp"] for t in res.tiers} == {300}


# ---- round 2 pilot fixtures ----
def _pilot2(sid, url, page, reg=None):
    from extractors.pricing_maps import MAPS
    body = (_PF / str(sid) / reg).read_text() if reg else None
    return read_prices(MAPS[sid], (_PF / str(sid) / page).read_text(), url,
                       fetch=lambda u: (u, body) if body else None)


def test_rcpe_free_tiers_are_kept():
    res = _pilot2(30, "https://www.rcpe.ac.uk/college/events/acute-dermatology", "derm.html")
    assert res.complete and sorted(t["price_gbp"] for t in res.tiers) == [0, 0, 45, 95, 95, 145]


def test_ficm_fee_line():
    res = _pilot2(41, "https://www.ficm.ac.uk/events/eeg-in-the-icu-0", "eeg.html")
    assert res.complete and [(t["price_gbp"], t["currency"]) for t in res.tiers] == [(55, "GBP")]


def test_rcpath_fee_line_inside_nested_hidden_box():
    res = _pilot2(26, "https://www.rcpath.org/event/medical-examiner-virtual-training-2.html", "mevt.html")
    assert res.complete and [t["price_gbp"] for t in res.tiers] == [155]


def test_esgo_48_tiers_and_no_bank_code():
    res = _pilot2(21, "https://congress.esgo.org/", "congress.html", "congress_registration.html")
    assert res.complete and len(res.tiers) == 48 and 4835 not in {t["price_gbp"] for t in res.tiers}


def test_pricing_tables_default_still_drops_zero():
    from extractors.pricing_tables import parse_pricing_tables
    html = "<h2>Registration fees</h2><table><tr><td>Student</td><td>£0</td></tr><tr><td>Delegate</td><td>£90</td></tr></table>"
    assert [t["price_gbp"] for t in parse_pricing_tables(html)] == [90]


def test_added_section_heading_never_becomes_part_of_a_label():
    # RCPE sign-off 2026-12-15: every label came out as "Registration fees · Standard Fee" against stored "Standard Fee"
    from extractors.pricing_step import _tables
    pm = PricingMap(location="tab", section="Fees")
    html = ("<table><tr><td>Standard Fee</td><td>£145</td></tr><tr><td>RCPE Student Member</td><td>£0</td></tr></table>")
    labels = sorted(t["tier_label"] for t in _tables(html, pm, in_section=True))
    assert labels == ["RCPE Student Member", "Standard Fee"], labels


@pytest.mark.parametrize("page,n", [("tat27", 18), ("sarc27", 27)])
def test_esmo_fee_tables_are_read_from_the_page_payload_without_javascript(page, n):
    # ESMO sign-off 2026-12-15: a plain fetch of /registration has no drawn <table>; the tables sit escaped in the Nuxt
    # payload. Strip the drawn tables from the saved page: the step must read the same tiers from the payload alone.
    import re as _re
    url = {"tat27": "esmo-targeted-anticancer-therapies-congress-2027",
           "sarc27": "esmo-sarcoma-and-rare-cancers-congress-2027"}[page]
    reg = _re.sub(r"(?is)<table\b.*?</table>", "", (_PF / "17" / f"{page}_registration.html").read_text())
    assert "<table" not in reg
    from extractors.pricing_maps import MAPS
    res = read_prices(MAPS[17], (_PF / "17" / f"{page}.html").read_text(),
                      f"https://www.esmo.org/meeting-calendar/{url}", fetch=lambda u: (u, reg))
    drawn = _pilot(17, f"https://www.esmo.org/meeting-calendar/{url}", f"{page}.html", f"{page}_registration.html")
    assert res.complete and len(res.tiers) == n
    # same tickets and prices; the drawn page adds its own heading ("Registration fees and deadlines") in front
    strip = lambda l: l.replace("Registration fees and deadlines · ", "")
    assert sorted((t["tier_label"], t["price_gbp"]) for t in res.tiers) == \
        sorted((strip(t["tier_label"]), t["price_gbp"]) for t in drawn.tiers)


# ---- ESMO summits (Rai, 2026-12-15: ESMO Summit Africa 2027 shows rand fees on the event page; /registration is 404) ----
_SUMMIT = ('<html><body><h1>ESMO Summit Africa 2027</h1><script>window.__NUXT__={body:"\\u003Ctable\\u003E'
           '\\u003Ctr\\u003E\\u003Cth\\u003ERegistration fees\\u003C/th\\u003E\\u003Cth\\u003EEarly registration until 14 December 2026\\u003C/th\\u003E\\u003C/tr\\u003E'
           '\\u003Ctr\\u003E\\u003Ctd\\u003EESMO Member\\u003C/td\\u003E\\u003Ctd\\u003ER 2200\\u003C/td\\u003E\\u003C/tr\\u003E'
           '\\u003Ctr\\u003E\\u003Ctd\\u003ENon-member\\u003C/td\\u003E\\u003Ctd\\u003ER 2650\\u003C/td\\u003E\\u003C/tr\\u003E'
           '\\u003C/table\\u003E"}</script></body></html>')
_SUMMIT_URL = "https://www.esmo.org/meeting-calendar/esmo-summit-africa-2027"


def test_esmo_summit_without_a_fee_page_reads_rand_fees_from_the_event_page():
    from extractors.pricing_maps import MAPS
    from extractors.pricing_step import NOT_FOUND
    res = read_prices(MAPS[17], _SUMMIT, _SUMMIT_URL, fetch=lambda u: NOT_FOUND)
    assert res.complete, res.notes
    assert sorted((t["price_gbp"], t["currency"]) for t in res.tiers) == [(2200, "ZAR"), (2650, "ZAR")]
    assert all(t["evidence_identity"] == "own_page" for t in res.tiers)


def test_esmo_fee_page_that_failed_to_load_is_never_replaced_by_the_event_page():
    from extractors.pricing_maps import MAPS
    res = read_prices(MAPS[17], _SUMMIT, _SUMMIT_URL, fetch=lambda u: None)
    assert not res.complete and res.tiers == []


def test_no_page_fallback_unless_the_map_says_so():
    from extractors.pricing_step import NOT_FOUND
    pm = PricingMap(location="subpage", url_patterns=("{url}/registration",), layout="payload_table",
                    currency_marks={"R": "ZAR"})
    res = read_prices(pm, _SUMMIT, _SUMMIT_URL, fetch=lambda u: NOT_FOUND)
    assert not res.complete and res.tiers == []


def test_currency_mark_is_this_maps_only():
    from extractors.pricing_step import NOT_FOUND
    pm = PricingMap(location="subpage", url_patterns=("{url}/registration",), layout="payload_table", page_fallback=True)
    res = read_prices(pm, _SUMMIT, _SUMMIT_URL, fetch=lambda u: NOT_FOUND)
    assert all(t["currency"] != "ZAR" for t in res.tiers)


def test_esmo_labels_put_the_timeframe_first_like_the_stored_prices():
    from extractors.pricing_step import _timeframe_first
    assert _timeframe_first("ESMO Member · Early registration") == "Early registration · ESMO Member"
    assert _timeframe_first("Early registration · ESMO Member") == "Early registration · ESMO Member"
    assert _timeframe_first("ESMO Member Industry · Onsite") == "Onsite · ESMO Member Industry"
    assert _timeframe_first("Student") == "Student"
    assert _timeframe_first("Lateral flow course · Member") == "Lateral flow course · Member"


# ---- ESMO Summit Africa 2027, live pages saved 2026-12-15 (rand grid: deadlines down, member grades across) ----
_AFRICA = [("Early registration", [2200, 2000, 2650, 1050]), ("Late registration", [2500, 2200, 2850, 1050]),
           ("On-site registration", [2650, 2500, 3000, 1450]), ("Individual day Registration", [1750, 1250, 1750, 950])]


@pytest.mark.parametrize("page", ["summit_africa27_raw.html", "summit_africa27.html"])
def test_esmo_summit_africa_reads_every_column_of_the_rand_grid(page):
    from extractors.pricing_maps import MAPS
    from extractors.pricing_step import NOT_FOUND
    res = read_prices(MAPS[17], (_PF / "17" / page).read_text(),
                      "https://www.esmo.org/meeting-calendar/esmo-summit-africa-2027", fetch=lambda u: NOT_FOUND)
    assert res.complete, res.notes
    cols = ["ESMO Members", "ESMO Members in Training", "Non-ESMO Members",
            "Nurses / Radiographers / Medical Students Undergraduates"]
    want = sorted((f"{row} · {c}", float(p)) for row, prices in _AFRICA for c, p in zip(cols, prices))
    assert sorted((t["tier_label"], t["price_gbp"]) for t in res.tiers) == want
    assert {t["currency"] for t in res.tiers} == {"ZAR"}
    assert {t["early_bird_deadline"] for t in res.tiers if t["is_early_bird"]} == {"2026-12-14"}


def test_esmo_summit_latin_america_with_no_fees_published_keeps_stored():
    from extractors.pricing_maps import MAPS
    from extractors.pricing_step import NOT_FOUND
    res = read_prices(MAPS[17], (_PF / "17" / "summit_latam27_raw.html").read_text(),
                      "https://www.esmo.org/meeting-calendar/esmo-summit-latin-america-2027", fetch=lambda u: NOT_FOUND)
    assert not res.complete and res.tiers == []


def test_esmo_congress_labels_and_deadlines_match_the_stored_style():
    res = _pilot(17, "https://www.esmo.org/meeting-calendar/esmo-targeted-anticancer-therapies-congress-2027",
                 "tat27.html", "tat27_registration.html")
    got = {t["tier_label"]: (t["price_gbp"], t["early_bird_deadline"]) for t in res.tiers}
    assert got["Early registration · ESMO Member"] == (510.0, "2027-01-07")
    assert got["Full registration · Non-Member Industry"] == (1310.0, None)


def test_esgo_labels_say_member_or_non_member_without_footnote_marks():
    res = _pilot2(21, "https://congress.esgo.org/", "congress.html", "congress_registration.html")
    got = {t["tier_label"]: t["price_gbp"] for t in res.tiers}
    assert got["ESGO members · Student · Early-bird rate"] == 125
    assert got["Non-members · Student · Early-bird rate"] == 225
    assert not any("(1)" in l or "Congress registration fees" in l for l in got)


def test_signoff_sheet_keeps_every_stored_price_when_labels_repeat():
    # 2026-12-15: ESGO stores "Student · Early-bird rate" twice (members EUR 125, non-members EUR 225); the sheet kept one
    from tools.pricing_signoff import compare
    t = lambda l, p: {"tier_label": l, "price_gbp": p, "currency": "EUR"}
    stored = [t("Student · Early-bird rate", 125), t("Student · Early-bird rate", 225)]
    rows = compare(stored, [t("Student · Early-bird rate", 225)])
    assert sorted(r[3] for r in rows) == ["gone", "same"]
    assert [r[1] for r in rows if r[3] == "gone"] == ["EUR 125.00"]


def _esmo_grid(rows_html):
    return ('<html><body><table><tr><td>Registration fees</td><td>Early registration fee<br>until 7 January 2027</td>'
            '<td>Late registration fee</td></tr>' + rows_html + '</table></body></html>')


def test_esmo_amount_with_a_stray_space_after_the_comma_is_read_whole():
    # ESMO GU Asia 2027 prints "HKD 2, 230.00" for Member in Training: it was read as HKD 2
    from extractors.pricing_maps import MAPS
    html = _esmo_grid('<tr><td>ESMO Member in Training</td><td>HKD 2, 230.00</td><td>HKD 2, 500.00</td></tr>'
                      '<tr><td>ESMO Member</td><td>HKD 4,500.00</td><td>HKD 5,350.00</td></tr>')
    res = read_prices(MAPS[17], "<html></html>", "https://www.esmo.org/meeting-calendar/x", fetch=lambda u: (u, html))
    got = {t["tier_label"]: t["price_gbp"] for t in res.tiers}
    assert got == {"Early registration · ESMO Member in Training": 2230.0, "Late registration · ESMO Member in Training": 2500.0,
                   "Early registration · ESMO Member": 4500.0, "Late registration · ESMO Member": 5350.0}


def test_esmo_travel_reimbursement_table_is_never_read_as_tickets():
    # ESMO ADC course 2027: with no /registration page the event page's travel refund grid was read (EUR 70 / 150)
    from extractors.pricing_maps import MAPS
    from extractors.pricing_step import NOT_FOUND
    html = ('<html><body><table><tr><td>Distance</td><td>Reimbursement per return trip</td></tr>'
            '<tr><td>Up to 100 km</td><td>€ 70</td></tr><tr><td>101 > 399 km</td><td>€ 150</td></tr></table></body></html>')
    res = read_prices(MAPS[17], html, "https://www.esmo.org/meeting-calendar/x", fetch=lambda u: NOT_FOUND)
    assert not res.complete and res.tiers == []


# ---- outside booking pages (Rai 2026-12-15: read prices on another organiser's site) ----
_EV_PAGE = ('<html><body><h1>FAMUS Lancashire</h1><p>Course details.</p>'
            '<a href="https://booking.example.org/famus-lancs">Book your place</a></body></html>')
_EV = {"conference_name": "FAMUS & FUSIC Heart Lancashire", "start_date": "2027-02-11"}
_BOOK_MAP = PricingMap(location="page", layout="lines", booking_link_texts=("book your place",))


def test_booking_page_that_names_the_event_is_read():
    book = ('<html><body><h1>FAMUS &amp; FUSIC Heart - Lancashire</h1><p>11 February 2027</p>'
            '<table><tr><th>Ticket</th><th>Price</th></tr><tr><td>Delegate</td><td>£300</td></tr>'
            '<tr><td>Both courses</td><td>£600</td></tr></table></body></html>')
    res = read_prices(_BOOK_MAP, _EV_PAGE, "https://www.acutemedicine.org.uk/e/famus", event=_EV,
                      fetch=lambda u: (u, book))
    assert res.complete and res.location == "booking_page", res.notes
    assert sorted(t["price_gbp"] for t in res.tiers) == [300, 600]
    assert all(t["evidence_identity"] == "strong" and t["evidence_url"].startswith("https://booking.example.org")
               for t in res.tiers)


def test_booking_page_about_another_event_is_refused():
    other = ('<html><body><h1>Cardiac Echo Masterclass</h1><p>3 March 2027</p>'
             '<table><tr><th>Ticket</th><th>Price</th></tr><tr><td>Delegate</td><td>£450</td></tr></table></body></html>')
    res = read_prices(_BOOK_MAP, _EV_PAGE, "https://www.acutemedicine.org.uk/e/famus", event=_EV,
                      fetch=lambda u: (u, other))
    assert not res.complete and res.tiers == [] and "not used" in res.notes[-1]


def test_booking_page_is_not_followed_when_the_own_page_has_prices():
    own = _EV_PAGE.replace("<p>Course details.</p>", "<p>Cost: £250</p>")
    res = read_prices(_BOOK_MAP, own, "https://www.acutemedicine.org.uk/e/famus", event=_EV,
                      fetch=lambda u: pytest.fail("booking page fetched"))
    assert res.complete and [t["price_gbp"] for t in res.tiers] == [250]


def test_booking_page_needs_the_event_details():
    res = read_prices(_BOOK_MAP, _EV_PAGE, "https://www.acutemedicine.org.uk/e/famus",
                      fetch=lambda u: pytest.fail("fetched without event details"))
    assert not res.complete and res.tiers == []


# ---- fee tables published as pictures (Rai 2026-12-15: World Congress of Dermoscopy) ----
_IMG_PAGE = ('<html><body><h2>Registration Fees</h2><img src="/img/tarifs-d-inscriptions.png" alt="registration fees" '
             'width="900" height="600"><p>Gala dinner optional.</p></body></html>')


def _fake_vision(seen):
    def read(urls):
        seen.extend(urls)
        return [{"tier_label": "Early · Member", "price_gbp": 600.0, "currency": "EUR", "is_early_bird": True,
                 "early_bird_deadline": None}]
    return read


def test_fee_picture_is_read_when_the_map_says_so(monkeypatch):
    from extractors import pricing_step as P
    seen = []
    monkeypatch.setattr(P, "_VISION", [_fake_vision(seen)])
    monkeypatch.setattr("robots_gate.allowed", lambda u: True)
    pm = PricingMap(location="subpage", url_patterns=("{url}/registration",), images=True)
    res = read_prices(pm, "<html></html>", "https://www.ids-wcd2027.com", fetch=lambda u: (u, _IMG_PAGE))
    assert res.complete and [t["price_gbp"] for t in res.tiers] == [600.0]
    assert seen == ["https://www.ids-wcd2027.com/img/tarifs-d-inscriptions.png"]


def test_fee_picture_is_not_sent_without_the_map_setting(monkeypatch):
    from extractors import pricing_step as P
    monkeypatch.setattr(P, "_VISION", [lambda urls: pytest.fail("vision called")])
    pm = PricingMap(location="subpage", url_patterns=("{url}/registration",))
    res = read_prices(pm, "<html></html>", "https://www.ids-wcd2027.com", fetch=lambda u: (u, _IMG_PAGE))
    assert not res.complete


def test_text_prices_win_over_pictures(monkeypatch):
    from extractors import pricing_step as P
    monkeypatch.setattr(P, "_VISION", [lambda urls: pytest.fail("vision called")])
    page = _IMG_PAGE.replace("<p>Gala", "<table><tr><td>Member</td><td>€500</td></tr></table><p>Gala")
    pm = PricingMap(location="subpage", url_patterns=("{url}/registration",), images=True)
    res = read_prices(pm, "<html></html>", "https://www.ids-wcd2027.com", fetch=lambda u: (u, page))
    assert res.complete and [t["price_gbp"] for t in res.tiers] == [500]


# ---- AI reader, last resort (Rai 2026-12-15: EADV fee tables the rules could not link to their heading) ----
def _ai_map(**kw):
    return PricingMap(location="subpage", url_patterns=("{url}/registration/",), ai=True, **kw)


def test_ai_reader_checks_on_a_page_the_rules_cannot_read(monkeypatch):
    from extractors import pricing_step as P
    page = ('<html><body><h2>Ticket types and fees</h2><p>Symposium ticket gives access to all sessions.</p>'
            '<ul><li>EADV Member: early € 300, late € 450</li><li>Non Member Delegate: early € 900</li></ul>'
            '<p>Gala dinner € 95</p></body></html>')
    answer = ('{"tiers": ['
              '{"label": "Symposium ticket · EADV Member · Early", "amount_text": "€ 300"},'
              '{"label": "Symposium ticket · EADV Member · Late", "amount_text": "€ 450"},'
              '{"label": "Symposium ticket · Non Member Delegate · Early", "amount_text": "€ 900"},'
              '{"label": "Symposium ticket · EADV Member · Onsite", "amount_text": "€ 500"},'
              '{"label": "Gala dinner", "amount_text": "€ 95"},'
              '{"label": "Student", "amount_text": "€ 900"}]}')
    monkeypatch.setattr(P, "_AI", [lambda prompt: answer])
    res = read_prices(_ai_map(), "<html></html>", "https://eadv.org/symposium", fetch=lambda u: (u, page),
                      event={"conference_name": "EADV Symposium 2027", "start_date": "2027-05-20"})
    assert res.complete, res.notes
    got = sorted((t["tier_label"], t["price_gbp"]) for t in res.tiers)
    assert got == [("Symposium ticket · EADV Member · Early", 300.0), ("Symposium ticket · EADV Member · Late", 450.0),
                   ("Symposium ticket · Non Member Delegate · Early", 900.0)]
    assert "3 dropped" in " ".join(res.notes)


def test_ai_is_not_asked_without_the_map_setting(monkeypatch):
    from extractors import pricing_step as P
    monkeypatch.setattr(P, "_AI", [lambda prompt: pytest.fail("AI asked")])
    page = '<html><body><p>The course costs £250 for members.</p></body></html>'
    res = read_prices(PricingMap(location="page"), page, "https://x.org/e")
    assert not res.complete


def test_ai_empty_reply_is_reported_and_keeps_stored_prices(monkeypatch):
    # Blind test 6: the model spent its whole budget thinking and answered with no text; that was logged as "0 kept".
    from extractors import pricing_step as P
    page = '<html><body><h2>Fees</h2><p>Members € 300</p></body></html>'
    monkeypatch.setattr(P, "_AI", [lambda prompt: ""])
    res = read_prices(_ai_map(), "<html></html>", "https://eadv.org/symposium", fetch=lambda u: (u, page))
    assert not res.complete and not res.tiers
    assert "ai reader failed: empty reply" in " ".join(res.notes)


def test_ai_call_turns_thinking_off_and_flags_an_empty_reply(monkeypatch):
    import types
    import llm_client
    import vision
    from extractors import pricing_step as P
    seen = {}

    def fake(client, **kw):
        seen.update(kw)
        msg = types.SimpleNamespace(content=seen.get("reply", ""))
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg, finish_reason="length")])

    monkeypatch.setattr(llm_client, "chat_completion", fake)
    monkeypatch.setattr(vision, "_client_get", lambda: None)
    with pytest.raises(P._AIEmptyReply, match="finish=length"):
        P._ai_call("prompt")
    assert seen["extra_body"] == {"chat_template_kwargs": {"thinking": False}}


# ---- the contract can quote what the step read (scrape 20:53 15 Dec: every ESGO tier and the ZAR tiers refused) ----
def _contract_verdict(sid, own, url, name, fetch):
    import collections
    import data_contract as dc
    import scraper
    from extractors.pricing_maps import MAPS
    res = read_prices(MAPS[sid], own, url, fetch=fetch, event={"conference_name": name, "start_date": "2027-02-24"})
    row = {"conference_name": name, "source_url": url, "start_date": "2027-02-24", "source_id": sid}
    corpus = scraper._captured_corpus(res.pages, row, [url])
    v = dc.check_tiers(res.tiers, row, dc.ContractContext(source_id=sid, writer="scraper", corpus=corpus))
    return res, v, collections.Counter(code for _t, code, _d in v.rejected)


def test_esgo_fee_page_named_by_the_map_is_evidence_for_its_prices():
    own = (_PF / "21" / "congress.html").read_text()
    reg = (_PF / "21" / "congress_registration.html").read_text()
    res, v, codes = _contract_verdict(21, own, "https://congress.esgo.org/", "ESGO 2027 Congress",
                                      lambda u: (u, reg))
    assert len(res.tiers) == 48 and len(v.kept) == 48, codes


def test_map_page_on_another_host_is_not_trusted_by_the_map_alone():
    import scraper
    from evidence import CapturedPage
    page = CapturedPage(url="https://tickets.example.com/esgo", text="Members 550 €", html="<p>Members 550 €</p>",
                        map_page=True)
    row = {"conference_name": "ESGO 2027 Congress", "source_url": "https://congress.esgo.org/"}
    assert scraper._captured_corpus([page], row, ["https://congress.esgo.org/"]) == []


def test_esmo_fee_page_tiers_pass_the_contract():
    own = (_PF / "17" / "sarc27.html").read_text()
    reg = (_PF / "17" / "sarc27_registration.html").read_text()
    res, v, codes = _contract_verdict(17, own, "https://www.esmo.org/meeting-calendar/esmo-sarcoma-and-rare-cancers-congress-2027",
                                      "ESMO Sarcoma and Rare Cancers Congress 2027", lambda u: (u, reg))
    assert res.tiers and len(v.kept) == len(res.tiers), codes


def test_map_owned_partial_set_is_not_written_for_a_new_event(monkeypatch, on):
    """12 of 16 Summit Africa rand rows could not be confirmed: the 4 left would have looked like the whole fee table"""
    page = _page("Delegate: £250")
    sb, _ = _run(monkeypatch, [], proposals=[tier("Delegate", 250), tier("Student", 90)], corpus=[page], map_owned=True)
    assert now(sb) == []


def test_partial_set_without_map_owned_keeps_the_old_rule(monkeypatch, on):
    page = _page("Delegate: £250")
    sb, _ = _run(monkeypatch, [], proposals=[tier("Delegate", 250), tier("Student", 90)], corpus=[page])
    assert now(sb) == [("Delegate", 250.0)]


# ---- EADV 81, 8th World Psoriasis (IFPA): the sign-up page under the event page never repeats the event's name ----
def test_booking_page_under_the_event_page_needs_no_name():
    from extractors.pricing_maps_draft import _NON_TICKET
    own = (_PF / "81" / "ifpa_event.html").read_text()
    signup = (_PF / "81" / "ifpa_signup.html").read_text()
    url = "https://www.ifpa-pso.com/ifpa-conference-2027"
    final = url + "/registration/register"
    pm = PricingMap(location="subpage", url_patterns=("{url}/registration/",), layout="table", ignore=_NON_TICKET,
                    booking_link_texts=("registration", "register"))
    res = read_prices(pm, own, url, fetch=lambda u: (final, signup),
                      event={"conference_name": "8th World Psoriasis & Psoriatic Arthritis Conference",
                             "start_date": "2027-06-30"})
    assert res.complete and res.location == "booking_page", res.notes
    assert len(res.tiers) == 12 and {t["currency"] for t in res.tiers} == {"SEK"}
    assert ("Student · Early fee", 4000.0) in [(t["tier_label"], t["price_gbp"]) for t in res.tiers]


@pytest.mark.parametrize("target,page,ok", [
    ("https://www.ifpa-pso.com/ifpa-conference-2027/registration/register", "https://www.ifpa-pso.com/ifpa-conference-2027", True),
    ("https://ifpa-pso.com/ifpa-conference-2027/registration", "https://www.ifpa-pso.com/ifpa-conference-2027/", True),
    ("https://www.ifpa-pso.com/ifpa-conference-2027", "https://www.ifpa-pso.com/ifpa-conference-2027", False),
    ("https://www.ifpa-pso.com/ifpa-conference-2027-old/register", "https://www.ifpa-pso.com/ifpa-conference-2027", False),
    ("https://www.ifpa-pso.com/register", "https://www.ifpa-pso.com/", False),           # a home page roots nothing
    ("https://tickets.example.com/ifpa-conference-2027/register", "https://www.ifpa-pso.com/ifpa-conference-2027", False),
])
def test_under_page(target, page, ok):
    from extractors.pricing_step import _under_page
    assert _under_page(target, page) is ok


# ---- a picture that fails keeps the stored prices (review 15 Dec: partial sets and timeouts) ----
def test_one_failed_picture_fails_the_whole_picture_read(monkeypatch):
    import vision
    from extractors import pricing_step as P
    answers = {"a.png": [{"tier_label": "Early · Member", "price_gbp": 600.0, "currency": "EUR"}], "b.png": []}
    monkeypatch.setattr(vision, "extract_pricing_from_images", lambda urls, **kw: answers[urls[0]])
    with pytest.raises(P.ImageReadFailed, match="1 of 2 pictures gave no prices beside pictures that did"):
        P._vision_read(["a.png", "b.png"])


def test_pictures_without_prices_are_skipped_not_failed(monkeypatch):
    """19 Dec 2026: a logo or photo on a mapped page (read fine, no prices) no longer fails the whole read."""
    import vision
    from extractors import pricing_step as P
    monkeypatch.setattr(vision, "extract_pricing_from_images", lambda urls, **kw: [])
    assert P._vision_read(["logo.png", "photo.jpg"]) == []


def test_picture_timeout_fails_the_read(monkeypatch):
    import vision
    from extractors import pricing_step as P

    def slow(fn, seconds):
        raise TimeoutError("call exceeded")
    monkeypatch.setattr(vision, "call_with_hard_timeout", slow)
    with pytest.raises(P.ImageReadFailed, match="TimeoutError"):
        P._vision_read(["a.png"])


def test_failed_picture_read_keeps_stored_prices_and_skips_the_ai(monkeypatch):
    from extractors import pricing_step as P

    def fail(urls):
        raise P.ImageReadFailed("picture 2 of 3 gave no prices")
    monkeypatch.setattr(P, "_VISION", [fail])
    monkeypatch.setattr(P, "_AI", [lambda prompt: pytest.fail("AI asked after a failed picture")])
    monkeypatch.setattr("robots_gate.allowed", lambda u: True)
    pm = PricingMap(location="subpage", url_patterns=("{url}/registration",), images=True, ai=True)
    res = read_prices(pm, "<html></html>", "https://www.ids-wcd2027.com", fetch=lambda u: (u, _IMG_PAGE))
    assert not res.complete and not res.tiers and not res.pages
    assert "picture read failed (picture 2 of 3 gave no prices); stored prices kept" in res.notes


# ---- ESMO Summit Africa: categories are the grid's COLUMNS; the contract may read them from the column header ----
def test_summit_africa_rand_grid_passes_the_contract():
    from extractors.pricing_step import NOT_FOUND
    own = (_PF / "17" / "summit_africa27_raw.html").read_text()
    res, v, codes = _contract_verdict(17, own, "https://www.esmo.org/meeting-calendar/esmo-summit-africa-2027",
                                      "ESMO Summit Africa 2027", lambda u: NOT_FOUND)
    assert len(res.tiers) == 16 and len(v.kept) == 16, codes


_COLS = ("Deadlines\tESMO Members\tNon-ESMO Members\tStudents\n"
         "Early registration\tZAR 2200\tZAR 2650\tZAR 1050\n"
         "Late registration\tZAR 2500\tZAR 2850\tZAR 1150\n")


@pytest.mark.parametrize("label,amount,ok", [
    ("Late registration · ESMO Members", 2500, True),
    ("Early registration · Non-ESMO Members", 2650, True),
    ("Early registration · Non-ESMO Members", 2200, False),    # the ESMO Members column
    ("Late registration · Students", 2500, False),             # another column's price
    ("Late registration · Students", 1150, True),
])
def test_column_header_rule(label, amount, ok):
    import evidence as ev
    t = ev.EvidenceText("https://x.org/e", "own_page", "page", _COLS, column_headers=True)
    assert bool(ev.find_all("fee", float(amount), [t], label_hint=label, currency="ZAR")) is ok


def test_column_header_rule_is_only_for_map_pages():
    import evidence as ev
    t = ev.EvidenceText("https://x.org/e", "own_page", "page", _COLS)
    assert not ev.find_all("fee", 2500.0, [t], label_hint="Late registration · ESMO Members", currency="ZAR")


def test_ai_tidy_drops_repeats_and_sentence_labels():
    from extractors.pricing_step import _ai_tidy
    t = lambda label, amt: {"tier_label": label, "price_gbp": amt, "currency": "EUR"}
    out, removed = _ai_tidy([
        t("EADV Member · Early", 300.0), t("Symposium ticket · EADV Member · Early", 300.0),
        t("EADV Member · Late", 450.0),                                   # no longer twin: kept
        t("Students · Applicants must include a copy of student ID", 235.0),
        t("Applicants must include a copy of student ID.", 99.0),
        t("Symposium ticket · EADV Member · Early", 300.0)])
    assert [(x["tier_label"], x["price_gbp"]) for x in out] == [
        ("Symposium ticket · EADV Member · Early", 300.0), ("EADV Member · Late", 450.0), ("Students", 235.0)]
    assert removed == 3


def test_bot_check_page_is_named_and_keeps_stored_prices():
    from extractors.pricing_maps import MAPS
    page = (_PF / "41" / "eeg_signoff.html").read_text()
    res = read_prices(MAPS[41], page, "https://www.ficm.ac.uk/events/eeg-in-the-icu-0")
    assert not res.complete and "event page is a bot check, not the page; stored prices kept" in res.notes
    ok = read_prices(MAPS[41], (_PF / "41" / "eeg.html").read_text(), "https://www.ficm.ac.uk/events/eeg-in-the-icu-0")
    assert ok.complete and [t["price_gbp"] for t in ok.tiers] == [55.0]


# ---- RCPath 26 (Rai 15 Dec): "Book Now" to Eventbrite / RCPath's own booking pages ----
@pytest.mark.parametrize("name,title,start,want", [
    ("hmds", "Haematological Malignancy Diagnostic Service (HMDS) Course", "2027-01-07", [350.0, 400.0]),
    ("myeloma", "Multiple Myeloma Preceptorship 2027", "2027-01-18", [30.0, 50.0]),
])
def test_rcpath_eventbrite_ticket_data(name, title, start, want):
    from extractors.pricing_maps import MAPS
    own = (_PF / "26" / f"{name}_event.html").read_text()
    booking = (_PF / "26" / f"{name}_booking.html").read_text()
    seen = []
    res = read_prices(MAPS[26], own, f"https://www.rcpath.org/event/{name}.html",
                      fetch=lambda u: (seen.append(u), (u, booking))[1], event={"conference_name": title, "start_date": start})
    assert res.complete and res.location == "booking_page", res.notes
    assert [(t["tier_label"], t["price_gbp"], t["currency"]) for t in res.tiers] == [
        ("Ticket (from)", want[0], "GBP"), ("Ticket (up to)", want[1], "GBP")]
    assert any(p.kind == "structured" for p in res.pages)
    assert all("eventbrite.co.uk" in u for u in seen if "rcpath.org" not in u)


def test_booking_site_not_on_the_map_list_is_not_read():
    pm = PricingMap(location="booking_page", booking_link_texts=("book now",), booking_hosts=("eventbrite.co.uk",))
    page = '<a href="https://us02web.zoom.us/webinar/register/WN_x">Book Now</a>'
    res = read_prices(pm, page, "https://www.rcpath.org/event/x.html", fetch=lambda u: pytest.fail("fetched"),
                      event={"conference_name": "Autopsy webinar"})
    assert not res.complete and "booking link not found on the event page" in res.notes


def test_booking_page_moved_to_another_site_is_not_used():
    pm = PricingMap(location="booking_page", booking_link_texts=("book now",), booking_hosts=("eventbrite.co.uk",))
    page = '<a href="https://www.eventbrite.co.uk/e/x">Book Now</a>'
    res = read_prices(pm, page, "https://www.rcpath.org/event/x.html",
                      fetch=lambda u: ("https://evil.example/x", "<table><tr><td>Delegate</td><td>£10</td></tr></table>"),
                      event={"conference_name": "Course"})
    assert not res.complete and any("a site this map does not allow" in n for n in res.notes)


def test_production_booking_fetch_refuses_internal_addresses(monkeypatch):
    from extractors import pricing_step as P
    monkeypatch.setattr(P, "_default_fetch", lambda u: pytest.fail("fetched"))
    pm = PricingMap(location="booking_page", booking_link_texts=("book now",))
    page = '<a href="http://127.0.0.1/admin">Book Now</a>'
    res = read_prices(pm, page, "https://www.rcpath.org/event/x.html", event={"conference_name": "Course"})
    assert not res.complete and any("refused (ip literal)" in n for n in res.notes)


def test_booking_page_is_loaded_in_a_browser_when_the_plain_fetch_shows_no_prices(monkeypatch):
    monkeypatch.setattr("robots_gate.allowed", lambda u: True)
    pm = PricingMap(location="booking_page", booking_link_texts=("book now",), booking_hosts=("rcpath.org",),
                    booking_render=True)
    page = '<a href="https://www.rcpath.org/profession/conferences/events/event-booking-page.mevt-2.html">Book Now</a>'
    shell = "<html><h1>Medical Examiner Virtual Training</h1><div id='app'></div></html>"
    filled = "<html><h1>Medical Examiner Virtual Training</h1><p>Delegate fee: £135</p></html>"
    seen = []
    res = read_prices(pm, page, "https://www.rcpath.org/event/mevt-2.html", fetch=lambda u: (u, shell),
                      event={"conference_name": "Medical Examiner Virtual Training"},
                      render=lambda u: (seen.append(u), (u, filled))[1])
    assert res.complete and [(t["tier_label"], t["price_gbp"]) for t in res.tiers] == [("Delegate fee", 135.0)], res.notes
    assert seen and any("(plain fetch)" in n for n in res.notes) and any("browser" in n for n in res.notes)


def test_browser_is_not_used_without_the_map_setting():
    pm = PricingMap(location="booking_page", booking_link_texts=("book now",))
    page = '<a href="https://www.rcpath.org/x.html">Book Now</a>'
    res = read_prices(pm, page, "https://www.rcpath.org/event/x.html", fetch=lambda u: None,
                      event={"conference_name": "X course"}, render=lambda u: pytest.fail("browser used"))
    assert not res.complete


# ---- Rai 15 Dec: "£160 + VAT (£192)" -> MedConf shows the price including VAT ----
@pytest.mark.parametrize("amount_text,want", [
    ("£160 + VAT (£192)", 192.0),     # the whole printed price
    ("£160", 192.0),                  # only the ex-VAT figure copied
    ("£192", 192.0),
    ("£110 + VAT", None),             # no VAT-inclusive figure: never stored as the whole price
])
def test_ai_price_including_vat(monkeypatch, amount_text, want):
    from extractors import pricing_step as P
    page = ('<html><body><h2>Registration fees</h2><table><tr><th></th><th>2-Day Attendance</th></tr>'
            '<tr><td>Consultant</td><td>£160 + VAT (£192)</td></tr><tr><td>Trainee</td><td>£110 + VAT</td></tr>'
            '</table></body></html>')
    label = "Consultant · 2-Day Attendance" if "110" not in amount_text else "Trainee · 2-Day Attendance"
    answer = '{"tiers": [{"label": "%s", "amount_text": "%s"}]}' % (label, amount_text)
    monkeypatch.setattr(P, "_AI", [lambda prompt: answer])
    monkeypatch.setattr(P, "_tables", lambda *a, **k: [])
    res = read_prices(_ai_map(), "<html></html>", "https://hartleytaylor.co.uk/ashj", fetch=lambda u: (u, page))
    assert [t["price_gbp"] for t in res.tiers] == ([want] if want else []), res.notes


# ---- ESMO 16 Dec: a related-content card carries another event's whole record, fee table included ----
@pytest.mark.parametrize("page", ["capetown_breast_raw.html", "capetown_hiv_raw.html"])
def test_esmo_related_event_fee_table_is_not_this_events(page):
    from extractors.pricing_maps import MAPS
    from extractors.pricing_step import NOT_FOUND, _payload_tables
    html = (_PF / "17" / page).read_text()
    assert _payload_tables(html) == ""
    res = read_prices(MAPS[17], html, "https://www.esmo.org/meeting-calendar/cape-town-course", fetch=lambda u: NOT_FOUND)
    assert not res.complete and not res.tiers


# ------------------------------------------------------------------ test maps for the 48 shortlisted sources (16 Dec)

@pytest.mark.xfail(reason="dry-run branch pricing/dryrun-unified: every map is in use on purpose", strict=True)
def test_test_maps_cover_the_48_and_never_reach_the_nightly_scrape():
    from extractors.pricing_maps_test import TEST_MAPS, TEST_SOURCES, RUNNER_BLOCKED
    from extractors.pricing_maps import MAPS
    import yaml
    from pathlib import Path
    assert len(TEST_SOURCES) == 48 == len(set(TEST_SOURCES)) == len(TEST_MAPS)
    assert all(m is not None and m.ai for sid, m in TEST_MAPS.items() if sid not in (59, 37, 51, 21, 29, 26, 2, 52, 24))
    # the live table is unchanged by the test table
    assert set(MAPS) == {17, 86, 21, 30, 41, 26, 60, 51, 122, 66, 58, 74, 7, 50}
    wf = yaml.safe_load((Path(__file__).resolve().parent.parent / ".github/workflows/pricing-test-48.yml").read_text())
    ran = [int(x) for g in wf["jobs"]["sheets"]["strategy"]["matrix"]["include"] for x in g["sources"].split()]
    assert sorted(ran + list(RUNNER_BLOCKED)) == sorted(TEST_SOURCES)
    text = (Path(__file__).resolve().parent.parent / ".github/workflows/pricing-test-48.yml").read_text()
    for forbidden in ("main.py", "PRICING_MAP_SOURCES", "PRICING_COMPARE_SOURCES", "DATA_CONTRACT_SOURCES", "--apply"):
        assert forbidden not in text, forbidden


def test_starter_maps_only_read_the_booking_sites_the_survey_named():
    from extractors.pricing_maps_test import TEST_MAPS
    from extractors.pricing_step import _booking_host_ok
    rcsed = TEST_MAPS[116]
    assert _booking_host_ok(rcsed, "https://bssh.eventsair.com/x") and not _booking_host_ok(rcsed, "https://evil.example/x")
    own = TEST_MAPS[124]
    assert _booking_host_ok(own, "https://www.bsir.org/events/x/register") and not _booking_host_ok(own, "https://zoom.us/")
    assert TEST_MAPS[3].booking_link_texts == () and "lunch" in TEST_MAPS[3].ignore


def test_test_summary_counts_without_verdicts(tmp_path):
    import json
    from tools.pricing_test_summary import summarise, main
    ev = [{"name": "A", "outcome": "read complete", "rows": [["Std", "GBP 10.00", "GBP 10.00", "same"]]},
          {"name": "B", "outcome": "read complete", "rows": [["Std", "", "GBP 20.00", "new"]]},
          {"name": "C", "outcome": "read complete", "rows": [["Std", "GBP 5.00", "GBP 6.00", "changed"]]},
          {"name": "D", "outcome": "read complete", "rows": []},
          {"name": "E", "outcome": "read incomplete: stored prices kept", "rows": [["Std", "GBP 1.00", "(kept)", "kept"]]}]
    s = summarise(ev)
    assert (s["events"], s["complete"], s["same_set"], s["new_on_empty"], s["differ"], s["both_none"], s["incomplete"]) \
        == (5, 4, 1, 1, 1, 1, 1)
    (tmp_path / "source_3.json").write_text(json.dumps(ev))
    assert main(str(tmp_path)) == 0
    out = (tmp_path / "SUMMARY.md").read_text()
    assert "| 3 |" in out and "No sheet" in out


def test_pricing_test_groups_run_one_at_a_time():
    import yaml
    from pathlib import Path
    wf = yaml.safe_load((Path(__file__).resolve().parent.parent / ".github/workflows/pricing-test-48.yml").read_text())
    assert wf["jobs"]["sheets"]["strategy"]["max-parallel"] == 1


# ------------------------------------------------------------------ guard (Rai 16 Dec 2026): an AI read never shrinks a stored set

def test_ai_set_smaller_than_the_stored_set_keeps_the_stored_set(monkeypatch, on):
    """RCSEd-type: the AI read only the headline rate; the stored full + member rates stay, flagged"""
    stored = [_st("Full fee", 585, 7), _st("Member fee", 470, 8), _st("Trainee fee", 300, 9)]
    page = _page("Course Fee £585", "Member fee: £470", "Trainee fee: £300")
    sb, res = _run(monkeypatch, stored, proposals=[tier("Course Fee", 585)], corpus=[page], map_owned=True, map_ai=True)
    assert unchanged(sb, stored) and res["unconfirmed"] == 1


def test_ai_set_as_large_as_the_stored_set_replaces_it(monkeypatch, on):
    """ERS-type: stored 'Free', the page and the AI read say EUR 10 - the fix goes through"""
    stored = [_st("Delegate", 250, 7)]
    sb, _ = _run(monkeypatch, stored, proposals=[tier("Delegate", 275)], map_owned=True, map_ai=True)
    assert now(sb) == [("Delegate", 275.0)]


def test_rules_read_smaller_set_still_replaces(monkeypatch, on):
    """the guard is for AI reads only: a coded table read of fewer prices still owns the event (withdrawn category)"""
    stored = [_st("Delegate", 250, 7), _st("Student", 100, 8)]
    sb, _ = _run(monkeypatch, stored, proposals=[tier("Delegate", 275)], map_owned=True)
    assert now(sb) == [("Delegate", 275.0)]


def test_ai_tiers_are_marked_and_the_agent_passes_the_mark(monkeypatch):
    from extractors import pricing_step as P
    from extractors.pricing_step import PriceRead
    import llm_agent
    page = '<html><body><h2>Fees</h2><p>EADV Member: early € 300</p></body></html>'
    monkeypatch.setattr(P, "_AI", [lambda prompt: '{"tiers": [{"label": "EADV Member · Early", "amount_text": "€ 300"}]}'])
    res = read_prices(_ai_map(), "<html></html>", "https://eadv.org/symposium", fetch=lambda u: (u, page),
                      event={"conference_name": "EADV Symposium 2027", "start_date": "2027-05-20"})
    assert res.complete and all(t.get("_from_ai") for t in res.tiers)

    agent = llm_agent.AgentLoop.__new__(llm_agent.AgentLoop)
    agent.source, agent.extractor, agent.browser = {"id": 60}, None, None
    monkeypatch.setattr(agent, "_pricing_map_mode", lambda: "on", raising=False)
    for tiers, want in ((res.tiers, True), ([{"tier_label": "Delegate", "price_gbp": 10, "currency": "EUR"}], False)):
        monkeypatch.setattr(P, "read_prices", lambda *a, _t=tiers, **k: PriceRead("page", tiers=list(_t), complete=True))
        merged = {"conference_name": "X"}
        agent._apply_pricing_map(merged, "https://x.org/e", "<html></html>", "https://x.org/e", [])
        assert merged.get("_pricing_map_complete") is True and bool(merged.get("_pricing_map_ai")) is want


def test_ai_free_label_is_kept_at_zero_never_with_a_price(monkeypatch):
    """ERS 17/18 Dec 2026: 'Free for ERS members' paired with the non-members' EUR 10 is stored at 0 (the page says free
    next to 'ERS members'); the non-member row stays"""
    from extractors import pricing_step as P
    page = ('<html><body><h2>Registration</h2><p>Free for ERS members. Non-members: € 10.</p></body></html>')
    answer = ('{"tiers": [{"label": "Free for ERS members · Member · Free", "amount_text": "€ 10"},'
              '{"label": "Non-members", "amount_text": "€ 10"}]}')
    monkeypatch.setattr(P, "_AI", [lambda prompt: answer])
    res = read_prices(_ai_map(), "<html></html>", "https://ers.org/webinar", fetch=lambda u: (u, page),
                      event={"conference_name": "ERS webinar Airway diseases", "start_date": "2027-02-01"})
    assert sorted((t["tier_label"], t["price_gbp"]) for t in res.tiers) == [
        ("Free for ERS members · Member · Free", 0.0), ("Non-members", 10.0)]


def test_ai_row_whose_label_prints_its_own_amount_is_never_made_free(monkeypatch):
    """Haiku dry run 19 Dec 2026 (ERS 3610 / 4250): the AI labelled the non-members' row "€10 for non-members ·
    Non-member · Free"; the label prints EUR 10 itself, so the row stays EUR 10 (it was made 0)"""
    from extractors import pricing_step as P
    page = '<html><body><h2>Registration</h2><p>Fees: Free for ERS members / €10 for non-members</p></body></html>'
    answer = ('{"tiers": [{"label": "Free for ERS members · Member · Free", "amount_text": "Free"},'
              '{"label": "€10 for non-members · Non-member · Free", "amount_text": "€10"}]}')
    monkeypatch.setattr(P, "_AI", [lambda prompt: answer])
    res = read_prices(_ai_map(), "<html></html>", "https://ers.org/webinar", fetch=lambda u: (u, page),
                      event={"conference_name": "ERS webinar Airway diseases", "start_date": "2027-02-01"})
    got = {t["tier_label"]: t["price_gbp"] for t in res.tiers}
    assert got.get("€10 for non-members · Non-member · Free") == 10.0


def test_ai_free_label_without_free_on_the_page_is_dropped(monkeypatch):
    from extractors import pricing_step as P
    page = '<html><body><h2>Registration</h2><p>ERS members € 5. Non-members: € 10.</p></body></html>'
    answer = '{"tiers": [{"label": "Free for ERS members", "amount_text": "€ 10"}, {"label": "Non-members", "amount_text": "€ 10"}]}'
    monkeypatch.setattr(P, "_AI", [lambda prompt: answer])
    res = read_prices(_ai_map(), "<html></html>", "https://ers.org/webinar", fetch=lambda u: (u, page),
                      event={"conference_name": "ERS webinar Airway diseases", "start_date": "2027-02-01"})
    assert [(t["tier_label"], t["price_gbp"]) for t in res.tiers] == [("Non-members", 10.0)]


def test_amount_first_pairs_on_one_line_keep_their_own_labels():
    """SAM 18 Dec 2026: 'Cost: £100 SAM Members | £200 non-SAM members' was stored as 'SAM Members £200'"""
    from extractors import pricing_step as P
    from extractors.pricing_maps import MAPS
    html = '<html><body><h2>Event details</h2><p>Cost: £100 SAM Members | £200 non-SAM members</p></body></html>'
    res = read_prices(MAPS[74], html, "https://www.acutemedicine.org.uk/sam-events/x/",
                      event={"conference_name": "SAM Ultrasound Course", "start_date": "2027-05-05"})
    assert sorted((t["tier_label"], t["price_gbp"]) for t in res.tiers) == [("SAM Members", 100.0),
                                                                            ("non-SAM members", 200.0)]
    # a normal labelled line is untouched
    assert P._amount_first_lines("Delegate: £275\nStudent: £100") == "Delegate: £275\nStudent: £100"
    assert P._amount_first_lines("Members £100 | see website") == "Members £100 | see website"


# ---- plain price tables with no fee heading (RCEM 18 Dec: Boxset Member | Non-member columns, merged first column,
# '| | Both days' heading; the step fell through to the AI reader, which baked amounts / 'standard' into labels) ----
_RCEM = _PF.parent


def _rcem_read(name):
    from extractors.pricing_maps_test import TEST_MAPS
    from extractors.pricing_step import NOT_FOUND
    res = read_prices(TEST_MAPS[7], (_RCEM / f"rcem_{name}_2026-12-18.html").read_text(), "https://rcem.ac.uk/e/",
                      fetch=lambda u: NOT_FOUND)
    return res, [(t["tier_label"], t["price_gbp"], t["currency"]) for t in res.tiers]


def test_plain_table_member_and_non_member_columns_each_keep_their_price():
    res, got = _rcem_read("boxset")
    assert res.complete and not any(t.get("_from_ai") for t in res.tiers)
    assert got == [
        ("Associate specialist / specialist / consultant · Member", 725.0, "GBP"),
        ("Associate specialist / specialist / consultant · Non-member", 975.0, "GBP"),
        ("Resident doctor / specialty doctor / ACP / tACP / nurse / allied health professional · Member", 650.0, "GBP"),
        ("Resident doctor / specialty doctor / ACP / tACP / nurse / allied health professional · Non-member", 900.0, "GBP"),
        ("Student / foundation doctor / retired clinician · Member", 215.0, "GBP"),
        ("Student / foundation doctor / retired clinician · Non-member", 465.0, "GBP"),
        ("LMIC · Member all grades except student / retired", 120.0, "GBP"),
        ("LMIC · Member student / retired", 60.0, "GBP"),
    ]


def test_plain_table_merged_first_column_and_column_heading_stay_in_the_label():
    _res, emsas = _rcem_read("emsas_conf")
    assert emsas[0] == ("Virtual fees full conference · Non-member all grades except student / retired", 480.0, "GBP")
    assert emsas[3] == ("Virtual fees full conference · Member student / retired", 190.0, "GBP")
    _res, cam = _rcem_read("cambridge_trauma")
    assert cam == [("Non-member all grades except student / retired · Both days", 470.0, "GBP"),
                   ("Non-member student / retired · Both days", 420.0, "GBP"),
                   ("Member all grades except student / retired · Both days", 230.0, "GBP"),
                   ("Member student / retired · Both days", 180.0, "GBP")]


def test_plain_two_column_table_labels_are_the_page_words():
    _res, got = _rcem_read("airx")
    assert got == [("Non-member all grades except student / retired", 240.0, "GBP"),
                   ("Non-member student / retired", 215.0, "GBP"),
                   ("Member all grades except student / retired", 120.0, "GBP"),
                   ("Member student / retired", 95.0, "GBP")]


@pytest.mark.parametrize("name", ["airx", "boxset", "cambridge_trauma", "emsas_conf", "greened", "obstetric", "transition"])
def test_plain_table_prices_pass_the_contract(name):
    import collections
    import data_contract as dc
    import scraper
    res, _got = _rcem_read(name)
    row = {"conference_name": "RCEM event", "source_url": "https://rcem.ac.uk/e/", "start_date": "2027-02-24",
           "source_id": 7}
    corpus = scraper._captured_corpus(res.pages, row, ["https://rcem.ac.uk/e/"])
    v = dc.check_tiers(res.tiers, row, dc.ContractContext(source_id=7, writer="scraper", corpus=corpus))
    assert res.tiers and len(v.kept) == len(res.tiers), collections.Counter(c for _t, c, _d in v.rejected)


@pytest.mark.parametrize("table,why", [
    ("<tr><td>Delegate</td><td>£100</td><td>£150</td></tr>", "two prices, no column names"),
    ("<tr><th></th><th>Member</th></tr><tr><td>Non-member delegate</td><td>£100</td></tr>", "member column, non-member row"),
    ("<tr><td>Delegate</td><td>£100 + VAT</td></tr>", "ex-VAT price"),
    ("<tr><td>Delegate</td><td>Book by May for £100</td></tr>", "amount inside prose"),
    ("<tr><td></td><td>£100</td></tr>", "unlabelled price"),
])
def test_plain_table_a_price_it_cannot_label_leaves_the_table_alone(table, why):
    from extractors.pricing_step import _plain_price_tables
    from extractors.pricing_maps_test import TEST_MAPS
    assert _plain_price_tables(f"<table>{table}</table>", TEST_MAPS[7]) == [], why


def test_plain_tables_refused_when_a_hidden_tab_holds_another_price_table():
    """RSM 18 Dec: the 'Non - Member' tab is hidden until clicked; reading only the visible member table (£0) would
    look complete and lose every paid non-member rate."""
    from extractors.pricing_maps_test import TEST_MAPS
    from extractors.pricing_step import NOT_FOUND
    page = ("<main><section class='o-tabs__tab'><h3>Member</h3><table>"
            "<tr><td>RSM Fellow</td><td>£0</td></tr><tr><td>RSM Resident Doctor</td><td>£0</td></tr></table></section>"
            "<section class='o-tabs__tab' hidden='hidden'><h3>Non - Member</h3><table>"
            "<tr><td>Resident Doctor</td><td>£55</td></tr><tr><td>London School of Paediatrics</td><td>£45</td></tr>"
            "</table></section></main>")
    res = read_prices(TEST_MAPS[3], page, "https://www.rsm.ac.uk/events/x/", fetch=lambda u: NOT_FOUND)
    assert not any(t["price_gbp"] == 0 and not t.get("_from_ai") for t in res.tiers)


def test_plain_tables_refused_when_one_label_has_two_prices():
    """EADV 18 Dec: in-person, virtual and one-day tables under one heading -> 'EADV Member · EARLY BIRD' at 3 prices."""
    from extractors.pricing_step import _plain_price_tables
    from extractors.pricing_maps_test import TEST_MAPS
    t = ("<table><tr><th>CATEGORIES</th><th>EARLY BIRD</th></tr><tr><td>EADV Member</td><td>€465</td></tr></table>"
         "<table><tr><th>CATEGORIES</th><th>EARLY BIRD</th></tr><tr><td>EADV Member</td><td>€225</td></tr></table>")
    assert _plain_price_tables(t, TEST_MAPS[81]) == []


def test_ai_rows_beyond_what_the_page_prints_are_not_used(monkeypatch):
    """BSH 4311, 18 Dec 2026: the page prints 'Delegate £0.00 per Attendee' once; the AI made it a member AND a
    non-member row. More rows at an amount than the page prints = made-up rows: the read is not used, stored kept"""
    from extractors import pricing_step as P
    from extractors.pricing_maps import MAPS
    page = (_PF / "58" / "4311_st3_induction_event_render.html").read_text()
    answer = ('{"tiers": [{"label": "Delegate · Member · Standard", "amount_text": "£0.00"},'
              '{"label": "Delegate · Non-Member · Standard", "amount_text": "£0.00"}]}')
    monkeypatch.setattr(P, "_AI", [lambda prompt: answer])
    res = read_prices(MAPS[58], page, "https://b-s-h.org.uk/events/st3-mini-induction/", fetch=lambda u: P.NOT_FOUND)
    assert res.tiers == [] and not res.complete
    assert any("more rows than the page prints" in n for n in res.notes)
    one = '{"tiers": [{"label": "Delegate", "amount_text": "£0.00"}]}'
    monkeypatch.setattr(P, "_AI", [lambda prompt: one])
    res = read_prices(MAPS[58], page, "https://b-s-h.org.uk/events/st3-mini-induction/", fetch=lambda u: P.NOT_FOUND)
    assert [(t["tier_label"], t["price_gbp"]) for t in res.tiers] == [("Delegate", 0.0)]


def test_rcem_map_labels_match_rcem_own_reader_word_for_word():
    """Flag review 18 Dec: before RCEM moves to the new reader, its labels must be the ones RCEM's own reader stores
    (no 'Fees ·' heading prefix on the obstetric page)."""
    from extractors.pricing_maps import MAPS
    from extractors.pricing_step import NOT_FOUND
    res = read_prices(MAPS[7], (_RCEM / "rcem_obstetric_2026-12-18.html").read_text(), "https://rcem.ac.uk/e/",
                      fetch=lambda u: NOT_FOUND)
    assert [(t["tier_label"], t["price_gbp"]) for t in res.tiers] == [
        ("Non-member all grades except student / retired", 240.0), ("Non-member student / retired", 215.0),
        ("Member all grades except student / retired", 140.0), ("Member student / retired", 95.0)]
