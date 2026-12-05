"""database.py write hooks that are not about location: the description boilerplate reject list. Mocked client, no network."""
import logging
from types import SimpleNamespace

import pytest

import database

BOILERPLATE = "We use cookies to enhance your browsing experience. Lorem ipsum dolor sit amet."


class _Q:
    def __init__(self, sb):
        self.sb, self.op, self.payload = sb, None, None

    def select(self, *a, **k):
        self.op = "select"
        return self

    def insert(self, p):
        self.op, self.payload = "insert", p
        return self

    def update(self, p):
        self.op, self.payload = "update", p
        return self

    def eq(self, *a):
        return self

    def limit(self, *a):
        return self

    def execute(self):
        if self.op == "select":
            return SimpleNamespace(data=[])
        self.sb.writes.append((self.op, self.payload))
        return SimpleNamespace(data=[{"id": 9}])


class _SB:
    def __init__(self):
        self.writes = []

    def table(self, _name):
        return _Q(self)


@pytest.fixture
def sb(monkeypatch):
    fake = _SB()
    monkeypatch.setattr(database, "supabase", fake)
    monkeypatch.setattr(database, "_COUNTRY_COLUMN", {})
    return fake


def _a_boilerplate_text() -> str:
    return BOILERPLATE


def test_insert_writes_boilerplate_description_as_null(sb, caplog):
    text = _a_boilerplate_text()
    with caplog.at_level(logging.INFO, logger="database"):
        database.insert_conference({"conference_name": "X", "description": text})
    assert sb.writes[0][0] == "insert" and sb.writes[0][1]["description"] is None
    assert "boilerplate rejected" in caplog.text and text[:40] in caplog.text


def test_update_writes_boilerplate_description_as_null(sb):
    text = _a_boilerplate_text()
    database.update_conference(5, {"description": text, "last_seen_at": "t"})
    op, payload = sb.writes[0]
    assert op == "update" and payload["description"] is None and payload["last_seen_at"] == "t"


def test_real_description_is_untouched(sb):
    real = ("A practical course on the assessment and management of acute kidney injury for foundation doctors, "
            "covering recognition, fluid strategy and escalation, with simulation sessions led by renal consultants.")
    database.insert_conference({"conference_name": "X", "description": real})
    database.update_conference(5, {"description": real})
    assert [w[1]["description"] for w in sb.writes] == [real, real]


def test_rows_without_a_description_key_gain_none(sb):
    database.insert_conference({"conference_name": "X"})
    database.update_conference(5, {"last_seen_at": "t"})
    assert all("description" not in w[1] for w in sb.writes)


# ---------------------------------------------------------------- FV4: online marker end to end (RCGP output shape)
def test_rcgp_shaped_row_with_a_teams_named_venue_stays_in_person(sb):
    row = {"conference_name": "GP update", "source_url": "https://x.test/e/1", "event_format": "in_person",
           "venue_name": "Teams Valley Conference Centre", "city": "Gateshead", "region": None}
    database.insert_conference(row)
    (_, payload), = sb.writes
    assert payload["event_format"] == "in_person"
    assert payload["venue_name"] == "Teams Valley Conference Centre"
    assert payload["city"] == "Gateshead"


def test_rcgp_shaped_online_row_stays_online(sb):
    row = {"conference_name": "GP update", "source_url": "https://x.test/e/2", "event_format": "online",
           "venue_name": None, "city": None, "region": None}
    database.insert_conference(row)
    (_, payload), = sb.writes
    assert payload["event_format"] == "online"


# ---------------------------------------------------------------- FV4: country-column probe
class _ProbeSB:
    def __init__(self, exc):
        self.exc = exc

    def table(self, _n):
        return self

    def select(self, *a):
        return self

    def limit(self, *a):
        return self

    def execute(self):
        raise self.exc


def test_country_probe_caches_false_only_on_the_undefined_column_error(monkeypatch, caplog):
    monkeypatch.setattr(database, "_COUNTRY_COLUMN", {})
    monkeypatch.setattr(database, "supabase", _ProbeSB(RuntimeError("canceling statement: country lookup timeout")))
    assert database._country_column_exists("conferences") is False
    assert "conferences" not in database._COUNTRY_COLUMN          # a transient error is not cached
    monkeypatch.setattr(database, "supabase", _ProbeSB(RuntimeError('42703: column conferences.country does not exist')))
    with caplog.at_level(logging.WARNING):
        assert database._country_column_exists("conferences") is False
    assert database._COUNTRY_COLUMN["conferences"] is False
    assert any("country column not found" in r.message for r in caplog.records)
