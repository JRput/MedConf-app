"""tools/description_fact_check.py: code-only date / venue check. Fake client and store: no network, no database."""
from datetime import datetime, timedelta, timezone

import description_store as ST

from tools import description_fact_check as F

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)


def row(desc, **kw):
    r = {"id": 1, "conference_name": "Spring Urology Meeting", "description": desc, "start_date": "2027-05-19",
         "end_date": "2027-05-21", "city": "Athens", "venue_name": "Megaron Athens International Conference Centre"}
    r.update(kw)
    return r


def test_stated_date_inside_the_stored_range_is_fine():
    assert F.mismatch(row("The meeting takes place from 19 to 21 May 2027 and covers stone surgery.")) is None
    assert F.mismatch(row("The congress runs on 20 May and covers stone surgery for trainees.")) is None   # year-less, inside


def test_stated_date_outside_the_range_is_a_date_mismatch():
    kind, detail = F.mismatch(row("The meeting takes place from 9 to 11 December 2026 and covers stone surgery."))
    assert kind == "date_mismatch" and "December 2026" in detail
    assert F.mismatch(row("The congress is held on 4 March 2027 and covers stone surgery."))[0] == "date_mismatch"


def test_deadline_and_history_sentences_are_not_event_dates():
    assert F.mismatch(row("The abstract deadline is 1 February 2027. Last year's meeting was held in March 2026.")) is None
    # FV-F: a history sentence is not excused for PLACES any more (fail closed): the place check flags it, the date check does not
    assert F.mismatch(row("Last year's meeting was held in March 2026 in Rome."))[0] == "venue_mismatch"
    assert F.mismatch(row("Early-bird registration closes on 30 November 2026 for this meeting.")) is None


def test_a_sentence_anchored_on_the_stored_start_is_trusted_for_a_one_day_stored_end():
    r = row("The meeting runs 19-23 May 2027 in Athens.", end_date="2027-05-19")
    assert F.mismatch(r) is None


def test_course_with_sessions_is_not_judged_on_dates():
    old = "The course runs on 4 March 2027 and covers ultrasound."
    assert F.mismatch(row(old, event_type="course"), sessions=["2027-03-04", "2027-06-04"]) is None      # parent dates = next session
    assert F.mismatch(row(old, schedule_type="local_centres")) is None
    assert F.mismatch(row(old, schedule_type="sessions")) is None
    assert F.mismatch(row(old, event_type="course"))[0] == "date_mismatch"                           # a course without sessions is judged
    assert F.mismatch(row(old, is_on_demand=True)) is None


def test_no_stored_start_date_means_no_date_verdict():
    assert F.mismatch(row("The meeting takes place on 4 March 2027 in Athens.", start_date=None, end_date=None)) is None


def test_stated_city_that_conflicts_with_the_stored_city_is_a_venue_mismatch():
    r = row("The meeting is held in Manchester and covers stone surgery for trainees and consultants.")
    assert F.mismatch(r)[0] == "venue_mismatch"
    assert F.mismatch(row("The meeting is held in Athens and covers stone surgery for trainees and consultants.")) is None
    assert F.mismatch(row("The meeting is held in the Megaron Athens International Conference Centre for trainees.")) is None


def test_a_row_with_no_stored_place_owns_none_fail_closed():
    """FV-F (owner 2026-12-06): a row with no stored city / region / country has nothing to own: ANY known place conflicts."""
    r = row("The meeting is held in Manchester and covers stone surgery for trainees and consultants.", city=None,
            venue_name="Megaron Hall")
    assert F.mismatch(r)[0] == "venue_mismatch"
    assert F.mismatch(row("The meeting is held in Manchester and covers stone.", city=None, venue_name=None))[0] == "venue_mismatch"
    assert F.mismatch(row("The meeting covers stone surgery for trainees and consultants.", city=None, venue_name=None)) is None


def test_unknown_place_names_are_not_a_mismatch():
    assert F.mismatch(row("The meeting is held in Atlantis and covers stone surgery for trainees and consultants.")) is None


def test_stated_venue_conflicts_only_without_any_shared_word_or_acronym():
    assert F.mismatch(row("The meeting is held at the Hilton Hotel for surgeons and trainees.",
                          venue_name="Grand Palace Resort", city="Athens"))[0] == "venue_mismatch"
    assert F.mismatch(row("The meeting is held at the Royal College of Anaesthetists for trainees.",
                          venue_name="RCoA", city="London")) is None
    assert F.mismatch(row("The meeting is held at the Athens Hotel for trainees.", venue_name="Hotel Athens Centre")) is None


def test_online_and_on_demand_events_are_judged_on_places_too_fail_closed():
    # FV-F: no event cue is needed any more, an organiser's base ("based in London") is a place like any other, and an on-demand
    # recording is judged on places like every other row (the writer judges it the same way)
    assert F.mismatch(row("The meeting is held in Manchester for trainees and consultants.", event_format="online"))[0] == "venue_mismatch"
    assert F.mismatch(row("Based in London, the college delivers this meeting for trainees and consultants.", event_format="online"))[0] == "venue_mismatch"
    assert F.mismatch(row("The meeting is held in Manchester for trainees and consultants.", is_on_demand=True))[0] == "venue_mismatch"
    assert F.mismatch(row("The meeting is held in Manchester for trainees.", city=None, venue_name=None, event_format="online"))[0] == "venue_mismatch"
    assert F.mismatch(row("The meeting is held in Manchester for trainees.", city=None, venue_name=None, event_format="hybrid"))[0] == "venue_mismatch"
    assert F.mismatch(row("The meeting is delivered online for trainees and consultants.", event_format="online")) is None


