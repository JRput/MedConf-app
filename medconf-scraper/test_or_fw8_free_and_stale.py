"""Ticket OR-FW8 (2026-12-11): the two MEDIUM review notes left on the data-contract price evidence by the OR-FW7 review,
closed before the contract is switched on for every source. Owner rule (binding): a stored value changes only when a
complete read finds a different value with evidence, or a specific rule shows it is wrong; missing evidence flags, it never
removes. Correct beats complete. The 2026-10-27 incident (109 events "Free" from a lone generic £0 tier beside paid rates)
must never come back.

  N1  a sentence about a SUB-event ("The pre-congress workshop is free.", "The opening lecture is free and open to the
      public.", "The Sunday welcome session is free.", "Day 3 training session will be free.") evidenced a GENERIC Free tier
      ('Registration · Free' / 'Free' / 'Free of charge') beside paid rates, and so did "Registration: Free (first 20 places
      only)". Fixed twice over: (a) evidence._ZERO_EVENT_FREE_RX needs "this <event noun>" and the line names no sub-event
      modifier; (b) a SET-LEVEL rule in data_contract.check_tiers: a generic Free / £0 tier is refused (FEE_FREE_BESIDE_PAID)
      when the same kept set holds any paid tier - the directory lists an event by its lowest tier, so the £0 would make a
      priced event read "Free". Distinctive zero labels ('Members · Free', 'Trainees · Free') and a genuinely free event
      (the generic Free tier alone) are untouched.
  N2  the stored-price net's label-free fallback was shielded by a fee-word line that is no ticket line ("Late registration
      surcharge: £200", "...includes £200 VAT", "Registration fee reduced by £200...", "£200 off the registration fee...",
      "Last year's registration fee was £200."): a same-size complete read kept the stale stored prices.
Tests named test_red_* fail on 1319e8a; test_guard_* pin behaviour that must not move. Synthetic fixtures, no network, no
real database.
"""
from __future__ import annotations

import copy

import data_contract as dc
import database
from evidence import EvidenceText as E
from test_fw5_review_fixes import ABOUT, URL, ctx, install, on, row, tier  # noqa: F401 (fixture)

OWNTXT = "AKI Course 2027\n" + ABOUT + "\n"
GENERIC_FREE = ("Registration · Free", "Free", "Free of charge")
PAID = "Registration fees\nMember: €450\nNon-member: €650\n"
SUB_EVENT_FREE = (
    "The pre-congress workshop is free.",
    "The opening lecture is free and open to the public.",
    "The Sunday welcome session is free.",
    "Day 3 training session will be free.",
)
LIMITED_FREE = "Registration: Free (first 20 places only)"
ALL_FIVE = SUB_EVENT_FREE + (LIMITED_FREE,)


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


def _paid_set(free_label="Registration · Free"):
    return [tier("Member", 450, "EUR"), tier("Non-member", 650, "EUR"), tier(free_label, 0, "EUR")]


# ============================================================================================ N1 (a) the sentence
def test_red_n1a_a_sub_event_sentence_is_no_evidence_for_a_generic_free_tier():
    """red on 1319e8a: 'The pre-congress workshop is free.' matched _ZERO_EVENT_FREE_RX -> the generic £0 was kept."""
    for line in SUB_EVENT_FREE:
        for lab in GENERIC_FREE:
            v = dc.check_tiers([tier(lab, 0, "EUR")], row(), ctx(corpus=[own(PAID + line)]))
            assert not v.kept, (line, lab)
            assert v.rejected[0][1] == dc.FEE_NO_EVIDENCE, (line, lab)


def test_red_n1a_this_event_noun_with_a_sub_event_modifier_is_no_statement_about_the_event():
    """'this' directly before the noun, and no sub-event word on the line ('This session on Sunday is free')."""
    for line in ("This session on Sunday is free.", "This workshop on day 2 is free of charge.",
                 "This satellite symposium is free.", "This evening meeting is free.", "This closing lecture is free."):
        assert not dc.check_tiers([tier("Registration · Free", 0, "EUR")], row(), ctx(corpus=[own(PAID + line)])).kept, line


