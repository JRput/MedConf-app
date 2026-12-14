"""D4-BRK (owner 2026-12-14): the cancellation-label brake.

Owner: "Cancellation HIGH (site-wide alert strip): no more sentence fixes. Add a brake-style safety net instead: if one source
gets 'may be cancelled' on more than 3 events, or more than 20% of its live events, in the same night, hold those labels (don't
show them) and list them in the nightly report as a possible site-wide notice."

The detector (llm_agent.cancel_reading) is untouched. The scraper buffers a run's labels and decides at the end of the run
(scraper._cancel_brake_close); database.hold_cancel_notices records held labels as RD4 held entries (field cancel_notice) that
tools/held_changes.py approve releases through set_cancel_notice. Fake Supabase client, no network."""
import copy

import pytest

import database
import main
import quarantine as Q
import scraper
import source_health_report as sh
from test_database_contract import conf_row
from test_rd4_brake import _env, conf, held, install  # noqa: F401  (the brake tests' autouse env fixture)
from tools import held_changes as HC

NOTE = "This event has been cancelled"
OTHER = "The 2027 meeting has been postponed to May."
SRC = {"id": 14, "source_name": "BTOG", "base_url": "https://btog.org"}


def world(monkeypatch, live=100, stored=None, held_cols=True):
    """`live` live rows of source 14 (ids 1..live), `stored` = {id: cancel_notice already shown}."""
    stored = stored or {}
    rows = [conf_row(id=i, source_id=14, conference_name=f"Event {i}", booking_url=f"https://x.org/e{i}",
                     source_url=f"https://x.org/e{i}", cancel_notice=stored.get(i)) for i in range(1, live + 1)]
    sb = install(monkeypatch, rows=rows, held_cols=held_cols, contract_flags=[])
    monkeypatch.setattr(database, "_CANCEL_NOTICE_COLUMN", {})
    database.reset_contract_flags_cache()
    for i, t in stored.items():                       # a shown label carries its D3 flag
        sb.tables["contract_flags"].append({"conference_id": i, "field": "cancel_notice", "source_id": 14,
                                            "reason_code": "cancel_notice_kept", "detail": t,
                                            "first_flagged_on": "2026-12-13", "last_flagged_on": "2026-12-13"})
    scraper.CANCEL_NOTICES.clear()
    scraper.CANCEL_NOTICE_HOLDS.clear()
    scraper._CANCEL_BUFFER = None
    return sb


@pytest.fixture(autouse=True)
def _clean():
    yield
    scraper.CANCEL_NOTICES.clear()
    scraper.CANCEL_NOTICE_HOLDS.clear()
    scraper._CANCEL_BUFFER = None


def run(sb, reads, summary=None):
    """One scrape_source run's label path: `reads` = [(id, notice)] own-page reads (notice '' = read, no notice)."""
    summary = summary if summary is not None else {}
    scraper._cancel_brake_open(SRC)
    for cid, notice in reads:
        existing = copy.deepcopy(conf(sb, cid))
        scraper._apply_cancel_notice(SRC, cid, existing, notice, f"https://x.org/e{cid}", f"Event {cid}", None)
    scraper._cancel_brake_close(SRC, summary)
    return summary


def shown(sb):
    return {r["id"]: r["cancel_notice"] for r in sb.tables["conferences"] if r.get("cancel_notice")}


def label_flags(sb):
    return sorted(f["conference_id"] for f in sb.tables["contract_flags"] if f.get("field") == "cancel_notice")


def label_holds(sb, open_only=True):
    return [h for h in held(sb) if h.get("field") == "cancel_notice" and (not open_only or not h.get("decided_at"))]


# ============================================================================ the rule
@pytest.mark.parametrize("n,live,trips", [(3, 100, False), (4, 100, True), (1, 8, False), (2, 8, True), (2, 10, False),
                                          (3, 15, False), (3, 14, True), (1, 4, True), (1, 5, False), (1, 0, True)])
def test_rule_more_than_3_or_more_than_20_percent_of_live(n, live, trips):
    assert database.cancel_brake_trips(n, live) is trips


def test_limit_is_min_of_3_and_a_fifth_of_live():
    assert [database.cancel_brake_limit(x) for x in (0, 4, 5, 8, 10, 15, 100)] == [0, 0, 1, 1, 2, 3, 3]


