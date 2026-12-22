"""database.py as the one gate (Brief F3): contract OFF = old behaviour, contract ON = judged, quarantined, counted.
docs/brief_f_db_api.md. Fake Supabase client only."""
import datetime as dt
import logging
from datetime import date, timedelta

import pytest

import data_contract as dc
import database
import quarantine as Q
from evidence import EvidenceText as E
from test_database_fake import FakeSB

TODAY = date(2026, 12, 8)
URL = "https://x.org/aki"
PAGE = ("AKI Course 2027\nDate: 10 and 11 March 2027\nVenue: Hotel Bedruthan, Leeds\n"
        "Registration fees\nDelegate: £250\nTrainee: £150\n")
# fix wave 3 (C1): long enough to be a real read of THIS event (evidence.MIN_PAGE_TEXT_CHARS)
PAGE += "About this course\nThe AKI Course is a two-day programme on acute kidney injury for trainees and consultants, covering recognition, assessment and management, with case discussions and small-group workshops led by the course faculty and visiting speakers.\n"


def own(text=PAGE, url=URL):
    return E(url, "own_page", "page", text)


def ctx(source_id=14, writer="scraper", corpus=None, **kw):
    return dc.ContractContext(source_id, writer, today=TODAY, corpus=[own()] if corpus is None else corpus, **kw)


def conf_row(**kw):
    base = {"id": 1, "source_id": 14, "conference_name": "AKI Course 2027", "event_type": "course", "source_url": URL,
            "start_date": "2027-03-10", "end_date": "2027-03-11", "venue_name": "Hotel Bedruthan", "city": "Leeds",
            "archived": False, "is_on_demand": False}
    base.update(kw)
    return base


def install(monkeypatch, **tables):
    sb = FakeSB({k: v for k, v in tables.items()})
    monkeypatch.setattr(database, "supabase", sb)
    monkeypatch.setattr(database, "_COUNTRY_COLUMN", {"conferences": False, "course_sessions": False})
    monkeypatch.setattr(database, "_DESC_QUALITY_COLUMN", {"conferences": False})
    monkeypatch.setattr(database, "_DETAIL_COLUMNS", {})
    monkeypatch.setattr(database, "_REPLACE_RPC", {})
    monkeypatch.setattr(database, "_SOURCE_FACTS", {})
    Q._AVAILABLE.clear()
    database.reset_contract_stats()
    database.set_run_id("t-run")
    return sb


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.delenv(dc.ENV_SWITCH, raising=False)
    yield
    database.set_run_id("")


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv(dc.ENV_SWITCH, "14")


def TIERS():
    return [{"tier_label": "Delegate", "price_gbp": 250, "currency": "GBP", "evidence_url": URL, "evidence_identity": "own_page"},
            {"tier_label": "Hotel room", "price_gbp": 99, "currency": "GBP", "evidence_url": URL, "evidence_identity": "own_page"}]


# ====================================================================================== switch OFF = as before

def test_off_insert_update_are_exactly_the_old_writes_and_never_touch_the_holding_table(monkeypatch):
    sb = install(monkeypatch)
    sb.absent.add("data_quarantine")                         # the migration is not applied: irrelevant while the contract is off
    new_id = database.insert_conference({"conference_name": "Navigation", "source_id": 14, "venue_name": "Nowhere"}, ctx=ctx())
    assert new_id == 1 and sb.tables["conferences"][0]["venue_name"] == "Nowhere"      # not judged
    database.update_conference(1, {"venue_name": "Elsewhere", "city": "Leeds"}, ctx=ctx(), existing={"id": 1})
    row = sb.tables["conferences"][0]
    assert row["venue_name"] == "Elsewhere" and "updated_at" in row and "field_evidence" not in row
    assert all(w[1] != "data_quarantine" for w in sb.log)
    assert database.contract_stats() == {}


def test_off_tiers_and_sessions_rows_have_no_new_columns(monkeypatch):
    sb = install(monkeypatch, conferences=[conf_row()])
    sb.absent.add("data_quarantine")
    database.insert_pricing_tiers(1, TIERS(), ctx=ctx(), conf=conf_row())
    assert len(sb.tables["pricing_tiers"]) == 2                              # the hotel is NOT refused while the contract is off
    assert set(sb.tables["pricing_tiers"][0]) == {"id", "conference_id", "tier_label", "price_gbp", "currency", "is_early_bird",
                                                  "early_bird_deadline", "evidence_url", "evidence_identity", "written_by"}
    database.delete_pricing_tiers(1, ctx=ctx(), reason="x")
    assert sb.tables["pricing_tiers"] == []
    database.insert_course_sessions(1, [{"start_date": "2020-01-01"}], ctx=ctx(), conf=conf_row())
    assert len(sb.tables["course_sessions"]) == 1                            # a finished session is kept as before


