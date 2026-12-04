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
    real = "A two-day course on the management of acute kidney injury for foundation doctors, with simulation sessions."
    database.insert_conference({"conference_name": "X", "description": real})
    database.update_conference(5, {"description": real})
    assert [w[1]["description"] for w in sb.writes] == [real, real]


def test_rows_without_a_description_key_gain_none(sb):
    database.insert_conference({"conference_name": "X"})
    database.update_conference(5, {"last_seen_at": "t"})
    assert all("description" not in w[1] for w in sb.writes)
