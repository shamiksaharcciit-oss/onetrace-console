"""The browser tests run in a job of their own, all of them, and that job fails where any of them skipped.

A browser test drives Playwright's Chromium through the Python that ONETRACE_BROWSER_PYTHON names, and skips where that
variable names none. The suite's own runs set no such Python, so there they all skip; only a job that installs
Playwright and its Chromium runs them: the browser check (`.github/workflows/browser-check.yml`) in this repository, and
the public workflow's browser job. Both select the browser tests by their marker (`pytest -m browser tests`), not by a
list of names, so a browser test is run there exactly when it carries `@pytest.mark.browser`. Read here:

1. Every test under tests/ that depends on ONETRACE_BROWSER_PYTHON carries the marker. Found statically, from each
   module's source: a test depends on the variable where its decorators, arguments or body name it, or name a module
   value, a helper or a fixture (its own module's, a conftest's, or one imported from another test module) that does,
   or where its module's or class's `pytestmark` does. It carries the marker by its own decorator, its class's or its
   module's `pytestmark`.
2. Each browser job installs Playwright hash-checked (`--require-hashes -r requirements-browser.txt`) and its
   Chromium, runs pytest over `tests` with `-m browser` and nothing that narrows it further (no `-k`, `--deselect`,
   `--ignore`, a second `-m`, a stop at the first failure), names its own Python in ONETRACE_BROWSER_PYTHON, writes a
   JUnit report, and then, even where the tests failed, reads that report with `tools/browser_ran.py`, which fails
   where any test skipped, failed or erred, or none ran.
3. requirements-browser.txt pins each of its packages to one version and one sha256.

Each rule has its sabotage below: a planted browser test without the marker is named, and so is a real one whose
marker is taken out; a job that narrows the selection, or drops the skip check, is caught.
"""

from __future__ import annotations

import ast
import re
import shlex
from pathlib import Path

import pytest

from tests.export_tree import is_public_export
from tests.test_readme_tests_section import workflow_path

REPO = Path(__file__).resolve().parent.parent
TESTS = REPO / "tests"
PRIVATE_JOB = REPO / ".github" / "workflows" / "browser-check.yml"
BROWSER_REQUIREMENTS = REPO / "requirements-browser.txt"
VARIABLE = "ONETRACE_BROWSER_PYTHON"
#: This module names the variable in order to look for it; it is the check, not a browser test.
SELF = "test_browser_job.py"


# 1. Which tests depend on ONETRACE_BROWSER_PYTHON, and which of them carry the marker.


def _names_variable(node: ast.AST) -> bool:
    return any(isinstance(n, ast.Constant) and n.value == VARIABLE for n in ast.walk(node))


def _names_used(node: ast.AST) -> set[str]:
    """The names `node` reads: `x`, and `m.x` for a name read from an imported module."""
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)} | {
        f"{n.value.id}.{n.attr}"
        for n in ast.walk(node)
        if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
    }


def _is_browser_mark(node: ast.AST) -> bool:
    """`pytest.mark.browser`, `pytest.mark.browser(...)`, or `__import__("pytest").mark.browser`."""
    if isinstance(node, ast.Call):
        node = node.func
    return isinstance(node, ast.Attribute) and node.attr == "browser" and getattr(node.value, "attr", "") == "mark"


def _marks(value: ast.AST) -> list[ast.AST]:
    return list(value.elts) if isinstance(value, (ast.List, ast.Tuple)) else [value]


def _pytestmark(body: list[ast.stmt]) -> list[ast.AST]:
    """The values a module's or a class's `pytestmark = ...` assigns."""
    out: list[ast.AST] = []
    for stmt in body:
        if isinstance(stmt, ast.Assign) and any(getattr(t, "id", "") == "pytestmark" for t in stmt.targets):
            out.append(stmt.value)
        elif isinstance(stmt, ast.AnnAssign) and getattr(stmt.target, "id", "") == "pytestmark" and stmt.value:
            out.append(stmt.value)
    return out


