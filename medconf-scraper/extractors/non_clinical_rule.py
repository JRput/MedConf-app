"""ONE Python home of the non-clinical event rule (UX Brief A section 2, owner decision 1).

Must stay IDENTICAL to public.is_non_clinical in
supabase/migrations/20261204000001_non_clinical.sql (Postgres `\\y` == Python `\\b`,
`''` == `'`; the SQL compares the specialty case-insensitively, as does
specialty_taxonomy.canonical_parent). test_non_clinical_rule.py loads the SQL file and
asserts the patterns and the raw-value list are equal, and that the list equals the raw
strings mapping to the `leadership-management` parent in specialties.json.

An event is non-clinical when EITHER
  1. its raw `specialty` string maps to the parent `leadership-management`
     (leadership, management, finance, wellbeing, medico-legal ... for clinicians), OR
  2. its title marks a social or membership-administration event (festive lunch,
     reception, gala, AGM, members' meeting, quiz, fundraiser, awards ceremony ...)
     and does not also carry a clinical/teaching word.
`medical-education` stays clinical. event_type is accepted for signature stability and
is not used by the rule today.

Exclusion decision: a title that names a conference, congress, symposium, course,
workshop, webinar, lecture, masterclass, scientific/abstract/clinical/research content
is a clinical event even when it also says "AGM" or "awards" (e.g. "Annual Conference
and AGM", "Abstract awards session"), so it is NOT caught by keyword. The specialty
route is unaffected by the exclusion.
"""
import re
from typing import Optional

# Raw conferences.specialty values whose canonical parent is `leadership-management`
# (specialties.ts / specialties.json rawToCanonical). Compared case-insensitively.
LEADERSHIP_RAW_VALUES = [
    "Leadership & Management",
    "Medical Leadership",
    "Faculty & Networking",
    "Finance & Pensions",
    "Risk Management",
    "Medico-Legal",
    "Professionalism & Ethics",
    "Wellbeing",
    "Leadership, Management & Professional Practice",
]

INCLUDE_PATTERN = (
    r"(\b(christmas|xmas|festive|summer|winter|spring|autumn|holiday)\s+(lunch|dinner|party|drinks|social|celebration|supper|tea|fair|market)\b"
    r"|\bretire(d|ment)\s+(members?|doctors?|fellows?|social|lunch|dinner|group)\b"
    r"|\bretired\b.*\b(group|members?|social)\b"
    r"|\bagm\b"
    r"|\bannual\s+general\s+meeting\b"
    r"|\bmembers?['’]?s?['’]?\s+(meeting|forum|evening|lunch|dinner|social|drinks|reception|celebration)\b"
    r"|\bnetworking\s+(drinks|dinner|lunch|reception|social)\b"
    r"|\breceptions?\b"
    r"|\bgala\b"
    r"|\b(annual|charity|summer|winter|gala|president['’]?s?|hospital)\s+ball\b"
    r"|\bball\s+(20\d\d|night)\b"
    r"|\bcarol\s+(service|concert|celebration)\b"
    r"|\b(quiz|ceilidh|fundrais(er|ers|ing)|escape\s+room)\b"
    r"|\bburns\s+(night|supper)\b"
    r"|\b(wellbeing|charity|sponsored|fun)\s+(walk|run)\b"
    r"|\bawards?\s+(ceremony|ceremonies|dinner|night|evening|lunch|presentation)\b"
    r"|\bdinner\b"
    r"|\bcelebration\b"
    r"|\bsocial\b(?!\s+(care|work|media|prescribing|determinants?|inequalit\w+|justice|medicine|history|science|psychiatry|anxiety|communication|cognition|emotional))"
    r")"
)
EXCLUDE_PATTERN = (
    r"\b(symposi\w+|course|workshop|webinar|lecture|masterclass|scientific|abstracts?|clinical|research|study\s+day|training|teaching|update|seminar|guidelines?|surgery|surgical|cancer|oncology|cardiology|patient|simulation|exam\w*)\b"
)

# "conference"/"congress" exclude only when no social noun is present: "Annual Conference
# and AGM" stays clinical, but "Conference Dinner" / "Congress Gala Dinner" are social.
EVENT_WORD_PATTERN = r"\b(conference|congress)\b"
SOCIAL_NOUN_PATTERN = r"\b(dinner|lunch|gala|ball|reception|drinks)\b"

_INCLUDE = re.compile(INCLUDE_PATTERN, re.I)
_EXCLUDE = re.compile(EXCLUDE_PATTERN, re.I)
_EVENT_WORD = re.compile(EVENT_WORD_PATTERN, re.I)
_SOCIAL_NOUN = re.compile(SOCIAL_NOUN_PATTERN, re.I)
_LEADERSHIP_LOWER = frozenset(v.lower() for v in LEADERSHIP_RAW_VALUES)


def is_non_clinical_specialty(specialty: Optional[str]) -> bool:
    return (specialty or "").lower() in _LEADERSHIP_LOWER


def is_non_clinical_title(title: Optional[str]) -> bool:
    t = title or ""
    return (bool(_INCLUDE.search(t)) and not _EXCLUDE.search(t)
            and (not _EVENT_WORD.search(t) or bool(_SOCIAL_NOUN.search(t))))


def is_non_clinical(title: Optional[str], specialty: Optional[str], event_type: Optional[str] = None) -> bool:
    return is_non_clinical_specialty(specialty) or is_non_clinical_title(title)
