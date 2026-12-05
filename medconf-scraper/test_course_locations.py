"""RDISP D2b: stale structural fields on a course-hub re-detail, multi-location summary,
course_centres sync. Mocked agent and database; no network."""
from types import SimpleNamespace

import pytest

import scraper as scraper_mod
from test_course_hub_sync import _detail, _row, _run, _s, iso


@pytest.fixture
def centres_db(monkeypatch):
    """Mock the course_centres helpers; records calls."""
    rec = SimpleNamespace(replaced=[], stored=[])
    monkeypatch.setattr(scraper_mod, "replace_course_centres",
                        lambda cid, rows: rec.replaced.append((cid, rows)) or len(rows))
    monkeypatch.setattr(scraper_mod, "get_course_centres", lambda cid: list(rec.stored))
    return rec


def _session_places(monkeypatch):
    """Sessions already carry canonical city/region in these tests: skip the DB-backed normaliser."""
    monkeypatch.setattr(scraper_mod, "session_places",
                        lambda ss: [{"city": s.get("city"), "region": s.get("region")} for s in ss])


def _ss(days, city, region):
    return dict(_s(days), city=city, region=region)


STALE = dict(event_format="online", city="London", venue_name="Barnsley Hospital", region="London")
CENTRE_PAGE = dict(sessions=[], event_format="in_person", city=None, venue_name=None, region=None,
                   schedule_type="local_centres", start_date=None, end_date=None)


# ---- 1. root cause: keep-stored-sessions path applied fill-nulls-only rules to structural fields ----
def test_root_cause_authoritative_structural_fields_are_written_on_keep_stored(monkeypatch):
    rec = _run(monkeypatch, _row(**STALE), _detail(**CENTRE_PAGE))
    ch = rec.updates[0][1]
    assert ch["event_format"] == "in_person"
    assert ch["city"] is None and ch["venue_name"] is None and ch["region"] is None
    assert ch["schedule_type"] == "local_centres"


def test_explicit_flag_also_marks_location_authoritative(monkeypatch):
    d = _detail(sessions=[], event_format="in_person", city=None, venue_name=None, region=None,
                _location_authoritative=True)
    rec = _run(monkeypatch, _row(**STALE), d)
    ch = rec.updates[0][1]
    assert ch["event_format"] == "in_person" and ch["city"] is None and ch["venue_name"] is None
    assert "_location_authoritative" not in ch


def test_without_the_authority_signal_keep_stored_stays_non_destructive(monkeypatch, centres_db):
    d = _detail(sessions=[], event_format=None, city=None, venue_name=None, region=None)
    ch = (_run(monkeypatch, _row(**STALE), d).updates or [(0, {})])[0][1]
    for k in ("event_format", "city", "venue_name", "region"):
        assert k not in ch


def test_soft_fields_stay_non_destructive_even_when_location_is_authoritative(monkeypatch, centres_db):
    existing = _row(**STALE, description="d" * 80, abstract_deadline_note="keep me")
    d = _detail(**CENTRE_PAGE, description=None, abstract_deadline_note=None)
    ch = _run(monkeypatch, existing, d).updates[0][1]
    assert "description" not in ch and "abstract_deadline_note" not in ch


def test_specialty_written_only_when_marked_authoritative(monkeypatch, centres_db):
    existing = _row(**STALE, specialty="Paediatrics")
    ch = _run(monkeypatch, existing, _detail(**CENTRE_PAGE, specialty=None)).updates[0][1]
    assert "specialty" not in ch                       # an empty value never erases without the flag
    ch = _run(monkeypatch, existing, _detail(**CENTRE_PAGE, specialty="Emergency Medicine",
                                             _specialty_authoritative=True)).updates[0][1]
    assert ch["specialty"] == "Emergency Medicine" and "_specialty_authoritative" not in ch


