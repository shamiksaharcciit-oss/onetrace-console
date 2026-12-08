"""Every version the console draws as its own is the package's: pyproject.toml's `[project] version`, read here from the
tree under test. No version is written in this file, so a release that moves the package needs no edit to it.

1. `onetrace_console.__version__` is the package's version, and so are `--version`, the usage's first line, the demo
   folder's name and the version the demo's build record names;
2. every page the public demo serves, each one drawn ahead and one for each path its links lead to: every "onetrace-console
   <version>" in its text is the package's, and every page in the console's frame has the foot's line;
3. a static export's pages, the same;
4. the one sentence no demo page draws, a search over an index in an earlier format, the same.

Each check names the page and the text; each has a sabotage that plants a stale version and is named.
"""

from __future__ import annotations

import html
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from urllib.parse import urlsplit

import onetrace_console
from tests.http_limits import limit
from tests.test_every_drawn_page_is_routed import drawn_pages, links_on
from tests.test_export_static import exported, source  # noqa: F401 - fixtures, requested by name
from tests.test_public_mode import built, served  # noqa: F401 - fixtures, requested by name
from tools import container_check

REPO = Path(__file__).resolve().parent.parent
PACKAGE = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
#: The console's name and the version after it, as a page says them ("onetrace-console 1", "onetrace-console==1") or as
#: the demo folder's name does.
NAMED = re.compile(r"\bonetrace-console(?:-demo-|\s*==\s*|\s+(?:version\s+)?v?)(\d[\w.+!-]*)")
FRAME = re.compile(r'<nav class="frame"[^>]*>.*?</nav>', re.S)
FOOT = re.compile(r"<footer>.*?</footer>", re.S)


def stale() -> str:
    """A version that is not the package's, made from it: its last number one higher."""
    return re.sub(r"\d+(?=\D*$)", lambda m: str(int(m.group()) + 1), PACKAGE)


def shown(page: str) -> str:
    """The page's text, quoted and folded text with it: no style, script or comment, each tag a space."""
    page = re.sub(r"(?s)<(style|script)\b[^>]*>.*?</\1>|<!--.*?-->", " ", page)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))


def named(text: str) -> list[tuple[str, str]]:
    """Each version `text` gives the console: the version, and the words it is in."""
    return [(m.group(1).rstrip(".-"), text[max(0, m.start() - 40) : m.end()].strip()) for m in NAMED.finditer(text)]


def problems(name: str, page: str) -> list[str]:
    """Each version drawn on the page that is not the package's, and a frame without the foot's line."""
    out = [f"{name}: says {words!r}, not {PACKAGE}" for version, words in named(shown(page)) if version != PACKAGE]
    for frame in FRAME.findall(page):
        feet = FOOT.findall(frame)
        if not feet:
            out.append(f"{name}: its frame has no foot")
        out += [f"{name}: its foot names no version: {shown(f)!r}" for f in feet if not named(shown(f))]
    return out


def version_problems(stated: str) -> list[str]:
    return [] if stated == PACKAGE else [f"__version__ is {stated}, pyproject.toml's version is {PACKAGE}"]


def _said(*args: str) -> str:
    out = subprocess.run(
        [sys.executable, "-B", "-m", "onetrace_console", *args],
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "PYTHONPATH": str(REPO / "src")},
    )
    assert out.returncode == 0, out.stdout + out.stderr
    return out.stdout


def addresses(pages: Path) -> tuple[list[str], list[str]]:
    """The addresses of the pages drawn ahead, and of those their links lead to: one for each path, whatever it asks."""
    drawn = drawn_pages(pages)
    linked = {urlsplit(link).path: link for link in links_on(pages, drawn)}
    return drawn, [link for path, link in sorted(linked.items()) if path not in drawn]


def _page(base: str, path: str) -> str | None:
    """The page at `path` as served, or None where what answers is not a page (a record's tar)."""
    status, headers, body = container_check.fetch(base, path, timeout=limit(30))
    assert status == 200, (path, status)
    return body.decode("utf-8") if headers.get("content-type", "").startswith("text/html") else None


# --------------------------------------------------------------------- 1. the package and its commands


def test_the_version_is_the_package_s(examined):
    examined(1, "__version__ against pyproject.toml")
    assert version_problems(onetrace_console.__version__) == []


