"""Ticket E4: the nightly description safety net (tools/description_safety_net.py). Code only; fakes for the database, the store and
the writer. Covers: trim vs blank, the order flag -> blank, a queued row really being picked up by the nightly fill, the dry run,
the circuit breaker, the job summary, and the workflow job."""
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))

import description_quality as Q
import description_safety_net as NET
import description_store
from remediator import detector
from remediator.fixers import description as F

GOOD = ("The Spring Urology Meeting brings together surgeons and trainees to discuss stone management and robotic surgery. "
        "It is aimed at urology consultants and registrars.")
FEE = GOOD + " Early bird registration costs £250 per delegate."
LOGIN = "Log in to your account to view this event and book your place."
COOKIES = "Please accept cookies to continue using this site."


def row(i, text, **kw):
    r = {"id": i, "conference_name": "Spring Urology Meeting", "city": "Leeds", "venue_name": None, "start_date": "2027-05-01",
         "end_date": "2027-05-02", "source_id": 3, "description": text, "description_quality": "rewritten"}
    r.update(kw)
    return r


class Store:
    def __init__(self, order, flag_ok=True):
        self.order, self.flag_ok, self.flagged = order, flag_ok, []

    def flag_for_rewrite(self, client, cid, reason):
        self.order.append(("flag", cid))
        if self.flag_ok:
            self.flagged.append((cid, reason))
        return self.flag_ok


class Writer:
    def __init__(self, order, ok=True):
        self.order, self.ok, self.calls = order, ok, []

    def __call__(self, client, cid, **kw):
        self.order.append(("write", cid))
        self.calls.append((cid, kw))
        return self.ok


def go(rows, *, apply=True, flag_ok=True, writer_ok=True, **kw):
    order, lines = [], []
    store, writer = Store(order, flag_ok), Writer(order, writer_ok)
    after_rows = kw.pop("after_rows", None)
    res = NET.run(object(), apply=apply, rows=rows, prices={}, store=store, writer=writer, run_id="safety-net-test",
                  reload=(lambda: after_rows) if after_rows is not None else None, out=lines.append, **kw)
    return res, store, writer, order, lines


# ---------------------------------------------------------------- the scan

def test_scan_judges_only_live_non_empty_unprotected_texts():
    rows = [row(1, GOOD), row(2, LOGIN), row(3, None), row(4, "   "), row(5, LOGIN, description_quality="blanked_wrong_info")]
    fails, errors = NET.failing_rows(rows)
    assert [r["id"] for r, _ in fails] == [2] and fails[0][1].reason == "account_prompt" and errors == []


def test_a_checker_crash_is_counted_and_never_judged_failing(monkeypatch):
    monkeypatch.setattr(Q, "describes_event", lambda t, r: (_ for _ in ()).throw(RuntimeError("boom")))
    fails, errors = NET.failing_rows([row(1, LOGIN)])
    assert fails == [] and errors == [1]


# ---------------------------------------------------------------- trim vs blank

def test_plan_trims_when_a_text_that_describes_the_event_is_left_and_blanks_otherwise():
    r_fee, r_login = row(1, FEE), row(2, LOGIN)
    p1 = NET.plan_for(r_fee, Q.describes_event(FEE, r_fee))
    assert p1.action == "trim" and "£250" not in p1.new_text and p1.new_text.startswith("The Spring Urology Meeting")
    assert "fee_sentence" in p1.removed and p1.reason.startswith("trimmed:") and "not_description:price_promo" in p1.reason
    p2 = NET.plan_for(r_login, Q.describes_event(LOGIN, r_login))
    assert p2.action == "blank" and p2.new_text is None and p2.reason == "not_description:account_prompt"


