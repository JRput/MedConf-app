"""Brief F fix wave 8 (FW8-T1): the owner's stored-price rule of 2026-12-09 (UX_ROADMAP/BRIEF_F_DATA_ACCURACY.md, "NEW values vs
STORED values"). database.replace_pricing_tiers, contract ON:
  (a) nothing stored -> tonight's contract-kept proposals are inserted;
  (b) stored tiers + a COMPLETE read (own page read and not degraded, the event identified, fee walk complete, every stored
      tier's page read tonight, >= 1 tier kept, no proposal refused as unsure) -> the kept set replaces the stored set, each
      removed tier copied first (`replaced_by_contract` or its static rule);
  (c) anything else -> the stored tiers stay UNCHANGED (no static purge, nothing deleted, tonight's kept proposals not written
      beside them) and one `stored_tiers_kept_unconfirmed` flag is counted and logged with its conditions.
The live evidence of the problem: reports/accuracy/preflight_trial10_297df43.md (ACEP 300 -> 69 tiers, 219 removed as
`stored_tier_unevidenced`). Each test marked "red on 4cc59e7" failed on the code before FW8 (run recorded in the FW8-T1 report);
the ones marked "guard" pin behaviour that must not move. Nothing here touches the network or a real database.
"""
from __future__ import annotations

import copy
import logging

import data_contract as dc
import database
import fee_rules
from evidence import EvidenceText as E
from test_fw5_review_fixes import ABOUT, URL, ctx, install, on, row, tier  # noqa: F401 (fixture)

FLAG = "stored_tiers_kept_unconfirmed"
PAGE = "AKI Course 2027\n" + ABOUT + "\nVenue: Hotel Bedruthan, Leeds\nRegistration fees\nDelegate: £275"
OWN = E(URL, "own_page", "page", PAGE)


def _st(label, price, i, cur="GBP", **kw):
    return dict(tier(label, price, cur, **kw), id=i, conference_id=kw.pop("conference_id", 1))


def _run(monkeypatch, stored, proposals=(), corpus=(OWN,), conf=None, carried=None, **kw):
    r = conf or row()
    sb = install(monkeypatch, conferences=[r], pricing_tiers=copy.deepcopy(stored), data_quarantine=[])
    res = database.replace_pricing_tiers(r["id"], copy.deepcopy(list(proposals)), ctx=ctx(r["source_id"], corpus=list(corpus)),
                                         conf=r, carried=copy.deepcopy(carried) if carried else None, **kw)
    return sb, res


def now(sb):
    return sorted((t["tier_label"], float(t["price_gbp"])) for t in sb.tables["pricing_tiers"])


def removed(sb):
    return {q["old_value"]["tier_label"]: q["reason_code"] for q in sb.tables["data_quarantine"] if q.get("old_value")}


def flags(src=14):
    return database.contract_stats().get(src, {}).get(FLAG, 0)


def unchanged(sb, stored):
    """the stored rows are exactly as before: same ids, same values, nothing copied out of them"""
    return (sorted(map(repr, sb.tables["pricing_tiers"])) == sorted(map(repr, stored)) and removed(sb) == {}
            and not [w for w in sb.writes("pricing_tiers") if w[0] in ("delete", "update")])


# ============================================================================================ (a) nothing stored
def test_a_nothing_stored_inserts_tonights_kept_set(monkeypatch, on):
    """guard: a new value that passes the contract is saved; a refused one is copied, not saved."""
    sb, res = _run(monkeypatch, [], proposals=[tier("Delegate", 275), tier("Hotel room per night", 120)])
    assert now(sb) == [("Delegate", 275.0)]
    assert [q["reason_code"] for q in sb.tables["data_quarantine"]] == [fee_rules.FEE_HOTEL]
    assert flags() == 0 and res["kept"] == 1


# ============================================================================================ (b) complete read
def test_b_complete_read_with_a_changed_price_replaces_and_copies_replaced_by_contract(monkeypatch, on):
    """guard: the early-bird ended / new rates case - a complete read of the page the price came from replaces it."""
    stored = [_st("Delegate", 250, 7)]
    sb, res = _run(monkeypatch, stored, proposals=[tier("Delegate", 275)])
    assert now(sb) == [("Delegate", 275.0)]
    assert removed(sb) == {"Delegate": database.REPLACED_BY_CONTRACT}
    assert flags() == 0 and res["removed"] == 1


