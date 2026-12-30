"""Descriptions at scrape time (round C, C4): description_scrape.on_detail policy + scraper.py wiring.
Fakes only: no network, no database, no NVIDIA."""
import json
import re
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

import description_scrape as ds
import description_store as store
import scraper as scraper_mod
from description_pages import PageResult
from description_rewrite import RewriteResult

TEXT_A = "The congress covers new advances in heart failure care. " * 3
TEXT_B = "The congress now also covers a new programme on atrial fibrillation. " * 3
FP_A, FP_B = store.fingerprint(TEXT_A), store.fingerprint(TEXT_B)
SOURCE = {"id": 9, "source_name": "Fake", "society": "FAKE"}


# ---------------------------------------------------------------- fake database
class _Q:
    def __init__(self, db, name):
        self.db, self.name, self.rows_f, self.op, self.payload = db, name, [], "select", None

    def select(self, *_a, **_k): return self
    def limit(self, *_a): return self
    def eq(self, col, val): self.rows_f.append(lambda r: r.get(col) == val); return self
    def in_(self, col, vals): self.rows_f.append(lambda r: r.get(col) in set(vals)); return self
    def insert(self, row): self.op, self.payload = "insert", row; return self
    def upsert(self, row, on_conflict=None): self.op, self.payload = "upsert", row; return self
    def update(self, patch): self.op, self.payload = "update", patch; return self

    def execute(self):
        if self.db.fail:
            raise RuntimeError("db down")
        rows = self.db.t.setdefault(self.name, [])
        match = [r for r in rows if all(f(r) for f in self.rows_f)]
        if self.op == "select":
            return SimpleNamespace(data=[dict(r) for r in match])
        if self.op == "insert":
            rows.append(dict(self.payload))
            return SimpleNamespace(data=[dict(self.payload)])
        if self.op == "upsert":
            for r in rows:
                if r.get("conference_id") == self.payload.get("conference_id"):
                    r.update(self.payload)
                    break
            else:
                rows.append(dict(self.payload))
            return SimpleNamespace(data=[dict(self.payload)])
        for r in match:
            r.update(self.payload)
        return SimpleNamespace(data=[dict(r) for r in match])


class FakeDB:
    def __init__(self):
        self.t = {"conferences": [], "event_page_text": [], "pricing_tiers": []}
        self.fail = False

    def table(self, name): return _Q(self, name)

    def add_row(self, cid=1, description=None, **kw):
        self.t["conferences"].append({"id": cid, "conference_name": f"Event {cid}", "description": description,
                                      "source_id": 9, **kw})

    def stored(self, cid=1):
        return next((r for r in self.t["event_page_text"] if r["conference_id"] == cid), None)

    def put_stored(self, cid=1, text=TEXT_A, desc_fp=None, desc_outcome=None, attempts=0, decided_at=None):
        self.t["event_page_text"].append({
            "conference_id": cid, "url": "https://x/e", "how": "scrape", "outcome": "ok", "detail": None,
            "main_text": text, "fingerprint": store.fingerprint(text), "fetched_at": "t", "text_changed_at": "t",
            "desc_fingerprint": desc_fp, "desc_outcome": desc_outcome, "desc_decided_at": decided_at,
            "desc_attempts": attempts})


# ---------------------------------------------------------------- world patches
class World:
    """Records what the AI / writer saw; process_row and write_with_backup are replaced."""

    def __init__(self, monkeypatch, db, *, result=None, assess_value="missing", page=None):
        self.db, self.calls, self.writes = db, [], []
        self.result = result or RewriteResult("rewritten", "A fresh brief description of the congress.",
                                              "rewritten_from:x", calls=1, tokens=300, seconds=2.0)
        self.assess_value = assess_value
        self.page = page or PageResult("ok", TEXT_A, "https://x/e", "scrape")
        self.make_llm_calls = 0

        def fake_process(row, *, page=None, llm=None, prices=None, force=False, source=None, **_k):
            self.calls.append({"id": row["id"], "force": force, "page": page, "llm": llm, "society": row.get("_society")})
            r = self.result if callable(self.result) is False else self.result(row, force)
            return r

        def fake_write(client, cid, *, old_text, new_text, new_quality, run_id, reason):
            self.writes.append({"id": cid, "old": old_text, "new": new_text, "quality": new_quality,
                                "run_id": run_id, "reason": reason})
            for r in db.t["conferences"]:
                if r["id"] == cid:
                    r["description"] = new_text
            return True

        monkeypatch.setattr(ds, "process_row", fake_process)
        monkeypatch.setattr(ds, "write_with_backup", fake_write)
        monkeypatch.setattr(ds, "assess", lambda row, text, prices=None: self.assess_value)
        monkeypatch.setattr(ds, "page_for_scrape", lambda row, url, html, source=None: self.page)
        monkeypatch.setattr(ds, "make_llm", lambda: self._llm())

    def _llm(self):
        self.make_llm_calls += 1
        return lambda prompt: None


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    for k in ("DESCRIPTION_AT_SCRAPE", "DESCRIPTION_PAGE_STORE", "DESCRIPTION_SCRAPE_MAX_AI",
              "DESCRIPTION_SCRAPE_REPORT"):
        monkeypatch.delenv(k, raising=False)


def _go(db, existing, stats=None, html="<html>page</html>", prices=None, **kw):
    stats = stats or ds.new_stats()
    ds.on_detail(kw.pop("cid", 1), cleaned={"conference_name": "Event 1", "source_url": "https://x/e"},
                 existing=existing, html=html, url="https://x/e", source=SOURCE, prices=prices or [100.0],
                 stats=stats, client=db, **kw)
    return stats


EXISTING = {"id": 1, "description": "old"}


# ---------------------------------------------------------------- switches
def test_flag_off_stores_the_page_and_does_nothing_else(monkeypatch):
    db = FakeDB(); db.add_row(1, "old text")
    w = World(monkeypatch, db)
    st = _go(db, EXISTING)
    assert db.stored()["fingerprint"] == FP_A and db.stored()["main_text"] == TEXT_A
    assert w.calls == [] and w.writes == [] and st.page_stored == 1 and st.ai_calls == 0
    assert db.stored().get("desc_fingerprint") is None and db.stored().get("desc_outcome") is None


def test_flag_off_new_event_also_only_stores(monkeypatch):
    db = FakeDB(); db.add_row(1, None)
    w = World(monkeypatch, db)
    _go(db, None)
    assert db.stored() is not None and w.calls == [] and w.writes == []


def test_page_store_off_touches_nothing(monkeypatch):
    monkeypatch.setenv("DESCRIPTION_PAGE_STORE", "0")
    monkeypatch.setenv("DESCRIPTION_AT_SCRAPE", "1")
    db = FakeDB(); db.fail = True                       # any database call would raise
    w = World(monkeypatch, db)
    boom = []
    monkeypatch.setattr(ds, "page_for_scrape", lambda *a, **k: boom.append(1))
    st = _go(db, None)
    assert boom == [] and w.calls == [] and st.page_stored == st.page_failed == 0 and not st.active
    assert db.t["event_page_text"] == []


def test_no_html_held_means_no_database_call(monkeypatch):
    monkeypatch.setenv("DESCRIPTION_AT_SCRAPE", "1")
    db = FakeDB(); db.fail = True
    World(monkeypatch, db)
    st = _go(db, None, html=None)
    assert st.page_failed == 1 and st.page_stored == 0


# ---------------------------------------------------------------- policy a-g
@pytest.fixture
def on(monkeypatch):
    monkeypatch.setenv("DESCRIPTION_AT_SCRAPE", "1")


def test_a_new_event_is_written_in_the_same_pass(monkeypatch, on):
    db = FakeDB(); db.add_row(1, None)
    w = World(monkeypatch, db)
    st = _go(db, None)
    assert w.calls[0]["force"] is True and w.calls[0]["llm"] is not None and w.calls[0]["society"] == "FAKE"
    wr = w.writes[0]
    assert wr["quality"] == "rewritten" and wr["new"].startswith("A fresh brief") and wr["old"] is None
    assert re.fullmatch(r"scrape-\d{8}", wr["run_id"])
    assert db.stored()["desc_fingerprint"] == FP_A and db.stored()["desc_outcome"] == "rewritten"
    assert (st.new_written, st.new_failed, st.ai_calls, st.ai_tokens) == (1, 0, 1, 300)
    e = st.entries[0]
    assert e["kind"] == "new" and e["action"] == "rewritten" and e["had_description_before"] is False \
        and e["has_description_after"] is True and e["calls"] == 1 and e["tokens"] == 300


