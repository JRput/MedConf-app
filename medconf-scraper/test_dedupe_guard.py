"""EV-D7 (owner 2026-12-14): the scraper's insert guard against same-source duplicates after a site move.

RCPCH (31) moved its course pages: the old address answers 301 to the new one and the listing links only the new one, so
the new address was inserted as a second row (1884/3622, 1887/3625). Before a contract-on scrape inserts a row it now looks
for the stored live row of the SAME source that is this event (same title key + start date, or the read landed on a stored
address) and updates that row instead - its source_url moves to the new address - unless a safety rule says the two are
different events (city / venue differ, both addresses listed, course hubs / courses with sessions, ambiguous, other source).
Mocked agent and fake database (test_scraper_contract harness); nothing reaches the network or the production database.
"""
import copy
import logging

import pytest

import database
import scraper as scraper_mod
import test_scraper_contract as tsc

SID = 31
OLD = "https://www.rcpch.ac.uk/education-careers/courses/rcpch-course/how-manage-common-cardiac-problems-online"
NEW = "https://www.rcpch.ac.uk/education-careers/courses/rcpch-course/how-manage-common-cardiac-problems-0"
TITLE = "How to Manage: Common cardiac problems"


@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("DATA_CONTRACT_SOURCES", str(SID))
    for k in ("FRESHNESS_MAX_SECONDS", "AI_CALLS_PER_SOURCE", "FRESHNESS_MAX_ROWS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(scraper_mod, "_mismatch_ids", lambda sid: set())
    scraper_mod.SHAPES.clear()
    return monkeypatch


def _row(url=OLD, rid=1884, **kw):
    r = {"id": rid, "source_id": SID, "source_url": url, "conference_name": TITLE, "event_type": "course",
         "event_format": "online", "venue_name": None, "city": None, "archived": False, "pricing_tiers": [{"id": 1}],
         "start_date": tsc.iso(5), "end_date": tsc.iso(5), "listing_hash": "old-card", "last_detail_at": tsc.stamp(-9),
         "detail_hash": "old"}
    r.update(kw)
    return r


def _live_by_source(rows, extra=None):
    """_source_rows stand-in that honours the source id (OR-FW10: other sources' rows are never candidates)."""
    def f(sid, archived=False, updated_since=None):
        out = [copy.deepcopy(r) for r in rows.values()
               if bool(r.get("archived")) == archived and str(r.get("source_id")) == str(sid)]
        for r in out:
            r.update((extra or {}).get(r["id"], {}))
        return out
    return f


def _new_detail(url=NEW, **over):
    over.setdefault("conference_name", "How to manage - common CARDIAC problems")   # same title key, other punctuation / case
    over.setdefault("start_date", tsc.iso(5))
    over.setdefault("end_date", tsc.iso(5))
    over.setdefault("event_format", "online")
    over.setdefault("venue_name", None)
    over.setdefault("city", None)
    over.setdefault("event_type", "course")
    return tsc._detail(url, **over)


def _run(monkeypatch, rows, details, shells, *, ext=None, live_extra=None, insert_returns=901):
    world = tsc.World({r["source_url"]: r for r in rows}, insert_returns=insert_returns)
    agent = tsc.FakeAgent(shells, details, tsc.Ext(**(ext or {})))
    world.install(scraper_mod, monkeypatch, agent, contract_api=True)
    monkeypatch.setattr(scraper_mod, "_source_rows", _live_by_source({r["source_url"]: r for r in rows}, live_extra))
    summary = scraper_mod.scrape_source({"id": SID, "source_name": "RCPCH", "base_url": "https://www.rcpch.ac.uk"})
    return world, agent, summary


def _shell(url=NEW, title=TITLE):
    return {"title": title, "booking_url": url}


# ---------------------------------------------------------------- positive: the RCPCH move
def test_new_address_of_a_stored_event_updates_that_row(on, caplog):
    with caplog.at_level(logging.INFO):
        world, agent, summary = _run(on, [_row()], {NEW: _new_detail(), OLD: _new_detail(OLD)}, [_shell()])
    assert world.of("insert_conference") == []
    ups = world.of("update_conference")
    assert len(ups) == 1
    (_, (cid, changes), kw), = ups
    assert cid == 1884 and changes["source_url"] == NEW
    assert kw["ctx"]["writer"] == "scraper"                         # field changes still go through the data contract
    assert agent.detailed == [NEW]                                   # the old-address re-read (due tonight) was skipped
    assert summary["conferences_inserted"] == 0 and summary["conferences_updated"] == 1
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("DEDUPE source 31:")]
    assert lines == [f"DEDUPE source 31: #1884 updated instead of inserting 'How to manage - common CARDIAC problems'"]
    assert scraper_mod.SHAPES[SID].stats.get("dedupe_updates") == 1
    marks = world.of("mark_detail_read")
    assert marks and marks[-1][1][0] == 1884 and marks[-1][1][1] == "ok"


