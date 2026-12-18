"""RCoA (source 40): flexible-access FRCA revision courses ('1 July to 28 February 2027', flag 2026-12-16).

The listing card and the detail page must give the same on-demand shape (start = access deadline), because the
shared merge takes the listing start first: a card start of 1 July 2026 made the row look finished, so its
archived row was never revived (scraper 'archived_no_future')."""
from extractors.rcoa import _on_demand_shape, _parse_date_range


def test_running_course_is_on_demand_until_its_end():
    s, e = _parse_date_range("1 July to 28 February 2027")
    assert (s, e) == ("2026-07-01", "2027-02-28")
    assert _on_demand_shape(s, e, "2026-12-16") == ("2027-02-28", None, True)


def test_future_and_single_day_events_are_unchanged():
    assert _on_demand_shape("2027-01-26", "2027-01-28", "2026-12-16") == ("2027-01-26", "2027-01-28", False)
    assert _on_demand_shape("2027-03-08", None, "2026-12-16") == ("2027-03-08", None, False)
    assert _on_demand_shape(None, None, "2026-12-16") == (None, None, False)


def test_merged_row_keeps_the_access_deadline_and_counts_as_future():
    from llm_agent import AgentLoop
    from scraper import _future_found
    s, e, od = _on_demand_shape(*_parse_date_range("1 July to 28 February 2027"), "2026-12-16")
    shell = {"title": "Primary FRCA Online Revision Course", "start_date": s, "end_date": e, "is_on_demand": od,
             "booking_url": "https://www.rcoa.ac.uk/events/primary-frca-online-revision-course-26-27"}
    detail = {"start_date": "2027-02-28", "end_date": None, "is_on_demand": True}
    out = AgentLoop.__new__(AgentLoop)._merge_shell_and_detail(shell, detail)
    assert out["start_date"] == "2027-02-28" and out["is_on_demand"] is True
    assert _future_found(out, [], [], "2026-12-16")


def test_short_course_in_progress_keeps_its_dates():
    # TEAM Worcester, 17-18 Dec 2026, read on its second day (18 Dec): an ordinary in-person course, not on-demand
    assert _on_demand_shape("2026-12-17", "2026-12-18", "2026-12-18") == ("2026-12-17", "2026-12-18", False)
    # a one-week course on its middle day keeps its dates too
    assert _on_demand_shape("2026-12-14", "2026-12-20", "2026-12-16") == ("2026-12-14", "2026-12-20", False)
