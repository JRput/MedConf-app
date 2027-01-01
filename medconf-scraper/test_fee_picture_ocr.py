"""Fee-table pictures read by local OCR (extractors/fee_picture_ocr.py), built for RCoA (source 40, flag 2026-12-16).

The two fixtures are crops of RCoA's live Pricing-tab pictures as shown on 16 Dec 2026 (TEAM 2027 and Anaesthetic
Updates 26-28 Jan 2027). The OCR tests need the `tesseract` program and skip without it; the grid tests feed
word boxes directly and always run.
"""
from pathlib import Path

import pytest

from extractors.fee_picture_ocr import available_backend, table_from_words, read_fee_picture
from extractors.rcoa import _tier_evidence_text

FIX = Path(__file__).parent / "test_fixtures"


def _have_ocr():
    try:
        import PIL  # noqa: F401
    except ImportError:
        return False
    return available_backend() is not None


ocr = pytest.mark.skipif(not _have_ocr(), reason="no OCR on this machine (tesseract or macOS text recognition)")


def _w(text, x, y, conf=95, h=24, width=None):
    width = width or max(20, 14 * len(text))
    return {"text": text, "conf": conf, "x": x, "y": y, "h": h, "width": width, "left": x - width / 2}


def _as_dict(tiers):
    return {t["tier_label"]: t["price_gbp"] for t in tiers}


@ocr
def test_team_picture():
    tiers = read_fee_picture((FIX / "rcoa_fee_picture_team_2027.png").read_bytes())
    assert _as_dict(tiers) == {
        "Member/Fellow": 490.0,
        "Anaesthetists in Training/MTI Doctor/Parental Leave": 490.0,
        "Non-Members": 490.0,
    }
    assert {t["currency"] for t in tiers} == {"GBP"}


@ocr
def test_anaesthetic_updates_picture_all_fifteen_prices():
    tiers = read_fee_picture((FIX / "rcoa_fee_picture_updates_jan_2027.png").read_bytes())
    got = _as_dict(tiers)
    assert len(got) == 15
    cols = ["Member/Fellow", "Anaesthetists in Training/MTI Doctor/Parental Leave",
            "Senior Fellows and Members Club", "Student/Foundation Year", "Non-Members"]
    rows = {"One day only in-person": [280, 140, 140, 70, 350],
            "Two days only in-person": [460, 230, 230, 115, 575],
            "All three days in-person": [640, 320, 320, 160, 800]}
    for row, amounts in rows.items():
        for col, amount in zip(cols, amounts):
            assert got[f"{row} · {col}"] == amount
    # the group heading over several columns never leaks into a label
    assert not any("RCoA" in label for label in got)


@ocr
def test_ocr_prices_pass_the_data_contract():
    tiers = read_fee_picture((FIX / "rcoa_fee_picture_updates_jan_2027.png").read_bytes())
    ev = _tier_evidence_text(tiers, ["Updates 26-27 Pricing table | "])
    for t in tiers:
        assert f"{t['tier_label']}: £{t['price_gbp']:,.2f}" in ev


def test_group_heading_above_a_gap_is_left_out():
    words = [_w("Members", 700, 100), _w("and", 820, 100), _w("Fellows", 940, 100),       # spans both columns
             _w("Member", 500, 300), _w("Non-Members", 900, 300),
             _w("Fee", 150, 480), _w("£100", 500, 480), _w("£150", 900, 480)]
    assert _as_dict(table_from_words(words)) == {"Member": 100.0, "Non-Members": 150.0}


def test_low_confidence_price_refuses_the_table():
    words = [_w("Member", 500, 300), _w("Non-Members", 900, 300),
             _w("£100", 500, 480), _w("£150", 900, 480, conf=41)]
    assert table_from_words(words) == []


def test_column_without_heading_refuses_the_table():
    words = [_w("Member", 500, 300), _w("£100", 500, 480), _w("£150", 900, 480)]
    assert table_from_words(words) == []


def test_unlabelled_row_in_multi_row_table_refuses_the_table():
    words = [_w("Member", 500, 300), _w("Day", 150, 480), _w("£100", 500, 480), _w("£180", 500, 680)]
    assert table_from_words(words) == []


def test_non_pound_amounts_refuse_the_table():
    words = [_w("Member", 500, 300), _w("£100", 500, 480), _w("€120", 900, 480), _w("Euro", 900, 300)]
    assert table_from_words(words) == []


def test_no_prices_no_tiers():
    assert table_from_words([_w("Pricing", 500, 300), _w("TBC", 500, 480)]) == []


