"""tools/contract_preflight.py: the read-only contract pre-flight. Fake Supabase client only - no network, no LLM."""
import json
from datetime import date
from types import SimpleNamespace

import httpx
import pytest

import data_contract as dc
import database
import quarantine as Q
from evidence import EvidenceText as E
from test_database_fake import FakeSB
from tools import contract_preflight as cp

TODAY = date(2026, 12, 8)
URL = "https://x.org/aki"
PAGE = ("AKI Course 2027\nDate: 10 and 11 March 2027\nVenue: Hotel Bedruthan, Leeds\n"
        "Registration fees\nDelegate: £250\nTrainee: £150\n"
        "About this course\nThe AKI Course is a two-day programme on acute kidney injury for trainees and consultants, covering "
        "recognition, assessment and management, with case discussions and small-group workshops led by the course faculty "
        "and visiting speakers.\n")


def ctx(corpus=None, **kw):
    return dc.ContractContext(14, "scraper", today=TODAY, corpus=[E(URL, "own_page", "page", PAGE)] if corpus is None else corpus, **kw)


def conf_row(**kw):
    base = {"id": 1, "source_id": 14, "conference_name": "AKI Course 2027", "event_type": "course", "source_url": URL,
            "start_date": "2027-03-10", "end_date": "2027-03-11", "venue_name": "Hotel Bedruthan", "city": "Leeds",
            "archived": False, "is_on_demand": False, "description": "An existing description."}
    base.update(kw)
    return base


def tier(i, label, price, **kw):
    return {"id": i, "conference_id": 1, "tier_label": label, "price_gbp": price, "currency": "GBP", "is_early_bird": False,
            "evidence_url": URL, "evidence_identity": "own_page", **kw}


@pytest.fixture
def world(monkeypatch):
    """database.supabase = RecordingClient(ReadOnlyClient(FakeSB)); the contract is ON for source 14."""
    monkeypatch.setenv(dc.ENV_SWITCH, "14")
    sb = FakeSB({"conferences": [conf_row(venue_name="Old Hotel")],
                 "pricing_tiers": [tier(5, "Hotel room", 99), tier(6, "Delegate", 250, evidence_text="Delegate: £250")],
                 "scraper_sources": [{"id": 14, "active": True, "source_name": "Test Society", "base_url": "https://x.org"}]})
    patches = cp.Patches()
    monkeypatch.setattr(database, "supabase", sb)
    rec_client = cp.install_recording(database, patches)
    monkeypatch.setattr(database, "_COUNTRY_COLUMN", {"conferences": False, "course_sessions": False})
    monkeypatch.setattr(database, "_DESC_QUALITY_COLUMN", {"conferences": False})
    monkeypatch.setattr(database, "_DETAIL_COLUMNS", {})
    monkeypatch.setattr(database, "_ORGANISER_COLUMN", {"conferences": False})
    monkeypatch.setattr(database, "_SOURCE_FACTS", {})
    Q._AVAILABLE.clear()
    database.reset_contract_stats()
    database.set_run_id("preflight-test")
    yield SimpleNamespace(sb=sb, rec_client=rec_client, rec=rec_client.recorder)
    patches.undo()
    database.set_run_id("")


# ============================================================================================ write blocking

def test_a_write_through_the_wrapped_client_raises_and_reads_still_work():
    sb = FakeSB({"conferences": [conf_row()]})
    ro = cp.ReadOnlyClient(sb)
    assert ro.table("conferences").select("*").eq("id", 1).execute().data[0]["conference_name"] == "AKI Course 2027"
    for call in (lambda: ro.table("conferences").insert({"conference_name": "x"}),
                 lambda: ro.table("conferences").update({"city": "x"}),
                 lambda: ro.table("conferences").upsert({"id": 1}),
                 lambda: ro.table("conferences").delete(),
                 lambda: ro.from_("conferences").insert({"a": 1}),
                 lambda: ro.rpc("remediator_insert_tiers_if_empty", {}),
                 lambda: ro.schema("public"),
                 lambda: ro.storage):
        with pytest.raises(cp.WriteBlocked):
            call()
    assert sb.writes() == [] and sb.rpc_log == []


