"""Description rewrite core, round C (LLM and page mocked): ONE call returning sentences + support lines checked in
code, drafts fixed in code, honest failure codes, stricter assess(), junk never stays, make_llm settings."""
import json
import os
import re
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Optional

import pytest

import description_rewrite as D


GOOD = ("The Spring Urology Meeting gives surgeons and trainees two days of teaching on stone management, "
        "reconstructive surgery and robotic techniques. Registrars, consultants and specialist nurses join case "
        "discussions and practical workshops, with a trainee prize session and hands-on ureteroscopy teaching.")
PAGE_TEXT = ("The Spring Urology Meeting is a two day meeting for surgeons and trainees covering stone management, "
             "reconstructive surgery and robotic techniques, with case discussions and practical workshops for registrars, "
             "consultants and specialist nurses working in urology across the region.\nSessions include live case discussions, "
             "a trainee prize session and hands-on workshops on ureteroscopy.")
S1 = ("The Spring Urology Meeting gives surgeons and trainees two days of teaching on stone management, "
      "reconstructive surgery and robotic techniques.")
SUP1 = "a two day meeting for surgeons and trainees covering stone management, reconstructive surgery and robotic techniques"
S2 = ("Registrars, consultants and specialist nurses join case discussions and practical workshops, with a trainee "
      "prize session and hands-on ureteroscopy teaching.")
SUP2 = "Sessions include live case discussions, a trainee prize session and hands-on workshops on ureteroscopy"


def J(*items):
    """The model's JSON reply: items are (text, support) pairs."""
    return json.dumps({"sentences": [{"text": t, "support": s} for t, s in items]})


GOOD_JSON = J((S1, SUP1), (S2, SUP2))


def row(**kw):
    r = {"id": 1, "conference_name": "Spring Urology Meeting", "source_id": 7,
         "source_url": "https://example.org/events/spring-urology-meeting/", "description": "Informative session.",
         "start_date": "2027-03-04", "end_date": "2027-03-05", "city": "Leeds", "venue_name": "Leeds Library"}
    r.update(kw)
    return r


@dataclass
class Page:
    outcome: str = "ok"
    text: str = PAGE_TEXT
    url: Optional[str] = "https://example.org/events/spring-urology-meeting/"
    how: str = "httpx"
    detail: str = ""


class Chat:
    """Mock model: answers are reply texts, LLMReply objects (to simulate failures) or None (= empty answer)."""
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


def proc(r=None, chat=None, page=None, **kw):
    chat = chat if chat is not None else Chat(GOOD_JSON)
    res = D.process_row(r or row(), page=page or Page(), llm=chat, **kw)
    return res, chat


# ================================================================ parsing the one reply

def test_parse_plain_json():
    assert D.parse_reply(GOOD_JSON) == [(S1, SUP1), (S2, SUP2)]


def test_parse_fenced_json_and_chatter_around_it():
    raw = "Here is the description:\n```json\n" + GOOD_JSON + "\n```\nHope this helps."
    assert D.parse_reply(raw) == [(S1, SUP1), (S2, SUP2)]


def test_parse_strips_think_blocks_even_when_unopened():
    assert D.parse_reply("<think>I should write {\"sentences\": [] } first</think>" + GOOD_JSON) == [(S1, SUP1), (S2, SUP2)]
    assert D.parse_reply("reasoning without an opening tag</think>\n" + GOOD_JSON) == [(S1, SUP1), (S2, SUP2)]


def test_parse_malformed_is_none_and_truncated_reply_is_salvaged():
    assert D.parse_reply("not json at all") is None
    assert D.parse_reply("") is None and D.parse_reply(None) is None
    cut = GOOD_JSON[:GOOD_JSON.rindex('{"text"') + 60]            # second sentence cut off mid-way
    assert D.parse_reply(cut) == [(S1, SUP1)]


def test_parse_accepts_alternative_keys_and_a_bare_list():
    raw = json.dumps([{"sentence": S1, "quote": SUP1}, {"text": S2, "evidence": SUP2}])
    assert D.parse_reply(raw) == [(S1, SUP1), (S2, SUP2)]


# ================================================================ the support check (code, exact match)

def _judge(raw, r=None, page=PAGE_TEXT):
    return D.judge_reply(raw, r or row(), page)


def test_support_found_when_the_words_are_on_the_page():
    d = _judge(GOOD_JSON)
    assert d.ok and d.text == GOOD and not d.dropped and not d.fixes


def test_support_found_ignores_case_whitespace_quotes_and_dashes():
    page = "The Spring Urology Meeting is a “two-day” meeting  for surgeons\nand trainees covering stone management."
    n = D._mnorm(page)
    assert D.support_found("A TWO DAY meeting for surgeons and trainees", n)
    assert D.support_found("the 'two‑day' meeting for surgeons", D._mnorm("the ‘two-day’ meeting for surgeons"))
    assert not D.support_found("a three day meeting for surgeons", n)
    assert not D.support_found("meeting for surgeons", n)          # fewer than 4 words is never accepted
    assert D.support_found("a two day meeting ... covering stone management", n)


def test_sentence_whose_support_is_not_on_the_page_is_dropped():
    d = _judge(J((S1, "a one week residential course for surgeons in training abroad"), (S2, SUP2)))
    assert [w for _, w in d.dropped] == ["support line not found in the page text"]
    assert d.text == S2 and not d.ok                    # only one short sentence left -> will need the re-ask


