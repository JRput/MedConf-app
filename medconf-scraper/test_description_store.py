"""description_store: fingerprint, load / save_page rules, decision markers. A fake supabase client stands in for the
table; nothing here touches a database."""
import description_store as S
import description_pages as P


class _Q:
    def __init__(self, db, name):
        self.db, self.name = db, name
        self.op = None
        self.payload = None
        self.filters = []
        self.on_conflict = None

    def select(self, cols="*"):
        self.op = "select"
        return self

    def insert(self, payload):
        self.op, self.payload = "insert", dict(payload)
        return self

    def upsert(self, payload, on_conflict=None):
        self.op, self.payload, self.on_conflict = "upsert", dict(payload), on_conflict
        return self

    def update(self, payload):
        self.op, self.payload = "update", dict(payload)
        return self

    def eq(self, col, val):
        self.filters.append(("eq", col, val))
        return self

    def in_(self, col, vals):
        self.filters.append(("in", col, list(vals)))
        return self

    def _match(self, row):
        for kind, col, val in self.filters:
            if kind == "eq" and row.get(col) != val:
                return False
            if kind == "in" and row.get(col) not in val:
                return False
        return True

    def execute(self):
        self.db.calls.append((self.op, self.name, self.payload, list(self.filters)))
        if self.db.fail:
            raise RuntimeError("database down")
        rows = self.db.tables.setdefault(self.name, {})
        if self.op == "select":
            self.db.selects.append(list(self.filters))
            return type("R", (), {"data": [dict(r) for r in rows.values() if self._match(r)]})()
        if self.op == "insert":
            cid = self.payload["conference_id"]
            assert cid not in rows, "duplicate key"
            rows[cid] = {**{k: None for k in S._FIELDS}, **self.payload}
        elif self.op == "upsert":
            cid = self.payload["conference_id"]
            rows[cid] = {**(rows.get(cid) or {k: None for k in S._FIELDS}), **self.payload}
        elif self.op == "update":
            hit = [r for r in rows.values() if self._match(r)]
            for r in hit:
                r.update(self.payload)
            return type("R", (), {"data": [dict(r) for r in hit]})()    # like PostgREST: the updated rows
        return type("R", (), {"data": []})()


class FakeClient:
    def __init__(self, tables=None, fail=False):
        self.tables = tables or {}
        self.fail = fail
        self.calls = []
        self.selects = []

    def table(self, name):
        return _Q(self, name)

    @property
    def rows(self):
        return self.tables.get(S.TABLE, {})


def ok_page(text, url="https://example.org/e/", how="httpx"):
    return P.PageResult("ok", text, url, how, None)


TEXT = "The conference brings clinicians together for two days of practical sessions on leading teams."


# ---------------------------------------------------------------- fingerprint

def test_normalise_unifies_case_whitespace_quotes_and_dashes():
    a = "The   Chair’s “welcome” – a plan\n\n for 2027"
    b = "the chair's \"welcome\" - a plan for 2027"
    assert S.normalise(a) == b
    assert S.fingerprint(a) == S.fingerprint(b)


def test_fingerprint_is_sha256_hex_and_none_for_empty():
    fp = S.fingerprint(TEXT)
    assert len(fp) == 64 and int(fp, 16) >= 0
    assert S.fingerprint(TEXT.upper() + "  ") == fp
    assert S.fingerprint(TEXT.replace("two days", "three days")) != fp
    assert S.fingerprint("") is None and S.fingerprint(None) is None and S.fingerprint("  \n ") is None


# ---------------------------------------------------------------- load / as_page_result

def test_load_chunks_ids_in_200s_and_returns_stored_pages():
    rows = {i: {"conference_id": i, "outcome": "ok", "main_text": f"t{i}", "fingerprint": f"f{i}", "url": "u",
                "how": "httpx"} for i in range(1, 451)}
    c = FakeClient({S.TABLE: rows})
    got = S.load(c, range(1, 451))
    assert len(got) == 450 and got[7].main_text == "t7" and isinstance(got[7], S.StoredPage)
    assert [len(f[0][2]) for f in c.selects] == [200, 200, 50]
    assert S.load(c, []) == {}
    assert S.load(FakeClient(fail=True), [1, 2]) == {}                    # an error is logged, never raised


