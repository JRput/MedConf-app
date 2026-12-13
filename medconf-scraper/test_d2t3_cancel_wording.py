"""D2-T3 (owner 2026-12-13): cancellation wording.

1. The whole-event sentence is widened to common lead-ins ("Unfortunately", "We regret (that)", "We are sorry (but / to
   announce)", "Regrettably", "Please note (that)") and event words (study day, masterclass ...); "postponed" counts in that
   sentence (Level 2). A sentence starting "If" / "Should" / "In the event", or carrying refund / policy / hedge wording,
   never counts. Both directions: the reviewer's sentence archives (also next to a sidebar of two other dated events); the
   refund sentence never does.
2. A row kept live on a cancellation notice is flagged (existing AND new rows), logged as
   "CANCEL NOTICE KEPT source N #id '<title>' (<reason>)" the same night, never cleared by the same read, and listed / amber
   in the source health report from the first night.
No network, no database."""
import copy
import logging
from datetime import date, timedelta

import pytest

import llm_agent
import main
import scraper
import source_health_report as shr
from llm_agent import (CANCEL_KEPT_LIVE_SESSIONS, CANCEL_KEPT_POLICY_WORDING, _unambiguous_event_banner, cancel_verdict,
                       page_cancelled)


def fut(days):
    return (date.today() + timedelta(days=days)).strftime("%d %B %Y")


SINGLE = ("<html><head><title>Ev Workshop / Study Day</title></head><body><h1>Ev Workshop / Study Day</h1><div class='m-status'>{banner}</div>"
          "<p>Date and time Fri 8 Jan 2030 from 4:00pm</p></body></html>")
# the reviewer's page: the event's own banner + a sidebar of two OTHER dated events (not a course hub)
SIDEBAR = ("<html><head><title>Ev Workshop / Study Day</title></head><body><h1>Ev Workshop / Study Day</h1><div class='alert'>{banner}</div>"
           "<aside><ul class='related-events'><li>Spring Update " + fut(60) + " London</li>"
           "<li>Summer School " + fut(120) + " Leeds</li></ul></aside></body></html>")
HUB = ("<html><body><h1>Course Workshop / Study Day</h1><div class='alert'>{banner}</div><table>"
       "<tr><td>" + fut(40) + "</td><td>York</td><td>Book</td></tr>"
       "<tr><td>" + fut(90) + "</td><td>Leeds</td><td>Book</td></tr></table></body></html>")

REVIEWER = "We regret that this event has been cancelled"
REFUND = "If this event has been cancelled, you will receive a full refund"

LEAD_INS = [
    REVIEWER,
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
    "Please note that the program will be cancelled",
    "Please note: the course is now cancelled",
    # D2-FXA: only "postponed indefinitely" counts like cancelled (plain "postponed" is kept + flagged, see 3.)
    "Unfortunately the conference has been postponed indefinitely",
]

NEVER = [
    REFUND,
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
]


# ============================================================================ 1. the sentence
def test_old_narrow_match_kept_the_reviewer_sentence_live():
    """The finding: before D2-T3 only "this/the ..." opened the sentence, so the reviewer's page was KEPT (not archived)."""
    import re
    old = re.compile(r"^\W*(?:this|the)\s+(?:event|conference|congress|meeting|symposium|summit|course|workshop|webinar|"
                     r"programme|program)\s+(?:has\s+been|is|was)\s+(?:cancell?ed|postponed\s+indefinitely)\b", re.I)
    assert not old.match(REVIEWER)
    assert _unambiguous_event_banner(REVIEWER)


@pytest.mark.parametrize("sentence", LEAD_INS)
def test_lead_in_sentence_is_unambiguous(sentence):
    assert _unambiguous_event_banner(sentence)


@pytest.mark.parametrize("sentence", LEAD_INS)
def test_lead_in_sentence_archives_a_single_date_page(sentence):
    assert cancel_verdict(SINGLE.format(banner=sentence)) == "cancelled"
    assert page_cancelled(SINGLE.format(banner=sentence))


@pytest.mark.parametrize("sentence", LEAD_INS)
def test_lead_in_sentence_archives_next_to_a_dated_sidebar(sentence):
    assert cancel_verdict(SIDEBAR.format(banner=sentence)) == "cancelled"
    assert cancel_verdict(HUB.format(banner=sentence)) == "cancelled"        # not an extractor-marked hub: the sentence wins