# ---- FV-E1: the places / numeric dates the writer now catches are flagged by the nightly check too (same helpers)
R_BERLIN = dict(conference_name="European Congress of Radiology 2027", start_date="2027-06-10", end_date="2027-06-12",
                city="Berlin", venue_name="Messe Berlin")


def test_fve1_places_stated_anywhere_in_the_sentence_are_venue_mismatches():
    for t in ("The European Congress of Radiology meets in Vienna and brings together radiologists from across Europe.",
              "ECR 2027 comes to Vienna with three days of radiology science.",
              "The congress will be in Hamburg this year.",
              "The congress is held in Vienna, Austria.",
              "ECR Vienna, Austria brings together radiologists from across Europe.",
              "The congress is held in Austria."):
        assert F.mismatch(row(t, **R_BERLIN))[0] == "venue_mismatch", t
    for t in ("The congress is held in June 2027 in Berlin.", "The congress is held at the EICC in Berlin.",
              "The congress is held in Berlin at the Messe.", "ECR 2027 comes to Berlin.",
              "The congress is held in Germany."):
        assert F.mismatch(row(t, **R_BERLIN)) is None, t
    # fail closed: a history clause or a multi-site list does not excuse another place
    for t in ("The 2026 edition was held in Vienna and the congress now meets in Berlin.",
              "The congress is held in Berlin and Vienna.", "The congress is held at the Royal College of Surgeons of Edinburgh."):
        assert F.mismatch(row(t, **R_BERLIN))[0] == "venue_mismatch", t


def test_fve1_numeric_dates_are_date_mismatches():
    for t in ("The congress takes place on 05/03/2027 in Berlin.", "The congress takes place on 05.03.2027.",
              "The congress runs on 03/25/2027.", "The congress takes place on 2027/03/05."):
        assert F.mismatch(row(t, **R_BERLIN))[0] == "date_mismatch", t
    for t in ("The congress takes place on 11/06/2027 in Berlin.", "The congress takes place on 12.06.2027.",
              "The congress takes place on 06/11/2027.", "The abstract deadline is 05/03/2027."):
        assert F.mismatch(row(t, **R_BERLIN)) is None, t


def test_ffail_a_local_centres_course_is_judged_on_places_but_not_dates():
    # FV-F: a local-centres course has no stored city; the places it names are judged (any place conflicts); dates still are not
    r = dict(R_BERLIN, city=None, venue_name=None)
    assert F.mismatch(row("Run at centres in Leeds and Bristol.", schedule_type="local_centres", **r))[0] == "venue_mismatch"
    assert F.mismatch(row("Run at local centres on 4 March 2027.", schedule_type="local_centres", **r)) is None


def test_empty_description_is_skipped():
    assert F.mismatch(row(None)) is None and F.mismatch(row("  ")) is None


# ---------------------------------------------------------------- flagging

class Table:
    def __init__(self, log):
        self.log = log

    def insert(self, row):
        self.log.append(("insert", row))
        return self

    def execute(self):
        return self


class Client:
    def __init__(self):
        self.log = []

    def table(self, name):
        return Table(self.log)


class Store:
    TABLE = "event_page_text"

    def __init__(self, rows=None):
        self.rows, self.flagged = rows or {}, []

    def load(self, client, ids):
        return {i: self.rows[i] for i in ids if i in self.rows}

    def load_strict(self, client, ids):
        return self.load(client, ids)

    def flag_for_rewrite(self, client, cid, reason):
        self.flagged.append((cid, reason))
        return True


BAD = "The meeting takes place from 9 to 11 December 2026 and covers stone surgery."


def test_dry_run_flags_nothing():
    client, store = Client(), Store()
    found, to_flag, n = F.run(client, apply=False, store=store, rows=[row(BAD)], sessions={}, out=lambda s: None, now=NOW)
    assert len(found) == 1 and len(to_flag) == 1 and n == 0 and store.flagged == [] and client.log == []


def test_apply_flags_through_the_store_when_a_row_exists_and_inserts_one_when_not():
    client = Client()
    store = Store({1: ST.StoredPage(1, outcome="ok", main_text="t")})
    F.run(client, apply=True, store=store, rows=[row(BAD, id=1), row(BAD, id=2, city=None)], sessions={}, out=lambda s: None, now=NOW)
    assert store.flagged == [(1, "date_mismatch")]
    assert client.log == [("insert", {"conference_id": 2, "outcome": "not_read", "desc_outcome": "flagged:date_mismatch"})]


def test_a_row_decided_recently_or_already_flagged_is_not_flagged_again():
    recent = (NOW - timedelta(days=3)).isoformat()
    old = (NOW - timedelta(days=30)).isoformat()
    assert not F.should_flag(ST.StoredPage(1, desc_outcome="flagged:date_mismatch"), NOW)
    assert not F.should_flag(ST.StoredPage(1, desc_outcome="queued:new_event"), NOW)
    assert not F.should_flag(ST.StoredPage(1, desc_outcome="rewritten", desc_decided_at=recent), NOW)
    assert F.should_flag(ST.StoredPage(1, desc_outcome="rewritten", desc_decided_at=old), NOW)
    assert F.should_flag(None, NOW)
