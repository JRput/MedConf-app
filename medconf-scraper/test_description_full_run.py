"""Ticket E4: the full-run tool (tools/description_full_run.py) and the read_only option of description_batch.run_batch.
Fakes only: no network, no database, no AI."""
import functools
import json
import sys
from datetime import timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))

import description_batch as B
import description_rewrite as DR
import description_store as ST
import description_full_run as FR
from description_pages import PageResult
from test_description_batch import (NOW, TODAY, FakeStore, GOOD, NEW, PAGE_TEXT, Pages, Writer, mk, ok_page, proc_fn, stored)

SOURCES = {1: {"id": 1, "society": "X"}, 1000: {"id": 1000, "society": "Community"}}


def boom_process(*a, **k):
    raise AssertionError("process_row must not run in a read-only run")


def boom_llm(*a, **k):
    raise AssertionError("no AI call in a read-only run")


def read(rows, *, apply=False, store=None, pages=None, **kw):
    store = store or FakeStore()
    pages = pages or Pages(default=ok_page())
    rep = B.run_batch(object(), rows, sources=SOURCES, apply=apply, run_id="r", page_getter=pages, process=boom_process, llm=boom_llm,
                      writer=Writer(), store=store, today=TODAY, now=NOW, read_only=True, **kw)
    return rep, store, pages


# ---------------------------------------------------------------- read_only: zero AI, nothing decided

def test_read_only_makes_zero_ai_calls_and_decides_nothing(monkeypatch):
    monkeypatch.setattr(DR, "make_llm", boom_llm)                       # even the default model is never built
    writer, store = Writer(), FakeStore()
    rows = [mk(1, description=None), mk(2), mk(3, description="x")]
    rep = B.run_batch(object(), rows, sources=SOURCES, apply=True, run_id="r", page_getter=Pages(default=ok_page()), process=boom_process,
                      writer=writer, store=store, today=TODAY, now=NOW, read_only=True, rpm=100000)       # llm=None on purpose
    assert rep.totals["calls"] == 0 and writer.calls == [] and store.decided == []
    assert [r.action for r in rep.rows] == ["read"] * 3 and all(r.decision == "read" for r in rep.rows)
    assert sorted(c for c, _ in store.saved) == [1, 2, 3]               # apply=True: every page read is stored


def test_read_only_dry_run_stores_nothing_not_even_the_page():
    rep, store, pages = read([mk(1), mk(2)], apply=False)
    assert store.saved == [] and len(pages.calls) == 2 and [r.applied for r in rep.rows] == ["dry_run", "dry_run"]


def test_read_only_reuses_stored_text_and_reads_the_rest():
    rep, store, pages = read([mk(1), mk(2)], store=FakeStore({1: stored(1)}), apply=True)
    assert [c[0] for c in pages.calls] == [2]                           # row 1 comes from the store: no fetch
    by = {r.id: r for r in rep.rows}
    assert by[1].applied == "reused" and by[1].stored_text and by[2].applied == "stored"


def test_read_only_reports_the_page_result_and_its_failure_code():
    pages = Pages({1: ok_page(), 2: PageResult("refused", None, "https://a.example/2", "httpx", "own_page_names_other_shell"),
                   3: PageResult("no_usable_text", None, "https://a.example/3", "httpx", "menu only"),
                   4: PageResult("fetch_failed", None, None, "httpx", "http 403")})
    rep, _, _ = read([mk(i) for i in (1, 2, 3, 4)], pages=pages, browser=lambda u: None)
    by = {r.id: r for r in rep.rows}
    assert (by[1].page_outcome, by[1].code) == ("ok", None)
    assert (by[2].page_outcome, by[2].code, by[2].page_detail) == ("refused", "page_refused", "own_page_names_other_shell")
    assert by[3].code == "no_usable_text" and by[4].code == "fetch_failed"
    assert [FR.page_name(by[i]) for i in (1, 2, 3, 4)] == ["ok", "page_refused", "no_usable_text", "fetch_failed"]


