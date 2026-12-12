"""Ticket OR-FW5 (Brief F switch-on pre-flight, 2026-12-11): genuine value losses the read-only pre-flight of the data contract
found on live pages, before the contract is switched on for every source. Owner rule (2026-12-10): a stored value changes
only when a complete read finds a different value with evidence, or a specific rule shows it is wrong; missing evidence
alone flags it, it never removes it. Correct beats complete: no wrong value is stored to fill a gap.

  1. LOCATION_ONLINE_WITH_VENUE nulled a stored city beside a stored (wrong) 'online' - FDI #3713 Phnom Penh ("book online").
  2. ABSTRACT_SITEWIDE removed an event's own deadline - ACPGBI #1888 (printed on its STRONG call-for-abstracts page),
     SBNS #3291 ("closes on the 14 th December": the ordinal rendered apart from its day).
  3. The stored-price net judged only label-adjacent amounts - EADV #2953 (a cell-per-line grid) and #4335 (amounts stored
     under a grid's heading line) would have been replaced by a smaller partial read.
  4. Junk new tiers - ESICM #2765 (a "Note: ... additional €100 discount" line) and BTS #3598 ('Registration · Free' £0 from
     an Eventbrite JSON-LD AggregateOffer lowPrice 0.0 on a sold-out "COURSE FEE: £399" page).
Tests marked "red on 3a39af4" fail on the code before OR-FW5; "guard" tests pin behaviour that must not move. Synthetic
fixtures shaped on the live pages (no contact data); no network, no real database.
"""
from __future__ import annotations

import copy

import data_contract as dc
import database
import fee_rules
from evidence import EvidenceText as E
from test_fw5_review_fixes import ABOUT, URL, ctx, install, on, row, tier  # noqa: F401 (fixture)

FLAG = "stored_tiers_kept_unconfirmed"


def codes(v):
    return {(r.field, r.reason_code) for r in v.rejections}


def flagged(v):
    return {r.field for r in v.flags}


# ============================================================================================ 1. online with a venue
FDI_URL = "https://www.fdiworlddental.org/problem-solving-modern-dentistry"
FDI_ROW = dict(id=3713, source_id=63, conference_name="Problem-solving in modern dentistry", source_url=FDI_URL,
               event_format="online", venue_name=None, city="Phnom Penh", start_date="2027-03-18", end_date="2027-03-19")
# the live page (2026-12-11): the congress text names last year's dates; the place is on no labelled line
FDI_PAGE = ("Problem-solving in modern dentistry\nContinuing education programme\n"
            "Cambodian Dental Association, CDA is hosting the annual congress, CDAMEX 2026, Cambodian Dental\n"
            "Association's Meeting and Exhibition on March, 19th 20th, 2026 at the Sokha Hotel and Resident, Phnom Penh,\n"
            "Cambodia.\nBook online\n" + ABOUT)


def test_red_fdi_3713_stored_city_stays_when_the_event_never_says_online():
    """red on 3a39af4: the stored 'online' came from "Book online"; rule (e) nulled the stored Phnom Penh. Now the city
    stays (flagged), and so does the format (flagged): neither side is proven wrong by this read."""
    v = dc.check_conference({}, dict(FDI_ROW), ctx(63, corpus=[E(FDI_URL, "own_page", "page", FDI_PAGE)]))
    assert "city" not in v.row and ("city", dc.LOCATION_ONLINE_WITH_VENUE) not in codes(v)
    assert {"city", "event_format"} <= flagged(v)


def test_red_a_new_online_never_removes_a_stored_place_the_page_does_not_call_online():
    """red on 3a39af4: a NEW 'online' (booking wording) beside a stored in-person place: the new value is refused, the
    stored place stays."""
    page = E(URL, "own_page", "page", "AKI Course 2027\n" + ABOUT + "\nBook online now - places are limited.")
    v = dc.check_conference({"event_format": "online"}, row(event_format="in_person"), ctx(corpus=[page]))
    assert "venue_name" not in v.row and "city" not in v.row and "event_format" not in v.row
    assert ("event_format", dc.LOCATION_ONLINE_WITH_VENUE) in codes(v)


