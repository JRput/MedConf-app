"""Brief F item 10: the per-source specialty-v2 switch (BaseExtractor.SPECIALTY_V2).

v2 is opt-in per source. Free-text sources classify through `classify_specialty_for_source`; a society whose events are ONE
specialty (BTOG / ESMO / AACR Oncology, SAM Acute Medicine) keeps its fixed label unless v2 finds another specialty in a title
that carries none of the society's own words (`specialty_or_default`).
"""
import re

import pytest

from extractors.aacr import AACRExtractor
from extractors.acep import AcepExtractor
from extractors.base import BaseExtractor, ONCOLOGY_TERMS_RX
from extractors.btog import BTOGExtractor
from extractors.eanm import EanmExtractor
from extractors.esmo import ESMOExtractor
from extractors.rcgp import RCGPExtractor
from extractors.resus import ResusExtractor
from extractors.rcseng_courses import RCSEngCoursesExtractor
from extractors.sam import SamExtractor
from extractors.specialty_classifier import classify_specialty

TRIAL = [BTOGExtractor, ESMOExtractor, RCGPExtractor, ResusExtractor, AACRExtractor, RCSEngCoursesExtractor, SamExtractor,
         EanmExtractor, AcepExtractor]


def _ex(cls):
    return cls.__new__(cls)


@pytest.fixture(autouse=True)
def _contract_on(monkeypatch):
    """Fix wave 3 (M2): SPECIALTY_V2 takes effect only with the data contract on for the source; these tests describe the
    trial behaviour, so the switch is on ("all": the bare instances below carry no source id)."""
    monkeypatch.setenv("DATA_CONTRACT_SOURCES", "all")


@pytest.mark.parametrize("cls,sid", [(EanmExtractor, 51), (BTOGExtractor, 14), (SamExtractor, 74), (AACRExtractor, 18)])
def test_m2_switch_off_is_exactly_the_old_v1_path(monkeypatch, cls, sid):
    """Fix wave 3 (M2): the class flag alone does not turn v2 on - with DATA_CONTRACT_SOURCES off (or naming another source)
    every helper is the pre-Brief-F v1 classifier. Before the fix the class flag alone switched v2 on."""
    ex = cls({"id": sid, "source_name": "t"})
    for env in (None, "999"):
        if env is None:
            monkeypatch.delenv("DATA_CONTRACT_SOURCES", raising=False)
        else:
            monkeypatch.setenv("DATA_CONTRACT_SOURCES", env)
        assert ex.specialty_v2_active() is False
        for title in ("Advanced Life Support Course", "ECMO for respiratory failure", "Paediatric lung cancer update"):
            assert ex.classify_specialty_for_source(title) == classify_specialty(title)
        assert ex.specialty_or_default("Cardiac ultrasound course", "Oncology", ONCOLOGY_TERMS_RX) == "Oncology"
    monkeypatch.setenv("DATA_CONTRACT_SOURCES", str(sid))
    assert ex.specialty_v2_active() is True
    assert ex.classify_specialty_for_source("Advanced Life Support Course") == classify_specialty(
        "Advanced Life Support Course", None, v2=True)


def test_m2_advance_he_title_specialty_follows_the_switch(monkeypatch):
    from extractors.advance_he import AdvanceHeExtractor as A
    t = "Advanced Life Support Course"
    assert A._title_specialty(t) == classify_specialty(t)                  # the default call is the old v1 path
    assert A._title_specialty(t, v2=True) == classify_specialty(t, None, v2=True)
    ex = A({"id": 53, "source_name": "Advance HE"})
    monkeypatch.delenv("DATA_CONTRACT_SOURCES", raising=False)
    assert ex.specialty_v2_active() is False
    monkeypatch.setenv("DATA_CONTRACT_SOURCES", "53")
    assert ex.specialty_v2_active() is True


def test_base_default_is_off_and_trial_sources_are_on():
    assert BaseExtractor.SPECIALTY_V2 is False
    for cls in TRIAL:
        assert cls.SPECIALTY_V2 is True, cls.__name__


def test_sources_not_on_the_trial_stay_on_v1():
    from extractors.rcog import RCOGExtractor
    assert RCOGExtractor.SPECIALTY_V2 is False


@pytest.mark.parametrize("title", ["Advanced Life Support Course", "ECMO for respiratory failure"])
def test_free_text_sources_follow_the_switch(title):
    on = _ex(EanmExtractor)
    assert on.classify_specialty_for_source(title) == classify_specialty(title, None, v2=True)
    off = _ex(EanmExtractor)
    off.SPECIALTY_V2 = False
    assert off.classify_specialty_for_source(title) == classify_specialty(title)
    assert on.classify_specialty_for_source(title) != off.classify_specialty_for_source(title)


