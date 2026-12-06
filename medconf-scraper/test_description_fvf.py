"""FV-F (owner decision 2026-12-06): the place rule FAILS CLOSED, plus the proof-check loose ends N4 / N6 / N7 / N8 / L2 / L4.

Owner, verbatim: "Fail-closed rule: Drop any sentence naming a known city or country, even inside an organisation or venue name,
unless it's the event's stored city/region/country or in its title. Some accurate sentences get dropped, but none can slip through."
Every bypass of the reviewer's probes (probe1..14) is a case below.
"""
import logging
import re
from pathlib import Path

import pytest

import description_quality as Q
import description_rewrite as D
import description_store as ST

ROOT = Path(__file__).parent


def _row(**kw):
    r = {"id": 1, "conference_name": "Spring Urology Meeting", "source_id": 1, "start_date": "2027-06-10", "end_date": "2027-06-12",
         "event_type": "conference"}
    r.update(kw)
    return r


# ================================================================ places: every reviewer bypass is a conflict now
# (text, stored fields) - each MUST conflict
FAIL_CLOSED = [
    # organisation names (probe5 / probe13 / probe2)
    ("The workshop is held at the Royal College of Physicians in Manchester.", dict(city="Liverpool")),
    ("The course takes place at the University of Leeds in Bradford.", dict(city="Sheffield")),
    ("The course takes place at the School of Medicine in Glasgow.", dict(city="Aberdeen")),
    ("Hosted by the Royal Society of Medicine in Paris.", dict(city="London")),
    ("The meeting is held at the Royal College of Surgeons of Edinburgh in Birmingham.", dict(city="York")),
    ("The meeting is held at the Royal College of Surgeons of Edinburgh, Birmingham.", dict(city="York")),
    ("A course run by the Association of Anaesthetists in Manchester.", dict(city="London")),
    ("The British Society of Gastroenterology meets in Liverpool this year.", dict(city="Glasgow")),
    ("The course takes place at Hospital of St John in Leeds.", dict(city="York")),
    ("The course is run by the Royal College of Surgeons of Edinburgh.", dict(city="Birmingham")),
    ("Held at the Royal College of Surgeons of Edinburgh.", dict(city="Glasgow", venue_name="RCPSG")),
    ("Course run in partnership with the University of Nottingham.", dict(city="Derby")),
    ("Taught at the University of Nottingham's medical school in Derby.", dict(city="Derby")),
    ("RCSEd brings its course to Glasgow.", dict(city="Edinburgh")),
    ("Learn from experts at Oxford University Hospitals.", dict(city="London")),
    ("Speakers include Professor Jane Smith from Oxford.", dict(city="London")),
    # venue names (probe9)
    ("ESMO 2027 takes place at IFEMA Madrid.", dict(city="Barcelona", country="Spain")),
    ("ESMO 2027 takes place at IFEMA Madrid.", dict(city="Barcelona", country="Spain", venue_name="Fira Barcelona Gran Via")),
    ("The conference is held at ExCeL London.", dict(city="Manchester")),
    ("The conference is held at ExCeL London.", dict(city="Manchester", venue_name="Manchester Central")),
    ("The conference is held at Manchester Central.", dict(city="London")),
    ("The meeting is at the ICC Birmingham.", dict(city="Liverpool")),
    ("The meeting is at the EICC in Edinburgh.", dict(city="Glasgow")),
    ("Delegates meet at Messe Wien.", dict(city="Munich")),
    ("It is held at Hammersmith Hospital.", dict(city="Manchester", country="United Kingdom")),
    # every other way of naming Madrid (probe9)
    ("The congress heads to Madrid.", dict(city="Barcelona")),
    ("The congress is coming to Madrid.", dict(city="Barcelona")),
    ("Madrid will host ESMO 2027.", dict(city="Barcelona")),
    ("Madrid plays host to ESMO 2027.", dict(city="Barcelona")),
    ("ESMO 2027 will be in the Spanish capital, Madrid.", dict(city="Barcelona")),
    ("ESMO 2027 will be held in the city of Madrid.", dict(city="Barcelona")),
    ("ESMO 2027 is a Madrid-based congress.", dict(city="Barcelona")),
    ("The Madrid congress covers lung cancer.", dict(city="Barcelona")),
    ("ESMO Madrid 2027 covers lung cancer.", dict(city="Barcelona")),
    ("Delegates gather in central Madrid.", dict(city="Barcelona")),
    ("Delegates gather in Madrid's IFEMA.", dict(city="Barcelona")),
    ("The meeting, in Madrid, covers lung cancer.", dict(city="Barcelona")),
    ("The meeting takes place on 5 May in Madrid.", dict(city="Barcelona")),
    ("The meeting takes place in MADRID.", dict(city="Barcelona")),
    ("The meeting takes place in madrid.", dict(city="Barcelona")),
    ("The meeting takes place in Rome and online.", dict(city="Milan")),
    # history / negation / multi-site (probe6, probe1)
    ("Previously held in London, the congress now takes place in Paris.", dict(city="London")),
    ("Run by doctors in London, the course is held in Paris.", dict(city="London")),
    ("After last year's meeting in London, the congress moves to Paris.", dict(city="London")),
    ("The course is held in Paris, not in London.", dict(city="London")),
    ("The meeting takes place in Paris and is streamed to London.", dict(city="London")),
    ("The 2026 congress was held in Paris; this year it is in Vienna.", dict(city="Vienna")),
    ("The course is in London and Manchester.", dict(city="London")),
    ("The course travels to Leeds, York and Hull.", dict(city="Leeds")),
    ("Delegates from Paris, Berlin and Rome attend.", dict(city="London")),
    # topic mentions and countries / regions that do not contain the stored city (probe2, probe14)
    ("The meeting focuses on cancer outcomes in Scotland.", dict(city="London", region="London")),
    ("The day is held in London and focuses on cancer outcomes in Scotland.", dict(city="London", region="London")),
    ("Trainees in Wales are welcome to attend.", dict(city="Bristol", region="South West")),
    ("It looks at maternal health in Kenya.", dict(city="London", country="United Kingdom")),
    ("Speakers from the US and Canada.", dict(city="London")),
    ("The meeting is held in the North West.", dict(city="Leeds")),
    ("The meeting takes place in California.", dict(city="Houston", country="United States")),
    ("The meeting takes place in Wales.", dict(city="London")),
    ("The meeting is held in England.", dict(city="Glasgow", region="Scotland")),
    ("Held in Cambridge, Massachusetts.", dict(city="Boston", country="United States")),
    ("The event will be in Paris, Texas.", dict(city="Paris", country="France")),
    # online / organiser base (probe2, probe1): no event cue is needed
    ("This webinar is hosted by the Royal College of Physicians in London.", dict(event_format="online")),
    ("This online course is run by the team based in Edinburgh.", dict(event_format="online")),
    ("Our society based in London runs this webinar.", dict(event_format="online")),
    ("The webinar is held in partnership with colleagues in Paris.", dict(event_format="online")),
    # a common-word town counts when it is Capitalised and not the first word
    ("Join us in Reading for the day.", dict(city="London")),
    ("A session on approaches to Sale of medicines.", dict(city="London")),
]


