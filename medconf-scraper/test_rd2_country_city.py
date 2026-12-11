"""Wave RD2 rule E (owner decision 2026-12-11, recheck report item W6 -> ISUOG #2531): the location normaliser (run inside
database.py on every insert / update) never stores a country that contradicts the city, and every region / country change it
makes gets its own holding-table entry (tools/accuracy_snapshot showed them as "no recorded reason").

ISUOG #2531 (run recheck-20261211): the extractor proposed city 'Leuven'; the first normaliser pass derived country Belgium
from it; the contract refused Leuven (no evidence) and the stored London stayed - but the re-derivation of the companions
returned no country (it equalled the stored one), so the first pass's Belgium was written beside London / region London.
Fake database only.
"""
from __future__ import annotations

import copy

import data_contract as dc
import database
import location
from test_fw5_review_fixes import ctx, install, on  # noqa: F401 (fixture)

URL = "https://www.isuog.org/event/advances-in-artificial-intelligence-for-gynecological-ultrasound.html"
ISUOG = {"id": 2531, "source_id": 14, "conference_name": "Advances in artificial intelligence for gynecological ultrasound",
         "source_url": URL, "event_type": "conference", "start_date": "2027-03-10", "end_date": "2027-03-10",
         "venue_name": None, "city": "London", "region": "London", "country": "United Kingdom", "event_format": "hybrid",
         "archived": False, "abstract_deadline": None, "abstract_open": False, "cpd_points": None, "is_on_demand": False}


def _install(monkeypatch, *rows):
    sb = install(monkeypatch, conferences=[copy.deepcopy(r) for r in rows], data_quarantine=[], contract_flags=[])
    monkeypatch.setattr(database, "_COUNTRY_COLUMN", {"conferences": True, "course_sessions": True})
    return sb


def test_city_country_helpers():
    assert location.country_contradicts_city("London", "Belgium") == "United Kingdom"
    assert location.country_contradicts_city("London", "United Kingdom") is None
    assert location.country_contradicts_city("Perth", "Australia") is None           # a homonym names no single country
    assert location.country_contradicts_city(None, "Belgium") is None


def test_red_isuog_2531_a_refused_city_never_leaves_its_country_behind(monkeypatch, on):
    """on e778b6b the region-less row ends London / London / Belgium (the recheck's result), the other London / London /
    None."""
    for region in (None, "London"):
        r = dict(ISUOG, region=region)
        sb = _install(monkeypatch, r)
        database.update_conference(2531, {"city": "Leuven"}, ctx=ctx(), existing=copy.deepcopy(r))
        row = sb.tables["conferences"][0]
        assert (row["city"], row["region"], row["country"]) == ("London", "London", "United Kingdom"), region


def test_red_a_stored_contradiction_is_put_right_by_the_city_and_recorded(monkeypatch, on):
    """the 2531 row as the recheck left it (London / London / Belgium): the next write that touches the place stores the
    city's country, and the replaced Belgium is copied with its own reason."""
    bad = dict(ISUOG, country="Belgium")
    sb = _install(monkeypatch, bad)
    database.update_conference(2531, {"city": "Leuven"}, ctx=ctx(), existing=copy.deepcopy(bad))
    row = sb.tables["conferences"][0]
    assert (row["city"], row["country"]) == ("London", "United Kingdom")
    q = [x for x in sb.tables["data_quarantine"] if x.get("field") == "country"]
    assert q and q[0]["old_value"] == "Belgium" and q[0]["reason_code"] == dc.LOCATION_NORMALISED


def test_red_country_follows_city_on_the_fake_database(monkeypatch, on):
    sb = _install(monkeypatch, ISUOG)
    row = {"country": "Belgium"}
    flags = database._country_follows_city(row, dict(ISUOG), ctx(), 14, 2531, "id=2531")
    assert "country" not in row and flags == []                     # the stored, consistent UK stays
    q = sb.tables["data_quarantine"]
    assert [(x["field"], x["reason_code"], x["old_value"]) for x in q] == [("country", dc.LOCATION_COUNTRY_CONFLICT,
                                                                           "United Kingdom")]
    row = {"country": "Belgium"}
    database._country_follows_city(row, dict(ISUOG, country=None), ctx(), 14, 2531, "id=2531")
    assert row["country"] == "United Kingdom"                       # nothing stored: the city's own country
    row = {"country": "France"}
    flags = database._country_follows_city(row, dict(ISUOG, country="Belgium"), ctx(), 14, 2531, "id=2531")
    assert "country" not in row and flags and flags[0][0] == "country"   # stored contradiction kept unchanged, flagged


def test_red_every_region_country_change_of_the_normaliser_has_a_holding_table_entry(monkeypatch, on):
    """a stored region the normaliser replaces (Leeds is in Yorkshire, not London) is copied as location_normalised."""
    leeds = dict(ISUOG, city="Leeds", region="London", event_format="in_person")
    sb = _install(monkeypatch, leeds)
    database.update_conference(2531, {"event_format": "in_person"}, ctx=ctx(), existing=copy.deepcopy(leeds))
    row = sb.tables["conferences"][0]
    assert row["region"] == "Yorkshire and the Humber"
    q = [x for x in sb.tables["data_quarantine"] if x.get("field") == "region"]
    assert len(q) == 1 and q[0]["reason_code"] == dc.LOCATION_NORMALISED and q[0]["old_value"] == "London"
    assert q[0]["new_value"]["written"] == "Yorkshire and the Humber"


def test_guard_no_copy_when_nothing_stored_changes(monkeypatch, on):
    sb = _install(monkeypatch, ISUOG)
    database.update_conference(2531, {"event_format": "hybrid"}, ctx=ctx(), existing=copy.deepcopy(ISUOG))
    assert not [x for x in sb.tables["data_quarantine"] if x.get("field") in ("region", "country")]


def test_new_codes_registered():
    for c in (dc.LOCATION_NORMALISED, dc.LOCATION_COUNTRY_CONFLICT):
        assert c in dc.CONTRACT_REASON_CODES and c not in dc.SPECIFIC_RULE_CODES


def test_guard_a_homonym_that_exists_in_the_stored_country_is_no_contradiction():
    """full-dataset dry run 2026-12-11: AACR #939 Cambridge / United States / Massachusetts and EASL #2734 Alexandria /
    United States / Virginia are right - the judged country is the lookup hint."""
    assert location.country_contradicts_city("Cambridge", "United States") is None
    assert location.country_contradicts_city("Alexandria", "United States") is None
    assert location.country_contradicts_city("Cambridge", "Belgium") == "United Kingdom"