def test_as_page_result_is_the_stored_text_or_none():
    sp = S.StoredPage(conference_id=1, url="https://x/", how="browser", outcome="ok", main_text=TEXT)
    pr = S.as_page_result(sp)
    assert (pr.outcome, pr.text, pr.url, pr.how, pr.detail) == ("ok", TEXT, "https://x/", "stored:browser", None)
    assert S.as_page_result(S.StoredPage(conference_id=1, outcome="refused")) is None
    assert S.as_page_result(None) is None


def test_fvg_a_refused_page_is_never_replaced_by_its_source_text():
    """FV-G: source text stands in only when no page text is stored AND the stored read was not a refusal."""
    kw = dict(conference_id=1, url="https://x/", source_text="An extractor found this description of the event.")
    assert S.as_page_result(S.StoredPage(outcome="not_read", **kw)).how == "stored:source_text"
    assert S.as_page_result(S.StoredPage(outcome="fetch_failed", **kw)).text == kw["source_text"]       # a failed fetch is not a refusal
    assert S.as_page_result(S.StoredPage(outcome="no_usable_text", **kw)) is not None
    for outcome, detail in (("refused", "own_url:other"), ("refused", None), ("fetch_failed", "page_refused"),
                            ("fetch_failed", "rejected:shared_page"), ("no_usable_text", "page_other_year:2025"),
                            ("fetch_failed", "other_edition:2026")):
        sp = S.StoredPage(outcome=outcome, detail=detail, **kw)
        assert S.is_refusal(sp) and S.as_page_result(sp) is None, (outcome, detail)
    # stored page text still wins first
    assert S.as_page_result(S.StoredPage(outcome="ok", main_text=TEXT, **kw)).text == TEXT
    assert not S.is_refusal(None)


# ---------------------------------------------------------------- save_page: good reads

def test_first_good_read_inserts_everything_and_is_marked_first():
    c = FakeClient()
    res = S.save_page(c, 7, ok_page(TEXT))
    row = c.rows[7]
    assert res.first and not res.changed
    assert row["fingerprint"] == S.fingerprint(TEXT) and row["main_text"] == TEXT and row["outcome"] == "ok"
    assert row["url"] == "https://example.org/e/" and row["how"] == "httpx" and row["fetched_at"]
    assert row["text_changed_at"] and res.stored.text_changed_at == row["text_changed_at"]
    assert c.calls[-1][0] == "upsert" and c.calls[-1][3] == []


def test_same_text_again_keeps_text_changed_at_and_is_neither_changed_nor_first():
    c = FakeClient()
    S.save_page(c, 7, ok_page(TEXT))
    first_changed_at = c.rows[7]["text_changed_at"]
    prev = S.load(c, [7])[7]
    res = S.save_page(c, 7, ok_page(TEXT.upper() + "   "), previous=prev)      # noise only: same fingerprint
    assert not res.first and not res.changed
    assert "text_changed_at" not in c.calls[-1][2]                           # not even sent: the old value stays
    assert c.rows[7]["text_changed_at"] == first_changed_at
    assert c.rows[7]["fetched_at"] >= prev.fetched_at


def test_a_changed_sentence_is_changed_and_moves_text_changed_at():
    c = FakeClient()
    S.save_page(c, 7, ok_page(TEXT))
    prev = S.load(c, [7])[7]
    new_text = TEXT.replace("two days", "three days")
    res = S.save_page(c, 7, ok_page(new_text), previous=prev)
    assert res.changed and not res.first
    assert c.rows[7]["main_text"] == new_text and c.rows[7]["fingerprint"] == S.fingerprint(new_text)
    assert c.calls[-1][2]["text_changed_at"] and res.stored.main_text == new_text


def test_previous_is_read_from_the_table_when_not_given():
    c = FakeClient()
    S.save_page(c, 7, ok_page(TEXT))
    c.selects.clear()
    res = S.save_page(c, 7, ok_page(TEXT.replace("two days", "three days")))
    assert res.changed and len(c.selects) == 1


def test_decision_columns_survive_a_resave():
    c = FakeClient()
    S.save_page(c, 7, ok_page(TEXT))
    S.mark_decided(c, 7, fingerprint=S.fingerprint(TEXT), outcome="rewritten")
    S.save_page(c, 7, ok_page(TEXT.replace("two days", "three days")))
    assert c.rows[7]["desc_fingerprint"] == S.fingerprint(TEXT) and c.rows[7]["desc_outcome"] == "rewritten"


