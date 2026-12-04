"""UX Brief A section 2: ONE non-clinical rule, Python == SQL (public.is_non_clinical)."""
import json
import re
from pathlib import Path

import pytest

from extractors import non_clinical_rule as rule

ROOT = Path(__file__).resolve().parent.parent
SQL = ROOT / "supabase/migrations/20261204000001_non_clinical.sql"
SPECIALTIES_JSON = ROOT / "medconf-website/src/lib/taxonomy/specialties.json"


def _sql_parts():
    txt = SQL.read_text()
    arr = re.search(r"lower\(COALESCE\(p_specialty, ''\)\) = ANY \(ARRAY\[(.*?)\]::text\[\]\)", txt, re.S).group(1)
    values = [v.replace("''", "'") for v in re.findall(r"'((?:[^']|'')*)'", arr)]
    body = txt.split("OR (COALESCE(p_title, '') ~* '", 1)[1]
    inc, rest = body.split("'\n          AND COALESCE(p_title, '') !~* '", 1)
    exc, rest = rest.split("'\n          AND (COALESCE(p_title, '') !~* '", 1)
    ev, soc = rest.split("'\n               OR COALESCE(p_title, '') ~* '", 1)
    soc = soc.split("'))\n$f$", 1)[0]
    conv = lambda s: s.replace("\\y", r"\b").replace("''", "'")
    return values, conv(inc), conv(exc), conv(ev), conv(soc)


def test_python_rule_equals_sql_rule():
    values, inc, exc, ev, soc = _sql_parts()
    assert rule.INCLUDE_PATTERN == inc
    assert rule.EXCLUDE_PATTERN == exc
    assert rule.EVENT_WORD_PATTERN == ev
    assert rule.SOCIAL_NOUN_PATTERN == soc
    assert values == [v.lower() for v in rule.LEADERSHIP_RAW_VALUES]


def test_raw_values_equal_taxonomy_leadership_parent():
    data = json.loads(SPECIALTIES_JSON.read_text())
    expected = sorted(raw for raw, parent in data["rawToCanonical"].items() if parent == "leadership-management")
    assert sorted(rule.LEADERSHIP_RAW_VALUES) == expected
    import specialty_taxonomy
    assert sorted(specialty_taxonomy.raw_values_for("leadership-management")) == expected


def test_sql_function_signature_and_grants():
    txt = SQL.read_text()
    assert "public.is_non_clinical(p_title text, p_specialty text, p_event_type text)" in txt
    assert "IMMUTABLE" in txt
    assert "GRANT EXECUTE ON FUNCTION public.is_non_clinical(text, text, text) TO service_role" in txt
    assert "ADD COLUMN IF NOT EXISTS is_non_clinical boolean NOT NULL DEFAULT false" in txt
    assert "BEFORE INSERT OR UPDATE OF conference_name, specialty, event_type" in txt
    assert "(archived, is_non_clinical)" in txt


CAUGHT = [
    ("RCGP Later Career and Retired Members Festive Lunch", "General Practice"),
    ("Later Career and Retired Members Festive Lunch", "General Practice"),
    ("Mersey Registrars Festive Party 2026", "General Practice"),
    ("RCGP Awards Evening | 29 January 2027", "General Practice"),
    ("Athena Swan Ireland Awards Ceremony 2026", "Cardiology"),
    ("Intensive Care Society Annual Members Meeting 2026", "Intensive Care Medicine"),
    ("College of ICM Annual Members’ Meeting", "Intensive Care Medicine"),
    ("Society AGM 2027", "Cardiology"),
    ("Annual General Meeting", "Cardiology"),
    ("Summer Drinks Reception", "Cardiology"),
    ("Annual Charity Ball", "Cardiology"),
    ("Trainees' Pub Quiz", "Cardiology"),
    ("Yorkshire IMG Social Dinner", "General Practice"),
    ("Burns Night celebration", "General Practice"),
    ("Wessex Faculty First 5 Social - Escape Room", "General Practice"),
    ("Fundraiser Gala Night", None),
    ("Conference Dinner", "General Practice"),
    ("Congress Gala Dinner", "Cardiology"),
    ("Annual Conference Drinks Reception", "Oncology"),
    ("Leadership in Clinical Practice", "Leadership & Management"),
    ("Leadership in Clinical Practice", "medical leadership"),
    ("Advance HE Governors Programme", "Wellbeing"),
]
NOT_CAUGHT = [
    ("Medical Education Conference", "Medical Education"),
    ("Leadership in Clinical Practice", "Medical Education"),
    ("Leadership in Clinical Practice", "Cardiology"),
    ("ESMO Congress 2027", "Oncology"),
    ("Annual Conference and AGM", "Cardiology"),
    ("Congress Programme and AGM", "Cardiology"),
    ("Abstract Awards Session", "Oncology"),
    ("Oncology Awards session", "Oncology"),
    ("Social Care and General Practice Update", "General Practice"),
    ("Public Health Social Care SIG: Launch Event", "Public Health"),
    ("Lunch and Learn - G6PD Deficiency and Diabetes Care", "Diabetes & Endocrinology"),
    ("MRCP(UK) Diploma Ceremony", "Oncology"),
    ("Ball Lecture 2027", "Cardiology"),
    ("Dinner Symposium: Heart Failure", "Cardiology"),
    ("7th Annual Surgery Section Trainee Quiz Show", "Intensive Care Medicine"),
    ("Christmas lecture 2026: why are teenagers so tired?", "Medical Education / Paediatrics"),
    ("Global Forum on Cardiology", "Intensive Care Medicine"),
    ("Cardiac Reception Mapping Workshop", "Cardiology"),
    ("Retirement - What's next? Retiring with purpose", "General Practice"),
]


@pytest.mark.parametrize("title,spec", CAUGHT)
def test_caught(title, spec):
    assert rule.is_non_clinical(title, spec, "conference") is True


@pytest.mark.parametrize("title,spec", NOT_CAUGHT)
def test_not_caught(title, spec):
    assert rule.is_non_clinical(title, spec, "conference") is False


def test_specialty_route_ignores_exclusion_words():
    assert rule.is_non_clinical("Clinical Leadership Conference", "Leadership & Management", None) is True
    assert rule.is_non_clinical("Clinical Leadership Conference", "Cardiology", None) is False


def test_none_inputs():
    assert rule.is_non_clinical(None, None, None) is False
