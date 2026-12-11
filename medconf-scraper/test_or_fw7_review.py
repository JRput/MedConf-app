"""Ticket OR-FW7 (2026-12-11): the four verified findings of the blind review OR-V2 of OR-FW5 + OR-FW6 (3a39af4..0d18df5),
fixed before the data contract is switched on for every source. Owner rule (binding): a stored value changes only when a
complete read finds a different value with evidence, or a specific rule shows it is wrong; missing evidence alone flags
it, it never removes it. Correct beats complete. The 2026-10-27 incident (109 events "Free" from a lone £0 tier evidenced
by a "Press Representatives | Free of charge" row) must never come back.

  H1  a GENERIC £0 tier ('Registration · Free', 'Free', 'Free of charge') was evidenced by any free word within three lines
      of a registration / fee word - a press / children / lunch line beside paid rates; and the stored-price net kept a
      stored lone £0 against a complete read of the paid rates (label-free amount fallback).
  M1  the net's label-free fallback shielded a whole stored set whenever one stored amount was printed on any fee line
      ("Society members save £200 on the registration fee"), with no size check.
  M2  a stored city was nulled as "online" on an incidental mention ("Explore our webinars", "FDI webinar series",
      "also available as an e-learning course").
  M3  a sibling sub-event row ("ACPGBI 2027 Annual Meeting Gala Dinner") claimed the meeting's registration / call-for-
      abstracts pages as STRONG own_slug.
  L1  "This webinar is free to join." is a printed free price again (the only "free to join" that is one).
Tests named test_red_* fail on 0d18df5; test_guard_* pin behaviour that must not move. Synthetic fixtures, no network, no
real database.
"""
from __future__ import annotations

import copy

import data_contract as dc
import database
from evidence import EvidenceText as E
from extractors import discovery
from test_fw5_review_fixes import ABOUT, URL, ctx, install, on, row, tier  # noqa: F401 (fixture)
from test_or_fw5_switchon import BSG_PAGE, BSG_ROW, BSG_URL, FDI_PAGE, FDI_ROW, FDI_URL
from test_or_fw6_identity import CFA, CFA_URL, HOST, MEETING, cfa_page

OWNTXT = "AKI Course 2027\n" + ABOUT + "\n"
FLAG = "stored_tiers_kept_unconfirmed"
GENERIC_FREE = ("Registration · Free", "Free", "Free of charge")


def codes(v):
    return {(r.field, r.reason_code) for r in v.rejections}


def flagged(v):
    return {r.field for r in v.flags}


def own(body):
    return E(URL, "own_page", "page", OWNTXT + body)


def _legacy(label, price, i, cur="EUR"):
    """a stored tier written before the contract: no evidence page recorded"""
    return dict(tier(label, price, cur, evidence_url=None, evidence_identity=None), id=i, conference_id=1)


def _run(monkeypatch, stored, proposals, corpus):
    r = row()
    sb = install(monkeypatch, conferences=[r], pricing_tiers=copy.deepcopy(stored), data_quarantine=[])
    res = database.replace_pricing_tiers(r["id"], copy.deepcopy(list(proposals)), ctx=ctx(r["source_id"], corpus=list(corpus)),
                                         conf=r)
    return sb, res


def _prices(sb):
    return sorted(t["price_gbp"] for t in sb.tables["pricing_tiers"])


# ============================================================================================ H1. generic free tier
PAID = "Registration fees\nMember: €450\nNon-member: €650\n"
OTHER_CATEGORY_FREE = {
    "press": PAID + "Press Representatives | Free of charge",
    "children": PAID + "Accompanying children under 12: free",
    "lunch": "Registration\nMember: €450\nNon-member: €650\nLunch and refreshments are free.",
    "students": PAID + "Students: free",
}


def test_red_h1_another_categorys_free_line_is_no_evidence_for_a_generic_free_tier():
    """red on 0d18df5: the free word sat within 3 lines of 'Registration fees' -> a generic £0 tier was kept."""
    for name, body in OTHER_CATEGORY_FREE.items():
        for lab in GENERIC_FREE:
            v = dc.check_tiers([tier(lab, 0, "EUR")], row(), ctx(corpus=[own(body)]))
            assert not v.kept, (name, lab)
            assert v.rejected[0][1] == dc.FEE_NO_EVIDENCE, (name, lab)


def test_red_h1_a_new_set_never_writes_the_press_free_row(monkeypatch, on):
    """red on 0d18df5: Member 450, Non-member 650 AND 'Registration · Free' £0 were all written - the event reads "Free"."""
    props = [tier("Member", 450, "EUR"), tier("Non-member", 650, "EUR"), tier("Registration · Free", 0, "EUR")]
    sb, _res = _run(monkeypatch, [], props, [own(OTHER_CATEGORY_FREE["press"])])
    assert _prices(sb) == [450, 650]


