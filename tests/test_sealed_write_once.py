"""A sealed page keeps its bytes: never rewritten at start-up, on upgrade, or when a comparison is stored.

(a) A store sealed by the released console 0.9.1 (its own environment, named by ONETRACE_RELEASED_091_PYTHON), then
    started here: every sealed run page (`case.html`, `proof.html`, `answer.html`) byte-identical, its fingerprint
    unchanged and still checking.
(b) Storing a comparison leaves every sealed run page byte-identical, its candidate's too.
(d) A sealed page with one byte changed is not rewritten: it is said as failing its check in the log and on the run's
    receipt page, never inside its own bytes.
Lists are not sealed: a runs list carries no fingerprint and says it isn't sealed.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
RUNS = REPO / "examples" / "reference-demo" / "runs"
CONSOLE_091 = os.environ.get("ONETRACE_RELEASED_091_PYTHON", "")
SEALED = ("case.html", "proof.html", "answer.html")
FILLED = re.compile(r"<!--fingerprint-->[0-9a-f]{64}<!--/fingerprint-->")
LIST_LINE = "This list isn't sealed: it changes as runs and comparisons are stored. Each run's own pages are sealed."

#: Loads a runs folder into `<root>/store` (comparing a pair where two names follow), draws the candidate's pages as
#: storing a comparison does, then starts as the console starts: every page drawn from the store. The same lines run
#: under either console.
BUILD = """
import sys
from pathlib import Path
from onetrace_console import serve
from onetrace_console.config import Config
from onetrace_console.folder_load import load_folder
from onetrace_console.store import Store
runs, root = Path(sys.argv[1]), Path(sys.argv[2])
pair = tuple(sys.argv[3:5]) if len(sys.argv) > 4 else None
store = Store(root / "store")
if runs.name != "-":
    loaded = load_folder(runs, store, Config(), compare=pair)
    if loaded.comparison is not None:
        serve._render_run_pages(store.get_run(loaded.comparison.run_b), store, root, Config())