def test_red_a_new_place_beside_a_stored_one_is_refused_and_the_stored_one_stays():
    page = E(URL, "own_page", "page", "AKI Course 2027\n" + ABOUT)
    v = dc.check_conference({"city": "York"}, row(event_format="online"), ctx(corpus=[page]))
    assert "city" not in v.row and "city" in flagged(v)
    assert ("city", dc.LOCATION_ONLINE_WITH_VENUE) in codes(v)


BSG_URL = "https://www.bsg.org.uk/events/bsg-webinar-what-s-new-in-rome-v"
BSG_ROW = dict(id=4626, source_id=130, conference_name="What's New in Rome V?", source_url=BSG_URL, event_format="online",
               venue_name=None, city="London", start_date="2027-01-14", end_date="2027-01-14")
BSG_PAGE = ("What's New in Rome V?\nJoin us for an informative webinar exploring the latest updates to the Rome V criteria "
            "for bowel disorders and their implications for everyday clinical practice. Aimed at specialist registrars and "
            "gastroenterology and hepatology consultants, the webinar will examine what has changed and why.\n"
            "British Society of Gastroenterology\n1 Example Street\nLondon,\nNW1 0AA")


def test_guard_bsg_4626_webinar_still_loses_its_footer_london():
    """guard: the page says the event is a webinar (and nothing face-to-face) -> the stored footer city goes."""
    v = dc.check_conference({}, dict(BSG_ROW), ctx(130, corpus=[E(BSG_URL, "own_page", "page", BSG_PAGE)]))
    assert v.row["city"] is None and ("city", dc.LOCATION_ONLINE_WITH_VENUE) in codes(v)


def test_guard_an_online_title_still_removes_the_stored_place_without_a_page():
    v = dc.check_conference({}, dict(BSG_ROW, conference_name="BSG webinar: Rome V"), ctx(130))
    assert v.row["city"] is None and ("city", dc.LOCATION_ONLINE_WITH_VENUE) in codes(v)


def test_red_registration_online_only_is_no_online_statement():
    """red on 3a39af4: "Registration is online only" names how to book, not how the event is held."""
    page = E(URL, "own_page", "page", "AKI Course 2027\n" + ABOUT + "\nRegistration is online only.")
    v = dc.check_conference({}, row(event_format="online"), ctx(corpus=[page]))
    assert "city" not in v.row and "city" in flagged(v)


def test_guard_evidenced_place_still_removes_a_stored_online():
    page = E(URL, "own_page", "page", "AKI Course 2027\n" + ABOUT + "\nVenue: Hotel Bedruthan, Leeds")
    v = dc.check_conference({}, row(event_format="online"), ctx(corpus=[page]))
    # RD2 rule F (owner reading, RD6): an evidenced venue beside a stored 'online' keeps the format and flags it - never
    # blank, never 'hybrid' unless this read says online/hybrid
    assert "event_format" not in v.row and ("event_format", dc.LOCATION_FORMAT_FROM_TEXT) not in codes(v)
    assert "event_format" in {r.field for r in v.flags}


# ============================================================================================ 2. site-wide abstract deadline
ACP_URL = "https://www.acpgbi.org.uk/events/1829/acpgbi_2027_annual_meeting_brighton"
ACP_CFA = "https://www.acpgbi.org.uk/acpgbi_2027_annual_meeting_call_for_abstracts.aspx"
ACP_ROW = dict(id=1888, source_id=37, conference_name="ACPGBI 2027 Annual Meeting, Brighton", source_url=ACP_URL,
               start_date="2027-06-28", end_date="2027-06-30", abstract_deadline="2027-02-01", abstract_open=True,
               venue_name="Brighton Centre", city="Brighton")
ACP_FACTS = {"abstract_deadline_counts": {"2027-02-01": 9}}
ACP_OWN = ("ACPGBI 2027 Annual Meeting, Brighton\nACPGBI 2027 Annual Meeting Call for Abstracts\nSaddle Up for Brighton 2027\n"
           "28 - 30 Jun 2027\nBrighton Centre, Kings Road, East Sussex, BN1 2GR, UK\nDownload Event to Calendar\nEvent\n"
           "Organised by: ACPGBI\n" + ABOUT)
