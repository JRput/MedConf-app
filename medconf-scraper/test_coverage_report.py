"""Offline tests for coverage_report.py (synthetic rows, no network)."""
from datetime import datetime, timezone
import coverage_report as cr

NOW = datetime(2026, 10, 27, tzinfo=timezone.utc)


def conf(i, sid, **kw):
    d = {"id": i, "source_id": sid, "event_type": "conference", "event_format": "in_person",
         "venue_name": "V", "city": "C", "abstract_deadline": "2026-12-01"}
    d.update(kw)
    return d


def test_metrics_and_not_applicable():
    srcs = [{"id": 1, "source_name": "A", "society": "A"}]
    confs = [
        conf(1, 1),
        conf(2, 1, event_format="online", venue_name=None, city=None),       # online: excluded from venue/city
        conf(3, 1, event_type="course", abstract_deadline=None),              # course: excluded from abstracts
        conf(4, 1, venue_name=None, abstract_deadline=None),                  # gaps
        conf(5, 1, is_on_demand=True, abstract_deadline=None),                # on-demand: no abstract denom
        conf(6, 99),                                                          # other source ignored
    ]
    r = cr.compute_coverage(srcs, confs, {1, 2})["sources"]["1"]
    assert r["events"] == 5
    assert r["fees_pct"] == 40.0
    assert r["abstracts_n"] == 3 and r["abstracts_pct"] == 66.7   # c1 ok, c2 ok, c4 missing
    assert r["location_n"] == 4 and r["venue_pct"] == 75.0 and r["city_pct"] == 100.0


def test_note_counts_and_empty_denominator():
    srcs = [{"id": 1}]
    r = cr.compute_coverage(srcs, [conf(1, 1, abstract_deadline=None, abstract_deadline_note="closed",
                                        event_format="online")], set())["sources"]["1"]
    assert r["abstracts_pct"] == 100.0 and r["venue_pct"] is None


def _cur(events, **m):
    e = {"events": events, "name": "S", "fees_pct": 80.0, "abstracts_pct": 80.0, "venue_pct": 80.0, "city_pct": 80.0}
    e.update(m)
    return {"sources": {"1": e}}


def test_regression_threshold():
    base = _cur(30)
    prev_bad = _cur(30, fees_pct=60.0)
    assert cr.compare(base, _cur(30, fees_pct=70.0), [], prev_bad) == []         # exactly 10pp: ok
    assert len(cr.compare(base, _cur(30, fees_pct=69.9), [], prev_bad)) == 1     # 2 consecutive reports
    assert cr.compare(base, _cur(30, venue_pct=None), [], prev_bad) == []        # n/a ignored
    assert cr.compare(None, _cur(30, fees_pct=0.0), [], prev_bad) == []          # no baseline
    assert cr.compare(base, _cur(30, fees_pct=95.0), [], prev_bad) == []         # improvement


def test_single_day_dip_and_first_run_are_not_red():
    base = _cur(30)
    bad = _cur(30, fees_pct=50.0)
    probs, adv = cr.evaluate(base, bad, [], None)                                # no previous report
    assert probs == [] and len(adv) == 1
    probs, adv = cr.evaluate(base, bad, [], _cur(30, fees_pct=79.0))             # yesterday was fine
    assert probs == [] and "first day" in adv[0]
    probs, _ = cr.evaluate(base, bad, [], _cur(30, fees_pct=55.0))               # two bad days
    assert len(probs) == 1


def test_small_sources_are_advisory_only():
    base = _cur(20)
    probs, adv = cr.evaluate(base, _cur(20, fees_pct=0.0), [], _cur(20, fees_pct=0.0))
    assert probs == [] and len(adv) == 1 and "advisory" in adv[0]
    assert cr.evaluate(base, _cur(9, fees_pct=0.0), [], None)[0] == []


def test_load_previous_picks_latest_earlier_report(tmp_path):
    for d in ("2026-10-24", "2026-10-26", "2026-10-27", "baseline"):
        (tmp_path / f"{d}.json").write_text('{"date": "%s"}' % d)
    assert cr.load_previous(tmp_path, "2026-10-27") == {"date": "2026-10-26"}
    assert cr.load_previous(tmp_path, "2026-10-24") is None


