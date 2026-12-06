"""FV-C2 (N5 / N6 / N8b / N8c): the nightly description fill has memory, a per-source cap and a time limit, never starts a
browser, never fetches in safe-fetch mode / for community source 1000, and reuses one database client per process.
Fakes only: no network, no database, no NVIDIA, no browser."""
import time

import pytest

import description_pages
import description_rewrite as DR
import description_store
from description_pages import PageResult
from remediator.fixers import description as F
from test_remediator_description import FILL_ROW, REWRITTEN, _FillStore, _fill, _stored


@pytest.fixture(autouse=True)
def _state(monkeypatch):
    for k in ("DESCRIPTION_FILL_MAX", "REMEDIATOR_SAFE_FETCH"):
        monkeypatch.delenv(k, raising=False)
    getattr(F, "reset_fill_counts", lambda: None)()
    monkeypatch.setattr(F, "_CLIENT", None, raising=False)
    yield
    getattr(F, "reset_fill_counts", lambda: None)()


def _sp(**kw):
    sp = _stored()
    for k, v in kw.items():
        setattr(sp, k, v)
    return sp


# ---------------------------------------------------------------- N5: memory
def test_n5_a_remembered_row_is_skipped_without_a_page_read_or_ai(monkeypatch):
    sp = _sp()
    sp.desc_fingerprint, sp.desc_outcome, sp.desc_attempts = sp.fingerprint, "left:rejected_by_check", 3   # gave up after 3 tries
    out, seen, writes, pages, store, _ = _fill(monkeypatch, dict(FILL_ROW), REWRITTEN, store=_FillStore(sp))
    assert out == (None, None) and "row" not in seen and writes == [] and pages == [] and store.decided == []


@pytest.mark.parametrize("outcome", ["flagged:date_mismatch", "queued:new"])
def test_n5_a_flagged_or_queued_row_is_not_remembered(monkeypatch, outcome):
    sp = _sp()
    sp.desc_fingerprint, sp.desc_outcome = sp.fingerprint, outcome
    _, seen, writes, _, _, _ = _fill(monkeypatch, dict(FILL_ROW), REWRITTEN, store=_FillStore(sp))
    assert "row" in seen and len(writes) == 1


def test_n5_a_row_whose_page_was_refused_recently_is_not_read_again(monkeypatch):
    from datetime import datetime, timezone
    sp = description_store.StoredPage(conference_id=1, url="https://x.org/a", how="httpx", outcome="refused",
                                      fetched_at=datetime.now(timezone.utc).isoformat())
    out, seen, writes, pages, _, _ = _fill(monkeypatch, dict(FILL_ROW), REWRITTEN, store=_FillStore(sp))
    assert "row" not in seen and pages == [] and writes == []


# ---------------------------------------------------------------- N5: the decision is recorded like the batch does
def test_n5_a_non_transient_failure_is_recorded_at_the_current_fingerprint(monkeypatch):
    res = DR.RewriteResult("left", None, "kept:validation_failed", code="rejected_by_check")
    _, _, writes, _, store, _ = _fill(monkeypatch, dict(FILL_ROW), res)
    assert writes == []
    assert store.decided == [(1, {"fingerprint": _stored().fingerprint, "outcome": "left:rejected_by_check:forced", "attempts": 1})]


def test_n5_a_transient_failure_is_recorded_at_the_current_fingerprint_too(monkeypatch):
    # FV-D: never 'fingerprint None = retry every night forever'; the cooldown / 3-tries rule decides when it is tried again
    res = DR.RewriteResult("left", None, "left:timeout", code="timeout")
    _, _, _, _, store, _ = _fill(monkeypatch, dict(FILL_ROW), res)
    assert store.decided == [(1, {"fingerprint": _stored().fingerprint, "outcome": "left:timeout:forced", "attempts": 1})]


def test_n5_a_blank_verdict_with_a_failure_code_is_a_failed_attempt(monkeypatch):
    res = DR.RewriteResult("blank", None, "blank:hard_junk:no_source_text", code="no_source_text")
    _, _, writes, _, store, _ = _fill(monkeypatch, dict(FILL_ROW), res)
    assert writes == [] and store.decided == [
        (1, {"fingerprint": _stored().fingerprint, "outcome": "left:no_source_text:forced", "attempts": 1})]


def test_n5_a_blank_verdict_with_no_code_is_a_decision(monkeypatch):
    res = DR.RewriteResult("blank", None, "blank:junk")
    _, _, writes, _, store, _ = _fill(monkeypatch, dict(FILL_ROW), res)
    assert writes == [] and store.decided == [(1, {"fingerprint": _stored().fingerprint, "outcome": "blank"})]


# ---------------------------------------------------------------- N5: per-source nightly cap
def test_n5_default_cap_is_five_fills_per_source_per_night(monkeypatch):
    done = 0
    for i in range(1, 9):
        _, seen, _, _, _, _ = _fill(monkeypatch, {**FILL_ROW, "id": i}, REWRITTEN)
        done += "row" in seen and seen["row"]["id"] == i
    assert done == 5