# ---------------------------------------------------------------- save_page: failed reads never erase the last good text

def test_failed_read_keeps_the_last_good_text_fingerprint_url_and_how():
    c = FakeClient()
    S.save_page(c, 7, ok_page(TEXT, url="https://example.org/good/", how="browser"))
    good = dict(c.rows[7])
    prev = S.load(c, [7])[7]
    for page in (P.PageResult("fetch_failed", None, "https://example.org/other/", "httpx", "page could not be fetched"),
                 P.PageResult("refused", None, "https://example.org/other/", "browser", "other_edition:BTOG26"),
                 P.PageResult("no_usable_text", None, "https://example.org/other/", "httpx", "no prose")):
        res = S.save_page(c, 7, page, previous=prev)
        row = c.rows[7]
        assert row["outcome"] == page.outcome and row["detail"] == page.detail and row["fetched_at"]
        for k in ("main_text", "fingerprint", "url", "how", "text_changed_at"):
            assert row[k] == good[k], k
        assert c.calls[-1][0] == "update" and set(c.calls[-1][2]) == {"outcome", "detail", "fetched_at"}
        assert not res.changed and not res.first
        assert res.stored.main_text == TEXT and res.stored.outcome == page.outcome
        prev = res.stored
    # the next good read compares against the text that survived
    again = S.save_page(c, 7, ok_page(TEXT), previous=prev)
    assert not again.changed and not again.first and c.rows[7]["outcome"] == "ok"


def test_failed_first_read_inserts_a_row_without_text():
    c = FakeClient()
    res = S.save_page(c, 9, P.PageResult("refused", None, "https://example.org/x/", "httpx", "robots_disallow"))
    row = c.rows[9]
    assert row["outcome"] == "refused" and row["detail"] == "robots_disallow" and row["main_text"] is None
    assert row["fingerprint"] is None and res.stored.main_text is None and not res.first and not res.changed
    assert S.as_page_result(res.stored) is None
    good = S.save_page(c, 9, ok_page(TEXT))                  # the first GOOD read after a failure is still 'first'
    assert good.first and not good.changed and c.rows[9]["text_changed_at"]


def test_ok_outcome_without_text_is_treated_as_a_failed_read():
    c = FakeClient()
    S.save_page(c, 7, ok_page(TEXT))
    S.save_page(c, 7, P.PageResult("ok", "  ", "https://x/", "httpx", None))
    assert c.rows[7]["main_text"] == TEXT


def test_database_errors_are_logged_and_swallowed(caplog):
    c = FakeClient(fail=True)
    with caplog.at_level("WARNING"):
        assert S.save_page(c, 7, ok_page(TEXT)) is None
        assert S.save_page(c, 7, ok_page(TEXT), previous=S.StoredPage(conference_id=7)) is None
        assert S.mark_decided(c, 7, fingerprint="f", outcome="rewritten") is False
        assert S.flag_for_rewrite(c, 7, "fee_change") is False
    assert caplog.text.count("description_store") >= 4


# ---------------------------------------------------------------- decision markers

def test_mark_decided_and_flag_for_rewrite():
    c = FakeClient()
    S.save_page(c, 7, ok_page(TEXT))
    assert S.mark_decided(c, 7, fingerprint="abc", outcome="rewritten")
    row = c.rows[7]
    assert row["desc_fingerprint"] == "abc" and row["desc_outcome"] == "rewritten" and row["desc_decided_at"]
    assert row["main_text"] == TEXT
    assert S.flag_for_rewrite(c, 7, "junk_description")
    assert row["desc_fingerprint"] is None and row["desc_outcome"] == "flagged:junk_description"
    assert c.calls[-1][0] == "update" and ("eq", "conference_id", 7) in c.calls[-1][3]


