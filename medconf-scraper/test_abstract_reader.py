"""The one abstract-deadline reader: wordings seen on organiser pages, and the hand-checked answer key."""
import json
import os
from datetime import date

import pytest

from tools.abstract_key_test import DIR, _reader, score

R = _reader()
TODAY = date(2026, 12, 22)
EVENT = {"conference_name": "Cardiology Congress 2027", "start_date": "2027-06-10", "end_date": "2027-06-12"}


def read(*lines, event=EVENT, html=""):
    return R.read_abstracts(event, [R.Page("https://x.org/cardiology-congress-2027", html=html, text="\n".join(lines),
                                           title=event["conference_name"])], TODAY)


@pytest.mark.parametrize("lines, status, deadline", [
    (["Abstract submission deadline: 15 January, 2027"], "open", "2027-01-15"),
    (["Abstract deadline: 12 Feb, 2027"], "open", "2027-02-12"),
    (["Abstract submission deadline", "January, 6th 2027"], "open", "2027-01-06"),
    (["Abstract submission: 1 October 2026 - 20 January 2027"], "open", "2027-01-20"),
    (["Abstract deadline: 01.02.2027"], "open", "2027-02-01"),
    (["Abstract deadline 5 January 2027, extended to 19 January 2027"], "open", "2027-01-19"),
    (["Abstract submission deadline: 1 December 2026"], "closed", "2026-12-01"),
    (["Early bird deadline: 1 March 2027", "Abstract submission deadline: 20 January 2027"], "open", "2027-01-20"),
    (["Late-breaking abstract deadline: 1 April 2027"], "none", None),
    (["Abstract notifications: 20 February 2027"], "none", None),
    (["Symposium proposals deadline: 20 January 2027"], "none", None),
    (["Registration deadline: 20 January 2027"], "none", None),
    (["Submitted abstracts can be edited until 10 January 2027"], "none", None),
    (["Abstract submission will open in due course."], "not_open_yet", None),
    (["Abstract submission opens 10 January 2027"], "not_open_yet", None),
    (["Abstract submission is now closed."], "closed", None),
    (["Abstract submission for OTHER 2027 is now open"], "none", None),
    (["Abstract submission deadline: 20 January 2027", "Abstract submission deadline: 3 February 2027"], "none", None),
    (["Abstract submission deadline: Monday 20 January 2027"], "none", None),       # it is a Wednesday
    (["Abstract submission deadline: 20 July 2027"], "none", None),                 # after the event
])
def test_wordings(lines, status, deadline):
    r = read(*lines)
    assert (r.status, r.deadline and r.deadline.isoformat()) == (status, deadline)


def test_late_breaking_is_a_note_only():
    f = read("Abstract submission deadline: 20 January 2027", "Late-breaking abstracts: 1 - 15 March 2027").as_fields()
    assert f == {"abstract_open": True, "abstract_deadline": "2027-01-20",
                 "abstract_deadline_note": "Late-breaking abstracts close 15 March 2027"}


@pytest.mark.parametrize("html", [
    "<h1>Cardiology Congress 2027</h1><h3>Abstract submission opens</h3><p>12 October 2026</p>"
    "<h3>Abstract submission deadline</h3><p>2 February 2027</p><h3>Notifications</h3><p>20 March 2027</p><p>Close</p>",
    "<h1>Cardiology Congress 2027</h1><p>Key dates</p><p>12 October 2026</p><h3>Abstract submission opens</h3>"
    "<p>2 February 2027</p><h3>Abstract submission deadline</h3><p>20 March 2027</p><h3>Notifications</h3>"])
def test_date_above_or_below_its_label(html):
    assert read(html=html).deadline == date(2027, 2, 2)


def test_list_page_gives_only_this_events_lines():
    lines = ["Neurology Forum", "Date: 1 June 2027", "Abstract deadline: 5 January 2027",
             "Cardiology Congress", "Date: 10-12 June 2027", "Abstract deadline: 25 January 2027",
             "Renal Forum", "Date: 20 June 2027", "Abstract deadline: 9 February 2027"]
    page = R.Page("https://x.org/events", text="\n".join(lines), title="Events")
    assert R.read_abstracts(EVENT, [page], TODAY).deadline == date(2027, 1, 25)


def test_another_events_page_is_ignored():
    own = R.Page("https://x.org/events/cardiology-congress-2027", text="Join us.", title="Cardiology Congress 2027")
    other = R.Page("https://x.org/annual/abstracts", text="Abstract submission deadline: 4 February 2027", title="Annual Meeting")
    assert R.read_abstracts(EVENT, [own, other], TODAY).status == "none"


# 3550: the main deadline was only on the page before the organiser edited it
KNOWN_GAPS = {3550}


@pytest.mark.skipif(not os.path.exists(os.path.join(DIR, "key.json")), reason="no saved pages")
def test_answer_key():
    wrong = {i: r for i, (r, _g) in score().items() if not r.startswith("ok")}
    assert set(wrong) <= KNOWN_GAPS, wrong
