"""Dry-run round 2 (19 Dec 2026, branch pricing/dryrun-round2 only): the maps written from the Mac's research
(test_fixtures/pricing_pilot/MAPNOTES_round2.md) read the saved organiser pages, and the reader changes they needed."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
for _k, _v in (("SUPABASE_URL", "http://127.0.0.1:9"), ("SUPABASE_KEY", "x"), ("KIMI_API_KEY", "x")):
    os.environ.setdefault(_k, _v)

import dataclasses  # noqa: E402

import pytest  # noqa: E402

from extractors import pricing_step as P  # noqa: E402
from extractors.pricing_map import PricingMap  # noqa: E402
from extractors.pricing_maps import map_for  # noqa: E402
from extractors.pricing_maps_round2 import ROUND2_MAPS  # noqa: E402
from extractors.pricing_step import read_prices, NOT_FOUND  # noqa: E402

FIX = os.path.join(os.path.dirname(__file__), "test_fixtures", "pricing_pilot")


def _page(sid, name):
    with open(os.path.join(FIX, str(sid), name), encoding="utf-8") as f:
        return f.read()


@pytest.fixture(autouse=True)
def _no_models(monkeypatch):
    monkeypatch.setattr(P, "_AI", [lambda *a, **k: None])
    monkeypatch.setattr(P, "_VISION", [None])


def _amounts(res):
    return sorted((t["price_gbp"], t["currency"]) for t in res.tiers)


def _no_ai(m):
    return dataclasses.replace(m, ai=False)


def test_every_round2_map_is_in_use():
    for sid, m in ROUND2_MAPS.items():
        assert map_for(sid) is m


def test_rcp_pricing_page_reads_member_and_non_member_grids():
    # "RCP member and fellow" title row over "Rate | In person ticket (2 days) | Online ticket": every cell, both tables
    m = dataclasses.replace(ROUND2_MAPS[4], location="page", booking_link_texts=())
    res = read_prices(m, _page(4, "6049_outside_5.html"), "https://rcpmedicine.co.uk/2027/pricing",
                      fetch=lambda u: None)
    assert res.complete and len(res.tiers) == 20
    labels = {t["tier_label"]: t["price_gbp"] for t in res.tiers}
    assert labels["Find your rate · RCP member and fellow · Consultant, SAS · In person ticket"] == 555
    assert labels["Find your rate · RCP member and fellow · Consultant, SAS · Online ticket"] == 350
    assert labels["Non-member · Consultant, SAS · In person ticket"] == 775
    assert labels["Non-member · Other healthcare professional · Online ticket"] == 205


def test_title_row_needs_a_fee_header_below_it():
    from extractors.pricing_tables import parse_pricing_tables
    html = ("<table><tr><td colspan='3'>Opening times</td></tr><tr><td>Day</td><td>Morning</td><td>Evening</td></tr>"
            "<tr><td>Monday</td><td>9</td><td>5</td></tr></table>")
    assert parse_pricing_tables(html, plain_fallback=False) == []


def test_aasld_registration_table():
    res = read_prices(ROUND2_MAPS[87], _page(87, "3022_event.html"), "https://www.aasld.org/x", fetch=lambda u: None)
    assert res.complete and len(res.tiers) == 18
    assert ("Registration Information · Member · Early Bird", 375.0) in {(t["tier_label"], t["price_gbp"])
                                                                         for t in res.tiers}


def test_bsg_ticket_groups_keep_the_two_members_prices_apart():
    res = read_prices(ROUND2_MAPS[130], _page(130, "3170_event.html"), "https://www.bsg.org.uk/events/ibd-360-2027",
                      fetch=lambda u: None)
    assert res.complete
    assert {(t["tier_label"], t["price_gbp"]) for t in res.tiers} == {
        ("1-Day ticket · Members", 50.0), ("1-Day ticket · Non-Members", 100.0),
        ("Full event ticket · Members", 100.0), ("Full event ticket · Non-Members", 200.0)}


def test_worded_note_after_an_amount_is_dropped_but_a_vat_bracket_is_kept():
    assert P._NOTE_AFTER_AMOUNT.sub(r"\1", "Members: £50.00 (Refundable within 10 days of attendance)") == \
        "Members: £50.00"
    assert P._NOTE_AFTER_AMOUNT.sub(r"\1", "Fee: £295.00 (£354.00)") == "Fee: £295.00 (£354.00)"
    assert P._NOTE_AFTER_AMOUNT.sub(r"\1", "Fee: £295.00 (excluding VAT)") == "Fee: £295.00 (excluding VAT)"


def test_baus_fee_lines():
    res = read_prices(_no_ai(ROUND2_MAPS[118]), _page(118, "3347_event.html"), "https://www.baus.org.uk/e/4749",
                      fetch=lambda u: None)
    assert res.complete and _amounts(res) == [(200.0, "GBP"), (250.0, "GBP"), (350.0, "GBP")]


def test_a_fee_line_the_reader_cannot_take_makes_the_lines_read_give_nothing():
    # AANS course site: two short labels read, "Pair registration (… – head and neck surgery). . . $4,000" is over the
    # label word limit. A 2-of-4 set must not look complete: the AI / society reader takes the page instead.
    m = PricingMap(location="page", layout="lines")
    res = read_prices(m, _page(47, "2168_outside_60.html"), "https://www.nmskullbase.org/advanced-training",
                      fetch=lambda u: None)
    assert not res.complete and res.tiers == []


def test_dot_leader_lines_read_as_label_and_amount():
    html = "<ul><li>Attending physician. . . $2,500</li><li>Trainee. . . $1,500</li></ul>"
    res = read_prices(PricingMap(location="page", layout="lines"), html, "https://x.example/c", fetch=lambda u: None)
    assert res.complete and _amounts(res) == [(1500.0, "USD"), (2500.0, "USD")]


def test_side_charge_line_left_unread_does_not_spoil_the_read():
    html = "<p>Delegate: £200</p><p>Cancellation fee: £50</p>"
    res = read_prices(PricingMap(location="page", layout="lines"), html, "https://x.example/c", fetch=lambda u: None)
    assert res.complete and _amounts(res) == [(200.0, "GBP")]


def test_bdiap_registration_subpage():
    event = '<html><body><h1>Approach to Cut-Up</h1><a href="/study_days/approach_to_cut_up/registration.aspx">' \
            'Registration</a></body></html>'
    sub = _page(84, "2969_outside_37.html")
    res = read_prices(ROUND2_MAPS[84], event, "https://bdiap.org/study_days/approach_to_cut_up/default.aspx",
                      fetch=lambda u: sub if u.endswith("registration.aspx") else None)
    assert res.complete and len(res.tiers) == 10


IFOS_EVENT = ('<html><body><h1>CHOLE 2027 - 12th International Conference on Cholesteatoma and Ear Surgery</h1>'
              '<p>Cost: $335 – $670</p><a href="https://www.chole2027.com/">Website</a></body></html>')
CHOLE_HOME = ('<html><head><title>CHOLE 2027</title></head><body><h1>CHOLE 2027 Cholesteatoma and Ear Surgery</h1>'
              '<nav><a href="https://www.chole2027.com/programme/">Programme</a>'
              '<a href="https://www.chole2027.com/registration/">Registration</a>'
              '<a href="https://www.other-congress.example/registration/">Registration</a></nav></body></html>')
CHOLE_EVENT = {"conference_name": "CHOLE 2027 - Cholesteatoma and Ear Surgery", "start_date": "2027-06-06",
               "end_date": "2027-06-09"}


def test_fee_link_hop_reads_the_congress_registration_page():
    pages = {"https://www.chole2027.com/": CHOLE_HOME,
             "https://www.chole2027.com/registration/": _page(54, "4110_outside_9.html")}
    seen = []

    def fetch(u):
        seen.append(u)
        return pages.get(u, NOT_FOUND)

    res = read_prices(_no_ai(ROUND2_MAPS[54]), IFOS_EVENT, "https://ifosworld.org/event/chole-2027/", fetch=fetch,
                      event=CHOLE_EVENT)
    assert res.complete and res.location == "booking_page" and len(res.tiers) == 18
    assert all(t["currency"] == "EUR" for t in res.tiers)
    assert "https://www.other-congress.example/registration/" not in seen
    assert any("one link past the booking page" in n for n in res.notes)


def test_fee_link_hop_never_leaves_the_booking_site():
    home = CHOLE_HOME.replace('href="https://www.chole2027.com/registration/"',
                              'href="https://tickets.elsewhere.example/registration/"')
    pages = {"https://www.chole2027.com/": home,
             "https://tickets.elsewhere.example/registration/": _page(54, "4110_outside_9.html")}
    res = read_prices(_no_ai(ROUND2_MAPS[54]), IFOS_EVENT, "https://ifosworld.org/event/chole-2027/",
                      fetch=lambda u: pages.get(u, NOT_FOUND), event=CHOLE_EVENT)
    assert not res.complete and res.tiers == []
    assert any("no fee link" in n for n in res.notes)


def test_fee_link_hop_refuses_a_bot_check():
    pages = {"https://www.chole2027.com/": CHOLE_HOME,
             "https://www.chole2027.com/registration/":
                 "<html><title>Just a moment...</title><body>Checking your browser before accessing</body></html>"}
    res = read_prices(_no_ai(ROUND2_MAPS[54]), IFOS_EVENT, "https://ifosworld.org/event/chole-2027/",
                      fetch=lambda u: pages.get(u, NOT_FOUND), event=CHOLE_EVENT)
    assert not res.complete and res.tiers == []


def test_fee_link_hop_is_off_for_maps_without_fee_link_texts():
    pages = {"https://www.chole2027.com/": CHOLE_HOME,
             "https://www.chole2027.com/registration/": _page(54, "4110_outside_9.html")}
    m = dataclasses.replace(_no_ai(ROUND2_MAPS[54]), booking_fee_link_texts=())
    res = read_prices(m, IFOS_EVENT, "https://ifosworld.org/event/chole-2027/",
                      fetch=lambda u: pages.get(u, NOT_FOUND), event=CHOLE_EVENT)
    assert not res.complete and res.tiers == []


def test_ai_label_parts_written_as_null_are_dropped():
    tiers = [{"tier_label": "Registration and Fees · HIS Members · null", "price_gbp": 125.0, "currency": "GBP"},
             {"tier_label": "Non-members · None", "price_gbp": 225.0, "currency": "GBP"}]
    out, _ = P._ai_tidy(tiers)
    assert [t["tier_label"] for t in out] == ["Registration and Fees · HIS Members", "Non-members"]


def test_a_ticket_that_includes_membership_is_not_an_ignored_membership_row():
    m = PricingMap(location="page", layout="table", ignore=("membership",))
    out = P._finish([
        {"tier_label": "Registration · Nonmember (includes 1 Year Regular Membership) · Late", "price_gbp": 900.0,
         "currency": "USD"},
        {"tier_label": "Annual membership", "price_gbp": 90.0, "currency": "USD"}], m, "https://x.example/", "own_page")
    assert [t["price_gbp"] for t in out] == [900.0]


@pytest.mark.parametrize("fmt, expected", [
    ("online", [(0.0, "GBP"), (60.0, "GBP"), (120.0, "GBP")]),
    ("in_person", [(30.0, "GBP"), (40.0, "GBP"), (80.0, "GBP"), (140.0, "GBP")]),
])
def test_rcp_page_selling_both_formats_reads_the_events_own_format(fmt, expected):
    # RCP 5971 (online) got the in-person £80 row and "· Free" labels in round 2
    m = dataclasses.replace(ROUND2_MAPS[4], booking_link_texts=())
    res = read_prices(m, _page(4, "5971_event.html"), "https://rcpconferences.co.uk/RCP-call-the-medical-registrar",
                      fetch=lambda u: None, event={"conference_name": "Call the medical registrar 2027",
                                                   "event_format": fmt})
    assert res.complete and _amounts(res) == expected
    assert not any("Free" in t["tier_label"] for t in res.tiers)


def test_rcp_page_selling_both_formats_is_not_read_for_a_hybrid_event():
    m = dataclasses.replace(ROUND2_MAPS[4], booking_link_texts=())
    res = read_prices(m, _page(4, "5971_event.html"), "https://rcpconferences.co.uk/RCP-call-the-medical-registrar",
                      fetch=lambda u: None, event={"conference_name": "Call the medical registrar 2027",
                                                   "event_format": "hybrid"})
    assert not res.complete and res.tiers == []


def test_free_cell_is_a_zero_price_only_when_the_table_has_one_currency():
    grid = [["Members", "Free"], ["Non-members", "£60"]]
    got = P._grid_table_tiers(grid, "g")
    assert [(t["tier_label"], t["price_gbp"], t["currency"]) for t in got] == [("Members", 0.0, "GBP"),
                                                                                ("Non-members", 60.0, "GBP")]
    assert P._grid_table_tiers([["Members", "Free"], ["Lunch", "Free"]], "g") == []


def test_ese_stay_contribution_is_not_a_ticket():
    """ESE 3998 (round-2 unclear): the school's only charge, 'contribution towards the cost of your stay', is
    accommodation for successful applicants; the ESE map drops it, so nothing is read (and the reader fallback drops it
    too: same ignore words)."""
    m = map_for(163)
    assert any("cost of your stay" in w for w in m.ignore)
    html = ("<html><body><h1>ESE Obesity and Endocrinology School 2027</h1><table>"
            "<tr><th>Fee</th><th>Amount</th></tr>"
            "<tr><td>Contribution towards the cost of your stay</td><td>EUR 390.00</td></tr>"
            "</table></body></html>")
    res = read_prices(m, html, "https://www.ese-hormones.org/obesity-school-2027/",
                      event={"conference_name": "ESE Obesity and Endocrinology School 2027"})
    assert not res.tiers
    label = "ESE Obesity and Endocrinology School 2027 · contribution towards the cost of your stay".lower()
    assert any(w in label for w in m.ignore)


def test_ese_fee_grid_still_read():
    m = map_for(163)
    html = ("<html><body><h1>ESE Clinical Update 2027</h1><table>"
            "<tr><th>Category</th><th>Fee</th></tr>"
            "<tr><td>ESE Member</td><td>EUR 145.00</td></tr><tr><td>Non-Member</td><td>EUR 250.00</td></tr>"
            "</table></body></html>")
    res = read_prices(m, html, "https://www.ese-hormones.org/clinical-update-2027/",
                      event={"conference_name": "ESE Clinical Update 2027"})
    assert _amounts(res) == [(145.0, "EUR"), (250.0, "EUR")]


def test_esicm_member_rows_kept_membership_fee_dropped():
    """ESICM 2765 (21 Dec 2026): 'ESICM Member (2027 membership required)' is a ticket for members, not a membership
    fee. The ESICM map keeps those rows and still drops a real membership charge."""
    from extractors.pricing_maps import map_for
    from extractors.pricing_step import _finish
    pmap = map_for(67)
    rows = [
        {"tier_label": "ESICM Member (2027 membership required)", "price_gbp": 350, "currency": "EUR"},
        {"tier_label": "NON-Member", "price_gbp": 560, "currency": "EUR"},
        {"tier_label": "ESICM Member N&AHP (2027 membership required)", "price_gbp": 150, "currency": "EUR"},
        {"tier_label": "ESICM Member & Current Datathon Participant (2027 membership required)", "price_gbp": 250,
         "currency": "EUR"},
        {"tier_label": "ESICM annual membership fee", "price_gbp": 120, "currency": "EUR"},
        {"tier_label": "Hotel accommodation", "price_gbp": 200, "currency": "EUR"},
    ]
    kept = [t["price_gbp"] for t in _finish(rows, pmap, "https://www.humanitasedu.it/event/x/", "strong")]
    assert kept == [350, 560, 150, 250]
    # other sources keep the plain 'membership' ignore word
    assert "membership" in map_for(60).ignore
