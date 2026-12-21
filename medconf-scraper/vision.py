"""Vision-LLM helpers — extract structured data from images.

Used by extractors where the source publishes pricing (or other tabular
data) as PNG/JPEG images instead of HTML. Common for flagship conference
subsites built on tools like idloom.events / Cvent.

We use NVIDIA's hosted Llama 3.2 90B Vision via the same OpenAI-compatible
endpoint the scraper already authenticates against for Kimi K2.6. Same
KIMI_API_KEY, same KIMI_BASE_URL — only the model name changes.

LESSON #4 (cloud LLM rate limits): every call returns None on failure
rather than raising. Caller must handle None — typical fallback is to
leave pricing empty and link out to the source's fees page.

LESSON #6 (model EOLs): vision model rotates via KIMI_VISION_MODEL_CHAIN
in config.py (comma-separated, KIMI_VISION_MODEL env goes first if set).
llm_client.chat_completion(chain="vision") walks the chain and advances
past any model NVIDIA has retired — no code change needed to rotate.

ROTATION LOG:
- 2026-07-31: nvidia/nemotron-nano-12b-v2-vl correctly extracted row x
  column into separate tiers (ESTRO Meets Asia FEE-EmA.jpg).
  meta/llama-3.2-90b-vision-instruct returned wordy prose on complex fee
  tables (JSON parse failures). meta/llama-3.2-11b-vision-instruct
  collapsed multi-column pricing to one price per row.
- 2026-08-26: NVIDIA killed nemotron-nano-12b-v2-vl (410) along with the
  rest of the fleet. llama-3.2-11b-vision-instruct became the only known
  live vision model.
- 2026-09-20: re-evaluated the live fleet for image support. Neither
  RCR's AI Conference fees page (rcraiconference.com/2026 — event over,
  microsite now 404s) nor ESTRO's current congress page expose a live
  fee-table image to test against, and every other active source's fees
  are plain HTML tables. Tested against a synthetic multi-column fee
  table (7 attendee-type rows x 3 timeframe columns = 21 cells,
  rendered from HTML via Playwright so the pixels are realistic) instead
  of a real production image — this is a real gap, flagged below.
  Of the models that accept image input at all on NVIDIA's current
  fleet (nemotron-3-super-120b-a12b 400s on multimodal input; gpt-oss-20b
  and diffusiongemma-26b-a4b-it accept the call but return empty/
  non-visual answers, i.e. they don't actually look at the image):
    - meta/muse-glimmer-30b: extracted all 21/21 tiers correctly
      (right price per row x column cell) in ~6s.
    - meta/llama-3.2-11b-vision-instruct: also extracted all 21/21
      tiers correctly, in ~34s (5x slower).
  On this synthetic table BOTH models handled multi-column correctly —
  the previously-observed 11b "collapses to one price per row" defect
  did not reproduce, but the synthetic image is a clean render and may
  be easier than a real photographed/exported fee JPG. Chain ordered
  muse-glimmer-30b first (equally correct here, much faster, and not
  the model with the known historical defect); 11b kept as a fallback.
  UNVERIFIED: neither model has been checked against a real complex
  multi-section idloom/Cvent fee export since no live one could be
  found today — re-verify the next time a source publishes an
  image-based fee table (RCR/ESTRO's next cycle, or a remediator run
  that logs a real fee-image URL) and update this log.

  2026-10-21 rotation: added nvidia/nemotron-3.5-super-vl-120b-a12b as
  the second vision entry (accepted a tiny image_url call, ~7s, replied
  'Black'). Proven only on a 1x1 image, NOT on a fee table. muse-glimmer-30b
  and llama-3.2-11b answered the same probe. llama-3.2-90b-vision and
  gemma-4-31b-it timed out (100s) so were not adopted.

  2026-12-05 rotation: muse-glimmer-30b and llama-3.2-11b-vision now 410
  (and text muse-glimmer / gpt-oss-20b 410), leaving one live model per
  chain with a DEAD vision primary. Probed 25 candidates with real
  completions (tiny generated 'HI 7' PNG for vision; 4096 max_tokens):
  vision LIVE and read it correctly: nemotron-3.5-super-vl-120b-a12b
  (~6s), nemotron-3-nano-omni-30b-a3b-reasoning (~4.5s),
  mistral-large-4-1t-a52b (~10s). gemma-3-12b/4b-it and cosmos-reason2-8b
  404. The two NVIDIA reasoning models return EMPTY content at
  max_tokens=1024 (token floor 2048 added in llm_client). New vision chain:
  super-vl -> nano-omni -> mistral-large-4. New text chain: lightning ->
  mistral-large-4 (2.4s) -> nano-omni (0.4s). NOT proven on a real fee
  image — tiny-image probe only.
"""

