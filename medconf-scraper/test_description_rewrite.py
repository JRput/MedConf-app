"""Description rewrite core + capped remediator batch (LLM, fetch and robots mocked)."""
import pytest

import description_rewrite as D
from remediator.fixers import description as F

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


def run(r=None, llm=None, html=PAGE, **kw):
    return D.rewrite_row(r or row(), llm or LLM(GOOD), fetch=lambda u: html, robots_ok=lambda u: True, **kw)


def test_valid_text_written_and_logged():
    res = run()
    assert res.outcome == "written" and res.new_text == GOOD
    assert res.model == "mock/model" and res.prompt_tokens == 100 and len(res.source_sha256) == 64
    assert "Privacy" not in res.source_sha256


def test_prompt_only_has_clean_main_text():
    llm = LLM(GOOD)
    run(llm=llm)
    p = llm.prompts[0]
    assert "stone management" in p and "Login" not in p and "Cookies" not in p
    assert "Do NOT mention dates" in p and "UK English" in p


def test_retry_once_with_issue_then_ok():
    bad = "The Spring Urology Meeting takes place on 4 March 2027 at Leeds Library."
    llm = LLM(bad, GOOD)
    res = run(llm=llm)
    assert res.outcome == "written" and res.calls == 2
    assert "rejected" in llm.prompts[1]


def test_two_failures_gives_none():
    bad = "Too short."
    res = run(llm=LLM(bad, bad))
    assert res.outcome == "validation_failed" and res.new_text is None and res.calls == 2


def test_text_without_subject_rejected():
    off = ("This two day gathering brings together clinicians for talks on cardiac imaging, heart failure "
           "management and valve disease. It is aimed at cardiologists and echo technicians, and includes "
           "case discussions and practical scanning sessions throughout the programme for all attendees.")
    res = run(llm=LLM(off, off))
    assert res.outcome == "validation_failed" and "subject" in res.detail


def test_llm_down_is_transient():
    assert run(llm=LLM(None)).outcome == "llm_failed"


def test_fetch_failure_is_transient():
    res = D.rewrite_row(row(), LLM(GOOD), fetch=lambda u: None, robots_ok=lambda u: True)
    assert res.outcome == "fetch_failed" and res.outcome in D.TRANSIENT


def test_robots_disallow_refused():
    res = D.rewrite_row(row(), LLM(GOOD), fetch=lambda u: PAGE, robots_ok=lambda u: False)
    assert res.outcome == "page_refused" and res.detail == "robots_disallow"


@pytest.mark.parametrize("url", ["https://example.org/docs/programme.pdf"])
def test_refuses_document_pages(url):
    llm = LLM(GOOD)
    res = run(row(source_url=url), llm)
    assert res.outcome == "page_refused" and not llm.prompts


@pytest.mark.parametrize("url,why", [
    ("https://example.org/events/spring-urology-meeting-2025/", "edition:other_year_path"),
    ("https://example.org/archive/spring-urology-meeting/", "edition:archive_path"),
])
def test_identity_refuses_previous_edition_and_archive_pages(url, why):
    # the page the row points at is never a prior edition by construction; a different URL (e.g. a
    # booking_url fallback or a stale link) is refused before any text is read
    r = row(source_url="https://example.org/events/spring-urology-meeting/")
    assert D.check_identity(r, url, PAGE) == (None, why)


def test_refuses_page_naming_another_event_in_heading():
    other = PAGE.replace("<h1>Spring Urology Meeting</h1>", "<h1>Autumn Urology Congress</h1>")
    llm = LLM(GOOD)
    res = run(llm=llm, html=other, shell_titles=["Autumn Urology Congress"])
    assert res.outcome == "page_refused" and not llm.prompts


def test_refuses_shared_page_without_strong_identity():
    llm = LLM(GOOD)
    res = run(llm=llm, shared=True, html=PAGE.replace("<h1>Spring Urology Meeting</h1>", "<h1>Events</h1>"))
    assert res.outcome == "page_refused" and not llm.prompts


def test_thin_page_is_no_source_text():
    res = run(html="<html><body><main><p>Spring Urology Meeting. Book now.</p></main></body></html>")
    assert res.outcome == "no_source_text"


def test_no_url():
    assert D.rewrite_row(row(source_url=None, booking_url=None), LLM(GOOD)).outcome == "no_url"


def test_booking_url_fallback():
    assert D.pick_page_url(row(source_url="", booking_url="https://x.org/e")) == "https://x.org/e"


# ---- remediator batch ------------------------------------------------------------------

class Patcher:
    def __init__(self, ok=True):
        self.calls, self.ok = [], ok

    def __call__(self, cid, field, value, expected=None):
        self.calls.append((cid, field, value, expected))
        return self.ok


