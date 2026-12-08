"""`onetrace-console init-store <store>` writes the store's device key, once, before the console first starts.

The key signs the known-browser cookie the sign-in limiter reads (`device_cookie.py`). It used to be made by the
first console to start, so two replicas starting together could each make one, and the last to write it won: the
other went on signing with a key no one else held. Now a one-off run of `init-store` makes it (the chart's
pre-install Job, a one-off task in each Terraform tree and in the Bicep), and the console refuses a store with no
key, naming the command. A store that already holds a key is refused too, so a second run can't replace a key in use.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from onetrace_console.config import ENV_VAR
from onetrace_console.device_cookie import KEY_NAME, read_key
from onetrace_console.serve import ACCOUNTS_DIRNAME

ROOT = Path(__file__).resolve().parent.parent


def _env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k != ENV_VAR}
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(ROOT / "src"), os.environ.get("PYTHONPATH")]))
    return env


def init_store(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-B", "-m", "onetrace_console", "init-store", *args],
        capture_output=True,
        text=True,
        timeout=120,
        env=_env(),
    )


def key_file(store: Path) -> Path:
    return store / ACCOUNTS_DIRNAME / KEY_NAME


@pytest.fixture
def store(tmp_path: Path) -> Path:
    folder = tmp_path / "data"
    folder.mkdir()
    return folder


def test_it_writes_the_key_and_exits_0(store):
    done = init_store(str(store))
    assert done.returncode == 0, done.stderr
    assert read_key(store / ACCOUNTS_DIRNAME) is not None
    assert len(read_key(store / ACCOUNTS_DIRNAME)) == 32
    if os.name != "nt":
        assert key_file(store).stat().st_mode & 0o777 == 0o600
    #: Nothing but the key is left behind.
    assert sorted(p.name for p in (store / ACCOUNTS_DIRNAME).iterdir()) == [KEY_NAME]


def test_the_key_is_never_shown(store):
    done = init_store(str(store))
    key = key_file(store).read_text(encoding="ascii").strip()
    assert key not in done.stdout and key not in done.stderr


def test_a_store_that_holds_a_key_is_refused_and_its_key_kept(store):
    assert init_store(str(store)).returncode == 0
    before = key_file(store).read_bytes()
    again = init_store(str(store))
    assert again.returncode == 1
    assert str(store) in again.stderr and "already holds a device key" in again.stderr, again.stderr
    assert key_file(store).read_bytes() == before


def test_a_store_folder_that_does_not_exist_is_refused(tmp_path):
    missing = tmp_path / "no-such-store"
    done = init_store(str(missing))
    assert done.returncode == 1
    assert str(missing) in done.stderr
    assert not missing.exists()


@pytest.mark.parametrize("args", [[], ["a", "b"]])
def test_it_takes_exactly_one_store(args):
    done = init_store(*args)
    assert done.returncode == 2
    assert "usage: onetrace-console init-store <store>" in done.stderr


#: Each racer waits for the same go file, then runs init-store with the key it would write fixed to its own value.
RACER = """
import os, sys, time
from pathlib import Path
from onetrace_console import device_cookie, __main__ as cli
go, store, mine = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
device_cookie.secrets.token_hex = lambda n: mine
while not go.exists():
    time.sleep(0.001)
