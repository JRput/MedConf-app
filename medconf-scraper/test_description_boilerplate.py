from description_boilerplate import is_boilerplate
from extractors.esmo import _extract_description_from_paragraphs
from remediator.fixers import description as fx

ESMO = ("Follow live reporting, highlights, critical insights on data presented "
        "at ESMO congresses, as well as expert opinions.")
GENUINE = ("The ESMO Asia Congress 2026 brings together oncologists from across Asia "
           "to discuss practice-changing trials and regional treatment guidelines.")


GENUINE_LONG = (GENUINE + " Sessions cover lung, breast and gastrointestinal cancers, with trainee prize "
                "presentations and panel discussions led by invited faculty.")


def test_esmo_sentence_rejected():
    assert is_boilerplate(ESMO)
    assert is_boilerplate("  " + ESMO.lower().replace(" ", "\n"))


def test_other_evidence_patterns():
    assert is_boilerplate("Sign in Sign in…")
    assert is_boilerplate("{display:list-item}[hidden]{display:none;color:red;margin:0;}")
    assert is_boilerplate("Why take this course? Lorem ipsum dolor sit amet")


def test_genuine_intro_accepted():
    assert not is_boilerplate(GENUINE)
    assert not is_boilerplate("Live reporting from the plenary and daily highlights sessions will run throughout the congress.")
    assert not is_boilerplate("")
    assert not is_boilerplate(None)


def test_esmo_paragraph_picker_skips_boilerplate():
    # No title tokens: the "congress" keyword used to let the marketing line win.
    assert _extract_description_from_paragraphs(ESMO, set()) is None
    got = _extract_description_from_paragraphs(ESMO + "\n\n" + GENUINE, set())
    assert got == GENUINE


def test_fixer_never_writes_boilerplate():
    """FV-B M5: the nightly fill runs through round C (real process_row checks, injected fakes: no database, no network).
    An AI answer that is the site-wide marketing sentence is never written, whatever the page says."""
    import description_rewrite as DR
    import description_store as ST
    from description_pages import PageResult
    writes = []

    class Store:
        load = staticmethod(lambda c, ids: {})
        load_strict = staticmethod(lambda c, ids: {})
        as_page_result = staticmethod(lambda sp: None)
        save_page = staticmethod(lambda *a, **k: None)
        mark_decided = staticmethod(lambda *a, **k: writes.append("decided"))
        record_failure = staticmethod(ST.record_failure)
        fingerprint = staticmethod(ST.fingerprint)

    page = PageResult("ok", GENUINE_LONG + "\n" + GENUINE_LONG, "https://x.org/e", "httpx")
    for answer in (ESMO, "{}", ""):
        out = fx.fix_description({"id": 2, "conference_name": "ESMO Asia Congress 2026", "description": None},
                                 GENUINE_LONG, lambda p: ESMO, client=object(), store=Store,
                                 page_getter=lambda r, **k: page, llm=lambda prompt: DR.LLMReply(answer, "m", 1, 1),
                                 writer=lambda *a, **k: writes.append("written") or True)
        assert out == (None, None)
    # owner 2026-12-06 (FV-D): no description TEXT is ever written, and each failed fill is recorded (with its reason code,
    # for the retry rule) instead of vanishing
    assert "written" not in writes and "decided" in writes