def test_b_complete_read_drops_a_withdrawn_category_and_names_a_static_failure(monkeypatch, on):
    """guard: a withdrawn category goes as replaced_by_contract; a stored hotel row replaced on a complete read is copied
    with the static rule it fails (M1)."""
    stored = [_st("Delegate", 250, 7), _st("Trainee", 150, 8), _st("Hotel room per night", 120, 9)]
    sb, _ = _run(monkeypatch, stored, proposals=[tier("Delegate", 275)])
    assert now(sb) == [("Delegate", 275.0)]
    assert removed(sb) == {"Delegate": database.REPLACED_BY_CONTRACT, "Trainee": database.REPLACED_BY_CONTRACT,
                           "Hotel room per night": fee_rules.FEE_HOTEL}


def test_b_identical_re_read_is_silent_and_new_evidence_swaps_without_a_copy(monkeypatch, on):
    """guard: identical set -> no write, no copy; same prices with new evidence -> rows swapped, nothing copied."""
    stored = [_st("Delegate", 275, 7, evidence_text="Delegate: £275")]
    sb, res = _run(monkeypatch, stored, proposals=[tier("Delegate", 275, evidence_text="Delegate: £275")])
    if sb.tables["pricing_tiers"][0].get("id") == 7:          # evidence columns equal: nothing written at all
        assert not sb.writes("pricing_tiers")
    assert res["identical"] == 1 and removed(sb) == {} and flags() == 0
    sb, res = _run(monkeypatch, [_st("Delegate", 275, 7, evidence_text="old text")], proposals=[tier("Delegate", 275)])
    assert now(sb) == [("Delegate", 275.0)] and res["identical"] == 1 and removed(sb) == {}


# ============================================================================================ (c) stored stays
ACEP_OWN = "https://www.acep.org/master-calendar/acep-accelerate"
ACEP_SITE = "https://www.acep.org/accelerate"
TRACKS = ["edda", "embiz", "obsmed", "pem", "rc", "tf"]
ACEP_ROW = dict(id=4100, source_id=59, conference_name="ACEP Accelerate 2027", source_url=ACEP_OWN,
                start_date="2027-01-23", end_date="2027-01-25")
ACEP_EVENT = "ACEP Accelerate 2027\n" + ABOUT + "\nVenue: Gaylord Texan, Grapevine"


def _acep_page(track, member):
    return E(f"{ACEP_SITE}/pricing/{track}-pricing", "strong", "subpage",
             f"ACEP Accelerate 2027 {track.upper()} track pricing\nRegistration fees\n"
             f"{track.upper()} · ACEP Member: ${member}\n{track.upper()} · Non-Member: ${member + 200}")


def _acep_stored():
    out, i = [], 100
    for t in TRACKS:
        for lab, p in ((f"{t.upper()} · ACEP Member", 500), (f"{t.upper()} · Non-Member", 700)):
            out.append(_st(lab, p, i, "USD", evidence_url=f"{ACEP_SITE}/pricing/{t}-pricing", evidence_identity="strong",
                           conference_id=4100))
            i += 1
    return out


def _acep_night(failed=("pem",), member=525):
    """tonight: the event page + every track pricing page except the failed ones; the read pages show a NEW member rate"""
    corpus = [E(ACEP_OWN, "own_page", "page", ACEP_EVENT)] + [_acep_page(t, member) for t in TRACKS if t not in failed]
    proposals = []
    for t in TRACKS:
        if t in failed:
            continue
        url = f"{ACEP_SITE}/pricing/{t}-pricing"
        proposals += [tier(f"{t.upper()} · ACEP Member", member, "USD", evidence_url=url, evidence_identity="strong"),
                      tier(f"{t.upper()} · Non-Member", member + 200, "USD", evidence_url=url, evidence_identity="strong")]
    return corpus, proposals


