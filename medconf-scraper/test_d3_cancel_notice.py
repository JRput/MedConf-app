"""D3-T1 (owner 2026-12-13): cancellation notices never archive.

Owner: "a notice banner never archives. The event stays live, is flagged, and is listed in the nightly report for the owner.
While flagged, its event page shows 'This event may have been cancelled - check the organiser's site' (and the directory card
a small 'May be cancelled' tag). Archiving stays automatic only for a 404/410 page, a cancelled page title or heading, or the
date passing. Keep the reviewer's sentences as tests: none of them may archive; the genuine ones must be flagged."

The sentences below are the reviewers' (D2-R1 / D2-R2, harvested from 415cbc1:test_d2t3_cancel_wording.py) plus the D2-R2
probes. Every one is placed in a status banner AND in a body <p>, on a plain page and on a page that lists two future
sessions, with hub False and True: NONE ever gives 'cancelled'; the genuine ones give the notice verdict with the sentence;
the negatives give None. No network, no database (fake clients only)."""
import copy
from datetime import date, timedelta

import pytest

import database
import llm_agent
import main
import scraper
import source_health_report as sh
from llm_agent import (CANCEL_KEPT_LIVE_SESSIONS, CANCEL_NOTICE, cancel_reading, cancel_verdict, find_cancel_notice,
                       notice_sentence, page_cancelled)
from test_database_fake import FakeSB
from test_rd3b_gone_cancelled import _read


def fut(days):
    return (date.today() + timedelta(days=days)).strftime("%d %B %Y")


NEXT_YEAR = date.today().year + 1


# ============================================================================ the reviewers' sentences
GENUINE = [
    # 415cbc1 LEAD_INS (lines ~45-60)
    "We regret that this event has been cancelled",
    "Unfortunately this event has been cancelled",
    "Unfortunately, this course has been cancelled.",
    "We regret this conference has been cancelled",
    "We regret to announce that the congress has been cancelled",
    "We regret to inform you that this meeting has been cancelled",
    "We are sorry but this symposium has been cancelled",
    "We are sorry, but the summit is cancelled",
    "We are sorry to announce the workshop has been cancelled",
    "We are sorry to announce that this webinar was cancelled",
    "We're sorry but this programme has had to be cancelled",
    "Regrettably, the study day has been cancelled",
    "Please note this masterclass has now been canceled",
    "Please note that the program will be cancelled",          # Level 2: a plain future statement, no condition
    "Please note: the course is now cancelled",
    "Unfortunately the conference has been postponed indefinitely",
    # 415cbc1 lines ~451-455
    "We regret this course has been cancelled",
    "We are sorry but this conference has been cancelled",
    "We are sorry to announce this meeting has been cancelled",
    "Regrettably, this study day has been cancelled",
    "Please note this event has been cancelled",
    "Please note that the course has been cancelled",
    "Sadly, this event has been cancelled",
    "Due to unforeseen circumstances, this event has been cancelled",
    # D2-R2 probes (the ones that must be flagged)
    "This event has been cancelled as the venue is no longer available",
    "This event has been cancelled and will not go ahead",
    "CANCELLED - This event will no longer take place",
    "This event has been cancelled. Refunds will be issued",
    "This course has been cancelled due to insufficient bookings",
    "Unfortunately the conference has been postponed",
    # Level 2 (recorded): these were "never archive" negatives; under the flag-only rule they state the whole event is off
    "This year's conference has been cancelled",
    "This event has been cancelled. " + "Further information about the programme follows here. " * 6,
    "Unfortunately the course has been cancelled due to adverse weather conditions",
    # plain postponement (415cbc1 POSTPONED, sentences)
    "This event has been postponed.",
    "We regret that this event has been postponed",
    "Please note that the event will now be postponed",
    "This event has been postponed until further notice",
    # D3-FX (foreman 2026-12-13): refund wording no longer vetoes a definite whole-event statement (these were negatives
    # under the D2 rule, written when a notice ARCHIVED; flagging is now the safe outcome)
    "Unfortunately this course has been cancelled and all delegates will be refunded",
    "This event has been cancelled and a full refund will be issued",
    # D3-FX: a postponement to a new date is a notice (the stored date is now wrong; these were negatives under D3-T1)
    f"This event has been postponed to 12 May {NEXT_YEAR}",
    "The conference has been postponed until March",
    "Unfortunately the course has been postponed until March",
    "Unfortunately the course has been postponed to a later date",
    f"This event has been postponed. It will now take place on 12 May {NEXT_YEAR}.",
    "The course has been cancelled and rescheduled for May",
]
# D3-FX: a bare status LEAD followed by refund wording - a notice in a banner block or a heading (not in body prose)
STATUS_LEAD = ["Event cancelled - full refunds will be made", "Cancelled: refunds will be processed automatically",
               "CANCELLED - full refund will be issued to all delegates"]
