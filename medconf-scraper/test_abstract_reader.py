"""The one abstract-deadline reader: wordings seen on organiser pages, and the hand-checked answer key."""
import json
import os
from datetime import date

import pytest

from tools.abstract_key_test import DIR, _reader, score

R = _reader()
from tools.abstract_key_test import _module
S = _module("abstract_step")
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
    (["Deadline to confirm oral presentation in the dedicated Abstracts Session: 25 January 2027"], "none", None),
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


def test_page_finder_reaches_the_same_answers():
    """From the event page alone, following links by itself, the finder ends where the hand-read pages end."""
    if not os.path.exists(os.path.join(DIR, "key.json")):
        pytest.skip("no saved pages")
    wrong = {i: r for i, (r, _g) in score(finder=True).items() if not r.startswith("ok")}
    assert set(wrong) <= KNOWN_GAPS, wrong


def _decide(stored_day, *lines, whole=True, is_open=True, note=None):
    from tools.abstract_key_test import _module
    step = _module("abstract_step")
    stored = {"abstract_open": is_open, "abstract_deadline": stored_day, "abstract_deadline_note": note}
    what, new = step.decide(stored, read(*lines), whole, TODAY)
    return what, new["abstract_deadline"], new["abstract_open"]


def test_what_happens_to_a_stored_date():
    line = "Abstract submission deadline: 20 January 2027"
    assert _decide(None, line) == ("added", "2027-01-20", True)
    assert _decide("2027-01-20", line) == ("same", "2027-01-20", True)
    assert _decide("2027-03-01", line) == ("changed", "2027-01-20", True)
    assert _decide("2027-03-01", "Early bird until 1 March 2027") == ("removed", None, False)
    assert _decide("2027-03-01", "Welcome") == ("kept_unproven", "2027-03-01", True)         # nothing found is not proof it is wrong
    assert _decide("2027-03-01", "", whole=False) == ("kept_unread", "2027-03-01", True)      # an unread page removes nothing
    assert _decide("2026-11-23", "Welcome") == ("kept_past", "2026-11-23", False)
    assert _decide("2027-02-03", line, "Abstract submission deadline: 3 February 2027") == ("kept_conflict", "2027-02-03", True)


# from the blind test of 22 Dec 2026
def test_blind_test_findings():
    assert read("Submit an abstract to Cardiology Congress, 2027-06-10 – 2027-06-12. Abstract submission deadline: 2026-12-31.").deadline == date(2026, 12, 31)
    r = read("Abstract Submission", "Abstract submission deadline: January 11, 2027", "Late-breaking Abstract", "Submission Opens: February 15, 2027",
             "Submission Deadline: February 22, 2027")
    assert (r.deadline, r.late_breaking) == (date(2027, 1, 11), date(2027, 2, 22))
    assert read("Poster title submissions will open in January 2027.").status == "not_open_yet"
    own = R.Page("https://x.org/cardiology-congress-2027", text="Welcome", title="Cardiology Congress 2027")
    old = R.Page("https://x.org/cardiology-congress/2025/dates", text="Abstract submission deadline: 13 May", title="Cardiology Congress 2025")
    assert R.read_abstracts(EVENT, [own, old], TODAY).status == "none"


def test_own_section_of_a_shared_page():
    html = ("<h3>HCC-UK</h3><div id='eventContent1'><p>" + "word " * 30 + "</p><div>inner</div></div>"
            "<div id='eventContent2'><p>Abstract deadline 21 December 2026 " + "x " * 30 + "</p></div>")
    part = S.own_section(html, "https://a.org/list#eventContent1")
    assert "inner" in part and "21 December" not in part
    assert S.own_section(html, "https://a.org/list#nothing") == html