def test_menu_words_not_on_the_page_cannot_support_a_claim():
    page = "Spring Urology Meeting\nHome About Contact Sponsors Programme\n" + PAGE_TEXT
    menu = "Delegates attend sessions on kidney dialysis and transplantation."
    d = _judge(J((S1, SUP1), (menu, "a trainee prize session and hands-on workshops on ureteroscopy"), (S2, SUP2)), page=page)
    assert [w for _, w in d.dropped] == ["support line does not carry the sentence's key words"]
    assert menu not in d.text


def test_names_and_numbers_must_be_on_the_page():
    inv = "The Spring Urology Meeting is organised by the Harvard Institute and attended by 500 surgeons."
    d = _judge(J((S1, SUP1), (inv, SUP1), (S2, SUP2)))
    assert len(d.dropped) == 1 and d.dropped[0][1].startswith("names / numbers not in the page text")
    assert "Harvard" not in d.text


def test_support_may_not_come_from_an_organisation_mission_line():
    page = ("Our mission is premier policy advocacy for the society and its scholarly programs.\n" + PAGE_TEXT)
    mission = "The society works on policy advocacy through its scholarly programs for members."
    d = _judge(J((S1, SUP1), (mission, "premier policy advocacy for the society and its scholarly programs"), (S2, SUP2)), page=page)
    assert any("support line not found" in w or "marketing" in w for _, w in d.dropped)
    assert "advocacy" not in d.text


def test_stored_format_statement_needs_no_support():
    assert D.stored_format_statement("The Spring Urology Meeting is an in-person event.", "in_person", "Spring Urology Meeting")
    r = row(event_format="in_person")
    d = _judge(J((S1, SUP1), ("The Spring Urology Meeting is held in person.", ""), (S2, SUP2)), r)
    assert d.ok and "held in person" in d.text


def test_sentence_contradicting_the_stored_format_is_dropped_4040():
    r = row(is_on_demand=True)
    hybrid = "The Spring Urology Meeting is a hybrid event with face-to-face sessions for registrars and consultants."
    d = _judge(J((S1, SUP1), (hybrid, SUP1), (S2, SUP2)), r)
    assert any("face-to-face" in w for _, w in d.dropped) and "hybrid" not in (d.text or "")


# ================================================================ drafts fixed in code, not rejected

@pytest.mark.parametrize("bad,why", [
    ("Registration costs £250 for members and £350 for non members.", "fee or price"),
    ("Early bird tickets are available until the end of January for delegates.", "fee or price"),
    ("Email events@urology-society.org for the full programme and abstract rules.", "contact details"),
    ("Call 0113 496 0000 or visit www.urologymeeting.org for the full programme.", "contact details"),
    ("The full programme is published at https://example.org/spring-programme online.", "link"),
    ("Register now to secure your place at the Spring Urology Meeting for trainees.", "registration / joining instructions"),
    ("Join the meeting here using the Meeting ID and passcode sent to delegates.", "registration / joining instructions"),
])
def test_fee_contact_link_and_instruction_sentences_are_dropped_and_the_rest_kept(bad, why):
    d = _judge(J((S1, SUP1), (bad, SUP1), (S2, SUP2)))
    assert d.ok and d.text == GOOD
    assert d.dropped and d.dropped[0][1] == why


@pytest.mark.parametrize("src,out", [
    ("Heart Failure 2027 is the world's leading congress for the global community of cardiologists.",
     "Heart Failure 2027 is a congress for the global community of cardiologists."),
    ("It is Europe's leading event for surgeons and trainees.", "It is an event for surgeons and trainees."),
    ("The world's largest annual conference brings experts together.", "An annual conference brings experts together."),
    ("A prestigious and renowned meeting with leading experts and cutting-edge talks.", "A meeting with experts and talks."),
    ("The cutting-edge programme covers stone surgery.", "The programme covers stone surgery."),
    ("An unmissable, must-attend event for urologists.", "An event for urologists."),
    ("Discussion of leading to better outcomes in care.", "Discussion of leading to better outcomes in care."),
    ("It covers the leading cause of kidney stones.", "It covers the leading cause of kidney stones."),
])
def test_marketing_words_are_removed_in_place_with_tidy_grammar(src, out):
    assert D.strip_marketing(src) == out


def test_marketing_word_in_a_draft_is_removed_not_rejected():
    s1 = ("The Spring Urology Meeting is the world's leading meeting for surgeons and trainees, with talks on stone "
          "management, reconstructive surgery and robotic techniques.")
    d = _judge(J((s1, SUP1), (S2, SUP2)))
    assert d.ok and "leading" not in d.text and "is a meeting for surgeons" in d.text
    assert d.fixes and "marketing" in d.fixes[0]


def test_invitation_and_mission_sentences_are_dropped():
    d = _judge(J((S1, SUP1), ("Join us for an unforgettable experience at the Spring Urology Meeting.", SUP1), (S2, SUP2)))
    assert d.ok and d.text == GOOD and d.dropped[0][1] in ("marketing / invitation wording", "registration / joining instructions")
    d = _judge(J((S1, SUP1), ("Our mission is to promote policy advocacy for urology through scholarly programs.", SUP1), (S2, SUP2)))
    assert d.ok and d.text == GOOD and d.dropped[0][1] == "marketing / invitation wording"


def test_dates_city_and_venue_in_a_draft_are_allowed_and_never_retried():
    s1 = ("The Spring Urology Meeting gives surgeons and trainees two days of teaching on stone management, "
          "reconstructive surgery and robotic techniques in Leeds in March.")
    page = PAGE_TEXT + "\nThe meeting is in Leeds in March at Leeds Library."
    res, chat = proc(chat=Chat(J((s1, SUP1), (S2, SUP2))), page=Page(text=page))
    assert res.action == "rewritten" and res.calls == 1 and "Leeds in March" in res.new_text


