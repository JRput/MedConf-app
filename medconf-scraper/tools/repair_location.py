"""Backfill the canonical location columns of live rows with location.normalise (UX Brief A 4.3).

Dry run (default): reads every live conferences row (+ course_sessions), runs the normaliser, writes
reports/ux/A/location_dryrun.md and changes NOTHING.

--apply: PATCH only the columns whose normalised value differs, each conditioned on the value that was
read (compare-and-swap: `col IS NULL` / `col = old`, HQ LESSON 83). A row edited since the read is
skipped and counted. `country` needs migration 20261204000002; --apply refuses to run without it.
Needs the foreman's go (Level 3): never run --apply from a ticket.

Run from medconf-scraper/:
    ./.venv/bin/python tools/repair_location.py                  # dry run + report
    ./.venv/bin/python tools/repair_location.py --apply          # write
    ./.venv/bin/python tools/repair_location.py --seed 7 --include-archived
"""
from __future__ import annotations

import argparse
import collections
import os
import random
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import location  # noqa: E402

REPO_ROOT = ROOT.parent
REPORT = REPO_ROOT / "reports" / "ux" / "A" / "location_dryrun.md"
PAGE = 1000
CONF_COLS = "id,source_id,conference_name,city,region,venue_name,event_format,event_type,archived"
SESS_COLS = "id,course_id,city,region,venue_name"
PLACE_FORMATS = ("in_person", "hybrid", None, "")
UK = "United Kingdom"
CONFLICT = ("region_conflict_venue", "country_conflict_venue", "country_conflict_city_vs_region")


def fetch_all(cl, table: str, cols: str, order: str = "id", **eq) -> list:
    rows, start = [], 0
    while True:
        q = cl.table(table).select(cols).order(order)
        for k, v in eq.items():
            q = q.eq(k, v)
        batch = q.range(start, start + PAGE - 1).execute().data or []
        rows += batch
        if len(batch) < PAGE:
            return rows
        start += PAGE


def has_country_column(cl, table: str) -> bool:
    try:
        cl.table(table).select("country").limit(1).execute()
        return True
    except Exception:  # noqa: BLE001
        return False


def plan(rows: list, title_key: str = "conference_name", include_country: bool = True) -> list:
    """[(row, patch, result)] for every row (patch may be empty)."""
    out = []
    for r in rows:
        patch, res = location.normalise_row(r, include_country=include_country, title_key=title_key)
        out.append((r, patch, res))
    return out


def _fmt_in_place(f) -> bool:
    return f in PLACE_FORMATS


def _after(r: dict, patch: dict) -> dict:
    a = dict(r)
    a.update(patch)
    return a


def _ws0(x) -> str:
    return " ".join(str(x or "").split())


def _esc(s) -> str:
    return str(s if s is not None else "").replace("|", "\\|").replace("\n", " ")[:90]


