"""Where a store's bytes are kept: one interface, `Backend`, under `store.Store`, and the folder that is the console's
own backend.

`Store` keeps its rules (an object by the sha256 of its bytes, checked on every read; a run's record written last,
once every object it names is held). A backend only keeps bytes by name:

- `create(name, data)`: write only where nothing is; True if written, False where the same bytes are there already;
  `Differs` where other bytes are.
- `replace(name, data, expect=None)`: write whole; with `expect`, only where the bytes there are still that version
  (`ABSENT` for none), else `Stale`. Gives the new version.
- `read(name)`: (bytes, version), or None where nothing is.
- `list(prefix, after="", limit=1000)`: one page of the names under `prefix`, sorted, each after `after`.
- `delete(name, expect=None)`: remove; with `expect`, only where the bytes there are still that version.

A name is a relative path, its parts joined by `/` (`objects/ab/<sha256>`, `runs/<key>.json`), the same on every
backend, so a store folder copied into a bucket is that bucket's store, and back. A version is the backend's own
word for one state of a name's bytes, compared only for equality: the folder's is the bytes' sha256, S3's its ETag.

A write is whole or not at all on every backend: a reader sees the old bytes or the new, never part. On Windows a
folder's name that another process is reading or replacing can't be replaced, or read, for that moment
(`PermissionError`: a sharing violation, or access denied, which Python's `open` gives as errno 13 with no Windows
error number): the folder backend tries again for up to `BUSY_SECONDS`, then raises `Busy` for a sharing or lock
violation, which says the request can be made again, or, for access denied in either form, the error as it is: a
lasting permission problem gives the same error, so a read's record is then unreadable, never busy. It never waits
without end (docs/design/storage_windows.md).
"""

from __future__ import annotations

import hashlib
import importlib
import os
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Protocol, runtime_checkable

#: `replace` and `delete`'s `expect` for "only where nothing is there yet".
ABSENT = ""
#: The most names one `list` call gives.
PAGE = 1000
#: The folder backend's own files: a write's temporary file, and the lock a conditional write holds. Never a name.
OWN_PREFIX = ".tmp-"
#: On Windows, how long the folder backend tries a name another process holds before it raises `Busy`, and its
#: first and longest wait between tries. The longest is short: readers that keep a name open most of the time leave it
#: free for a moment at a time, and a replace gets through only by trying in one of those moments.
BUSY_SECONDS = 2.0
FIRST_WAIT = 0.001
MOST_WAIT = 0.002
#: Where a `PermissionError` on a name can be another process holding it, for a moment: Windows. Elsewhere it is the
#: folder's own permissions, raised at once.
_WINDOWS = sys.platform == "win32"
#: The errors Windows' `msvcrt.locking` raises where another process holds the lock, as its C runtime numbers them:
#: EACCES for a lock not waited on, EDEADLOCK where its own tries ran out. Any other error is raised at once.
_LOCKED_ERRNOS = (13, 36)
#: Windows' error numbers for a name another process holds: a sharing violation and a lock violation. And access
#: denied, which a replace meets while another process reads the name or moves it (docs/design/storage_windows.md),
#: and which a folder's own permissions give too.
_SHARING_WINERRORS = (32, 33)
_ACCESS_DENIED = 5
#: The C runtime's number for access denied. Python's `open` on Windows goes through it, so a read that meets a sharing
#: violation or access denied while another process replaces the name raises errno 13 with no Windows error number.
_EACCES = 13


class StorageError(RuntimeError):
    """A backend could not do what was asked."""


class Differs(StorageError):
    """`create` found other bytes under the name: a name written once cannot mean two things."""


class Busy(StorageError):
    """A name stayed in use by another process past `BUSY_SECONDS`: nothing was written; the request can be made
    again."""


class Stale(StorageError):
    """A conditional `replace` or `delete` found the bytes changed since the version it was given."""


def name_problem(name: str) -> str | None:
    """Why `name` can't be a backend's name, or None."""
    if not isinstance(name, str) or not name:
        return "a name is a relative path, such as runs/<key>.json"
    if name.startswith("/") or "\\" in name or "\x00" in name:
        return "a name is relative, its parts joined by /"
    parts = name.split("/")
    if any(p in ("", ".", "..") for p in parts):
        return "a name has no empty part, no . and no .."
    if any(p.startswith(OWN_PREFIX) for p in parts):
        return f"a name's part never starts {OWN_PREFIX}"
    if _WINDOWS and any(":" in p for p in parts):
        return "a name's part holds no colon: on Windows C:x is outside the folder and a:b a file's hidden stream"
    return None


def _checked(name: str) -> str:
    why = name_problem(name)
    if why:
        raise StorageError(f"not a name: {name!r}: {why}")
    return name