def test_missing_ocr_returns_nothing(monkeypatch):
    import builtins
    real = builtins.__import__

    def fake(name, *a, **k):
        if name in ("pytesseract", "Vision", "Quartz"):
            raise ImportError(f"no {name}")
        return real(name, *a, **k)
    monkeypatch.setattr(builtins, "__import__", fake)
    assert available_backend() is None
    assert read_fee_picture(b"not an image") == []


def test_apple_confidence_scale_is_accepted_but_tesseract_scale_is_strict():
    words = [_w("Member", 500, 300), _w("£100", 500, 480, conf=50)]
    assert _as_dict(table_from_words(words, "apple")) == {"Member": 100.0}
    assert table_from_words(words, "tesseract") == []


def test_apple_backend_reads_both_pictures_when_on_a_mac():
    import extractors.fee_picture_ocr as m
    if available_backend() != "apple":
        pytest.skip("macOS text recognition not available here")
    from PIL import Image
    img = m._image_from((FIX / "rcoa_fee_picture_updates_jan_2027.png").read_bytes())
    assert len(table_from_words(m._apple_words(img), "apple")) == 15


@ocr
def test_taller_word_boxes_keep_the_group_heading_out():
    # Apple's recogniser (Rai's Mac) draws taller boxes than tesseract; with 3 price heights as the stop gap the
    # 'Members and Fellows of RCoA' heading leaked into the trainee column (Mac test 16 Dec). Same words, taller boxes.
    import extractors.fee_picture_ocr as m
    for name, n in (("rcoa_fee_picture_team_2027.png", 3), ("rcoa_fee_picture_updates_jan_2027.png", 15)):
        img = m._image_from((FIX / name).read_bytes(), 2600)     # macOS 27 reads 'Tr1ining' at 2000
        words = m._ocr_words(img) if available_backend() == "tesseract" else m._apple_words(img, revision=2)
        # Apple's own boxes are already tall, so only tesseract's are stretched all the way
        for scale in ((1.0, 1.5, 1.9) if available_backend() == "tesseract" else (1.0, 1.2)):
            tall = [dict(w, h=w["h"] * scale, conf=max(w["conf"], 50)) for w in words]
            tiers = table_from_words(tall, "apple")
            assert len(tiers) == n
            assert not any(t["tier_label"].startswith("Members and") or "RCoA" in t["tier_label"] for t in tiers)
            assert any(t["tier_label"].endswith("Anaesthetists in Training/MTI Doctor/Parental Leave") for t in tiers)


AIRWAY_APPLE_WORDS = [  # Apple's read of the Airway workshop 2026-27 picture on Rai's Mac, 16 Dec (text, conf, x, y, h, w)
    ("Member/Fellow", 100, 479.1, 290.7, 32.3, 226.1), ("Course", 100, 114.0, 497.2, 34.5, 115.8),
    ("price", 100, 219.9, 496.2, 34.2, 88.5), ("£345", 100, 479.1, 495.3, 43.1, 102.3),
    ("Members", 100, 784.2, 99.4, 49.7, 201.8), ("and", 100, 934.1, 99.5, 49.0, 85.8),
    ("Fellows", 100, 1056.6, 99.5, 49.0, 147.0), ("of", 100, 1157.7, 99.5, 49.0, 42.9),
    ("RCoA", 100, 1246.8, 99.4, 49.7, 123.1), ("Anaesthetists", 100, 807.2, 238.4, 35.3, 187.8),
    ("in", 100, 921.1, 238.4, 35.3, 31.2), ("Doctors/fental", 30, 825.0, 290.7, 75.4, 250.3),
    ("Leave", 100, 822.3, 341.8, 32.8, 94.4), ("Senior", 100, 1079.1, 273.4, 35.3, 96.3),
    ("Fellows", 100, 1184.1, 273.5, 35.0, 105.0), ("and", 100, 1271.9, 273.4, 35.3, 61.8),
    ("Members", 100, 1132.0, 307.0, 38.0, 137.5), ("Club", 100, 1240.7, 307.0, 38.0, 70.4),
    ("£260", 100, 825.0, 493.9, 51.9, 105.4), ("Student/Foundation", 100, 1510.1, 270.5, 35.0, 285.3),
    ("Year", 100, 1514.1, 308.2, 35.0, 72.7), ("£90*", 100, 1515.5, 491.2, 51.1, 107.7),
    ("Non-Members", 100, 1835.8, 266.5, 32.3, 210.0), ("£435", 100, 1833.1, 492.6, 53.8, 107.7),
]


def test_fused_unsure_heading_refuses_the_table():
    words = [{"text": t, "conf": c, "x": x, "y": y, "h": h, "width": w, "left": x - w / 2}
             for t, c, x, y, h, w in AIRWAY_APPLE_WORDS]
    assert table_from_words(words, "apple") == []           # never 'Anaesthetists in Doctors/fental Leave'
    # the same fused box with a confident score is still refused: it is two lines tall
    sure = [dict(w, conf=100) for w in words]
    assert table_from_words(sure, "apple") == []


