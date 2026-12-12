"""FX1 L2: database.patch_conference drops venue_address while the column does not exist (same probe as insert / update)."""
import data_contract as dc
import database
import quarantine as Q
from test_database_fake import FakeSB


def _install(monkeypatch, missing):
    sb = FakeSB({"conferences": [{"id": 5, "source_id": 3, "conference_name": "X Course 2027", "venue_name": "Hall",
                                  "city": "Leeds", "start_date": "2027-03-10", "end_date": "2027-03-10", "archived": False}],
                 "data_quarantine": []},
                missing_columns={"conferences": {"venue_address"}} if missing else None)
    monkeypatch.setattr(database, "supabase", sb)
    monkeypatch.setattr(database, "_COUNTRY_COLUMN", {"conferences": False, "course_sessions": False})
    monkeypatch.setattr(database, "_VENUE_ADDRESS_COLUMN", {})
    monkeypatch.delenv(dc.ENV_SWITCH, raising=False)
    return sb


def test_patch_with_venue_address_lands_without_it_while_the_column_is_missing(monkeypatch):
    sb = _install(monkeypatch, missing=True)
    assert database.patch_conference(5, {"venue_name": "Hall A", "venue_address": "1 Park Row"},
                                     expected={"venue_name": "Hall", "venue_address": None}) is True
    (w,) = sb.writes("conferences")
    assert "venue_address" not in w[2] and w[2]["venue_name"] == "Hall A"


def test_patch_of_only_venue_address_is_a_no_op_while_the_column_is_missing(monkeypatch):
    sb = _install(monkeypatch, missing=True)
    assert database.patch_conference(5, {"venue_address": "1 Park Row"}) is False
    assert sb.writes("conferences") == []


def test_patch_keeps_venue_address_once_the_column_exists(monkeypatch):
    sb = _install(monkeypatch, missing=False)
    assert database.patch_conference(5, {"venue_address": "1 Park Row"}) is True
    (w,) = sb.writes("conferences")
    assert w[2]["venue_address"] == "1 Park Row"


def test_contract_on_patch_drops_venue_address_while_the_column_is_missing(monkeypatch):
    sb = _install(monkeypatch, missing=True)
    monkeypatch.setenv(dc.ENV_SWITCH, "3")
    Q._AVAILABLE.clear()
    ok = database.patch_conference(5, {"venue_name": "Hall A", "venue_address": "1 Park Row"},
                                   ctx=database.tool_context("fx1_test", 3))
    for w in sb.writes("conferences"):
        assert "venue_address" not in w[2]
    assert ok in (True, False)          # the contract may keep the stored venue; what matters is no failing column write