# bare status words: a notice only as the whole text of a banner block or a heading
BARE = ["Cancelled", "Event cancelled", "Postponed", "Event postponed", "CANCELLED", "Cancelled!"]

NEGATIVE = [
    # 415cbc1 NEVER (lines ~65-74)
    "If this event has been cancelled, you will receive a full refund",
    "If the course is cancelled we will let you know",
    "Should this event be cancelled, you will be notified",
    "In the event that this conference is cancelled, fees are returned",
    "In the unlikely event this event is cancelled, we will contact you",
    "This event may be cancelled if numbers are low",
    "Unfortunately this event might be cancelled",
    "We reserve the right to cancel; the course will be cancelled if numbers are low",
    "Bookings cancelled after the event starts are not refunded",
    "Cancellation policy: courses cancelled by us are refunded in full",
    "Please read the terms and conditions: this course is cancelled without notice",
    # 415cbc1 B1_PROBES + OTHER_EVENT (lines ~360-372)
    "Please note that the event will now be postponed if strike action goes ahead",
    "Please note: the course will be cancelled if there are insufficient bookings.",
    "The course will be cancelled if minimum numbers are not reached",
    "This workshop will be cancelled unless a minimum number of delegates register",
    "Please note the course will be cancelled when numbers are too low",
    "Please note the event was cancelled last year but returns this autumn",
    "Unfortunately the BSG meeting has been cancelled",
    "Notice: should the course be cancelled, we will contact you",
    "Please note: where the course is cancelled by the College, fees will be returned in full",
    "This event was cancelled last year due to COVID",
    # 415cbc1 lines ~463-468 (the ones that stay negative)
    "The workshop has been cancelled. The conference will go ahead as planned.",
    "The course will be cancelled and moved online",
    "BSG meeting update: the meeting has been cancelled",
    # 415cbc1 line ~478
    "The conference is not cancelled",
    "This event has not been cancelled",
    "The course hasn't been cancelled",
    "The event would be cancelled",
    "This event could have been cancelled",
    # 415cbc1 line ~587
    "Courses cancelled by the College are refunded",
    # D2-R2 probes that must NOT be flagged
    "The course has been cancelled and will now take place online",
    "This event has been cancelled at the Leeds venue only",
    "This event has been cancelled for non-members",
    "This event will be cancelled if there are insufficient bookings",
    "This event was cancelled last year",
    # D3-FX: refund / policy wording still vetoes generic, plural, policy and conditional sentences
    "The course is cancelled by the College and fees are refunded",
    "The courses have been cancelled and fees refunded",
    "The course will be cancelled and fees refunded",
    "Events cancelled by us are refunded in full",
    "Registrations cancelled less than 14 days before the course are not refunded",
    "Under our refund policy, the course is cancelled if numbers are low",
    "Cancellation policy: this course has been cancelled and refunds are issued within 30 days",
    "The course will be cancelled and fees refunded when numbers are too low",
    "Event cancelled by the organiser - full refund",
    "Cancelled - refund if requested",
    # D3-FX: a postponement into a PAST year is a past edition; a postponed sub-event next to a "goes ahead" sentence
    "This event was postponed to 12 May 2020",
    "The workshop has been postponed. The conference will go ahead as planned.",
    # session-level / list wording (RD6)
    "Cancelled: Leeds. Cancelled: York.",
    "Cancelled. York 12 March.",
    "The 10 March session has been cancelled",
    "Session on 12/03/2030 cancelled",
    "We regret that the 10 March session has been cancelled",
    "We regret that our partners' event has been cancelled",
]

