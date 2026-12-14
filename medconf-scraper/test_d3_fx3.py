"""D3-FX3: fix wave 2 (the last) for the blind re-verify D3-R2 of wave D3 (950a380..de51490).

Owner (2026-12-13): "a notice banner never archives. The event stays live, is flagged, and is listed in the nightly report
... Archiving stays automatic only for a 404/410 page, a cancelled page title or heading, or the date passing. Keep the
reviewer's sentences as tests: none of them may archive; the genuine ones must be flagged." A false "may be cancelled" on a
live event is wrong information; a missed genuine own-page notice is too.

Part 1 pins EVERY reviewer probe case (scratchpad t1.py ... t10.py, t8.py as the fuzz) with the verdict this wave gives;
the cases where that verdict differs from the reviewer's written expectation are listed in REVIEWER_DIVERGENCES with the
Level 2 reason. Part 2 holds the regression tests of the findings (each fails on de51490). The reviewer's years (2026 /
2027 / 2028) are kept relative to today (NY = next year) so no case turns "past edition" with time. No network, no
database (FakeSB only); the SQL change is asserted by its text here and by the rolled-back dry run
supabase/migrations/dry_run_20261213h_cpd.sql."""
import datetime as dt
import itertools
import re
from pathlib import Path

import pytest

import database
from llm_agent import CANCEL_KEPT_LIVE_SESSIONS, CANCEL_NOTICE, cancel_reading
from test_d3_cancel_notice import BARE, GENUINE, NEGATIVE, STATUS_LEAD
from test_d3_fx2 import NY, _arch, _fetch, _world
from test_rd4_brake import _env, conf, held, install  # noqa: F401  (the brake tests' autouse env fixture)
from tools import held_changes as HC
from tools import unarchive_listing_drops as U

ROOT = Path(__file__).resolve().parent.parent
_YEARS = {"2026": str(NY - 1), "2027": str(NY), "2028": str(NY + 1)}


def yr(text: str) -> str:
    """The reviewer's 2026 / 2027 / 2028 as last / next / the year after next (today's 2027 stays 'next year')."""
    return re.sub(r"\b(2026|2027|2028)\b", lambda m: _YEARS[m.group(1)], text)


def verdict(html, hub=False):
    v, _s = cancel_reading(html, hub=hub)
    return v


# ============================================================================ Part 1: the reviewer's probes, pinned
def p1(body, title="Event", h1=None):
    """t1 / t2 / t3 shape: h1 first, then the body."""
    return f"<html><head><title>{title}</title></head><body><h1>{h1 or title}</h1>{body}</body></html>"