def test_a_draft_naming_another_edition_loses_that_sentence():
    r = {"id": 4015, "conference_name": "European Multidisciplinary Congress on Urological Cancers (EMUC28)",
         "start_date": "2028-11-09", "end_date": "2028-11-11", "source_id": 7, "city": None, "venue_name": None,
         "description": None}
    page = ("EMUC28 is the European Multidisciplinary Congress on Urological Cancers for urologists, oncologists and radiologists.\n"
            "Sessions cover prostate, bladder and kidney cancer management with case discussions and expert debates.")
    s1 = "EMUC28 brings urologists, oncologists and radiologists together to discuss urological cancers."
    s_old = "The EMUC26 congress covered prostate, bladder and kidney cancer management."
    s2 = "Sessions cover prostate, bladder and kidney cancer management, with case discussions and expert debates."
    d = D.judge_reply(J((s1, "European Multidisciplinary Congress on Urological Cancers for urologists, oncologists and radiologists"),
                        (s_old, "Sessions cover prostate, bladder and kidney cancer management"),
                        (s2, "Sessions cover prostate, bladder and kidney cancer management with case discussions and expert debates")),
                      r, page)
    assert any("edition" in w for _, w in d.dropped) and "EMUC26" not in (d.text or "")


# ================================================================ one call, re-ask only when needed

def test_good_reply_is_one_call_and_rewrites():
    res, chat = proc()
    assert res.action == "rewritten" and res.new_text == GOOD and res.calls == 1 and len(chat.prompts) == 1
    assert res.reason.startswith("rewritten_from:") and res.model == "mock/model" and res.code is None
    assert res.tokens == 150 and res.prompt_tokens == 100 and res.completion_tokens == 50


def test_no_second_call_when_the_remainder_is_long_enough():
    bad = "Registration costs £250 for members and £350 for non members."
    res, chat = proc(chat=Chat(J((S1, SUP1), (bad, SUP1), (S2, SUP2))))
    assert res.action == "rewritten" and res.calls == 1 and res.new_text == GOOD


def test_one_sentence_is_accepted_no_minimum_and_no_second_call():
    # owner update 3 (2026-12-06): no sentence-count or length limit; one sentence is fine
    long1 = ("The Spring Urology Meeting gives surgeons and trainees two days of teaching on stone management, "
             "reconstructive surgery and robotic techniques, with case discussions for registrars.")
    res, chat = proc(chat=Chat(J((long1, SUP1)), GOOD_JSON))
    assert res.action == "rewritten" and res.calls == 1 and res.new_text == long1
    short1 = "The Spring Urology Meeting gives surgeons and trainees two days of teaching on stone management."
    res, chat = proc(chat=Chat(J((short1, SUP1))))
    assert res.action == "rewritten" and res.calls == 1 and res.new_text == short1


def test_an_item_holding_two_sentences_counts_as_two():
    two = S1 + " " + "Registrars, consultants and specialist nurses join case discussions and practical workshops."
    d = _judge(J((two, SUP1)))
    assert d.ok and len(d.kept) == 2


def test_first_sentence_must_name_the_event_3446():
    unnamed = "The session presents a real-world case and reviews the guideline recommendations for surgeons and trainees."
    d = _judge(J((unnamed, SUP1), (S2, SUP2)))
    assert not d.ok and "the first sentence does not name the event" in d.issues
    res, chat = proc(chat=Chat(J((unnamed, SUP1), (S2, SUP2)), GOOD_JSON))
    assert res.calls == 2 and res.new_text == GOOD and "first sentence does not name the event" in chat.prompts[1]
    # naming the event only in the second sentence is not enough
    d = _judge(J((S2.replace("Registrars", "Registrars"), SUP2), (S1, SUP1)))
    assert not d.ok


def test_reask_only_when_the_remainder_is_too_short_and_the_second_answer_is_judged_the_same_way():
    chat = Chat(J((S1, "invented words that are not on the page at all"), ("Registration costs £250 for members.", SUP1)),
                GOOD_JSON)
    res, _ = proc(chat=chat)
    assert res.action == "rewritten" and res.calls == 2 and res.new_text == GOOD
    assert "could not be used" in chat.prompts[1] and "support line not found in the page text" in chat.prompts[1]
    assert chat.prompts[1].startswith(chat.prompts[0])
    assert len(res.checks["attempts"]) == 2 and not res.checks["attempts"][0]["ok"]


def test_second_answer_failing_too_is_rejected_by_check_and_never_a_third_call():
    chat = Chat(J((S1, "nothing on the page says this at all")), J((S2, "still nothing on the page says this")), GOOD_JSON)
    res, _ = proc(chat=chat)
    assert res.calls == 2 and len(chat.answers) == 1
    assert res.action == "left" and res.code == "rejected_by_check" and res.reason == "kept:validation_failed"
    assert res.new_text is None


def test_unreadable_reply_is_re_asked_once():
    res, chat = proc(chat=Chat("sorry, I cannot do that", GOOD_JSON))
    assert res.calls == 2 and res.action == "rewritten"
    assert "not valid JSON" in chat.prompts[1]