def test_a_write_cannot_slip_through_the_select_builder_either():
    ro = cp.ReadOnlyClient(FakeSB({"conferences": [conf_row()]}))
    with pytest.raises(cp.WriteBlocked):
        ro.table("conferences").insert({"x": 1}).execute()


def test_the_transport_guard_refuses_every_non_read_method():
    for method in ("POST", "PATCH", "PUT", "DELETE"):
        with pytest.raises(cp.WriteBlocked):
            cp.transport_guard(httpx.Request(method, "https://abc.supabase.co/rest/v1/conferences"))
    assert cp.transport_guard(httpx.Request("GET", "https://abc.supabase.co/rest/v1/conferences")) is None
    assert cp.transport_guard(httpx.Request("HEAD", "https://abc.supabase.co/rest/v1/conferences")) is None


def test_a_real_supabase_client_is_guarded_before_a_request_leaves_the_machine():
    from supabase import create_client
    real = create_client("https://abc.supabase.co", "eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoic2VydmljZSJ9.abc")
    ro = cp.ReadOnlyClient(real)
    assert ro.transport_guarded is True
    session = real.postgrest.session
    with pytest.raises(cp.WriteBlocked):                                # the hook fires before any connection is made
        session.send(session.build_request("POST", "https://abc.supabase.co/rest/v1/conferences", json={"a": 1}))
    with pytest.raises(cp.WriteBlocked):
        ro.table("conferences").insert({"a": 1})


def test_create_client_is_replaced_so_every_later_client_is_read_only():
    import supabase as sb_mod
    original = sb_mod.create_client
    patches = cp.install_client_guard()
    try:
        client = sb_mod.create_client("https://abc.supabase.co", "eyJhbGciOiJIUzI1NiJ9.eyJyb2xlIjoic2VydmljZSJ9.abc")
        assert isinstance(client, cp.ReadOnlyClient)
        with pytest.raises(cp.WriteBlocked):
            client.table("conferences").update({"a": 1})
    finally:
        patches.undo()
    assert sb_mod.create_client is original


def test_the_recording_client_never_reaches_the_underlying_client_with_a_write(world):
    c = world.rec_client
    r = c.table("conferences").insert({"conference_name": "New"}).execute()
    assert r.data[0]["id"] < 0                                              # a would-be id, never a real one
    c.table("conferences").update({"city": "Hull"}).eq("id", 1).execute()
    c.table("pricing_tiers").delete().in_("id", [5]).execute()
    c.table("some_other_table").upsert({"conference_id": 1}, on_conflict="conference_id").execute()
    c.rpc("remediator_insert_tiers_if_empty", {"p_conference_id": 1}).execute()
    assert world.sb.writes() == [] and world.sb.rpc_log == []
    assert world.sb.tables["conferences"][0]["city"] == "Leeds" and len(world.sb.tables["pricing_tiers"]) == 2
    assert [(o["table"], o["op"]) for o in world.rec.ops] == [("conferences", "insert"), ("conferences", "update"),
                                                              ("pricing_tiers", "delete"), ("some_other_table", "upsert"),
                                                              ("remediator_insert_tiers_if_empty", "rpc")]
    assert [t["id"] for t in world.rec.ops[2]["removed"]] == [5]              # what the delete would have removed (a real SELECT)


def test_an_update_whose_compare_and_swap_fails_matches_nothing(world):
    r = world.rec_client.table("conferences").update({"archived": False}).eq("id", 1).eq("archived", True).execute()
    assert r.data == []                                                     # the row is not archived: nothing would change


# ============================================================================================ the recorder runs the real contract