def test_off_when_the_env_names_other_sources(monkeypatch):
    monkeypatch.setenv(dc.ENV_SWITCH, "99")
    sb = install(monkeypatch, conferences=[conf_row()])
    database.update_conference(1, {"venue_name": "Nowhere"})
    assert sb.tables["conferences"][0]["venue_name"] == "Nowhere"


# ====================================================================================== fail closed: no ctx

def test_contract_on_without_ctx_raises_everywhere(monkeypatch, on):
    sb = install(monkeypatch, conferences=[conf_row(archived=True)],
                 pricing_tiers=[{"id": 5, "conference_id": 1, "tier_label": "x", "price_gbp": 1, "currency": "GBP"}])
    calls = [
        lambda: database.insert_conference({"conference_name": "X", "source_id": 14}),
        lambda: database.update_conference(1, {"city": "Leeds"}),
        lambda: database.insert_pricing_tiers(1, TIERS()),
        lambda: database.insert_course_sessions(1, [{"start_date": "2027-03-10"}]),
        lambda: database.delete_pricing_tiers(1),
        lambda: database.delete_course_sessions(1),
        lambda: database.unarchive_conference(1, "future dates", None),
        lambda: database.remediator_patch(1, "city", "Leeds", None, None,
                                          evidence_cols={"venue_evidence_url": URL, "venue_evidence_identity": "own_page"}),
        lambda: database.remediator_insert_tiers(1, TIERS(), None, conf_row()),
        lambda: database.remediator_replace_tiers(1, TIERS(), None, conf_row()),
        lambda: database.patch_conference(1, {"city": None}),
        lambda: database.delete_pricing_tiers_where(1, [5]),
    ]
    for c in calls:
        with pytest.raises(database.ContractRequired):
            c()
    assert sb.writes("conferences") == [] and sb.writes("pricing_tiers") == [] and sb.writes("data_quarantine") == []


def test_a_wrong_ctx_type_is_refused(monkeypatch, on):
    install(monkeypatch, conferences=[conf_row()])
    with pytest.raises(database.ContractRequired):
        database.update_conference(1, {"city": "Leeds"}, ctx={"writer": "scraper"})


# ====================================================================================== insert_conference

def test_insert_on_stores_the_verdict_with_evidence_and_copies_the_refused_value_first(monkeypatch, on):
    sb = install(monkeypatch)
    row = {k: v for k, v in conf_row().items() if k != "id"}
    row["venue_name"] = "Imaginary Palace"
    new_id = database.insert_conference(row, ctx=ctx())
    stored = sb.tables["conferences"][0]
    assert new_id == stored["id"] and stored["venue_name"] is None and stored["city"] == "Leeds"
    assert stored["is_non_clinical"] is False
    assert set(stored["field_evidence"]) == {"city"} and stored["field_evidence"]["city"]["url"] == URL
    cp = sb.tables["data_quarantine"]
    assert [(c["field"], c["reason_code"], c["old_value"]) for c in cp] == [("venue_name", dc.NO_EVIDENCE, None)]
    assert cp[0]["new_value"] == {"proposed": "Imaginary Palace", "written": None}
    assert cp[0]["conference_id"] == new_id and cp[0]["row_id"] == str(new_id)          # attached after the insert (row_id is text)
    order = [w[1] for w in sb.log if w[0] == "insert"]
    assert order.index("data_quarantine") < order.index("conferences")
    assert database.contract_stats() == {14: {dc.NO_EVIDENCE: 1}}


def test_insert_on_returns_none_for_a_refused_row_and_counts_it(monkeypatch, on, caplog):
    sb = install(monkeypatch)
    with caplog.at_level(logging.INFO):
        got = database.insert_conference({"conference_name": "Events Search and Views Navigation", "source_id": 14,
                                          "source_url": "https://x.org/e"}, ctx=ctx())
    assert got is None and sb.tables.get("conferences", []) == []
    assert database.contract_stats() == {14: {dc.TITLE_NAVIGATION: 1}}
    assert "title_navigation" in caplog.text
    assert sb.tables["data_quarantine"][0]["reason_code"] == dc.TITLE_NAVIGATION
    assert sb.tables["data_quarantine"][0]["row_id"] is None