def test_read_only_never_fetches_a_community_row_and_carries_what_the_time_budget_missed():
    rep, _, pages = read([mk(1, source_id=1000), mk(2)])
    assert [c[0] for c in pages.calls] == [2]
    by = {r.id: r for r in rep.rows}
    assert by[1].action == "skipped" and by[1].reason == "community_stored_only"
    rep, _, pages = read([mk(1), mk(2)], max_minutes=0)
    assert pages.calls == [] and [r.action for r in rep.rows] == ["carried", "carried"] and rep.totals["budget_stop"] == "minutes"


def test_read_only_never_processes_blanked_wrong_info_rows():
    rep, _, pages = read([mk(1, description_quality="blanked_wrong_info"), mk(2)])
    assert [r.id for r in rep.rows] == [2]


# ---------------------------------------------------------------- write phase: every row is forced

def write(rows, *, store=None, pages=None, process=None, scan_rows=(), tmp, apply=True, **kw):
    store = store or FakeStore()
    writer = Writer()
    seen = []
    batch = functools.partial(B.run_batch, page_getter=pages or Pages(default=ok_page()), process=process or proc_fn(seen=seen),
                              writer=writer, store=store, today=TODAY, now=NOW, llm=lambda p: DR.LLMReply("x", "m", 10, 5), rpm=100000)
    lines = []
    meta, rep = FR.run_write(object(), rows, sources=SOURCES, prices={}, apply=apply, stamp="20261207_010203", run_batch=batch,
                             scan_rows=list(scan_rows), out_dir=tmp, out=lines.append, **kw)
    return meta, rep, store, writer, seen, lines


def test_the_write_phase_forces_every_row_even_one_decided_at_the_current_fingerprint(tmp_path):
    rows = [mk(i, conference_name=f"Spring Urology Meeting {i}") for i in (1, 2, 3)]     # distinct names: no in-run memo
    remembered = stored(1, desc_fingerprint=ST.fingerprint(PAGE_TEXT), desc_outcome="unchanged_ok")      # the normal batch skips this
    meta, rep, store, writer, seen, _ = write(rows, store=FakeStore({1: remembered}), tmp=tmp_path)
    assert sorted(i for i, force, _ in seen) == [1, 2, 3] and all(force for _, force, _ in seen)
    assert all(r.decision == "forced" for r in rep.rows) and not any(r.action == "remembered" for r in rep.rows)
    # and the same row without force_ids really is remembered (the contrast that makes the test mean something)
    plain = B.run_batch(object(), [mk(1)], sources=SOURCES, apply=False, run_id="r", page_getter=Pages(default=ok_page()),
                        process=proc_fn(), writer=Writer(), store=FakeStore({1: remembered}), today=TODAY, now=NOW, rpm=100000,
                        llm=lambda p: DR.LLMReply("x", "m", 10, 5))
    assert plain.rows[0].action == "remembered"


def test_force_ids_are_passed_for_every_selected_row(tmp_path):
    got = {}

    def fake_batch(client, rows, **kw):
        got.update(kw, n=len(rows))
        rep = B.BatchReport(run_id=kw["run_id"])
        rep.finalise(0.0, 0.0, 0.0, None)
        return rep

    FR.run_write(object(), [mk(1), mk(2), mk(5)], sources=SOURCES, prices={}, apply=False, stamp="s", run_batch=fake_batch,
                 scan_rows=[], out_dir=tmp_path, out=lambda *_: None)
    assert sorted(got["force_ids"]) == [1, 2, 5] and got["run_id"] == "fullrun-s" and got["apply"] is False


def test_fvg_both_phases_ask_the_batch_to_reread_failed_reads(tmp_path):
    got = []

    def fake_batch(client, rows, **kw):
        got.append(kw)
        rep = B.BatchReport(run_id=kw["run_id"])
        rep.finalise(0.0, 0.0, 0.0, None)
        return rep

    FR.run_read(object(), [mk(1)], sources=SOURCES, apply=False, stamp="s", run_batch=fake_batch, out_dir=tmp_path, out=lambda *_: None)
    FR.run_write(object(), [mk(1)], sources=SOURCES, prices={}, apply=False, stamp="s", run_batch=fake_batch, scan_rows=[],
                 out_dir=tmp_path, out=lambda *_: None)
    assert [k.get("reread_failed") for k in got] == [True, True]


