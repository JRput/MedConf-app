"""Owner update 3 (2026-12-06): the code-only POSITIVE check `describes_event`, `trim_for_publish`, the writer's
trim + keep-old rule and the removed sentence limits. Every junk type found is a test from the real example
(ACR 3813 login text, RSNA 3144 hotel booking, AACR 947 name fragment, RCGP 1949 fee, ...). Fixtures: positive_rows.json
(public repo: people's names are placeholders) + the round C rows."""
import json
import os
from dataclasses import dataclass
from typing import Optional

import pytest

import description_rewrite as D
from description_quality import (
    DESCRIBES_REASONS, DescribesResult, TrimResult, check_description, describes_event, trim_for_publish,
)

_FX = os.path.join(os.path.dirname(__file__), "test_fixtures", "descriptions")
_POS = json.load(open(os.path.join(_FX, "positive_rows.json"), encoding="utf-8"))
ACCURATE = _POS["accurate"]
JUNK = {r["id"]: r for r in _POS["junk"]}
RC = {r["id"]: r for r in json.load(open(os.path.join(_FX, "round_c_rows.json"), encoding="utf-8"))}


def de(r):
    return describes_event(r["description"], r)


def tr(r, **kw):
    return trim_for_publish(r["description"], r, **kw)


# ================================================================ the interface

def test_interface_fields():
    res = describes_event("The Spring Urology Meeting is a two-day course on stone management.", {"conference_name": "Spring Urology Meeting"})
    assert isinstance(res, DescribesResult) and res.ok is True and res.reason is None and res.detail == ""
    bad = describes_event("", {"conference_name": "x"})
    assert bad.ok is False and bad.reason == "empty" and isinstance(bad.detail, str)
    t = trim_for_publish("The Spring Urology Meeting is a two-day course on stone management.", {"conference_name": "Spring Urology Meeting"})
    assert isinstance(t, TrimResult) and t.text and t.removed == [] and t.reason is None
    assert trim_for_publish("", {}).text is None


def test_every_reason_code_is_declared():
    for r in JUNK.values():
        res = de(r)
        assert res.ok or res.reason in DESCRIBES_REASONS, (r["id"], res)


# ================================================================ real junk examples: fail / trim

def test_acr_3813_login_text_fails_and_the_login_sentences_are_trimmed():
    r = JUNK[3813]
    res = de(r)
    assert not res.ok and res.reason == "account_prompt"
    t = tr(r)
    assert t.text and t.text.startswith("ACR Convergence is an in-person event") and "My Account" not in t.text
    assert "renew your membership" not in t.text and t.removed == ["account_prompt"]
    assert describes_event(t.text, r).ok


def test_rsna_3144_hotel_booking_fails_and_nothing_publishable_is_left():
    r = JUNK[3144]
    res = de(r)
    assert not res.ok and res.reason == "travel_booking"
    t = tr(r)
    assert t.text is None and "travel_booking" in t.removed and t.reason == "no_event_kind"


def test_aacr_947_name_fragment_fails_and_is_trimmed_off():
    r = JUNK[947]
    res = de(r)
    assert not res.ok and res.reason == "person_names"
    t = tr(r)
    assert t.text and t.text.startswith("The goal of this conference is to convene experts") and "Speaker A" not in t.text
    assert "Duke" not in t.text and t.removed == ["name_fragment"]


def test_rcgp_1949_good_text_with_a_fee_is_trimmed_never_blanked():
    r = JUNK[1949]
    res = de(r)
    assert not res.ok and res.reason == "price_promo"
    t = tr(r)
    # the fee sat in a trailing clause "(£40)": only the clause is cut, both sentences stay
    assert t.text == ("Free BLS/CPR update and refresher course covering adult, child, infant CPR, AED use, choking, and "
                      "recovery positions, aligned with 2025 UK guidelines. Open to practice staff and non-members.")
    assert t.removed == ["fee_clause"]
    assert describes_event(t.text, r).ok
    # a fee sentence on its own is dropped whole
    t = trim_for_publish(r["description"].replace("Open to practice staff and non-members (£40).", "Tickets cost £40 each."), r)
    assert t.text.endswith("aligned with 2025 UK guidelines.") and t.removed == ["fee_sentence"]


