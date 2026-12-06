"""Round C trial runner: selection (stratified, previous run and blanked_wrong_info excluded), dry run writes nothing, apply writes via
write_with_backup under one run_id, report header fields, redaction, --ids section."""
import json
from datetime import date

import description_rewrite as DR
import description_store as ST
from description_pages import PageResult
from test_description_batch import FakeStore, Writer, llm_ok

from tools import description_trial as T

SOCS = ["ESMO", "AACR", "EANM", "Advance HE", "RCGP", "RCR", "SAM", "SCCM", "BSGE", "ERS", "RCEM", "BIA", "BTS", "RCOG", "BOPA", "FPH"]
DAY = date(2026, 12, 6)


def world(per=6):
    soc, rows, i = {}, [], 0
    for sid, s in enumerate(SOCS, 1):
        soc[sid] = s
        for k in range(per):
            i += 1
            rows.append({"id": i, "source_id": sid, "conference_name": f"{s} event {k}", "description": f"old {i}",
                         "source_url": f"https://h{sid}.example/e{i}", "start_date": "2027-05-01"})
    return rows, soc


def passes(r):
    return r["id"] % 5 == 0


def page_text(row):
    return f"{row['conference_name']} covers lectures and workshops for clinicians in the field. " * 6


def pages_for():
    def getter(row, *, source=None, browser=None):
        return PageResult("ok", page_text(row), row["source_url"], "httpx")
    return getter


def fake_process(row, *, page=None, llm=None, prices=None, force=False, source=None, **kw):
    i = row["id"]
    if i % 7 == 0:
        return DR.RewriteResult("blank", None, "blank:hard_junk:no_usable_text", page, code="no_usable_text", seconds=1.0)
    if i % 3 == 0:
        return DR.RewriteResult("unchanged_ok", None, "already_ok", page)
    llm("p")
    return DR.RewriteResult("rewritten", f"New text {i} about {row['conference_name']}.", "rewritten_from:missing", page,
                            model="m", calls=1, prompt_tokens=100, completion_tokens=20, tokens=120, seconds=2.0)


def go(tmp_path, rows, soc, *, apply=False, writer=None, seed=7, ids=(), exclude_ids=(), universe=None, **kw):
    sources = {sid: {"id": sid, "society": s} for sid, s in soc.items()}
    kw.setdefault("process", fake_process)
    kw.setdefault("page_getter", pages_for())
    return T.run_trial(object(), rows, soc, passes, sources=sources, prices={}, seed=seed, n=50, apply=apply,
                       exclude_ids=exclude_ids, ids=ids, out_dir=tmp_path, universe=universe, today=DAY,
                       llm=llm_ok, rpm=100000, writer=writer or Writer(), store=FakeStore(), **kw)


def test_stratification_named_sources_and_size():
    rows, soc = world()
    picked, info = T.select_sample(rows, soc, passes, 50, seed=1)
    assert len(picked) == 50 and len({r["id"] for r in picked}) == 50
    for s in T.REQUIRED:
        assert sum(1 for r in picked if soc[r["source_id"]] == s) >= 2
    assert len({soc[r["source_id"]] for r in picked}) > len(T.REQUIRED)
    assert sum(1 for r in picked if passes(r)) >= T.MIN_PASSING and info["required_missing"] == []
    assert [r["id"] for r in picked] == [r["id"] for r in T.select_sample(rows, soc, passes, 50, seed=1)[0]]
    assert [r["id"] for r in picked] != [r["id"] for r in T.select_sample(rows, soc, passes, 50, seed=2)[0]]


def test_missing_required_source_reported():
    rows, soc = world()
    rows = [r for r in rows if soc[r["source_id"]] != "SAM"]
    _, info = T.select_sample(rows, soc, passes, 50, seed=1)
    assert info["required_missing"] == ["SAM"]


