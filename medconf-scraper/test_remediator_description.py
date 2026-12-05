"""Description fixer must never store site chrome (AUGIS/ESHRE nav-leak, 2026-10-22)."""
from remediator.fixers.description import fix_description, _is_clean

AUGIS_HTML = """<html><head><title>Yorkshire Regional Meeting</title></head><body>
<div class="breadcrumb">AUGIS &gt; Events &gt; Event Booking</div>
<ul class="menu"><li>Login</li><li>Become a Member</li><li>Contact Us</li><li>Home</li>
<li>About</li><li>What we do</li><li>Sustainability &amp; Accessibility</li></ul></body></html>"""
AUGIS_TEXT = ("AUGIS > Events > Event Booking Login Become a Member Contact Us Home About "
              "What we do Sustainability & Accessibility News Events Education Research")
ESHRE_HTML = """<html><body><div id="cookie-banner"><p>ESHRE 2027 Cookies ESHRE uses cookies
to improve your browsing experience on its website, as defined in the privacy policy.</p></div>
</body></html>"""
ESHRE_TEXT = ("ESHRE 2027 Cookies ESHRE ® uses cookies to improve your browsing experience "
              "on its website, as defined in the Cookie Policy. Accept all cookies")
GOOD_HTML = """<html><head><meta name="description" content="Short."></head><body>
<nav><a>Home</a> <a>Login</a></nav><main><h1>Spring Urology Meeting</h1>
<p>The Spring Urology Meeting brings together surgeons and trainees to discuss advances in
stone management, reconstructive surgery and robotic techniques. It is aimed at urology consultants, registrars
and specialist nurses, and includes case discussions, a trainee prize session and hands-on workshop sessions.</p>
</main><footer>Privacy Terms</footer></body></html>"""


def _no_llm(_p):
    return None


def test_augis_chrome_rejected():
    row = {"id": 3438, "conference_name": "Yorkshire Regional Meeting", "_page_html": AUGIS_HTML}
    assert fix_description(row, AUGIS_TEXT, _no_llm) == (None, None)


def test_eshre_cookie_rejected():
    row = {"id": 3429, "conference_name": "ESHRE 2027", "_page_html": ESHRE_HTML}
    assert fix_description(row, ESHRE_TEXT, _no_llm) == (None, None)


def test_llm_output_revalidated():
    bad = "AUGIS > Events > Event Booking Login Become a Member Contact Us Home About What we do"
    row = {"id": 1, "conference_name": "X", "_page_html": GOOD_HTML}
    val, method = fix_description(row, "", lambda p: bad)
    assert method == "heuristic_overview" and "Spring Urology Meeting brings" in val


def test_llm_gets_only_clean_text():
    seen = []
    row = {"id": 1, "conference_name": "X", "_page_html": GOOD_HTML}
    fix_description(row, "Login Become a Member Contact Us", lambda p: seen.append(p))
    assert seen and "Become a Member" not in seen[0] and "Spring Urology" in seen[0]


def test_real_paragraph_returned():
    row = {"id": 1, "conference_name": "Spring Urology Meeting", "_page_html": GOOD_HTML}
    val, method = fix_description(row, "", _no_llm)
    assert val and val.startswith("The Spring Urology Meeting") and method == "heuristic_overview"


def test_plain_text_paragraph():
    txt = ("Home Login\nThis two day course covers the assessment and management of acute "
           "kidney injury for trainees and consultants, with practical case discussions. It is aimed at "
           "nephrology registrars and acute physicians, and includes simulation sessions, a trainee case presentation session and a final quiz.")
    val, _ = fix_description({"id": 2}, txt, _no_llm)
    assert val and val.startswith("This two day course")


def test_is_clean_rejects():
    assert not _is_clean("Home About Us News Events Education Research Training Contact Members Area Links Page")
    assert not _is_clean("Short text here.")
    assert not _is_clean("We value your privacy and this website stores data on your device to help us improve it.")


LONG_OK = ("The Spring Urology Meeting brings together surgeons and trainees to discuss advances in stone management, "
           "reconstructive surgery and robotic techniques. It is aimed at urology consultants, registrars and "
           "specialist nurses, and includes case discussions, a trainee prize session and hands-on workshop sessions.")