def test_trailing_fee_clause_is_cut_not_the_whole_single_sentence():
    r = JUNK[1991]
    t = tr(r)
    assert t.text == ("EEG in the ICU is a meeting on 11 March 2027 discussing EEG as a prognostic indicator in intensive care, "
                      "aimed at intensivists and intensive care nurses.")
    assert t.removed == ["fee_clause"]


@pytest.mark.parametrize("rid,reason", [
    (2745, "newsletter_social"),       # EASL: create an account or subscribe to our newsletter
    (4408, "error_page"),              # ERS: "your current network does not allow connection to the CDN"
    (4394, "account_prompt"),          # RCEM: "requiring user sign-in"
    (1668, "venue_or_date_only"),      # ESMO template: title + dates + "Held in Milan" + "full details on the calendar"
    (2673, "person_names"),            # ERS: "Faculty: <names>" glued in front of the text
    (2938, "price_promo"),             # CRF: discount eligibility rules
    (4041, "junk_markup"),             # NHS England: contact form / basket text
    (9001, "person_names"),            # a speaker list as a sentence
])
def test_junk_types_fail_with_their_reason(rid, reason):
    res = de(JUNK[rid])
    assert not res.ok and res.reason == reason, res
    assert res.detail


@pytest.mark.parametrize("rid,reason", [
    (2990, "consent_text"),            # PAS cookie / consent widget
    (1706, "joining_instructions"),    # RCR joining instructions
    (1707, "joining_instructions"),
    (1096, "menu_nav"),                # SABCS menu headings
    (3149, "no_event_kind"),           # ASN mission statement
    (3446, "not_about_event"),         # ESMO: opens mid-programme, never introduces the event
])
def test_round_c_junk_fails_the_positive_check(rid, reason):
    res = de(RC[rid])
    assert not res.ok and res.reason == reason, res


def test_page_chrome_is_not_salvaged_by_trimming():
    for rid in (2990, 1706, 1707, 1096):
        t = tr(RC[rid])
        assert t.text is None and t.reason in ("consent_text", "joining_instructions", "menu_nav"), (rid, t)


def test_none_of_the_blanked_texts_survives_a_trim():
    for rid in (2745, 4408, 4394, 1668, 2938, 4041, 9001):
        assert tr(JUNK[rid]).text is None, rid


def test_postcode_is_stripped_and_the_punctuation_tidied():
    t = tr(JUNK[9002])
    assert t.text == ("The Spring Urology Meeting is a two-day course on stone management for surgeons and trainees, "
                      "held at the Royal Example College, 1 Sample Street, Leeds.")
    assert t.removed == ["postcode"]
    for raw, want in [("The course takes place at the Royal Hospital, Leeds, LS1 4AB, and covers stone surgery for trainees.",
                       "The course takes place at the Royal Hospital, Leeds, and covers stone surgery for trainees."),
                      ("The Spring Urology Meeting is a course for trainee surgeons on stone surgery and laparoscopy (Royal Hospital, LS1 4AB).",
                       "The Spring Urology Meeting is a course for trainee surgeons on stone surgery and laparoscopy (Royal Hospital).")]:
        t = trim_for_publish(raw, {"conference_name": "Spring Urology Meeting", "city": "Leeds", "venue_name": "Royal Hospital"})
        assert t.text == want, t
        assert "postcode" in t.removed


