"""Description rewrite core (LLM and page mocked): selection, format, claim support, blank rules."""
import json
from dataclasses import dataclass
from typing import Optional

import pytest

import description_rewrite as D


GOOD = ("The Spring Urology Meeting brings together surgeons and trainees for talks on stone management, "
        "reconstructive surgery and robotic techniques. It is aimed at urology consultants, registrars and "
        "specialist nurses, and includes case discussions, a trainee prize session and hands-on workshop sessions.")
PAGE = """<html><head><title>Spring Urology Meeting</title></head><body>
<nav><a>Home</a><a>Login</a></nav><main><h1>Spring Urology Meeting</h1>
<p>The Spring Urology Meeting is a two day meeting for surgeons and trainees covering stone management,
reconstructive surgery and robotic techniques, with case discussions and practical workshops for registrars,
consultants and specialist nurses working in urology across the region.</p>
<p>Sessions include live case discussions, a trainee prize session and hands-on workshops on ureteroscopy.</p>
</main><footer>Privacy Terms Cookies</footer></body></html>"""


def row(**kw):
    r = {"id": 1, "conference_name": "Spring Urology Meeting", "source_id": 7,
         "source_url": "https://example.org/events/spring-urology-meeting/", "description": "Informative session.",
         "start_date": "2027-03-04", "end_date": "2027-03-05", "city": "Leeds", "venue_name": "Leeds Library"}
    r.update(kw)
    return r


class LLM:
    def __init__(self, *answers):
        self.answers, self.prompts = list(answers), []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        a = self.answers.pop(0) if self.answers else None
        return D.LLMReply(a, "mock/model", 100, 50)



PAGE_TEXT = ("The Spring Urology Meeting is a two day meeting for surgeons and trainees covering stone management, "
  "reconstructive surgery and robotic techniques, with case discussions and practical workshops for registrars, "
  "consultants and specialist nurses working in urology across the region.\nSessions include live case discussions, "
  "a trainee prize session and hands-on workshops on ureteroscopy.")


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


def test_validate_uses_the_grounding_rule():
    issues = D.validate(GOOD.replace("urology consultants", "Mayo Clinic consultants"), row(), source=PAGE)
    assert any("not in the page text" in i and "Mayo" in i for i in issues)
    assert D.validate(GOOD, row(), source=PAGE_TEXT) == []


# ---------------------------------------------------------------- sentence-overlap grounding

STUB = ("LPCCC - Localised Prostate Cancer Consensus Conference 28 April, 2027 Convention Centre Palazzo dei "
        "Congressi Piazza Indipendenza 4, 6900 Lugano")
PILM = ("The 11th PILM meeting is an international workshop focused on PET imaging in lymphoma and myeloma. It brings "
        "together specialists to discuss recent advances and clinical applications in these haematological malignancies. "
        "The event provides a forum for sharing research and clinical experience in the field.")
PILM_PAGE = ("11th PILM meeting - international workshop on PET in lymphoma and myeloma (PILM 2027) 12 May, 2027 "
             "Convention Centre Lugano")

RCR_PAGE = """FRCR 2B (Radiology) Exam Preparation Course: Tips & Techniques (March 2027)
Our online course is designed for candidates preparing for the FRCR Part 2B (CR2B) clinical radiology exam who want to enter their assessment with confidence.
The course explores the non-clinical techniques that support strong exam performance. You'll receive overviews of:
The reporting and oral components of the exam from CR2B examiners
Special interest-based top tips from consultant radiologists
Insights from recent successful candidates
Approaches to maintaining focus and resilience under exam pressure"""
RCR_NEW = ("The FRCR 2B (Radiology) Exam Preparation Course: Tips & Techniques is a live online event designed for "
           "candidates preparing for the FRCR Part 2B clinical radiology exam. It explores non-clinical techniques to "
           "support strong exam performance, covering the reporting and oral components from examiners, special "
           "interest top tips, and insights from recent successful candidates.")