def test_apply_trims_through_the_backup_writer_and_blanks_and_queues_the_rest():
    rows = [row(1, FEE), row(2, LOGIN), row(3, GOOD), row(4, COOKIES)]
    res, store, writer, order, lines = go(rows, after_rows=[row(1, GOOD), row(2, None), row(3, GOOD), row(4, None)])
    by = {cid: kw for cid, kw in writer.calls}
    assert sorted(by) == [1, 2, 4]                                   # the good text is never touched
    assert by[1]["new_quality"] == "rewritten" and "£250" not in by[1]["new_text"] and by[1]["old_text"] == FEE
    assert by[1]["run_id"] == "safety-net-test" and by[1]["reason"].startswith("trimmed:")
    for cid, why in ((2, "not_description:account_prompt"), (4, "not_description:consent_text")):
        assert by[cid]["new_text"] is None and by[cid]["new_quality"] == "empty" and by[cid]["reason"] == why
    assert store.flagged == [(2, "not_description"), (4, "not_description")]       # only the blanks are queued
    assert (res["before"], res["after"], res["trimmed"], res["blanked"], res["flagged"]) == (3, 0, 1, 2, 2)
    assert any("failing positive check before: 3, after: 0" in x for x in lines)


def test_a_blank_is_flagged_BEFORE_it_is_written_and_a_failed_flag_leaves_the_text():
    res, store, writer, order, _ = go([row(2, LOGIN)])
    assert order == [("flag", 2), ("write", 2)]
    res, store, writer, order, _ = go([row(2, LOGIN)], flag_ok=False)
    assert writer.calls == [] and res["flag_failed"] == 1 and res["blanked"] == 0


def test_a_lost_compare_and_swap_is_counted_not_trimmed():
    res, _, writer, _, _ = go([row(1, FEE), row(2, LOGIN)], writer_ok=False)
    assert res["trimmed"] == 0 and res["blanked"] == 0 and res["skipped"] == 2


def test_after_is_counted_from_a_fresh_read_not_assumed():
    res, *_ = go([row(2, LOGIN)], after_rows=[row(2, LOGIN)])        # the write did not take
    assert res["before"] == 1 and res["after"] == 1


# ---------------------------------------------------------------- dry run, breaker, summary

def test_dry_run_writes_nothing_and_projects_the_result():
    res, store, writer, order, lines = go([row(1, FEE), row(2, LOGIN), row(3, GOOD)], apply=False)
    assert writer.calls == [] and order == [] and store.flagged == []
    assert (res["would_trim"], res["would_blank"], res["before"], res["after"]) == (1, 1, 2, 0)
    assert any("failing positive check before: 2, after: 0 (dry run: projected, nothing written)" in x for x in lines)


def test_the_circuit_breaker_refuses_to_change_anything():
    rows = [row(i, LOGIN) for i in range(1, 6)]
    res, store, writer, order, lines = go(rows, max_changes=3)
    assert res["refused"] and writer.calls == [] and order == [] and any("REFUSED" in x for x in lines)


def test_the_job_summary_carries_counts_and_ids_but_no_description_text(tmp_path, monkeypatch):
    summ = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summ))
    secret = "Log in to your account, write to jane.doe@example.org or call +44 20 7946 0958 to view this event."
    go([row(7, secret)], after_rows=[row(7, None)])
    text = summ.read_text()
    assert "before: **1**, after: **0**" in text and "7" in text and "account_prompt" in text
    assert "jane.doe" not in text and "7946" not in text and "Log in" not in text


def test_the_log_carries_no_description_text_without_examples():
    _, _, _, _, lines = go([row(7, "Log in to your account, write to jane.doe@example.org to view this event.")], apply=False)
    assert "jane.doe" not in "\n".join(lines)


def test_examples_are_redacted_and_only_on_request():
    _, _, _, _, lines = go([row(7, "Log in to your account, write to jane.doe@example.org to view this event.")], apply=False, examples=1)
    joined = "\n".join(lines)
    assert "jane.doe" not in joined and "[email]" in joined


# ---------------------------------------------------------------- the nightly fill really picks a queued row up

QUEUED_ROW = {"id": 1, "conference_name": "Spring Urology Meeting", "description": None, "description_quality": NET.BLANK_QUALITY,
              "source_id": 7, "source_url": "https://x.org/a", "event_format": "online", "event_type": "conference"}


def test_a_safety_net_blank_is_a_description_gap_for_the_remediator_and_a_deliberate_blank_is_not():
    assert "description" in detector.detect_gaps(dict(QUEUED_ROW), True)
    assert not F.is_deliberately_blank(QUEUED_ROW)
    for q in ("blanked", "blanked_wrong_info"):                      # why the net codes its blank 'empty'
        row_q = {**QUEUED_ROW, "description_quality": q}
        assert "description" not in detector.detect_gaps(row_q, True) and F.is_deliberately_blank(row_q)