@pytest.mark.parametrize("text,kw", FAIL_CLOSED)
def test_fvf_every_known_place_that_is_not_the_stored_one_conflicts(text, kw):
    assert Q.place_conflicts(text, **kw), (text, kw)
    row = _row(**kw)
    assert any(c.startswith("place contradicts") for c in D.logistics_conflicts(text, row)), (text, kw)
    assert any("place contradicts" in i for i in D.validate(text, row)) or len(text.split()) < 3, (text, kw)


# (text, stored fields) - each must NOT conflict
ALLOWED = [
    ("The congress is held in Vienna, Austria.", dict(city="Vienna", country="Austria")),
    ("The congress is held in Wien and covers imaging.", dict(city="Vienna")),                       # alias of the stored city
    ("The course is held in Newcastle.", dict(city="Newcastle upon Tyne")),
    ("The meeting takes place in Sevilla.", dict(city="Seville")),
    ("Taking place in London.", dict(city="Westminster")),                                            # one metropolis
    ("The meeting is in the UK.", dict(city="London")),                                               # contains the stored city
    ("The meeting is in England.", dict(city="London")),
    ("The meeting is in England.", dict(city="Manchester", region="North West", country="United Kingdom")),
    ("Held in Oxford, England.", dict(city="Oxford", region="South East")),
    ("Held in Cardiff, Wales.", dict(city="Cardiff", region="Wales")),
    ("The meeting is in Scotland.", dict(city="Glasgow", region="Scotland")),
    ("The meeting is held in the North West.", dict(city="Manchester")),
    ("The meeting is held in Greater London.", dict(city="London")),
    ("The meeting takes place in Texas.", dict(city="Houston", country="United States")),
    ("The meeting is in New Orleans, Louisiana, USA.", dict(city="New Orleans", country="United States")),
    ("The meeting is in Hong Kong.", dict(city="Hong Kong", country="Hong Kong SAR, China")),
    ("The meeting takes place in China.", dict(city="Hong Kong", country="Hong Kong SAR, China")),
    ("Held in Munich, Germany.", dict(city="Munich", country="Germany")),
    ("Held at the ExCeL London.", dict(city="London", venue_name="ExCeL London")),                   # part of the stored venue
    ("Taking place at Manchester Central.", dict(city="Salford", venue_name="Manchester Central")),
    ("The Hamburg Radiology Days are held for radiologists.", dict(city="Berlin", conference_name="Hamburg Radiology Days 2027")),
    ("Join us in March for a day of learning.", dict(city="London")),                                  # month names are never places
    ("Join us in May, or on a Friday.", dict(city="London")),
    ("Skills in reading and writing reports are covered.", dict(city="London")),                       # lowercase is never a place
    ("Reading about stone surgery is part of the day.", dict(city="London")),                          # common-word town opening a sentence
    ("Bath salts toxicity is discussed.", dict(city="London")),
    ("Covers trauma care in Africa, Asia and Europe.", dict(city="London")),                          # not gazetteer places
    ("The Glasgow Coma Scale and the Manchester Triage System are taught.", dict(city="Leeds")),     # medical eponyms
    ("Teaching includes the Edinburgh Postnatal Depression Scale and the Ottawa Ankle Rules.", dict(city="Leeds")),
    ("The Wells Score and the Glasgow-Blatchford Score are covered.", dict(city="Leeds")),
    ("The course covers trauma care for surgeons and is aimed at trainees.", dict()),                 # no place named: no place conflict
]


