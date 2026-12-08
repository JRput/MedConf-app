"""Anti-bot 'blocked' outcome: scrape_source status + group exit code."""
import logging

import pytest

import main
import scraper


class FakeBrowser:
    def __init__(self, challenged):
        self.challenged_count = 1 if challenged else 0
        self.last_challenge_url = "https://arvo.example/events" if challenged else None


class FakeAgent:
    challenged = False
    shells = []

    def __init__(self, source):
        self.browser = FakeBrowser(FakeAgent.challenged)

    def open_browser(self): pass
    def close_browser(self): pass
    def list_shells(self): return FakeAgent.shells


SRC = {"id": 42, "source_name": "ARVO", "base_url": "https://arvo.example"}


@pytest.fixture(autouse=True)
def _no_production_writes(monkeypatch):
    """Every test here runs the real ``main.run_single_source`` / ``scraper.scrape_source``
    for a fake source. Before 2026-11-20 the tests that did not stub the writers
    themselves inserted 278 'blocked by anti-bot challenge (https://arvo.example/events)'
    rows for ARVO (42) into the production ``scraper_logs`` table and ran the real
    archival passes, every time the suite ran with ``.env`` present. Nothing in this
    file may reach the database."""
    def _refuse(*a, **k):
        raise AssertionError("test_blocked_status must not write to the database")
    monkeypatch.setattr(main, "log_scrape_run", _refuse)
    monkeypatch.setattr(main, "update_source_last_full_walk", _refuse)
    for fn in ("archive_expired_conferences", "archive_undated_past_conferences",
               "archive_stale_conferences", "close_passed_abstract_deadlines"):
        monkeypatch.setattr(main, fn, _refuse)
    monkeypatch.setattr(main, "get_recent_log_statuses", lambda sid, n: [])
    monkeypatch.setattr(main, "get_last_success_at", lambda sid: None)
    import database
    monkeypatch.setattr(database, "insert_scraper_log", _refuse)
    # Brief F6: run_single_source stores the shape fingerprint through finish_shape (a measurement table):
    # never from a test. The shape of a test run is dropped.
    monkeypatch.setattr(main, "finish_shape", lambda summary, **k: summary)
    scraper.SHAPES.clear()


def _scrape(monkeypatch, challenged):
    FakeAgent.challenged = challenged
    monkeypatch.setattr(scraper, "AgentLoop", FakeAgent)
    return scraper.scrape_source(SRC)


def test_challenged_zero_cards_is_blocked(monkeypatch, caplog):
    with caplog.at_level(logging.WARNING, logger="medconf-scraper"):
        s = _scrape(monkeypatch, True)
    assert s["status"] == "blocked"
    assert "anti-bot" in s["error_details"]
    assert any("ARVO" in r.message and r.levelno == logging.WARNING for r in caplog.records)


def test_zero_cards_without_challenge_is_failed(monkeypatch):
    s = _scrape(monkeypatch, False)
    assert s["status"] == "failed"


def _run_single(monkeypatch, status, history):
    logged = []
    monkeypatch.setattr(main, "get_active_sources", lambda: [SRC])
    monkeypatch.setattr(main, "scrape_source", lambda src: {"source_id": 42, "status": status})
    monkeypatch.setattr(main, "get_recent_log_statuses", lambda sid, n: history[:n])
    monkeypatch.setattr(main, "get_last_success_at", lambda sid: None)
    monkeypatch.setattr(main, "log_scrape_run", lambda s: logged.append(s))
    monkeypatch.setattr(main, "update_source_last_full_walk", lambda sid: None)
    for fn in ("archive_expired_conferences", "archive_undated_past_conferences",
               "archive_stale_conferences", "close_passed_abstract_deadlines"):
        monkeypatch.setattr(main, fn, lambda *a, **k: 0)
    rc = main.run_single_source(42)
    assert logged and logged[0]["status"] == status  # blocked is recorded, not hidden
    return rc


def test_single_block_does_not_fail_group(monkeypatch):
    assert _run_single(monkeypatch, "blocked", ["success", "success"]) == 2


def test_two_prior_blocked_fails_group(monkeypatch, caplog):
    with caplog.at_level(logging.ERROR, logger="medconf-scraper"):
        assert _run_single(monkeypatch, "blocked", ["blocked", "blocked"]) == 1
    assert any("Source 42 blocked by anti-bot for 3 consecutive runs" in r.message
               for r in caplog.records)