from __future__ import annotations
import base64
import datetime
import json
import logging
import re
import time
from typing import List, Optional

import httpx
from openai import OpenAI

# normalize_currency lives in money.py (shared by every layer); re-exported here for callers/tests.
from money import normalize_currency, prompt_symbol_table  # noqa: F401

from config import KIMI_API_KEY, KIMI_BASE_URL
from llm_client import chat_completion, current_model

logger = logging.getLogger(__name__)

_client: Optional[OpenAI] = None


def call_with_hard_timeout(fn, seconds: float):
    """Run fn() in a daemon thread and give up after `seconds` of WALL-CLOCK
    time. The OpenAI/httpx `timeout` is per socket operation, not total: a
    server that keeps the connection alive without finishing the response
    stalled one remediator call for ~7 min on 2026-10-03 (source 37).
    Raises TimeoutError on expiry; re-raises fn's own exception."""
    import threading
    box: dict = {}

    def _run():
        try:
            box["v"] = fn()
        except BaseException as e:  # noqa: BLE001 - re-raised in caller
            box["e"] = e

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    t.join(seconds)
    if t.is_alive():
        raise TimeoutError(f"call exceeded {seconds:.0f}s hard cap")
    if "e" in box:
        raise box["e"]
    return box.get("v")


def _client_get() -> OpenAI:
    global _client
    if _client is None:
        # max_retries=0: the SDK's default 2 retries turned every hanging
        # image into a ~5 min stall (remediator group E hit its 90 min cap
        # two nights running, 2026-09-29/30). One attempt, hard 60 s.
        _client = OpenAI(api_key=KIMI_API_KEY, base_url=KIMI_BASE_URL, max_retries=0)
    return _client


def fetch_image_as_data_url(url: str, *, timeout: float = 30.0) -> Optional[str]:
    """Download an image and return it as a base64 data URL (NVIDIA's hosted
    Llama Vision accepts data URLs as inline image input via the OpenAI
    chat-completions image_url format)."""
    import safe_fetch
    if safe_fetch.enabled():
        # Vision is off for community rows in v1. Future safe variant:
        # fetch_validated(url, ..., max_bytes=2 MB) + image/* content-type check.
        return None
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True,
                          headers={"User-Agent": "Mozilla/5.0 (MedConf vision)"}) as c:
            resp = c.get(url)
            resp.raise_for_status()
            content_type = resp.headers.get("content-type", "image/png").split(";")[0].strip()
            b64 = base64.b64encode(resp.content).decode()
            return f"data:{content_type};base64,{b64}"
    except Exception as e:
        logger.warning(f"vision: image fetch failed for {url[:120]}: {e}")
        return None


