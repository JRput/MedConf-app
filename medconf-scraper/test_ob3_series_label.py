"""OB3: a whole-series discount available on request is labelled as such; other relabels unchanged."""
import fee_rules

stl = fee_rules.sentence_ticket_label
WADE = ("Costs £95.00 Course Fee For those booking the full WADE Series, a discounted rate of £85.00 for "
        "Surgical Anatomy of the Pelvis is available on request. Please email wade@rcsed.ac.uk")


def test_wade_series_rate_on_request():
    assert stl(WADE, 85.0, "GBP") == "Full WADE series rate, on request"


def test_wade_course_fee_unchanged():
    assert stl(WADE, 95.0, "GBP") == "Course fee"


def test_generalised_series():
    t = "For those booking the whole ATLS Series, a discounted rate of £120 is available on request."
    assert stl(t, 120.0, "GBP") == "Full ATLS series rate, on request"


def test_series_without_on_request_keeps_old_label():
    t = "For those booking the full WADE Series, a discounted rate of £85.00 is available."
    assert stl(t, 85.0, "GBP") == "Full WADE Series booking · Discounted rate"


def test_plain_relabels_unchanged():
    assert stl("There is a registration fee of £100.", 100.0, "GBP") == "Registration fee"
    assert stl("A £25 registration fee will apply.", 25.0, "GBP") == "Registration fee"
