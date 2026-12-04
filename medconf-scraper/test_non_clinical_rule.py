"""UX Brief A section 2: ONE non-clinical rule, Python == SQL (public.is_non_clinical)."""
import json
import re
from pathlib import Path

import pytest

from extractors import non_clinical_rule as rule

ROOT = Path(__file__).resolve().parent.parent
SQL = ROOT / "supabase/migrations/20261205000002_reminder_target_today_non_clinical_v4.sql"
SPECIALTIES_JSON = ROOT / "medconf-website/src/lib/taxonomy/specialties.json"


def _sql_parts():
    txt = SQL.read_text()
    arr = re.search(r"lower\(COALESCE\(p_specialty, ''\)\) = ANY \(ARRAY\[(.*?)\]::text\[\]\)", txt, re.S).group(1)
    values = [v.replace("''", "'") for v in re.findall(r"'((?:[^']|'')*)'", arr)]
    spx, body = txt.split("\n          AND COALESCE(p_title, '') !~* '", 1)[1].split("')\n      OR (COALESCE(p_title, '') ~* '", 1)
    inc, rest = body.split("'\n          AND COALESCE(p_title, '') !~* '", 1)
    exc, rest = rest.split("'\n          AND (COALESCE(p_title, '') !~* '", 1)
    mt, rest = rest.split("'\n               OR COALESCE(p_title, '') ~* '", 1)
    mm, rest = rest.split("')\n          AND (COALESCE(p_title, '') !~* '", 1)
    ev, soc = rest.split("'\n               OR COALESCE(p_title, '') ~* '", 1)
    soc = soc.split("'))\n$f$", 1)[0]
    conv = lambda s: s.replace("\\y", r"\b").replace("''", "'")
    return values, conv(inc), conv(exc), conv(ev), conv(soc), conv(spx), conv(mt), conv(mm)


def test_python_rule_equals_sql_rule():
    values, inc, exc, ev, soc, spx, mt, mm = _sql_parts()
    assert rule.INCLUDE_PATTERN == inc
    assert rule.EXCLUDE_PATTERN == exc
    assert rule.EVENT_WORD_PATTERN == ev
    assert rule.SOCIAL_NOUN_PATTERN == soc
    assert rule.SPECIALTY_EXCLUDE_PATTERN == spx
    assert rule.MEETING_PATTERN == mt
    assert rule.MEMBERS_MEETING_PATTERN == mm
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
    v1 = (SQL.parent / "20261204000001_non_clinical.sql").read_text()
    assert "ADD COLUMN IF NOT EXISTS is_non_clinical boolean NOT NULL DEFAULT false" in v1
    assert "BEFORE INSERT OR UPDATE OF conference_name, specialty, event_type" in v1
    assert "(archived, is_non_clinical)" in v1
    assert "IS DISTINCT FROM public.is_non_clinical(conference_name, specialty, event_type)" in txt


def test_rollback_restores_v2_function_verbatim():
    v2 = (SQL.parent / "20261204000005_non_clinical_v2.sql").read_text()
    fn = v2[v2.index("CREATE OR REPLACE FUNCTION public.is_non_clinical"):v2.index("$f$;") + 4]
    assert fn in (SQL.parent / "20261205000001_rollback.sql").read_text()


def test_v4_rollback_restores_v3_function_and_0000_reminder_target_verbatim():
    v3 = (SQL.parent / "20261205000001_non_clinical_v3.sql").read_text()
    fn = v3[v3.index("CREATE OR REPLACE FUNCTION public.is_non_clinical"):v3.index("$f$;") + 4]
    rb = (SQL.parent / "20261205000002_rollback.sql").read_text()
    assert fn in rb
    m0 = (SQL.parent / "20261205000000_auto_reminders.sql").read_text()
    rt = m0[m0.index("CREATE OR REPLACE FUNCTION public.reminder_target"):m0.index("$$;", m0.index("CREATE OR REPLACE FUNCTION public.reminder_target")) + 3]
    assert rt in rb
    assert "> current_date" in rt and ">= current_date" not in rt