@pytest.mark.parametrize("sentence", LEAD_INS)
def test_marked_hub_with_upcoming_sessions_is_still_kept(sentence):
    # the owner's hub rule (OB-T1) is unchanged: a marked course hub is never archived while a session is listed
    assert cancel_verdict(HUB.format(banner=sentence), hub=True) == CANCEL_KEPT_LIVE_SESSIONS


@pytest.mark.parametrize("sentence", NEVER)
@pytest.mark.parametrize("page", [SINGLE, SIDEBAR, HUB])
@pytest.mark.parametrize("hub", [False, True])
def test_refund_policy_and_conditional_sentences_never_archive(sentence, page, hub):
    assert not _unambiguous_event_banner(sentence)
    assert not page_cancelled(page.format(banner=sentence), hub=hub)


@pytest.mark.parametrize("sentence", [REFUND, "If the course is cancelled we will let you know",
                                      "This event may be cancelled if numbers are low",
                                      "Bookings cancelled after the event starts are not refunded"])
def test_conditional_and_policy_texts_are_not_even_flagged(sentence):
    assert cancel_verdict(SINGLE.format(banner=sentence)) is None
    assert cancel_verdict(SIDEBAR.format(banner=sentence)) is None


def test_refund_sentence_in_body_prose_or_heading_shape_never_archives():
    assert not page_cancelled(f"<html><body><h1>Ev</h1><p>{REFUND}</p></body></html>")
    assert not page_cancelled(f"<html><body><h1>Ev</h1><div class='notice'>{REFUND}</div></body></html>")


@pytest.mark.parametrize("sentence", ["Unfortunately this course has been cancelled and all delegates will be refunded",
                                      "Event cancelled - full refunds will be made",
                                      "Cancelled: refunds will be processed automatically"])
def test_whole_event_notice_with_refund_wording_is_kept_and_flagged(sentence):
    """Level 2: refund / policy wording never archives, but a real notice must not sit unnoticed: kept + flagged."""
    for page in (SINGLE, SIDEBAR):
        assert cancel_verdict(page.format(banner=sentence)) == CANCEL_KEPT_POLICY_WORDING
        assert not page_cancelled(page.format(banner=sentence))


def test_postponed_to_a_new_date_is_not_a_whole_event_statement():
    # a written new date is a date word: the extractor reads the new date, nothing is archived
    for s in ("This event has been postponed to 12 May 2027", "Unfortunately the course has been postponed until March"):
        assert not _unambiguous_event_banner(s)
        assert cancel_verdict(SINGLE.format(banner=s)) is None


def test_bounds_unchanged():
    long = REVIEWER + " " + "and we are very sorry about the inconvenience " * 3
    assert len(long) > 120 and not _unambiguous_event_banner(long)
    assert not _unambiguous_event_banner("We regret that this event has been cancelled and the course postponed")  # 2 words
    assert not _unambiguous_event_banner("We regret that the 10 March session has been cancelled")
    assert not _unambiguous_event_banner("We regret that our partners' event has been cancelled")       # not this/the
    assert cancel_verdict(SINGLE.replace("<div class='m-status'>{banner}</div>", "<span class='status'>{banner}</span>")
                          .format(banner=REVIEWER)) is None                                         # never a <span>


def test_weather_conditions_is_not_policy_wording():
    s = "Unfortunately the course has been cancelled due to adverse weather conditions"
    assert _unambiguous_event_banner(s) and page_cancelled(SIDEBAR.format(banner=s))


# ============================================================================ 1b. the nightly read
from test_ob1_unreachable import OWN, Ext as HubExt, _read  # noqa: E402


class SingleExt(HubExt):
    SOURCE_TYPE = "event"
    ALWAYS_REDETAIL = False


def test_nightly_read_archives_the_reviewer_page():
    lp, merged = _read(True, SIDEBAR.format(banner=REVIEWER), 200, OWN, ext=SingleExt())
    assert merged.get("_detail_error_page") is True and "_hub_cancel_kept" not in merged


def test_nightly_read_never_archives_on_the_refund_sentence():
    lp, merged = _read(True, SIDEBAR.format(banner=REFUND), 200, OWN, ext=SingleExt())
    assert not merged.get("_detail_error_page") and "_hub_cancel_kept" not in merged and lp.extractor.called == 1


