"""UX-B X5: teaching/supervision/exam titles filed under leadership specialties become Medical Education."""
import pytest
from extractors.rcp import retag_medical_education as rcp_rule
from extractors.rcpsych import retag_medical_education as rcpsych_rule

TEACH = [
    "Effective teaching skills", "Communication skills for PACES", "Educational Supervisor workshop and accreditation",
    "Update in medicine - Southampton 2027", "Advanced skills for medical educators", "On-the-job teaching",
    "Clinical supervision", "Clinical and Educational Supervisor Training", "MRCP exam preparation course",
    "Simulation faculty course",
]
LEAD = [
    "Mastering the transition to clinical director", "Leadership course for new consultants",
    "Managing difficult conversations", "Medical leadership in a time of change", "Finance for clinicians",
    "Negotiation skills", "Building resilient teams", "Strategic thinking for senior doctors",
]


@pytest.mark.parametrize("rule", [rcp_rule, rcpsych_rule])
@pytest.mark.parametrize("title", TEACH)
@pytest.mark.parametrize("spec", ["Medical Leadership", "Leadership & Management", "medical leadership"])
def test_teaching_retagged(rule, title, spec):
    assert rule(title, spec) == "Medical Education"


@pytest.mark.parametrize("rule", [rcp_rule, rcpsych_rule])
@pytest.mark.parametrize("title", LEAD)
def test_leadership_stays(rule, title):
    assert rule(title, "Medical Leadership") == "Medical Leadership"


@pytest.mark.parametrize("rule", [rcp_rule, rcpsych_rule])
def test_other_specialty_untouched(rule):
    assert rule("Effective teaching skills", "Cardiology") == "Cardiology"
    assert rule("Effective teaching skills", None) is None