def test_insert_on_a_finished_event_is_not_inserted(monkeypatch, on):
    sb = install(monkeypatch)
    got = database.insert_conference(conf_row(id=None, start_date="2026-06-01", end_date="2026-06-02", conference_name="Old Meeting"),
                                     ctx=ctx(corpus=[]))
    assert got is None and database.contract_stats()[14].get(dc.DATE_FINISHED_ON_INSERT) == 1


def test_insert_on_still_keeps_the_description_out_and_stores_source_text(monkeypatch, on):
    sb = install(monkeypatch)
    saved = []
    import description_store
    monkeypatch.setattr(description_store, "save_source_text", lambda client, cid, text, origin: saved.append((cid, text)) or True)
    text = "A two day course on acute kidney injury for foundation doctors, with simulation sessions led by renal consultants."
    new_id = database.insert_conference({**{k: v for k, v in conf_row().items() if k != "id"}, "description": text}, ctx=ctx())
    assert "description" not in sb.tables["conferences"][0] and saved == [(new_id, text)]


# ====================================================================================== update_conference

def test_update_on_writes_the_verdict_and_merges_field_evidence(monkeypatch, on):
    sb = install(monkeypatch, conferences=[conf_row(venue_name="Old Hotel", field_evidence={"venue_name": {"text": "old"},
                                                                                            "cpd_points": {"text": "keep"}})])
    database.update_conference(1, {"venue_name": "Hotel Bedruthan"}, ctx=ctx())
    row = sb.tables["conferences"][0]
    assert row["venue_name"] == "Hotel Bedruthan" and "updated_at" in row
    assert row["field_evidence"]["venue_name"]["text"].startswith("AKI Course 2027") and row["field_evidence"]["cpd_points"] == {"text": "keep"}
    cp = sb.tables["data_quarantine"]                                                    # nothing refused, but a value was replaced
    assert [(c["field"], c["reason_code"], c["old_value"]) for c in cp] == [("venue_name", "replaced", "Old Hotel")]
    assert cp[0]["new_value"] == {"proposed": "Hotel Bedruthan", "written": "Hotel Bedruthan"} and database.contract_stats() == {}


def test_update_on_copies_replaced_and_nulled_values_but_not_bookkeeping(monkeypatch, on):
    sb = install(monkeypatch, conferences=[conf_row(city="Leeds", booking_url="https://x.org/book", last_seen_at="2026-12-01")])
    database.update_conference(1, {"city": None, "booking_url": "https://x.org/book2", "last_seen_at": "2026-12-08"}, ctx=ctx())
    got = {(c["field"], c["reason_code"], c["old_value"]) for c in sb.tables["data_quarantine"]}
    # OR-TA null guard: an extractor None over a stored city is not applied (kept, flagged); a replacement is still copied
    assert got == {("booking_url", "replaced", "https://x.org/book")}
    assert sb.tables["conferences"][0]["city"] == "Leeds"


def test_update_on_nulling_a_field_drops_its_stale_evidence(monkeypatch, on):
    fe = {"venue_name": {"text": "x"}, "city": {"text": "y"}}
    sb = install(monkeypatch, conferences=[conf_row(venue_name="Old Hotel", field_evidence=fe)])
    # OR-TA: an unevidenced NEW venue no longer nulls the stored one, so the nulling comes from a specific rule (an online
    # marker is not a place) - the evidence of the removed value goes with it
    database.update_conference(1, {"venue_name": "Location Online"}, ctx=ctx(), existing=conf_row(venue_name="Old Hotel", field_evidence=fe))
    row = sb.tables["conferences"][0]
    assert row["venue_name"] is None and "venue_name" not in row["field_evidence"] and "city" in row["field_evidence"]


def test_update_on_recomputes_classification_and_refuses_a_navigation_title(monkeypatch, on):
    sb = install(monkeypatch, conferences=[conf_row()])
    database.update_conference(1, {"conference_name": "Page 3 of 12"}, ctx=ctx())
    assert sb.tables["conferences"][0]["conference_name"] == "AKI Course 2027"            # refused row: nothing written
    database.update_conference(1, {"conference_name": "MSc in Clinical Education 2027"}, ctx=ctx())
    assert sb.tables["conferences"][0]["event_type"] == "degree"
    assert database.contract_stats()[14][dc.TITLE_NAVIGATION] == 1


def test_update_on_reads_the_source_from_the_row_when_the_patch_has_none(monkeypatch):
    monkeypatch.setenv(dc.ENV_SWITCH, "14,17")
    sb = install(monkeypatch, conferences=[conf_row(id=1, source_id=14), conf_row(id=2, source_id=3)])
    database.update_conference(2, {"venue_name": "Nowhere"})                                 # source 3: off, no ctx needed
    assert sb.tables["conferences"][1]["venue_name"] == "Nowhere"
    with pytest.raises(database.ContractRequired):
        database.update_conference(1, {"venue_name": "Nowhere"})


