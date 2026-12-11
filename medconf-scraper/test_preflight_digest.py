"""tools/preflight_digest.py: the redacted digest of a contract pre-flight run. SYNTHETIC records only (no real page text, no
personal data): classification of removed / replaced / added, LOSES ALL TIERS, reason codes, kept-unconfirmed flags, and that
nothing outside the whitelist - and no email / phone number - reaches the output."""
import json

import pytest

from tools import preflight_digest as pd

SECRET_EMAIL = "jane.doe@example.org"
SECRET_PHONE = "+44 20 7946 0958"
SECRET_PHONE_UK = "0207 946 0958"
SECRET_DESC = "A SECRET DESCRIPTION OF THE EVENT"
SECRET_TEXT = "SECRET SOURCE TEXT FROM THE PAGE"
SECRET_EVIDENCE = "SECRET EVIDENCE SNIPPET"
SECRET_ORGANISER = "SECRET ORGANISER NAME"


def _write(table, op, **kw):
    return {"source_id": 7, "kind": "write", "table": table, "op": op, **kw}


def _quar(table, cid, field, code, old=None, new=None, row_id="1"):
    return {"source_id": 7, "kind": "quarantine", "table_name": table, "conference_id": cid, "field": field,
            "old_value": old, "new_value": new, "reason_code": code, "row_id": row_id, "writer": "scraper"}


def _tier(tid, cid, label, price, cur="GBP"):
    return {"id": tid, "conference_id": cid, "tier_label": label, "price_gbp": price, "currency": cur,
            "evidence_text": SECRET_EVIDENCE, "evidence_url": "https://example.org/fees"}


def _report(tiers_all=None, kept=None):
    return {"stamp": "20260101T000000Z", "contract_version": "t.1", "sources": [{
        "source_id": 7, "source_name": "Synthetic Society", "status": "success", "error": None,
        "summary": {}, "reads": {"rows_read": 4, "unchanged": 1, "written": 3, "blocked": 0, "failed": 0,
                                 "rejected_new_rows": 0, "deferred": 2},
        "quarantine_copies": 3, "flags": ["would lose 3/4 = 75% of prices (all stored tiers of the source)",
                                            "run status 'failed': " + SECRET_TEXT],
        "tiers": {"all": tiers_all or []}, "stored_tiers_kept_unconfirmed": {"all": kept or []},
        "description": SECRET_DESC}]}


def _records():
    return [
        # event 10: city removed, venue replaced, start_date added; a description / source_text / evidence ride along
        _write("conferences", "update", bookkeeping_only=False, row={"id": 10, "title": "Event Ten"},
               payload={"city": None, "description": SECRET_DESC, "field_evidence": {"city": {"text": SECRET_EVIDENCE}},
                        "organiser_name": SECRET_ORGANISER, "notes": SECRET_TEXT},
               targets=[{"id": 10, "diff": {"city": ["Leeds", None], "venue_name": ["Old Hall", "New Hall"],
                                            "start_date": [None, "2027-03-01"], "description": ["a", SECRET_DESC],
                                            "organiser_name": [None, SECRET_ORGANISER],
                                            "booking_url": [None, f"https://example.org/book?c={SECRET_EMAIL}"],
                                            "cpd_points": [6, 6.0]}}]),
        _write("event_page_text", "upsert", rows=[{"conference_id": 10, "main_text": SECRET_TEXT,
                                                    "source_text": SECRET_TEXT, "detail": SECRET_TEXT * 20}]),
        _write("event_page_text", "update", payload={"source_text": SECRET_TEXT},
               targets=[{"id": None, "diff": {"source_text": [None, SECRET_TEXT]}}]),
        _quar("conferences", 10, "city", "no_evidence", old="Leeds", new={"proposed": "Leeds", "written": None}),
        _quar("conferences", 10, "venue_name", "venue_not_on_page", old="Old Hall", new={"proposed": "X", "written": "New Hall"}),
        # event 11: loses all tiers
        _write("pricing_tiers", "delete", removed=[_tier(101, 11, "Standard", 100), _tier(102, 11, "Student", 50)]),
        _quar("pricing_tiers", 11, None, "replaced_by_contract", old=_tier(101, 11, "Standard", 100), row_id="101"),
        _quar("pricing_tiers", 11, None, "fee_side_charge", old=_tier(102, 11, "Student", 50), row_id="102"),
        # event 12: one tier swapped for a new price and one re-inserted unchanged (not a change)
        _write("pricing_tiers", "delete", removed=[_tier(201, 12, "Standard", 100), _tier(202, 12, "Student", 50)]),
        _write("pricing_tiers", "insert", rows=[_tier(-1, 12, "Standard", 120), _tier(-2, 12, "Student", 50)]),
        # event 13: bookkeeping only, nothing to report
        _write("conferences", "update", bookkeeping_only=True, row={"id": 13, "title": "Event Thirteen"},
               payload={"last_seen_at": "x"}, targets=[{"id": 13, "diff": {}}]),
        # flags written through contract_flags
        _write("contract_flags", "update", payload={"reason_code": "stored_value_kept_unconfirmed", "detail": SECRET_TEXT},
               filters=[["eq", ["conference_id", 14]], ["eq", ["field", "city"]]], targets=[{"id": None, "diff": {}}]),
        # a new row refused whole
        _quar("conferences", None, None, "row_invalid", new={"proposed_row": {"conference_name": "Refused Event",
                                                                              "description": SECRET_DESC}}),
        # a new row inserted with a tier
        _write("conferences", "insert", rows=[{"id": -1, "conference_name": "Brand New", "city": "York", "region": None,
                                                "description": SECRET_DESC, "start_date": "2027-05-01"}]),
        _write("pricing_tiers", "insert", rows=[_tier(-3, -1, "Delegate", 75)]),
    ]