def test_transport_error_exits_zero_with_skip_line(monkeypatch, capsys, tmp_path):
    import sys, types
    monkeypatch.setenv("SUPABASE_URL", "http://x"); monkeypatch.setenv("SUPABASE_KEY", "k")
    fake = types.ModuleType("supabase")
    def boom(*a, **k): raise ConnectionError("dns down")
    fake.create_client = boom
    monkeypatch.setitem(sys.modules, "supabase", fake)
    monkeypatch.setattr(sys, "argv", ["coverage_report.py", "--out-dir", str(tmp_path)])
    assert cr.main() == 0
    assert "coverage check skipped" in capsys.readouterr().out
    assert list(tmp_path.iterdir()) == []


def test_recent_source_without_entry():
    srcs = [{"id": 1, "created_at": "2026-10-25T10:00:00+00:00"},
            {"id": 2, "created_at": "2026-09-01T10:00:00Z"},
            {"id": 3, "created_at": None}]
    assert cr.recent_source_ids(srcs, NOW) == [1]
    cur = {"sources": {"1": {"events": 0}, "2": {"events": 0}}}
    assert len(cr.compare(None, cur, [1])) == 1
    assert cr.compare(None, {"sources": {"1": {"events": 3}}}, [1]) == []
    assert len(cr.compare(None, {"sources": {}}, [1])) == 1


def test_markdown_renders():
    cur = cr.compute_coverage([{"id": 1, "source_name": "A"}], [conf(1, 1)], {1})
    md = cr.render_markdown(cur, ["x"], "2026-10-27")
    assert "| 1 | A | 1 | 100% |" in md and "- x" in md


def test_load_previous_ignores_baseline_and_today_and_future(tmp_path):
    """Restored cache = dated files only; baseline.json, today and later days never count."""
    import json
    for n, d in (("2026-10-25", "old"), ("2026-10-26", "yesterday"), ("2026-10-27", "today"),
                 ("2026-10-28", "future"), ("baseline", "baseline")):
        (tmp_path / f"{n}.json").write_text(json.dumps({"date": d}))
    assert cr.load_previous(tmp_path, "2026-10-27") == {"date": "yesterday"}


def test_needs_coverage_exempts_verified_empty_and_blocked_new_sources():
    # 2026-11-14: ACR 152 (verified_empty = success with 0 rows) and FACE 164 kept the gate
    # red for a week although nothing was wrong; blocked/unreachable are transient.
    latest = {152: "success", 164: "success", 159: "blocked", 170: "unreachable",
              165: "failed", 171: None, 172: "partial"}
    assert cr.needs_coverage([152, 164, 159, 170, 165, 171, 172], latest) == [165, 171]


def test_country_and_region_metrics():
    """country_pct: in-person/hybrid/unset rows with a country; region_pct: UK rows with a region."""
    srcs = [{"id": 1, "source_name": "A"}]
    confs = [
        conf(1, 1, country="United Kingdom", region="London"),
        conf(2, 1, country="United Kingdom", region=None),
        conf(3, 1, country="Italy", region=None),                       # non-UK: counts for country, not region
        conf(4, 1, country=None),                                       # in-person without a country
        conf(5, 1, event_format="online", country=None, city=None),     # online: excluded from both
    ]
    r = cr.compute_coverage(srcs, confs, set())["sources"]["1"]
    assert r["location_n"] == 4
    assert r["country_pct"] == 75.0
    assert r["uk_location_n"] == 2 and r["region_pct"] == 50.0


def test_place_metrics_not_applicable_before_the_country_column_exists():
    """Rows without a `country` key (pre-migration select): both metrics are None, never 0 %."""
    r = cr.compute_coverage([{"id": 1}], [conf(1, 1)], set())["sources"]["1"]
    assert r["country_pct"] is None and r["region_pct"] is None
    assert cr.compute_coverage([{"id": 1}], [conf(1, 1, country=None)], set())["sources"]["1"]["country_pct"] == 0.0