BANNER = ("<html><head><title>Ev</title></head><body><h1>Ev</h1><div class='alert'>{s}</div>"
          "<p>About this meeting and its programme.</p></body></html>")
BODY = ("<html><head><title>Ev</title></head><body><h1>Ev</h1><p>{s}</p>"
        "<p>About this meeting and its programme.</p></body></html>")
SESSIONS = ("<html><head><title>Ev</title></head><body><h1>Ev</h1><div class='notice'>{s}</div><p>{s}</p><table>"
            "<tr><td>" + fut(40) + "</td><td>York</td><td>Book</td></tr>"
            "<tr><td>" + fut(90) + "</td><td>Leeds</td><td>Book</td></tr></table></body></html>")
PAGES = {"banner": BANNER, "body": BODY, "sessions": SESSIONS}


def _clean(s):
    return " ".join(s.split())


@pytest.mark.parametrize("sentence", GENUINE)
@pytest.mark.parametrize("where", sorted(PAGES))
@pytest.mark.parametrize("hub", [False, True])
def test_genuine_sentence_is_a_notice_never_an_archive(sentence, where, hub):
    html = PAGES[where].format(s=sentence)
    verdict, text = cancel_reading(html, hub=hub)
    assert verdict == CANCEL_NOTICE and verdict != "cancelled"
    assert not page_cancelled(html, hub=hub)
    first = llm_agent._notice_sentences(_clean(sentence))[0]
    assert text == first[:300]


@pytest.mark.parametrize("sentence", NEGATIVE)
@pytest.mark.parametrize("where", sorted(PAGES))
@pytest.mark.parametrize("hub", [False, True])
def test_negative_sentence_is_nothing(sentence, where, hub):
    html = PAGES[where].format(s=sentence)
    assert cancel_reading(html, hub=hub) == (None, None)
    assert not page_cancelled(html, hub=hub)


@pytest.mark.parametrize("sentence", STATUS_LEAD)
@pytest.mark.parametrize("hub", [False, True])
def test_status_lead_with_refund_wording_is_a_notice_in_a_banner_or_heading_only(sentence, hub):
    """D3-FX: "Event cancelled - full refunds will be made" in a banner / heading / notice block is a notice (never an
    archive); in body prose (a <p>) it is not read as one (it can be a policy line)."""
    for html in (BANNER.format(s=sentence), BODY.replace("<p>{s}</p>", "<h2>{s}</h2>").format(s=sentence),
                 SESSIONS.format(s=sentence)):
        assert cancel_reading(html, hub=hub) == (CANCEL_NOTICE, sentence)
        assert not page_cancelled(html, hub=hub)
    assert cancel_reading(BODY.format(s=sentence), hub=hub) == (None, None)


def test_d2_policy_negatives_stay_unflagged():
    """D3-FX: the D2 policy / conditional negatives never count, wherever they sit."""
    for s in ["Cancellation policy: courses cancelled by us are refunded in full",
              "Bookings cancelled after the event starts are not refunded", "Courses cancelled by the College are refunded",
              "In the event that this conference is cancelled, fees are returned"]:
        for page in PAGES.values():
            assert cancel_reading(page.format(s=s)) == (None, None), s
        assert not notice_sentence(s)


@pytest.mark.parametrize("html,text", [
    (f"<html><head><title>Annual Meeting {NEXT_YEAR} - postponed to May {NEXT_YEAR + 1}</title></head><body><h1>Annual "
     f"Meeting</h1></body></html>", f"Annual Meeting {NEXT_YEAR} - postponed to May {NEXT_YEAR + 1}"),
])
def test_postponed_to_a_new_date_in_the_title_is_a_notice(html, text):
    assert cancel_reading(html) == (CANCEL_NOTICE, text)


