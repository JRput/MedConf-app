"""Read a fee-table PICTURE with local OCR (Tesseract) — no AI model involved.

Built for RCoA (source 40, flag 2026-12-16): its Pricing tab shows each event's fees only as a JPG table, and
the hosted vision models return nothing on those pictures (0/14 in Sept 2026, again on 16 Dec). Tesseract reads
them word for word; this module rebuilds the grid from the word positions.

How a table is rebuilt (fail-closed — any doubt returns [] so the caller keeps its other readers):
  * every '£<amount>' word is a price; prices are grouped into ROWS by height and COLUMNS by x position;
  * a column's label is the block of words directly above the first price row, within the column's width
    (a group heading higher up that spans several columns, e.g. 'Members and Fellows of RCoA', is left out);
  * a row's label is the words left of the first column, level with the row;
  * tier label = 'row label · column label' (single-row tables whose row label is generic, e.g. 'Course price',
    use the column label alone);
  * refused: a price read with low confidence, a price outside every column/row, a column with no label, a
    multi-row table with an unlabelled row, or anything that is not '£'.

Use: `read_fee_picture(image_bytes)` → list of tier dicts (tier_label, price_gbp, currency 'GBP', is_early_bird,
early_bird_deadline).

Text recognisers, first available wins (`available_backend()`):
  * 'tesseract' — `pytesseract` + the `tesseract` program (Linux / GitHub: `apt install tesseract-ocr`);
  * 'apple'     — macOS's built-in text recognition (Vision framework) through `pyobjc-framework-Vision`, a small
                  pip install with nothing system-wide (Rai's Mac: Homebrew can't install tesseract on macOS 14).
With neither, the reader logs once and returns [] (the caller falls back to its other readers).
"""
from __future__ import annotations

import base64
import re
from statistics import median
from typing import Any, Dict, List, Optional

from logger import logger

_PRICE_RE = re.compile(r"^£(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{2}))?$")
_WORD_RE = re.compile(r"[A-Za-z]{2,}")
_GENERIC_ROW_RE = re.compile(r"^(?:course |event |registration |ticket )?(?:price|fee|fees|cost)s?$", re.I)
_MIN_PRICE_CONF = {"tesseract": 60, "apple": 30}   # Apple's confidence is coarse (0.3 / 0.5 / 1.0 → 30 / 50 / 100)
_TARGET_WIDTH = 2000          # pictures are scaled up to about this width before OCR (small text reads better)
_warned_missing = False


def available_backend() -> Optional[str]:
    """'tesseract', 'apple' or None — the first text recogniser that works on this machine."""
    try:
        import pytesseract
        pytesseract.get_tesseract_version()
        return "tesseract"
    except Exception:
        pass
    try:
        import Vision  # noqa: F401  (pyobjc-framework-Vision, macOS only)
        import Quartz  # noqa: F401
        return "apple"
    except Exception:
        return None


def _apple_words(img, retry_unsure: bool = True) -> List[Dict[str, Any]]:
    """Words from macOS's own text recognition (Vision framework), in the same shape as _ocr_words: one dict per
    word with its box in image pixels (top-left origin) and a 0-100 confidence.

    An unsure word (confidence 50 or under) is read again from a 2x crop of its box: Apple sometimes fuses two lines of
    a tall heading cell into one low-confidence box (Airway workshop 2027: 'Training/MTI' + 'Doctors/Parental' came
    back as 'Doctors/fental', conf 30). The crop's words replace it only when every one of them is surer; otherwise
    the unsure word stays and table_from_words refuses a label or price built on it."""
    from io import BytesIO

    import Quartz
    import Vision
    from Foundation import NSData

    buf = BytesIO()
    img.save(buf, format="PNG")
    raw = buf.getvalue()
    source = Quartz.CGImageSourceCreateWithData(NSData.dataWithBytes_length_(raw, len(raw)), None)
    cg = Quartz.CGImageSourceCreateImageAtIndex(source, 0, None)
    request = Vision.VNRecognizeTextRequest.alloc().init()
    request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
    request.setUsesLanguageCorrection_(False)
    handler = Vision.VNImageRequestHandler.alloc().initWithCGImage_options_(cg, None)
    ok, err = handler.performRequests_error_([request], None)
    if not ok:
        raise RuntimeError(f"Vision text recognition failed: {err}")
    W, H = img.width, img.height
    words: List[Dict[str, Any]] = []
    for obs in request.results() or []:
        cands = obs.topCandidates_(1)
        if not cands:
            continue
        cand = cands[0]
        text = str(cand.string())
        conf = float(cand.confidence()) * 100
        for m in re.finditer(r"\S+", text):
            # NSString ranges count UTF-16 units; every character on these tables (incl. '£') is one unit
            box, _err = cand.boundingBoxForRange_error_((m.start(), m.end() - m.start()), None)
            if box is None:
                continue
            bb = box.boundingBox()                          # normalised, origin bottom-left
            left, width = bb.origin.x * W, bb.size.width * W
            height = bb.size.height * H
            top = (1 - bb.origin.y - bb.size.height) * H
            words.append({"text": m.group(0), "conf": conf, "left": left, "width": width,
                          "x": left + width / 2, "y": top + height / 2, "h": height})
    if retry_unsure:
        words = _apple_retry_unsure(img, words)
    return words


