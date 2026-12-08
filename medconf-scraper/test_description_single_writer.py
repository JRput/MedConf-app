"""Only the description writer publishes a description (TICKET_DESCRIPTIONS owner update 3, 2026-12-06, item 2).

Extractors, the remediator, the community path and every tool store what they find as SOURCE TEXT (input); the only code that
writes `conferences.description` is database.publish_description (Brief F3 "one gate": database.py is the only module that writes
the conferences table; description_backup.py decides whether a text may be published and calls it - write_with_backup + restore),
and write_with_backup refuses a text
that does not positively describe the event (description_quality.describes_event).

  * a static scan (AST) of every non-test module under medconf-scraper fails on any other writer: a payload sent to
    table("conferences") by .update / .insert / .upsert (or a REST PATCH) that carries a `description` key, or an opaque
    payload (a parameter, a spread, a computed key) in a function that never pops / deletes / refuses "description". The scanner is tested against the shapes of the code it replaced, so it cannot go blind;
  * runtime tests: the scraper's insert / update send no description key, write_with_backup's gate, source-text storage;
  * the latest SQL migration that defines the community publish function (moderate_contribution) does not write
    conferences.description.

DESCRIPTION_WRITER_SCAN_EXTRA=<dir> adds one more directory to the tree scan (used to show the test red on the old code).
"""
import ast
import glob
import os
import re
import textwrap

import pytest

import description_backup
import description_store

ROOT = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(ROOT)
WRITER_MODULE = "database.py"                  # the one module that writes conferences ...
WRITER_FUNCTION = "publish_description"        # ... and the one function in it that may carry a description (description_backup calls it)
SKIP_DIRS = {".venv", "test_fixtures", "__pycache__", "node_modules", ".git", "reports"}
WRITE_METHODS = {"update", "insert", "upsert"}
REST_METHODS = {"patch", "post", "put"}


# ------------------------------------------------------------------------------------------------ the scanner

def _parents(tree):
    out = {}
    for n in ast.walk(tree):
        for c in ast.iter_child_nodes(n):
            out[c] = n
    return out


def _scope_of(node, parents, tree):
    while node in parents:
        node = parents[node]
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return node
    return tree


def _module_constants(tree):
    return {t.id: n.value.value for n in tree.body if isinstance(n, ast.Assign) and isinstance(n.value, ast.Constant)
            and isinstance(n.value.value, str) for t in n.targets if isinstance(t, ast.Name)}


def _is_conferences_chain(node, consts, bound):
    """node is (a method chain on) client.table("conferences"), or a name bound to such a chain in this scope."""
    while True:
        if isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Attribute) and f.attr == "table" and node.args:
                a = node.args[0]
                v = a.value if isinstance(a, ast.Constant) else consts.get(a.id) if isinstance(a, ast.Name) else None
                return v == "conferences"
            node = f
        elif isinstance(node, ast.Attribute):
            node = node.value
        elif isinstance(node, ast.Name):
            return node.id in bound
        else:
            return False


def _bound_tables(scope, consts):
    bound = set()
    for n in ast.walk(scope):
        if isinstance(n, ast.Assign) and _is_conferences_chain(n.value, consts, bound):
            bound.update(t.id for t in n.targets if isinstance(t, ast.Name))
    return bound