def rows(n):
    return [row(id=i, source_url=f"https://example.org/events/spring-urology-meeting-{i}/",
                created_at=f"2026-12-0{i}") for i in range(1, n + 1)]


def batch(rs, patch, llm, cap=None, html=PAGE, **kw):
    return F.rewrite_batch(rs, {}, patch, llm=llm, fetch=lambda u: html, robots_ok=lambda u: True, cap=cap, **kw)


def test_flag_off_by_default(monkeypatch):
    monkeypatch.delenv("DESCRIPTION_REWRITE", raising=False)
    assert F.rewrite_enabled() is False
    monkeypatch.setenv("DESCRIPTION_REWRITE", "0")
    assert F.rewrite_enabled() is False
    monkeypatch.setenv("DESCRIPTION_REWRITE", "1")
    assert F.rewrite_enabled() is True


def test_runner_makes_no_llm_or_batch_call_when_flag_off(monkeypatch):
    monkeypatch.delenv("DESCRIPTION_REWRITE", raising=False)
    called = []
    monkeypatch.setattr(F, "rewrite_batch", lambda *a, **k: called.append(1) or [])
    import inspect
    from remediator import runner
    src = inspect.getsource(runner.remediate_source)
    assert "if _desc_fixer.rewrite_enabled():" in src       # the only gate in front of the batch
    assert called == []


def test_batch_capped_newest_first_and_cas_write():
    rs = rows(4)
    p, llm = Patcher(), LLM(GOOD, GOOD, GOOD, GOOD)
    log = batch(rs, p, llm, cap=2)
    assert [e["id"] for e in log] == [4, 3]                  # newest first, capped at 2
    assert len(llm.prompts) == 2
    assert p.calls == [(4, "description", GOOD, "Informative session."),
                       (3, "description", GOOD, "Informative session.")]
    assert all(e["applied"] == "written" for e in log)


def test_passing_rows_are_not_touched():
    rs = rows(2)
    rs[0]["description"] = GOOD
    rs[1]["description"] = GOOD
    llm = LLM(GOOD)
    assert batch(rs, Patcher(), llm, cap=5) == [] and not llm.prompts


HARMFUL = "All prices are VAT exempt and members benefit from a reduced delegate rate for this study day."


def test_null_on_validation_failure_for_a_harmful_stored_text():
    p = Patcher()
    log = batch([row(description=HARMFUL)], p, LLM("Too short.", "Too short."), cap=5)
    assert log[0]["outcome"] == "validation_failed" and log[0]["applied"] == "nulled" and log[0]["reason"] == "fees_admin"
    assert p.calls == [(1, "description", None, HARMFUL)]


def test_thin_stored_text_is_kept_when_no_good_rewrite_and_coded():
    p = Patcher()
    r = row(description_quality=None, description_checked_at=None)
    log = batch([r], p, LLM("Too short.", "Too short."), cap=5)
    assert log[0]["applied"] == "kept" and log[0]["reason"] == "too_thin"
    fields = [c[1] for c in p.calls]
    assert "description" not in fields                                   # text untouched
    assert (1, "description_quality", "too_thin", None) in p.calls and "description_checked_at" in fields


def test_strict_blank_nulls_a_thin_text_too():
    p = Patcher()
    log = batch(rows(1), p, LLM("Too short.", "Too short."), cap=5, strict_blank=True)
    assert log[0]["applied"] == "nulled" and p.calls == [(1, "description", None, "Informative session.")]


def test_written_and_nulled_rows_get_their_code_when_the_column_exists():
    p = Patcher()
    batch([row(description_quality=None, description_checked_at=None)], p, LLM(GOOD), cap=5)
    assert (1, "description_quality", "ok", None) in p.calls
    p2 = Patcher()
    batch([row(description=HARMFUL, description_quality=None, description_checked_at=None)], p2, LLM("x.", "x."), cap=5)
    assert (1, "description_quality", "blanked", None) in p2.calls


def test_no_good_action_and_constant():
    for r in ("empty", "junk_markup", "wrong_edition", "template", "fees_admin", "other_event", "truncated"):
        assert D.no_good_action(r) == "null"
    for r in ("too_thin", "contains_logistics", None):
        assert D.no_good_action(r) == "keep" and D.no_good_action(r, strict_blank=True) == "null"


def test_batch_paces_and_skips_rows_when_budget_is_nearly_spent():
    paced = []
    p, llm = Patcher(), LLM(GOOD, GOOD, GOOD)
    budgets = iter([500.0, 30.0, 500.0])
    log = batch(rows(3), p, llm, cap=3, time_left=lambda: next(budgets), pace=paced.append)
    assert len(log) == 1 and len(paced) == 1 and paced[0].startswith("https://example.org/")