_EURO_AMOUNT_RE = re.compile(r"^€\d")


def _apple_retry_unsure(img, words: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    # A '€' amount in a picture that is otherwise in '£' is re-read too, whatever its score: Apple read one '£240' of
    # Anaesthesia 2027's online table as '€240' at full confidence (17 Dec); the 2x crop reads it '£240'. If the crop
    # still says '€', the word stays and the table is refused (mixed currencies) as before.
    pounds = sum(1 for w in words if _PRICE_RE.match(w["text"]))
    out: List[Dict[str, Any]] = []
    for w in words:
        euro_in_pound_table = pounds >= 2 and bool(_EURO_AMOUNT_RE.match(w["text"]))
        if w["conf"] > 50 and not euro_in_pound_table:
            out.append(w)
            continue
        pad = 0.4 * w["h"]
        box = (max(0, int(w["left"] - pad)), max(0, int(w["y"] - w["h"] / 2 - pad)),
               min(img.width, int(w["left"] + w["width"] + pad)), min(img.height, int(w["y"] + w["h"] / 2 + pad)))
        try:
            crop = img.crop(box)
            crop = crop.resize((crop.width * 2, crop.height * 2))
            again = _apple_words(crop, retry_unsure=False)
        except Exception:
            again = []
        mapped = []
        for a in again:                                        # back to full-picture coordinates
            left = box[0] + a["left"] / 2
            mapped.append({**a, "left": left, "width": a["width"] / 2, "x": left + a["width"] / 4,
                           "y": box[1] + a["y"] / 2, "h": a["h"] / 2})
        # the padded crop also catches neighbouring lines, already in the list: keep only words whose centre lies
        # inside the unsure word's own box (Mac test 16 Dec: 'Anaesthetists in' and 'Leave' came back twice)
        inside = [a for a in mapped if abs(a["y"] - w["y"]) <= w["h"] / 2
                  and w["left"] <= a["x"] <= w["left"] + w["width"]]
        # used only when the re-read is surer than the first read (Apple scores 30 / 50 / 100): a '£' first read as
        # '€' at 50 (Anaesthesia 2027 pictures, 16 Dec) comes back as '£' at 100
        if euro_in_pound_table:
            better = bool(inside) and all(a["conf"] >= 50 and not _EURO_AMOUNT_RE.match(a["text"]) for a in inside)
        else:
            better = bool(inside) and all(a["conf"] > w["conf"] and a["conf"] >= 50 for a in inside)
        if better:
            out.extend(inside)
        else:
            out.append(w)
    return out


def _ocr_words(img) -> List[Dict[str, Any]]:
    """Words from two Tesseract passes (normal + inverted, so white-on-dark header cells read too), merged:
    where both passes found a word in the same place, the more confident reading wins."""
    import pytesseract
    from PIL import ImageOps

    words: List[Dict[str, Any]] = []
    for variant in (img, ImageOps.invert(img)):
        d = pytesseract.image_to_data(variant, config="--psm 11", output_type=pytesseract.Output.DICT)
        for i, text in enumerate(d["text"]):
            text = (text or "").strip()
            if not text:
                continue
            w = {"text": text, "conf": float(d["conf"][i]), "left": d["left"][i], "width": d["width"][i],
                 "x": d["left"][i] + d["width"][i] / 2, "y": d["top"][i] + d["height"][i] / 2,
                 "h": d["height"][i]}
            twin = next((o for o in words if abs(o["x"] - w["x"]) < max(12, w["h"]) and abs(o["y"] - w["y"]) < w["h"] / 2),
                        None)
            if twin is None:
                words.append(w)
            elif w["conf"] > twin["conf"]:
                twin.update(w)
    return words


def _clusters(values: List[float], gap: float) -> List[List[float]]:
    out: List[List[float]] = []
    for v in sorted(values):
        if out and v - out[-1][-1] <= gap:
            out[-1].append(v)
        else:
            out.append([v])
    return out


def _tidy(text: str) -> str:
    text = re.sub(r"(?<=[A-Z]{2})[l!|](?=\b|/|$)", "I", text)       # (never 1: "ST1" stays) 'Training/MTl' / 'MT!' → 'MTI'
    text = re.sub(r"\s*/\s*", "/", text)                              # 'Doctor/ Parental' → 'Doctor/Parental'
    return re.sub(r"\s+", " ", text).strip(" ·:-")


def _line_text(words: List[Dict[str, Any]]) -> str:
    """Words in reading order: by line (top to bottom), then left to right."""
    if not words:
        return ""
    h = median(w["h"] for w in words)
    lines: List[List[Dict[str, Any]]] = []
    for w in sorted(words, key=lambda w: w["y"]):
        # words of one printed line share (almost) the same centre; a third of a word height keeps the next line
        # apart even when the recogniser draws tall boxes (Apple; half a height merged two heading lines)
        if lines and abs(w["y"] - lines[-1][0]["y"]) <= h / 3:
            lines[-1].append(w)
        else:
            lines.append([w])
    return _tidy(" ".join(" ".join(x["text"] for x in sorted(line, key=lambda w: w["x"])) for line in lines))


def _unsure_label_word(w: Dict[str, Any], heading_h: float, backend: str) -> bool:
    """A heading word that can't be trusted: Apple confidence under 50, or a box much taller than a heading line
    (two lines fused into one box). Tesseract's per-word confidence on headings is too erratic to use (it gives
    'Training/MTl' 0-10 while reading it right), so only the box height counts there."""
    if backend == "apple" and w["conf"] < 50:
        return True
    return w["h"] > 1.8 * heading_h


def table_from_words(words: List[Dict[str, Any]], backend: str = "tesseract") -> List[Dict[str, Any]]:
    """Rebuild the fee grid from OCR words (see module docstring). [] when the grid is not certain."""
    prices = [w for w in words if _PRICE_RE.match(w["text"])]
    if not prices:
        return []
    if any(w["conf"] < _MIN_PRICE_CONF[backend] for w in prices):
        logger.info("  fee picture OCR: a price was read with low confidence — table not used")
        return []
    if any(re.match(r"^(?:[$€]|US\$|EUR|USD)\d", w["text"]) for w in words):
        logger.info("  fee picture OCR: non-£ amounts in the picture — table not used")
        return []
    h = median(w["h"] for w in prices)
    row_ys = [sum(c) / len(c) for c in _clusters([w["y"] for w in prices], h)]
    col_xs = [sum(c) / len(c) for c in _clusters([w["x"] for w in prices], 2 * h)]
    if len(col_xs) > 1:
        half = min(b - a for a, b in zip(col_xs, col_xs[1:])) / 2
    else:
        half = max(w["width"] for w in prices) * 2.5
    first_row_top = min(row_ys) - h

    def col_of(x: float) -> Optional[int]:
        i = min(range(len(col_xs)), key=lambda k: abs(col_xs[k] - x))
        return i if abs(col_xs[i] - x) <= half else None

    def row_of(y: float, tol: float) -> Optional[int]:
        i = min(range(len(row_ys)), key=lambda k: abs(row_ys[k] - y))
        return i if abs(row_ys[i] - y) <= tol else None

    # Column labels: the contiguous block of words just above the first price row, inside the column.
    # A heading higher up that spans several columns ('Members and Fellows of RCoA') sits a clear gap above the
    # column headings: the block stops at a gap wider than 2.2 heading-word heights, or twice the widest line gap
    # already inside the block. (Heading-word height, not price height: Apple's recogniser draws taller price boxes,
    # and 3 price heights let the group heading in — Mac test 16 Dec.)
    text_words = [w for w in words if not _PRICE_RE.match(w["text"]) and _WORD_RE.search(w["text"])]
    header_band = [w for w in text_words if w["y"] < first_row_top]
    hh = median(w["h"] for w in header_band) if header_band else h
    col_labels: List[str] = []
    for ci, cx in enumerate(col_xs):
        above = sorted((w for w in header_band if col_of(w["x"]) == ci), key=lambda w: -w["y"])
        block: List[Dict[str, Any]] = []
        widest = 0.0
        for w in above:
            if block:
                gap = min(b["y"] for b in block) - w["y"]
                if gap > 2.2 * hh or (widest > 0.5 * hh and gap > 2 * widest):
                    break
                if gap > hh / 2:
                    widest = max(widest, gap)
            block.append(w)
        if any(_unsure_label_word(w, hh, backend) for w in block):
            logger.info(f"  fee picture OCR: column heading {_line_text(block)!r} read unsurely — table not used")
            return []
        col_labels.append(_line_text(block))
    if not all(col_labels):
        logger.info(f"  fee picture OCR: a price column has no heading ({col_labels}) — table not used")
        return []

    # Row labels: words left of the first column, level with the row.
    left_edge = col_xs[0] - half
    row_words: Dict[int, List[Dict[str, Any]]] = {}
    for w in text_words:
        if w["x"] < left_edge:
            ri = row_of(w["y"], 2.5 * h)
            if ri is not None:
                row_words.setdefault(ri, []).append(w)
    if any(_unsure_label_word(w, hh, backend) for ws in row_words.values() for w in ws):
        logger.info("  fee picture OCR: a row label was read unsurely — table not used")
        return []
    row_labels = [_line_text(row_words.get(ri, [])) for ri in range(len(row_ys))]
    if len(row_ys) > 1 and not all(row_labels):
        logger.info(f"  fee picture OCR: a price row has no label ({row_labels}) — table not used")
        return []

    tiers: List[Dict[str, Any]] = []
    seen = set()
    for w in sorted(prices, key=lambda w: (row_of(w["y"], h) or 0, w["x"])):
        ci, ri = col_of(w["x"]), row_of(w["y"], h)
        if ci is None or ri is None:
            logger.info(f"  fee picture OCR: {w['text']} sits outside the grid — table not used")
            return []
        m = _PRICE_RE.match(w["text"])
        amount = float(m.group(1).replace(",", "") + (f".{m.group(2)}" if m.group(2) else ""))
        row = row_labels[ri]
        if len(row_ys) == 1 and (not row or _GENERIC_ROW_RE.match(row)):
            label = col_labels[ci]
        else:
            label = f"{row} · {col_labels[ci]}"
        if (label, amount) in seen:
            continue
        seen.add((label, amount))
        tiers.append({"tier_label": label[:200], "price_gbp": amount, "currency": "GBP",
                      "is_early_bird": bool(re.search(r"early", label, re.I)), "early_bird_deadline": None})
    return tiers


def _image_from(data: Any):
    from io import BytesIO
    from PIL import Image

    if isinstance(data, str) and data.startswith("data:image/"):
        data = base64.b64decode(data.split(",", 1)[1])
    img = Image.open(BytesIO(data)).convert("L")
    if img.width < _TARGET_WIDTH:
        scale = _TARGET_WIDTH / img.width
        img = img.resize((round(img.width * scale), round(img.height * scale)))
    return img


def read_fee_picture(data: Any) -> List[Dict[str, Any]]:
    """Fee tiers from one picture (bytes or a data: URL). [] when OCR is unavailable or the grid is uncertain."""
    global _warned_missing
    backend = available_backend()
    if backend is None:
        if not _warned_missing:
            logger.warning("  fee picture OCR unavailable (no tesseract, no macOS text recognition)")
            _warned_missing = True
        return []
    try:
        img = _image_from(data)
        words = _ocr_words(img) if backend == "tesseract" else _apple_words(img)
    except Exception as e:  # unreadable picture / recogniser failure
        logger.warning(f"  fee picture OCR ({backend}) failed: {type(e).__name__}: {e}")
        return []
    tiers = table_from_words(words, backend)
    logger.info(f"  fee picture OCR ({backend}): {len(tiers)} price(s)")
    return tiers
