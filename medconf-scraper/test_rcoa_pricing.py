"""RCoA (source 40): fee pictures (Rai's flags 2026-12-16). Picture names are the live pages' on 16 Dec."""
import data_contract as dc
from extractors.rcoa import RCoAExtractor, image_is_for_this_edition, _tier_evidence_text, _image_name

UPD = "https://www.rcoa.ac.uk/sites/default/files/styles/body_image/public/2026-11/"
TEAM = "https://www.rcoa.ac.uk/sites/default/files/styles/body_image/public/2026-07/Pricing%20table%20template%20-%20TEAM%202026.jpg"


def test_other_editions_picture_is_skipped():
    # Anaesthetic Updates 26-28 Jan 2027 carries both pictures
    assert image_is_for_this_edition(UPD + "Updates%2026-27%20Pricing%20table.jpg", "", "2027-01-26", "2027-01-28")
    assert not image_is_for_this_edition(UPD + "NEW%20Pricing%20table%20for%20Sept%20Updates%202026.jpg", "",
                                         "2027-01-26", "2027-01-28")
    assert image_is_for_this_edition(UPD + "NEW%20Pricing%20table%20for%20Sept%20Updates%202026.jpg", "",
                                     "2026-09-14", "2026-09-16")


def test_picture_without_a_month_or_event_without_dates_is_kept():
    assert image_is_for_this_edition(TEAM, "Pricing table - TEAM 2026", "2027-04-29", "2027-04-30")
    assert image_is_for_this_edition(UPD + "NEW%20Pricing%20table%20for%20Sept%20Updates%202026.jpg", "", None)


def test_month_words_inside_other_words_do_not_count():
    # "template", "Updates", "Members", "Decision" contain no stand-alone month
    assert image_is_for_this_edition(UPD + "Members%20template%20Decision.jpg", "", "2027-01-26")


def test_event_spanning_two_months():
    assert image_is_for_this_edition(UPD + "Pricing%20Nov.jpg", "", "2026-11-30", "2026-12-02")
    assert image_is_for_this_edition(UPD + "Pricing%20Dec.jpg", "", "2026-11-30", "2026-12-02")


def _team_data():
    return {"date_text": "17 to 18 December 2026", "details": {},
            "panel_text": {"Overview": "x", "Pricing": "2026 prices apply Pricing Terms and Conditions ... £45 administration charge"},
            "panel_imgs": {"Pricing": [{"src": TEAM, "alt": "Pricing table - TEAM 2026"}]}}


def test_pricing_reads_the_picture_and_gives_evidence(monkeypatch):
    import vision
    e = RCoAExtractor({"id": 40})
    monkeypatch.setattr(e, "_as_data_urls", lambda srcs: ["data:image/jpeg;base64,AAAA"] * len(srcs))
    read = [{"tier_label": "Member/Fellow", "price_gbp": 490.0, "currency": "GBP"},
            {"tier_label": "Anaesthetists in Training/MTI Doctor/Parental Leave", "price_gbp": 490.0, "currency": "GBP"},
            {"tier_label": "Non-Members", "price_gbp": 490.0, "currency": "GBP"}]
    calls = []
    monkeypatch.setattr(vision, "extract_pricing_from_images", lambda urls: calls.append(1) or ([] if len(calls) == 1 else read))
    tiers, ev = e._pricing(_team_data(), {"start_date": "2026-12-17"})
    assert len(calls) == 2 and tiers == read          # one empty answer, then a retry
    assert "Member/Fellow: £490.00" in ev and "Non-Members: £490.00" in ev
    url = "https://www.rcoa.ac.uk/events/uk-training-emergency-airway-management-worcester-dec-2026"
    ctx = dc.ContractContext(source_id=40, writer="scraper", corpus=[
        {"url": url, "identity": "own_page", "kind": "structured", "text": ev}])
    v = dc.check_tiers(tiers, {"conference_name": "UK Training in Emergency Airway Management (TEAM)",
                               "start_date": "2026-12-17"}, ctx)
    assert len(v.kept) == 3 and not v.rejected


def test_only_other_editions_pictures_means_no_vision_call(monkeypatch):
    import vision
    e = RCoAExtractor({"id": 40})
    monkeypatch.setattr(e, "_as_data_urls", lambda srcs: ["data:x"] * len(srcs))
    monkeypatch.setattr(vision, "extract_pricing_from_images", lambda urls: (_ for _ in ()).throw(AssertionError("called")))
    data = {"date_text": "26 to 28 January 2027", "details": {},
            "panel_text": {"Pricing": "For Low Middle Income Countries the cost will be £20 per day."},
            "panel_imgs": {"Pricing": [{"src": UPD + "NEW%20Pricing%20table%20for%20Sept%20Updates%202026.jpg", "alt": ""}]}}
    tiers, ev = e._pricing(data, {})
    assert tiers == [] and ev is None


def test_image_name():
    assert _image_name(TEAM, "alt").startswith("Pricing table template - TEAM 2026 | alt")