ACP_CFA_TEXT = ("ACPGBI 2027 Annual Meeting: Call for abstracts\nACPGBI 2027 Annual Meeting Brighton\n"
                "We are delighted to announce that the Call for Abstracts, Posters and Videos for the ACPGBI 2027 Annual "
                "Meeting is open\nAbstract Submission Deadline is Monday 1st February 2027 at 11:59pm")


def test_red_acpgbi_1888_deadline_on_its_strong_call_page_is_kept():
    """red on 3a39af4: the date sits on the event's STRONG call-for-abstracts page, not on its own page."""
    corpus = [E(ACP_URL, "own_page", "page", ACP_OWN), E(ACP_CFA, "strong", "subpage", ACP_CFA_TEXT)]
    v = dc.check_conference({}, dict(ACP_ROW), ctx(37, corpus=corpus, source_facts=ACP_FACTS))
    assert "abstract_deadline" not in v.row and ("abstract_deadline", dc.ABSTRACT_SITEWIDE) not in codes(v)
    assert v.evidence["abstract_deadline"]["url"] == ACP_CFA


def test_guard_acpgbi_2631_other_event_still_loses_the_sitewide_date():
    """guard: another event of the source (no own call page) still loses the site-wide date; a STRONG text that does not
    name this event never saves it."""
    other = dict(ACP_ROW, id=2631, conference_name="2027 Tripartite Meeting", source_url=ACP_URL.replace("1829", "1894"),
                 venue_name="Ernest N. Morial Convention Center", city="New Orleans", start_date="2027-05-22")
    page = ("2027 Tripartite Meeting\nACPGBI 2027 Annual Meeting Call for Abstracts\n22 - 25 May 2027\nNew Orleans\n"
            + ABOUT)
    for corpus in ([E(other["source_url"], "own_page", "page", page)],
                   [E(other["source_url"], "own_page", "page", page), E(ACP_CFA, "strong", "subpage", ACP_CFA_TEXT)]):
        v = dc.check_conference({}, other, ctx(37, corpus=corpus, source_facts=ACP_FACTS))
        assert ("abstract_deadline", dc.ABSTRACT_SITEWIDE) in codes(v) and v.row["abstract_deadline"] is None


SBNS_URL = "https://www.sbns.org.uk/event-calendar/sbns-glasgow.html"
SBNS_ROW = dict(id=3291, source_id=129, conference_name="Glasgow 2027", source_url=SBNS_URL, start_date="2027-04-27",
                end_date="2027-04-30", abstract_deadline="2026-12-14", abstract_open=True, venue_name="Double Tree by Hilton",
                city="Glasgow")
SBNS_FACTS = {"abstract_deadline_counts": {"2026-12-14": 6}}
SBNS_OWN = ("Glasgow 2027\nAbstract Submission\n" + ABOUT + "\nThe full academic programme will be available towards the end "
            "of January 2027, following the scoring of abstracts.\nThe Abstract line closes on the 14 th December.\n"
            "We look forward to welcoming you Glasgow in the Spring.")


def test_red_sbns_3291_yearless_spaced_ordinal_deadline_is_its_own():
    """red on 3a39af4: "14 th December" (an ordinal in <sup>) was not read as a date, so the event's own deadline was
    removed as site-wide."""
    v = dc.check_conference({}, dict(SBNS_ROW), ctx(129, corpus=[E(SBNS_URL, "own_page", "page", SBNS_OWN)],
                                                    source_facts=SBNS_FACTS))
    assert "abstract_deadline" not in v.row and "abstract_deadline" in v.evidence