def test_selection_excludes_the_previous_run_and_blanked_wrong_info():
    rows, soc = world()
    prev = {r["id"] for r in rows[:30]}
    for r in rows[30:40]:
        r["description_quality"] = "blanked_wrong_info"
    picked, _ = T.select_sample(rows, soc, passes, 50, seed=3, exclude_ids=prev)
    ids = {r["id"] for r in picked}
    assert not (ids & prev) and not any(r.get("description_quality") == "blanked_wrong_info" for r in picked)
    assert len(picked) == 50


def test_previous_run_ids_reads_description_backups():
    from types import SimpleNamespace

    class Q:
        def __init__(self, data):
            self.data, self.f = data, {}

        def select(self, *a):
            return self

        def eq(self, k, v):
            self.f[k] = v
            return self

        def order(self, *a):
            return self

        def range(self, a, b):
            return self

        def execute(self):
            return SimpleNamespace(data=[d for d in self.data if d["run_id"] == self.f.get("run_id")])

    class C:
        def table(self, name):
            assert name == "description_backups"
            return Q([{"conference_id": 5, "run_id": "trial-x"}, {"conference_id": 6, "run_id": "trial-x"},
                      {"conference_id": 9, "run_id": "other"}])
    assert T.previous_run_ids(C(), "trial-x") == {5, 6} and T.previous_run_ids(C(), "") == set()


def test_dry_run_writes_nothing(tmp_path):
    rows, soc = world()
    w, st = Writer(), FakeStore()
    sources = {sid: {"id": sid, "society": s} for sid, s in soc.items()}
    s, rep = T.run_trial(object(), rows, soc, passes, sources=sources, prices={}, seed=7, apply=False, out_dir=tmp_path, today=DAY,
                         llm=llm_ok, rpm=100000, page_getter=pages_for(), process=fake_process, writer=w, store=st)
    assert w.calls == [] and st.saved == [] and st.decided == [] and s["applied"] is False
    assert s["run_id"] == "trialC-2026-12-06-7"


def test_apply_writes_via_backup_under_one_run_id(tmp_path):
    rows, soc = world()
    w = Writer()
    s, rep = go(tmp_path, rows, soc, apply=True, writer=w)
    assert {kw["run_id"] for _, kw in w.calls} == {"trialC-2026-12-06-7"}
    assert len(w.calls) == s["actions"].get("rewritten", 0) + s["actions"].get("blank", 0)
    blank = [kw for _, kw in w.calls if kw["new_text"] is None]
    assert blank and all(kw["new_quality"] == "blanked" for kw in blank)
    assert all(kw["old_text"].startswith("old ") for _, kw in w.calls)


def test_report_header_fields_and_files(tmp_path):
    rows, soc = world()
    uni = {"live": 1900, "undecided": 1800, "with_stored_text": 0, "need_read": 1800, "hosts": 120, "max_host_rows": 60}
    s, rep = go(tmp_path, rows, soc, universe=uni)
    md = (tmp_path / "trial_50_round_c.md").read_text()
    for needle in ("# Description trial (round C)", "run_id: `trialC-2026-12-06-7`", "outcomes:", "failure reasons by code:",
                   "no_usable_text", "AI calls:", "per event: average", "max", "tokens:", "minutes** for the 50",
                   "## Estimated time for the full run", "About ", "page phase = max(", "AI phase = ", "estimated full run = ",
                   "| id | source | outcome | code | decision | calls | tokens | seconds |", "## Blanks", "### ", "- old: old ",
                   "- new: New text"):
        assert needle in md, needle
    js = json.loads((tmp_path / "trial_50_round_c.json").read_text())
    assert js["summary"]["n"] == 50 and len(js["rows"]) == 50 and js["summary"]["estimate"]["minutes"] >= 0
    assert {"id", "title", "source", "url", "old", "new", "action", "reason", "code", "calls", "tokens", "seconds"} <= set(js["rows"][0])
    assert s["calls_per_event_max"] == 1 and s["ai_calls"] == s["actions"]["rewritten"]
    assert not (tmp_path / "trial_50.md").exists()          # the first trial's report is never touched


