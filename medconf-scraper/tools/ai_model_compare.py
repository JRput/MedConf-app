#!/usr/bin/env python3
"""READ-ONLY head-to-head: NVIDIA (today's free models) vs Claude Haiku 5.5 on the two AI pricing steps.

Owner request 18 Dec 2026. Never merged, saves NOTHING: the database is only read (one SELECT of the test events and
their stored prices), no tier is written, no switch is changed.

For each test event (prices already checked against the organiser's page, see TEST_SET):
  1. the page is opened once in a real browser; both models get exactly the same page;
  2. TEXT step: extractors.pricing_step._ai_tiers (same prompt, same on-page checks as production) run with NVIDIA,
     then Haiku, twice each, interleaved (N1, H1, N2, H2);
  3. PICTURE step: when the page has fee pictures (remediator.image_scan.select_fee_images, at most 3), the production
     vision.extract_pricing_from_images is run with NVIDIA's vision chain and with Haiku, twice each.
Every call records seconds, tokens in/out, errors. Accuracy compares the AMOUNTS each model kept with the known answer.

Output (no key, no user data; the repo is public): reports/ai_compare/results.json and results.md.

    cd medconf-scraper && python -m tools.ai_model_compare [--only 2670,4351] [--runs 2]
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import time
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

HAIKU = "claude-haiku-5-5"
# Anthropic list prices, USD per million tokens (Haiku 5.5, prompts up to 100K tokens)
HAIKU_IN_PER_M, HAIKU_OUT_PER_M = 0.10, 0.50

# ---------------------------------------------------------------------------------------------------------------------
# Test set. truth=None: the stored prices are the known answer (the 18 Dec dry run checked them against the organiser's
# page as right: verdict "same", or "worse" for the branch, which means the stored list is the right one).
# truth=[...]: the stored list was wrong or incomplete and the page's real amounts are given here (from the dry-run
# report's checked notes). Amounts are compared as (amount, currency) sets; labels are shown, not scored.
# ---------------------------------------------------------------------------------------------------------------------
E = lambda *a: [(float(x), "EUR") for x in a]   # noqa: E731
G = lambda *a: [(float(x), "GBP") for x in a]   # noqa: E731
TEST_SET: List[Dict[str, Any]] = [
    # ERS webinars: free for members, EUR 10 for non-members
    *[{"id": i, "truth": E(0, 10), "why": "ERS member free / non-member EUR 10"} for i in (2670, 4314, 4250, 4408, 3610, 4406)],
    # SAM (prices often drawn as pictures)
    {"id": 4351, "truth": G(100, 200), "why": "SAM Liverpool £100/£200"},
    {"id": 4270, "truth": None, "why": "SAM POCUS"},
    {"id": 4606, "truth": None, "why": "SAM heart & lung"},
    {"id": 4607, "truth": None, "why": "SAM BSE Level 1 echo"},
    {"id": 5983, "truth": G(350, 600), "why": "SAM FAMUS & FUSIC"},
    # yesterday's 'worse' list: the stored prices are right
    *[{"id": i, "truth": None, "why": "RSM member/non-member tabs"} for i in (1011, 1033, 3758)],
    *[{"id": i, "truth": None, "why": "ESP incl. dinner rows"} for i in (4328, 4330, 4334)],
    {"id": 1628, "truth": None, "why": "BTOG per-day and +VAT rows"},
    {"id": 3661, "truth": None, "why": "BSSH 1-day and 2-day columns"},
    {"id": 502, "truth": None, "why": "RCS ATLS"},
    # confirmed right elsewhere
    {"id": 3305, "truth": None, "why": "BSSH Pulvertaft"},
    {"id": 536, "truth": G(225, 135), "why": "RCS MRCS OSCE"},
    {"id": 3251, "truth": G(520, 900), "why": "BTS bronchoscopy"},
    {"id": 3606, "truth": G(560, 490, 310, 240, 280, 245, 155, 120), "why": "RCEM EMTA 1 and 2 days"},
    {"id": 4394, "truth": None, "why": "RCEM ACP"},
    {"id": 1360, "truth": G(1370, 1150), "why": "RCPSG travel medicine"},
    *[{"id": i, "truth": None, "why": "RCPSG course"} for i in (1344, 1346, 1351)],
    {"id": 1512, "truth": G(0), "why": "RCSEd no charge"},
    {"id": 3646, "truth": G(1115), "why": "RCSEd oncoplastic"},
    *[{"id": i, "truth": None, "why": "RCSEd course"} for i in (1469, 1470)],
    {"id": 4364, "truth": None, "why": "ENT UK BSO"},
    {"id": 4368, "truth": None, "why": "ENT UK BRS (46 amounts)"},
    *[{"id": i, "truth": None, "why": "EAU masterclass"} for i in (2215, 2219, 2220)],
    *[{"id": i, "truth": None, "why": "Vascular Society ASPIRE"} for i in (3320, 3321)],
    *[{"id": i, "truth": None, "why": "HIS course"} for i in (3364, 3888)],
    *[{"id": i, "truth": None, "why": "BSH"} for i in (3528, 3555, 6007)],
    *[{"id": i, "truth": None, "why": "ISUOG"} for i in (2517, 2528)],
    {"id": 4349, "truth": None, "why": "CoSRH DCSRH"},
    {"id": 2934, "truth": G(320), "why": "BSCCP OSCE"},
    {"id": 3887, "truth": None, "why": "BAUS FRCS Urol"},
    {"id": 5971, "truth": G(0, 30, 40, 80, 140, 60, 120), "why": "RCP medical registrar (in person + online)"},
]
# picture-priced events found by name (stored prices are the answer)
PICTURE_LOOKUPS = [
    (74, "FUSIC/FAMUS Course, 8 & 9 April 2027"),
    (74, "16th Ultrasound in Acute Care"),
    (74, "23rd Annual Critical Care Symposium"),
    (74, "Level 1 Echocardiography, 5 December 2026"),
    (35, "Festive FPM Gathering 2026"),
]


# ---------------------------------------------------------------------------------------------------------------------
# metering: every model call goes through Meter so time, tokens and errors are counted the same way for both models
# ---------------------------------------------------------------------------------------------------------------------
class Meter:
    def __init__(self):
        self.calls: List[dict] = []

    def add(self, **kw):
        self.calls.append(kw)


METER = Meter()
CURRENT = {"event": None, "step": None, "model": None, "run": None}


class _MeteredOpenAI:
    """Wraps NVIDIA's OpenAI-compatible client: same calls as production, timed and token-counted."""

    def __init__(self, inner):
        self._inner = inner
        self.chat = self
        self.completions = self

    def create(self, **kw):
        t0 = time.monotonic()
        try:
            r = self._inner.chat.completions.create(**kw)
        except Exception as e:  # noqa: BLE001
            METER.add(**CURRENT, served_by=kw.get("model"), seconds=round(time.monotonic() - t0, 2), tokens_in=0,
                      tokens_out=0, error=f"{type(e).__name__}: {str(e)[:160]}")
            raise
        u = getattr(r, "usage", None)
        METER.add(**CURRENT, served_by=kw.get("model"), seconds=round(time.monotonic() - t0, 2),
                  tokens_in=getattr(u, "prompt_tokens", 0) or 0, tokens_out=getattr(u, "completion_tokens", 0) or 0,
                  error=None)
        return r


