"""A sealed page is written whole or not at all. Under never-rewrite a torn sealed page would never be written again
and would fail its own check for good, so every page is written as the store writes its objects: a temporary file in
the same folder, flushed and fsynced, then moved into place. A page that exists is always complete; a temporary file
a crash left behind is cleared at the next start, once it is old enough not to be another replica's write in progress.
"""

from __future__ import annotations

import contextlib
import os
import pathlib
import time
from types import SimpleNamespace

import pytest

from onetrace_console import serve

SEALED = "<!doctype html><title>run</title><p>sealed body</p><!--fingerprint-->\n" + "x" * 4096


def test_a_write_cut_off_leaves_no_page_and_the_next_writes_it_whole(tmp_path, monkeypatch, examined):
    target = tmp_path / "pages" / "runs" / "k1" / "case.html"
    real_write_bytes, real_replace = pathlib.Path.write_bytes, os.replace

    def cut_off(self, data):
        #: A write the machine stops halfway through: half the bytes reach the file.
        real_write_bytes(self, data[: len(data) // 2])
        raise OSError("the machine stopped")

    def stopped(src, dst):
        raise OSError("the machine stopped")

    monkeypatch.setattr(pathlib.Path, "write_bytes", cut_off)
    monkeypatch.setattr(os, "replace", stopped)
    with pytest.raises(OSError, match="the machine stopped"):
        serve._write(tmp_path, "runs/k1/case.html", SEALED)
    examined(1, "a sealed page's write cut off")
    assert not target.exists(), "a torn page was left in place"
    monkeypatch.setattr(pathlib.Path, "write_bytes", real_write_bytes)
    monkeypatch.setattr(os, "replace", real_replace)
    serve._write(tmp_path, "runs/k1/case.html", SEALED)
    assert target.read_bytes() == SEALED.encode("utf-8")
    assert [p.name for p in target.parent.iterdir()] == ["case.html"]


def test_a_temporary_file_a_crash_left_is_cleared_at_start_and_a_fresh_one_is_left(tmp_path, examined):
    pages = tmp_path / "pages"
    (pages / "runs" / "k1").mkdir(parents=True)
    (pages / "teams" / "a" / "runs" / "k2").mkdir(parents=True)
    page = pages / "runs" / "k1" / "case.html"
    page.write_bytes(b"whole")
    old = [pages / "runs" / "k1" / ".tmp-abc123", pages / "teams" / "a" / "runs" / "k2" / ".tmp-def456"]
    fresh = pages / "runs" / "k1" / ".tmp-now789"
    for p in (*old, fresh):
        p.write_bytes(b"half a pa")
    then = time.time() - serve.UNFINISHED_WRITE_SECONDS - 60
    for p in old:
        os.utime(p, (then, then))
    cleared = serve.clear_unfinished_writes(pages)
    examined(len(cleared), "temporary files cleared")
    assert sorted(cleared) == sorted(old)
    assert not any(p.exists() for p in old)
    assert fresh.exists(), "a write another replica may have in progress was taken"
    assert page.read_bytes() == b"whole"


def test_the_start_clears_them_before_it_draws_a_page(tmp_path, monkeypatch, examined):
    said = []
    monkeypatch.setattr(serve, "clear_unfinished_writes", lambda pages: said.append(pages) or [])
    monkeypatch.setattr(serve, "_render_startup_pages_read", lambda *a, **k: said.append("drawn"))
    serve._render_startup_pages(SimpleNamespace(reading=contextlib.nullcontext), tmp_path)
    examined(1, "a start")
    assert said == [tmp_path / "pages", "drawn"]
