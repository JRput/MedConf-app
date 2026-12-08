import json
from tools import repair_document_pricing as R


def test_document_is_bad_cases():
    assert R.document_is_bad("cost-of-training-2024.pdf", 2027)[0]
    assert R.document_is_bad("Brochure membership updated Jan 2025.pdf", 2027)[0]
    assert R.document_is_bad("aaos-2026-reg-rates.pdf", 2027)[0]
    assert not R.document_is_bad("aaos-2026-reg-rates.pdf", 2026)[0]
    ok, why = R.document_is_bad("registration-fees-2027.pdf", 2027)
    assert not ok and "event-specific" in why
    assert R.document_is_bad("ESHRE-2026-Registrations-report-dd-16-10-2026_c.pdf", 2026)[0]


def _w(d, date, name, patches):
    p = d / date
    p.mkdir(parents=True)
    (p / name).write_text(json.dumps({"patches_applied": patches}))


def test_scan_newer_wins(tmp_path):
    pr = lambda cid, doc, label: {"conference_id": cid, "field": "pricing", "method": f"explorer:pdf:{doc}",
                                  "value_after": f"[{{'tier_label': '{label}', 'price_gbp': 1.0}}]"}
    lk = {"conference_id": 5, "field": "booking_url", "method": "external_link_follow:explorer:pdf:x.pdf",
          "value_after": "https://a.org/docs/Cost%20of%20Training.pdf"}
    venue = {"conference_id": 5, "field": "venue_name", "method": "explorer:text", "value_after": "Hall"}
    _w(tmp_path, "2026-10-05", "source-1.json", [pr(5, "old.pdf", "Old label"), lk, venue])
    _w(tmp_path, "2026-10-21", "source-1.json", [pr(5, "new.pdf", "New label")])
    out = R.scan([tmp_path])
    assert out[5]["pricing"]["doc"] == "new.pdf"
    assert out[5]["pricing"]["labels"] == ["New label"]
    assert out[5]["links"]["booking_url"]["doc"] == "Cost of Training.pdf"
    assert "venue_name" not in out[5]["links"]


ROW = {"id": 1, "start_date": "2027-01-29", "source_url": "https://s/x", "booking_url": None}
PR = {"doc": "cost-of-training-2024.pdf", "truncated": False,
      "labels": ["The total cost of sitting the MRCPsych examinations in 2023 for PMPT/Associates is", "Fees"]}


def test_tier_decisions():
    t = lambda *ls: [{"tier_label": x} for x in ls]
    assert R.decide_tiers(ROW, t("The total cost of sitting the MRCPsych examinations in 2023 for PMPT/Associates is", "Fees"), PR)[0] == "delete"
    assert R.decide_tiers(ROW, t("Fees", "Early bird delegate"), PR)[0] == "manual"
    assert R.decide_tiers(ROW, [], PR)[0] == "none"
    good = {**PR, "doc": "registration-fees-2027.pdf"}
    assert R.decide_tiers(ROW, t("Fees"), good)[0] == "keep"
    trunc = {**PR, "truncated": True, "labels": ["The total cost of sitting the MRCPsych examinations in 2023 for PMPT/Associates is"]}
    assert R.decide_tiers(ROW, t("The total cost of sitting the MRCPsych examinations in 2023 for PMPT/Associates is", "Fees"), trunc)[0] == "delete"


def test_link_decisions():
    row = {**ROW, "booking_url": "https://a/cost-of-training-2024.pdf"}
    assert R.decide_link(row, "booking_url", None)[0] == "reset"
    row2 = {**ROW, "booking_url": "https://a/registration-fees-2027.pdf"}
    assert R.decide_link(row2, "booking_url", None)[0] == "keep"
    assert R.decide_link(ROW, "booking_url", None)[0] == "ok"


def test_db_scan_link_decision_bad_booking_good_organiser():
    row = {**ROW, "booking_url": "https://a/Membership-rates.pdf", "organiser_url": "https://a/registration-fees-2027.pdf"}
    assert R.decide_link(row, "booking_url", None)[0] == "reset"
    assert R.decide_link(row, "organiser_url", None)[0] == "keep"


def test_explicit_list_parsing_and_decision():
    assert R.parse_id_list("1870, 2596,2168,3111,1870") == [1870, 2596, 2168, 3111]
    assert R.parse_id_list(None) == []
    import pytest
    with pytest.raises(ValueError):
        R.parse_id_list("12,x")
    assert R.decide_tiers_explicit([{"tier_label": "Student"}]) == ("delete", "explicit", "")
    assert R.decide_tiers_explicit([])[0] == "none"