def test_old_baseline_without_the_new_metrics_does_not_crash_or_alert():
    old_base = {"sources": {"1": {"events": 30, "name": "S", "fees_pct": 80.0, "abstracts_pct": 80.0,
                                  "venue_pct": 80.0, "city_pct": 80.0}}}      # no country_pct / region_pct
    cur = _cur(30, country_pct=0.0, region_pct=0.0)
    assert cr.compare(old_base, cur, [], cur) == []
    probs, adv = cr.evaluate(old_base, cur, [], cur)
    assert probs == [] and adv == []


def test_country_drop_is_a_regression_like_city():
    base = _cur(30, country_pct=95.0, region_pct=95.0)
    bad = _cur(30, country_pct=60.0, region_pct=95.0)
    assert len(cr.compare(base, bad, [], bad)) == 1
    assert "country_pct" in cr.compare(base, bad, [], bad)[0]


def test_markdown_shows_country_and_uk_region():
    cur = cr.compute_coverage([{"id": 1, "source_name": "A"}], [conf(1, 1, country="United Kingdom", region="London")], {1})
    md = cr.render_markdown(cur, [], "2026-12-04")
    assert "country 100%" in md and "UK region 100%" in md and "| 100% | 100% |" in md


def test_is_placeholder_place():
    for v in ("TBC", "tbc", "T.B.C.", "TBA", "To be confirmed", "to be announced", "To Be Decided",
              "Venue TBC", "TBC - see website", "TBC \u2014 see website", "Location: TBA", "TBC."):
        assert cr.is_placeholder_place(v), v
    for v in ("Tbilisi", "Tbilisi, Georgia", "TBC Bank Arena", "London", "Abate Hotel", "", None, "  ", 5):
        assert not cr.is_placeholder_place(v), v


def test_tbc_rows_excluded_from_location_metrics():
    srcs = [{"id": 1}]
    confs = [conf(1, 1, country="United Kingdom", region="London"),
             conf(2, 1, venue_name="TBC", city="TBC", country=None),
             conf(3, 1, venue_name="To be confirmed", city=None, country=None),
             conf(4, 1, venue_name=None, city=None, country=None)]          # genuinely missing: counts
    r = cr.compute_coverage(srcs, confs, set())["sources"]["1"]
    assert r["location_n"] == 2 and r["location_pending_n"] == 2
    assert r["venue_pct"] == 50.0 and r["city_pct"] == 50.0
    assert r["country_pct"] == 50.0 and r["region_pct"] == 100.0


def test_tbc_venue_with_real_city_still_counts_city():
    srcs = [{"id": 1}]
    confs = [conf(1, 1, venue_name="TBC", city="Leeds", country="United Kingdom", region="Yorkshire"),
             conf(2, 1, venue_name=None, city="Leeds", country="United Kingdom", region=None)]
    r = cr.compute_coverage(srcs, confs, set())["sources"]["1"]
    assert r["location_pending_n"] == 0 and r["location_n"] == 2
    assert r["venue_pct"] == 0.0           # only row 2 in the venue denominator, and it lacks a venue
    assert r["city_pct"] == 100.0 and r["region_pct"] == 50.0


def test_markdown_has_pending_line():
    cur = cr.compute_coverage([{"id": 1}], [conf(1, 1, venue_name="TBC", city="TBC")], set())
    md = cr.render_markdown(cur, [], "2026-12-04")
    assert "Location pending (TBC): 1 events" in md


# ---- course-hub safety nets (Resus mission) -------------------------------------------------
TODAY = "2026-12-05"


def _hub(sessions_future, name="Hub", events=12):
    return {"events": events, "name": name, "fees_pct": None, "abstracts_pct": None, "venue_pct": None,
            "city_pct": None, "sessions_future": sessions_future, "courses_live": 3, "course_hub": True}


def _hubcur(n):
    return {"sources": {"29": _hub(n)}, "course_hub_ids": [29], "stale_courses": {}}


