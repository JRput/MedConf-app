"""Wave OA: database.relabel_pricing_tier - short ticket label, CAS on the read label, holding copy first, contract ON only.

FX2 B2 (owner rule R8: the mass-change brake covers one-off runs): a relabel runs only inside an open brake session opened
for tools (brake_begin(..., writer='tool:...', include_tools=True)), is staged as a counted tier-set change, and is held with
the source's other relabels when they exceed the limit. Fake Supabase client, no network."""
import pytest

import data_contract as dc
import database
from test_database_contract import conf_row
from test_rd4_brake import conf, held, install  # noqa: F401
from tools import held_changes as HC

OLD = "To attend this course, there is a registration fee of"
TOOL = "tool:oa_apply"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv(dc.ENV_SWITCH, "14")
    yield
    if database.brake_active():
        database.brake_end()
    database.set_run_id("")
    database.reset_brake_report()


def tier(i, cid, label=OLD, price=250):
    return {"id": i, "conference_id": cid, "tier_label": label, "price_gbp": price, "currency": "GBP",
            "is_early_bird": False, "early_bird_deadline": None, "session_id": None,
            "evidence_url": "https://x.org/aki", "evidence_identity": "own_page", "evidence_text": f"{label} £{price}"}


def tctx():
    return dc.ContractContext(14, TOOL)


def world(monkeypatch, tiers, live=20):
    rows = [conf_row(id=i, booking_url=f"https://x.org/b{i}", conference_name=f"Course {i}") for i in range(1, live + 1)]
    return install(monkeypatch, rows=rows, pricing_tiers=[dict(t) for t in tiers])


def labels(sb):
    return {t["id"]: t["tier_label"] for t in sb.tables["pricing_tiers"]}


def copies(sb):
    return [r for r in sb.tables["data_quarantine"] if not r.get("held_at")]


def test_relabel_inside_a_tool_session_copies_first_and_lands_at_brake_end(monkeypatch):
    sb = world(monkeypatch, [tier(107590, 1), tier(2, 1, label="Trainee", price=150)])
    database.brake_begin(14, writer=TOOL, include_tools=True)
    assert database.relabel_pricing_tier(1, 107590, "Registration fee", expected_label=OLD, ctx=tctx())
    assert labels(sb)[107590] == OLD                                   # staged, not yet written
    out = database.brake_end()
    assert labels(sb) == {107590: "Registration fee", 2: "Trainee"} and held(sb) == [] and out["errors"] == 0
    c = copies(sb)
    assert len(c) == 1 and c[0]["reason_code"] == "tier_relabelled" and str(c[0]["row_id"]) == "107590"
    assert c[0]["old_value"]["tier_label"] == OLD and c[0]["old_value"]["price_gbp"] == 250
    assert {t["price_gbp"] for t in sb.tables["pricing_tiers"]} == {250, 150}    # amounts untouched, same tier ids


def test_relabel_without_an_open_session_is_refused(monkeypatch):
    sb = world(monkeypatch, [tier(5, 1)])
    assert not database.relabel_pricing_tier(1, 5, "Registration fee", expected_label=OLD, ctx=tctx())
    assert labels(sb) == {5: OLD} and sb.tables["data_quarantine"] == []
    database.brake_begin(14, writer="scraper")                         # a session that does not stage tools: refused too
    assert not database.relabel_pricing_tier(1, 5, "Registration fee", expected_label=OLD, ctx=tctx())
    database.brake_end()
    assert labels(sb) == {5: OLD} and sb.tables["data_quarantine"] == []


def test_relabel_refuses_non_ticket_label_contract_off_and_changed_label(monkeypatch):
    sb = world(monkeypatch, [tier(5, 1)])
    database.brake_begin(14, writer=TOOL, include_tools=True)
    assert not database.relabel_pricing_tier(1, 5, "Hotel accommodation", expected_label=OLD, ctx=tctx())
    assert not database.relabel_pricing_tier(1, 5, "Registration fee", expected_label="something else", ctx=tctx())
    monkeypatch.delenv(dc.ENV_SWITCH)
    assert not database.relabel_pricing_tier(1, 5, "Registration fee", expected_label=OLD, ctx=tctx())
    database.brake_end()
    assert labels(sb) == {5: OLD} and sb.tables["data_quarantine"] == []


def test_label_changed_between_staging_and_brake_end_is_not_overwritten(monkeypatch):
    sb = world(monkeypatch, [tier(5, 1)])
    database.brake_begin(14, writer=TOOL, include_tools=True)
    assert database.relabel_pricing_tier(1, 5, "Registration fee", expected_label=OLD, ctx=tctx())
    sb.tables["pricing_tiers"][0]["tier_label"] = "Delegate"            # someone else wrote it meanwhile
    database.brake_end()
    assert labels(sb) == {5: "Delegate"}


def test_two_relabels_of_one_event_count_once_and_both_land(monkeypatch):
    sb = world(monkeypatch, [tier(5, 1), tier(6, 1, label="Trainees attending pay a fee of", price=150)])
    database.brake_begin(14, writer=TOOL, include_tools=True)
    assert database.relabel_pricing_tier(1, 5, "Registration fee", expected_label=OLD, ctx=tctx())
    assert database.relabel_pricing_tier(1, 6, "Trainee", expected_label="Trainees attending pay a fee of", ctx=tctx())
    database.brake_end()
    assert labels(sb) == {5: "Registration fee", 6: "Trainee"} and len(copies(sb)) == 2


def test_relabels_up_to_the_limit_land(monkeypatch):
    sb = world(monkeypatch, [tier(100 + i, i) for i in range(1, 5)])          # 4 events, limit max(4, 20 // 10) = 4
    database.brake_begin(14, writer=TOOL, include_tools=True)
    for i in range(1, 5):
        assert database.relabel_pricing_tier(i, 100 + i, "Registration fee", expected_label=OLD, ctx=tctx())
    out = database.brake_end()
    assert set(labels(sb).values()) == {"Registration fee"} and held(sb) == [] and out["lines"] == []


def test_relabels_over_the_limit_are_held_and_can_be_approved(monkeypatch):
    sb = world(monkeypatch, [tier(100 + i, i) for i in range(1, 6)])          # 5 events > limit 4
    database.brake_begin(14, writer=TOOL, include_tools=True)
    for i in range(1, 6):
        assert database.relabel_pricing_tier(i, 100 + i, "Registration fee", expected_label=OLD, ctx=tctx())
    out = database.brake_end()
    assert set(labels(sb).values()) == {OLD}                                  # nothing written
    h = held(sb)
    assert len(h) == 5 and {r["field"] for r in h} == {"pricing_tiers"}
    assert all([t["tier_label"] for t in r["new_value"]["proposed"]] == ["Registration fee"] for r in h)
    assert out["lines"] == ["BRAKE source 14 pricing_tiers: 5 change(s) held (live 20, limit 4)"]
    res = HC.approve(database, sb, HC.select(sb, source=14, field="pricing_tiers"), apply=True)
    assert res["counts"] == {"applied": 5}
    assert sorted((t["conference_id"], t["tier_label"], t["price_gbp"]) for t in sb.tables["pricing_tiers"]) == \
        [(i, "Registration fee", 250) for i in range(1, 6)]