def test_society_sentence_is_dropped_and_event_sentences_are_kept():
    t = tr(JUNK[9003])
    assert t.text == "The Spring Urology Meeting is a two-day course on stone management for surgeons and trainees."
    assert t.removed == ["society_sentence"]
    row = {"conference_name": "Spring Urology Meeting", "city": "Leeds"}
    for sent in ("We are the UK's professional body for urology nurses.", "Our members include surgeons from every region.",
                 "The Royal College of Examples is the professional body for urologists."):
        t = trim_for_publish(sent + " The Spring Urology Meeting is a two-day course on stone management in Leeds.", row)
        assert t.text == "The Spring Urology Meeting is a two-day course on stone management in Leeds.", sent
    # a sentence that names the event and says what it is stays even when it starts with "We"
    keep = "We are delighted to host the Spring Urology Meeting, a two-day course on stone management in Leeds."
    assert trim_for_publish(keep, row).text == keep


def test_conflicting_place_and_date_sentences_are_dropped():
    row = {"conference_name": "Spring Urology Meeting", "city": "Leeds", "start_date": "2027-03-04", "end_date": "2027-03-05"}
    base = "The Spring Urology Meeting is a two-day course on stone management for surgeons and trainees in Leeds."
    t = trim_for_publish(base + " It was first held in Manchester.", row)
    assert t.text == base and t.removed == ["place_conflict"]
    t = trim_for_publish(base + " It takes place on 9 June 2027.", row)
    assert t.text == base and t.removed == ["date_conflict"]
    # a course with sessions may state a session date
    crow = {**row, "event_type": "course", "schedule_type": "sessions"}
    t = trim_for_publish(base + " It takes place on 9 June 2027.", crow)
    assert t.removed == [] and "9 June 2027" in t.text


def test_fee_sentences_never_blank_an_otherwise_good_text():
    base = "The Spring Urology Meeting is a two-day course on stone management for surgeons and trainees."
    for fee in ("Registration costs £250 for members.", "Early bird tickets are available until March.",
                "Delegates receive a 20% discount if they book before May.", "Fees are listed on the organiser's site."):
        t = trim_for_publish(base + " " + fee, {"conference_name": "Spring Urology Meeting"})
        assert t.text == base and t.removed == ["fee_sentence"], (fee, t)
    # a speaker called Price and a topical 'costs' are not fees
    keep = ("The Spring Urology Meeting is a two-day course on stone management for surgeons and trainees, led by Liz Price, "
            "covering ways to reduce remediation costs.")
    assert trim_for_publish(keep, {"conference_name": "Spring Urology Meeting"}).text == keep


# ================================================================ accurate descriptions must pass

@pytest.mark.parametrize("row", ACCURATE, ids=lambda r: f"{r['society']}-{r['id']}")
def test_accurate_real_descriptions_pass_and_are_left_untouched(row):
    res = de(row)
    assert res.ok, (row["id"], res)
    t = tr(row)
    assert t.text == row["description"] and t.removed == [] and t.reason is None


def test_at_least_eight_sources_are_covered():
    assert len({r["society"] for r in ACCURATE}) >= 8 and len(ACCURATE) >= 8


def test_a_short_one_sentence_description_passes():
    assert describes_event("Informative session on financial matters for mid-career GPs.",
                           {"conference_name": "Finance session for Mid-career GPs"}).ok
    assert describes_event("A two-day course for trainee doctors introducing acute medical care principles.",
                           {"conference_name": "IMPACT"}).ok


def test_dates_and_venue_are_allowed_in_a_description():
    t = ("The BPNA Annual Conference 2027 is a hybrid event on 6-8 January 2027 in Birmingham; the programme covers "
         "general paediatric neurology, epilepsy and neuromuscular disease.")
    assert describes_event(t, {"conference_name": "BPNA Conference 2027", "city": "Birmingham"}).ok


def test_text_that_only_says_when_and_where_fails():
    row = {"conference_name": "ERA Congress 2028 – Berlin", "city": "Berlin"}
    res = describes_event("The 65th ERA Congress will take place on June 14-17, 2028, both virtual and live in Berlin.", row)
    assert not res.ok and res.reason == "venue_or_date_only"


def test_text_that_never_names_the_event_fails():
    res = describes_event("Applied for 5 CPD credits from the Royal College of Anaesthetists.", {"conference_name": "Bronchoscopy Course"})
    assert not res.ok


# ================================================================ no sentence / length limit in the writer

