"""Description fixer must never store site chrome (AUGIS/ESHRE nav-leak, 2026-10-22)."""
import pytest

from remediator.fixers.description import fix_description, _is_clean

AUGIS_HTML = """<html><head><title>Yorkshire Regional Meeting</title></head><body>
<div class="breadcrumb">AUGIS &gt; Events &gt; Event Booking</div>
<ul class="menu"><li>Login</li><li>Become a Member</li><li>Contact Us</li><li>Home</li>
<li>About</li><li>What we do</li><li>Sustainability &amp; Accessibility</li></ul></body></html>"""
AUGIS_TEXT = ("AUGIS > Events > Event Booking Login Become a Member Contact Us Home About "
              "What we do Sustainability & Accessibility News Events Education Research")
ESHRE_HTML = """<html><body><div id="cookie-banner"><p>ESHRE 2027 Cookies ESHRE uses cookies
to improve your browsing experience on its website, as defined in the privacy policy.</p></div>
</body></html>"""
ESHRE_TEXT = ("ESHRE 2027 Cookies ESHRE ® uses cookies to improve your browsing experience "
              "on its website, as defined in the Cookie Policy. Accept all cookies")
GOOD_HTML = """<html><head><meta name="description" content="Short."></head><body>
<nav><a>Home</a> <a>Login</a></nav><main><h1>Spring Urology Meeting</h1>
<p>The Spring Urology Meeting brings together surgeons and trainees to discuss advances in
stone management, reconstructive surgery and robotic techniques. It is aimed at urology consultants, registrars
and specialist nurses, and includes case discussions, a trainee prize session and hands-on workshop sessions.</p>
</main><footer>Privacy Terms</footer></body></html>"""


def _no_llm(_p):
    return None


def test_is_clean_rejects():
    assert not _is_clean("Home About Us News Events Education Research Training Contact Members Area Links Page")
    assert not _is_clean("Short text here.")
    assert not _is_clean("We value your privacy and this website stores data on your device to help us improve it.")


LONG_OK = ("The Spring Urology Meeting brings together surgeons and trainees to discuss advances in stone management, "
           "reconstructive surgery and robotic techniques. It is aimed at urology consultants, registrars and "
           "specialist nurses, and includes case discussions, a trainee prize session and hands-on workshop sessions.")


# ---------------------------------------------------------------- FV-B M5: the nightly fill runs through round C
import description_rewrite as _DR
from description_pages import PageResult as _PR
from remediator.fixers import description as _F


class _FillStore:
    """description_store stand-in recording what the fill saved / decided."""
    def __init__(self, stored=None):
        self.stored, self.saved, self.decided = stored, [], []

    def load(self, client, ids):
        return {i: self.stored for i in ids} if self.stored is not None else {}

    def load_strict(self, client, ids):
        return self.load(client, ids)

    def as_page_result(self, sp):
        import description_store
        return description_store.as_page_result(sp)

    def save_page(self, client, cid, page, previous=None):
        self.saved.append((cid, page.outcome))

    def mark_decided(self, client, cid, **kw):
        self.decided.append((cid, kw))
        return True

    def fingerprint(self, t):
        import description_store
        return description_store.fingerprint(t)


@pytest.fixture(autouse=True)
def _fresh_fill_state(monkeypatch):
    monkeypatch.delenv("DESCRIPTION_FILL_MAX", raising=False)
    monkeypatch.delenv("REMEDIATOR_SAFE_FETCH", raising=False)
    _F.reset_fill_counts()
    monkeypatch.setattr(_F, "_CLIENT", None)
    yield
    _F.reset_fill_counts()


def _stored(text="The Spring Urology Meeting covers stone management and robotic surgery. " * 4):
    import description_store
    return description_store.StoredPage(conference_id=1, url="https://x.org/a", how="scrape", outcome="ok", main_text=text,
                                        fingerprint=description_store.fingerprint(text))


