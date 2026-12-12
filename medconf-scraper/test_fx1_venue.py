"""FX1 H2: a dinner / social / satellite / pre-congress venue never fills or completes the event's venue."""
import location as L


def merged(text, ext_venue, ext_city):
    return L.merge_venue(ext_venue, ext_city, L.read_venue(text=text))


def test_conference_dinner_heading_venue_is_not_the_event_venue():
    assert L.read_venue(text="Conference dinner\nVenue: The Ivy, 1 West Street, London") is None
    assert merged("Conference dinner\nVenue: The Ivy, 1 West Street, London", None, "London") == {}


def test_gala_dinner_held_at_clause_is_not_the_event_venue():
    t = "The gala dinner will be held at the Natural History Museum, London."
    assert L.read_venue(text=t) is None
    assert merged(t, None, "London") == {}


def test_pre_congress_workshop_venue_does_not_replace_a_town_only_venue():
    assert merged("Pre-congress workshop\nVenue: Leeds General Infirmary, Leeds", "Leeds", "Leeds") == {}


def test_social_headings_and_subjects():
    for h in ("Gala dinner", "Welcome reception", "Social programme", "Drinks reception", "Satellite symposium",
              "Post-congress course", "Satellite workshop", "Course dinner"):
        assert L.read_venue(text=f"{h}\nVenue: The Ivy, London") is None, h
    for subj in ("The welcome reception", "The course dinner", "Drinks", "The satellite meeting"):
        assert L.read_venue(text=f"{subj} will be held at the Natural History Museum, London.") is None, subj


def test_event_venue_beside_a_dinner_venue_is_still_read():
    t = "The conference will be held at the ICC Birmingham.\nThe gala dinner will be held at the Natural History Museum, London."
    assert L.read_venue(text=t).venue_name == "ICC Birmingham"
    t2 = "Venue: ICC Birmingham, Birmingham\nSocial programme\nGala dinner\nVenue: The Ivy, London"
    assert L.read_venue(text=t2).venue_name == "ICC Birmingham"
    # a social heading belongs to the venue line under it, not to a later one past it
    t3 = "Gala dinner\nVenue: The Ivy, London\nConference\nDates: 3 May 2027\nTickets: on sale\nVenue: ICC Birmingham, Birmingham"
    assert L.read_venue(text=t3).venue_name == "ICC Birmingham"


def test_a_workshop_event_page_keeps_its_own_venue():
    assert merged("Workshop details\nVenue: Leeds General Infirmary, Leeds", "Leeds", "Leeds") == \
        {"venue_name": "Leeds General Infirmary"}
    assert L.read_venue(text="Workshop venue: Leeds General Infirmary, Leeds").venue_name == "Leeds General Infirmary"


def test_rcpsych_1752_conference_dinner_block_venue_and_address_are_not_the_event_venue():
    # live page text (trimmed): the dinner's Venue AND Address lines sit under 'Conference dinner'
    t = ("A hearing loop is available on request.\nConference dinner - Thursday 15 April\nDate: Thursday 15 April 2027\n"
         "Venue: America Square Conference Centre\nAddress: 1 America Square, 17 Crosswall, London EC3N 2LB\n"
         "Included in your ticket:\nBook your dinner ticket when you book your conference place.")
    assert L.read_venue(text=t) is None
    assert merged(t, "RCPsych", "London") == {}