T1 = [  # (label, html, verdict)
    ("site-wide header banner other event", p1('<header><div class="alert-banner">Our Spring Conference has been cancelled</div></header><p>Course details here.</p>', "Advanced Life Support Course"), None),
    ("site-wide top banner div no header", p1('<div class="site-alert">The Annual Conference 2027 has been postponed to 2028.</div><p>Course details.</p>', "Diabetes Update Course"), None),
    ("news block other event", p1('<div class="news"><p>The Annual Conference has been postponed to a later date.</p></div><p>Book now</p>', "Diabetes Update Course"), None),
    ("sidebar aside card other event", p1('<aside><div class="notice">This event has been cancelled</div></aside><p>Join us</p>', "Cardiology Day"), None),
    ("genuine body", p1('<p>Unfortunately, this course has been cancelled due to low numbers.</p>', "BLS Course"), CANCEL_NOTICE),
    ("genuine we regret", p1('<p>We regret to announce that the conference has been cancelled.</p>', "Annual Conf"), CANCEL_NOTICE),
    ("genuine we are sorry but", p1('<p>We are sorry but this event has been cancelled.</p>'), CANCEL_NOTICE),
    ("genuine we regret that", p1("<p>We regret that this year's meeting has had to be cancelled.</p>"), CANCEL_NOTICE),
    ("genuine sorry to announce", p1('<p>We are sorry to announce that this study day has been postponed.</p>'), CANCEL_NOTICE),
    ("if conditional", p1('<p>If this event is cancelled, you will receive a full refund.</p>'), None),
    ("policy", p1('<p>Cancellation policy: if the course is cancelled by the College, fees are refunded in full.</p>'), None),
    ("should", p1('<p>Should the conference be cancelled, we will refund delegates.</p>'), None),
    ("RCoA style", p1('<p>The College reserves the right to cancel the event. Where an event is cancelled, a full refund will be given.</p>'), None),
    ("habitual", p1('<p>Events are sometimes cancelled due to low numbers.</p>'), None),
    ("past edition", p1('<p>The 2020 conference was cancelled due to COVID-19.</p>'), None),
    ("past edition 2", p1('<p>After the conference was cancelled in 2020, we are delighted to be back.</p>'), None),
    ("past - covid", p1('<p>Following the pandemic, when the meeting had to be cancelled, the congress is now bigger than ever.</p>'), None),
    ("covid with this year", p1('<p>The meeting was cancelled during COVID but this year it is back in person.</p>'), None),
    ("dinner cancelled", p1('<p>Please note the conference dinner has been cancelled.</p>'), None),
    ("social programme", p1('<p>Unfortunately the social programme has been cancelled.</p>'), None),
    ("day 2 cancelled", p1('<p>Unfortunately, day two of the conference has been cancelled.</p>'), None),
    ("the workshop on conf page", p1('<p>The pre-congress workshop has been cancelled.</p>', "Annual Congress 2027"), None),
    ("the workshop plain on conf page", p1('<p>The workshop has been cancelled.</p>', "Annual Congress 2027"), None),
    ("this workshop on conf page", p1('<p>This workshop has been cancelled.</p>', "Annual Congress 2027"), None),
    ("our workshop on conf page", p1('<p>Our workshop has been cancelled.</p>', "Annual Congress 2027"), None),
    # DIVERGENCE (reviewer: None) - see REVIEWER_DIVERGENCES
    ("the masterclass on summit page", p1('<p>Unfortunately the masterclass has been cancelled.</p>', "Heart Summit 2027 - Masterclass Programme"), CANCEL_NOTICE),
    ("online stream", p1('<p>The virtual conference has been cancelled; the in-person meeting will go ahead.</p>'), None),
    ("moved online", p1('<p>The event has been cancelled and will now take place online.</p>'), None),
    ("one session", p1('<p>The afternoon session has been cancelled.</p>'), None),
    ("speaker", p1("<p>Unfortunately Dr Smith's lecture has been cancelled.</p>"), None),
    ("may be", p1('<p>This event may be cancelled if numbers are low.</p>'), None),
    ("could be", p1('<p>The course could be cancelled at short notice.</p>'), None),
    ("will be cancelled if", p1('<p>The course will be cancelled if fewer than 6 delegates register.</p>'), None),
    ("will be cancelled 2 weeks", p1('<p>The course will be cancelled two weeks before the start date if minimum numbers are not reached.</p>'), None),
    ("reserves right", p1('<p>The organisers reserve the right to cancel this event.</p>'), None),
    # reviewer "notice?": the AAOS meeting is not the page's own event ("Event") -> nothing
    ("US congress postponed", p1('<p>Due to the ongoing hurricane, the AAOS Annual Meeting has been postponed.</p>'), None),
    ("US: the meeting is canceled", p1('<p>The 2027 Annual Meeting is canceled.</p>'), CANCEL_NOTICE),
    ("title cancelled", p1('<p>x</p>', "CANCELLED - ALS Course"), "cancelled"),
    ("title cancellation policy", p1('<p>x</p>', "Cancellation policy | RCP"), None),
    ("title cancelled sessions", p1('<p>x</p>', "Cancelled sessions and refunds"), None),
    ("FAQ heading", p1('<h3>What happens if the event is cancelled?</h3><p>You get a refund.</p>'), None),
    ("FAQ heading2", p1('<h3>Has the event been cancelled?</h3><p>No, it goes ahead.</p>'), None),
    ("question", p1('<p>Is the conference cancelled? No.</p>'), None),
    ("rumour denial", p1('<p>Contrary to reports, the conference has not been cancelled and will go ahead.</p>'), None),
    ("Not cancelled", p1('<p>Please note: the conference has NOT been cancelled.</p>'), None),
    ("rail strike", p1('<p>Please note that this event has been cancelled for delegates travelling by train only.</p>'), None),
    # reviewer "notice?": "rescheduled" alone is not a status word of the grammar (cancelled / postponed / called off)
    ("rescheduled", p1('<p>This course has been rescheduled to 12 May 2027.</p>'), None),
    ("faq list li", p1('<ul><li>This event has been cancelled</li></ul>'), None),
]

T2 = [  # t2: all on a page titled "Some Event 2027" (body, verdict)
    ('<p>The BTS Winter Meeting has been cancelled.</p>', None),          # named: not this page's event
    ('<p>ESMO Congress 2027 has been cancelled.</p>', None),
    ('<p>Due to unforeseen circumstances, the Acute Medicine Update 2027 has been cancelled.</p>', None),
    ('<p>Due to the ongoing hurricane, the AAOS Annual Meeting has been postponed.</p>', None),
    ('<p>This event is cancelled.</p>', CANCEL_NOTICE),
    ('<p>This event is now cancelled.</p>', CANCEL_NOTICE),
    ('<p>Please note this event has now been cancelled.</p>', CANCEL_NOTICE),
    ('<p><strong>THIS EVENT HAS BEEN CANCELLED</strong></p>', CANCEL_NOTICE),
    ('<p><strong>CANCELLED</strong></p>', CANCEL_NOTICE),
    ('<p><strong>Event cancelled</strong></p>', CANCEL_NOTICE),
    ('<div class="alert alert-danger">Event Cancelled</div>', CANCEL_NOTICE),
    ('<div class="alert">CANCELLED: This course will not run.</div>', CANCEL_NOTICE),
    ('<p>Unfortunately due to unforeseen circumstances this event has been cancelled</p>', CANCEL_NOTICE),
    ('<p>Unfortunately, due to low numbers, this course has been cancelled.</p>', CANCEL_NOTICE),
    ('<p>We regret to inform you that this event has been cancelled. Delegates who have booked will receive a full refund.</p>', CANCEL_NOTICE),
    ('<p>This event has been cancelled. All delegates will receive a full refund.</p>', CANCEL_NOTICE),
    ('<p>This event has been cancelled and all delegates will be refunded.</p>', CANCEL_NOTICE),
    ('<p>Sadly, the 2027 conference will not go ahead.</p>', CANCEL_NOTICE),
    ('<p>The organising committee has decided to cancel the 2027 congress.</p>', None),             # known limit (active voice)
    ('<p>The conference has been cancelled due to the rail strikes.</p>', CANCEL_NOTICE),
    ('<p>This webinar has been cancelled - we apologise for any inconvenience.</p>', CANCEL_NOTICE),
    ('<p>Important: This study day is cancelled</p>', CANCEL_NOTICE),
    ("<p>This year's Spring Meeting has been cancelled.</p>", CANCEL_NOTICE),
    ("<p>We have taken the difficult decision to cancel this year's conference.</p>", None),       # known limit (active voice)
    ('<p>This course has been cancelled. Please see our other dates below.</p>', CANCEL_NOTICE),
    ('<p>This event has been postponed until further notice.</p>', CANCEL_NOTICE),
    ('<p>This event has been postponed to 2028.</p>', CANCEL_NOTICE),
    ('<p>NEW DATE: The conference has been postponed to 14-15 May 2027.</p>', CANCEL_NOTICE),
    ('<p>This event has been postponed. It will now take place on 12 May 2027.</p>', CANCEL_NOTICE),
    ('<p>The meeting has been cancelled. Instead, a series of webinars will run in its place.</p>', None),   # "instead" = still-on
    ('<p>This conference has been cancelled. If you have booked, you will receive a refund.</p>', CANCEL_NOTICE),
    ('<p>This course has been cancelled. Refunds will be issued within 14 days.</p>', CANCEL_NOTICE),
    ('<p>Update 1 June 2027: This event has been cancelled.</p>', CANCEL_NOTICE),
    ('<p>UPDATE 01/06/2027 - this event has been cancelled</p>', CANCEL_NOTICE),
    ('<p>Please note: the course has been cancelled for 2027.</p>', CANCEL_NOTICE),
    ('<p>The 2027 congress has been cancelled.</p>', CANCEL_NOTICE),
    ('<p>This event has been cancelled; it will return in 2028.</p>', CANCEL_NOTICE),
]

