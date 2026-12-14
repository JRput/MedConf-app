"""EV-D7 (owner 2026-12-14), simplified by NT-1 (owner night 2026-12-14): the scraper's insert guard against same-source
duplicates after a site move.

RCPCH (31) moved its course pages: the old address answers 301 to the new one and the listing links only the new one, so
the new address was inserted as a second row (1884/3622, 1887/3625). Before a contract-on scrape inserts a row it now looks
for the stored live row of the SAME source whose old address REDIRECTS to the new row's address (the only fold rule since
NT-1) and updates that row instead - its source_url moves to the new address. The title + start-date fold (M2) and the
"landed on a stored address" rule (M1) are gone: same title + date without a redirect is two rows (listed for the owner as
"possible duplicates" by coverage_report.py). Safety rules kept: both addresses listed, course hubs / sessions, ambiguous,
other source, fresh re-read, failed read.
Mocked agent and fake database (test_scraper_contract harness); every redirect check is faked - nothing reaches the network
or the production database.
"""
import copy
import logging
import types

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
    monkeypatch.setattr(scraper_mod, "_resolve_final_url", lambda u: u)     # default: no address redirects (no network)
    scraper_mod.SHAPES.clear()
    return monkeypatch


def _redirects(mp, mapping):
    """The stored old addresses in `mapping` answer a redirect to their new address; every other address answers itself."""
    mp.setattr(scraper_mod, "_resolve_final_url", lambda u: mapping.get(u, u))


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


def _inserted(world):
    return [c[1][0] for c in world.of("insert_conference")]


# ---------------------------------------------------------------- positive: the RCPCH move
def test_new_address_of_a_stored_event_updates_that_row(on, caplog):
    _redirects(on, {OLD: NEW})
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
    _redirects(on, {OLD: NEW})
    world, agent, _ = _run(on, [_row(detail_hash="old")], {NEW: _new_detail()}, [_shell()])
    (_, (cid, changes), _kw), = world.of("update_conference")
    assert cid == 1884 and changes["source_url"] == NEW


def test_landing_on_a_stored_address_without_the_old_address_redirecting_is_inserted(on):
    # NT-1: the M1 "landed" rule is gone - only the stored OLD address redirecting to the new one folds
    det = _new_detail(conference_name="Common cardiac problems (online course)", _page_url=OLD)
    world, agent, summary = _run(on, [_row()], {NEW: det, OLD: _new_detail(OLD)}, [_shell()])
    assert len(world.of("insert_conference")) == 1
    assert all(c[1][1].get("source_url", OLD) == OLD for c in world.of("update_conference"))


def test_same_title_and_date_without_a_redirect_is_two_rows(on):
    # NT-1: the title + start-date fold (M2) is gone - same title key, same date, other URL, no redirect -> inserted
    world, _, summary = _run(on, [_row()], {NEW: _new_detail(), OLD: _new_detail(OLD)}, [_shell()])
    ins = _inserted(world)
    assert len(ins) == 1 and ins[0]["source_url"] == NEW and summary["conferences_inserted"] == 1
    assert all(c[1][1].get("source_url", OLD) == OLD for c in world.of("update_conference"))


@pytest.mark.parametrize("stored,new", [
    ({"city": "Pune", "event_format": "in_person"}, {"city": "Abu Dhabi", "event_format": "in_person"}),
    ({"city": "London", "venue_name": "RCPCH, Theobalds Road", "event_format": "in_person"},
     {"city": "London", "venue_name": "Manchester Central", "event_format": "in_person"}),
    ({"city": None}, {"city": "London", "event_format": "in_person"}),
])
def test_a_redirect_folds_even_when_place_or_format_differ(on, stored, new):
    # NT-1: the redirect is the evidence; place / format differences are field updates the data contract judges
    _redirects(on, {OLD: NEW})
    world, _, _ = _run(on, [_row(**stored)], {NEW: _new_detail(**new)}, [_shell()])
    assert _inserted(world) == []
    (_, (cid, changes), kw), = world.of("update_conference")
    assert cid == 1884 and changes["source_url"] == NEW and kw["ctx"]["writer"] == "scraper"