@pytest.mark.parametrize("word", BARE)
def test_bare_status_word_counts_only_in_a_banner_or_heading(word):
    assert cancel_reading(BANNER.format(s=word)) == (CANCEL_NOTICE, word)
    assert cancel_reading(BODY.replace("<p>{s}</p>", "<h2>{s}</h2>").format(s=word)) == (CANCEL_NOTICE, word)
    assert cancel_reading(BODY.format(s=word)) == (None, None)              # a bare word in body prose
    assert cancel_reading(BODY.replace("<p>{s}</p>", "<p><span>{s}</span></p>").format(s=word)) == (None, None)


def test_every_reviewer_sentence_never_archives_even_in_a_heading_block():
    """h2-h4 are content blocks: still never 'cancelled' (only the title / FIRST h1 archives)."""
    for s in GENUINE + NEGATIVE + BARE + STATUS_LEAD:
        html = BODY.replace("<p>{s}</p>", "<h2>{s}</h2>").format(s=s)
        assert cancel_verdict(html) != "cancelled", s


# ============================================================================ what still archives
@pytest.mark.parametrize("html", [
    "<html><head><title>Ev</title></head><body><h1>This event has been cancelled</h1></body></html>",
    "<html><head><title>Cancelled - Ev</title></head><body><h1>Ev</h1></body></html>",
    "<html><head><title>Ev</title></head><body><h1>Ev - CANCELLED</h1><div class='alert'>x</div></body></html>",
    "<html><body><h1>Ev - postponed indefinitely</h1></body></html>",
])
def test_cancelled_title_or_h1_still_archives(html):
    assert cancel_verdict(html) == "cancelled" and page_cancelled(html)
    assert _read(True, html, 200).get("_detail_error_page") is True


@pytest.mark.parametrize("status", [404, 410])
def test_gone_status_still_archives(status):
    merged = _read(True, BANNER.format(s="Welcome"), status)
    assert merged.get("_detail_error_page") is True and "_cancel_notice" not in merged


@pytest.mark.parametrize("html,text", [
    ("<html><head><title>Annual Meeting 2030 - Postponed</title></head><body><h1>Annual Meeting 2030</h1></body></html>",
     "Annual Meeting 2030 - Postponed"),
    ("<html><head><title>Ev</title></head><body><h1>Annual Meeting postponed</h1></body></html>", "Annual Meeting postponed"),
])
def test_postponed_title_or_h1_is_a_notice_not_a_cancelled_heading(html, text):
    assert cancel_reading(html) == (CANCEL_NOTICE, text)
    merged = _read(True, html, 200)
    assert not merged.get("_detail_error_page") and merged["_cancel_notice"] == text


def test_marked_hub_with_cancelled_heading_and_live_sessions_is_kept_with_a_notice():
    html = SESSIONS.replace("<h1>Ev</h1>", "<h1>Ev - CANCELLED</h1>").format(s="About")
    assert cancel_reading(html, hub=True) == (CANCEL_KEPT_LIVE_SESSIONS, "Ev - CANCELLED")
    assert cancel_reading(html, hub=False)[0] == "cancelled"          # OB-R1 B1: a page-detected hub is no course hub


# ============================================================================ where a body sentence is read
NOTE = "This event has been cancelled"


@pytest.mark.parametrize("wrap", [
    "<nav>{n}</nav>", "<header><p>{n}</p></header>", "<footer><p>{n}</p></footer>", "<aside><p>{n}</p></aside>",
    "<ul><li>{n}</li></ul>", "<table><tr><td>{n}</td></tr></table>", "<div class='session'><p>{n}</p></div>",
    "<div class='event-card'><p>{n}</p></div>", "<div class='related-events'><p>{n}</p></div>",
    "<div class='menu'><p>{n}</p></div>", "<script>var x = '{n}';</script>", "<p><span>x</span></p><form><p>{n}</p></form>",
])
def test_body_sentence_outside_the_main_content_is_ignored(wrap):
    html = f"<html><head><title>Ev</title></head><body><h1>Ev</h1>{wrap.format(n=NOTE)}</body></html>"
    assert cancel_reading(html) == (None, None)


def test_body_sentence_inside_grid_layout_containers_counts():
    html = (f"<html><head><title>Ev</title></head><body><div class='container'><div class='row'><div class='col-md-8'>"
            f"<h1>Ev</h1><p>We regret that <strong>{NOTE.lower()}</strong>.</p></div></div></div></body></html>")
    assert cancel_reading(html) == (CANCEL_NOTICE, "We regret that this event has been cancelled.")