def test_sessions_future_computation():
    confs = [{"id": 1, "source_id": 29, "event_type": "course", "start_date": "2026-12-10"},
             {"id": 2, "source_id": 29, "event_type": "course", "start_date": None},
             {"id": 3, "source_id": 7, "event_type": "course", "start_date": "2026-12-10"}]
    sess = [{"course_id": 1, "start_date": "2026-12-10"}, {"course_id": 1, "start_date": "2027-01-10"},
            {"course_id": 1, "start_date": "2026-11-01"},          # past: not counted
            {"course_id": 3, "start_date": "2026-12-12"}]          # not a hub source
    r = cr.compute_course_hubs([29], confs, sess, TODAY)
    assert r["hub"] == {29: {"courses_live": 2, "sessions_future": 2}}
    cur = cr.compute_coverage([{"id": 29, "source_name": "Resus"}], [], set())
    cr.attach_course_hubs(cur, r)
    assert cur["sources"]["29"]["sessions_future"] == 2 and cur["course_hub_ids"] == [29]


def test_session_drop_two_consecutive_reports_is_red():
    base = _hubcur(100)
    probs, adv = cr.evaluate(base, _hubcur(50), [], _hubcur(55))
    assert len(probs) == 1 and "29" in probs[0] and "2 consecutive" in probs[0]


def test_session_drop_one_day_or_no_previous_is_advisory():
    base = _hubcur(100)
    probs, adv = cr.evaluate(base, _hubcur(50), [], _hubcur(95))
    assert probs == [] and any("first day" in a for a in adv)
    probs, adv = cr.evaluate(base, _hubcur(50), [], None)
    assert probs == [] and any("no previous" in a for a in adv)


def test_session_drop_thresholds():
    prev = _hubcur(10)
    # small source: baseline 18 -> 9 is -50 % but only 9 sessions: not red
    assert cr.evaluate(_hubcur(18), _hubcur(9), [], prev)[0] == []
    # exactly 40 % is not "more than 40 %"
    assert cr.evaluate(_hubcur(100), _hubcur(60), [], _hubcur(60))[0] == []
    # -41 sessions-of-100 on both days: red
    assert len(cr.evaluate(_hubcur(100), _hubcur(59), [], _hubcur(59))[0]) == 1
    # growth never red
    assert cr.evaluate(_hubcur(100), _hubcur(300), [], _hubcur(300))[0] == []


def test_missing_baseline_keys_never_crash():
    cur = _hubcur(5)
    assert cr.evaluate(None, cur, [], None) == ([], [])
    old_base = {"sources": {"29": {"events": 12, "fees_pct": 50.0}}}          # no sessions_future key
    assert cr.evaluate(old_base, cur, [], {"sources": {"29": {"events": 12}}}) == ([], [])
    assert cr.evaluate({"sources": {}}, {"sources": {"29": {"events": 3}}}, [], None) == ([], [])


def test_stale_date_both_shapes():
    confs = [{"id": 1, "source_id": 29, "event_type": "course", "start_date": "2026-10-31", "end_date": "2026-11-01"},
             {"id": 2, "source_id": 29, "event_type": "course", "start_date": "2026-11-20", "end_date": "2027-01-01"},
             {"id": 3, "source_id": 29, "event_type": "course", "start_date": "2026-12-20", "end_date": "2026-12-21"},
             {"id": 4, "source_id": 29, "event_type": "course", "start_date": "2026-12-05", "end_date": "2026-12-06"},
             {"id": 5, "source_id": 29, "event_type": "course", "start_date": "2026-11-01", "end_date": "2026-12-06"},
             {"id": 6, "source_id": 29, "event_type": "course", "start_date": None},
             {"id": 7, "source_id": 29, "event_type": "course", "start_date": "2026-01-01", "archived": True}]
    sess = [{"course_id": 2, "start_date": "2026-12-09"}, {"course_id": 3, "start_date": "2026-12-20"}]
    st = cr.compute_course_hubs([29], confs, sess, TODAY)["stale"]
    assert st == {29: [{"id": 1, "shape": "past_no_future"}, {"id": 2, "shape": "frozen_parent"}]}
    # id 5 (still running, no future session) and 4 (starts today) are not stale


