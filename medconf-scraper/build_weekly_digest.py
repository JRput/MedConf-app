"""
build_weekly_digest.py

Builds the weekly MedConf digest (UX Brief C section 3.1) and queues it in
`email_outbox`. It NEVER sends: send_email_outbox.py does that.

Per candidate user (opted in via notification_preferences.email_digest, plus
every resolved tester in EMAIL_MODE=test):
  (a) new events in the user's specialty created in the last 7 days
      (specialty expansion via specialty_taxonomy; non-clinical events are
      excluded unless the user's own specialty is leadership-management);
  (b) abstract deadlines and earliest early-bird deadlines in the next 14 days,
      for the user's saved events plus their specialty's events;
  (c) saved events starting in the next 30 days (on-demand rows excluded:
      their start_date is an access deadline).
Abstract deadlines are taken from conferences.abstract_deadline whether or not
abstract_open is set (that column defaults to false; Level 2 decision, accepted).
A listed tester with no notification_preferences row gets a minimal {id} row
(DB defaults) so a token exists; a dry run writes nothing and uses a placeholder.
An empty digest is skipped and logged. period_key is the ISO week
(`YYYY-Www`, ISO year at year edges, e.g. 2026-12-28 -> 2026-W53,
2027-01-01 -> 2026-W53), so a second run in the same week queues nothing new.

EMAIL_MODE=off  -> prints "EMAIL_MODE=off - nothing built" and exits 0.
test/live       -> email_config.delivery_for() decides per user:
                   deliver -> upsert into email_outbox (ON CONFLICT DO NOTHING)
                   would_send -> print a "would send" line (short user id, no address,
                                 no subject, no event title: the run log is public)
                   none -> nothing.

Usage:
  python build_weekly_digest.py [--dry-run] [--only-user-id UUID]
--only-user-id takes a user UUID (Supabase dashboard, Authentication, Users), never an
address: an address passed through a workflow input would be printed in the public run log.
Anything that is not a UUID is rejected.

Previews: every run writes ONE digest preview to medconf-scraper/email-previews/digest-1.html,
rendered from a SYNTHETIC profile ("Sample Clinician": specialty Oncology, a fake token, a
handful of real upcoming public events as its saved events), never from a real user. The repository is
public, so the uploaded artifact must hold nothing about a real user.
"""

import argparse
import os
import sys
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from dotenv import load_dotenv

import email_templates
from specialty_taxonomy import TaxonomyLoadError, canonical_parent, parent_label, raw_values_for_profile_specialty

try:  # contract module (C-send, written in parallel); tests patch this name
    import email_config
except ImportError:  # pragma: no cover
    email_config = None

PAGE = 1000  # PostgREST caps a response at 1000 rows
NEW_DAYS, DEADLINE_DAYS, START_DAYS = 7, 14, 30
MAX_NEW_SHOWN = 10
MAX_SECTION = 10  # deadlines / starting-soon items shown; the rest become an "and N more" link
NON_CLINICAL_SPECIALTY = "leadership-management"
PLACEHOLDER_TOKEN = "00000000-0000-0000-0000-000000000000"  # dry run for a tester with no prefs row, and the synthetic preview
SAMPLE_SPECIALTY = "Oncology"  # the synthetic preview profile ("Sample Clinician", no name is ever rendered)
SAMPLE_SAVED = 3  # saved events in the synthetic profile
CONF_COLS = "id, conference_name, specialty, event_type, start_date, city, is_non_clinical, is_on_demand"


def _supabase():
    from supabase import create_client
    load_dotenv()
    return create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])  # service role


def short_id(uid) -> str:
    """First 8 characters of a user id plus an ellipsis: enough to follow a log, not to identify."""
    return f"{str(uid)[:8]}\u2026"


def parse_user_id(value) -> str:
    """Canonical lower-case UUID, or ValueError for anything else (an address is rejected)."""
    try:
        return str(uuid.UUID(str(value).strip()))
    except (ValueError, AttributeError, TypeError):
        raise ValueError("user id must be a UUID (Supabase dashboard, Authentication, Users)") from None


def _chunks(seq, n=200):
    seq = list(seq)
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def _paged(q):
    """Run a select page by page (ordered by id) until a short page."""
    out, a = [], 0
    while True:
        chunk = q().order("id").range(a, a + PAGE - 1).execute().data or []
        out.extend(chunk)
        if len(chunk) < PAGE:
            return out
        a += PAGE


def _in_paged(sb, table, cols, col, ids, extra=None):
    out = []
    for ch in _chunks(ids):
        def q(ch=ch):
            b = sb.table(table).select(cols).in_(col, ch)
            return extra(b) if extra else b
        out.extend(_paged(q))
    return out