SAM_PAGE = ("Society for Acute Medicine Ultrasound Course\nDate: Wednesday 5 May 2027\nVenue: Titanic Hotel Liverpool\n"
            "This hands-on course is focused on mandatory competencies for the new curriculum: Thoracic, Abdo/Renal, "
            "DVT/Peripheral Vascular Access.\n*Please note the course is half a day and will run twice on the day. "
            "Places are limited on each course (max 24 per course).")
SAM_NEW = ("The Society for Acute Medicine Ultrasound Course is a hands-on training event focused on mandatory "
           "competencies for the new curriculum, including Thoracic, Abdo/Renal, and DVT/Peripheral Vascular Access. "
           "The course runs twice on the day, with limited places available per session.")


def test_title_date_venue_page_filler_fails_the_sentence_rule():
    bad = D.unsupported_sentences(PILM, PILM_PAGE, "11th PILM meeting - international workshop on PET in lymphoma and myeloma (PILM 2027)")
    assert len(bad) >= 2
    issues = D.validate(PILM, row(conference_name="11th PILM meeting - international workshop on PET in lymphoma and myeloma (PILM 2027)",
                                  city=None, venue_name=None), source=PILM_PAGE)
    assert any("not supported by the page" in i for i in issues)


def test_generic_networking_sentence_fails_when_page_lacks_it():
    page = SAM_PAGE
    t = "The Society for Acute Medicine Ultrasound Course offers presentations, discussions and networking opportunities."
    assert D.unsupported_sentences(t, page, "SAM Ultrasound Course, 5 May 2027, Liverpool")


def test_real_supported_texts_still_pass():
    assert D.unsupported_sentences(RCR_NEW, RCR_PAGE, "FRCR 2B (Radiology) Exam Preparation Course: Tips & Techniques (March 2027)") == []
    assert D.unsupported_sentences(SAM_NEW, SAM_PAGE, "SAM Ultrasound Course, 5 May 2027, Liverpool") == []
    assert D.unsupported_sentences(GOOD, PAGE_TEXT, "Spring Urology Meeting") == []


def test_event_name_words_from_the_page_heading_do_not_count_as_support():
    page = ("31/03/2027 - 03/04/2027 @ All Day - 25th European Congress of Internal Medicine, ECIM 2027 Venue: Paris\n"
            "25th European Congress of Internal Medicine, ECIM 2027\nVenue: Paris, France\n"
            "Key dates: Early bird registration is until 31 January 2027, abstract submission has closed.")
    t = ("The 25th European Congress of Internal Medicine, ECIM 2027, is a gathering for internal medicine specialists. "
         "The event features presentations, discussions and networking opportunities.")
    assert len(D.unsupported_sentences(t, page, "ECIM 2027, 31 March – 3 April 2027, Paris")) == 2



def test_output_naming_a_place_not_in_title_or_organiser_fails_validation_4040():
    row = {"id": 4040, "conference_name": "EMSAS Conference 2026", "city": None, "venue_name": None}
    bad = ("The annual EMSAS Conference gives SAS grade clinicians keynote talks and CPD focussed sessions to refresh "
           "their knowledge. It runs as a hybrid event with face-to-face components in Bristol and online access to the content.")
    issues = D.validate(bad, row)
    assert any("Bristol" in i for i in issues), issues
    good = ("The annual EMSAS Conference gives SAS grade clinicians keynote talks and CPD focussed sessions to refresh "
            "their knowledge, with updates from the EMSAS executive committee. Content can be watched online at your convenience.")
    assert not any("place" in i for i in D.validate(good, row))
    # a place in the title or an organiser's name is not a venue mention
    assert D.foreign_places("Run by the Royal College of Surgeons of Edinburgh.", "Hernia Course") == []
    assert D.foreign_places("Leeds Hernia Day covers repair of hernias in adults.", "Leeds Hernia Day") == []


# ---------------------------------------------------------------- process_row (page + LLM mocked)

@dataclass
class Page:
    outcome: str = "ok"
    text: str = PAGE_TEXT
    url: Optional[str] = "https://example.org/events/spring-urology-meeting/"
    how: str = "httpx"
    detail: str = ""


QUOTE = "Spring Urology Meeting is a two day meeting for surgeons and trainees covering stone management"
OK_CLAIMS = json.dumps({"claims": [{"claim": "it covers stone management", "supported": True, "quote": QUOTE}]})