def extract_json(
    image_urls: List[str],
    prompt: str,
    *,
    max_tokens: int = 2000,
    timeout: float = 60.0,
    fetch_timeout: Optional[float] = None,
    hard_timeout: Optional[float] = None,
) -> Optional[dict]:
    """Send one or more images + a prompt to the vision model. Returns the
    parsed JSON object on success, None on any failure (network error,
    rate limit, JSON parse miss).

    The prompt should instruct the model to return ONLY a JSON object — we
    strip ```json fences and locate the first {...} block before parsing.

    fetch_timeout: per-image download timeout (default 30 s). hard_timeout: wall-clock
    cap on download(s) + model call together (default: the call alone gets timeout + 20).
    """
    if not image_urls:
        return None
    t_start = time.monotonic()

    # Build a multi-content message: prompt + each image
    content: list = [{"type": "text", "text": prompt}]
    import safe_fetch
    _safe = safe_fetch.enabled()
    _dropped = False
    for url in image_urls:
        # NVIDIA accepts either http(s) URLs or data URLs. Data URLs are
        # safer for redirect-laden idloom etc.
        if url.startswith("data:"):
            # extract_json is the single choke point for every vision caller
            # (explorer.py, fixers/pricing.py, extractors): in safe-fetch mode
            # no image, inline or fetched, may reach the model.
            if _safe:
                _dropped = True
                continue
            content.append({"type": "image_url", "image_url": {"url": url}})
        else:
            data_url = (fetch_image_as_data_url(url) if fetch_timeout is None else
                        fetch_image_as_data_url(url, timeout=max(0.5, fetch_timeout)))
            if not data_url:
                continue
            content.append({"type": "image_url", "image_url": {"url": data_url}})

    if _dropped:
        logger.warning("vision: inline image(s) dropped in safe-fetch mode")

    if len(content) == 1:
        # No images successfully attached
        return None

    cap = timeout + 20
    if hard_timeout is not None:
        cap = hard_timeout - (time.monotonic() - t_start)
        if cap < 0.5:
            logger.warning("vision: no time left for the model call")
            return None
        timeout = min(timeout, cap)
    try:
        resp = call_with_hard_timeout(
            lambda: chat_completion(
                _client_get(),
                chain="vision",
                messages=[{"role": "user", "content": content}],
                temperature=0.0,
                max_tokens=max_tokens,
                timeout=timeout,
            ),
            cap,
        )
        raw = (resp.choices[0].message.content or "").strip()
    except Exception as e:
        logger.warning(f"vision: API call failed on '{current_model('vision')}': {type(e).__name__}: {e}")
        return None

    # Strip code fences + find the first JSON object
    if raw.startswith("```"):
        parts = raw.split("```")
        if len(parts) >= 3:
            raw = parts[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()
    m = re.search(r"\{.*\}", raw, re.DOTALL)
    if m:
        raw = m.group(0)
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        logger.warning(f"vision: JSON parse failed: {e}; raw[:300]={raw[:300]!r}")
        return None


# --------------------------------------------------------------------------
# Convenience: pricing-from-images
# --------------------------------------------------------------------------

PRICING_PROMPT = """This image is a registration-fee table for a medical conference. It has two dimensions:
- ROWS group by attendee type (e.g. "Consultant", "Trainee", "Emerging Countries", "EmA Registration") within sections (e.g. "All Day Registration", "One Day Registration", "Full Congress", "Day Rate").
- COLUMNS are timeframes or bands (e.g. "Early Rate", "Late Rate", "Desk Rate", "Standard", "Super Early Bird").

Emit ONE JSON tier per (row × column) cell. Use a composite tier_label that preserves ALL dimensions, joined by " · ", e.g.
    "All Day Registration · Emerging Countries · Early Rate"
    "Consultant · Member · 2-day"

Output ONLY this JSON shape, no prose, no markdown fences:

{
  "tiers": [
    {
      "tier_label": "...",
      "price": 0,
      "currency": "GBP",
      "is_early_bird": false,
      "early_bird_deadline": null
    }
  ]
}

Rules:
- Include EVERY dimension (section, attendee type, timeframe/band) in every tier_label, separated by " · ".
- currency: the 3-letter ISO code. Prefer a code or country printed in the image (e.g. "USD 100", "(USD)", "KRW", "CHF") over a bare symbol. Symbols: {SYMBOLS}. If no code or symbol is visible anywhere, set "currency": null — do NOT guess GBP.
- is_early_bird true ONLY for columns/rows explicitly labelled "Early", "Super Early Bird" etc.
- early_bird_deadline: ISO YYYY-MM-DD ONLY if the year is visible in the image; copy the digits exactly as printed. Do NOT guess a year.
- If a single price spans multiple columns (one flat rate shown across a merged cell), emit ONE tier for that row (not duplicates).
- Be exhaustive but do NOT invent rows that aren't visible.
- If no fee table is visible in the image, return {"tiers": []}.
"""
PRICING_PROMPT = PRICING_PROMPT.replace("{SYMBOLS}", prompt_symbol_table())


def extract_pricing_from_images(image_urls: List[str], stop_at: Optional[float] = None, *,
                                fetch_timeout: Optional[float] = None,
                                call_timeout: Optional[float] = None) -> list[dict]:
    """High-level helper: send pricing images to the vision model and
    return a list of pricing_tier dicts ready for insertion.

    NVIDIA's hosted Llama Vision accepts ONE image per request, so we
    call it once per image and merge the results. Each image typically
    represents one pricing band (super early bird / early bird / standard
    / etc) so a 4-image fees page produces ~30-120 tiers across the bands.

    Returns [] on total failure. Partial failures are tolerated — if 1 of
    4 images fails, we keep the 3 successful ones.

    fetch_timeout / call_timeout (scrape-time discovery passes its remaining budget as
    both): per-image download timeout and wall-clock cap on download + model call; both
    are further capped by what is left before `stop_at`.
    """
    if not image_urls:
        return []
    import safe_fetch
    if safe_fetch.enabled():
        logger.info("vision: pricing-from-images skipped in safe-fetch mode")
        return []
    import pricing_switch
    if pricing_switch.ai_reader_off():
        logger.info("vision: pricing-from-images skipped (PRICING_AI_READER=off: the weekly Haiku review reads prices)")
        return []
    all_tier_dicts: list[dict] = []
    for url in image_urls:
        if stop_at is not None and time.time() >= stop_at:
            logger.warning("vision: stop_at deadline reached — skipping remaining images")
            break
        left = None if stop_at is None else stop_at - time.time()
        ft = fetch_timeout if left is None else min(x for x in (fetch_timeout, left) if x is not None)
        ct = call_timeout if left is None else min(x for x in (call_timeout, left) if x is not None)
        if ft is None and ct is None:
            result = extract_json([url], PRICING_PROMPT, max_tokens=3000)
        else:
            result = extract_json([url], PRICING_PROMPT, max_tokens=3000, fetch_timeout=ft, hard_timeout=ct)
        if not result or "tiers" not in result:
            logger.warning(f"vision: no tiers extracted from {url[:120]}")  # url may be a multi-MB data: URL
            continue
        all_tier_dicts.extend(result["tiers"])
    tiers: list[dict] = []
    for t in all_tier_dicts:
        try:
            price = float(t.get("price"))
        except (TypeError, ValueError):
            continue
        label = _clean_vision_label(str(t.get("tier_label", "")))[:200]
        if not label or price <= 0:
            continue
        currency = normalize_currency(t.get("currency"))
        if currency is None:
            logger.warning(
                f"vision: tier {label!r} has no determinable currency "
                f"(raw={t.get('currency')!r}) — leaving null, not guessing GBP")
        deadline = t.get("early_bird_deadline")
        # Reject year-guessed deadlines (e.g. LLM defaulting to 2024 when
        # the image just said "Until 27 May"). Only trust a full date.
        if deadline and (not isinstance(deadline, str) or len(deadline) != 10):
            deadline = None
        # Misread years happen (KSUOG image said 2026-08-16, model returned
        # 2028-08-10): an early-bird deadline outside last year..next year is dropped.
        if deadline:
            try:
                yr = int(deadline[:4])
                this = datetime.date.today().year
                if not (this - 1 <= yr <= this + 1):
                    logger.warning(f"vision: dropping implausible early_bird_deadline {deadline}")
                    deadline = None
            except ValueError:
                deadline = None
        tiers.append({
            "tier_label": label,
            "price_gbp": price,        # historical column name; currency disambiguates
            "currency": currency,
            "is_early_bird": bool(t.get("is_early_bird")),
            "early_bird_deadline": deadline,
        })
    return _dedupe_composite_tiers(tiers)


# Acronyms that must NOT be lower-cased inside labels ("EmA", "LMIC",
# "GBP", "SAS" etc.). Add to this whitelist when a new source uses one.
_LABEL_ACRONYMS = {
    "EmA", "LMIC", "GBP", "USD", "EUR", "SGD", "HKD", "SAS", "GP",
    "KRW", "JPY", "CHF", "AUD", "CAD", "INR", "BRL", "NHS", "RCP", "RCR", "MRCP", "IMT", "STR", "HCP", "FY", "SHO",
    "AACR", "ASCO", "ESMO", "ESTRO", "BOPA", "BTOG", "RCEM", "RSM",
}
_ACRO_LOOKUP = {a.lower(): a for a in _LABEL_ACRONYMS}



def _clean_vision_label(raw: str) -> str:
    """Normalise a vision-LLM label so it merges cleanly with the rest
    of the tier catalogue. Vision models often shout in ALL CAPS and
    leak date/period text into the label.
    """
    if not raw:
        return ""
    lbl = raw.strip()
    # Strip date suffixes the LLM appended to column-header text:
    #   "Early Rate Until 27 May"  → "Early Rate"
    #   "Late Rate From 28 May to 29 July" → "Late Rate"
    #   "Desk Rate From 30 July"   → "Desk Rate"
    lbl = re.sub(
        r"\s+(?:Until|From|Ending|Ends|Before|After|Starting|Starts)\s+"
        r"\d{1,2}\s+[A-Za-z]{3,}(?:\s+to\s+\d{1,2}\s+[A-Za-z]{3,})?",
        "", lbl, flags=re.I,
    )
    # Title-case each " · "-separated part, preserving whitelisted acronyms.
    parts = [p.strip() for p in lbl.split(" · ")]
    out_parts: List[str] = []
    for p in parts:
        if not p:
            continue
        # If part is a URL-safe already-cased word (has ANY lowercase),
        # trust the LLM.
        if any(c.islower() for c in p) and not p.isupper():
            out_parts.append(p)
            continue
        # ALL-CAPS from vision LLM — title-case and restore acronyms.
        words = p.split()
        fixed = []
        for w in words:
            base = w.strip(",;.")
            if base.lower() in _ACRO_LOOKUP:
                fixed.append(w.replace(base, _ACRO_LOOKUP[base.lower()]))
            else:
                fixed.append(w[:1].upper() + w[1:].lower())
        out_parts.append(" ".join(fixed))
    return " · ".join(out_parts)


def _dedupe_composite_tiers(tiers: list[dict]) -> list[dict]:
    """Vision LLMs sometimes emit BOTH the 2-part and 3-part composite
    label for the same table cell (e.g. "All Day · Emerging Countries"
    at £275 AND "All Day · Emerging Countries · Early Rate" at £275).
    Keep the MOST descriptive label — the one with the most " · "
    segments — for each (first-2-parts, price) key.
    """
    best: dict = {}
    for t in tiers:
        parts = t["tier_label"].split(" · ")
        key = (parts[0] if parts else "", parts[1] if len(parts) > 1 else "", t["price_gbp"])
        current = best.get(key)
        if current is None or t["tier_label"].count(" · ") > current["tier_label"].count(" · "):
            best[key] = t
    return list(best.values())