def test_release_date_and_closed_call_are_not_deadlines():
    ev = {"conference_name": "Alpha Beta Congress 2027", "start_date": "2027-04-09"}
    p = R.Page("https://ab.org/", "<title>Alpha Beta Congress 2027</title><h1>Abstracts</h1><p>The full text of this abstract will be "
               "available on Jan 19, 2027.</p>")
    assert R.read_abstracts(ev, [p], TODAY).deadline is None
    p = R.Page("https://ab.org/", "<title>Alpha Beta Congress 2027</title><h1>Abstracts</h1><p>Abstract submissions for Alpha Beta Congress 2027 "
               "are now closed.</p><h2>Abstract travel grants</h2><p>Deadline</p><p>10 February 2027</p>")
    r = R.read_abstracts(ev, [p], TODAY)
    assert r.deadline is None


def test_plain_deadline_label_never_removes_a_stored_date():
    ev = {"conference_name": "Prize Day 2027", "start_date": "2027-05-28"}
    p = R.Page("https://x.org/e/prize", "<title>Prize Day 2027</title><h1>Prize Day 2027</h1><h3>Medal</h3><p>Deadline: Friday 2nd April 2027</p>")
    what, new = S.decide({"abstract_open": True, "abstract_deadline": "2027-04-02", "abstract_deadline_note": None, "start_date": "2027-05-28"},
                         R.read_abstracts(ev, [p], TODAY), True, TODAY)
    assert what == "kept_unproven" and new["abstract_deadline"] == "2027-04-02"


def _listed(*lines, name="Alpha Beta Congress 2027", start="2027-05-31", url="https://ab.org/"):
    body = "".join(f"<p>{x}</p>" for x in lines)
    return R.read_abstracts({"conference_name": name, "start_date": start},
                            [R.Page(url, f"<title>{name}</title><h1>{name}</h1>{body}")], TODAY)


def test_list_with_a_vague_date_keeps_labels_with_their_dates():
    r = _listed("Key Dates", "Abstract Submission Opens", "13 October 2026", "Abstract Submission Deadline", "Tuesday, 19 January 2027 midnight CET (23:59)",
                "Abstract Notifications*", "End of February 2027", "Late-Breaking Abstract Submission Opens", "16 March 2027",
                "Late-Breaking Abstract Submission deadline", "30 March 2027 (23:59, CEST)", "Late-Breaking Abstract Notifications*", "Mid to end of April 2027",
                "* dates may shift")
    assert (r.deadline, r.late_breaking) == (date(2027, 1, 19), date(2027, 3, 30))


def test_dates_above_labels_out_of_order():
    r = _listed("AAIC will consider late-breaking abstracts in March for research that is not finished by the January deadline; see the abstracts page for the "
                "rules that apply to the submission of these abstracts.",
                "Nov. 17, 2026", "Abstract submissions open", "Jan. 18, 2027", "Abstract submissions close (extended deadline for ISTAART members)",
                "March 2027", "Registration opens", "Jan. 5, 2027", "Award nominations open", "Feb. 5, 2027", "Award nominations close (general deadline)",
                "July 18-21, 2027", "Annual AAIC conference", "Jan. 11, 2027", "Abstract submissions close (general deadline)",
                "Feb. 9, 2027", "Award nominations close (extended ISTAART deadline)", "July 22, 2027", "AAIC For All: Clinicians", start="2027-07-18")
    assert r.deadline == date(2027, 1, 11)


def test_extension_news_uses_the_new_deadline_not_the_day_of_the_news():
    r = _listed("Abstract Submission Deadline Extended", "Oct 28, 2026", "We have extended the abstract submission. The deadline is now November 6, 2026 at 23.59 CET.",
                "Late breaking submission opens: February 16, 2027", "Late breaking abstracts February 16, 2027", "Late breaking submission closes: March 1, 2027", url="https://ab.org/abstracts/")
    assert (r.deadline, r.late_breaking) == (date(2026, 11, 6), date(2027, 3, 1))


def test_date_with_several_labels_under_it():
    r = _listed("Key dates", "General FAQs", "November 2026", "Registration opens", "Abstract submissions open", "Exhibition bookings open (IAS 2027 only)",
                "20 January 2027", "Abstract submissions close", "Scholarship submissions close", "26 January 2027", "Early fee deadline for satellites",
                "9 February 2027", "Satellite bookings close")
    assert r.deadline == date(2027, 1, 20)


