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
ROWS_C = {r["id"]: r for r in json.load(open(os.path.join(os.path.dirname(__file__), "test_fixtures", "descriptions",
                                                          "round_c_rows.json"), encoding="utf-8"))}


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
    # round C: a date / venue is allowed; a fee word, a price, a link or a registration instruction still fails
    t = ("This two-day course covers laparoscopic suturing, energy devices and safe entry for surgical trainees, with "
         "supervised simulation and structured feedback. It runs on 12 March 2027 at the Royal Hospital.")
    assert check_description(t, title="Laparoscopic suturing course", start_date="2027-03-12").ok
    fee = t + " Early bird places cost less for members."
    assert check_description(fee, title="Laparoscopic suturing course", start_date="2027-03-12").reason == "contains_logistics"
    soft = check_description(fee, title="Laparoscopic suturing course", start_date="2027-03-12", strict_style=False)
    assert soft.ok and soft.flags == ("contains_logistics",)
    price = t + " The fee is £250 per delegate."
    assert check_description(price, title="Laparoscopic suturing course", start_date="2027-03-12").reason == "contains_logistics"
    for instr in (" Register now to secure a place.", " Booking is now open for all grades.", " Registration opens early in 2027.",
                  " Email events@college.org.uk for details.", " See www.example.org/course for the programme."):
        assert check_description(t + instr, title="Laparoscopic suturing course", start_date="2027-03-12").reason \
            in ("contains_logistics", "junk_markup"), instr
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
    # a field that is not stored cannot contradict a DATE; a PLACE is fail-closed (FV-F): a row that stores no place owns none
    assert logistics_contradictions("Held on 3 May 2027 in Leeds.", start_date=None, city=None) == ["place contradicts stored city/venue: Leeds"]
    assert logistics_contradictions("Held on 3 May 2027.", start_date=None, city=None) == []
    assert logistics_contradictions("Held in Leeds on 3 May 2027.", start_date="2027-05-03", city="Leeds") == []


# ---- style gate for the rewrite tool ------------------------------------------------

GOOD_STYLE = ("This course introduces surgical trainees to the core principles of laparoscopic suturing and safe entry. "
              "It combines short talks with supervised simulation and structured feedback from consultant faculty. "
              "It is aimed at core and higher surgical trainees preparing for independent operating.")


def test_passes_style():
    assert passes_style(GOOD_STYLE)
    # owner update 3 (2026-12-06): no sentence-count or length limit; one short sentence is fine
    assert style_issues("One sentence only that is far too short.") == []
    assert style_issues("First sentence here. Second sentence here.") == []
    assert not any("logistics" in i for i in style_issues(GOOD_STYLE.replace("laparoscopic", "laparoscopic (3 May 2027, Leeds)"),
                                                           city="Leeds"))
    assert any("logistics" in i for i in style_issues(GOOD_STYLE + " Fees are £250."))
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


def test_advance_he_external_examiners_full_text_passes_now_that_dates_are_allowed():
    r = {"conference_name": "Personal Development Course 5 – 26/27", "start_date": "2027-02-19", "end_date": "2027-02-26",
         "description": "The only training course for external examiners in the UK, this two-part online course aims to "
         "support the comparability of degree standards across the HE Sector. The modules will run from 09:15 to 13:00 "
         "on 19 & 26 February 2027."}
    assert run(r).ok                                        # round C: dates / times are allowed
    assert logistics_contradictions(r["description"], start_date="2027-02-19", end_date="2027-02-26", country="United Kingdom") == []
    moved = logistics_contradictions(r["description"], start_date="2027-03-19", end_date="2027-03-26", country="United Kingdom")
    assert moved and moved[0].startswith("date contradicts")        # the nightly D4 check still catches a wrong date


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


def test_city_and_venue_are_allowed_in_the_text():
    kw = dict(title=SABCS_T, city="San Antonio", venue_name=None)
    assert check_description(SABCS, **kw).ok
    assert style_issues(SABCS, city="San Antonio", title=SABCS_T) == []
    assert style_issues(SABCS, city="San Antonio") == []                # a city mention is not logistics any more
    assert check_description(SABCS + " It is held in Dallas.", title=SABCS_T, city="Dallas").ok