def test_ids_rows_are_forced_reported_separately_and_not_in_the_sample(tmp_path):
    rows, soc = world()
    seen = {}

    def proc(row, **kw):
        seen[row["id"]] = kw.get("force")
        return fake_process(row, **kw)
    s, rep = go(tmp_path, rows, soc, ids=[4, 999], process=proc)
    assert seen[4] is True and s["extra_ids"] == [4] and s["ids_missing"] == [999] and s["n"] == 50
    md = (tmp_path / "trial_50_round_c.md").read_text()
    assert "## Extra rows (--ids" in md and md.index("## Extra rows") > md.index("## Rows")
    assert 4 not in {r["id"] for r in json.loads((tmp_path / "trial_50_round_c.json").read_text())["rows"]}


def test_redaction_of_emails_and_phones():
    t = "Contact someone@hospital.example or call +44 20 7946 0958 or 020 7946 0958 for details."
    r = T.redact(t)
    assert "@" not in r and "7946" not in r and "[email]" in r and "[phone]" in r and "details" in r


def test_report_redacts_old_and_new_text(tmp_path):
    rows, soc = world()
    rows[0]["description"] = "Write to a.person@example.org about this event."

    def proc(row, **kw):
        res = fake_process(row, **kw)
        if res.action == "rewritten":
            res.new_text = f"New text, mail x.y@example.org, ring 020 7946 0958. {row['id']}"
        return res
    go(tmp_path, rows, soc, process=proc)
    for name in ("trial_50_round_c.md", "trial_50_round_c.json"):
        body = (tmp_path / name).read_text()
        assert "@example.org" not in body and "7946" not in body


def test_estimate_formula_shows_its_arithmetic():
    from description_batch import RowReport
    rows = [RowReport(id=i, page_outcome="ok", page_seconds=4.0, calls=1 if i % 2 else 0, ai_seconds=2.0 if i % 2 else 0.0,
                      action="rewritten") for i in range(10)]
    uni = {"live": 100, "undecided": 100, "need_read": 100, "hosts": 10, "max_host_rows": 20}
    e = T.estimate_full_run(rows, uni, workers=6, rpm=30)
    # pages: max(100 x 4 / 6, 20 x 4) = 80 s; AI: 100 x 50 % x 1 call = 50 calls; max(50 x 2 / 6, 50 x 60 / 30) = 100 s
    assert e["page_minutes"] == round(80 / 60, 1) and e["ai_minutes"] == round(100 / 60, 1) and e["calls_full"] == 50
    assert any("estimated full run" in x for x in e["lines"])


def test_universe_stats_counts_undecided_and_unread_rows_per_host():
    rows = [{"id": i, "source_id": 1, "source_url": f"https://{'a' if i < 4 else 'b'}.example/{i}"} for i in range(1, 7)]
    stored = {1: ST.StoredPage(1, main_text="t", fingerprint="f", outcome="ok"),
              2: ST.StoredPage(2, desc_fingerprint="x", desc_outcome="unchanged_ok", main_text="t", fingerprint="x", outcome="ok")}
    u = T.universe_stats(rows, stored)
    assert u["live"] == 6 and u["undecided"] == 5 and u["need_read"] == 4 and u["hosts"] == 2 and u["max_host_rows"] == 3


# ---------------------------------------------------------------- FV-B L6: page_detail / issues are redacted too
def test_l6_page_detail_issues_and_reason_are_redacted_in_both_reports(tmp_path):
    rows, soc = world()

    def getter(row, *, source=None, browser=None):
        return PageResult("ok", page_text(row), row["source_url"], "httpx",
                          "contact bob.smith@example.org or 020 7946 0958")

    def proc(row, **kw):
        res = DR.RewriteResult("left", None, "left:rejected_by_check mail z@example.org", kw.get("page"),
                               code="rejected_by_check", calls=1, tokens=10)
        res.checks = {"attempts": [{"issues": ["sentence mentions help@example.org", ["call 020 7946 0958"]]}]}
        return res
    go(tmp_path, rows, soc, process=proc, page_getter=getter)
    for name in ("trial_50_round_c.md", "trial_50_round_c.json"):
        body = (tmp_path / name).read_text()
        assert "@example.org" not in body and "7946" not in body, name
    assert "[email]" in (tmp_path / "trial_50_round_c.md").read_text()