GOOD = ("The Spring Urology Meeting gives surgeons and trainees two days of teaching on stone management, "
        "reconstructive surgery and robotic techniques.")
PAGE_TEXT = ("The Spring Urology Meeting is a two day meeting for surgeons and trainees covering stone management, "
             "reconstructive surgery and robotic techniques, with case discussions and practical workshops for registrars.")
SUP1 = "a two day meeting for surgeons and trainees covering stone management, reconstructive surgery and robotic techniques"


def J(*items):
    return json.dumps({"sentences": [{"text": t, "support": s} for t, s in items]})


@dataclass
class Page:
    outcome: str = "ok"
    text: str = PAGE_TEXT
    url: Optional[str] = "https://example.org/events/spring-urology-meeting/"
    how: str = "httpx"
    detail: str = ""


class Chat:
    def __init__(self, *answers):
        self.answers, self.prompts = list(answers), []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        a = self.answers.pop(0) if self.answers else None
        if isinstance(a, D.LLMReply):
            return a
        if a is None:
            return D.LLMReply(None, None, 100, 0, error="empty_answer")
        return D.LLMReply(a, "mock/model", 100, 50)


def wrow(**kw):
    r = {"id": 1, "conference_name": "Spring Urology Meeting", "source_id": 7, "description": None,
         "source_url": "https://example.org/events/spring-urology-meeting/",
         "start_date": "2027-03-04", "end_date": "2027-03-05", "city": "Leeds", "venue_name": "Leeds Library"}
    r.update(kw)
    return r


def run(r, *answers, page=None, **kw):
    return D.process_row(r, page=page or Page(), llm=Chat(*answers), **kw)


def test_one_short_sentence_is_a_valid_draft():
    res = run(wrow(), J((GOOD, SUP1)))
    assert res.action == "rewritten" and res.new_text == GOOD and res.calls == 1


def test_many_sentences_are_not_cut_to_three():
    page = (PAGE_TEXT + "\nDelegates learn about ureteroscopy and laser lithotripsy.\nThere is a trainee prize session on the "
            "second afternoon.\nA panel looks at antibiotic resistance in stone disease.")
    sents = [(GOOD, SUP1),
             ("Registrars take part in case discussions and practical workshops.", "case discussions and practical workshops for registrars"),
             ("Delegates learn about ureteroscopy and laser lithotripsy.", "Delegates learn about ureteroscopy and laser lithotripsy"),
             ("A trainee prize session is held on the second afternoon.", "a trainee prize session on the second afternoon"),
             ("A panel looks at antibiotic resistance in stone disease.", "A panel looks at antibiotic resistance in stone disease")]
    d = D.judge_reply(J(*sents), wrow(), page)
    assert d.ok and len(d.kept) == 5 and not any("first 3" in f for f in d.fixes), (d.dropped, d.issues)   # the old cap was 3


def test_the_prompt_asks_for_brief_text_about_the_event_not_the_society():
    p = D.build_prompt(wrow(), PAGE_TEXT)
    assert "one to three short sentences" in p and "not the organising society" in p and "postcodes" in p
    assert "2 or 3 sentences" not in p


def test_the_writer_output_is_trimmed_and_must_describe_the_event():
    society = "The Royal College of Examples is the professional body for urologists in the north of England."
    d = D.judge_reply(J((GOOD, SUP1), (society, "surgeons and trainees")), wrow(), PAGE_TEXT)
    assert d.ok and d.text == GOOD
    d = D.judge_reply(J(("Registration is open until the end of the month for all surgeons.", "surgeons and trainees")),
                      wrow(), PAGE_TEXT)
    assert not d.ok


# ================================================================ keep-old rule

def test_writer_failure_keeps_an_accurate_old_text():
    old = ACCURATE[0]
    res = run({**old, "source_id": 7}, D.LLMReply(None, None, 0, 0, error="timeout"), page=Page(text=old["description"] + " More."), force=True)
    assert res.action == "left" and res.new_text is None and res.code == "timeout"


