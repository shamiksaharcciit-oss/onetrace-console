"""Neighbours by input's embedder is the `neighbours` extra again, so the console installs on every platform.

onnxruntime has no build for Intel macOS, musl Linux or glibc older than 2.28, and no sdist: as a required dependency (1.2.0)
it stopped `pip install onetrace-console` there. With the embedder in the extra:

1. The wheel's metadata asks for onnxruntime, tokenizers and numpy only under `extra == "neighbours"`.
2. In a fresh environment with the console and not the extra: the console imports and answers its version; a start on
   this machine fetches nothing (`neighbours.installed()` is the switch in `_neighbours_by_default`); and neighbours'
   setup page says it isn't installed, gives `pip install "onetrace-console[neighbours]"`, and names the platforms the
   extra has no build for.
With the extra, 1.2's default is unchanged (tests/test_neighbours_default.py, in this suite's own environment).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from tests.export_tree import is_public_export

REPO = Path(__file__).resolve().parent.parent
EMBEDDER = ("onnxruntime", "tokenizers", "numpy")


def _wheel(tmp_path: Path) -> Path:
    """The console's wheel, built from a copy of this tree's tracked files (its metadata is pyproject.toml's, the same in
    the export), by the tree's own backend."""
    tree = tmp_path / "tree"
    listed = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, capture_output=True, check=True).stdout
    for rel in filter(None, listed.decode("utf-8").split("\0")):
        if (REPO / rel).is_file():
            (tree / rel).parent.mkdir(parents=True, exist_ok=True)
            (tree / rel).write_bytes((REPO / rel).read_bytes())
    dist = tmp_path / "dist"
    dist.mkdir()
    build = "import sys; sys.path.insert(0, 'tools/build_backend'); import reproducible_sdist as b; print(b.build_wheel(sys.argv[1]))"
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    out = subprocess.run(
        [sys.executable, "-c", build, str(dist)], cwd=tree, capture_output=True, text=True, env=env, check=True
    )
    return dist / out.stdout.strip().splitlines()[-1]


def _requires(wheel: Path) -> list[str]:
    with zipfile.ZipFile(wheel) as z:
        meta = next(n for n in z.namelist() if n.endswith(".dist-info/METADATA"))
        text = z.read(meta).decode("utf-8")
    return [line.split(":", 1)[1].strip() for line in text.splitlines() if line.startswith("Requires-Dist:")]


def test_the_wheel_asks_for_the_embedder_under_the_neighbours_extra_only(tmp_path, examined):
    requires = _requires(_wheel(tmp_path))
    examined(len(requires), "Requires-Dist lines")
    for name in EMBEDDER:
        lines = [r for r in requires if r.split(";")[0].strip().lower().startswith(name)]
        assert lines, (name, "is in no Requires-Dist line")
        assert all(r.replace(" ", "").endswith(';extra=="neighbours"') for r in lines), (name, lines)


#: Run in the fresh environment: the console's version, a start's default on this machine, and the setup page's words.
_PROBE = r"""
import json, sys, tempfile
from pathlib import Path
import onetrace_console
from onetrace_console import neighbours, serve
from onetrace_console.config import Config
from onetrace_console.neighbours import fetching, pages
from onetrace_console.store import Store

started = []
fetching.start = lambda *a, **k: started.append(a)
root = Path(tempfile.mkdtemp())
store = Store(root / "store")
serve._neighbours_by_default(store, root / "pages", Config(host="127.0.0.1"))
print(json.dumps({"version": onetrace_console.__version__, "installed": neighbours.installed(),
                  "started": len(started), "page": pages.missing_page()}))
"""


def test_without_the_extra_the_console_starts_fetches_nothing_and_says_how_to_add_it(tmp_path, examined):
    if is_public_export():
        pytest.skip("installs from this repository's wheel cache, which a public tree doesn't hold")
    cache = REPO / ".wheel-cache"
    assert cache.is_dir() and any(cache.glob("*.whl")), (
        "the wheel cache is not ready: python tools/fetch_wheel_cache.py"
    )
    wheel = _wheel(tmp_path)
    venv = tmp_path / "venv"
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
    py = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PIP_INDEX_URL", "PIP_EXTRA_INDEX_URL")}
    installed = subprocess.run(
        [str(py), "-m", "pip", "install", "--no-index", "--find-links", str(cache), str(wheel)],
        capture_output=True,
        text=True,
        env=env,
    )
    assert installed.returncode == 0, installed.stdout[-1500:] + installed.stderr[-1500:]
    have = subprocess.run([str(py), "-m", "pip", "list", "--format=json"], capture_output=True, text=True, env=env)
    names = {d["name"].lower() for d in json.loads(have.stdout)}
    examined(len(names), "distributions installed")
    assert not names & set(EMBEDDER), sorted(names & set(EMBEDDER))
    probe = subprocess.run([str(py), "-I", "-c", _PROBE], capture_output=True, text=True, env=env, cwd=tmp_path)
    assert probe.returncode == 0, probe.stderr[-2000:]
    got = json.loads(probe.stdout.strip().splitlines()[-1])
    assert got["installed"] is False and got["started"] == 0, got
    page = got["page"]
    assert "Neighbours by input isn&#x27;t installed" in page or "Neighbours by input isn't installed" in page, page[
        :400
    ]
    #: The install line: `pip install` and the console with the extra; installed from a wheel file, as here, it names that
    #: wheel (`install_from`), so the same build is installed again with the extra.
    line = page.split('data-neighbours="install">', 1)[1].split("</code>", 1)[0]
    assert line.startswith("pip install &quot;onetrace-console[neighbours]"), line
    assert "Intel macOS" in page and "musl Linux" in page and "glibc 2.28" in page
