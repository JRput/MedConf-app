"""OR-FW10 (2026-12-11): a scrape of one source never takes over another source's existing row.

BTS (126, which lists external ERS events) matched two rows owned by ERS (60) by source_url and rewrote source_id,
conference_name, specialty and venue_name. Rule: an existing row belongs to its stored source_id; a different source's
shell for that URL is skipped (one INFO line, counted), and database.update_conference / patch_conference refuse a
source_id change on an existing row for every caller. Mocked agent and fake Supabase; nothing reaches the network or the
production database.
"""
import logging

import pytest

import database
import scraper as scraper_mod
import test_scraper_contract as tsc
from test_database_contract import conf_row, install

ERS_URL = "https://www.ersnet.org/events/thoracic-ultrasound-training-programme-part-two-oxford-2/"
NEW_URL = "https://www.brit-thoracic.org.uk/events/new-bts-event"


def _ers_row(**kw):
    shell = {"title": "Thoracic ultrasound training programme", "booking_url": ERS_URL}
    r = {"id": 2674, "source_id": 60, "source_url": ERS_URL, "conference_name": "Thoracic ultrasound training programme",
         "specialty": "Respiratory Medicine", "event_format": "in_person", "venue_name": "Oxford Hospital",
         "city": "Oxford", "archived": False, "pricing_tiers": [{"id": 1}], "start_date": tsc.iso(80),
         "end_date": tsc.iso(81), "listing_hash": "stale", "last_detail_at": tsc.stamp(-1)}
    r.update(kw)
    return r


def _run(monkeypatch, rows, details, shells, source_id, contract_api):
    world = tsc.World(rows, insert_returns=901)
    agent = tsc.FakeAgent(shells, details, tsc.Ext())
    world.install(scraper_mod, monkeypatch, agent, contract_api=contract_api)
    if contract_api:
        monkeypatch.setattr(scraper_mod, "_source_rows", tsc._live({r["source_url"]: r for r in rows.values()}))
        monkeypatch.setattr(scraper_mod, "_mismatch_ids", lambda sid: set())
        scraper_mod.SHAPES.clear()
    summary = scraper_mod.scrape_source({"id": source_id, "source_name": "S", "base_url": "https://x.org"})
    return world, agent, summary


def _bts_detail(url):
    # what the BTS extractor would return for the ERS page: its own name / specialty / venue
    return tsc._detail(url, conference_name="ERS thoracic ultrasound (BTS listing)", specialty="Respiratory",
                       venue_name="Churchill Hospital", city="Oxford")


def _write_calls(world):
    return [c for c in world.calls if c[0] in ("update_conference", "insert_conference", "bump_last_seen",
                                               "mark_detail_read", "replace_pricing_tiers", "insert_pricing_tiers",
                                               "delete_pricing_tiers", "replace_course_sessions")]


@pytest.mark.parametrize("contract_on", [True, False], ids=["contract_on", "contract_off"])
def test_other_sources_shell_for_an_owned_row_changes_nothing(monkeypatch, caplog, contract_on):
    if contract_on:
        monkeypatch.setenv("DATA_CONTRACT_SOURCES", "126")
        monkeypatch.delenv("FRESHNESS_MAX_SECONDS", raising=False)
    else:
        monkeypatch.delenv("DATA_CONTRACT_SOURCES", raising=False)
    shells = [{"title": "ERS thoracic ultrasound", "booking_url": ERS_URL}]
    with caplog.at_level(logging.INFO):
        world, agent, summary = _run(monkeypatch, {ERS_URL: _ers_row()}, {ERS_URL: _bts_detail(ERS_URL)}, shells, 126,
                                     contract_api=contract_on)
    assert _write_calls(world) == []                     # no update, no seen-bump, no tiers, no hash
    assert agent.detailed == []                          # not even read
    assert summary["conferences_updated"] == 0 and summary["conferences_inserted"] == 0
    msgs = [r.getMessage() for r in caplog.records if "owned by source" in r.getMessage()]
    assert len(msgs) == 1 and "126" in msgs[0] and "60" in msgs[0] and "2674" in msgs[0]
    if contract_on:
        assert scraper_mod.SHAPES[126].stats.get("foreign_rows_skipped") == 1


@pytest.mark.parametrize("contract_on", [True, False], ids=["contract_on", "contract_off"])
def test_owning_source_still_updates_its_own_row(monkeypatch, contract_on):
    if contract_on:
        monkeypatch.setenv("DATA_CONTRACT_SOURCES", "60")
    else:
        monkeypatch.delenv("DATA_CONTRACT_SOURCES", raising=False)
    shells = [{"title": "Thoracic ultrasound", "booking_url": ERS_URL}]
    det = tsc._detail(ERS_URL, conference_name="Thoracic ultrasound training programme part two", specialty="Respiratory Medicine",
                      venue_name="Oxford Hospital", city="Oxford")
    world, agent, summary = _run(monkeypatch, {ERS_URL: _ers_row()}, {ERS_URL: det}, shells, 60, contract_api=contract_on)
    assert agent.detailed == [ERS_URL]
    ups = world.of("update_conference")
    assert len(ups) == 1 and ups[0][1][0] == 2674
    assert "source_id" not in ups[0][1][1]               # unchanged value is no change
    assert summary["conferences_updated"] == 1