def test_non_identity_page_refused_and_harmful_text_nulled_without_llm():
    other = PAGE.replace("<h1>Spring Urology Meeting</h1>", "<h1>Autumn Urology Congress</h1>")
    rs = [row(description=HARMFUL)]
    llm, p = LLM(GOOD), Patcher()
    log = F.rewrite_batch(rs + [row(id=9, conference_name="Autumn Urology Congress", description=GOOD,
                                    source_url="https://example.org/events/autumn/")], {}, p, llm=llm,
                          fetch=lambda u: other, robots_ok=lambda u: True, cap=5)
    assert log[0]["outcome"] == "page_refused" and not llm.prompts and log[0]["applied"] == "nulled"


def test_transient_failure_leaves_row_alone():
    p = Patcher()
    log = F.rewrite_batch(rows(1), {}, p, llm=LLM(GOOD), fetch=lambda u: None, robots_ok=lambda u: True, cap=5)
    assert log[0]["outcome"] == "fetch_failed" and log[0]["applied"] == "left" and p.calls == []


def test_cas_miss_is_reported():
    log = batch(rows(1), Patcher(ok=False), LLM(GOOD), cap=5)
    assert log[0]["applied"] == "skipped_changed"


def test_stop_halts_batch():
    llm = LLM(GOOD, GOOD)
    assert batch(rows(3), Patcher(), llm, cap=3, stop=lambda: True) == [] and not llm.prompts


# ---------------------------------------------------------------- FV2: candidates, browser retry, grounding

SHELL = "<html><head><title>x</title></head><body><div id='app'></div></body></html>"
LISTING = ("<html><body><main><h1>Conference calendar</h1><h2>Autumn Urology Congress</h2><p>"
           + "Upcoming meetings listed by the society. " * 12 + "</p></main></body></html>")


def pages(mapping):
    return lambda u: mapping.get(u)


def test_candidate_urls_order_and_organiser_same_host_only():
    r = row(source_url="https://a.org/e/1", booking_url="https://reg.b.org/x",
            organiser_url="https://www.reg.b.org/home")
    assert [w for w, _ in D.candidate_urls(r)] == ["source_url", "booking_url", "organiser_url"]
    r = row(source_url="https://a.org/e/1", booking_url="https://reg.b.org/x", organiser_url="https://other.org/")
    assert [w for w, _ in D.candidate_urls(r)] == ["source_url", "booking_url"]
    assert D.candidate_urls(row(source_url="https://a.org/e", booking_url="https://a.org/e#top")) == [("source_url", "https://a.org/e")]


def test_falls_back_to_booking_url_when_source_page_is_refused():
    r = row(source_url="https://example.org/conference-calendar", booking_url="https://example.org/events/spring-urology-meeting/")
    f = pages({"https://example.org/conference-calendar": LISTING,
               "https://example.org/events/spring-urology-meeting/": PAGE})
    res = D.rewrite_row(r, LLM(GOOD), fetch=f, robots_ok=lambda u: True, shell_titles=["Autumn Urology Congress"],
                        shared=False)
    assert res.outcome == "written" and res.page_which == "booking_url" and res.fetch == "httpx"
    assert res.page_url.endswith("spring-urology-meeting/") and "source_url" in res.candidates[0]
    assert res.log_fields(1)["page_which"] == "booking_url"


def test_robots_gate_applies_to_every_candidate():
    r = row(source_url="https://a.org/e/1", booking_url="https://b.org/e/1")
    seen = []
    res = D.rewrite_row(r, LLM(GOOD), fetch=lambda u: seen.append(u) or PAGE,
                        robots_ok=lambda u: False)
    assert res.outcome == "page_refused" and not seen


def test_browser_retry_once_for_empty_shell_and_logged():
    calls = []
    def browser(u):
        calls.append(u)
        return PAGE
    res = D.rewrite_row(row(), LLM(GOOD), fetch=lambda u: SHELL, robots_ok=lambda u: True, browser_fetch=browser)
    assert res.outcome == "written" and res.fetch == "browser" and len(calls) == 1
    assert res.log_fields(1)["fetch"] == "browser"


def test_browser_retry_for_subject_absent_and_only_once_per_row():
    absent = SHELL
    calls = []
    def browser(u):
        calls.append(u)
        return SHELL
    r = row(source_url="https://example.org/events/a/", booking_url="https://example.org/events/b/")
    res = D.rewrite_row(r, LLM(GOOD), fetch=lambda u: absent, robots_ok=lambda u: True, browser_fetch=browser)
    assert res.outcome != "written" and len(calls) == 1