def test_streak_broken_by_success_or_short_history(monkeypatch):
    assert _run_single(monkeypatch, "blocked", ["blocked", "success"]) == 2
    assert _run_single(monkeypatch, "blocked", ["blocked"]) == 2


def test_failed_still_fails_immediately(monkeypatch):
    assert _run_single(monkeypatch, "failed", []) == 1


def test_group_exit_codes(monkeypatch):
    monkeypatch.setattr(main, "run_single_source", lambda sid: 0)
    assert main.run_source_group([42]) == 0
    monkeypatch.setattr(main, "run_single_source", lambda sid: 1)
    assert main.run_source_group([42]) == 1


# --- http_fetch path (BIASP case: httpx 403 + browser fallback fails) ---------
from extractors import http_fetch
from test_http_fetch import (FakeBrowserController, FakeResponse, _make_caller_page,
                             _patch_httpx_client, _restore_httpx_client)


class _DeadNewPage:
    def goto(self, *a, **kw):
        raise RuntimeError("still challenged")

    def close(self):
        pass


def _listing_agent(httpx_status, new_page):
    class Agent(FakeAgent):
        def __init__(self, source):
            caller_page, _ = _make_caller_page(new_page)
            self.browser = FakeBrowserController(caller_page)
            self.browser.challenged_count = 0
            self.browser.last_challenge_url = None

        def list_shells(self):
            http_fetch.fetch_html("https://biasp.example/events/", browser=self.browser, timeout=5.0)
            return []
    return Agent


def test_httpx_403_plus_failed_browser_is_blocked(monkeypatch):
    original = http_fetch.httpx.Client
    try:
        _patch_httpx_client(None, FakeResponse(403, "Forbidden"))
        monkeypatch.setattr(scraper, "AgentLoop", _listing_agent(403, _DeadNewPage()))
        s = scraper.scrape_source({"id": 72, "source_name": "BIASP", "base_url": "https://biasp.example"})
    finally:
        _restore_httpx_client(original)
    assert s["status"] == "blocked"
    assert "biasp.example" in s["error_details"]


def test_httpx_blocked_without_browser_registers_block():
    original = http_fetch.httpx.Client
    try:
        _patch_httpx_client(None, FakeResponse(403, "Forbidden"))
        http_fetch.reset_blocks()
        assert http_fetch.fetch_html("https://x.example/e", browser=None, timeout=5.0) is None
    finally:
        _restore_httpx_client(original)
    assert http_fetch.last_fetch_problem["blocked"] == 1


def test_httpx_404_is_not_a_block(monkeypatch):
    original = http_fetch.httpx.Client
    try:
        _patch_httpx_client(None, FakeResponse(404, "nope"))
        http_fetch.reset_blocks()
        assert http_fetch.fetch_html("https://x.example/e", browser=None, timeout=5.0) is None
    finally:
        _restore_httpx_client(original)
    assert http_fetch.last_fetch_problem["blocked"] == 0 and http_fetch.last_fetch_problem["unreachable"] == 0


def test_stale_block_does_not_leak_into_next_source(monkeypatch):
    http_fetch.last_fetch_problem["unreachable"] = 5
    s = _scrape(monkeypatch, False)   # scrape_source resets the registry
    assert s["status"] == "failed"


# --- unreachable (FDI case: connect timeouts, no HTTP response) ---------------
import httpx as _httpx


def _timeout_agent():
    class Agent(FakeAgent):
        def __init__(self, source):
            caller_page, _ = _make_caller_page(_DeadNewPage())
            self.browser = FakeBrowserController(caller_page)
            self.browser.challenged_count = 0
            self.browser.last_challenge_url = None

        def list_shells(self):
            for _ in range(3):
                http_fetch.fetch_html("https://fdi.example/all-events", browser=self.browser, timeout=1.0)
            return []
    return Agent


def test_three_connect_timeouts_is_unreachable(monkeypatch, caplog):
    original = http_fetch.httpx.Client
    try:
        _patch_httpx_client(None, _httpx.ConnectTimeout("timed out"))
        monkeypatch.setattr(scraper, "AgentLoop", _timeout_agent())
        with caplog.at_level(logging.WARNING, logger="medconf-scraper"):
            s = scraper.scrape_source({"id": 63, "source_name": "FDI", "base_url": "https://fdi.example"})
    finally:
        _restore_httpx_client(original)
    assert s["status"] == "unreachable"
    assert "fdi.example" in s["error_details"]
    assert any("UNREACHABLE" in r.message and "FDI" in r.message for r in caplog.records)


