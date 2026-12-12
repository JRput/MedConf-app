"""VP4 (owner 2026-12-11, BRIEF_F "Venue - full and clear" item 5): tools/repair_venue_detail.py - restore the fuller venues /
cities the 2026-12-11 reads replaced (holding table, only while the full name is still in the page's venue context) and fill
live venues that are less detailed than their own page. Owner examples ESC #1812, ESP #2172, BSR #3272. Fixtures: the VP2
trimmed live pages (fixtures/vp2_*); no network, fake Supabase."""
from datetime import date
from pathlib import Path

import pytest

import data_contract as dc
import database
import location as L
import quarantine as Q
from test_database_fake import FakeSB
from tools import repair_venue_detail as R

FIX = Path(__file__).resolve().parent / "fixtures"
TODAY = date(2026, 12, 12)
URL = "https://example.org/event"


def html(name):
    return (FIX / name).read_text(encoding="utf-8")


def row(**kw):
    base = {"id": 1, "source_id": 36, "conference_name": "ACNAP 2027", "event_type": "conference", "source_url": URL,
            "start_date": "2027-06-11", "end_date": "2027-06-12", "event_format": "in_person", "archived": False,
            "is_on_demand": False, "venue_name": None, "venue_address": None, "city": None, "region": None, "country": None}
    base.update(kw)
    return base


def copy(cid, field, old, new, reason="replaced", source_id=36):
    return {"id": 1, "conference_id": cid, "source_id": source_id, "table_name": "conferences", "field": field, "old_value": old,
            "new_value": {"written": new, "proposed": new}, "reason_code": reason, "run_id": "scraper-20261211"}


def restored(r, copies, page_html):
    view = R.page_view(URL, html=page_html)
    return R.judge(R.plan_restore(r, copies, view), r, view, TODAY)


ESC_JUNK = ("the European Heart House in Sophia Antipolis, France, ACNAP 2027 brings together nurses and allied professionals "
            "to drive progress in cardiovascular care. The programme supports professional growth")


# ---------------------------------------------------------------- the three owner examples
def test_esc_old_venue_is_restored_while_it_is_still_in_the_page_venue_context():
    r = row(id=1812, venue_name="Sophia Antipolis", city="Sophia Antipolis", country="France")
    p = restored(r, [copy(1812, "venue_name", ESC_JUNK, "Sophia Antipolis")], html("vp2_esc_1812.html"))
    assert p.status == R.RESTORE and p.landed == {"venue_name": "European Heart House"}     # the place, not the sentence it was glued to
    assert "still in the page's venue context" in p.why


def test_esc_not_restored_when_the_page_now_names_another_venue():
    moved = html("vp2_esc_1812.html").replace("Held at the European Heart House in Sophia Antipolis", "Held at the Palais des Congrès in Antibes")
    r = row(id=1812, venue_name="Sophia Antipolis", city="Sophia Antipolis", country="France")
    p = restored(r, [copy(1812, "venue_name", ESC_JUNK, "Sophia Antipolis")], moved)
    assert p.status == R.MOVED and not p.patch and not p.landed and "venue moved - not restored" in p.why


def test_esp_street_only_venue_gets_the_headquarters_back_with_its_address():
    r = row(id=2172, source_id=49, conference_name="EScoP Course on Perinatal Pathology", venue_name="Sq. de Meeûs 18",
            city="Brussels", country="Belgium", event_type="course", start_date="2026-12-09", end_date="2026-12-11")
    old = "European Society of Pathology Headquarters, Brussels, Belgium"
    p = restored(r, [copy(2172, "venue_name", old, "Sq. de Meeûs 18", source_id=49)], html("vp2_esp_2172.html"))
    assert p.status == R.RESTORE
    assert p.landed["venue_name"] == "European Society of Pathology Headquarters"
    assert p.landed["venue_address"].startswith("Sq. de Meeûs 18")                        # the street survives as the address


def test_bsr_short_city_gets_its_full_official_name_when_the_page_agrees():
    page = html("vp2_bsr_3272.html").replace(">Crowne Plaza Newcastle<", ">Crowne Plaza Newcastle upon Tyne<")
    r = row(id=3272, source_id=127, conference_name="Paediatric trainees annual meeting", venue_name="Crowne Plaza Newcastle",
            city="Newcastle", country="United Kingdom", start_date="2027-01-21", end_date="2027-01-22")
    p = restored(r, [copy(3272, "city", "Newcastle upon Tyne", "Newcastle", source_id=127)], page)
    assert p.status == R.RESTORE and p.landed.get("city") == "Newcastle upon Tyne"


def test_bsr_without_page_evidence_is_refused_by_the_contract_with_the_owner_route_named():
    r = row(id=3272, source_id=127, conference_name="Paediatric trainees annual meeting", venue_name="Crowne Plaza Newcastle",
            city="Newcastle", country="United Kingdom", start_date="2027-01-21", end_date="2027-01-22")
    p = restored(r, [copy(3272, "city", "Newcastle upon Tyne", "Newcastle", source_id=127)], html("vp2_bsr_3272.html"))
    assert p.status == R.REFUSED and not p.landed and "restore_quarantine.py --conference-id 3272" in p.why