# ---------------------------------------------------------------- one-specialty societies
@pytest.mark.parametrize("cls,title", [
    (BTOGExtractor, "25th BTOG Annual Conference 2027"),              # v1/v2 rule 'annual conference' -> General Practice (a wrong flip)
    (ESMOExtractor, "ESMO Gynaecological Cancers Congress 2027"),      # v2 alone: Women's Health
    (ESMOExtractor, "ESMO Targeted Anticancer Therapies Congress"),
    (AACRExtractor, "AACR Pediatric Cancer Conference"),               # v2 alone: Paediatrics
    (AACRExtractor, "AACR Prostate Cancer Workshop"),                  # v2 alone: Men's Health
    (BTOGExtractor, "Lung cancer MDT webinar on hypertension"),        # a cancer word: the society's own field wins
])
def test_oncology_societies_keep_oncology_when_the_title_says_cancer(cls, title):
    assert ONCOLOGY_TERMS_RX.search(title)
    assert _ex(cls).specialty_or_default(title, "Oncology", ONCOLOGY_TERMS_RX) == "Oncology"


@pytest.mark.parametrize("cls,title,want", [
    (BTOGExtractor, "Paediatric Respiratory Update", "Paediatrics"),
    (ESMOExtractor, "Leadership and Advocacy Workshop", "Leadership & Management"),
    (AACRExtractor, "Digital Health Summit", "Primary Care AI / Digital"),
])
def test_a_title_that_names_another_specialty_and_no_cancer_word_takes_it(cls, title, want):
    assert not ONCOLOGY_TERMS_RX.search(title)
    assert _ex(cls).specialty_or_default(title, "Oncology", ONCOLOGY_TERMS_RX) == want


def test_a_title_that_names_nothing_keeps_the_default_and_v1_never_overrides():
    ex = _ex(BTOGExtractor)
    assert ex.specialty_or_default("Spring Meeting", "Oncology", ONCOLOGY_TERMS_RX) == "Oncology"
    ex.SPECIALTY_V2 = False
    assert ex.specialty_or_default("Paediatric Respiratory Update", "Oncology", ONCOLOGY_TERMS_RX) == "Oncology"
    assert ex.specialty_or_default("", "Oncology", ONCOLOGY_TERMS_RX) == "Oncology"


def test_sam_keeps_acute_medicine_unless_the_title_names_another_field(monkeypatch):
    ex = _ex(SamExtractor)
    own = SamExtractor.OWN_TERMS_RX
    assert ex.specialty_or_default("Acute Medicine & Critical Care Conference", "Acute Medicine", own) == "Acute Medicine"   # v2 alone: ICM
    assert ex.specialty_or_default("FAMUS Course", "Acute Medicine", own) == "Acute Medicine"
    assert ex.specialty_or_default("Cardiology Update for Physicians", "Acute Medicine", own) == "Cardiology"
    assert ex.specialty_or_default("Educational Evening", "Acute Medicine", own) == "Acute Medicine"


def test_sam_detail_goes_through_the_switch(monkeypatch):
    html = "<html><body><h1>Cardiology Update for Physicians, 9 October 2026, Wirral</h1><main><p>A day for physicians.</p></main></body></html>"
    ex = SamExtractor({"id": 74, "source_name": "SAM"})
    out = ex.detail_from_html(html, {"title": "Cardiology Update for Physicians, 9 October 2026, Wirral", "start_date": "2026-10-09"}, lambda p: None)
    assert out["specialty"] == "Cardiology"
    out2 = ex.detail_from_html(html.replace("Cardiology Update", "FAMUS Course"), {"title": "FAMUS Course, 9 October 2026, Wirral"}, lambda p: None)
    assert out2["specialty"] == "Acute Medicine"


def test_btog_and_aacr_and_esmo_specialty_wiring():
    """The three hard-coded call sites read the switch (they used to assign the literal)."""
    import inspect
    from extractors import aacr, btog, esmo
    for mod in (aacr, btog, esmo):
        src = inspect.getsource(mod)
        assert 'specialty_or_default(' in src and 'out["specialty"] = "Oncology"' not in src


def test_acep_fallback_uses_v2(monkeypatch):
    ex = _ex(AcepExtractor)
    out = ex._soft_fields("ECMO for respiratory failure", "A course.", {}, lambda p: None)
    assert out["specialty"] == "Intensive Care Medicine"            # v1 would say Respiratory
    ex.SPECIALTY_V2 = False
    assert ex._soft_fields("ECMO for respiratory failure", "A course.", {}, lambda p: None)["specialty"] == "Respiratory"