def test_c_acep_one_pricing_subpage_failed_removes_nothing_and_flags(monkeypatch, on, caplog):
    """red on 4cc59e7 (V5 probe): the PEM pricing page failed to load (ACEP sets _walk_incomplete); on FW7b the five read
    tracks' stored rates were replaced and the new rates written beside the unread PEM rates. Now nothing is removed, the
    new rates wait for a complete read, and the conference is flagged."""
    stored = _acep_stored()
    corpus, proposals = _acep_night()
    with caplog.at_level(logging.INFO, logger="database"):
        sb, res = _run(monkeypatch, stored, proposals, corpus=corpus, conf=row(**ACEP_ROW), partial_read=True)
    assert unchanged(sb, stored) and res["unconfirmed"] == 1 and res["removed"] == 0
    assert flags(59) == 1
    (line,) = [m for m in caplog.messages if FLAG in m]
    assert "conference=4100" in line and "partial_read" in line and "evidence_page_not_read" in line


def test_c_acep_failed_subpage_without_a_walk_signal_still_keeps(monkeypatch, on):
    """red on 4cc59e7: the extractor did not say its walk was incomplete, but the PEM page the stored PEM tiers came from is
    not among tonight's pages - not a complete read of every page they came from."""
    stored = _acep_stored()
    corpus, proposals = _acep_night()
    sb, _ = _run(monkeypatch, stored, proposals, corpus=corpus, conf=row(**ACEP_ROW))
    assert unchanged(sb, stored) and flags(59) == 1


def test_c_acep_every_page_read_replaces(monkeypatch, on):
    """guard: the same event once every pricing page loaded -> the new rates replace the old ones (replaced_by_contract)."""
    stored = _acep_stored()
    corpus, proposals = _acep_night(failed=())
    sb, res = _run(monkeypatch, stored, proposals, corpus=corpus, conf=row(**ACEP_ROW))
    assert sorted(p for _l, p in now(sb)) == sorted([525.0, 725.0] * len(TRACKS))
    assert set(removed(sb).values()) == {database.REPLACED_BY_CONTRACT} and len(removed(sb)) == len(stored)
    assert flags(59) == 0 and res["removed"] == len(stored)


def test_c_complete_read_with_an_evidence_miss_refusal_keeps_the_stored_set(monkeypatch, on):
    """red on 4cc59e7: the page shows Delegate £275 but not the Trainee £150 the parse also proposed (fee_no_evidence: the
    check is unsure). FW5-FW7 removed the stored Trainee twin as stored_tier_unevidenced and replaced Delegate."""
    stored = [_st("Delegate", 250, 7), _st("Trainee", 150, 8)]
    sb, res = _run(monkeypatch, stored, proposals=[tier("Delegate", 275), tier("Trainee", 150)])
    assert unchanged(sb, stored) and res["unconfirmed"] == 1
    refused = [q for q in sb.tables["data_quarantine"] if not q.get("old_value")]
    assert [q["reason_code"] for q in refused] and set(q["reason_code"] for q in refused) <= dc.EVIDENCE_MISS_CODES
    assert flags() == 1


def test_c_stored_junk_on_an_incomplete_read_stays_for_the_one_off_cleanup(monkeypatch, on):
    """red on 4cc59e7: a stored hotel row on an empty parse / partial walk was removed by the nightly static purge. The
    clean-up of old junk is a separate one-off reported run; the nightly path leaves it."""
    stored = [_st("Delegate", 250, 7), _st("Hotel room per night", 120, 8)]
    for corpus, kw in (([], {"purge_only": True}), ([OWN], {"purge_only": True, "partial_read": True}),
                       ([OWN], {"partial_read": True})):
        sb, _ = _run(monkeypatch, stored, proposals=[] if kw.get("purge_only") else [tier("Delegate", 275)],
                     corpus=corpus, **kw)
        assert unchanged(sb, stored), kw
        assert flags() == 1


def test_c_empty_parse_on_an_identifying_page_keeps_the_stored_tiers(monkeypatch, on):
    """red on 4cc59e7: FW6 removed a stored tier the identifying page did not show (stored_tier_unevidenced) on an empty
    parse. An empty parse is a read that found nothing, not proof the price is gone."""
    stored = [_st("Delegate", 250, 7), _st("Trainee", 150, 8)]
    sb, res = _run(monkeypatch, stored, purge_only=True)
    assert unchanged(sb, stored) and res["unconfirmed"] == 1 and flags() == 1