@pytest.mark.parametrize("text,kw", ALLOWED)
def test_fvf_the_stored_place_its_containers_title_venue_months_and_eponyms_are_not_conflicts(text, kw):
    got = Q.place_conflicts(text, **{k: v for k, v in kw.items() if k != "conference_name"},
                            title=kw.get("conference_name", "Spring Urology Meeting"))
    assert got == [], (text, kw, got)


def test_fvf_a_row_with_no_stored_city_region_or_country_owns_no_place():
    for t in ("The course is held in Manchester.", "Experts at Oxford share their approach.", "The UK's largest meeting for GPs.",
              "Based in London, the college runs this webinar."):
        assert Q.place_conflicts(t), t
        assert D.logistics_conflicts(t, _row()), t
    assert Q.place_conflicts("The course covers trauma care for surgeons.") == []
    assert Q.place_conflicts("The Manchester Urology Day covers stones.", title="Manchester Urology Day") == []   # title word for word


def test_fvf_local_centres_and_multi_city_course_rows_have_no_stored_city_so_any_place_conflicts():
    hub = _row(event_type="course", schedule_type="local_centres", city=None, venue_name=None)
    got = D.logistics_conflicts("Run in Leeds on 05/03/2027 and in Bristol on 09/09/2027.", hub)
    assert [c for c in got if c.startswith("place")] and not [c for c in got if c.startswith("date")]   # dates still not judged
    multi = _row(event_type="course", schedule_type="sessions", city=None, venue_name=None)
    assert D.logistics_conflicts("The course is also run in Manchester.", multi)
    assert D.logistics_conflicts("The course runs on several dates.", multi) == []
    assert D.logistics_conflicts("Run at 90 centres across the UK.", _row(event_type="course", schedule_type="local_centres",
                                                                           city=None, country="United Kingdom")) == []


def test_fvf_a_stored_city_the_gazetteer_cannot_place_is_matched_by_name_only():
    r = _row(city="Docklands", venue_name="ExCeL", country="United Kingdom")
    assert D.logistics_conflicts("The congress is held in London.", r)
    assert not D.logistics_conflicts("The congress is held in Docklands, UK.", r)


def test_fvf_no_org_name_masking_helper_is_used_for_places():
    import inspect
    src = inspect.getsource(Q.place_conflicts) + inspect.getsource(Q._PlaceCtx)
    assert "_place_is_not_venue" not in src and "_ORG_OF_PLACE_RX" not in src and "_clause_is_history" not in src
    assert not hasattr(Q, "_EVENT_CUE_RX") and not hasattr(Q, "_clause_is_history")


