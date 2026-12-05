"""Tests for description_quality.py (UX_ROADMAP/TICKET_DESCRIPTIONS.md, D1).

Fixtures in test_fixtures/descriptions/real_rows.json are the stored production
texts of the ticket's audit ids (read-only fetch 2026-12-05; no personal data).
"""
import json
import os

import pytest

from description_quality import (
    BROKEN_REASONS, REASONS, check_description, logistics_contradictions,
    passes_style, style_issues,
)

_FX = os.path.join(os.path.dirname(__file__), "test_fixtures", "descriptions", "real_rows.json")
ROWS = {r["id"]: r for r in json.load(open(_FX, encoding="utf-8"))}


def run(row, **kw):
    return check_description(
        row["description"], title=row["conference_name"], start_date=row.get("start_date"),
        end_date=row.get("end_date"), city=row.get("city"), venue_name=row.get("venue_name"), **kw)


# ---- real examples from the ticket, one expected reason each ---------------------

@pytest.mark.parametrize("rid,reason", [
    (206, "too_thin"),          # RCGP thin
    (540, "truncated"),         # RCSEng "...navigated the r…"
    (968, "truncated"),         # RCR "...delegates are invited to"
    (1096, "junk_markup"),      # SABCS heading run (also cut "prem")
    (2668, "junk_markup"),      # ERS JSON-LD
    (2669, "junk_markup"),
    (2698, "junk_markup"),      # BSGE URL
    (2705, "fees_admin"),       # RCOG key dates
    (2728, "wrong_edition"),    # 38th vs 39th Pathology
    (2814, "wrong_edition"),    # ESOC/BIASP 2021 + Ukraine
    (3195, "wrong_edition"),    # UKITE 2025 on a 2026 event
    (4023, "wrong_edition"),    # held on 25 February 2026 on a 2027 event
    (4111, "fees_admin"),       # BIA VAT
])
def test_real_rows_fail_with_reason(rid, reason):
    res = run(ROWS[rid])
    assert not res.ok and res.reason == reason, (rid, res)
    assert res.detail


def test_590_rcem_hedged_filler_and_raw_json_tail():
    # The stored 590 text is now LLM hedging; the audit saw raw JSON at its end.
    assert run(ROWS[590]).reason == "template"
    t = ("Information regarding preparation for ACP credentialing for advanced clinical practitioners in emergency "
         "medicine and the supporting portfolio. {\"@context\":\"https://schema.org\",\"@type\":\"Event\"}")
    assert check_description(t, title="Preparing for ACP credentialing").reason == "junk_markup"


# ---- each reason code ------------------------------------------------------------

def test_empty():
    for t in (None, "", "   \n ", "...", "-"):
        assert check_description(t, title="X").reason == "empty"


TEMPLATES = [
    ("EEG Bootcamp", "EEG Bootcamp: an anaesthesiology and intensive care meeting listed in the ESAIC events calendar. "
     "The event website has the programme and registration."),
    ("DVC/PVC Educational Excellence Network 19 November 2026",
     "DVC/PVC Educational Excellence Network 19 November 2026: an Advance HE Member Benefit Event running "
     "19 Nov 2026, delivered online. See the booking page for programme details."),
    ("7th World Congress of Dermoscopy",
     "7th World Congress of Dermoscopy in Lyon, France. Dermatology meeting listed on the EADV events calendar."),
    ("ESMO Preceptorship on Brain Tumours 2027: Lugano",
     "ESMO Preceptorship on Brain Tumours 2027: Lugano is an ESMO educational meeting for oncology professionals "
     "running 2027-06-25 to 2027-06-26. Held in Lugano. Registration and full details on the ESMO meeting calendar."),
    ("ESMIT Live Webinar “Neuroimaging in the diagnosis of movement disorders”",
     "ESMIT Live Webinar “Neuroimaging in the diagnosis of movement disorders”: online event organised by EANM, "
     "17 September 2027. ESMIT provides education within the field of nuclear medicine."),
    ("ESMO Asia Congress 2026", "The ESMO Asia Congress 2026 will take place from 4 to 6 December 2026 in Singapore."),
]