def _imports(tree: ast.Module, module_of: dict[str, str]) -> list[tuple[str, str, str]]:
    """(local name, test module path, its name there) for each `from tests.x import n` and `from tests import x`."""
    out = []
    for stmt in tree.body:
        if isinstance(stmt, ast.ImportFrom) and stmt.level == 0 and stmt.module:
            for alias in stmt.names:
                local = alias.asname or alias.name
                if stmt.module.startswith("tests.") and stmt.module in module_of:
                    out.append((local, module_of[stmt.module], alias.name))
                elif stmt.module == "tests" and f"tests.{alias.name}" in module_of:
                    out.append((local, module_of[f"tests.{alias.name}"], "*"))
    return out


def _tainted(tree: ast.Module, start: set[str], fixtures: set[str]) -> set[str]:
    """The module-level names (values, helpers, fixtures) that depend on the variable, to a fixed point."""
    tainted = set(start)
    while True:
        before = len(tainted)
        for stmt in tree.body:
            if isinstance(stmt, (ast.Assign, ast.AnnAssign)) and stmt.value is not None:
                targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
                if _names_variable(stmt.value) or _names_used(stmt.value) & tainted:
                    tainted |= {n.id for t in targets for n in ast.walk(t) if isinstance(n, ast.Name)}
            elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)) and not stmt.name.startswith("test"):
                params = {a.arg for a in stmt.args.args + stmt.args.kwonlyargs}
                if _names_variable(stmt) or _names_used(stmt) & tainted or params & (fixtures | tainted):
                    tainted.add(stmt.name)
        if len(tainted) == before:
            return tainted


def browser_tests(root: Path) -> dict[str, bool]:
    """{test id: whether it carries the browser marker}, for every test under `root`/tests that depends on
    ONETRACE_BROWSER_PYTHON. `root` is a repository: this one, or a planted one."""
    tests = root / "tests"
    paths = sorted(p for p in tests.rglob("*.py") if p.name != SELF)
    trees = {p: ast.parse(p.read_text(encoding="utf-8"), filename=str(p)) for p in paths}
    module_of = {".".join(p.relative_to(root).with_suffix("").parts): p.relative_to(root).as_posix() for p in paths}
    rel = {p: p.relative_to(root).as_posix() for p in paths}
    #: Each module's tainted names; then conftests' tainted helpers are fixtures any test may request.
    tainted: dict[str, set[str]] = {rel[p]: set() for p in paths}
    fixtures: set[str] = set()
    for _ in range(len(paths) + 1):
        changed = False
        for p, tree in trees.items():
            start = set()
            for local, module, name in _imports(tree, module_of):
                if name == "*":
                    start |= {f"{local}.{n}" for n in tainted[module]}  # `from tests import helpers`, `helpers.X`
                elif name in tainted[module]:
                    start.add(local)
            now = _tainted(tree, start, fixtures)
            if now != tainted[rel[p]]:
                tainted[rel[p]], changed = now, True
        fixtures = {n for p in paths if p.name == "conftest.py" for n in tainted[rel[p]]}
        if not changed:
            break
    out: dict[str, bool] = {}
    for p, tree in trees.items():
        if p.name == "conftest.py" or not p.name.startswith("test"):
            continue
        names = tainted[rel[p]] | fixtures
        module_marks = _pytestmark(tree.body)
        module_marked = any(_is_browser_mark(m) for v in module_marks for m in _marks(v))
        module_depends = any(_names_variable(v) or _names_used(v) & names for v in module_marks)
        units: list[tuple[str, ast.AST, list[ast.AST], bool, bool]] = []
        for stmt in tree.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)) and stmt.name.startswith("test"):
                units.append((stmt.name, stmt, [], False, False))
            elif isinstance(stmt, ast.ClassDef) and stmt.name.startswith("Test"):
                class_marks = list(stmt.decorator_list) + [m for v in _pytestmark(stmt.body) for m in _marks(v)]
                marked = any(_is_browser_mark(m) for m in class_marks)
                depends = any(_names_variable(m) or _names_used(m) & names for m in class_marks)
                for f in stmt.body:
                    if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and f.name.startswith("test"):
                        units.append((f"{stmt.name}::{f.name}", f, class_marks, marked, depends))
        for name, func, _, class_marked, class_depends in units:
            params = {a.arg for a in func.args.args + func.args.kwonlyargs}
            depends = (
                module_depends
                or class_depends
                or _names_variable(func)
                or bool(_names_used(func) & names)
                or bool(params & names)
            )
            if depends:
                own = any(_is_browser_mark(d) for d in func.decorator_list)
                out[f"{rel[p]}::{name}"] = own or class_marked or module_marked
    return out


