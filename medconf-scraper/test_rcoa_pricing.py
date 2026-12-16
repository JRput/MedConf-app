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


def test_ocr_reads_the_picture_before_vision(monkeypatch):
    import base64
    import vision
    from pathlib import Path
    from test_fee_picture_ocr import ocr
    if ocr.args[0]:
        import pytest
        pytest.skip("tesseract / pytesseract not installed")
    png = (Path(__file__).parent / "test_fixtures" / "rcoa_fee_picture_team_2027.png").read_bytes()
    e = RCoAExtractor({"id": 40})
    monkeypatch.setattr(e, "_as_data_urls",
                        lambda srcs: ["data:image/png;base64," + base64.b64encode(png).decode()] * len(srcs))
    monkeypatch.setattr(vision, "extract_pricing_from_images", lambda urls: (_ for _ in ()).throw(AssertionError("called")))
    tiers, ev = e._pricing(_team_data(), {"start_date": "2026-12-17"})
    assert {t["tier_label"]: t["price_gbp"] for t in tiers} == {
        "Member/Fellow": 490.0, "Anaesthetists in Training/MTI Doctor/Parental Leave": 490.0, "Non-Members": 490.0}
    assert "£45" not in ev                       # the admin charge in the terms text is never a ticket


def test_one_unreadable_picture_means_ocr_is_not_used(monkeypatch):
    import extractors.fee_picture_ocr as ocr_mod
    import vision
    e = RCoAExtractor({"id": 40})
    data = _team_data()
    data["panel_imgs"]["Pricing"].append({"src": TEAM.replace("TEAM", "TEAM%20extra"), "alt": ""})
    monkeypatch.setattr(e, "_as_data_urls", lambda srcs: ["a", "b"])
    monkeypatch.setattr(ocr_mod, "read_fee_picture",
                        lambda u: [{"tier_label": "Member/Fellow", "price_gbp": 490.0, "currency": "GBP"}] if u == "a" else [])
    calls = []
    monkeypatch.setattr(vision, "extract_pricing_from_images", lambda urls: calls.append(urls) or [])
    tiers, ev = e._pricing(data, {"start_date": "2026-12-17"})
    assert calls and tiers == [] and ev is None   # never a partial set from one of two pictures


def test_two_pictures_one_unreadable_gives_no_prices(monkeypatch):
    # Anaesthesia 2027 (16 Dec): in-person + online tables; a combined vision call returned only the online one.
    import extractors.fee_picture_ocr as ocr_mod
    import vision
    e = RCoAExtractor({"id": 40})
    data = _team_data()
    data["panel_imgs"]["Pricing"] = [{"src": TEAM.replace("TEAM", "Slide1"), "alt": ""},
                                     {"src": TEAM.replace("TEAM", "Slide2"), "alt": ""}]
    monkeypatch.setattr(e, "_as_data_urls", lambda srcs: ["in-person", "online"])
    monkeypatch.setattr(ocr_mod, "read_fee_picture", lambda u: [])
    online = [{"tier_label": "One day online · Member/Fellow", "price_gbp": 190.0, "currency": "GBP"}]
    asked = []
    monkeypatch.setattr(vision, "extract_pricing_from_images",
                        lambda urls: asked.append(list(urls)) or (online if urls == ["online"] else []))
    tiers, ev = e._pricing(data, {"start_date": "2027-05-12"})
    assert tiers == [] and ev is None
    assert all(len(u) == 1 for u in asked)                  # one picture per call, never a combined read


def test_two_pictures_both_read_gives_both_tables(monkeypatch):
    import extractors.fee_picture_ocr as ocr_mod
    e = RCoAExtractor({"id": 40})
    data = _team_data()
    data["panel_imgs"]["Pricing"] = [{"src": TEAM.replace("TEAM", "Slide1"), "alt": ""},
                                     {"src": TEAM.replace("TEAM", "Slide2"), "alt": ""}]
    monkeypatch.setattr(e, "_as_data_urls", lambda srcs: ["in-person", "online"])
    monkeypatch.setattr(ocr_mod, "read_fee_picture", lambda u: [
        {"tier_label": f"One day {u} · Member/Fellow", "price_gbp": 280.0 if u == "in-person" else 190.0,
         "currency": "GBP"}])
    tiers, ev = e._pricing(data, {"start_date": "2027-05-12"})
    assert {t["tier_label"] for t in tiers} == {"One day in-person · Member/Fellow", "One day online · Member/Fellow"}


def test_picture_that_cannot_be_fetched_gives_no_prices(monkeypatch):
    e = RCoAExtractor({"id": 40})
    data = _team_data()
    data["panel_imgs"]["Pricing"].append({"src": TEAM.replace("TEAM", "Slide2"), "alt": ""})
    monkeypatch.setattr(e, "_as_data_urls", lambda srcs: ["only-one"])
    assert e._pricing(data, {"start_date": "2026-12-17"}) == ([], None)