@pytest.mark.parametrize("title,text", TEMPLATES)
def test_template(title, text):
    res = check_description(text, title=title, start_date="2026-12-04", end_date="2026-12-06", city="Singapore")
    assert not res.ok and res.reason == "template", res


def test_fees_admin():
    for t in ("Early Bird tickets are now available for the Spring Conference. Book before 31 January to save on your place.",
              "All prices are VAT exempt. Members benefit from significantly reduced rates."):
        assert check_description(t, title="Spring Conference").reason == "fees_admin"


def test_junk_markup_variants():
    t = "Cookies help us. We use cookies to enhance your browsing experience on this website for our visitors today."
    assert check_description(t, title="X Y Z").reason == "junk_markup"
    assert check_description("Welcome to the programme <div class=\"x\">Register</div> for the meeting of surgeons around the world",
                             title="X").reason == "junk_markup"
    assert check_description("Registration Bursaries Accreditation Overview Registration Bursaries Accreditation",
                             title="Virtual school").reason == "junk_markup"
    assert check_description("Please email us at office@society.org.uk", title="X").reason == "junk_markup"
    assert check_description("Dial in for live support. Meeting ID: 000 000 000 Passcode: XXXXXXXX", title="X").reason == "junk_markup"
    assert check_description("It appears that your current network does not allow connection to the CDN required for this service.",
                             title="Course").reason == "junk_markup"


def test_truncated_variants():
    long_ok = ("This course teaches surgical trainees the core principles of safe laparoscopic technique through "
               "supervised simulation, case discussion and structured feedback from experienced consultant faculty")
    assert check_description(long_ok, title="Laparoscopic course").reason == "truncated"
    assert check_description(long_ok + " and…", title="Laparoscopic course").reason == "truncated"
    assert check_description(long_ok + " and the.", title="Laparoscopic course").reason == "truncated"
    assert check_description(long_ok + ".", title="Laparoscopic course").ok


def test_too_thin_and_title_only():
    assert check_description("A short course for nurses.", title="Nurse course").reason == "too_thin"
    assert check_description("Nurse course for you.", title="Nurse course for you.").reason in ("too_thin", "template")


def test_wrong_edition_variants():
    t = ("The annual symposium brings together clinicians and researchers to discuss advances in cardiac imaging, "
         "with talks on CT, MRI and echocardiography for the whole multidisciplinary team.")
    assert check_description(t, title="Cardiac Imaging Symposium 2027", start_date="2027-05-01").ok
    assert check_description(t + " The 2025 symposium took place in Leeds.", title="Cardiac Imaging Symposium 2027",
                             start_date="2027-05-01").reason == "wrong_edition"
    # a 2026 pre-event admin date on a 2027 event is not a wrong edition
    assert check_description(t + " Abstracts open on 1 December 2026.", title="Cardiac Imaging Symposium 2027",
                             start_date="2027-05-01", strict_style=False).ok
    r = check_description("The 38th European Congress of Pathology brings together pathologists from across the continent to "
                          "discuss diagnostic advances, molecular pathology and digital tools for modern laboratories.",
                          title="39th European Congress of Pathology", start_date="2027-09-04")
    assert r.reason == "wrong_edition" and "38" in r.detail


def test_other_event():
    t = ("The Brazilian Society of Cardiology hosts its 2026 annual congress, a week of lectures on heart failure "
         "management, hypertension and preventive cardiology for general physicians and specialists across the region.")
    r = check_description(t, title="Retinal Imaging Masterclass")
    assert r.reason == "other_event", r
    assert check_description(t, title="Heart Failure Week", strict_style=False).ok  # subject overlap


@pytest.mark.parametrize("rid", [2861, 1753, 3326, 3811])
def test_other_event_false_positives_pass(rid):
    # 2861 lists assessment methods (ACAT), 1753 / 3326 / 3811 name the row's own organiser
    row = ROWS[rid]
    res = run(row, organiser=[row.get("society")])
    assert res.reason != "other_event", (rid, res)
    if rid != 1753:      # 1753 names "Royal College of Psychiatrists": needs the source society (RCPsych) to be recognised
        assert run(row).reason != "other_event", (rid, "without the organiser hint")