def test_stale_two_consecutive_reports_red_for_hubs_only():
    cur = {"sources": {"29": _hub(5), "7": {"events": 3, "name": "Other"}}, "course_hub_ids": [29],
           "stale_courses": {"29": [{"id": 1, "shape": "past_no_future"}], "7": [{"id": 9, "shape": "frozen_parent"}]}}
    prev = dict(cur)
    probs, adv = cr.evaluate(None, cur, [], prev)
    assert len(probs) == 1 and "source 29" in probs[0] and "2 consecutive" in probs[0]
    assert any("source 7" in a and "advisory" in a for a in adv)
    # yesterday clean: advisory only
    probs, adv = cr.evaluate(None, cur, [], {"sources": {}, "stale_courses": {}})
    assert probs == [] and any("source 29" in a and "first day" in a for a in adv)
    # no previous report / previous without the key: advisory, no crash
    assert cr.evaluate(None, cur, [], None)[0] == []
    assert cr.evaluate(None, cur, [], {"sources": {}})[0] == []


def test_course_hub_ids_db_flag_and_extractor_flag(monkeypatch):
    import extractors

    class Hub:
        ALWAYS_REDETAIL = True

    class Plain:
        pass
    monkeypatch.setattr(extractors, "EXTRACTOR_REGISTRY", {3: Hub, 4: Plain, 9: Hub})
    srcs = [{"id": 1, "default_event_type": "course"}, {"id": 3}, {"id": 4}, {"id": 5, "default_event_type": "conference"}]
    assert cr.course_hub_ids(srcs) == [1, 3]


def test_markdown_has_hub_columns_and_stale_list():
    cur = _hubcur(7)
    cur["stale_courses"] = {"29": [{"id": 1535, "shape": "frozen_parent"}]}
    cur["totals"] = cr.compute_coverage([], [], set())["totals"]
    md = cr.render_markdown(cur, [], TODAY)
    assert "future sessions" in md and "1535 (frozen_parent)" in md and "| 3 | 7 |" in md


# ---------------------------------------------------------------- RDISP D2d: multi-place courses
def _bare(i, **kw):
    """A course whose parent row holds no venue / city / region (its places live in sessions or centres)."""
    d = dict(event_type="course", venue_name=None, city=None, region=None, country=None)
    d.update(kw)
    return conf(i, 1, **d)


def test_local_centres_and_multi_location_courses_count_as_location_published():
    srcs = [{"id": 1}]
    confs = [conf(1, 1, country="United Kingdom", region="London"),
             _bare(2, schedule_type="local_centres"),
             _bare(3, schedule_type="sessions", location_count=12),
             _bare(4, schedule_type="sessions", location_count=1)]          # one place and none stored: a real gap
    r = cr.compute_coverage(srcs, confs, set())["sources"]["1"]
    assert r["location_n"] == 4
    assert r["venue_pct"] == 75.0 and r["city_pct"] == 75.0 and r["country_pct"] == 75.0
    assert r["uk_location_n"] == 3 and r["region_pct"] == 100.0


def test_none_published_is_excluded_from_every_location_denominator():
    srcs = [{"id": 1}]
    confs = [conf(1, 1, country="United Kingdom", region="London"), _bare(2, schedule_type="none_published")]
    r = cr.compute_coverage(srcs, confs, set())["sources"]["1"]
    assert r["location_n"] == 1 and r["location_pending_n"] == 0
    assert r["venue_pct"] == r["city_pct"] == r["country_pct"] == r["region_pct"] == 100.0


def test_multi_location_non_uk_course_does_not_inflate_uk_region():
    srcs = [{"id": 1}]
    confs = [_bare(1, schedule_type="sessions", location_count=3, country="Italy"),
             conf(2, 1, country="United Kingdom", region=None)]
    r = cr.compute_coverage(srcs, confs, set())["sources"]["1"]
    assert r["uk_location_n"] == 1 and r["region_pct"] == 0.0


def test_missing_new_columns_fall_back_to_the_ordinary_rule():
    """Before migration 20261205000004 the keys are absent: a bare course is a plain gap, nothing crashes."""
    srcs = [{"id": 1}]
    r = cr.compute_coverage(srcs, [_bare(1)], set())["sources"]["1"]
    assert r["venue_pct"] == 0.0 and r["city_pct"] == 0.0


# ---------------------------------------------------------------- E4: live descriptions failing the positive check (red when > 0)

GOOD_DESC = ("The Spring Urology Meeting brings together surgeons and trainees to discuss stone management and robotic surgery. "
             "It is aimed at urology consultants and registrars.")
LOGIN_DESC = "Log in to your account to view this event and book your place."