@ocr
def test_airway_picture():
    tiers = read_fee_picture((FIX / "rcoa_fee_picture_airway_2027.png").read_bytes())
    assert _as_dict(tiers) == {
        "Member/Fellow": 345.0,
        "Anaesthetists in Training/MTI Doctors/Parental Leave": 260.0,
        "Non-Members": 435.0,
    }                                                       # '£90*' (footnoted) is not a price


def test_apple_crop_reread_keeps_only_words_inside_the_unsure_box(monkeypatch):
    # Mac 16 Dec: the 2x crop of 'Doctors/fental' re-read 5 sure words; the padded crop also caught the lines above and
    # below, already in the list. Crop-coordinate words below are the Mac's full-picture values mapped into the crop.
    import extractors.fee_picture_ocr as m
    from PIL import Image
    box = (669, 222)
    crop_words = [("Anaesthetists", 808.2, 238.0, 26.0, 187.0), ("in", 919.4, 238.0, 26.0, 31.0),
                  ("Training/MTI", 823.5, 277.0, 32.7, 190.0), ("Doctors/Parental", 824.5, 308.5, 27.0, 250.0),
                  ("Leave", 823.0, 344.0, 25.8, 94.0)]

    def fake(img, retry_unsure=True):
        return [{"text": t, "conf": 100, "left": (x - w / 2 - box[0]) * 2, "width": w * 2,
                 "x": (x - box[0]) * 2, "y": (y - box[1]) * 2, "h": h * 2} for t, x, y, h, w in crop_words]
    monkeypatch.setattr(m, "_apple_words", fake)
    words = [{"text": t, "conf": c, "x": x, "y": y, "h": h, "width": w, "left": x - w / 2}
             for t, c, x, y, h, w in AIRWAY_APPLE_WORDS]
    fixed = m._apple_retry_unsure(Image.new("L", (2000, 646), 255), words)
    tiers = table_from_words(fixed, "apple")
    assert _as_dict(tiers) == {"Member/Fellow": 345.0,
                               "Anaesthetists in Training/MTI Doctors/Parental Leave": 260.0,
                               "Non-Members": 435.0}


@ocr
def test_anaesthesia_2027_both_pictures():
    # RCoA Anaesthesia 2027: in-person and online tables in two pictures (Mac fixtures, 16 Dec)
    got = {}
    for name in ("inperson", "online"):
        got.update(_as_dict(read_fee_picture((FIX / f"rcoa_fee_picture_anaesthesia2027_{name}.png").read_bytes())))
    assert len(got) == 30
    assert got["Three days in person · Non-Members"] == 835.0
    assert got["One day online · Student/Foundation Year"] == 50.0
    assert got["Two days in person · Anaesthetists in Training/MTI Doctor"] == 265.0


def test_euro_misread_in_a_pound_table_refuses_until_reread():
    # Apple's first read of the online picture: some '£' cells read as '€' at confidence 50 (Mac, 16 Dec)
    words = [_w("Member", 480, 290), _w("Non-Members", 1830, 207), _w("Day", 150, 490),
             _w("€190", 480, 495, conf=50), _w("£250", 1830, 495)]
    assert table_from_words(words, "apple") == []
    fixed = [dict(w, text="£190", conf=100) if w["text"] == "€190" else w for w in words]
    assert _as_dict(table_from_words(fixed, "apple")) == {"Member": 190.0, "Non-Members": 250.0}


def test_apple_reread_used_only_when_surer(monkeypatch):
    import extractors.fee_picture_ocr as m
    from PIL import Image
    w = {"text": "€190", "conf": 50, "x": 480, "y": 495, "h": 40, "width": 80, "left": 440}
    for reread_conf, expected in ((100, "£190"), (50, "€190")):
        monkeypatch.setattr(m, "_apple_words", lambda img, retry_unsure=True, c=reread_conf: [
            {"text": "£190", "conf": c, "left": (440 - 424) * 2, "width": 160, "x": (480 - 424) * 2,
             "y": (495 - 459) * 2, "h": 80}])
        out = m._apple_retry_unsure(Image.new("L", (2000, 1126), 255), [w])
        assert [x["text"] for x in out] == [expected]