def test_fvg_the_read_phase_reads_a_recent_stored_refusal_again(tmp_path):
    refused = ST.StoredPage(conference_id=1, outcome="refused", detail="own_url:other", url="https://h1.example/e1",
                            fetched_at=(NOW - timedelta(days=1)).isoformat())
    pages = Pages(default=ok_page())
    batch = functools.partial(B.run_batch, page_getter=pages, process=boom_process, llm=boom_llm, writer=Writer(),
                              store=FakeStore({1: refused}), today=TODAY, now=NOW, rpm=100000)
    meta, rep = FR.run_read(object(), [mk(1)], sources=SOURCES, apply=False, stamp="s", run_batch=batch, out_dir=tmp_path,
                            out=lambda *_: None)
    assert [c[0] for c in pages.calls] == [1] and rep.rows[0].page_outcome == "ok"


def test_fvg_the_estimate_universe_counts_a_failed_stored_read_as_a_read():
    refused = ST.StoredPage(conference_id=1, outcome="refused", detail="x", url="https://h1.example/e1",
                            fetched_at=(NOW - timedelta(days=1)).isoformat())
    assert FR.universe_for_full_run([mk(1)], {1: refused}, now=NOW)["need_read"] == 1
    assert FR.universe_for_full_run([mk(1)], {1: refused}, now=NOW, reread_failed=False)["need_read"] == 0


def test_apply_writes_through_the_backup_writer_under_one_fullrun_id(tmp_path):
    meta, rep, store, writer, _, _ = write([mk(1, description="Old copied text."), mk(2, description="Another old text.")],
                                           tmp=tmp_path, process=proc_fn(text=NEW))
    assert meta["run_id"] == "fullrun-20261207_010203"
    assert {kw["run_id"] for _, kw in writer.calls} == {"fullrun-20261207_010203"} and len(writer.calls) == 2
    assert meta["categories"] == {"rewritten": 2} and meta["applied"] == {"written": 2}


def test_categories_per_source_codes_calls_and_tokens(tmp_path):
    acts = {1: ("rewritten", "rewritten_from:x", None), 2: ("rewritten", "trimmed:fee_sentence", None), 3: ("unchanged_ok", "already_ok", None),
            4: ("left", "kept:validation_failed", "rejected_by_check"), 5: ("left", "left:no_usable_text", "no_usable_text"),
            6: ("blank", "blank:old_not_description:account_prompt", "old_not_description")}

    def proc(row, *, page=None, llm=None, prices=None, force=False, source=None, **kw):
        a, reason, code = acts[row["id"]]
        return DR.RewriteResult(a, NEW + str(row["id"]) if a == "rewritten" else None, reason, page, model="m", calls=1,
                                prompt_tokens=10, completion_tokens=5, tokens=15, code=code)

    rows = [mk(i, description=("old" if i != 5 else None)) for i in acts]
    meta, rep, *_ = write(rows, tmp=tmp_path, process=proc)
    assert meta["categories"] == {"rewritten": 1, "trimmed": 1, "unchanged_ok": 1, "kept": 1, "left": 1, "blank": 1}
    assert meta["codes"] == {"rejected_by_check": 1, "no_usable_text": 1, "old_not_description": 1}
    assert "old_not_description" in DR.FAILURE_CODES
    per = FR.per_source_write(rep.rows)["X"]
    assert per["rows"] == 6 and per["kept"] == 1 and per["left"] == 1 and per["calls"] == 6 and per["tokens"] == 90
    assert meta["blanks"] == [{"id": 6, "source": "X", "reason": "blank:old_not_description:account_prompt"}]


