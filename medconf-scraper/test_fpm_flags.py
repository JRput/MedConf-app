"""FPM (source 35): Rai's flags of 2026-12-16 on the two live events.

Virtual Town Hall (4343): the page says "This is a free members-only event." and shows no fee; MedConf showed a
£1,365 "Annual PMST fee" (a training fee from another FPM page). The extractor now reads the free sentence as one
£0 tier, which the data contract keeps, so a complete nightly read replaces the stored training fee.
FPM Parliamentary Breakfast (4589): the venue is read from the page's "Location:" line without the bracketed note.
Page texts are the live pages' text as read on 2026-12-16."""
import data_contract as dc
from extractors.fpm import FPMExtractor

TOWN_HALL = (
    "Virtual Town Hall Meeting with Dr Sheuli Porkess Monday 8 February 2027 12:30 - 13:45 We are excited to announce "
    "that the next virtual Town Hall meeting will take place at 12:30 – 13:45 (UK time) on Monday 8 February 2027. The "
    "event offers an opportunity to contribute to shaping FPM’s future, and is a great chance to reconnect with Dr "
    "Porkess and share your valuable input. We hope you’ll join us! More details to follow. This is a free members-only "
    "event. You must register to confirm your attendance. Please log in to My FPM first. Please note that you will need "
    "to have paid your 2027 membership subscription in full to view and book a ticket. Register Now"
)
BREAKFAST = (
    "FPM Parliamentary Breakfast Thursday 11 March 2027 08:30-10:00 Save the date! Hosted at the House of Lords, the "
    "inaugural FPM Parliamentary Breakfast will bring together FPM members ... Agenda 08:15 – Arrive early to allow for "
    "search and screening by the Parliamentary security. Average queue time is 30 minutes. 08:45 – FPM event "
    "registration 09:00 – Dr Sheuli Porkess PFPM Opening Remarks 09:15 – Speaker TBC 09:30 – Networking 10:00 – "
    "Departure Please note the agenda may be subject to minor changes. Please note this event is open only to FPM "
    "members and invited senior leaders and colleagues. Date: Thursday 11 March 2027 Time: 08:30 – 10:00 (UK time) "
    "Location: House of Lords, London, SW1A 0PW (this is an in-person event only) Dress code: Business attire Bookings "
    "will open shortly. Please note our booking terms and conditions and our privacy policy."
)


def test_free_members_only_sentence_is_one_free_tier():
    assert FPMExtractor._free_event_tier(TOWN_HALL) == [{
        "tier_label": "FPM members · Free", "price_gbp": 0.0, "currency": "GBP",
        "is_early_bird": False, "early_bird_deadline": None}]


def test_free_event_without_members_only():
    assert FPMExtractor._free_event_tier("This is a free event. Register now.")[0]["tier_label"] == "All attendees · Free"


def test_no_price_published_stays_empty():
    assert FPMExtractor._free_event_tier(BREAKFAST) == []
    assert FPMExtractor._free_event_tier("Free to attend webinar series") == []   # badge words alone are not a price


def test_contract_keeps_the_free_tier_with_page_evidence():
    ctx = dc.ContractContext(source_id=35, writer="scraper", corpus=[{
        "url": "https://www.fpm.org.uk/event/virtual-town-hall-meeting-with-dr-sheuli-porkess-3/",
        "identity": "own_page", "kind": "page", "text": TOWN_HALL}])
    conf = {"conference_name": "Virtual Town Hall Meeting with Dr Sheuli Porkess", "start_date": "2027-02-08"}
    v = dc.check_tiers(FPMExtractor._free_event_tier(TOWN_HALL), conf, ctx)
    assert [t["tier_label"] for t in v.kept] == ["FPM members · Free"] and not v.rejected
    assert "free members-only event" in v.kept[0]["evidence_text"]


def test_contract_refuses_the_pmst_training_fee_on_either_page():
    for text, name in ((TOWN_HALL, "Virtual Town Hall Meeting with Dr Sheuli Porkess"),
                       (BREAKFAST, "FPM Parliamentary Breakfast")):
        ctx = dc.ContractContext(source_id=35, writer="remediator", corpus=[{
            "url": "https://www.fpm.org.uk/event/x/", "identity": "own_page", "kind": "page", "text": text}])
        v = dc.check_tiers([{"tier_label": "Annual PMST fee", "price_gbp": 1365, "currency": "GBP"}],
                           {"conference_name": name, "start_date": "2027-03-11"}, ctx)
        assert not v.kept


def test_breakfast_venue_from_the_location_line():
    v = FPMExtractor._extract_venue("<html></html>", BREAKFAST, {"event_format": "in_person"})
    assert v["venue_name"] == "House of Lords"
    assert v["city"] == "London" and v["region"] == "London" and v["_postcode"] == "SW1A 0PW"
    assert v["event_format"] == "in_person"


def test_online_event_venue_unchanged():
    v = FPMExtractor._extract_venue("<html></html>", TOWN_HALL, {"event_format": "online"})
    assert v == {"event_format": "online", "venue_name": None, "city": None, "region": None}


def test_street_address_still_wins_over_the_location_line():
    text = "This hybrid event is taking place online and at 10 Union Street, London on 24 November. Location: Elsewhere, Leeds"
    v = FPMExtractor._extract_venue("", text, {"event_format": "hybrid"})
    assert v["venue_name"] == "10 Union Street" and v["city"] == "London"


def test_location_line_online_or_tbc_is_ignored():
    for loc in ("Online", "TBC", "Virtual (Zoom)"):
        v = FPMExtractor._extract_venue("", f"Date: 1 May 2027 Location: {loc} Dress code: none", {"event_format": "in_person"})
        assert v["venue_name"] is None and v["city"] is None


def test_removal_tool_matches_only_the_training_fee():
    from tools.remove_fpm_training_fee import is_training_fee
    assert is_training_fee("Annual PMST fee")
    assert is_training_fee("Pharmaceutical Medicine Specialty Training fee")
    assert not is_training_fee("FPM members · Free")
    assert not is_training_fee("In-person · Member")


def test_free_tier_kept_when_the_page_puts_the_sentence_under_a_non_fee_heading():
    # Live 17/18 Dec: the contract refused the £0 tier (fee_not_ticket_section): on the full page the sentence sits
    # under a heading that is not a fee heading. The extractor's structured evidence (the sentence) now carries it.
    page = "Booking terms\n" + TOWN_HALL                  # a non-fee heading: without the structured line, refused
    ev = {"url": "https://www.fpm.org.uk/event/virtual-town-hall-meeting-with-dr-sheuli-porkess-3/",
          "identity": "own_page", "kind": "structured",
          "text": "This is a free members-only event.\nFPM members · Free: £0.00"}
    ctx = dc.ContractContext(source_id=35, writer="scraper", corpus=[
        {"url": ev["url"], "identity": "own_page", "kind": "page", "text": page}, ev])
    conf = {"conference_name": "Virtual Town Hall Meeting with Dr Sheuli Porkess", "start_date": "2027-02-08"}
    v = dc.check_tiers(FPMExtractor._free_event_tier(TOWN_HALL), conf, ctx)
    assert [t["tier_label"] for t in v.kept] == ["FPM members · Free"] and not v.rejected