@pytest.mark.parametrize("contract_on", [True, False], ids=["contract_on", "contract_off"])
def test_brand_new_url_still_inserts_under_the_scraping_source(monkeypatch, contract_on):
    if contract_on:
        monkeypatch.setenv("DATA_CONTRACT_SOURCES", "126")
    else:
        monkeypatch.delenv("DATA_CONTRACT_SOURCES", raising=False)
    shells = [{"title": "ERS thoracic ultrasound", "booking_url": ERS_URL},
              {"title": "New BTS event", "booking_url": NEW_URL}]
    details = {ERS_URL: _bts_detail(ERS_URL), NEW_URL: tsc._detail(NEW_URL, conference_name="New BTS event")}
    world, agent, summary = _run(monkeypatch, {ERS_URL: _ers_row()}, details, shells, 126, contract_api=contract_on)
    ins = world.of("insert_conference")
    assert len(ins) == 1 and ins[0][1][0]["source_id"] == 126 and ins[0][1][0]["source_url"] == NEW_URL
    assert agent.detailed == [NEW_URL]
    assert [c for c in world.of("update_conference")] == []
    assert summary["conferences_inserted"] == 1


def test_row_with_no_stored_owner_is_not_treated_as_foreign():
    assert scraper_mod._row_owner_elsewhere({"id": 126}, {"id": 5, "source_id": None}) is None
    assert scraper_mod._row_owner_elsewhere({"id": 126}, {"id": 5, "source_id": 126}) is None
    assert scraper_mod._row_owner_elsewhere({"id": 126}, {"id": 5, "source_id": "126"}) is None
    assert scraper_mod._row_owner_elsewhere({"id": 126}, {"id": 5, "source_id": 60}) == 60
    assert scraper_mod._row_owner_elsewhere({"id": 126}, None) is None


# ---------------------------------------------------------------- safety net in database.py (every caller)
BTS_CHANGE = {"source_id": 126, "conference_name": "Hijacked", "specialty": "Respiratory", "venue_name": "Churchill Hospital"}


def _stored_row(sb):
    return dict(sb.tables["conferences"][0])


@pytest.mark.parametrize("env", [None, "all", "126", "60"])
@pytest.mark.parametrize("pass_existing", [True, False])
def test_update_conference_refuses_a_different_source_id(monkeypatch, caplog, env, pass_existing):
    if env is None:
        monkeypatch.delenv("DATA_CONTRACT_SOURCES", raising=False)
    else:
        monkeypatch.setenv("DATA_CONTRACT_SOURCES", env)
    row = conf_row(id=2674, source_id=60, specialty="Respiratory Medicine")
    sb = install(monkeypatch, conferences=[row], data_quarantine=[])
    before = _stored_row(sb)
    from test_database_contract import ctx
    with caplog.at_level(logging.WARNING):
        database.update_conference(2674, dict(BTS_CHANGE), ctx=ctx(source_id=126), existing=dict(row) if pass_existing else None)
    assert _stored_row(sb) == before
    assert any("belongs to source 60" in r.getMessage() and r.levelno == logging.WARNING for r in caplog.records)
    assert not sb.tables.get("data_quarantine")           # a refusal copies nothing


def test_update_conference_drops_an_unchanged_source_id_and_still_writes(monkeypatch):
    monkeypatch.delenv("DATA_CONTRACT_SOURCES", raising=False)
    row = conf_row(id=2674, source_id=60)
    sb = install(monkeypatch, conferences=[row])
    database.update_conference(2674, {"source_id": 60, "city": "Oxford"})
    got = _stored_row(sb)
    assert got["source_id"] == 60 and got["city"] == "Oxford"


@pytest.mark.parametrize("env", [None, "all"])
def test_patch_conference_refuses_a_different_source_id(monkeypatch, env):
    if env is None:
        monkeypatch.delenv("DATA_CONTRACT_SOURCES", raising=False)
    else:
        monkeypatch.setenv("DATA_CONTRACT_SOURCES", env)
    row = conf_row(id=2674, source_id=60)
    sb = install(monkeypatch, conferences=[row], data_quarantine=[])
    before = _stored_row(sb)
    from test_database_contract import ctx
    assert database.patch_conference(2674, {"source_id": 126, "city": "Elsewhere"}, ctx=ctx(source_id=126)) is False
    assert _stored_row(sb) == before