def test_guard_n1a_a_statement_about_this_event_still_counts():
    for line in ("This event is free to attend.", "This course is free of charge.", "This meeting is completely free.",
                 "This conference will be free."):
        for lab in GENERIC_FREE[:1]:
            assert dc.check_tiers([tier(lab, 0)], row(), ctx(corpus=[own("Registration\n" + line)])).kept, line


# ============================================================================================ N1 (b) the set
def test_red_n1b_a_generic_free_tier_beside_paid_tiers_is_refused_for_all_five_lines():
    """red on 1319e8a: proposals {€450, €650, 'Registration · Free' £0} kept the £0 on each of the five repro lines."""
    for line in ALL_FIVE:
        for lab in GENERIC_FREE:
            props = [tier("Member", 450, "EUR"), tier("Non-member", 650, "EUR"), tier(lab, 0, "EUR")]
            v = dc.check_tiers(props, row(), ctx(corpus=[own(PAID + line)]))
            assert sorted(k["price_gbp"] for k in v.kept) == [450, 650], (line, lab)
            why = [r[1] for r in v.rejected if r[0]["price_gbp"] == 0]
            # the sub-event sentences are refused earlier (no evidence, N1a); the limited-places line only by the set rule
            assert why == ([dc.FEE_FREE_BESIDE_PAID] if line == LIMITED_FREE else [dc.FEE_NO_EVIDENCE]), (line, lab)


def test_red_n1b_the_rule_holds_even_when_the_page_says_this_event_is_free():
    """the set-level rule does not depend on the evidence: a page that contradicts itself still lists paid rates."""
    page = own(PAID + "This event is free to attend.")
    v = dc.check_tiers(_paid_set(), row(), ctx(corpus=[page]))
    assert sorted(k["price_gbp"] for k in v.kept) == [450, 650]
    assert [r[1] for r in v.rejected] == [dc.FEE_FREE_BESIDE_PAID]
    assert dc.FEE_FREE_BESIDE_PAID in dc.ALL_REASON_CODES


def test_red_n1b_a_new_set_never_writes_the_generic_free_row(monkeypatch, on):
    for line in ALL_FIVE:
        sb, _res = _run(monkeypatch, [], _paid_set(), [own(PAID + line)])
        assert _prices(sb) == [450, 650], line


def test_red_n1b_a_stored_lone_free_tier_is_replaced_by_a_complete_paid_read(monkeypatch, on):
    """red on 1319e8a ('Registration: Free (first 20 places only)'): the lone stored £0 still passed check_tiers on its own
    and was carried beside tonight's paid tiers (stored_price_still_on_page). Removing a generic Free beside paid tiers
    is the one removal OR-FW8 allows; the £0 is copied to the holding table first."""
    for line in ALL_FIVE:
        for lab in GENERIC_FREE:
            sb, res = _run(monkeypatch, [_legacy(lab, 0, 1)], [tier("Member", 450, "EUR"), tier("Non-member", 650, "EUR")],
                           [own(PAID + line)])
            assert _prices(sb) == [450, 650], (line, lab)
            assert res["unconfirmed"] == 0 and res["removed"] == 1, (line, lab)
            assert [q for q in sb.tables["data_quarantine"] if q.get("old_value")], (line, lab)


def test_guard_n1b_a_genuinely_free_event_keeps_its_lone_generic_free_tier(monkeypatch, on):
    for lab in GENERIC_FREE[:1]:
        v = dc.check_tiers([tier(lab, 0, "EUR")], row(), ctx(corpus=[own("Registration\nThis event is free to attend.")]))
        assert [k["price_gbp"] for k in v.kept] == [0]
    sb, _res = _run(monkeypatch, [], [tier("Registration · Free", 0, "EUR")], [own("Registration\nThis event is free to attend.")])
    assert _prices(sb) == [0]


def test_guard_n1b_a_stored_lone_free_tier_survives_a_read_without_prices(monkeypatch, on):
    stored = [_legacy("Registration · Free", 0, 1)]
    sb, res = _run(monkeypatch, stored, [], [own("Registration\nThis event is free to attend.")])
    assert _prices(sb) == [0] and res["removed"] == 0