class Chat:
    """Mock model: rewrite prompts and claim-check prompts are answered from separate queues."""
    def __init__(self, rewrites=(GOOD,), claims=(OK_CLAIMS,)):
        self.rewrites, self.claims, self.prompts = list(rewrites), list(claims), []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        q = self.claims if "fact-checking" in prompt else self.rewrites
        a = q.pop(0) if q else None
        return D.LLMReply(a, "mock/model", 100, 50)


def proc(r=None, chat=None, page=None):
    chat = chat if chat is not None else Chat()
    res = D.process_row(r or row(), source={"id": 7}, llm=chat, page_getter=lambda *a, **k: page or Page())
    return res, chat


def test_rewrite_failing_description_ok_path():
    res, chat = proc()
    assert res.action == "rewritten" and res.new_text == GOOD
    assert res.reason.startswith("rewritten_from:") and res.model == "mock/model"
    assert res.tokens == 300 and chat.prompts[0].count("Do NOT mention dates") == 1   # rewrite + claim check


def test_ok_description_untouched():
    ok = ("The Spring Urology Meeting looks at how stone disease is diagnosed and managed, from imaging to surgery. "
          "Talks cover kidney and ureteric stones, robotic approaches and reconstruction, and the programme includes "
          "case discussions for registrars, consultants and nurses.")
    res, chat = proc(row(description=ok))
    assert res.action == "unchanged_ok" and res.new_text is None and not chat.prompts


def test_copied_description_is_rewritten_rule_2579():
    copied = ("The Spring Urology Meeting is a two day meeting for surgeons and trainees covering stone management, "
              "reconstructive surgery and robotic techniques, with case discussions and practical workshops for "
              "registrars, consultants and specialist nurses working in urology across the region. "
              "Sessions include live case discussions, a trainee prize session and hands-on workshops on ureteroscopy.")
    assert D.copy_ratio(copied, PAGE_TEXT) > D.COPY_THRESHOLD
    res, _ = proc(row(description=copied))
    assert res.action == "rewritten" and res.new_text == GOOD


def test_thin_and_logistics_texts_are_rewritten():
    for old in ("Informative session on urology.",
                "The Spring Urology Meeting is on 4 March 2027 at Leeds Library, fees from 100 pounds, a fine day for surgeons."):
        res, _ = proc(row(description=old))
        assert res.action == "rewritten", old


@pytest.mark.parametrize("junk", [
    "Travel reimbursement: standard class rail £45.00 mileage 45p per mile hotel £120 subsistence £25 per night receipts required.",
    "Contact jane.doe@nhs.net or john.smith@gmail.com for the Spring Urology Meeting programme and queries today.",
    "The Spring Urology Meeting costs £250 for members and £350 for non members with early bird price available now.",
])
def test_junk_is_never_kept(junk):
    bad = Chat(rewrites=("Too short.", "Too short."))
    res, _ = proc(row(description=junk), bad)
    assert res.action == "blank" and res.reason == "blank:junk_unfixable"


def test_non_junk_old_text_kept_when_two_attempts_fail():
    res, chat = proc(row(description="Informative session on urology."), Chat(rewrites=("Too short.", "Too short.")))
    assert res.action == "left" and res.reason == "kept:validation_failed" and res.new_text is None


def test_blank_only_when_page_has_no_usable_text():
    res, chat = proc(row(), page=Page(outcome="no_usable_text", text="", detail="title_only"))
    assert res.action == "blank" and res.reason == "blank:no_usable_text:title_only" and not chat.prompts
    for out in ("fetch_failed", "refused"):
        res, chat = proc(row(), page=Page(outcome=out, text="", detail="x"))
        assert res.action == "left" and res.reason == f"left:{out}" and not chat.prompts


def test_passing_description_survives_a_failed_page_fetch():
    ok = ("The Spring Urology Meeting looks at how stone disease is diagnosed and managed, from imaging to surgery. "
          "Talks cover kidney and ureteric stones, robotic approaches and reconstruction, and the programme includes "
          "case discussions for registrars, consultants and nurses.")
    res, _ = proc(row(description=ok), page=Page(outcome="fetch_failed", text=""))
    assert res.action == "unchanged_ok"