# ---- 2. multi-location rule ----
def test_multi_city_future_sessions_clear_the_parent_place(monkeypatch):
    _session_places(monkeypatch)
    ss = [_ss(5, "Manchester", "North West"), _ss(6, "Manchester", "North West"),
          _ss(7, "Leeds", "Yorkshire and the Humber"), _ss(8, "London", "London"),
          _ss(9, "Bristol", "South West"), _ss(-3, "Cardiff", "Wales")]   # past one ignored
    ch = _run(monkeypatch, _row(region="North West"),
              _detail(sessions=ss, city="Manchester", region="North West")).updates[0][1]
    assert ch["venue_name"] is None and ch["city"] is None and ch["region"] is None
    assert ch["location_count"] == 4
    assert ch["location_regions"] == sorted({"North West", "Yorkshire and the Humber", "London", "South West"})
    assert ch["location_sample"][0] == "Manchester" and len(ch["location_sample"]) == 3
    assert ch["location_region_counts"] == {"North West": 1, "Yorkshire and the Humber": 1,
                                            "London": 1, "South West": 1}
    assert ch["schedule_type"] == "sessions"


def test_region_counts_are_distinct_cities_per_region(monkeypatch):
    _session_places(monkeypatch)
    ss = [_ss(5, "Leeds", "Yorkshire and the Humber"), _ss(6, "Sheffield", "Yorkshire and the Humber"),
          _ss(7, "Leeds", "Yorkshire and the Humber"), _ss(8, "London", "London")]
    ch = _run(monkeypatch, _row(), _detail(sessions=ss)).updates[0][1]
    assert ch["location_region_counts"] == {"Yorkshire and the Humber": 2, "London": 1}
    assert ch["location_count"] == 3 and ch["location_sample"][0] == "Leeds"


def test_single_city_keeps_city_venue_and_region(monkeypatch):
    _session_places(monkeypatch)
    ss = [_ss(5, "Leeds", "Yorkshire and the Humber"), _ss(9, "Leeds", "Yorkshire and the Humber")]
    ch = _run(monkeypatch, _row(city="Old", venue_name="Old V"),
              _detail(sessions=ss, city="Leeds", venue_name="Leeds Gen", region="Yorkshire and the Humber")).updates[0][1]
    assert ch["city"] == "Leeds" and ch["venue_name"] == "Leeds Gen"
    assert ch["location_count"] == 1 and ch["location_regions"] == ["Yorkshire and the Humber"]


def test_single_city_unknown_region_leaves_regions_unset(monkeypatch):
    _session_places(monkeypatch)
    ch = _run(monkeypatch, _row(), _detail(sessions=[_ss(5, "Leeds", None)])).updates[0][1]
    assert ch["location_count"] == 1 and ch.get("location_regions") is None


def test_no_future_sessions_leaves_location_columns_alone(monkeypatch):
    _session_places(monkeypatch)
    rec = _run(monkeypatch, _row(), _detail(sessions=[_ss(-5, "Leeds", "X"), _ss(-9, "York", "Y")]))
    ch = rec.updates[0][1] if rec.updates else {}
    assert not any(k.startswith("location_") for k in ch)


def test_kept_stored_sessions_reapply_the_rule_from_stored_places(monkeypatch):
    _session_places(monkeypatch)
    stored = [dict(_s(6), city="Leeds", region="Yorkshire and the Humber"),
              dict(_s(7), city="London", region="London")]
    existing = _row(location_count=1, city="Leeds")
    ch = _run(monkeypatch, existing, _detail(sessions=[], city=None), stored=stored).updates[0][1]
    assert ch["location_count"] == 2 and ch["city"] is None and ch["venue_name"] is None


def test_location_summary_changes_when_sessions_change(monkeypatch):
    _session_places(monkeypatch)
    one = [_ss(5, "Leeds", "Yorkshire and the Humber")]
    two = one + [_ss(6, "London", "London")]
    existing = _row(city=None, location_count=1, location_regions=["Yorkshire and the Humber"])
    ch = _run(monkeypatch, existing, _detail(sessions=two)).updates[0][1]
    assert ch["location_count"] == 2
    back = dict(existing, location_count=2, location_regions=["London", "Yorkshire and the Humber"])
    ch = _run(monkeypatch, back, _detail(sessions=one, city="Leeds")).updates[0][1]
    assert ch["location_count"] == 1 and ch["city"] == "Leeds"