# ============================================================================ above the limit: nothing shown, all held
def test_four_notices_in_one_run_none_shown_all_held_and_reported(monkeypatch, caplog):
    sb = world(monkeypatch, live=100)
    s = run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    assert shown(sb) == {} and label_flags(sb) == []                           # D3 code: 4 labels + 4 flags
    assert all(conf(sb, i)["archived"] is False for i in (1, 2, 3, 4))
    h = label_holds(sb)
    assert sorted(x["conference_id"] for x in h) == [1, 2, 3, 4]
    one = next(x for x in h if x["conference_id"] == 1)
    assert one["reason_code"] == database.CANCEL_HOLD_REASON and one["table_name"] == "conferences"
    assert one["old_value"] is None
    nv = one["new_value"]
    assert nv["proposed"] == NOTE and nv["written"] == NOTE and nv["cancel_brake"] is True
    assert nv["held"] == {"live": 100, "limit": 3, "changes": 4} and nv["booking_url"] == "https://x.org/e1"
    assert nv["group"].endswith("|1|cancel_notice") and nv["taken_down"] is None
    assert scraper.CANCEL_NOTICES == [] and main.cancel_notice_lines(14) == []
    lines = main.cancel_hold_lines(14)
    assert lines[0] == ("CANCEL NOTICE HELD — possible site-wide notice: source 14, 4 events (of 100 live), "
                        f"sentence: {NOTE}")
    assert lines[1:] == [f"  held #{i} 'Event {i}'" for i in (1, 2, 3, 4)]
    assert main.cancel_hold_lines(15) == []
    assert s["error_details"] == "CANCEL NOTICE HELD 4 of 100 live (possible site-wide notice)"
    with caplog.at_level("WARNING"):
        main.log_cancel_notice_report(14, header="Source 14")
    assert "Source 14: cancellation labels HELD by the label brake (none shown)" in caplog.text
    assert lines[0] in caplog.text


def test_long_sentence_is_cut_at_120_characters_in_the_report(monkeypatch):
    sb = world(monkeypatch, live=100)
    long = "Unfortunately the annual winter symposium on paediatric cardiology in the north of England " * 3
    run(sb, [(i, long) for i in (1, 2, 3, 4)])
    head = main.cancel_hold_lines(14)[0]
    sentence = head.split("sentence: ", 1)[1]
    assert len(sentence) == 120 and sentence.endswith("…")


def test_three_notices_are_all_shown_exactly_as_before(monkeypatch):
    sb = world(monkeypatch, live=100)
    calls = []
    real = database.set_cancel_notice
    monkeypatch.setattr(database, "set_cancel_notice",
                        lambda ctx, cid, text, **k: calls.append((cid, text, k)) or real(ctx, cid, text, **k))
    s = run(sb, [(i, NOTE) for i in (1, 2, 3)])
    assert calls == [(i, NOTE, {"source_id": 14, "booking_url": f"https://x.org/e{i}", "stored": None}) for i in (1, 2, 3)]
    assert shown(sb) == {1: NOTE, 2: NOTE, 3: NOTE} and label_flags(sb) == [1, 2, 3]
    assert label_holds(sb) == [] and main.cancel_hold_lines() == [] and "error_details" not in s
    assert main.cancel_notice_lines(14) == [f"CANCEL NOTICE source 14 #{i} 'Event {i}' ({NOTE}) [new]" for i in (1, 2, 3)]


def test_twenty_percent_rule_on_a_small_source(monkeypatch):
    sb = world(monkeypatch, live=8)
    run(sb, [(1, NOTE), (2, NOTE)])                                            # 2 of 8 = 25 %
    assert shown(sb) == {} and sorted(x["conference_id"] for x in label_holds(sb)) == [1, 2]
    assert main.cancel_hold_lines(14)[0].startswith("CANCEL NOTICE HELD — possible site-wide notice: source 14, 2 events "
                                                    "(of 8 live)")
    sb = world(monkeypatch, live=8)
    run(sb, [(1, NOTE)])                                                       # 1 of 8 = 12.5 %
    assert shown(sb) == {1: NOTE} and label_holds(sb) == [] and main.cancel_hold_lines() == []


def test_reads_without_a_notice_do_not_count_and_still_clear_at_once(monkeypatch):
    sb = world(monkeypatch, live=10, stored={9: OTHER})
    run(sb, [(1, NOTE), (2, ""), (3, ""), (9, "")])                            # 1 label of 10 live; #9 cleared
    assert shown(sb) == {1: NOTE} and label_flags(sb) == [1] and label_holds(sb) == []