def _payload(expr, scope, seen=()):
    """(keys, opaque): the constant keys a payload expression can carry, and whether some of its content is unknown."""
    keys, opaque = set(), False
    if isinstance(expr, ast.Dict):
        for k in expr.keys:
            if isinstance(k, ast.Constant) and isinstance(k.value, str):
                keys.add(k.value)
            else:
                opaque = True                       # {**spread} or a computed key
    elif isinstance(expr, ast.Call) and isinstance(expr.func, ast.Name) and expr.func.id == "dict":
        for kw in expr.keywords:
            if kw.arg is None:
                opaque = True
            else:
                keys.add(kw.arg)
        for a in expr.args:
            k2, o2 = _payload(a, scope, seen)
            keys |= k2
            opaque |= o2
    elif isinstance(expr, ast.Name) and expr.id not in seen:
        name, seen = expr.id, seen + (expr.id,)
        if isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef)):
            a = scope.args
            if name in {x.arg for x in a.args + a.kwonlyargs + a.posonlyargs}:
                opaque = True
        assigned = False
        for n in ast.walk(scope):
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    if isinstance(t, ast.Name) and t.id == name:
                        assigned = True
                        k2, o2 = _payload(n.value, scope, seen)
                        keys |= k2
                        opaque |= o2
                    elif isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and t.value.id == name:
                        if isinstance(t.slice, ast.Constant) and isinstance(t.slice.value, str):
                            keys.add(t.slice.value)
                        else:
                            opaque = True
            elif isinstance(n, (ast.AugAssign, ast.AnnAssign)) and isinstance(n.target, ast.Name) and n.target.id == name:
                assigned = True
                opaque = True
            elif (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)
                  and n.func.value.id == name):
                if n.func.attr == "update":
                    for a2 in n.args:
                        k2, o2 = _payload(a2, scope, seen)
                        keys |= k2
                        opaque |= o2
                    keys |= {kw.arg for kw in n.keywords if kw.arg}
                    opaque |= any(kw.arg is None for kw in n.keywords)
                elif n.func.attr == "setdefault" and n.args:
                    if isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
                        keys.add(n.args[0].value)
                    else:
                        opaque = True
        if not assigned and not opaque:
            opaque = True                           # a global / import: unknown
    else:
        opaque = True
    return keys, opaque


def _guards_description(scope):
    """The function visibly keeps the description out of an opaque payload: pops it (data.pop("description")), deletes it, or
    refuses it (field == "description"). Merely mentioning the word ("description" in data) is not a guard."""
    def is_desc(n):
        return isinstance(n, ast.Constant) and n.value == "description"
    for n in ast.walk(scope):
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "pop"
                and n.args and is_desc(n.args[0])):
            return True
        if isinstance(n, ast.Delete) and any(isinstance(t, ast.Subscript) and is_desc(t.slice) for t in n.targets):
            return True
        if isinstance(n, ast.Compare) and any(isinstance(o, (ast.Eq, ast.NotEq)) for o in n.ops) \
                and any(is_desc(x) for x in [n.left, *n.comparators]):
            return True
    return False


def scan_source(src: str, label: str = "<src>"):
    """[(label, lineno, why)] for every write of conferences.description found in `src` (see the module docstring)."""
    tree = ast.parse(src)
    parents = _parents(tree)
    consts = _module_constants(tree)
    out = []
    for call in [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]:
        scope = _scope_of(call, parents, tree)
        attr = call.func.attr
        payload_expr = None
        if attr in WRITE_METHODS and call.args and _is_conferences_chain(call.func.value, consts, _bound_tables(scope, consts)):
            payload_expr = call.args[0]
        elif attr in REST_METHODS and "conferences" in ast.unparse(scope):
            payload_expr = next((kw.value for kw in call.keywords if kw.arg == "json"), None)
        if payload_expr is None:
            continue
        keys, opaque = _payload(payload_expr, scope)
        if "description" in keys:
            out.append((label, call.lineno, "payload carries a description key"))
        elif opaque and not _guards_description(scope):
            out.append((label, call.lineno, "opaque payload and the function never pops / deletes / refuses 'description'"))
    return sorted(set(out), key=lambda t: t[1])


def source_files(root=ROOT):
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            if f.endswith(".py") and not f.startswith("test_") and f != "conftest.py":
                out.append(os.path.join(dirpath, f))
    return sorted(out)


def scan_tree(extra=None):
    files = source_files(ROOT)
    if extra:
        files += source_files(extra)
    offenders = []
    for f in files:
        with open(f, encoding="utf-8") as fh:
            src = fh.read()
        if os.path.relpath(f, ROOT) == WRITER_MODULE:
            src = _without_function(src, WRITER_FUNCTION)      # every OTHER function of database.py is scanned like any module
        offenders += scan_source(src, os.path.relpath(f, ROOT) if f.startswith(ROOT) else f)
    return files, offenders


