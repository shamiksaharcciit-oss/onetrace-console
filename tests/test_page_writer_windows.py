"""On Windows a page's replace meets `PermissionError` while a reader has the page open (WinError 5, or 32): the page
writer, as every atomic write (`store._atomic_write`), tries again for the store's bounded time (`storage._held_back`),
then raises a named error. No page is left half written, and no temporary file is left behind.

Run on any host with the backend's Windows path on and `os.replace` failing as Windows fails it; and on Windows itself
with the page open in a second handle, let go while the write waits.
"""

from __future__ import annotations

import sys
import threading

import pytest

from onetrace_console import storage, store


@pytest.fixture
def windows(monkeypatch):
    monkeypatch.setattr(storage, "_WINDOWS", True)
    monkeypatch.setattr(storage, "BUSY_SECONDS", 0.2)


def _replace_failing(monkeypatch, times: int | None, winerror: int):
    real, calls = store.os.replace, []

    def planted(*args, **kwargs):
        calls.append(args)
        if times is None or len(calls) <= times:
            e = PermissionError(13, "Access is denied", str(args[1]))
            e.winerror = winerror  # type: ignore[attr-defined]
            raise e
        return real(*args, **kwargs)

    monkeypatch.setattr(store.os, "replace", planted)
    return calls


@pytest.mark.parametrize("winerror", [5, 32])
def test_a_page_a_reader_holds_for_a_moment_is_written_after_a_try_again(
    tmp_path, windows, monkeypatch, winerror, examined
):
    page = tmp_path / "pages" / "index.html"
    store._atomic_write(page, b"old")
    calls = _replace_failing(monkeypatch, 2, winerror)
    examined(1, f"a page held twice, WinError {winerror}")
    store._atomic_write(page, b"new")
    assert page.read_bytes() == b"new" and len(calls) == 3
    assert sorted(p.name for p in page.parent.iterdir()) == ["index.html"], "no temporary file left"


@pytest.mark.parametrize("winerror, raised", [(5, PermissionError), (32, storage.Busy)])
def test_a_page_held_past_the_bound_raises_a_named_error_and_keeps_the_old_page(
    tmp_path, windows, monkeypatch, winerror, raised, examined
):
    page = tmp_path / "pages" / "index.html"
    store._atomic_write(page, b"old")
    calls = _replace_failing(monkeypatch, None, winerror)
    examined(1, f"a page held past the bound, WinError {winerror}")
    with pytest.raises(raised) as got:
        store._atomic_write(page, b"new")
    assert "index.html" in str(got.value) and len(calls) > 1
    assert page.read_bytes() == b"old"
    assert sorted(p.name for p in page.parent.iterdir()) == ["index.html"], "no temporary file left"


def test_elsewhere_a_page_is_replaced_in_one_try(tmp_path, monkeypatch, examined):
    monkeypatch.setattr(storage, "_WINDOWS", False)
    page = tmp_path / "pages" / "index.html"
    store._atomic_write(page, b"old")
    calls = _replace_failing(monkeypatch, None, 5)
    examined(1, "a page replace off Windows")
    with pytest.raises(PermissionError):
        store._atomic_write(page, b"new")
    assert len(calls) == 1


@pytest.mark.skipif(sys.platform != "win32", reason="a second handle that blocks a replace is Windows' own")
def test_on_windows_a_page_open_in_a_second_handle_is_replaced_once_it_is_let_go(tmp_path, examined):
    from onetrace_console.serve import _write

    root = tmp_path
    _write(root, "index.html", "<p>old</p>")
    page = root / "pages" / "index.html"
    held = open(page, "rb")  # noqa: SIM115 - held open on purpose, as a reader has it
    threading.Timer(0.3, held.close).start()
    examined(1, "a page open in a second handle")
    _write(root, "index.html", "<p>new</p>")
    assert page.read_bytes() == b"<p>new</p>"