def test_guard_sbns_3544_related_events_dates_do_not_save_the_sitewide_date():
    leeds = dict(SBNS_ROW, id=3544, conference_name="Leeds 2027", source_url=SBNS_URL.replace("glasgow", "leeds-2027"),
                 start_date="2027-10-12", end_date="2027-10-15", venue_name="QEII Conference Centre", city="Leeds")
    page = ("Leeds 2027\nAbstract Submission\n" + ABOUT + "\nVenue: QEII Conference Centre, Leeds\n" + "Programme to follow. " * 12
            + "\nRelated events\nSBNS Winter Meeting\n14-15 Dec")
    v = dc.check_conference({}, leeds, ctx(129, corpus=[E(leeds["source_url"], "own_page", "page", page)],
                                          source_facts=SBNS_FACTS))
    assert ("abstract_deadline", dc.ABSTRACT_SITEWIDE) in codes(v) and v.row["abstract_deadline"] is None


# ============================================================================================ 3. the stored-price net
REG = URL + "/registration/"
OWN = E(URL, "own_page", "page", "AKI Course 2027\n" + ABOUT)


def _legacy(label, price, i, cur="EUR", **kw):
    """a stored tier written before the contract: no evidence page recorded"""
    return dict(tier(label, price, cur, evidence_url=None, evidence_identity=None, **kw), id=i, conference_id=1)


def _run(monkeypatch, stored, proposals, corpus):
    r = row()
    sb = install(monkeypatch, conferences=[r], pricing_tiers=copy.deepcopy(stored), data_quarantine=[])
    res = database.replace_pricing_tiers(r["id"], copy.deepcopy(list(proposals)), ctx=ctx(r["source_id"], corpus=list(corpus)),
                                         conf=r)
    return sb, res


def _unchanged(sb, stored):
    return (sorted(map(repr, sb.tables["pricing_tiers"])) == sorted(map(repr, stored))
            and not [q for q in sb.tables["data_quarantine"] if q.get("old_value")]
            and not [w for w in sb.writes("pricing_tiers") if w[0] in ("delete", "update")])


def _flags():
    return database.contract_stats().get(14, {}).get(FLAG, 0)


# discovery's html_to_lines renders the EADV registration grid one cell per line with an empty line between cells
EADV_CELLS = E(REG, "strong", "subpage", "\n\n".join([
    "Registration fees", "CATEGORIES", "EARLY BIRD", "MID RATE", "FULL RATE",
    "EADV Member", "300€", "450€", "500€", "EADV Senior Member", "150€", "225€", "250€",
    "Non Member (DELEGATE)", "900€", "1350€", "1500€"]))


def test_red_eadv_2953_cell_per_line_grid_keeps_the_stored_set(monkeypatch, on):
    """red on 3a39af4: tonight's sweep read only each row's first cell; the stored MID / FULL rates sit 4+ lines below their
    row label (blank lines between cells) and were judged 'not on the page' -> the 9-price set was replaced by 3."""
    stored = [_legacy(f"{cat} · {col}", p, i) for i, (cat, col, p) in enumerate([
        ("EADV Member", "EARLY BIRD", 300), ("EADV Member", "MID Rate", 450), ("EADV Member", "Full Rate", 500),
        ("EADV Senior Member", "EARLY BIRD", 150), ("EADV Senior Member", "MID Rate", 225),
        ("EADV Senior Member", "Full Rate", 250), ("Non Member (DELEGATE)", "EARLY BIRD", 900),
        ("Non Member (DELEGATE)", "MID Rate", 1350), ("Non Member (DELEGATE)", "Full Rate", 1500)], start=10)]
    proposals = [tier(lab, p, "EUR", evidence_url=REG, evidence_identity="strong")
                 for lab, p in (("EADV Member", 300), ("EADV Senior Member", 150), ("Non Member (DELEGATE)", 900))]
    sb, res = _run(monkeypatch, stored, proposals, [OWN, EADV_CELLS])
    assert _unchanged(sb, stored) and res["unconfirmed"] == 1 and res["removed"] == 0 and _flags() == 1