def test_every_test_that_needs_the_browser_carries_the_marker_the_jobs_select(examined):
    found = browser_tests(REPO)
    examined(len(found), "browser tests found")
    assert [t for t, marked in sorted(found.items()) if not marked] == []


def _plant(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


SKIP = f'@pytest.mark.skipif(not BROWSER, reason="{VARIABLE} names no browser")\n'
HEAD = f'import os\n\nimport pytest\n\nBROWSER = os.environ.get("{VARIABLE}", "")\n\n\n'


def test_a_planted_browser_test_without_the_marker_is_named(tmp_path, examined):
    root = _plant(
        tmp_path,
        {
            "tests/__init__.py": "",
            "tests/conftest.py": f'import os\n\nimport pytest\n\n\n@pytest.fixture\ndef browser_python():\n    return os.environ["{VARIABLE}"]\n',
            "tests/helpers.py": f'import os\n\nPY = os.environ.get("{VARIABLE}")\n',
            "tests/test_marked.py": HEAD + "@pytest.mark.browser\n" + SKIP + "def test_marked():\n    pass\n",
            "tests/test_unmarked.py": HEAD + SKIP + "def test_left_out():\n    pass\n",
            "tests/test_module_marked.py": HEAD
            + "pytestmark = [pytest.mark.browser]\n\n"
            + SKIP
            + "def test_m():\n    pass\n",
            "tests/test_fixture.py": "def test_by_fixture(browser_python):\n    assert browser_python\n",
            "tests/test_imported.py": "from tests.helpers import PY\n\n\ndef test_by_import():\n    assert PY\n",
            "tests/test_by_helper.py": HEAD
            + "def _run():\n    return BROWSER\n\n\ndef test_by_helper():\n    _run()\n",
            "tests/test_in_class.py": HEAD
            + "class TestPages:\n    "
            + SKIP
            + "    def test_in_class(self):\n        pass\n",
            "tests/test_class_marked.py": HEAD
            + "@pytest.mark.browser\nclass TestPages:\n    "
            + SKIP
            + "    def test_ok(self):\n        pass\n",
            "tests/test_no_browser.py": "def test_plain():\n    assert True\n",
        },
    )
    found = browser_tests(root)
    unmarked = sorted(t for t, marked in found.items() if not marked)
    assert unmarked == [
        "tests/test_by_helper.py::test_by_helper",
        "tests/test_fixture.py::test_by_fixture",
        "tests/test_imported.py::test_by_import",
        "tests/test_in_class.py::TestPages::test_in_class",
        "tests/test_unmarked.py::test_left_out",
    ], found
    assert sorted(t for t, marked in found.items() if marked) == [
        "tests/test_class_marked.py::TestPages::test_ok",
        "tests/test_marked.py::test_marked",
        "tests/test_module_marked.py::test_m",
    ], found
    examined(len(unmarked), "planted unmarked browser tests named")


def test_a_real_browser_test_with_its_marker_taken_out_is_named(tmp_path, examined):
    marked = sorted(t for t, m in browser_tests(REPO).items() if m)
    module, test = marked[0].split("::", 1)
    text = (REPO / module).read_text(encoding="utf-8")
    assert text.count("@pytest.mark.browser\n") >= 1, module
    root = _plant(tmp_path, {module: text.replace("@pytest.mark.browser\n", "")})
    found = browser_tests(root)
    assert found.get(f"{module}::{test}") is False, found
    examined(1, "real browser test with its marker taken out")


# 2. The jobs that run them.


def _steps(text: str) -> list[list[dict]]:
    """Each job's steps, for every job that runs pytest with the browser named."""
    yaml = pytest.importorskip("yaml")
    jobs = yaml.safe_load(text)["jobs"]
    out = []
    for job in jobs.values():
        steps = job.get("steps", [])
        if any("-m pytest" in str(s.get("run", "")) and VARIABLE in _env_and_run(s) for s in steps):
            out.append(steps)
    return out


def _env_and_run(step: dict) -> str:
    return " ".join([*(step.get("env") or {}), " ".join(str(step.get("run", "")).split())])


#: pytest options that take the next word as their value.
_VALUED = {"-p", "-m", "-k", "-n", "-o", "-c", "-W", "--deselect", "--ignore", "--ignore-glob", "--basetemp"}
#: Options that leave browser tests out, or stop before reaching them.
_NARROWING = {"-k", "--deselect", "--ignore", "--ignore-glob", "-x", "--exitfirst", "--maxfail", "--lf"}
_NARROWING |= {"--last-failed", "--sw", "--stepwise", "--co", "--collect-only"}


def job_problems(steps: list[dict]) -> list[str]:
    """What keeps one browser job from running every browser test and failing where any skipped; [] where nothing."""
    problems: list[str] = []
    runs = [" ".join(str(s.get("run", "")).split()) for s in steps]
    install = [i for i, r in enumerate(runs) if "--require-hashes" in r and "-r requirements-browser.txt" in r]
    browser = [i for i, r in enumerate(runs) if re.search(r"-m playwright install (?:--with-deps )?chromium\b", r)]
    if not install:
        problems.append("Playwright is not installed hash-checked from requirements-browser.txt")
    if not browser:
        problems.append("Playwright's Chromium is not installed")
    pytests = [i for i, s in enumerate(steps) if "-m pytest" in runs[i] and VARIABLE in _env_and_run(s)]
    if len(pytests) != 1:
        return problems + [f"{len(pytests)} steps run the browser tests, not one"]
    (at,) = pytests
    if install and browser and not max(install + browser) < at:
        problems.append("the browser tests run before Playwright and its Chromium are installed")
    words = shlex.split(runs[at])
    env = {str(k): str(v) for k, v in (steps[at].get("env") or {}).items()}
    env |= dict(w.split("=", 1) for w in words[: words.index("python")] if "=" in w) if "python" in words else {}
    if "sys.executable" not in env.get(VARIABLE, ""):
        problems.append(f"{VARIABLE} does not name the job's own Python")
    args = words[words.index("pytest") + 1 :] if "pytest" in words else []
    #: The command ends where the shell's next one starts (`| tee log`); a redirection is the shell's, not pytest's.
    ends = [i for i, w in enumerate(args) if w in ("|", "||", "&&", ";")]
    args = [w for w in args[: ends[0] if ends else None] if not re.match(r"\d*[<>]", w)]
    selections, positional, junit = [], [], None
    i = 0
    while i < len(args):
        word, value = args[i], args[i + 1] if i + 1 < len(args) else ""
        option = word.split("=", 1)[0]
        if option in _NARROWING or (option.startswith("--maxfail")):
            problems.append(f"the run narrows or stops the selection: {word}")
        if word == "-m":
            selections.append(value)
        if option == "--junitxml":
            junit = word.split("=", 1)[1] if "=" in word else value
        if word in _VALUED or word == "--junitxml":
            i += 2
            continue
        if not word.startswith("-"):
            positional.append(word)
        i += 1
    if selections != ["browser"]:
        problems.append(f"the run selects {selections}, not -m browser alone")
    if positional != ["tests"]:
        problems.append(f"the run reads {positional}, not tests")
    if not junit:
        problems.append("the run writes no JUnit report")
        return problems
    checks = [
        s
        for s in steps[at + 1 :]
        if (w := shlex.split(" ".join(str(s.get("run", "")).split())))
        and "tools/browser_ran.py" in w
        and w[-1] == junit
    ]
    if not checks:
        problems.append("no later step reads the report with tools/browser_ran.py")
    elif not any(re.search(r"!\s*cancelled\(\)|always\(\)", str(s.get("if", ""))) for s in checks):
        problems.append("the skip check runs only where the tests passed")
    return problems


def _jobs_in(path: Path) -> list[list[dict]]:
    jobs = _steps(path.read_text(encoding="utf-8"))
    assert len(jobs) == 1, f"{path.name}: {len(jobs)} browser jobs"
    return jobs


def test_the_browser_check_runs_every_browser_test_and_fails_on_a_skip(examined):
    if is_public_export():
        pytest.skip("the public export leaves the private check workflows out")
    (steps,) = _jobs_in(PRIVATE_JOB)
    assert job_problems(steps) == []
    examined(len(steps), "browser check steps read")


def test_the_public_browser_job_runs_every_browser_test_and_fails_on_a_skip(examined):
    (steps,) = _jobs_in(workflow_path())
    assert job_problems(steps) == []
    examined(len(steps), "public browser job steps read")


def _planted(steps: list[dict], old: str, new: str) -> list[dict]:
    """The job's steps with `old` replaced by `new`, once, in the first step whose command holds it."""
    out, done = [], False
    for step in steps:
        run = " ".join(str(step.get("run", "")).split())
        if not done and old in run:
            step, done = {**step, "run": run.replace(old, new, 1)}, True
        out.append(step)
    assert done, old
    return out


def _sabotaged_job() -> list[dict]:
    """The job the sabotage plants its faults in: the browser check here, the public job in a public export."""
    (steps,) = _jobs_in(PRIVATE_JOB if not is_public_export() else workflow_path())
    assert job_problems(steps) == []
    return steps


@pytest.mark.parametrize(
    "old, new, said",
    [
        ("-m browser", "-m 'browser and not slow'", "not -m browser alone"),
        ("-m browser", "-m browser -k fits", "narrows or stops"),
        ("-m browser", "-m browser -x", "narrows or stops"),
        ("-m browser", "-m browser --deselect tests/test_jump_to.py", "narrows or stops"),
        (" tests ", " tests/test_jump_to.py ", "not tests"),
        ("tools/browser_ran.py", "tools/other.py", "no later step reads the report"),
        ("--require-hashes -r requirements-browser.txt", "-r requirements-browser.txt", "hash-checked"),
        ("playwright install --with-deps chromium", "playwright --version", "Chromium is not installed"),
        ("print(sys.executable)", "print(1)", "does not name the job's own Python"),
        (f"{VARIABLE}=", "OTHER_PYTHON=", "0 steps run the browser tests, not one"),
        ("--junitxml=", "--resultlog=", "no JUnit report"),
    ],
)
def test_a_job_that_would_leave_browser_tests_unrun_or_unchecked_is_caught(old, new, said, examined):
    problems = job_problems(_planted(_sabotaged_job(), old, new))
    assert any(said in p for p in problems), problems
    examined(1, "planted fault caught")


def test_a_skip_check_that_runs_only_after_a_pass_is_caught(examined):
    planted = [
        {k: v for k, v in s.items() if not (k == "if" and "tools/browser_ran.py" in str(s.get("run", "")))}
        for s in _sabotaged_job()
    ]
    assert "the skip check runs only where the tests passed" in job_problems(planted)
    examined(1, "planted fault caught")


# 3. The pins.


def test_playwright_and_what_it_needs_are_pinned_by_hash(examined):
    lines = [
        line.strip()
        for line in BROWSER_REQUIREMENTS.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    pinned = [re.fullmatch(r"([A-Za-z0-9_.-]+)==(\S+) --hash=sha256:[0-9a-f]{64}", line) for line in lines]
    assert all(pinned), lines
    assert "playwright" in {m.group(1).lower() for m in pinned if m}, lines
    examined(len(lines), "pinned packages")