def test_noise_between_two_scrapes_of_a_page_is_not_a_change():
    """End to end with the page cleaner: counters, a cookie widget and a date grid differ, the prose does not."""
    def page(n_left, day):
        return ("<html><head><title>Spring Leadership Conference</title></head><body>"
                '<div class="cmplz-cookiebanner">Accept Deny View preferences Save preferences</div><main>'
                "<h1>Spring Leadership Conference</h1><p>The Spring Leadership Conference brings clinicians together for "
                "two days of practical sessions on leading teams, running quality improvement projects and supporting "
                "colleagues through change. Delegates choose between workshops on coaching, difficult conversations and service "
                f"redesign, with time for discussion in small groups.</p><p>Only {n_left} places left</p><table><tr><td>Day one</td><td>{day} March 2027"
                "</td></tr><tr><td>Day two</td><td>14 March 2027</td></tr></table></main></body></html>")
    from collections import Counter
    w = P.World({7: []}, Counter())
    row = {"id": 5, "conference_name": "Spring Leadership Conference", "source_id": 7, "start_date": "2027-03-12",
           "source_url": "https://example.org/events/spring-leadership-conference/"}
    c = FakeClient()
    p1 = P.page_from_html(row, row["source_url"], page(9, 12), world=w)
    assert p1.outcome == "ok", p1
    r1 = S.save_page(c, 5, p1)
    r2 = S.save_page(c, 5, P.page_from_html(row, row["source_url"], page(2, 13), world=w))
    assert r1.first and not r2.first and not r2.changed
    r3 = S.save_page(c, 5, P.page_from_html(row, row["source_url"], page(2, 13).replace("quality improvement", "patient safety"),
                                            world=w))
    assert r3.changed


# ---------------------------------------------------------------- FV-B L3: a marker on a conference with no stored row is written
def test_mark_decided_inserts_a_not_read_row_when_there_is_none():
    c = FakeClient()
    assert S.mark_decided(c, 9, fingerprint=None, outcome="left:timeout") is True
    row = c.rows[9]
    assert row["outcome"] == "not_read" and row["desc_outcome"] == "left:timeout" and row["desc_fingerprint"] is None
    assert row["desc_decided_at"] and row["main_text"] is None


def test_flag_for_rewrite_inserts_a_not_read_row_when_there_is_none():
    c = FakeClient()
    assert S.flag_for_rewrite(c, 9, "date_mismatch") is True
    row = c.rows[9]
    assert row["outcome"] == "not_read" and row["desc_outcome"] == "flagged:date_mismatch" and row["desc_fingerprint"] is None


def test_marker_on_an_existing_row_is_an_update_not_an_insert():
    c = FakeClient()
    S.save_page(c, 7, ok_page(TEXT))
    c.calls.clear()
    assert S.mark_decided(c, 7, fingerprint="abc", outcome="rewritten")
    assert [x[0] for x in c.calls] == ["update"] and c.rows[7]["main_text"] == TEXT


def test_marker_returns_false_when_nothing_could_be_written():
    class Down(FakeClient):
        pass
    c = FakeClient()
    orig = c.table

    def table(name):
        q = orig(name)
        ex = q.execute
        q.execute = lambda: (_ for _ in ()).throw(RuntimeError("x")) if q.op == "insert" else ex()
        return q
    c.table = table
    assert S.mark_decided(c, 9, fingerprint=None, outcome="left:timeout") is False
    assert S.flag_for_rewrite(c, 9, "x") is False


# ---------------------------------------------------------------- FV-D: the retry rule for failed description attempts
from datetime import datetime, timedelta, timezone  # noqa: E402

import pytest  # noqa: E402

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)


def _failed(attempts=1, hours_ago=1.0, fp="fp-a", outcome="left:timeout"):
    return S.StoredPage(conference_id=1, outcome="ok", fingerprint=fp, desc_fingerprint=fp, desc_outcome=outcome,
                        desc_attempts=attempts, desc_decided_at=(NOW - timedelta(hours=hours_ago)).isoformat())


@pytest.fixture(autouse=True)
def _cooldown_env(monkeypatch):
    monkeypatch.delenv("DESCRIPTION_RETRY_COOLDOWN_HOURS", raising=False)