# the live registration page of EADV Congress 2027 (2026-12-11) as discovery renders it: one cell per line, blank lines between
_GRID = ["CATEGORIES", "EARLY BIRD", "MID RATE", "FULL RATE"]
EADV_GRIDS = E(REG, "strong", "subpage", "\n\n".join(
    ["Ticket types and fees", "Full Ticket includes", "Admission to live Congress Scientific Sessions", "Transportation pass"]
    + _GRID + ["EADV Member", "465€", "580€", "700€", "EADV Senior Member", "200€", "250€", "300€",
               "EADV Nurse Member", "80€", "80€", "80€", "Non Member (DELEGATE)", "1400€", "1740€", "2085€",
               "Nurse", "200€", "300€", "400€"]
    + ["1-day ticket includes", "Admission to live Congress Scientific Sessions", "Access to Subspecialty sessions",
       "Access to ePosters area, MyEADV Booth and Patient Organisations Area"]
    + _GRID + ["EADV Member", "225€", "275€", "335€", "Non Member (DELEGATE)", "Non Member (INDUSTRY)", "465€", "580€", "700€"]
    + ["Virtual Ticket includes", "Access to the virtual Congress Platform with live-streamed scientific sessions",
       "Access to the online library of ePosters and abstracts", "CATEGORIES", "EARLY BIRD", "FULL RATE",
       "EADV Member", "250€", "400€", "EADV Senior Member", "125€", "200€", "EADV Nurse Member", "80€", "80€",
       "Non Member Nurse", "130€", "250€"]))


def test_red_eadv_4335_amounts_still_on_ticket_lines_keep_the_stored_set(monkeypatch, on):
    """red on 3a39af4: €400 / €700 were stored under a grid's heading line ('1-day ticket includes', 'Virtual Ticket
    includes'); the amounts are still printed in the registration grids, so a 2-row read does not replace them."""
    stored = [dict(_legacy("1-day ticket includes", 400, 1), evidence_url=REG, evidence_identity="strong"),
              dict(_legacy("Virtual Ticket includes", 700, 2), evidence_url=REG, evidence_identity="strong"),
              dict(_legacy("EADV Nurse Member", 80, 3), evidence_url=REG, evidence_identity="strong")]
    proposals = [tier(lab, p, "EUR", evidence_url=REG, evidence_identity="strong")
                 for lab, p in (("EADV Nurse Member", 80), ("Non Member Nurse", 130))]
    sb, res = _run(monkeypatch, stored, proposals, [OWN, EADV_GRIDS])
    assert _unchanged(sb, stored) and res["unconfirmed"] == 1 and _flags() == 1


def test_guard_amounts_gone_from_the_page_are_still_replaced(monkeypatch, on):
    """guard: a complete read whose pages no longer print the stored amounts replaces them (real price changes)."""
    stored = [_legacy("EADV Member · MID Rate", 455, 1), _legacy("EADV Member · Full Rate", 505, 2)]
    proposals = [tier("EADV Member", 300, "EUR", evidence_url=REG, evidence_identity="strong")]
    sb, res = _run(monkeypatch, stored, proposals, [OWN, EADV_CELLS])
    assert sorted(t["price_gbp"] for t in sb.tables["pricing_tiers"]) == [300] and res["removed"] == 2 and _flags() == 0


def test_guard_an_amount_only_on_a_junk_line_does_not_shield(monkeypatch, on):
    """guard (FW10b): the stored amount is printed only on a hotel line -> not a ticket still on the page."""
    page = E(REG, "strong", "subpage", "Registration fees\nDelegate: €300\nHotel room per night: €145")
    stored = [_legacy("Delegate", 300, 1), _legacy("Standard", 145, 2)]
    sb, res = _run(monkeypatch, stored, [tier("Delegate", 300, "EUR", evidence_url=REG, evidence_identity="strong")],
                   [OWN, page])
    assert sorted(t["price_gbp"] for t in sb.tables["pricing_tiers"]) == [300] and _flags() == 0


# ============================================================================================ 4. junk new tiers
ESICM_PAGE = E(URL, "own_page", "page", "AKI Course 2027\n" + ABOUT + "\nRegistration fees\n"
               "NON-Member = 560€\nESICM Member in Training = 0€\n"
               "Note: Current Datathon participants are eligible for an additional €100 discount on the registration fee. "
               "Don't miss this opportunity!")