def run_real_writes(world):
    """The same database.py calls the scraper makes for one re-read: a refused venue, a tier replace, an un-archive."""
    database.update_conference(1, {"venue_name": "Location Online", "specialty": "Cardiology"}, ctx=ctx(),
                               existing=conf_row(venue_name="Old Hotel"))       # OR-TA: a specific-rule removal (online marker)
    database.replace_pricing_tiers(1, [{"tier_label": "Delegate", "price_gbp": 250, "currency": "GBP", "evidence_url": URL,
                                        "evidence_identity": "own_page"}], ctx=ctx(), conf=conf_row(venue_name="Old Hotel"))


def test_the_recorder_runs_the_real_contract_and_records_a_removal(world):
    run_real_writes(world)
    assert world.sb.writes() == []                                          # NOTHING reached the (fake) production client
    ups = [o for o in world.rec.ops if o["table"] == "conferences" and o["op"] == "update" and not o["bookkeeping_only"]]
    assert ups and ups[0]["payload"]["venue_name"] is None                  # the contract nulled the marker 'venue'
    reasons = {(q["table_name"], q["field"], q["reason_code"]) for q in world.rec.quarantine.values()}
    assert ("conferences", "venue_name", dc.LOCATION_MARKER_VENUE) in reasons   # ... and copied it first, in memory only
    assert any(q["table_name"] == "pricing_tiers" and q["old_value"] and q["old_value"]["id"] == 5
               for q in world.rec.quarantine.values())                      # the stored hotel tier is removed with its reason
    assert database.contract_stats()[14][dc.LOCATION_MARKER_VENUE] >= 1


def test_an_unevidenced_proposal_keeps_the_stored_venue_and_records_the_flag(world):
    """OR-TA (owner rule 2026-12-10): 'Hotel Nowhere' (not on the page) over stored 'Old Hotel' is refused; 'Old Hotel'
    stays and the kept-unconfirmed flag is recorded (a would-be contract_flags write), never a removal."""
    database.update_conference(1, {"venue_name": "Hotel Nowhere"}, ctx=ctx(), existing=conf_row(venue_name="Old Hotel"))
    assert world.sb.writes() == []
    ups = [o for o in world.rec.ops if o["table"] == "conferences" and o["op"] == "update" and not o["bookkeeping_only"]]
    assert all("venue_name" not in o["payload"] for o in ups)
    assert any(o["table"] == "contract_flags" for o in world.rec.ops)
    assert database.contract_stats()[14][dc.STORED_VALUE_KEPT_UNCONFIRMED] >= 1


def build_report(world, **kw):
    hooks = cp.RunHooks(world.rec_client, None, None)
    hooks.reads.append({"id": 1, "title": "AKI Course 2027", "outcome": "written", "seconds": 1.0, "new": False})
    baseline = cp.read_baseline(world.rec.base, 14)
    report = {"source_id": 14, "source_name": "Test Society", "status": "success", "seconds": 1.0}
    cp.analyse(report, world.rec, hooks, baseline, database.contract_stats().get(14, {}))
    return report, hooks


def test_the_report_counts_fields_reasons_tiers_and_specialty(world):
    run_real_writes(world)
    report, _ = build_report(world)
    assert report["fields"]["venue_name"]["removed"] == 1
    assert report["specialty_changes"]["count"] == 0 or report["fields"].get("specialty")           # specialty is recomputed by the contract
    assert dc.LOCATION_MARKER_VENUE in report["reasons"]
    ex = report["reasons"][dc.LOCATION_MARKER_VENUE]["examples"][0]
    assert ex["conference_id"] == 1 and ex["field"] == "venue_name" and ex["old"] == "Old Hotel" and ex["new"] is None
    assert ex["category"] == "removed" and ex["title"] == "AKI Course 2027"
    t = report["tiers"]
    assert t["stored_total"] == 2 and t["after_total"] == 1 and t["events_changed"] == 1
    ev = t["examples"][0]
    assert [x["label"] for x in ev["before"]] == ["Hotel room", "Delegate"] and [x["label"] for x in ev["after"]] == ["Delegate"]
    assert report["quarantine_copies"] == len(world.rec.quarantine) >= 2
    assert report["reads"]["written"] == 1 and report["descriptions"]["blanked"] == 0


