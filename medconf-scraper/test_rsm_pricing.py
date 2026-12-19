"""RSM (source 3) price tables, 18 Dec 2026 batch-1 check (fixtures test_fixtures/pricing_pilot/3/)."""
import os

os.environ.setdefault("SUPABASE_URL", "http://127.0.0.1:9")
os.environ.setdefault("SUPABASE_KEY", "x")
os.environ.setdefault("KIMI_API_KEY", "x")

from extractors.rsm import RSMExtractor  # noqa: E402


def _a(price, label, col=""):
    return {"layout": "A", "price_text": price, "label": label, "columnHeader": col}


def _b(price, role):
    return {"layout": "B", "price_text": price, "label": role, "columnHeader": role}


def _table(items, tab, role=None, title="Tickets", layout=None):
    return {"accordionRole": role, "tabName": tab, "sectionTitle": title,
            "layoutDetected": layout or items[0]["layout"], "items": items}


def _got(raw):
    return [(t["tier_label"], t["price_gbp"]) for t in RSMExtractor._tiers_from_tables(raw)]


def test_optional_lunch_is_not_a_ticket():
    """2120 Sleep and ageing: 'Lunch (optional) £35.75' sat beside every member's £0 meeting price."""
    raw = [_table([_a("£0.00", "Meeting", "Day 1"), _a("£35.75", "Lunch (optional)", "Day 1")], "Member", "RSM Fellow"),
           _table([_b("£176.00", "Consultant / GP / SAS Doctors"), _b("£55.00", "Student")], "Non - Member")]
    assert _got(raw) == [("Member · RSM Fellow · Meeting", 0.0),
                         ("Non-Member · Consultant / GP / SAS Doctors", 176.0), ("Non-Member · Student", 55.0)]


def test_dinner_is_not_a_ticket():
    raw = [_table([_a("£411.00", "Day 1"), _a("£85.00", "Dinner"), _a("£411.00", "Day 2")], "Non - Member", "Consultant")]
    assert _got(raw) == [("Non-Member · Consultant · Day 1", 411.0), ("Non-Member · Consultant · Day 2", 411.0)]


def test_one_price_on_day_one_and_nothing_after_is_the_whole_course():
    """1953 Applied Therapeutics: Day 1 £250, Days 2-6 £0.00 = £250 for the 6-day course (non-member £750)."""
    member = [_a("£250.00", "Day 1"), _a("£35.75", "Lunch (optional)")] + [_a("£0.00", f"Day {d}") for d in range(2, 7)]
    non = [_a("£750.00", "Day 1")] + [_a("£0.00", f"Day {d}") for d in range(2, 7)]
    raw = [_table(member, "Member", "RSM Member"), _table(non, "Non - Member", "Non - Member")]
    assert _got(raw) == [("Member · RSM Member", 250.0), ("Non-Member", 750.0)]


def test_free_every_day_is_one_free_row_and_paid_days_stay_per_day():
    """605 Human experimental model: members £0 both days; non-members £411 per day."""
    raw = [_table([_a("£0.00", "Day 1"), _a("£35.75", "Lunch (optional)"), _a("£0.00", "Day 2")], "Member", "RSM Student"),
           _table([_a("£411.00", "Day 1"), _a("£411.00", "Day 2")], "Non - Member", "Consultant / GP / SAS Doctors")]
    assert _got(raw) == [("Member · RSM Student", 0.0),
                         ("Non-Member · Consultant / GP / SAS Doctors · Day 1", 411.0),
                         ("Non-Member · Consultant / GP / SAS Doctors · Day 2", 411.0)]


def test_a_later_paid_day_keeps_every_day():
    raw = [_table([_a("£0.00", "Day 1"), _a("£50.00", "Day 2")], "Member", "RSM Fellow")]
    assert _got(raw) == [("Member · RSM Fellow · Day 1", 0.0), ("Member · RSM Fellow · Day 2", 50.0)]


def test_in_person_and_virtual_tickets_are_told_apart():
    """1030 Dermatology clinical cases: £84 in person, £80 virtual for the same category."""
    raw = [_table([_b("£84.00", "Consultant / GP / SAS Doctors")], "Non - Member", title="Tickets (In Person)"),
           _table([_b("£80.00", "Consultant / GP / SAS Doctors")], "Non - Member", title="Tickets (Virtual)")]
    assert _got(raw) == [("In person · Non-Member · Consultant / GP / SAS Doctors", 84.0),
                         ("Virtual · Non-Member · Consultant / GP / SAS Doctors", 80.0)]


def test_one_ticket_section_keeps_the_old_labels():
    raw = [_table([_b("£55.00", "Resident Doctor")], "Non - Member", title="Tickets (In Person)")]
    assert _got(raw) == [("Non-Member · Resident Doctor", 55.0)]


def test_evidence_text_pairs_each_label_with_its_price():
    tiers = RSMExtractor._tiers_from_tables(
        [_table([_b("£1,105.00", "Other HCPs")], "Non - Member")])
    assert RSMExtractor.pricing_evidence_text(tiers) == "Non-Member · Other HCPs: £1,105.00"