def test_the_same_event_read_twice_counts_once(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(1, NOTE), (2, NOTE), (3, NOTE), (3, NOTE), (1, NOTE)])
    assert shown(sb) == {1: NOTE, 2: NOTE, 3: NOTE} and label_holds(sb) == []


def test_reconfirmed_labels_count_and_same_sentence_ones_are_taken_down(monkeypatch):
    """Standing labels re-read tonight count; when the brake trips they are taken down (sentence kept in the hold)."""
    sb = world(monkeypatch, live=100, stored={1: NOTE, 2: NOTE})
    run(sb, [(1, NOTE), (2, NOTE), (3, NOTE), (4, NOTE)])
    assert shown(sb) == {} and label_flags(sb) == []
    h = {x["conference_id"]: x for x in label_holds(sb)}
    assert sorted(h) == [1, 2, 3, 4]
    assert h[1]["old_value"] is None and h[1]["new_value"]["taken_down"] == NOTE and h[1]["new_value"]["proposed"] == NOTE
    assert "  taken down #1 'Event 1'" in main.cancel_hold_lines(14)


# ============================================================================ earlier labels of the source
def test_earlier_label_with_the_same_sentence_is_taken_down(monkeypatch):
    sb = world(monkeypatch, live=100, stored={50: "THIS EVENT   has been CANCELLED", 51: NOTE})
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    assert 50 not in shown(sb) and 51 not in shown(sb)
    assert label_flags(sb) == []                                                # their D3 flags cleared with them
    h = {x["conference_id"]: x for x in label_holds(sb)}
    assert sorted(h) == [1, 2, 3, 4, 50, 51]
    assert h[50]["old_value"] is None and h[50]["new_value"]["proposed"] == "THIS EVENT has been CANCELLED"
    assert h[50]["new_value"]["taken_down"] == "THIS EVENT has been CANCELLED" and h[50]["new_value"]["booking_url"] is None
    lines = main.cancel_hold_lines(14)
    assert "  taken down #50 'Event 50'" in lines and "  taken down #51 'Event 51'" in lines
    assert conf(sb, 50)["archived"] is False


def test_earlier_label_with_a_different_sentence_is_untouched(monkeypatch):
    sb = world(monkeypatch, live=100, stored={60: OTHER})
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    assert shown(sb) == {60: OTHER} and label_flags(sb) == [60]
    assert 60 not in {x["conference_id"] for x in label_holds(sb)}


def test_archived_row_with_the_same_sentence_is_not_touched(monkeypatch):
    sb = world(monkeypatch, live=100, stored={70: NOTE})
    conf(sb, 70)["archived"] = True
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    assert shown(sb) == {70: NOTE} and conf(sb, 70)["archived"] is True


def test_a_read_row_whose_stored_label_differs_keeps_it_while_held(monkeypatch):
    sb = world(monkeypatch, live=100, stored={1: OTHER})
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    assert shown(sb) == {1: OTHER}
    h = next(x for x in label_holds(sb) if x["conference_id"] == 1)
    assert h["old_value"] == OTHER and h["new_value"]["proposed"] == NOTE


# ============================================================================ release / reject through the approval tool
def test_release_via_the_approval_path_writes_the_notice_as_set_cancel_notice_would(monkeypatch):
    sb = world(monkeypatch, live=100, stored={50: NOTE})
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    calls = []
    real = database.set_cancel_notice
    monkeypatch.setattr(database, "set_cancel_notice",
                        lambda ctx, cid, text, **k: calls.append((cid, text, k.get("booking_url"))) or real(ctx, cid, text, **k))
    rows = HC.select(sb, source=14, field="cancel_notice")
    assert len(rows) == 5
    dry = HC.approve(database, sb, rows, apply=False)
    assert dry["counts"] == {"would_apply": 5} and shown(sb) == {}
    res = HC.approve(database, sb, rows, apply=True)
    assert res["counts"] == {"applied": 5}
    assert shown(sb) == {i: NOTE for i in (1, 2, 3, 4, 50)} and label_flags(sb) == [1, 2, 3, 4, 50]
    assert sorted(calls) == [(i, NOTE, f"https://x.org/e{i}") for i in (1, 2, 3, 4)] + [(50, NOTE, None)]
    flag = next(f for f in sb.tables["contract_flags"] if f["conference_id"] == 1)
    assert flag["reason_code"] == "cancel_notice_kept" and flag["detail"] == f"{NOTE} (https://x.org/e1)"
    assert all(x["decision"] == "approved" for x in label_holds(sb, open_only=False))
    assert all(conf(sb, i)["archived"] is False for i in (1, 2, 3, 4, 50))