def test_update_on_description_goes_to_source_text_only(monkeypatch, on):
    sb = install(monkeypatch, conferences=[conf_row()])
    import description_store
    saved = []
    monkeypatch.setattr(description_store, "save_source_text", lambda client, cid, text, origin: saved.append(text) or True)
    database.update_conference(1, {"description": "Some page text about the AKI course for doctors."}, ctx=ctx())
    assert saved and sb.writes("conferences") == []


# ====================================================================================== tiers

def test_insert_tiers_on_keeps_tickets_with_evidence_text_and_copies_the_rest(monkeypatch, on):
    sb = install(monkeypatch, conferences=[conf_row()])
    database.insert_pricing_tiers(1, TIERS(), ctx=ctx())
    rows = sb.tables["pricing_tiers"]
    assert [(t["tier_label"], t["price_gbp"]) for t in rows] == [("Delegate", 250)]
    assert rows[0]["evidence_text"] and "250" in rows[0]["evidence_text"] and rows[0]["written_by"] == "scraper"
    cp = sb.tables["data_quarantine"]
    assert len(cp) == 1 and cp[0]["table_name"] == "pricing_tiers" and cp[0]["reason_code"] == "fee_hotel"
    assert cp[0]["new_value"]["tier_label"] == "Hotel room" and cp[0]["old_value"] is None and cp[0]["conference_id"] == 1
    assert database.contract_stats() == {14: {"fee_hotel": 1}}


def test_insert_tiers_on_reads_the_conference_when_conf_is_not_given(monkeypatch, on):
    sb = install(monkeypatch, conferences=[conf_row()])
    database.insert_pricing_tiers(1, [TIERS()[0]], ctx=ctx())
    assert len(sb.tables["pricing_tiers"]) == 1


def test_insert_tiers_on_a_field_policy_refuses_every_tier(monkeypatch, on):
    sb = install(monkeypatch, conferences=[conf_row()])
    database.insert_pricing_tiers(1, [TIERS()[0]], ctx=ctx(field_policy={"pricing": "centre_set_no_candidate_fee"}))
    assert sb.tables.get("pricing_tiers", []) == [] and sb.tables["data_quarantine"][0]["reason_code"] == dc.FEE_POLICY


def test_delete_tiers_and_sessions_on_copy_the_stored_rows_first(monkeypatch, on):
    sb = install(monkeypatch, conferences=[conf_row()],
                 pricing_tiers=[{"id": 5, "conference_id": 1, "tier_label": "Delegate", "price_gbp": 250, "currency": "GBP"}],
                 course_sessions=[{"id": "u-1", "course_id": 1, "start_date": "2027-03-10"}])
    database.delete_pricing_tiers(1, ctx=ctx(), reason="redetail")
    database.delete_course_sessions(1, ctx=ctx())
    cp = sb.tables["data_quarantine"]
    assert [(c["table_name"], c["reason_code"], c["row_id"]) for c in cp] == [("pricing_tiers", "redetail", "5"), ("course_sessions", "replaced", "u-1")]
    assert cp[1]["old_value"]["id"] == "u-1"
    order = [(w[0], w[1]) for w in sb.log if w[0] in ("insert", "delete")]
    assert order == [("insert", "data_quarantine"), ("delete", "pricing_tiers"), ("insert", "data_quarantine"), ("delete", "course_sessions")]


def test_insert_sessions_on_keeps_the_good_ones_and_copies_the_refused(monkeypatch, on):
    sb = install(monkeypatch, conferences=[conf_row()])
    out = database.insert_course_sessions(1, [{"start_date": "2027-03-10", "end_date": "2027-03-11", "city": "Leeds"},
                                              {"start_date": "2025-01-01"}], ctx=ctx())
    assert [s["start_date"] for s in sb.tables["course_sessions"]] == ["2027-03-10"] and len(out) == 1
    assert [c["reason_code"] for c in sb.tables["data_quarantine"]] == [dc.SESSION_OUT_OF_WINDOW]
    assert database.insert_course_sessions(1, [], ctx=ctx()) == []


def test_sessions_on_a_local_centres_course_are_refused(monkeypatch, on):
    sb = install(monkeypatch, conferences=[conf_row(schedule_type="local_centres")])
    assert database.insert_course_sessions(1, [{"start_date": "2027-03-10"}], ctx=ctx()) == []
    assert sb.tables["data_quarantine"][0]["reason_code"] == dc.COURSE_CARRY_IN