def test_organiser_name_containing_a_city_is_fine_and_so_is_a_venue_mention():
    t = ("The Basic Surgical Skills course from the Royal College of Surgeons of Edinburgh teaches knot tying, "
         "suturing and tissue handling to trainees through supervised practice stations and short demonstrations "
         "delivered by experienced surgical tutors.")
    assert check_description(t, title="Basic Surgical Skills", city="Edinburgh").ok
    assert check_description(t.replace("Royal College of Surgeons of Edinburgh", "organisers")
                             + " Sessions run in Edinburgh.", title="Basic Surgical Skills", city="Edinburgh").ok


# ---- round C: junk that never stays, and text that only says when / where

def test_cookie_consent_widget_text_is_junk_pas_2990():
    r = ROWS_C[2990]
    assert run(r).reason == "junk_markup"
    assert check_description("Accept Deny View preferences Save preferences Manage consent {title} {title}", title="PAS 2027").reason == "junk_markup"
    t = ("Performance cookies are used to understand and analyze the key performance indexes of the website which helps in "
         "delivering a better user experience for the visitors to the site and its pages.")
    assert check_description(t, title="AANS Section Meeting").reason == "junk_markup"


@pytest.mark.parametrize("t", [
    "Dial in for live support. Join the meeting here Meeting ID: 000 000 000 Passcode: XXXXXXXX",
    "Joining instructions will be emailed to registered delegates before the Zoom meeting starts for everyone on the course.",
    "To join the webinar, use the Zoom link and the passcode that you receive in your confirmation message from the college.",
])
def test_joining_instructions_are_junk(t):
    assert check_description(t, title="Portfolio Pathway Drop-in").reason == "junk_markup"


def test_rcr_1706_and_1707_real_rows_are_junk_but_the_plain_dropin_sentence_is_not():
    for rid in (1706, 1707):
        assert run(ROWS_C[rid]).reason == "junk_markup"
    ok = ("Dial in for live Portfolio Pathway Support. This is an open drop-in session; you’re welcome to join without "
          "registering. However, if you choose to register, you'll receive the event link via email along with reminder emails.")
    assert check_description(ok, title="RCR Portfolio Pathway Drop-in Clinic").reason != "junk_markup"


def test_menu_heading_runs_are_junk_sabcs_1096():
    assert run(ROWS_C[1096]).reason == "junk_markup"
    flat = ("Goals of the Symposium Target Audience Symposium Location Executive Committee Program Planning Committee "
            "Goals of the Symposium")
    assert check_description(flat, title="SABCS 2027").reason == "junk_markup"
    # a long organiser name inside a real sentence is not a menu
    t = ("The British Society of Colposcopy and Cervical Pathology and The British Association of Gynaecological Pathologists "
         "have put together this half day virtual course aimed at colposcopists and early career pathologists across the UK.")
    assert check_description(t, title="Basic Cervical Histopathology Virtual Course 2027").ok


def test_text_that_only_states_when_and_where_is_a_template():
    t = ("The ESMO Gynaecological Cancers Congress 2027 will take place from 16 to 18 June 2027 in Vienna, Austria, with "
         "sessions also available through a dedicated virtual platform.")
    r = check_description(t, title="ESMO Gynaecological Cancers Congress 2027", start_date="2027-06-16", city="Vienna")
    assert r.reason == "template"
    inv = "Join us on Tuesday, 16 March 2027 at thestudio, Birmingham, for the BSG BSH Disorders of Iron Metabolism: Haemochromatosis & Iron Deficiency event."
    assert check_description(inv, title="BSG BSH Disorders of Iron Metabolism: Haemochromatosis & Iron Deficiency", city="Birmingham").reason == "template"
    # a date and a place WITH content stay fine, and a short topical sentence without date / place is not touched
    ok = ("The Spring Urology Meeting runs on 4 and 5 March 2027 in Leeds, with talks on stone management, robotic "
          "techniques and reconstruction for registrars, consultants and specialist nurses across the region.")
    assert check_description(ok, title="Spring Urology Meeting", start_date="2027-03-04", city="Leeds").ok
    mimms = "Major Incident Medical Management and Support (MIMMS) is a 2-day course covering the medical response to major incidents at the scene."
    assert check_description(mimms, title="Major Incident Medical Management and Support (MIMMS)").ok


def test_dates_months_years_and_places_never_fail_a_check():
    t = ("The annual symposium brings together clinicians to discuss cardiac imaging in Leeds on 4 March 2027 at the "
         "Royal Hospital, with talks on CT, MRI and echocardiography for the whole multidisciplinary team in March.")
    assert check_description(t, title="Cardiac Imaging Symposium 2027", start_date="2027-03-04", city="Leeds",
                             venue_name="Royal Hospital").ok


