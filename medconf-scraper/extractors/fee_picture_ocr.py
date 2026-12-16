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
early_bird_deadline). Needs `pytesseract` + `Pillow` and the `tesseract` program; when any is missing it logs once
and returns [] (the caller falls back to its other readers).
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
_MIN_PRICE_CONF = 60
_TARGET_WIDTH = 2000          # pictures are scaled up to about this width before OCR (small text reads better)
_warned_missing = False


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
        if lines and abs(w["y"] - lines[-1][0]["y"]) <= h / 2:
            lines[-1].append(w)
        else:
            lines.append([w])
    return _tidy(" ".join(" ".join(x["text"] for x in sorted(line, key=lambda w: w["x"])) for line in lines))


def table_from_words(words: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Rebuild the fee grid from OCR words (see module docstring). [] when the grid is not certain."""
    prices = [w for w in words if _PRICE_RE.match(w["text"])]
    if not prices:
        return []
    if any(w["conf"] < _MIN_PRICE_CONF for w in prices):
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
    text_words = [w for w in words if not _PRICE_RE.match(w["text"]) and _WORD_RE.search(w["text"])]
    col_labels: List[str] = []
    for ci, cx in enumerate(col_xs):
        above = sorted((w for w in text_words if w["y"] < first_row_top and col_of(w["x"]) == ci),
                       key=lambda w: -w["y"])
        block: List[Dict[str, Any]] = []
        for w in above:
            if block and min(b["y"] for b in block) - w["y"] > 3 * h:
                break                                    # a heading higher up (spans columns) — not this column's
            block.append(w)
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
    try:
        import pytesseract  # noqa: F401
        img = _image_from(data)
        words = _ocr_words(img)
    except Exception as e:  # missing package / tesseract program / unreadable picture
        if not _warned_missing:
            logger.warning(f"  fee picture OCR unavailable or failed: {type(e).__name__}: {e}")
            _warned_missing = True
        return []
    return table_from_words(words)
