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

Fix wave 3 (LOW a): `.from_(...)` (supabase-py's alias of .table), a bound method (`t = sb.table; t("conferences")...`),
getattr chains (`getattr(sb, "table")(...)`, `getattr(q, "update")(...)`) and table names held in a module-level
dict / list / tuple (`T = {"c": "conferences"}; sb.table(T["c"])`) are caught too.

Test files are not scanned. database.py (the gate) and quarantine.py (writes only `data_quarantine`) are exempt.

SINGLE_WRITER_SCAN_EXTRA=<dir> adds one more directory to the scan (used to show the test red on the pre-change tools).
"""
import ast
import os
import re

import pytest

ROOT = os.path.dirname(os.path.abspath(__file__))
GATE_MODULES = {"database.py", "quarantine.py"}
SKIP_DIRS = {".venv", "test_fixtures", "__pycache__", "node_modules", ".git", "reports"}
PROTECTED = frozenset({"conferences", "pricing_tiers", "course_sessions"})
WRITE_METHODS = frozenset({"insert", "update", "upsert", "delete"})
TIER_RPCS = frozenset({"remediator_insert_tiers_if_empty", "remediator_replace_tiers_if_zero_or_generic"})
REST_WRITE_METHODS = frozenset({"patch", "post", "put", "delete", "request"})
REST_RX = re.compile(r"rest/v1/(?:conferences|pricing_tiers|course_sessions)\b")
TABLE_ATTRS = frozenset({"table", "from_"})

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


def _strings_in(node):
    return {n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)}


def _module_constants(tree):
    """{name: {strings}} for module-level names bound to a string, or to a dict / list / tuple / set literal of strings
    (a dict-held table name, LOW a)."""
    out = {}
    for n in tree.body:
        if not isinstance(n, ast.Assign):
            continue
        v = n.value
        if isinstance(v, ast.Constant) and isinstance(v.value, str):
            vals = {v.value}
        elif isinstance(v, (ast.Dict, ast.List, ast.Tuple, ast.Set)):
            vals = _strings_in(v)
            if not vals:
                continue
        else:
            continue
        for t in n.targets:
            if isinstance(t, ast.Name):
                out[t.id] = vals
    return out


def _const_strings(node, consts):
    """Every string a (conditional / subscripted) expression can evaluate to, through module constants."""
    out = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            out.add(n.value)
        elif isinstance(n, ast.Name) and n.id in consts:
            out |= consts[n.id]
    return out


def _getattr_name(call, consts):
    """'x' for `getattr(obj, "x")` (a constant attribute name), else None."""
    if (isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "getattr"
            and len(call.args) >= 2):
        vals = _const_strings(call.args[1], consts)
        if len(vals) == 1:
            return next(iter(vals))
    return None


def _method_aliases(tree, consts):
    """Names bound to a table accessor: `t = sb.table`, `t = getattr(sb, "from_")`."""
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign):
            v = n.value
            if (isinstance(v, ast.Attribute) and v.attr in TABLE_ATTRS) or _getattr_name(v, consts) in TABLE_ATTRS:
                out |= {t.id for t in n.targets if isinstance(t, ast.Name)}
    return out


def _is_table_call(n, consts, aliases):
    """A call that selects a table: `.table(x)`, `.from_(x)`, `alias(x)`, `getattr(obj, "table")(x)`."""
    if not isinstance(n, ast.Call) or not n.args:
        return False
    f = n.func
    if isinstance(f, ast.Attribute) and f.attr in TABLE_ATTRS:
        return True
    if isinstance(f, ast.Name) and f.id in aliases:
        return True
    return _getattr_name(f, consts) in TABLE_ATTRS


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


def _chain(call, parents, consts=None):
    """(methods called on the result, outermost node of the chain). `getattr(<chain>, "update")(...)` counts as a call of
    .update (LOW a)."""
    methods, cur = [], call
    while True:
        p = parents.get(cur)
        if isinstance(p, ast.Attribute) and p.value is cur:
            pp = parents.get(p)
            if isinstance(pp, ast.Call) and pp.func is p:
                methods.append(p.attr)
                cur = pp
                continue
        if isinstance(p, ast.Call) and p.args and p.args[0] is cur:
            name = _getattr_name(p, consts or {})
            pp = parents.get(p)
            if name and isinstance(pp, ast.Call) and pp.func is p:
                methods.append(name)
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
    aliases = _method_aliases(tree, consts)
    for n in ast.walk(tree):
        if _is_table_call(n, consts, aliases):
            scope = _scope_of(n, parents, tree)
            verdict = _table_call_verdict(n, consts, scope, tree, parents)
            if verdict:
                methods, top = _chain(n, parents, consts)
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
    # writes through a name the chain was bound to (`q = sb.table("conferences")` ... `q.update(...)` / getattr(q, "update"))
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        if isinstance(n.func, ast.Attribute) and n.func.attr in WRITE_METHODS:
            meth, target = n.func.attr, n.func.value
        elif _getattr_name(n.func, consts) in WRITE_METHODS:
            meth, target = _getattr_name(n.func, consts), n.func.args[0]
        else:
            continue
        scope = _scope_of(n, parents, tree)
        root = _root_name(target)
        if root and root in bound.get(id(scope), {}) and not _is_table_call(target, consts, aliases):
            out.append((label, n.lineno, f".{meth}() on `{root}`, bound to a protected table at line {bound[id(scope)][root][1]}"))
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


# ------------------------------------------------------------------------------------------------ the tree tests

def test_no_module_but_database_writes_conferences_pricing_tiers_or_course_sessions():
    files, offenders = scan_tree(os.environ.get("SINGLE_WRITER_SCAN_EXTRA"))
    assert len(files) > 150, "the scan found almost no modules (cwd-relative glob?)"
    assert offenders == [], "\n" + "\n".join(f"{f}:{ln}  {why}" for f, ln, why in offenders)


@pytest.mark.parametrize("src,line", [
    ('def f(sb):\n    sb.from_("conferences").update({"city": None}).eq("id", 1).execute()\n', 2),
    ('def f(sb):\n    t = sb.table\n    t("pricing_tiers").delete().eq("id", 1).execute()\n', 3),
    ('def f(sb):\n    getattr(sb, "table")("course_sessions").insert({}).execute()\n', 2),
    ('def f(sb):\n    getattr(sb.table("conferences"), "update")({}).eq("id", 1).execute()\n', 2),
    ('def f(sb):\n    q = sb.table("conferences")\n    getattr(q, "delete")().eq("id", 1).execute()\n', 3),
    ('T = {"c": "conferences", "n": "notifications"}\ndef f(sb):\n    sb.table(T["c"]).update({}).execute()\n', 3),
    ('NAMES = ("pricing_tiers",)\ndef f(sb):\n    sb.table(NAMES[0]).delete().execute()\n', 3),
])
def test_fix_wave_3_planted_offenders_fail_the_tree_scan(tmp_path, src, line):
    """LOW a: each of these write paths was invisible to the scan before fix wave 3 (a planted copy passed the tree test)."""
    (tmp_path / "planted_fw3.py").write_text(src, encoding="utf-8")
    _files, offenders = scan_tree(str(tmp_path))
    assert offenders and offenders[0][0].endswith("planted_fw3.py") and offenders[0][1] == line, offenders


def test_a_planted_offender_fails_the_tree_scan(tmp_path):
    """The scan is red on a module outside database.py that writes a protected table (the remediator no longer has an
    allow-list: every direct write is an offender)."""
    (tmp_path / "planted.py").write_text(
        'def f(sb):\n    sb.table("conferences").update({"city": None}).eq("id", 1).execute()\n', encoding="utf-8")
    _files, offenders = scan_tree(str(tmp_path))
    assert [(o[1], o[2]) for o in offenders] == [(2, ".table() on a protected table then .update()")]
    assert offenders[0][0].endswith("planted.py")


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