def test_apple_sure_euro_in_a_pound_table_is_reread(monkeypatch):
    # Anaesthesia 2027 online picture (Mac, 17 Dec): '€240' at confidence 100 among '£' cells; the crop reads '£240'
    import extractors.fee_picture_ocr as m
    from PIL import Image
    words = [{"text": "£95", "conf": 100, "x": 824, "y": 492, "h": 38, "width": 61, "left": 793},
             {"text": "£180", "conf": 100, "x": 824, "y": 686, "h": 38, "width": 78, "left": 785},
             {"text": "€240", "conf": 100, "x": 1165.7, "y": 885.1, "h": 46.4, "width": 81.4, "left": 1125.0}]
    for reread, expected in (("£240", "£240"), ("€240", "€240")):
        def fake(img, retry_unsure=True, t=reread):
            return [{"text": t, "conf": 100, "left": 18 * 2, "width": 81.4 * 2, "x": (18 + 40.7) * 2,
                     "y": (885.1 - (885.1 - 23.2 - 18.56)) * 2, "h": 46.4 * 2}]
        monkeypatch.setattr(m, "_apple_words", fake)
        out = m._apple_retry_unsure(Image.new("L", (2000, 1126), 255), words)
        assert [x["text"] for x in out] == ["£95", "£180", expected]


# ---- macOS 27 (Jan 2027): its recogniser garbles a label and silently drops prices the older one read

def test_label_with_a_digit_inside_a_word_refuses_the_table():
    words = [_w("Tr1ining/MTI", 500, 300), _w("Non-Members", 900, 300), _w("£100", 500, 480), _w("£150", 900, 480)]
    assert table_from_words(words, "apple") == []
    ok = [dict(w, text="ST1") if w["text"].startswith("Tr1") else w for w in words]
    assert _as_dict(table_from_words(ok, "apple")) == {"ST1": 100.0, "Non-Members": 150.0}


def _drawn(cells):
    """A white picture with dark blocks ('text') at the given (x, y, width, height)."""
    from PIL import Image, ImageDraw
    img = Image.new("L", (1200, 800), 255)
    d = ImageDraw.Draw(img)
    for x, y, w, h in cells:
        d.rectangle([x - w / 2, y - h / 2, x + w / 2, y + h / 2], fill=0)
    return img


def _two_by_two():
    return [_w("Member", 500, 300), _w("Non-Members", 900, 300), _w("Day", 150, 480), _w("Week", 150, 680),
            _w("£100", 500, 480), _w("£150", 900, 480), _w("£180", 500, 680)]


def test_a_printed_price_that_was_not_read_refuses_the_table():
    pytest.importorskip("PIL")
    words, printed = _two_by_two(), [(500, 480, 56, 20), (900, 480, 56, 20), (500, 680, 56, 20)]
    assert len(table_from_words(words, "apple", _drawn(printed))) == 3                      # empty cell: no such price
    assert len(table_from_words(words, "apple", _drawn(printed + [(900, 680, 14, 3)]))) == 3        # '-'
    missed = _drawn(printed + [(900, 680, 56, 20)])
    assert table_from_words(words, "apple", missed) == []                                   # '£270' nobody read
    assert table_from_words(words + [_w("0993", 900, 680)], "apple", missed) == []          # read as rubbish
    assert len(table_from_words(words + [_w("N/A", 900, 680)], "apple", missed)) == 3


def test_a_whole_missed_column_refuses_a_single_row_table():
    pytest.importorskip("PIL")
    words = [_w("Member", 400, 300), _w("Trainee", 650, 300), _w("Non-Members", 900, 300),
             _w("£100", 400, 480), _w("£150", 900, 480)]
    printed = [(400, 480, 56, 20), (900, 480, 56, 20)]
    assert len(table_from_words(words, "apple", _drawn(printed))) == 2
    assert table_from_words(words, "apple", _drawn(printed + [(650, 480, 56, 20)])) == []


def test_apple_reads_must_agree(monkeypatch):
    import extractors.fee_picture_ocr as m
    a = [{"tier_label": "Member", "price_gbp": 100.0}]
    b = [{"tier_label": "Member", "price_gbp": 190.0}]
    assert m._agreed_table([a, [], a, [], []]) == a
    assert m._agreed_table([a, [], [], [], []]) == []              # one read alone is not enough
    assert m._agreed_table([a, a, a, a, b]) == []                  # any different read: not used
    assert m._agreed_table([[], []]) == []


@ocr
def test_no_single_read_gives_a_wrong_table():
    # each read on its own is either the true table or refused, never a table with a price missing
    import extractors.fee_picture_ocr as m
    if available_backend() != "apple":
        pytest.skip("macOS text recognition not available here")
    for name, n, total in (("anaesthesia2027_inperson", 15, 5170), ("anaesthesia2027_online", 15, 3665), ("team_2027", 3, 1470)):
        raw = (FIX / f"rcoa_fee_picture_{name}.png").read_bytes()
        for width, revision in m._APPLE_PASSES:
            img = m._image_from(raw, width)
            tiers = table_from_words(m._apple_words(img, revision=revision), "apple", img)
            assert not tiers or (len(tiers), sum(t["price_gbp"] for t in tiers)) == (n, total)