def dconf(i, sid, text, **kw):
    return conf(i, sid, conference_name="Spring Urology Meeting", description=text, **kw)


def test_failing_positive_check_is_counted_over_every_live_description_with_text():
    srcs = [{"id": 1, "source_name": "A"}]
    confs = [dconf(1, 1, GOOD_DESC), dconf(2, 1, LOGIN_DESC), dconf(3, 1, None), dconf(4, 1, "  "),
             dconf(5, 99, LOGIN_DESC)]                                  # row 5: a source that is not active still counts
    cur = cr.compute_coverage(srcs, confs, set())
    assert cur["totals"]["description_failing_positive_check"] == 2
    assert cur["description_failing_ids"] == [2, 5] and cur["description_failing_by_source"] == {"1": 1, "99": 1}
    assert cur["totals"]["description_ok_pct"] is not None              # the existing metric is kept


def test_failing_positive_check_is_not_available_without_description_text():
    cur = cr.compute_coverage([{"id": 1}], [conf(1, 1)], set())          # `description` was not fetched
    assert cur["totals"]["description_failing_positive_check"] is None
    assert cr.evaluate(None, cur, [], None) == ([], [])


def test_failing_positive_check_is_red_without_any_baseline_or_previous_report():
    cur = cr.compute_coverage([{"id": 1}], [dconf(1, 1, GOOD_DESC), dconf(2, 1, LOGIN_DESC)], set())
    probs, adv = cr.evaluate(None, cur, [], None)
    assert probs == ["live descriptions failing the positive check: 1"]
    assert cr.compare(None, cur, []) == probs                           # the gate (compare) is red too


def test_zero_failing_is_green_and_the_markdown_shows_the_count():
    ok = cr.compute_coverage([{"id": 1}], [dconf(1, 1, GOOD_DESC)], set())
    assert cr.evaluate(None, ok, [], None)[0] == []
    assert "Live descriptions failing the positive check: 0 (must be 0)" in cr.render_markdown(ok, [], "2026-12-06")
    bad = cr.compute_coverage([{"id": 1, "source_name": "A"}], [dconf(2, 1, LOGIN_DESC)], set())
    md = cr.render_markdown(bad, ["live descriptions failing the positive check: 1"], "2026-12-06")
    assert "Live descriptions failing the positive check: 1 (must be 0)" in md and "ids: 2" in md and "- live descriptions failing" in md


def test_a_checker_crash_never_turns_the_gate_red(monkeypatch):
    import description_quality
    monkeypatch.setattr(description_quality, "describes_event", lambda t, r: (_ for _ in ()).throw(RuntimeError("boom")))
    cur = cr.compute_coverage([{"id": 1}], [dconf(1, 1, LOGIN_DESC)], set())
    assert cur["totals"]["description_failing_positive_check"] == 0 and cr.evaluate(None, cur, [], None)[0] == []


# ---------------------------------------------------------------------------------------------------------------
# Freshness (Brief F1, 2026-12-08): freshness_age_days + the red rule, enforced only through DATA_CONTRACT_SOURCES
# ---------------------------------------------------------------------------------------------------------------
from datetime import datetime as _dt, timedelta as _td, timezone as _tz

FNOW = _dt(2026, 12, 8, 12, 0, tzinfo=_tz.utc)


def _ago(days):
    return (FNOW - _td(days=days)).isoformat()


def fconf(i, sid, days=None, created_days=100, **kw):
    return conf(i, sid, last_detail_at=_ago(days) if days is not None else None, created_at=_ago(created_days), **kw)


def test_contract_setting_reader():
    assert cr.contract_setting({}) == ("off", frozenset())
    assert cr.contract_setting({"DATA_CONTRACT_SOURCES": ""}) == ("off", frozenset())
    assert cr.contract_setting({"DATA_CONTRACT_SOURCES": "all"}) == ("all", frozenset())
    assert cr.contract_setting({"DATA_CONTRACT_SOURCES": " ALL "})[0] == "all"
    assert cr.contract_setting({"DATA_CONTRACT_SOURCES": "14, 51,x"}) == ("ids", frozenset({14, 51}))
    assert cr.contract_setting({"DATA_CONTRACT_SOURCES": "junk"})[0] == "off"          # fail closed: not enforced
    assert cr.contract_on(14, {"DATA_CONTRACT_SOURCES": "14,51"}) and not cr.contract_on(15, {"DATA_CONTRACT_SOURCES": "14,51"})
    assert cr.contract_on(15, {"DATA_CONTRACT_SOURCES": "all"}) and not cr.contract_on(15, {})
    assert not cr.contract_on(None, {"DATA_CONTRACT_SOURCES": "14"})


