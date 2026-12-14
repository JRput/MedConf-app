"""D4-BRK (owner 2026-12-14): the cancellation-label brake.

Owner: "Cancellation HIGH (site-wide alert strip): no more sentence fixes. Add a brake-style safety net instead: if one source
gets 'may be cancelled' on more than 3 events in the same night, hold those labels (don't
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
@pytest.mark.parametrize("n,trips", [(0, False), (1, False), (2, False), (3, False), (4, True), (10, True)])
def test_rule_only_more_than_3_labels_trip(n, trips):
    assert database.cancel_brake_trips(n) is trips


def test_limit_is_a_flat_3():
    assert database.CANCEL_BRAKE_MAX_EVENTS == 3 and not hasattr(database, "CANCEL_BRAKE_SHARE_DIVISOR")


@pytest.mark.parametrize("live,n,shown_n", [(4, 1, 1), (1, 1, 1), (100, 3, 3), (200, 4, 0), (4, 4, 0)])
def test_rt3_share_condition_dropped_end_to_end(monkeypatch, live, n, shown_n):
    sb = world(monkeypatch, live=live)
    run(sb, [(i, NOTE) for i in range(1, n + 1)])
    assert len(shown(sb)) == shown_n
    assert len(label_holds(sb)) == (n if shown_n == 0 else 0)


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
    assert lines[0] == ("CANCEL NOTICE HELD — possible site-wide notice: source 14, 4 events (of 100 live; 4 proposed "
                        f"tonight, 0 already shown with the same sentence), sentence: {NOTE}")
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


def test_small_source_shows_up_to_3_labels_and_holds_4(monkeypatch):
    sb = world(monkeypatch, live=8)
    run(sb, [(1, NOTE), (2, NOTE)])                                            # 2 of 8 = 25 %: no share rule any more
    assert shown(sb) == {1: NOTE, 2: NOTE} and label_holds(sb) == [] and main.cancel_hold_lines() == []
    sb = world(monkeypatch, live=8)
    run(sb, [(1, NOTE), (2, NOTE), (3, NOTE), (4, NOTE)])
    assert shown(sb) == {} and sorted(x["conference_id"] for x in label_holds(sb)) == [1, 2, 3, 4]
    assert main.cancel_hold_lines(14)[0].startswith("CANCEL NOTICE HELD — possible site-wide notice: source 14, 4 events "
                                                    "(of 8 live; 4 proposed tonight")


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
    """Release = the column value + the 'cancel_notice_kept' flag set_cancel_notice writes (fix wave 1 L1: through a
    compare-and-swap writer, _release_cancel_label)."""
    sb = world(monkeypatch, live=100, stored={50: NOTE})
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    rows = HC.select(sb, source=14, field="cancel_notice")
    assert len(rows) == 5
    dry = HC.approve(database, sb, rows, apply=False)
    assert dry["counts"] == {"would_apply": 5} and shown(sb) == {}
    res = HC.approve(database, sb, rows, apply=True)
    assert res["counts"] == {"applied": 5}
    assert shown(sb) == {i: NOTE for i in (1, 2, 3, 4, 50)} and label_flags(sb) == [1, 2, 3, 4, 50]
    assert next(f for f in sb.tables["contract_flags"] if f["conference_id"] == 50)["detail"] == NOTE   # no booking url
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
    # fix wave 1 (H2): rejected labels are neither shown nor counted nor recorded again (nothing new to report)
    assert shown(sb) == {} and label_holds(sb) == [] and len(label_holds(sb, open_only=False)) == 4
    assert main.cancel_hold_lines(14) == []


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


def test_live_count_failure_no_longer_decides_the_brake(monkeypatch):
    """R-T3: the live count only feeds the report now; the trip is n > 3 alone."""
    sb = world(monkeypatch, live=100)
    monkeypatch.setattr(database, "count_live_events", lambda sid: (_ for _ in ()).throw(RuntimeError("down")))
    run(sb, [(1, NOTE)])
    assert shown(sb) == {1: NOTE} and label_holds(sb) == []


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


# ============================================================================ fix wave 1 (blind review D4-BRK)
# Each test below is one of the reviewer's probes (scratchpad d4rev/test_d4_probe.py) or a finding, turned around: it FAILS on
# 21e3d28 and passes after the fix.
def test_fix1_h1_drip_bypass_weekly_rotation_never_labels_every_event(monkeypatch):
    """Probe test_drip_bypass: 14 live far-off events behind a site-wide strip, the weekly rotation re-reads 2 a night.
    21e3d28: every night is 2 labels (2*5 <= 14), the brake never trips and all 14 end up labelled."""
    sb = world(monkeypatch, live=14)
    for night in range(7):
        run(sb, [(i, NOTE) for i in (night * 2 + 1, night * 2 + 2)])
        assert len(shown(sb)) <= 2                     # at most the first night's two before the brake sees the strip
    assert shown(sb) == {}
    assert sorted(x["conference_id"] for x in label_holds(sb)) == list(range(1, 15))


def test_fix1_h1_drip_on_a_21_event_source_reading_3_a_night(monkeypatch):
    sb = world(monkeypatch, live=21)
    run(sb, [(i, NOTE) for i in (1, 2, 3)])            # 3 labels, 15 <= 21: shown (nothing else carries the sentence)
    assert shown(sb) == {1: NOTE, 2: NOTE, 3: NOTE}
    run(sb, [(i, NOTE) for i in (4, 5, 6)])            # 3 proposed + 3 already shown = 6 > 3
    assert shown(sb) == {} and sorted(x["conference_id"] for x in label_holds(sb)) == [1, 2, 3, 4, 5, 6]


def test_fix1_h1_report_states_proposed_and_already_shown_counts(monkeypatch):
    sb = world(monkeypatch, live=100, stored={5: NOTE, 6: NOTE})
    s = run(sb, [(1, NOTE), (2, NOTE)])                # 21e3d28: 2 labels of 100 live -> shown
    assert shown(sb) == {}
    lines = main.cancel_hold_lines(14)
    assert lines[0] == ("CANCEL NOTICE HELD — possible site-wide notice: source 14, 4 events (of 100 live; 2 proposed "
                        f"tonight, 2 already shown with the same sentence), sentence: {NOTE}")
    assert "  taken down #5 'Event 5'" in lines and "  taken down #6 'Event 6'" in lines
    assert s["error_details"] == "CANCEL NOTICE HELD 4 of 100 live (possible site-wide notice)"


def test_fix1_h1_a_single_new_label_with_other_sentences_stored_is_unchanged(monkeypatch):
    sb = world(monkeypatch, live=10, stored={7: OTHER, 8: OTHER})
    calls = []
    real = database.set_cancel_notice
    monkeypatch.setattr(database, "set_cancel_notice",
                        lambda ctx, cid, text, **k: calls.append((cid, text, k)) or real(ctx, cid, text, **k))
    run(sb, [(1, NOTE)])
    assert calls == [(1, NOTE, {"source_id": 14, "booking_url": "https://x.org/e1", "stored": None})]
    assert shown(sb) == {1: NOTE, 7: OTHER, 8: OTHER} and label_holds(sb) == []


def test_fix1_h1_open_holds_with_the_sentence_keep_new_labels_held(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])         # held, nothing shown
    scraper.CANCEL_NOTICE_HOLDS.clear()
    run(sb, [(5, NOTE)])                               # 1 proposed + 4 already held with the sentence
    assert shown(sb) == {} and 5 in {x["conference_id"] for x in label_holds(sb)}
    assert main.cancel_hold_lines(14)[0].startswith("CANCEL NOTICE HELD — possible site-wide notice: source 14, 5 events "
                                                    "(of 100 live; 1 proposed tonight, 0 already shown with the same "
                                                    "sentence, 4 already held)")


def test_fix1_h2_rejected_label_is_not_reshown_below_the_limit(monkeypatch):
    """Probe test_rejected_reshown_below_limit: 21e3d28 showed a rejected label again on a quiet night."""
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    HC.reject(sb, HC.select(sb, source=14, field="cancel_notice"), apply=True, db=database)
    run(sb, [(1, NOTE)])
    assert shown(sb) == {} and label_flags(sb) == []


def test_fix1_h2_open_held_label_is_not_shown_below_the_limit(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    scraper.CANCEL_NOTICE_HOLDS.clear()
    run(sb, [(1, NOTE)])                               # 21e3d28: 1 label of 100 live -> shown although it is held
    assert shown(sb) == {} and len(label_holds(sb)) == 4 and main.cancel_hold_lines() == []


def test_fix1_h3_approved_labels_are_not_taken_down_by_the_next_trip(monkeypatch):
    """Probe test_approved_labels_taken_down_next_trip: a genuine mass cancellation the owner approved stays shown."""
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in range(1, 11)])         # 10 genuine cancellations: held
    HC.approve(database, sb, HC.select(sb, source=14, field="cancel_notice"), apply=True)
    assert len(shown(sb)) == 10
    scraper.CANCEL_NOTICE_HOLDS.clear()
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])         # the next night re-reads 4 of them
    assert shown(sb) == {i: NOTE for i in range(1, 11)} and label_holds(sb) == []
    assert main.cancel_hold_lines() == []
    run(sb, [(11, NOTE)])                              # a new one: approved labels do not count -> 1 of 100, shown
    assert shown(sb).get(11) == NOTE


def test_fix1_h3_an_approved_row_with_a_new_sentence_counts_again(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in range(1, 5)])
    HC.approve(database, sb, HC.select(sb, source=14, field="cancel_notice"), apply=True)
    conf(sb, 1)["cancel_notice"] = OTHER               # the stored label is no longer the approved sentence
    scraper.CANCEL_NOTICE_HOLDS.clear()
    run(sb, [(5, OTHER), (6, OTHER), (7, OTHER)])      # 3 proposed + #1 showing OTHER (not approved for it) = 4
    assert 1 not in shown(sb) and all(shown(sb).get(i) == NOTE for i in (2, 3, 4))


# ---- M2: the restore tool and the held un-archive approval go through the same decision
from tools import unarchive_listing_drops as U  # noqa: E402
from test_d3_fx2 import _arch, _fetch, _world  # noqa: E402

D3_NOTE = "This event has been cancelled"


def test_fix1_m2_restore_tool_label_goes_through_the_brake(monkeypatch):
    sb = _world(monkeypatch, [_arch(1)])
    for i in (1000, 1001, 1002):                       # three live events already show the strip sentence
        conf(sb, i)["cancel_notice"] = D3_NOTE
    lines = []
    res = U.check_pages(sb, 30, [], True, out=lines.append, fetch=_fetch({"https://x.org/e1"}), plain_fetch=lambda u: 200)
    assert dict(res["results"]) == {1: U.PAGE_OK} and res["stats"][14]["restored"] == 1
    r = conf(sb, 1)
    assert r["archived"] is False and r["last_detail_outcome"] == "ok"            # the restore itself is unchanged
    assert r["cancel_notice"] is None                                             # 21e3d28: the label went live
    assert all(conf(sb, i)["cancel_notice"] is None for i in (1000, 1001, 1002))  # the strip's labels taken down
    assert sorted(h["conference_id"] for h in held(sb) if h.get("field") == "cancel_notice") == [1, 1000, 1001, 1002]
    assert any(x.strip().startswith("CANCEL NOTICE HELD — possible site-wide notice: source 14, 4 events") for x in lines)


def test_fix1_m2_restore_tool_single_label_is_shown_as_before(monkeypatch):
    sb = _world(monkeypatch, [_arch(1)])
    U.check_pages(sb, 30, [], True, out=lambda *_: None, fetch=_fetch({"https://x.org/e1"}), plain_fetch=lambda u: 200)
    assert conf(sb, 1)["archived"] is False and conf(sb, 1)["cancel_notice"] == D3_NOTE


# ---- L1 / L2: the release is compare-and-swapped and never lands on an archived row
def test_fix1_l1_release_whose_write_does_not_land_is_not_applied(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    real = database._read_conference

    def stale(cid, columns="*"):                       # the release reads NULL while another writer stored OTHER
        row = real(cid, columns)
        if cid == 2 and columns != "*" and "cancel_notice" in columns and row:
            row = dict(row, cancel_notice=None)
        return row
    conf(sb, 2)["cancel_notice"] = OTHER
    monkeypatch.setattr(database, "held_group_states",
                        lambda entries: {e.get("id"): database.HELD_STATE_CURRENT for e in entries})
    monkeypatch.setattr(database, "_read_conference", stale)
    res = HC.approve(database, sb, HC.select(sb, source=14, field="cancel_notice"), apply=True)
    assert res["counts"] == {"applied": 3, "changed_since": 1}
    assert conf(sb, 2)["cancel_notice"] == OTHER                                  # 21e3d28: overwritten with NOTE
    assert 2 not in label_flags(sb)


def test_fix1_l1_release_error_leaves_the_entry_open_and_reported(monkeypatch, capsys):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])

    # the column write cannot happen (21e3d28: set_cancel_notice skipped it softly, wrote the flag, and the entry was
    # marked 'approved' with no label on the row)
    monkeypatch.setattr(database, "_cancel_notice_column_exists", lambda: False)
    res = HC.approve(database, sb, HC.select(sb, source=14, field="cancel_notice"), apply=True)
    assert res["counts"] == {"error:RuntimeError": 4}
    assert len(label_holds(sb)) == 4 and shown(sb) == {} and label_flags(sb) == []
    assert "RuntimeError: conferences.cancel_notice is missing" in capsys.readouterr().out


def test_fix1_l2_release_onto_a_row_archived_since_is_superseded(monkeypatch):
    sb = world(monkeypatch, live=100)
    run(sb, [(i, NOTE) for i in (1, 2, 3, 4)])
    conf(sb, 3)["archived"] = True
    res = HC.approve(database, sb, HC.select(sb, source=14, field="cancel_notice"), apply=True)
    assert res["counts"] == {"applied": 3, "changed_since": 1}
    assert conf(sb, 3)["cancel_notice"] is None and conf(sb, 3)["archived"] is True   # 21e3d28: written on the archived row
    assert next(x for x in label_holds(sb, open_only=False) if x["conference_id"] == 3)["decision"] == "superseded"
