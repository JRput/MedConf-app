"""UX-B X5 for ALSG (source 24): MIMMS/major-incident and teaching titles -> Medical Education."""
import pytest
from extractors.alsg import retag_medical_education as rule

TEACH = [
    "Hospital Major Incident Medical Management and Support (HMIMMS)", "Major Incident Medical Management and Support (MIMMS) — 2 Day Course",
    "Major Incident Medical Management and Support (MIMMS) — Team Provider", "Generic Instructor Course: teaching skills",
    "Advanced Life Support Provider", "Paediatric Simulation Training", "Instructor supervision day", "ALS exam refresher",
]
LEAD = [
    "Mastering the transition to clinical director", "Leadership course for new consultants", "Medical leadership essentials",
    "Managing a clinical service", "Finance for clinicians", "Negotiation skills", "Building high-performing teams",
    "Strategic thinking for senior doctors",
]


@pytest.mark.parametrize("title", TEACH)
@pytest.mark.parametrize("spec", ["Leadership & Management", "Medical Leadership"])
def test_retagged(title, spec):
    assert rule(title, spec) == "Medical Education"


@pytest.mark.parametrize("title", LEAD)
def test_stays(title):
    assert rule(title, "Leadership & Management") == "Leadership & Management"


def test_non_leadership_untouched():
    assert rule("Major Incident course", "Emergency Medicine") == "Emergency Medicine"