def test_delete_pricing_tiers_where(monkeypatch, on):
    sb = install(monkeypatch, conferences=[conf_row()],
                 pricing_tiers=[{"id": 5, "conference_id": 1, "tier_label": "A", "price_gbp": 1, "currency": "GBP"},
                                {"id": 6, "conference_id": 1, "tier_label": "B", "price_gbp": 2, "currency": "GBP"}])
    n = database.delete_pricing_tiers_where(1, [5, 6], ctx=ctx(), reason="repair", expected_labels={5: "A", 6: "changed"})
    assert n == 1 and [t["id"] for t in sb.tables["pricing_tiers"]] == [6]
    assert len(sb.tables["data_quarantine"]) == 2                    # both copied; only the unchanged one was deleted
    assert database.delete_pricing_tiers_where(1, [], ctx=ctx()) == 0


# ====================================================================================== remediator

def test_remediator_patch_off_is_the_old_cas(monkeypatch):
    sb = install(monkeypatch, conferences=[conf_row(venue_name=None, city=None)])
    ev = {"venue_evidence_url": URL, "venue_evidence_identity": "own_page"}
    assert database.remediator_patch(1, "venue_name", "Hotel Bedruthan", None, None, evidence_cols=ev, existing=conf_row(venue_name=None, city=None))
    row = sb.tables["conferences"][0]
    assert row["venue_name"] == "Hotel Bedruthan" and row["venue_evidence_url"] == URL
    # a second writer got there first: the CAS (IS NULL) misses and nothing is written
    assert not database.remediator_patch(1, "venue_name", "Other", None, None, evidence_cols=ev, existing=conf_row(venue_name=None, city=None))
    assert sb.tables["conferences"][0]["venue_name"] == "Hotel Bedruthan"


def test_remediator_patch_refusals(monkeypatch, caplog):
    sb = install(monkeypatch, conferences=[conf_row()])
    assert not database.remediator_patch(1, "description", "text", None, None)
    assert not database.remediator_patch(1, "city", "Leeds", None, None, evidence_cols={})              # provenance
    assert not database.remediator_patch(1, "city", "Leeds", None, None, evidence_cols={"venue_evidence_url": URL, "venue_evidence_identity": "weak"})
    assert sb.writes("conferences") == []


def test_remediator_patch_abstract_status_cas(monkeypatch):
    row = conf_row(source_id=1000, abstract_open=None, abstract_deadline=None, abstract_deadline_note=None)      # community entry
    sb = install(monkeypatch, conferences=[row])
    ev = {"abstract_evidence_url": URL, "abstract_evidence_identity": "own_page"}
    ok = database.remediator_patch(1, "abstract_status", {"abstract_open": True, "abstract_deadline": "2027-01-15"}, row, None, evidence_cols=ev)
    assert ok and sb.tables["conferences"][0]["abstract_deadline"] == "2027-01-15"
    assert not database.remediator_patch(1, "abstract_status", {"abstract_open": False}, row, None, evidence_cols=ev)     # row changed


def test_remediator_patch_on_writes_with_field_evidence_method(monkeypatch, on):
    row = conf_row(venue_name=None, city=None)
    sb = install(monkeypatch, conferences=[row])
    ev = {"venue_evidence_url": URL, "venue_evidence_identity": "own_page"}
    assert database.remediator_patch(1, "venue_name", "Hotel Bedruthan", None, ctx(writer="scraper"), evidence_cols=ev, existing=row)
    stored = sb.tables["conferences"][0]
    assert stored["venue_name"] == "Hotel Bedruthan" and stored["field_evidence"]["venue_name"]["method"] == "remediator"


def test_remediator_patch_on_refuses_unevidenced_value_and_copies_it(monkeypatch, on):
    row = conf_row(venue_name=None)
    sb = install(monkeypatch, conferences=[row])
    ev = {"venue_evidence_url": URL, "venue_evidence_identity": "own_page"}
    assert not database.remediator_patch(1, "venue_name", "Imaginary Palace", None, ctx(), evidence_cols=ev, existing=row)
    assert sb.tables["conferences"][0]["venue_name"] is None
    assert [(c["field"], c["reason_code"], c["writer"]) for c in sb.tables["data_quarantine"]] == [("venue_name", dc.NO_EVIDENCE, "remediator")]