class _Obj:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class _HaikuAsOpenAI:
    """Takes the production OpenAI-style request (text, or text + data-URL pictures) and sends the SAME prompt and
    pictures to Claude Haiku 5.5 with the Anthropic SDK. Returns an OpenAI-shaped reply so the production code that
    reads it (pricing_step._ai_tiers, vision.extract_json) is unchanged."""

    def __init__(self):
        import anthropic
        self._client = anthropic.Anthropic(max_retries=2)
        self.chat = self
        self.completions = self

    @staticmethod
    def _content(content):
        if isinstance(content, str):
            return content
        out = []
        for part in content:
            if part.get("type") == "text":
                out.append({"type": "text", "text": part["text"]})
            elif part.get("type") == "image_url":
                url = part["image_url"]["url"]
                m = re.match(r"data:([^;]+);base64,(.*)", url, re.S)
                if m:
                    out.append({"type": "image", "source": {"type": "base64", "media_type": m.group(1),
                                                            "data": m.group(2)}})
                else:
                    out.append({"type": "image", "source": {"type": "url", "url": url}})
        return out

    def create(self, *, model=None, messages, max_tokens=3000, timeout=None, **_ignored):
        # temperature / extra_body (NVIDIA's thinking switch) are not sent: Haiku 5.5 refuses a non-default
        # temperature, and its thinking is controlled by effort (low = least thinking, cheapest)
        msgs = [{"role": m["role"], "content": self._content(m["content"])} for m in messages]
        t0 = time.monotonic()
        try:
            client = self._client.with_options(timeout=timeout or 120.0)
            r = client.messages.create(model=HAIKU, max_tokens=max(int(max_tokens or 0), 8000), messages=msgs,
                                       output_config={"effort": "low"})
        except Exception as e:  # noqa: BLE001
            METER.add(**CURRENT, served_by=HAIKU, seconds=round(time.monotonic() - t0, 2), tokens_in=0, tokens_out=0,
                      error=f"{type(e).__name__}: {str(e)[:160]}")
            raise
        text = "".join(b.text for b in r.content if getattr(b, "type", "") == "text")
        METER.add(**CURRENT, served_by=HAIKU, seconds=round(time.monotonic() - t0, 2),
                  tokens_in=r.usage.input_tokens or 0, tokens_out=r.usage.output_tokens or 0,
                  error=None if r.stop_reason != "refusal" else "refusal", stop=r.stop_reason)
        return _Obj(choices=[_Obj(message=_Obj(content=text), finish_reason=r.stop_reason)])


def _use_model(which: str):
    """Point the production AI calls at NVIDIA or Haiku."""
    import vision
    import llm_client
    if which == "nvidia":
        from openai import OpenAI
        from config import KIMI_API_KEY, KIMI_BASE_URL
        vision._client = _MeteredOpenAI(OpenAI(api_key=KIMI_API_KEY, base_url=KIMI_BASE_URL, max_retries=0))
        llm_client._CHAINS["text"] = list(_NVIDIA_CHAINS["text"])
        llm_client._CHAINS["vision"] = list(_NVIDIA_CHAINS["vision"])
    else:
        vision._client = _HAIKU
        llm_client._CHAINS["text"] = [HAIKU]
        llm_client._CHAINS["vision"] = [HAIKU]
    llm_client._current_index["text"] = 0
    llm_client._current_index["vision"] = 0


_NVIDIA_CHAINS: Dict[str, List[str]] = {}
_HAIKU: Any = None


