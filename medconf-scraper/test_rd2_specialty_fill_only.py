"""Wave RD2 rule A (owner decision 2026-12-11, recheck report item 1): specialty is FILL-ONLY for every source and writer until
the owner decides the specialty review. A write may fill an EMPTY stored specialty; a change of a stored non-empty one is
refused and copied to the holding table as a refused proposal (reason `specialty_fill_only`), never applied. Owner restores
(tools/restore_quarantine.py -> database.restore_conference_values) bypass the contract and still write it back.

The 11 Dec recheck (run recheck-20261211) replaced 323 stored specialties (e.g. BSH #4060 'Haematology' ->
'Musculoskeletal & Trauma'). Synthetic rows; no network, no real database.
"""
from __future__ import annotations

import copy

import data_contract as dc
import database
from test_fw5_review_fixes import URL, ctx, install, on, row  # noqa: F401 (fixture)


def codes(v):
    return {(r.field, r.reason_code) for r in v.rejections}


def test_red_a_stored_specialty_is_never_changed_by_the_scraper():
    """red on e778b6b: the recheck's authoritative / v2 specialty replaced the stored one."""
    v = dc.check_conference({"specialty": "Musculoskeletal & Trauma"}, row(specialty="Haematology"),
                            ctx(writer="scraper", authoritative={"specialty"}))
    assert "specialty" not in v.row
    assert ("specialty", dc.SPECIALTY_FILL_ONLY) in codes(v)
    r = next(r for r in v.rejections if r.field == "specialty")
    assert r.old_value == "Haematology" and r.new_value == "Musculoskeletal & Trauma"


def test_red_every_writer_is_fill_only_and_an_empty_value_never_blanks_it():
    for writer in ("scraper", "remediator", "refresh", "tool:retag_medical_education"):
        flagged = {"specialty"} if writer == "remediator" else set()
        v = dc.check_conference({"specialty": "Cardiology"}, row(specialty="Haematology"),
                                ctx(writer=writer, flagged=flagged))
        assert "specialty" not in v.row, writer
    v = dc.check_conference({"specialty": None}, row(specialty="Haematology"), ctx())
    assert "specialty" not in v.row and ("specialty", dc.SPECIALTY_FILL_ONLY) in codes(v)


def test_guard_a_fill_lands_and_the_same_value_is_no_change():
    v = dc.check_conference({"specialty": "Cardiology"}, row(specialty=None), ctx())
    assert v.row["specialty"] == "Cardiology" and not codes(v) & {("specialty", dc.SPECIALTY_FILL_ONLY)}
    v = dc.check_conference({"specialty": "Cardiology"}, None, ctx())               # insert
    assert v.row["specialty"] == "Cardiology"
    v = dc.check_conference({"specialty": " Haematology "}, row(specialty="Haematology"), ctx())
    assert ("specialty", dc.SPECIALTY_FILL_ONLY) not in codes(v)


def test_red_update_conference_copies_the_refused_change_and_writes_the_fill(monkeypatch, on):
    """database path: the refused change lands in data_quarantine as a refused proposal; another row's fill is written."""
    stored = row(id=1, specialty="Haematology")
    empty = row(id=2, specialty=None, source_url=URL + "/2")
    sb = install(monkeypatch, conferences=[copy.deepcopy(stored), copy.deepcopy(empty)], data_quarantine=[])
    database.update_conference(1, {"specialty": "Musculoskeletal & Trauma"}, ctx=ctx(), existing=copy.deepcopy(stored))
    database.update_conference(2, {"specialty": "Cardiology"}, ctx=ctx(), existing=copy.deepcopy(empty))
    rows = {r["id"]: r for r in sb.tables["conferences"]}
    assert rows[1]["specialty"] == "Haematology" and rows[2]["specialty"] == "Cardiology"
    q = [x for x in sb.tables["data_quarantine"] if x.get("field") == "specialty"]
    assert len(q) == 1 and q[0]["reason_code"] == dc.SPECIALTY_FILL_ONLY and q[0]["old_value"] == "Haematology"
    assert q[0]["new_value"] == {"proposed": "Musculoskeletal & Trauma", "written": "Haematology"}


def test_red_contract_off_paths_are_fill_only_too(monkeypatch):
    """the contract switch unset (OFF paths): update_conference / patch_conference / remediator_patch keep the stored value."""
    monkeypatch.delenv(dc.ENV_SWITCH, raising=False)
    sb = install(monkeypatch, conferences=[row(id=1, specialty="Haematology"), row(id=2, specialty=None)])
    database.update_conference(1, {"specialty": "Cardiology", "city": "York"})
    assert database.patch_conference(1, {"specialty": "Cardiology"}, expected={"specialty": "Haematology"}) is False
    assert database.remediator_patch(1, "specialty", "Cardiology", "Haematology", None) is False
    database.update_conference(2, {"specialty": "Cardiology"})
    rows = {r["id"]: r for r in sb.tables["conferences"]}
    assert rows[1]["specialty"] == "Haematology" and rows[1]["city"] == "York"
    assert rows[2]["specialty"] == "Cardiology"


def test_guard_owner_restore_still_writes_the_specialty_back(monkeypatch, on):
    sb = install(monkeypatch, conferences=[row(id=1, specialty="Musculoskeletal & Trauma")])
    assert database.restore_conference_values(1, {"specialty": "Haematology"}, {"specialty": "Musculoskeletal & Trauma"})
    assert sb.tables["conferences"][0]["specialty"] == "Haematology"


def test_specialty_fill_only_is_a_refusal_code_not_a_specific_rule():
    assert dc.SPECIALTY_FILL_ONLY in dc.CONTRACT_REASON_CODES and dc.SPECIALTY_FILL_ONLY in dc.ALL_REASON_CODES
    assert dc.SPECIALTY_FILL_ONLY not in dc.SPECIFIC_RULE_CODES