def test_freshness_age_days_median_max_and_oldest():
    confs = [fconf(1, 1, days=1), fconf(2, 1, days=3), fconf(3, 1, days=20), fconf(4, 1, days=None, created_days=40)]
    f = cr.compute_coverage([{"id": 1}], confs, set(), FNOW)["sources"]["1"]["freshness_age_days"]
    assert f["n"] == 4 and f["max"] == 40.0 and f["oldest_id"] == 4 and f["stale_n"] == 2
    assert f["median"] == 11.5                                                   # (3 + 20) / 2
    t = cr.compute_coverage([{"id": 1}], confs, set(), FNOW)["totals"]["freshness_age_days"]
    assert t["max"] == 40.0


def test_freshness_is_none_without_the_columns_and_existing_metrics_are_unchanged():
    cur = cr.compute_coverage([{"id": 1}], [conf(1, 1)], {1})                    # no last_detail_at / created_at keys
    assert cur["sources"]["1"]["freshness_age_days"] is None and cur["totals"]["freshness_age_days"] is None
    assert cur["sources"]["1"]["fees_pct"] == 100.0


def _fresh_cur(stale_days=15, sid=1):
    return cr.compute_coverage([{"id": sid, "source_name": "S"}], [fconf(1, sid, days=1), fconf(2, sid, days=stale_days)], set(), FNOW)


def test_freshness_red_only_for_enforced_sources():
    cur = _fresh_cur()
    probs, adv = cr.evaluate(None, cur, [], None, enforced=lambda sid: True)
    assert len(probs) == 1 and "not re-read for > 10 days" in probs[0] and "oldest event 2" in probs[0]
    probs, adv = cr.evaluate(None, cur, [], None, enforced=lambda sid: False)
    assert probs == [] and len(adv) == 1 and "not enforced" in adv[0]


def test_freshness_default_enforcement_follows_the_env(monkeypatch):
    cur = _fresh_cur(sid=7)
    monkeypatch.delenv("DATA_CONTRACT_SOURCES", raising=False)
    assert cr.evaluate(None, cur, [], None)[0] == []
    monkeypatch.setenv("DATA_CONTRACT_SOURCES", "7")
    assert len(cr.evaluate(None, cur, [], None)[0]) == 1
    monkeypatch.setenv("DATA_CONTRACT_SOURCES", "8")
    assert cr.evaluate(None, cur, [], None)[0] == []
    monkeypatch.setenv("DATA_CONTRACT_SOURCES", "all")
    assert len(cr.evaluate(None, cur, [], None)[0]) == 1


def test_freshness_boundary_is_ten_days_and_fresh_rows_are_green():
    assert cr.evaluate(None, _fresh_cur(stale_days=10), [], None, enforced=lambda s: True)[0] == []
    assert len(cr.evaluate(None, _fresh_cur(stale_days=10.5), [], None, enforced=lambda s: True)[0]) == 1


def test_freshness_blocked_and_unreachable_sources_are_excluded():
    cur = _fresh_cur()
    for status in ("blocked", "unreachable"):
        assert cr.evaluate(None, cur, [], None, latest_status={1: status}, enforced=lambda s: True)[0] == []
    assert len(cr.evaluate(None, cur, [], None, latest_status={1: "success"}, enforced=lambda s: True)[0]) == 1
    assert len(cr.evaluate(None, cur, [], None, latest_status={1: "failed"}, enforced=lambda s: True)[0]) == 1


def test_freshness_markdown_column_and_summary_line():
    cur = _fresh_cur()
    md = cr.render_markdown(cur, [], "2026-12-08")
    assert "freshness med/max d" in md and "Freshness (days since last successful re-read)" in md
    assert "8.0/15.0" in md