def _fill(monkeypatch, row, result, *, store=None, getter=None, writer_ok=True, llm="LLM", budget=None):
    seen, writes = {}, []
    monkeypatch.setattr(_DR, "process_row", lambda r, **k: seen.update(k, row=r) or result)
    monkeypatch.setattr(_F, "_own_society", lambda r: "SOC")
    monkeypatch.setattr(_F, "_source_budget_left", lambda: budget)
    monkeypatch.setattr(_F, "_tier_prices", lambda c, i: [10.0])
    monkeypatch.setattr(_F, "_LLM", None)
    monkeypatch.setattr(_DR, "make_llm", lambda *a, **k: seen.setdefault("made", []).append(1) or llm)
    pages = []
    store = store or _FillStore(_stored())

    def writer(client, cid, **kw):
        writes.append((cid, kw))
        return writer_ok

    def page_getter(r, *, source=None, browser=None):
        pages.append(source)
        return getter(r) if getter else _PR("ok", "Fresh page prose about the event. " * 10, "https://x.org/a", "httpx")

    llm_call_used = []
    out = _F.fix_description(row, "runner page text", lambda p: llm_call_used.append(p), client=object(), store=store,
                             writer=writer, page_getter=page_getter)
    return out, seen, writes, pages, store, llm_call_used


FILL_ROW = {"id": 1, "conference_name": "Spring Urology Meeting", "description": None, "source_id": 7,
            "source_url": "https://x.org/a"}
REWRITTEN = _DR.RewriteResult("rewritten", "A fresh brief of the meeting.", "rewritten_from:missing", model="m", tokens=300)


def test_m5_fill_writes_only_a_rewritten_text_through_the_backup_writer(monkeypatch):
    out, seen, writes, pages, store, used = _fill(monkeypatch, dict(FILL_ROW), REWRITTEN)
    assert out == (None, None)                                  # the runner has nothing left to patch
    (cid, kw), = writes
    assert cid == 1 and kw["new_text"] == "A fresh brief of the meeting." and kw["new_quality"] == "rewritten"
    assert kw["old_text"] is None and kw["run_id"].startswith("nightly-fill-") and len(kw["run_id"]) == len("nightly-fill-2026-12-06")
    assert store.decided and store.decided[0][0] == 1 and store.decided[0][1]["outcome"] == "rewritten"


def test_m5_uses_the_stored_page_and_does_not_fetch(monkeypatch):
    _, seen, _, pages, store, _ = _fill(monkeypatch, dict(FILL_ROW), REWRITTEN)
    assert pages == [] and store.saved == []
    assert seen["page"].how == "stored:scrape" and seen["force"] is True and seen["prices"] == [10.0]


def test_m5_without_stored_text_the_page_is_read_and_stored(monkeypatch):
    _, seen, _, pages, store, _ = _fill(monkeypatch, dict(FILL_ROW), REWRITTEN, store=_FillStore(None))
    assert len(pages) == 1 and pages[0] == {"id": 7, "society": "SOC"} and store.saved == [(1, "ok")]
    assert seen["page"].how == "httpx"


def test_m5_uses_make_llm_not_the_runners_general_chain(monkeypatch):
    _, seen, _, _, _, used = _fill(monkeypatch, dict(FILL_ROW), REWRITTEN, llm="DESC-LLM")
    assert seen["llm"] == "DESC-LLM" and seen["made"] == [1] and used == []


@pytest.mark.parametrize("res", [
    _DR.RewriteResult("left", None, "left:timeout", code="timeout"),
    _DR.RewriteResult("blank", None, "blank:hard_junk:fetch_failed", code="fetch_failed"),
    _DR.RewriteResult("unchanged_ok", None, "already_ok"),
    _DR.RewriteResult("rewritten", None, "empty"),
])
def test_m5_nothing_else_is_written(monkeypatch, res):
    out, _, writes, _, store, _ = _fill(monkeypatch, dict(FILL_ROW), res)
    assert out == (None, None) and writes == []
    # N5 + FV-D: the decision is recorded at the current page fingerprint (batch rule). A failure (a 'left', or a blank that
    # carries a failure code, transient or not) is 'left:<code>' with attempts 1 - retried by the shared cooldown / 3-tries rule;
    # a success (unchanged_ok) resets the attempts
    (cid, kw), = store.decided
    assert kw["fingerprint"] == _stored().fingerprint and kw["outcome"] != "rewritten"
    if res.action == "unchanged_ok":
        assert kw == {"fingerprint": _stored().fingerprint, "outcome": "unchanged_ok"}      # mark_decided resets attempts to 0
    else:
        assert kw["outcome"].startswith("left:") and kw["attempts"] == 1


def test_m5_a_refused_write_is_not_marked_decided(monkeypatch):
    _, _, writes, _, store, _ = _fill(monkeypatch, dict(FILL_ROW), REWRITTEN, writer_ok=False)
    assert len(writes) == 1 and store.decided == []