# ---------------------------------------------------------------------------------------------------------------------
def _amount_set(tiers) -> set:
    out = set()
    for t in tiers or []:
        try:
            out.add((round(float(t.get("price_gbp", t.get("a"))), 2), str(t.get("currency", t.get("c")) or "?")))
        except (TypeError, ValueError):
            continue
    return out


def _grade(got: set, truth: set) -> str:
    if not got:
        return "blank"
    if got == truth:
        return "right"
    if got - truth:
        return "wrong"          # at least one amount the page's ticket list does not have
    return "partly right"       # only correct amounts, some missing


def _read_db(ids: List[int]):
    from supabase import create_client
    sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    rows = sb.table("conferences").select("id,source_id,conference_name,start_date,source_url,archived") \
        .in_("id", ids).execute().data or []
    tiers = sb.table("pricing_tiers").select("conference_id,tier_label,price_gbp,currency,evidence_url") \
        .in_("conference_id", ids).execute().data or []
    by: Dict[int, list] = {}
    for t in tiers:
        by.setdefault(t["conference_id"], []).append(t)
    return {r["id"]: dict(r, tiers=by.get(r["id"], [])) for r in rows}, sb


def _picture_ids(sb) -> List[int]:
    ids = []
    for src, name in PICTURE_LOOKUPS:
        got = sb.table("conferences").select("id").eq("source_id", src).eq("archived", False) \
            .ilike("conference_name", f"%{name}%").limit(1).execute().data or []
        ids += [g["id"] for g in got]
    return ids


def _render(page, url: str) -> Optional[str]:
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        try:
            page.wait_for_load_state("networkidle", timeout=15_000)
        except Exception:  # noqa: BLE001
            pass
        return page.content()
    except Exception as e:  # noqa: BLE001
        print(f"  could not open {url}: {type(e).__name__}")
        return None


def _text_step(html: str, ev: dict, currency: Optional[str]):
    from extractors.pricing_map import PricingMap
    from extractors.pricing_step import PriceRead, _ai_tiers
    pmap = PricingMap(location="page", ai=True, default_currency=currency)
    res = PriceRead(location="page", event={"conference_name": ev["conference_name"], "start_date": ev["start_date"]})
    raw_reply: Dict[str, str] = {}

    def call(prompt):
        from extractors.pricing_step import _ai_call
        out = _ai_call(prompt)
        raw_reply["text"] = out
        return out

    kept = _ai_tiers(html, pmap, res, ai_call=call)
    proposed = []
    try:
        m = re.search(r"\{.*\}", raw_reply.get("text") or "", re.S)
        proposed = [str(x.get("amount_text")) for x in (json.loads(m.group(0)).get("tiers") or [])] if m else []
    except Exception:  # noqa: BLE001
        pass
    return kept, proposed, res.notes, res.refused


def _picture_step(urls: List[str]):
    import vision
    return vision.extract_pricing_from_images(urls, fetch_timeout=30.0, call_timeout=120.0)


def _window(html: str) -> str:
    """The page text the AI step sees is cut at 15,000 characters. On long pages start the cut a little before the
    first price so the fee block is inside it. Both models get the identical text."""
    import html as _h
    import evidence
    import money
    text = evidence.text_from_html(html)
    if len(text) <= 15_000:
        return html
    first = money.find_amounts(text)
    pos = max(0, first[0].span[0] - 2_000) if first else 0
    return "<pre>" + _h.escape(text[pos:pos + 15_000]).replace("\n", "<br>") + "</pre>"


