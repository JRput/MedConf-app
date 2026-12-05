"""Offline tests for extractors/description_text.py and the per-source description fixes (templates out,
sentence-boundary cuts, junk pick-ups). No network."""
import re

import pytest

from extractors import ems_calendar
from extractors.bia import BiaExtractor
from extractors.bsge import BsgeExtractor
from extractors.description_text import cut_at_sentence, is_admin_or_nav, prose_summary, strip_json_ld_and_urls
from extractors.eadv import EadvExtractor
from extractors.eanm import EanmExtractor
from extractors.ersnet import ErsnetExtractor
from extractors.sccm import SccmExtractor
from extractors.tribe_events import _first_sentences, pick_description


# ── helper: cut_at_sentence ─────────────────────────────────────────────────

def test_cut_keeps_whole_sentences_only():
    t = "Dr. Smith opens the day. Then lunch is served. Final talk starts at three"
    assert cut_at_sentence(t, 40) == "Dr. Smith opens the day."
    assert cut_at_sentence(t, 60) == "Dr. Smith opens the day. Then lunch is served."


def test_cut_returns_none_when_no_full_sentence_fits():
    assert cut_at_sentence("A very long sentence that runs on and on without any stop at all", 20) is None
    assert cut_at_sentence("", 100) is None and cut_at_sentence(None, 100) is None


def test_cut_returns_short_text_whole_and_collapses_whitespace():
    assert cut_at_sentence("  One   two\n three  ", 100) == "One two three"


def test_cut_never_ends_on_an_abbreviation_or_initial():
    t = "Led by Prof. A. Jones of the college. More follows afterwards in the second session of the day."
    out = cut_at_sentence(t, 60)
    assert out == "Led by Prof. A. Jones of the college."


def test_cut_result_always_ends_a_sentence():
    t = "First sentence here. Second sentence follows! Third one is a question? Fourth has no stop"
    for n in range(20, 90, 7):
        out = cut_at_sentence(t, n)
        assert out is None or (len(out) <= n and re.search(r"[.!?]$", out))


# ── helper: strip_json_ld_and_urls ──────────────────────────────────────────

def test_strip_json_ld_balanced_and_url_lead_in():
    t = 'Overview {"@context":"https://schema.org","@type":"Event","name":"A {x}"} Join us for the day. Please visit https://x.org/reg.'
    assert strip_json_ld_and_urls(t) == "Overview Join us for the day."


def test_strip_unterminated_json_goes_to_the_end_and_prose_braces_survive():
    assert strip_json_ld_and_urls('Great course. More text {"a": 1') == "Great course. More text"
    assert strip_json_ld_and_urls("A talk on ECG [1] and {braces} ok.") == "A talk on ECG [1] and {braces} ok."


def test_strip_urls_and_emails():
    assert strip_json_ld_and_urls("Contact info@x.org or see www.a.com/b, for details.") == "Contact or for details."


# ── helper: is_admin_or_nav / prose_summary ─────────────────────────────────

@pytest.mark.parametrize("junk", [
    "All prices are VAT exempt. Members benefit from a reduced rate.",
    "Registration now OPEN",
    "Registration Bursaries Accreditation Overview Programme Speakers",
    'Overview {"@context": "https://schema.org"}',
])
def test_admin_or_nav_junk(junk):
    assert is_admin_or_nav(junk)


def test_admin_or_nav_keeps_real_summaries():
    assert not is_admin_or_nav("This two-day course teaches practical ultrasound skills for acute physicians and trainees.")
    assert not is_admin_or_nav("Personal Development Course 4/5 prepares external examiners for the role.")


def test_prose_summary_skips_key_dates_list_and_keeps_prose():
    t = ("Key dates Abstract submission opens 1 March 2026 Registration opens 4 April 2026 Early bird closes 1 June 2026 "
         "Welcome. The congress brings together obstetricians and gynaecologists to share clinical evidence and training. "
         "Register now at https://x.org/reg. Prices are VAT exempt.")
    out = prose_summary(t, 320)
    assert out == "The congress brings together obstetricians and gynaecologists to share clinical evidence and training."


def test_prose_summary_none_for_nav_and_json():
    assert prose_summary('Registration Bursaries Accreditation Overview Programme {"@context":"https://schema.org"}') is None
    assert prose_summary("Registration now OPEN Please visit https://x.org/reg") is None


# ── template generators removed ─────────────────────────────────────────────

def test_eadv_partner_without_page_summary_has_no_template():
    out = EadvExtractor({"id": 81}).detail_from_html(
        "<html><head></head><body></body></html>",
        {"title": "EADV Symposium 2027", "start_date": "2027-05-01", "end_date": "2027-05-03", "_place": "Berlin, Germany",
         "_partner": True, "booking_url": "https://example.org/x"}, None)
    assert not out.get("description")


def test_eadv_own_event_without_page_summary_has_no_template():
    out = EadvExtractor({"id": 81}).detail_from_html(
        "<html></html>", {"title": "EADV Symposium 2027", "start_date": "2027-05-01", "end_date": "2027-05-03", "_place": "Berlin, Germany"}, None)
    assert not out.get("description")


