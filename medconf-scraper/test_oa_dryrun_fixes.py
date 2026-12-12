"""Pre-flight of waves OA + VP (2026-12-12, GitHub run 48990564095) found three wrong venue readings; each is pinned here."""
import location
from extractors import organiser_page as op


def test_ticketing_platform_is_never_an_organiser_page():
    # BSGE #2689: its own course sold on Eventbrite - Eventbrite's "Keele University" must not replace
    # "Keele Anatomy & Surgical Training Centre"
    assert not op.is_external("https://www.eventbrite.co.uk/e/pelvic-anatomy-123", ("bsge.org.uk",))
    assert not op.is_external("https://eur.cvent.me/PWvP3G", ("isuog.org",))
    assert op.is_external("https://www.gastroconferences.org/event", ("acpgbi.org.uk",))      # a real organiser still is


def test_venue_details_heading_does_not_swallow_the_dates_line():
    # EUSEM #2793 would have stored "Dates -, Hotel Park"
    t = ("VENUE DETAILS\nDates - From 17 to 19 June 2027\nVenue - Hotel Park , Cesta Svobode 15, 4260 Bled, Slovenia, "
         "contact number: +386 4 579 18 00\nFaculty")
    r = location.read_venue(text=t)
    assert r.venue_name == "Hotel Park" and r.city == "Bled" and "contact" not in (r.address or "")
    assert "+386" not in (r.whole or "")


def test_price_and_phone_never_join_the_address():
    r = location.read_venue(text="Location\nKeele Anatomy & Surgical Training Centre,\nKeele University, ST5 5BG\nPrice £406.98")
    assert r.venue_name.startswith("Keele Anatomy & Surgical Training Centre") and "£" not in (r.whole or "")
    r2 = location.read_venue(text="Venue\nThe Studio\n7 Cannon St\nBirmingham B2 5EP\nTickets £20")
    assert r2.venue_name == "The Studio" and r2.address == "7 Cannon St, Birmingham B2 5EP"


def test_real_venues_with_field_like_words_still_read():
    for t, name in [("Venue: Contact Theatre, Oxford Road, Manchester", "Contact Theatre"),
                    ("Venue: Event City, Phoenix Way, Manchester", "Event City"),
                    ("Venue: Manchester Central, Petersfield, Manchester, M2 3GX", "Manchester Central, Petersfield")]:
        assert location.read_venue(text=t).venue_name == name


def test_hotel_block_resort_and_guest_tickets_are_not_tickets():
    """OA apply 2026-12-12: live wrong prices ARRS #2928 "exclusive block rate of" $299 (hotel room rate), AACR #1137
    "resort fee" $20 and "for adults and" $65 (guest / excursion ticket)."""
    import fee_rules
    for lab in ("ARRS attendees can access an exclusive block rate of", "In addition, there is a resort fee of",
                "Hotel rate", "for adults and"):
        assert fee_rules.label_verdict(lab)[0] is False, lab
    for lab in ("Block booking rate (5+ delegates)", "Group rate", "Registration · Member", "Student rate"):
        assert fee_rules.label_verdict(lab)[0] is True, lab