def test_fvf_judge_reply_drops_the_sentence_that_names_a_place_inside_an_organisation_or_venue_name():
    import json
    page = ("Spring Urology Meeting\nThe Spring Urology Meeting is run by the Royal College of Surgeons of Edinburgh for surgeons.\n"
            "The programme covers stone management, reconstructive surgery and robotic techniques for surgeons and trainees.\n"
            "Small groups practise ureteroscopy on models with feedback from consultant faculty.")
    reply = json.dumps({"sentences": [
        {"text": "The Spring Urology Meeting is run by the Royal College of Surgeons of Edinburgh for surgeons.",
         "support": "The Spring Urology Meeting is run by the Royal College of Surgeons of Edinburgh for surgeons."},
        {"text": "The programme covers stone management, reconstructive surgery and robotic techniques for surgeons and trainees.",
         "support": "The programme covers stone management, reconstructive surgery and robotic techniques for surgeons and trainees."},
        {"text": "Small groups practise ureteroscopy on models with feedback from consultant faculty.",
         "support": "Small groups practise ureteroscopy on models with feedback from consultant faculty."}]})
    d = D.judge_reply(reply, _row(city="Birmingham"), page)
    assert any("place contradicts" in why for _, why in d.dropped), (d.dropped, d.issues)
    assert "Edinburgh" not in (d.text or "")


# ================================================================ N8: numeric dates with dashes / spaces
ROW_D = _row(city="London", conference_name="X Meeting", start_date="2027-03-05", end_date="2027-03-06")


@pytest.mark.parametrize("text", [
    "The X Meeting runs on 07-03-2027.", "The X Meeting, 07 / 03 / 2027.", "The X Meeting runs on 07 - 03 - 2027.",
    "The X Meeting runs on 13-03-2027.", "The X Meeting runs from 08-03-2027 to 09-03-2027.", "The X Meeting runs on 7 / 3 / 2027.",
])
def test_fvf_n8_numeric_dates_with_dashes_or_spaces_outside_the_range_are_conflicts(text):
    assert any(c.startswith("date contradicts") for c in D.logistics_conflicts(text, ROW_D)), text


@pytest.mark.parametrize("text", [
    "The X Meeting runs on 05-03-2027.", "The X Meeting, 05 / 03 / 2027.", "The X Meeting runs on 06-03-2027.",
    "The X Meeting runs on 03-05-2027.",                         # ambiguous: 3 May month-first... 5 March day-first fits
    "Version 1.2.2027 of the guideline.", "The X Meeting follows v2.1.2027 of the guideline.", "Release 3.4.2026 is discussed.",
    "The X Meeting runs on 05.03.2027.", "The X Meeting runs on 10.06.27.", "Phone 020-7946-0958 for details.",
    "The X Meeting runs on 2027-03-05.",
])
def test_fvf_n8_dates_inside_the_range_and_version_numbers_are_not_conflicts(text):
    assert not [c for c in D.logistics_conflicts(text, ROW_D) if c.startswith("date")], (text, D.logistics_conflicts(text, ROW_D))


# ================================================================ N6: no gazetteer -> fail closed
@pytest.fixture
def no_gazetteer(monkeypatch):
    monkeypatch.setattr(Q, "_gaz", lambda: (None, None))
    monkeypatch.setitem(Q._PLACE_LOG, "unavailable", False)


def test_fvf_n6_without_the_gazetteer_a_sentence_with_a_capitalised_word_outside_title_and_stored_fields_conflicts(no_gazetteer):
    row = _row(city="London", venue_name="ExCeL")
    got = D.logistics_conflicts("The meeting is held in Manchester for surgeons.", row)
    assert got and "place check unavailable" in got[0]
    assert D.logistics_conflicts("Delegates meet at Messe Wien.", row)
    assert D.logistics_conflicts("The meeting is held in London at ExCeL.", row) == []                 # stored fields only
    assert D.logistics_conflicts("The Spring Urology Meeting covers stone surgery for trainees.", row) == []   # title words only
    assert D.logistics_conflicts("The day covers stone surgery for trainees.", _row()) == []
    assert Q.place_conflicts("The meeting is held in Manchester.", city="London")[0].startswith("place check unavailable")
    assert not Q.place_check_available()
    # the writers go through the same helper: a draft naming a place is rejected, never published unchecked
    assert any("place contradicts" in i for i in D.validate("The Spring Urology Meeting is run by the Royal College of Surgeons "
                                                              "of Edinburgh for surgeons and trainees.", row))