def _d(v) -> Optional[date]:
    if not v:
        return None
    if isinstance(v, date):
        return v
    try:
        return datetime.strptime(str(v)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def iso_week_key(d: date) -> str:
    iso = d.isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"


def _wants_non_clinical(specialty: str) -> bool:
    try:
        return (canonical_parent(specialty) or specialty).strip().lower() == NON_CLINICAL_SPECIALTY
    except TaxonomyLoadError:
        return specialty.strip().lower() == NON_CLINICAL_SPECIALTY


class Matcher:
    """Does a conference belong to a user's specialty (and may a non-clinical one show)?"""

    def __init__(self, specialty: Optional[str]):
        self.specialty = (specialty or "").strip()
        self.active = bool(self.specialty) and self.specialty.lower() != "other"
        self.raw = set()
        self.label = None
        self.slug = None
        if self.active:
            try:
                self.raw = set(raw_values_for_profile_specialty(self.specialty))
                self.label = parent_label(self.specialty)
                self.slug = canonical_parent(self.specialty)
            except TaxonomyLoadError:
                pass
            self.label = self.label or self.specialty
            self.wants_nc = _wants_non_clinical(self.specialty)
        else:
            self.wants_nc = False

    def __call__(self, conf: dict) -> bool:
        if not self.active:
            return False
        if conf.get("is_non_clinical") and not self.wants_nc:
            return False
        sp = conf.get("specialty") or ""
        if self.raw:
            return sp in self.raw
        return sp.strip().lower() == self.specialty.lower()  # unmapped value: literal match


def load_week(sb, today: date) -> dict:
    """The date-bounded event sets every user is selected from (read once)."""
    since = (datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc) - timedelta(days=NEW_DAYS)).isoformat()
    t0, t14, t30 = today.isoformat(), (today + timedelta(days=DEADLINE_DAYS)).isoformat(), (today + timedelta(days=START_DAYS)).isoformat()
    confs: dict = {}

    def add(rows):
        for r in rows:
            confs.setdefault(r["id"], r)

    new = _paged(lambda: sb.table("conferences").select(CONF_COLS + ", created_at")
                 .eq("archived", False).gte("created_at", since))
    add(new)
    abstracts = _paged(lambda: sb.table("conferences").select(CONF_COLS + ", abstract_deadline")
                       .eq("archived", False).gte("abstract_deadline", t0).lte("abstract_deadline", t14))
    add(abstracts)
    starts = _paged(lambda: sb.table("conferences").select(CONF_COLS)
                    .eq("archived", False).gte("start_date", t0).lte("start_date", t30))
    add(starts)

    eb: dict = {}  # conference id -> earliest early-bird deadline in the window
    for t in _paged(lambda: sb.table("pricing_tiers").select("id, conference_id, early_bird_deadline")
                    .eq("is_early_bird", True).gte("early_bird_deadline", t0).lte("early_bird_deadline", t14)):
        dl = _d(t.get("early_bird_deadline"))
        if dl and (t["conference_id"] not in eb or dl < eb[t["conference_id"]]):
            eb[t["conference_id"]] = dl

    sess: dict = {}  # course id -> earliest session start in the 30-day window
    for s in _paged(lambda: sb.table("course_sessions").select("id, course_id, start_date")
                    .gte("start_date", t0).lte("start_date", t30)):
        dl = _d(s.get("start_date"))
        if dl and (s["course_id"] not in sess or dl < sess[s["course_id"]]):
            sess[s["course_id"]] = dl

    missing = [i for i in set(eb) | set(sess) if i not in confs]
    if missing:
        add(_in_paged(sb, "conferences", CONF_COLS, "id", missing, lambda b: b.eq("archived", False)))

    start_dates: dict = {}  # id -> date it starts inside the window
    for c in starts:
        if c.get("is_on_demand"):
            continue
        d = _d(c.get("start_date"))
        if d:
            start_dates[c["id"]] = d
    for cid, d in sess.items():
        if cid in confs and not confs[cid].get("is_on_demand"):
            start_dates[cid] = min(d, start_dates.get(cid, d))

    return {
        "confs": confs,
        "new": sorted(new, key=lambda c: (str(c.get("created_at") or ""), c["id"]), reverse=True),
        "abstract": {c["id"]: _d(c["abstract_deadline"]) for c in abstracts if _d(c.get("abstract_deadline"))},
        "early_bird": {i: d for i, d in eb.items() if i in confs},
        "start": {i: d for i, d in start_dates.items() if i in confs},
    }


def _norm_title(name) -> str:
    return " ".join(str(name or "").split()).casefold()


def _dedupe(items: list, key) -> list:
    """Keep the first of each key; callers sort so the first is the soonest / saved one."""
    seen, out = set(), []
    for it in items:
        k = key(it)
        if k not in seen:
            seen.add(k)
            out.append(it)
    return out