T3 = [  # t3: banners on a page titled "Some Event" (banner, verdict)
    ('<div class="alert">The BTS Winter Meeting has been cancelled</div>', None),
    ('<div class="alert">Winter Meeting cancelled</div>', None),
    ('<div class="notice">Course cancelled</div>', CANCEL_NOTICE),
    ('<div class="status-banner">Conference cancelled</div>', CANCEL_NOTICE),
    ('<div class="alert">Sorry, this event has been cancelled</div>', CANCEL_NOTICE),
    ('<div class="alert">This event has been cancelled due to unforeseen circumstances</div>', CANCEL_NOTICE),
    ('<div class="banner">Cancelled - this course will not run</div>', CANCEL_NOTICE),
    ('<div class="alert">This meeting has been cancelled</div>', CANCEL_NOTICE),
    ('<div class="alert">ASM cancelled</div>', None),
    ('<div class="alert">Postponed indefinitely</div>', CANCEL_NOTICE),
    ('<div class="alert">This event has been postponed indefinitely</div>', CANCEL_NOTICE),
    ('<div class="event-status cancelled">Cancelled</div>', CANCEL_NOTICE),
]


def p4(body, title):
    return f"<html><head><title>{title}</title></head><body><h1>{title}</h1>{body}<p>About this meeting.</p></body></html>"


T4 = [  # (body, title, verdict)
    ('<div class="alert">Unfortunately the BSG meeting has been cancelled</div>', "BSG Annual Meeting 2027", CANCEL_NOTICE),
    ('<div class="alert alert-warning">The BTS Winter Meeting 2027 has been cancelled.</div>', "BTS Winter Meeting 2027", CANCEL_NOTICE),
    ('<p>The Acute Medicine Update has been cancelled.</p>', "Acute Medicine Update", CANCEL_NOTICE),
    ('<p>Winter Meeting cancelled</p>', "Winter Meeting", None),
    ('<h2>Winter Meeting cancelled</h2>', "Winter Meeting", CANCEL_NOTICE),
    ('<h2>Update 12 March 2027: this event has been cancelled</h2>', "Winter Meeting", CANCEL_NOTICE),
    ('<p><b>CANCELLED</b> - see below</p>', "Winter Meeting", CANCEL_NOTICE),
    ('<div class="elementor-widget-container"><p><strong>THIS COURSE IS CANCELLED</strong></p></div>', "ALS Course", CANCEL_NOTICE),
    ('<p><strong>**CANCELLED**</strong></p>', "ALS Course", CANCEL_NOTICE),
]


def p5(body, title="Cardiology Update 2027"):
    return (f"<html><head><title>{title}</title></head><body><main><h1>{title}</h1><p>Join us for a day of talks.</p>"
            f"{body}</main></body></html>")


T5_CLASSES = ["upcoming-events", "other-events", "more-events", "similar-events", "you-may-also-like", "events-feed",
              "latest-news", "news", "event-teaser", "related-events", "event-grid"]


def p6(body, title="Annual Meeting 2027"):
    return f"<html><head><title>{title}</title></head><body><h1>{title}</h1>{body}<p>About.</p></body></html>"


T6 = [  # all None
    p6("<p>Join us.</p>", "Annual Meeting 2027 (postponed from 2026)"),
    p6("<p>Join us.</p>", "Rescheduled: Annual Meeting 2027 - previously postponed"),
    p6("<p>This year's meeting, postponed from last autumn, will take place on 12 May 2027 in Leeds.</p>"),
    p6("<p>The conference has been postponed from March to 12 May 2027 and will go ahead in Leeds.</p>"),
    p6("<p>Please note the course has been rescheduled to 12 May 2027 due to the venue change.</p>"),
    p6("<p>This event has been postponed from 2026 and will now take place on 12 May 2027.</p>"),
    p6("<div class='alert'>This event has been rescheduled - new date 12 May 2027</div>"),
]


def p7(body, title, h1=None, pre=""):
    h1 = title if h1 is None else h1
    return f"<html><head><title>{title}</title></head><body>{pre}<main><h1>{h1}</h1>{body}<p>About.</p></main></body></html>"