def test_the_final_scan_prints_the_failing_count_and_lists_the_failures(tmp_path):
    failing = [{"id": 9, "conference_name": "Spring Urology Meeting", "description": "Log in to your account to view this event."}]
    meta, _, _, _, _, lines = write([mk(1)], tmp=tmp_path, scan_rows=failing)
    assert "live descriptions failing the positive check: 1" in lines and any("FAIL 9" in x and "account_prompt" in x for x in lines)
    assert meta["failing_n"] == 1
    meta, _, _, _, _, lines = write([mk(1)], tmp=tmp_path, scan_rows=[mk(2)])
    assert "live descriptions failing the positive check: 0" in lines and meta["failing_n"] == 0


def test_reports_are_written_and_redact_emails_and_phones(tmp_path):
    old = "Contact jane.doe@example.org or call +44 20 7946 0958 for details of this meeting."
    write([mk(1, description=old)], tmp=tmp_path, process=proc_fn(text=NEW + " Write to a.b@c.org."))
    stems = {p.suffix for p in tmp_path.glob("full_run_write_20261207_010203.*")}
    assert stems == {".md", ".json", ".jsonl"}
    blob = "".join(p.read_text() for p in tmp_path.glob("full_run_write_*"))
    assert "jane.doe" not in blob and "7946" not in blob and "a.b@c.org" not in blob and "[email]" in blob
    line = json.loads((tmp_path / "full_run_write_20261207_010203.jsonl").read_text().splitlines()[0])
    assert line["id"] == 1 and line["category"] == "rewritten"


def test_the_read_phase_report_has_per_source_outcomes_and_codes(tmp_path):
    pages = Pages({1: ok_page(), 2: PageResult("refused", None, "u", "httpx", "weak:acronym_row (x)"),
                   3: PageResult("fetch_failed", None, None, "httpx", "http 403")})
    lines = []
    meta, rep = FR.run_read(object(), [mk(1), mk(2), mk(3)], sources=SOURCES, apply=False, stamp="s1", out_dir=tmp_path, out=lines.append,
                            page_getter=pages, process=boom_process, llm=boom_llm, writer=Writer(), store=FakeStore(), today=TODAY, now=NOW,
                            browser=lambda u: None)
    assert meta["outcomes"] == {"ok": 1, "page_refused": 1, "fetch_failed": 1} and meta["ai_calls"] == 0
    md = (tmp_path / "full_run_read_s1.md").read_text()
    assert "page_refused:weak:acronym_row" in md and "fetch_failed:http" in md
    assert (tmp_path / "full_run_read_s1.jsonl").exists() and (tmp_path / "full_run_read_s1.json").exists()


# ---------------------------------------------------------------- selection, estimate, command line

def test_selection_is_seeded_and_never_includes_wrong_info_rows():
    rows = [mk(i) for i in range(1, 51)] + [mk(99, description_quality="blanked_wrong_info")]
    a, b = FR.select(rows, random_n=10, seed=7), FR.select(rows, random_n=10, seed=7)
    assert [r["id"] for r in a] == [r["id"] for r in b] and len(a) == 10 and 99 not in {r["id"] for r in a}
    assert [r["id"] for r in FR.select(rows, ids=[3, 4])] == [3, 4]
    assert len(FR.select(rows)) == 50 and len(FR.select(rows, limit=5)) == 5
    assert {r["id"] for r in FR.select([mk(1, source_id=1), mk(2, source_id=2)], source=2)} == {2}


def _rr(i, outcome, secs, how="httpx", stored_text=False):
    return B.RowReport(id=i, page_outcome=outcome, page_seconds=secs, page_how=how, stored_text=stored_text, action="read")