def test_b_changed_page_is_rewritten(monkeypatch, on):
    db = FakeDB(); db.add_row(1, "an existing description")
    db.put_stored(1, TEXT_A, desc_fp=FP_A, desc_outcome="rewritten")
    w = World(monkeypatch, db, page=PageResult("ok", TEXT_B, "https://x/e", "scrape"))
    st = _go(db, EXISTING)
    assert w.calls[0]["force"] is True and w.writes[0]["quality"] == "rewritten"
    assert st.changed_rewritten == 1 and db.stored()["desc_fingerprint"] == FP_B
    assert db.stored()["text_changed_at"] and st.entries[0]["kind"] == "changed"


def test_c_unchanged_page_costs_no_ai(monkeypatch, on):
    db = FakeDB(); db.add_row(1, "fine")
    db.put_stored(1, TEXT_A, desc_fp=FP_A, desc_outcome="rewritten")
    w = World(monkeypatch, db)
    st = _go(db, EXISTING)
    assert w.calls == [] and w.writes == [] and st.unchanged == 1 and st.ai_calls == 0
    assert st.entries[0]["kind"] == "unchanged" and db.stored()["desc_outcome"] == "rewritten"


def test_d_no_decision_yet_and_text_ok_is_already_ok_without_ai(monkeypatch, on):
    db = FakeDB(); db.add_row(1, "good existing text")
    db.put_stored(1, TEXT_A)
    w = World(monkeypatch, db, assess_value=None,
              result=RewriteResult("unchanged_ok", None, "already_ok"))
    st = _go(db, EXISTING)
    assert w.calls[0]["force"] is False and w.calls[0]["llm"] is None and w.make_llm_calls == 0
    assert w.writes == [] and st.already_ok == 1 and st.ai_rows == 0
    assert db.stored()["desc_fingerprint"] == FP_A and db.stored()["desc_outcome"] == "unchanged_ok"


def test_d_no_decision_yet_and_text_broken_is_rewritten(monkeypatch, on):
    db = FakeDB(); db.add_row(1, None)
    db.put_stored(1, TEXT_A)
    w = World(monkeypatch, db, assess_value="missing")
    st = _go(db, EXISTING)
    assert w.calls[0]["force"] is False and w.calls[0]["llm"] is not None
    assert st.broken_rewritten == 1 and st.ai_rows == 1 and st.entries[0]["kind"] == "broken"


@pytest.mark.parametrize("outcome", ["flagged:wrong_date", "queued:changed"])
def test_d_flagged_or_queued_rows_are_forced(monkeypatch, on, outcome):
    db = FakeDB(); db.add_row(1, "an ok-looking text")
    db.put_stored(1, TEXT_A, desc_fp=None, desc_outcome=outcome)
    w = World(monkeypatch, db, assess_value=None)
    st = _go(db, EXISTING)
    assert w.calls[0]["force"] is True and st.broken_rewritten == 1


def test_flagged_is_never_unchanged_even_if_fingerprints_match(monkeypatch, on):
    db = FakeDB(); db.add_row(1, "x")
    db.put_stored(1, TEXT_A, desc_fp=FP_A, desc_outcome="flagged:date_mismatch")
    w = World(monkeypatch, db)
    st = _go(db, EXISTING)
    assert w.calls and w.calls[0]["force"] is True and st.unchanged == 0


def test_e_blank_is_written_as_blanked(monkeypatch, on):
    db = FakeDB(); db.add_row(1, "cookie text")
    w = World(monkeypatch, db, result=RewriteResult("blank", None, "blank:hard_junk:no_usable_text",
                                                    code="no_usable_text", calls=0))
    st = _go(db, EXISTING)
    wr = w.writes[0]
    assert wr["new"] is None and wr["quality"] == "blanked" and wr["old"] == "cookie text"
    # a blank by a failure code is a failed attempt (FV-D): 'left:<code>' at the fingerprint, attempts 1
    assert st.blanked == 1 and db.stored()["desc_outcome"] == "left:no_usable_text" and db.stored()["desc_attempts"] == 1


@pytest.mark.parametrize("code", ["timeout", "empty_answer", "rate_limited", "llm_error", "fetch_failed"])
def test_e_transient_failure_is_recorded_as_a_failed_attempt(monkeypatch, on, code):
    db = FakeDB(); db.add_row(1, None)
    w = World(monkeypatch, db, result=RewriteResult("left", None, f"left:{code}", code=code, calls=1, seconds=45.0))
    st = _go(db, None)
    assert w.writes == [] and st.left[code] == 1 and st.new_failed == 1
    # FV-D: recorded at the CURRENT fingerprint with attempts 1 (retried after the cooldown, up to 3 tries) - not fp None
    assert db.stored()["desc_fingerprint"] == FP_A and db.stored()["desc_outcome"] == f"left:{code}:forced"   # a new event is a forced attempt (FV-E2)
    assert db.stored()["desc_attempts"] == 1 and db.stored()["desc_decided_at"]
    assert st.ai_seconds == 45.0


def test_e_non_transient_failure_is_decided_at_the_fingerprint(monkeypatch, on):
    db = FakeDB(); db.add_row(1, "kept")
    db.put_stored(1, TEXT_B, desc_fp=FP_A, desc_outcome="rewritten")
    w = World(monkeypatch, db, page=PageResult("ok", TEXT_B, "u", "scrape"),
              result=RewriteResult("left", None, "kept:validation_failed", code="rejected_by_check", calls=2))
    st = _go(db, EXISTING)
    assert w.writes == [] and st.left["rejected_by_check"] == 1 and st.changed_rewritten == 0
    assert db.stored()["desc_fingerprint"] == FP_B and db.stored()["desc_outcome"] == "left:rejected_by_check:forced"   # a page change is a forced attempt (FV-E2)
    assert db.stored()["desc_attempts"] == 1          # the page moved (FP_A -> FP_B): the count restarts at 1


def test_e_a_lost_compare_and_swap_is_not_counted_as_written(monkeypatch, on):
    db = FakeDB(); db.add_row(1, None)
    w = World(monkeypatch, db)
    monkeypatch.setattr(ds, "write_with_backup", lambda *a, **k: False)
    st = _go(db, None)
    assert st.new_written == 0 and st.new_failed == 1 and st.left["write_failed"] == 1
    assert db.stored().get("desc_fingerprint") is None and db.stored().get("desc_outcome") is None


def test_f_cap_queues_the_rest(monkeypatch, on):
    monkeypatch.setenv("DESCRIPTION_SCRAPE_MAX_AI", "2")
    db = FakeDB()
    for i in (1, 2, 3):
        db.add_row(i, None)
    w = World(monkeypatch, db)
    st = ds.new_stats()
    for i in (1, 2, 3):
        _go(db, None, stats=st, cid=i)
    assert [c["id"] for c in w.calls] == [1, 2] and st.new_written == 2 and st.queued == 1
    assert db.stored(3)["desc_outcome"] == "queued:new" and db.stored(3)["desc_fingerprint"] is None
    assert db.stored(3)["main_text"] == TEXT_A                      # the page text is stored all the same


def test_f_rows_that_need_no_ai_do_not_use_the_cap(monkeypatch, on):
    monkeypatch.setenv("DESCRIPTION_SCRAPE_MAX_AI", "1")
    db = FakeDB()
    for i in (1, 2, 3):
        db.add_row(i, "good")
        db.put_stored(i, TEXT_A)
    w = World(monkeypatch, db, assess_value=None, result=RewriteResult("unchanged_ok", None, "already_ok"))
    st = ds.new_stats()
    for i in (1, 2, 3):
        _go(db, EXISTING, stats=st, cid=i)
    assert st.already_ok == 3 and st.queued == 0 and st.ai_rows == 0


def test_g_unreadable_page_never_reaches_the_ai_and_keeps_the_stored_decision(monkeypatch, on):
    db = FakeDB(); db.add_row(1, "accurate text")
    db.put_stored(1, TEXT_A, desc_fp=FP_A, desc_outcome="rewritten")
    w = World(monkeypatch, db, page=PageResult("refused", None, "https://x/e", "scrape", "other_event"),
              result=RewriteResult("unchanged_ok", None, "already_ok:page_refused", code=None))
    st = _go(db, EXISTING)
    assert w.calls[0]["force"] is False and w.calls[0]["llm"] is None and w.writes == []
    assert st.page_failed == 1 and st.already_ok == 1 and st.ai_calls == 0
    s = db.stored()
    assert s["desc_fingerprint"] == FP_A and s["desc_outcome"] == "rewritten"      # decision untouched
    assert s["main_text"] == TEXT_A and s["outcome"] == "refused"                   # last good text kept