T7 = [  # (label, html, verdict)
    ("named sub-event dinner", p7("<p>The Gala Dinner has been cancelled.</p>", "Annual Conference & Gala Dinner 2027"), None),
    ("named day 2", p7("<p>Day 2 has been cancelled.</p>", "Annual Conference 2027: Day 1 and Day 2"), None),
    # DIVERGENCE (reviewer: None) - see REVIEWER_DIVERGENCES
    ("named Workshop cap on congress", p7("<p>The Workshop has been cancelled.</p>", "Annual Congress 2027 Workshop Programme"), CANCEL_NOTICE),
    ("named site-name subject", p7("<p>The British Thoracic Society Winter Meeting has been postponed.</p>", "BTS Summer Meeting 2027 | British Thoracic Society"), None),
    ("named Society generic", p7("<p>The Society Dinner has been cancelled.</p>", "Annual Meeting 2027 | The Society for Endocrinology"), None),
    ("named Registration", p7("<p>Online Registration has been cancelled; please register on site.</p>", "Online Registration | Annual Meeting 2027"), None),
    ("named Session", p7("<p>The Friday Session has been cancelled.</p>", "Friday Session - Annual Meeting 2027"), None),
    # reviewer "notice?": acronyms are no longer spelled by title initials (NEW-M4) -> nothing
    ("acronym other event", p7("<p>The ASM has been cancelled.</p>", "Annual Scientific Meeting of Anaesthesia 2027"), None),
    ("acronym collision", p7("<p>The RCP Conference has been cancelled.</p>", "Royal College of Pathologists: Regional Conference 2027"), None),
    ("acronym 2-letter", p7("<p>The UK Meeting has been cancelled.</p>", "Urology Knowledge Meeting 2027"), None),
    ("named 2026 past in heading", p7("<p>The Winter Meeting 2026 was cancelled.</p>", "Winter Meeting 2026 and 2027 archive"), None),
    # DIVERGENCE (reviewer: None) - see REVIEWER_DIVERGENCES
    ("named previous edition no year", p7("<p>Sadly the Winter Meeting was cancelled.</p><p>The 2027 Winter Meeting will go ahead in Leeds.</p>", "Winter Meeting 2027"), CANCEL_NOTICE),
    ("bold lead in policy", p7("<p><strong>Cancelled</strong> sessions are refunded.</p>", "Course"), None),
    ("bold lead label policy", p7("<p><b>Cancelled:</b> courses cancelled by us are refunded in full.</p>", "Course"), None),
    ("bold lead faq", p7("<p><strong>Cancelled?</strong> Contact us for details.</p>", "Course"), None),
    ("bold lead legend", p7("<p><strong>Cancelled</strong> - shown in red in the calendar below</p>", "Course"), None),
    ("bold Postponed legend", p7("<p><b>Postponed</b> = events with a new date to follow</p>", "Course"), None),
    ("header hero other alert", p7("<p>x</p>", "Course"), None),
    ("hero header with site-wide alert + h1", "<html><head><title>ALS Course</title></head><body><header class='header'><h1 class='logo'>Resus Council</h1><div class='alert'>Our Spring Conference has been cancelled</div><nav>menu</nav></header><main><h2>ALS Course</h2><p>About.</p></main></body></html>", None),
    # reviewer "?": a logo h1 makes its <header> site chrome -> nothing
    ("header logo h1 + generic event alert", "<html><head><title>ALS Course</title></head><body><header class='header'><h1 class='logo'>Resus Council</h1><div class='alert'>This event has been cancelled</div></header><main><h2>ALS Course</h2></main></body></html>", None),
    ("own notice in news-alert div", p7("<div class='news-alert'>This event has been cancelled</div>", "Winter Meeting 2027"), None),   # D3-R3 revert: reviewed MEDIUM miss
    ("own notice in promo banner", p7("<div class='promo-banner'>This event has been cancelled</div>", "Winter Meeting 2027"), None),   # D3-R3 revert: reviewed MEDIUM miss
    # DIVERGENCE (reviewer: notice) - see REVIEWER_DIVERGENCES
    ("own notice in header before h1 (h1 in main)", "<html><head><title>Winter Meeting</title></head><body><header class='event-header'><div class='alert'>This event has been cancelled</div></header><main><h1>Winter Meeting</h1><p>About.</p></main></body></html>", None),
    ("own notice in carousel hero", "<html><head><title>Winter Meeting</title></head><body><div class='hero-carousel'><div class='slide'><p>This event has been cancelled</p></div></div><main><h1>Winter Meeting</h1></main></body></html>", None),
    ("notice after page whose h1 inside news-article wrapper", "<html><head><title>Winter Meeting</title></head><body><article class='news-article'><h1>Winter Meeting</h1><p>This event has been cancelled.</p></article></body></html>", CANCEL_NOTICE),
    ("notice in div class status-row?", p7("<div class='status-row'>This event has been cancelled</div>", "Winter Meeting"), None),
    ("notice in aside own", p7("<aside class='event-status'>This event has been cancelled</aside>", "Winter Meeting"), None),   # D3-R3 revert: reviewed MEDIUM miss
    # reviewer "notice?": an events-feed container that does not hold the h1 is another events block -> nothing
    ("notice in feed of own page: event-feed-item", p7("<div class='event-feed'><p>This event has been cancelled</p></div>", "Winter Meeting"), None),
    ("Eventbrite style", p7("<div class='listing-hero'><p>This event has ended</p></div><div class='alert'>Sales ended</div>", "Winter Meeting"), None),
]

