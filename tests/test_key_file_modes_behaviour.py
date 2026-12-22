"""A key file is never written where other users could read it, on a file system that refuses modes too.

An Azure Files share mounted over SMB refuses `chmod` (EPERM): the device key's write failed there, and the console
couldn't start. Now the key file is created with mode 0600, set to 0600 again while still empty, and where `chmod` is
refused the mode the file actually has decides: no access for group or other, and the key is written with one note
that the file system doesn't take modes; broader, and nothing is written, no file of it is left, and the refusal
names the mount options that make files come out private. (The templates' mount options are
tests/test_key_file_modes.py's, which reads them.)

The file system is simulated: `os.open` makes the new file the mode such a mount gives it, and `os.chmod` is
refused as SMB refuses it.
"""

from __future__ import annotations

import errno
import os
import stat
import sys

import pytest

from onetrace_console import __main__ as cli
from onetrace_console.device_cookie import KEY_NAME, create_key, read_key, rotate_key

#: POSIX file modes alone: on Windows a key file is never judged by its mode (Windows reports 0666 whatever its access
#: list holds), and tests/test_key_files_on_windows.py holds that path.
pytestmark = pytest.mark.skipif(
    os.name == "nt",
    reason="POSIX file modes: on Windows a key file isn't judged by its mode (test_key_files_on_windows.py)",
)

_real_open, _real_chmod = os.open, os.chmod


def _mount(monkeypatch, gives: int, refuses: int | None = errno.EPERM) -> None:
    """New files come out `gives`; `chmod` fails with `refuses`, or, with None, reports success and changes nothing."""

    def opened(path, flags, mode=0o777, *a, **k):
        fd = _real_open(path, flags, mode, *a, **k)
        if flags & os.O_CREAT:
            _real_chmod(path, gives)
        return fd

    def chmod(path, mode, *a, **k):
        if refuses is not None:
            raise OSError(refuses, os.strerror(refuses), str(path))

    monkeypatch.setattr(os, "open", opened)
    monkeypatch.setattr(os, "chmod", chmod)
    held = sys.modules.get("onetrace_console.private_files")
    if held is not None:
        monkeypatch.setattr(held, "_said", False)


def _attempt(fn, *args):
    try:
        return fn(*args)
    except OSError as e:
        return e


def _mode(path) -> int:
    return stat.S_IMODE(os.stat(path).st_mode)


@pytest.mark.parametrize("refused", [errno.EPERM, errno.ENOTSUP], ids=["EPERM", "ENOTSUP"])
def test_chmod_refused_with_the_file_already_0600_carries_on_and_says_so_once(tmp_path, monkeypatch, capsys, refused):
    _mount(monkeypatch, 0o600, refused)
    first, second = tmp_path / "a" / "accounts", tmp_path / "b" / "accounts"
    assert _attempt(create_key, first) is True
    assert _attempt(create_key, second) is True
    for accounts in (first, second):
        assert read_key(accounts) is not None
        assert _mode(accounts / KEY_NAME) == 0o600
        assert sorted(p.name for p in accounts.iterdir()) == [KEY_NAME]
    err = capsys.readouterr().err
    assert err.count("doesn't take file modes") == 1, err


@pytest.mark.parametrize("refused", [errno.EPERM, errno.ENOTSUP], ids=["EPERM", "ENOTSUP"])
def test_chmod_refused_with_the_file_0644_refuses_and_writes_no_key(tmp_path, monkeypatch, refused):
    _mount(monkeypatch, 0o644, refused)
    accounts = tmp_path / "accounts"
    got = _attempt(create_key, accounts)
    assert isinstance(got, OSError), got
    assert "file_mode=0600" in str(got) and "dir_mode=0700" in str(got), str(got)
    assert list(accounts.iterdir()) == [], "no key, and no part of one, is left where others could read it"


def test_a_chmod_that_reports_success_but_leaves_the_file_0644_is_refused(tmp_path, monkeypatch):
    _mount(monkeypatch, 0o644, None)
    accounts = tmp_path / "accounts"
    got = _attempt(create_key, accounts)
    assert isinstance(got, OSError) and "file_mode=0600" in str(got), got
    assert list(accounts.iterdir()) == []


def test_rotating_where_the_file_would_be_0644_refuses_and_keeps_the_old_key(tmp_path, monkeypatch):
    accounts = tmp_path / "accounts"
    assert create_key(accounts) is True
    old = read_key(accounts)
    _mount(monkeypatch, 0o644)
    got = _attempt(rotate_key, accounts)
    assert isinstance(got, OSError) and "file_mode=0600" in str(got), got
    assert read_key(accounts) == old
    assert sorted(p.name for p in accounts.iterdir()) == [KEY_NAME]


def test_init_store_on_such_a_mount_exits_1_naming_the_mount_options_and_writes_no_key(tmp_path, monkeypatch, capsys):
    _mount(monkeypatch, 0o644)
    got = _attempt(cli.main, ["init-store", str(tmp_path)])
    assert got == 1, got
    err = capsys.readouterr().err
    assert "file_mode=0600" in err and "dir_mode=0700" in err and "Traceback" not in err, err
    assert not (tmp_path / "accounts" / KEY_NAME).exists()


def test_on_a_file_system_that_takes_modes_the_key_is_0600_and_nothing_is_said(tmp_path, capsys):
    accounts = tmp_path / "accounts"
    assert create_key(accounts) is True
    assert _mode(accounts / KEY_NAME) == 0o600
    assert "file modes" not in capsys.readouterr().err