def test_g_unreadable_page_blanks_hard_junk_only(monkeypatch, on):
    db = FakeDB(); db.add_row(1, "We use cookies")
    w = World(monkeypatch, db, page=PageResult("fetch_failed", None, "u", "scrape", "x"),
              result=RewriteResult("blank", None, "blank:hard_junk:fetch_failed", code="fetch_failed"))
    st = _go(db, None)
    assert w.writes[0]["new"] is None and st.blanked == 1 and w.calls[0]["llm"] is None


def test_g_unreadable_new_event_counts_as_failed(monkeypatch, on):
    db = FakeDB(); db.add_row(1, None)
    w = World(monkeypatch, db, page=PageResult("no_usable_text", None, "u", "scrape", "x"),
              result=RewriteResult("left", None, "left:no_usable_text", code="no_usable_text"))
    st = _go(db, None)
    assert st.new_failed == 1 and st.left["no_usable_text"] == 1 and w.writes == [] and st.new_written == 0


# ---------------------------------------------------------------- never raises
@pytest.mark.parametrize("where", ["page_for_scrape", "process_row", "write_with_backup", "save_page", "client"])
def test_an_exception_never_escapes(monkeypatch, on, where):
    db = FakeDB(); db.add_row(1, None)
    World(monkeypatch, db)
    def boom(*a, **k): raise RuntimeError("boom")
    if where == "client":
        db.fail = True
    else:
        monkeypatch.setattr(ds, where, boom)
    ds.on_detail(1, cleaned={}, existing=None, html="<html/>", url="u", source=SOURCE, prices=None,
                 stats=ds.new_stats(), client=db)


def test_a_slow_or_failing_llm_build_never_escapes(monkeypatch, on):
    db = FakeDB(); db.add_row(1, None)
    World(monkeypatch, db)
    monkeypatch.setattr(ds, "make_llm", lambda: (_ for _ in ()).throw(RuntimeError("no key")))
    st = _go(db, None)
    assert st.new_written == 0 and db.stored() is not None          # page stored; nothing escaped


def test_import_failure_disables_quietly(monkeypatch, on):
    monkeypatch.setattr(ds, "_IMPORT_ERROR", "ImportError: x")
    db = FakeDB(); db.fail = True
    st = _go(db, None)
    assert st.page_stored == 0


# ---------------------------------------------------------------- counters and report
def test_report_line_and_json_file(monkeypatch, on, tmp_path, caplog):
    path = tmp_path / "rep.jsonl"
    monkeypatch.setenv("DESCRIPTION_SCRAPE_REPORT", str(path))
    db = FakeDB(); db.add_row(1, None)
    World(monkeypatch, db, result=RewriteResult("left", None, "left:timeout", code="timeout", calls=1,
                                                tokens=10, seconds=1.5))
    st = _go(db, None)
    st.fast_skipped = 4
    import logging
    with caplog.at_level(logging.INFO, logger=ds.logger.name):
        ds.report(st, 9)
    line = next(r.getMessage() for r in caplog.records if r.getMessage().startswith("descriptions source=9:"))
    for frag in ("new_written=0", "new_failed=1", "changed_rewritten=0", "broken_rewritten=0", "unchanged=0",
                 "already_ok=0", "blanked=0", "left=timeout:1", "queued=0", "fast_skipped=4", "page_stored=1",
                 "page_failed=0", "ai_calls=1", "ai_tokens=10", "ai_seconds=1.5"):
        assert frag in line, frag
    rec = json.loads(path.read_text().splitlines()[0])
    assert rec["source_id"] == 9 and rec["left"] == {"timeout": 1} and rec["fast_skipped"] == 4
    row = rec["rows"][0]
    assert set(row) == {"id", "title", "kind", "action", "code", "calls", "tokens", "seconds",
                        "had_description_before", "has_description_after"}
    ds.report(st, 9)
    assert len(path.read_text().splitlines()) == 2                  # appended, one line per call


def test_report_is_silent_when_the_page_store_is_off(monkeypatch, caplog):
    monkeypatch.setenv("DESCRIPTION_PAGE_STORE", "0")
    st = ds.new_stats(); st.fast_skipped = 3
    import logging
    with caplog.at_level(logging.INFO, logger=ds.logger.name):
        ds.report(st, 9)
    assert not [r for r in caplog.records if "descriptions source" in r.getMessage()]


def test_report_failure_never_raises(monkeypatch):
    monkeypatch.setenv("DESCRIPTION_SCRAPE_REPORT", "/nonexistent-dir/x/y.jsonl")
    st = ds.new_stats(); st.active = True
    ds.report(st, 9)


def test_prices_from_tiers():
    assert ds.prices_from_tiers([{"price_gbp": "12.5"}, {"price_gbp": None}, {}]) == [12.5]
    assert ds.prices_from_tiers([]) is None and ds.prices_from_tiers(None) is None


# ---------------------------------------------------------------- scraper.py wiring
TODAY = date.today()


class _Ext:
    pass


class _Agent:
    def __init__(self, shells, html_by_url):
        self.extractor, self._shells, self._html = _Ext(), shells, html_by_url
        self.browser = type("B", (), {"challenged_count": 0})()
        self.detailed = 0

    def open_browser(self): pass
    def close_browser(self): pass
    def list_shells(self): return self._shells

    def extract_detail_for_shell(self, shell):
        self.detailed += 1
        d = {"conference_name": shell["title"], "start_date": (TODAY + timedelta(days=30)).isoformat(),
             "end_date": (TODAY + timedelta(days=31)).isoformat(), "event_type": "conference",
             "description": "x" * 60, "specialty": "Cardiology", "event_format": "in_person",
             "venue_name": "V", "city": "Leeds", "organiser_url": shell["booking_url"],
             "_page_html": self._html[shell["booking_url"]], "_page_url": shell["booking_url"]}
        return d


def _scrape(monkeypatch, existing, html, *, shell=None, seen=None, hook=None):
    shell = shell or {"title": "Heart Congress", "booking_url": "https://x/e"}
    seen = seen if seen is not None else {}
    agent = _Agent([shell], {shell["booking_url"]: html})
    monkeypatch.setattr(scraper_mod, "AgentLoop", lambda src: agent)
    monkeypatch.setattr(scraper_mod, "get_conference_by_source_url", lambda u: existing)
    monkeypatch.setattr(scraper_mod, "update_conference", lambda i, ch: seen.setdefault("updates", []).append(ch))
    def ins(d):
        seen.setdefault("inserted", []).append(dict(d))
        return 77
    monkeypatch.setattr(scraper_mod, "insert_conference", ins)
    monkeypatch.setattr(scraper_mod, "bump_last_seen", lambda i: seen.setdefault("bumped", []).append(i))
    monkeypatch.setattr(scraper_mod, "delete_pricing_tiers", lambda i: None)
    monkeypatch.setattr(scraper_mod, "insert_pricing_tiers", lambda i, t: None)
    monkeypatch.setattr(scraper_mod.http_fetch, "reset_blocks", lambda: None)
    real_validate = scraper_mod.validate_conference
    def spy_validate(d):
        seen.setdefault("validated", []).append(dict(d))
        return real_validate(d)
    monkeypatch.setattr(scraper_mod, "validate_conference", spy_validate)
    if hook is not None:
        monkeypatch.setattr(scraper_mod.description_scrape, "on_detail", hook)
    return scraper_mod.scrape_source(dict(SOURCE)), seen, agent


SUMMARY_KEYS = {"source_id", "run_started_at", "run_ended_at", "status", "conferences_found",
                "conferences_inserted", "conferences_updated", "errors_encountered", "error_details"}