def build_report(planned: list, sources: dict, sess_planned: list, seed: int, day: str,
                 country_col_before: bool) -> str:
    """Pure: planned = plan(conferences); sources = {id: {source_name, society}}."""
    def soc(r):
        s = sources.get(r.get("source_id"), {})
        return s.get("society") or s.get("source_name") or f"source {r.get('source_id')}"

    n = len(planned)
    afters = [(r, _after(r, p), res, p) for r, p, res in planned]

    def stats(pick_before, pick_after):
        return {
            "no_region": (sum(1 for r, a, *_ in afters if not r.get("region")),
                          sum(1 for r, a, *_ in afters if not a.get("region"))),
            "online": (sum(1 for r, a, *_ in afters if r.get("event_format") == "online"),
                       sum(1 for r, a, *_ in afters if a.get("event_format") == "online")),
        }

    st = stats(None, None)
    place_rows = [(r, a) for r, a, *_ in afters if _fmt_in_place(a.get("event_format"))]
    place_before = [r for r, _a, *_ in afters if _fmt_in_place(r.get("event_format"))]
    nr_before_place = sum(1 for r in place_before if not r.get("region"))
    nr_after_place = sum(1 for r, a in place_rows if not a.get("region"))
    with_city = [(r, a) for r, a in place_rows if a.get("city")]
    no_country_with_city = [(r, a) for r, a in with_city if not a.get("country")]
    uk_place = [(r, a) for r, a in place_rows if a.get("country") == UK]
    uk_canon = [(r, a) for r, a in uk_place if a.get("region") in location.vocab()["uk_regions"]]
    uk_before = [r for r, _a in uk_place if (r.get("region") or "") in location.vocab()["uk_regions"]]
    reg_before = collections.Counter(r.get("region") or None for r, *_ in afters)
    reg_after = collections.Counter(a.get("region") or None for r, a, *_ in afters)
    canon = set(location.vocab()["uk_regions"]) | set(location.vocab()["us_states"])
    noncanon_after = {k: v for k, v in reg_after.items() if k and k not in canon}
    changed = [(r, a, res, p) for r, a, res, p in afters if p]
    fmt_changes = [(r, a, res) for r, a, res, p in changed if "event_format" in p]
    city_changes = [(r, a, res) for r, a, res, p in changed if "city" in p]
    venue_changes = [(r, a, res) for r, a, res, p in changed if "venue_name" in p]
    reason_counts = collections.Counter(x for *_, res, _p in changed for x in res.reasons)

    L = [f"# Location dry run {day}", "",
         "Generated by `medconf-scraper/tools/repair_location.py` (dry run: nothing written). "
         f"{n} live conference rows, {len(changed)} would change ({100*len(changed)/max(n,1):.1f}%).", ""]
    L += ["## Headline (A4.1 to A4.5)", "",
          "| Metric | Before | After |", "|---|---|---|",
          f"| Live rows | {n} | {n} |",
          f"| No region (all rows) | {st['no_region'][0]} | {st['no_region'][1]} |",
          f"| No region (in-person/hybrid/unset-format rows only) | {nr_before_place} | {nr_after_place} |",
          f"| Rows that GAIN a region | | {sum(1 for r, a, *_ in afters if not r.get('region') and a.get('region'))} |",
          f"| Rows whose region value is REMOVED (a country name or non-canonical text outside the UK/US; the value moves to `country`) | | "
          f"{sum(1 for r, a, *_ in afters if r.get('region') and not a.get('region'))} |",
          f"| Online events | {st['online'][0]} | {st['online'][1]} |",
          f"| In-person/hybrid/unset rows with a city and NO country (A4.1, target 0) | n/a | {len(no_country_with_city)} of {len(with_city)} |",
          f"| UK in-person/hybrid rows with a canonical UK region (A4.2, target >= 95 %) | {len(uk_before)} of {len(uk_place)} = {100*len(uk_before)/max(len(uk_place),1):.1f}% | "
          f"{len(uk_canon)} of {len(uk_place)} = {100*len(uk_canon)/max(len(uk_place),1):.1f}% |",
          f"| Distinct region values (A4.3) | {len([k for k in reg_before if k])} | {len([k for k in reg_after if k])} "
          f"({'only canonical' if not noncanon_after else 'NON-CANONICAL: ' + ', '.join(sorted(noncanon_after))}) |",
          f"| Format changes (A4.5) | | {len(fmt_changes)} |",
          f"| Cities cleaned / changed | | {len(city_changes)} |",
          f"| Venue names filled from the city field | | {len([1 for r, a, res in venue_changes if 'venue_from_city_field' in res.reasons and _ws0(r.get('venue_name')) != _ws0(a.get('venue_name'))])} |",
          f"| Whitespace-only venue cleanups | | {len([1 for r, a, res in venue_changes if _ws0(r.get('venue_name')) == _ws0(a.get('venue_name'))])} |",
          f"| Conflict rows (region kept, nothing derived) | | {len([1 for r, a, res, p in afters if any(c in res.reasons for c in ('region_conflict_venue', 'country_conflict_venue', 'country_conflict_city_vs_region'))])} |", ""]
    L += ["Reason codes (rows per code):", "",
          "| Code | Rows |", "|---|---|"] + [f"| {k} | {v} |" for k, v in reason_counts.most_common()] + [""]

    # ---- per society
    by = collections.defaultdict(lambda: {"events": 0, "nr_b": 0, "nr_a": 0, "nc_b": 0, "nc_a": 0, "on_b": 0, "on_a": 0})
    for r, a, *_ in afters:
        b = by[soc(r)]
        b["events"] += 1
        b["nr_b"] += not r.get("region")
        b["nr_a"] += not a.get("region")
        b["nc_b"] += not r.get("country") if country_col_before else 1
        b["nc_a"] += not a.get("country")
        b["on_b"] += r.get("event_format") == "online"
        b["on_a"] += a.get("event_format") == "online"
    L += ["## Per society (top 30 by events)", "",
          "| Society | Events | No region before | after | No country before | after | Online before | after |", "|---|---|---|---|---|---|---|---|"]
    tot = collections.Counter()
    for name, b in sorted(by.items(), key=lambda kv: -kv[1]["events"])[:30]:
        L.append(f"| {_esc(name)} | {b['events']} | {b['nr_b']} | {b['nr_a']} | {b['nc_b']} | {b['nc_a']} | {b['on_b']} | {b['on_a']} |")
    for b in by.values():
        tot.update(b)
    L.append(f"| **All {len(by)} societies** | {tot['events']} | {tot['nr_b']} | {tot['nr_a']} | {tot['nc_b']} | {tot['nc_a']} | {tot['on_b']} | {tot['on_a']} |")
    L += [""]

    # ---- format changes
    L += [f"## Every format change ({len(fmt_changes)})", "", "| id | source | title | before -> after | reason | city / venue |", "|---|---|---|---|---|---|"]
    for r, a, res in fmt_changes:
        why = ", ".join(x for x in res.reasons if x.startswith("format_"))
        L.append(f"| {r['id']} | {_esc(soc(r))} | {_esc(r.get('conference_name'))} | {r.get('event_format')} -> {a.get('event_format')} | {why} | "
                 f"{_esc(r.get('city'))} / {_esc(r.get('venue_name'))} |")
    L += [""]

    # ---- cities cleaned: unique transformations
    trans = collections.defaultdict(list)
    for r, a, res in city_changes:
        trans[(r.get("city"), a.get("city"), ", ".join(x for x in res.reasons if x.startswith("city_")))].append(r["id"])
    L += [f"## Every city cleaned ({len(city_changes)} rows, {len(trans)} distinct before -> after)", "",
          "| Before | After | Reason | Rows | Example ids |", "|---|---|---|---|---|"]
    for (b, a_, why), ids in sorted(trans.items(), key=lambda kv: (-len(kv[1]), str(kv[0][0]))):
        L.append(f"| {_esc(repr(b))} | {_esc(repr(a_))} | {why} | {len(ids)} | {', '.join(map(str, ids[:6]))} |")
    L += [""]
    def _ws(x):
        return " ".join(str(x or "").split())
    ws_only = [(r, a, res) for r, a, res in venue_changes if _ws(r.get("venue_name")) == _ws(a.get("venue_name"))]
    filled = [(r, a, res) for r, a, res in venue_changes
              if "venue_from_city_field" in res.reasons and _ws(r.get("venue_name")) != _ws(a.get("venue_name"))]
    other_v = [(r, a, res) for r, a, res in venue_changes
               if (r, a, res) not in ws_only and (r, a, res) not in filled and "venue_dict_string" not in res.reasons]
    vt = collections.Counter((_esc(r.get("city")), _esc(a.get("venue_name"))) for r, a, res in filled)
    L += [f"## Venue names filled from the city field ({len(filled)})", "", "| City field was | venue_name now | Rows |", "|---|---|---|"]
    L += [f"| {c} | {v} | {k} |" for (c, v), k in vt.most_common()] + [""]
    L += [f"## Whitespace-only venue cleanups ({len(ws_only)})", "",
          "Newlines / repeated spaces collapsed; the words are unchanged.", "",
          "| id | source | venue before | venue after |", "|---|---|---|---|"]
    L += [f"| {r['id']} | {_esc(soc(r))} | {_esc(repr(r.get('venue_name')))} | {_esc(repr(a.get('venue_name')))} |" for r, a, res in ws_only] + [""]
    if other_v:
        L += [f"## Other venue changes ({len(other_v)})", "", "| id | before | after | reasons |", "|---|---|---|---|"]
        L += [f"| {r['id']} | {_esc(repr(r.get('venue_name')))} | {_esc(repr(a.get('venue_name')))} | {', '.join(res.reasons)} |" for r, a, res in other_v] + [""]
    dicts = [(r, a, res) for r, a, res, p in afters if "venue_dict_string" in res.reasons]
    L += [f"## Venue is a JSON/dict string, nulled ({len(dicts)})", "", "| id | source | venue before |", "|---|---|---|"]
    L += [f"| {r['id']} | {_esc(soc(r))} | {_esc(repr(r.get('venue_name')))} |" for r, a, res in dicts] + [""]

    # ---- conflicts: the texts point at different places; nothing derived, the stored value is kept
    conflicts = [(r, a, res) for r, a, res, p in afters if any(c in res.reasons for c in CONFLICT)]
    L += [f"## Location conflicts: city / venue / region point at different places ({len(conflicts)})", "",
          "No region is derived for these rows and the stored region is kept (a bare country name moves to `country` only when "
          "both texts agree on it). `country` is set only when city and venue agree. Review by hand.", "",
          "| id | source | city | region before | venue (start) | region after | country after | reason |", "|---|---|---|---|---|---|---|---|"]
    for r, a, res in conflicts:
        L.append(f"| {r['id']} | {_esc(soc(r))} | {_esc(r.get('city'))} | {_esc(r.get('region'))} | {_esc(r.get('venue_name'))[:60]} | "
                 f"{_esc(a.get('region'))} | {_esc(a.get('country'))} | {', '.join(c for c in res.reasons if c in CONFLICT)} |")
    L += [""]

    removed = [(r, a, res) for r, a, res, p in afters if "region_noncanonical_removed_on_conflict" in res.reasons]
    L += [f"### Non-canonical region removed on conflict row (manual repair) ({len(removed)})", "",
          "The stored region was not one of the 12 UK regions or a US state, so it is written NULL; `country` is left as it is. "
          "The stored text is kept here so the signal is not lost.", "",
          "| id | source | city | stored region | venue (start) | country after |", "|---|---|---|---|---|---|"]
    L += [f"| {r['id']} | {_esc(soc(r))} | {_esc(r.get('city'))} | {_esc(repr(r.get('region')))} | {_esc(r.get('venue_name'))[:60]} | {_esc(a.get('country'))} |"
          for r, a, res in removed] + [""]

    # ---- region histograms
    L += ["## Region values", "", "| Value | Before | After |", "|---|---|---|"]
    for k in sorted(set(reg_before) | set(reg_after), key=lambda x: (-(reg_before.get(x, 0) + reg_after.get(x, 0)), str(x))):
        L.append(f"| {_esc(k) if k else '(none)'} | {reg_before.get(k, 0)} | {reg_after.get(k, 0)} |")
    L += [""]

    # ---- exceptions for A4.1 / A4.2 / T3b
    L += ["## Exceptions", "", f"### In-person/hybrid/unset rows with a city and no country ({len(no_country_with_city)})", "",
          "| Source | City | Region now | Rows | Reason |", "|---|---|---|---|---|"]
    ex = collections.Counter((soc(r), a.get("city"), a.get("region")) for r, a in no_country_with_city)
    for (s, c, g), k in ex.most_common(80):
        L.append(f"| {_esc(s)} | {_esc(c)} | {_esc(g)} | {k} | not in the gazetteer or ambiguous without a hint |")
    L += ["", f"### UK in-person/hybrid rows without a canonical region ({len(uk_place) - len(uk_canon)})", "",
          "| Source | Rows | Example city values |", "|---|---|---|"]
    uk_bad = collections.defaultdict(list)
    for r, a in uk_place:
        if a.get("region") not in location.vocab()["uk_regions"]:
            uk_bad[soc(r)].append(a.get("city"))
    for s, cs in sorted(uk_bad.items(), key=lambda kv: -len(kv[1])):
        L.append(f"| {_esc(s)} | {len(cs)} | {_esc(', '.join(sorted({str(c) for c in cs})[:6]))} |")
    nocity = collections.defaultdict(list)
    for r, a in place_rows:
        if not a.get("city") and not a.get("venue_name"):
            nocity[soc(r)].append(r["id"])
    nocity_v = collections.defaultdict(list)
    for r, a in place_rows:
        if not a.get("city") and a.get("venue_name"):
            nocity_v[soc(r)].append(r["id"])
    L += ["", "### In-person/hybrid/unset rows still without a city (ticket T3b input)", "",
          "| Source | No city, no venue | No city, venue present | Example ids (no venue) |", "|---|---|---|---|"]
    for s in sorted(set(nocity) | set(nocity_v), key=lambda x: -(len(nocity.get(x, [])) + len(nocity_v.get(x, [])))):
        L.append(f"| {_esc(s)} | {len(nocity.get(s, []))} | {len(nocity_v.get(s, []))} | {', '.join(map(str, nocity.get(s, [])[:5]))} |")
    L += [""]

    # ---- sessions (reported like conferences: headline, reasons, conflicts, seeded sample)
    s_after = [(r, _after(r, p), res, p) for r, p, res in sess_planned]
    s_changed = [x for x in s_after if x[3]]
    s_conf = [(r, a, res) for r, a, res, p in s_after if any(c in res.reasons for c in CONFLICT)]
    s_reasons = collections.Counter(x for *_, res, _p in s_changed for x in res.reasons)
    s_cols = collections.Counter(c for _r, p, _res in sess_planned for c in p)
    L += ["## Course sessions", "",
          "| Metric | Value |", "|---|---|",
          f"| Sessions read | {len(sess_planned)} |",
          f"| Sessions that would change | {len(s_changed)} ({100*len(s_changed)/max(len(sess_planned),1):.1f}%) |",
          f"| Columns written (rows per column) | {dict(s_cols)} |",
          f"| Sessions whose venue disagrees with the city (nothing derived, stored kept) | {len(s_conf)} |",
          f"| Sessions gaining a region | {sum(1 for r, a, *_ in s_after if not r.get('region') and a.get('region'))} |",
          f"| Sessions gaining a country | {sum(1 for r, a, *_ in s_after if not r.get('country') and a.get('country'))} |", "",
          "Session reason codes (rows per code):", "", "| Code | Sessions |", "|---|---|"]
    L += [f"| {k} | {v} |" for k, v in s_reasons.most_common()] + [""]
    L += [f"### Sessions whose venue disagrees with the city ({len(s_conf)})", "",
          "Same rule as the conference conflicts: no region is derived, the stored region is kept, `country` is set only when "
          "the texts agree. Review by hand.", "",
          "| id | course | city | region before | venue (start) | region after | country after | reason |", "|---|---|---|---|---|---|---|---|"]
    for r, a, res in s_conf:
        L.append(f"| {r['id']} | {r.get('course_id')} | {_esc(r.get('city'))} | {_esc(r.get('region'))} | {_esc(r.get('venue_name'))[:60]} | "
                 f"{_esc(a.get('region'))} | {_esc(a.get('country'))} | {', '.join(c for c in res.reasons if c in CONFLICT)} |")
    L += [""]
    srng = random.Random(seed)
    ssample = srng.sample(s_after, min(30, len(s_after)))
    L += [f"### Random sample of 30 sessions (seed {seed}; includes unchanged rows)", "",
          "| id | course | before (city / region / country / venue) | after (city / region / country / venue) | reasons |", "|---|---|---|---|---|"]
    for r, a, res, p in sorted(ssample, key=lambda x: str(x[0]["id"])):
        L.append(f"| {r['id']} | {r.get('course_id')} | "
                 f"{_esc(r.get('city'))} / {_esc(r.get('region'))} / {_esc(r.get('country'))} / {_esc(r.get('venue_name'))} | "
                 f"{_esc(a.get('city'))} / {_esc(a.get('region'))} / {_esc(a.get('country'))} / {_esc(a.get('venue_name'))} | "
                 f"{', '.join(res.reasons) or '(unchanged)'} |")
    L += [""]

    # ---- sample
    rng = random.Random(seed)
    sample = rng.sample(afters, min(50, len(afters)))
    L += [f"## Random sample of 50 rows (seed {seed}; includes unchanged rows)", "",
          "| id | source | title | before (city / region / venue / fmt) | after (city / region / country / venue / fmt) | reasons |", "|---|---|---|---|---|---|"]
    for r, a, res, p in sorted(sample, key=lambda x: x[0]["id"]):
        L.append(f"| {r['id']} | {_esc(soc(r))} | {_esc(r.get('conference_name'))} | "
                 f"{_esc(r.get('city'))} / {_esc(r.get('region'))} / {_esc(r.get('venue_name'))} / {r.get('event_format')} | "
                 f"{_esc(a.get('city'))} / {_esc(a.get('region'))} / {_esc(a.get('country'))} / {_esc(a.get('venue_name'))} / {a.get('event_format')} | "
                 f"{', '.join(res.reasons) or '(unchanged)'} |")
    return "\n".join(L) + "\n"