def test_writer_failure_trims_the_old_text_and_never_blanks_it_1949():
    r = {**JUNK[1949], "source_id": 1}
    for answers, page in (((D.LLMReply(None, None, 0, 0, error="timeout"),), Page(text="Free BLS/CPR update and refresher course.")),
                          (("garbage", "garbage"), Page(text="Free BLS/CPR update and refresher course.")),
                          ((), Page(outcome="refused", text=""))):
        res = run(r, *answers, page=page)
        assert res.action == "rewritten" and res.reason == "trimmed:fee_clause"
        assert "£" not in res.new_text and res.new_text.startswith("Free BLS/CPR update and refresher course covering")
        assert res.code in ("timeout", "rejected_by_check", "page_refused")


def test_writer_failure_blanks_an_old_text_that_is_not_a_description_with_a_reason_code():
    r = {**JUNK[3144], "source_id": 107}
    res = run(r, D.LLMReply(None, None, 0, 0, error="timeout"), page=Page(text="RSNA 2027 annual meeting in Chicago."))
    assert res.action == "blank" and res.new_text is None
    assert res.reason == "blank:old_not_description:no_event_kind" and res.code == "timeout"
    assert D.OLD_NOT_DESCRIPTION in D.FAILURE_CODES
    r = {**JUNK[2745], "source_id": 65}
    res = run(r, page=Page(outcome="fetch_failed", text=""))
    assert res.action == "blank" and res.reason.startswith("blank:old_not_description:") and res.code == "fetch_failed"


def test_acr_3813_old_text_is_trimmed_when_the_writer_cannot_run():
    r = {**JUNK[3813], "source_id": 152}
    res = run(r, D.LLMReply(None, None, 0, 0, error="rate_limited"), page=Page(text="ACR Convergence 2027 in San Francisco."))
    assert res.action == "rewritten" and res.new_text.startswith("ACR Convergence is an in-person event")
    assert "My Account" not in res.new_text


def test_ai_not_budgeted_never_writes_a_trimmed_text_but_still_blanks_junk():
    r = {**JUNK[1949], "source_id": 1}
    res = D.process_row(r, page=Page(text="Free BLS/CPR update and refresher course."), llm=None, no_ai=True)
    assert res.action == "left" and res.code == "ai_not_budgeted"
    r = {**JUNK[2745], "source_id": 65}
    res = D.process_row(r, page=Page(text="EASL Congress 2028."), llm=None, no_ai=True)
    assert res.action == "blank" and res.code == "ai_not_budgeted"


# ================================================================ "already OK" requires the positive check

def test_assess_requires_describes_event_and_nothing_to_trim():
    for r in (JUNK[3813], JUNK[3144], JUNK[947], JUNK[1949]):
        assert D.assess({**r}, None) is not None, r["id"]
    assert D.assess({**JUNK[9002]}, None) == "trim:postcode"
    for r in ACCURATE:
        why = D.assess({**r}, None)
        assert why in (None, "too_thin"), (r["id"], why)


def test_an_unchanged_ok_text_is_never_returned_for_junk():
    r = {**JUNK[3813], "source_id": 152}
    res = D.process_row(r, page=Page(text="ACR Convergence 2027 in San Francisco."), llm=Chat(None, None))
    assert res.action != "unchanged_ok"


def test_check_description_still_has_its_own_20_word_floor_but_the_writer_does_not():
    assert check_description("A short one.", title="x").reason == "too_thin"
    assert check_description("A short one.", title="x", min_words=1).ok


# ================================================================ calibration (lead, 2026-12-06): real rows that must pass

def test_travel_grants_are_not_travel_booking_1321():
    r = next(x for x in ACCURATE if x["id"] == 1321)
    assert de(r).ok and tr(r).text == r["description"]
    row = {"conference_name": "Spring Urology Meeting"}
    t = trim_for_publish("The Spring Urology Meeting is a biennial conference with travel grants for young investigators.", row)
    assert t.text and t.removed == []
    assert describes_event("When you book your hotel and travel for the Spring Urology Meeting you save 10% on rooms.", row).reason == "travel_booking"