def test_c_every_proposal_refused_keeps_the_stored_tiers(monkeypatch, on):
    """red on 4cc59e7: non-purge empty kept set (the only proposal is a hotel row) on an identifying page."""
    stored = [_st("Delegate", 250, 7)]
    sb, _ = _run(monkeypatch, stored, proposals=[tier("Hotel room per night", 120)])
    assert unchanged(sb, stored) and flags() == 1
    assert [q["reason_code"] for q in sb.tables["data_quarantine"]] == [fee_rules.FEE_HOTEL]     # the refused proposal


def test_c_own_page_not_read_keeps_and_does_not_mix_in_new_tiers(monkeypatch, on):
    """red on 4cc59e7: only the fee sub-page was read (no own page tonight); FW7 replaced the stored set from it."""
    fees = URL + "/fees"
    stored = [_st("Delegate", 250, 7, evidence_url=fees, evidence_identity="strong")]
    sub = E(fees, "strong", "subpage", "AKI Course 2027 registration\nRegistration fees\nDelegate: £275")
    sb, _ = _run(monkeypatch, stored, proposals=[tier("Delegate", 275, evidence_url=fees, evidence_identity="strong")],
                 corpus=[sub])
    assert unchanged(sb, stored) and flags() == 1


def test_c_page_that_does_not_identify_the_event_keeps(monkeypatch, on):
    """red on 4cc59e7: a members' wall as the own page (does not name the event); FW5 removed a legacy tier there."""
    stored = [{"id": 7, "conference_id": 1, "tier_label": "Delegate", "price_gbp": 250, "currency": "GBP"}]
    other = E(URL, "own_page", "page", "Members' area\nPlease log in to see this content.\n" + ABOUT)
    sb, _ = _run(monkeypatch, stored, proposals=[tier("Delegate", 260)], corpus=[other])
    assert unchanged(sb, stored) and flags() == 1


def test_c_stored_tier_from_a_page_not_read_tonight_keeps_the_whole_set(monkeypatch, on):
    """red on 4cc59e7: the own page was read and is complete for Delegate, but the stored workshop rate came from a sub-page
    tonight's read did not hold; FW7 (complete walk) replaced the whole set."""
    stored = [_st("Delegate", 250, 7), _st("Workshop", 90, 8, evidence_url=URL + "/workshop", evidence_identity="strong")]
    sb, _ = _run(monkeypatch, stored, proposals=[tier("Delegate", 275)])
    assert unchanged(sb, stored) and flags() == 1


def test_c_no_flag_when_every_stored_price_was_re_found(monkeypatch, on):
    """red on 4cc59e7: a partial walk whose kept set equals the stored set (every stored price re-found) raises no flag and
    writes nothing - FW7 swapped the rows for the new evidence even on an incomplete read."""
    stored = [_st("Delegate", 275, 7)]
    sb, res = _run(monkeypatch, stored, proposals=[tier("Delegate", 275)], partial_read=True)
    assert unchanged(sb, stored) and flags() == 0 and res["identical"] == 1


# ============================================================================================ carried session tiers
def _course():
    return row(source_id=5, event_type="course", schedule_type="sessions")


def test_c_carried_tiers_are_re_inserted_unchanged(monkeypatch, on):
    """red on 4cc59e7: a course's session was replaced (its tier came back as `carried`); the identifying page shows no fee
    tonight (empty parse) -> FW6 dropped the carried fee as unevidenced. Now it is re-inserted on its new session."""
    carried = [{"id": 7, "conference_id": 1, "session_id": "new1", "tier_label": "Course fee", "price_gbp": 799,
                "currency": "GBP", "evidence_url": URL, "evidence_identity": "own_page"}]
    sb, res = _run(monkeypatch, [], conf=_course(), carried=carried, purge_only=True)
    assert [(t["session_id"], t["price_gbp"]) for t in sb.tables["pricing_tiers"]] == [("new1", 799)]
    assert removed(sb) == {} and res["unconfirmed"] == 1 and flags(5) == 1


def test_b_carried_tiers_are_replaced_on_a_complete_read(monkeypatch, on):
    """guard: a complete read replaces carried tiers too (they were copied `session_replaced` with their session)."""
    carried = [{"id": 7, "conference_id": 1, "session_id": "new1", "tier_label": "Delegate", "price_gbp": 250,
                "currency": "GBP", "evidence_url": URL, "evidence_identity": "own_page"}]
    sb, _ = _run(monkeypatch, [], proposals=[tier("Delegate", 275)], conf=_course(), carried=carried)
    assert now(sb) == [("Delegate", 275.0)] and flags(5) == 0