def test_footnote_under_a_list_is_not_a_label():
    r = _listed("Key Dates", "A bstract Submission Opens", "13 October 2026", "Abstract Submission Deadline", "Tuesday, 19 January 2027 midnight CET (23:59)",
                "Abstract Notifications*", "End February 2027", "*The abstract notification dates may change slightly")
    assert r.deadline == date(2027, 1, 19)


def test_early_registration_deadline_named_two_lines_below():
    r = _listed("01 - 12 February 2027", "Deadline", "ESCMID Global 2027 - Late-breaking abstract submissions", "Get to know more", "10", "Feb 27",
                "10 February 2027", "Deadline", "10 February 2027", "Deadline", "ESCMID Global 2027 - Early registration deadline", url="https://ab.org/abstracts/")
    assert r.deadline is None


@pytest.mark.parametrize("lines,want", [
    (("Abstract Center Closes", "Thursday, October 1, 2026", "Abstract submission - DEADLINE EXTENDED", "Sunday, October 4, 2026 – CLOSED"), date(2026, 10, 4)),
    (("Abstract submission closes", "10 December 2026", "April 2027", "Abstract presenter registration closes", "25 March 2027"), date(2026, 12, 10)),
    (("Abstract submission closes (last day for any change)", "30 January 2027"), date(2027, 1, 30)),
    (("The regular abstract submission deadline was Monday, December 7, 2026 .", "The clinical trial abstract submission deadline is Wednesday, January 27, 2027 ."),
     date(2026, 12, 7)),
])
def test_dates_of_the_main_call(lines, want):
    assert _listed(*lines, url="https://ab.org/abstracts/").deadline == want


def test_list_that_ends_with_from_a_date():
    r = _listed("15 October 2026", "is not a key date but a sentence about something else", "Registration and abstract submission open", "1 March 2027",
                "Abstract submission deadline", "10 May 2027", "Notification of abstract acceptance", "15 June 2027", "Early-bird registration deadline",
                "30 June 2027", "Standard / late registration", "From 1 July 2027", start="2027-09-22")
    assert r.deadline == date(2027, 5, 10)


def test_heading_over_a_list_of_dates_and_heading_labels():
    html = ("<title>Alpha Beta Congress 2027</title><h2>IMPORTANT DATES</h2><p>FEB 24, 2027 (Wed)</p><h4>Abstract Submission Deadline</h4>"
            "<p>MAR 29, 2027 (Mon)</p><h4>Abstract Notifications</h4><p>APR 5, 2027 (Mon)</p><h4>Late-Breaking Abstract Submission Opens</h4>"
            "<p>APR 12, 2027 (Mon)</p><h4>Late-Breaking Abstract Submission Closes</h4>")
    r = R.read_abstracts({"conference_name": "Alpha Beta Congress 2027", "start_date": "2027-06-03"}, [R.Page("https://ab.org/", html)], TODAY)
    assert (r.deadline, r.late_breaking) == (date(2027, 2, 24), date(2027, 4, 12))


def test_closed_main_call_with_a_late_breaking_window_is_held():
    r = _listed("Abstract submissions are now open for the conference.", "Submissions have now closed. Authors will be notified after 9 December.",
                "Late breaking abstracts", "Submissions will open on Thursday 7 January.", "Abstract deadline",
                "The deadline for submissions is Thursday 28 January at 12:00.",
                "Notifications for successful late-breaking abstracts will be sent on the week of Monday 15 February.",
                start="2027-04-13", url="https://ab.org/abstract-submissions-27/")
    assert r.deadline is None and "closed" in r.held and r.late_breaking != date(2027, 2, 15)