@pytest.mark.parametrize("sp, cur_fp, state, due", [
    (_failed(1, 1.0), "fp-a", "waiting", False),                    # failed tonight: not again the same night
    (_failed(2, 19.9), "fp-a", "waiting", False),
    (_failed(1, 20.0), "fp-a", "due_cooldown", True),                # next night
    (_failed(2, 30.0), "fp-a", "due_cooldown", True),
    (_failed(3, 30.0), "fp-a", "gave_up", False),                    # 3 tries: not every night forever
    (_failed(7, 300.0), "fp-a", "gave_up", False),
    (_failed(3, 30.0), "fp-b", "due_changed", True),                 # the page changed: due again whatever the count
    (_failed(1, 1.0), "fp-b", "due_changed", True),
    (_failed(3, 30.0), None, "gave_up", False),                      # page not readable now: only the count / cooldown
    (S.StoredPage(1, desc_fingerprint=None, desc_outcome="left:timeout", fingerprint="fp-a"), "fp-a", "due_legacy", True),   # legacy rows
    (S.StoredPage(1, desc_fingerprint=None, desc_outcome="left:timeout", desc_attempts=0,
                  desc_decided_at=(NOW - timedelta(hours=1)).isoformat()), None, "waiting", False),
    (S.StoredPage(1, desc_fingerprint="fp-a", desc_outcome="left:timeout"), "fp-a", "due_cooldown", True),   # no decided_at: due
    (_failed(1, 99.0, outcome="rewritten"), "fp-a", "not_failed", True),
    (_failed(5, 1.0, outcome="queued:new"), "fp-a", "not_failed", True),   # queued is not an attempt
    (None, "fp-a", "not_failed", True),
])
def test_fvd_retry_state_and_is_due(sp, cur_fp, state, due):
    assert S.retry_state(sp, cur_fp, NOW) == state
    assert S.is_due(sp, cur_fp, NOW) is due


def test_fvd_cooldown_is_configurable(monkeypatch):
    sp = _failed(1, 3.0)
    assert S.retry_state(sp, "fp-a", NOW) == "waiting"
    monkeypatch.setenv("DESCRIPTION_RETRY_COOLDOWN_HOURS", "2")
    assert S.retry_state(sp, "fp-a", NOW) == "due_cooldown"
    monkeypatch.setenv("DESCRIPTION_RETRY_COOLDOWN_HOURS", "junk")
    assert S.cooldown_hours() == 20.0


def test_fvd_record_failure_counts_attempts_at_the_current_fingerprint_and_restarts_when_the_page_changes():
    c = FakeClient()
    S.save_page(c, 7, ok_page(TEXT))
    fp = S.fingerprint(TEXT)
    for n in (1, 2, 3):
        assert S.record_failure(c, 7, fingerprint=fp, code="timeout")
        row = c.rows[7]
        assert (row["desc_outcome"], row["desc_fingerprint"], row["desc_attempts"]) == ("left:timeout", fp, n)
        assert row["desc_decided_at"]
    S.record_failure(c, 7, fingerprint="a-new-page", code="rejected_by_check")      # the page changed: restart at 1
    assert (c.rows[7]["desc_outcome"], c.rows[7]["desc_fingerprint"], c.rows[7]["desc_attempts"]) == (
        "left:rejected_by_check", "a-new-page", 1)


def test_fvd_a_failure_with_no_readable_page_keeps_the_stored_fingerprint_and_still_counts():
    c = FakeClient()
    S.save_page(c, 7, ok_page(TEXT))
    S.mark_decided(c, 7, fingerprint="decided-fp", outcome="rewritten")
    S.record_failure(c, 7, fingerprint=None, code="fetch_failed")
    assert c.rows[7]["desc_fingerprint"] == "decided-fp" and c.rows[7]["desc_attempts"] == 1


def test_fvd_a_success_resets_the_attempts_and_queued_or_flagged_markers_do_not_touch_them():
    c = FakeClient()
    S.save_page(c, 7, ok_page(TEXT))
    S.record_failure(c, 7, fingerprint="f", code="timeout")
    S.record_failure(c, 7, fingerprint="f", code="timeout")
    assert c.rows[7]["desc_attempts"] == 2
    S.mark_decided(c, 7, fingerprint=None, outcome="queued:new")                  # not an attempt: untouched
    assert c.rows[7]["desc_attempts"] == 2
    S.mark_decided(c, 7, fingerprint="f", outcome="unchanged_ok")                 # success: 0
    assert c.rows[7]["desc_attempts"] == 0
    S.record_failure(c, 7, fingerprint="f", code="llm_error")
    S.mark_decided(c, 7, fingerprint="f", outcome="rewritten")
    assert c.rows[7]["desc_attempts"] == 0
    S.record_failure(c, 7, fingerprint="f", code="llm_error")
    S.flag_for_rewrite(c, 7, "fact_check")                                        # a new request: fresh tries
    assert c.rows[7]["desc_attempts"] == 0