def main() -> int:
    global _HAIKU
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--runs", type=int, default=2)
    ap.add_argument("--out", default=str(ROOT / "reports" / "ai_compare"))
    ap.add_argument("--mode", default="text", choices=("text", "pictures", "synthetic", "round4", "esp"))
    a = ap.parse_args()

    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY is not available to this job: nothing to compare.")
        return 2
    import llm_client
    _NVIDIA_CHAINS["text"] = list(llm_client._CHAINS["text"])
    _NVIDIA_CHAINS["vision"] = list(llm_client._CHAINS["vision"])
    _HAIKU = _HaikuAsOpenAI()
    if a.mode == "pictures":
        return pictures_main(a)
    if a.mode == "synthetic":
        return synthetic_main(a)
    if a.mode == "round4":
        return round4_main(a)
    if a.mode == "esp":
        return esp_check(a)

    only = {int(x) for x in a.only.split(",") if x.strip()}
    tests = [t for t in TEST_SET if not only or t["id"] in only]
    rows, sb = _read_db([t["id"] for t in tests])
    if not only:
        for pid in _picture_ids(sb):
            if pid not in {t["id"] for t in tests}:
                tests.append({"id": pid, "truth": None, "why": "fee picture"})
        rows.update(_read_db([t["id"] for t in tests])[0])

    from playwright.sync_api import sync_playwright
    from remediator.image_scan import select_fee_images
    results = []
    t_all = time.monotonic()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        for t in tests:
            ev = rows.get(t["id"])
            if not ev:
                print(f"[{t['id']}] not found in the database, skipped")
                results.append({"id": t["id"], "why": t["why"], "skipped": "not in database"})
                continue
            stored = ev["tiers"]
            truth = set((round(x, 2), c) for x, c in t["truth"]) if t["truth"] is not None else _amount_set(stored)
            url = next((s.get("evidence_url") for s in stored if s.get("evidence_url")), None) or ev["source_url"]
            print(f"[{t['id']}] {ev['conference_name'][:70]} -> {url}")
            html = _render(page, url) if url else None
            rec = {"id": t["id"], "source_id": ev["source_id"], "name": ev["conference_name"], "url": url,
                   "why": t["why"], "truth": sorted(truth), "truth_from": "checked note" if t["truth"] else "stored",
                   "runs": []}
            if not html:
                rec["skipped"] = "page could not be opened"
                results.append(rec)
                continue
            cur = next(iter({c for _, c in truth}), None) if len({c for _, c in truth}) == 1 else None
            part = _window(html)
            pics = [c.src for c in select_fee_images(html, url, strict=False)][:3]
            rec["pictures"] = len(pics)
            for run in range(1, a.runs + 1):
                for model in ("nvidia", "haiku"):
                    _use_model(model)
                    CURRENT.update(event=t["id"], model=model, run=run, step="text")
                    t0 = time.monotonic()
                    try:
                        kept, proposed, notes, refused = _text_step(part, ev, cur)
                        err = None
                    except Exception as e:  # noqa: BLE001
                        kept, proposed, notes, refused, err = [], [], [], False, f"{type(e).__name__}: {e}"
                    got = _amount_set(kept)
                    entry = {"model": model, "run": run, "step": "text", "seconds": round(time.monotonic() - t0, 2),
                             "grade": _grade(got, truth), "amounts": sorted(got),
                             "labels": [f"{k['tier_label']} = {k['price_gbp']:g} {k['currency']}" for k in kept],
                             "proposed": proposed[:60], "notes": notes[-3:], "refused": refused, "error": err}
                    rec["runs"].append(entry)
                    print(f"   text  {model:6} run {run}: {entry['grade']:12} {entry['seconds']:6.1f}s {sorted(got)}")
                    if pics:
                        CURRENT.update(step="picture")
                        t0 = time.monotonic()
                        try:
                            ptiers = _picture_step(pics)
                            err = None
                        except Exception as e:  # noqa: BLE001
                            ptiers, err = [], f"{type(e).__name__}: {e}"
                        got = _amount_set(ptiers)
                        entry = {"model": model, "run": run, "step": "picture",
                                 "seconds": round(time.monotonic() - t0, 2), "grade": _grade(got, truth),
                                 "amounts": sorted(got),
                                 "labels": [f"{k['tier_label']} = {k['price_gbp']:g} {k['currency']}" for k in ptiers],
                                 "error": err}
                        rec["runs"].append(entry)
                        print(f"   pict  {model:6} run {run}: {entry['grade']:12} {entry['seconds']:6.1f}s {sorted(got)}")
            results.append(rec)
            _save(a.out, results, t_all, done=False)
        browser.close()
    print(summary(_save(a.out, results, t_all, done=True)))
    return 0


