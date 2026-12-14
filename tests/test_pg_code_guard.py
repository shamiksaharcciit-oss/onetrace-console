"""Every module that runs SQL on PostgreSQL is PostgreSQL code (`tools/failfirst_pg.py`'s PG_CODE), so a change to it
needs its fail-first row; a function allowed by name, with its reason, is the one exception.

1. Running SQL, read statically from each module's source: in a module that imports psycopg, pg_auth, replica_pg or
   index_pg, or is one of index_pg, replica_pg or pg_auth, every `.execute`, `.executemany`, `.copy` or `.stream`
   call, whatever its receiver is called: a parameter, an attribute, a cursor, a pool's connection.
2. Each such module is in PG_CODE, or each function in it that runs SQL is in ALLOWED, with its reason.
3. Each ALLOWED entry still runs SQL: an entry that no longer does is taken off, not kept.
4. The detection doesn't hang on names: a connection passed as `db`, and a cursor bound as `c`, are both found.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PKG = REPO / "src" / "onetrace_console"
sys.path.insert(0, str(REPO / "tools"))

import failfirst_pg as ff  # noqa: E402

#: The modules through which the console reaches PostgreSQL; a module importing one may run SQL.
REACHES = {"psycopg", "pg_auth", "replica_pg", "index_pg"}
#: Modules that are themselves the way in: index_pg runs SQL on connections it is handed, importing none of REACHES.
ITSELF = {"index_pg", "replica_pg", "pg_auth"}
SQL_CALLS = {"execute", "executemany", "copy", "stream"}
#: Functions allowed to run SQL outside PG_CODE, each by its module's path and name, with the reason.
ALLOWED = {
    ("src/onetrace_console/serve.py", "readiness"): "the readiness probe: `SELECT 1` and a count of the index's runs, "
    "to say whether this console can serve; it changes nothing",
}


def _reaches(tree: ast.Module, name: str) -> bool:
    if name in ITSELF:
        return True
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any({a.name.split(".")[0], a.name.rsplit(".", 1)[-1]} & REACHES for a in node.names):
                return True
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if {mod.split(".")[0], mod.rsplit(".", 1)[-1]} & REACHES or any(a.name in REACHES for a in node.names):
                return True
    return False


def sql_functions(source: str, name: str) -> set[str]:
    """The functions of a module (its source, its name) that run SQL, by the rule above."""
    tree = ast.parse(source)
    if not _reaches(tree, name):
        return set()
    out = set()
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef | ast.AsyncFunctionDef):
            for call in ast.walk(fn):
                if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr in SQL_CALLS:
                    out.add(fn.name)
    return out


def found() -> dict[str, set[str]]:
    """Each module of the package that runs SQL, by its repository path: the functions that do."""
    out = {}
    for path in sorted(PKG.rglob("*.py")):
        funcs = sql_functions(path.read_text(encoding="utf-8"), path.stem)
        if funcs:
            out[path.relative_to(REPO).as_posix()] = funcs
    return out


def _in_pg_code(rel: str) -> bool:
    return any(rel == code or (code.endswith("/") and rel.startswith(code)) for code in ff.PG_CODE)


def test_every_module_that_runs_sql_is_postgresql_code_or_allowed_by_function(examined):
    modules = found()
    examined(len(modules), "modules that run SQL")
    outside = [
        f"{rel}::{fn} runs SQL and is neither in PG_CODE nor allowed"
        for rel, funcs in modules.items()
        if not _in_pg_code(rel)
        for fn in sorted(funcs)
        if (rel, fn) not in ALLOWED
    ]
    assert outside == []


def test_each_allowed_function_still_runs_sql():
    modules = found()
    stale = [f"{rel}::{fn}" for rel, fn in ALLOWED if fn not in modules.get(rel, set())]
    assert stale == [], "allowed, but no longer running SQL: take the entry off"


def test_today_the_rule_finds_these_and_not_the_modules_that_only_connect():
    modules = found()
    assert set(modules) == {
        "src/onetrace_console/growth_copy.py",
        "src/onetrace_console/index_pg.py",
        "src/onetrace_console/pseudonyms.py",
        "src/onetrace_console/replica_pg.py",
        "src/onetrace_console/serve.py",
    }
    assert modules["src/onetrace_console/serve.py"] == {"readiness"}


def test_the_rule_doesn_t_hang_on_names():
    passed = "from onetrace_console import pg_auth\n\ndef write(db, row):\n    db.execute('INSERT 1')\n"
    cursor = (
        "import psycopg\n\ndef read(dsn):\n    with psycopg.connect(dsn) as handle:\n"
        "        with handle.cursor() as c:\n            c.execute('SELECT 1')\n"
    )
    pooled = "from onetrace_console import replica_pg\n\nclass S:\n    def go(self):\n        self.pool.getconn().copy('COPY t')\n"
    unrelated = "def f(d):\n    return d.copy()\n"
    assert sql_functions(passed, "x") == {"write"}
    assert sql_functions(cursor, "x") == {"read"}
    assert sql_functions(pooled, "x") == {"go"}
    assert sql_functions(unrelated, "x") == set()