def test_unchecked_refill_is_refused():
    # one clean sentence: _is_clean passes it, but it is not in the owner's style (2-3 sentences, 40-80 words)
    html = ("<html><body><main><p>This two day course covers the assessment and management of acute kidney injury "
            "for trainees and consultants.</p></main></body></html>")
    row = {"id": 5, "conference_name": "AKI course", "_page_html": html}
    assert fix_description(row, "", _no_llm) == (None, None)
    # an LLM answer that is clean but dated / venue-bearing is refused too
    bad = ("The AKI course takes place on 4 March 2027 at Leeds Library for trainees and consultants who want practical "
           "teaching in acute kidney injury. It covers assessment, fluids and escalation with case discussions.")
    row2 = {"id": 6, "conference_name": "AKI course", "start_date": "2027-03-04", "city": "Leeds",
            "venue_name": "Leeds Library", "_page_html": html}
    assert fix_description(row2, "", lambda p: bad) == (None, None)


def test_deliberately_blanked_row_is_not_refilled():
    row = {"id": 7, "conference_name": "Spring Urology Meeting", "_page_html": GOOD_HTML,
           "description": None, "description_quality": "blanked", "description_checked_at": "2026-12-05T10:00:00"}
    assert fix_description(row, "", _no_llm) == (None, None)
    row["description_quality"] = "empty"          # a plain empty extraction: the gated refill may still run
    assert fix_description(row, "", _no_llm)[0]


def test_plain_empty_checked_row_is_still_fillable_and_a_gap():
    from remediator.detector import detect_gaps
    row = {"id": 9, "conference_name": "Spring Urology Meeting", "_page_html": GOOD_HTML,
           "description": None, "description_quality": "empty", "description_checked_at": "2026-12-05T10:00:00"}
    assert fix_description(dict(row), "", _no_llm)[0]
    assert "description" in detect_gaps(row, True)
    assert "description" not in detect_gaps({**row, "description_quality": "blanked"}, True)


def test_heuristic_text_is_whole_sentences_not_a_slice():
    import inspect
    from remediator.fixers import description as F
    assert "[:320]" not in inspect.getsource(F.fix_description)
    val, method = fix_description({"id": 8, "conference_name": "Spring Urology Meeting", "_page_html": GOOD_HTML}, "", _no_llm)
    assert method == "heuristic_overview" and val.endswith(".") and val == LONG_OK


def test_publishable_uses_the_source_society_and_the_title_n7(monkeypatch):
    from remediator.fixers import description as F
    seen = {}
    real = F.description_quality.check_description
    def spy(text, **kw):
        seen["organiser"] = kw.get("organiser")
        return real(text, **kw)
    monkeypatch.setattr(F.description_quality, "check_description", spy)
    monkeypatch.setattr(F, "_own_society", lambda row: "RCPsych")
    styl = {}
    realp = F.description_quality.passes_style
    monkeypatch.setattr(F.description_quality, "passes_style", lambda t, **kw: styl.update(kw) or realp(t, **kw))
    F._publishable(LONG_OK, {"id": 1, "conference_name": "Spring Urology Meeting", "source_id": 7})
    assert seen["organiser"] == ["RCPsych"] and styl.get("title") == "Spring Urology Meeting"


def test_rewrite_batch_counts_shared_pages_over_all_three_urls_n6(monkeypatch):
    from remediator.fixers import description as F
    got = {}
    import description_rewrite as DR
    def fake_rewrite_row(row, llm, **kw):
        got["shared"] = kw["shared"]
        got["is_shared"] = kw["is_shared"]("https://x.org/reg")
        return DR.RewriteResult("fetch_failed")
    monkeypatch.setattr(DR, "rewrite_row", fake_rewrite_row)
    monkeypatch.setattr(F, "_own_society", lambda row: None)
    bad = "a b c"
    rows = [{"id": 1, "conference_name": "A", "description": bad, "source_url": "https://x.org/a", "booking_url": "https://x.org/reg"},
            {"id": 2, "conference_name": "B", "description": bad, "source_url": "https://x.org/b", "booking_url": "https://x.org/reg"}]
    F.rewrite_batch(rows, {}, lambda *a, **k: True, llm=lambda p: None, fetch=lambda u: None, cap=1,
                    time_left=lambda: None, pace=lambda u: None)
    assert got["is_shared"] is True and got["shared"] is False