def test_remediator_may_only_fill_null_or_flagged_fields(monkeypatch, on):
    row = conf_row(venue_name="Hotel Bedruthan")
    sb = install(monkeypatch, conferences=[row])
    ev = {"venue_evidence_url": URL, "venue_evidence_identity": "own_page"}
    assert not database.remediator_patch(1, "venue_name", "Hotel Bedruthan Annexe", "Hotel Bedruthan", ctx(), evidence_cols=ev, existing=row)
    assert sb.tables["conferences"][0]["venue_name"] == "Hotel Bedruthan"
    assert sb.tables["data_quarantine"][0]["reason_code"] == dc.REMEDIATOR_OVERWRITE
    assert database.flagged_fields(1) == set()                       # a writer-discipline refusal does not flag the field
    sb.tables["data_quarantine"].append({"id": 99, "run_id": "r", "table_name": "conferences", "conference_id": 1, "field": "venue_name",
                                         "reason_code": dc.NO_EVIDENCE, "removed_at": sb.now.isoformat(), "restored_at": None,
                                         "writer": "scraper", "old_value": "Hotel Bedruthan",
                                         "new_value": {"proposed": "Hotel X", "written": None}})
    assert database.flagged_fields(1) == {"venue_name"}


def test_remediator_tiers_off_rows_and_results(monkeypatch):
    sb = install(monkeypatch, conferences=[conf_row()])
    sb.rpcs[database.INSERT_TIERS_RPC] = lambda args: len(args["p_tiers"])
    n = database.remediator_insert_tiers(1, TIERS(), None, conf_row())
    assert n == 2 and sb.rpc_log[0][0] == database.INSERT_TIERS_RPC
    sent = sb.rpc_log[0][1]["p_tiers"][0]
    assert sent == {"tier_label": "Delegate", "price_gbp": 250, "currency": "GBP", "is_early_bird": False, "early_bird_deadline": None,
                    "evidence_url": URL, "evidence_identity": "own_page", "written_by": "remediator"}
    sb.rpcs[database.INSERT_TIERS_RPC] = lambda args: 0
    assert database.remediator_insert_tiers(1, TIERS(), None, conf_row()) == 0


def test_remediator_tiers_on_check_first_and_quarantine_replaced_tiers(monkeypatch, on):
    sb = install(monkeypatch, conferences=[conf_row()],
                 pricing_tiers=[{"id": 5, "conference_id": 1, "tier_label": "Standard", "price_gbp": 0, "currency": "GBP"}])
    sb.rpcs[database.REPLACE_TIERS_RPC] = lambda args: len(args["p_tiers"])
    n = database.remediator_replace_tiers(1, TIERS(), ctx(writer="remediator"), conf_row())
    assert n == 1
    sent = sb.rpc_log[0][1]["p_tiers"]
    assert [t["tier_label"] for t in sent] == ["Delegate"] and sent[0]["evidence_text"] and "conference_id" not in sent[0]
    cp = sb.tables["data_quarantine"]
    assert {(c["reason_code"], c["row_id"]) for c in cp} == {("fee_hotel", None), (database.REPLACED_BY_CONTRACT, "5")}


def test_remediator_replace_that_changes_nothing_drops_its_copies(monkeypatch, on):
    sb = install(monkeypatch, conferences=[conf_row()],
                 pricing_tiers=[{"id": 5, "conference_id": 1, "tier_label": "Standard", "price_gbp": 0, "currency": "GBP"}])
    sb.rpcs[database.REPLACE_TIERS_RPC] = lambda args: 0
    assert database.remediator_replace_tiers(1, [TIERS()[0]], ctx(), conf_row()) == 0
    assert [c["reason_code"] for c in sb.tables["data_quarantine"]] == []        # the 'replaced' copy of tier 5 is gone again


def test_remediator_tiers_on_nothing_survives_nothing_is_sent(monkeypatch, on):
    sb = install(monkeypatch, conferences=[conf_row()])
    sb.rpcs[database.INSERT_TIERS_RPC] = lambda args: 99
    assert database.remediator_insert_tiers(1, [TIERS()[1]], ctx(), conf_row()) == 0 and sb.rpc_log == []


def test_replace_rpc_available(monkeypatch):
    sb = install(monkeypatch)
    assert database.replace_rpc_available() is False                 # PGRST202: not installed
    monkeypatch.setattr(database, "_REPLACE_RPC", {})
    sb.rpcs[database.REPLACE_TIERS_RPC] = lambda args: 0
    assert database.replace_rpc_available() is True
    sb.rpcs.clear()
    assert database.replace_rpc_available() is True                  # cached for the process


# ====================================================================================== description publish