def test_l6_redact_obj_walks_lists_and_dicts():
    out = T.redact_obj({"a": ["x@y.org", ("020 7946 0958", 3)], "b": None})
    assert out == {"a": ["[email]", ["[phone]", 3]], "b": None}


# ---------------------------------------------------------------- FV-B L2: the previous trial's 50 are excluded too
def test_l2_previous_trial_ids_read_from_trial_50_json(tmp_path):
    (tmp_path / "trial_50.json").write_text(json.dumps({"summary": {}, "rows": [{"id": 3446}, {"id": 3016}, {"id": "7"}]}))
    assert T.previous_trial_ids(tmp_path / "trial_50.json") == {3446, 3016, 7}
    assert T.previous_trial_ids(tmp_path / "missing.json") == set()
    (tmp_path / "bad.json").write_text("{not json")
    assert T.previous_trial_ids(tmp_path / "bad.json") == set()


def test_l2_excluded_ids_combine_the_written_rows_and_the_previous_trial(tmp_path):
    (tmp_path / "trial_50.json").write_text(json.dumps({"rows": [{"id": 11}, {"id": 12}]}))

    class C:                                           # description_backups: one written row of the earlier run
        def table(self, name):
            return self

        def select(self, *_): return self
        def eq(self, *_): return self
        def order(self, *_): return self
        def range(self, *_): return self
        def execute(self): return type("R", (), {"data": [{"conference_id": 99}]})
    assert T.excluded_ids(C(), "trial-2026-12-06-20261206", tmp_path / "trial_50.json") == {99, 11, 12}
    rows, soc = world()
    picked, _ = T.select_sample(rows, soc, passes, 50, 7, exclude_ids=T.excluded_ids(C(), "x", tmp_path / "trial_50.json"))
    assert not ({11, 12, 99} & {r["id"] for r in picked})


# ---------------------------------------------------------------- FV-C2 N8f: the exclusion list never fails open
def test_n8f_strict_previous_trial_ids_raises_when_the_file_is_missing_or_bad(tmp_path):
    import pytest
    with pytest.raises(T.ExcludeFileError):
        T.previous_trial_ids(tmp_path / "missing.json", strict=True)
    (tmp_path / "bad.json").write_text("{not json")
    with pytest.raises(T.ExcludeFileError):
        T.previous_trial_ids(tmp_path / "bad.json", strict=True)
    (tmp_path / "ok.json").write_text(json.dumps({"rows": [{"id": 5}]}))
    assert T.previous_trial_ids(tmp_path / "ok.json", strict=True) == {5}


def _reach_marker(monkeypatch):
    """main() past the guard calls rewrite_descriptions._client(); make that a visible marker instead of a database call."""
    import rewrite_descriptions

    class Reached(Exception):
        pass

    def boom():
        raise Reached()
    monkeypatch.setattr(rewrite_descriptions, "_client", boom)
    return Reached