@pytest.mark.parametrize("rid", [3702, 3731, 3688])
def test_overview_introduction_and_experience_rows_pass(rid):
    r = next(x for x in ACCURATE if x["id"] == rid)
    assert de(r).ok, de(r)
    assert tr(r).text == r["description"]


@pytest.mark.parametrize("kind", ["roadshow", "concert", "carol service", "festival", "open day", "grand round", "journal club",
                                  "networking evening", "drop-in", "retreat", "clinic"])
def test_more_event_kind_words(kind):
    t = f"The Spring Urology Meeting {kind} is for urologists and trainees across the region."
    assert describes_event(t, {"conference_name": "Spring Urology Meeting"}).ok, kind


# ================================================================ FV-G: social-media topics, "This is a ..." openings

FV_G_PASS = _POS["fv_g_pass"]
FV_G_FAIL = _POS["fv_g_still_fail"]


@pytest.mark.parametrize("row", FV_G_PASS, ids=lambda r: f"{r['society']}-{r['id']}")
def test_fvg_accurate_rows_that_the_positive_check_wrongly_failed_now_pass(row):
    res = de(row)
    assert res.ok, (row["id"], row["why"], res)
    assert tr(row).text == row["description"]


@pytest.mark.parametrize("row", FV_G_FAIL, ids=lambda r: f"{r['society']}-{r['id']}")
def test_fvg_rows_that_say_nothing_about_the_event_still_fail(row):
    res = de(row)
    assert not res.ok and res.reason == row["reason"], (row["id"], row["why"], res)


@pytest.mark.parametrize("text", [
    "Follow us on Twitter for the latest news. The Spring Urology Meeting is a two-day course on stone management.",
    "Join us on LinkedIn. The Spring Urology Meeting is a two-day course on stone management.",
    "Subscribe to our newsletter. The Spring Urology Meeting is a two-day course on stone management.",
    "The Spring Urology Meeting is a two-day course on stone management. Share this event on social media.",
    "The Spring Urology Meeting is a two-day course on stone management. Like us on Facebook and follow us on Instagram.",
    "The Spring Urology Meeting is a two-day course on stone management. Join us on X.",
    "The Spring Urology Meeting is a two-day course on stone management. Find us on YouTube.",
    "The Spring Urology Meeting is a two-day course on stone management. Follow @spring_uro on Twitter.",
])
def test_fvg_real_social_prompts_still_fail(text):
    res = describes_event(text, {"conference_name": "Spring Urology Meeting"})
    assert not res.ok and res.reason == "newsletter_social", (text, res)


@pytest.mark.parametrize("text", [
    "The Social Media for Doctors course covers using Twitter, LinkedIn and Instagram professionally.",
    "This workshop teaches clinicians to write about their work on social media and on LinkedIn without breaching confidentiality.",
    "The Spring Urology Meeting is a lecture on how Facebook and YouTube shape what patients believe about stone management.",
])
def test_fvg_a_course_about_social_media_passes(text):
    res = describes_event(text, {"conference_name": "Social Media for Doctors" if text.startswith("The Social") else "Spring Urology Meeting"})
    assert res.ok, (text, res)


@pytest.mark.parametrize("text,title", [
    ("This is a unique, intensive two-day surgical training course conducted using cadaveric models.", "HUCAD Advanced Course on Kidney Transplantation"),
    ("This is an intensive, hands-on, small-group training day for registrars preparing for the exam.", "Zebra Mastery"),
    ("This is the first, long-awaited and fully revised edition of the national study day for nurses.", "Zebra Mastery"),
])
def test_fvg_this_is_a_long_opening_names_the_event(text, title):
    assert describes_event(text, {"conference_name": title}).ok


def test_fvg_this_is_a_opening_needs_an_event_kind_within_ten_words():
    long_gap = "This is a very very very very very very very very very very very nice thing for doctors."
    assert not describes_event(long_gap, {"conference_name": "Zebra Mastery"}).ok