def _save(out_dir: str, results: list, t_all: float, done: bool) -> dict:
    """Written after every event, so a run cut short still leaves its results."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    payload = {"generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "finished": done,
               "haiku_model": HAIKU, "nvidia_chains": _NVIDIA_CHAINS, "haiku_price_per_m": [HAIKU_IN_PER_M, HAIKU_OUT_PER_M],
               "total_seconds": round(time.monotonic() - t_all, 1), "events": results, "calls": METER.calls}
    (out / "results.json").write_text(json.dumps(payload, indent=1, default=str))
    (out / "results.md").write_text(summary(payload))
    return payload


def summary(p: dict) -> str:
    calls = p["calls"]
    lines = [f"# NVIDIA vs Claude Haiku 5.5: pricing AI head-to-head ({p['generated']})", ""]
    for step in ("text", "picture"):
        lines += [f"## {step} step", "", "| Model | Reads | Right | Partly right | Wrong | Blank | Errors | Same answer both runs | "
                  "Avg s per read | Tokens in | Tokens out | Cost USD |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for model in ("nvidia", "haiku"):
            runs = [r for e in p["events"] for r in e.get("runs", []) if r["model"] == model and r["step"] == step]
            if not runs:
                continue
            g = {k: sum(1 for r in runs if r["grade"] == k) for k in ("right", "partly right", "wrong", "blank")}
            errs = sum(1 for r in runs if r.get("error"))
            same = total = 0
            for e in p["events"]:
                rr = [r for r in e.get("runs", []) if r["model"] == model and r["step"] == step]
                if len(rr) >= 2:
                    total += 1
                    same += rr[0]["amounts"] == rr[1]["amounts"]
            cs = [c for c in calls if c["model"] == model and c["step"] == step]
            ti, to = sum(c["tokens_in"] for c in cs), sum(c["tokens_out"] for c in cs)
            cost = (ti * HAIKU_IN_PER_M + to * HAIKU_OUT_PER_M) / 1e6 if model == "haiku" else 0.0
            avg = sum(r["seconds"] for r in runs) / len(runs)
            lines.append(f"| {model} | {len(runs)} | {g['right']} | {g['partly right']} | {g['wrong']} | {g['blank']} | "
                         f"{errs} | {same}/{total} | {avg:.1f} | {ti} | {to} | {cost:.4f} |")
        lines.append("")
    lines += ["## Per event", "", "| Event | Known amounts | NVIDIA run 1 / 2 | Haiku run 1 / 2 |", "|---|---|---|---|"]
    for e in p["events"]:
        if e.get("skipped"):
            lines.append(f"| {e.get('name', e['id'])} [{e['id']}] | skipped: {e['skipped']} | | |")
            continue
        for step in ("text", "picture"):
            rr = {m: [r for r in e["runs"] if r["model"] == m and r["step"] == step] for m in ("nvidia", "haiku")}
            if not rr["nvidia"] and not rr["haiku"]:
                continue
            fmt = lambda rs: " / ".join(f"{r['grade']}{' (error)' if r.get('error') else ''}" for r in rs)  # noqa: E731
            truth = ", ".join(f"{a:g} {c}" for a, c in e["truth"])
            lines.append(f"| {e['name'][:60]} [{e['id']}] {step} | {truth} | {fmt(rr['nvidia'])} | {fmt(rr['haiku'])} |")
    errs = [c for c in calls if c.get("error")]
    if errs:
        lines += ["", "## Errors", ""] + [f"- {c['model']} {c['step']} event {c['event']}: {c['error']}" for c in errs[:80]]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------------------------------------------------
# PICTURE test (owner 18 Dec, second round): real fee pictures. Every picture is saved next to the results so a person
# can read it and grade both models by eye. Each NVIDIA vision model is also tried on its own, because production
# stays on a model that answers 503 ("content safety screening is temporarily unavailable") instead of moving on.
# ---------------------------------------------------------------------------------------------------------------------
PICTURE_EVENTS = [
    (81, "Dermoscopy"), (81, "Rare Skin"), (81, "Psoriasis"),
    (35, "FPM Annual Conference"), (35, "Festive FPM"), (35, "Town Hall"),
    (74, "FUSIC/FAMUS Course, 8 & 9 April 2027"), (74, "16th Ultrasound in Acute Care"),
    (74, "23rd Annual Critical Care Symposium"), (74, "Level 1 Echocardiography, 5 December 2026"),
]
EXTRA_PAGES = ["https://www.ids-wcd2027.com/registration", "https://www.ids-wcd2027.com/en/registration",
               "https://www.wcrsd.com/en/registration/"]
MAX_PICS_PER_EVENT = 4


def _candidate_pages(ev: dict) -> List[str]:
    from urllib.parse import urlparse
    pages = []
    for u in (ev.get("source_url"), ev.get("organiser_url"), ev.get("booking_url")):
        if not u or u in pages:
            continue
        pages.append(u)
        pr = urlparse(u)
        if (pr.path or "/").strip("/") == "":
            root = f"{pr.scheme}://{pr.netloc}"
            pages += [root + "/registration/", root + "/en/registration/"]
    return pages


def pictures_main(a) -> int:
    import vision
    import llm_client
    from supabase import create_client
    from playwright.sync_api import sync_playwright
    from remediator.image_scan import select_fee_images
    sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    events = []
    for src, name in PICTURE_EVENTS:
        got = sb.table("conferences").select("id,source_id,conference_name,source_url,organiser_url,booking_url") \
            .eq("source_id", src).eq("archived", False).ilike("conference_name", f"%{name}%").limit(2).execute().data or []
        for g in got:
            ids = [g["id"]]
            st = sb.table("pricing_tiers").select("tier_label,price_gbp,currency").in_("conference_id", ids).execute().data or []
            events.append(dict(g, stored=[f"{t['tier_label']} = {t['price_gbp']} {t['currency']}" for t in st]))
    events.append({"id": 0, "source_id": None, "conference_name": "extra fee pages", "source_url": None, "stored": [],
                   "pages": EXTRA_PAGES})
    out = Path(a.out) / "pictures"
    out.mkdir(parents=True, exist_ok=True)
    models = ["haiku"] + [f"nvidia:{m}" for m in _NVIDIA_CHAINS["vision"]]
    results, t_all = [], time.monotonic()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        seen = set()
        for ev in events:
            rec = {"id": ev["id"], "name": ev["conference_name"], "stored": ev["stored"], "pictures": []}
            n = 0
            for url in ev.get("pages") or _candidate_pages(ev):
                html = _render(page, url)
                if not html:
                    continue
                for c in select_fee_images(html, url, strict=False):
                    if n >= MAX_PICS_PER_EVENT or c.src in seen:
                        continue
                    data = c.src if c.src.startswith("data:") else vision.fetch_image_as_data_url(c.src)
                    if not data:
                        continue
                    seen.add(c.src)
                    n += 1
                    m = re.match(r"data:image/([a-z0-9.+-]+);base64,(.*)", data, re.S)
                    if not m:
                        continue
                    raw = base64.b64decode(m.group(2))
                    if len(raw) > 4_000_000:
                        continue
                    fname = f"ev{ev['id']}_{n}.{m.group(1).replace('jpeg', 'jpg').replace('svg+xml', 'svg')}"
                    (out / fname).write_bytes(raw)
                    pic = {"file": fname, "src": c.src[:200], "page": url, "heading": c.heading, "reads": []}
                    print(f"[{ev['id']}] {fname} from {url} ({len(raw)} bytes)")
                    for run in range(1, a.runs + 1):
                        for model in models:
                            if model == "haiku":
                                _use_model("haiku")
                            else:
                                _use_model("nvidia")
                                llm_client._CHAINS["vision"] = [model.split(":", 1)[1]]
                            CURRENT.update(event=f"{ev['id']}:{fname}", model=model, run=run, step="picture")
                            t0 = time.monotonic()
                            k = len(METER.calls)
                            try:
                                tiers = vision.extract_pricing_from_images([data], fetch_timeout=30.0, call_timeout=120.0)
                            except Exception as e:  # noqa: BLE001
                                tiers = []
                            errs = [c2.get("error") for c2 in METER.calls[k:] if c2.get("error")]
                            pic["reads"].append({"model": model, "run": run, "seconds": round(time.monotonic() - t0, 2),
                                                 "tiers": [f"{t['tier_label']} = {t['price_gbp']:g} {t['currency']}" for t in tiers],
                                                 "error": errs[0] if errs else None})
                            print(f"   {model:45} run {run}: {len(tiers)} prices {errs[:1]}")
                    rec["pictures"].append(pic)
            results.append(rec)
            payload = {"generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "models": models,
                       "total_seconds": round(time.monotonic() - t_all, 1), "events": results,
                       "calls": [c for c in METER.calls if c["step"] == "picture"]}
            (Path(a.out) / "pictures.json").write_text(json.dumps(payload, indent=1, default=str))
        browser.close()
    return 0


def synthetic_main(a) -> int:
    """Fee tables drawn as pictures with KNOWN prices (reports/ai_compare/round3/syn*.png + truth.json): the picture
    step of each model on the same image, twice. Real fee pictures were not found on the test events' pages."""
    import vision
    import llm_client
    d = Path(a.out)
    truth = json.loads((d / "truth.json").read_text())
    models = ["haiku"] + [f"nvidia:{m}" for m in _NVIDIA_CHAINS["vision"]]
    res = []
    for fname, amounts in truth.items():
        data = "data:image/png;base64," + base64.b64encode((d / fname).read_bytes()).decode()
        want = {(round(float(x), 2), c) for x, c in amounts}
        rec = {"file": fname, "truth": sorted(want), "reads": []}
        for run in range(1, a.runs + 1):
            for model in models:
                if model == "haiku":
                    _use_model("haiku")
                else:
                    _use_model("nvidia")
                    llm_client._CHAINS["vision"] = [model.split(":", 1)[1]]
                CURRENT.update(event=fname, model=model, run=run, step="synthetic")
                k, t0 = len(METER.calls), time.monotonic()
                try:
                    tiers = vision.extract_pricing_from_images([data], fetch_timeout=30.0, call_timeout=120.0)
                except Exception:  # noqa: BLE001
                    tiers = []
                errs = [c.get("error") for c in METER.calls[k:] if c.get("error")]
                got = _amount_set(tiers)
                rec["reads"].append({"model": model, "run": run, "seconds": round(time.monotonic() - t0, 2),
                                     "grade": _grade(got, want), "amounts": sorted(got),
                                     "tiers": [f"{t['tier_label']} = {t['price_gbp']:g} {t['currency']}" for t in tiers],
                                     "error": errs[0] if errs else None})
                print(f"{fname} {model:45} run {run}: {rec['reads'][-1]['grade']} {errs[:1]}")
        res.append(rec)
    (d / "synthetic.json").write_text(json.dumps({"results": res, "calls": [c for c in METER.calls
                                                                              if c["step"] == "synthetic"]}, indent=1))
    return 0


