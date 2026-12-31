"""tools/save_event_towns_20261231.py on the in-memory Supabase stand-in: plan, contract, quarantine copies, undo."""
import pytest

import data_contract as dc
import database
import quarantine as Q
from test_database_fake import FakeSB
from tools import save_event_towns_20261231 as T

ALL = {**T.PRINTED, **T.INFERRED}


def rows():
    out = [{"id": i, "source_id": 1, "conference_name": f"Event {i}", "source_url": f"https://x.org/{i}", "archived": False,
            "event_type": "course", "event_format": "in_person", "venue_name": T.NOT_A_VENUE.get(i), "city": None, "region": None,
            "country": None, "start_date": "2027-03-01", "field_evidence": None} for i in (*ALL, *T.ONLINE)]
    return out


@pytest.fixture
def sb(monkeypatch):
    monkeypatch.setenv(dc.ENV_SWITCH, "all")
    fake = FakeSB({"conferences": rows(), "data_quarantine": [], "contract_flags": []})
    monkeypatch.setattr(database, "supabase", fake)
    monkeypatch.setattr(database, "_COUNTRY_COLUMN", {"conferences": True})
    Q._AVAILABLE.clear()
    yield fake
    database.set_run_id("")


def test_lists_match_the_decision():
    assert (len(T.PRINTED), len(T.INFERRED), len(T.ONLINE)) == (50, 9, 17)
    assert len({*ALL, *T.ONLINE}) == 76 and not {2137, 6690} & {*ALL, *T.ONLINE}


def test_dry_run_writes_nothing_then_apply_then_undo(sb, capsys):
    before = [dict(r) for r in sb.tables["conferences"]]
    T.main([])
    assert "ready 76, saved 0, skipped 0" in capsys.readouterr().out
    assert sb.tables["conferences"] == before and not sb.tables["data_quarantine"]
    T.main(["--apply"])
    assert "saved 76" in capsys.readouterr().out
    now = {r["id"]: r for r in sb.tables["conferences"]}
    for i, v in ALL.items():
        assert tuple(now[i][k] for k in T.PLACE) == v[:3] and now[i]["event_format"] == "in_person"
    assert all(now[i]["event_format"] == "online" and now[i]["city"] is None for i in T.ONLINE)
    assert all(now[i]["venue_name"] is None for i in T.NOT_A_VENUE)
    assert now[1160]["field_evidence"]["city"]["method"] == "owner"
    T.main(["--undo", "--apply"])
    assert "restored 76 of 76" in capsys.readouterr().out
    back = {r["id"]: r for r in sb.tables["conferences"]}
    assert all(back[r["id"]][k] == r[k] for r in before for k in (*T.PLACE, "event_format", "venue_name"))


def test_rows_that_changed_are_left_alone(sb, capsys):
    by = {r["id"]: r for r in sb.tables["conferences"]}
    by[3090]["city"] = "Leeds"
    by[6033]["archived"] = True
    by[5967]["venue_name"] = "A real hall"
    by[2977]["region"] = "Texas"
    T.main(["--apply"])
    assert "saved 72, skipped 4" in capsys.readouterr().out
    assert by[3090]["city"] == "Leeds" and by[6033]["city"] is None and by[5967]["event_format"] == "in_person"