def test_publish_description_is_a_cas_with_the_protection_guard(monkeypatch):
    sb = install(monkeypatch, conferences=[conf_row(description="old", description_quality="ok")])
    assert database.publish_description(1, "new", "old", "rewritten", extra={"x": 1}) is True
    row = sb.tables["conferences"][0]
    assert row["description"] == "new" and row["description_quality"] == "rewritten" and row["description_checked_at"] and row["x"] == 1
    assert database.publish_description(1, "newer", "old", "rewritten") is False          # CAS miss
    assert database.publish_description(1, None, "new", "blanked") is True and sb.tables["conferences"][0]["description"] is None
    assert database.publish_description(1, "again", None, "rewritten") is True            # NULL old = IS NULL


# ====================================================================================== archive / seen / bookkeeping

def _arch(monkeypatch, rows, sessions=(), logs=((14, "success"), (3, "success"))):
    sb = install(monkeypatch, conferences=rows, course_sessions=list(sessions),
                 scraper_logs=[{"id": i, "source_id": s, "status": st, "run_started_at": dt.datetime.utcnow().isoformat()}
                               for i, (s, st) in enumerate(logs, 1)],
                 scraper_sources=[{"id": 14}, {"id": 3}])
    return sb


def _ago(days):
    return (dt.datetime.utcnow() - timedelta(days=days)).isoformat()


_PAST = {"start_date": "2020-01-01", "end_date": "2020-01-02"}      # rule R5: only a row whose date has passed archives on listing absence


def test_archive_stale_off_uses_last_seen_only(monkeypatch):
    sb = _arch(monkeypatch, [conf_row(id=1, source_id=14, last_seen_at=_ago(30), last_detail_at=_ago(1), **_PAST),
                             conf_row(id=2, source_id=3, last_seen_at=_ago(30), last_detail_at=_ago(1), **_PAST)])
    assert database.archive_stale_conferences(14) == 2
    assert all(r["archived"] for r in sb.tables["conferences"])


def test_archive_stale_on_counts_a_recent_reread_as_seen(monkeypatch, on):
    sb = _arch(monkeypatch, [conf_row(id=1, source_id=14, last_seen_at=_ago(30), last_detail_at=_ago(1), **_PAST),
                             conf_row(id=2, source_id=14, last_seen_at=_ago(30), last_detail_at=_ago(40), **_PAST),
                             conf_row(id=3, source_id=14, last_seen_at=_ago(30), last_detail_at=None, **_PAST),
                             conf_row(id=4, source_id=3, last_seen_at=_ago(30), last_detail_at=_ago(1), **_PAST)])
    assert database.archive_stale_conferences(14) == 3
    assert {r["id"] for r in sb.tables["conferences"] if r["archived"]} == {2, 3, 4}       # 1 re-read lately; 4 is a contract-off source


def test_archive_expired_uses_the_last_date_and_never_archives_a_course_with_a_future_session(monkeypatch):
    past, future = (date.today() - timedelta(days=10)).isoformat(), (date.today() + timedelta(days=10)).isoformat()
    sb = _arch(monkeypatch, [
        conf_row(id=1, event_type="course", start_date=past, end_date=past),                         # course, future session -> stays
        conf_row(id=2, event_type="course", start_date=past, end_date=past),                         # course, only past sessions -> goes
        conf_row(id=3, event_type="conference", start_date=past, end_date=past, is_on_demand=False),
        conf_row(id=4, event_type="conference", start_date=past, end_date=future, is_on_demand=False),   # still running
        conf_row(id=5, event_type="conference", start_date=past, end_date=None, is_on_demand=False),     # no end: the start decides
    ], sessions=[{"id": "a", "course_id": 1, "start_date": future}, {"id": "b", "course_id": 2, "start_date": past}])
    assert database.archive_expired_conferences() == 2
    assert database.archive_undated_past_conferences() == 1
    assert {r["id"] for r in sb.tables["conferences"] if r["archived"]} == {2, 3, 5}


def test_mark_detail_read(monkeypatch):
    sb = install(monkeypatch, conferences=[conf_row()])
    database.mark_detail_read(1, "ok", detail_hash="abc")
    r = sb.tables["conferences"][0]
    assert r["last_detail_outcome"] == "ok" and r["detail_hash"] == "abc" and r["last_detail_at"] and r["last_seen_at"] and r["last_detail_attempt_at"]
    database.mark_detail_read(1, "failed", detail_hash="zzz", seen=False)
    r = sb.tables["conferences"][0]
    assert r["last_detail_outcome"] == "failed" and r["detail_hash"] == "abc"                  # a failed read does not move the hash / success stamp
    with pytest.raises(ValueError):
        database.mark_detail_read(1, "weird")