# ============================================================================================ OFF + structure
def test_off_path_is_the_old_delete_and_insert(monkeypatch):
    """guard: contract OFF for the source -> delete + insert, no judgement, no flag."""
    monkeypatch.delenv(dc.ENV_SWITCH, raising=False)
    stored = [_st("Delegate", 250, 7), _st("Hotel room per night", 120, 8)]
    sb = install(monkeypatch, conferences=[row()], pricing_tiers=copy.deepcopy(stored))
    res = database.replace_pricing_tiers(1, [tier("Delegate", 275)])
    assert now(sb) == [("Delegate", 275.0)]
    assert res == {"kept": 1, "kept_stored": 0, "removed": 0, "refused": 0, "identical": 0}


def test_the_unconfirmed_removal_path_is_gone():
    """red on 4cc59e7: no nightly 'unconfirmed -> remove' helper is left, and replace_pricing_tiers never writes the legacy
    code (the constant stays so old copies can be restored by reason)."""
    import inspect
    for name in ("_protected_stored_tier", "_stored_tier_evidenced"):
        assert not hasattr(database, name), name
    assert "STORED_TIER_UNEVIDENCED" not in inspect.getsource(database.replace_pricing_tiers)
    assert database.STORED_TIER_UNEVIDENCED == "stored_tier_unevidenced"


# ============================================================================================ pre-flight report
import test_contract_preflight as tcp                     # noqa: E402
from test_contract_preflight import world                 # noqa: E402,F401 (fixture)
from tools import contract_preflight as cp                # noqa: E402


def test_preflight_lists_the_stored_tiers_kept_unconfirmed(world):
    """red on 4cc59e7: the pre-flight report shows, per source, the events whose stored tiers were kept unconfirmed (count,
    condition codes, examples) - here an empty parse (purge_only) on the event's own page."""
    import scraper
    assert cp.KEPT_UNCONFIRMED == database.STORED_TIERS_KEPT_UNCONFIRMED
    hooks = cp.RunHooks(world.rec_client, None, None)
    hooks.install(scraper, database)                       # as run_source does: captures every _log_rejection
    try:
        database.replace_pricing_tiers(1, [], ctx=tcp.ctx(), conf=tcp.conf_row(), purge_only=True)
    finally:
        hooks.uninstall()
    report = {"source_id": 14, "source_name": "Test Society", "status": "success", "seconds": 1.0}
    cp.analyse(report, world.rec, hooks, cp.read_baseline(world.rec.base, 14), database.contract_stats().get(14, {}))
    assert world.sb.writes() == []
    ku = report["stored_tiers_kept_unconfirmed"]
    assert ku["conferences"] == 1 and ku["stored_tiers"] == 2 and ku["conditions"] == {"purge_only": 1}
    assert ku["examples"][0]["conference_id"] == 1 and ku["examples"][0]["title"] == "AKI Course 2027"
    assert report["tiers"]["removed_rows"] == 0 and report["tiers"]["after_total"] == 2
    md = "\n".join(cp._render_source(report))
    assert "Stored tiers kept unconfirmed" in md and "purge_only" in md


def test_preflight_lists_every_removed_price_with_its_reason(world):
    """red on 4cc59e7: a complete read replaces the stored set; the JSON report lists every removed stored price with the
    reason it was removed (static rule or replaced_by_contract), not only the first examples."""
    tcp.run_real_writes(world)
    report, _ = tcp.build_report(world)
    got = sorted((x["label"], x["reason"]) for x in report["tiers"]["removed_prices"])
    assert got == [("Delegate", database.REPLACED_BY_CONTRACT), ("Hotel room", fee_rules.FEE_HOTEL)]
    assert report["stored_tiers_kept_unconfirmed"]["conferences"] == 0


# ============================================================================================ foreman: the pre-FW8 stamp
BOOK = "https://tickets.example.org/aki-2027/book"