def test_text_copied_from_the_page_is_not_accepted():
    copy1 = ("The Spring Urology Meeting is a two day meeting for surgeons and trainees covering stone management, "
             "reconstructive surgery and robotic techniques, with case discussions and practical workshops for registrars.")
    copy2 = "Sessions include live case discussions, a trainee prize session and hands-on workshops on ureteroscopy."
    res, chat = proc(chat=Chat(J((copy1, SUP1), (copy2, SUP2)), J((copy1, SUP1), (copy2, SUP2))))
    assert res.action == "left" and res.code == "rejected_by_check"
    assert "copied from the page" in res.checks["final_issues"]


def test_event_must_be_named_and_only_three_sentences_are_kept():
    nameless = ("Surgeons and trainees spend two days on stone management, reconstructive surgery and robotic "
                "techniques with case discussions.")
    d = _judge(J((nameless, SUP1), ("Registrars, consultants and specialist nurses join case discussions and workshops.", SUP2)))
    assert any("does not mention the event" in i for i in d.issues)
    four = J((S1, SUP1), (S2, SUP2), ("Surgeons also take part in live case discussions during the day.", SUP2),
             ("Trainees can take part in the prize session and the ureteroscopy workshops.", SUP2))
    d = _judge(four)
    assert d.ok and len(d.kept) == 4 and not any("trimmed" in f for f in d.fixes)       # no sentence limit (owner update 3)


# ================================================================ failure codes

@pytest.mark.parametrize("err", ["timeout", "empty_answer", "rate_limited", "llm_error"])
def test_llm_failure_codes_are_reported_and_the_stored_text_is_kept(err):
    res, _ = proc(row(description="Informative session on urology."),
                  Chat(D.LLMReply(None, None, 0, 0, error=err)))
    assert res.action == "left" and res.code == err and res.reason == f"left:{err}" and res.new_text is None
    assert res.calls == 1


def test_a_reply_without_text_and_without_error_is_an_empty_answer():
    res, _ = proc(row(description="Informative session on urology."), Chat(D.LLMReply("", "m", 10, 0)))
    assert res.code == "empty_answer" and res.action == "left"


def test_llm_failure_on_the_reask_keeps_the_code():
    chat = Chat(J((S1, "nothing on the page says this")), D.LLMReply(None, None, 5, 0, error="timeout"))
    res, _ = proc(chat=chat)
    assert res.calls == 2 and res.code == "timeout" and res.action == "left"


@pytest.mark.parametrize("outcome,code", [("fetch_failed", "fetch_failed"), ("refused", "page_refused"),
                                          ("no_usable_text", "no_usable_text")])
def test_page_failure_codes_without_stored_text_or_with_a_bad_stored_text(outcome, code):
    res, chat = proc(row(description=None), page=Page(outcome=outcome, text="", detail="x"))
    assert res.action == "left" and res.code == code and not chat.prompts
    res, chat = proc(row(description="Informative session."), page=Page(outcome=outcome, text="", detail="x"))
    assert res.action == "left" and res.code == code and res.new_text is None      # thin text: never blanked


def test_good_stored_text_survives_an_unreadable_page():
    ok = ("The Spring Urology Meeting looks at how stone disease is diagnosed and managed, from imaging to surgery. "
          "Talks cover kidney and ureteric stones, robotic approaches and reconstruction, and the programme includes "
          "case discussions for registrars, consultants and nurses.")
    for outcome in ("fetch_failed", "refused", "no_usable_text"):
        res, chat = proc(row(description=ok), page=Page(outcome=outcome, text=""))
        assert res.action == "unchanged_ok" and not chat.prompts, outcome


def test_process_row_never_fetches_when_the_page_is_given_and_falls_back_to_the_getter():
    def boom(*a, **k):
        raise AssertionError("fetched")
    res = D.process_row(row(), page=Page(), llm=Chat(GOOD_JSON), page_getter=boom)
    assert res.action == "rewritten"
    res = D.process_row(row(), llm=Chat(GOOD_JSON), page_getter=lambda r, **k: Page())
    assert res.action == "rewritten"


def test_process_row_never_raises():
    res = D.process_row(row(), page=Page(), llm=lambda p: 1 / 0)
    assert res.action == "left" and res.code == "llm_error"


# ================================================================ assess(): the stored text may stay?

OK_TEXT = ("The Spring Urology Meeting looks at how stone disease is diagnosed and managed, from imaging to surgery. "
           "Talks cover kidney and ureteric stones, robotic approaches and reconstruction, and the programme includes "
           "case discussions for registrars, consultants and nurses.")


def test_good_text_stays_with_zero_calls_and_force_asks_once():
    r = row(description=OK_TEXT)
    assert D.assess(r, PAGE_TEXT) is None
    res, chat = proc(r)
    assert res.action == "unchanged_ok" and not chat.prompts and res.calls == 0
    res, chat = proc(r, force=True)
    assert res.action == "rewritten" and res.calls == 1 and res.reason == "rewritten_from:page_changed"


def test_dates_city_and_venue_in_a_stored_text_are_not_a_reason():
    t = ("The Spring Urology Meeting runs on 4 and 5 March 2027 at Leeds Library in Leeds, with talks on stone management, "
         "robotic techniques and reconstruction for registrars, consultants and specialist nurses across the region.")
    assert D.assess(row(description=t), None) is None