def test_mark_detail_read_not_seen_and_before_the_migration(monkeypatch):
    sb = install(monkeypatch, conferences=[conf_row()])
    sb.missing_columns["conferences"] = {"last_detail_attempt_at", "last_detail_outcome", "detail_hash"}
    database.mark_detail_read(1, "ok", detail_hash="abc", seen=False)
    r = sb.tables["conferences"][0]
    assert r["last_detail_at"] and "last_seen_at" not in r and "last_detail_outcome" not in r
    database.mark_detail_read(1, "blocked")                                                  # nothing to write before the migration
    assert len(sb.writes("conferences", "update")) == 1


def test_unarchive(monkeypatch, on):
    sb = install(monkeypatch, conferences=[conf_row(archived=True), conf_row(id=2, archived=False)])
    assert database.unarchive_conference(2, "future dates", ctx()) is False                 # not archived
    assert database.unarchive_conference(1, "future dates found", ctx()) is True
    assert sb.tables["conferences"][0]["archived"] is False
    cp = sb.tables["data_quarantine"][0]
    assert (cp["field"], cp["old_value"], cp["reason_code"]) == ("archived", True, "future dates found")
    assert database.unarchive_conference(99, "x", ctx()) is False


def test_unarchive_off_needs_no_ctx(monkeypatch):
    sb = install(monkeypatch, conferences=[conf_row(archived=True)])
    assert database.unarchive_conference(1, "future dates") is True and sb.tables.get("data_quarantine", []) == []


def test_source_facts_counts_live_abstract_deadlines_and_caches(monkeypatch):
    sb = install(monkeypatch, conferences=[conf_row(id=i, abstract_deadline="2026-12-07") for i in range(1, 6)] +
                 [conf_row(id=6, abstract_deadline="2027-01-01"), conf_row(id=7, abstract_deadline=None),
                  conf_row(id=8, abstract_deadline="2026-12-07", archived=True), conf_row(id=9, source_id=3, abstract_deadline="2026-12-07")])
    facts = database.source_facts(14)
    assert facts == {"abstract_deadline_counts": {"2026-12-07": 5, "2027-01-01": 1}}
    sb.tables["conferences"].clear()
    assert database.source_facts(14) is facts
    database.reset_source_facts_cache()
    assert database.source_facts(14) == {"abstract_deadline_counts": {}}


def test_run_id_default_and_override(monkeypatch):
    database.set_run_id("")
    assert database.current_run_id().endswith(date.today().strftime("%Y%m%d"))
    database.set_run_id("night-1")
    assert database.current_run_id() == "night-1"


# ====================================================================================== tool patches

def test_patch_conference_off_and_on(monkeypatch):
    sb = install(monkeypatch, conferences=[conf_row(city="Reading")])
    assert database.patch_conference(1, {"city": None}, expected={"city": "Reading"}) is True
    assert database.patch_conference(1, {"city": "X"}, expected={"city": "Reading"}) is False
    assert "updated_at" not in sb.tables["conferences"][0]
    assert database.patch_conference(1, {"description": "x"}) is True and "description" not in sb.tables["conferences"][0]


def test_patch_conference_on_copies_the_replaced_value(monkeypatch, on):
    sb = install(monkeypatch, conferences=[conf_row(city="Reading", venue_name="Hotel Bedruthan")])
    tctx = database.tool_context("repair_heuristic_city", 14, corpus=[own()])
    assert database.patch_conference(1, {"city": None}, expected={"city": "Reading"}, ctx=tctx) is True
    assert sb.tables["conferences"][0]["city"] is None
    with pytest.raises(database.ContractRequired):
        database.patch_conference(1, {"city": None}, expected={"city": None})


def test_patch_course_session(monkeypatch, on):
    sb = install(monkeypatch, conferences=[conf_row()],
                 course_sessions=[{"id": "u1", "course_id": 1, "start_date": "2027-03-10", "end_date": "2027-03-11", "city": None}])
    tctx = database.tool_context("repair_session_locations", 14)
    assert database.patch_course_session("u1", {"city": "Leeds"}, expected={"city": None}, ctx=tctx) is True
    assert sb.tables["course_sessions"][0]["city"] == "Leeds"
    assert database.patch_course_session("u1", {"city": "Leeds"}, expected={"city": None}, ctx=tctx) is False      # CAS miss
    with pytest.raises(database.ContractRequired):
        database.patch_course_session("u1", {"city": "X"}, expected={})


def test_patch_course_session_off_is_a_plain_cas(monkeypatch):
    sb = install(monkeypatch, course_sessions=[{"id": "u1", "course_id": 1, "city": None}])
    assert database.patch_course_session("u1", {"city": "Leeds"}, expected={"city": None}) is True