def test_the_fill_takes_a_queued_row_even_when_its_page_fingerprint_was_decided_before(monkeypatch):
    from test_remediator_description import FILL_ROW, REWRITTEN, _FillStore, _fill, _stored
    row_q = {**FILL_ROW, "description_quality": NET.BLANK_QUALITY}
    queued = _stored()
    queued.desc_fingerprint, queued.desc_outcome = queued.fingerprint, f"flagged:{NET.FLAG_REASON}"
    assert F.is_queued(queued) and not F._remembered(queued) and F._due_by_store(queued)
    _, seen, writes, _, store, _ = _fill(monkeypatch, row_q, REWRITTEN, store=_FillStore(queued))
    assert "row" in seen and seen["force"] is True and len(writes) == 1
    assert writes[0][1]["new_text"] == REWRITTEN.new_text and writes[0][1]["old_text"] is None
    # the same row WITHOUT the flag, decided at this fingerprint, is skipped: the flag is what queues it
    decided = _stored()
    decided.desc_fingerprint, decided.desc_outcome = decided.fingerprint, "unchanged_ok"
    assert F._remembered(decided)
    _, seen2, writes2, _, _, _ = _fill(monkeypatch, row_q, REWRITTEN, store=_FillStore(decided))
    assert "row" not in seen2 and writes2 == []


def test_a_queued_failure_follows_the_ordinary_retry_rule():
    sp = description_store.StoredPage(conference_id=1, outcome="ok", main_text="x", fingerprint="f1", desc_fingerprint="f1",
                                      desc_outcome="left:timeout:forced", desc_attempts=3)
    assert F.is_queued(sp) is False and F._remembered(sp)             # three tries at this page: not retried until it changes


# ---------------------------------------------------------------- the workflow job

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"


def test_the_workflow_job_is_modelled_on_the_fact_check_job():
    wf = yaml.safe_load((WORKFLOWS / "remediator-daily.yml").read_text())
    job, ref = wf["jobs"]["description-safety-net"], wf["jobs"]["description-fact-check"]
    for k in ("needs", "continue-on-error", "permissions", "if", "runs-on", "timeout-minutes"):
        assert job.get(k) == ref.get(k), k
    assert job["permissions"] == {"contents": "read"}
    run = [s for s in job["steps"] if "description_safety_net.py" in str(s.get("run", ""))]
    assert len(run) == 1 and run[0]["run"].strip() == "python tools/description_safety_net.py --apply"
    # no AI keys: code only; the one contract switch is passed from the repository variable (security review V1b M3)
    assert set(run[0]["env"]) == {"SUPABASE_URL", "SUPABASE_KEY", "DATA_CONTRACT_SOURCES"}
    assert run[0]["env"]["DATA_CONTRACT_SOURCES"] == "${{ vars.DATA_CONTRACT_SOURCES }}"


def test_no_workflow_switches_the_rewrite_on_and_the_scrape_hook_only_in_the_scrape_step():
    # owner decision 2026-12-06: DESCRIPTION_AT_SCRAPE is on in the nightly scrape step only; DESCRIPTION_REWRITE stays off
    at_scrape = []
    for p in WORKFLOWS.glob("*.yml"):
        wf = yaml.safe_load(p.read_text())
        envs = [("<workflow>", wf.get("env") or {})]
        for name, job in (wf.get("jobs") or {}).items():
            envs.append((name, job.get("env") or {}))
            envs += [(f"{name}:{s.get('name')}", s.get("env") or {}) for s in job.get("steps", [])]
        for where, e in envs:
            assert "DESCRIPTION_REWRITE" not in e, (p.name, where)
            if "DESCRIPTION_AT_SCRAPE" in e:
                at_scrape.append((p.name, where, str(e["DESCRIPTION_AT_SCRAPE"]), str(e.get("DESCRIPTION_SCRAPE_MAX_SECONDS"))))
    assert len(at_scrape) == 1, at_scrape
    wf_name, where, value, max_seconds = at_scrape[0]
    assert wf_name == "scrape-daily.yml" and where.startswith("scrape:Scrape group"), at_scrape
    assert value == "1" and max_seconds == "300"