# ---- 3. course_centres ----
CENTRES = [{"town": "Leeds", "region": "Yorkshire and the Humber", "country": "United Kingdom",
            "name": "Leeds RCUK Centre", "email": "a@b.c", "phone": "0113"},
           {"town": "Leeds", "region": "Yorkshire and the Humber", "country": "United Kingdom"},
           {"town": "Hull", "region": "Yorkshire and the Humber", "country": "United Kingdom"},
           {"town": "Truro", "region": "South West", "country": "United Kingdom"}]


def test_complete_walk_replaces_centres_and_derives_location(monkeypatch, centres_db):
    ch = _run(monkeypatch, _row(**STALE),
              _detail(**CENTRE_PAGE, _centres=CENTRES, _centres_complete=True)).updates[0][1]
    assert len(centres_db.replaced) == 1 and centres_db.replaced[0][0] == 5
    assert ch["location_count"] == 4
    assert ch["location_regions"] == ["South West", "Yorkshire and the Humber"]
    assert ch["location_sample"] == ["Leeds", "Hull", "Truro"]
    assert ch["location_region_counts"] == {"Yorkshire and the Humber": 3, "South West": 1}
    assert ch["city"] is None and ch["venue_name"] is None and ch["region"] is None


def test_centre_rows_carry_only_town_region_country(monkeypatch, centres_db):
    _run(monkeypatch, _row(), _detail(**CENTRE_PAGE, _centres=CENTRES, _centres_complete=True))
    rows = centres_db.replaced[0][1]
    assert len(rows) == 4
    for r in rows:
        assert set(r) == {"town", "region", "country"}
    assert "a@b.c" not in repr(rows) and "RCUK Centre" not in repr(rows)


def test_private_keys_never_reach_the_conferences_payload(monkeypatch, centres_db):
    rec = _run(monkeypatch, _row(), _detail(**CENTRE_PAGE, _centres=CENTRES, _centres_complete=True,
                                            _location_authoritative=True, _specialty_authoritative=True))
    for _, ch in rec.updates:
        assert not any(k.startswith("_") for k in ch)


def test_partial_walk_keeps_stored_centres_and_derives_from_them(monkeypatch, centres_db):
    centres_db.stored = [{"town": "Leeds", "region": "Yorkshire and the Humber"},
                         {"town": "Hull", "region": "Yorkshire and the Humber"}]
    rec = _run(monkeypatch, _row(), _detail(**CENTRE_PAGE, _centres=CENTRES[:1], _centres_complete=False))
    ch = rec.updates[0][1]
    assert centres_db.replaced == []
    assert ch["location_count"] == 2 and ch["location_sample"] == ["Hull", "Leeds"]


def test_empty_read_never_wipes_centres(monkeypatch, centres_db):
    centres_db.stored = [{"town": "Leeds", "region": "Yorkshire and the Humber"}]
    for complete in (False, True):
        rec = _run(monkeypatch, _row(), _detail(**CENTRE_PAGE, _centres=[], _centres_complete=complete))
        assert centres_db.replaced == []
        assert rec.updates[0][1]["location_count"] == 1


def test_no_stored_and_no_incoming_centres_leaves_location_unset(monkeypatch, centres_db):
    ch = _run(monkeypatch, _row(), _detail(**CENTRE_PAGE, _centres=[], _centres_complete=False)).updates[0][1]
    assert not any(k.startswith("location_") for k in ch)


def test_new_course_inserts_location_summary_then_centres(monkeypatch, centres_db):
    rec = _run(monkeypatch, None, _detail(**CENTRE_PAGE, _centres=CENTRES, _centres_complete=True))
    kind, payload = rec.updates[0]
    assert kind == "new" and payload["location_count"] == 4
    assert not any(k.startswith("_") for k in payload)
    assert centres_db.replaced[0][0] == 77