def test_nightly_read_marks_a_policy_worded_notice():
    lp, merged = _read(True, SINGLE.format(banner="Unfortunately this course has been cancelled and all delegates will be "
                                                  "refunded"), 200, OWN, ext=SingleExt())
    assert not merged.get("_detail_error_page")
    assert merged["_cancel_kept_code"] == "cancel_notice_kept_policy_wording"
    assert "refund / policy wording" in merged["_hub_cancel_kept"]


def test_nightly_read_marks_a_kept_hub_with_its_code():
    lp, merged = _read(True, HUB.format(banner=REVIEWER), 200, OWN)
    assert merged["_cancel_kept_code"] == scraper.HUB_CANCEL_KEPT_FLAG


# ============================================================================ 2. flag + same-night report
from test_ob1_unreachable import _many  # noqa: E402
from test_scraper_contract import _detail, _stored, on  # noqa: E402,F401

NOTE = llm_agent.CANCEL_KEPT_NOTES[CANCEL_KEPT_POLICY_WORDING][1]


def _kept(code="cancel_notice_kept_policy_wording", note=NOTE):
    def det(shell, agent=None):
        d = copy.deepcopy(_detail(shell["booking_url"], conference_name="BTOG Annual"))
        d["_hub_cancel_kept"], d["_cancel_kept_code"] = note, code
        return d
    return det


def _capture(on):
    import database
    flags, cleared = [], []
    on.setattr(database, "record_contract_flag",
               lambda ctx, cid, field, code, detail="", **k: flags.append((cid, field, code)) or True, raising=False)
    on.setattr(scraper, "clear_confirmed_flags", lambda cid, sid, fields: cleared.append((cid, list(fields))) or 0)
    scraper.CANCEL_KEPT.clear()
    return flags, cleared


def test_existing_row_is_flagged_and_reported_the_same_night(on, caplog):
    flags, cleared = _capture(on)
    row = _stored(last_detail_at=scraper.datetime.utcnow().isoformat())
    with caplog.at_level(logging.WARNING):
        w, s = _many(on, [row], {row["source_url"]: _kept()}, [{"title": "BTOG changed", "booking_url": row["source_url"]}])
    assert flags == [(1628, "cancel_notice", "cancel_notice_kept_policy_wording")]
    line = "CANCEL NOTICE KEPT source 14 #1628 'BTOG' (cancel_notice_kept_policy_wording: " + NOTE + ")"
    assert line in caplog.text
    assert [(r["source_id"], r["conference_id"], r["reason_code"]) for r in scraper.CANCEL_KEPT] == \
        [(14, 1628, "cancel_notice_kept_policy_wording")]
    # D2-FXA: the flag has its own field - the same read never clears it ...
    for _cid, fields in cleared:
        assert "cancel_notice" not in fields
    for c in w.of("update_conference"):
        assert "cancel_notice" not in (c[2].get("confirmed") or [])


def test_a_read_without_the_notice_re_confirms_archived(on):
    """Control: without a notice, archived=False is re-confirmed as before (it clears archive_kept_unlisted* flags)."""
    flags, cleared = _capture(on)
    row = _stored(last_detail_at=scraper.datetime.utcnow().isoformat())
    w, s = _many(on, [row], {row["source_url"]: _detail(row["source_url"], conference_name="BTOG Annual")},
                 [{"title": "BTOG changed", "booking_url": row["source_url"]}])
    seen = [f for _cid, fields in cleared for f in fields] + \
        [f for c in w.of("update_conference") for f in (c[2].get("confirmed") or [])]
    assert "archived" in seen and flags == []


def test_new_row_kept_on_a_notice_is_inserted_and_flagged(on, caplog):
    flags, _ = _capture(on)
    url = "https://btog.org/new"
    with caplog.at_level(logging.WARNING):
        w, s = _many(on, [], {url: _kept(scraper.HUB_CANCEL_KEPT_FLAG,
                                         llm_agent.CANCEL_KEPT_NOTES[CANCEL_KEPT_LIVE_SESSIONS][1])},
                     [{"title": "BTOG new", "booking_url": url}])
    assert w.of("insert_conference")
    assert flags == [(77, "cancel_notice", scraper.HUB_CANCEL_KEPT_FLAG)]     # World.insert_returns = 77
    assert "CANCEL NOTICE KEPT source 14 #77 'BTOG Annual' (hub_cancel_notice_kept_live_sessions: " in caplog.text