def test_foreman_prefw8_booking_url_stamp_is_replaced_by_a_complete_read(monkeypatch, on):
    """red on the FW8-T1 code: a stored tier stamped by the pre-FW8 `_stamp_own_page_tiers` with the row's booking URL (a
    page the scraper never fetches) records no real page - judged as legacy, so a complete read replaces it instead of
    keeping it frozen every night."""
    stored = [_st("Delegate", 250, 7, evidence_url=BOOK)]
    sb, _res = _run(monkeypatch, stored, proposals=[tier("Delegate", 275)], conf=row(booking_url=BOOK))
    assert now(sb) == [("Delegate", 275.0)]
    assert removed(sb) == {"Delegate": database.REPLACED_BY_CONTRACT}


def test_foreman_prefw8_booking_url_stamp_stays_on_an_incomplete_walk(monkeypatch, on):
    """guard: the same legacy-stamped tier on an incomplete fee walk stays unchanged and is flagged."""
    stored = [_st("Delegate", 250, 7, evidence_url=BOOK)]
    sb, _res = _run(monkeypatch, stored, proposals=[tier("Delegate", 275)], conf=row(booking_url=BOOK), partial_read=True)
    assert unchanged(sb, stored) and flags() == 1


# ============================================================================================ FW10 safety net
# Owner rule 2026-12-09 acceptance "no genuine ticket price lost on any source": a read judged complete must not drop a stored
# price tonight's pages still show next to its label (dry run on 4e0978c: BTOG #1628, RCSEng #534 / #542, EANM #2250 / #2261).
# The correct replacements of that run must still go through (ESMO #883 relabel, RCGP #2044 early bird ended, BTOG junk).
# Each test marked "red on 4e0978c" failed on the code before FW10 (red run recorded in the FW10-T1 report).
STILL = "stored_price_still_on_page"          # = database.STORED_PRICE_STILL_ON_PAGE (literal: the red run imports old code)


def _page(*lines, head="Registration fees"):
    return E(URL, "own_page", "page", "AKI Course 2027\n" + ABOUT + "\nVenue: Hotel Bedruthan, Leeds\n" + head + "\n"
             + "\n".join(lines))


def test_fw10_btog_stored_rate_still_on_the_page_keeps_the_set_and_flags(monkeypatch, on, caplog):
    """red on 4e0978c: BTOG #1628 - the page still prints 'Non-sponsors industry rate £360'; tonight's parse missed it and
    the complete-looking read replaced the stored set without it. Now nothing changes and the conference is flagged."""
    stored = [_st("Full rate", 600, 7), _st("Non-sponsors industry rate", 360, 8)]
    page = _page("Full rate for Drs with CCT: £600", "Non-sponsors industry rate: £360")
    with caplog.at_level(logging.INFO, logger="database"):
        sb, res = _run(monkeypatch, stored, proposals=[tier("Full rate for Drs with CCT", 600)], corpus=[page])
    assert unchanged(sb, stored) and res["unconfirmed"] == 1 and res["removed"] == 0 and flags() == 1
    (line,) = [m for m in caplog.messages if FLAG in m]
    assert f"conditions={STILL}" in line and f"{STILL}=1" in line and "Non-sponsors industry rate 360" in line


def test_fw10_condition_code_is_the_database_constant():
    assert database.STORED_PRICE_STILL_ON_PAGE == STILL


def test_fw10_rcseng_member_rate_still_on_the_page_keeps_the_set(monkeypatch, on):
    """red on 4e0978c: RCSEng #534 - stored 'Member £135' still on the course page; tonight kept only the non-member rate."""
    stored = [_st("Member", 135, 7), _st("Non-member", 180, 8)]
    page = _page("Member: £135", "Non-member: £180", head="Course fees")
    sb, res = _run(monkeypatch, stored, proposals=[tier("Non-member", 180)], corpus=[page])
    assert unchanged(sb, stored) and res["unconfirmed"] == 1 and flags() == 1


def test_fw10_rcgp_early_bird_prices_gone_from_the_page_are_replaced(monkeypatch, on):
    """guard: RCGP #2044 - the early bird ended, the page shows only the standard rates; the early-bird amounts are no longer
    on the page, so the complete read replaces them (replaced_by_contract)."""
    stored = [_st("Early bird · Member", 159, 7, is_early_bird=True), _st("Early bird · Non-member", 199, 8, is_early_bird=True)]
    page = _page("Member: £212", "Non-member: £265")
    sb, res = _run(monkeypatch, stored, proposals=[tier("Member", 212), tier("Non-member", 265)], corpus=[page])
    assert now(sb) == [("Member", 212.0), ("Non-member", 265.0)]
    assert set(removed(sb).values()) == {database.REPLACED_BY_CONTRACT} and flags() == 0 and res["removed"] == 2