@runtime_checkable
class Backend(Protocol):
    def create(self, name: str, data: bytes) -> bool: ...

    def replace(self, name: str, data: bytes, expect: str | None = None) -> str: ...

    def read(self, name: str) -> tuple[bytes, str] | None: ...

    def list(self, prefix: str = "", after: str = "", limit: int = PAGE) -> list[str]: ...

    def delete(self, name: str, expect: str | None = None) -> None: ...


def names(backend: Backend, prefix: str = "") -> Iterator[str]:
    """Every name under `prefix`, sorted, page by page."""
    after = ""
    while True:
        page = backend.list(prefix, after=after)
        yield from page
        if len(page) < PAGE:
            return
        after = page[-1]


def exists(backend: Backend, name: str) -> bool:
    """Whether anything is kept under `name`. A backend may answer it without reading the bytes (`has`)."""
    has = getattr(backend, "has", None)
    return bool(has(name)) if callable(has) else backend.read(name) is not None


# --------------------------------------------------------------------------------------------- the folder


def version_of(data: bytes) -> str:
    """The folder backend's version of a name's bytes: their sha256."""
    return hashlib.sha256(data).hexdigest()


class FolderBackend:
    """The store's folder, as console 0.9.x lays it out: each name is the file at that relative path under `root`.

    A write goes to a temporary file in the name's own folder, synced, then moved into place: `create` by a hard link,
    which fails where a file is there already, so two processes creating one name can't both write it; `replace` by
    `os.replace`. A conditional write holds a lock on a file beside the name (`.tmp-lock`) while it reads the version
    and writes, so of two writers given one version, one wins. A replace expecting the name absent writes it by a hard
    link, as `create` does, so of a create and such a replace, one wins too."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)

    def _path(self, name: str) -> Path:
        return self.root.joinpath(*_checked(name).split("/"))

    def has(self, name: str) -> bool:
        return self._path(name).is_file()

    def read(self, name: str) -> tuple[bytes, str] | None:
        path = self._path(name)
        try:
            data = _held_back(name, path.read_bytes)
        except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
            return None
        return data, version_of(data)

    def create(self, name: str, data: bytes) -> bool:
        path = self._path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = _write_temporary(path.parent, data)
        try:
            os.link(tmp, path)
            return True
        except FileExistsError:
            held = path.read_bytes()
            if held != data:
                raise Differs(f"{name} already holds other bytes ({len(held)}, not {len(data)})") from None
            return False
        finally:
            _unlink(tmp)

    def replace(self, name: str, data: bytes, expect: str | None = None) -> str:
        path = self._path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        if expect is None:
            _replace_file(name, path, data)
            return version_of(data)
        with _locked(path.parent):
            held = self.read(name)
            now = ABSENT if held is None else held[1]
            if now != expect:
                raise Stale(f"{name} changed since version {expect or 'absent'} was read")
            if expect == ABSENT:
                _link_new(name, path, data)
            else:
                _replace_file(name, path, data)
        return version_of(data)

    def delete(self, name: str, expect: str | None = None) -> None:
        path = self._path(name)
        if expect is None:
            path.unlink(missing_ok=True)
            return
        if not path.parent.is_dir():
            if expect != ABSENT:
                raise Stale(f"{name} changed since version {expect} was read")
            return
        with _locked(path.parent):
            held = self.read(name)
            if (ABSENT if held is None else held[1]) != expect:
                raise Stale(f"{name} changed since version {expect or 'absent'} was read")
            path.unlink(missing_ok=True)

    def list(self, prefix: str = "", after: str = "", limit: int = PAGE) -> list[str]:
        """The files under `prefix` (a name's beginning, not only a folder's), sorted, after `after`. A folder's
        temporary and lock files are never listed."""
        if prefix and ("\\" in prefix or prefix.startswith("/") or ".." in prefix.split("/")):
            raise StorageError(f"not a prefix: {prefix!r}")
        base, _, _ = prefix.rpartition("/")
        top = self.root.joinpath(*base.split("/")) if base else self.root
        found: list[str] = []
        for dirpath, dirnames, filenames in os.walk(top):
            dirnames[:] = [d for d in dirnames if not d.startswith(OWN_PREFIX)]
            rel = Path(dirpath).relative_to(self.root).as_posix()
            for f in filenames:
                if f.startswith(OWN_PREFIX):
                    continue
                n = f if rel == "." else f"{rel}/{f}"
                if n.startswith(prefix) and n > after:
                    found.append(n)
        return sorted(found)[:limit]


def _write_temporary(folder: Path, data: bytes) -> str:
    fd, tmp = tempfile.mkstemp(dir=str(folder), prefix=OWN_PREFIX)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
    except BaseException:
        _unlink(tmp)
        raise
    return tmp


def _link_new(name: str, path: Path, data: bytes) -> None:
    """Write a name expected absent as `create` writes one, by a hard link that fails where a file is there: `create`
    takes no lock, so a create between the version read and this write makes it `Stale`, never both a success."""
    tmp = _write_temporary(path.parent, data)
    try:
        os.link(tmp, path)
    except FileExistsError:
        raise Stale(f"{name} changed since version absent was read") from None
    finally:
        _unlink(tmp)


def _replace_file(name: str, path: Path, data: bytes) -> None:
    tmp = _write_temporary(path.parent, data)
    try:
        _held_back(name, lambda: os.replace(tmp, path))
    except BaseException:
        _unlink(tmp)
        raise


def _held_kind(e: PermissionError) -> str | None:
    """What a `PermissionError` on Windows can be of another process holding a name: "sharing" for a sharing or lock
    violation (`_SHARING_WINERRORS`), "denied" for access denied, as WinError 5 or as `open`'s errno 13 with no Windows
    error number; None for anything else (another Windows error number, or another errno with none)."""
    code = getattr(e, "winerror", None)
    if code in _SHARING_WINERRORS:
        return "sharing"
    if code == _ACCESS_DENIED or (code is None and e.errno == _EACCES):
        return "denied"
    return None


def _held_back(name: str, attempt):
    """`attempt()`; on Windows, where it meets `PermissionError` for another process holding `name` (`_held_kind`),
    tried again from FIRST_WAIT, doubling to MOST_WAIT between tries, until BUSY_SECONDS have passed. A sharing or lock
    violation is then `Busy`, to be asked again. Access denied, in either form, is tried again the same way: a write
    (a replace) meets it while another process reads or moves the name, and a read meets it while another process
    replaces the file, through `open` as errno 13 alone. Past the bound it is raised as it is: a folder's own
    permissions denying access for good give the same error, and nothing in it tells the two apart, so the real reason
    is said and a read's record is unreadable, never "make the request again". Anything else is raised at once."""
    if not _WINDOWS:
        return attempt()
    deadline = time.monotonic() + BUSY_SECONDS
    wait = FIRST_WAIT
    while True:
        try:
            return attempt()
        except PermissionError as e:
            kind = _held_kind(e)
            if kind is None:
                raise
            left = deadline - time.monotonic()
            if left <= 0:
                if kind == "denied":
                    raise
                raise Busy(_busy_words(name)) from e
        time.sleep(min(wait, left))
        wait = min(wait * 2, MOST_WAIT)


