"""`sealed.keep` keeps a held sealed page on anything but "it isn't there". Only `FileNotFoundError` means the page is
to be written. Any other error reading the held page (a `PermissionError` while another process holds it, common on
Windows) is tried again within the store's bounded wait; if it still fails, the page is left exactly as it is, the
log names its path and the error, and the request that needed it is answered with the store's Busy. Never a rewrite.
"""

from __future__ import annotations

import pathlib

import pytest

from onetrace_console import sealed, serve, storage

DRAWN = "<!doctype html><p>drawn again</p><!--fingerprint-->"
HELD = b"<!doctype html><p>sealed at first</p><!--fingerprint-->" + b"a" * 64 + b"<!--/fingerprint-->"


@pytest.fixture
def held(tmp_path, monkeypatch):
    page = tmp_path / "pages" / "runs" / "k1" / "case.html"
    page.parent.mkdir(parents=True)
    page.write_bytes(HELD)
    assert sealed._FILLED.search(HELD), "the fixture's page must read as sealed"
    monkeypatch.setattr(storage, "BUSY_SECONDS", 0.2)
    return page


def _refuse_reading(monkeypatch, page, error, times=None):
    real = pathlib.Path.read_bytes
    left = [times]

    def read_bytes(self):
        if self == page and (left[0] is None or left[0] > 0):
            if left[0] is not None:
                left[0] -= 1
            raise error
        return real(self)

    monkeypatch.setattr(pathlib.Path, "read_bytes", read_bytes)


def test_a_held_page_that_can_t_be_read_is_never_rewritten_and_the_log_names_it(held, tmp_path, monkeypatch, capsys):
    _refuse_reading(monkeypatch, held, PermissionError(13, "in use by another process"))
    with pytest.raises(storage.Busy):
        serve._write(tmp_path, "runs/k1/case.html", DRAWN)
    monkeypatch.undo()
    assert held.read_bytes() == HELD
    err = capsys.readouterr().err
    assert str(held) in err and "PermissionError" in err and "left as it is" in err


def test_an_error_that_passes_within_the_wait_keeps_the_page(held, tmp_path, monkeypatch, examined):
    _refuse_reading(monkeypatch, held, PermissionError(13, "in use"), times=2)
    serve._write(tmp_path, "runs/k1/case.html", DRAWN)
    examined(1, "a page read on the third try")
    monkeypatch.undo()
    assert held.read_bytes() == HELD


@pytest.mark.parametrize("error", [OSError(5, "input/output error"), IsADirectoryError(21, "a folder")])
def test_any_error_but_not_found_keeps_the_page(held, tmp_path, monkeypatch, error, examined):
    _refuse_reading(monkeypatch, held, error)
    examined(1, type(error).__name__)
    with pytest.raises(storage.Busy):
        serve._write(tmp_path, "runs/k1/case.html", DRAWN)
    monkeypatch.undo()
    assert held.read_bytes() == HELD


def test_only_a_page_that_isn_t_there_is_written(tmp_path, monkeypatch, examined):
    target = tmp_path / "pages" / "runs" / "k2" / "case.html"
    examined(1, "a page not there")
    assert sealed.keep(target, DRAWN) is False
    serve._write(tmp_path, "runs/k2/case.html", DRAWN)
    assert target.read_text(encoding="utf-8") == DRAWN


def test_a_request_meeting_the_store_s_busy_is_answered_busy_not_as_an_error(examined):
    handler = serve.Handler.__new__(serve.Handler)
    answered = []
    handler._respond = lambda status, body, kind, extra=None: answered.append((status, body, extra))
    handler._unhandled = lambda: answered.append("unhandled")
    with handler._answering():
        raise storage.Busy("runs/k1/case.html stayed in use by another process for 2 seconds; make the request again")
    examined(len(answered), "answers")
    (status, body, extra), *_ = answered
    assert status == 503 and b"make the request again" in body and ("Retry-After", "1") in (extra or [])