def test_an_unchanged_detail_hash_still_moves_the_address(on):
    # the stored hash equal to tonight's must not turn the fold-in into a no-write (the address has to move)
    on.setattr(scraper_mod, "detail_hash", lambda payload, fingerprint=None: "old")    # == the stored detail_hash
    world, agent, _ = _run(on, [_row(detail_hash="old")], {NEW: _new_detail()}, [_shell()])
    (_, (cid, changes), _kw), = world.of("update_conference")
    assert cid == 1884 and changes["source_url"] == NEW


def test_redirect_landing_on_a_stored_address_updates_that_row(on):
    # M1: the listing's new URL lands (after redirects) on the stored address; the title was reworded, the date is the same
    det = _new_detail(conference_name="Common cardiac problems (online course)", _page_url=OLD)
    world, agent, summary = _run(on, [_row()], {NEW: det}, [_shell()])
    assert world.of("insert_conference") == []
    (_, (cid, changes), _kw), = world.of("update_conference")
    assert cid == 1884 and changes["source_url"] == NEW


# ---------------------------------------------------------------- negatives (Level 2 safety rules)
def _inserted(world):
    return [c[1][0] for c in world.of("insert_conference")]


def test_different_city_is_a_different_event(on):
    rows = [_row(city="Pune", venue_name=None, event_format="in_person")]
    world, _, summary = _run(on, rows, {NEW: _new_detail(city="Abu Dhabi", event_format="in_person")}, [_shell()])
    assert len(_inserted(world)) == 1 and summary["conferences_inserted"] == 1
    assert world.of("update_conference") == []


def test_different_venue_is_a_different_event(on):
    rows = [_row(city="London", venue_name="RCPCH, Theobalds Road", event_format="in_person")]
    det = _new_detail(city="London", venue_name="Manchester Central", event_format="in_person")
    world, _, _ = _run(on, rows, {NEW: det}, [_shell()])
    assert len(_inserted(world)) == 1


def test_one_side_without_a_city_is_a_conflict(on):
    # EV-FX1 HIGH-1 (owner 2026-12-14): a city on ONE side only is no longer "no conflict" - the title + date fold is refused
    rows = [_row(city=None)]
    world, _, _ = _run(on, rows, {NEW: _new_detail(city="London", event_format="online"), OLD: _new_detail(OLD)}, [_shell()])
    assert len(_inserted(world)) == 1
    assert all(c[1][1].get("source_url", OLD) == OLD for c in world.of("update_conference"))


def test_both_addresses_on_todays_listing_are_two_events(on):
    shells = [_shell(OLD), _shell(NEW)]
    world, agent, summary = _run(on, [_row(last_detail_at=tsc.stamp(-1))], {OLD: _new_detail(OLD), NEW: _new_detail()}, shells)
    ins = _inserted(world)
    assert len(ins) == 1 and ins[0]["source_url"] == NEW
    assert all(c[1][1].get("source_url", OLD) == OLD for c in world.of("update_conference"))


def test_different_start_date_is_a_different_event(on):
    world, _, _ = _run(on, [_row()], {NEW: _new_detail(start_date=tsc.iso(40), end_date=tsc.iso(40))}, [_shell()])
    assert len(_inserted(world)) == 1


def test_two_candidates_are_ambiguous(on, caplog):
    rows = [_row(), _row(url=OLD + "-x", rid=1885)]
    with caplog.at_level(logging.INFO):
        world, _, _ = _run(on, rows, {NEW: _new_detail()}, [_shell()])
    assert len(_inserted(world)) == 1
    assert any("2 live rows match" in r.getMessage() for r in caplog.records)


def test_course_hub_sources_never_fold(on):
    world, _, _ = _run(on, [_row()], {NEW: _new_detail(), OLD: _new_detail(OLD)}, [_shell()], ext={"ALWAYS_REDETAIL": True})
    assert len(_inserted(world)) == 1