T9 = [  # on "ALS Provider Course" (body, verdict)
    ("<p><strong>Postponed</strong>: dates marked in orange have moved</p>", None),
    ("<p><strong>Cancelled</strong> – courses with a line through them</p>", None),
    ("<p><strong>Cancelled</strong> - this date will not run</p>", None),
    ("<p><b>CANCELLED</b> | FULL | AVAILABLE</p>", None),
    ("<div><strong>Cancelled</strong></div><table><tr><td>12 March 2027</td><td>Leeds</td></tr></table>", None),
    ("<p><strong>Cancelled:</strong> the Leeds date</p>", None),
    ("<p><strong>Postponed</strong> - see the new date below</p>", None),
]

T10 = [  # on "Winter Meeting 2027": all notices
    "<p>This meeting has been cancelled for this year only.</p>",
    "<p>Unfortunately this event has been cancelled for 2027 only; it will return next year.</p>",
    "<p>This event has been cancelled for the foreseeable future, and only refunds will be processed.</p>",
    "<p>We are sorry: this course has been cancelled.</p>",
]

# Level 2 (D3-FX3): the probe cases whose pinned verdict differs from the reviewer's written expectation, and why.
REVIEWER_DIVERGENCES = {
    "the masterclass on summit page": "the title itself names a masterclass, so 'the masterclass' is the page's own event "
                                      "(the D3-T1 rule kept 'as now' per the brief; 'Masterclass Programme' and "
                                      "'Imaging Workshop' titles cannot be told apart by wording)",
    "named Workshop cap on congress": "same rule on the named path: the title names a workshop",
    "named previous edition no year": "a plain 'the <modifier> meeting was cancelled' sentence is a notice; the 'will go "
                                      "ahead' sentence is in ANOTHER paragraph and the still-on veto reads one block",
    "own notice in header before h1 (h1 in main)": "a <header> that does not hold the first h1 is site chrome (D3-FX2 H2)",
    "own notice in carousel hero": "a carousel that does not hold the first h1 is an other-events block (D3-FX2 M3)",
    "notice in div class status-row?": "a '*-row' class is a list-row container (RD6), excluded",
}


@pytest.mark.parametrize("label,html,want", T1, ids=[c[0] for c in T1])
def test_t1_probe_pinned(label, html, want):
    assert verdict(yr(html)) == want


@pytest.mark.parametrize("body,want", T2)
def test_t2_probe_pinned(body, want):
    assert verdict(yr(p1(body, "Some Event 2027"))) == want


@pytest.mark.parametrize("banner,want", T3)
def test_t3_probe_pinned(banner, want):
    assert verdict(p1(banner, "Some Event")) == want


@pytest.mark.parametrize("body,title,want", T4)
def test_t4_probe_pinned(body, title, want):
    assert verdict(yr(p4(body, title))) == want


@pytest.mark.parametrize("cls", T5_CLASSES)
def test_t5_probe_pinned(cls):
    body = f'<section class="{cls}"><div class="event"><h3>Spring Meeting</h3><p>This event has been cancelled.</p></div></section>'
    assert cancel_reading(yr(p5(body))) == (None, None)


def test_t5_tile_status_pinned():
    body = '<div class="events"><div class="tile"><h3>Spring Meeting</h3><div class="status">Cancelled</div></div></div>'
    assert cancel_reading(yr(p5(body))) == (None, None)


@pytest.mark.parametrize("html", T6)
def test_t6_probe_pinned(html):
    assert cancel_reading(yr(html)) == (None, None)


@pytest.mark.parametrize("label,html,want", T7, ids=[c[0] for c in T7])
def test_t7_probe_pinned(label, html, want):
    assert verdict(yr(html)) == want


@pytest.mark.parametrize("body,want", T9)
@pytest.mark.parametrize("hub", [False, True])
def test_t9_probe_pinned(body, want, hub):
    assert verdict(yr(p5(body, "ALS Provider Course").replace("Join us for a day of talks.", "Book a date below.")),
                   hub=hub) == want


@pytest.mark.parametrize("body", T10)
def test_t10_probe_pinned(body):
    assert verdict(yr(p6(body, "Winter Meeting 2027").replace("<h1>", "<main><h1>").replace("<p>About.</p>",
                                                                                            "<p>About.</p></main>"))) \
        == CANCEL_NOTICE


def test_divergences_name_real_cases():
    labels = {c[0] for c in T1 + T7}
    assert set(REVIEWER_DIVERGENCES) <= labels


# t8 (the reviewer's fuzz, 1,776 placements) + this wave's new sentences: nothing ever archives
_FUZZ_SENTS = (GENUINE + NEGATIVE + BARE + STATUS_LEAD
               + ["The BTS Winter Meeting has been cancelled", "Winter Meeting cancelled", "CANCELLED",
                  "Event cancelled - postponed indefinitely"])
_FUZZ_WRAPS = ["<div class='alert'>{s}</div>", "<p>{s}</p>", "<p><strong>{s}</strong></p>", "<h2>{s}</h2>",
               "<header class='o-hero'><h1>Winter Meeting</h1><div class='status'>{s}</div></header>",
               "<section class='news'><h3>{s}</h3></section>", "<aside class='notice'>{s}</aside>",
               "<div class='banner'><h2>{s}</h2></div>"]


def test_t8_fuzz_no_banner_sentence_bold_or_h2_ever_archives():
    n = bad = 0
    for s, w, hub in itertools.product(_FUZZ_SENTS, _FUZZ_WRAPS, (False, True)):
        body = w.format(s=s)
        h1 = "" if "<h1>" in body else "<h1>Winter Meeting</h1>"
        html = f"<html><head><title>BTS Winter Meeting</title></head><body>{h1}{body}<p>About.</p></body></html>"
        n += 1
        if verdict(html, hub=hub) in ("cancelled", CANCEL_KEPT_LIVE_SESSIONS):
            bad += 1
    assert n == 1776 and bad == 0


