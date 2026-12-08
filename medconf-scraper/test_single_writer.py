"""ONE GATE for every write (Brief F3 "One gate for every write"; MISSION_BOARD_DATA_ACCURACY.md design 3).

database.py is the only module that writes `conferences`, `pricing_tiers` and `course_sessions`. This static (AST) scan of every
non-test module under medconf-scraper fails on any other module that

  * calls `.table("conferences" | "pricing_tiers" | "course_sessions")` and then insert / update / upsert / delete - on the
    chain itself, on a variable the chain was bound to, through a module constant (`TABLE = "conferences"`), or through a
    function parameter that a call site fills with one of the three names (`_cas_patch(cl, table, ...)` called with "conferences");
    a table name it cannot resolve, in a function that also names one of the three tables, counts too;
  * calls the tier RPCs `remediator_insert_tiers_if_empty` / `remediator_replace_tiers_if_zero_or_generic` (by name, constant or
    conditional expression);
  * writes through the REST API: a module that names `rest/v1/<protected table>` and calls .patch / .post / .put / .delete.

Test files are not scanned. database.py (the gate) and quarantine.py (writes only `data_quarantine`) are exempt.

PENDING_REMEDIATOR: remediator/runner.py still writes the tables directly until the remediator ticket (T4c) switches its callers to
database.remediator_patch / remediator_insert_tiers / remediator_replace_tiers. Those known offenders - and only those - are
allow-listed here, REPORTED as a warning on every run, and an allow-list entry that no longer offends FAILS the test, so the
foreman deletes the constant when T4c is merged.

SINGLE_WRITER_SCAN_EXTRA=<dir> adds one more directory to the scan (used to show the test red on the pre-change tools).
"""
import ast
import os
import re
import warnings

import pytest

ROOT = os.path.dirname(os.path.abspath(__file__))
GATE_MODULES = {"database.py", "quarantine.py"}
SKIP_DIRS = {".venv", "test_fixtures", "__pycache__", "node_modules", ".git", "reports"}
PROTECTED = frozenset({"conferences", "pricing_tiers", "course_sessions"})
WRITE_METHODS = frozenset({"insert", "update", "upsert", "delete"})
TIER_RPCS = frozenset({"remediator_insert_tiers_if_empty", "remediator_replace_tiers_if_zero_or_generic"})
REST_WRITE_METHODS = frozenset({"patch", "post", "put", "delete", "request"})
REST_RX = re.compile(r"rest/v1/(?:conferences|pricing_tiers|course_sessions)\b")

# Known remediator offenders, allow-listed until the remediator ticket (T4c) has merged; the foreman deletes this constant
# (and the two allow-list tests) after the merge. Paths relative to medconf-scraper/.
# 2026-12-08 23:30: remediator/runner.py in this worktree already writes through database.remediator_* (T4c landed there), so no
# entry is needed any more; the mechanism stays (an entry that no longer offends fails the test) until the foreman removes it.
PENDING_REMEDIATOR = ()


# ------------------------------------------------------------------------------------------------ scanner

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


def _const_strings(node, consts):
    """Every string a (conditional) expression can evaluate to, through module constants."""
    out = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            out.add(n.value)
        elif isinstance(n, ast.Name) and n.id in consts:
            out.add(consts[n.id])
    return out


def _enclosing_function(node, parents):
    while node in parents:
        node = parents[node]
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return node
    return None


def _call_sites_pass(tree, parents, func_name, index, consts, depth=3):
    """True when some call `func_name(...)` passes a protected table name at positional `index` - as a literal / module
    constant, or (up to `depth` calls up) as a parameter that its own callers fill with one."""
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, (ast.Name, ast.Attribute)):
            nm = n.func.id if isinstance(n.func, ast.Name) else n.func.attr
            if nm != func_name or len(n.args) <= index:
                continue
            arg = n.args[index]
            if _const_strings(arg, consts) & PROTECTED:
                return True
            fn = _enclosing_function(n, parents)
            if depth and fn is not None and isinstance(arg, ast.Name):
                params = [a.arg for a in fn.args.posonlyargs + fn.args.args]
                if arg.id in params and _call_sites_pass(tree, parents, fn.name, params.index(arg.id), consts, depth - 1):
                    return True
    return False


def _table_call_verdict(call, consts, scope, tree, parents):
    """'protected' | 'unknown' | None for a `.table(<arg>)` call."""
    arg = call.args[0]
    vals = _const_strings(arg, consts)
    if vals & PROTECTED:
        return "protected"
    if isinstance(arg, ast.Constant) or (isinstance(arg, ast.Name) and arg.id in consts):
        return None                                         # another table (a literal, or a module constant that is not protected)
    if isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef)):
        params = [a.arg for a in scope.args.posonlyargs + scope.args.args]
        if isinstance(arg, ast.Name) and arg.id in params and _call_sites_pass(tree, parents, scope.name, params.index(arg.id), consts):
            return "protected"
        if _const_strings(scope, consts) & PROTECTED:
            return "unknown"                                # a computed name in a function that names a protected table
    return None