def test_the_commands_and_the_demo_folder_say_the_package_s_version(examined):
    from onetrace_console.folder_load import DEMO_FOLDER, own_demo_folder

    examined(3, "--version, the usage and the demo folder's name")
    assert _said("--version").strip() == PACKAGE
    assert _said("--help").splitlines()[0] == f"onetrace-console {PACKAGE}"
    assert own_demo_folder() == f"{DEMO_FOLDER}-{PACKAGE}"


def test_the_demo_s_build_record_names_the_package_s_version(built, examined):  # noqa: F811
    from onetrace_console.demo_store import BUILD_RECORD

    records = sorted(built.rglob(BUILD_RECORD))
    examined(len(records), "build records")
    for record in records:
        assert json.loads(record.read_text(encoding="utf-8"))["console_version"] == PACKAGE, record


# --------------------------------------------------------------------- 2. the demo's pages, as served


def test_every_page_the_demo_serves_draws_the_package_s_version(served, examined):  # noqa: F811
    base, folder, _c = served
    drawn, linked = addresses(folder / "store" / "pages")
    pages = {path: page for path in drawn + linked if (page := _page(base, path)) is not None}
    examined(len(pages), "pages the demo serves")
    assert set(drawn) <= set(pages) and len(pages) > len(drawn) and "/" in pages, (len(drawn), len(linked), len(pages))
    found = [p for name, page in pages.items() for p in problems(name, page)]
    assert not found, f"{len(found)} found; first: {found[:5]}"
    unframed = [name for name, page in pages.items() if not FRAME.search(page)]
    assert not unframed, f"{len(unframed)} pages outside the frame; first: {unframed[:5]}"


# --------------------------------------------------------------------- 3. a static export's pages


def test_every_page_of_a_static_export_draws_the_package_s_version(exported, examined):  # noqa: F811
    out, files, _source = exported
    pages = {rel: (out / rel).read_text(encoding="utf-8") for rel in files if rel.endswith(".html")}
    examined(len(pages), "exported pages")
    found = [p for name, page in pages.items() for p in problems(name, page)]
    assert not found, f"{len(found)} found; first: {found[:5]}"
    examined(sum(bool(FRAME.search(p)) for p in pages.values()), "exported pages in the frame")


# --------------------------------------------------------------------- 4. the sentence no demo page draws


def test_the_sentence_about_an_earlier_index_names_the_package_s_version(examined):
    from onetrace_console import run_index, search_page

    said = search_page.no_index(run_index.FORMAT.rpartition("/")[0] + "/0", public=True)
    examined(1, "sentence")
    assert [version for version, _words in named(said)] == [PACKAGE], said


# --------------------------------------------------------------------- the sabotages


def test_sabotage_a_stale_version_is_named_by_page_and_text(served, examined):  # noqa: F811
    old = stale()
    assert old != PACKAGE
    home = _page(served[0], "/")
    foot = f"<div>onetrace-console {PACKAGE}</div>"
    line = re.compile(rf"(Generated .{{0,200}}? by onetrace-console ){re.escape(PACKAGE)}(\.)", re.S)
    examined(4, "planted faults")
    assert foot in home and line.search(home) and problems("/", home) == []
    found = problems("/", home.replace(foot, f"<div>onetrace-console {old}</div>", 1))
    assert len(found) == 1 and found[0].startswith("/: says ") and f"onetrace-console {old}'" in found[0], found
    found = problems("/", line.sub(rf"\g<1>{old}\g<2>", home, count=1))
    assert len(found) == 1 and found[0].startswith("/: says "), found
    assert "Generated " in found[0] and f"by onetrace-console {old}" in found[0], found
    found = problems("/", home.replace(foot, "", 1))
    assert len(found) == 1 and found[0].startswith("/: its foot names no version"), found
    found = problems("/", re.sub(r"(?s)<footer>.*?</footer>", "", home))
    assert found == ["/: its frame has no foot"], found


def test_sabotage_a_version_left_behind_the_package_s_is_caught(monkeypatch, examined):
    monkeypatch.setattr(onetrace_console, "__version__", stale())
    examined(1, "a __version__ that is not pyproject.toml's")
    assert version_problems(onetrace_console.__version__) == [
        f"__version__ is {stale()}, pyproject.toml's version is {PACKAGE}"
    ]