def test_bsr_another_reading_on_the_page_is_not_restored():
    page = html("vp2_bsr_3272.html").replace(">Crowne Plaza Newcastle<", ">Crowne Plaza Newcastle-under-Lyme, Staffordshire<")
    r = row(id=3272, source_id=127, venue_name="Crowne Plaza Newcastle", city="Newcastle", country="United Kingdom")
    p = restored(r, [copy(3272, "city", "Newcastle upon Tyne", "Newcastle", source_id=127)], page)
    assert p.status != R.RESTORE and not p.landed


def test_old_value_the_row_already_holds_or_that_is_not_fuller_is_left_alone():
    r = row(venue_name="European Heart House", city="Sophia Antipolis")
    p = R.plan_restore(r, [copy(1, "venue_name", "European Heart House", "x")], R.page_view(URL, html=html("vp2_esc_1812.html")))
    assert p.status in (R.ALREADY, R.NOT_FULLER) and not p.patch


def test_online_and_hub_rows_are_never_restored_or_filled():
    for kw in ({"event_format": "online"}, {"schedule_type": "local_centres"}, {"location_count": 3}, {"is_on_demand": True}):
        r = row(venue_name="Sophia Antipolis", city="Sophia Antipolis", **kw)
        assert R.plan_restore(r, [copy(1, "venue_name", ESC_JUNK, "x")], None).status == R.SKIPPED
        assert R.plan_audit(r, R.page_view(URL, html=html("vp2_esc_1812.html"))).status == R.SKIPPED


# ---------------------------------------------------------------- the audit
LIVERPOOL = ("Venue: Maggie O'Neill Centre, 433 Liverpool Road, Huyton, Liverpool, L36 8HT\n"
             "Date: 9 February 2027, 9.30am")


def test_audit_fills_a_town_only_venue_with_the_pages_whole_venue():
    r = row(id=2641, source_id=1, conference_name="Learn & connect: baby check", venue_name="Liverpool", city="Liverpool",
            country="United Kingdom", start_date="2027-02-09", end_date="2027-02-09")
    view = R.page_view(URL, text=LIVERPOOL)
    p = R.judge(R.plan_audit(r, view), r, view, TODAY)
    assert p.status == R.FILL and p.landed["venue_name"] == "Maggie O'Neill Centre"
    assert p.landed["venue_address"].startswith("433 Liverpool Road")


def test_audit_never_replaces_a_different_place_and_never_shortens():
    r = row(venue_name="Harrogate Convention Centre", city="Harrogate", country="United Kingdom")
    view = R.page_view(URL, text="Venue: Royal Hall, Ripon Road, Harrogate, HG1 2RA")
    p = R.plan_audit(r, view)
    assert p.status != R.FILL and not p.patch                                              # a different place: nothing proposed
    full = row(venue_name="Leeds Town Hall, Calverley Street", city="Leeds", country="United Kingdom")
    short = R.page_view(URL, text="Venue: Leeds Town Hall")
    assert R.plan_audit(full, short).status != R.FILL                                      # the page says less: nothing proposed


def test_judge_drops_a_proposal_that_would_lose_place_words():
    r = row(venue_name="Grand Hotel Leeds Calverley Street", city="Leeds", country="United Kingdom")
    view = R.page_view(URL, text="Venue: Somewhere Else, Leeds")
    bad = R.Plan(r["id"], r["source_id"], "audit", R.FILL, "forced", patch={"venue_name": "Hotel"}, before=R._cur(r))
    out = R.judge(bad, r, view, TODAY)
    assert not out.landed and not out.writes                                               # never shorter: nothing lands
    assert L.place_words(r["venue_name"]) - R._landed_words({**r, **out.landed}) == set()


# ---------------------------------------------------------------- the write path
def install(monkeypatch, n=6, copies=(), env="all"):
    rows = [row(id=i, source_id=14, conference_name=f"Baby check {i}", venue_name="Liverpool", city="Liverpool",
                country="United Kingdom", source_url=f"https://example.org/e{i}", start_date="2027-02-09", end_date="2027-02-09")
            for i in range(1, n + 1)]
    sb = FakeSB({"conferences": rows, "data_quarantine": [dict(c) for c in copies],
                 "event_page_text": [{"conference_id": r["id"], "url": r["source_url"], "outcome": "ok", "main_text": LIVERPOOL}
                                     for r in rows]})
    monkeypatch.setattr(database, "supabase", sb)
    monkeypatch.setattr(database, "_COUNTRY_COLUMN", {"conferences": False, "course_sessions": False})
    monkeypatch.setattr(database, "_DESC_QUALITY_COLUMN", {"conferences": False})
    monkeypatch.setattr(database, "_DETAIL_COLUMNS", {"conferences": True})
    monkeypatch.setattr(database, "_REPLACE_RPC", {})
    monkeypatch.setattr(database, "_SOURCE_FACTS", {})
    monkeypatch.setattr(database, "_venue_address_column_exists", lambda: True)
    monkeypatch.setattr(database, "_FLAGS_MISSING", set(), raising=False)
    monkeypatch.setattr(database, "_OPEN_FLAGS", {}, raising=False)
    monkeypatch.setenv(dc.ENV_SWITCH, env)
    Q._AVAILABLE.clear()
    Q._HELD_AVAILABLE.clear()
    database.reset_contract_stats()
    database.reset_brake_report()
    database.set_run_id("repair-venue-detail-20261212")
    return sb