def test_fw10_esmo_relabel_with_the_same_amounts_is_replaced(monkeypatch, on):
    """guard: ESMO #883 - the old mislabelled grid is replaced by the correct one; the amounts reappear under new labels, so
    the stored labels still being findable does not block the relabel."""
    stored = [_st("Member", 500, 7, "EUR"), _st("Non-member", 700, 8, "EUR")]
    page = _page("Member: €500", "Non-member: €700", "ESMO Member · Early: €500", "Non-Member · Early: €700")
    sb, res = _run(monkeypatch, stored, corpus=[page],
                   proposals=[tier("ESMO Member · Early", 500, "EUR"), tier("Non-Member · Early", 700, "EUR")])
    assert now(sb) == [("ESMO Member · Early", 500.0), ("Non-Member · Early", 700.0)]
    assert flags() == 0 and res["removed"] == 2


def test_fw10_stored_hotel_row_still_on_the_page_is_replaced(monkeypatch, on):
    """guard: BTOG junk - a stored hotel row the page still prints fails a static rule; a complete read drops it."""
    stored = [_st("Full rate", 600, 7), _st("Hotel room per night", 120, 8)]
    page = _page("Full rate: £600", "Hotel room per night: £120")
    sb, _ = _run(monkeypatch, stored, proposals=[tier("Full rate", 600)], corpus=[page])
    assert now(sb) == [("Full rate", 600.0)]
    assert removed(sb) == {"Full rate": database.REPLACED_BY_CONTRACT, "Hotel room per night": fee_rules.FEE_HOTEL}
    assert flags() == 0


def test_fw10_stored_amount_refused_tonight_as_sponsor_is_replaced(monkeypatch, on):
    """guard: the stored 'Industry rate £770' is the amount tonight's read refused as a sponsor package -> not a ticket, the
    complete read drops it. Without that refusal the same night keeps the set (the page still shows it)."""
    stored = [_st("Full rate", 600, 7), _st("Industry rate", 770, 8)]
    page = _page("Full rate: £600", "Industry rate: £770")
    sponsor = tier("Sponsor industry package", 770)
    assert not dc.check_tiers([sponsor], row(), ctx(14, corpus=[page])).kept      # refused tonight (label deny-list)
    sb, _ = _run(monkeypatch, stored, proposals=[tier("Full rate", 600), sponsor], corpus=[page])
    assert now(sb) == [("Full rate", 600.0)] and flags() == 0
    assert removed(sb) == {"Full rate": database.REPLACED_BY_CONTRACT, "Industry rate": database.REPLACED_BY_CONTRACT}
    sb, _ = _run(monkeypatch, stored, proposals=[tier("Full rate", 600)], corpus=[page])
    assert unchanged(sb, stored) and flags() == 1


def test_fw10_preflight_shows_the_condition_and_the_labels(world):
    """red on 4e0978c: the pre-flight's kept-unconfirmed block names the new condition and the stored labels still shown."""
    import scraper
    hooks = cp.RunHooks(world.rec_client, None, None)
    hooks.install(scraper, database)
    try:
        database._log_rejection(tcp.ctx(), 14, "conference=1 stored tiers=2", "pricing_tiers", None,
                                database.STORED_TIERS_KEPT_UNCONFIRMED,
                                f"conditions={STILL}; stored=2; new_not_written=1; {STILL}=1; {STILL}_labels=Member 135 GBP")
    finally:
        hooks.uninstall()
    report = {"source_id": 14, "source_name": "Test Society", "status": "success", "seconds": 1.0}
    cp.analyse(report, world.rec, hooks, cp.read_baseline(world.rec.base, 14), database.contract_stats().get(14, {}))
    ku = report["stored_tiers_kept_unconfirmed"]
    assert ku["conditions"] == {STILL: 1} and ku["examples"][0]["still_on_page"] == "Member 135 GBP"
    md = "\n".join(cp._render_source(report))
    assert STILL in md and "still on the page: Member 135 GBP" in md