def test_red_esicm_2765_note_line_is_no_ticket():
    """red on 3a39af4: the discount note became a €100 tier (its label names 'participants', a ticket category)."""
    note = tier("Note: Current Datathon participants are eligible for an additional", 100, "EUR")
    v = dc.check_tiers([note], row(), ctx(corpus=[ESICM_PAGE]))
    assert not v.kept and v.rejected[0][1] == fee_rules.FEE_LABEL_NOT_TICKET
    swept = fee_rules.ticket_tiers_from_text(ESICM_PAGE.text, conf=row())
    assert 100 not in [t["price_gbp"] for t in swept]


def test_guard_esicm_genuine_rate_on_the_same_page_is_kept():
    v = dc.check_tiers([tier("NON-Member", 560, "EUR")], row(), ctx(corpus=[ESICM_PAGE]))
    assert [k["price_gbp"] for k in v.kept] == [560]


BTS_URL = "https://www.eventbrite.co.uk/e/thoracic-ultrasound-course-uk-residents-only-tickets-1992814643243"
BTS_PAGE = ("THORACIC ULTRASOUND COURSE - UK RESIDENTS ONLY\n" + ABOUT + "\nFree parking available on site\n"
            "Please feel free to contact the organiser with any questions\nCOURSE FEE: £399\nSold out")
# the listing's JSON-LD offer, as an extractor-supplied structured text
BTS_LD = ('{"@type": "AggregateOffer", "lowPrice": "0.0", "highPrice": "0.0", "availability": "SoldOut", '
          '"priceCurrency": "GBP"}')


def test_red_bts_3598_free_tier_needs_free_wording_for_it():
    """red on 3a39af4: 'Registration · Free' £0 was evidenced by "feel free to contact" (its own 'Free' as the label word) and
    by a bare 0.0 in the JSON-LD offer of a sold-out £399 course."""
    free = tier("Registration · Free", 0, evidence_url=BTS_URL)
    for corpus in ([E(BTS_URL, "own_page", "page", BTS_PAGE)],
                   [E(BTS_URL, "own_page", "page", BTS_PAGE), E(BTS_URL, "own_page", "structured", BTS_LD)]):
        v = dc.check_tiers([free], row(source_url=BTS_URL), ctx(126, corpus=corpus))
        assert not v.kept and v.rejected[0][1] == dc.FEE_NO_EVIDENCE


def test_guard_bts_3598_another_events_free_card_is_no_evidence():
    """guard (seen in the OR-FW5 pre-flight): Eventbrite's "more events from this organiser" block prints another course's
    'Free' beside "Get tickets"; with the label's own 'Free' removed, the free word still needs 'registration' near it."""
    page = (BTS_PAGE + "\nMore events from this organiser\nWed 19 May \u2022 8:00 am\nChest Drain Course Kettering General "
            "Hospital \u2022 Kettering\nFew tickets left\nFree\nGet tickets")
    v = dc.check_tiers([tier("Registration · Free", 0, evidence_url=BTS_URL)], row(source_url=BTS_URL),
                       ctx(126, corpus=[E(BTS_URL, "own_page", "page", page)]))
    assert not v.kept


def test_free_tier_printed_for_its_category_is_kept():
    """guard for the first case; red on 3a39af4 for the second: the free word next to the label's other words ('Registration')
    is evidence - before OR-FW5 the label's own 'Free' was the only token asked for, so a second free word had to be near."""
    page = E(URL, "own_page", "page", "AKI Course 2027\n" + ABOUT + "\nRegistration fees\nTrainees: Free\nConsultants: £120")
    v = dc.check_tiers([tier("Trainees · Free", 0), tier("Consultants", 120)], row(), ctx(corpus=[page]))
    assert sorted(k["price_gbp"] for k in v.kept) == [0, 120]
    page = E(URL, "own_page", "page", "AKI Course 2027\n" + ABOUT + "\nRegistration\nThis event is free to attend.")
    assert dc.check_tiers([tier("Registration · Free", 0)], row(), ctx(corpus=[page])).kept


def test_contract_version_bumped():
    assert dc.CONTRACT_VERSION == "2026-12-12.1"