def test_only_the_first_40_content_blocks_are_read():
    filler = "".join(f"<p>Paragraph {i} about the programme.</p>" for i in range(45))
    late = f"<html><head><title>Ev</title></head><body><h1>Ev</h1>{filler}<p>{NOTE}</p></body></html>"
    assert cancel_reading(late) == (None, None)
    early = late.replace("<h1>Ev</h1>", f"<h1>Ev</h1><p>{NOTE}</p>")
    assert cancel_reading(early) == (CANCEL_NOTICE, NOTE)


@pytest.mark.parametrize("sentence", ["The workshop has been cancelled.", "Unfortunately the workshop has been cancelled",
                                      "We regret that the masterclass has been cancelled"])
def test_sub_event_on_a_conference_page_is_not_a_notice(sentence):
    """Level 2: "the <workshop / masterclass / course ...>" on a page whose title / h1 names a conference (and not that
    word) is a sub-event of it. D3-FX2 (M3, changed assertion): "this / that / our workshop" on that page is a sub-event
    too (was: a notice); on a page whose title names a workshop it is the page's own event."""
    html = (f"<html><head><title>Annual Conference 2030</title></head><body><h1>Annual Conference 2030</h1>"
            f"<div class='alert'>{sentence}</div><p>Our annual conference.</p></body></html>")
    assert cancel_reading(html) == (None, None)
    own = html.replace(sentence, "This workshop has been cancelled")
    assert cancel_reading(own) == (None, None)
    workshop_page = own.replace("Annual Conference 2030", "Annual Conference 2030 - Imaging Workshop")
    assert cancel_reading(workshop_page) == (CANCEL_NOTICE, "This workshop has been cancelled")


def test_notice_text_is_trimmed_collapsed_and_bounded():
    s = "We  regret\n that   this event has been cancelled"
    assert cancel_reading(BANNER.format(s=s))[1] == "We regret that this event has been cancelled"
    assert len(llm_agent._notice_text("x " * 400)) == 300
    assert database.cancel_notice_text("  a \n b  ") == "a b" and database.cancel_notice_text("  ") is None


def test_notice_sentence_unit():
    assert notice_sentence("This event has been cancelled")
    assert not notice_sentence("This event has been cancelled if numbers are low")
    assert find_cancel_notice(None) is None and find_cancel_notice("") is None


# ============================================================================ the nightly read (llm_agent)
@pytest.mark.parametrize("contract", [True, False])
def test_read_carries_the_notice_or_an_empty_check(contract):
    merged = _read(contract, BANNER.format(s="We regret that this event has been cancelled"), 200)
    assert not merged.get("_detail_error_page")
    assert merged["_cancel_notice"] == "We regret that this event has been cancelled"
    merged = _read(contract, BANNER.format(s="Welcome to the meeting"), 200)
    assert merged["_cancel_notice"] == ""                                       # read, no notice: clears a stored one


def test_contract_off_cancelled_heading_is_a_notice_not_an_archive():
    """Level 2: a contract-off source never archived on its page's wording before; its cancelled heading is flagged."""
    html = "<html><head><title>Ev</title></head><body><h1>This event has been cancelled</h1></body></html>"
    merged = _read(False, html, 200)
    assert not merged.get("_detail_error_page") and merged["_cancel_notice"] == "This event has been cancelled"


def test_failed_extractor_read_carries_no_notice(monkeypatch):
    import test_rd3b_gone_cancelled as rd3b

    def boom(self, page, shell, llm_call):
        raise RuntimeError("parse failed")
    monkeypatch.setattr(rd3b.FakeExtractor, "extract_detail", boom)
    merged = _read(True, BANNER.format(s=NOTE), 200)
    assert "_cancel_notice" not in merged                                       # untouched on a failed read


# ============================================================================ scraper: kept live, set, cleared, untouched
from test_scraper_contract import FakeAgent, Ext as SExt, World, _detail, _live, _stored, on, new_mod, stamp  # noqa: E402,F401