def test_assess_reasons_in_order():
    assert D.assess(row(description=""), None) == "missing"
    assert D.assess(row(description="Informative session."), None) == "too_thin"
    assert D.assess(row(description="Registration costs £250 for the Spring Urology Meeting, with talks on stone surgery "
                                    "and robotics for registrars, consultants and nurses working across the region."), None) in (
        "contains_logistics", "fees_admin")
    copied = ("The Spring Urology Meeting is a two day meeting for surgeons and trainees covering stone management, "
              "reconstructive surgery and robotic techniques, with case discussions and practical workshops for registrars, "
              "consultants and specialist nurses working in urology across the region. Sessions include live case "
              "discussions, a trainee prize session and hands-on workshops on ureteroscopy.")
    assert D.assess(row(description=copied), PAGE_TEXT) == "copied_from_page"
    assert D.assess(row(description=copied), None) is None


_FX = os.path.join(os.path.dirname(__file__), "test_fixtures", "descriptions", "round_c_rows.json")
RC = {r["id"]: r for r in json.load(open(_FX, encoding="utf-8"))}


@pytest.mark.parametrize("rid,reason", [
    (3446, "not_about_event"),       # ESMO: opens mid-programme, never introduces the event
    (3016, "not_about_event"),       # ESMO
    (3031, "logistics_text"),        # DDW: app / CME logistics
    (3008, "about_organisation"),    # ESR text on the ECR 2027 row
    (3149, "about_organisation"),    # ASN mission statement
    (848, "wrong_edition"),          # ASCO: #ASCO25 on a 2027 row -> needs a rewrite, but see the hard-junk test
    (2990, "junk_markup"),           # PAS cookie / consent widget
    (1706, "junk_markup"),           # RCR joining instructions
    (1707, "junk_markup"),
    (1096, "junk_markup"),           # SABCS menu headings
])
def test_assess_on_every_named_row(rid, reason):
    assert D.assess(RC[rid], None) == reason


@pytest.mark.parametrize("rid", [2990, 1706, 1707, 1096])
def test_hard_junk_rows(rid):
    assert D.is_hard_junk(RC[rid]["description"], RC[rid])


@pytest.mark.parametrize("rid", [848, 3446, 3016, 3031, 3008, 3149])
def test_accurate_but_poor_text_is_not_hard_junk(rid):
    assert not D.is_hard_junk(RC[rid]["description"], RC[rid])


def test_copied_text_that_does_not_introduce_the_event_is_rewritten_with_the_page_3016():
    r = RC[3016]
    page = r["description"] + "\nESMO Therapeutic Landscapes Webinar: Non-Pharmacological Interventions in Oncology Care 2027"
    assert D.assess(r, page) in ("copied_from_page", "not_about_event")


def test_not_about_event_is_not_triggered_by_a_normal_first_sentence():
    for t in ("This one-day course introduces surgical trainees to laparoscopic suturing and safe entry, using supervised simulation "
              "practice, short talks and structured feedback from consultant faculty.",
              "A case-based course for respiratory registrars and consultants, using interactive discussion of difficult diagnoses, "
              "interstitial lung disease and sleep medicine to sharpen clinical reasoning.",
              "The Spring Urology Meeting looks at stone disease from imaging to surgery, with talks and case discussions for "
              "registrars, consultants and nurses working across the region."):
        assert D.assess(row(conference_name="Laparoscopic suturing course", description=t), None) is None, t


# ================================================================ junk never stays; accurate text is never wrongly blanked

def test_junk_rows_are_blanked_when_the_ai_fails():
    for rid in (2990, 1706, 1096):
        r = RC[rid]
        res, _ = proc(r, Chat(D.LLMReply(None, None, 0, 0, error="timeout")))
        assert res.action == "blank" and res.code == "timeout" and res.reason.startswith(
            ("blank:hard_junk:", "blank:old_not_description:")), rid
        res, _ = proc(r, Chat("garbage", "still garbage"))
        assert res.action == "blank" and res.code == "rejected_by_check", rid
        res, _ = proc(r, page=Page(outcome="refused", text="", detail="x"))
        assert res.action == "blank" and res.code == "page_refused", rid


def test_junk_row_is_replaced_when_the_ai_succeeds():
    res, _ = proc(row(description=RC[1706]["description"]))
    assert res.action == "rewritten" and res.new_text == GOOD


def test_asco_848_is_never_blanked_on_an_unreadable_page_or_a_failed_call():
    r = RC[848]
    for outcome in ("fetch_failed", "refused", "no_usable_text"):
        res, chat = proc(r, page=Page(outcome=outcome, text=""))
        assert res.action == "left" and res.new_text is None and not chat.prompts, outcome
    res, _ = proc(r, Chat(D.LLMReply(None, None, 0, 0, error="timeout")))
    assert res.action == "left"
    res, _ = proc(r, Chat("garbage", "garbage"))
    assert res.action == "left" and res.code == "rejected_by_check"


def test_fee_and_email_text_is_junk_even_on_a_page_we_cannot_read():
    for t in ("Email jane@example.org about fees of £50 for the Spring Urology Meeting today.",
              "Our site is undergoing a system upgrade; a password update is needed for the annual meeting pages today."):
        res, _ = proc(row(description=t), page=Page(outcome="fetch_failed", text=""))
        assert res.action == "blank" and res.code == "fetch_failed"


def test_non_junk_poor_text_is_kept_when_the_ai_fails():
    res, _ = proc(row(description="Spring Urology Meeting: a urology meeting listed in the events calendar."), Chat("x", "y"))
    assert res.action == "left" and res.reason == "kept:validation_failed"


# ================================================================ make_llm: model settings, chain walk, honest errors

class _Status(Exception):
    def __init__(self, status, msg="x"):
        super().__init__(f"Error code: {status} - {msg}")
        self.status_code = status