def test_course_application_page_is_not_an_abstract_call():
    r = _listed("Online application procedure", "OPEN", "1 December 2026", "CLOSE", "1 February 2027", name="Application submission",
                url="https://ab.org/mccr2027/application-submission/")
    assert r.deadline is None


def test_volunteering_as_a_moderator_is_not_the_abstract_call():
    html = "<title>Abstracts</title><h1>Abstracts</h1><h3>Volunteer for ARVO 2027 - Session Moderator</h3><p>Share your expertise.</p><a>Submit by Jan. 8, 2027</a>"
    r = R.read_abstracts({"conference_name": "ARVO Annual Meeting 2027", "start_date": "2027-05-02"}, [R.Page("https://arvo.org/abstracts", html)], TODAY)
    assert r.deadline is None


def _kinds(html, day):
    ev = {"conference_name": "Interdisciplinary ENT and Support", "start_date": "2027-03-05", "end_date": "2027-03-05"}
    page = R.Page("https://www.rsm.ac.uk/events/otology/2026-27/otv04/", f"<html><body><main><h1>{ev['conference_name']}</h1>{html}</main></body></html>")
    return {m.kind for m in R.read_abstracts(ev, [page], date(2026, 12, 28)).mentions if m.day.isoformat() == day}


def test_a_prize_that_asks_for_no_abstract_is_not_the_abstract_deadline():
    prize = ("<p>Norman Gamble research prize</p><p>For the best original otology work published in the last four years.</p>"
             "<p>Entries must include copies of the published papers.</p><p><b>Prize:</b> £100</p><p><b>Deadline:</b> Friday 22 January 2027</p>")
    assert _kinds(prize, "2027-01-22") == {R.SIDE}
    # a prize that IS an abstract competition keeps its date (RSM 1589)
    papers = ("<p>Innovation prize 2027</p><p>We invite 300-word abstract submissions from students.</p>"
              "<p><b>Deadline:</b> Friday 22 January 2027</p>")
    assert R.DEADLINE in _kinds(papers, "2027-01-22")


def test_an_application_deadline_is_a_place_on_a_course():
    assert _kinds("<p>Masterclass fee</p><p>Application deadline : 15 February 2027</p>", "2027-02-15") == {R.SIDE}
    assert R.DEADLINE in _kinds("<p>Abstract application deadline: 15 February 2027</p>", "2027-02-15")


def test_an_hour_after_the_date_is_not_a_second_day():
    """"October 5, 11:59 pm" was read as 5 and 11 October (APSA, 2026-12-29)."""
    from extractors.abstract_reader import _scan
    assert [h[:3] for h in _scan("open through October 5, 11:59 pm Eastern Time")] == [(None, 10, 5)]
    assert [h[:3] for h in _scan("closes February 1, 5 pm")] == [(None, 2, 1)]
    assert {h[2] for h in _scan("1, 2 March 2027")} >= {2}


def test_a_journal_manuscript_window_is_not_the_abstract_deadline():
    from extractors.abstract_reader import Page, read_abstracts
    ev = {"conference_name": "APSA Annual Meeting 2027", "start_date": "2027-05-12", "end_date": "2027-05-15", "source_url": "https://a.org/annual-meeting/"}
    html = "<h1>APSA Annual Meeting 2027</h1><p>Authors of all eligible abstracts are notified by February 15. Manuscript submissions will be accepted February 15 \u2013 March 15, 2027.</p>"
    got = read_abstracts(ev, [Page("https://a.org/annual-meeting/", html)], date(2026, 12, 29))
    assert got.deadline is None
    html = "<h1>APSA Annual Meeting 2027</h1><p>Abstract submission is open through October 5, 11:59 pm Eastern Time USA.</p>"
    got = read_abstracts(ev, [Page("https://a.org/annual-meeting/", html)], date(2026, 12, 29))
    assert (got.status, got.deadline) == ("closed", date(2026, 10, 5))