def test_a_source_that_would_lose_more_than_30_percent_of_its_prices_is_flagged(world):
    world.sb.tables["pricing_tiers"] = [tier(5, "Hotel room", 99), tier(7, "Dinner", 40)]          # both are removable rows
    # FW8 owner rule 2026-12-09: only a COMPLETE read with a kept set replaces stored tiers (an empty parse keeps them): the
    # page shows Delegate £250, so the two stored rows are replaced by one
    database.replace_pricing_tiers(1, [{"tier_label": "Delegate", "price_gbp": 250, "currency": "GBP", "evidence_url": URL,
                                        "evidence_identity": "own_page"}], ctx=ctx(), conf=conf_row())
    report, _ = build_report(world)
    assert world.sb.writes() == []
    assert report["tiers"]["stored_total"] == 2 and report["tiers"]["after_total"] == 1
    assert any("prices" in f and "50%" in f for f in report["flags"])


def test_a_description_blanked_is_counted_and_flagged(world):
    c = world.rec_client
    c.table("conferences").update({"description": None, "description_quality": "blanked_wrong_info"}).eq("id", 1).execute()
    report, _ = build_report(world)
    assert report["descriptions"]["blanked"] == 1 and report["descriptions"]["stored_with_description"] == 1
    assert any("descriptions" in f for f in report["flags"])


def test_unarchive_and_organiser_and_new_rows_are_listed(world):
    world.sb.tables["conferences"][0]["archived"] = True
    assert database.unarchive_conference(1, "re-read of 1: future dates", ctx()) is True
    database._ORGANISER_COLUMN["conferences"] = True
    new_id = database.insert_conference({k: v for k, v in conf_row().items() if k not in ("id", "description")}
                                        | {"organiser_name": "AKI Society"}, ctx=ctx())
    assert new_id < 0
    report, _ = build_report(world)
    assert world.sb.writes() == []
    assert report["unarchive_candidates"]["count"] == 1 and report["unarchive_candidates"]["examples"][0]["id"] == 1
    assert report["organiser_name_set"]["examples"][0]["organiser_name"] == "AKI Society"
    assert report["new_rows"]["count"] == 1


# ============================================================================================ run_source wiring

class StubScraper:
    """Just enough of scraper.py for run_source: patched attributes are what RunHooks replaces."""

    def __init__(self, calls):
        self.calls = calls
        self._ContractRun = type("_ContractRun", (), {"__init__": lambda s, *a, **k: None,
                                                      "stats": lambda s: {"detail_outcomes": {"degraded_thin_page": 2},
                                                                          "freshness_deferred": 1, "ai_deferred": 0}})

    def _detail_and_write(self, agent, source, shell, booking_url, new_hash, existing, **kw):
        self.calls.append(existing["id"])
        database.update_conference(existing["id"], {"venue_name": "Location Online"}, ctx=ctx(), existing=existing)   # OR-TA
        return "written"

    def scrape_source(self, source, recheck_all=False):
        assert recheck_all is True
        self._ContractRun()
        for _ in range(3):
            self._detail_and_write(None, source, {"title": "AKI"}, URL, "h", conf_row(venue_name="Old Hotel"))
        return {"status": "success", "conferences_found": 3, "conferences_inserted": 0, "conferences_updated": 3,
                "errors_encountered": 0, "error_details": None}

    def finish_shape(self, summary):
        return summary