def test_n5_cap_is_per_source_and_env_driven(monkeypatch):
    monkeypatch.setenv("DESCRIPTION_FILL_MAX", "2")
    ran = []
    for i, sid in ((1, 7), (2, 7), (3, 7), (4, 8), (5, 8), (6, 8)):
        _, seen, _, _, _, _ = _fill(monkeypatch, {**FILL_ROW, "id": i, "source_id": sid}, REWRITTEN)
        if seen.get("row", {}).get("id") == i:
            ran.append(i)
    assert ran == [1, 2, 4, 5]


def test_n5_cap_zero_disables_the_fill(monkeypatch):
    monkeypatch.setenv("DESCRIPTION_FILL_MAX", "0")
    _, seen, writes, _, _, _ = _fill(monkeypatch, dict(FILL_ROW), REWRITTEN)
    assert "row" not in seen and writes == []


def test_n5_remembered_rows_do_not_use_the_cap(monkeypatch):
    monkeypatch.setenv("DESCRIPTION_FILL_MAX", "1")
    sp = _sp()
    sp.desc_fingerprint, sp.desc_outcome = sp.fingerprint, "rewritten"
    for i in (1, 2, 3):
        _fill(monkeypatch, {**FILL_ROW, "id": i}, REWRITTEN, store=_FillStore(sp))
    _, seen, _, _, _, _ = _fill(monkeypatch, {**FILL_ROW, "id": 4}, REWRITTEN)
    assert seen.get("row", {}).get("id") == 4


# ---------------------------------------------------------------- N5: time limit
def test_n5_under_two_minutes_left_starts_nothing(monkeypatch):
    _, seen, writes, _, _, _ = _fill(monkeypatch, dict(FILL_ROW), REWRITTEN, budget=100.0)
    assert "row" not in seen and writes == []
    assert F.MIN_FILL_BUDGET_S == 120.0


def test_n5_the_ai_gets_the_remaining_budget_as_a_deadline(monkeypatch):
    calls = []
    _, seen, _, _, _, _ = _fill(monkeypatch, dict(FILL_ROW), REWRITTEN, budget=300.0, llm=lambda p: calls.append(p) or "ok")
    wrapped = seen["llm"]
    assert wrapped is not None and wrapped("p") == "ok"                    # still before the deadline


def test_n5_deadline_llm_answers_timeout_without_calling_the_ai_after_the_deadline():
    called = []
    wrapped = F._deadline_llm(lambda p: called.append(p), time.time() - 1)
    reply = wrapped("prompt")
    assert reply.text is None and reply.error == "timeout" and called == []
    sentinel = lambda p: 1  # noqa: E731
    assert F._deadline_llm(sentinel, None) is sentinel                      # no budget known: the AI is used as is


# ---------------------------------------------------------------- N5 / N6 / N8c: no browser, no fetch in safe mode
def _real_fill_without_stored_text(monkeypatch, row, *, fetch_html=lambda u, browser=None: None):
    """Run the REAL description_pages.get_event_page through the fill; default_browser must never be reached."""
    started = []
    fetched = []
    monkeypatch.setattr(description_pages, "default_browser", lambda: started.append(1) or (_ for _ in ()).throw(
        AssertionError("a headless browser was started")))
    monkeypatch.setattr(description_pages, "_world", description_pages.World(ok=True))
    import extractors.http_fetch as hf
    monkeypatch.setattr(hf, "fetch_html", lambda u, browser=None: fetched.append(u) or fetch_html(u, browser=browser))
    import robots_gate
    monkeypatch.setattr(robots_gate, "allowed", lambda u: True)
    monkeypatch.setattr(robots_gate, "pace", lambda u: None)
    monkeypatch.setattr(F, "_own_society", lambda r: "SOC")
    monkeypatch.setattr(F, "_source_budget_left", lambda: None)
    monkeypatch.setattr(F, "_tier_prices", lambda c, i: None)
    monkeypatch.setattr(DR, "process_row", lambda r, **k: DR.RewriteResult("left", None, "left:fetch_failed",
                                                                          k.get("page"), code="fetch_failed"))
    store = _FillStore(None)
    out = F.fix_description(row, "", lambda p: None, client=object(), store=store, writer=lambda *a, **k: True, llm=lambda p: None)
    return out, started, fetched, store


def test_n5_the_fill_never_starts_a_headless_browser_when_httpx_fails(monkeypatch):
    row = {**FILL_ROW, "source_id": 9999}
    out, started, fetched, store = _real_fill_without_stored_text(monkeypatch, row)
    assert out == (None, None) and started == []                           # N5 / N8c: default_browser never reached
    assert fetched == [row["source_url"]]                                  # the httpx read did happen
    assert store.saved and store.saved[0][1] == "fetch_failed"             # and the honest failure was stored


def test_n6_safe_fetch_mode_fetches_nothing_and_starts_no_browser(monkeypatch):
    monkeypatch.setenv("REMEDIATOR_SAFE_FETCH", "1")
    row = {**FILL_ROW, "source_id": 9999}
    out, started, fetched, store = _real_fill_without_stored_text(monkeypatch, row)
    assert out == (None, None) and started == [] and fetched == [] and store.saved == []


