"""The names Windows cannot hold, said by one function (`windows_names.reason`) that every place asking uses.

1. On any host it names each kind Windows refuses: a device name (with or without an extension, any case), a
   reserved or control character, a ':' after the start, a trailing dot or space, the 8.3 short-name shape; and
   passes a name Windows holds.
2. Ingest asks it only on Windows, as before: on Linux a delivery with such a name is stored, unchanged; on Windows
   ingest's reason is the function's.
3. A stored record's paths read alike on every host: reading a record asks no host's rules for a name (on Windows
   such a path is refused where it becomes a file, tests/test_windows_names_read.py).
4. A run holding such names says so on its receipt page, on any host, naming them; a run holding none says nothing.
"""

from __future__ import annotations

import html
import re

import pytest

from tests.test_fourth_review_fixes import WINDOWS_ONLY, _with_note
from tests.test_materialise_windows_names import a_windows_disk  # noqa: F401 (a fixture, used by name)
from tests.test_windows_names_read import _HostOs, _stored

#: The Windows-only names of `test_fourth_review_fixes`, but its path-length one (a host's room, not a name's rule).
NAMES = [n for n in WINDOWS_ONLY if len(n) < 200] + ["notes/RECEIP~1.JSO", "notes/CONIN$", "notes/x.json "]
HOLDS = ["notes/a.txt", "notes/contents.txt", "notes/con-artist.txt", "notes/nul1.txt", "notes/x~y.txt"]


def _delivered_as_on_linux(monkeypatch) -> dict:
    """Ingest taken for Linux's where it asks (a stand-in for its `os`, named "posix"; the process's own `os` stays this
    host's), and the delivery staged for the verifier without the names Windows can't hold: each is recorded, path to
    bytes, never written, so none reaches a Windows disk. The verifier reads the files a run's chain names, never a
    note, so it says what it says of the whole delivery."""
    from onetrace_console import ingest, windows_names

    held: dict = {}
    staged = ingest.write_delivery

    def write_delivery(files, dest):
        held.update({p: b for p, b in files.items() if windows_names.reason(p)})
        return staged({p: b for p, b in files.items() if not windows_names.reason(p)}, dest)

    monkeypatch.setattr(ingest, "os", _HostOs("posix"))
    monkeypatch.setattr(ingest, "write_delivery", write_delivery)
    return held


def _laid_out_with_the_names_windows_holds(monkeypatch) -> dict:
    """A stored run laid out (`checks.materialise`, where a check and the pages lay it out) with each name Windows can
    hold, by the console's own code on this host; each other name is recorded, path to bytes, never written."""
    from dataclasses import replace

    from onetrace_console import checks, windows_names

    held: dict = {}
    lay_out = checks.materialise

    def materialise(run, store, dest):
        held.update({p: store.get(k) for p, k in run.listing if windows_names.reason(p)})
        return lay_out(
            replace(run, listing=tuple(e for e in run.listing if not windows_names.reason(e[0]))), store, dest
        )

    monkeypatch.setattr(checks, "materialise", materialise)
    return held


def test_it_names_each_kind_on_any_host_and_passes_a_name_windows_holds(examined):
    from onetrace_console import windows_names

    examined(len(NAMES) + len(HOLDS), "names")
    for name in NAMES:
        assert windows_names.reason(name), name
    for name in HOLDS:
        assert windows_names.reason(name) is None, name


@pytest.mark.usefixtures("a_windows_disk")
def test_on_linux_ingest_stores_such_a_name_as_before(files, store, monkeypatch, examined):
    from onetrace_console.ingest import Accepted, accept
    from tests.conftest import make_tar

    held = _delivered_as_on_linux(monkeypatch)
    result = accept(make_tar(_with_note(files, "notes/con.txt")), store)
    examined(1, "a delivery")
    assert isinstance(result, Accepted), result
    assert "notes/con.txt" in dict(result.run.listing) and held == {"notes/con.txt": b"a note\n"}


def test_on_windows_ingest_s_reason_is_the_function_s(monkeypatch, examined):
    from onetrace_console import ingest, windows_names

    monkeypatch.setattr(ingest, "os", _HostOs("nt"))
    examined(len(NAMES), "names")
    for name in NAMES:
        assert ingest._unholdable(name) == windows_names.reason(name), name


def test_a_record_s_path_reads_the_same_on_windows_as_on_linux(monkeypatch, examined):
    """Reading a record asks no host's rules for a name: its paths are names only, never opened as files, so a
    record parses alike on every host. Windows' rules are asked where a path becomes a file
    (tests/test_windows_names_read.py)."""
    from onetrace_console import store as store_module

    examined(len(NAMES), "paths")
    for name in NAMES:
        monkeypatch.setattr(store_module, "os", _HostOs("posix"))
        assert store_module._outside(name) == "", name
        monkeypatch.setattr(store_module, "os", _HostOs("nt"))
        assert store_module._outside(name) == "", name


@pytest.mark.usefixtures("a_windows_disk")
def test_a_run_holding_such_names_says_so_on_its_receipt_page(files, tmp_path, monkeypatch, examined):
    """The names given to the store through its own writer, as a store a console wrote on Linux holds them (on Windows
    the tar filter itself refuses `notes/a:b.txt` on delivery), and the run laid out, for its check and its pages, with
    each name Windows can hold; each other is recorded, never written, so it reaches no disk on either host. The
    verifier and the viewer read the files a run's chain names, never a note; the page says the run's names from its
    listing."""
    from onetrace_console import run_index, windows_names
    from onetrace_console.checks import run_and_record
    from onetrace_console.pages import render_execution
    from onetrace_console.receipt_page import RECEIPT
    from onetrace_console.store import Store

    at = "2026-11-26T00:00:00+00:00"
    held = _laid_out_with_the_names_windows_holds(monkeypatch)

    def receipt_page(names: tuple, folder: str) -> str:
        #: Each run in a store of its own: the two share a run id, and one store holds one run under it.
        store = Store(tmp_path / folder)
        run = run_and_record(store.get_run(_stored(files, store, names)), store, ran_at=at)
        with run_index.drawing(run_index.build(store)):
            return dict(render_execution(store.get_run(run.key), store, generated_at=at).pages)[RECEIPT]

    page = receipt_page(("notes/con.txt", "notes/a:b.txt"), "held")
    other = receipt_page(("notes/a.txt",), "plain")
    examined(2, "runs")
    assert set(held) == {"notes/con.txt", "notes/a:b.txt"}, held
    said = re.search(r'<p data-section="windows-names">(.*?)</p>', page, re.S)
    assert said, "the receipt page says the run holds names Windows can't hold"
    text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", said.group(1))).split())
    assert windows_names.LINE.format(n=2) in text and "notes/con.txt" in text and "notes/a:b.txt" in text
    assert 'data-section="windows-names"' not in other