def test_llm_down_leaves_row():
    res, _ = proc(chat=Chat(rewrites=()))
    assert res.action == "left" and res.reason == "left:llm_failed"


# ---- claim support

def test_claim_check_rejection_then_retry_with_issue_fed_back():
    bad_claims = json.dumps({"claims": [
        {"claim": "it is run by the Royal Society", "supported": False, "quote": ""},
        {"claim": "stone management", "supported": True, "quote": QUOTE}]})
    chat = Chat(rewrites=(GOOD, GOOD), claims=(bad_claims, OK_CLAIMS))
    res, _ = proc(chat=chat)
    assert res.action == "rewritten" and res.calls == 4
    retry = [p for p in chat.prompts if "was rejected" in p]
    assert retry and "unsupported claim: it is run by the Royal Society" in retry[0]


def test_claim_check_rejecting_twice_never_writes():
    bad = json.dumps({"claims": [{"claim": "invented", "supported": False, "quote": ""}]})
    res, _ = proc(chat=Chat(rewrites=(GOOD, GOOD), claims=(bad, bad)))
    assert res.new_text is None and res.action in ("left", "blank")
    assert res.checks["unsupported_claims"]


def test_claim_with_a_fake_quote_is_unsupported():
    fake = json.dumps({"claims": [{"claim": "x", "supported": True, "quote": "zebra giraffe astronaut unrelated"}]})
    issues, _ = D.claim_check(GOOD, PAGE_TEXT, lambda p: D.LLMReply(fake))
    assert issues and issues[0].startswith("unsupported claim")
    issues, _ = D.claim_check(GOOD, PAGE_TEXT, lambda p: D.LLMReply("not json"))
    assert issues == ["claim check unreadable"]


# ---- contradictions with stored fields

FACE = ("The annual Spring Urology Meeting gives surgeons keynote talks on stone management and robotic techniques. "
        "It runs as a hybrid event with face-to-face sessions and online access to the recordings for registrars.")


def test_on_demand_row_cannot_say_face_to_face_4040():
    r = row(is_on_demand=True)
    assert any("face-to-face" in i for i in D.validate(FACE, r))
    r2 = row(event_format="online")
    assert any("face-to-face" in i for i in D.validate(FACE, r2))
    assert not any("face-to-face" in i for i in D.validate(FACE, row(event_format="hybrid")))


def test_in_person_row_cannot_say_online_only():
    t = GOOD.replace("hands-on workshop sessions", "sessions delivered entirely online")
    assert any("online only" in i for i in D.validate(t, row(event_format="in_person")))
    assert not any("online only" in i for i in D.validate(t, row(event_format="online")))


@pytest.mark.parametrize("phrase", ["at the Manchester Conference Centre", "in the Grand Hotel", "in Lecture Theatre 4"])
def test_venue_hotel_centre_names_rejected_4400(phrase):
    t = f"The Spring Urology Meeting covers stone management and robotic surgery, with sessions {phrase} for registrars and nurses."
    assert any("venue" in i or "place" in i or "held" in i for i in D.validate(t, row(city=None, venue_name=None))), phrase


def test_format_rules_one_paragraph_two_to_three_sentences_25_to_90_words():
    r = row(city=None, venue_name=None)
    one = "The Spring Urology Meeting covers stone management and robotic surgery for urology trainees and consultants alike."
    assert any("sentences" in i for i in D.validate(one, r))
    four = " ".join(["Stone management is covered in the Spring Urology Meeting talks."] * 4)
    assert any("sentences" in i for i in D.validate(four, r))
    short = "The Spring Urology Meeting covers stone surgery. It is for trainees."
    assert any("words" in i for i in D.validate(short, r))
    assert not any("sentences" in i or "words" in i for i in D.validate(GOOD, r))
    assert any("paragraph" in i for i in D.validate(GOOD.replace(". It", ".\n\nIt"), r))



# ---- tool

def _tool():
    import importlib, sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "tools"))
    return importlib.import_module("rewrite_descriptions")