def test_run_source_runs_the_scraper_path_caps_rows_and_reports(world):
    calls = []
    rep = cp.run_source(14, world.rec_client, max_rows=2, scraper=StubScraper(calls), database=database, data_contract=dc)
    assert world.sb.writes() == []
    assert rep["status"] == "success" and rep["source_name"] == "Test Society"
    assert rep["reads"]["rows_read"] == 2 and rep["reads"]["capped_by_preflight"] == {"max_rows": 1, "time": 0}
    assert rep["reads"]["written"] == 2 and rep["reads"]["deferred"] == 2           # 1 freshness-deferred + 1 pre-flight cap
    assert rep["degraded_reads"]["thin_page"] == 2
    assert calls == [1, 1]
    assert rep["fields"]["venue_name"]["removed"] >= 1


def test_run_source_for_a_source_that_is_not_active_is_an_error_not_a_crash(world):
    rep = cp.run_source(999, world.rec_client, scraper=StubScraper([]), database=database, data_contract=dc)
    assert rep["status"] == "not_found" and "not among the active sources" in rep["error"]


def test_the_hooks_are_removed_after_a_run(world):
    stub = StubScraper([])
    original = stub._detail_and_write
    cp.run_source(14, world.rec_client, scraper=stub, database=database, data_contract=dc)
    assert stub._detail_and_write == original
    assert database._log_rejection.__name__ == "_log_rejection"


def test_prerequisites_report_a_missing_holding_table(world):
    world.sb.absent.add("data_quarantine")
    pre = cp.probe_prerequisites(world.rec.base, database)
    assert pre["data_quarantine_table"] is False and "data_quarantine_error" in pre
    # the simulation still produces the copies a real run would make
    database.update_conference(1, {"venue_name": "Hotel Nowhere"}, ctx=ctx(), existing=conf_row())
    assert world.rec.quarantine


# ============================================================================================ rendering

def full_result(world):
    run_real_writes(world)
    report, hooks = build_report(world)
    report["ops"], report["quarantine"] = world.rec.ops, sorted(world.rec.quarantine.values(), key=lambda r: r["id"])
    return {"stamp": "20261209T000000Z", "contract_version": dc.CONTRACT_VERSION, "sources": [report],
            "prerequisites": {"data_quarantine_table": True}, "write_guard": "test"}


def test_report_rendering_markdown_json_and_jsonl(world, tmp_path):
    result = full_result(world)
    md = cp.render_markdown(result)
    for needle in ("# Contract pre-flight", "Nothing was written to production", "### Per field", "### Per reason code",
                   dc.LOCATION_MARKER_VENUE, "### Tiers", "### Specialty from -> to", "### organiser_name set", "### Un-archive candidates",
                   "### Descriptions", "AKI Course 2027"):
        assert needle in md
    paths = cp.write_reports(result, tmp_path / "preflight_x")
    data = json.loads(open(paths["json"]).read())
    assert data["sources"][0]["source_id"] == 14 and "ops" not in data["sources"][0]
    lines = [json.loads(x) for x in open(paths["jsonl"]).read().splitlines()]
    assert {x["kind"] for x in lines} == {"write", "quarantine"}
    assert any(x["kind"] == "quarantine" and x["reason_code"] == dc.LOCATION_MARKER_VENUE for x in lines)
    assert "source 14" in cp.console_summary(result)


def test_main_rejects_a_bad_sources_argument_without_touching_anything(capsys):
    assert cp.main(["--sources", "x,y"]) == 2
    assert cp.main(["--sources", " , "]) == 2


def test_assume_migration_answers_the_schema_probes_and_is_undone(world):
    assert database._organiser_column_exists() is False                      # the fixture's schema predates the migration
    patches = cp.Patches()
    assert set(cp.assume_migration(database, patches)) == set(cp.MIGRATION_PROBES)
    assert database._organiser_column_exists() is True and database._detail_columns_exist() is True
    database.mark_detail_read(1, "ok", "abc", seen=True)
    ups = [o for o in world.rec.ops if o["bookkeeping_only"]]
    assert ups and "detail_hash" in ups[-1]["payload"] and world.sb.writes() == []
    patches.undo()
    assert database._organiser_column_exists() is False
