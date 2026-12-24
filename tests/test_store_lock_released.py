"""serve.main releases the store folder's lock when it raises after taking it: the console is gone, so its folder is
free for the next start, in this process or another (on Windows a held lock file can't even be removed; seen as WinError
32 on `.console-lock` when pytest cleared its folders). A lock the process held before the call stays held."""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys

import pytest


class Boom(Exception):
    pass


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _config(tmp_path, monkeypatch):
    from onetrace_console.config import ENV_VAR

    root = tmp_path / "d"
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {"host": "127.0.0.1", "port": _free_port(), "store_root": root.as_posix(), "sign_in": {"enabled": False}}
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv(ENV_VAR, str(path))
    return root


def _another_process_takes(root) -> str:
    """Whether a second process can take the folder's lock now: "True" where it is free."""
    got = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; from onetrace_console import store_lock; print(store_lock.hold(sys.argv[1]))",
            str(root),
        ],
        capture_output=True,
        text=True,
        env=os.environ.copy(),
        check=True,
    )
    return got.stdout.strip()


def test_a_console_that_raises_after_taking_the_lock_leaves_it_free(tmp_path, monkeypatch, examined):
    from onetrace_console import serve, store_lock

    monkeypatch.setattr(serve.ConsoleServer, "serve_forever", lambda self: (_ for _ in ()).throw(Boom()))
    root = _config(tmp_path, monkeypatch)
    with pytest.raises(Boom):
        serve.main([])
    examined(1, "a console stopped by an error after taking its folder's lock")
    assert (
        (root / store_lock.LOCK_NAME).exists(),
        os.path.realpath(root) in store_lock._HELD,
        _another_process_takes(root),
    ) == (
        True,
        False,
        "True",
    )


def test_a_lock_held_before_the_call_stays_held(tmp_path, monkeypatch, examined):
    from onetrace_console import serve, store_lock

    monkeypatch.setattr(serve.ConsoleServer, "serve_forever", lambda self: (_ for _ in ()).throw(Boom()))
    root = _config(tmp_path, monkeypatch)
    assert store_lock.hold(root)
    try:
        with pytest.raises(Boom):
            serve.main([])
        examined(1, "a console stopped by an error on a folder this process already held")
        assert (os.path.realpath(root) in store_lock._HELD, _another_process_takes(root)) == (True, "False")
    finally:
        store_lock.release(root)