def _resp(content, model="m", finish="stop", pt=11, ct=7):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content), finish_reason=finish)],
                           usage=SimpleNamespace(prompt_tokens=pt, completion_tokens=ct), model=model)


class FakeClient:
    """script: {model: [outcome, ...]} - an outcome is an Exception to raise or a response to return."""
    def __init__(self, script):
        self.script, self.calls = script, []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        out = self.script[kw["model"]].pop(0)
        if isinstance(out, BaseException):
            raise out
        return out


@pytest.fixture
def llm_env(monkeypatch):
    sleeps = []
    monkeypatch.setattr(D, "_sleep", lambda s: sleeps.append(s))
    monkeypatch.delenv("DESCRIPTION_MODEL_CHAIN", raising=False)

    def build(script, chain=None):
        fc = FakeClient(script)
        monkeypatch.setattr(D, "_new_client", lambda: fc)
        return D.make_llm(chain=chain), fc, sleeps
    return build


A, B = D.DESCRIPTION_CHAIN


def test_chain_constants_and_the_1t_model_is_never_used(monkeypatch):
    assert D.DESCRIPTION_CHAIN == ("nvidia/nemotron-3.5-lightning-30b-a3b", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning")
    assert D.FAILURE_CODES == ("timeout", "empty_answer", "rate_limited", "llm_error", "rejected_by_check",
                               "fetch_failed", "page_refused", "no_usable_text", "old_not_description")
    monkeypatch.setenv("DESCRIPTION_MODEL_CHAIN", "a/one, mistralai/mistral-large-4-1t-a52b ,b/two")
    assert D.description_chain() == ("a/one", "b/two")
    monkeypatch.setenv("DESCRIPTION_MODEL_CHAIN", "mistralai/mistral-large-4-1t-a52b")
    assert D.description_chain() == D.DESCRIPTION_CHAIN
    monkeypatch.delenv("DESCRIPTION_MODEL_CHAIN")
    assert D.description_chain(["x/y"]) == ("x/y",)


def test_every_request_carries_the_thinking_off_flag_low_temperature_and_a_fixed_length(llm_env):
    call, fc, _ = llm_env({A: [_resp("hello", model=A)]})
    r = call("prompt")
    assert r.text == "hello" and r.model == A and r.prompt_tokens == 11 and r.completion_tokens == 7 and r.error is None
    kw = fc.calls[0]
    assert kw["extra_body"] == {"chat_template_kwargs": {"enable_thinking": False}}
    assert kw["temperature"] == 0.1 and kw["max_tokens"] == 700 and kw["model"] == A


def test_404_and_410_go_to_the_next_model_with_the_flag(llm_env):
    for st in (404, 410):
        call, fc, _ = llm_env({A: [_Status(st)], B: [_resp("from b", model=B)]})
        r = call("p")
        assert r.text == "from b" and r.model == B
        assert [c["model"] for c in fc.calls] == [A, B]
        assert all(c["extra_body"]["chat_template_kwargs"]["enable_thinking"] is False for c in fc.calls)


def test_timeout_goes_to_the_next_model_and_all_timeouts_report_timeout(llm_env):
    call, fc, _ = llm_env({A: [TimeoutError("hard cap")], B: [_resp("ok", model=B)]})
    assert call("p").text == "ok"
    call, fc, _ = llm_env({A: [TimeoutError("x")], B: [TimeoutError("y")]})
    r = call("p")
    assert r.text is None and r.error == "timeout"


def test_empty_answer_including_a_length_stop_goes_to_the_next_model_never_without_the_flag(llm_env):
    call, fc, _ = llm_env({A: [_resp("", finish="length", ct=700)], B: [_resp("ok", model=B)]})
    r = call("p")
    assert r.text == "ok" and r.model == B and r.completion_tokens == 707       # tokens of every attempt are counted
    assert len(fc.calls) == 2 and all("extra_body" in c for c in fc.calls)
    call, fc, _ = llm_env({A: [_resp("   ")], B: [_resp(None)]})
    r = call("p")
    assert r.text is None and r.error == "empty_answer" and len(fc.calls) == 2


def test_rate_limit_backs_off_5_then_15_seconds_on_the_same_model_then_moves_on(llm_env):
    call, fc, sleeps = llm_env({A: [_Status(429), _Status(429), _Status(429)], B: [_resp("ok", model=B)]})
    r = call("p")
    assert r.text == "ok" and sleeps == [5.0, 15.0]
    assert [c["model"] for c in fc.calls] == [A, A, A, B]
    call, fc, sleeps = llm_env({A: [_Status(429), _resp("recovered", model=A)]})
    sleeps.clear()
    assert call("p").text == "recovered" and sleeps == [5.0]
    call, fc, sleeps = llm_env({A: [_Status(429)] * 3, B: [_Status(429)] * 3})
    r = call("p")
    assert r.text is None and r.error == "rate_limited"


def test_other_errors_are_llm_error_and_the_chain_is_walked(llm_env):
    call, fc, _ = llm_env({A: [_Status(500)], B: [RuntimeError("boom")]})
    r = call("p")
    assert r.text is None and r.error == "llm_error" and len(fc.calls) == 2


def test_make_llm_serves_six_threads(llm_env):
    from concurrent.futures import ThreadPoolExecutor
    call, fc, _ = llm_env({A: [_resp(f"r{i}", model=A) for i in range(12)]})
    with ThreadPoolExecutor(6) as ex:
        out = list(ex.map(call, [f"p{i}" for i in range(12)]))
    assert sorted(o.text for o in out) == sorted(f"r{i}" for i in range(12)) and all(o.error is None for o in out)


# ================================================================ kept helpers (grounding, places, contradictions)

def test_grounding_invented_organisation_rejected_paraphrase_passes():
    src = "The Spring Urology Meeting is a meeting for surgeons covering stone management, run by the Leeds Urology Society."
    para = ("The Spring Urology Meeting gathers surgeons to discuss how kidney stones are treated, "
            "organised by the Leeds Urology Society.")
    assert D.ungrounded_terms(para, src, "Spring Urology Meeting") == []
    inv = "The Spring Urology Meeting is organised by the Harvard Institute and attended by 500 surgeons."
    bad = D.ungrounded_terms(inv, src, "Spring Urology Meeting")
    assert "Harvard" in bad and "Institute" in bad and "500" in bad


def test_grounding_numbers_acronyms_and_number_words():
    src = "Two days of talks on ERCP and EUS for gastroenterologists."
    assert D.ungrounded_terms("A 2 day programme on ERCP and EUS.", src) == []
    assert D.ungrounded_terms("A programme on ERCP and PEG.", src) == ["PEG"]
    assert D.ungrounded_terms("lower case paraphrase only mentions sessions", src) == []


def test_validate_is_lenient_on_dates_and_places_but_keeps_the_edition_and_format_rules():
    t = ("The Spring Urology Meeting runs on 4 and 5 March 2027 at Leeds Library in Leeds, with talks on stone management "
         "and robotic techniques for registrars, consultants and specialist nurses across the region.")
    assert D.validate(t, row()) == []
    assert any("not in the page text" in i and "Clinic" in i
               for i in D.validate(GOOD.replace("Registrars,", "Mayo Clinic registrars,"), row(), source=PAGE_TEXT))
    face = ("The annual Spring Urology Meeting gives surgeons keynote talks on stone management and robotic techniques. "
            "It runs as a hybrid event with face-to-face sessions and online access to the recordings for registrars.")
    assert any("face-to-face" in i for i in D.validate(face, row(is_on_demand=True)))
    assert not any("face-to-face" in i for i in D.validate(face, row(event_format="hybrid")))
    only = GOOD.replace("hands-on ureteroscopy teaching", "teaching delivered entirely online")
    assert any("online only" in i for i in D.validate(only, row(event_format="in_person")))


def test_foreign_places_helper_still_ignores_titles_and_organisers():
    assert D.foreign_places("Run by the Royal College of Surgeons of Edinburgh.", "Hernia Course") == []
    assert D.foreign_places("Leeds Hernia Day covers repair of hernias in adults.", "Leeds Hernia Day") == []
    t = "The Glasgow Oral Surgery Symposium brings together oral surgeons to discuss current practice and research."
    assert D.foreign_places(t, "Glasgow Oral Surgery Symposium") == []


def test_copy_helpers():
    assert D.copy_ratio(PAGE_TEXT.replace("\n", " "), PAGE_TEXT) > D.COPY_THRESHOLD
    assert D.copy_ratio(GOOD, PAGE_TEXT) == 0.0
    n = D.COPY_RUN_WORDS
    assert len(PAGE_TEXT.split()) > n
    assert D.shared_run("x " + " ".join(PAGE_TEXT.split()[:n + 1]) + " y", PAGE_TEXT)
    assert not D.shared_run("x " + " ".join(PAGE_TEXT.split()[:n - 1]) + " y", PAGE_TEXT)
    assert not D.shared_run(GOOD, PAGE_TEXT)


# ================================================================ tool compatibility (shims)

def _tool():
    import importlib, sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "tools"))
    return importlib.import_module("rewrite_descriptions")


