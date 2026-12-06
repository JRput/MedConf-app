"""description_batch.run_batch: decision policy (C4-identical), rate limiter, budget carry-over, host grouping + serial browser
fallback, dry run, transient codes, memo, queue order. Fake client / llm / page getter / store: no network, no database."""
import threading
import time
from datetime import date, datetime, timedelta, timezone

import pytest

import description_batch as B
import description_rewrite as DR
import description_store as ST
from description_pages import PageResult

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
TODAY = date(2026, 12, 6)
GOOD = ("The Spring Urology Meeting brings together surgeons and trainees to discuss advances in stone management, "
        "reconstructive surgery and robotic techniques. It is aimed at urology consultants, registrars and specialist nurses.")
NEW = ("The Spring Urology Meeting brings together surgeons and trainees to discuss stone management and robotic surgery. "
       "It is aimed at urology consultants, registrars and specialist nurses.")
PAGE_TEXT = ("The Spring Urology Meeting covers stone management, reconstructive surgery and robotic techniques for "
             "surgeons and trainees. " * 4)


def fp(t):
    return ST.fingerprint(t)


class FakeStore:
    """description_store stand-in recording every write."""
    TABLE = "event_page_text"

    def __init__(self, rows=None):
        self.rows = dict(rows or {})
        self.saved, self.decided, self.flagged, self.attempts = [], [], [], []

    def load(self, client, ids):
        return {i: self.rows[i] for i in ids if i in self.rows}

    def load_strict(self, client, ids):
        return self.load(client, ids)

    as_page_result = staticmethod(ST.as_page_result)
    fingerprint = staticmethod(ST.fingerprint)

    def save_page(self, client, cid, page, previous=None):
        self.saved.append((cid, page.outcome))
        prev = previous or ST.StoredPage(conference_id=cid)
        if page.outcome == "ok":
            sp = ST.StoredPage(**{**prev.__dict__, "url": page.url, "how": page.how, "outcome": "ok", "main_text": page.text,
                                  "fingerprint": ST.fingerprint(page.text)})
        else:
            sp = ST.StoredPage(**{**prev.__dict__, "outcome": page.outcome, "detail": page.detail})
        self.rows[cid] = sp
        return ST.SaveResult(sp, changed=False, first=prev.fingerprint is None)

    record_failure = staticmethod(ST.record_failure)

    def mark_decided(self, client, cid, *, fingerprint, outcome, attempts=None):
        self.decided.append((cid, fingerprint, outcome))
        self.attempts.append((cid, attempts))
        return True


class Pages:
    """page_getter(row, source=, browser=) -> PageResult from a dict id -> PageResult | callable."""

    def __init__(self, table=None, default=None):
        self.table, self.default = table or {}, default
        self.calls = []
        self.http_first = {}
        self.lock = threading.Lock()

    def __call__(self, row, *, source=None, browser=None, http_first=True):
        with self.lock:
            self.calls.append((row["id"], threading.current_thread().name, browser))
            self.http_first[row["id"]] = http_first
        v = self.table.get(row["id"], self.default)
        v = v(row, browser) if callable(v) else v
        return v or PageResult("fetch_failed", None, row.get("source_url"), "httpx", "no page")


def ok_page(text=PAGE_TEXT, url="https://a.example/x"):
    return PageResult("ok", text, url, "httpx")


def mk(i, **kw):
    r = {"id": i, "source_id": 1, "conference_name": "Spring Urology Meeting", "description": GOOD, "start_date": "2027-05-01",
         "source_url": f"https://h{i}.example/e{i}", "created_at": "2026-01-01T00:00:00+00:00"}
    r.update(kw)
    return r


class Writer:
    def __init__(self, ok=True):
        self.calls, self.ok = [], ok

    def __call__(self, client, cid, **kw):
        self.calls.append((cid, kw))
        return self.ok


def llm_ok(prompt):
    return DR.LLMReply("x", "m", 10, 5)


def proc_fn(action="rewritten", calls=1, code=None, text=NEW, seen=None, reason="rewritten_from:missing", sleep=0.0):
    def proc(row, *, page=None, llm=None, prices=None, force=False, source=None, **kw):
        if seen is not None:
            seen.append((row["id"], force, getattr(page, "how", None)))
        for _ in range(calls if llm is not None else 0):
            llm("prompt")
        if sleep:
            time.sleep(sleep)
        return DR.RewriteResult(action, text if action == "rewritten" else None, reason, page, model="m", calls=calls,
                                prompt_tokens=10 * calls, completion_tokens=5 * calls, tokens=15 * calls, code=code)
    return proc


def run(rows, *, store=None, pages=None, apply=True, writer=None, process=None, **kw):
    store = store or FakeStore()
    pages = pages or Pages(default=ok_page())
    writer = writer or Writer()
    kw.setdefault("llm", llm_ok)
    kw.setdefault("rpm", 100000)
    rep = B.run_batch(object(), rows, sources={1: {"id": 1, "society": "X"}}, apply=apply, run_id="r1", page_getter=pages,
                      process=process, writer=writer, store=store, today=TODAY, now=NOW, **kw)
    return rep, store, pages, writer


def stored(i, text=PAGE_TEXT, **kw):
    sp = ST.StoredPage(conference_id=i, url=f"https://h{i}.example/e{i}", how="scrape", outcome="ok", main_text=text,
                       fingerprint=fp(text))
    for k, v in kw.items():
        setattr(sp, k, v)
    return sp


# ---------------------------------------------------------------- policy steps 1-6

def test_step1_stored_text_is_used_and_nothing_is_fetched():
    seen = []
    rep, st, pages, w = run([mk(1, description=None)], store=FakeStore({1: stored(1)}), process=proc_fn(seen=seen))
    assert pages.calls == [] and seen == [(1, False, "stored:scrape")]
    assert rep.rows[0].stored_text and st.saved == []


def test_step1_fresh_read_is_saved_and_a_stored_failed_read_with_older_text_still_counts():
    rep, st, pages, w = run([mk(1, description=None)], process=proc_fn())
    assert [c[0] for c in pages.calls] == [1] and st.saved == [(1, "ok")]
    failed_but_text = stored(2, outcome="fetch_failed")            # last read failed, older good main_text stays
    seen = []
    run([mk(2, description=None)], store=FakeStore({2: failed_but_text}), process=proc_fn(seen=seen))
    assert seen == [(2, False, "stored:scrape")]