def test_sccm_hosted_training_without_hint_has_no_template():
    out = SccmExtractor({"id": 52})._card_detail(
        {"title": "ACLS - Acme Hospital", "start_date": "2027-03-01"},
        {"end_date": None, "location": "", "online": True, "types": ["Hosted Training"], "categories": ["ACLS"], "href": ""},
        lambda p: None)
    assert out.get("description") is None


def test_eanm_esmit_generic_blurb_and_composed_filler_are_gone(monkeypatch):
    e = EanmExtractor({"id": 51})
    monkeypatch.setattr(e, "_page_meta", lambda url: "The ESMIT school offers education in nuclear medicine across Europe for everyone.")
    out = e._soft_fields("Some Course", "", "https://esmit.eanm.org/x", False, lambda p: None,
                         shell={"start_date": "2027-01-01", "end_date": "2027-01-02"}, society="EANM", fmt="online")
    assert not out.get("description")
    assert not hasattr(EanmExtractor, "_composed_description")


def test_eanm_first_paragraph_cuts_at_a_sentence():
    para = ("This course covers molecular imaging for clinicians and physicists. " * 12).strip()
    out = EanmExtractor._first_paragraph(para)
    assert out and len(out) <= 450 and out.endswith(".")


# ── junk pick-ups ───────────────────────────────────────────────────────────

_PAGE = "<html><body><h1>{title}</h1>{body}</body></html>"


def _wp_desc(cls, sid, title, body):
    out = cls({"id": sid}).detail_from_html(_PAGE.format(title=title, body=body), {"title": title}, lambda p: None)
    return out.get("description")


def test_bsge_registration_open_url_text_is_not_a_description():
    body = "<p>Registration now OPEN Please visit https://www.bsge.org.uk/register-now/ to book your place.</p>"
    assert _wp_desc(BsgeExtractor, 61, "BSGE Annual Scientific Meeting", body) is None


def test_bia_ics_fee_note_is_not_a_description():
    body = "<p>All prices are VAT exempt. Members benefit from a reduced delegate rate for this study day.</p>"
    assert _wp_desc(BiaExtractor, 73, "BIA/ICS Joint Study Day", body) is None


def test_bia_real_summary_is_kept_after_the_fee_note():
    body = ("<p>All prices are VAT exempt. Members benefit from a reduced delegate rate.</p>"
            "<p>This joint study day brings infection specialists and intensivists together to discuss sepsis, "
            "antimicrobial stewardship and the management of severe infections on the intensive care unit.</p>")
    out = _wp_desc(BiaExtractor, 73, "BIA/ICS Joint Study Day", body)
    assert out and out.startswith("This joint study day") and "VAT" not in out


def test_ers_nav_run_and_json_ld_are_not_a_description():
    body = ('<p>Registration Bursaries Accreditation Overview Programme Speakers {"@context":"https://schema.org",'
            '"@type":"Event","name":"Skills course","description":"x"}</p>')
    assert _wp_desc(ErsnetExtractor, 60, "Skills course: Interventional bronchoscopy", body) is None


def test_wordpress_family_long_description_is_cut_at_a_sentence():
    sentence = "This course gives clinicians a practical grounding in the topic and its evidence base. "
    body = f"<p>{sentence * 12}</p>"
    out = _wp_desc(BsgeExtractor, 61, "Cardiac Course", body)
    assert out and len(out) <= 600 and out.endswith(".")


def test_pick_description_drops_url_and_json_fragments():
    lines = ['Overview {"@context":"https://schema.org"} Join us.',
             "This meeting covers the diagnosis and management of common respiratory conditions in primary care."]
    assert pick_description(lines, "Resp meeting").startswith("This meeting covers")


def test_first_sentences_never_cuts_mid_sentence():
    text = "This is a reasonably long opening sentence about the course content. " * 20
    out = _first_sentences(text.strip(), 600)
    assert len(out) <= 600 and out.endswith(".")


def test_ems_calendar_description_skips_fee_note_and_cuts_at_sentence():
    class X(ems_calendar.EmsCalendarExtractor):
        pass
    x = X.__new__(X)
    intro = "All prices are VAT exempt. Members benefit from reduced rates."
    entry = "<p>" + ("A practical day of talks and workshops for intensive care clinicians and their teams. " * 10) + "</p>"
    out = x._description(intro, entry, {})
    assert out and out.endswith(".") and len(out) <= 600 and "VAT" not in out


# ── truncated text, caps and fallbacks ──────────────────────────────────────

def test_strict_drops_a_site_truncated_fragment_and_ellipsis_text_is_never_kept_whole():
    assert cut_at_sentence("Great meeting on breast cancer. It covers screening and prem", 700, strict=True) == "Great meeting on breast cancer."
    assert cut_at_sentence("Great meeting on breast cancer. It covers the navigated the r…", 700) == "Great meeting on breast cancer."
    assert cut_at_sentence("Short one liner", 700) == "Short one liner"          # lenient default keeps a complete short blurb


