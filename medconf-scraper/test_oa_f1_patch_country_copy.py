"""OA F1 (2026-12-12): patch_conference copies a stored country / region it replaces to the holding table
(ISUOG #2531 'Belgium' was replaced on 2026-12-11 with no copy)."""
import database
import data_contract


def test_patch_conference_copies_replaced_country(monkeypatch):
    recorded = []
    ex = {"id": 2531, "source_id": 56, "conference_name": "AI for gynecological ultrasound", "city": "London",
          "country": "Belgium", "region": None, "venue_name": None, "event_format": "hybrid",
          "start_date": "2027-04-10", "end_date": "2027-04-10", "source_url": "https://example.org/e/2531"}
    monkeypatch.setattr(database, "_contract_on_for", lambda cid, existing, ctx=None: (True, 56))
    monkeypatch.setattr(database.quarantine, "require", lambda c: None)
    monkeypatch.setattr(database.quarantine, "record", lambda c, rows, **k: recorded.extend(list(rows)) or [])
    monkeypatch.setattr(database, "_conference_flags_after_judge", lambda *a, **k: None)
    monkeypatch.setattr(database, "_owner_change_refused", lambda *a, **k: False)

    class _V:
        def __init__(self):
            self.reject_row, self.rejections, self.row = False, [], {"country": "United Kingdom"}
    monkeypatch.setattr(database, "_judge_conference", lambda *a, **k: (_V(), []))
    monkeypatch.setattr(database, "_merge_field_evidence", lambda *a, **k: None)

    class _Q:
        def update(self, row):
            return self
        def eq(self, *a):
            return self
        def execute(self):
            return type("R", (), {"data": [{"id": 2531}]})()
    monkeypatch.setattr(database.supabase, "table", lambda name: _Q())
    monkeypatch.setattr(database, "_apply_cas", lambda q, expected: q)
    ctx = data_contract.ContractContext(source_id=56, writer="tool:oa_apply")
    assert database.patch_conference(2531, {"country": "United Kingdom"}, ctx=ctx, existing=ex)
    copies = [r for r in recorded if r.get("field") == "country"]
    assert len(copies) == 1 and copies[0]["old_value"] == "Belgium"