def test_main_prints_the_kept_rows_at_the_end_of_the_run(caplog):
    scraper.CANCEL_KEPT[:] = [{"source_id": 5, "conference_id": 901, "title": "ATLS Provider", "reason_code":
                               scraper.HUB_CANCEL_KEPT_FLAG, "note": "x"},
                              {"source_id": 3, "conference_id": 1596, "title": "RSM Ortho's Forum",
                               "reason_code": "cancel_notice_kept_policy_wording", "note": "y"}]
    assert main.cancel_kept_lines(5) == ["CANCEL NOTICE KEPT source 5 #901 'ATLS Provider' "
                                         "(hub_cancel_notice_kept_live_sessions)"]
    with caplog.at_level(logging.WARNING):
        main.log_cancel_kept_report(header="Group")
    assert "Group: 2 row(s) kept live on a cancellation notice" in caplog.text
    assert "CANCEL NOTICE KEPT source 3 #1596 'RSM Ortho’s Forum' (cancel_notice_kept_policy_wording)" in caplog.text
    scraper.CANCEL_KEPT.clear()
    caplog.clear()
    main.log_cancel_kept_report(header="Group")
    assert "CANCEL NOTICE KEPT" not in caplog.text


# ============================================================================ 2b. source health: amber from night one
def _flag(cid, sid=5, code=scraper.HUB_CANCEL_KEPT_FLAG, field="cancel_notice", first=None):
    d = (first or date.today()).isoformat()
    return {"conference_id": cid, "field": field, "source_id": sid, "reason_code": code, "first_flagged_on": d,
            "last_flagged_on": d}


def test_rag_reason_is_amber_on_the_first_night():
    p = {"live_events": 3, "last_run": {"status": "success"}}
    assert shr.rag_for(p, enforced=True) == ("green", [])
    rag, reasons = shr.rag_for(p, enforced=True, cancel_kept=[901, 77])
    assert rag == "amber" and reasons == ["2 live row(s) kept on a cancellation notice (#77, #901): check the event page"]
    many = shr.cancel_kept_reason(list(range(1, 9)))
    assert many.startswith("8 live row(s)") and "#5 +3)" in many


def test_cancel_kept_rows_only_live_rows_and_only_cancel_codes():
    confs = [{"id": 901, "source_id": 5, "conference_name": "ATLS Provider"},
             {"id": 77, "source_id": 14, "conference_name": "BTOG Annual"}]
    flags = [_flag(901), _flag(77, sid=14, code="cancel_notice_kept_policy_wording"),
             _flag(555),                                                   # archived / unknown row: ignored
             _flag(901, field="venue_name", code="stored_value_kept_unconfirmed"),
             _flag(77, sid=14, field="city", code="stored_value_kept_unconfirmed")]
    rows = shr.cancel_kept_rows(flags, confs)
    assert [(r["source_id"], r["conference_id"], r["title"], r["reason_code"]) for r in rows] == [
        (5, 901, "ATLS Provider", "hub_cancel_notice_kept_live_sessions"),
        (14, 77, "BTOG Annual", "cancel_notice_kept_policy_wording")]
    md = shr.render_markdown("2026-12-13", {}, True, "dry", None, cancel_kept=rows)
    assert "Live rows kept on a cancellation notice: 2" in md
    assert "| 5 | 901 | ATLS Provider | hub_cancel_notice_kept_live_sessions |" in md
    assert "Live rows kept on a cancellation notice" not in shr.render_markdown("2026-12-13", {}, True, "dry", None)