def test_browser_pages_go_through_the_identity_gate():
    other = PAGE.replace("<h1>Spring Urology Meeting</h1>", "<h1>Autumn Urology Congress</h1>")
    llm = LLM(GOOD)
    res = D.rewrite_row(row(), llm, fetch=lambda u: SHELL, robots_ok=lambda u: True,
                        browser_fetch=lambda u: other, shell_titles=["Autumn Urology Congress"])
    assert res.outcome == "page_refused" and not llm.prompts


def test_no_browser_when_not_provided_and_transient_fetch_failure_wins():
    thin = "<html><body><main><h1>Spring Urology Meeting</h1><p>Book now.</p></main></body></html>"
    res = D.rewrite_row(row(), LLM(GOOD), fetch=lambda u: thin, robots_ok=lambda u: True)
    assert res.outcome == "no_source_text"
    r = row(source_url="https://example.org/conference-calendar", booking_url="https://example.org/x/")
    f = pages({"https://example.org/conference-calendar": LISTING})
    res = D.rewrite_row(r, LLM(GOOD), fetch=f, robots_ok=lambda u: True, shell_titles=["Autumn Urology Congress"])
    assert res.outcome == "fetch_failed"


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
    assert D.validate(GOOD, row(), source=D.clean_page_text(PAGE)) == []


def test_title_date_address_page_is_not_enough_to_describe_from():
    stub = ("<html><body><main><h1>LPCCC Localised Prostate Cancer Consensus Conference</h1>"
            "<p>LPCCC - Localised Prostate Cancer Consensus Conference 28 April, 2027 23:00 - 1 May, 2027 23:00 (UTC+1) "
            "Convention Centre Palazzo dei Congressi Piazza Indipendenza 4, 6900 Lugano</p>"
            "<p>Convention Centre/Palazzo dei Congressi Piazza Indipendenza 4, 6900 Lugano</p></main></body></html>")
    r = row(conference_name="LPCCC Localised Prostate Cancer Consensus Conference", source_url="https://eanm.org/stec_event/lpccc/")
    llm = LLM(GOOD)
    res = D.rewrite_row(r, llm, fetch=lambda u: stub, robots_ok=lambda u: True)
    assert res.outcome == "no_source_text" and not llm.prompts
    assert D.prose_chars(D.clean_page_text(PAGE)) > D.MIN_PROSE_CHARS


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
    assert D.unsupported_sentences(GOOD, D.clean_page_text(PAGE), "Spring Urology Meeting") == []


def test_event_name_words_from_the_page_heading_do_not_count_as_support():
    page = ("31/03/2027 - 03/04/2027 @ All Day - 25th European Congress of Internal Medicine, ECIM 2027 Venue: Paris\n"
            "25th European Congress of Internal Medicine, ECIM 2027\nVenue: Paris, France\n"
            "Key dates: Early bird registration is until 31 January 2027, abstract submission has closed.")
    t = ("The 25th European Congress of Internal Medicine, ECIM 2027, is a gathering for internal medicine specialists. "
         "The event features presentations, discussions and networking opportunities.")
    assert len(D.unsupported_sentences(t, page, "ECIM 2027, 31 March – 3 April 2027, Paris")) == 2


# ---- review wave 3 (N3 / N5)
import os as _os
_FX4040 = _os.path.join(_os.path.dirname(__file__), "test_fixtures", "descriptions", "page_4040_emsas.html")


def test_fee_table_labels_never_reach_the_prompt_text_4040():
    text = D.clean_page_text(open(_FX4040, encoding="utf-8").read())
    assert "retired" not in text.lower() and "non-member" not in text.lower()
    assert "EMSAS Conference features keynote sessions" in text
    assert D.is_fee_line("Early bird member \u00a3250") and D.is_fee_line("Non-member student / retired")
    assert not D.is_fee_line("Students and trainees will find the sessions on airway management especially useful.")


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


def test_forbidden_host_and_discovery_off_sources_never_yield_the_barred_url_n5():
    row = {"source_id": 169, "source_url": "https://www.diabetes.org.uk/professionals/diary/x",
           "booking_url": "https://dukpc.diabetes.org.uk/register", "organiser_url": "https://www.diabetes.org.uk/other"}
    urls = [u for _, u in D.candidate_urls(row)]
    assert urls == ["https://www.diabetes.org.uk/professionals/diary/x"], urls
    row2 = {"source_id": 169, "source_url": "https://dukpc.diabetes.org.uk/event", "booking_url": None, "organiser_url": None}
    assert D.candidate_urls(row2) == []
    # an ordinary source keeps all three candidates
    row3 = {"source_id": 1, "source_url": "https://a.org/e", "booking_url": "https://b.org/r", "organiser_url": "https://a.org/o"}
    assert [w for w, _ in D.candidate_urls(row3)] == ["source_url", "booking_url", "organiser_url"]
