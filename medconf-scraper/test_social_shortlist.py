from datetime import date

from social_shortlist import CHUNK, build, notices

TODAY = date(2027, 1, 7)


def row(**kw):
    base = {"id": 1, "source_id": 3, "start_date": "2027-03-01", "event_type": "conference", "abstract_open": True,
            "abstract_deadline": "2027-01-20", "schedule_type": None, "place_scope": "uk"}
    return {**base, **kw}


def ids(rows, key):
    return [r["id"] for r in build(rows, TODAY)[key]]


def test_deadline_window_is_five_to_forty_five_days():
    rows = [row(id=i, abstract_deadline=d) for i, d in enumerate(["2027-01-11", "2027-01-12", "2027-02-21", "2027-02-22", None])]
    assert ids(rows, "deadlines") == [1, 2]


def test_closed_calls_are_left_out():
    assert ids([row(abstract_open=False)], "deadlines") == []


def test_excluded_rows():
    bad = [row(source_id=105), row(source_id=1000), row(may_be_cancelled=True), row(is_non_clinical=True),
           row(is_on_demand=True), row(is_sold_out=True), row(start_date=None)]
    result = build(bad, TODAY)
    assert result["deadlines"] == [] and result["events"] == []


def test_centre_run_courses_and_degrees_are_not_events():
    assert ids([row(schedule_type="local_centres"), row(event_type="degree")], "events") == []


def test_notices_keep_every_line_whole():
    lines = [f"{i}\t" + "é" * 200 for i in range(60)]
    blocks = notices(lines)
    assert "\n".join(blocks).split("\n") == lines
    assert all(len(b.encode()) <= CHUNK for b in blocks)


def test_every_specialty_gets_events_before_any_gets_a_second():
    rows = [row(id=i, specialty="A") for i in range(1, 10)] + [row(id=50, specialty="B", place_scope="international")]
    assert ids(rows, "events") == [1, 50, 2, 3, 4, 5, 6]