def test_scraper_pops_the_page_before_validation_and_keeps_summary_keys(monkeypatch):
    got = []
    summary, seen, _ = _scrape(monkeypatch, None, "<html>one</html>", hook=lambda cid, **kw: got.append((cid, kw)))
    assert set(summary) == SUMMARY_KEYS and summary["status"] == "success"
    assert all("_page_html" not in d and "_page_url" not in d for d in seen["validated"])
    assert all("_page_html" not in d and "_page_url" not in d for d in seen["inserted"])
    cid, kw = got[0]
    assert cid == 77 and kw["html"] == "<html>one</html>" and kw["url"] == "https://x/e"
    assert kw["existing"] is None and kw["source"]["id"] == 9 and isinstance(kw["stats"], ds.DescriptionStats)
    assert kw["cleaned"]["conference_name"] == "Heart Congress"


def test_scraper_passes_the_existing_row_and_survives_a_failing_hook(monkeypatch):
    existing = {"id": 5, "listing_hash": "stale", "event_format": "in_person", "venue_name": "V", "city": "Leeds",
                "pricing_tiers": [{"id": 1}], "description": "d"}
    def boom(*a, **k): raise RuntimeError("hook exploded")
    # on_detail itself never raises; the scraper must still be safe if a replacement did
    summary, seen, _ = _scrape(monkeypatch, existing, "<html>x</html>", hook=boom)
    assert set(summary) == SUMMARY_KEYS
    assert summary["conferences_updated"] == 1 and summary["errors_encountered"] == 1   # counted like any DB error


def test_scraper_counts_fast_skips_and_logs_one_line(monkeypatch, caplog):
    import logging
    shell = {"title": "Heart Congress", "booking_url": "https://x/e"}
    existing = {"id": 5, "listing_hash": scraper_mod._compute_listing_hash(shell), "event_format": "in_person",
                "venue_name": "V", "city": "Leeds"}
    with caplog.at_level(logging.INFO):
        summary, seen, agent = _scrape(monkeypatch, existing, "<html/>", shell=shell)
    assert agent.detailed == 0 and seen["bumped"] == [5]
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("descriptions source=9:")]
    assert len(lines) == 1 and "fast_skipped=1" in lines[0] and "page_stored=0" in lines[0]
    assert set(summary) == SUMMARY_KEYS


def test_offline_scrape_new_changed_unchanged_skipped(monkeypatch, tmp_path):
    """The whole flow with a fake agent and a fake database, four runs of one source:
    new -> written at first scrape; listing unchanged -> fast skip; listing changed, page same -> unchanged (no AI);
    page changed -> rewritten."""
    monkeypatch.setenv("DESCRIPTION_AT_SCRAPE", "1")
    rep = tmp_path / "r.jsonl"
    monkeypatch.setenv("DESCRIPTION_SCRAPE_REPORT", str(rep))
    db = FakeDB()
    monkeypatch.setattr(ds, "_default_client", lambda: db)
    texts = {"<html>A</html>": TEXT_A, "<html>B</html>": TEXT_B}
    monkeypatch.setattr(ds, "page_for_scrape",
                        lambda row, url, html, source=None: PageResult("ok", texts[html], url, "scrape"))
    n_ai = []

    def fake_process(row, *, page=None, llm=None, prices=None, force=False, source=None, **_k):
        if not force and (row.get("description") or "").strip():
            return RewriteResult("unchanged_ok", None, "already_ok")
        n_ai.append(row["id"])
        return RewriteResult("rewritten", f"Brief for run {len(n_ai)}.", "rewritten_from:x", calls=1, tokens=100,
                             seconds=1.0)

    def fake_write(client, cid, *, old_text, new_text, new_quality, run_id, reason):
        for r in db.t["conferences"]:
            if r["id"] == cid:
                r["description"] = new_text
        return True

    monkeypatch.setattr(ds, "process_row", fake_process)
    monkeypatch.setattr(ds, "write_with_backup", fake_write)
    monkeypatch.setattr(ds, "assess", lambda row, text, prices=None: None if row.get("description") else "missing")
    monkeypatch.setattr(ds, "make_llm", lambda: (lambda p: None))
    shell = {"title": "Heart Congress", "booking_url": "https://x/e"}

    db.add_row(77, None)                                    # what insert_conference "created"
    s1, _, _ = _scrape(monkeypatch, None, "<html>A</html>", shell=shell)
    assert n_ai == [77] and db.t["conferences"][0]["description"] == "Brief for run 1."
    assert db.stored(77)["desc_outcome"] == "rewritten" and db.stored(77)["desc_fingerprint"] == FP_A

    h = scraper_mod._compute_listing_hash(shell)
    ex = lambda hh: {"id": 77, "listing_hash": hh, "event_format": "in_person", "venue_name": "V", "city": "Leeds",
                     "pricing_tiers": [{"id": 1}], "description": "Brief for run 1."}
    _scrape(monkeypatch, ex(h), "<html>A</html>", shell=shell)                      # fast skip: nothing detailed
    _scrape(monkeypatch, ex("stale"), "<html>A</html>", shell=shell)                # detailed, same page
    assert n_ai == [77]                                                             # still one AI row in total
    _scrape(monkeypatch, ex("stale"), "<html>B</html>", shell=shell)                # page changed
    assert n_ai == [77, 77] and db.t["conferences"][0]["description"] == "Brief for run 2."
    assert db.stored(77)["desc_fingerprint"] == FP_B

    runs = [json.loads(x) for x in rep.read_text().splitlines()]
    assert len(runs) == 4
    assert (runs[0]["new_written"], runs[0]["ai_calls"]) == (1, 1)
    assert (runs[1]["fast_skipped"], runs[1]["ai_calls"], runs[1]["page_stored"]) == (1, 0, 0)
    assert (runs[2]["unchanged"], runs[2]["ai_calls"], runs[2]["page_stored"]) == (1, 0, 1)
    assert (runs[3]["changed_rewritten"], runs[3]["ai_calls"]) == (1, 1)


# ================================================================ FV-B (round C review fixes)
# ---- H2: rows coded blanked_wrong_info are never refilled
def test_h2_blanked_wrong_info_row_is_not_refilled_but_the_page_is_stored(monkeypatch, on):
    db = FakeDB(); db.add_row(1, None, description_quality="blanked_wrong_info")
    w = World(monkeypatch, db)
    st = _go(db, EXISTING)
    assert w.calls == [] and w.writes == [] and w.make_llm_calls == 0
    assert db.stored()["main_text"] == TEXT_A and st.page_stored == 1
    assert st.protected == 1 and st.ai_calls == 0 and st.new_written == st.broken_rewritten == 0
    assert db.stored().get("desc_outcome") is None
    assert st.entries[0]["action"] == "protected"


def test_h2_new_event_with_that_code_is_not_written_either(monkeypatch, on):
    db = FakeDB(); db.add_row(1, None, description_quality="blanked_wrong_info")
    w = World(monkeypatch, db)
    st = _go(db, None)
    assert w.calls == [] and w.writes == [] and st.protected == 1


# ---- M1: a transient code is never remembered, not even after a blank
@pytest.mark.parametrize("code", ["timeout", "empty_answer", "rate_limited", "llm_error", "fetch_failed"])
def test_m1_blank_with_a_transient_code_is_a_failed_attempt(monkeypatch, on, code):
    db = FakeDB(); db.add_row(1, "We use cookies to give you the best experience")
    w = World(monkeypatch, db, result=RewriteResult("blank", None, f"blank:hard_junk:{code}", code=code, calls=1))
    st = _go(db, EXISTING)
    assert w.writes[0]["new"] is None and w.writes[0]["quality"] == "blanked"        # the junk itself is still blanked
    assert st.blanked == 1
    assert db.stored()["desc_fingerprint"] == FP_A and db.stored()["desc_outcome"] == f"left:{code}" and db.stored()["desc_attempts"] == 1


def test_m1_blank_with_a_hard_code_is_a_failed_attempt_at_the_fingerprint(monkeypatch, on):
    db = FakeDB(); db.add_row(1, "We use cookies")
    World(monkeypatch, db, result=RewriteResult("blank", None, "blank:hard_junk:no_usable_text", code="no_usable_text"))
    _go(db, EXISTING)
    assert db.stored()["desc_fingerprint"] == FP_A and db.stored()["desc_outcome"] == "left:no_usable_text"


def test_m1_blank_with_no_failure_code_is_a_decision(monkeypatch, on):
    db = FakeDB(); db.add_row(1, "We use cookies")
    db.put_stored(1, TEXT_A, desc_fp=FP_A, desc_outcome="left:timeout", attempts=2, decided_at="2020-01-01T00:00:00+00:00")
    World(monkeypatch, db, result=RewriteResult("blank", None, "blank:junk"))
    _go(db, EXISTING)
    assert db.stored()["desc_outcome"] == "blank" and db.stored()["desc_attempts"] == 0