def _without_function(src: str, name: str) -> str:
    tree = ast.parse(src)
    tree.body = [n for n in tree.body if not (isinstance(n, ast.FunctionDef) and n.name == name)]
    return ast.unparse(tree)


# ------------------------------------------------------------------------------------------------ the tree test

def test_no_module_but_the_description_writer_writes_conferences_description():
    files, offenders = scan_tree(os.environ.get("DESCRIPTION_WRITER_SCAN_EXTRA"))
    assert len(files) > 150, "the scan found almost no modules (cwd-relative glob?)"
    assert offenders == [], "\n".join(f"{f}:{ln}  {why}" for f, ln, why in offenders)


def test_the_scanner_sees_the_real_writer():
    """publish_description is exempt from the tree scan; the scanner must still recognise its write (a blind scanner is useless)."""
    with open(os.path.join(ROOT, WRITER_MODULE), encoding="utf-8") as fh:
        found = scan_source(fh.read(), WRITER_MODULE)
    assert len(found) >= 1          # publish_description's update
    with open(os.path.join(ROOT, "description_backup.py"), encoding="utf-8") as fh:
        assert scan_source(fh.read(), "description_backup.py") == []      # the description writer no longer writes the table itself


# ------------------------------------------------------------------------------------------------ scanner self-tests
# The shapes below are the code the ticket replaced (verbatim or reduced), plus the clean shapes that must stay clean.

OLD_REPAIR_TOOL = '''
def apply(c, hits):
    for r in hits:
        res = (c.table("conferences").update({"description": None})
               .eq("id", r["id"]).eq("description", r["description"]).execute())
'''
OLD_INSERT = '''
def insert_conference(data):
    _drop_boilerplate_description(data, "x")
    data.update(_normalise_location(data, "conferences", "x"))
    response = supabase.table("conferences").insert(data).execute()
    return response.data[0]["id"]
'''
OLD_UPDATE = '''
def update_conference(conference_id, data):
    _drop_boilerplate_description(data, "x")
    data["updated_at"] = now()
    supabase.table("conferences").update(data).eq("id", conference_id).execute()
'''
NEW_INSERT = '''
def insert_conference(data):
    source_text = _source_text_of(data.pop("description", None), "x")
    response = supabase.table("conferences").insert(data).execute()
    return response.data[0]["id"]
'''


@pytest.mark.parametrize("src", [
    OLD_REPAIR_TOOL,
    OLD_INSERT,
    OLD_UPDATE,
    'def f(sb, d):\n    sb.table("conferences").update({"description": d, "city": None}).eq("id", 1).execute()\n',
    'def f(sb, d):\n    row = {"conference_name": "x", "description": d}\n    sb.table("conferences").insert(row).execute()\n',
    'def f(sb, d):\n    row = {"conference_name": "x"}\n    row["description"] = d\n    sb.table("conferences").upsert(row).execute()\n',
    'def f(sb, d):\n    row = dict(conference_name="x")\n    row.update(description=d)\n    sb.table("conferences").insert(row).execute()\n',
    'def f(sb, d):\n    row = dict(conference_name="x", description=d)\n    sb.table("conferences").insert(row).execute()\n',
    'def f(sb, d):\n    t = sb.table("conferences")\n    t.update({"description": d}).eq("id", 1).execute()\n',
    'TABLE = "conferences"\ndef f(sb, d):\n    sb.table(TABLE).update({"description": d}).execute()\n',
    'def f(sb, field, value):\n    sb.table("conferences").update({field: value}).eq("id", 1).execute()\n',
    'def f(sb, data):\n    if "description" in data:\n        log(data)\n    sb.table("conferences").update(data).execute()\n',
    'def f(sb, extra):\n    sb.table("conferences").update({**extra, "city": None}).execute()\n',
    'def f(client, url, d):\n    # a REST PATCH to /rest/v1/conferences\n    client.patch(url + "/rest/v1/conferences?id=eq.1", json={"description": d})\n',
])
def test_scanner_flags_the_old_writers(src):
    assert scan_source(src), src