def select_for_user(week: dict, matcher: Matcher, saved: set) -> dict:
    """Per-user selection. Sections are de-duplicated by title (a deadline by title and kind, so one
    event's abstract and early-bird dates both stay) and capped at MAX_SECTION; the *_total counts are
    the full de-duplicated numbers and drive the subject and the "and N more" links."""
    confs = week["confs"]
    new = _dedupe([c for c in week["new"] if matcher(c)], lambda c: _norm_title(c["conference_name"]))
    dls = []
    for kind, src in (("abstract", week["abstract"]), ("early_bird", week["early_bird"])):
        for cid, d in src.items():
            if cid in saved or matcher(confs[cid]):
                dls.append({"id": cid, "name": confs[cid]["conference_name"], "kind": kind, "date": d,
                            "saved": cid in saved})
    dls.sort(key=lambda x: (x["date"], not x["saved"], _norm_title(x["name"]), x["kind"], str(x["id"])))
    dls = _dedupe(dls, lambda x: (_norm_title(x["name"]), x["kind"]))
    starting = sorted(
        ({"id": cid, "name": confs[cid]["conference_name"], "date": d, "city": confs[cid].get("city")}
         for cid, d in week["start"].items() if cid in saved),
        key=lambda x: (x["date"], _norm_title(x["name"]), str(x["id"])))
    starting = _dedupe(starting, lambda x: _norm_title(x["name"]))
    return {
        "new_total": len(new),
        "new_events": [{"id": c["id"], "name": c["conference_name"], "start_date": c.get("start_date"),
                        "city": c.get("city"), "event_type": c.get("event_type")} for c in new[:MAX_NEW_SHOWN]],
        "deadlines_total": len(dls),
        "deadlines": dls[:MAX_SECTION],
        "starting_total": len(starting),
        "starting": starting[:MAX_SECTION],
    }


def synthetic_digest_ctx(week: dict, today: date) -> dict:
    """The digest context for the SAMPLE profile: specialty Oncology, a fake token and a handful
    of real upcoming public events as its saved events. No real user's row is read."""
    m = Matcher(SAMPLE_SPECIALTY)
    upcoming = [i for i, _ in sorted(week["start"].items(), key=lambda kv: (kv[1], str(kv[0])))]
    saved = set(upcoming[:SAMPLE_SAVED])
    sel = select_for_user(week, m, saved)
    if not (sel["new_total"] or sel["deadlines_total"] or sel["starting_total"]):  # quiet week: show some public events
        pool = sorted(week["confs"].values(), key=lambda c: (str(c.get("start_date") or ""), str(c["id"])))[:SAMPLE_SAVED]
        sel["new_events"] = [{"id": c["id"], "name": c["conference_name"], "start_date": c.get("start_date"),
                              "city": c.get("city"), "event_type": c.get("event_type")} for c in pool]
        sel["new_total"] = len(pool)
    return dict(sel, token=PLACEHOLDER_TOKEN, specialty_label=m.label, specialty_slug=m.slug,
                week_key=iso_week_key(today))


def write_synthetic_preview(week: dict, today: date, preview_dir: Optional[str] = None) -> Optional[str]:
    """One preview, from the synthetic profile only. Returns the path (None when there is nothing to show)."""
    ctx = synthetic_digest_ctx(week, today)
    if not (ctx["new_total"] or ctx["deadlines"] or ctx["starting"]):
        return None
    _subject, html, _text = email_templates.render_digest(ctx)
    return email_templates.write_preview("digest", 1, html, preview_dir)


