"""EV-L3 (owner 2026-12-14): a city comes from the event's own location field or a labelled venue line - never from site
chrome or the organiser's office address.

Incident: RCPCH AAC Training Day rows 3128/3131/3133 (location field "Online") were stored with city "London". Remediator
run 39573419666 (2026-10-21, group E) patched them after reading the page; the fixer of that day returned the first known
UK city anywhere in the page text, and the RCPCH footer reads "Registered office: 5-11 Theobalds Road London WC1X 8SH".
The 2026-10-30 hardening closed the bare-word heuristic, but the LLM step still saw that footer line (7 words = "prose")
and accepted "London" because a postcode follows it. Now: footer-signature lines never reach the model or the context
check, and a location field that says online stops both the venue and the city step.
"""
from remediator.fixers.venue import city_in_location_context, fix_city, fix_venue, location_says_online, main_content

FOOTER = ("© Copyright 2026 | Incorporated by Royal Charter and Registered as a Charity in England and Wales: 1057744\n"
          "Registered office: 5-11 Theobalds Road London WC1X 8SH\n"
          "RCPCH, 5-11 Theobalds Road, London")
BODY = ("Aim\nThis aim of this Training Day is to provide guidance and advice to eligible RCPCH Ordinary Members and Fellows "
        "who represent the College on AACs for recruiting substantive Consultants in the NHS.\n")


def _llm(answer):
    return lambda prompt: answer


def _none(prompt):
    return None


def test_location_field_online_plus_footer_address_gives_no_city():
    page = "Advisory Appointments Committee (AAC) Training Day - March\nDate: 10 March 2027\nLocation\nOnline\n" \
           "Spaces available\n" + BODY + FOOTER
    assert location_says_online(page)
    assert fix_city({"event_format": "in_person"}, page, _llm("London")) == (None, None)
    assert fix_city({"event_format": None}, page, _none) == (None, None)
    assert fix_venue({}, page, _llm("Royal College of Paediatrics and Child Health")) == (None, None)


def test_labelled_online_value_is_no_venue():
    page = "Event title\nLocation: Online\n" + BODY + FOOTER
    assert location_says_online(page)
    assert fix_venue({}, page, _none) == (None, None)
    assert fix_city({}, page, _llm("London")) == (None, None)


def test_footer_address_never_reaches_the_model_or_the_context_check():
    """No location field at all: the model may only see the event's own prose; the registered office is not that."""
    page = "Some study day\nDate: 4 May 2027\n" + BODY + FOOTER
    assert not location_says_online(page)
    main = main_content(page)
    assert "Theobalds" not in main and "Registered" not in main
    assert not city_in_location_context("London", "Registered office: 5-11 Theobalds Road London WC1X 8SH")
    assert fix_city({}, page, _llm("London")) == (None, None)


def test_labelled_venue_line_still_gives_its_city():
    page = "Regional meeting\nVenue: Leeds Town Hall, Leeds LS1 3AD\n" + BODY + FOOTER
    assert fix_city({}, page, _none) == ("Leeds", "heuristic_city_after_prefix")
    page = "Regional meeting\nVenue: Leeds Town Hall\n" + BODY + FOOTER
    assert fix_city({}, page, _llm("Leeds")) == ("Leeds", "llm_strict")
    assert fix_city({}, page, _llm("London")) == (None, None)        # the footer city is refused
    assert fix_city({"venue_name": "Leeds Town Hall"}, page, _none) == ("Leeds", "heuristic_city_in_venue")


def test_prose_mentioning_online_is_not_a_location_field():
    page = "Regional meeting\nVenue: Leeds Town Hall, Leeds LS1 3AD\nSlides will be available online afterwards.\n" + BODY
    assert not location_says_online(page)
    assert fix_city({}, page, _none) == ("Leeds", "heuristic_city_after_prefix")


def test_label_line_followed_by_real_place_is_not_online():
    page = "Course\nLocation\nRoyal College of Physicians, London NW1 4LE\n" + BODY
    assert not location_says_online(page)