def test_build_payloads_turns_the_source_amber_the_night_it_is_flagged(monkeypatch):
    seen = {}
    real = shr.rag_for

    def spy(p, **k):
        seen[p.get("source_name")] = k.get("cancel_kept")
        return real(p, **k)
    monkeypatch.setattr(shr, "rag_for", spy)
    monkeypatch.setattr(shr.cov, "compute_coverage", lambda *a, **k: {"sources": {}})
    sources = [{"id": 5, "source_name": "RCSEng courses"}, {"id": 14, "source_name": "BTOG"}]
    confs = [{"id": 901, "source_id": 5, "conference_name": "ATLS Provider"},
             {"id": 77, "source_id": 14, "conference_name": "BTOG Annual"}]
    from datetime import datetime, timezone
    out = shr.build_payloads(sources, confs, [], set(), [], [], [], [], {}, date.today(), datetime.now(timezone.utc),
                             enforced=lambda sid: True, flags=[_flag(901)])
    assert seen == {"RCSEng courses": [901], "BTOG": None}
    assert out[5]["rag"] == "amber" and any("kept on a cancellation notice (#901)" in r for r in out[5]["rag_reasons"])
    assert not any("cancellation notice" in r for r in out[14]["rag_reasons"])
    assert out[5]["flags"]["over_7d"] == 0                                        # first night: not via the 7-day rule
    assert not shr.payload_schema_violations(out[5])                              # payload keys unchanged


def test_restore_tool_treats_a_refund_worded_cancellation_notice_as_cancelled():
    """D2 foreman: the nightly read keeps + flags 'This event has been cancelled. Refunds will be issued'; the archive-restore
    tool must never restore such an event."""
    from tools import unarchive_listing_drops as U
    html = ("<html><body><h1>Annual Meeting 2030</h1><div class='alert'>This event has been cancelled. Refunds will be "
            "issued.</div><p>Our annual meeting.</p></body></html>")
    assert U.event_level_banner(html)
    refund_only = ("<html><body><h1>Annual Meeting 2030</h1><div class='alert'>If this event has been cancelled, you will "
                   "receive a full refund.</div></body></html>")
    assert not U.event_level_banner(refund_only)


# ============================================================================ 3. D2-FXA (blind review of D2-T3)
from llm_agent import (CANCEL_KEPT_POSTPONED, CANCEL_KEPT_UNCLEAR, _banner_verdict,  # noqa: E402
                       _cancel_sentences)
from tools import unarchive_listing_drops as U  # noqa: E402

# a page that is NOT a marked hub but lists >= 2 session rows with different future dates (the B1 "kept_live_sessions ->
# cancelled" shape) and a page with no session rows at all
SESSIONS = ("<html><head><title>Ev</title></head><body><h1>Ev</h1><div class='notice'>{banner}</div><table>"
            "<tr><td>" + fut(40) + "</td><td>York</td><td>Book</td></tr>"
            "<tr><td>" + fut(90) + "</td><td>Leeds</td><td>Book</td></tr></table></body></html>")
BARE = "<html><head><title>Ev</title></head><body><h1>Ev</h1><div class='notice'>{banner}</div><p>About.</p></body></html>"
PAGES = [SINGLE, SIDEBAR, HUB, SESSIONS, BARE]

# B1 (BLOCKING): a condition / past-edition marker ANYWHERE in the sentence - never a notice, never archived, never flagged
B1_PROBES = [
    "Please note that the event will now be postponed if strike action goes ahead",
    "Please note: the course will be cancelled if there are insufficient bookings.",
    "The course will be cancelled if minimum numbers are not reached",
    "This workshop will be cancelled unless a minimum number of delegates register",
    "Please note the course will be cancelled when numbers are too low",
    "Please note the event was cancelled last year but returns this autumn",
]
# HIGH (pre-existing): another event's notice / a rule / a past edition never archives this event
OTHER_EVENT = [
    "Unfortunately the BSG meeting has been cancelled",
    "Notice: should the course be cancelled, we will contact you",
    "Please note: where the course is cancelled by the College, fees will be returned in full",
    "This event was cancelled last year due to COVID",
]
B2 = "This event has been cancelled. All delegates will receive a full refund."
POSTPONED = ["This event has been postponed.", "We regret that this event has been postponed",
             "Unfortunately the conference has been postponed", "Postponed", "Event postponed",
             "Please note that the event will now be postponed"]


def test_sentence_splitter():
    assert _cancel_sentences(B2) == ["This event has been cancelled.", "All delegates will receive a full refund."]
    assert _cancel_sentences("Cancelled!  Sorry? yes") == ["Cancelled!", "Sorry?", "yes"]
    assert _cancel_sentences("") == []