_NEW_SENTS = [b for b, _w in T9] + T10 + [
    "The Gala Dinner has been cancelled.", "Day 2 has been cancelled.", "The RCP Conference has been cancelled.",
    "The UK Meeting has been cancelled.", "This course has been cancelled.", "This workshop has been cancelled.",
    "This event has been cancelled for the foreseeable future."]


@pytest.mark.parametrize("s", _NEW_SENTS)
@pytest.mark.parametrize("wrap", ["{s}", "<div class='news-alert'>{s}</div>", "<aside class='event-status'>{s}</aside>",
                                  "<header class='o-hero'><h1 class='logo'>Site</h1><div class='alert'>{s}</div></header>",
                                  "<p><b>{s}</b></p>"])
@pytest.mark.parametrize("hub", [False, True])
def test_new_cases_never_archive(s, wrap, hub):
    html = f"<html><head><title>Winter Meeting</title></head><body><h1>Winter Meeting</h1>{wrap.format(s=s)}</body></html>"
    assert verdict(html, hub=hub) in (None, CANCEL_NOTICE)


# ============================================================================ Part 2: the findings
# NEW-H1: bold-status legends on a course hub page
def als(body):
    return (f"<html><head><title>ALS Provider Course</title></head><body><main><h1>ALS Provider Course</h1>"
            f"<p>Book a date below.</p>{body}</main></body></html>")


@pytest.mark.parametrize("body", [
    "<p><strong>Postponed</strong>: dates marked in orange have moved</p>",
    "<p><strong>Cancelled</strong> – courses with a line through them</p>",
    "<p><strong>Cancelled</strong> - this date will not run</p>",
    "<p><b>CANCELLED</b> | FULL | AVAILABLE</p>",
    "<p><b>Cancelled</b> = sessions shown in grey</p>",
    "<p><strong>Cancelled</strong> - see the key</p>",
])
def test_new_h1_bold_status_legend_is_nothing(body):
    assert cancel_reading(als(body)) == (None, None)


def test_new_h1_bold_status_above_a_dated_session_table_is_nothing():
    rows = "".join(f"<tr><td>{d} March {NY}</td><td>Leeds</td></tr>" for d in (12, 19))
    assert cancel_reading(als(f"<div><strong>Cancelled</strong></div><table>{rows}</table>")) == (None, None)
    assert cancel_reading(als(f"<p><strong>CANCELLED</strong></p><table>{rows}</table>")) == (None, None)


def test_new_h1_bold_status_on_a_marked_hub_is_nothing():
    assert cancel_reading(als("<p><strong>CANCELLED</strong></p>"), hub=True) == (None, None)


@pytest.mark.parametrize("body,text", [("<p><strong>CANCELLED</strong></p>", "CANCELLED"),
                                       ("<p><b>CANCELLED</b> - see below</p>", "CANCELLED - see below"),
                                       ("<p><b>Cancelled</b> - full refunds will be made</p>",
                                        "Cancelled - full refunds will be made")])
def test_new_h1_whole_bold_status_on_a_single_date_event_stays_a_notice(body, text):
    html = p4(body, "Winter Meeting")
    assert cancel_reading(html) == (CANCEL_NOTICE, text)


# NEW-H2 + NEW-M5: the held restore path
def _held_world(monkeypatch, n=7, **kw):
    ids = list(range(1, n + 1))
    sb = _world(monkeypatch, [_arch(i, **kw) for i in ids])
    U.check_pages(sb, 30, [], True, out=lambda *_: None, fetch=_fetch({f"https://x.org/e{i}" for i in ids}),
                  plain_fetch=lambda u: 200)
    return sb, ids


def test_new_h2_held_restore_keeps_its_notice_and_approval_puts_it_live(monkeypatch):
    sb, ids = _held_world(monkeypatch)
    entries = [h for h in held(sb) if h.get("field") == "archived"]
    assert len(entries) == 7
    for h in entries:
        nv = h["new_value"]
        assert nv["cancel_notice"] == "This event has been cancelled" and nv["booking_url"].startswith("https://x.org/e")
        assert nv["read_at"]
    for i in ids:
        assert conf(sb, i)["archived"] is True and conf(sb, i)["cancel_notice"] is None
    assert HC.approve(database, sb, HC.select(sb, source=14, field="archived"), apply=True)["counts"] == {"applied": 7}
    # D4-BRK FIX1 (M2): the restores are unchanged (all 7 live again); their 7 identical labels go through the label brake
    # (approved one row at a time: the 4th same-sentence label trips it, the 3 shown before are taken down) and are held
    for i in ids:
        r = conf(sb, i)
        assert r["archived"] is False and r["cancel_notice"] is None
        assert r["last_detail_outcome"] == "ok" and r["gone_on"] is None
    labels = [h for h in held(sb) if h.get("field") == "cancel_notice" and not h.get("decided_at")]
    assert sorted(h["conference_id"] for h in labels) == ids
    # the owner's release of the held labels puts them live WITH the row (the D3-FX3 NEW-H2 outcome)
    assert HC.approve(database, sb, HC.select(sb, source=14, field="cancel_notice"), apply=True)["counts"] == {"applied": 7}
    assert all(conf(sb, i)["cancel_notice"] == "This event has been cancelled" for i in ids)    # de51490: None
    flags = [f for f in sb.tables["contract_flags"] if f.get("field") == "cancel_notice"]
    assert sorted(f["conference_id"] for f in flags) == ids