def build_digests(sb, settings, today: Optional[date] = None, dry_run: bool = False,
                  only_user_id: Optional[str] = None, preview_dir: Optional[str] = None) -> dict:
    today = today or datetime.now(timezone.utc).date()
    period = iso_week_key(today)
    out = {"candidates": 0, "queued": 0, "would_send": 0, "skipped_empty": 0, "already_queued": 0,
           "no_delivery": 0, "no_prefs": 0, "testers_without_account": 0, "errors": 0}

    testers: dict = {}
    if getattr(settings, "mode", "off") == "test":
        testers, unmatched = email_config.resolve_testers(sb, settings)
        out["testers_without_account"] = int(unmatched or 0)
        if unmatched:
            print(f"{unmatched} listed test recipient(s) have no MedConf account; skipped.")

    prefs = {p["id"]: p for p in _paged(lambda: sb.table("notification_preferences")
                                        .select("id, email_digest, email_token").eq("email_digest", True))}
    missing = [u for u in testers if u not in prefs]
    for p in _in_paged(sb, "notification_preferences", "id, email_digest, email_token", "id", missing):
        prefs[p["id"]] = p

    candidates = list(dict.fromkeys(list(prefs.keys()) + list(testers)))
    if only_user_id:
        uid = parse_user_id(only_user_id)
        if uid not in prefs:
            for p in _in_paged(sb, "notification_preferences", "id, email_digest, email_token", "id", [uid]):
                prefs[p["id"]] = p
        candidates = [uid]
    # A listed tester who never opened Settings has no preferences row (hence no token):
    # create a minimal row (DB defaults switch the emails on, as for every user, and generate the token).
    cand = []
    for u in candidates:
        if not prefs.get(u) and u in testers:
            if dry_run:
                prefs[u] = {"id": u, "email_digest": False, "email_token": PLACEHOLDER_TOKEN}
                print(f"user {short_id(u)}: tester has no preferences row; dry run renders with a placeholder token.")
            else:
                try:
                    sb.table("notification_preferences").upsert({"id": u}, on_conflict="id", ignore_duplicates=True).execute()
                    for p in _in_paged(sb, "notification_preferences", "id, email_digest, email_token", "id", [u]):
                        prefs[p["id"]] = p
                    print(f"user {short_id(u)}: created minimal notification_preferences row for a tester.")
                except Exception as e:
                    print(f"user {short_id(u)}: could not create preferences row ({type(e).__name__})")
        if not prefs.get(u) or not prefs[u].get("email_token"):
            out["no_prefs"] += 1
            print(f"user {short_id(u)}: no notification_preferences row / token; skipped.")
        else:
            cand.append(u)
    out["candidates"] = len(cand)
    week = load_week(sb, today)
    try:  # a preview failure must never stop the build
        write_synthetic_preview(week, today, preview_dir)
    except Exception as e:  # noqa: BLE001 - type only
        print(f"preview not written ({type(e).__name__})")
    if not cand:
        print("No digest candidates.")
        return out

    profiles = {p["id"]: p for p in _in_paged(sb, "user_profiles", "id, specialty", "id", cand)}
    saved: dict = {}
    for r in _in_paged(sb, "saved_conferences", "id, user_id, conference_id", "user_id", cand):
        saved.setdefault(r["user_id"], set()).add(r["conference_id"])
    already = {r["user_id"] for r in _paged(lambda: sb.table("email_outbox").select("id, user_id")
                                             .eq("kind", "digest").eq("period_key", period))}

    for uid in cand:
        pr = prefs[uid]
        if uid in already:
            out["already_queued"] += 1
            print(f"user {short_id(uid)}: digest {period} already queued; skipped.")
            continue
        delivery = email_config.delivery_for(settings, uid, testers, opted_in=bool(pr.get("email_digest")))
        if delivery == "none":
            out["no_delivery"] += 1
            continue
        m = Matcher((profiles.get(uid) or {}).get("specialty"))
        sel = select_for_user(week, m, saved.get(uid, set()))
        if not (sel["new_total"] or sel["deadlines_total"] or sel["starting_total"]):
            out["skipped_empty"] += 1
            print(f"empty digest skipped (user {short_id(uid)})")
            continue
        ctx = dict(sel, token=pr["email_token"], specialty_label=m.label, specialty_slug=m.slug, week_key=period)
        subject, html, text = email_templates.render_digest(ctx)
        if delivery == "would_send":
            out["would_send"] += 1
            print(f"would send: digest for user {short_id(uid)}")
            continue
        if dry_run:
            out["queued"] += 1
            print(f"[dry-run] would queue: digest for user {short_id(uid)}")
            continue
        row = {
            "user_id": uid, "kind": "digest", "period_key": period, "subject": subject,
            "payload": {"html": html, "text": text,
                        "unsubscribe_url": email_templates.unsubscribe_urls(
                            str(settings.base_url).rstrip("/"), pr["email_token"], "digest")["post"]},
            "mode": settings.mode, "status": "queued",
        }
        try:
            sb.table("email_outbox").upsert(row, on_conflict="user_id,kind,period_key", ignore_duplicates=True).execute()
            out["queued"] += 1
            print(f"queued: digest for user {short_id(uid)} ({period})")
        except Exception as e:
            out["errors"] += 1
            print(f"user {short_id(uid)}: queue failed ({type(e).__name__})")
    print(f"Digest summary {period}: {out}")
    return out


def _uuid_arg(value: str) -> str:
    try:
        return parse_user_id(value)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None


def _parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="queue nothing; still write the HTML previews")
    ap.add_argument("--only-user-id", metavar="UUID", type=_uuid_arg,
                    help="build only for this user id (a UUID, never an address)")
    return ap.parse_args(argv)


def main(argv=None) -> int:
    args = _parse_args(argv)
    settings = email_config.get_settings()
    if settings.mode == "off":
        print("EMAIL_MODE=off — nothing built")
        return 0
    email_config.assert_mode_safe(settings)
    sb = _supabase()
    res = build_digests(sb, settings, dry_run=args.dry_run, only_user_id=args.only_user_id)
    return 1 if res["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