def test_step2_same_fingerprint_is_remembered_with_zero_ai():
    sp = stored(1, desc_fingerprint=fp(PAGE_TEXT), desc_outcome="unchanged_ok")
    seen = []
    rep, st, pages, w = run([mk(1, description=None)], store=FakeStore({1: sp}), process=proc_fn(seen=seen))
    assert seen == [] and rep.rows[0].action == "remembered" and rep.totals["remembered"] == 1 and rep.rows[0].calls == 0
    assert w.calls == [] and st.decided == []


def test_step3_changed_fingerprint_forces_a_rewrite():
    sp = stored(1, desc_fingerprint="old-fingerprint", desc_outcome="rewritten")
    seen = []
    rep, *_ = run([mk(1)], store=FakeStore({1: sp}), process=proc_fn(seen=seen))
    assert seen == [(1, True, "stored:scrape")] and rep.rows[0].decision == "page_changed"


@pytest.mark.parametrize("outcome", ["flagged:date_mismatch", "queued:new_event"])
def test_step4_flagged_and_queued_force(outcome):
    sp = stored(1, desc_fingerprint=None, desc_outcome=outcome)
    seen = []
    rep, *_ = run([mk(1)], store=FakeStore({1: sp}), process=proc_fn(seen=seen))
    assert seen == [(1, True, "stored:scrape")] and rep.rows[0].decision == "flagged"
    # even when a stale desc_fingerprint equal to the page is still there
    sp2 = stored(2, desc_fingerprint=fp(PAGE_TEXT), desc_outcome=outcome)
    seen2 = []
    run([mk(2)], store=FakeStore({2: sp2}), process=proc_fn(seen=seen2))
    assert seen2 == [(2, True, "stored:scrape")]


def test_step4_undecided_ok_text_costs_zero_ai_with_the_real_process_row():
    def llm_never(prompt):
        raise AssertionError("an OK text must not call the AI")
    rep, st, pages, w = run([mk(1)], store=FakeStore({1: stored(1)}), process=DR.process_row, llm=llm_never)
    r = rep.rows[0]
    assert r.action == "unchanged_ok" and r.calls == 0 and r.decision == "check"
    assert st.decided == [(1, fp(PAGE_TEXT), "unchanged_ok")] and w.calls == []


def test_step4_left_transient_row_goes_the_normal_branch():
    sp = stored(1, desc_fingerprint=None, desc_outcome="left:timeout")
    seen = []
    run([mk(1, description=None)], store=FakeStore({1: sp}), process=proc_fn(seen=seen))
    assert seen == [(1, False, "stored:scrape")]


def test_step5_rewritten_and_blank_are_written_with_backup_then_marked_decided():
    rows = [mk(1, description=None), mk(2, description="junk junk junk", conference_name="Other Event")]
    store = FakeStore({1: stored(1), 2: stored(2, text=PAGE_TEXT + "2")})

    def proc(row, **kw):
        if row["id"] == 1:
            return proc_fn()(row, **kw)
        return DR.RewriteResult("blank", None, "blank:hard_junk:no_usable_text", kw.get("page"), code="no_usable_text")
    rep, st, pages, w = run(rows, store=store, process=proc)
    by = {c[0]: c[1] for c in w.calls}
    assert by[1]["new_text"] == NEW and by[1]["new_quality"] == "rewritten" and by[1]["run_id"] == "r1" and by[1]["old_text"] is None
    assert by[2]["new_text"] is None and by[2]["new_quality"] == "blanked"
    got = {d[0]: d for d in st.decided}
    assert got[1] == (1, fp(PAGE_TEXT), "rewritten") and got[2][2] == "left:no_usable_text"   # a blank by a failure code is a failed attempt
    assert dict(st.attempts) == {1: None, 2: 1}
    assert {r.id: r.applied for r in rep.rows} == {1: "written", 2: "nulled"}


@pytest.mark.parametrize("code", ["timeout", "empty_answer", "rate_limited", "llm_error", "fetch_failed"])
def test_step5_transient_codes_are_recorded_as_a_failed_attempt_at_the_fingerprint(code):
    # FV-D (owner 2026-12-06): every failure is recorded with its code at the CURRENT fingerprint and counted; the retry
    # rule (cooldown / 3 tries / page change) then decides when it is tried again - never 'every night forever'
    rep, st, pages, w = run([mk(1, description=None)], store=FakeStore({1: stored(1)}),
                            process=proc_fn(action="left", code=code, reason=f"left:{code}"))
    assert st.decided == [(1, fp(PAGE_TEXT), f"left:{code}")] and st.attempts == [(1, 1)]
    assert rep.rows[0].code == code and w.calls == []


def test_step5_non_transient_failure_is_recorded_at_the_fingerprint():
    rep, st, *_ = run([mk(1, description=None)], store=FakeStore({1: stored(1)}),
                      process=proc_fn(action="left", code="rejected_by_check", reason="kept:validation_failed"))
    assert st.decided == [(1, fp(PAGE_TEXT), "left:rejected_by_check")] and st.attempts == [(1, 1)]


def test_step5_cas_miss_is_reported_and_not_marked_decided():
    rep, st, pages, w = run([mk(1, description=None)], store=FakeStore({1: stored(1)}), writer=Writer(ok=False),
                            process=proc_fn())
    assert rep.rows[0].applied == "skipped_changed" and st.decided == []


def test_step6_in_run_memo_reuses_the_first_text_without_a_second_ai_call():
    rows = [mk(1, description=None), mk(2, description=None), mk(3, description=None)]
    store = FakeStore({i: stored(i) for i in (1, 2, 3)})
    seen = []
    rep, st, pages, w = run(rows, store=store, process=proc_fn(seen=seen))
    assert len(seen) == 1 and rep.totals["calls"] == 1
    assert sorted(r.id for r in rep.rows) == [1, 2, 3] and all(r.action == "rewritten" for r in rep.rows)
    assert sorted(r.decision for r in rep.rows).count("memo") == 2
    assert {c[0] for c in w.calls} == {1, 2, 3} and all(c[1]["new_text"] == NEW for c in w.calls)
    # a different title is NOT the same pair
    rows2 = [mk(1, description=None), mk(2, description=None, conference_name="Autumn Urology Meeting")]
    seen2 = []
    run(rows2, store=FakeStore({i: stored(i) for i in (1, 2)}), process=proc_fn(seen=seen2))
    assert len(seen2) == 2


# ---------------------------------------------------------------- dry run

