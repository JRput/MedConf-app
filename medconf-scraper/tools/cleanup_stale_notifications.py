"""Delete specialty-alert notifications that advertise events which no longer exist.

Targets notifications of type 'new_in_specialty' with conference_ids IS NULL (rows written before
20261204000000) that are stale in one of two ways:
  * junk: the body names a known junk title ("Events Search and Views Navigation", the 2026-11-20 BOPA rows);
  * dead: the body names events (", "-separated, the "+ N more" tail ignored) and NONE of them matches
    a live (non-archived) conferences.conference_name. A row whose body names nothing is left alone.
Name matching is case- and whitespace-insensitive, exact after that (a renamed event counts as dead).

Dry-run (default): prints counts per user (user id only, never an email) and the total. Never writes.
--apply: deletes each target row compare-and-swap on created_at (a row whose created_at changed is skipped).

Run from medconf-scraper/:  ./.venv/bin/python tools/cleanup_stale_notifications.py [--apply]
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import quote

import httpx

ROOT = Path(__file__).resolve().parent.parent
PAGE = 1000
JUNK_TITLES = ("events search and views navigation",)
_MORE = re.compile(r"\s*\+\s*\d+\s+more\s*$", re.I)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip().lower()


def body_names(body: str, live_names: set[str] | None = None) -> list[str]:
    """Event names a baked alert body lists, normalised ('+ N more' tail dropped).

    The body joins names with ", ", so a name that itself holds a comma ("Update in Medicine, Surgery and Oncology")
    arrives split. With `live_names`, adjacent fragments are re-joined longest-first and a join that equals a live
    name is returned as ONE name, so a live event is never declared dead only because of its comma."""
    head = _MORE.sub("", body or "")
    frags = [f for f in (_norm(p) for p in head.split(", ")) if f]
    if not live_names:
        return frags
    out, i = [], 0
    while i < len(frags):
        for j in range(len(frags), i, -1):
            joined = ", ".join(frags[i:j])
            if joined in live_names:
                out.append(joined)
                i = j
                break
        else:
            out.append(frags[i])
            i += 1
    return out


def classify(body: str, live_names: set[str]) -> str | None:
    """'junk' | 'dead' | None (keep)."""
    low = _norm(body)
    if any(j in low for j in JUNK_TITLES):
        return "junk"
    names = body_names(body, live_names)
    if names and not any(n in live_names for n in names):
        return "dead"
    return None


def _env():
    from dotenv import load_dotenv
    load_dotenv(".env")
    url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_KEY")
    if not url or not key:
        sys.exit("SUPABASE_URL / SUPABASE_KEY missing (medconf-scraper/.env)")
    return url.rstrip("/"), {"apikey": key, "Authorization": f"Bearer {key}"}


def _paged(client, url, hdr, path):
    out, start = [], 0
    while True:
        r = client.get(f"{url}/rest/v1/{path}", headers={**hdr, "Range-Unit": "items", "Range": f"{start}-{start + PAGE - 1}"}, timeout=60)
        r.raise_for_status()
        rows = r.json()
        out.extend(rows)
        if len(rows) < PAGE:
            return out
        start += PAGE


def find_targets(client, url, hdr):
    base = "notifications?select=id,user_id,body,created_at&type=eq.new_in_specialty&order=id.asc"
    try:
        notes = _paged(client, url, hdr, base + "&conference_ids=is.null")
    except httpx.HTTPStatusError as e:
        if e.response.status_code != 400 or "conference_ids" not in e.response.text:
            raise
        # Migration 20261204000000 not applied yet: no row can have an id list, so every alert qualifies.
        print("note: notifications.conference_ids does not exist yet; treating every new_in_specialty row as having none")
        notes = _paged(client, url, hdr, base)
    live = _paged(client, url, hdr, "conferences?select=conference_name&archived=eq.false&order=id.asc")
    live_names = {_norm(c["conference_name"]) for c in live}
    targets = []
    for n in notes:
        why = classify(n.get("body") or "", live_names)
        if why:
            targets.append({**n, "why": why})
    return len(notes), len(live_names), targets


def apply_delete(client, url, hdr, row) -> bool:
    target = f"{url}/rest/v1/notifications?id=eq.{row['id']}&created_at=eq.{quote(row['created_at'], safe='')}"
    r = client.delete(target, headers={**hdr, "Prefer": "return=representation"}, timeout=60)
    r.raise_for_status()
    return bool(r.json())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="delete the target rows (default: dry run)")
    args = ap.parse_args(argv)
    url, hdr = _env()
    with httpx.Client() as client:
        scanned, live_n, targets = find_targets(client, url, hdr)
        per_user = Counter(t["user_id"] for t in targets)
        why = Counter(t["why"] for t in targets)
        print(f"scanned {scanned} new_in_specialty rows without conference_ids; {live_n} live event names")
        for uid, n in sorted(per_user.items(), key=lambda x: -x[1]):
            print(f"  user {uid}: {n}")
        print(f"TOTAL stale: {len(targets)} (junk {why['junk']}, dead {why['dead']}) across {len(per_user)} user(s)")
        for t in targets[:5]:
            print(f"  e.g. [{t['why']}] {(t.get('body') or '')[:110]}")
        if not args.apply:
            print("dry run: nothing deleted (use --apply)")
            return 0
        deleted = skipped = 0
        for t in targets:
            if apply_delete(client, url, hdr, t):
                deleted += 1
            else:
                skipped += 1
                print(f"notification {t['id']} changed since read, skipped")
        print(f"deleted {deleted}, skipped {skipped}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