def test_the_estimate_shows_its_arithmetic():
    sample = [_rr(i, "ok", 1.0) for i in range(6)] + [_rr(6, "no_usable_text", 6.0, "browser"), _rr(7, "ok", 0.0, "stored:scrape", True)]
    u = {"live": 800, "need_read": 600, "never_fetched": 0, "hosts": 100, "max_host_rows": 20, "stored": 200}
    est = FR.estimate(sample, u, workers=6, rpm=30)
    # 7 reads: 6 ordinary (1.0 s) + 1 browser (6.0 s) -> retry fraction 1/7; usable = 7 of 8 rows
    page = max(600 * (6 / 7) * 1.0 / 6, 20 * 1.0) + 600 * (1 / 7) * 6.0
    n_ai = 800 * 7 / 8
    calls = n_ai * 41 / 23
    ai = max(calls * 14.6 / 6, calls * 60 / 30)
    assert est["minutes"] == pytest.approx((page + ai) / 60, abs=0.06)
    assert est["ai_rows"] == round(n_ai) and est["calls"] == round(calls)
    text = "\n".join(est["lines"])
    for needle in ("page phase =", "AI calls =", "41/23", "AI phase = max(", "estimated full run ="):
        assert needle in text


def test_fvh_the_estimate_divides_the_browser_retry_by_the_browsers_and_uses_the_retry_seconds_alone():
    retry = _rr(6, "no_usable_text", 12.0, "browser")
    retry.browser_seconds = 6.0                                  # 12 s in all, of which 6 s the browser retry
    sample = [_rr(i, "ok", 1.0) for i in range(6)] + [retry, _rr(7, "ok", 0.0, "stored:scrape", True)]
    u = {"live": 800, "need_read": 600, "never_fetched": 0, "hosts": 100, "max_host_rows": 20, "stored": 200}
    est = FR.estimate(sample, u, workers=6, rpm=30, browsers=3)
    page = max(600 * (6 / 7) * 1.0 / 6, 20 * 1.0) + 600 * (1 / 7) * 6.0 / 3
    assert est["page_minutes"] == pytest.approx(page / 60, abs=0.06) and est["browser_retry_seconds"] == 6.0
    assert "3 browsers at once" in "\n".join(est["lines"])


def test_fvh_progress_logging_is_added_once_to_the_batch_logger():
    import logging
    log = logging.getLogger("description_batch")
    before = (log.level, log.propagate, list(log.handlers))
    try:
        FR.progress_logging()
        FR.progress_logging()
        assert log.level == logging.INFO and sum(1 for h in log.handlers if getattr(h, "_progress", False)) == 1
    finally:
        log.setLevel(before[0])
        log.propagate = before[1]
        log.handlers[:] = before[2]


def test_run_estimate_reads_a_dry_sample_makes_no_ai_call_and_writes_no_row(tmp_path):
    rows = [mk(i) for i in range(1, 21)]
    store = FakeStore({1: stored(1)})
    lines = []
    batch = functools.partial(B.run_batch, page_getter=Pages(default=ok_page()), process=boom_process, llm=boom_llm, writer=Writer(),
                              store=store, today=TODAY, now=NOW)
    est, rep = FR.run_estimate(object(), rows, sources=SOURCES, stored={1: stored(1)}, seed=3, n=8, run_batch=batch, out_dir=tmp_path,
                               out=lines.append, stamp="e1")
    assert len(rep.rows) == 8 and rep.totals["calls"] == 0 and store.saved == [] and store.decided == []
    assert any("estimate:" in x for x in lines) and (tmp_path / "full_run_estimate_e1.md").exists()


def test_universe_counts_what_has_to_be_read():
    rows = [mk(1), mk(2), mk(3), mk(4, source_id=1000), mk(5, description_quality="blanked_wrong_info")]
    u = FR.universe_for_full_run(rows, {1: stored(1)}, now=NOW)
    assert u["live"] == 4 and u["stored"] == 1 and u["never_fetched"] == 1 and u["need_read"] == 2 and u["hosts"] == 2


def test_the_command_line_refuses_an_estimate_with_apply_and_needs_a_phase():
    with pytest.raises(SystemExit):
        FR.main(["--estimate", "--apply"])
    with pytest.raises(SystemExit):
        FR.main([])