def _chain(call, parents):
    """(methods called on the result, outermost node of the chain)."""
    methods, cur = [], call
    while True:
        p = parents.get(cur)
        if isinstance(p, ast.Attribute) and p.value is cur:
            pp = parents.get(p)
            if isinstance(pp, ast.Call) and pp.func is p:
                methods.append(p.attr)
                cur = pp
                continue
        return methods, cur


def _root_name(node):
    while True:
        if isinstance(node, ast.Call):
            node = node.func
        elif isinstance(node, ast.Attribute):
            node = node.value
        else:
            return node.id if isinstance(node, ast.Name) else None


def scan_source(src: str, label: str = "<src>"):
    """[(label, lineno, why)] for every write path to a protected table found in `src`."""
    tree = ast.parse(src)
    parents = _parents(tree)
    consts = _module_constants(tree)
    out = []
    # chains bound to a name, per scope: name -> True
    bound = {}
    table_calls = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "table" and n.args:
            scope = _scope_of(n, parents, tree)
            verdict = _table_call_verdict(n, consts, scope, tree, parents)
            if verdict:
                methods, top = _chain(n, parents)
                table_calls.append((n, verdict, methods, top, scope))
                p = parents.get(top)
                if isinstance(p, ast.Assign):
                    for t in p.targets:
                        if isinstance(t, ast.Name):
                            bound.setdefault(id(scope), {})[t.id] = (verdict, n.lineno)
    for n, verdict, methods, _top, _scope in table_calls:
        w = [m for m in methods if m in WRITE_METHODS]
        if w:
            out.append((label, n.lineno, f".table() on a {verdict} table then .{w[0]}()"))
    # writes through a name the chain was bound to (`q = sb.table("conferences")` ... `q.update(...)`)
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in WRITE_METHODS:
            scope = _scope_of(n, parents, tree)
            root = _root_name(n.func.value)
            if root and root in bound.get(id(scope), {}) and not (isinstance(n.func.value, ast.Call) and
                                                                  isinstance(n.func.value.func, ast.Attribute) and
                                                                  n.func.value.func.attr == "table"):
                out.append((label, n.lineno, f".{n.func.attr}() on `{root}`, bound to a protected table at line {bound[id(scope)][root][1]}"))
    # tier RPCs
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "rpc" and n.args:
            if _const_strings(n.args[0], consts) & TIER_RPCS:
                out.append((label, n.lineno, "calls a tier RPC (use database.remediator_insert_tiers / remediator_replace_tiers)"))
    # REST writes
    text_has_rest = any(isinstance(n, ast.Constant) and isinstance(n.value, str) and REST_RX.search(n.value) for n in ast.walk(tree))
    if text_has_rest:
        for n in ast.walk(tree):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in REST_WRITE_METHODS:
                out.append((label, n.lineno, f".{n.func.attr}() in a module that addresses rest/v1/<protected table>"))
    return sorted(set(out), key=lambda t: (t[1], t[2]))


def source_files(root=ROOT):
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            if f.endswith(".py") and not f.startswith("test_") and f != "conftest.py":
                out.append(os.path.join(dirpath, f))
    return sorted(out)


def scan_tree(extra=None):
    files = source_files(ROOT) + (source_files(extra) if extra else [])
    offenders = []
    for f in files:
        rel = os.path.relpath(f, ROOT)
        if rel in GATE_MODULES:
            continue
        with open(f, encoding="utf-8") as fh:
            offenders += scan_source(fh.read(), rel if f.startswith(ROOT) else f)
    return files, offenders


def _split(offenders):
    pending = [o for o in offenders if o[0] in PENDING_REMEDIATOR]
    return pending, [o for o in offenders if o[0] not in PENDING_REMEDIATOR]


# ------------------------------------------------------------------------------------------------ the tree tests

def test_no_module_but_database_writes_conferences_pricing_tiers_or_course_sessions():
    files, offenders = scan_tree(os.environ.get("SINGLE_WRITER_SCAN_EXTRA"))
    assert len(files) > 150, "the scan found almost no modules (cwd-relative glob?)"
    pending, real = _split(offenders)
    if pending:
        warnings.warn(f"PENDING_REMEDIATOR: {len(pending)} known remediator write(s) still allow-listed "
                      f"(remove the constant after the remediator ticket T4c merges): "
                      + "; ".join(f"{f}:{ln}" for f, ln, _ in pending), UserWarning)
    assert real == [], "\n" + "\n".join(f"{f}:{ln}  {why}" for f, ln, why in real)