# ---- FV1c (writes go through database.py; fake Supabase client)
def _db(monkeypatch, tiers, rows=()):
    import database
    from test_database_fake import FakeSB
    sb = FakeSB({"pricing_tiers": tiers, "conferences": list(rows)})
    monkeypatch.setattr(database, "supabase", sb)
    monkeypatch.delenv("DATA_CONTRACT_SOURCES", raising=False)
    return sb


def test_delete_decided_tiers_skips_when_ids_changed(monkeypatch):
    sb = _db(monkeypatch, [{"id": i, "conference_id": 7, "tier_label": l} for i, l in ((1, "a"), (2, "b"), (3, "c"))])
    decided = [{"id": 1, "tier_label": "a"}, {"id": 2, "tier_label": "b"}]
    fetcher = lambda ids: {7: [dict(t) for t in sb.tables["pricing_tiers"]]}
    assert R.delete_decided_tiers(7, decided, fetcher) == 0
    assert len(sb.tables["pricing_tiers"]) == 3


def test_delete_decided_tiers_deletes_exact_ids(monkeypatch):
    sb = _db(monkeypatch, [{"id": i, "conference_id": 7, "tier_label": l} for i, l in ((1, "a"), (2, "b"))])
    decided = [{"id": 1, "tier_label": "a"}, {"id": 2, "tier_label": "b"}]
    fetcher = lambda ids: {7: [dict(t) for t in sb.tables["pricing_tiers"]]}
    assert R.delete_decided_tiers(7, decided, fetcher) == 2
    assert sb.tables["pricing_tiers"] == []


def test_contract_on_the_deleted_tiers_are_copied_first(monkeypatch):
    sb = _db(monkeypatch, [{"id": 1, "conference_id": 7, "tier_label": "a"}], rows=[{"id": 7, "source_id": 5}])
    monkeypatch.setenv("DATA_CONTRACT_SOURCES", "5")
    decided = [{"id": 1, "tier_label": "a"}]
    assert R.delete_decided_tiers(7, decided, lambda ids: {7: [dict(t) for t in sb.tables["pricing_tiers"]]}, source_id=5) == 1
    assert [c["old_value"]["tier_label"] for c in sb.tables["data_quarantine"]] == ["a"]
    assert sb.tables["data_quarantine"][0]["reason_code"] == "document_pricing"


def test_apply_row_link_reset_is_cas_and_never_touches_an_archived_row(monkeypatch):
    row = {"id": 5, "source_id": 3, "source_url": "https://x/event", "booking_url": "https://a/b.pdf", "archived": False}
    sb = _db(monkeypatch, [], rows=[dict(row, listing_hash="h", remediation_attempted_at="t")])
    res = R.apply_row(row, "none", [], {"booking_url": "reset", "organiser_url": "ok"})
    c = sb.tables["conferences"][0]
    assert res == {"tiers": 0, "links": 1, "skipped": 0}
    assert c["booking_url"] == "https://x/event" and c["listing_hash"] is None and c["remediation_attempted_at"] is None
    # edited since the read: skipped
    sb2 = _db(monkeypatch, [], rows=[dict(row, booking_url="https://other/now")])
    assert R.apply_row(row, "none", [], {"booking_url": "reset"}) == {"tiers": 0, "links": 0, "skipped": 1}
    # archived since the read: skipped
    sb3 = _db(monkeypatch, [], rows=[dict(row, archived=True)])
    assert R.apply_row(row, "none", [], {"booking_url": "reset"})["links"] == 0 and sb3.tables["conferences"][0]["booking_url"] == "https://a/b.pdf"


def test_labels_match_strict():
    assert not R.labels_match("Registration fees · Member", "Registration fees")
    long = "The total cost of sitting the MRCPsych examinations in 2023 for PMPT/Associates is"
    assert R.labels_match("The total cost of sitting the MRCPsych examinations in 2023 ", long)
    assert R.labels_match("Fees", "fees")
    assert not R.labels_match("Fees · Student", "Fees")


def test_bad_words_word_boundaries():
    for n in ("Example-registration-form.pdf", "Reporting-guidance-fees-2027.pdf",
              "Registration-and-training-day-2027.pdf"):
        assert not R.document_is_bad(n, 2027)[0], n
    assert R.document_is_bad("Exam-fees.pdf", 2027)[0]
    assert R.document_is_bad("Cost%20of%20Training.pdf", 2027)[0]


def test_year_rule_uses_title_years():
    t = "RCPsych Winter Conference 2026/27"
    assert not R.document_is_bad("Winter-Meeting-2026-fees.pdf", 2027, t)[0]
    assert not R.document_is_bad("fees-2026-2027.pdf", 2027)[0]
    assert R.document_is_bad("aaos-2026-reg-rates.pdf", 2027)[0]
    assert R.document_is_bad("rates-2024.pdf", 2027, "Meeting 2027")[0]