@pytest.mark.parametrize("src", [
    NEW_INSERT,
    'def f(sb):\n    sb.table("conferences").update({"remediation_attempted_at": 1}).eq("id", 1).execute()\n',
    'def f(sb, d):\n    sb.table("event_page_text").upsert({"conference_id": 1, "source_text": d}).execute()\n',
    'def f(sb, d):\n    sb.table("description_backups").insert({"old_description": d, "new_description": d}).execute()\n',
    'def f(sb, q):\n    sb.table("conferences").update({"description_quality": q}).eq("id", 1).execute()\n',
    'def f(sb):\n    return sb.table("conferences").select("description").eq("id", 1).execute()\n',
    'def extract(d):\n    result = {"conference_name": "x", "description": d}\n    return result\n',
    'def f(sb, field, value):\n    if field == "description":\n        return False\n    sb.table("conferences").update({field: value}).eq("id", 1).execute()\n',
    'def f(client, url):\n    client.patch(url + "/rest/v1/conferences?id=eq.1", json={"specialty": "x"})\n',
    'def f(client, d):\n    client.post("https://api.example/v1/chat", json={"description": d})\n',
])
def test_scanner_leaves_clean_code_alone(src):
    assert scan_source(src) == [], src


def test_scanner_reports_line_numbers_and_reasons():
    got = scan_source(textwrap.dedent(OLD_REPAIR_TOOL))
    assert got and got[0][1] == 4 and "description key" in got[0][2]
    got = scan_source(textwrap.dedent(OLD_INSERT))
    assert got and "opaque payload" in got[0][2]


# ------------------------------------------------------------------------------------------------ runtime: scraper insert / update

class _Rec:
    """A minimal supabase stand-in that records writes (table, op, payload) and answers selects with nothing."""

    def __init__(self):
        self.writes = []

    def table(self, name):
        rec = self

        class Q:
            op = payload = None

            def select(self, *a, **k):
                self.op = "select"
                return self

            def insert(self, p):
                self.op, self.payload = "insert", p
                return self

            def update(self, p):
                self.op, self.payload = "update", p
                return self

            def eq(self, *a):
                return self

            def limit(self, *a):
                return self

            def execute(self):
                if self.op == "select":
                    return type("R", (), {"data": []})()
                rec.writes.append((name, self.op, self.payload))
                return type("R", (), {"data": [{"id": 11}]})()
        return Q()


def test_scraper_insert_and_update_send_no_description_and_save_it_as_source_text(monkeypatch):
    import database
    rec = _Rec()
    calls = []
    monkeypatch.setattr(database, "supabase", rec)
    monkeypatch.setattr(database, "_COUNTRY_COLUMN", {})
    monkeypatch.setattr(description_store, "save_source_text",
                        lambda client, cid, text, origin: calls.append((cid, text, origin)) or True)
    text = "A two day course on managing acute kidney injury for foundation doctors and nurses."
    new_id = database.insert_conference({"conference_name": "AKI course", "description": text})
    database.update_conference(7, {"description": text, "last_seen_at": "t"})
    writes = [w for w in rec.writes if w[0] == "conferences"]
    assert [w[1] for w in writes] == ["insert", "update"]
    assert all("description" not in w[2] for w in writes)
    assert calls == [(new_id, text, "extractor"), (7, text, "extractor")]


def test_remediator_patch_refuses_a_description():
    from remediator import runner
    rec = _Rec()
    assert runner._patch_row(rec, 3, "description", "Some found text.", expected=None) is False
    assert rec.writes == []


# ------------------------------------------------------------------------------------------------ runtime: write_with_backup gate

from test_description_backup import mk  # noqa: E402


class _Verdict:
    def __init__(self, ok, reason=None, detail=None):
        self.ok, self.reason, self.detail = ok, reason, detail