# ---------------------------------------------------------------------------------------------------------------------
# ROUND 4 (owner 19 Dec): where NVIDIA fails in the nightly run (ESMO, EANM, the dry run's failed picture reads), mapped
# outside booking pages, and fee PDFs. Each event goes through the REAL pricing step (read_prices with the source's map,
# AI + pictures allowed) once per model per run: the result is what MedConf would store with that model. Pages are
# fetched once and replayed to both models (identical input). Saving is never called.
# ---------------------------------------------------------------------------------------------------------------------
R4_PICTURE_NAMES = [
    "BAD Annual Meeting 2027", "RCOG Careers Day", "UEG Week 2028", "Residents Day with BAAPS Council 2027",
    "Foundation for CCT: Non-Surgical Residents Day", "Using AI in Your Aesthetic Practice",
    "Supporting Women with Eating Disorders and Pregnan", "ACPRC Respiratory Support Worker Study Day", "Glasgow 2027",
    "KSUOG Precongress course on Advanced Fetal US", "AAOS 2027 Annual Meeting", "4th World Congress on Rare Skin Diseases",
    "Virtual Town Hall Meeting with Dr Sheuli Porkess", "FPM Annual Conference 2026", "Festive FPM Gathering 2026",
    "UEG Week 2026", "Breast Surgery as Day Surgery - BADS Conference", "ICOPLAST Webinar - Global Perspectives in Sarcoma",
    "FDA Medical Device User Fee Reauthorization", "40th Annual Meeting of the International Society o",
    "FUSIC/FAMUS Course, 8 & 9 April 2027, Doncaster", "16th Ultrasound in Acute Care, 29 & 30 April 2027",
    "23rd Annual Critical Care Symposium, 29 & 30 April", "Level 1 Echocardiography, 5 December 2026, Peterbo",
    "Enabling Patient-Centred Sampling: Total Laborator",
]
# outside booking pages (15 Dec survey hosts) for sources whose own map has no booking step
R4_OUTSIDE = {44: ("eventbrite.co.uk",), 84: ("eventbrite.co.uk",), 125: ("healthcareconferencesuk.co.uk", "courses.bpna.org.uk"),
              26: ("eventbrite.co.uk",), 68: ("compleathub.co.uk",), 116: ("bssh.eventsair.com", "bookwhen.com")}
R4_MAPPED_OUTSIDE = (74, 66, 35, 81)       # maps that already follow booking links (pricing_maps_test.py)


def _money_lines(text: str, limit: int = 60) -> List[str]:
    import money
    lines = text.split("\n")
    out = []
    for i, ln in enumerate(lines):
        if money.find_amounts(ln) or re.search(r"(?i)\bfree\b|no charge", ln):
            ctx = (lines[i - 1][:120] + " | ") if i else ""
            out.append((ctx + ln)[:300])
        if len(out) >= limit:
            break
    return out


