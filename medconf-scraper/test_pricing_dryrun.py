"""tools/pricing_dryrun.py: the people-facing sheet built from a read-only preflight result."""
from tools.pricing_dryrun import render


def test_sheet_lists_changed_events_and_flags_other_field_changes():
    r = {"stamp": "X", "sources": [
        {"source_id": 3, "source_name": "RSM", "reads": {"rows_read": 5}, "new_rows": {"count": 1},
         "stored_tiers_kept_unconfirmed": {"conferences": 2}, "fields": {"venue_name": {"kept": 3, "changed": 1}},
         "tiers": {"added_rows": 1, "removed_rows": 1, "all": [
             {"conference_id": 1953, "title": "Applied | Therapeutics",
              "before": [{"label": "Member · Day 1", "price": 250, "currency": "GBP"}],
              "after": [{"label": "Member · RSM Member", "price": 250, "currency": "GBP"}]},
             {"conference_id": -1, "title": "New course", "before": [],
              "after": [{"label": "Delegate", "price": 1370, "currency": "GBP"}]}]}},
        {"source_id": 28, "error": "boom"}]}
    md = render(r, "main", "abc")
    assert "| RSM (3) | ? | 5 | ? | ? | 2 | 1 | 1 | 1 (1) | 2 | venue_name 1 |" in md
    assert "| Applied / Therapeutics [1953] | Member · Day 1: GBP 250.00 | Member · RSM Member: GBP 250.00 | |" in md
    assert "New course (new event) [-1] | (no price) | Delegate: GBP 1,370.00 |" in md
    assert "error: boom" in md