def test_fvf_n6_the_error_is_logged_once(no_gazetteer, caplog):
    with caplog.at_level(logging.ERROR):
        for _ in range(3):
            Q.place_conflicts("The meeting is held in Manchester.", city="London")
    assert len([r for r in caplog.records if "gazetteer" in r.getMessage()]) == 1


def test_fvf_n6_the_fact_check_tool_exits_non_zero_with_a_clear_message(no_gazetteer, capsys, monkeypatch):
    from tools import description_fact_check as FC
    called = []
    monkeypatch.setattr("supabase.create_client", lambda *a, **k: called.append(1))
    assert FC.main([]) == 2
    assert "gazetteer" in capsys.readouterr().err and called == []        # before any database access
    with pytest.raises(FC.PlaceCheckUnavailable):
        FC.run(object(), apply=True, rows=[{"id": 1, "description": "x"}], sessions={}, store=object())


# ================================================================ N7: the retry knobs clamp to >= 1
@pytest.mark.parametrize("val", ["0", "-5", "0.2", "-0.0"])
def test_fvf_n7_cooldown_and_gave_up_values_below_one_are_raised_to_one(monkeypatch, val):
    monkeypatch.setenv("DESCRIPTION_RETRY_COOLDOWN_HOURS", val)
    monkeypatch.setenv("DESCRIPTION_GAVE_UP_DAYS", val)
    assert ST.cooldown_hours() == 1.0 and ST.gave_up_days() == 1.0


def test_fvf_n7_valid_values_default_and_garbage(monkeypatch):
    monkeypatch.setenv("DESCRIPTION_RETRY_COOLDOWN_HOURS", "36")
    monkeypatch.setenv("DESCRIPTION_GAVE_UP_DAYS", "30")
    assert ST.cooldown_hours() == 36.0 and ST.gave_up_days() == 30.0
    for bad in ("abc", "nan", "inf", ""):
        monkeypatch.setenv("DESCRIPTION_RETRY_COOLDOWN_HOURS", bad)
        monkeypatch.setenv("DESCRIPTION_GAVE_UP_DAYS", bad)
        assert ST.cooldown_hours() == ST.DEFAULT_COOLDOWN_HOURS and ST.gave_up_days() == ST.DEFAULT_GAVE_UP_DAYS
    monkeypatch.delenv("DESCRIPTION_RETRY_COOLDOWN_HOURS")
    monkeypatch.delenv("DESCRIPTION_GAVE_UP_DAYS")
    assert ST.cooldown_hours() == 20.0 and ST.gave_up_days() == 14.0


# ================================================================ L2: an unreadable stored decision is not 'never decided'
def test_fvf_l2_batch_skips_rows_whose_stored_decision_cannot_be_read():
    from test_description_batch import FakeStore, mk, proc_fn, run, stored

    class Flaky(FakeStore):
        CHUNK = 1

        def load_strict(self, client, ids):
            if 1 in ids:
                raise RuntimeError("database read failed")
            return super().load_strict(client, ids)

    seen = []
    rep, st, pages, w = run([mk(1, description=None), mk(2, description=None)], store=Flaky({1: stored(1), 2: stored(2)}),
                            process=proc_fn(seen=seen))
    assert [s[0] for s in seen] == [2]                        # row 1 was NOT processed as 'never decided'
    assert rep.totals["store_unreadable"] == 1 and rep.unreadable == [1]
    assert [c[0] for c in w.calls] == [2] and all(d[0] != 1 for d in st.decided)


def test_fvf_l2_batch_never_uses_the_forgiving_load():
    import description_batch as B

    class OnlyStrict:
        CHUNK = 200

        def load(self, client, ids):
            raise AssertionError("the forgiving load() must not be used")

        def load_strict(self, client, ids):
            return {}

    assert B.load_stored_strict(OnlyStrict(), object(), [3, 3, 4]) == ({}, set())