def test_red_h1_a_stored_lone_free_tier_is_replaced_by_a_complete_paid_read(monkeypatch, on):
    """red on 0d18df5: the label-free net found "Free of charge" (£0) on the press line and kept the stored false 'Free'
    (stored_tiers_kept_unconfirmed); 3a39af4 replaced it. The removed £0 is copied to the holding table first."""
    for name in ("press", "children"):
        for lab in GENERIC_FREE:
            stored = [_legacy(lab, 0, 1)]
            sb, res = _run(monkeypatch, stored, [tier("Member", 450, "EUR"), tier("Non-member", 650, "EUR")],
                           [own(OTHER_CATEGORY_FREE[name])])
            assert _prices(sb) == [450, 650], (name, lab)
            assert res["unconfirmed"] == 0 and res["removed"] == 1, (name, lab)
            assert [q for q in sb.tables["data_quarantine"] if q.get("old_value")], (name, lab)


def test_red_h1_the_shared_stored_rule_lets_the_remediator_replace_a_false_free(monkeypatch, on):
    """red on 0d18df5: _stored_tiers_unconfirmed (shared with _remediator_may_replace) blocked the false-Free replace."""
    install(monkeypatch, conferences=[row()], pricing_tiers=[], data_quarantine=[])
    why, _n = database._stored_tiers_unconfirmed(
        [_legacy("Registration · Free", 0, 1)], [tier("Member", 450, "EUR"), tier("Non-member", 650, "EUR")], [], row(),
        ctx(14, corpus=[own(OTHER_CATEGORY_FREE["press"])]), False, False)
    assert why == []


def test_red_h1_a_heading_above_is_no_evidence_for_a_generic_free_tier():
    """red on 0d18df5: "Registration fees" two lines above a bare "Free" cell (another event's card, a category row) was
    enough; a generic free tier now needs its statement on the free word's own line."""
    for body in ("Registration fees\nFree", "Registration fees\nFew tickets left\nFree\nGet tickets"):
        for lab in GENERIC_FREE:
            assert not dc.check_tiers([tier(lab, 0)], row(), ctx(corpus=[own(body)])).kept, (body, lab)


def test_guard_h1_a_statement_that_the_event_is_free_still_counts():
    for lab in GENERIC_FREE:
        assert dc.check_tiers([tier(lab, 0)], row(), ctx(corpus=[own("Registration\nThis event is free to attend.")])).kept
    # (a bare 'Free' label on other pages is refused earlier by fee_rules' label rule - unchanged here)
    for body in ("Registration is free for all delegates.", "Registration fee: £0"):
        assert dc.check_tiers([tier("Registration · Free", 0)], row(), ctx(corpus=[own(body)])).kept, body


def test_red_h1_a_direct_statement_on_its_own_line_counts():
    """red on 0d18df5 (no registration word within 3 lines): the strict rule names the statements it accepts instead."""
    for body in ("This course is free of charge.", "There is no registration fee for this meeting.", "Admission: free"):
        assert dc.check_tiers([tier("Registration · Free", 0)], row(), ctx(corpus=[own(body)])).kept, body


def test_red_h1_free_for_a_group_is_no_free_event():
    """red on 0d18df5: "free of charge for NHS staff" beside paid rates made the event read "Free"."""
    for body in (PAID + "Registration is free of charge for NHS staff.", PAID + "This course is free of charge for NHS staff."):
        assert not dc.check_tiers([tier("Registration · Free", 0, "EUR")], row(), ctx(corpus=[own(body)])).kept, body


def test_guard_h1_a_category_free_tier_is_judged_by_its_own_label():
    """a label with a distinctive word keeps the OR-FW5 rule (its word on the line or the 3 lines above)."""
    for lab, body in (("Trainees · Free", "Fees\nTrainees\nFree\nConsultants\n£120"),
                      ("Members · Free", "Registration fees\nMembers: Free\nNon-members: £50"),
                      ("Members", "Registration fees\nMembers: £0\nNon-members: £50")):
        assert dc.check_tiers([tier(lab, 0)], row(), ctx(corpus=[own(body)])).kept, lab


def test_guard_h1_a_genuinely_free_events_stored_free_tier_is_never_removed_by_a_read_without_prices(monkeypatch, on):
    """owner rule: missing evidence flags, it never removes - a stored £0 with nothing kept tonight stays."""
    stored = [_legacy("Registration · Free", 0, 1)]
    sb, res = _run(monkeypatch, stored, [], [own("Registration fees\nFree")])
    assert _prices(sb) == [0] and res["removed"] == 0