def test_dry_run_writes_nothing_not_even_the_page_store():
    rows = [mk(1, description=None), mk(2, description=None)]
    store = FakeStore({2: stored(2)})
    rep, st, pages, w = run(rows, store=store, apply=False, process=proc_fn())
    assert w.calls == [] and st.saved == [] and st.decided == [] and st.flagged == []
    assert {r.applied for r in rep.rows} == {"dry_run"} and rep.totals["actions"] == {"rewritten": 2}


# ---------------------------------------------------------------- limiter

def test_rate_limiter_never_exceeds_rpm_in_a_window_across_threads():
    lim = B.RateLimiter(rpm=5, window_s=0.5)
    stamps, lock = [], threading.Lock()

    def worker():
        for _ in range(5):
            lim.acquire()
            with lock:
                stamps.append(time.monotonic())

    ts = [threading.Thread(target=worker) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    stamps.sort()
    assert len(stamps) == 20
    for i, t in enumerate(stamps):
        assert sum(1 for s in stamps if t <= s < t + 0.5) <= 5, "more than rpm calls inside one window"


def test_run_batch_routes_every_ai_call_through_the_shared_limiter():
    acquired = []

    class Lim(B.RateLimiter):
        def acquire(self):
            acquired.append(1)
            return 0.0
    rows = [mk(i, description=None, conference_name=f"Event {i}") for i in range(1, 7)]
    store = FakeStore({i: stored(i, text=PAGE_TEXT + str(i)) for i in range(1, 7)})
    rep, *_ = run(rows, store=store, process=proc_fn(calls=2), limiter=Lim(5))
    assert len(acquired) == 12 and rep.totals["calls"] == 12


def test_workers_are_clamped_to_5_8():
    assert B.clamp_workers(1) == 5 and B.clamp_workers(99) == 8 and B.clamp_workers(None) == 6


# ---------------------------------------------------------------- budget

def test_call_budget_stops_and_carries_the_rest_untouched():
    rows = [mk(i, description=None, conference_name=f"Event {i}", start_date=f"2027-0{i}-01") for i in range(1, 7)]
    store = FakeStore({i: stored(i, text=PAGE_TEXT + str(i)) for i in range(1, 7)})
    rep, st, pages, w = run(rows, store=store, max_calls=2, process=proc_fn(calls=1))
    done = [r for r in rep.rows if r.action != "carried"]
    carried = [r for r in rep.rows if r.action == "carried"]
    assert len(done) == 2 and len(carried) == 4 and rep.totals["carried_over"] == 4 and rep.totals["budget_stop"] == "calls"
    assert rep.totals["calls"] == 2
    assert {c[0] for c in w.calls} == {r.id for r in done}                    # carried rows: no write
    assert {d[0] for d in st.decided} == {r.id for r in done}
    assert [r.id for r in done] == [1, 2] and all(r.applied == "carried" for r in carried)   # soonest events first


def test_call_budget_does_not_block_rows_that_need_no_ai():
    rows = [mk(1, description=None, conference_name="Event 1"), mk(2)]          # row 2: OK text, zero AI
    store = FakeStore({1: stored(1, text=PAGE_TEXT + "1"), 2: stored(2)})
    rep, *_ = run(rows, store=store, max_calls=0, process=DR.process_row)
    acts = {r.id: r.action for r in rep.rows}
    assert acts == {1: "carried", 2: "unchanged_ok"}


def test_minute_budget_zero_carries_everything():
    rows = [mk(1, description=None), mk(2, description=None)]
    rep, st, pages, w = run(rows, max_minutes=0.0, process=proc_fn())
    assert rep.totals["carried_over"] == 2 and pages.calls == [] and w.calls == [] and st.saved == []


def test_budget_env_defaults(monkeypatch):
    monkeypatch.setenv("DESCRIPTION_MAX_CALLS", "7")
    monkeypatch.setenv("DESCRIPTION_MAX_MINUTES", "2.5")
    monkeypatch.setenv("DESCRIPTION_RPM", "11")
    assert B.resolve_max_calls() == 7 and B.resolve_max_minutes() == 2.5 and B.resolve_rpm() == 11
    assert B.resolve_max_calls(3) == 3 and B.resolve_rpm(4) == 4


# ---------------------------------------------------------------- pages: hosts + browser

def test_pages_are_read_one_thread_per_host_without_a_browser_then_failures_use_the_browser_in_one_lane():
    rows = []
    for i in range(1, 13):
        rows.append(mk(i, description=None, conference_name=f"Event {i}", source_url=f"https://host{i % 3}.example/e{i}"))
    sentinel = object()

    def table(row, browser):
        if row["id"] == 5 and browser is not sentinel:
            return PageResult("fetch_failed", None, row["source_url"], "httpx", "blocked")
        if row["id"] == 7 and browser is not sentinel:
            return PageResult("no_usable_text", None, row["source_url"], "httpx", "empty")
        if row["id"] == 7:
            return PageResult("no_usable_text", None, row["source_url"], "browser", "still empty")
        return ok_page(PAGE_TEXT + str(row["id"]), row["source_url"])
    pages = Pages(default=table)
    rep, st, _, w = run(rows, pages=pages, process=proc_fn(), browser=sentinel)
    first = [c for c in pages.calls if c[2] is not sentinel]
    assert all(callable(c[2]) and c[2]("u") is None for c in first)              # phase 1: renderer that never launches a browser
    by_host = {}
    for cid, thread, _ in first:
        by_host.setdefault(f"host{cid % 3}", set()).add(thread)
    assert len(first) == 12 and all(len(t) == 1 for t in by_host.values())       # one thread per host
    retry = [c for c in pages.calls if c[2] is sentinel]
    assert sorted(c[0] for c in retry) == [5, 7]
    assert len({c[1] for c in retry}) == 1                                        # one shared browser object = one lane (serial)
    outcomes = {r.id: r.page_outcome for r in rep.rows}
    assert outcomes[5] == "ok" and outcomes[7] == "no_usable_text"
    assert {s[0] for s in st.saved} == set(range(1, 13)) and rep.totals["pages_read"] == 12


def test_a_fresh_stored_refusal_is_not_read_again_but_an_old_one_is():
    fresh = ST.StoredPage(conference_id=1, outcome="refused", detail="weak:shared_page", url="https://h1.example/e1",
                          fetched_at=(NOW - timedelta(days=2)).isoformat())
    old = ST.StoredPage(conference_id=2, outcome="refused", detail="weak:shared_page", url="https://h2.example/e2",
                        fetched_at=(NOW - timedelta(days=30)).isoformat())
    rep, st, pages, w = run([mk(1), mk(2)], store=FakeStore({1: fresh, 2: old}), process=proc_fn(), apply=False)
    assert [c[0] for c in pages.calls] == [2]
    r1 = next(r for r in rep.rows if r.id == 1)
    assert r1.page_outcome == "refused" and r1.stored_text


def test_fvg_reread_failed_reads_every_failed_stored_read_again_and_reuses_ok_text():
    """FV-G: a recent stored refusal / no_usable_text / fetch_failed is read again when reread_failed is set (the own-URL identity fix
    must reach RCR 1674, ESGE 4004 ...); stored ok text is still reused, never fetched."""
    fresh = lambda i, outcome: ST.StoredPage(conference_id=i, outcome=outcome, detail="own_url:other", url=f"https://h{i}.example/e{i}",
                                             fetched_at=(NOW - timedelta(days=2)).isoformat())
    store = FakeStore({1: fresh(1, "refused"), 2: fresh(2, "no_usable_text"), 3: fresh(3, "fetch_failed"), 4: stored(4)})
    rep, st, pages, w = run([mk(1), mk(2), mk(3), mk(4)], store=store, process=proc_fn(), apply=False, reread_failed=True)
    assert sorted(c[0] for c in pages.calls) == [1, 2, 3]                  # the three failed reads were read again, the ok one was not
    assert next(r for r in rep.rows if r.id == 4).stored_text
    assert next(r for r in rep.rows if r.id == 1).page_outcome == "ok" and not next(r for r in rep.rows if r.id == 1).stored_text
    # the default is unchanged: the same fresh refusals are kept (this test fails on the old code, which had no such option)
    store2 = FakeStore({1: fresh(1, "refused"), 2: fresh(2, "no_usable_text")})
    rep2, st2, pages2, w2 = run([mk(1), mk(2)], store=store2, process=proc_fn(), apply=False)
    assert pages2.calls == []


def test_fvg_reread_failed_stores_the_new_read_and_never_fetches_a_community_row():
    fresh = ST.StoredPage(conference_id=1, outcome="refused", detail="own_url:other", url="https://h1.example/e1",
                          fetched_at=(NOW - timedelta(days=2)).isoformat())
    com = ST.StoredPage(conference_id=2, outcome="refused", detail="x", url="https://h2.example/e2", source_text="From the community.",
                        fetched_at=(NOW - timedelta(days=2)).isoformat())
    store = FakeStore({1: fresh, 2: com})
    rep, st, pages, w = run([mk(1), mk(2, source_id=B.COMMUNITY_SOURCE_ID)], store=store, process=proc_fn(), apply=True,
                            reread_failed=True, read_only=True)
    assert [c[0] for c in pages.calls] == [1] and st.saved == [(1, "ok")]


def test_rows_coded_blanked_wrong_info_are_never_processed():
    rep, *_ = run([mk(1, description=None, description_quality="blanked_wrong_info"), mk(2, description=None)],
                  process=proc_fn())
    assert [r.id for r in rep.rows] == [2]


# ---------------------------------------------------------------- queue

def test_queue_order_new_flagged_or_undecided_first_then_upcoming_then_rest():
    new_undecided = mk(1, created_at=(NOW - timedelta(days=1)).isoformat(), start_date="2028-01-01")
    new_flagged = mk(2, created_at=(NOW - timedelta(days=2)).isoformat(), start_date="2027-01-01")
    new_but_decided = mk(3, created_at=(NOW - timedelta(days=1)).isoformat(), start_date="2027-02-01")
    soon = mk(4, start_date="2026-12-20")
    later = mk(5, start_date="2027-09-01")
    past_recent, past_old = mk(6, start_date="2026-11-01"), mk(7, start_date="2025-01-01")
    undated = mk(8, start_date=None)
    stored_ = {2: ST.StoredPage(2, desc_outcome="flagged:date_mismatch"),
               3: ST.StoredPage(3, desc_fingerprint="x", desc_outcome="unchanged_ok")}
    rows = [undated, past_old, later, new_but_decided, soon, new_undecided, past_recent, new_flagged]
    got = [r["id"] for r in B.queue_order(rows, stored_, today=TODAY, now=NOW)]
    assert got == [2, 1, 4, 3, 5, 6, 7, 8]


def test_report_totals_carry_calls_tokens_codes_and_timings():
    rows = [mk(1, description=None, conference_name="A Event"), mk(2, description=None, conference_name="B Event")]
    store = FakeStore({1: stored(1, text=PAGE_TEXT + "1"), 2: stored(2, text=PAGE_TEXT + "2")})

    def proc(row, **kw):
        if row["id"] == 1:
            return proc_fn()(row, **kw)
        return proc_fn(action="left", code="timeout", reason="left:timeout")(row, **kw)
    rep, *_ = run(rows, store=store, process=proc)
    t = rep.totals
    assert t["calls"] == 2 and t["tokens"] == 30 and t["prompt_tokens"] == 20 and t["codes"] == {"timeout": 1}
    assert t["actions"] == {"rewritten": 1, "left": 1} and {"wall_seconds", "phase1_seconds", "phase2_seconds", "ai_seconds",
                                                           "page_seconds", "stored_text_rows"} <= set(t)
    assert rep.rows[0].ai_seconds >= 0 and rep.as_dict()["rows"][0]["tokens"] == 15


def test_a_crashing_row_is_reported_and_does_not_stop_the_batch():
    def proc(row, **kw):
        if row["id"] == 1:
            raise RuntimeError("boom")
        return proc_fn()(row, **kw)
    rows = [mk(1, description=None, conference_name="A Event"), mk(2, description=None, conference_name="B Event")]
    store = FakeStore({1: stored(1, text=PAGE_TEXT + "1"), 2: stored(2, text=PAGE_TEXT + "2")})
    rep, *_ = run(rows, store=store, process=proc)
    assert {r.id: r.action for r in rep.rows} == {1: "left", 2: "rewritten"}


def test_row_prices_reach_process_row():
    got = {}

    def proc(row, **kw):
        got[row["id"]] = kw.get("prices")
        return proc_fn()(row, **kw)
    run([mk(1, description=None)], store=FakeStore({1: stored(1)}), process=proc, prices_by_conf={1: [120.0]})
    assert got == {1: [120.0]}


# ---------------------------------------------------------------- FV-B M4: slots per HTTP attempt through make_llm
def test_m4_production_llm_takes_limiter_slots_per_http_attempt_not_per_row_call(monkeypatch):
    acquired, penalised, built = [], [], {}

    class Lim(B.RateLimiter):
        def acquire(self):
            acquired.append(threading.current_thread().name)
            return 0.0

        def penalise(self, seconds):
            penalised.append(seconds)

    def fake_make_llm(**kw):
        built.update(kw)

        def llm(prompt):                      # one row call = 3 HTTP attempts, two of them 429
            kw["before_request"]()
            kw["on_rate_limited"]()
            kw["before_request"]()
            kw["on_rate_limited"]()
            kw["before_request"]()
            return DR.LLMReply("x", "m", 10, 5)
        return llm

    monkeypatch.setattr(DR, "make_llm", fake_make_llm)
    rows = [mk(i, description=None, conference_name=f"Event {i}") for i in range(1, 5)]
    store = FakeStore({i: stored(i, text=PAGE_TEXT + str(i)) for i in range(1, 5)})
    rep, *_ = run(rows, store=store, process=proc_fn(calls=1), limiter=Lim(5), llm=None)
    assert callable(built.get("before_request")) and callable(built.get("on_rate_limited"))
    assert len(acquired) == 12                       # 4 rows x 3 HTTP attempts, not 4 row calls
    assert rep.totals["calls"] == 4
    assert penalised == [10.0] * 4                   # first 429 of each row call only (2 per call were 429)


def test_m4_injected_llm_keeps_a_slot_per_call():
    acquired = []

    class Lim(B.RateLimiter):
        def acquire(self):
            acquired.append(1)
            return 0.0
    rows = [mk(i, description=None, conference_name=f"Event {i}") for i in range(1, 4)]
    store = FakeStore({i: stored(i, text=PAGE_TEXT + str(i)) for i in range(1, 4)})
    run(rows, store=store, process=proc_fn(calls=2), limiter=Lim(5))
    assert len(acquired) == 6


def test_m4_budget_counts_http_attempts(monkeypatch):
    def fake_make_llm(**kw):
        def llm(prompt):
            kw["before_request"](); kw["before_request"]()
            return DR.LLMReply("x", "m", 10, 5)
        return llm
    monkeypatch.setattr(DR, "make_llm", fake_make_llm)
    rows = [mk(i, description=None, conference_name=f"Event {i}", start_date=f"2027-0{i}-01") for i in range(1, 7)]
    store = FakeStore({i: stored(i, text=PAGE_TEXT + str(i)) for i in range(1, 7)})
    rep, *_ = run(rows, store=store, process=proc_fn(calls=1), llm=None, max_calls=4)
    assert rep.totals["budget_stop"] == "calls" and rep.totals["carried_over"] >= 3


# ---------------------------------------------------------------- FV-B M6 (batch half): like with like
def test_m6_batch_prefers_the_stored_scrape_text_and_does_not_reread():
    seen = []
    pages = Pages(default=PageResult("ok", "a completely different httpx text about the event " * 5, "u", "httpx"))
    sp = stored(1, desc_fingerprint=fp(PAGE_TEXT), desc_outcome="rewritten")
    rep, st, pages, w = run([mk(1)], store=FakeStore({1: sp}), pages=pages, process=proc_fn(seen=seen))
    assert pages.calls == [] and seen == [] and rep.rows[0].action == "remembered"


# ---------------------------------------------------------------- FV-B H2 (batch): the protected code is never processed
def test_h2_batch_never_processes_blanked_wrong_info():
    seen = []
    rep, st, pages, w = run([mk(1, description=None, description_quality="blanked_wrong_info"), mk(2, description=None)],
                            store=FakeStore({1: stored(1), 2: stored(2, text=PAGE_TEXT + "2")}), process=proc_fn(seen=seen))
    assert [x[0] for x in seen] == [2] and [c[0] for c in w.calls] == [2]


# ---------------------------------------------------------------- FV-D: the owner's retry rule, through the REAL store
def _night(client, hours, text=PAGE_TEXT, **kw):
    """One batch run at NOW + hours over the real description_store (a fake supabase client), a process that always times out."""
    seen = []
    rep = B.run_batch(client, [mk(1, description=None)], sources={1: {"id": 1, "society": "X"}}, apply=True, run_id="r",
                      llm=llm_ok, rpm=100000, page_getter=lambda *a, **k: ok_page(text), process=proc_fn(
                          action="left", code="timeout", reason="left:timeout", seen=seen, **kw),
                      writer=Writer(), store=ST, today=TODAY, now=NOW + timedelta(hours=hours))
    return rep, seen


def test_fvd_a_failure_is_retried_next_night_not_the_same_night_and_not_after_three_tries():
    from test_description_store import FakeClient
    c = FakeClient()
    rep, seen = _night(c, 0)                                             # night 1: the first try fails
    row = c.rows[1]
    assert len(seen) == 1 and (row["desc_outcome"], row["desc_attempts"], row["desc_fingerprint"]) == (
        "left:timeout", 1, fp(PAGE_TEXT))
    row["desc_decided_at"] = NOW.isoformat()                             # (the fake store stamps the real clock)
    rep, seen = _night(c, 1)                                             # the same night: waiting, zero AI
    assert seen == [] and rep.rows[0].decision == "waiting" and rep.totals["waiting_for_cooldown"] == 1
    assert rep.rows[0].applied == "remembered" and c.rows[1]["desc_attempts"] == 1
    rep, seen = _night(c, 21)                                            # next night: the 2nd try
    assert len(seen) == 1 and rep.rows[0].decision == "retry" and c.rows[1]["desc_attempts"] == 2
    c.rows[1]["desc_decided_at"] = (NOW + timedelta(hours=21)).isoformat()
    rep, seen = _night(c, 42)                                            # the 3rd try
    assert len(seen) == 1 and c.rows[1]["desc_attempts"] == 3
    c.rows[1]["desc_decided_at"] = (NOW + timedelta(hours=42)).isoformat()
    for hours in (63, 200, 300):                                        # gave up: never again while the page is the same
        rep, seen = _night(c, hours)
        assert seen == [] and rep.rows[0].decision == "gave_up" and rep.totals["gave_up"] == 1
        assert c.rows[1]["desc_attempts"] == 3
    # the page changes: due again, the count restarts
    c.rows[1]["main_text"], c.rows[1]["fingerprint"] = PAGE_TEXT + " New programme.", fp(PAGE_TEXT + " New programme.")
    rep, seen = _night(c, 2100, text=PAGE_TEXT + " New programme.")
    assert len(seen) == 1 and rep.rows[0].decision == "page_changed"
    assert c.rows[1]["desc_attempts"] == 1 and c.rows[1]["desc_fingerprint"] == fp(PAGE_TEXT + " New programme.")


def test_fvd_a_success_resets_the_attempts():
    from test_description_store import FakeClient
    c = FakeClient()
    _night(c, 0)
    c.rows[1]["desc_attempts"], c.rows[1]["desc_decided_at"] = 2, (NOW - timedelta(days=2)).isoformat()
    B.run_batch(c, [mk(1, description=None)], sources={1: {"id": 1, "society": "X"}}, apply=True, run_id="r", llm=llm_ok,
                rpm=100000, page_getter=lambda *a, **k: ok_page(), process=proc_fn(), writer=Writer(), store=ST, today=TODAY, now=NOW)
    assert c.rows[1]["desc_outcome"] == "rewritten" and c.rows[1]["desc_attempts"] == 0


def test_fvd_budget_carry_over_is_not_an_attempt():
    from test_description_store import FakeClient
    c = FakeClient()
    ST.save_page(c, 1, ok_page())
    ST.record_failure(c, 1, fingerprint=fp(PAGE_TEXT), code="timeout")
    c.rows[1]["desc_decided_at"] = (NOW - timedelta(days=2)).isoformat()
    rep = B.run_batch(c, [mk(1, description=None)], sources={1: {"id": 1, "society": "X"}}, apply=True, run_id="r", llm=llm_ok,
                      rpm=100000, max_calls=0, page_getter=lambda *a, **k: ok_page(), process=proc_fn(), writer=Writer(),
                      store=ST, today=TODAY, now=NOW)
    assert rep.rows[0].action == "carried" and c.rows[1]["desc_attempts"] == 1 and c.rows[1]["desc_outcome"] == "left:timeout"


def test_fvd_a_legacy_failed_row_with_no_fingerprint_is_due():
    sp = stored(1, desc_fingerprint=None, desc_outcome="left:timeout")           # as written by the old code
    seen = []
    rep, *_ = run([mk(1, description=None)], store=FakeStore({1: sp}), process=proc_fn(seen=seen))
    assert len(seen) == 1 and rep.rows[0].decision == "retry"


def test_fvd_a_blank_with_a_failure_code_counts_and_a_blank_without_one_does_not():
    rows = [mk(1, description="junk junk junk"), mk(2, description="junk junk junk", conference_name="Other")]
    store = FakeStore({1: stored(1), 2: stored(2, text=PAGE_TEXT + "2")})

    def proc(row, **kw):
        code = "no_usable_text" if row["id"] == 1 else None
        return DR.RewriteResult("blank", None, "blank:hard_junk", kw.get("page"), code=code)
    run(rows, store=store, process=proc)
    got = {d[0]: d[2] for d in store.decided}
    assert got == {1: "left:no_usable_text", 2: "blank"} and dict(store.attempts) == {1: 1, 2: None}


# ---------------------------------------------------------------- FV-E2 (round C, proof-check wave 3)
def test_fve2_f2_an_identical_rewrite_is_recorded_unchanged_ok_without_a_write():
    ws = "  " + GOOD.replace(", ", ",\n ", 1) + " "
    rep, st, pages, w = run([mk(1, description=GOOD)], store=FakeStore({1: stored(1, desc_fingerprint="old", desc_outcome="rewritten")}),
                            writer=Writer(ok=False), process=proc_fn(text=ws))
    assert w.calls == []                                                   # nothing to write
    assert st.decided == [(1, fp(PAGE_TEXT), "unchanged_ok")] and st.attempts == [(1, None)]
    r = rep.rows[0]
    assert (r.action, r.applied, r.new_text) == ("unchanged_ok", "kept", None) and rep.totals["applied"].get("skipped_changed", 0) == 0


def test_fve2_f2_an_identical_rewrite_is_not_retried_every_night():
    from test_description_store import FakeClient
    c = FakeClient()
    ST.save_page(c, 1, ok_page())
    ST.mark_decided(c, 1, fingerprint="an-older-page", outcome="rewritten")
    seen = []
    for hours in (0, 24, 48):
        B.run_batch(c, [mk(1, description=GOOD)], sources={1: {"id": 1, "society": "X"}}, apply=True, run_id="r", llm=llm_ok,
                    rpm=100000, page_getter=lambda *a, **k: ok_page(), process=proc_fn(text=GOOD, seen=seen),
                    writer=Writer(ok=False), store=ST, today=TODAY, now=NOW + timedelta(hours=hours))
    assert len(seen) == 1 and c.rows[1]["desc_outcome"] == "unchanged_ok" and c.rows[1]["desc_fingerprint"] == fp(PAGE_TEXT)


def test_fve2_f3_a_failed_forced_rewrite_is_retried_forced():
    from test_description_store import FakeClient
    c = FakeClient()
    ST.save_page(c, 1, ok_page())
    ST.mark_decided(c, 1, fingerprint="an-older-page", outcome="rewritten")        # the page changed since: forced
    seen = []
    for hours in (0, 21, 42):
        rep, _ = None, None
        B.run_batch(c, [mk(1)], sources={1: {"id": 1, "society": "X"}}, apply=True, run_id="r", llm=llm_ok, rpm=100000,
                    page_getter=lambda *a, **k: ok_page(), process=proc_fn(action="left", code="timeout", reason="left:timeout", seen=seen),
                    writer=Writer(), store=ST, today=TODAY, now=NOW + timedelta(hours=hours))
        c.rows[1]["desc_decided_at"] = (NOW + timedelta(hours=hours)).isoformat()
    assert [s[1] for s in seen] == [True, True, True] and c.rows[1]["desc_outcome"] == "left:timeout:forced"
    assert c.rows[1]["desc_attempts"] == 3


def test_fve2_f3_a_failed_flagged_row_and_a_forced_id_are_retried_forced():
    from test_description_store import FakeClient
    c = FakeClient()
    ST.save_page(c, 1, ok_page())
    ST.flag_for_rewrite(c, 1, "date_mismatch")
    seen = []
    for hours in (0, 21):
        B.run_batch(c, [mk(1)], sources={1: {"id": 1, "society": "X"}}, apply=True, run_id="r", llm=llm_ok, rpm=100000,
                    page_getter=lambda *a, **k: ok_page(), process=proc_fn(action="left", code="timeout", reason="left:timeout", seen=seen),
                    writer=Writer(), store=ST, today=TODAY, now=NOW + timedelta(hours=hours))
        c.rows[1]["desc_decided_at"] = (NOW + timedelta(hours=hours)).isoformat()
    assert [s[1] for s in seen] == [True, True]


def test_fve2_f4_community_rows_are_never_read_only_their_stored_text_is_used():
    seen = []
    pages = Pages(default=ok_page())
    rows = [mk(1, source_id=1000, description=None), mk(2, source_id=1000, description=None, conference_name="Other")]
    rep, st, pages, w = run(rows, store=FakeStore({2: stored(2, text=PAGE_TEXT + "2")}), pages=pages, process=proc_fn(seen=seen))
    assert pages.calls == []                                               # no httpx, no browser for a user-submitted URL
    by = {r.id: r for r in rep.rows}
    assert by[1].action == "skipped" and by[1].reason == "community_stored_only" and by[1].applied == "skipped"
    assert [s[0] for s in seen] == [2] and by[2].stored_text                # stored text: processed as any row
    assert st.saved == []


def test_fve2_f4_safe_fetch_mode_uses_stored_text_only(monkeypatch):
    monkeypatch.setenv("REMEDIATOR_SAFE_FETCH", "1")
    seen = []
    pages = Pages(default=ok_page())
    rep, st, pages, w = run([mk(1, description=None), mk(2, description=None, conference_name="Other")],
                            store=FakeStore({2: stored(2, text=PAGE_TEXT + "2")}), pages=pages, process=proc_fn(seen=seen))
    assert pages.calls == []
    by = {r.id: r for r in rep.rows}
    assert by[1].action == "skipped" and by[1].reason == "safe_fetch_stored_only" and [s[0] for s in seen] == [2]


def test_fve2_f4_without_the_switch_an_ordinary_row_is_still_read(monkeypatch):
    monkeypatch.delenv("REMEDIATOR_SAFE_FETCH", raising=False)
    rep, st, pages, w = run([mk(1, description=None)], process=proc_fn())
    assert [c[0] for c in pages.calls] == [1] and rep.rows[0].action == "rewritten"


def test_fve2_f5_a_row_that_gave_up_is_tried_again_after_the_interval_with_its_attempts_reset():
    sp = stored(1, desc_fingerprint=fp(PAGE_TEXT), desc_outcome="left:timeout", desc_attempts=3,
                desc_decided_at=(NOW - timedelta(days=15)).isoformat())
    seen = []
    rep, st, *_ = run([mk(1, description=None)], store=FakeStore({1: sp}), process=proc_fn(action="left", code="timeout", reason="left:timeout", seen=seen))
    assert len(seen) == 1 and rep.rows[0].decision == "retry"
    sp2 = stored(1, desc_fingerprint=fp(PAGE_TEXT), desc_outcome="left:timeout", desc_attempts=3,
                 desc_decided_at=(NOW - timedelta(days=13)).isoformat())
    seen = []
    rep, *_ = run([mk(1, description=None)], store=FakeStore({1: sp2}), process=proc_fn(seen=seen))
    assert seen == [] and rep.rows[0].decision == "gave_up"
    from test_description_store import FakeClient
    c = FakeClient()
    ST.save_page(c, 1, ok_page())
    ST.record_failure(c, 1, fingerprint=fp(PAGE_TEXT), code="timeout")
    c.rows[1]["desc_attempts"], c.rows[1]["desc_decided_at"] = 3, (NOW - timedelta(days=15)).isoformat()
    B.run_batch(c, [mk(1, description=None)], sources={1: {"id": 1, "society": "X"}}, apply=True, run_id="r", llm=llm_ok, rpm=100000,
                page_getter=lambda *a, **k: ok_page(), process=proc_fn(action="left", code="timeout", reason="left:timeout"),
                writer=Writer(), store=ST, today=TODAY, now=NOW)
    assert c.rows[1]["desc_attempts"] == 1                                 # a fresh set of tries


# ---------------------------------------------------------------- FV-H: resumable, bounded, parallel page reads

import logging


def _retry_rows(n, hosts=None):
    return [mk(i, description=None, conference_name=f"Event {i}",
               source_url=f"https://{(hosts or {}).get(i, f'h{i}')}.example/e{i}") for i in range(1, n + 1)]


def _failing_first(browser_ok=True):
    """Plain read (the no-browser renderer) fails; the browser read succeeds."""
    def table(row, browser):
        if browser is not None and getattr(browser, "is_lane_browser", False):
            return ok_page(PAGE_TEXT + str(row["id"]), row["source_url"])
        return PageResult("fetch_failed", None, row["source_url"], "httpx", "timeout")
    return table


class LaneBrowser:
    is_lane_browser = True
    made = []

    def __init__(self):
        self.closed = False
        LaneBrowser.made.append(self)

    def close(self):
        self.closed = True


def test_fvh_a_page_is_saved_as_soon_as_its_read_is_final_so_a_stop_midway_keeps_every_read():
    rows = _retry_rows(6)
    saved_when_stopped = {}

    class Stop(Exception):
        pass

    def table(row, browser):
        if browser is not None and getattr(browser, "is_lane_browser", False):
            if row["id"] == 5:                                  # the run is killed while the 3rd retry is running
                saved_when_stopped["ids"] = sorted(c for c, _ in st.saved)
                raise Stop()
            return ok_page(PAGE_TEXT + str(row["id"]), row["source_url"])
        if row["id"] in (1, 2, 5):
            return PageResult("fetch_failed", None, row["source_url"], "httpx", "timeout")
        return ok_page(PAGE_TEXT + str(row["id"]), row["source_url"])
    st = FakeStore()
    pages = Pages(default=table)
    LaneBrowser.made.clear()
    rep, _, _, _ = run(rows, store=st, pages=pages, process=proc_fn(), browser_factory=LaneBrowser, browsers=1, read_only=True)
    # rows 3, 4, 6 needed no retry: saved right after the plain read, before any retry started
    assert {3, 4, 6} <= set(saved_when_stopped["ids"])
    # the failed browser retry of row 5 does not stop the run; rows 1, 2 were saved right after their retry
    assert {c for c, _ in st.saved} == {1, 2, 3, 4, 5, 6}


def test_fvh_a_killed_read_run_resumes_from_what_was_stored():
    rows = _retry_rows(4)
    st = FakeStore()
    stop_after = {"n": 0}

    def table(row, browser):
        if browser is not None and getattr(browser, "is_lane_browser", False):
            stop_after["n"] += 1
            if stop_after["n"] == 2:
                raise KeyboardInterrupt()                       # not an Exception: kills the lane thread like a real stop
            return ok_page(PAGE_TEXT + str(row["id"]), row["source_url"])
        return PageResult("fetch_failed", None, row["source_url"], "httpx", "timeout")
    pages = Pages(default=table)
    try:
        run(rows, store=st, pages=pages, process=proc_fn(), browser_factory=LaneBrowser, browsers=1, read_only=True)
    except BaseException:  # noqa: BLE001
        pass
    kept = {c for c, o in st.saved if o == "ok"}
    assert len(kept) >= 1                                       # the first retry was saved before the stop
    pages2 = Pages(default=ok_page())
    run(rows, store=st, pages=pages2, process=proc_fn(), read_only=True)
    reread = {c[0] for c in pages2.calls}
    assert reread.isdisjoint(kept) and reread | kept == {1, 2, 3, 4}            # a re-run reuses stored ok text, reads only the rest


def test_fvh_a_dry_run_saves_nothing_even_with_retries():
    rows = _retry_rows(4)
    st = FakeStore()
    LaneBrowser.made.clear()
    rep, *_ = run(rows, store=st, apply=False, pages=Pages(default=_failing_first()), process=proc_fn(),
                  browser_factory=LaneBrowser, browsers=2, read_only=True)
    assert st.saved == [] and {r.page_outcome for r in rep.rows} == {"ok"}


def test_fvh_the_browser_retry_is_browser_only_the_plain_fetch_is_not_repeated():
    rows = _retry_rows(4)
    pages = Pages(default=_failing_first())
    LaneBrowser.made.clear()
    run(rows, pages=pages, process=proc_fn(), browser_factory=LaneBrowser, browsers=2, read_only=True)
    assert pages.http_first == {1: False, 2: False, 3: False, 4: False}           # the retry asked for the browser only
    first = [c for c in pages.calls if not getattr(c[2], "is_lane_browser", False)]
    assert len(first) == 4                                                        # plain read once per row, never again


def test_fvh_a_page_getter_without_http_first_still_works():
    seen = []

    def getter(row, *, source=None, browser=None):
        seen.append(getattr(browser, "is_lane_browser", False))
        return ok_page() if seen[-1] else PageResult("fetch_failed", None, None, "httpx", "x")
    rep, *_ = run(_retry_rows(2), pages=getter, process=proc_fn(), browser_factory=LaneBrowser, browsers=1, read_only=True)
    assert {r.page_outcome for r in rep.rows} == {"ok"}


def test_fvh_parallel_browsers_never_read_one_host_from_two_browsers_at_once():
    hosts = {i: ("big" if i <= 6 else f"solo{i}") for i in range(1, 13)}
    rows = _retry_rows(12, hosts)
    busy, violations, concurrent, lock = {}, [], {"now": 0, "max": 0}, threading.Lock()
    used = set()

    def table(row, browser):
        if not getattr(browser, "is_lane_browser", False):
            return PageResult("fetch_failed", None, row["source_url"], "httpx", "timeout")
        h = B.host_of(row)
        with lock:
            if busy.get(h):
                violations.append(h)
            busy[h] = browser
            used.add(id(browser))
            concurrent["now"] += 1
            concurrent["max"] = max(concurrent["max"], concurrent["now"])
        time.sleep(0.03)
        with lock:
            busy[h] = None
            concurrent["now"] -= 1
        return ok_page(PAGE_TEXT + str(row["id"]), row["source_url"])
    LaneBrowser.made.clear()
    rep, *_ = run(rows, pages=Pages(default=table), process=proc_fn(), browser_factory=LaneBrowser, browsers=3, read_only=True)
    assert violations == []
    assert len(used) == 3 and concurrent["max"] >= 2                              # really parallel, three browsers
    assert all(b.closed for b in LaneBrowser.made) and len(LaneBrowser.made) == 3
    assert rep.browsers == 3 and {r.page_outcome for r in rep.rows} == {"ok"}
    assert all(r.browser_seconds > 0 for r in rep.rows)


def test_fvh_all_rows_of_one_host_stay_with_one_browser():
    hosts = {i: ("big" if i <= 6 else "other") for i in range(1, 11)}
    owner = {}

    def table(row, browser):
        if not getattr(browser, "is_lane_browser", False):
            return PageResult("fetch_failed", None, row["source_url"], "httpx", "timeout")
        owner.setdefault(B.host_of(row), set()).add(id(browser))
        return ok_page(PAGE_TEXT + str(row["id"]), row["source_url"])
    run(_retry_rows(10, hosts), pages=Pages(default=table), process=proc_fn(), browser_factory=LaneBrowser, browsers=3, read_only=True)
    assert all(len(v) == 1 for v in owner.values())


def test_fvh_browsers_setting_is_clamped_and_read_from_the_environment(monkeypatch):
    assert B.resolve_browsers(None) == 3 and B.resolve_browsers(0) == 1 and B.resolve_browsers(9) == 4
    monkeypatch.setenv("DESCRIPTION_BROWSERS", "2")
    assert B.resolve_browsers() == 2
    monkeypatch.setenv("DESCRIPTION_BROWSERS", "99")
    assert B.resolve_browsers() == 4


def test_fvh_progress_is_logged_every_25_rows_in_both_phases(caplog):
    rows = _retry_rows(60)
    with caplog.at_level(logging.INFO, logger="description_batch"):
        run(rows, pages=Pages(default=_failing_first()), process=proc_fn(), browser_factory=LaneBrowser, browsers=3, read_only=True)
    lines = [r.getMessage() for r in caplog.records if r.name == "description_batch"]
    read = [x for x in lines if "page read:" in x]
    retry = [x for x in lines if "browser retry:" in x]
    for group in (read, retry):
        assert any("25 / 60 rows done" in x for x in group) and any("50 / 60 rows done" in x for x in group)
        assert any("60 / 60 rows done" in x for x in group)
        assert all("ok" in x and "failed" in x and "elapsed" in x for x in group)
    assert "0 ok, 25 failed" in [x for x in read if "25 / 60" in x][0]
    assert "25 ok, 0 failed" in [x for x in retry if "25 / 60" in x][0]