def test_pending_remediator_allowlist_is_exactly_the_remediator_offenders():
    """Reports the allow-list; fails when an entry no longer offends (T4c landed: delete PENDING_REMEDIATOR)."""
    _files, offenders = scan_tree()
    offending_files = {o[0] for o in offenders}
    stale = [p for p in PENDING_REMEDIATOR if p not in offending_files]
    assert not stale, f"PENDING_REMEDIATOR entries that no longer write the tables - remove them: {stale}"
    assert all(p.startswith("remediator/") for p in PENDING_REMEDIATOR), "only remediator offenders may be allow-listed"
    print("PENDING_REMEDIATOR (known, allow-listed):", ", ".join(f"{f}:{ln}" for f, ln, _ in _split(offenders)[0]))


def test_the_gate_itself_is_seen_writing():
    """database.py is exempt from the tree scan; the scanner must still recognise its writes (a blind scanner is useless)."""
    with open(os.path.join(ROOT, "database.py"), encoding="utf-8") as fh:
        found = scan_source(fh.read(), "database.py")
    assert len(found) >= 10
    assert any("tier RPC" in why for _f, _l, why in found)


# ------------------------------------------------------------------------------------------------ scanner self-tests

@pytest.mark.parametrize("src", [
    'def f(sb):\n    sb.table("conferences").update({"city": None}).eq("id", 1).execute()\n',
    'def f(sb):\n    sb.table("pricing_tiers").delete().eq("id", 1).execute()\n',
    'def f(sb):\n    sb.table("course_sessions").insert({"a": 1}).execute()\n',
    'def f(sb):\n    sb.table("conferences").upsert({"a": 1}).execute()\n',
    'def f(db):\n    base = db.table("conferences")\n    q = base.update({"archived": True}).eq("id", 1)\n',
    'TABLE = "pricing_tiers"\ndef f(sb):\n    sb.table(TABLE).delete().execute()\n',
    'def _cas(cl, table, row):\n    return cl.table(table).update({}).eq("id", 1)\ndef g(cl):\n    _cas(cl, "conferences", {})\n',
    'def f(cl, table):\n    cl.table(table).update({}).execute()\n    x = "conferences"\n',
    'def _cas(cl, table):\n    return cl.table(table).update({}).eq("id", 1)\ndef apply(cl, table):\n    _cas(cl, table)\ndef main(cl):\n    apply(cl, "course_sessions")\n',
    'def f(sb):\n    sb.rpc("remediator_insert_tiers_if_empty", {}).execute()\n',
    'RPC = "remediator_replace_tiers_if_zero_or_generic"\ndef f(sb, r):\n    sb.rpc(RPC if r else "other", {}).execute()\n',
    'def f(sb, r):\n    sb.rpc("a" if r else "remediator_insert_tiers_if_empty", {}).execute()\n',
    'import httpx\ndef f(u):\n    httpx.patch(f"{u}/rest/v1/conferences?id=eq.1", json={})\n',
    'def f(c, u):\n    c.delete(f"{u}/rest/v1/pricing_tiers?conference_id=eq.1")\n',
])
def test_scanner_flags_every_write_path(src):
    assert scan_source(src), src


@pytest.mark.parametrize("src", [
    'def f(sb):\n    return sb.table("conferences").select("*").eq("id", 1).execute().data\n',
    'def f(sb):\n    q = sb.table("pricing_tiers").select("id")\n    return q.eq("a", 1).execute()\n',
    'def f(sb):\n    sb.table("notifications").insert({}).execute()\n',
    'def f(sb, table):\n    sb.table(table).delete().in_("id", [1]).execute()\n',                  # purge_notifications' shape: no protected name nearby
    'def f(sb):\n    sb.table("data_quarantine").update({"restored_at": 1}).execute()\n',
    'import httpx\ndef f(u):\n    return httpx.get(f"{u}/rest/v1/conferences?select=id")\n',
    'def f(sb):\n    sb.rpc("some_other_function", {}).execute()\n',
    'import database\ndef f():\n    database.update_conference(1, {"city": None})\n    database.remediator_insert_tiers(1, [], None, {})\n',
])
def test_scanner_leaves_reads_and_other_tables_alone(src):
    assert scan_source(src) == [], src


def test_scanner_reports_the_line_and_a_reason():
    out = scan_source('x = 1\ndef f(sb):\n    sb.table("conferences").update({}).eq("id", 1).execute()\n', "m.py")
    assert out == [("m.py", 3, ".table() on a protected table then .update()")]
