"""On Windows, laying a stored run out refuses a name Windows cannot hold (`checks.materialise`), as ingest's own Windows
check refuses it on delivery (`ingest._unholdable`); on Linux nothing changes.

A store written by a console on Linux can hold such names, since ingest asks Windows' rules only on Windows. Read on
Windows, laying that run out would write to a device or to a name Windows changes. So, on Windows:
1. each case (`NUL`, `con.txt`, `a:b.txt`, a trailing dot, a reserved character, an 8.3 short name) is refused, the
   refusal naming the path and the rule, before anything is written: the folder stays empty, and nothing crashes;
2. checking such a run says it can't be laid out here, naming the path, as any refusal to lay a run out is said;
and on Linux each case is laid out as before.

Each case runs, and holds, on either host: the store is given the name through its own writer, never through ingest,
which refuses it on Windows; the host the code under test asks for is chosen here, as `_as_on` chooses it in
`test_unreadable_record_rows`; and laying a run out "on Linux" reads its paths as a Linux host does
(`PurePosixPath`, never this host's own path rules) and records what it would write, so no such name is ever created
on the disk, on either host.
"""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath

import pytest

from tests.test_fourth_review_fixes import _with_note

CASES = ["notes/NUL", "notes/con.txt", "notes/a:b.txt", "notes/trailing.", "notes/a<b.txt", "notes/RECEIP~1.JSO"]


#: A name every host can hold, delivered in the case's place and then renamed to it in the store.
PLAIN = "notes/plain.txt"

#: Each case's own last part: the names a Windows disk is never given.
UNHOLDABLE = frozenset(PurePosixPath(n).name for n in CASES)

#: The test files whose cases take this host for another, each where the code under test asks.
FAKING = ("test_materialise_windows_names.py", "test_windows_names.py", "test_windows_names_read.py")


@pytest.fixture
def a_windows_disk(monkeypatch, tmp_path_factory):
    """The disk taken for a Windows host's, for a case that runs as on Linux, on either host: a call that would make a
    file or folder with one of the cases' names fails before it is made, as does one that would look such a name up
    under a folder the tests make (their own and the temp folder), as Windows refuses or changes such a name (`a:b.txt`
    is a drive's or a data stream's, `NUL` the null device). So no such name is created on this disk, and a case that
    would create one, or read one with this host's own path rules where it lays a run out, fails here, on Linux too. A
    name only joined to a folder nothing makes, as the tar filter's `/run`, is left to this host's rules."""
    import builtins
    import errno
    import os
    import tempfile

    made_here = tuple(os.path.abspath(f) for f in (tmp_path_factory.getbasetemp(), tempfile.gettempdir()))

    def unholdable(path, anywhere: bool) -> bool:
        try:
            text = os.fsdecode(os.fspath(path))
        except TypeError:
            return False  # a file descriptor, not a name
        if not (anywhere or text.startswith(made_here)):
            return False
        return bool(UNHOLDABLE & set(re.split(r"[\\/]", text)))

    def guarded(call, anywhere: bool):
        def on_a_windows_disk(path, *args, **kwargs):
            if unholdable(path, anywhere):
                raise OSError(errno.EINVAL, "a name a Windows disk is never given", os.fsdecode(os.fspath(path)))
            return call(path, *args, **kwargs)

        return on_a_windows_disk

    for owner, attr, anywhere in (
        (os, "mkdir", True),
        (os, "open", True),
        (builtins, "open", True),
        (os.path, "realpath", False),
        (os, "stat", False),
        (os, "lstat", False),
    ):
        monkeypatch.setattr(owner, attr, guarded(getattr(owner, attr), anywhere))


def _stored(files, store, name: str):
    """A stored run holding `name`, on any host: delivered with a plain name in its place (ingest refuses `name` on
    Windows), then that entry renamed to `name` through the store's own writer, as a store a console wrote on Linux
    holds it."""
    from dataclasses import replace

    from onetrace_console.ingest import Accepted, accept
    from tests.conftest import make_tar

    result = accept(make_tar(_with_note(files, PLAIN)), store)
    assert isinstance(result, Accepted), result
    listing = tuple((name if path == PLAIN else path, key) for path, key in result.run.listing)
    run = replace(result.run, listing=listing)
    store.put_run(run)
    assert (name, dict(result.run.listing)[PLAIN]) in store.get_run(run.key).listing
    return run


class _LinuxPath(PurePosixPath):
    """A path as a Linux host reads it, on any host, and on no disk: `resolve` makes the name plain (nothing under the
    folder exists, so a Linux host's own `resolve` follows no link there), and a folder is never made. On Windows its
    own rules read `a:b.txt` as a drive's, so its `resolve` took that path for one outside the run's folder."""

    def resolve(self, strict: bool = False) -> _LinuxPath:
        import posixpath

        return type(self)(posixpath.normpath(self))

    def mkdir(self, mode: int = 0o777, parents: bool = False, exist_ok: bool = False) -> None:
        return None