def test_old_rule_archived_the_b1_probes():
    """Red before D2-FXA: the D2-T3 helpers took every B1 probe as a whole-event statement (or the restore tool did)."""
    import importlib.util
    import pathlib
    old = pathlib.Path("/private/tmp/claude-501/s/086955503570/scratchpad/d2fxa_head_llm_agent.py")
    if not old.exists():
        pytest.skip("HEAD copy not available")
    spec = importlib.util.spec_from_file_location("d2t3_head_llm_agent", old)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.cancel_verdict(SESSIONS.format(banner=B1_PROBES[0])) == "cancelled"
    assert m.cancel_verdict(SESSIONS.format(banner=B1_PROBES[1])) == "cancelled"
    assert m.cancel_verdict(BARE.format(banner=OTHER_EVENT[0])) == "cancelled"
    assert m.cancel_verdict(SINGLE.format(banner=B2)) == m.CANCEL_KEPT_POLICY_WORDING


@pytest.mark.parametrize("sentence", B1_PROBES + OTHER_EVENT[1:])
@pytest.mark.parametrize("page", PAGES)
@pytest.mark.parametrize("hub", [False, True])
def test_b1_conditional_and_past_edition_sentences_never_archive_and_are_not_flagged(sentence, page, hub):
    html = page.format(banner=sentence)
    assert _banner_verdict(sentence) is None
    assert not page_cancelled(html, hub=hub)
    assert cancel_verdict(html, hub=hub) in (None, CANCEL_KEPT_LIVE_SESSIONS)
    assert cancel_verdict(html) is None
    assert not U.event_level_banner(html)                      # the restore tool: never CANCELLED on these


@pytest.mark.parametrize("page", PAGES)
def test_named_other_event_is_kept_and_flagged_never_archived(page):
    html = page.format(banner=OTHER_EVENT[0])
    assert not page_cancelled(html) and not page_cancelled(html, hub=True)
    assert cancel_verdict(html) == CANCEL_KEPT_UNCLEAR
    assert not U.event_level_banner(html)


def test_b2_status_sentence_without_refund_wording_archives():
    for page in (SINGLE, SIDEBAR, SESSIONS, BARE):
        assert cancel_verdict(page.format(banner=B2)) == "cancelled"
    assert cancel_verdict(HUB.format(banner=B2), hub=True) == CANCEL_KEPT_LIVE_SESSIONS      # hub rule unchanged
    assert U.event_level_banner(SINGLE.format(banner=B2)) == B2
    # the refund sentence itself never counts
    assert _banner_verdict(REFUND) is None
    assert cancel_verdict(SINGLE.format(banner=REFUND + ". All delegates will be contacted.")) is None


@pytest.mark.parametrize("sentence", POSTPONED)
@pytest.mark.parametrize("page", PAGES)
def test_plain_postponed_is_kept_and_flagged(sentence, page):
    html = page.format(banner=sentence)
    assert _banner_verdict(sentence) == "postponed"
    assert cancel_verdict(html) == CANCEL_KEPT_POSTPONED
    assert cancel_verdict(html, hub=True) == CANCEL_KEPT_POSTPONED
    assert not page_cancelled(html) and not page_cancelled(html, hub=True)
    assert not U.event_level_banner(html)                      # a postponed event may be live: restorable


@pytest.mark.parametrize("sentence", ["Unfortunately the conference has been postponed indefinitely",
                                      "This event has been indefinitely postponed", "Postponed indefinitely"])
def test_postponed_indefinitely_archives(sentence):
    assert cancel_verdict(SINGLE.format(banner=sentence)) == "cancelled"
    assert U.event_level_banner(SINGLE.format(banner=sentence))


@pytest.mark.parametrize("sentence", [
    "Unfortunately this event has been cancelled", "We regret that this event has been cancelled",
    "We regret this course has been cancelled", "We are sorry but this conference has been cancelled",
    "We are sorry to announce this meeting has been cancelled", "Regrettably, this study day has been cancelled",
    "Please note this event has been cancelled", "Please note that the course has been cancelled",
    "Sadly, this event has been cancelled", "Due to unforeseen circumstances, this event has been cancelled"])
def test_every_owner_lead_in_with_has_been_cancelled_archives(sentence):
    for page in (SINGLE, SIDEBAR, SESSIONS, BARE):
        assert cancel_verdict(page.format(banner=sentence)) == "cancelled", page
    assert U.event_level_banner(SINGLE.format(banner=sentence)) == sentence