def test_tool_selection_ids_plus_random_and_dry_run_default():
    T = _tool()
    rows = [{"id": i, "source_id": 1} for i in range(40)]
    sel = T.select_rows(rows, {2, 3}, None, 10)
    assert {2, 3} <= {r["id"] for r in sel} and len(sel) == 12
    assert T.select_rows(rows, {2, 3}, None, 10) == sel               # seeded: repeatable
    import argparse, inspect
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
    blank = D.RewriteResult("blank", None, "blank:no_usable_text:title_only")
    assert T.apply_one(None, r, blank, "run-1") == "blanked" and calls[1][1]["new_text"] is None


def test_template_and_truncated_old_text_kept_but_fee_hotel_email_text_blanked():
    fail = Chat(rewrites=("Too short.", "Too short."))
    res, _ = proc(row(description="Spring Urology Meeting: a urology meeting listed in the events calendar."), fail)
    assert res.action == "left" and res.reason == "kept:validation_failed"
    res, _ = proc(row(description="Held at the Britannia Hotel nearby, transport provided to the venue for the Spring Urology Meeting."),
                  Chat(rewrites=("Too short.", "Too short.")))
    assert res.action == "left" and res.reason == "kept:validation_failed"      # a venue mention alone is not junk
    res, _ = proc(row(description="Email jane@example.org for the Spring Urology Meeting programme and fees today."),
                  Chat(rewrites=("Too short.", "Too short.")))
    assert res.action == "blank" and res.reason == "blank:junk_unfixable"


def test_refused_page_leaves_row_but_flags_junk_old_text():
    res, _ = proc(row(description="Email jane@example.org about fees of £50 for the Spring Urology Meeting today."),
                  page=Page(outcome="refused", text="", detail="x"))
    assert res.action == "blank" and res.reason == "blank:junk_on_unreadable_page"      # M6


def test_pasted_fee_table_with_currency_codes_and_churches_are_junk_or_venues():
    table = ("Distance between the city of departure and the city of arrival\tEligible amount in EUR per return trip "
             "Up to 100 km\tEUR 70.00 101 > 399 km\tEUR 150.00")
    res, _ = proc(row(description=table), Chat(rewrites=("Too short.", "Too short.")))
    assert res.action == "blank" and res.reason == "blank:junk_unfixable"
    t = ("The Spring Urology Meeting is a carol concert at All Saints church to support a charity. "
         "It features readers and a musical performance, with a drink after the service.")
    assert any("venue" in i for i in D.validate(t, row(city=None, venue_name=None)))


def test_third_attempt_on_second_model_with_all_issues_fed_back():
    class Second(Chat):
        pass
    first = Chat(rewrites=("Too short.", "Too short. Really."))
    second = Chat(rewrites=(GOOD,))
    first.second = lambda: second
    res, _ = proc(row(description="Informative session on urology."), first)
    assert res.action == "rewritten" and res.new_text == GOOD
    p3 = [p for p in second.prompts if "was rejected" in p][0]
    assert "attempt 1:" in p3 and "attempt 2:" in p3                  # issues of both earlier attempts
    assert res.checks["third_attempt_model"] == "mock/model"
    # same checks on the third attempt: a bad answer there still fails
    first = Chat(rewrites=("Too short.", "Too short."))
    first.second = lambda: Chat(rewrites=("Too short.",))
    res, _ = proc(row(description="Informative session on urology."), first)
    assert res.action == "left" and res.reason == "kept:validation_failed"


def test_second_model_comes_from_config(monkeypatch):
    import config
    monkeypatch.setattr(config, "KIMI_MODEL_CHAIN", ["a/one", "b/two", "c/three"])
    assert D.second_model() == "b/two"
    monkeypatch.setattr(config, "KIMI_MODEL_CHAIN", ["a/one"])
    assert D.second_model() is None


def test_leading_article_before_a_title_place_is_not_a_venue_1467():
    t = "The Glasgow Oral Surgery Symposium brings together oral surgeons to discuss current practice and research."
    assert D.foreign_places(t, "Glasgow Oral Surgery Symposium") == []
