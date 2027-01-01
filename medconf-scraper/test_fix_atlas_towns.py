"""tools/fix_atlas_towns_20270101.py on the in-memory Supabase stand-in: dry run, apply, undo, changed rows."""
import pytest

import data_contract as dc
import database
import quarantine as Q
from test_database_fake import FakeSB
from tools import fix_atlas_towns_20270101 as T


@pytest.fixture
def sb(monkeypatch):
    monkeypatch.setenv(dc.ENV_SWITCH, "all")
    rows = [{"id": i, "source_id": 1, "conference_name": f"Event {i}", "source_url": f"https://x.org/{i}", "archived": False,
             "event_type": "course", "event_format": "in_person", "city": f[0], "region": "Illinois" if i == 4115 else None,
             "venue_name": {7007: "Skamania Lodge", 4115: "SCCM Headquarters"}.get(i), "country": None if i == 7207 else T.US,
             "start_date": "2027-03-01", "field_evidence": None} for i, f in T.FIX.items()]
    fake = FakeSB({"conferences": rows, "data_quarantine": [], "contract_flags": []})
    monkeypatch.setattr(database, "supabase", fake)
    monkeypatch.setattr(database, "_COUNTRY_COLUMN", {"conferences": True})
    Q._AVAILABLE.clear()
    yield fake
    database.set_run_id("")


def test_dry_run_apply_undo(sb):
    before = [dict(r) for r in sb.tables["conferences"]]
    assert T.main([]) == 0
    assert sb.tables["conferences"] == before and not sb.tables["data_quarantine"]
    assert T.main(["--apply"]) == 0
    now = {r["id"]: r for r in sb.tables["conferences"]}
    for r in before:
        want = {**{k: r[k] for k in (*T.PLACE, "venue_name")}, **T.FIX[r["id"]][1]}
        assert {k: now[r["id"]][k] for k in want} == want
    T.main(["--undo", "--apply"])
    back = {r["id"]: r for r in sb.tables["conferences"]}
    assert all(back[r["id"]][k] == r[k] for r in before for k in T.PLACE)


def test_a_row_that_changed_is_left_alone(sb):
    row = next(r for r in sb.tables["conferences"] if r["id"] == 6989)
    row["region"] = "Texas"
    assert T.main(["--apply"]) == 1 and row["region"] == "Texas"