@pytest.fixture(autouse=True)
def _cleanup():
    yield
    if database.brake_active():
        database.brake_end()
    database.set_run_id("")
    database.reset_brake_report()


def test_dry_run_reads_only_and_reports_per_source(monkeypatch):
    sb = install(monkeypatch, n=3)
    lines = []
    res = R.run(sb, restore=False, audit=True, apply=False, today=TODAY, out=lines.append, fetch=False)
    assert sb.writes() == [] and res["stats"][14]["audit_fill"] == 3
    text = "\n".join(lines)
    assert "| 14 | 0 | 0 | 3 | 0 |" in text and "Liverpool -> Maggie O'Neill Centre" in text and "dry run: nothing changed" in text


def test_apply_under_the_limit_writes_through_the_contract_with_holding_copies(monkeypatch):
    sb = install(monkeypatch, n=3)
    res = R.run(sb, restore=False, audit=True, apply=True, db=database, today=TODAY, out=lambda s: None, fetch=False)
    assert res["applied"][14]["held"] == 0
    for r in sb.tables["conferences"]:
        assert r["venue_name"] == "Maggie O'Neill Centre" and r["venue_address"].startswith("433 Liverpool Road")
    old = [c for c in sb.tables["data_quarantine"] if c.get("field") == "venue_name" and c.get("old_value") == "Liverpool"]
    assert len(old) == 3                                                                   # the replaced venue is in the holding table


def test_apply_over_the_brake_limit_holds_the_rows_instead_of_writing(monkeypatch):
    sb = install(monkeypatch, n=6)                                                          # 6 changes on 6 live rows: above the limit
    res = R.run(sb, restore=False, audit=True, apply=True, db=database, today=TODAY, out=lambda s: None, fetch=False)
    assert res["applied"][14]["held"] > 0
    assert all(r["venue_name"] == "Liverpool" for r in sb.tables["conferences"])           # live rows untouched
    held = [c for c in sb.tables["data_quarantine"] if c.get("held_at")]
    assert held and {c["source_id"] for c in held} == {14}


def test_restore_reads_the_holding_table_and_skips_restored_and_held_copies(monkeypatch):
    live = row(id=1, source_id=14, venue_name="Liverpool", city="Liverpool", country="United Kingdom", source_url="https://example.org/e1")
    ok = {**copy(1, "venue_name", "Maggie O'Neill Centre, 433 Liverpool Road, Huyton, Liverpool", "Liverpool", source_id=14),
          "id": 1, "removed_at": "2026-12-11T05:00:00+00:00", "restored_at": None, "held_at": None}
    done = {**ok, "id": 2, "restored_at": "2026-12-12T00:00:00+00:00"}
    held = {**ok, "id": 3, "held_at": "2026-12-11T06:00:00+00:00"}
    old = {**ok, "id": 4, "removed_at": "2026-12-01T05:00:00+00:00"}
    sb = FakeSB({"conferences": [live], "data_quarantine": [ok, done, held, old],
                 "event_page_text": [{"conference_id": 1, "url": live["source_url"], "outcome": "ok", "main_text": LIVERPOOL}]})
    got = R.load_copies(sb, "2026-12-11", None, None)
    assert [c["id"] for c in got[1]] == [1]
    lines = []
    res = R.run(sb, restore=True, audit=False, today=TODAY, out=lines.append, fetch=False)
    assert res["stats"][14]["restore_restore"] == 1 and "restore" in "\n".join(lines)


def test_apply_is_refused_without_the_production_contract_switch(monkeypatch, capsys):
    for env in ("", "14", "14,15"):
        monkeypatch.setenv(dc.ENV_SWITCH, env)
        assert R.main(["--apply", "--audit"]) == 2
    assert "DATA_CONTRACT_SOURCES=all" in capsys.readouterr().err


def test_a_row_edited_since_the_plan_is_skipped_not_overwritten(monkeypatch):
    sb = install(monkeypatch, n=2)
    plans = []
    R.run(sb, restore=False, audit=True, apply=False, today=TODAY, out=lambda s: plans.append(s), fetch=False)
    res = R.run(sb, restore=False, audit=True, apply=False, today=TODAY, out=lambda s: None, fetch=False)["plans"]
    sb.tables["conferences"][0]["venue_name"] = "Edited By Someone Else"                  # changed between the read and the write
    out = R.apply_plans(res, db=database, out=lambda s: None)
    assert out[14]["skipped"] == 1 and sb.tables["conferences"][0]["venue_name"] == "Edited By Someone Else"
    assert sb.tables["conferences"][1]["venue_name"] == "Maggie O'Neill Centre"
