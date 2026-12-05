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


def test_null_on_validation_failure():
    p = Patcher()
    log = batch(rows(1), p, LLM("Too short.", "Too short."), cap=5)
    assert log[0]["outcome"] == "validation_failed" and log[0]["applied"] == "nulled"
    assert p.calls == [(1, "description", None, "Informative session.")]


def test_non_identity_page_refused_and_nulled_without_llm():
    other = PAGE.replace("<h1>Spring Urology Meeting</h1>", "<h1>Autumn Urology Congress</h1>")
    rs = rows(1)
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