# ============================================================================================ FW10b: the line must be a ticket
# Live dry run on 56ea20b: BTOG #1628 frozen by `stored_price_still_on_page_labels=per day Conference 85.0 GBP` - an old
# mislabel of the page row 'Conference Dinner (all) | £85' (rendered label line, then the amount line). The amount's own page
# line names a junk class, so it does not shield the owner's five-price set.
BTOG_URL = "https://btog.org/25th-btog-annual-conference-2027/"
BTOG_ROW = dict(id=1628, source_id=14, conference_name="25th BTOG Annual Conference 2027", source_url=BTOG_URL,
                start_date="2027-03-03", end_date="2027-03-05")
# the live page fetched 2026-12-09 (committed fixture), rendered exactly as scraper._evidence_corpus builds the own page
from test_fw5_review_fixes import own_html as _own_html          # noqa: E402
from pathlib import Path as _Path                                 # noqa: E402
BTOG_PAGE = _own_html(BTOG_URL, (_Path(__file__).parent / "test_fixtures/fw10/btog_1628_2026-12-09.html").read_text("utf-8"))
BTOG_FIVE = [("Concessionary rate for All Nurses, AHPs, Screening and Clinical Trial Personnel and All Drs before CCT "
              "completion including Medical Students", 330),
             ("Full rate for Drs with CCT - Consultants, Academic Professors and other senior personnel", 600),
             ("Per day charge for concessionary and full rate", 220), ("Non-profit and patient group rate", 330),
             ("Non-sponsors industry rate", 360)]


def _btog(monkeypatch, stored, proposals):
    return _run(monkeypatch, [dict(x, conference_id=1628, evidence_url=BTOG_URL) for x in stored],
                proposals=[tier(lab, p, evidence_url=BTOG_URL) for lab, p in proposals], corpus=[BTOG_PAGE],
                conf=row(**BTOG_ROW))


def test_fw10b_btog_dinner_mislabel_does_not_shield_the_five_price_set(monkeypatch, on):
    """red on the FW10 code: stored 'per day Conference' £85 is found next to 'Conference Dinner (all)' (a fee_social line)
    -> not a ticket still on the page; the owner's five prices replace the old set."""
    stored = [_st("Student", 330, 7), _st("Full rate", 600, 8), _st("Per day charge", 220, 9),
              _st("per day Conference", 85, 10), _st("Non-profit and patient group rate", 330, 11)]
    sb, res = _btog(monkeypatch, stored, BTOG_FIVE)
    assert sorted(p for _l, p in now(sb)) == [220.0, 330.0, 330.0, 360.0, 600.0]
    assert removed(sb)["per day Conference"] == database.REPLACED_BY_CONTRACT and flags() == 0 and res["removed"] == 5


def test_fw10b_genuine_btog_non_sponsor_rate_still_shields(monkeypatch, on):
    """guard: 'Non-sponsors industry rate £360 +VAT per day' is a ticket line (non-sponsor = not a sponsor) -> a read that
    drops it keeps the stored set."""
    stored = [_st("Full rate", 600, 8), _st("Non-sponsors industry rate", 360, 12)]
    sb, _ = _btog(monkeypatch, stored, BTOG_FIVE[:4])
    assert unchanged(sb, [dict(x, conference_id=1628, evidence_url=BTOG_URL) for x in stored]) and flags() == 1


def test_fw10b_genuine_member_rate_on_its_own_line_still_shields(monkeypatch, on):
    """guard: RCSEng-like 'Member' / '£135' rendered on two lines (HTML table) still counts as on the page."""
    stored = [_st("Member", 135, 7), _st("Non-member", 180, 8)]
    page = _page("Member", "£135", "Non-member", "£180", head="Course fees")
    sb, _ = _run(monkeypatch, stored, proposals=[tier("Non-member", 180)], corpus=[page])
    assert unchanged(sb, stored) and flags() == 1


def test_fw10b_genuine_eanm_package_still_shields(monkeypatch, on):
    """guard: EANM-like in-person 'Delegate/Listener Package $249' still printed, tonight only the virtual packages."""
    stored = [_st("Delegate/Listener Package", 249, 7, "USD"), _st("Virtual Package", 99, 8, "USD")]
    page = _page("Delegate/Listener Package", "$249", "Virtual Package", "$99")
    sb, _ = _run(monkeypatch, stored, proposals=[tier("Virtual Package", 99, "USD")], corpus=[page])
    assert unchanged(sb, stored) and flags() == 1