def test_new_h2_held_restore_without_a_notice_goes_live_without_one(monkeypatch):
    ids = list(range(1, 8))
    sb = _world(monkeypatch, [_arch(i, last_detail_outcome="ok", gone_on=None) for i in ids])
    day = dt.date.fromisoformat(conf(sb, 1)["start_date"]).strftime("%d %B %Y")
    plain = ("<html><head><title>Course</title></head><body><h1>Course</h1>"
             f"<p>Date: {day}</p>" + "<p>Register now.</p>" * 20 + "</body></html>")
    U.check_pages(sb, 30, [], True, out=lambda *_: None, fetch=lambda u: (200, u, plain, False),
                  plain_fetch=lambda u: 200)
    entries = [h for h in held(sb) if h.get("field") == "archived"]
    assert len(entries) == 7 and all(h["new_value"].get("cancel_notice") is None for h in entries)
    assert HC.approve(database, sb, HC.select(sb, source=14, field="archived"), apply=True)["counts"] == {"applied": 7}
    assert all(conf(sb, i)["archived"] is False and conf(sb, i)["cancel_notice"] is None for i in ids)


@pytest.mark.parametrize("later", ["error_page_read", "gone_on"])
def test_new_m5_late_approval_after_a_newer_gone_read_is_refused(monkeypatch, later):
    sb, ids = _held_world(monkeypatch)
    newer = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=5)).isoformat()
    tomorrow = (dt.date.today() + dt.timedelta(days=1)).isoformat()
    victim = conf(sb, 1)
    if later == "error_page_read":
        victim["last_detail_attempt_at"] = newer             # the nightly read hit a 404 AFTER the restore was held
    else:
        victim.update(last_detail_outcome="ok", gone_on=tomorrow)   # an ok read, then a gone read on a later day
        victim["last_detail_outcome"] = "error_page"
    res = HC.approve(database, sb, HC.select(sb, source=14, field="archived"), apply=True)
    assert res["counts"].get("applied") == 6
    r = conf(sb, 1)
    assert r["archived"] is True and r["cancel_notice"] is None                   # de51490: un-archived
    assert r["last_detail_outcome"] == "error_page"                               # de51490: wiped to 'ok'
    assert r["gone_on"] == (tomorrow if later == "gone_on" else "2026-11-30")      # de51490: wiped to NULL
    assert all(conf(sb, i)["archived"] is False for i in ids[1:])


def test_new_m5_held_entry_without_a_known_time_and_a_gone_row_is_refused(monkeypatch):
    row = {"last_detail_outcome": "error_page", "last_detail_attempt_at": "2026-12-01T00:00:00+00:00", "gone_on": None}
    assert database._gone_since_held(row, {"new_value": {"proposed": False}})
    assert not database._gone_since_held(dict(row, last_detail_outcome="ok"), {"new_value": {"proposed": False}})
    assert not database._gone_since_held(row, {"new_value": {"read_at": "2026-12-02T00:00:00+00:00"}})
    assert database._gone_since_held(row, {"new_value": {"read_at": "2026-11-30T00:00:00"}})


# H2 rest: a <header> is the event hero only with the event's h1
def test_h2_rest_logo_h1_header_banner_is_nothing_rsm_hero_stays():
    t7 = ("<html><head><title>ALS Course</title></head><body><header class='header'><h1 class='logo'>Resus Council</h1>"
          "<div class='alert'>Our Spring Conference has been cancelled</div></header><main><h2>ALS Course</h2>"
          "<p>About.</p></main></body></html>")
    assert cancel_reading(t7) == (None, None)                                       # de51490: notice
    unclassed = t7.replace(" class='logo'", "")      # an h1 sharing no word with the title is not the event's hero
    assert cancel_reading(unclassed) == (None, None)
    rsm = (Path(__file__).parent / "fixtures" / "fx2_rsm_1596_cancelled.html").read_text(encoding="utf-8")
    assert cancel_reading(rsm) == (CANCEL_NOTICE, "This event has been cancelled")
    hero = ("<html><head><title>Winter Meeting 2030 | BTS</title></head><body><header class='o-hero'><h1>Winter Meeting"
            "</h1><div class='m-status'>This event has been cancelled</div></header></body></html>")
    assert cancel_reading(hero) == (CANCEL_NOTICE, "This event has been cancelled")


# NEW-M4: named subjects
@pytest.mark.parametrize("sentence,title", [
    ("The Gala Dinner has been cancelled.", f"Annual Conference & Gala Dinner {NY}"),
    ("Day 2 has been cancelled.", f"Annual Conference {NY}: Day 1 and Day 2"),
    ("Online Registration has been cancelled; please register on site.", f"Online Registration | Annual Meeting {NY}"),
    ("The Friday Session has been cancelled.", f"Friday Session - Annual Meeting {NY}"),
    ("The Welcome Reception has been cancelled.", f"Welcome Reception - Annual Meeting {NY}"),
    ("The City Tour has been cancelled.", f"Annual Meeting {NY} City Tour"),
    ("The RCP Conference has been cancelled.", f"Royal College of Pathologists: Regional Conference {NY}"),
    ("The UK Meeting has been cancelled.", f"Urology Knowledge Meeting {NY}"),
    ("The ASM has been cancelled.", f"Annual Scientific Meeting of Anaesthesia {NY}"),
    ("The Leeds Programme has been cancelled.", f"Annual Meeting {NY} - Leeds"),            # no event noun, no title run
    (f"The Winter Meeting {NY - 1} was cancelled.", f"Winter Meeting {NY - 1} and {NY} archive"),
])
def test_new_m4_named_sub_parts_acronyms_and_nouns(sentence, title):
    assert cancel_reading(p7(f"<p>{sentence}</p>", title)) == (None, None)