def test_a_course_with_sessions_never_folds(on):
    sess = [{"start_date": tsc.iso(5), "end_date": tsc.iso(5), "city": "Leeds", "_idx": 0}]
    world, _, _ = _run(on, [_row()], {NEW: _new_detail(sessions=sess)}, [_shell()])
    assert len(_inserted(world)) == 1


def test_a_stored_course_with_future_sessions_never_folds(on):
    world, _, _ = _run(on, [_row()], {NEW: _new_detail()}, [_shell()], live_extra={1884: {"next_session_date": tsc.iso(5)}})
    assert len(_inserted(world)) == 1


def test_never_across_sources(on):
    # OR-FW10: an identical event stored by ANOTHER source is never a candidate (only this source's live rows are read)
    world, _, _ = _run(on, [_row(source_id=60)], {NEW: _new_detail()}, [_shell()])
    ins = _inserted(world)
    assert len(ins) == 1 and ins[0]["source_id"] == SID
    assert world.of("update_conference") == []


def test_fresh_row_owned_elsewhere_is_refused():
    # the fresh lookup re-checks the owner (OR-FW10) even if a stale live list named the row
    class CX:
        live_rows = {1884: _row()}
        listed_keys = set()
    fresh = _row(source_id=60)
    orig = scraper_mod.get_conference_by_source_url
    scraper_mod.get_conference_by_source_url = lambda u: copy.deepcopy(fresh)
    try:
        twin, why = scraper_mod._dedupe_twin({"id": SID}, CX(), {"conference_name": TITLE, "start_date": tsc.iso(5),
                                                                "source_url": NEW}, None, NEW, NEW, False)
    finally:
        scraper_mod.get_conference_by_source_url = orig
    assert twin is None and why == "foreign"


def test_archived_rows_are_not_candidates(on):
    world, _, _ = _run(on, [_row(archived=True)], {NEW: _new_detail()}, [_shell()])
    assert len(_inserted(world)) == 1


def test_a_failed_read_neither_inserts_nor_updates(on, caplog):
    det = _new_detail(_detail_failed=True)
    with caplog.at_level(logging.WARNING):
        world, _, summary = _run(on, [_row(last_detail_at=tsc.stamp(-1))], {NEW: det}, [_shell()])
    assert _inserted(world) == [] and world.of("update_conference") == []
    assert any("failed read of" in r.getMessage() and "#1884 kept" in r.getMessage() for r in caplog.records)


def test_contract_off_source_keeps_the_old_behaviour(monkeypatch):
    monkeypatch.delenv("DATA_CONTRACT_SOURCES", raising=False)
    world = tsc.World({OLD: _row()}, insert_returns=901)
    agent = tsc.FakeAgent([_shell()], {NEW: _new_detail()}, tsc.Ext())
    world.install(scraper_mod, monkeypatch, agent)
    scraper_mod.scrape_source({"id": SID, "source_name": "RCPCH", "base_url": "https://www.rcpch.ac.uk"})
    assert len(world.of("insert_conference")) == 1


def test_unknown_live_rows_fail_open_to_the_old_insert():
    class CX:
        live_rows = None
        listed_keys = set()
    twin, why = scraper_mod._dedupe_twin({"id": SID}, CX(), {"conference_name": TITLE, "start_date": "2026-12-15"},
                                         None, NEW, NEW, False)
    assert twin is None and why == "live_rows_unknown"


# ---------------------------------------------------------------- helpers
@pytest.mark.parametrize("a,b", [
    ("How to Manage: Common cardiac problems", "how to manage common  cardiac problems"),
    ("Statement and Report Writing: Level 3, England/Wales - January 2027",
     "Statement & Report Writing - Level 3 England Wales January 2027"),
    ("Café – Médecine", "cafe medecine"),
])
def test_title_key_ignores_case_punctuation_and_accents(a, b):
    assert database.dedupe_title_key(a) == database.dedupe_title_key(b)


def test_title_key_keeps_real_differences():
    assert database.dedupe_title_key("Level 3, England/Wales - January 2027") != \
        database.dedupe_title_key("Level 3, Scotland - January 2027")
    assert database.dedupe_title_key("") == "" and database.dedupe_title_key(None) == ""


def test_place_conflict_rule():
    assert scraper_mod._place_conflict({"city": "London"}, {"city": "london "}) is None
    assert scraper_mod._place_conflict({"city": "London"}, {"city": None}) is None
    assert scraper_mod._place_conflict({"city": "Pune"}, {"city": "Abu Dhabi"}) == "city"
    assert scraper_mod._place_conflict({"venue_name": "A Hall"}, {"venue_name": "B Hall"}) == "venue_name"