def test_reminder_target_counts_today_in_v4():
    txt = SQL.read_text()
    fn = txt[txt.index("CREATE OR REPLACE FUNCTION public.reminder_target"):txt.index("TO service_role;", txt.index("public.reminder_target"))]
    assert fn.count(">= current_date") == 4
    assert "> current_date" not in fn.replace(">= current_date", "")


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
    ("RCPsych in Scotland Working Retired Psychiatrists Group Meeting 2027", "Psychiatry"),
    ("Diploma Ceremony", "Cardiology"),
    ("MRCP(UK) Diploma Ceremony", "Oncology"),
    ("Admission Ceremony", "General Practice"),
    ("Networking breakfast", "General Practice"),
    ("Later Career and Retired Members Festive Lunch", "Medical Leadership"),
    ("Carol Service", "General Practice"),
    ("Christmas Carols and Mince Pies", "General Practice"),
    ("Mince pies and mulled wine evening", "General Practice"),
    ("Faculty Board Meeting", "General Practice"),
    ("Board meeting – members only", "General Practice"),
    ("Faculty Board Meeting 2027", "Cardiology"),
    # specialty route stays on for leadership content (no clinical-teaching word)
    ("Mastering the transition to clinical director", "Medical Leadership"),
    ("Professional Passport: Leadership- Applying the Skills for Clinical Excellence", "Leadership & Management"),
    ("Educational Excellence Symposium 2026", "Leadership & Management"),
    ("Fundamentals of leading others", "Medical Leadership"),
    ("Everyday leadership and management in the NHS", "Medical Leadership"),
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
    ("Ball Lecture 2027", "Cardiology"),
    ("Dinner Symposium: Heart Failure", "Cardiology"),
    ("7th Annual Surgery Section Trainee Quiz Show", "Intensive Care Medicine"),
    ("Christmas lecture 2026: why are teenagers so tired?", "Medical Education / Paediatrics"),
    ("Global Forum on Cardiology", "Intensive Care Medicine"),
    ("Cardiac Reception Mapping Workshop", "Cardiology"),
    ("Retirement - What's next? Retiring with purpose", "General Practice"),
    # finding 2: keyword false positives from the blind review
    ("Dinner Meeting: Advances in Heart Failure", "Cardiology"),
    ("Evening Dinner Talk: Managing AF", "Cardiology"),
    ("Paediatric Dinner Debate: Antibiotics for Sepsis", "Paediatrics"),
    ("Grand Rounds Reception and Case Presentations", "Cardiology"),
    ("Members' Meeting: New NICE Guidance on Hypertension", "Cardiology"),
    ("Diabetes Celebration Day: Insulin Pump Updates", "Diabetes & Endocrinology"),
    ("Quiz Night: Dermatology Spot Diagnoses", "Dermatology"),
    ("Spring Meeting and Dinner", "Cardiology"),
    ("Dinner Symposium on Sepsis", "Intensive Care Medicine"),
    ("Gala Lecture", "Cardiology"),
    ("Breakfast CPD session", "General Practice"),
    ("Dinner Meeting", "Cardiology"),
    ("Carole Smith Memorial Lecture", "Cardiology"),
    ("Advisory board on sepsis guidelines", "Cardiology"),
    ("Advisory board meeting on sepsis guidelines", "Cardiology"),
    ("Pie charts in audit", "Cardiology"),
    # v4: clinical case meetings that contain "board meeting"
    ("Molecular Tumour Board Meeting 2027", "Oncology"),
    ("MDT board meeting", "Oncology"),
    ("Tumor Board meeting", "Oncology"),
    ("Virtual tumour board", "Oncology"),
    ("Multidisciplinary board meeting", "Cardiology"),
    # finding 1: clinical courses tagged "Medical Leadership" / "Leadership & Management"
    ("Update in medicine - Southampton 2027", "Medical Leadership"),
    ("Update in medicine - Cardiff 2027", "Medical Leadership"),
    ("Communication skills for PACES", "Medical Leadership"),
    ("Hospital Major Incident Medical Management and Support (HMIMMS)", "Leadership & Management"),
    ("Hospital Major Incident Medical Management and Support (HMIMMS) — Team Provider", "Leadership & Management"),
    ("Major Incident Medical Management and Support (MIMMS) — 2 Day Course", "Leadership & Management"),
    ("Major Incident Medical Management and Support (MIMMS) — Team Provider", "Leadership & Management"),
    ("Effective teaching skills", "Medical Leadership"),
    ("On-the-job teaching", "Medical Leadership"),
    ("Clinical supervision", "Medical Leadership"),
    ("Educational Supervisor workshop and accreditation", "Medical Leadership"),
    ("Advanced educational supervisory skills", "Medical Leadership"),
    ("Clinical and Educational Supervisor Training", "Medical Leadership"),
    ("Advanced skills for medical educators", "Medical Leadership"),
    ("Introduction to Humanitarian Healthcare Online Course", "Leadership & Management"),
]


@pytest.mark.parametrize("title,spec", CAUGHT)
def test_caught(title, spec):
    assert rule.is_non_clinical(title, spec, "conference") is True


@pytest.mark.parametrize("title,spec", NOT_CAUGHT)
def test_not_caught(title, spec):
    assert rule.is_non_clinical(title, spec, "conference") is False


def test_specialty_route_ignores_keyword_exclusion_words():
    assert rule.is_non_clinical("Clinical Leadership Conference", "Leadership & Management", None) is True
    assert rule.is_non_clinical("Clinical Leadership Conference", "Cardiology", None) is False


def test_none_inputs():
    assert rule.is_non_clinical(None, None, None) is False
