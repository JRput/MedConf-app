"""Specialty classifier: life-support rule order, title-first, navigation-proof body."""
import pytest
from extractors.specialty_classifier import classify_specialty as _c


def c(title, body=None):
    return _c(title, body, v2=True)   # life-support rules are the opt-in v2 (Resus only)


EM, PAED, MSK = "Emergency Medicine", "Paediatrics", "Musculoskeletal & Trauma"


@pytest.mark.parametrize("title,want", [
    ("Advanced Life Support (ALS) 2-day course", EM),
    ("ALS Modular", EM),
    ("Immediate Life Support (ILS)", EM),
    ("ILS Recertification", EM),
    ("e-ILS", EM),
    ("Basic Life Support", EM),
    ("Cardiac arrest management for nurses", EM),
    ("Defibrillation and AED training", EM),
    ("Resuscitation Council UK Annual Update", EM),
    ("Paediatric Immediate Life Support (PILS)", PAED),
    ("PILS Recertification", PAED),
    ("European Paediatric Advanced Life Support (EPALS)", PAED),
    ("Newborn Life Support (NLS)", PAED),
    ("NLS Recertification", PAED),
    ("Advanced Paediatric Life Support", PAED),
    ("Advanced Trauma Life Support (ATLS)", MSK),
    ("ATLS Provider course", MSK),
    ("Heart failure update", "Cardiology"),
    ("Dermatology masterclass", "Dermatology"),
    ("Totals of the specialist year", None),  # 'als' inside words must not match
])
def test_titles(title, want):
    assert c(title, None) == want


def test_title_beats_body():
    assert c("Advanced Life Support", "Paediatric courses menu\nasthma") == EM


NAV = "Paediatric Life Support\nHome\nCourses\nContact us\n"


def test_navigation_lines_ignored():
    body = NAV + "This course teaches the management of hip osteoarthritis and rheumatology clinics."
    assert c("Study day", body) != PAED


def test_prose_body_still_used_when_title_silent():
    body = "A one-day course covering the diagnosis and management of asthma in primary care settings."
    assert c("Study day", body) == "Respiratory"


def test_body_capped():
    body = ("x" * 60 + "\n") * 40 + "This line about psoriasis and eczema is far beyond the cap of the body text."
    assert c("Study day", body) is None


def test_acronyms_title_only():
    assert c("Study day", "Includes an als and bls refresher in the afternoon for all attendees here.") is None


def test_arni_is_paediatrics():
    assert c("ARNI (Advanced Resuscitation of the Newborn Infant) Course", None) == PAED