@pytest.fixture
def notices(on):
    calls = []
    on.setattr(database, "set_cancel_notice",
               lambda ctx, cid, text, source_id=None, booking_url=None, stored="unknown":
               calls.append((cid, text, source_id, booking_url, stored)) or True, raising=False)
    flags = []
    on.setattr(database, "record_contract_flag",
               lambda ctx, cid, field, code, detail="", **k: flags.append((cid, field, code)) or True, raising=False)
    # D4-BRK: these runs exercise the label path UNDER the cancellation-label brake (1 label on a source with 100 live events);
    # the brake itself is test_d4_cancel_brake.py (fix wave 1: the decision reads one context - no other label, no hold)
    on.setattr(database, "cancel_brake_context",
               lambda sid: {"live": 100, "stored": [], "idx": {}, "entries": [], "error": None}, raising=False)
    scraper.CANCEL_NOTICES.clear()
    yield calls, flags, on
    scraper.CANCEL_NOTICES.clear()


def _run(monkeypatch, rows, details, shells):
    world = World({r["source_url"]: r for r in rows})
    agent = FakeAgent(shells, details, SExt())
    world.install(new_mod, monkeypatch, agent, contract_api=True)
    monkeypatch.setattr(new_mod, "_source_rows", _live({r["source_url"]: r for r in rows}))
    return world, new_mod.scrape_source({"id": 14, "source_name": "BTOG", "base_url": "https://btog.org"})


def _det(**extra):
    def d(shell, agent):
        x = copy.deepcopy(_detail(shell["booking_url"], conference_name="BTOG Annual"))
        x.update(extra)
        return x
    return d


def _archived_writes(world):
    return [c for c in world.of("update_conference") if c[1][1].get("archived") is True]


def test_notice_page_keeps_the_row_live_sets_the_notice_and_reports_it(notices, caplog):
    calls, _flags, mp = notices
    row = _stored(last_detail_at=stamp(-9))
    w, s = _run(mp, [row], {row["source_url"]: _det(_cancel_notice=NOTE)},
                [{"title": "BTOG changed", "booking_url": row["source_url"]}])
    assert calls == [(1628, NOTE, 14, row["source_url"], "unknown")]
    assert not _archived_writes(w) and "unarchive_conference" not in w.names()
    assert w.of("mark_detail_read")[-1][1][1] == "ok"                           # a normal, successful read
    assert scraper.CANCEL_NOTICES and scraper.CANCEL_NOTICES[0]["conference_id"] == 1628
    assert main.cancel_notice_lines(14) == [f"CANCEL NOTICE source 14 #1628 'BTOG' ({NOTE}) [new]"]
    assert main.cancel_notice_lines(15) == []
    with caplog.at_level("WARNING"):
        main.log_cancel_notice_report(14, header="Source 14")
    assert "Source 14: 1 row(s) kept live on a cancellation notice" in caplog.text
    assert f"CANCEL NOTICE source 14 #1628 'BTOG' ({NOTE})" in caplog.text


def test_complete_read_without_a_notice_clears_it(notices):
    calls, _flags, mp = notices
    row = _stored(last_detail_at=stamp(-9), cancel_notice=NOTE)
    w, s = _run(mp, [row], {row["source_url"]: _det(_cancel_notice="")},
                [{"title": "BTOG changed", "booking_url": row["source_url"]}])
    assert calls == [(1628, None, 14, None, NOTE)]
    assert not scraper.CANCEL_NOTICES and main.cancel_notice_lines() == []


def test_unchanged_page_still_reports_a_standing_notice(notices):
    """The notice is applied before the unchanged-hash early return: a standing notice is reported every night."""
    calls, _flags, mp = notices
    row = _stored(last_detail_at=stamp(-9), cancel_notice=NOTE)
    _run(mp, [row], {row["source_url"]: _det(_cancel_notice=NOTE)},
         [{"title": "BTOG changed", "booking_url": row["source_url"]}])
    assert calls == [(1628, NOTE, 14, row["source_url"], NOTE)]                 # stored == text: database writes nothing
    assert main.cancel_notice_lines(14) == [f"CANCEL NOTICE source 14 #1628 'BTOG' ({NOTE})"]