@pytest.mark.parametrize("sentence,title", [
    ("The BTS Winter Meeting has been cancelled.", f"BTS Winter Meeting {NY}"),
    ("The Acute Medicine Update has been cancelled.", "Acute Medicine Update"),
    (f"ESMO Congress {NY} has been cancelled.", f"ESMO Congress {NY}"),
    ("The Leeds Cardiology Weekend has been cancelled.", f"Leeds Cardiology Weekend {NY}"),  # a 2+ word run of the title
    ("The Paediatric Study Day has been postponed.", "Paediatric Study Day"),
])
def test_new_m4_named_own_event_stays_a_notice(sentence, title):
    assert cancel_reading(p7(f"<p>{sentence}</p>", title)) == (CANCEL_NOTICE, sentence)


# NEW-M3: over-exclusion
@pytest.mark.parametrize("sentence,title,want", [
    ("This workshop has been cancelled.", f"Annual Congress {NY}", None),
    ("Our masterclass has been cancelled.", f"Heart Summit {NY}", None),
    ("The course has been cancelled.", f"Winter Meeting {NY}", None),                 # "the" + part noun: as now
    ("This course has been cancelled.", f"Winter Meeting {NY}", CANCEL_NOTICE),       # de51490: None
    ("Unfortunately, this course has been cancelled.", "Annual Meeting", CANCEL_NOTICE),
    ("This webinar has been cancelled.", f"Annual Conference {NY}", CANCEL_NOTICE),
    ("This study day has been postponed.", f"Regional Meeting {NY}", CANCEL_NOTICE),
])
def test_new_m3a_determiners(sentence, title, want):
    v, s = cancel_reading(p7(f"<p>{sentence}</p>", title))
    assert v == want and (s == sentence if want else s is None)


@pytest.mark.parametrize("sentence,want", [
    ("This meeting has been cancelled for this year only.", CANCEL_NOTICE),
    (f"This event has been cancelled for {NY} only.", CANCEL_NOTICE),
    ("This event has been cancelled for the foreseeable future.", CANCEL_NOTICE),
    ("This event has been cancelled for members only.", None),
    ("This event has been cancelled for delegates travelling by train only.", None),
    ("This event has been cancelled for in-person attendees only.", None),
    ("This event has been cancelled for the Leeds venue only.", None),
    ("This event has been cancelled for trainees only.", None),
])
def test_new_m3b_partial_scope_needs_an_audience_or_place(sentence, want):
    assert verdict(p7(f"<p>{sentence}</p>", f"Winter Meeting {NY}")) == want


@pytest.mark.parametrize("box", ["<div class='news-alert'>{s}</div>", "<div class='promo-banner'>{s}</div>",
                                 "<aside class='event-status'>{s}</aside>", "<aside class='alert'>{s}</aside>",
                                 "<section class='news alert'>{s}</section>"])
def test_new_m3c_own_status_box_reverted_is_ignored(box):
    """D3-R3 (foreman revert): own-status-box asides / news / promo containers are ignored again (reviewed MEDIUM miss),
    because the FX3 exemption let site-wide noticeboards flag every event page (N-H1, HIGH)."""
    s = "This event has been cancelled"
    assert cancel_reading(p7(box.format(s=s), f"Winter Meeting {NY}")) == (None, None)


@pytest.mark.parametrize("box", [
    '<aside class="noticeboard"><h3>Noticeboard</h3><p>The Annual Conference has been postponed to a later date.</p></aside>',
    '<aside class="widget notices"><p>Our Spring Conference has been cancelled.</p></aside>',
    '<section class="latest-news notices"><p>Our Spring Conference has been cancelled.</p></section>',
    "<aside class='alert'>Our Spring Conference has been cancelled</aside>",
    "<aside class='status'><h3>Spring Meeting</h3><p>This event has been cancelled.</p></aside>",
])
def test_r3_nh1_noticeboard_sidebars_never_flag_another_events_page(box):
    html = ("<html><head><title>ALS Provider Course | RCUK</title></head><body>" + box +
            "<main><h1>ALS Provider Course</h1><p>Book your place.</p></main></body></html>")
    assert cancel_reading(html) == (None, None)
    assert cancel_reading(html, hub=True) == (None, None)


@pytest.mark.parametrize("box", ["<aside><div class='notice'>{s}</div></aside>", "<aside class='sidebar notice'>{s}</aside>",
                                 "<div class='news'><div class='alert'>{s}</div></div>",
                                 "<aside class='related-alert'>{s}</aside>"])
def test_new_m3c_chrome_and_feeds_stay_excluded(box):
    assert cancel_reading(p7(box.format(s="This event has been cancelled"), f"Winter Meeting {NY}")) == (None, None)


# LOW: a hub session starting ON the gone day counts (migration text + dry-run fixture)
MIG = (ROOT / "supabase" / "migrations" / "20261213000007_cpd_gone_after_end.sql").read_text()
DRY = (ROOT / "supabase" / "migrations" / "dry_run_20261213h_cpd.sql").read_text()
SCHEMA = (ROOT / "supabase_schema.sql").read_text()


def test_low_session_on_the_gone_day_counts():
    for text in (MIG, SCHEMA):
        assert "AND (v_gone IS NULL OR h.start_date <= v_gone)" in text
        assert "AND (v_gone IS NULL OR cs.start_date <= v_gone)" in text
        assert "start_date < v_gone" not in text
    assert MIG in DRY
    assert "('hsame'," in DRY and "'hsplit', 'hsame')" in DRY