# ---------------------------------------------------------------- negatives (Level 2 safety rules)
def test_both_addresses_on_todays_listing_are_two_events(on):
    _redirects(on, {OLD: NEW})
    shells = [_shell(OLD), _shell(NEW)]
    world, agent, summary = _run(on, [_row(last_detail_at=tsc.stamp(-1))], {OLD: _new_detail(OLD), NEW: _new_detail()}, shells)
    ins = _inserted(world)
    assert len(ins) == 1 and ins[0]["source_url"] == NEW
    assert all(c[1][1].get("source_url", OLD) == OLD for c in world.of("update_conference"))


def test_different_start_date_is_a_different_event(on):
    _redirects(on, {OLD: NEW})
    world, _, _ = _run(on, [_row()], {NEW: _new_detail(start_date=tsc.iso(40), end_date=tsc.iso(40))}, [_shell()])
    assert len(_inserted(world)) == 1


def test_two_candidates_are_ambiguous(on, caplog):
    rows = [_row(), _row(url=OLD + "-x", rid=1885)]
    _redirects(on, {OLD: NEW, OLD + "-x": NEW})
    with caplog.at_level(logging.INFO):
        world, _, _ = _run(on, rows, {NEW: _new_detail()}, [_shell()])
    assert len(_inserted(world)) == 1
    assert any("2 live rows redirect to" in r.getMessage() for r in caplog.records)


def test_course_hub_sources_never_fold(on):
    _redirects(on, {OLD: NEW})
    world, _, _ = _run(on, [_row()], {NEW: _new_detail(), OLD: _new_detail(OLD)}, [_shell()], ext={"ALWAYS_REDETAIL": True})
    assert len(_inserted(world)) == 1


def test_a_course_with_sessions_never_folds(on):
    _redirects(on, {OLD: NEW})
    sess = [{"start_date": tsc.iso(5), "end_date": tsc.iso(5), "city": "Leeds", "_idx": 0}]
    world, _, _ = _run(on, [_row()], {NEW: _new_detail(sessions=sess)}, [_shell()])
    assert len(_inserted(world)) == 1


def test_a_stored_course_with_future_sessions_never_folds(on):
    _redirects(on, {OLD: NEW})
    world, _, _ = _run(on, [_row()], {NEW: _new_detail()}, [_shell()], live_extra={1884: {"next_session_date": tsc.iso(5)}})
    assert len(_inserted(world)) == 1


def test_never_across_sources(on):
    _redirects(on, {OLD: NEW})
    # OR-FW10: an identical event stored by ANOTHER source is never a candidate (only this source's live rows are read)
    world, _, _ = _run(on, [_row(source_id=60)], {NEW: _new_detail()}, [_shell()])
    ins = _inserted(world)
    assert len(ins) == 1 and ins[0]["source_id"] == SID
    assert world.of("update_conference") == []


def test_fresh_row_owned_elsewhere_is_refused():
    # the fresh lookup re-checks the owner (OR-FW10) even if a stale live list named the row
    cx = types.SimpleNamespace(live_rows={1884: _row()}, listed_keys=set(), deduped_ids=set(), redirect_cache={},
                               redirect_probes=0, redirect_capped=0)
    fresh = _row(source_id=60)
    orig = scraper_mod.get_conference_by_source_url, scraper_mod._resolve_final_url
    scraper_mod.get_conference_by_source_url = lambda u: copy.deepcopy(fresh)
    scraper_mod._resolve_final_url = lambda u: NEW if u == OLD else u
    try:
        twin, why = scraper_mod._dedupe_twin({"id": SID}, cx, {"conference_name": TITLE, "start_date": tsc.iso(5),
                                                               "source_url": NEW}, None, NEW, False)
    finally:
        scraper_mod.get_conference_by_source_url, scraper_mod._resolve_final_url = orig
    assert twin is None and why == "foreign"


def test_archived_rows_are_not_candidates(on):
    _redirects(on, {OLD: NEW})
    world, _, _ = _run(on, [_row(archived=True)], {NEW: _new_detail()}, [_shell()])
    assert len(_inserted(world)) == 1


def test_a_failed_read_neither_inserts_nor_updates(on, caplog):
    _redirects(on, {OLD: NEW})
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
                                         None, NEW, False)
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