def test_m1_unreadable_page_blank_with_a_transient_code_is_a_failed_attempt(monkeypatch, on):
    db = FakeDB(); db.add_row(1, "We use cookies")
    db.put_stored(1, TEXT_A, desc_fp=FP_A, desc_outcome="rewritten")
    World(monkeypatch, db, page=PageResult("fetch_failed", None, "u", "scrape", "x"),
          result=RewriteResult("blank", None, "blank:hard_junk:fetch_failed", code="fetch_failed"))
    _go(db, EXISTING)
    # the page could not be read now: the stored fingerprint is kept, the attempt is counted
    assert db.stored()["desc_fingerprint"] == FP_A and db.stored()["desc_outcome"] == "left:fetch_failed"
    assert db.stored()["desc_attempts"] == 1


# ---- parallel paths: the SAME rows through description_scrape and description_batch.decide / marking
PARITY = [
    # id, stored text, desc_fp, desc_outcome, row description, result
    ("check_rewrite", TEXT_A, None, None, None, RewriteResult("rewritten", "A fresh brief of it.", "r", calls=1)),
    ("page_changed", TEXT_B, FP_A, "rewritten", "an old text", RewriteResult("rewritten", "A fresh brief of it.", "r", calls=1)),
    ("remembered", TEXT_A, FP_A, "rewritten", "fine", RewriteResult("rewritten", "never used", "r", calls=1)),
    ("flagged", TEXT_A, None, "flagged:date", "ok looking", RewriteResult("rewritten", "A fresh brief of it.", "r", calls=1)),
    ("flagged_same_fp", TEXT_A, FP_A, "flagged:date", "ok looking", RewriteResult("rewritten", "A fresh brief of it.", "r", calls=1)),
    ("queued", TEXT_A, None, "queued:new", "ok looking", RewriteResult("rewritten", "A fresh brief of it.", "r", calls=1)),
    ("blank_hard", TEXT_A, FP_A, "left", "cookie junk", RewriteResult("blank", None, "blank:hard_junk:no_usable_text", code="no_usable_text")),
    ("blank_transient", TEXT_B, FP_A, "rewritten", "cookie junk", RewriteResult("blank", None, "blank:hard_junk:timeout", code="timeout")),
    ("left_transient", TEXT_B, FP_A, "rewritten", "kept", RewriteResult("left", None, "left:empty_answer", code="empty_answer", calls=1)),
    ("left_hard", TEXT_B, FP_A, "rewritten", "kept", RewriteResult("left", None, "kept:validation_failed", code="rejected_by_check", calls=2)),
    ("unchanged_ok", TEXT_B, FP_A, "rewritten", "kept", RewriteResult("unchanged_ok", None, "already_ok")),
]


def _snapshot(db, calls, writes):
    s = db.stored(1)
    return {"forced": [c["force"] for c in calls], "writes": [(w["new"], w["quality"]) for w in writes],
            "desc_fp": s.get("desc_fingerprint"), "desc_outcome": s.get("desc_outcome")}