def test_other_event_webinar_blurb_on_a_congress_4325():
    row = ROWS[4325]
    assert run(row, organiser=[row.get("society")]).reason == "other_event"
    assert run(row).reason == "other_event"
    # the congress' own text about its own organiser, or a course titled course, is not flagged
    ok = ("This annual congress brings together orthopaedic surgeons and trainees for three days of lectures on "
          "arthroplasty, trauma and spinal surgery, with workshops and a trade exhibition for the whole team.")
    assert check_description(ok, title="BOA Annual Congress", strict_style=False).reason != "other_event"
    ws = ("This workshop is a collaboration between BOTA and the NJR aiming to inform trainees about registry data "
          "and research opportunities in orthopaedic surgery across the whole country.")
    assert check_description(ws, title="NJR Registry Workshop", strict_style=False).reason != "other_event"


def test_other_event_requires_an_event_and_not_own_organiser():
    t = ("Delegates also attend the Royal College of Surgeons annual meeting 2026 for a week of lectures on "
         "wound care, sutures and theatre safety for general surgeons and trainees across the region.")
    assert check_description(t, title="Retinal Imaging Masterclass").reason == "other_event"
    assert check_description(t, title="Retinal Imaging Masterclass", organiser=["RCS"]).reason != "other_event"
    assert check_description(t.replace(" annual meeting 2026", " guidance"), title="Retinal Imaging Masterclass").reason != "other_event"


def test_2814_still_fails():
    assert run(ROWS[2814]).reason == "wrong_edition"


def test_dangling_copula_is_not_truncated_and_entities_are_not_junk():
    assert run(ROWS[1548]).reason != "truncated"
    assert run(ROWS[4277]).reason != "junk_markup"
    t = ("A practical course for trainees covering assessment, feedback and teaching skills, with small-group work "
         "and case discussion; the course is open to every specialty and the other courses are available")
    assert check_description(t + " too.", title="Teaching skills course").reason != "truncated"
    assert check_description(t + " and the", title="Teaching skills course").reason == "truncated"


def test_null_on_no_good_is_the_harmful_set():
    from description_quality import NULL_ON_NO_GOOD
    assert NULL_ON_NO_GOOD == {"empty", "junk_markup", "wrong_edition", "template", "fees_admin", "other_event", "truncated"}
    assert not {"too_thin", "contains_logistics"} & NULL_ON_NO_GOOD


def test_contains_logistics_strict_and_soft():
    t = ("This two-day course covers laparoscopic suturing, energy devices and safe entry for surgical trainees, with "
         "supervised simulation and structured feedback. It runs on 12 March 2027 at the Royal Hospital.")
    assert check_description(t, title="Laparoscopic suturing course", start_date="2027-03-12").reason == "contains_logistics"
    soft = check_description(t, title="Laparoscopic suturing course", start_date="2027-03-12", strict_style=False)
    assert soft.ok and soft.flags == ("contains_logistics",)
    assert logistics_contradictions(t, start_date="2027-03-12", end_date="2027-03-13") == []
    bad = logistics_contradictions(t, start_date="2027-04-02", end_date="2027-04-03")
    assert bad and bad[0].startswith("date contradicts")


def test_reason_codes_documented_and_stable():
    assert REASONS == ("empty", "junk_markup", "wrong_edition", "template", "fees_admin", "other_event",
                       "truncated", "too_thin", "contains_logistics")
    assert "contains_logistics" not in BROKEN_REASONS


# ---- D4: contradiction helper ------------------------------------------------------

def test_contradictions_dates_prices_places():
    r = ROWS[4023]
    c = logistics_contradictions(r["description"], start_date=r["start_date"], end_date=r["end_date"],
                                 city=r["city"], venue_name=r["venue_name"])
    kinds = " ".join(c)
    assert "date contradicts" in kinds and "place contradicts" in kinds
    t = "Fees start at £250 for members."
    assert logistics_contradictions(t, prices=[250]) == []
    assert logistics_contradictions(t, prices=[300, 400])[0].startswith("price contradicts")
    assert logistics_contradictions(t, prices=None) == []
    assert logistics_contradictions("Held on 3 May 2027 in Leeds.", start_date=None, city=None) == []
    assert logistics_contradictions("Held in Leeds on 3 May 2027.", start_date="2027-05-03", city="Leeds") == []


