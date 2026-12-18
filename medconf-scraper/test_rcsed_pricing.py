"""RCS Edinburgh (source 28) fee labels and the FAQ price line, 18 Dec 2026 batch-1 check."""
import os

os.environ.setdefault("SUPABASE_URL", "http://127.0.0.1:9")
os.environ.setdefault("SUPABASE_KEY", "x")
os.environ.setdefault("KIMI_API_KEY", "x")

import pytest  # noqa: E402

from extractors.rcsed import RCSEdExtractor  # noqa: E402


@pytest.mark.parametrize("raw,want", [
    (" Course fee if registered for the MRCS Part B examination prior to booking this course - please email to book "
     "this fee: someone@example.invalid", "Course fee if registered for the MRCS Part B examination prior to booking this course"),
    ("RCSEd Affiliate Fee if registered for MRCS Part B Examination prior to booking this course&nbsp;-&nbsp;please email "
     "to book this fee: x@example.invalid", "RCSEd Affiliate Fee if registered for MRCS Part B Examination prior to booking this course"),
    ("Course fee", "Course fee"),
    ("Full Fee:", "Full Fee"),
    ("Fee - early registration", "Fee - early registration"),
])
def test_booking_instructions_are_not_part_of_the_label(raw, want):
    assert RCSEdExtractor._fee_label(raw) == want


def test_faq_no_charge_is_a_free_course():
    got = RCSEdExtractor._faq_tiers("How much will this course cost? £0.00 There is no charge to attend")
    assert [(t["tier_label"], t["price_gbp"]) for t in got] == [("Course fee · No charge to attend", 0.0)]


def test_faq_from_price_is_kept():
    got = RCSEdExtractor._faq_tiers("How much does this course cost? From £450 - View more information below")
    assert [(t["tier_label"], t["price_gbp"]) for t in got] == [("Course fee · From", 450.0)]


@pytest.mark.parametrize("text", ["How much will this course cost? To be confirmed",
                                  "How much will this course cost? £0.50 booking charge, free parking"])
def test_faq_without_a_free_price_gives_nothing(text):
    assert RCSEdExtractor._faq_tiers(text) == []