def test_style_has_no_sentence_or_word_limit():
    def mk(n):
        return " ".join(["word"] * (n // 2 - 1)) + ". " + " ".join(["More"] + ["more"] * (n - n // 2 - 1)) + "."
    for n in (4, 24, 31, 88, 96, 160):
        assert style_issues(mk(n)) == [], n
    assert style_issues("One sentence only " * 8 + ".") == []
    assert style_issues("Four short sentences. Right here. And here. And here too.") == []
    assert any("logistics" in i for i in style_issues("A short one costs £5."))


# ---- FV-A M2: consent-widget rules must not hit ordinary medical prose

M2_PROSE = [
    ("Palliative Care Study Day", "The Palliative Care Study Day teaches ward staff how to support patients who accept or "
     "decline treatment, with case discussions on capacity, advance care planning and communicating with families."),
    ("Imaging Appropriateness Course", "The Imaging Appropriateness Course covers when imaging is strictly necessary in children "
     "and adults, using audit cases, referral guidelines and discussion of repeat scans with experienced radiologists."),
    ("Consent and Capacity Workshop", "The Consent and Capacity Workshop explains how clinicians record the preferences of patients "
     "who reject or refuse an intervention, and how to manage consent when a patient's wishes change during care."),
]


@pytest.mark.parametrize("title,text", M2_PROSE)
def test_m2_normal_prose_with_accept_decline_or_strictly_necessary_is_not_junk(title, text):
    r = check_description(text, title=title)
    assert r.reason != "junk_markup", r


@pytest.mark.parametrize("text", [
    "Accept Deny View preferences",
    "Accept all Reject all",
    "Accept Reject Cookie settings",
    "Strictly necessary cookies Always active Functional cookies Analytics cookies Save preferences",
    "We use cookies on this site. Strictly necessary Accept Decline",
    "se purposes Accept Deny View preferences Save preferences View preferences {title} {title} {title} Manage consent",
    "Performance cookies are used to understand and analyze the key performance indexes of the website which helps in "
    "delivering a better user experience for the visitors to the site and its pages.",
])
def test_m2_real_widget_strings_are_still_junk(text):
    assert check_description(text, title="AANS Section Meeting").reason == "junk_markup"


def test_m2_pas_2990_row_is_still_junk_and_title_case_prose_is_not_a_heading_run():
    assert run(ROWS_C[2990]).reason == "junk_markup"
    assert run(ROWS_C[1096]).reason == "junk_markup"                      # SABCS menu headings
    t = ("The Annual Scientific Meeting of the Faculty of Dental Surgery brings the Programme Committee, the Executive "
         "Board and Regional Advisers together to review the Training Curriculum and Examination Standards for trainees.")
    assert check_description(t, title="Annual Scientific Meeting of the Faculty of Dental Surgery").reason != "junk_markup"


def test_clock_time_range_is_not_an_older_year():
    """'10 February 1900-2100hrs' on a 2027 event is an evening time, not the year 1900 (row 4399 re-ask)."""
    from description_quality import check_description
    t = ("The SAM Educational Evening on 10 February 1900-2100hrs covers critical care outreach for acute physicians. "
         "Delegates hear talks on recognising deteriorating patients and on escalation pathways in hospital.")
    r = check_description(t, title="SAM Educational Evening", start_date="2027-02-10", end_date="2027-02-10",
                          city=None, venue_name=None, prices=[], edition=None)
    assert r.reason != "wrong_edition", r
    old = check_description(t.replace("1900-2100hrs", "1900"), title="SAM Educational Evening",
                            start_date="2027-02-10", end_date="2027-02-10", city=None, venue_name=None, prices=[], edition=None)
    assert old.reason == "wrong_edition"      # a real older year after a month is still caught


def test_multi_site_list_naming_the_stored_city_is_not_a_conflict():
    """FV-F (owner, 2026-12-06, replaces the multi-site exception of the first fact-check dry run): a list of sites that includes
    the stored city is NOT excused any more - every other site named still conflicts (some accurate sentences are dropped by
    design); the stored city on its own is fine."""
    from description_quality import place_conflicts
    assert place_conflicts("The course runs in London and in Manchester.", city="London") == ["Manchester"]
    assert place_conflicts("Workshops are held in Edinburgh and Birmingham.", city="Edinburgh") == ["Birmingham"]
    assert place_conflicts("The course runs in London.", city="London") == []
    assert place_conflicts("The course runs in Leeds and in Manchester.", city="London") != []
    assert place_conflicts("The congress meets in Vienna.", city="Berlin") != []