def _digest(tmp_path):
    tiers_all = [
        {"conference_id": 11, "title": "Event Eleven", "before": [{"label": "Standard", "price": 100, "currency": "GBP"},
                                                                  {"label": "Student", "price": 50, "currency": "GBP"}],
         "after": []},
        {"conference_id": 12, "title": "Event Twelve", "before": [{"label": "Standard", "price": 100, "currency": "GBP"},
                                                                   {"label": "Student", "price": 50, "currency": "GBP"}],
         "after": [{"label": "Standard", "price": 120, "currency": "GBP"}, {"label": "Student", "price": 50, "currency": "GBP"}]},
    ]
    kept = [{"conference_id": 15, "title": "Event Fifteen", "conditions": ["incomplete_read"], "detail": SECRET_TEXT,
             "stored": 3}]
    rep, rec = tmp_path / "in.json", tmp_path / "in.jsonl"
    rep.write_text(json.dumps(_report(tiers_all, kept)), encoding="utf-8")
    rec.write_text("\n".join(json.dumps(r) for r in _records()) + "\n", encoding="utf-8")
    out = tmp_path / "out" / "digest"
    pd.write_digest(tmp_path / "in", out)
    return json.loads((tmp_path / "out" / "digest.json").read_text()), (tmp_path / "out" / "digest.md").read_text(), out


def _conf(d, cid):
    return next(c for c in d["sources"][0]["conferences"] if c["conference_id"] == cid)


def test_removed_replaced_added_classification(tmp_path):
    d, _md, _ = _digest(tmp_path)
    ch = {c["field"]: c for c in _conf(d, 10)["changes"]}
    assert ch["city"]["kind"] == "removed" and ch["city"]["before"] == "Leeds" and ch["city"]["after"] is None
    assert ch["venue_name"]["kind"] == "replaced" and (ch["venue_name"]["before"], ch["venue_name"]["after"]) == ("Old Hall", "New Hall")
    assert ch["start_date"]["kind"] == "added" and ch["start_date"]["after"] == "2027-03-01"
    assert "cpd_points" not in ch                       # 6 -> 6.0 is no change
    assert set(ch) == {"city", "venue_name", "start_date", "booking_url"}    # description / organiser_name are not whitelisted
    counts = d["sources"][0]["field_counts"]
    assert counts["city"] == {"removed": 1, "replaced": 0, "added": 1}      # the added one is the new row's city
    assert counts["venue_name"]["replaced"] == 1 and counts["start_date"]["added"] == 2   # event 10 + the new row


def test_reason_codes_attached(tmp_path):
    d, _md, _ = _digest(tmp_path)
    ch = {c["field"]: c for c in _conf(d, 10)["changes"]}
    assert ch["city"]["reasons"] == ["no_evidence"]
    assert ch["venue_name"]["reasons"] == ["venue_not_on_page"]
    assert ch["start_date"]["reasons"] == []
    removed = {t["label"]: t["reason"] for t in _conf(d, 11)["tiers"]["removed"]}
    assert removed == {"Standard": "replaced_by_contract", "Student": "fee_side_charge"}
    assert d["sources"][0]["reason_counts"]["fee_side_charge"] == 1


