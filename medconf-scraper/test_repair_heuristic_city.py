import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
from repair_heuristic_city import decide, scan  # noqa: E402


def row(**k):
    base = dict(event_format="in-person", venue_name=None, conference_name="", region=None)
    base.update(k)
    return base


def test_online_null():
    assert decide(row(event_format="online", venue_name="London"), "London") == ("null", "online event")


def test_venue_keep():
    d, why = decide(row(venue_name="Royal College of Physicians, London"), "London")
    assert d == "keep" and "venue_name" in why


def test_name_keep():
    d, why = decide(row(conference_name="FAMUS/FUSIC Course, Reading"), "Reading")
    assert d == "keep" and "conference_name" in why


def test_foreign_venue_null():
    assert decide(row(venue_name="Centre de Congrès de Val d'Isère", conference_name="EANM"), "Reading") == (
        "null", "uncorroborated heuristic")


def test_region_keep():
    d, why = decide(row(region="London"), "London")
    assert d == "keep" and "region" in why


def test_whole_word():
    assert decide(row(venue_name="Spreading Hall"), "Reading")[0] == "null"


def _write(d, date, sid, patches):
    p = d / date
    p.mkdir(parents=True, exist_ok=True)
    (p / f"source-{sid}.json").write_text(json.dumps({"patches_applied": patches}))


def P(cid, field, after, method):
    return {"conference_id": cid, "conference_name": "x", "field": field,
            "value_before": None, "value_after": after, "method": method}


def test_scan(tmp_path):
    _write(tmp_path, "2026-10-01", 1, [
        P(1, "city", "Reading", "heuristic_known_city"),
        P(2, "city", "Sheffield", "heuristic_postcode_prefix"),
        P(3, "city", "London", "heuristic_postcode_prefix"),
        P(4, "venue_name", "Foo", "heuristic_known_city"),
    ])
    _write(tmp_path, "2026-10-05", 1, [P(1, "city", "London", "heuristic_known_city")])
    got = scan([tmp_path])
    assert set(got) == {1, 2}
    assert got[1] == ("London", "2026-10-05")
    assert got[2][0] == "Sheffield"


# ---- G: the write is compare-and-swap on the city that was read, through database.py ---------------
def _fake(monkeypatch, rows):
    import database
    from test_database_fake import FakeSB
    sb = FakeSB({"conferences": rows})
    monkeypatch.setattr(database, "supabase", sb)
    monkeypatch.delenv("DATA_CONTRACT_SOURCES", raising=False)
    return sb


def test_patch_carries_city_precondition(monkeypatch):
    from repair_heuristic_city import apply_null
    sb = _fake(monkeypatch, [{"id": 7, "source_id": 3, "city": "Tunbridge Wells", "remediation_attempted_at": "2026-10-01"}])
    assert apply_null({"id": 7, "source_id": 3, "city": "Tunbridge Wells"}) is True
    assert sb.tables["conferences"][0]["city"] is None and sb.tables["conferences"][0]["remediation_attempted_at"] is None
    assert sb.writes("conferences", "update")[0][2] == {"city": None, "remediation_attempted_at": None}


def test_patch_empty_result_is_skipped_not_error(monkeypatch, capsys):
    from repair_heuristic_city import apply_null
    sb = _fake(monkeypatch, [{"id": 9, "source_id": 3, "city": "London"}])           # edited since it was read
    assert apply_null({"id": 9, "source_id": 3, "city": "Reading"}) is False
    assert "row 9 changed since read, skipped" in capsys.readouterr().out
    assert sb.tables["conferences"][0]["city"] == "London"


def test_a_write_error_propagates(monkeypatch):
    import pytest
    from repair_heuristic_city import apply_null
    import database

    class Boom:
        def table(self, name):
            raise RuntimeError("HTTP 500")
    monkeypatch.setattr(database, "supabase", Boom())
    monkeypatch.delenv("DATA_CONTRACT_SOURCES", raising=False)
    with pytest.raises(RuntimeError):
        apply_null({"id": 1, "source_id": 3, "city": "Reading"})


def test_contract_on_the_old_city_is_copied_first(monkeypatch):
    from repair_heuristic_city import apply_null
    sb = _fake(monkeypatch, [{"id": 7, "source_id": 3, "conference_name": "Course 2027", "event_type": "course", "city": "Reading",
                              "source_url": "https://x.org/c", "start_date": "2027-03-10", "end_date": "2027-03-11"}])
    monkeypatch.setenv("DATA_CONTRACT_SOURCES", "3")
    assert apply_null({"id": 7, "source_id": 3, "city": "Reading"}) is True
    assert sb.tables["conferences"][0]["city"] is None
    cp = sb.tables["data_quarantine"]
    assert [(c["field"], c["old_value"]) for c in cp] == [("city", "Reading")] and cp[0]["writer"] == "tool:repair_heuristic_city"