def _check(monkeypatch, ok=True, reason="menu", detail="nav text"):
    import description_quality
    seen = []

    def describes_event(text, row=None):
        seen.append((text, dict(row or {})))
        return _Verdict(ok, None if ok else reason, None if ok else detail)
    monkeypatch.setattr(description_quality, "describes_event", describes_event, raising=False)
    return seen


def _client():
    c = mk(desc="old text", q="too_thin")
    c.tables["conferences"][0].update(conference_name="AKI course", start_date="2027-03-01", end_date="2027-03-02",
                                      city="Leeds", venue_name="Hall", region="Yorkshire", country="United Kingdom", source_id=4)
    return c


def test_a_text_that_does_not_describe_the_event_is_refused_without_backup_or_write(monkeypatch, caplog):
    seen = _check(monkeypatch, ok=False, reason="login_prompt", detail="sign in")
    c = _client()
    with caplog.at_level("INFO", logger="description_backup"):
        assert not description_backup.write_with_backup(c, 1, old_text="old text", new_text="Log in to your account to continue.",
                                                        new_quality="rewritten", run_id="r", reason="x")
    assert c.tables["conferences"][0]["description"] == "old text"
    assert c.tables["description_backups"] == []
    assert [op for _t, op in c.log if op in ("insert", "update")] == []
    assert "login_prompt" in caplog.text and seen


def test_a_text_that_describes_the_event_is_written_with_a_backup(monkeypatch):
    _check(monkeypatch, ok=True)
    c = _client()
    assert description_backup.write_with_backup(c, 1, old_text="old text", new_text="A two day AKI course in Leeds.",
                                                new_quality="rewritten", run_id="r", reason="x")
    assert c.tables["conferences"][0]["description"] == "A two day AKI course in Leeds."
    assert len(c.tables["description_backups"]) == 1


def test_the_gate_gets_the_row_fields_it_needs_fetched_when_absent(monkeypatch):
    seen = _check(monkeypatch, ok=True)
    c = _client()
    description_backup.write_with_backup(c, 1, old_text="old text", new_text="A two day AKI course in Leeds.",
                                         new_quality="rewritten", run_id="r", reason="x")
    (text, row), = seen
    assert text == "A two day AKI course in Leeds."
    for k, v in (("conference_name", "AKI course"), ("start_date", "2027-03-01"), ("end_date", "2027-03-02"), ("city", "Leeds"),
                 ("venue_name", "Hall"), ("region", "Yorkshire"), ("country", "United Kingdom"), ("source_id", 4)):
        assert row[k] == v, k


def test_a_row_passed_by_the_caller_wins_over_the_stored_fields(monkeypatch):
    seen = _check(monkeypatch, ok=True)
    c = _client()
    description_backup.write_with_backup(c, 1, old_text="old text", new_text="A two day AKI course in Leeds.",
                                         new_quality="rewritten", run_id="r", reason="x",
                                         row={"conference_name": "Caller title", "city": "York"})
    (_text, row), = seen
    assert row["conference_name"] == "Caller title" and row["city"] == "York" and row["start_date"] == "2027-03-01"


def test_blanking_is_always_allowed_and_still_backed_up(monkeypatch):
    seen = _check(monkeypatch, ok=False)
    c = _client()
    assert description_backup.write_with_backup(c, 1, old_text="old text", new_text=None, new_quality="blanked",
                                                run_id="r", reason="no_source_text")
    assert c.tables["conferences"][0]["description"] is None
    assert len(c.tables["description_backups"]) == 1 and seen == []        # the check is not even asked


def test_an_unavailable_or_crashing_check_refuses_fail_closed(monkeypatch):
    import description_quality
    c = _client()
    monkeypatch.delattr(description_quality, "describes_event", raising=False)
    assert not description_backup.write_with_backup(c, 1, old_text="old text", new_text="Anything.", new_quality="rewritten",
                                                    run_id="r", reason="x")
    monkeypatch.setattr(description_quality, "describes_event", lambda *a, **k: 1 / 0, raising=False)
    assert not description_backup.write_with_backup(c, 1, old_text="old text", new_text="Anything.", new_quality="rewritten",
                                                    run_id="r", reason="x")
    assert c.tables["conferences"][0]["description"] == "old text" and c.tables["description_backups"] == []