def _as_on_linux(monkeypatch) -> dict:
    """This host taken for Linux where the check asks (`checks._on_windows`), its paths read as a Linux host reads them
    (`checks.Path`), and each file laying the run out would write recorded, path to bytes, never written: on a Windows
    host the name would reach a device or be changed."""
    from onetrace_console import checks

    written: dict = {}
    monkeypatch.setattr(checks, "_on_windows", lambda: False)
    monkeypatch.setattr(checks, "Path", _LinuxPath)
    monkeypatch.setattr(checks, "create_exclusively", lambda target, data, named: written.__setitem__(named, data))
    return written


def _as_on_windows(monkeypatch):
    """This host taken for Windows where the check asks: `checks._on_windows`, and the `os` ingest's own Windows check
    reads (its name alone; the process's own paths stay this host's)."""
    import os
    from types import SimpleNamespace

    from onetrace_console import ingest

    monkeypatch.setattr("onetrace_console.checks._on_windows", lambda: True)
    monkeypatch.setattr(ingest, "os", SimpleNamespace(name="nt", path=os.path))


@pytest.mark.parametrize("name", CASES)
def test_on_windows_each_case_is_refused_before_anything_is_written(
    files, store, tmp_path, monkeypatch, name, examined
):
    from onetrace_console.checks import materialise
    from onetrace_console.store import StoreError

    run = _stored(files, store, name)
    _as_on_windows(monkeypatch)
    dest = tmp_path / "laid-out"
    with pytest.raises(StoreError) as e:
        materialise(run, store, dest)
    examined(1, f"a run holding {name}, laid out as on Windows")
    assert repr(name) in str(e.value)
    assert not dest.exists() or not any(dest.rglob("*")), "nothing written"


@pytest.mark.usefixtures("a_windows_disk")
@pytest.mark.parametrize("name", CASES)
def test_on_linux_each_case_is_laid_out_as_before(files, store, tmp_path, monkeypatch, name, examined):
    from onetrace_console.checks import materialise

    run = _stored(files, store, name)
    written = _as_on_linux(monkeypatch)
    dest = tmp_path / "laid-out"
    assert materialise(run, store, dest) == _LinuxPath(dest)
    examined(len(written), f"files of a run holding {name}, laid out as on Linux")
    assert written[name] == b"a note\n" and set(written) == {path for path, _key in run.listing}
    assert not dest.exists(), "recorded, never written"


def test_each_case_is_stored_where_ingest_asks_windows_rules(files, tmp_path, monkeypatch, examined):
    """On a Windows host ingest refuses each case; the store is given it all the same, so every case reaches the code
    under test there."""
    from onetrace_console.store import Store

    _as_on_windows(monkeypatch)
    for i, name in enumerate(CASES):
        assert name in dict(_stored(files, Store(tmp_path / f"store-{i}"), name).listing)
    examined(len(CASES), "cases stored where ingest takes this host for Windows")


@pytest.mark.usefixtures("a_windows_disk")
def test_on_a_windows_host_the_linux_case_takes_the_host_for_linux(files, tmp_path, monkeypatch, examined):
    """With this host taken for Windows, the Linux case still lays each name out, recorded and never written."""
    from onetrace_console.checks import materialise
    from onetrace_console.store import Store

    _as_on_windows(monkeypatch)
    stores = [Store(tmp_path / f"store-{i}") for i in range(len(CASES))]
    stored = [(name, store, _stored(files, store, name)) for name, store in zip(CASES, stores, strict=True)]
    written = _as_on_linux(monkeypatch)
    for i, (name, store, run) in enumerate(stored):
        dest = tmp_path / f"laid-out-{i}"
        materialise(run, store, dest)
        assert name in written and not dest.exists(), name
    examined(len(CASES), "cases laid out as on Linux, on a host taken for Windows")


def test_on_windows_checking_such_a_run_says_it_can_t_be_laid_out_naming_the_path(files, store, monkeypatch, examined):
    from onetrace_console.checks import COULD_NOT_CHECK, run_and_record

    run = _stored(files, store, "notes/NUL")
    _as_on_windows(monkeypatch)
    checked = run_and_record(run, store, ran_at="2026-11-26T00:00:00+00:00")
    examined(1, "a run checked")
    assert checked.check_verdict == COULD_NOT_CHECK
    assert "notes/NUL" in (checked.check_note or "") and "cannot be laid out on this host" in (checked.check_note or "")


def test_no_case_sets_the_process_s_own_os_name(examined):
    """A case takes this host for another by giving a module a stand-in for its `os` (`_HostOs`), never by setting
    `name` on the process's one `os` module: on Windows, `os.name` set to "posix" makes each new `Path` a `PosixPath`,
    which can't be made there."""
    import ast

    found = []
    for name in FAKING:
        tree = ast.parse((Path(__file__).parent / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "setattr" and node.args):
                continue
            target = node.args[0]
            dotted = isinstance(target, ast.Constant) and str(target.value).endswith("os.name")
            on_os = isinstance(target, ast.Name) and target.id == "os" and len(node.args) > 1
            if dotted or (on_os and isinstance(node.args[1], ast.Constant) and node.args[1].value == "name"):
                found.append(f"{name}:{node.lineno}")
    examined(len(FAKING), "test files whose cases take this host for another")
    assert found == [], found
