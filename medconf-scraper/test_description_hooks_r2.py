"""R2 (description mission, read failures): pages the reader used to refuse or find 'no text' although they carry the event's own
description. Each test is a small structural copy of the real case (no names / addresses). Network, browser and database are injected."""
from pathlib import Path

import pytest

import description_pages as P
from test_description_pages import ALLOW, _eanm, _eanm_fetch, row, world

FX = Path(__file__).parent / "test_fixtures" / "descriptions" / "pages"


def fx(name: str) -> str:
    return (FX / name).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def _clean_caches():
    P._PAGE_CACHE.clear()
    yield
    P._PAGE_CACHE.clear()


def judge(r, html, siblings=(), url=None):
    url = url or r["source_url"]
    reason, text = P._judge_html(r, url, html, list(siblings), False, read_shared=False)
    return reason, text


# ---------------------------------------------------------------- reader: prose, fee sentences, headings

def test_title_case_sentence_naming_the_event_is_prose():
    text = fx("r2_acep_webinar.html")
    cleaned = P.clean_page_text(text)
    assert P.prose_chars(cleaned) >= P.MIN_PROSE_CHARS            # old rule: 0 (the sentence quotes a Title Case title)
    # a bare Title Case title is still not prose
    assert P.prose_chars("The Black Swan Reality: When No Cavalry is Coming: Adapting Operational Realities for Homeland Defense") == 0


def test_acep_style_webinar_page_is_read():
    r = row(conference_name="The Black Swan Reality: When No Cavalry is Coming", source_url="https://acep.example/webinar/black-swan")
    reason, text = judge(r, fx("r2_acep_webinar.html"))
    assert reason is None and "pleased to present this educational webinar" in text


def test_fee_sentences_are_dropped_not_the_whole_line():
    line = ("The College will run two review days in 2027 on 23 April in London and 22 October in Birmingham. "
            "The content is the same for both days so you only need to book one day. Associate members - £55. "
            "Non-members -£105. This [...]")
    kept = P.drop_fee_sentences(line)
    assert "23 April in London" in kept and "£" not in kept and not kept.endswith("[...]")
    assert P.drop_fee_sentences("Members £55 and non-members £105 pay the fee on the door of the venue") == \
        "Members £55 and non-members £105 pay the fee on the door of the venue"      # one-sentence price line: left to is_fee_line


def test_page_paragraph_that_mentions_a_price_keeps_its_event_sentences():
    text = P.clean_page_text(fx("r2_rcophth_event.html"))
    assert "refresher course intended for medical students" in text
    assert "will run two Ophthalmology Review Days" in text and "£" not in text
    assert "essential ophthalmology knowledge" in text


def test_widget_wrapper_class_is_not_chrome():
    text = P.clean_page_text(fx("r2_sbns_widget.html"))
    assert "looking forward to welcoming you all" in text and "pleased to announce" in text


def test_own_section_headings_do_not_cut_the_page():
    r = row(conference_name="PGT Consortium Seminar on troubleshooting: from referral to report", source_url="https://repro.example/campus/pgt/")
    reason, text = judge(r, fx("r2_eshre_sections.html"))
    assert reason is None and "troubleshoot the whole preimplantation genetic testing pathway" in text
    assert "official language of the course is English" in text


def test_a_real_event_heading_still_cuts():
    html = fx("r2_eshre_sections.html").replace("<h2>Practicalities</h2>",
        "<h2>Hepatology Masterclass 2027</h2><p>A different masterclass of the society with its own programme and faculty.</p>"
        "<h2>Nephrology Summit 2027</h2><p>Another event listed on the page.</p><h2>Practicalities</h2>")
    r = row(conference_name="PGT Consortium Seminar on troubleshooting: from referral to report", source_url="https://repro.example/campus/pgt/")
    reason, text = judge(r, html)
    assert reason is None and "Hepatology" not in text and "Nephrology" not in text


def test_landing_page_without_h1_keeps_its_hero_heading():
    r = row(conference_name="EAPS 2027", source_url="https://eaps.example/")
    reason, text = judge(r, fx("r2_eaps_landing.html"))
    assert reason is None and "united paediatricians" in text and "Satellite Symposium" not in text


def test_product_page_with_date_in_h1_is_read_without_related_products():
    r = row(conference_name="Advanced MSK ultrasound course", start_date="2027-02-27",
            source_url="https://ultra.example/product/27-28-february-2027-advanced-msk-ultrasound-course/")
    reason, text = judge(r, fx("r2_ultrasound_product.html"), siblings=["Introduction to MSK ultrasound course"])
    assert reason is None and "Hands on and dynamic advanced MSK ultrasound course" in text
    assert "12/13 June" not in text and "Day 1 Upper limb" not in text


def test_date_line_h1_is_not_another_events_name():
    r = row(conference_name="Euroanaesthesia 2027", source_url="https://esaic.example/events/euroanaesthesia-2027/")
    html = fx("r2_esaic_event.html")
    assert "<h1" not in P.demote_date_strip_headings(html)
    reason, text = judge(r, html)
    assert reason is None and "recognised worldwide" in text


def test_a_heading_that_is_an_event_name_is_not_demoted():
    assert "<h1" in P.demote_date_strip_headings("<h1>Annual Congress 2027</h1>")


# ---------------------------------------------------------------- hooks

def test_eanm_organiser_page_with_other_years_in_its_related_strip_is_read():
    r = _eanm("symposium", name="Neuro Oncology Symposium 2027", organiser_url="https://symposium.example.org/")
    page = fx("r2_eortc_organiser.html")
    res = P.get_event_page(r, source={"id": 51}, browser=None, world=world(source_id=51), robots_ok=ALLOW,
                           fetch=lambda u: _eanm_fetch(u) if "stec" in u else page)
    assert res.outcome == "ok" and res.how == "extractor:eanm_organiser_page"
    assert "will bring together experts" in res.text and "Leukemia" not in res.text


