"""ONE Python home of the non-clinical event rule (UX Brief A section 2, owner decision 1).

Must stay IDENTICAL to public.is_non_clinical in
supabase/migrations/20261205000002_reminder_target_today_non_clinical_v4.sql (v1/v2: 20261204000001; v3: 20261205000001; Postgres `\\y` == Python `\\b`,
`''` == `'`; the SQL compares the specialty case-insensitively, as does
specialty_taxonomy.canonical_parent). test_non_clinical_rule.py loads the SQL file and
asserts the patterns and the raw-value list are equal, and that the list equals the raw
strings mapping to the `leadership-management` parent in specialties.json.

An event is non-clinical when EITHER
  1. its raw `specialty` string maps to the parent `leadership-management`
     (leadership, management, finance, wellbeing, medico-legal ... for clinicians) AND
     the title carries no clinical-teaching word (SPECIALTY_EXCLUDE_PATTERN), OR
  2. its title marks a social or membership-administration event (festive lunch,
     reception, gala, AGM, members' meeting, quiz, fundraiser, awards ceremony ...)
     and does not also carry a clinical/teaching word.
`medical-education` stays clinical. event_type is accepted for signature stability and
is not used by the rule today.

Exclusion decision: a title that names a conference, congress, symposium, course,
workshop, webinar, lecture, masterclass, scientific/abstract/clinical/research content
is a clinical event even when it also says "AGM" or "awards" (e.g. "Annual Conference
and AGM", "Abstract awards session"), so it is NOT caught by keyword.
v2 (2026-12-04, blind-review fix) exclusion words added to the keyword route:
talk, debate, grand rounds, guidance, nice, updates (plural), diagnos*, case, advances,
managing, insulin, antibiotic*. A title with "meeting" is caught only when it is an
AGM / annual general meeting / members' meeting / retired-members group ("Spring Meeting and Dinner" and
"Dinner Meeting: ..." are society scientific meetings). dinner/reception do not count
when immediately followed by meeting/talk/debate/symposium. New catches: diploma /
admission / graduation / degree / prize / medal ceremony, networking breakfast.
Specialty route: RCP and ALSG file clinical courses under "Medical Leadership" /
"Leadership & Management", so the route is subject to SPECIALTY_EXCLUDE_PATTERN
(clinical-teaching words only; deliberately NOT bare course/workshop/webinar/
symposium/conference/clinical/educational, which Advance HE leadership events use):
update in medicine, paces, mimms/hmimms, major incident, teach*, supervis*, educators,
trainer(s)/training, medicine, surgery/surgical, resuscitation, life support,
simulation, exam*, humanitarian. "Clinical director" and "Skills for Clinical
Excellence" leadership courses therefore stay non-clinical.
v3 (2026-12-05, owner keywords): carols, mince pies, board meeting / faculty board meeting
(a board meeting passes the "meeting" gate like an AGM; "Advisory board on ..." has no "board
meeting" so stays clinical; "Carole" is not "carols").
v4 (2026-12-05, UX Brief B review): clinical case-meeting exclusion words added to the keyword route:
tumou?r board, mdt, multidisciplinary, case review/discussion (case alone was already excluded). A tumour
board / MDT meeting is clinical even though "board meeting" passes the meeting gate; "Faculty Board Meeting"
and "Board meeting - members only" stay non-clinical.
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
    r"|\bnetworking\s+(drinks|dinner|lunch|reception|social|breakfast)\b"
    r"|\breceptions?\b(?!\s+(meeting|talk|debate|symposi\w*))"
    r"|\bgala\b"
    r"|\b(annual|charity|summer|winter|gala|president['’]?s?|hospital)\s+ball\b"
    r"|\bball\s+(20\d\d|night)\b"
    r"|\bcarol\s+(service|concert|celebration)\b"
    r"|\bcarols\b"
    r"|\bmince\s+pies?\b"
    r"|\b(faculty\s+)?board\s+meetings?\b"
    r"|\b(quiz|ceilidh|fundrais(er|ers|ing)|escape\s+room)\b"
    r"|\bburns\s+(night|supper)\b"
    r"|\b(wellbeing|charity|sponsored|fun)\s+(walk|run)\b"
    r"|\bawards?\s+(ceremony|ceremonies|dinner|night|evening|lunch|presentation)\b"
    r"|\b(diploma|admissions?|graduation|degree|prize|medal)\s+ceremon(y|ies)\b"
    r"|\bdinner\b(?!\s+(meeting|talk|debate|symposi\w*))"
    r"|\bcelebration\b"
    r"|\bsocial\b(?!\s+(care|work|media|prescribing|determinants?|inequalit\w+|justice|medicine|history|science|psychiatry|anxiety|communication|cognition|emotional))"
    r")"
)
EXCLUDE_PATTERN = (
    r"\b(symposi\w+|course|workshop|webinar|lecture|masterclass|scientific|abstracts?|clinical|research|study\s+day|training|teaching|updates?|seminar|guidelines?|surgery|surgical|cancer|oncology|cardiology|patient|simulation|exam\w*"
    r"|talk|debate|grand\s+rounds|guidance|nice|diagnos\w*|case|advances|managing|insulin|antibiotic\w*"
    r"|tumou?r\s+board|mdt|multidisciplinary|case\s+(review|discussion))\b"
)

# "conference"/"congress" exclude only when no social noun is present: "Annual Conference
# and AGM" stays clinical, but "Conference Dinner" / "Congress Gala Dinner" are social.
# A title with "meeting" is society business only when it is an AGM / members' meeting.
MEETING_PATTERN = r"\bmeeting\b"
MEMBERS_MEETING_PATTERN = r"\b(agm|annual\s+general\s+meeting|members?['’]?s?['’]?\s+meeting|board\s+meetings?|retired)\b"

# Specialty route: clinical-teaching words that keep a "Medical Leadership" row clinical.
SPECIALTY_EXCLUDE_PATTERN = (
    r"\b(update\s+in\s+medicine|paces|h?mimms|major\s+incident|teach\w*|supervis\w*|educators?"
    r"|trainers?|training|medicine|surgery|surgical|resuscitation|life\s+support|simulation|exam\w*|humanitarian)\b"
)

EVENT_WORD_PATTERN = r"\b(conference|congress)\b"
SOCIAL_NOUN_PATTERN = r"\b(dinner|lunch|gala|ball|reception|drinks)\b"

_INCLUDE = re.compile(INCLUDE_PATTERN, re.I)
_EXCLUDE = re.compile(EXCLUDE_PATTERN, re.I)
_MEETING = re.compile(MEETING_PATTERN, re.I)
_MEMBERS_MEETING = re.compile(MEMBERS_MEETING_PATTERN, re.I)
_SPEC_EXCLUDE = re.compile(SPECIALTY_EXCLUDE_PATTERN, re.I)
_EVENT_WORD = re.compile(EVENT_WORD_PATTERN, re.I)
_SOCIAL_NOUN = re.compile(SOCIAL_NOUN_PATTERN, re.I)
_LEADERSHIP_LOWER = frozenset(v.lower() for v in LEADERSHIP_RAW_VALUES)


def is_non_clinical_specialty(specialty: Optional[str]) -> bool:
    return (specialty or "").lower() in _LEADERSHIP_LOWER


def is_non_clinical_specialty_route(title: Optional[str], specialty: Optional[str]) -> bool:
    return is_non_clinical_specialty(specialty) and not _SPEC_EXCLUDE.search(title or "")


def is_non_clinical_title(title: Optional[str]) -> bool:
    t = title or ""
    return (bool(_INCLUDE.search(t)) and not _EXCLUDE.search(t)
            and (not _MEETING.search(t) or bool(_MEMBERS_MEETING.search(t)))
            and (not _EVENT_WORD.search(t) or bool(_SOCIAL_NOUN.search(t))))


def is_non_clinical(title: Optional[str], specialty: Optional[str], event_type: Optional[str] = None) -> bool:
    return is_non_clinical_specialty_route(title, specialty) or is_non_clinical_title(title)
