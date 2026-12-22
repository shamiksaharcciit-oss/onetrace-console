"""Key files on Windows: written, never judged by a mode that can't say who reads them.

Windows reports every file's mode as 0666 (0444 where read-only), whatever its access list holds, and `chmod` sets only
the read-only flag. 1.2.0 judged a key file's privacy by that mode there, so every key write was refused: `init-store`
exited 1, no device key, and signed decisions were refused. On Windows the key is now written, and the console says
once, at start and at the first key, that its privacy rests on the permissions of the folder the store is in. Anywhere
else nothing changes: a key file others could read is refused, as before (tests/test_key_file_modes_behaviour.py).

Windows is simulated here: `private_files._WINDOWS`, new files coming out 0666, and a `chmod` that reports success and
changes nothing, as Windows' does for the mode bits.
"""

from __future__ import annotations

import errno

import pytest

from onetrace_console import __main__ as cli
from onetrace_console import private_files
from onetrace_console.device_cookie import KEY_NAME, create_key, read_key, rotate_key
from tests.test_key_file_modes_behaviour import _attempt, _mount

NOTE = (
    "note: on Windows a key file's privacy rests on the permissions of the folder the store is in: the console can't "
    "read who may open a file from its mode, and sets no access list. Keep the store in a folder only the console's "
    "user can read.\n"
)


@pytest.fixture
def windows(monkeypatch):
    """The file system as Windows shows it to Python, and the console told it is on Windows."""
    _mount(monkeypatch, 0o666, refuses=None)
    monkeypatch.setattr(private_files, "_WINDOWS", True, raising=False)
    monkeypatch.setattr(private_files, "_windows_said", False, raising=False)


def test_init_store_writes_the_device_key_and_says_once_where_its_privacy_rests(windows, tmp_path, capsys, examined):
    got = _attempt(cli.main, ["init-store", str(tmp_path)])
    err = capsys.readouterr().err
    examined(1, "init-store on a simulated Windows file system")
    assert (got, err) == (0, NOTE)
    assert read_key(tmp_path / "accounts") is not None


def test_a_key_is_written_and_rotated_and_the_note_is_said_once_a_process(windows, tmp_path, capsys, examined):
    accounts = tmp_path / "accounts"
    made = _attempt(create_key, accounts)
    first = read_key(accounts)
    rotated = _attempt(rotate_key, accounts)
    examined(2, "a key written, then rotated")
    assert made is True and first is not None
    assert not isinstance(rotated, OSError) and read_key(accounts) not in (None, first)
    assert capsys.readouterr().err == NOTE
    assert sorted(p.name for p in accounts.iterdir()) == [KEY_NAME]


def test_a_decision_s_signing_key_file_is_opened(windows, tmp_path, examined):
    """`decisions.decide` writes the console's signing key into a private file for the decision it makes."""
    import os

    got = _attempt(private_files.open_private, tmp_path / "key.pem")
    examined(1, "a signing key's file")
    assert isinstance(got, int), got
    os.close(got)


def test_elsewhere_a_key_file_others_could_read_is_refused_as_before(monkeypatch, tmp_path, examined):
    """Off Windows, the same file system (0666, a chmod that changes nothing) is refused, and no file is left."""
    _mount(monkeypatch, 0o666, refuses=None)
    monkeypatch.setattr(private_files, "_WINDOWS", False, raising=False)
    got = _attempt(private_files.open_private, tmp_path / "key.pem")
    examined(1, "a key file left 0666 on a POSIX file system")
    assert isinstance(got, private_files.TooOpen), got
    assert not (tmp_path / "key.pem").exists()


@pytest.mark.parametrize("refused", [errno.EPERM, errno.ENOTSUP], ids=["EPERM", "ENOTSUP"])
def test_a_chmod_refused_on_windows_still_writes_the_key(windows, monkeypatch, tmp_path, capsys, refused, examined):
    """Windows' chmod only clears the read-only flag, so the console calls it but never needs it: where it is refused
    (a share that takes no modes), the key is written and the note said, as anywhere else on Windows."""
    _mount(monkeypatch, 0o666, refuses=refused)
    monkeypatch.setattr(private_files, "_WINDOWS", True, raising=False)
    try:
        create_key(tmp_path)
        got: object = read_key(tmp_path) is not None
    except OSError as e:
        got = f"{type(e).__name__}: {e.strerror}"
    examined(1, f"a chmod refused with {errno.errorcode[refused]} on Windows")
    assert got is True
    assert capsys.readouterr().err == NOTE