def round4_main(a) -> int:
    import dataclasses
    import httpx
    import llm_client  # noqa: F401
    from supabase import create_client
    from playwright.sync_api import sync_playwright
    import evidence
    from extractors import pricing_step as P
    from extractors.pricing_maps import map_for
    from extractors.pricing_maps_test import _BOOK, _IGNORE
    from extractors.pricing_map import PricingMap
    from remediator.pdf_text import find_fee_documents, pdf_to_text

    sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    cols = "id,source_id,conference_name,start_date,end_date,source_url,archived"

    def pick(src, n, unpriced_only=False):
        rows = sb.table("conferences").select(cols).eq("source_id", src).eq("archived", False) \
            .gte("start_date", time.strftime("%Y-%m-%d")).order("start_date").limit(60).execute().data or []
        if unpriced_only:
            ids = [r["id"] for r in rows]
            priced = {t["conference_id"] for t in (sb.table("pricing_tiers").select("conference_id").in_("conference_id", ids)
                                                   .execute().data or [])} if ids else set()
            rows = [r for r in rows if r["id"] not in priced]
        return rows[:n]

    events: List[dict] = []
    for r in pick(17, 12, True):
        events.append(dict(r, group="ESMO (unread nightly)"))
    for r in pick(51, 12, True):
        events.append(dict(r, group="EANM (unread nightly)"))
    for nm in R4_PICTURE_NAMES:
        got = sb.table("conferences").select(cols).eq("archived", False).ilike("conference_name", f"%{nm}%") \
            .limit(1).execute().data or []
        events += [dict(g, group="failed picture read (dry run)") for g in got]
    for src in R4_MAPPED_OUTSIDE:
        events += [dict(r, group="mapped outside booking page") for r in pick(src, 3)]
    for src in R4_OUTSIDE:
        events += [dict(r, group="outside booking page (survey host)") for r in pick(src, 2)]
    seen_ids, uniq = set(), []
    for e in events:
        if e["id"] not in seen_ids:
            seen_ids.add(e["id"])
            uniq.append(e)
    events = uniq
    ids = [e["id"] for e in events]
    stored: Dict[int, list] = {}
    for i in range(0, len(ids), 80):
        for t in sb.table("pricing_tiers").select("conference_id,tier_label,price_gbp,currency") \
                .in_("conference_id", ids[i:i + 80]).execute().data or []:
            stored.setdefault(t["conference_id"], []).append(f"{t['tier_label']} = {t['price_gbp']:g} {t['currency']}")
    print(f"round 4: {len(events)} events")

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    results, pdfs_done, t_all = [], 0, time.monotonic()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page()
        live_render = P.browser_render(page)
        for ev in events:
            src = ev["source_id"]
            pmap = map_for(src)
            if pmap is None:
                continue
            if src in R4_OUTSIDE:
                pmap = PricingMap(location="page", layout="table", ignore=_IGNORE, ai=True, images=True,
                                  booking_link_texts=_BOOK, booking_hosts=R4_OUTSIDE[src], booking_render=True)
            else:
                pmap = dataclasses.replace(pmap, ai=True, images=True)
            url = ev["source_url"]
            print(f"[{ev['id']}] {ev['group']}: {ev['conference_name'][:60]} -> {url}")
            html = _render(page, url) if url else None
            rec = {"id": ev["id"], "source_id": src, "group": ev["group"], "name": ev["conference_name"], "url": url,
                   "stored": stored.get(ev["id"], []), "reads": [], "pages": {}, "pdfs": []}
            if not html:
                rec["skipped"] = "event page could not be opened"
                results.append(rec)
                continue
            cache: Dict[str, Any] = {}

            def fetch(u):
                if ("f", u) not in cache:
                    cache[("f", u)] = P._default_fetch(u)
                got = cache[("f", u)]
                if isinstance(got, tuple):
                    rec["pages"].setdefault(got[0], _money_lines(evidence.text_from_html(got[1])))
                return got

            def render(u):
                if ("r", u) not in cache:
                    cache[("r", u)] = live_render(u)
                got = cache[("r", u)]
                if isinstance(got, tuple):
                    rec["pages"].setdefault(got[0], _money_lines(evidence.text_from_html(got[1])))
                return got

            rec["pages"][url] = _money_lines(evidence.text_from_html(html))
            evmeta = {"conference_name": ev["conference_name"], "start_date": ev["start_date"], "end_date": ev.get("end_date")}
            for run in range(1, a.runs + 1):
                for model in ("nvidia", "haiku"):
                    _use_model(model)
                    CURRENT.update(event=ev["id"], model=model, run=run, step="pipeline")
                    k, t0 = len(METER.calls), time.monotonic()
                    res = P.read_prices(pmap, html, url, fetch=fetch, event=evmeta, render=render)
                    calls = METER.calls[k:]
                    rec["reads"].append({
                        "model": model, "run": run, "seconds": round(time.monotonic() - t0, 2),
                        "tiers": [f"{t['tier_label']} = {t['price_gbp']:g} {t['currency']}"
                                  + (" [AI]" if t.get("_from_ai") else "") + (" [picture]" if t.get("_from_image") else "")
                                  for t in res.tiers],
                        "complete": res.complete, "refused": res.refused, "notes": res.notes[-4:],
                        "ai_calls": len(calls), "errors": [c["error"] for c in calls if c.get("error")][:3]})
                    print(f"   {model:6} run {run}: {len(res.tiers)} prices, {len(calls)} AI calls, "
                          f"{[c['error'][:40] for c in calls if c.get('error')][:1]}")
            # fee PDFs linked from the event page or the pages the step opened
            if pdfs_done < 10:
                docs = []
                for pu, ph in [(url, html)] + [(v[0], v[1]) for k2, v in cache.items() if isinstance(v, tuple)]:
                    for du, label in find_fee_documents(ph, pu, limit=2):
                        if du.lower().split("?")[0].endswith(".pdf") and du not in [d for d, _ in docs]:
                            docs.append((du, label))
                for du, label in docs[:2]:
                    try:
                        r = httpx.get(du, timeout=30, follow_redirects=True)
                        data = r.content if r.status_code == 200 and r.content[:4] == b"%PDF" and len(r.content) < 8_000_000 else None
                    except Exception:  # noqa: BLE001
                        data = None
                    if not data:
                        continue
                    pdfs_done += 1
                    ptext = pdf_to_text(data)
                    part = "<pre>" + __import__("html").escape(ptext[:15_000]).replace("\n", "<br>") + "</pre>"
                    prec = {"url": du, "label": label, "money_lines": _money_lines(ptext, 40), "reads": []}
                    for run in range(1, a.runs + 1):
                        for model in ("nvidia-text", "haiku-text", "haiku-reads-pdf"):
                            _use_model("haiku" if model.startswith("haiku") else "nvidia")
                            CURRENT.update(event=f"{ev['id']}:pdf", model=model, run=run, step="pdf")
                            k, t0 = len(METER.calls), time.monotonic()
                            res = P.PriceRead(location="pdf", event=evmeta)
                            call = None
                            if model == "haiku-reads-pdf":
                                b64 = base64.b64encode(data).decode()

                                def call(prompt, b64=b64):
                                    t1 = time.monotonic()
                                    r2 = _HAIKU._client.messages.create(
                                        model=HAIKU, max_tokens=8000, output_config={"effort": "low"},
                                        messages=[{"role": "user", "content": [
                                            {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": b64}},
                                            {"type": "text", "text": prompt}]}])
                                    METER.add(**CURRENT, served_by=HAIKU, seconds=round(time.monotonic() - t1, 2),
                                              tokens_in=r2.usage.input_tokens or 0, tokens_out=r2.usage.output_tokens or 0, error=None)
                                    return "".join(b.text for b in r2.content if getattr(b, "type", "") == "text")
                            try:
                                kept = P._ai_tiers(part, PricingMap(location="page", ai=True), res, ai_call=call)
                            except Exception as e:  # noqa: BLE001
                                kept = []
                                res.notes.append(f"{type(e).__name__}")
                            prec["reads"].append({"model": model, "run": run, "seconds": round(time.monotonic() - t0, 2),
                                                  "tiers": [f"{t['tier_label']} = {t['price_gbp']:g} {t['currency']}" for t in kept],
                                                  "notes": res.notes[-2:],
                                                  "errors": [c["error"] for c in METER.calls[k:] if c.get("error")][:2]})
                    rec["pdfs"].append(prec)
                    print(f"   pdf {du[:80]}: " + "; ".join(f"{x['model']} {len(x['tiers'])}" for x in prec["reads"]))
            results.append(rec)
            (out / "round4.json").write_text(json.dumps({"generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()),
                                                         "total_seconds": round(time.monotonic() - t_all, 1),
                                                         "events": results, "calls": METER.calls}, indent=1, default=str))
        browser.close()
    return 0


def esp_check(a) -> int:
    """ESP 4328: Haiku's raw answer with today's instructions, and with one extra line (a ticket that includes a
    dinner is still a ticket). Report only."""
    from playwright.sync_api import sync_playwright
    from extractors import pricing_step as P
    from extractors.pricing_map import PricingMap
    rows, _ = _read_db([4328, 4330])
    base = P._AI_PROMPT
    extra = base.replace("- If the page shows no ticket prices",
                         "- A ticket whose price includes a dinner or lunch is still a ticket: list it.\n- If the page shows no ticket prices")
    out = []
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        pg = b.new_page()
        for cid, ev in rows.items():
            url = next((t.get("evidence_url") for t in ev["tiers"] if t.get("evidence_url")), None) or ev["source_url"]
            html = _render(pg, url)
            if not html:
                continue
            part = _window(html)
            for variant, prompt in (("today's instructions", base), ("plus the dinner line", extra)):
                P._AI_PROMPT = prompt
                for model in ("nvidia", "haiku"):
                    _use_model(model)
                    CURRENT.update(event=cid, model=model, run=1, step="esp")
                    raw = {}

                    def call(pr, raw=raw):
                        raw["t"] = P._ai_call(pr)
                        return raw["t"]
                    res = P.PriceRead(location="page", event={"conference_name": ev["conference_name"]})
                    kept = P._ai_tiers(part, PricingMap(location="page", ai=True, default_currency="EUR"), res, ai_call=call)
                    out.append({"id": cid, "variant": variant, "model": model, "raw_reply": (raw.get("t") or "")[:3000],
                                "kept": [f"{t['tier_label']} = {t['price_gbp']:g} {t['currency']}" for t in kept],
                                "notes": res.notes})
                    print(cid, variant, model, len(kept))
            P._AI_PROMPT = base
        b.close()
    (Path(a.out) / "esp_check.json").write_text(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        sys.exit(1)