serve._render_startup_pages(store, root, Config())
"""


def _build(python: str, runs, root: Path, *pair: str, isolated: bool = False) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    if not isolated:
        env["PYTHONPATH"] = str(REPO / "src")
    args = [python, *(["-I"] if isolated else []), "-c", BUILD, str(runs), str(root), *pair]
    done = subprocess.run(args, env=env, capture_output=True, text=True, timeout=1800, cwd=root)
    assert done.returncode == 0, done.stderr[-3000:]
    return done


def _sealed(root: Path) -> dict[str, bytes]:
    pages = root / "pages"
    return {
        p.relative_to(pages).as_posix(): p.read_bytes()
        for p in sorted((pages / "runs").glob("*/*.html"))
        if p.name in SEALED
    }


def _runs(tmp_path: Path, *names: str) -> Path:
    folder = tmp_path / "runs"
    folder.mkdir()
    for name in names:
        shutil.copytree(RUNS / name, folder / name)
    return folder


@pytest.mark.skipif(not CONSOLE_091, reason="ONETRACE_RELEASED_091_PYTHON names no released console 0.9.1")
def test_a_store_sealed_by_0_9_1_keeps_every_sealed_page_under_this_console(tmp_path, examined):
    from onetrace_console.viewer import fingerprint
    from tests.test_checks import _require_installed

    _require_installed()
    root = tmp_path / "console"
    root.mkdir()
    _build(CONSOLE_091, _runs(tmp_path, "day-1", "day-2"), root, "day-1", "day-2", isolated=True)
    before = _sealed(root)
    examined(len(before), "pages sealed by 0.9.1")
    assert len(before) == 6, sorted(before)
    _build(sys.executable, Path("-"), root)
    after = _sealed(root)
    assert {rel: after.get(rel) == data for rel, data in before.items()} == dict.fromkeys(before, True)
    for rel, data in after.items():
        assert fingerprint.check(data)[0], rel


def test_storing_a_comparison_leaves_every_sealed_page_as_it_was(tmp_path, examined):
    from tests.test_checks import _require_installed

    _require_installed()
    root = tmp_path / "console"
    root.mkdir()
    _build(sys.executable, _runs(tmp_path, "day-1", "day-2"), root)
    before = _sealed(root)
    examined(len(before), "sealed pages before the comparison")
    assert len(before) == 6, sorted(before)
    #: The same folder again, now with the pair compared: the candidate's pages drawn as storing a comparison draws
    #: them, then a start-up.
    _build(sys.executable, root.parent / "runs", root, "day-1", "day-2")
    assert _sealed(root) == before


def test_a_sealed_page_with_one_byte_changed_is_said_as_failing_and_left_alone(tmp_path, examined):
    from tests.test_checks import _require_installed

    _require_installed()
    root = tmp_path / "console"
    root.mkdir()
    _build(sys.executable, _runs(tmp_path, "day-1"), root)
    [case] = [rel for rel in _sealed(root) if rel.endswith("/case.html")]
    path = root / "pages" / case
    data = path.read_bytes()
    i = data.index(b"<title>") + len(b"<title>")
    changed = data[:i] + (b"X" if data[i : i + 1] != b"X" else b"Y") + data[i + 1 :]
    path.write_bytes(changed)
    done = _build(sys.executable, Path("-"), root)
    examined(1, "page changed by one byte")
    assert path.read_bytes() == changed, "a page failing its check was rewritten"
    assert f"{case} fails its check" in done.stderr, done.stderr[-2000:]
    receipt = (path.parent / "receipt.html").read_text(encoding="utf-8")
    said = re.search(r'<[^>]+data-sealed-failing="([^"]+)"[^>]*>', receipt)
    assert said and said.group(1) == "case.html", receipt[-3000:]
    now = (path.parent / "compared.html").read_text(encoding="utf-8")
    assert re.search(r'data-sealed-failing="case\.html"', now), now[:3000]
    assert b"data-sealed-failing" not in changed


def test_a_runs_list_is_not_sealed_and_says_so(tmp_path, examined):
    from tests.test_checks import _require_installed

    _require_installed()
    root = tmp_path / "console"
    root.mkdir()
    _build(sys.executable, _runs(tmp_path, "day-1", "day-2"), root, "day-1", "day-2")
    pages = root / "pages"
    lists = sorted(pages.glob("executions-*.html")) + [pages / "comparisons.html"]
    examined(len(lists), "runs lists")
    assert lists
    for path in lists:
        text = path.read_text(encoding="utf-8")
        assert not FILLED.search(text) and "<!--fingerprint-->" not in text, path.name
        assert LIST_LINE in re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", text)).replace("&#x27;", "'").replace(
            "&#39;", "'"
        ), path.name


COVERS = (
    "This fingerprint covers this page's bytes only. The run's evidence is checked by its record digest and receipt."
)


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).replace("&#x27;", "'").replace("&#39;", "'")


def test_a_sealed_page_says_when_it_was_sealed_and_what_its_fingerprint_covers(tmp_path, examined):
    from onetrace_console.viewer import fingerprint
    from tests.test_checks import _require_installed

    _require_installed()
    root = tmp_path / "console"
    root.mkdir()
    _build(sys.executable, _runs(tmp_path, "day-1"), root)
    sealed = _sealed(root)
    examined(len(sealed), "sealed pages")
    assert len(sealed) == 3
    for rel, data in sealed.items():
        page = data.decode("utf-8")
        frame = re.search(r'<p data-sealed-frame="">(.*?)</p>', page, re.S)
        assert frame, rel
        assert re.fullmatch(
            r"Sealed <time [^>]*datetime=\"[^\"]+\"[^>]*>[^<]+</time>; menu and footer as they were then",
            frame.group(1),
        ), frame.group(1)
        #: Beside the printed fingerprint, and covered by it.
        assert re.search(
            r'<code class="fp"><!--fingerprint-->[0-9a-f]{64}<!--/fingerprint--></code></p>'
            r'<p data-fingerprint-covers="">',
            page,
        ), rel
        assert COVERS in _text(page) and fingerprint.check(data)[0], rel
    receipt = sorted((root / "pages" / "runs").glob("*/receipt.html"))[0].read_text(encoding="utf-8")
    assert COVERS in _text(receipt)
    listed = (root / "pages" / "executions-all.html").read_text(encoding="utf-8")
    assert "data-sealed-frame" not in listed and COVERS not in _text(listed)


def test_each_section_fixed_at_sealing_is_labelled_and_links_to_it_now(tmp_path, examined):
    from tests.test_checks import _require_installed

    _require_installed()
    root = tmp_path / "console"
    root.mkdir()
    _build(sys.executable, _runs(tmp_path, "day-1", "day-2"), root, "day-1", "day-2")
    labelled = 0
    for rel, data in _sealed(root).items():
        page = data.decode("utf-8")
        #: Each label stands right before the section it is about, and links to that part of the run's unsealed page.
        for m in re.finditer(
            r'<p class="as-at" data-as-at="([a-z-]+)"><a href="compared\.html#as-at-\1">As it is now</a></p>'
            r'<(\w+)[^>]*data-section="\1"',
            page,
        ):
            labelled += 1
            now = (root / "pages" / Path(rel).parent / "compared.html").read_text(encoding="utf-8")
            assert f'<div id="as-at-{m.group(1)}" data-as-at-now="{m.group(1)}">' in now, (rel, m.group(1))
        #: When the page was sealed is said once, in its head, with the way to the run as it is now.
        once = re.findall(
            r'<p class="sealed-line">As at sealing, <time [^>]+>[^<]+</time>\. '
            r'<a href="compared\.html">As it is now</a></p>',
            page,
        )
        assert len(once) == (1 if 'class="as-at"' in page else 0) and _text(page).count("As at sealing") == len(once), (
            rel
        )
    examined(labelled, "labelled sections")
    case = {rel: data.decode("utf-8") for rel, data in _sealed(root).items() if rel.endswith("/case.html")}
    assert all('data-as-at="what-changed"' in page for page in case.values()), "What changed? is not labelled"
    for now in (root / "pages" / "runs").glob("*/compared.html"):
        text = now.read_text(encoding="utf-8")
        assert "<!--fingerprint-->" not in text and "isn't sealed" in _text(text), now


def test_the_upgrade_note_is_on_the_receipt_page_and_in_the_release_notes(tmp_path, examined):
    from tests.test_checks import _require_installed

    _require_installed()
    root = tmp_path / "console"
    root.mkdir()
    _build(sys.executable, _runs(tmp_path, "day-1"), root)
    receipt = _text(sorted((root / "pages" / "runs").glob("*/receipt.html"))[0].read_text(encoding="utf-8"))
    notes = re.sub(r"\s+", " ", (REPO / "CHANGELOG.md").read_text(encoding="utf-8"))
    said = (
        "Runs lists are no longer sealed at all.",
        "so a fingerprint printed by 0.9.x can be stale before any upgrade.",
        "A page last sealed by 0.9.x keeps that seal: 1.0 serves it as it is.",
        "it is not compared with a fingerprint a reader wrote down.",
        "its record digest, and its receipt's signature",
    )
    examined(len(said), "lines of the upgrade note")
    for line in said:
        assert line in receipt, line
        assert line in notes, line


def test_with_neighbours_on_a_sealed_page_s_neighbours_section_is_labelled_and_links_to_it_now(examined):
    from onetrace_console import sealed

    section = '<section data-section="neighbours" class="neighbours"><h2>2 neighbours</h2></section>'
    page = f'<main><section data-section="record"><p>run</p></section>{section}</main>'
    labelled = sealed.as_at(page, "2026-11-25T00:00:00+00:00")
    examined(1, "a sealed page with neighbours on")
    assert re.search(
        r'<p class="as-at" data-as-at="neighbours">As at sealing, <time [^>]+>[^<]+</time>\. '
        r'<a href="compared\.html#as-at-neighbours">As it is now</a></p><section data-section="neighbours"',
        labelled,
    ), labelled
    now = sealed.compared_body(page)
    assert '<div id="as-at-neighbours" data-as-at-now="neighbours"><h2>' in now


def test_every_section_a_sealed_page_draws_is_the_run_s_own_record_or_labelled(tmp_path, examined):
    """A section a sealed page draws is the run's own record (`sealed.RECORD`), fixed when the run was recorded, or
    labelled "As at sealing" (`sealed.AS_AT`); a new section can't slip onto a sealed page unlabelled."""
    from onetrace_console import sealed
    from tests.test_checks import _require_installed

    _require_installed()
    root = tmp_path / "console"
    root.mkdir()
    _build(sys.executable, _runs(tmp_path, "day-1", "day-2"), root, "day-1", "day-2")
    found: dict[str, set[str]] = {}
    for rel, data in _sealed(root).items():
        page = data.decode("utf-8")
        for _name, start, end in reversed(sealed._found(page)):
            page = page[:start] + page[end:]
        for name in re.findall(r'data-section="([^"]+)"', page):
            found.setdefault(name, set()).add(Path(rel).name)
    examined(len(found), "sections drawn on sealed pages outside the labelled ones")
    assert found, "no sealed page was read"
    stray = {name: sorted(pages) for name, pages in found.items() if name not in sealed.RECORD}
    assert stray == {}, stray
    assert not set(sealed.RECORD) & set(sealed.AS_AT)