@pytest.mark.parametrize("case", PARITY, ids=[c[0] for c in PARITY])
def test_scrape_policy_and_batch_decide_agree(monkeypatch, case):
    import description_batch as B
    _name, text, desc_fp, outcome, desc, result = case
    monkeypatch.setenv("DESCRIPTION_AT_SCRAPE", "1")

    def make_db():
        db = FakeDB(); db.add_row(1, desc, description_quality=None)
        db.put_stored(1, text, desc_fp=desc_fp, desc_outcome=outcome)
        return db

    # -- scrape path
    db1 = make_db()
    w = World(monkeypatch, db1, result=result, page=PageResult("ok", text, "https://x/e", "scrape"))
    _go(db1, {"id": 1, "description": desc})
    scrape = _snapshot(db1, w.calls, w.writes)

    # -- batch path (same stored row, same fake process / writer)
    db2 = make_db()
    calls, writes = [], []

    def process(row, *, page=None, llm=None, prices=None, force=False, source=None, **_k):
        calls.append({"force": force})
        return result

    def writer(client, cid, *, old_text, new_text, new_quality, run_id, reason):
        writes.append({"new": new_text, "quality": new_quality})
        return True

    row = dict(next(r for r in db2.t["conferences"]))
    B.run_batch(db2, [row], sources={9: SOURCE}, apply=True, run_id="t", llm=lambda p: None, process=process,
                writer=writer, page_getter=lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not read")))
    batch = _snapshot(db2, calls, writes)
    assert scrape == batch


# ---- M3: time budget + circuit breaker for the scrape-time AI
def _rows(db, n):
    for i in range(1, n + 1):
        db.add_row(i, None)


def test_m3_time_budget_queues_the_rest(monkeypatch, on):
    monkeypatch.setenv("DESCRIPTION_SCRAPE_MAX_SECONDS", "5")
    db = FakeDB(); _rows(db, 3)
    w = World(monkeypatch, db, result=RewriteResult("rewritten", "A fresh brief of it.", "r", calls=1, tokens=10, seconds=3.0))
    st = ds.new_stats()
    for i in (1, 2, 3):
        _go(db, None, stats=st, cid=i)
    assert [c["id"] for c in w.calls] == [1, 2]                  # 3 s + 3 s >= 5 s: the third row is not sent
    assert st.queued == 1 and db.stored(3)["desc_outcome"] == "queued:new" and db.stored(3)["desc_fingerprint"] is None
    assert db.stored(3)["main_text"] == TEXT_A


def test_m3_default_budget_is_600_seconds(monkeypatch):
    monkeypatch.delenv("DESCRIPTION_SCRAPE_MAX_SECONDS", raising=False)
    assert ds.max_seconds() == 600.0
    monkeypatch.setenv("DESCRIPTION_SCRAPE_MAX_SECONDS", "junk")
    assert ds.max_seconds() == 600.0


def test_m3_three_transient_failures_in_a_row_stop_the_ai(monkeypatch, on):
    db = FakeDB(); _rows(db, 6)
    w = World(monkeypatch, db, result=RewriteResult("left", None, "left:timeout", code="timeout", calls=1, seconds=45.0))
    st = ds.new_stats()
    for i in range(1, 7):
        _go(db, None, stats=st, cid=i)
    assert [c["id"] for c in w.calls] == [1, 2, 3]
    assert st.queued == 3 and all(db.stored(i)["desc_outcome"] == "queued:new" for i in (4, 5, 6))
    assert all(db.stored(i)["desc_fingerprint"] is None for i in (4, 5, 6))
    assert st.ai_stop == "breaker"


def test_m3_a_success_resets_the_breaker(monkeypatch, on):
    db = FakeDB(); _rows(db, 8)
    bad = RewriteResult("left", None, "left:timeout", code="timeout", calls=1, seconds=1.0)
    good = RewriteResult("rewritten", "A fresh brief of it.", "r", calls=1, seconds=1.0)
    seq = {1: bad, 2: bad, 3: good, 4: bad, 5: bad, 6: good, 7: bad, 8: bad}
    w = World(monkeypatch, db, result=lambda row, force: seq[row["id"]])
    st = ds.new_stats()
    for i in range(1, 9):
        _go(db, None, stats=st, cid=i)
    assert len(w.calls) == 8 and st.queued == 0 and st.ai_stop is None


def test_m3_queued_rows_are_due_again_next_run(monkeypatch, on):
    db = FakeDB(); db.add_row(1, "an ok-looking text")
    db.put_stored(1, TEXT_A, desc_fp=None, desc_outcome="queued:new")
    w = World(monkeypatch, db, assess_value=None)
    _go(db, EXISTING)
    assert w.calls[0]["force"] is True


# ---- M6: first scrape read after a non-scrape read re-anchors the fingerprint, no AI
def test_m6_first_scrape_read_after_a_trial_read_reanchors(monkeypatch, on):
    db = FakeDB(); db.add_row(1, "a good trial text")
    db.put_stored(1, TEXT_A, desc_fp=FP_A, desc_outcome="rewritten")
    db.stored(1)["how"] = "httpx"                                  # the trial read it with httpx
    w = World(monkeypatch, db, page=PageResult("ok", TEXT_B, "https://x/e", "scrape"))
    st = _go(db, EXISTING)
    assert w.calls == [] and w.writes == [] and st.ai_calls == 0
    s = db.stored(1)
    assert s["desc_fingerprint"] == FP_B and s["desc_outcome"] == "rewritten"      # outcome kept, fingerprint moved
    assert s["main_text"] == TEXT_B and s["how"] == "scrape"                       # the new text is saved
    assert st.reanchored == 1 and st.changed_rewritten == 0
    assert st.entries[0]["kind"] == "reanchored"


def test_m6_next_scrape_after_the_reanchor_works_normally(monkeypatch, on):
    db = FakeDB(); db.add_row(1, "a good trial text")
    db.put_stored(1, TEXT_B, desc_fp=FP_B, desc_outcome="rewritten")          # how == 'scrape'
    w = World(monkeypatch, db, page=PageResult("ok", TEXT_A, "https://x/e", "scrape"))
    st = _go(db, EXISTING)
    assert w.calls and w.calls[0]["force"] is True and st.changed_rewritten == 1 and st.reanchored == 0


def test_m6_a_row_without_a_decision_is_not_reanchored(monkeypatch, on):
    db = FakeDB(); db.add_row(1, None)
    db.put_stored(1, TEXT_A)                                       # no desc_fingerprint
    db.stored(1)["how"] = "httpx"
    w = World(monkeypatch, db, page=PageResult("ok", TEXT_B, "https://x/e", "scrape"))
    st = _go(db, EXISTING)
    assert st.reanchored == 0 and w.calls


# ---- N3: the re-anchor runs whenever the page is stored, also with DESCRIPTION_AT_SCRAPE off (nightly CI)
def _batch_force_calls(db):
    import description_batch as B
    calls = []

    def process(row, *, page=None, llm=None, prices=None, force=False, source=None, **_k):
        calls.append(force)
        return RewriteResult("unchanged_ok", None, "x")

    row = dict(next(r for r in db.t["conferences"]))
    B.run_batch(db, [row], sources={9: SOURCE}, apply=False, run_id="t", llm=lambda p: None, process=process,
                writer=lambda *a, **k: True, page_getter=lambda *a, **k: None)
    return calls


def test_n3_nightly_store_with_at_scrape_off_reanchors_so_the_batch_remembers(monkeypatch):
    monkeypatch.delenv("DESCRIPTION_AT_SCRAPE", raising=False)
    monkeypatch.setenv("DESCRIPTION_PAGE_STORE", "1")
    db = FakeDB(); db.add_row(1, "a good trial text", description_quality="rewritten")
    db.put_stored(1, TEXT_A, desc_fp=FP_A, desc_outcome="rewritten")
    db.stored(1)["how"] = "httpx"
    w = World(monkeypatch, db, page=PageResult("ok", TEXT_B, "https://x/e", "scrape"))
    st = _go(db, EXISTING)
    s = db.stored(1)
    assert s["how"] == "scrape" and s["fingerprint"] == FP_B
    assert s["desc_fingerprint"] == FP_B and s["desc_outcome"] == "rewritten"
    assert st.reanchored == 1 and w.calls == [] and w.writes == []
    assert _batch_force_calls(db) == []                      # remembered: process() is not called, no force


def test_n3_with_at_scrape_off_a_flagged_row_or_an_undecided_row_is_not_reanchored(monkeypatch):
    for fp, outcome in ((FP_A, "flagged:date_mismatch"), (None, None)):
        db = FakeDB(); db.add_row(1, "x")
        db.put_stored(1, TEXT_A, desc_fp=fp, desc_outcome=outcome)
        db.stored(1)["how"] = "httpx"
        World(monkeypatch, db, page=PageResult("ok", TEXT_B, "https://x/e", "scrape"))
        st = _go(db, EXISTING)
        assert st.reanchored == 0 and db.stored(1)["desc_fingerprint"] == fp


def test_n3_with_at_scrape_off_a_scrape_to_scrape_change_is_left_for_the_batch(monkeypatch):
    db = FakeDB(); db.add_row(1, "x")
    db.put_stored(1, TEXT_A, desc_fp=FP_A, desc_outcome="rewritten")        # how == 'scrape'
    World(monkeypatch, db, page=PageResult("ok", TEXT_B, "https://x/e", "scrape"))
    st = _go(db, EXISTING)
    assert st.reanchored == 0 and db.stored(1)["desc_fingerprint"] == FP_A   # a real page change stays a change
    assert _batch_force_calls(db) == [True]


def test_n3_protected_row_is_not_reanchored_with_at_scrape_off(monkeypatch):
    db = FakeDB(); db.add_row(1, None, description_quality="blanked_wrong_info")
    db.put_stored(1, TEXT_A, desc_fp=FP_A, desc_outcome="rewritten")
    db.stored(1)["how"] = "httpx"
    World(monkeypatch, db, page=PageResult("ok", TEXT_B, "https://x/e", "scrape"))
    st = _go(db, EXISTING)
    assert st.reanchored == 0 and db.stored(1)["desc_fingerprint"] == FP_A


# ---- FC2b (N8a): no unbudgeted model is ever built; assess sees the same text process_row does; 'ai_not_budgeted' queues
def _spy_process(monkeypatch, w, result=None):
    seen = []

    def fake(row, *, page=None, llm=None, prices=None, force=False, source=None, no_ai=False, **_k):
        seen.append({"force": force, "llm": llm, "no_ai": no_ai})
        return result or w.result
    monkeypatch.setattr(ds, "process_row", fake)
    return seen


def test_fc2b_needs_ai_asks_assess_about_the_text_process_row_will_use(monkeypatch, on):
    db = FakeDB(); db.add_row(1, "an existing description")
    w = World(monkeypatch, db, assess_value=None)
    asked = []
    monkeypatch.setattr(ds, "page_text_for_assess", lambda page: "CLAMPED TEXT")
    monkeypatch.setattr(ds, "assess", lambda row, text, prices=None: asked.append(text))
    _spy_process(monkeypatch, w, RewriteResult("unchanged_ok", None, "ok"))
    _go(db, EXISTING)                                    # broken kind (no decision yet), force False -> assess decides
    assert asked == ["CLAMPED TEXT"]


def test_fc2b_a_row_that_needs_no_ai_is_processed_with_no_ai(monkeypatch, on):
    db = FakeDB(); db.add_row(1, "an existing description")
    w = World(monkeypatch, db, assess_value=None)       # text passes the code check
    seen = _spy_process(monkeypatch, w, RewriteResult("unchanged_ok", None, "ok"))
    _go(db, EXISTING)
    assert seen == [{"force": False, "llm": None, "no_ai": True}]


def test_fc2b_a_row_that_needs_the_ai_is_not_marked_no_ai(monkeypatch, on):
    db = FakeDB(); db.add_row(1, None)
    w = World(monkeypatch, db)
    seen = _spy_process(monkeypatch, w)
    _go(db, None)
    assert seen[0]["no_ai"] is False and seen[0]["llm"] is not None


def test_fc2b_an_unreadable_page_is_processed_with_no_ai(monkeypatch, on):
    db = FakeDB(); db.add_row(1, "an existing description")
    w = World(monkeypatch, db, page=PageResult("fetch_failed", None, "https://x/e", "scrape"))
    seen = _spy_process(monkeypatch, w, RewriteResult("unchanged_ok", None, "ok"))
    _go(db, EXISTING)
    assert seen and seen[0]["no_ai"] is True and seen[0]["llm"] is None


@pytest.mark.parametrize("action,new_text", [("left", None), ("blank", None)])
def test_fc2b_ai_not_budgeted_is_queued_for_the_next_run(monkeypatch, on, action, new_text):
    db = FakeDB(); db.add_row(1, "junk or stub text")
    db.put_stored(1, TEXT_A, desc_fp=FP_A, desc_outcome="rewritten")
    w = World(monkeypatch, db, page=PageResult("ok", TEXT_B, "https://x/e", "scrape"),
              result=RewriteResult(action, new_text, f"{action}:ai_not_budgeted", code="ai_not_budgeted"))
    st = _go(db, EXISTING)
    s = db.stored(1)
    assert s["desc_fingerprint"] is None and s["desc_outcome"] == "queued:changed"
    assert st.queued == 1 and st.left.get("ai_not_budgeted", 0) == 0 and st.new_failed == 0
    assert st.entries[-1]["action"] == "queued"
    assert (w.writes != []) == (action == "blank")      # hard junk is still blanked; nothing else is written


# ---- FV-D: the owner's retry rule for failed attempts (shared with description_batch and the nightly fill)
from datetime import datetime, timezone  # noqa: E402


def _ago(hours):
    return (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()


def _failing(code="timeout"):
    return RewriteResult("left", None, f"left:{code}", code=code, calls=1, seconds=1.0)


def test_fvd_scrape_a_failure_is_retried_next_night_not_the_same_night_and_not_after_three_tries(monkeypatch, on):
    db = FakeDB(); db.add_row(1, None)
    w = World(monkeypatch, db, result=_failing())
    st = _go(db, None)                                         # 1st try (a new event)
    assert len(w.calls) == 1 and db.stored()["desc_attempts"] == 1 and db.stored()["desc_fingerprint"] == FP_A
    st = _go(db, EXISTING)                                     # the same night: waiting, no AI
    assert len(w.calls) == 1 and st.waiting == 1 and st.entries[-1]["kind"] == "waiting" and db.stored()["desc_attempts"] == 1
    assert "waiting_for_cooldown=1" in st.line(9)
    for n, expected_calls in ((2, 2), (3, 3)):                 # next nights: the 2nd and 3rd try
        db.stored()["desc_decided_at"] = _ago(21)
        st = _go(db, EXISTING)
        assert len(w.calls) == expected_calls and db.stored()["desc_attempts"] == n and w.calls[-1]["force"] is True   # FV-E2: the first (new event) try was forced
    db.stored()["desc_decided_at"] = _ago(300)
    st = _go(db, EXISTING)                                     # gave up: not retried inside the 14-day interval
    assert len(w.calls) == 3 and st.gave_up == 1 and st.entries[-1]["kind"] == "gave_up" and "gave_up=1" in st.line(9)
    assert db.stored()["desc_attempts"] == 3
    # the page changes: due again, the count restarts
    w.page = PageResult("ok", TEXT_B, "https://x/e", "scrape")
    monkeypatch.setattr(ds, "page_for_scrape", lambda row, url, html, source=None: w.page)
    st = _go(db, EXISTING)
    assert len(w.calls) == 4 and w.calls[-1]["force"] is True
    assert db.stored()["desc_attempts"] == 1 and db.stored()["desc_fingerprint"] == FP_B


def test_fvd_scrape_a_success_resets_the_attempts(monkeypatch, on):
    db = FakeDB(); db.add_row(1, None)
    db.put_stored(1, TEXT_A, desc_fp=FP_A, desc_outcome="left:timeout", attempts=2, decided_at=_ago(30))
    World(monkeypatch, db)
    _go(db, EXISTING)
    assert db.stored()["desc_outcome"] == "rewritten" and db.stored()["desc_attempts"] == 0


def test_fvd_scrape_queued_and_unbudgeted_rows_are_not_attempts(monkeypatch, on):
    monkeypatch.setenv("DESCRIPTION_SCRAPE_MAX_AI", "0")                     # cap reached: queued
    db = FakeDB(); db.add_row(1, None)
    db.put_stored(1, TEXT_A, desc_fp=FP_A, desc_outcome="left:timeout", attempts=2, decided_at=_ago(30))
    World(monkeypatch, db)
    st = _go(db, EXISTING)
    assert st.queued == 1 and db.stored()["desc_outcome"] == "queued:broken" and db.stored()["desc_attempts"] == 2
    monkeypatch.delenv("DESCRIPTION_SCRAPE_MAX_AI")
    db2 = FakeDB(); db2.add_row(1, None)
    db2.put_stored(1, TEXT_A, desc_fp=FP_A, desc_outcome="left:timeout", attempts=2, decided_at=_ago(30))
    World(monkeypatch, db2, result=RewriteResult("left", None, "left:ai_not_budgeted", code="ai_not_budgeted"))
    st = _go(db2, EXISTING)
    assert st.queued == 1 and db2.stored()["desc_outcome"] == "queued:broken" and db2.stored()["desc_attempts"] == 2


def test_fvd_scrape_a_legacy_row_with_no_fingerprint_is_due(monkeypatch, on):
    db = FakeDB(); db.add_row(1, None)
    db.put_stored(1, TEXT_A, desc_fp=None, desc_outcome="left:timeout")
    w = World(monkeypatch, db)
    _go(db, EXISTING)
    assert len(w.calls) == 1 and db.stored()["desc_outcome"] == "rewritten"


# ---- FV-D parity: the SAME stored row gets the same due / not-due decision from the scrape hook, the batch and the nightly fill
RETRY_CASES = [
    # name, desc_fp ('same' | 'other' | None), outcome, attempts, hours since the last attempt, due
    ("failed_tonight", "same", "left:timeout", 1, 1, False),
    ("failed_tonight_hard_code", "same", "left:rejected_by_check", 2, 5, False),
    ("failed_last_night", "same", "left:timeout", 1, 21, True),
    ("second_failure_last_night", "same", "left:empty_answer", 2, 30, True),
    ("three_tries", "same", "left:timeout", 3, 30, False),
    ("gave_up_13_days_ago", "same", "left:rejected_by_check", 3, 13 * 24, False),
    ("gave_up_15_days_ago", "same", "left:rejected_by_check", 3, 15 * 24, True),          # FV-E2 F5: 'gave up' is not 'never again'
    ("gave_up_15_days_ago_forced", "same", "left:timeout:forced", 3, 15 * 24, True),
    ("failed_last_night_forced", "same", "left:timeout:forced", 1, 21, True),
    ("failed_tonight_forced", "same", "left:timeout:forced", 1, 1, False),
    ("page_changed_after_three_tries", "other", "left:timeout", 3, 30, True),
    ("page_changed_tonight", "other", "left:timeout", 1, 1, True),
    ("legacy_no_fingerprint", None, "left:llm_error", 0, 30, True),
    ("queued_is_not_an_attempt", "same", "queued:new", 5, 1, True),
]


def _retry_row(db, desc_fp, outcome, attempts, hours):
    fp = {"same": FP_A, "other": FP_B, None: None}[desc_fp]
    db.add_row(1, None, description_quality=None)
    db.put_stored(1, TEXT_A, desc_fp=fp, desc_outcome=outcome, attempts=attempts, decided_at=_ago(hours))


@pytest.mark.parametrize("case", RETRY_CASES, ids=[c[0] for c in RETRY_CASES])
def test_fvd_scrape_batch_and_fill_agree_on_who_is_due(monkeypatch, case):
    import description_batch as B
    import description_rewrite as DR
    import test_remediator_description as TR
    _name, desc_fp, outcome, attempts, hours, due = case
    monkeypatch.setenv("DESCRIPTION_AT_SCRAPE", "1")
    TR._F.reset_fill_counts()
    result = _failing()

    db1 = FakeDB(); _retry_row(db1, desc_fp, outcome, attempts, hours)               # scrape hook
    w = World(monkeypatch, db1, result=result, page=PageResult("ok", TEXT_A, "https://x/e", "scrape"))
    _go(db1, {"id": 1, "description": None})
    scrape_due = bool(w.calls)

    db2 = FakeDB(); _retry_row(db2, desc_fp, outcome, attempts, hours)               # batch
    calls = []

    def process(row, *, page=None, llm=None, prices=None, force=False, source=None, **_k):
        calls.append(force)
        return result
    B.run_batch(db2, [dict(db2.t["conferences"][0])], sources={9: SOURCE}, apply=True, run_id="t", llm=lambda p: None,
                process=process, writer=lambda *a, **k: True,
                page_getter=lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not read")))
    batch_due = bool(calls)

    sp = store.StoredPage(conference_id=1, url="https://x/e", how="scrape", outcome="ok", main_text=TEXT_A, fingerprint=FP_A,   # fill
                          desc_fingerprint={"same": FP_A, "other": FP_B, None: None}[desc_fp], desc_outcome=outcome,
                          desc_attempts=attempts, desc_decided_at=_ago(hours))
    _, seen, _, _, _, _ = TR._fill(monkeypatch, dict(TR.FILL_ROW), DR.RewriteResult("left", None, "left:timeout", code="timeout"),
                                   store=TR._FillStore(sp))
    fill_due = "row" in seen

    assert scrape_due == batch_due == fill_due == due, (scrape_due, batch_due, fill_due)


# ---- FV-E2 (round C, proof-check wave 3)
import description_backup  # noqa: E402


def test_fve2_f2_an_identical_rewrite_is_recorded_unchanged_ok_and_not_retried_every_night(monkeypatch, on):
    same = "A brief description of the congress on heart failure care."
    db = FakeDB(); db.add_row(1, same)
    db.put_stored(1, TEXT_A, desc_fp=FP_A, desc_outcome="rewritten")
    w = World(monkeypatch, db, result=RewriteResult("rewritten", "  A brief description of the congress\n on heart failure care. ",
                                                    "rewritten_from:page_changed", calls=1, tokens=300, seconds=2.0),
              page=PageResult("ok", TEXT_B, "https://x/e", "scrape"))
    monkeypatch.setattr(ds, "write_with_backup", description_backup.write_with_backup)   # the real writer: old == new -> False
    st = _go(db, {"id": 1, "description": same})
    assert db.stored()["desc_fingerprint"] == FP_B and db.stored()["desc_outcome"] == "unchanged_ok"
    assert db.stored()["desc_attempts"] == 0 and st.left == {} and st.already_ok == 1 and st.new_failed == 0
    assert st.entries[-1]["action"] == "unchanged_ok"
    for _night in range(2):
        st = _go(db, {"id": 1, "description": same})
        assert st.unchanged == 1
    assert len(w.calls) == 1                                                       # ONE AI call, not one every night


def test_fve2_f3_a_failed_forced_rewrite_is_retried_forced(monkeypatch, on):
    db = FakeDB(); db.add_row(1, "Old but code-valid text about the old programme of the congress on heart failure.")
    db.put_stored(1, TEXT_A, desc_fp=FP_A, desc_outcome="rewritten")
    w = World(monkeypatch, db, result=lambda row, force: _failing() if force else RewriteResult("unchanged_ok", None, "already_ok"),
              page=PageResult("ok", TEXT_B, "https://x/e", "scrape"))
    _go(db, {"id": 1, "description": "x"})                                         # page changed -> forced -> timeout
    assert w.calls[-1]["force"] is True and db.stored()["desc_outcome"] == "left:timeout:forced"
    for n in (2, 3):
        db.stored()["desc_decided_at"] = _ago(21)
        _go(db, {"id": 1, "description": "x"})
        assert len(w.calls) == n and w.calls[-1]["force"] is True and db.stored()["desc_attempts"] == n
    db.stored()["desc_decided_at"] = _ago(30)
    st = _go(db, {"id": 1, "description": "x"})                                    # 3 tries: given up, still no unforced 'ok'
    assert len(w.calls) == 3 and st.gave_up == 1 and db.stored()["desc_outcome"] == "left:timeout:forced"


def test_fve2_f3_a_failed_flagged_row_is_retried_forced(monkeypatch, on):
    db = FakeDB(); db.add_row(1, "Old but code-valid text about the old programme of the congress on heart failure.")
    db.put_stored(1, TEXT_A, desc_fp=None, desc_outcome="flagged:date_mismatch")
    w = World(monkeypatch, db, result=lambda row, force: _failing() if force else RewriteResult("unchanged_ok", None, "already_ok"),
              assess_value=None)
    _go(db, {"id": 1, "description": "x"})
    assert w.calls[-1]["force"] is True and db.stored()["desc_outcome"] == "left:timeout:forced"
    db.stored()["desc_decided_at"] = _ago(21)
    _go(db, {"id": 1, "description": "x"})
    assert len(w.calls) == 2 and w.calls[-1]["force"] is True


def test_fve2_f6_queued_rows_appear_in_the_report_entries(monkeypatch, on, caplog):
    monkeypatch.setenv("DESCRIPTION_SCRAPE_MAX_AI", "0")
    db = FakeDB(); db.add_row(1, None)
    World(monkeypatch, db)
    st = _go(db, None)
    assert st.queued == 1 and db.stored()["desc_outcome"] == "queued:new"
    assert [(e["kind"], e["action"], e["tokens"], e["calls"]) for e in st.entries] == [("new", "queued", 0, 0)]
    assert "TypeError" not in caplog.text and "skipped" not in caplog.text


def test_fve2_f10_a_stored_row_that_cannot_be_loaded_is_not_overwritten_this_run(monkeypatch, on):
    db = FakeDB(); db.add_row(1, "an approved trial text that must not be force-rewritten later")
    db.put_stored(1, TEXT_A, desc_fp=FP_A, desc_outcome="rewritten")
    db.t["event_page_text"][0]["how"] = "trial:httpx"                                 # stored by the trial's read path
    w = World(monkeypatch, db, page=PageResult("ok", TEXT_B, "https://x/e", "scrape"))
    real = _Q.execute
    state = {"n": 0}

    def flaky(self):                                                                  # the FIRST select on the page table fails
        if self.name == "event_page_text" and self.op == "select" and state["n"] == 0:
            state["n"] = 1
            raise RuntimeError("db hiccup")
        return real(self)
    monkeypatch.setattr(_Q, "execute", flaky)
    st = _go(db, {"id": 1, "description": "x"})
    s = db.stored()
    assert st.page_failed == 1 and st.page_stored == 0 and w.calls == [] and w.writes == []
    assert s["how"] == "trial:httpx" and s["fingerprint"] == FP_A and s["main_text"] == TEXT_A      # nothing saved


FORCE_CASES = [("left:timeout:forced", True), ("left:timeout", False)]


@pytest.mark.parametrize("outcome, forced", FORCE_CASES, ids=["forced_failure", "unforced_failure"])
def test_fve2_f3_scrape_batch_and_fill_agree_on_whether_the_retry_is_forced(monkeypatch, outcome, forced):
    import description_batch as B
    import description_rewrite as DR
    import test_remediator_description as TR
    monkeypatch.setenv("DESCRIPTION_AT_SCRAPE", "1")
    TR._F.reset_fill_counts()
    result = _failing()

    db1 = FakeDB(); _retry_row(db1, "same", outcome, 1, 30)
    w = World(monkeypatch, db1, result=result, page=PageResult("ok", TEXT_A, "https://x/e", "scrape"))
    _go(db1, {"id": 1, "description": None})
    scrape_force = w.calls[-1]["force"]

    db2 = FakeDB(); _retry_row(db2, "same", outcome, 1, 30)
    forces = []

    def process(row, *, page=None, llm=None, prices=None, force=False, source=None, **_k):
        forces.append(force)
        return result
    B.run_batch(db2, [dict(db2.t["conferences"][0])], sources={9: SOURCE}, apply=True, run_id="t", llm=lambda p: None,
                process=process, writer=lambda *a, **k: True,
                page_getter=lambda *a, **k: (_ for _ in ()).throw(AssertionError("must not read")))
    sp = store.StoredPage(conference_id=1, url="https://x/e", how="scrape", outcome="ok", main_text=TEXT_A, fingerprint=FP_A,
                          desc_fingerprint=FP_A, desc_outcome=outcome, desc_attempts=1, desc_decided_at=_ago(30))
    _, seen, _, _, _, _ = TR._fill(monkeypatch, dict(TR.FILL_ROW), DR.RewriteResult("left", None, "left:timeout", code="timeout"),
                                   store=TR._FillStore(sp))
    assert scrape_force is forced and forces == [forced]
    assert seen["force"] is True                                       # the fill always forces (its rows are empty / stubs)


# ---------------------------------------------------------------- a page shared by several events: the reader's own words
def test_the_readers_own_words_stand_in_for_a_shared_page(monkeypatch):
    from description_pages import PageResult
    said = "This interactive seminar covers depth of anaesthetic monitors in clinical practice, for anaesthetists in training and consultants."
    shared, empty = PageResult("refused", None, "https://x/e", "scrape", "weak:shared_page"), PageResult("no_usable_text", None, "https://x/e", "scrape", "no prose")
    good, barred = PageResult("ok", "page", "https://x/e", "scrape"), PageResult("refused", None, "https://x/e", "scrape", "forbidden_host")
    row = {"id": 1, "source_id": 187}
    got = ds._own_words(shared, row, {"description": said}, None, {})
    assert (got.outcome, got.text, got.how) == ("ok", said, "scrape:own_words")
    assert ds._own_words(empty, row, {}, type("P", (), {"source_text": said}), {}).text == said          # an insert has already put it with the page
    assert ds._own_words(good, row, {"description": said}, None, {}) is good
    assert ds._own_words(barred, row, {"description": said}, None, {}) is barred
    assert ds._own_words(shared, row, {"description": "Too short."}, None, {}) is shared
    assert ds._own_words(shared, {"id": 1, "source_id": 3}, {"description": said}, None, {}) is shared    # other sources: as before