def test_loses_all_tiers_and_swap_handling(tmp_path):
    d, md, _ = _digest(tmp_path)
    t11 = _conf(d, 11)["tiers"]
    assert t11["loses_all_tiers"] is True and t11["before_count"] == 2 and t11["after_count"] == 0 and t11["added"] == []
    assert "LOSES ALL TIERS" in md
    t12 = _conf(d, 12)["tiers"]
    assert t12["loses_all_tiers"] is False
    assert [(t["label"], t["amount"]) for t in t12["removed"]] == [("Standard", 100.0)]       # Student re-inserted unchanged
    assert [(t["label"], t["amount"]) for t in t12["added"]] == [("Standard", 120.0)]
    assert md.count("LOSES ALL TIERS") == 1
    assert d["totals"]["events_losing_all_tiers"] == 1
    assert d["sources"][0]["field_counts"]["pricing_tiers"] == {"removed": 3, "replaced": 0, "added": 2}   # 2 (ev.11) + 1, + 1 (ev.12) + 1 (new row)


def test_new_row_refused_row_flags_and_summary(tmp_path):
    d, _md, _ = _digest(tmp_path)
    s = d["sources"][0]
    new = _conf(d, -1)
    assert new["new_row"] is True and new["title"] == "Brand New" and new["tiers"]["added"][0]["label"] == "Delegate"
    assert {c["field"] for c in new["changes"]} == {"city", "start_date"} and all(c["kind"] == "added" for c in new["changes"])
    refused = next(c for c in s["conferences"] if c.get("row_refused"))
    assert refused["row_refused"] == ["row_invalid"] and refused["title"] == "Refused Event"
    kept = {(k["conference_id"], k["field"], k["reason_code"]) for k in s["kept_unconfirmed"]}
    assert kept == {(14, "city", "stored_value_kept_unconfirmed"), (15, "pricing_tiers", "stored_tiers_kept_unconfirmed")}
    assert s["summary"] == {"read": 4, "unchanged": 1, "written": 3, "blocked": 0, "failed": 0, "deferred": 2,
                            "new_rows_refused": 0, "quarantine_copies": 3, "flags": 2}
    assert s["flags"] == ["would lose 3/4 = 75% of prices (all stored tiers of the source)", "run status 'failed'"]
    assert s["source_name"] == "Synthetic Society" and s["status"] == "success"


def test_nothing_outside_the_whitelist_or_personal_leaks(tmp_path):
    d, md, out = _digest(tmp_path)
    blob = json.dumps(d) + md + (tmp_path / "out" / "digest.json").read_text() + (tmp_path / "out" / "digest.md").read_text()
    for secret in (SECRET_EMAIL, "example.org/book?c=jane", SECRET_PHONE, SECRET_PHONE_UK, SECRET_DESC, SECRET_TEXT,
                   SECRET_EVIDENCE, SECRET_ORGANISER, "organiser_name", "source_text", "main_text", "evidence_text"):
        assert secret not in blob, secret
    assert "@" not in blob
    assert "[email]" in blob                            # the booking_url carried an address: scrubbed, not dropped


def test_scrub_backstop_and_value_shapes():
    assert pd.scrub(f"mail {SECRET_EMAIL} now") == "mail [email] now"
    for phone in (SECRET_PHONE, SECRET_PHONE_UK, "+1 (415) 555-2671", "415-555-2671", "02079460958", "(01632) 960 123"):
        assert pd.scrub(f"call {phone} today") == "call [phone] today", phone
    for keep in ("2026-12-10", "2027-03-01", "300.00", "1099.0", "10:30", "Room 12", "21 CME hours"):
        assert pd.scrub(keep) == keep
    long = pd._val("x" * 500)
    assert len(long) <= pd.MAX_STR
    assert pd._val("") is None and pd._val(False) is False and pd._val(6.5) == 6.5
    assert pd.scrub_tree({"a": [f"{SECRET_EMAIL}"], "b": {"c": SECRET_PHONE}}) == {"a": ["[email]"], "b": {"c": "[phone]"}}


def test_error_is_one_short_line_and_missing_input(tmp_path):
    rep = _report()
    rep["sources"][0].update(status="preflight_error", error="Boom: line one " + "y" * 400 + "\nsecond line " + SECRET_EMAIL)
    (tmp_path / "e.json").write_text(json.dumps(rep))
    (tmp_path / "e.jsonl").write_text("")
    pd.write_digest(tmp_path / "e", tmp_path / "o")
    d = json.loads((tmp_path / "o.json").read_text())
    err = d["sources"][0]["error"]
    assert len(err) <= pd.MAX_STR and "\n" not in err and SECRET_EMAIL not in err
    assert pd.main([str(tmp_path / "nope"), str(tmp_path / "x")]) == 2