def test_m5_protected_and_deliberately_blanked_rows_are_never_refilled(monkeypatch):
    for q in ("blanked_wrong_info", "blanked"):
        row = {**FILL_ROW, "description_quality": q, "description_checked_at": "2026-12-05T10:00:00"}
        out, seen, writes, pages, store, _ = _fill(monkeypatch, row, REWRITTEN)
        assert out == (None, None) and writes == [] and "row" not in seen and pages == []
    row = {**FILL_ROW, "description": "a stub", "description_quality": "blanked_wrong_info"}   # even with a stub text
    _, seen, writes, _, _, _ = _fill(monkeypatch, row, REWRITTEN)
    assert writes == [] and "row" not in seen


def test_m5_low_source_budget_starts_nothing(monkeypatch):
    out, seen, writes, _, _, _ = _fill(monkeypatch, dict(FILL_ROW), REWRITTEN, budget=10.0)
    assert out == (None, None) and writes == [] and "row" not in seen


def test_m5_a_stub_is_overwritten_with_a_compare_and_swap_on_the_old_text(monkeypatch):
    _, _, writes, _, _, _ = _fill(monkeypatch, {**FILL_ROW, "description": "stub text"}, REWRITTEN)
    assert writes[0][1]["old_text"] == "stub text"


def test_m5_no_database_client_means_nothing_is_written(monkeypatch):
    monkeypatch.setattr(_F, "_own_society", lambda r: None)
    monkeypatch.setattr(_F, "_fill_client", lambda: None)
    monkeypatch.setattr(_DR, "process_row", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no")))
    assert _F.fix_description(dict(FILL_ROW), "", _no_llm) == (None, None)


def test_m5_a_crash_never_escapes(monkeypatch):
    monkeypatch.setattr(_F, "_own_society", lambda r: None)
    monkeypatch.setattr(_DR, "process_row", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    assert _F.fix_description(dict(FILL_ROW), "", _no_llm, client=object(), store=_FillStore(_stored()),
                              writer=lambda *a, **k: True) == (None, None)


def test_m5_the_registry_routes_to_the_round_c_fixer():
    from remediator.fixers import REGISTRY
    assert REGISTRY["description"] is _F.fix_description
    import inspect
    assert "llm_call(" not in inspect.getsource(_F.fix_description) and "llm_call(" not in inspect.getsource(_F._fill)


def test_plain_empty_checked_row_is_still_a_gap_but_blanked_ones_are_not():
    from remediator.detector import detect_gaps
    row = {"id": 9, "conference_name": "Spring Urology Meeting", "description": None, "description_quality": "empty",
           "description_checked_at": "2026-12-05T10:00:00"}
    assert "description" in detect_gaps(row, True)
    assert "description" not in detect_gaps({**row, "description_quality": "blanked"}, True)


class _NoStore:
    """description_store stand-in: nothing stored, nothing written."""
    @staticmethod
    def load(client, ids):
        return {}

    @staticmethod
    def load_strict(client, ids):
        return {}

    @staticmethod
    def as_page_result(sp):
        return None

    @staticmethod
    def save_page(client, cid, page, previous=None):
        return None

    @staticmethod
    def mark_decided(client, cid, **kw):
        return True

    @staticmethod
    def fingerprint(t):
        import description_store
        return description_store.fingerprint(t)


NOSTORE = _NoStore()


def PAGE(row, *, source=None, browser=None):
    from description_pages import PageResult
    return PageResult("ok", "A page of prose about the event. " * 12, row.get("source_url"), "httpx")


def _batch(monkeypatch, rows, result, **kw):
    from remediator.fixers import description as F
    import description_rewrite as DR
    seen = []
    monkeypatch.setattr(DR, "process_row", lambda row, **k: seen.append(row["id"]) or result)
    monkeypatch.setattr(F, "_own_society", lambda row: None)
    writes = []
    def writer(client, cid, *, old_text, new_text, new_quality, run_id, reason):
        writes.append((cid, "description", new_text))
        writes.append((cid, "description_quality", new_quality))
        kw.setdefault("runs", []).append(run_id)
        return True
    log = F.rewrite_batch(rows, {}, lambda cid, fld, val, expected=None: writes.append((cid, fld, val)) or True,
                          llm=lambda p: None, cap=kw.get("cap", 5), time_left=lambda: None, pace=lambda u: None,
                          writer=writer, client=object(), page_getter=PAGE, store=NOSTORE)
    return log, writes, seen


BAD_ROWS = [{"id": 1, "conference_name": "A", "description": "a b c", "source_url": "https://x.org/a",
             "description_quality": "too_thin", "description_checked_at": None}]


def test_rewrite_batch_acts_on_process_row_actions(monkeypatch):
    import description_rewrite as DR
    log, w, _ = _batch(monkeypatch, BAD_ROWS, DR.RewriteResult("rewritten", "New text.", "rewritten_from:too_thin"))
    assert (1, "description", "New text.") in w and (1, "description_quality", "rewritten") in w
    log, w, _ = _batch(monkeypatch, BAD_ROWS, DR.RewriteResult("blank", None, "blank:no_usable_text:x"))
    assert (1, "description", None) in w and (1, "description_quality", "blanked") in w
    log, w, _ = _batch(monkeypatch, BAD_ROWS, DR.RewriteResult("left", None, "kept:validation_failed"))
    assert not [x for x in w if x[1] == "description"] and (1, "description_quality", "truncated") in w
    log, w, _ = _batch(monkeypatch, BAD_ROWS, DR.RewriteResult("left", None, "left:fetch_failed"))
    assert w == [] and log[0]["applied"] == "left"


def test_rewrite_batch_skips_deliberately_blanked_rows(monkeypatch):
    import description_rewrite as DR
    rows = [{"id": 2, "conference_name": "B", "description": None, "description_quality": "blanked",
             "description_checked_at": "2026-12-05T10:00:00", "source_url": "https://x.org/b"}]
    log, w, seen = _batch(monkeypatch, rows, DR.RewriteResult("rewritten", "x", "r"))
    assert seen == [] and log == [] and w == []


def test_no_compat_shims_left():
    import description_rewrite as DR
    assert not hasattr(DR, "rewrite_row") and not hasattr(DR.RewriteResult("left"), "outcome")


def test_l3_record_fill_codes_the_filled_row_ok():
    from remediator.fixers.description import record_fill
    calls = []
    patch = lambda cid, f, v, expected=None: calls.append((cid, f, v)) or True  # noqa: E731
    record_fill(patch, {"id": 3, "description_quality": "empty", "description_checked_at": None})
    assert (3, "description_quality", "ok") in calls and any(c[1] == "description_checked_at" for c in calls)
    calls.clear()
    record_fill(patch, {"id": 3})              # column not present: nothing written
    assert calls == []


def test_l11_rewrite_batch_writes_go_through_write_with_backup_with_a_nightly_run_id(monkeypatch):
    import description_rewrite as DR
    from remediator.fixers import description as F
    monkeypatch.setattr(DR, "process_row", lambda row, **k: DR.RewriteResult("rewritten", "New text.", "r"))
    monkeypatch.setattr(F, "_own_society", lambda row: None)
    calls, direct = [], []
    def writer(client, cid, **kw):
        calls.append((cid, kw))
        return True
    F.rewrite_batch(BAD_ROWS, {}, lambda cid, fld, val, expected=None: direct.append(fld) or True, llm=lambda p: None,
                    cap=5, time_left=lambda: None, pace=lambda u: None, writer=writer, client=object(),
                    page_getter=PAGE, store=NOSTORE)
    assert len(calls) == 1 and calls[0][1]["run_id"].startswith("nightly-") and calls[0][1]["old_text"] == "a b c"
    assert "description" not in direct          # never the bare CAS patch


from datetime import datetime, timezone  # noqa: E402


def test_select_rewrite_rows_uses_assess_stored_decisions_and_queue_order():
    import description_store as ST
    from remediator.fixers import description as F
    good = ("The Spring Urology Meeting brings together surgeons and trainees to discuss advances in stone management, "
            "reconstructive surgery and robotic techniques. It is aimed at urology consultants, registrars and specialist nurses.")
    rows = [
        {"id": 1, "conference_name": "Spring Urology Meeting", "description": good, "start_date": "2027-05-01"},     # OK text
        {"id": 2, "conference_name": "Spring Urology Meeting", "description": None, "start_date": "2027-06-01"},     # missing
        {"id": 3, "conference_name": "Spring Urology Meeting", "description": good, "start_date": "2027-04-01"},     # OK but flagged
        {"id": 4, "conference_name": "Spring Urology Meeting", "description": good, "start_date": "2027-03-01"},     # OK, page moved
        {"id": 5, "conference_name": "Spring Urology Meeting", "description": "a b c", "start_date": "2027-02-01"},  # failing but decided
        {"id": 6, "conference_name": "Spring Urology Meeting", "description": good, "start_date": "2027-07-01",
         "description_quality": "blanked_wrong_info"},
    ]
    st = {3: ST.StoredPage(3, outcome="ok", fingerprint="x", desc_outcome="flagged:date_mismatch"),
          4: ST.StoredPage(4, outcome="ok", fingerprint="new", desc_fingerprint="old", desc_outcome="unchanged_ok"),
          5: ST.StoredPage(5, outcome="ok", fingerprint="same", desc_fingerprint="same", desc_outcome="left:rejected_by_check",
                           desc_attempts=1, desc_decided_at=datetime.now(timezone.utc).isoformat())}
    got = [r["id"] for r in F.select_rewrite_rows(rows, {}, 10, st)]
    assert got == [4, 3, 2]                        # by start_date; 1 OK, 5 remembered, 6 permanently blanked
    assert [r["id"] for r in F.select_rewrite_rows(rows, {}, 2, st)] == [4, 3]


# ---------------------------------------------------------------- FV-E2 (round C, proof-check wave 3)
import time as _time  # noqa: E402


def test_fve2_f2_a_fill_whose_text_equals_the_stored_stub_is_recorded_unchanged_ok_without_a_write(monkeypatch):
    same = "A fresh brief of the meeting."
    _, _, writes, _, store, _ = _fill(monkeypatch, {**FILL_ROW, "description": same}, REWRITTEN, writer_ok=False)
    assert writes == []
    (cid, kw), = store.decided
    assert kw == {"fingerprint": _stored().fingerprint, "outcome": "unchanged_ok"}


def test_fve2_f3_a_failed_fill_is_recorded_as_a_forced_attempt(monkeypatch):
    _, _, _, _, store, _ = _fill(monkeypatch, dict(FILL_ROW), _DR.RewriteResult("left", None, "left:timeout", code="timeout"))
    (cid, kw), = store.decided
    assert kw["outcome"] == "left:timeout:forced" and kw["attempts"] == 1


def test_fve2_f7_a_call_is_cut_off_at_the_time_left_not_at_45_seconds():
    import threading
    gate = threading.Event()
    calls = []

    def slow(prompt):
        calls.append(prompt)
        gate.wait(3.0)
        return _DR.LLMReply("late", "m")
    t0 = _time.time()
    reply = _F._deadline_llm(slow, _time.time() + 0.3)("p")
    elapsed = _time.time() - t0
    gate.set()
    assert reply.error == "timeout" and reply.text is None and elapsed < 1.5


def test_fve2_f7_a_second_call_is_not_started_with_less_than_60_seconds_left():
    calls = []

    def fast(prompt):
        calls.append(prompt)
        return _DR.LLMReply("x", "m")
    llm = _F._deadline_llm(fast, _time.time() + 50)             # 50 s left
    assert llm("a").text == "x"                                   # the first call may start
    assert llm("b").error == "timeout" and calls == ["a"]         # the second may not
    llm = _F._deadline_llm(fast, _time.time() + 300)
    assert llm("a").text == "x" and llm("b").text == "x"          # plenty of time: both allowed


def test_fve2_f7_fills_stop_for_the_source_once_they_used_the_fill_time_budget(monkeypatch):
    monkeypatch.setenv("DESCRIPTION_FILL_MAX_SECONDS", "0.05")

    def slow_process(r, **k):
        _time.sleep(0.12)
        return REWRITTEN
    seen = {}
    monkeypatch.setattr(_DR, "process_row", slow_process)
    monkeypatch.setattr(_F, "_own_society", lambda r: "SOC")
    monkeypatch.setattr(_F, "_source_budget_left", lambda: None)
    monkeypatch.setattr(_F, "_tier_prices", lambda c, i: [10.0])
    monkeypatch.setattr(_F, "_LLM", None)
    monkeypatch.setattr(_DR, "make_llm", lambda *a, **k: "LLM")
    writes = []
    for rid in (1, 2, 3):
        _F.fix_description({**FILL_ROW, "id": rid}, "", _no_llm, client=object(), store=_FillStore(_stored()),
                           writer=lambda c, cid, **kw: writes.append(cid) or True, page_getter=lambda *a, **k: None)
    assert writes == [1]                                          # the first fill used the budget: the rest wait for tomorrow
    assert _F.fill_max_seconds() == 0.05


def test_fve2_f7_the_fill_time_budget_defaults_to_180_seconds(monkeypatch):
    monkeypatch.delenv("DESCRIPTION_FILL_MAX_SECONDS", raising=False)
    assert _F.fill_max_seconds() == 180.0