# ---- style gate for the rewrite tool ------------------------------------------------

GOOD_STYLE = ("This course introduces surgical trainees to the core principles of laparoscopic suturing and safe entry. "
              "It combines short talks with supervised simulation and structured feedback from consultant faculty. "
              "It is aimed at core and higher surgical trainees preparing for independent operating.")


def test_passes_style():
    assert passes_style(GOOD_STYLE)
    assert any("sentences" in i for i in style_issues("One sentence only that is far too short."))
    assert any("words" in i for i in style_issues("First sentence here. Second sentence here."))
    assert any("logistics" in i for i in style_issues(GOOD_STYLE + " It runs on 3 May 2027."))
    assert not passes_style(GOOD_STYLE.replace("laparoscopic", "£250 laparoscopic"))
    assert style_issues("") == ["empty"]


# ---- GOOD descriptions that must pass ----------------------------------------------

GOOD = [
    ("Train the Trainer Course- Live Online",
     "This live online course equips surgeons with the skills to teach surgical techniques effectively, focusing on "
     "evidence-based methods, non-technical skills, and professionalism to improve training in the operating room."),
    ("Perinatal Symposium: Current and future management of Perinatal Group B Streptococcus in the UK",
     "The theme of this year's Perinatal Symposium is Group B Strep. The findings from the GBS3 trial are still "
     "unpublished but will shape the evidence the UK National Screening Committee will use to decide whether "
     "universal screening should be introduced."),
    ("The Clinical Learning Environment",
     "This short online course develops understanding of workplace learning and focuses on the distinctive "
     "characteristics of the clinical learning environment, enabling participants to enhance learning experiences "
     "and contribute to their professional development as trainers."),
    ("ESMO Summit Africa 2027",
     "Created for oncology professionals in Africa by international and local key opinion leaders, the Summit will "
     "put into context the most significant treatment advances in cancer care across the continent."),
    ("BSO (The British Society of Otology) Balance Course 2027",
     "This course is designed to provide ENT surgeons of all grades with the essential tools and everything you need "
     "to know in order to confidently diagnose and treat the range of common balance disorders seen in general ENT practice."),
    ("Translational Cancer Research for Basic Scientists Workshop",
     "Join us for an intensive week-long introduction to translational cancer research, tailored for basic scientists "
     "who are predoctoral students, postdoctoral fellows and early-career scientists transitioning to translational research."),
    ("Personal Development Course 5 – 26/27",
     "The only training course for external examiners in the UK, this two-part online course aims to support the "
     "comparability of degree standards across the HE Sector."),
    ("RCR Portfolio Pathway Drop-in Clinic, 12 January 2027",
     "Dial in for live Portfolio Pathway Support. This is an open drop-in session; you’re welcome to join without "
     "registering. However, if you choose to register, you'll receive the event link via email along with reminder emails."),
    ("BSCCP Online OSCE Preparation Course",
     "Prepare with confidence for your BSCCP Colposcopy OSCE examination through this intensive one-day interactive "
     "preparation course, specifically designed to support candidates approaching their final OSCE assessment."),
    ("ECTRIMS 2027",
     "For more than four decades, the ECTRIMS Congress has brought together the international multiple sclerosis "
     "community to share new science, exchange ideas and build collaborations that advance research, treatment and care."),
    ("Heart Failure 2027",
     "Heart Failure 2027 organised by the Heart Failure Association of the ESC is the world's leading congress for the "
     "global community of cardiologists, researchers, nurses and allied professionals, with a multidisciplinary programme."),
    ("Complex Cases in Respiratory Medicine",
     "A case-based course for respiratory registrars and consultants, using interactive discussion of difficult "
     "diagnoses, interstitial lung disease and sleep medicine to sharpen clinical reasoning and multidisciplinary decisions."),
]