@pytest.mark.parametrize("extra", [{"_detail_failed": True}, {"_detail_failed": True, "_detail_error_page": True},
                                   {"_detail_failed": True, "_detail_unreachable": "HTTP 500"},
                                   {"_detail_failed": True, "_layout_unknown": "x"}])
def test_failed_read_leaves_the_notice_untouched(notices, extra):
    calls, _flags, mp = notices
    row = _stored(last_detail_at=stamp(-9), cancel_notice=NOTE)
    _run(mp, [row], {row["source_url"]: _det(_cancel_notice="", **extra)},
         [{"title": "BTOG changed", "booking_url": row["source_url"]}])
    assert calls == []


def test_new_row_with_a_notice_is_inserted_live_and_flagged(notices):
    calls, _flags, mp = notices
    url = "https://btog.org/new"
    w, s = _run(mp, [], {url: _det(_cancel_notice=NOTE)}, [{"title": "BTOG new", "booking_url": url}])
    ins = w.of("insert_conference")
    assert ins and ins[0][1][0].get("archived") is not True
    assert calls == [(77, NOTE, 14, url, None)]                                 # World.insert_returns = 77


def test_kept_hub_also_sets_the_notice(notices):
    calls, flags, mp = notices
    row = _stored(last_detail_at=stamp(-9))
    w, s = _run(mp, [row],
                {row["source_url"]: _det(_hub_cancel_kept="page shows a cancelled notice but still lists upcoming "
                                                          "sessions; hub kept", _cancel_notice="ATLS - CANCELLED")},
                [{"title": "BTOG changed", "booking_url": row["source_url"]}])
    assert (1628, "archived", scraper.HUB_CANCEL_KEPT_FLAG) in flags
    assert calls == [(1628, "ATLS - CANCELLED", 14, row["source_url"], "unknown")]


# ============================================================================ database.set_cancel_notice
def _db(monkeypatch, missing=False):
    sb = FakeSB({"conferences": [{"id": 5, "source_id": 14, "cancel_notice": None}], "contract_flags": []},
                missing_columns={"conferences": {"cancel_notice"}} if missing else None)
    monkeypatch.setattr(database, "supabase", sb)
    monkeypatch.setattr(database, "_CANCEL_NOTICE_COLUMN", {})
    database.reset_contract_flags_cache()
    return sb


def test_set_cancel_notice_writes_the_column_and_the_flag(monkeypatch):
    sb = _db(monkeypatch)
    assert database.set_cancel_notice(None, 5, "  This event   has been cancelled ", source_id=14,
                                      booking_url="https://x.org/e")
    assert sb.tables["conferences"][0]["cancel_notice"] == "This event has been cancelled"
    f = sb.tables["contract_flags"][0]
    assert (f["conference_id"], f["field"], f["reason_code"]) == (5, "cancel_notice", "cancel_notice_kept")
    assert f["detail"] == "This event has been cancelled (https://x.org/e)"
    assert "archived" not in sb.tables["conferences"][0]
    database.reset_contract_flags_cache()
    assert database.set_cancel_notice(None, 5, None, source_id=14, stored="This event has been cancelled")
    assert sb.tables["conferences"][0]["cancel_notice"] is None and sb.tables["contract_flags"] == []


def test_set_cancel_notice_sends_no_column_write_for_an_unchanged_value(monkeypatch):
    sb = _db(monkeypatch)
    database.set_cancel_notice(None, 5, None, source_id=14, stored=None)
    assert not [w for w in sb.writes("conferences")]


def test_set_cancel_notice_fails_soft_without_the_column(monkeypatch):
    sb = _db(monkeypatch, missing=True)
    assert database.set_cancel_notice(None, 5, NOTE, source_id=14)                # the flag is still kept
    assert sb.tables["contract_flags"] and not sb.writes("conferences")
    assert database._CANCEL_NOTICE_COLUMN == {id(sb): False}                    # probed once


# ============================================================================ source health report
def _conf(i, source_id=1, **kw):
    from test_source_health_report import conf
    return conf(i, source_id=source_id, **kw)