# ============================================================================================ L1. "free to join"
def test_red_l1_this_webinar_is_free_to_join_is_a_free_price():
    """red on 0d18df5 (accepted at 3a39af4): "free to join" was treated as a permission everywhere."""
    page = own("Registration\nThis webinar is free to join.")
    assert dc.check_tiers([tier("Webinar · Free", 0)], row(), ctx(corpus=[page])).kept
    page = own("Registration is free to join for all delegates.")
    assert dc.check_tiers([tier("Free registration", 0)], row(), ctx(corpus=[page])).kept


def test_guard_l1_free_to_join_the_society_is_no_price():
    page = own("Registration fees\nMembers are free to join the society's network.\nNon-members: £50")
    assert not dc.check_tiers([tier("Members · Free", 0)], row(), ctx(corpus=[page])).kept
    page = own("Registration fees\nPress Representatives: free to join\nMember: €450")
    assert not dc.check_tiers([tier("Registration · Free", 0, "EUR")], row(), ctx(corpus=[page])).kept


# ============================================================================================ M1. the net's size check
PAD = "\nPayment is by card.\nInvoices on request.\nCancellations in writing.\nCPD applied for.\n"


def test_red_m1_a_saving_line_does_not_pin_old_prices_against_an_equal_read(monkeypatch, on):
    """red on 0d18df5: stored £300 / £200, complete read £350 / £250; "save £200 on the registration fee" kept the old set."""
    for tail in ("Society members save £200 on the registration fee.",
                 "Group bookings: book five places and save £200 on the registration fee.",
                 "Payment by invoice is available for registration orders over £200."):
        stored = [_legacy("Delegate", 300, 1, "GBP"), _legacy("Trainee", 200, 2, "GBP")]
        sb, res = _run(monkeypatch, stored, [tier("Delegate", 350), tier("Trainee", 250)],
                       [own("Registration fees\nDelegate: £350\nTrainee: £250" + PAD + tail)])
        assert _prices(sb) == [250, 350] and res["removed"] == 2 and res["unconfirmed"] == 0, tail


def test_red_m1_a_saving_line_is_no_ticket_line_for_a_smaller_read(monkeypatch, on):
    """red on 0d18df5: a smaller read (2 < 3) still runs the label-free net, but a saving / order-threshold line is no
    ticket line - the stored £200 is not "still on the page"."""
    for tail in ("Society members save £200 on the registration fee.",
                 "Payment by invoice is available for registration orders over £200.",
                 "A limited number of bursaries of £200 towards the registration fee are available."):
        stored = [_legacy("Delegate", 300, 1, "GBP"), _legacy("Trainee", 200, 2, "GBP"), _legacy("Retired", 100, 3, "GBP")]
        sb, res = _run(monkeypatch, stored, [tier("Delegate", 350), tier("Trainee", 250)],
                       [own("Registration fees\nDelegate: £350\nTrainee: £250" + PAD + tail)])
        assert _prices(sb) == [250, 350] and res["unconfirmed"] == 0, tail


def test_guard_m1_a_smaller_read_still_keeps_amounts_on_ticket_lines(monkeypatch, on):
    """guard (EADV #2953 / #4335 shape): 2 < 3 and the stored £200 still printed on a ticket line -> the set stays."""
    stored = [_legacy("Delegate", 300, 1, "GBP"), _legacy("Trainee rate", 200, 2, "GBP"), _legacy("Retired", 100, 3, "GBP")]
    page = own("Registration fees\nDelegate: £350\nTrainee: £250\nNurses and AHPs: £200")
    sb, res = _run(monkeypatch, stored, [tier("Delegate", 350), tier("Trainee", 250)], [page])
    assert _prices(sb) == [100, 200, 300] and res["unconfirmed"] == 1


def test_guard_m1_eadv_4335_equal_size_read_keeps_the_grid_amounts(monkeypatch, on):
    """guard (OR-FW7 pre-flight, live 2026-12-11): #4335 read 3 tiers (three nurse rates) against 3 stored; the stored
    €400 / €700 are still printed in the registration grids -> the set stays (flagged), as at 0d18df5."""
    from test_or_fw5_switchon import EADV_GRIDS, OWN, REG
    stored = [dict(_legacy("1-day ticket includes", 400, 1), evidence_url=REG, evidence_identity="strong"),
              dict(_legacy("Virtual Ticket includes", 700, 2), evidence_url=REG, evidence_identity="strong"),
              dict(_legacy("EADV Nurse Member", 80, 3), evidence_url=REG, evidence_identity="strong")]
    proposals = [tier(lab, p, "EUR", evidence_url=REG, evidence_identity="strong")
                 for lab, p in (("EADV Nurse Member", 80), ("Nurse", 200), ("Non Member Nurse", 130))]
    sb, res = _run(monkeypatch, stored, proposals, [OWN, EADV_GRIDS])
    assert _prices(sb) == [80, 400, 700] and res["unconfirmed"] == 1 and res["removed"] == 0