def _busy_words(what: str) -> str:
    return f"{what} stayed in use by another process for {BUSY_SECONDS:g} seconds; make the request again"


def _unlink(path: str) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass


@contextmanager
def _locked(folder: Path) -> Iterator[None]:
    """An exclusive lock on `folder`'s `.tmp-lock`, across processes, held while the block runs."""
    fh = open(folder / f"{OWN_PREFIX}lock", "a+b")
    try:
        if _WINDOWS:
            msvcrt = importlib.import_module("msvcrt")

            fh.seek(0)
            deadline = time.monotonic() + BUSY_SECONDS
            while True:
                try:
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError as e:
                    if e.errno not in _LOCKED_ERRNOS:
                        raise
                    left = deadline - time.monotonic()
                    if left <= 0:
                        raise Busy(_busy_words(f"the lock on {folder.name}/")) from e
                time.sleep(min(MOST_WAIT, left))
            try:
                yield
            finally:
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            #: By name, as msvcrt is above: each module exists on its own platform alone, and mypy checks both.
            fcntl = importlib.import_module("fcntl")

            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    finally:
        fh.close()


def from_settings(settings: dict, root: Path | str) -> Backend:
    """The backend the `storage` setting names (`config.Config.storage`): the store folder `root`, an S3 bucket, or an
    Azure Blob container, each under its prefix. Access to a bucket or a container comes from the platform's identity:
    boto3's own chain, or Azure's default credential (azure-identity, installed beside the `[azure]` extra)."""
    backend = settings.get("backend", "folder")
    if backend == "folder":
        return FolderBackend(root)
    if backend == "s3":
        from onetrace_console.storage_s3 import S3Backend

        return S3Backend(
            settings["bucket"],
            settings.get("prefix", ""),
            endpoint_url=settings.get("endpoint") or None,
            region=settings.get("region") or None,
        )
    if backend == "azure":
        try:
            from azure.identity import (  # type: ignore[import-untyped,import-not-found,unused-ignore]
                DefaultAzureCredential,
            )
        except ImportError:
            raise StorageError(
                "storage.backend azure reads its access from the platform's identity, which needs azure-identity "
                "installed beside the azure extra"
            ) from None
        from azure.storage.blob import ContainerClient

        from onetrace_console.storage_azure import AzureBlobBackend

        client = ContainerClient(settings["account_url"], settings["container"], credential=DefaultAzureCredential())
        return AzureBlobBackend(client, settings.get("prefix", ""))
    raise StorageError(f"not a storage backend: {backend!r}")
