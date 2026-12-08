from extractors.advance_he import AdvanceHeExtractor as A

_PRICE = ('<h2>Event prices</h2><div class="table-wrapper"><table><tr><td>Aurora: Member Ticket</td>'
          '<td>Member Ticket</td><td>&pound;1130</td></tr><tr><td>Aurora: Non-Member Ticket</td>'
          '<td>Non-Member ticket</td><td>&pound;1505</td></tr></table></div>')


def test_pricing_entity_pound():
    t = A._pricing(_PRICE)
    assert [(x["tier_label"], x["price_gbp"], x["currency"]) for x in t] == [
        ("Registration · Member", 1130.0, "GBP"), ("Registration · Non-Member", 1505.0, "GBP")]


def test_no_table_no_tiers():
    assert A._pricing("<h2>Event times</h2><p>Tue 2 Feb 2027</p>") == []


_SPARSE = ('<div class="event-details__outer-wrapper"><h2>Event type</h2><p>Member Bundle Event</p>'
           '<h2>Event times</h2><p class="event-details__schedule-datetime">Tue 2 Feb 2027, 10:00 - 12:00</p></div>')


def test_sparse_page_has_no_template_description():
    """No summary and no prose on the page: the description stays empty (no 'an Advance HE ... running ...' filler).
    The detail is built from the API item the listing carried (shell['_api']); no page is read."""
    adv_type, spans, epochs = A._parse_block(_SPARSE)
    shell = {"title": "NTFS 2027 Reviewer Training - Option 1", "booking_url": "https://advance-he.ac.uk/events/ntfs/",
             "start_date": "2027-02-02", "end_date": "2027-02-02",
             "_api": {"content_html": _SPARSE, "page_html": "", "event_type": adv_type, "spans": spans,
                      "programme": False, "page_record": False}}
    out = A({"id": 53}).extract_detail(None, shell, lambda _p: None)
    assert out.get("start_date") == "2027-02-02"
    assert not out.get("description")
    assert not hasattr(A, "_fact_description")


def test_prose_fees_programme_page():
    t = A._pricing_prose("Dates, application and booking Member Ticket: £6190 Non-Member Ticket: £8,235 Application Deadline")
    assert [(x["tier_label"], x["price_gbp"]) for x in t] == [
        ("Registration · Member", 6190.0), ("Registration · Non-Member", 8235.0)]


def test_prose_fees_ignores_unlabelled_pound():
    assert A._pricing_prose("A bursary of £500 is available to staff.") == []