def test_guard_m1_a_larger_read_is_a_price_change(monkeypatch, on):
    """a read that keeps MORE tiers than stored replaces the set even when an old amount is printed on a ticket line."""
    stored = [_legacy("Delegate", 300, 1, "GBP"), _legacy("Trainee", 200, 2, "GBP")]
    page = own("Registration fees\nDelegate: £350\nTrainee: £250\nStudent: £200")
    sb, res = _run(monkeypatch, stored, [tier("Delegate", 350), tier("Trainee", 250), tier("Student", 200)], [page])
    assert _prices(sb) == [200, 250, 350] and res["unconfirmed"] == 0


# ============================================================================================ M2. online statement
def test_red_m2_an_incidental_online_mention_keeps_fdi_3713_city():
    """red on 0d18df5: bare 'webinars' / 'e-learning course' anywhere in the main content nulled the stored Phnom Penh."""
    for extra in ("\nExplore our webinars and online courses on dental practice.",
                  "\nRelated: FDI webinar series",
                  "\nThis event is also available as an e-learning course afterwards."):
        v = dc.check_conference({}, dict(FDI_ROW), ctx(63, corpus=[E(FDI_URL, "own_page", "page", FDI_PAGE + extra)]))
        assert "city" not in v.row and ("city", dc.LOCATION_ONLINE_WITH_VENUE) not in codes(v), extra
        assert "city" in flagged(v), extra


def test_guard_m2_bsg_4626_webinar_page_still_loses_its_footer_london():
    v = dc.check_conference({}, dict(BSG_ROW), ctx(130, corpus=[E(BSG_URL, "own_page", "page", BSG_PAGE)]))
    assert v.row["city"] is None and ("city", dc.LOCATION_ONLINE_WITH_VENUE) in codes(v)
    v = dc.check_conference({}, dict(BSG_ROW, conference_name="BSG webinar: Rome V"), ctx(130))
    assert v.row["city"] is None


def test_guard_m2_a_statement_about_this_event_still_removes_a_stored_place():
    """the accepted phrases are a subset of 0d18df5's (_COURSE_ONLINE_RX): no stored place goes that 0d18df5 kept."""
    for line in ("This course is delivered fully online.", "This is an online course for dental teams.",
                 "Join us for this webinar on modern dentistry.", "Delivered online only."):
        page = E(FDI_URL, "own_page", "page", FDI_PAGE.replace("Book online\n", "") + "\n" + line)
        v = dc.check_conference({}, dict(FDI_ROW), ctx(63, corpus=[page]))
        assert v.row.get("city", "x") is None and ("city", dc.LOCATION_ONLINE_WITH_VENUE) in codes(v), line


# ============================================================================================ M3. own-slug remainder
REG_URL = HOST + "/acpgbi_2027_annual_meeting_registration.aspx"


def _ident(r, url, html, titles=()):
    return discovery.page_identity(r, url, html, discovery._to_text(html), own=discovery.own_paths(r),
                                   shell_titles=list(titles))


def _sibling(i, title, slug):
    u = HOST + f"/events/{i}/{slug}"
    return dict(MEETING, id=i, conference_name=title, booking_url=u, source_url=u)


SIBLINGS = (_sibling(1900, "ACPGBI 2027 Annual Meeting Gala Dinner", "acpgbi_2027_annual_meeting_gala_dinner"),
            _sibling(1901, "ACPGBI 2027 Annual Meeting Trainees Session", "acpgbi_2027_annual_meeting_trainees_session"))


def test_red_m3_a_sibling_sub_event_claims_none_of_the_meetings_pages():
    """red on 0d18df5: with no parent title among the shells, the dinner / trainees rows got STRONG own_slug."""
    for r in SIBLINGS:
        for url, html in ((REG_URL, cfa_page("ACPGBI 2027 Annual Meeting: Registration")), (CFA_URL, CFA)):
            assert _ident(r, url, html) != (discovery.STRONG, "own_slug"), (r["conference_name"], url)


def test_guard_m3_the_meetings_own_slug_pages_stay_strong():
    """#1888: remainder 'brighton' = the row's city (stored) or, with none stored, a gazetteer place its title names."""
    for r in (MEETING, dict(MEETING, city="Brighton", venue_name="Brighton Centre")):
        assert _ident(r, CFA_URL, CFA) == (discovery.STRONG, "own_slug")


def test_red_m3_a_slug_tail_that_is_not_the_rows_place_is_no_own_slug():
    """red on 0d18df5: the event slug's 'brighton' tail was never compared with the row's own place."""
    assert _ident(dict(MEETING, city="Leeds"), CFA_URL, CFA) != (discovery.STRONG, "own_slug")


def test_contract_version_bumped():
    assert dc.CONTRACT_VERSION == "2026-12-11.6"