sys.exit(cli.main(["init-store", store]))
"""


def test_two_runs_started_together_one_wins_and_the_key_is_its(tmp_path):
    for round_ in range(12):
        store = tmp_path / f"data-{round_}"
        store.mkdir()
        go = tmp_path / f"go-{round_}"
        values = [f"{2 * round_:02x}" * 32, f"{2 * round_ + 1:02x}" * 32]
        racers = [
            subprocess.Popen(
                [sys.executable, "-B", "-c", RACER, str(go), str(store), v],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=_env(),
            )
            for v in values
        ]
        time.sleep(0.5)
        go.touch()
        codes = [r.wait(timeout=120) for r in racers]
        errs = [r.stderr.read() for r in racers]
        for r in racers:
            r.stdout.close()
            r.stderr.close()
        assert sorted(codes) == [0, 1], (round_, codes, errs)
        winner = values[codes.index(0)]
        assert key_file(store).read_text(encoding="ascii").strip() == winner, round_
        assert sorted(p.name for p in (store / ACCOUNTS_DIRNAME).iterdir()) == [KEY_NAME], round_


def test_where_the_file_system_makes_no_links_the_key_is_still_written_once(store, monkeypatch):
    """A store on a share that makes no hard links (Azure Files over SMB, say): the key's name is created exclusively
    instead, with the same outcome: written once, then refused, and no temporary file left."""
    from onetrace_console import device_cookie

    def no_links(src, dst):
        raise PermissionError(1, "Operation not permitted", str(dst))

    monkeypatch.setattr(device_cookie.os, "link", no_links)
    accounts = store / ACCOUNTS_DIRNAME
    assert device_cookie.create_key(accounts) is True
    first = key_file(store).read_bytes()
    assert read_key(accounts) is not None
    assert device_cookie.create_key(accounts) is False
    assert key_file(store).read_bytes() == first
    assert sorted(p.name for p in accounts.iterdir()) == [KEY_NAME]


# ---------------------------------------------------------------- the console's start


def _config(tmp_path: Path, store: Path, port: int) -> Path:
    """Sign-in on (the key signs its known-browser cookie; a console with sign-in off never reads it), on loopback,
    where a cookie without Secure is allowed."""
    config = tmp_path / "config.json"
    config.write_text(
        json.dumps(
            {
                "host": "127.0.0.1",
                "port": port,
                "store_root": store.as_posix(),
                "sign_in": {"enabled": True, "insecure_cookie_for_local_dev": True},
            }
        ),
        encoding="utf-8",
    )
    return config


@pytest.fixture
def taken_port():
    """A port another socket already listens on: a console that gets as far as listening refuses there."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    try:
        yield sock.getsockname()[1]
    finally:
        sock.close()


def test_the_console_refuses_a_store_with_no_key_naming_init_store(tmp_path, store, taken_port, monkeypatch, capsys):
    from onetrace_console import serve

    monkeypatch.setenv(ENV_VAR, str(_config(tmp_path, store, taken_port)))
    assert serve.main([]) == 1
    err = capsys.readouterr().err
    assert "refusing to start: the store has no device key: run onetrace-console init-store first\n" in err, err
    assert f"fix: run `onetrace-console init-store {store}` once" in err and "Traceback" not in err, err
    #: The console no longer makes one.
    assert read_key(store / ACCOUNTS_DIRNAME) is None
    assert not key_file(store).exists()


def test_a_store_root_that_is_a_file_is_refused_for_that_before_the_key(tmp_path, taken_port, monkeypatch, capsys):
    """An unusable store root is named as itself, never as a missing key: its refusal comes first."""
    from onetrace_console import serve

    root = tmp_path / "data"
    root.write_text("a file where the store root belongs", encoding="utf-8")
    monkeypatch.setenv(ENV_VAR, str(_config(tmp_path, root, taken_port)))
    assert serve.main([]) == 1
    err = capsys.readouterr().err
    assert f"refusing to start: cannot use store_root {root}" in err, err
    assert "device key" not in err and "init-store" not in err, err


def test_a_store_root_with_a_control_character_is_refused_for_that_before_the_key(
    tmp_path, taken_port, monkeypatch, capsys
):
    from onetrace_console import serve

    config = _config(tmp_path, tmp_path / "data", taken_port)
    body = json.loads(config.read_text(encoding="utf-8"))
    body["store_root"] = "data\x00x"
    config.write_text(json.dumps(body), encoding="utf-8")
    monkeypatch.setenv(ENV_VAR, str(config))
    assert serve.main([]) == 1
    err = capsys.readouterr().err
    assert "control character" in err and "store_root" in err, err
    assert "device key" not in err and "init-store" not in err, err


def test_the_console_starts_past_the_key_once_init_store_has_run(tmp_path, store, taken_port, monkeypatch, capsys):
    from onetrace_console import serve

    assert init_store(str(store)).returncode == 0
    before = key_file(store).read_bytes()
    monkeypatch.setenv(ENV_VAR, str(_config(tmp_path, store, taken_port)))
    assert serve.main([]) == 1
    err = capsys.readouterr().err
    #: It got as far as the port, which another socket holds: the key let it by, unchanged.
    assert f"cannot listen on 127.0.0.1:{taken_port}" in err, err
    assert "device key" not in err
    assert key_file(store).read_bytes() == before