def test_release_of_a_row_changed_since_is_superseded_not_written(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    conf(sb, 2)["cancel_notice"] = OTHER                                       # a later run under the limit showed another
    res = HC.approve(database, sb, HC.select(sb, source=14, field="cancel_notice"), apply=True)
    assert res["counts"] == {"applied": 3, "changed_since": 1}
    assert shown(sb) == {1: NOTE, 2: OTHER, 3: NOTE, 4: NOTE}
    assert next(x for x in label_holds(sb, open_only=False) if x["conference_id"] == 2)["decision"] == "superseded"


def test_approving_labels_never_applies_other_held_fields_of_the_row(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    run_id = label_holds(sb)[0]["run_id"]
    Q.record_held(sb, [Q.make_row(run_id=run_id, source_id=14, table_name="conferences", reason_code="replaced",
                                  writer="scraper", row_id=1, conference_id=1, field="city", old_value="Leeds",
                                  new_value={"proposed": "York", "written": "York", "key": '"York"',
                                             "group": f"{run_id}|1"})])
    HC.approve(database, sb, HC.select(sb, source=14, field="cancel_notice"), apply=True)
    assert conf(sb, 1)["cancel_notice"] == NOTE and conf(sb, 1)["city"] == "Leeds"
    assert [h["field"] for h in held(sb) if not h.get("decided_at")] == ["city"]


def test_rejected_labels_are_not_recorded_again_by_the_next_tripped_run(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    HC.reject(sb, HC.select(sb, source=14, field="cancel_notice"), apply=True, db=database)
    scraper.CANCEL_NOTICE_HOLDS.clear()
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    assert shown(sb) == {} and label_holds(sb) == [] and len(label_holds(sb, open_only=False)) == 4
    assert main.cancel_hold_lines(14)[0].startswith("CANCEL NOTICE HELD")         # still reported, still not shown


def test_the_same_labels_held_again_are_not_duplicated(monkeypatch):
    sb = world(monkeypatch, live=100, stored={50: NOTE})
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])                                 # the next night: same strip
    assert sorted(x["conference_id"] for x in label_holds(sb)) == [1, 2, 3, 4, 50]


# ============================================================================ fail safe
def test_no_hold_record_means_nothing_written_and_nothing_taken_down(monkeypatch, caplog):
    sb = world(monkeypatch, live=100, stored={50: NOTE}, held_cols=False)
    with caplog.at_level("ERROR"):
        run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    assert shown(sb) == {50: NOTE} and label_flags(sb) == [50]                 # nothing lost, nothing new shown
    assert "hold records not written" in caplog.text
    assert any(line.startswith("  ERROR: hold records not written") for line in main.cancel_hold_lines(14))


def test_live_count_failure_holds_the_labels(monkeypatch):
    sb = world(monkeypatch, live=100)
    monkeypatch.setattr(database, "count_live_events", lambda sid: (_ for _ in ()).throw(RuntimeError("down")))
    run(sb, [(1, NOTE)])
    assert shown(sb) == {} and [x["conference_id"] for x in label_holds(sb)] == [1]


def test_outside_a_run_a_notice_is_written_at_once_as_d3(monkeypatch):
    sb = world(monkeypatch, live=1)
    scraper._apply_cancel_notice(SRC, 1, copy.deepcopy(conf(sb, 1)), NOTE, "https://x.org/e1", "Event 1", None)
    assert shown(sb) == {1: NOTE} and label_holds(sb) == []


def test_a_run_of_another_source_does_not_buffer(monkeypatch):
    sb = world(monkeypatch, live=1)
    scraper._cancel_brake_open({"id": 99})
    scraper._apply_cancel_notice(SRC, 1, copy.deepcopy(conf(sb, 1)), NOTE, "https://x.org/e1", "Event 1", None)
    assert shown(sb) == {1: NOTE}
    scraper._cancel_brake_close({"id": 99}, {})


# ============================================================================ end to end through scrape_source
from test_scraper_contract import FakeAgent, Ext as SExt, World, _detail, _live, _stored, on, new_mod, stamp  # noqa: E402,F401


def _scrape(monkeypatch, sb, ids, notice):
    rows = [_stored(url=f"https://x.org/e{i}", id=i, conference_name=f"Event {i}", last_detail_at=stamp(-9),
                    cancel_notice=conf(sb, i).get("cancel_notice")) for i in ids]
    details = {}
    for r in rows:
        d = _detail(r["source_url"], conference_name=r["conference_name"])
        d["_cancel_notice"] = notice
        details[r["source_url"]] = d
    w = World({r["source_url"]: r for r in rows})
    w.install(new_mod, monkeypatch, FakeAgent([{"title": f"Event {r['id']} changed", "booking_url": r["source_url"]}
                                               for r in rows], details, SExt()), contract_api=True)
    monkeypatch.setattr(new_mod, "_source_rows", _live({r["source_url"]: r for r in rows}))
    return w, new_mod.scrape_source(dict(SRC))


def test_scrape_source_with_four_notices_shows_none(monkeypatch, on):
    sb = world(monkeypatch, live=100)
    w, s = _scrape(on, sb, [1, 2, 3, 4], NOTE)
    assert shown(sb) == {} and sorted(x["conference_id"] for x in label_holds(sb)) == [1, 2, 3, 4]
    assert [c for c in w.of("update_conference") if c[1][1].get("archived") is True] == []
    assert s["error_details"].startswith("CANCEL NOTICE HELD 4 of 100 live (possible site-wide notice)")
    assert main.cancel_hold_lines(14)[0].startswith("CANCEL NOTICE HELD — possible site-wide notice: source 14, 4 events")
    assert scraper._CANCEL_BUFFER is None


def test_scrape_source_with_three_notices_shows_all(monkeypatch, on):
    sb = world(monkeypatch, live=100)
    _w, s = _scrape(on, sb, [1, 2, 3], NOTE)
    assert shown(sb) == {1: NOTE, 2: NOTE, 3: NOTE} and label_holds(sb) == []
    assert "CANCEL NOTICE HELD" not in str(s.get("error_details") or "")


# ============================================================================ source health
def test_health_lists_held_sources_amber_with_the_count():
    rows = [{"id": 1, "source_id": 14, "conference_id": c, "field": "cancel_notice", "reason_code": "cancel_notice_held",
             "new_value": {"proposed": NOTE}, "held_at": "2026-12-14T02:00:00+00:00", "decided_at": None} for c in (1, 2, 3, 4)]
    rows.append({"id": 9, "source_id": 14, "conference_id": 5, "field": "cancel_notice", "reason_code": "cancel_notice_held",
                 "new_value": {"proposed": NOTE}, "held_at": "x", "decided_at": "y"})           # decided: not counted
    holds = sh.cancel_holds_summary(rows)
    assert holds == {14: {"n": 4, "sentences": [NOTE]}}
    p = {"live_events": 100, "cancel_notice_held": {"n": 4, "sentences": [NOTE]}}
    rag, reasons = sh.rag_for(p, enforced=False)
    assert rag == "amber" and any(r.startswith("CANCEL NOTICE HELD — possible site-wide notice: 4 cancellation label(s) "
                                               "held") for r in reasons)
    assert sh.payload_schema_violations({**{k: None for k in sh.PAYLOAD_SCHEMA},
                                         "cancel_notice_held": {"n": 4, "sentences": [NOTE]}}) == []


def test_health_load_held_leaves_label_holds_to_their_own_reason(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    assert sh.load_held(sb) == {}
    assert sh.load_cancel_holds(sb) == {14: {"n": 4, "sentences": [NOTE]}}


def test_health_markdown_lists_held_sources():
    payload = {"source_name": "BTOG", "rag": "amber", "rag_reasons": ["x"], "live_events": 100, "sessions": 0,
               "freshness": None, "accuracy": {}, "contradictions": {}, "flags": {}, "descriptions": {},
               "cancel_notice_held": {"n": 4, "sentences": [NOTE]}}
    md = sh.render_markdown("2026-12-14", {14: payload}, True, "dry", None)
    assert "Cancellation labels HELD (possible site-wide notice, not shown): 4 on 1 source(s)" in md
    assert f"| 14 | 4 | {NOTE} |" in md
