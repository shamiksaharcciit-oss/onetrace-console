"""A run record the store cannot read is named as its own row on Home, by its file name and the reason, the same on
Windows as elsewhere; and no page fails for one record.

On Windows the folder store reads a record another process holds under a bounded wait, then says it is Busy
(`storage._held_back`); a read still denied access when the wait runs out is unreadable. Once, a record still held
when the wait ran out escaped as an error: Home and eleven other pages were drawn as failure pages, and the origin
pages, drawn from the run index, were left out. The store names it now as it names an unreadable record (`store._UNREADABLE`).
"""

from __future__ import annotations

import errno
import shutil
from pathlib import Path

import pytest

from tests.test_windows_paths_said import ESC, HOSTILE, RLO

AT = "2026-10-14T12:00:00+00:00"


def _hostile(winerror: int) -> OSError:
    """The error Windows gives, with its own error number; elsewhere the number is never read."""
    e = PermissionError(errno.EACCES, "Permission denied", HOSTILE)
    e.winerror = winerror  # type: ignore[attr-defined]
    return e


def _as_on(host: str, monkeypatch) -> None:
    from onetrace_console import storage

    #: Each case sets the store's Windows path itself, so neither depends on the host it runs on.
    monkeypatch.setattr(storage, "_WINDOWS", host == "windows")
    monkeypatch.setattr(storage, "BUSY_SECONDS", 0.05)


def test_the_linux_case_turns_the_store_s_windows_path_off_on_a_windows_host(monkeypatch, examined):
    """On a Windows host the store's Windows path is on (`storage._WINDOWS`), and a read it cannot make is tried
    again for `BUSY_SECONDS`: the [linux] case turns it off, as the [windows] case sets its own, so its assertion
    holds on either host."""
    from onetrace_console import storage

    monkeypatch.setattr(storage, "_WINDOWS", True)
    monkeypatch.setattr(storage, "BUSY_SECONDS", 2.0)
    _as_on("linux", monkeypatch)
    examined(1, "the [linux] case, as on a Windows host")
    assert storage._WINDOWS is False


def _unreadable(monkeypatch, record: Path, winerror: int) -> None:
    real = Path.read_bytes
    monkeypatch.setattr(
        Path, "read_bytes", lambda self: (_ for _ in ()).throw(_hostile(winerror)) if self == record else real(self)
    )


@pytest.mark.parametrize("host", ["linux", "windows"])
def test_a_record_denied_access_is_the_same_named_row_on_both_hosts(tmp_path, monkeypatch, examined, host):
    from onetrace_console.render import HOME, render_all
    from onetrace_console.store import Store

    _as_on(host, monkeypatch)
    store = Store(tmp_path / "store")
    record = store.root / "runs" / f"{'ab' * 32}.json"
    record.parent.mkdir(parents=True, exist_ok=True)
    record.write_text("{}", encoding="utf-8")
    _unreadable(monkeypatch, record, 5)
    home = render_all(store, generated_at=AT)[HOME]
    examined(1, f"Home with a record denied access, as on {host}")
    assert f"{'ab' * 32}.json: PermissionError: Permission denied" in home
    assert ESC not in home and RLO not in home and "evil" not in home and "C:\\\\" not in home


@pytest.mark.parametrize("host", ["linux", "windows"])
def test_a_record_the_store_cannot_read_is_its_own_row_and_no_page_fails(
    shared_demo, tmp_path, monkeypatch, examined, host
):
    """One record the store cannot read, among the demo's runs: on Windows held by another process past the bound
    (`storage.Busy`), elsewhere denied. On both, Home names it by its file name; no page the record touches is a
    failure page (Home, the counts, pipelines, comparisons, the authorization list, the monitor, incidents and each
    rule's list, drawn through `render.drawn`); and the origin pages, drawn from the run index (`run_index.build`),
    are all there."""
    from onetrace_console.render import HOME, render_all
    from onetrace_console.store import Store

    shutil.copytree(shared_demo["folder"] / "store" / "store", tmp_path / "store")
    #: The origin pages the demo's build drew from these same runs.
    origins = sorted(p.name for p in (shared_demo["folder"] / "store" / "pages").glob("origin-*.html"))
    _as_on(host, monkeypatch)
    record = tmp_path / "store" / "runs" / f"{'cd' * 32}.json"
    record.write_text("{}", encoding="utf-8")
    _unreadable(monkeypatch, record, 32)
    pages = render_all(Store(tmp_path / "store"), generated_at=AT)
    examined(len(pages), f"the demo's pages with one record unreadable, as on {host}")
    said = "Busy: runs/" if host == "windows" else "PermissionError: Permission denied"
    assert f"{'cd' * 32}.json: {said}" in pages[HOME], said
    failed = sorted(n for n, page in pages.items() if 'data-section="page-failed"' in page)
    assert not failed, failed
    assert origins and sorted(n for n in pages if n.startswith("origin-")) == origins
    assert "evil" not in pages[HOME] and "C:\\\\" not in pages[HOME]
