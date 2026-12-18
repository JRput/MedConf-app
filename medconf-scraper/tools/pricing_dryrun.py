#!/usr/bin/env python3
"""Pricing DRY RUN: test a pricing change on the live organiser pages, right now, without touching the live site.

    cd medconf-scraper && ./.venv/bin/python -m tools.pricing_dryrun --sources 3,28,25
        [--max-rows-per-source 40] [--limit-seconds-per-source 900] [--out reports/pricing_dryrun/<name>]

Run it on the branch that holds the change (or on main for "what tonight's run would do"). It runs the REAL nightly
scrape path for the named sources through tools.contract_preflight: real listing and event pages, the real readers, the
real save checks - with every database write intercepted (nothing is written, nothing is sent). Descriptions are not
rewritten (no AI description calls).

Output: <out>_pricing.md, a per-event sheet for people to read:
  - per source at the top: events read, events with a price before / after, prices added / removed, events whose price
    list would change, new events, events whose stored prices would be kept unconfirmed, and ANY other field the run would
    change (the rule is that a pricing change touches prices only);
  - one row per event whose price list would change: "MedConf now" and "after the change", with an empty "organiser page"
    column for the live check (better / same / worse against the organiser's own page).
The full preflight reports (<out>.md / .json / .jsonl) sit beside it.

A change goes live only when the sheet shows nothing worse.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent          # medconf-scraper/
REPO = ROOT.parent


def _git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:  # noqa: BLE001
        return "?"


def _gh_variable(name: str) -> str:
    """The GitHub repository variable the nightly workflow uses ('' when unset or gh is unavailable)."""
    try:
        got = subprocess.run(["gh", "variable", "get", name, "--repo", "JRput/MedConf-app"], capture_output=True,
                             text=True, timeout=20)
        return got.stdout.strip() if got.returncode == 0 else ""
    except Exception:  # noqa: BLE001
        return ""


def _price(t: Dict[str, Any]) -> str:
    p = t.get("price")
    try:
        amount = f"{float(p):,.2f}"
    except (TypeError, ValueError):
        amount = str(p)
    return f"{t.get('label') or '?'}: {t.get('currency') or ''} {amount}".strip()


def _cell(tiers: List[Dict[str, Any]]) -> str:
    if not tiers:
        return "(no price)"
    return "<br>".join(_price(t).replace("|", "/") for t in sorted(tiers, key=lambda t: str(t.get("label") or "")))


def _other_field_changes(src: Dict[str, Any]) -> Dict[str, int]:
    out = {}
    for field, cats in (src.get("fields") or {}).items():
        n = sum(int(v or 0) for k, v in (cats or {}).items() if k in ("set", "changed", "removed"))
        if n:
            out[field] = n
    return out


def _is_new(e: Dict[str, Any]) -> bool:
    """An event the run would insert (the recorder gives it a placeholder id, not a stored one)."""
    cid = e.get("conference_id")
    return not isinstance(cid, int) or cid <= 0


def render(result: Dict[str, Any], branch: str, commit: str) -> str:
    md = ["# Pricing dry run", "",
          f"Run {result.get('stamp')} on branch `{branch}` ({commit}). Read-only: nothing was written to MedConf.",
          f"Pricing switches used: new method saves for {os.environ.get('PRICING_MAP_SOURCES') or 'none'}; "
          f"compare only for {os.environ.get('PRICING_COMPARE_SOURCES') or 'none'}.", "",
          "Fill the last column of each event table after opening the organiser's page: **better**, **same** or "
          "**worse** than what MedConf shows now. The change goes live only if nothing is worse.", "",
          "| Source | Live events | Events read | With a price now | With a price on the branch | "
          "Events whose prices change | Prices added | Prices removed | New events (with a price) | "
          "Stored prices kept unconfirmed | Other fields changed |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    details: List[str] = []
    for src in result.get("sources") or []:
        name = f"{src.get('source_name') or ''} ({src.get('source_id')})"
        if src.get("error"):
            md.append(f"| {name} | error: {str(src['error'])[:80]} | | | | | | | | | |")
            continue
        t = src.get("tiers") or {}
        events = t.get("all") or []
        reads = (src.get("reads") or {}).get("rows_read", 0)
        new_events = (src.get("new_rows") or {}).get("count", 0)
        new_priced = sum(1 for e in events if _is_new(e) and e.get("after"))
        kept = (src.get("stored_tiers_kept_unconfirmed") or {}).get("conferences", 0)
        other = _other_field_changes(src)
        other_txt = ", ".join(f"{k} {v}" for k, v in sorted(other.items())) or "none"
        md.append(f"| {name} | {t.get('live_events', '?')} | {reads} | {t.get('priced_events_before', '?')} | "
                  f"{t.get('priced_events_after', '?')} | {len(events)} | {t.get('added_rows', 0)} | "
                  f"{t.get('removed_rows', 0)} | {new_events} ({new_priced}) | {kept} | {other_txt} |")
        if not events:
            continue
        details += ["", f"## {name}", "",
                    "| Event | MedConf now | After the change | Organiser page |", "|---|---|---|---|"]
        for e in events:
            title = str(e.get("title") or e.get("conference_id")).replace("|", "/")
            tag = " (new event)" if _is_new(e) else ""
            details.append(f"| {title}{tag} [{e.get('conference_id')}] | {_cell(e.get('before') or [])} | "
                           f"{_cell(e.get('after') or [])} | |")
    if not details:
        details = ["", "No event's price list would change."]
    return "\n".join(md + details) + "\n"


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--sources", help="comma-separated source ids, e.g. 3,28,25")
    ap.add_argument("--max-rows-per-source", type=int)
    ap.add_argument("--limit-seconds-per-source", type=float)
    ap.add_argument("--out", help="report path prefix (default reports/pricing_dryrun/dryrun_<stamp>)")
    ap.add_argument("--from-json", help="only build the sheet from an existing preflight .json (no run)")
    args = ap.parse_args(argv)
    if args.from_json:
        result = json.loads(Path(args.from_json).read_text())
        out = Path(args.out or str(Path(args.from_json).with_suffix("")) + "_pricing.md")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render(result, _git("rev-parse", "--abbrev-ref", "HEAD"), _git("rev-parse", "--short", "HEAD")))
        print(out.read_text())
        return 0

    if not args.sources:
        ap.error("--sources is required (or --from-json)")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    prefix = Path(args.out) if args.out else Path("reports/pricing_dryrun") / f"dryrun_{stamp}"
    if not prefix.is_absolute():
        prefix = REPO / prefix
    prefix.parent.mkdir(parents=True, exist_ok=True)

    # Mirror tonight's switches: the run must use the same pricing method per source as the nightly scrape
    for var in ("PRICING_MAP_SOURCES", "PRICING_COMPARE_SOURCES"):
        if var not in os.environ:
            os.environ[var] = _gh_variable(var)
        print(f"{var}={os.environ[var]!r}")

    from tools import contract_preflight
    pf_args = ["--sources", args.sources, "--no-descriptions", "--no-brake", "--out", str(prefix)]
    if args.max_rows_per_source:
        pf_args += ["--max-rows-per-source", str(args.max_rows_per_source)]
    if args.limit_seconds_per_source:
        pf_args += ["--limit-seconds-per-source", str(args.limit_seconds_per_source)]
    rc = contract_preflight.main(pf_args)
    if rc != 0:
        return rc
    result = json.loads(Path(f"{prefix}.json").read_text())
    out = Path(f"{prefix}_pricing.md")
    out.write_text(render(result, _git("rev-parse", "--abbrev-ref", "HEAD"), _git("rev-parse", "--short", "HEAD")))
    print("pricing sheet:", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