def test_n6_community_source_1000_fetches_nothing_and_starts_no_browser(monkeypatch):
    row = {**FILL_ROW, "source_id": 1000}
    out, started, fetched, store = _real_fill_without_stored_text(monkeypatch, row)
    assert out == (None, None) and started == [] and fetched == [] and store.saved == []


def test_n6_safe_mode_still_fills_from_a_stored_page_text(monkeypatch):
    monkeypatch.setenv("REMEDIATOR_SAFE_FETCH", "1")
    _, seen, writes, pages, _, _ = _fill(monkeypatch, {**FILL_ROW, "source_id": 1000}, REWRITTEN)
    assert pages == [] and len(writes) == 1 and seen["page"].how == "stored:scrape"


def test_n6_the_fill_hands_the_page_reader_a_renderer_that_returns_nothing(monkeypatch):
    _, _, _, pages, store, _ = _fill(monkeypatch, dict(FILL_ROW), REWRITTEN, store=_FillStore(None))
    assert len(pages) == 1                                                   # (the helper's getter ignores `browser`)
    seen_browser = []

    def getter(r, *, source=None, browser=None):
        seen_browser.append(browser)
        return PageResult("fetch_failed", None, r.get("source_url"), "httpx", "x")
    monkeypatch.setattr(DR, "process_row", lambda r, **k: DR.RewriteResult("left", None, "x", code="fetch_failed"))
    F.fix_description(dict(FILL_ROW), "", lambda p: None, client=object(), store=_FillStore(None), page_getter=getter,
                      writer=lambda *a, **k: True, llm=lambda p: None)
    assert len(seen_browser) == 1 and callable(seen_browser[0]) and seen_browser[0]("https://x.org/a") is None


# ---------------------------------------------------------------- N8b: one database client per process
def test_n8b_the_database_client_is_created_once(monkeypatch):
    import supabase
    made = []
    monkeypatch.setenv("SUPABASE_URL", "https://example.invalid")
    monkeypatch.setenv("SUPABASE_KEY", "k")
    monkeypatch.setattr(supabase, "create_client", lambda *a, **k: made.append(1) or object())
    a, b, c = F._fill_client(), F._fill_client(), F._fill_client()
    assert a is b is c and len(made) == 1


def test_n8b_a_failed_client_is_not_cached(monkeypatch):
    import supabase
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    assert F._fill_client() is None
    monkeypatch.setenv("SUPABASE_URL", "https://example.invalid")
    monkeypatch.setenv("SUPABASE_KEY", "k")
    monkeypatch.setattr(supabase, "create_client", lambda *a, **k: "client")
    assert F._fill_client() == "client"


# ---------------------------------------------------------------- FV-D: the fill follows the shared retry rule (real store, fake client)
def test_fvd_a_failed_fill_is_retried_next_night_up_to_three_tries_then_waits_for_the_page(monkeypatch):
    from datetime import datetime, timedelta, timezone
    from test_description_store import FakeClient
    c = FakeClient()
    page = PageResult("ok", "The Spring Urology Meeting covers stone management and robotic surgery. " * 4, "https://x.org/a", "httpx")
    description_store.save_page(c, 1, page)
    ran = []

    def night():
        F.reset_fill_counts()
        seen = {}
        monkeypatch.setattr(DR, "process_row", lambda r, **k: seen.update(k) or ran.append(1)
                            or DR.RewriteResult("left", None, "left:timeout", code="timeout"))
        monkeypatch.setattr(F, "_own_society", lambda r: "SOC")
        monkeypatch.setattr(F, "_source_budget_left", lambda: None)
        monkeypatch.setattr(F, "_tier_prices", lambda cl, i: [10.0])
        F.fix_description(dict(FILL_ROW), "", lambda p: None, client=c, store=description_store, llm=lambda p: None,
                          writer=lambda *a, **k: True, page_getter=lambda *a, **k: page)

    def age(hours):
        c.rows[1]["desc_decided_at"] = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()

    night()                                                          # try 1
    assert len(ran) == 1 and c.rows[1]["desc_attempts"] == 1 and c.rows[1]["desc_outcome"] == "left:timeout:forced"
    night()                                                          # the same night: not again
    assert len(ran) == 1
    age(21); night()                                                 # next night: try 2
    age(21); night()                                                 # try 3
    assert len(ran) == 3 and c.rows[1]["desc_attempts"] == 3
    age(300); night()                                                # gave up (inside the 14-day interval)
    assert len(ran) == 3
    age(15 * 24); night()                                            # FV-E2: 'gave up' is not 'never again': 15 days later, tried again
    assert len(ran) == 4 and c.rows[1]["desc_attempts"] == 1         # ... with its attempts reset
    ran.pop()
    c.rows[1]["fingerprint"] = "the-page-changed"                    # the page text changed: due again, count restarts
    night()
    assert len(ran) == 4 and c.rows[1]["desc_attempts"] == 1 and c.rows[1]["desc_fingerprint"] == "the-page-changed"