@pytest.mark.parametrize("title,text", GOOD)
def test_good_descriptions_pass(title, text):
    res = check_description(text, title=title, start_date="2027-02-03", end_date="2027-02-04")
    assert res.ok, (title, res)


def test_advance_he_external_examiners_full_text_is_style_only():
    r = {"conference_name": "Personal Development Course 5 – 26/27", "start_date": "2027-02-19", "end_date": "2027-02-26",
         "description": "The only training course for external examiners in the UK, this two-part online course aims to "
         "support the comparability of degree standards across the HE Sector. The modules will run from 09:15 to 13:00 "
         "on 19 & 26 February 2027."}
    assert run(r).reason == "contains_logistics"            # owner style: no dates
    soft = run(r, strict_style=False)
    assert soft.ok and "contains_logistics" in soft.flags   # accurate, not broken
    assert logistics_contradictions(r["description"], start_date="2027-02-19", end_date="2027-02-26") == []


def test_rcr_dropin_stored_text_has_meeting_credentials():
    # The stored drop-in text ends "...Join the meeting here Meeting ID: ... Passcode: ..." (13 rows): broken.
    t = ("Dial in for live Portfolio Pathway Support. This is an open drop-in session; you’re welcome to join without "
         "registering. However, if you choose to register, you'll receive the event link via email along with reminder "
         "emails. Join the meeting here Meeting ID: 000 000 000 000 00 Passcode: XXXXXXXX")
    assert check_description(t, title="RCR Portfolio Pathway Drop-in Clinic").reason == "junk_markup"


def test_non_string_inputs():
    assert check_description(123, title="X").reason == "empty"
    assert check_description(None, title=None).reason == "empty"


# ---------------------------------------------------------------- FV2: title / organiser places, word range

SABCS_T = "San Antonio Breast Cancer Symposium 2027"
SABCS = ("The San Antonio Breast Cancer Symposium is a meeting for oncologists, surgeons and researchers working "
         "on breast cancer. It covers basic science, translational research and clinical trials, and is aimed at "
         "clinicians and scientists who treat or study the disease.")


def test_city_in_title_is_not_a_venue_mention():
    kw = dict(title=SABCS_T, city="San Antonio", venue_name=None)
    assert check_description(SABCS, **kw).ok
    assert style_issues(SABCS, city="San Antonio", title=SABCS_T) == []
    # without the title exemption the same text is flagged
    assert any("venue" in i for i in style_issues(SABCS, city="San Antonio"))
    # a real venue mention for another city still fails
    assert not check_description(SABCS + " It is held in Dallas.", title=SABCS_T, city="Dallas").ok
    mex = SABCS.replace("San Antonio Breast Cancer Symposium", "Global Dental Congress Mexico City")
    assert check_description(mex, title="Global Dental Congress 2027 Mexico City", city="Mexico City").ok


def test_organiser_name_containing_a_city_is_not_a_venue():
    t = ("The Basic Surgical Skills course from the Royal College of Surgeons of Edinburgh teaches knot tying, "
         "suturing and tissue handling to trainees through supervised practice stations and short demonstrations "
         "delivered by experienced surgical tutors.")
    assert check_description(t, title="Basic Surgical Skills", city="Edinburgh").ok
    assert not check_description(t.replace("Royal College of Surgeons of Edinburgh", "organisers")
                                 + " Sessions run in Edinburgh.", title="Basic Surgical Skills", city="Edinburgh").ok


def test_word_range_is_30_to_90_with_2_or_3_sentences():
    def mk(n):
        return " ".join(["word"] * (n // 2 - 1)) + ". " + " ".join(["More"] + ["more"] * (n - n // 2 - 1)) + "."
    assert style_issues(mk(31)) == [] and style_issues(mk(88)) == []
    assert any("words" in i for i in style_issues(mk(24)))
    assert any("words" in i for i in style_issues(mk(96)))
    assert any("sentences" in i for i in style_issues("One sentence only " * 8 + "."))