def test_health_lists_live_notice_rows_and_is_amber_never_red():
    from test_source_health_report import payloads
    confs = [_conf(1), _conf(2)]
    notices_rows = [{"id": 2, "source_id": 1, "conference_name": "E2", "cancel_notice": NOTE},
                    {"id": 99, "source_id": 1, "conference_name": "archived one", "cancel_notice": NOTE}]   # not live
    p = payloads(confs, cancel_notices=notices_rows)[1]
    assert p["cancel_notices"] == {"n": 1, "rows": [{"conference_id": 2, "title": "E2", "notice": NOTE}]}
    assert p["rag"] == "amber" and any("kept on a cancellation notice (#2)" in r for r in p["rag_reasons"])
    assert sh.payload_schema_violations(p) == []
    md = sh.render_markdown("2026-12-13", {1: p}, True, "dry", None)
    assert "Live rows kept on a cancellation notice: 1" in md and f"| 1 | 2 | E2 | {NOTE} |" in md
    plain = payloads(confs)[1]
    assert "cancel_notices" not in plain and "cancellation notice" not in sh.render_markdown("d", {1: plain}, True, "x", None)


def test_health_notice_never_turns_red():
    p = {"live_events": 3, "last_run": {"status": "success"}, "cancel_notices": {"n": 6, "rows": [
        {"conference_id": i, "title": "t", "notice": NOTE} for i in range(6)]}}
    rag, reasons = sh.rag_for(p, enforced=True)
    assert rag == "amber" and reasons == ["6 live row(s) kept on a cancellation notice (#0, #1, #2, #3 +2): check the event page"]


def test_health_load_fails_soft_without_the_column():
    sb = FakeSB({"conferences": [{"id": 1, "source_id": 1, "archived": False, "conference_name": "E", "cancel_notice": NOTE},
                                 {"id": 2, "source_id": 1, "archived": False, "conference_name": "F", "cancel_notice": None}]})
    rows, note = sh.load_cancel_notices(sb)
    assert [r["id"] for r in rows] == [1] and note is None
    rows, note = sh.load_cancel_notices(FakeSB({"conferences": []}, missing_columns={"conferences": {"cancel_notice"}}))
    assert rows is None and "missing" in note


# ============================================================================ the restore tool uses the same rule
def test_restore_tool_banner_is_page_ok_with_notice_heading_is_cancelled():
    from tools import unarchive_listing_drops as U
    day = (date.today() + timedelta(days=120))
    row = {"id": 1, "source_id": 3, "archived": True, "start_date": day.isoformat(), "end_date": day.isoformat(),
           "conference_name": "Annual Meeting", "booking_url": "https://x.org/e", "last_detail_outcome": "error_page"}
    page = ("<html><head><title>Annual Meeting</title></head><body><h1>Annual Meeting</h1><div class='alert'>{b}</div>"
            f"<p>Date: {day.strftime('%d %B %Y')}</p>" + "<p>About the meeting.</p>" * 20 + "</body></html>")
    # D3-FX3 (NEW-M3 a): the D3-T1 expectation is restored - GENUINE[2] "Unfortunately, this course has been cancelled." on
    # the "Annual Meeting" page is the page's own event again ("this <course>" is not a clear sub-part), so a notice
    for s in GENUINE[:5] + ["Cancelled"]:
        info = {}
        oc, note = U.classify(row, lambda u, s=s: (200, u, page.format(b=s), False), plain_fetch=lambda u: 200, info=info)
        assert oc == U.PAGE_OK and "old banner rule" in note and info["notice"], s
    # a stored error_page with no notice on the page stays gone (FX1); a cancelled heading is cancelled
    assert U.classify(row, lambda u: (200, u, page.format(b="Welcome"), False))[0] == U.GONE
    head = page.format(b="x").replace("<h1>Annual Meeting</h1>", "<h1>Annual Meeting - CANCELLED</h1>")
    assert U.classify(row, lambda u: (200, u, head, False))[0] == U.CANCELLED
    for s in NEGATIVE[:5]:
        info = {}
        oc, note = U.classify(dict(row, last_detail_outcome="ok"), lambda u, s=s: (200, u, page.format(b=s), False),
                              info=info)
        assert oc == U.PAGE_OK and not info["notice"] and "notice" not in note, s
