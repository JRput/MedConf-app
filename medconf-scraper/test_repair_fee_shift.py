"""tools/repair_fee_shift.py (D4-ACP): which stored tiers it plans to delete (pure rules, no network, no database)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))

import repair_fee_shift as R  # noqa: E402

T0, T1 = "2026-10-29T11:05:29+00:00", "2026-12-11T05:00:00+00:00"


def _t(i, label, price, created=T0, cid=2880, evidence=None):
    return {"id": i, "conference_id": cid, "tier_label": label, "price_gbp": price, "currency": "GBP",
            "created_at": created, "written_by": None, "evidence_text": evidence, "session_id": None}


CONF = {2880: {"id": 2880, "source_id": 37, "conference_name": "Portsmouth Colorectal Congress"}}


def test_shifted_label_rule():
    assert R.shifted_label("for 1 Day Consultant Early Bird") == "for 1 Day"
    assert R.shifted_label("for 2 Days Student Early Bird") == "for 2 Days"
    assert R.shifted_label("GBP Early Bird") == "GBP"
    assert R.shifted_label("(GBP) Early Bird Fellow/ SPR") == "(GBP)"
    for ok in ("Whole Event Consultant", "Virtual Attendence Student", "Two-day pass", "Member", "Early bird - GBP",
               "Formal dinner", "GBP", "Day rate", "Fellow"):
        assert R.shifted_label(ok) is None, ok


def test_whole_reading_is_deleted_other_writes_kept():
    tiers = {2880: [_t(1, "Whole Event Consultant", 80), _t(2, "for 1 Day Student", 500), _t(3, "GBP Early Bird", 210),
                    _t(4, "Consultant", 300, created=T1, evidence="Consultant £300")]}
    plan = R.plan_events(CONF, tiers, None)
    assert len(plan) == 1 and plan[0]["reason"] == "fee_shift"
    assert [t["id"] for t in plan[0]["delete"]] == [1, 2, 3]
    assert [t["id"] for t in plan[0]["keep"]] == [4]


def test_clean_event_untouched_and_archived_ignored():
    tiers = {2880: [_t(1, "Consultant", 300), _t(2, "Student", 50)], 9: [_t(5, "for 1 Day Student", 500, cid=9)]}
    assert R.plan_events(CONF, tiers, None) == []          # 9 is not live (not in confs)


def test_membership_class_needs_page_evidence():
    page = {("Senior Member Retired or reached the age of 65", 57.0), ("Staff Grade Member Medical practitioners", 95.0)}
    tiers = {2880: [_t(1, "Senior Member Retired or reached the age of 65", 57), _t(2, "Staff Grade Member Medical practitioners", 95)]}
    plan = R.plan_events(CONF, tiers, page)
    assert plan and plan[0]["reason"] == "membership_fee" and len(plan[0]["delete"]) == 2
    assert R.plan_events(CONF, tiers, None) == []          # page not read -> nothing (never guessed)
    one = {2880: [_t(1, "Senior Member Retired or reached the age of 65", 57), _t(2, "Delegate", 95)]}
    assert R.plan_events(CONF, one, page) == []            # one coincidental match is not evidence


def test_only_filter():
    tiers = {2880: [_t(1, "for 1 Day Student", 500)]}
    assert R.plan_events(CONF, tiers, None, only={1}) == []
    assert len(R.plan_events(CONF, tiers, None, only={2880})) == 1
