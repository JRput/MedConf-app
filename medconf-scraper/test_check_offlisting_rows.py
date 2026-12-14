"""EV-F2: pure verdict logic of tools/check_offlisting_rows.py (no network)."""
from tools import check_offlisting_rows as t

U = "https://example.org/events/x"


def v(status=200, final=None, body="x", blocked=None, unreach=None, shared=False, cancel=None, title_seen=True, own=True):
    return t.classify(status, U, final or U, body, blocked, unreach, shared, cancel, title_seen=title_seen, own=own)[0]


def test_gone():
    assert v(404) == t.GONE and v(410) == t.GONE
    assert v(200, final="https://example.org/") == t.GONE


def test_cancelled_only_from_heading_verdict():
    assert v(cancel=("cancelled", "Event cancelled")) == t.CANCELLED
    assert v(cancel=("cancel_notice", "Banner says cancelled")) == t.LIVE   # a notice never archives


def test_live_blocked_error_shared():
    assert v() == t.LIVE
    assert v(403, blocked="status 403") == t.BLOCKED
    assert v(500, unreach="HTTP 500") == t.ERROR
    assert v(None) == t.ERROR
    assert v(shared=True) == t.LIVE_SHARED


def test_own_page_is_the_source_url_and_drops_fragment():
    # EV-FX1 MEDIUM-2: the event's own page is its source_url (a booking / organiser URL is never judged first)
    assert t.own_page({"booking_url": "https://a.org/p#x", "source_url": "https://s.org/ev/1"}) == "https://s.org/ev/1"
    assert t.page_to_read({"booking_url": "https://a.org/p", "source_url": "https://s.org/ev/1"}) == ("https://s.org/ev/1", True)
    assert t.page_to_read({"source_url": "https://s.org/cal#evt-1"}) == ("https://s.org/cal", False)
    assert t.page_to_read({"source_url": "synthetic:abc", "booking_url": "https://a.org/p"}) == ("https://a.org/p", False)
    assert t.own_page({}) is None