def test_tool_selection_ids_plus_random_and_dry_run_default():
    T = _tool()
    rows = [{"id": i, "source_id": 1} for i in range(40)]
    sel = T.select_rows(rows, {2, 3}, None, 10)
    assert {2, 3} <= {r["id"] for r in sel} and len(sel) == 12
    assert T.select_rows(rows, {2, 3}, None, 10) == sel               # seeded: repeatable
    import inspect
    assert "--apply" in inspect.getsource(T.main) and "store_true" in inspect.getsource(T.main)


def test_tool_apply_uses_write_with_backup_and_only_for_rewrite_or_blank(monkeypatch):
    import sys, types
    calls = []
    mod = types.ModuleType("description_backup")
    mod.write_with_backup = lambda client, cid, **kw: calls.append((cid, kw)) or True
    monkeypatch.setitem(sys.modules, "description_backup", mod)
    T = _tool()
    r = row()
    res, _ = proc()
    assert T.apply_one(None, r, res, "run-1") == "rewritten"
    cid, kw = calls[0]
    assert cid == 1 and kw["old_text"] == r["description"] and kw["new_text"] == GOOD and kw["run_id"] == "run-1"
    assert kw["reason"].startswith("rewritten_from:")
    left = D.RewriteResult("left", None, "left:fetch_failed")
    ok = D.RewriteResult("unchanged_ok", None, "already_ok")
    assert T.apply_one(None, r, left, "run-1") == "left" and T.apply_one(None, r, ok, "run-1") == "left"
    assert len(calls) == 1
    blank = D.RewriteResult("blank", None, "blank:hard_junk:fetch_failed")
    assert T.apply_one(None, r, blank, "run-1") == "blanked" and calls[1][1]["new_text"] is None