@pytest.mark.parametrize("banner", [
    "The workshop has been cancelled. The conference will go ahead as planned.",   # the event still runs
    "This course has been cancelled due to insufficient bookings",                 # a low-numbers reason
    "The course will be cancelled and moved online",                               # will be ... with more after
    "This year's conference has been cancelled",                                   # not "this / the" + event word
    "BSG meeting update: the meeting has been cancelled",                          # the lead-in names an event
    "This event has been cancelled. " + "Further information about the programme follows here. " * 6])  # > 300 chars
def test_unclear_notices_are_kept_and_flagged(banner):
    for page in (SINGLE, SIDEBAR, BARE):
        html = page.format(banner=banner)
        assert cancel_verdict(html) == CANCEL_KEPT_UNCLEAR, page
        assert not U.event_level_banner(html)


def test_negated_and_hedged_sentences_never_count():
    for s in ("The conference is not cancelled", "This event has not been cancelled", "The course hasn't been cancelled",
              "The event would be cancelled", "This event could have been cancelled"):
        assert _banner_verdict(s) is None and cancel_verdict(SINGLE.format(banner=s)) is None


def test_rd6_list_and_badge_shapes_unchanged():
    assert _banner_verdict("Cancelled: Leeds. Cancelled: York.") is None
    assert _banner_verdict("Cancelled. York 12 March.") is None
    assert _banner_verdict("Cancelled") == "banner" and _banner_verdict("Event cancelled") == "banner"
    assert cancel_verdict(SESSIONS.format(banner="Cancelled")) == CANCEL_KEPT_LIVE_SESSIONS


def test_kept_codes_carry_the_report_marker():
    for code, _note in llm_agent.CANCEL_KEPT_NOTES.values():
        assert shr.CANCEL_KEPT_MARKER in code


# ---------------------------------------------------------------------------- nightly read
@pytest.mark.parametrize("banner,code", [("This event has been postponed.", "cancel_notice_kept_postponed"),
                                         (OTHER_EVENT[0], "cancel_notice_kept_unclear_wording")])
def test_nightly_read_marks_postponed_and_unclear(banner, code):
    lp, merged = _read(True, SINGLE.format(banner=banner), 200, OWN, ext=SingleExt())
    assert not merged.get("_detail_error_page") and lp.extractor.called == 1
    assert merged["_cancel_kept_code"] == code and "_cancel_checked" not in merged


@pytest.mark.parametrize("sentence", B1_PROBES + OTHER_EVENT[1:])
def test_nightly_read_never_archives_b1_probes_on_a_session_page(sentence):
    lp, merged = _read(True, SESSIONS.format(banner=sentence), 200, OWN, ext=SingleExt())
    assert not merged.get("_detail_error_page") and "_hub_cancel_kept" not in merged
    assert merged.get("_cancel_checked") is True


def test_nightly_read_archives_b2():
    lp, merged = _read(True, SIDEBAR.format(banner=B2), 200, OWN, ext=SingleExt())
    assert merged.get("_detail_error_page") is True


# ---------------------------------------------------------------------------- flag: own field, good reads only, cleared
def test_postponed_row_is_flagged_and_reported_the_same_night(on, caplog):
    flags, _ = _capture(on)
    row = _stored(last_detail_at=scraper.datetime.utcnow().isoformat())
    note = llm_agent.CANCEL_KEPT_NOTES[CANCEL_KEPT_POSTPONED][1]
    with caplog.at_level(logging.WARNING):
        _many(on, [row], {row["source_url"]: _kept("cancel_notice_kept_postponed", note)},
              [{"title": "BTOG changed", "booking_url": row["source_url"]}])
    assert flags == [(1628, "cancel_notice", "cancel_notice_kept_postponed")]
    assert "CANCEL NOTICE KEPT source 14 #1628 'BTOG' (cancel_notice_kept_postponed: " in caplog.text
    assert main.cancel_kept_lines(14) == ["CANCEL NOTICE KEPT source 14 #1628 'BTOG' (cancel_notice_kept_postponed)"]
    scraper.CANCEL_KEPT.clear()