def test_fvf_l2_nightly_fill_skips_a_row_whose_stored_decision_cannot_be_read(monkeypatch):
    from test_remediator_description import FILL_ROW, REWRITTEN, _FillStore, _fill

    class Unreadable(_FillStore):
        def load(self, client, ids):                              # the forgiving read: looks like 'never decided'
            return {}

        def load_strict(self, client, ids):
            raise RuntimeError("database read failed")

    out, seen, writes, pages, store, _ = _fill(monkeypatch, dict(FILL_ROW), REWRITTEN, store=Unreadable(None))
    assert out == (None, None) and writes == [] and pages == [] and "row" not in seen
    assert store.saved == [] and store.decided == []


def test_fvf_l2_nightly_rewrite_batch_skips_rows_whose_stored_decision_cannot_be_read(monkeypatch):
    import description_rewrite as DR
    from test_remediator_description import BAD_ROWS, NOSTORE, PAGE
    from remediator.fixers import description as F

    class Unreadable:
        CHUNK = 200
        load = staticmethod(lambda client, ids: {})                 # the forgiving read
        as_page_result = staticmethod(NOSTORE.as_page_result)
        save_page = staticmethod(NOSTORE.save_page)
        mark_decided = staticmethod(NOSTORE.mark_decided)
        fingerprint = staticmethod(NOSTORE.fingerprint)

        @staticmethod
        def load_strict(client, ids):
            raise RuntimeError("database read failed")

    seen = []
    monkeypatch.setattr(DR, "process_row", lambda row, **k: seen.append(row["id"]) or DR.RewriteResult("rewritten", "New text.", "r"))
    monkeypatch.setattr(F, "_own_society", lambda row: None)
    writes = []
    log = F.rewrite_batch(BAD_ROWS, {}, lambda *a, **k: writes.append(a) or True, llm=lambda p: None, cap=5, time_left=lambda: None,
                          pace=lambda u: None, writer=lambda *a, **k: writes.append(a) or True, client=object(), page_getter=PAGE,
                          store=Unreadable)
    assert seen == [] and writes == [] and log == []


# ================================================================ L4: the unused _publishable is gone
def test_fvf_l4_the_unused_publishable_helper_is_removed():
    from remediator.fixers import description as F
    assert not hasattr(F, "_publishable")


# ================================================================ N4: no personal address in a tracked test file / fixture
_EMAIL_RX = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_FREE = ("gmail.", "googlemail.", "hotmail.", "yahoo.", "outlook.", "icloud.", "live.", "aol.", "msn.", "btinternet.", "protonmail.")
_ROLE = {"info", "events", "event", "education", "email", "enquiries", "enquiry", "contact", "admin", "office", "reservations", "sabcs",
         "kidneyweek", "btog", "registration", "bookings", "booking", "courses", "membership", "secretariat", "secretary", "redacted",
         "noreply", "hello", "help", "press", "media", "cpd", "meetings", "conference", "comms", "fom", "entuk", "bcis", "training",
         "team", "commercial", "resuscitationteam", "lifesupporttraining", "midlands", "conferencequestions", "someone", "first",
         "surname", "tester", "medconf-test"}
_PROJECT_CONTACT = {"hellomedicon@gmail.com"}      # the project's own published contact mailbox (site.ts CONTACT_EMAIL)


def test_fvf_n4_no_personal_email_address_in_tracked_test_files_or_fixtures():
    bad = {}
    for p in sorted(ROOT.rglob("*")):
        rel = p.relative_to(ROOT).as_posix()
        if not p.is_file() or rel.startswith((".venv", "__pycache__")):
            continue
        if not (re.fullmatch(r"test_[^/]*\.py", rel) or rel.startswith("test_fixtures/")):
            continue
        if p.suffix.lower() not in (".py", ".html", ".htm", ".txt", ".json", ".xml", ".md", ".csv"):
            continue
        for m in _EMAIL_RX.finditer(p.read_text(encoding="utf-8", errors="replace")):
            a = m.group(0).lower()
            local, _, dom = a.rpartition("@")
            local = local.rsplit("\\", 1)[-1]
            if a in _PROJECT_CONTACT or dom.endswith(("example", "invalid")) or dom.startswith("example.") or re.match(r"\d", dom) \
                    or re.search(r"\.(jpg|png|gif|svg|webp)$", dom):
                continue
            toks = set(re.split(r"[.\-_+]", local))
            if dom.startswith(_FREE) or (re.fullmatch(r"[a-z]+\.[a-z]{2,}\d*", local) and not (toks & _ROLE)):
                bad.setdefault(rel, []).append("free-mail" if dom.startswith(_FREE) else "name.name")
    assert not bad, bad      # (file names only: the addresses themselves are never printed)