def test_a_protected_row_is_refused_before_the_check(monkeypatch):
    seen = _check(monkeypatch, ok=True)
    c = mk(desc=None, q="blanked_wrong_info")
    assert not description_backup.write_with_backup(c, 1, old_text=None, new_text="A fresh brief text.", new_quality="rewritten",
                                                    run_id="r", reason="x")
    assert seen == []


def test_restore_puts_an_old_text_back_without_asking_the_check(monkeypatch):
    seen = _check(monkeypatch, ok=True)
    c = _client()
    description_backup.write_with_backup(c, 1, old_text="old text", new_text="A two day AKI course in Leeds.",
                                         new_quality="rewritten", run_id="r1", reason="x")
    asked = len(seen)
    _check(monkeypatch, ok=False)                      # from here the check refuses everything
    out = description_backup.restore(c, run_id="r1", dry_run=False)
    assert out["restored"] == 1 and c.tables["conferences"][0]["description"] == "old text" and asked == 1


# ------------------------------------------------------------------------------------------------ runtime: source text storage

def test_save_source_text_inserts_a_not_read_row_for_a_new_event():
    from test_description_store import FakeClient as StoreClient
    c = StoreClient()
    assert description_store.save_source_text(c, 5, "  A   practical\ncourse on AKI.  ", "extractor") is True
    row = c.rows[5]
    assert row["source_text"] == "A practical course on AKI." and row["source_text_from"] == "extractor"
    assert row["outcome"] == "not_read" and row["source_text_at"] and row["main_text"] is None


def test_save_source_text_keeps_the_outcome_main_text_and_decision_of_an_existing_row():
    from test_description_store import FakeClient as StoreClient
    stored = {"conference_id": 5, "outcome": "ok", "main_text": "MAIN", "fingerprint": "fp", "desc_outcome": "rewritten",
              "desc_fingerprint": "fp", "desc_attempts": 0}
    c = StoreClient({description_store.TABLE: {5: {**{k: None for k in description_store._FIELDS}, **stored}}})
    assert description_store.save_source_text(c, 5, "From the community.", "community")
    row = c.rows[5]
    assert row["source_text"] == "From the community." and row["source_text_from"] == "community"
    assert (row["outcome"], row["main_text"], row["fingerprint"], row["desc_outcome"]) == ("ok", "MAIN", "fp", "rewritten")


def test_save_source_text_skips_empty_text_and_an_unchanged_text():
    from test_description_store import FakeClient as StoreClient
    c = StoreClient()
    for empty in (None, "", "  \n "):
        assert description_store.save_source_text(c, 5, empty, "extractor") is False
    assert c.calls == []
    assert description_store.save_source_text(c, 5, "Same text.", "extractor")
    writes = len([x for x in c.calls if x[0] in ("insert", "update", "upsert")])
    assert description_store.save_source_text(c, 5, "Same   text.", "extractor")
    assert len([x for x in c.calls if x[0] in ("insert", "update", "upsert")]) == writes        # no second write


def test_save_source_text_never_raises():
    from test_description_store import FakeClient as StoreClient
    assert description_store.save_source_text(StoreClient(fail=True), 5, "Text.", "extractor") is False


def test_source_text_is_the_text_to_write_from_only_when_no_main_text_is_stored():
    sp = description_store.StoredPage(conference_id=1, url="https://x/", how="httpx", outcome="ok", main_text="PAGE",
                                      source_text="SOURCE", source_text_from="community")
    assert description_store.as_page_result(sp).text == "PAGE"
    sp.main_text = None
    pr = description_store.as_page_result(sp)
    assert (pr.outcome, pr.text, pr.how) == ("ok", "SOURCE", "stored:source_text")
    sp.source_text = "  "
    assert description_store.as_page_result(sp) is None