def test_aacr_hook_with_nothing_falls_through_to_the_page():
    r = row(source_id=18, conference_name="Campus Argentina", start_date="2027-08-02",
            source_url="https://aacr.example/meeting/campus/")

    def fetch(u):
        if "meetings-and-workshops-calendar" in u:
            return "<html><body></body></html>"
        return fx("r2_aacr_event_div_prose.html")
    res = P.get_event_page(r, source={"id": 18}, browser=None, world=world(source_id=18), robots_ok=ALLOW, fetch=fetch)
    assert res.outcome == "ok" and res.how == "httpx"
    assert "translational cancer studies" in res.text


def _sccm_row(booking="https://host.example/fccs-course"):
    from extractors.sccm import parse_cards
    card = parse_cards(fx("r2_sccm_calendar.html"))[0]
    return row(source_id=52, conference_name=card["title"], start_date=card["start_date"], booking_url=booking,
               source_url=f"https://sccm.org/education-center/conference-calendar#evt-{card['ident']}")


def _sccm_world():
    """The catalogue as production sees it: every hosted-training row of the source cites the one calendar page."""
    return world(["Fundamentals Course-Another Hospital", "Ultrasound Course-Third Hospital"],
                 {"https://sccm.org/education-center/conference-calendar": 3}, source_id=52)


def test_sccm_card_without_description_reads_the_hosts_own_page():
    r = _sccm_row()

    def fetch(u):
        return fx("r2_sccm_host_page.html") if "host.example" in u else fx("r2_sccm_calendar.html")
    res = P.get_event_page(r, source={"id": 52}, browser=None, world=_sccm_world(), robots_ok=ALLOW, fetch=fetch)
    assert res.outcome == "ok" and res.url == "https://host.example/fccs-course"
    assert "first hours of management of the critically ill patient" in res.text


def test_sccm_card_without_description_and_unreadable_host_is_not_ok():
    r = _sccm_row()
    res = P.get_event_page(r, source={"id": 52}, browser=None, world=_sccm_world(), robots_ok=ALLOW,
                           fetch=lambda u: fx("r2_sccm_calendar.html") if "sccm.org" in u else None)
    assert res.outcome != "ok"                       # the shared calendar page is never the event's page
    assert res.how != "extractor:sccm_calendar_card"     # the card has no text: the generic path decided, not the hook


def _basl_row(frag, title):
    return row(source_id=122, conference_name=title, start_date="2027-01-22",
               source_url=f"https://basl.example/index.cfm/events/list/cid/16/eid/999#{frag}",
               booking_url=f"https://basl.example/index.cfm/events/list/cid/16/eid/999#{frag}")


def test_basl_event_reads_its_own_writeup_on_the_shared_listing():
    page = fx("r2_basl_listing.html")
    r1 = _basl_row("eventContent820", "School of Hepatology (face to face event)")
    r2 = _basl_row("eventContent824", "Wilson's Disease Special Interest Group Annual Meeting")
    for r, mine, other in ((r1, "excellent platform for trainees", "Wilson"), (r2, "key clinical updates", "School")):
        res = P.get_event_page(r, source={"id": 122}, browser=None, world=world(source_id=122), robots_ok=ALLOW, fetch=lambda u: page)
        assert res.outcome == "ok" and res.how == "extractor:basl_listing_writeup"
        assert mine in res.text and other not in res.text
        assert "@" not in res.text and "pharmaceutical" not in res.text


def test_basl_event_no_longer_listed_is_fetch_failed_not_no_text():
    r = _basl_row("eventContent999", "Gone Meeting")
    res = P.get_event_page(r, source={"id": 122}, browser=None, world=world(source_id=122), robots_ok=ALLOW,
                           fetch=lambda u: fx("r2_basl_listing.html"))
    assert res.outcome == "fetch_failed"


def test_an_events_own_webinar_series_wording_is_not_a_hub_cue():
    own = "\n".join(["This webinar series aims to give clinicians a clear practical approach to the assessment of fitness."] * 6)
    assert not P.hub_page(own)                                      # old rule: six 'webinar series' lines = a hub
    promo = "\n".join(["Save 20% with code SPRING", "Scholarships are available", "Exhibition space is on sale",
                        "Become a member today", "Apply today for a scholarship"])
    assert P.hub_page(promo)


def test_page_that_is_mostly_the_last_edition_is_refused_even_with_one_save_the_date_line():
    html = ("<html><head><title>Annual Meeting - Home | Example Society</title></head><body><main><h1>Annual Meeting - Home</h1>"
            "<p>Thank you to all participants of the 2026 meeting in Denver, which ended in October 2026. Claim your credit by December 2026.</p>"
            "<p>Recorded content from the 2026 meeting stays available for three years, and the 2026 posters are online until November 2026.</p>"
            "<p>Learn more about registration options for the 2026 annual meeting in Denver and its early programmes.</p>"
            "<p>The annual meeting 2027 will be held October 27-31, 2027 at a convention centre in San Diego, California.</p></main></body></html>")
    r = row(conference_name="Annual Meeting 2027", start_date="2027-10-27", source_url="https://society.example/meeting/")
    reason, text = judge(r, html)
    assert reason == "other_edition:year_majority:2026"
    # a 2027 page that mentions the previous year a couple of times is fine
    ok_html = html.replace("2026", "2027", 5)
    assert P.year_majority_conflict(r, P.clean_page_text(ok_html)) is None