def _cas_patch(cl, table: str, row: dict, patch: dict) -> bool:
    """One UPDATE conditioned on every written column still holding the value that was read. The write goes through
    database.py (the one writer of conferences / course_sessions); `cl` is kept for the callers' signature."""
    import database          # lazy: importing it opens the Supabase client
    expected = {col: row.get(col) for col in patch}
    ctx = database.tool_context("repair_location", row.get("source_id") if table == "conferences" else None)
    if table == "conferences":
        return database.patch_conference(row["id"], dict(patch), expected=expected, ctx=ctx)
    return database.patch_course_session(row["id"], dict(patch), expected=expected, ctx=ctx)


def apply_plan(cl, table: str, planned: list, limit: int | None = None) -> dict:
    done = skipped = errors = 0
    for r, patch, _res in planned:
        if not patch:
            continue
        if limit is not None and done + skipped + errors >= limit:
            break
        try:
            if _cas_patch(cl, table, r, patch):
                done += 1
            else:
                skipped += 1
        except Exception as e:  # noqa: BLE001
            errors += 1
            print(f"  {table} id={r['id']}: {type(e).__name__}: {str(e)[:160]}")
    return {"written": done, "skipped_row_changed": skipped, "errors": errors}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--apply", action="store_true", help="write (compare-and-swap); default is a dry run")
    ap.add_argument("--seed", type=int, default=20261204)
    ap.add_argument("--include-archived", action="store_true")
    ap.add_argument("--limit", type=int, default=None, help="apply: stop after N rows")
    ap.add_argument("--report", default=str(REPORT))
    args = ap.parse_args()
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    from supabase import create_client
    url, key = os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY")
    if not url or not key:
        print("SUPABASE_URL / SUPABASE_KEY missing")
        return 2
    cl = create_client(url, key)
    conf_country = has_country_column(cl, "conferences")
    sess_country = has_country_column(cl, "course_sessions")
    cols = CONF_COLS + (",country" if conf_country else "")
    rows = fetch_all(cl, "conferences", cols) if args.include_archived else fetch_all(cl, "conferences", cols, archived=False)
    sessions = fetch_all(cl, "course_sessions", SESS_COLS + (",country" if sess_country else ""))
    sources = {s["id"]: s for s in fetch_all(cl, "scraper_sources", "id,source_name,society")}
    planned = plan(rows, include_country=True)
    sess_planned = plan(sessions, title_key="_none", include_country=True)
    if not args.apply:
        for _r, p, res in sess_planned:       # sessions carry no format column
            p.pop("event_format", None)
        text = build_report(planned, sources, sess_planned, args.seed, date.today().isoformat(), conf_country)
        out = Path(args.report)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"dry run: {len(rows)} rows, {sum(1 for _r, p, _x in planned if p)} would change; report -> {out}")
        return 0
    if not (conf_country and sess_country):
        print("refusing --apply: conferences.country / course_sessions.country missing (apply migration 20261204000002 first)")
        return 3
    for _r, p, _res in sess_planned:
        p.pop("event_format", None)
    print("conferences:", apply_plan(cl, "conferences", planned, args.limit))
    print("course_sessions:", apply_plan(cl, "course_sessions", sess_planned, args.limit))
    return 0


if __name__ == "__main__":
    sys.exit(main())