def test_guard_n1b_a_distinctive_zero_label_beside_paid_tiers_is_written(monkeypatch, on):
    page = own("Registration fees\nMembers: Free\nTrainees: £0\nNon-members: £50\nConsultants: £120")
    props = [tier("Members · Free", 0), tier("Student · £0", 0), tier("Trainees · Free", 0),
             tier("Non-members", 50), tier("Consultants", 120)]
    props[1]["tier_label"] = "Trainees"
    v = dc.check_tiers([props[0], props[2], props[3], props[4]], row(), ctx(corpus=[page]))
    assert sorted(k["price_gbp"] for k in v.kept) == [0, 0, 50, 120]
    sb, _res = _run(monkeypatch, [], [props[0], props[3], props[4]], [page])
    assert _prices(sb) == [0, 50, 120]


def test_guard_n1b_a_distinctive_free_label_stays_beside_paid_tiers_when_stored(monkeypatch, on):
    page = own("Registration fees\nMembers: Free\nNon-members: £50")
    stored = [dict(_legacy("Members · Free", 0, 1, "GBP")), dict(_legacy("Non-members", 40, 2, "GBP"))]
    sb, res = _run(monkeypatch, stored, [tier("Members · Free", 0), tier("Non-members", 50)], [page])
    assert _prices(sb) == [0, 50]


# ============================================================================================ N2 the stored-price net
PAD = "\nPayment is by card.\nInvoices on request.\nCancellations in writing.\nCPD applied for.\n"
NOT_TICKET_LINES = (
    "Late registration surcharge: £200",
    "Registration includes £200 VAT",
    "Registration fee reduced by £200 for groups of five or more.",
    "£200 off the registration fee for early payers.",
    "Last year's registration fee was £200.",
)


def test_red_n2_a_fee_word_line_that_is_no_ticket_does_not_pin_old_prices(monkeypatch, on):
    """red on 1319e8a: stored £300 / £200, complete same-size read £350 / £250; each line printed the old £200 on a fee-word
    line (not a ticket) and the label-free fallback kept the stale set."""
    for tail in NOT_TICKET_LINES:
        stored = [_legacy("Delegate", 300, 1, "GBP"), _legacy("Trainee", 200, 2, "GBP")]
        sb, res = _run(monkeypatch, stored, [tier("Delegate", 350), tier("Trainee", 250)],
                       [own("Registration fees\nDelegate: £350\nTrainee: £250" + PAD + tail)])
        assert _prices(sb) == [250, 350] and res["removed"] == 2 and res["unconfirmed"] == 0, tail


def test_red_n2_the_same_lines_do_not_pin_old_prices_against_a_smaller_read(monkeypatch, on):
    for tail in NOT_TICKET_LINES:
        stored = [_legacy("Delegate", 300, 1, "GBP"), _legacy("Trainee", 200, 2, "GBP"), _legacy("Retired", 100, 3, "GBP")]
        sb, res = _run(monkeypatch, stored, [tier("Delegate", 350), tier("Trainee", 250)],
                       [own("Registration fees\nDelegate: £350\nTrainee: £250" + PAD + tail)])
        assert _prices(sb) == [250, 350] and res["unconfirmed"] == 0, tail


def test_guard_n2_a_ticket_line_still_shields_the_stored_amount(monkeypatch, on):
    """EADV #2953 / #4335 shape: the stored amount on a plain ticket line keeps the set (flagged)."""
    stored = [_legacy("Delegate", 300, 1, "GBP"), _legacy("Trainee rate", 200, 2, "GBP"), _legacy("Retired", 100, 3, "GBP")]
    page = own("Registration fees\nDelegate: £350\nTrainee: £250\nNurses and AHPs: £200")
    sb, res = _run(monkeypatch, stored, [tier("Delegate", 350), tier("Trainee", 250)], [page])
    assert _prices(sb) == [100, 200, 300] and res["unconfirmed"] == 1


def test_contract_version_bumped():
    assert dc.CONTRACT_VERSION == "2026-12-11.3"