# ------------------------------------------------------------------------------------------------ the tools

def test_the_boilerplate_repair_tool_blanks_through_the_writer(monkeypatch):
    import sys
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import scan_duplicate_descriptions
    from tools import repair_boilerplate_descriptions as tool
    import description_boilerplate
    import supabase
    rows = [{"id": 3, "source_id": 1, "conference_name": "X",
             "description": "We use cookies to enhance your browsing experience. Lorem ipsum."}]
    monkeypatch.setattr(scan_duplicate_descriptions, "fetch_all", lambda: (rows, {1: "SOC"}))
    monkeypatch.setattr(description_boilerplate, "is_boilerplate", lambda t: True)
    monkeypatch.setattr(supabase, "create_client", lambda *a, **k: object())
    monkeypatch.setenv("SUPABASE_URL", "https://x.invalid")
    monkeypatch.setenv("SUPABASE_KEY", "k")
    calls = []
    monkeypatch.setattr(description_backup, "write_with_backup", lambda client, cid, **kw: calls.append((cid, kw)) or True)
    monkeypatch.setattr(sys, "argv", ["repair", "--apply"])
    assert tool.main() == 0
    (cid, kw), = calls
    assert cid == 3 and kw["new_text"] is None and kw["old_text"] == rows[0]["description"]
    assert kw["new_quality"] == "refused" and kw["reason"] == "boilerplate" and kw["run_id"].startswith("boilerplate-")


# ------------------------------------------------------------------------------------------------ SQL: the community publish path

def _latest_definition(name):
    pat = re.compile(rf"CREATE\s+OR\s+REPLACE\s+FUNCTION\s+public\.{name}\s*\(", re.I)
    files = sorted(f for f in glob.glob(os.path.join(REPO, "supabase", "migrations", "2*.sql"))
                   if not f.endswith("_rollback.sql") and pat.search(open(f, encoding="utf-8").read()))
    assert files, f"no migration defines {name}"
    return files[-1], open(files[-1], encoding="utf-8").read()


def test_the_latest_community_publish_function_does_not_write_conferences_description():
    path, sql = _latest_definition("moderate_contribution")
    sql_nc = re.sub(r"--[^\n]*", "", sql)                                  # comments do not count
    assert os.path.basename(path) >= "20261206000002", f"{os.path.basename(path)} still writes the description"
    inserts = re.findall(r"INSERT\s+INTO\s+(?:public\.)?conferences\s*\((.*?)\)\s*VALUES", sql_nc, re.S | re.I)
    assert inserts, "no INSERT INTO conferences found (the check would be blind)"
    for cols in inserts:
        assert "description" not in [c.strip() for c in cols.split(",")], "INSERT INTO conferences names description"
    updates = re.findall(r"UPDATE\s+(?:public\.)?conferences\s+SET(.*?)\bWHERE\b", sql_nc, re.S | re.I)
    assert updates, "no UPDATE conferences found (the check would be blind)"
    for sets in updates:
        assert not re.search(r"\bdescription\s*=", sets), "UPDATE conferences sets description"
    assert "source_text" in sql_nc and "'community'" in sql_nc


def test_the_schema_and_migration_files_carry_the_source_text_columns():
    mig = os.path.join(REPO, "supabase", "migrations")
    for f in ("20261206000002_event_page_text_source.sql", "20261206000002_rollback.sql", "20261206000002_checks.txt",
              "dry_run_20261206_source_text.sql"):
        assert os.path.exists(os.path.join(mig, f)), f
    schema = open(os.path.join(REPO, "supabase_schema.sql"), encoding="utf-8").read()
    up = open(os.path.join(mig, "20261206000002_event_page_text_source.sql"), encoding="utf-8").read()
    for col in ("source_text", "source_text_from", "source_text_at"):
        assert re.search(rf"^\s*{col}\s", schema, re.M), col
        assert re.search(rf"ADD COLUMN IF NOT EXISTS {col}\s", up), col