def test_result_log_fields_carry_the_failure_code():
    res, _ = proc(row(description="Informative session on urology."), Chat(D.LLMReply(None, None, 0, 0, error="timeout")))
    assert res.log_fields(1)["code"] == "timeout" and res.log_fields(1)["calls"] == 1


# ================================================================ FV-A H3: every content word of a sentence must be on the page

H3_PAGE = ("Airway Update Day\nA one-day programme for anaesthetists and intensive care trainees. The day covers airway "
           "management in the emergency setting, front-of-neck access, and difficult airway decision making, with "
           "simulation scenarios led by consultants.")
H3_ROW = {"id": 9, "conference_name": "Airway Update Day", "source_id": 7, "description": None,
          "source_url": "https://example.org/airway", "start_date": "2027-03-04", "end_date": "2027-03-04"}
H3_S1 = "The Airway Update Day gives anaesthetists and intensive care trainees a day of teaching sponsored by industry partners."
H3_S1_SUP = "a one-day programme for anaesthetists and intensive care trainees"
H3_S2 = "It looks at airway management in emergencies and front of neck access, with extra sessions on paediatric sedation."
H3_S2_SUP = "covers airway management in the emergency setting, front-of-neck access"
H3_GOOD1 = "The Airway Update Day gives anaesthetists and intensive care trainees a day of teaching on airway management."
H3_GOOD2 = ("It covers airway management in emergencies and front of neck access, with simulation scenarios led by "
            "consultants.")


def test_h3_invented_lower_case_claims_are_dropped_and_reported():
    d = D.judge_reply(J((H3_S1, H3_S1_SUP), (H3_S2, H3_S2_SUP), (H3_GOOD2, H3_S2_SUP)), H3_ROW, H3_PAGE)
    assert [s for s, _ in d.dropped] == [H3_S1, H3_S2]
    assert "sponsored" in d.dropped[0][1] and "paediatric" in d.dropped[1][1]
    assert H3_S1 not in (d.text or "") and "sedation" not in (d.text or "")
    d = D.judge_reply(J((H3_S1, H3_S1_SUP), (H3_S2, H3_S2_SUP)), H3_ROW, H3_PAGE)
    assert d.dropped and not d.ok and not d.kept


def test_h3_real_paraphrases_still_pass_stem_match_and_framing_words():
    d = D.judge_reply(J((H3_GOOD1, H3_S1_SUP), (H3_GOOD2, H3_S2_SUP)), H3_ROW, H3_PAGE)
    assert d.ok and not d.dropped, d.dropped
    assert D.unsupported_content_words("It looks at airway management in emergencies and front of neck access.",
                                       H3_PAGE, "Airway Update Day") == []          # emergencies ~ emergency


def test_h3_unsupported_content_words_helper():
    f = D.unsupported_content_words
    assert f("Delegates explore paediatric sedation.", H3_PAGE, "Airway Update Day") == ["paediatric", "sedation"]
    assert f("The programme covers airway management.", H3_PAGE, "Airway Update Day") == []
    # the event's own title words, month names and the row's city are never "unsupported"
    assert f("Airway Update Day in Leeds in March.", "unrelated page text about nothing", "Airway Update Day",
             extra=["Leeds"]) == []


def test_h3_the_style_examples_of_the_prompt_all_pass_the_strict_rule():
    """The four few-shot examples shown to the model are themselves 'real paraphrase' outputs: they must pass."""
    blocks = re.findall(r"PAGE TEXT: (.*?)\nREPLY: (\{.*?\})\n", D._EXAMPLES, re.S)
    assert len(blocks) == 4
    titles = ["Northern Renal Study Day", "Harbour Dermatology Congress", "Practical Sepsis Recognition",
              "Basic Ultrasound Skills Course"]
    for (page, reply), t in zip(blocks, titles):
        # FV-F: places fail closed; the Harbour example names Plymouth, which is that example row's stored city
        row = {"id": 1, "conference_name": t, "source_id": 1, "city": "Plymouth" if "Harbour" in t else None}
        d = D.judge_reply(reply, row, page)
        assert not d.dropped, (t, d.dropped)


def test_h3_abstract_framing_nouns_do_not_cost_a_supported_sentence_4399_live_check():
    page = "Critical Care Outreach and point-of-care ultrasound are covered in the session on deteriorating patients."
    assert D.unsupported_content_words("It explores the role of Critical Care Outreach and point-of-care ultrasound in "
                                       "deteriorating patients.", page, "SAM Educational Evening") == []
    assert D.unsupported_content_words("It explores the role of paediatric sedation.", page, "SAM Educational Evening") \
        == ["paediatric", "sedation"]


# ================================================================ FV-E1 finding 2: a rewrite identical to the stored text
def test_e1_rewrite_identical_to_the_stored_description_is_unchanged_ok_not_a_failed_write():
    stored = " ".join(S1.split()) + " " + S2
    for old in (stored, stored.replace(". ", ".  ").replace(" and ", " and\n") + "  ", " " + stored):     # whitespace-only differences
        res, chat = proc(row(description=old), force=True)
        assert res.action == "unchanged_ok" and res.new_text is None, (res.action, res.reason)
        assert res.calls == 1 and res.tokens > 0                    # the call was made and is accounted
        assert res.reason.startswith("already_ok") and res.code in (None, "")


def test_e1_a_rewrite_that_differs_is_still_rewritten():
    res, _ = proc(row(description="Informative session."))
    assert res.action == "rewritten" and res.new_text
    res2, _ = proc(row(description=GOOD.replace("two days", "three days")), force=True)
    assert res2.action == "rewritten" and res2.new_text and "two days" in res2.new_text
