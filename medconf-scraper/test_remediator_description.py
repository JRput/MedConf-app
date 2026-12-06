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


def _batch(monkeypatch, rows, result, **kw):
    from remediator.fixers import description as F
    import description_rewrite as DR
    seen = []
    monkeypatch.setattr(DR, "process_row", lambda row, **k: seen.append(row["id"]) or result)
    monkeypatch.setattr(F, "_own_society", lambda row: None)
    writes = []
    def writer(client, cid, *, old_text, new_text, new_quality, run_id, reason):
        writes.append((cid, "description", new_text))
        writes.append((cid, "description_quality", new_quality))
        kw.setdefault("runs", []).append(run_id)
        return True
    log = F.rewrite_batch(rows, {}, lambda cid, fld, val, expected=None: writes.append((cid, fld, val)) or True,
                          llm=lambda p: None, cap=kw.get("cap", 5), time_left=lambda: None, pace=lambda u: None,
                          writer=writer, client=object())
    return log, writes, seen


BAD_ROWS = [{"id": 1, "conference_name": "A", "description": "a b c", "source_url": "https://x.org/a",
             "description_quality": "too_thin", "description_checked_at": None}]


def test_rewrite_batch_acts_on_process_row_actions(monkeypatch):
    import description_rewrite as DR
    log, w, _ = _batch(monkeypatch, BAD_ROWS, DR.RewriteResult("rewritten", "New text.", "rewritten_from:too_thin"))
    assert (1, "description", "New text.") in w and (1, "description_quality", "rewritten") in w
    log, w, _ = _batch(monkeypatch, BAD_ROWS, DR.RewriteResult("blank", None, "blank:no_usable_text:x"))
    assert (1, "description", None) in w and (1, "description_quality", "blanked") in w
    log, w, _ = _batch(monkeypatch, BAD_ROWS, DR.RewriteResult("left", None, "kept:validation_failed"))
    assert not [x for x in w if x[1] == "description"] and (1, "description_quality", "truncated") in w
    log, w, _ = _batch(monkeypatch, BAD_ROWS, DR.RewriteResult("left", None, "left:fetch_failed"))
    assert w == [] and log[0]["applied"] == "left"


def test_rewrite_batch_skips_deliberately_blanked_rows(monkeypatch):
    import description_rewrite as DR
    rows = [{"id": 2, "conference_name": "B", "description": None, "description_quality": "blanked",
             "description_checked_at": "2026-12-05T10:00:00", "source_url": "https://x.org/b"}]
    log, w, seen = _batch(monkeypatch, rows, DR.RewriteResult("rewritten", "x", "r"))
    assert seen == [] and log == [] and w == []


def test_no_compat_shims_left():
    import description_rewrite as DR
    assert not hasattr(DR, "rewrite_row") and not hasattr(DR.RewriteResult("left"), "outcome")


def test_l3_record_fill_codes_the_filled_row_ok():
    from remediator.fixers.description import record_fill
    calls = []
    patch = lambda cid, f, v, expected=None: calls.append((cid, f, v)) or True  # noqa: E731
    record_fill(patch, {"id": 3, "description_quality": "empty", "description_checked_at": None})
    assert (3, "description_quality", "ok") in calls and any(c[1] == "description_checked_at" for c in calls)
    calls.clear()
    record_fill(patch, {"id": 3})              # column not present: nothing written
    assert calls == []


def test_l11_rewrite_batch_writes_go_through_write_with_backup_with_a_nightly_run_id(monkeypatch):
    import description_rewrite as DR
    from remediator.fixers import description as F
    monkeypatch.setattr(DR, "process_row", lambda row, **k: DR.RewriteResult("rewritten", "New text.", "r"))
    monkeypatch.setattr(F, "_own_society", lambda row: None)
    calls, direct = [], []
    def writer(client, cid, **kw):
        calls.append((cid, kw))
        return True
    F.rewrite_batch(BAD_ROWS, {}, lambda cid, fld, val, expected=None: direct.append(fld) or True, llm=lambda p: None,
                    cap=5, time_left=lambda: None, pace=lambda u: None, writer=writer, client=object())
    assert len(calls) == 1 and calls[0][1]["run_id"].startswith("nightly-") and calls[0][1]["old_text"] == "a b c"
    assert "description" not in direct          # never the bare CAS patch