def test_fvd_ai_not_budgeted_is_not_an_attempt():
    c = FakeClient()
    S.save_page(c, 7, ok_page(TEXT))
    assert S.record_failure(c, 7, fingerprint="f", code="ai_not_budgeted") is False
    assert c.rows[7]["desc_outcome"] is None and not c.rows[7].get("desc_attempts")


def test_fvd_record_failure_logs_and_returns_false_on_a_database_error(caplog):
    assert S.record_failure(FakeClient(fail=True), 7, fingerprint="f", code="timeout") is False
    assert "record_failure failed" in caplog.text


# ---------------------------------------------------------------- FV-E2: forced retries, 'gave up' is not 'never again', same text
def test_fve2_f3_a_forced_failure_is_remembered_as_forced_and_the_flag_is_sticky():
    c = FakeClient()
    S.save_page(c, 7, ok_page(TEXT))
    fp = S.fingerprint(TEXT)
    assert S.record_failure(c, 7, fingerprint=fp, code="timeout", forced=True)
    assert c.rows[7]["desc_outcome"] == "left:timeout:forced"
    sp = S._select(c, [7])[7]
    assert S.failed(sp) and S.was_forced(sp)
    # the code stamps desc_decided_at with the real clock, so the retry clock is measured from now, not from the pinned NOW
    assert S.retry_state(sp, fp, datetime.now(timezone.utc) + timedelta(days=3)) == "due_cooldown"      # still the ordinary retry states
    S.record_failure(c, 7, fingerprint=fp, code="llm_error")                     # an unforced caller cannot drop the flag
    assert c.rows[7]["desc_outcome"] == "left:llm_error:forced" and c.rows[7]["desc_attempts"] == 2


def test_fve2_f3_an_unforced_failure_stays_unforced():
    c = FakeClient()
    S.save_page(c, 7, ok_page(TEXT))
    S.record_failure(c, 7, fingerprint=S.fingerprint(TEXT), code="timeout")
    assert c.rows[7]["desc_outcome"] == "left:timeout" and not S.was_forced(S._select(c, [7])[7])
    assert not S.was_forced(None) and not S.was_forced(_failed(1, 1.0, outcome="rewritten"))


@pytest.mark.parametrize("hours, state, due", [
    (13 * 24.0, "gave_up", False),                      # inside DESCRIPTION_GAVE_UP_DAYS (14)
    (14 * 24.0, "due_revived", True),                   # a gave-up row becomes due again after 14 days
    (15 * 24.0, "due_revived", True),
    (5000.0, "due_revived", True),
])
def test_fve2_f5_a_gave_up_row_is_due_again_after_the_gave_up_interval(hours, state, due):
    sp = _failed(3, hours)
    assert S.retry_state(sp, "fp-a", NOW) == state and S.is_due(sp, "fp-a", NOW) is due


def test_fve2_f5_the_gave_up_interval_is_configurable_and_a_revived_failure_restarts_the_count(monkeypatch):
    sp = _failed(3, 3 * 24.0)
    assert S.retry_state(sp, "fp-a", NOW) == "gave_up"
    monkeypatch.setenv("DESCRIPTION_GAVE_UP_DAYS", "2")
    assert S.retry_state(sp, "fp-a", NOW) == "due_revived" and S.gave_up_days() == 2.0
    monkeypatch.setenv("DESCRIPTION_GAVE_UP_DAYS", "junk")
    assert S.gave_up_days() == 14.0
    assert S.failure_attempts(_failed(3, 15 * 24.0), "fp-a") == 1                # revived: tries restart
    assert S.failure_attempts(_failed(3, 2 * 24.0), "fp-a") == 4                 # still inside the interval: the count goes on
    assert S.retry_state(S.StoredPage(1, desc_fingerprint="fp-a", desc_outcome="left:timeout", desc_attempts=3),
                         "fp-a", NOW) == "gave_up"                               # no timestamp: stays given up


def test_fve2_f2_same_text_is_whitespace_normalised_only():
    assert S.same_text("A  brief text.\n", " A brief text.")
    assert not S.same_text("A brief text.", "a brief text.")                     # a case change is a real change
    assert not S.same_text(None, "A brief text.") and not S.same_text(None, None) and not S.same_text("", "")
