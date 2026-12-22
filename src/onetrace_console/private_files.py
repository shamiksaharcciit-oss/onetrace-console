"""Files that hold a secret, made so that only the console's own user can read them, on any file system the store
sits on.

A key file is created exclusively with mode 0600, then set to 0600 again before a byte of it is written (the
creation mode passes through the umask, and some file systems ignore it). Where the file system refuses modes
(`chmod` fails with EPERM or ENOTSUP, as an Azure Files share mounted over SMB does), the mode the file actually has
decides: no access for group or other, and the key is written, with one line saying the file system doesn't take
modes; anything broader, and the empty file is removed and the write refused, naming the mount options that make
files come out private. A key that others can read is never written.

On Windows the mode says nothing of who can read a file: Python reports every file as 0666, or 0444 where it is
read-only, whatever its access list holds, and `chmod` sets only the read-only flag. So there a key's privacy is not
judged by its mode, which would refuse every key: the key is written, and the console says once that its privacy rests
on the permissions of the folder the store is in (`say_on_windows`). The standard library sets no access list, so the
console sets none.
"""

from __future__ import annotations

import errno
import os
import stat
import sys
from pathlib import Path

#: The SMB mount options under which a new file comes out 0600 and a new folder 0700, owned by the console's user.
MOUNT_OPTIONS = "file_mode=0600,dir_mode=0700,uid=<the console's user id>,gid=<its group id>"
#: What `chmod` fails with where the file system doesn't take modes.
_NO_MODES = frozenset({errno.EPERM, errno.ENOTSUP, errno.EOPNOTSUPP})
_said = False
#: Windows, where a file's mode can't show who reads it (see above).
_WINDOWS = os.name == "nt"
WINDOWS_NOTE = (
    "note: on Windows a key file's privacy rests on the permissions of the folder the store is in: the console can't "
    "read who may open a file from its mode, and sets no access list. Keep the store in a folder only the console's "
    "user can read."
)
_windows_said = False


def say_on_windows() -> None:
    """On Windows, `WINDOWS_NOTE`, once a process: at start, and at the first key written. Elsewhere nothing."""
    global _windows_said
    if _WINDOWS and not _windows_said:
        _windows_said = True
        print(WINDOWS_NOTE, file=sys.stderr)


class TooOpen(OSError):
    """A key file would be readable by others, and the file system won't make it private."""


def open_private(path: Path) -> int:
    """Create `path`, which must not exist, so only this user can read it, and return its descriptor for writing,
    the file still empty. Raises `TooOpen`, with the empty file removed, where others could read it."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        hold_private(path)
    except BaseException:
        os.close(fd)
        Path(path).unlink(missing_ok=True)
        raise
    return fd


def hold_private(path: Path) -> None:
    """Make `path` 0600, or show that it already gives group and other no access; `TooOpen` where it does. On
    Windows, 0600 as far as it takes it (not read-only), a refusal passed over, and no judgment by the mode
    (`say_on_windows`)."""
    global _said
    if _WINDOWS:
        #: Windows' chmod sets only the read-only flag: called so a key can be replaced later, never to make it
        #: private, so a refusal (a share that takes no modes) stops nothing. The note says where privacy rests.
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        say_on_windows()
        return
    try:
        os.chmod(path, 0o600)
    except OSError as e:
        if e.errno not in _NO_MODES:
            raise
        _refuse_if_open(path)
        if not _said:
            _said = True
            print(
                f"note: the file system under {Path(path).parent} doesn't take file modes; its key files are "
                f"{oct(_mode(path))[2:].zfill(4)}, which no other user can read",
                file=sys.stderr,
            )
        return
    #: A file system can report a mode change it didn't make.
    _refuse_if_open(path)


def _mode(path: Path) -> int:
    return stat.S_IMODE(os.stat(path).st_mode)


def _refuse_if_open(path: Path) -> None:
    mode = _mode(path)
    if mode & 0o077:
        raise TooOpen(
            f"refusing to write a key into {path}: the file system makes it {oct(mode)[2:].zfill(4)}, readable by "
            f"other users, and won't change it. Mount the store so files come out private, e.g. for an SMB share "
            f"(Azure Files): {MOUNT_OPTIONS}",
        )