def test_http_404_listing_stays_failed(monkeypatch):
    original = http_fetch.httpx.Client
    try:
        _patch_httpx_client(None, FakeResponse(404, "nope"))
        monkeypatch.setattr(scraper, "AgentLoop", _timeout_agent())
        s = scraper.scrape_source({"id": 63, "source_name": "FDI", "base_url": "https://fdi.example"})
    finally:
        _restore_httpx_client(original)
    assert s["status"] == "failed"


def test_unreachable_tolerated_once(monkeypatch):
    assert _run_single(monkeypatch, "unreachable", ["success", "success"]) == 2


def test_mixed_blocked_unreachable_streak_goes_red(monkeypatch, caplog):
    with caplog.at_level(logging.ERROR, logger="medconf-scraper"):
        assert _run_single(monkeypatch, "unreachable", ["blocked", "unreachable"]) == 1
        assert _run_single(monkeypatch, "blocked", ["unreachable", "blocked"]) == 1
    assert any("3 consecutive runs" in r.message for r in caplog.records)
    assert _run_single(monkeypatch, "unreachable", ["blocked", "failed"]) == 2


class FakeExtractor:
    verified_empty = None


def test_verified_empty_listing_is_success(monkeypatch, caplog):
    """An extractor that proves the site lists nothing (ESTRO API, 2026-10-12)
    yields success with 0 found, not failed."""
    class Agent(FakeAgent):
        def __init__(self, source):
            super().__init__(source)
            self.extractor = FakeExtractor()
            self.extractor.verified_empty = "events API lists no published upcoming congresses"
    FakeAgent.challenged = False
    FakeAgent.shells = []
    monkeypatch.setattr(scraper, "AgentLoop", Agent)
    with caplog.at_level(logging.WARNING):
        summary = scraper.scrape_source(SRC)
    assert summary["status"] == "success"
    assert summary["conferences_found"] == 0
    assert "verified empty" in summary["error_details"]
    assert any("verified EMPTY" in r.message for r in caplog.records)


def test_unproven_empty_listing_is_still_failed(monkeypatch):
    class Agent(FakeAgent):
        def __init__(self, source):
            super().__init__(source)
            self.extractor = FakeExtractor()
    FakeAgent.challenged = False
    FakeAgent.shells = []
    monkeypatch.setattr(scraper, "AgentLoop", Agent)
    assert scraper.scrape_source(SRC)["status"] == "failed"


def test_note_unreachable_registers_navigation_timeout():
    from extractors import http_fetch
    http_fetch.reset_blocks()
    assert http_fetch.note_unreachable("https://www.cosrh.org/Public/Events", TimeoutError("Page.goto: Timeout 30000ms exceeded."))
    assert http_fetch.last_fetch_problem["unreachable"] == 1
    assert not http_fetch.note_unreachable("https://x", ValueError("bad markup"))
    http_fetch.reset_blocks()


def test_streak_tolerated_when_source_succeeded_this_week(monkeypatch, caplog):
    """ARVO 2026-10-14: blocked x3 in one day after a success the day before — intermittent, stays green."""
    from datetime import datetime, timedelta, timezone
    FakeAgent.challenged, FakeAgent.shells = True, []
    monkeypatch.setattr(scraper, "AgentLoop", FakeAgent)
    monkeypatch.setattr(main, "get_recent_log_statuses", lambda sid, n: ["blocked", "blocked"][:n])
    monkeypatch.setattr(main, "get_last_success_at", lambda sid: datetime.now(timezone.utc) - timedelta(days=1))
    monkeypatch.setattr(main, "log_scrape_run", lambda s: None)
    monkeypatch.setattr(main, "update_source_last_full_walk", lambda sid: None)
    for fn in ("archive_expired_conferences", "archive_undated_past_conferences",
               "archive_stale_conferences", "close_passed_abstract_deadlines"):
        monkeypatch.setattr(main, fn, lambda *a, **k: 0)
    with caplog.at_level(logging.WARNING, logger="medconf-scraper"):
        rc = main.run_single_source(42)
    assert rc == 2
    assert any("intermittent, tolerated" in r.message for r in caplog.records)
    monkeypatch.setattr(main, "get_last_success_at", lambda sid: datetime.now(timezone.utc) - timedelta(days=9))
    assert main.run_single_source(42) == 1