def test_n8f_main_refuses_to_run_when_exclude_run_is_given_and_trial_50_json_is_missing(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(T, "OUT_DIR", tmp_path)                 # no trial_50.json here
    _reach_marker(monkeypatch)
    assert T.main(["--exclude-run", "trial-2026-12-06-20261206"]) == 2
    assert "REFUSED" in capsys.readouterr().err
    assert T.main([]) == 2                                      # the default --exclude-run is non-empty too


def test_n8f_allow_missing_exclude_lets_it_through_and_empty_exclude_run_needs_no_file(tmp_path, monkeypatch):
    import pytest
    monkeypatch.setattr(T, "OUT_DIR", tmp_path)
    Reached = _reach_marker(monkeypatch)
    with pytest.raises(Reached):
        T.main(["--exclude-run", "x", "--allow-missing-exclude"])
    with pytest.raises(Reached):
        T.main(["--exclude-run", ""])


def test_n8f_main_runs_on_when_the_file_is_readable(tmp_path, monkeypatch):
    import pytest
    monkeypatch.setattr(T, "OUT_DIR", tmp_path)
    (tmp_path / "trial_50.json").write_text(json.dumps({"rows": [{"id": 1}]}))
    Reached = _reach_marker(monkeypatch)
    with pytest.raises(Reached):
        T.main(["--exclude-run", "x"])


def test_fvd_report_shows_failures_by_code_and_waiting_vs_gave_up(tmp_path):
    """Owner 2026-12-06: the trial report names the failure codes and how many rows wait for the cooldown vs gave up (3 tries)."""
    import description_store as ST
    from datetime import datetime, timedelta, timezone
    rows, soc = world()
    now = datetime.now(timezone.utc)
    fp = ST.fingerprint("page text of event")

    class St(FakeStore):
        def load(self, client, ids):
            out = {}
            for i in ids:
                if i % 2:       # failed an hour ago: waiting for the cooldown
                    out[i] = ST.StoredPage(i, outcome="ok", main_text="page text of event", fingerprint=fp, desc_fingerprint=fp,
                                           desc_outcome="left:timeout", desc_attempts=1,
                                           desc_decided_at=(now - timedelta(hours=1)).isoformat())
                else:           # three tries: gave up
                    out[i] = ST.StoredPage(i, outcome="ok", main_text="page text of event", fingerprint=fp, desc_fingerprint=fp,
                                           desc_outcome="left:rejected_by_check", desc_attempts=3,
                                           desc_decided_at=(now - timedelta(days=3)).isoformat())
            return out
    sources = {sid: {"id": sid, "society": s} for sid, s in soc.items()}
    s, rep = T.run_trial(object(), rows, soc, passes, sources=sources, prices={}, seed=7, n=50, apply=False, out_dir=tmp_path,
                         today=DAY, llm=llm_ok, rpm=100000, writer=Writer(), store=St(), process=fake_process,
                         page_getter=pages_for())
    assert s["waiting_for_cooldown"] > 0 and s["gave_up"] > 0
    assert s["waiting_for_cooldown"] + s["gave_up"] == s["remembered"] == 50 and s["ai_calls"] == 0
    md = (tmp_path / "trial_50_round_c.md").read_text()
    assert (f"{s['waiting_for_cooldown']} rows waiting for cooldown" in md and f"{s['gave_up']} rows gave up after 3 tries" in md
            and "failure reasons by code:" in md)


def test_fve2_f4_the_community_source_is_never_picked():
    rows, soc = world()
    soc[1000] = "Community"
    rows += [{"id": 9000 + k, "source_id": 1000, "conference_name": f"Community event {k}", "description": "x",
              "source_url": f"https://user{k}.example/e", "start_date": "2027-05-01"} for k in range(30)]
    for seed in range(5):
        picked, _ = T.select_sample(rows, soc, passes, 50, seed=seed)
        assert not [r for r in picked if r["source_id"] == 1000]


def test_fve2_f4_a_community_row_forced_with_ids_is_not_fetched(tmp_path):
    rows, soc = world()
    soc[1000] = "Community"
    rows.append({"id": 9000, "source_id": 1000, "conference_name": "Community event", "description": "x",
                 "source_url": "https://user.example/e", "start_date": "2027-05-01"})
    fetched = []

    def getter(row, *, source=None, browser=None):
        fetched.append(row["id"])
        return PageResult("ok", page_text(row), row["source_url"], "httpx")
    summary, report = go(tmp_path, rows, soc, ids=[9000], page_getter=getter)
    assert 9000 not in fetched and [r.id for r in report.rows if r.id == 9000 and r.action == "skipped"] == [9000]