def test_an_acronym_in_the_event_name_need_not_be_repeated_by_its_own_site():
    ev = {"conference_name": "17th Congress of the European Skull Base Society (ESBS 2027)", "start_date": "2027-05-05"}
    start = date(2027, 5, 5)
    assert R._names_event("17th Congress of the European Skull Base Society, 5 - 8 May 2027 - Home", ev, start)
    assert not R._names_event("16th Congress of the European Skull Base Society 2025", ev, start)
    course = {"conference_name": "Dermoscopy Course (Leeds)", "start_date": "2027-05-05"}       # a town in brackets still counts
    assert R._names_event("Dermoscopy Course Leeds", course, start)


def test_a_reader_may_name_the_menu_word_its_dates_are_kept_under():
    import re
    home = '<html><head><title>Skull Base Congress 2027</title></head><body><h1>Skull Base Congress 2027</h1><a href="/new-page-3">Registration</a></body></html>'
    page = '<html><head><title>Skull Base Congress 2027</title></head><body><h1>Registration</h1><p>Abstract submission deadline: 1 February 2027</p></body></html>'
    ev = {"conference_name": "Skull Base Congress 2027", "start_date": "2027-05-05", "end_date": "2027-05-08"}
    fetch = lambda u: (u, page) if u.endswith("/new-page-3") else None
    res, _ = S.find_and_read(ev, home, "https://www.sbc2027.eu/", fetch, TODAY, mapped=re.compile("Registration"))
    assert str(res.deadline) == "2027-02-01"


def test_opening_words_are_the_organisers_own_and_expire():
    w = lambda line, start=date(2027, 9, 14), today=TODAY: R.opens_words(line, start, today)
    assert w("calls for abstracts will open towards the end of the year") == "later"  # which year stops being true on 1 January
    assert w("Abstract submissions will open in the New Year.") == "in the New Year"
    assert w("Abstract submissions will open in early 2027.") == "in early 2027"
    assert w("Call for oral abstract submissions will open in June 2027.") == "in June 2027"
    assert w("The ESMO Congress 2027 abstract submission will open soon.") == "soon" == w("Abstract submissions will open in due course.")
    assert w("Abstract submissions will open once the programme is final.") == "later"
    assert w("Abstract submissions will open in January.", today=date(2027, 3, 2)) == ""
    assert w("Abstract submissions will open in January 2027.", today=date(2027, 1, 20)) == "in January 2027"


def test_opening_day_is_kept_beside_the_deadline_also_once_it_has_passed():
    r = _listed("Abstract Submission Opens", "13 October 2026", "Abstract Submission Deadline", "19 January 2027")
    assert (r.opens, r.deadline) == (date(2026, 10, 13), date(2027, 1, 19))
    assert S.decide_opens({}, r, True, TODAY) == ("added", {"abstract_opens": "2026-10-13", "abstract_opens_text": None})


def test_opening_of_another_edition_or_of_late_breaking_is_not_ours():
    r = _listed("Abstract submissions for UEG Week 2027 will open on February 22, 10:00 CET", name="UEG Week 2028", start="2028-10-07", url="https://ueg.eu/week")
    assert r.opens is None
    assert _listed("Late breaking abstracts will open on 6 January 2027.").opens is None
    r = _listed("Have your abstract open on your own computer to enable you to cut and paste it.")
    assert (r.status, r.opens_text) == ("none", "")


def test_stored_opening_changes_only_on_news():
    day = {"abstract_opens": "2027-03-01", "abstract_opens_text": None}
    none, soon = R.AbstractRead(), R.AbstractRead(status="not_open_yet", opens_text="soon")
    assert S.decide_opens(day, none, True, TODAY) == ("same", day) == S.decide_opens(day, soon, True, TODAY)
    words = {"abstract_opens": None, "abstract_opens_text": "soon"}
    assert S.decide_opens(words, none, False, TODAY)[0] == "same" and S.decide_opens(words, none, True, TODAY)[0] == "cleared"
    assert S.decide_opens(words, R.AbstractRead(opens=date(2027, 3, 1)), True, TODAY) == ("changed", day)
