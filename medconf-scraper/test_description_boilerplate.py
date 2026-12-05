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
    page = ESMO + "\n" + ESMO
    assert fx.fix_description({"id": 1, "conference_name": "X"}, page,
                              lambda p: ESMO) == (None, None)
    # LLM returns boilerplate: its output is rejected, clean heuristic text wins.
    val, method = fx.fix_description({"id": 2, "conference_name": "X"},
                                     GENUINE_LONG + "\n" + GENUINE_LONG, lambda p: ESMO)
    assert method == "heuristic_overview" and not is_boilerplate(val)