def test_sabcs_og_description_cut_mid_word_loses_the_fragment(monkeypatch):
    import extractors.sabcs as m
    home = ('<html><head><meta property="og:description" content="The San Antonio Breast Cancer Symposium brings together '
            'researchers and clinicians from around the world. It covers translational research, clinical trials and prem"></head>'
            '<body><h1>SABCS 2026</h1></body></html>')
    monkeypatch.setattr(m, "_fetch", lambda url, *a, **k: home)
    out = m.SABCSExtractor({"id": 20}).extract_detail(None, {"title": "SABCS"}, lambda p: None)
    assert out["description"].endswith("around the world.") and "prem" not in out["description"]


def test_rcr_rcem_rcog_fallback_is_prose_only():
    from extractors.rcem import RCEMExtractor
    from extractors.rcog import RCOGExtractor
    from extractors.rcr import RCRAIConferenceExtractor
    text = ("Key dates Abstract submission opens 1 March 2026 Registration opens 4 April 2026 "
            "The conference brings together clinicians to share the latest evidence and practical skills. "
            'Register at https://x.org/reg {"@context":"https://schema.org","@type":"Event"}')
    for cls in (RCEMExtractor, RCOGExtractor, RCRAIConferenceExtractor):
        out = cls({"id": 6})._extract_soft_fields(None, {"title": "X"}, lambda p: None, pre_text=text)
        assert out["description"] == "The conference brings together clinicians to share the latest evidence and practical skills.", cls
        junk = cls({"id": 6})._extract_soft_fields(None, {"title": "X"}, lambda p: None,
                                                   pre_text='Key dates Registration opens 4 April 2026 {"@context":"https://schema.org"}')
        assert not junk.get("description"), cls


def test_no_extractor_still_slices_a_description_and_appends_an_ellipsis():
    import glob
    bad = re.compile(r'(?:description|desc|chunk)\w*\W{0,6}=.*\+\s*["\'](?:…|\.\.\.)["\']')
    for p in glob.glob("extractors/*.py"):
        for n, line in enumerate(open(p, encoding="utf-8"), 1):
            assert not bad.search(line), f"{p}:{n}: {line.strip()}"


# ── review wave FV1: cut_at_sentence fallbacks, abbreviation rule, admin sentences only ────────

def test_cut_at_sentence_single_capital_is_a_sentence_end_unless_a_lowercase_word_follows():
    assert cut_at_sentence("A workshop on vitamin D. More text here.", 60) == "A workshop on vitamin D. More text here."
    assert cut_at_sentence("A workshop on vitamin D. More text here.", 30) == "A workshop on vitamin D."
    assert cut_at_sentence("Part A. Part B is next.", 10) == "Part A."
    assert cut_at_sentence("Changes to the U.S. policy are covered today. More follows soon.", 50) == \
        "Changes to the U.S. policy are covered today."


def test_cut_at_sentence_first_sentence_over_the_cap_is_returned_whole_up_to_twice_the_cap():
    s = "This is one reasonably long opening sentence about the course content and its aims."
    assert cut_at_sentence(s + " And a second one.", 60) == s            # 84 chars, cap 60 -> whole first sentence
    assert cut_at_sentence(s + " And a second one.", 30) is None         # more than twice the cap: nothing
    assert cut_at_sentence("word " * 60, 100) is None                    # no punctuation: a word cut would end mid-sentence


def test_drop_admin_sentences_keeps_the_prose():
    from extractors.description_text import drop_admin_sentences
    t = ("A practical two-day course in ultrasound for acute physicians and trainees. Registration is now open. "
         "It covers cardiac, lung and abdominal scanning with supervised hands-on sessions.")
    out = drop_admin_sentences(t)
    assert "now open" not in out and out.startswith("A practical two-day course") and out.endswith("hands-on sessions.")
    assert drop_admin_sentences("All prices are VAT exempt.") == ""
    assert drop_admin_sentences("Home About Contact Programme Speakers Venue") == ""


def test_wordpress_family_keeps_good_paragraph_with_one_admin_sentence():
    # (the page body has no paragraph of its own, so the meta description path is used; tribe_events.pick_description,
    # outside this ticket's write set, still rejects a whole BODY line that contains one admin sentence)
    meta = ("A practical course on wound care for surgical trainees, covering sutures and dressings in depth. "
            "Early bird rates apply until June. It suits trainees from every surgical specialty.")
    page = _PAGE.replace("<html>", f'<html><head><meta name="description" content="{meta}"></head>', 1)
    out = BsgeExtractor({"id": 61}).detail_from_html(page.format(title="Wound Care Course", body=""),
                                                    {"title": "Wound Care Course"}, lambda p: None).get("description")
    assert out and "A practical course" in out and "It suits trainees" in out and "Early bird" not in out


def test_ems_calendar_keeps_good_paragraph_with_one_cookie_or_booking_sentence():
    class X(ems_calendar.EmsCalendarExtractor):
        pass
    x = X.__new__(X)
    entry = ("<p>A practical day of talks and workshops for intensive care clinicians and their teams. "
             "Booking is now open. The programme covers sepsis, ventilation and delirium care.</p>")
    out = x._description("", entry, {})
    assert out and "now open" not in out and "sepsis" in out