def test_flag_field_is_not_the_archive_kept_field():
    """Review MEDIUM: database.archive_stale_conferences writes archive_kept_unlisted* on (conference, 'archived'); the
    cancel flag used the same key, so the last writer won. Now each has its own key."""
    import inspect
    import database
    assert scraper.CANCEL_KEPT_FIELD == shr.CANCEL_KEPT_FIELD == "cancel_notice"
    assert 'record_contract_flag(ctx, r["id"], "archived", verdict' in inspect.getsource(database)
    store = {}
    for cid, field, code in [(1628, "cancel_notice", "cancel_notice_kept_postponed"),
                             (1628, "archived", "archive_kept_unlisted")]:
        store[(cid, field)] = code                                       # the table's primary key
    assert len(store) == 2
    flags = [_flag(1628, sid=14, code="cancel_notice_kept_postponed"),
             _flag(1628, sid=14, field="archived", code="archive_kept_unlisted")]
    assert [shr.is_cancel_kept(f) for f in flags] == [True, False]


def test_legacy_archived_field_rows_still_count_once():
    confs = [{"id": 77, "source_id": 14, "conference_name": "BTOG Annual"}]
    flags = [_flag(77, sid=14, code="cancel_notice_kept_policy_wording", field="archived"),     # written before D2-FXA
             _flag(77, sid=14, code="cancel_notice_kept_postponed")]
    rows = shr.cancel_kept_rows(flags, confs)
    assert [(r["conference_id"], r["reason_code"]) for r in rows] == [(77, "cancel_notice_kept_postponed")]


def _det_with(**extra):
    def det(shell, agent=None):
        d = copy.deepcopy(_detail(shell["booking_url"], conference_name="BTOG Annual"))
        d.update(extra)
        return d
    return det


def test_flag_is_not_recorded_on_a_failed_read(on):
    """Review LOW: the flag was recorded before the failed / degraded-read check."""
    flags, cleared = _capture(on)
    row = _stored(last_detail_at=scraper.datetime.utcnow().isoformat())
    _many(on, [row], {row["source_url"]: _det_with(_hub_cancel_kept=NOTE, _detail_failed=True,
                                                    _cancel_kept_code="cancel_notice_kept_policy_wording")},
          [{"title": "BTOG changed", "booking_url": row["source_url"]}])
    assert flags == [] and scraper.CANCEL_KEPT == []
    assert not [f for _c, fs in cleared for f in fs if f == "cancel_notice"]


def test_good_read_without_a_notice_clears_the_flag_and_a_failed_one_does_not(on):
    flags, cleared = _capture(on)
    row = _stored(last_detail_at=scraper.datetime.utcnow().isoformat())
    _many(on, [row], {row["source_url"]: _det_with(_cancel_checked=True)},
          [{"title": "BTOG changed", "booking_url": row["source_url"]}])
    assert (1628, ["cancel_notice"]) in cleared and flags == []
    flags, cleared = _capture(on)
    _many(on, [row], {row["source_url"]: _det_with(_cancel_checked=True, _detail_failed=True)},
          [{"title": "BTOG changed", "booking_url": row["source_url"]}])
    assert (1628, ["cancel_notice"]) not in cleared


def test_general_policy_rules_are_not_flagged():
    for s in ("Cancellation policy: courses cancelled by us are refunded in full",
              "Courses cancelled by the College are refunded"):
        assert _banner_verdict(s) is None and cancel_verdict(SINGLE.format(banner=s)) is None


# ---- D2 foreman (review note 3): a cancelled sub-event never archives the event page --------------------------------
@pytest.mark.parametrize("banner", ["The workshop has been cancelled.", "Unfortunately the workshop has been cancelled",
                                    "We regret that the masterclass has been cancelled"])
def test_subevent_notice_on_a_conference_page_is_kept_not_archived(banner):
    from llm_agent import cancel_verdict, page_cancelled
    html = (f"<html><head><title>Annual Conference 2030</title></head><body><h1>Annual Conference 2030</h1>"
            f"<div class='alert'>{banner}</div><p>Our annual conference.</p></body></html>")
    assert not page_cancelled(html)
    assert cancel_verdict(html) is not None          # kept + flagged, reported nightly


def test_same_word_in_the_title_still_archives():
    from llm_agent import page_cancelled
    html = ("<html><head><title>Ultrasound Workshop 2030</title></head><body><h1>Ultrasound Workshop 2030</h1>"
            "<div class='alert'>The workshop has been cancelled.</div></body></html>")
    assert page_cancelled(html)
    html2 = ("<html><body><h1>Annual Conference 2030</h1><div class='alert'>This workshop has been cancelled.</div>"
             "</body></html>")
    assert page_cancelled(html2)                     # "this <word>" always means the page's own event
