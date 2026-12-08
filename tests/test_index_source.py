"""Where the Runs page and the search read the run index from (`index_source`): with no index named, the run index
beside the store, as the folder console always has, and nothing of the index imported; with one named that can't be
read, the same, said on the standard error without the connection string and on the page above the list; with one
read, the page's foot says when it was built. Against a PostgreSQL in tests/test_index_pg.py."""

from __future__ import annotations

import json
import re
import sys

import pytest

from onetrace_console import index_cli, index_source, run_index
from onetrace_console.ingest import accept
from onetrace_console.store import Store


def _written(tmp_path, delivery):
    s = Store(tmp_path / "store")
    run = accept(delivery, s).run
    run_index.write(s, tmp_path)
    return s, run


def test_with_no_index_named_the_pages_read_the_run_index_beside_the_store(tmp_path, delivery, monkeypatch):
    monkeypatch.delenv(index_cli.DSN_VARIABLE, raising=False)
    s, run = _written(tmp_path, delivery)
    before = set(sys.modules)
    assert index_source.read(tmp_path) == run_index.read(tmp_path)
    index_source.arrived(s, run.key)
    assert not {m for m in set(sys.modules) - before if m.split(".")[0] == "psycopg"}


def test_an_index_that_cannot_be_read_is_said_and_the_run_index_beside_the_store_read(
    tmp_path, delivery, monkeypatch, capsys
):
    import pytest

    pytest.importorskip("psycopg")
    secret = "a-password-never-printed"
    monkeypatch.setenv(index_cli.DSN_VARIABLE, f"host=/nonexistent-folder port=1 password={secret} connect_timeout=1")
    s, run = _written(tmp_path, delivery)
    got = index_source.read(tmp_path)
    assert got.pop(index_source.LISTED) == {"from": "fallback", "why": "OperationalError"}
    assert got == run_index.read(tmp_path)
    index_source.arrived(s, run.key)
    err = capsys.readouterr().err
    assert "the index could not be read" in err and "is stored but not indexed" in err
    assert secret not in err


FELL_BACK = "The index could not be read (OperationalError), so this list is read from the run index beside the store."


def _pages(index, store) -> dict[str, str]:
    from onetrace_console import runs_page, search_page

    return {
        "runs": runs_page.body(index, {"page": "all"}, public=False),
        "search": search_page.body(index, "", "", store, public=False),
    }


def _raised_for(broken: str, *, windows: bool = sys.platform == "win32") -> str:
    """The class a closed local port's read raises: refused at once on Linux (OperationalError); on Windows tried
    until connect_timeout, then psycopg's ConnectionTimeout, a kind of OperationalError; a timeout, ConnectionTimeout."""
    return "OperationalError" if broken == "refused" and not windows else "ConnectionTimeout"


def test_a_closed_port_is_expected_as_each_host_says_it(examined):
    """Refused on Linux, a closed port is an OperationalError; on Windows it is tried until connect_timeout and is a
    ConnectionTimeout; a connection that times out is a ConnectionTimeout on both. The expectation follows the host."""
    examined(4, "the class expected, by host and by what is broken")
    assert _raised_for("refused", windows=False) == "OperationalError"
    assert _raised_for("refused", windows=True) == "ConnectionTimeout"
    assert _raised_for("timed out", windows=False) == _raised_for("timed out", windows=True) == "ConnectionTimeout"


@pytest.mark.parametrize("broken", ["refused", "timed out"])
def test_where_the_pages_fell_back_from_the_index_a_line_above_the_list_says_so(
    tmp_path, delivery, monkeypatch, broken, examined
):
    """A closed local port: refused at once on Linux (OperationalError); on Windows, tried until connect_timeout, then
    psycopg's ConnectionTimeout, a kind of OperationalError. The line names the class raised."""
    import pytest

    psycopg = pytest.importorskip("psycopg")
    from html import unescape

    monkeypatch.setenv(index_cli.DSN_VARIABLE, "host=127.0.0.1 port=9 connect_timeout=2 user=nobody dbname=none")
    if broken == "timed out":
        monkeypatch.setattr(
            psycopg, "connect", lambda *a, **k: (_ for _ in ()).throw(psycopg.errors.ConnectionTimeout("timed out"))
        )
    s, run = _written(tmp_path, delivery)
    pages = _pages(index_source.read(tmp_path, store=s), s)
    examined(len(pages), f"pages drawn with the index {broken}")
    for name, page in pages.items():
        said = re.search(FELL_BACK.replace("(OperationalError)", r"\((\w+)\)").replace(".", r"\."), unescape(page))
        assert said, name
        assert issubclass(getattr(psycopg.errors, said.group(1), psycopg.OperationalError), psycopg.OperationalError)
        assert said.group(1) == _raised_for(broken), name
        assert page.index('data-section="index-fallback"') < page.index("</h1>") + 200, name
        assert "Listed from the index" not in page, name


def test_where_the_pages_read_the_index_its_foot_says_when_it_was_built(tmp_path, delivery, monkeypatch):
    from onetrace_console import index_pg

    s = Store(tmp_path / "store")
    accept(delivery, s)
    doc = run_index.build(s)

    class _Conn:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    psycopg = __import__("pytest").importorskip("psycopg")
    monkeypatch.setenv(index_cli.DSN_VARIABLE, "host=stand-in")
    monkeypatch.setattr(psycopg, "connect", lambda *a, **k: _Conn())
    monkeypatch.setattr(index_pg, "run_index_doc", lambda conn, team=None: (doc, "2026-11-22T09:00:00+00:00"))
    for name, page in _pages(index_source.read(tmp_path, store=s), s).items():
        foot = page[page.rindex('<p class="note" data-section="listed-from-index">') :]
        assert foot.startswith('<p class="note" data-section="listed-from-index">Listed from the index, built <time'), (
            name
        )
        assert 'datetime="2026-11-22T09:00:00+00:00"' in foot and foot.endswith(".</p>"), name
        assert "index-fallback" not in page, name


def test_a_folder_console_s_pages_say_neither(tmp_path, delivery, monkeypatch):
    monkeypatch.delenv(index_cli.DSN_VARIABLE, raising=False)
    s, _ = _written(tmp_path, delivery)
    for name, page in _pages(index_source.read(tmp_path, store=s), s).items():
        assert "index-fallback" not in page and "listed-from-index" not in page, name


def test_an_index_host_that_never_answers_is_fallen_back_from_within_the_bound(tmp_path, delivery, monkeypatch):
    import socket
    import threading
    import time

    import pytest

    pytest.importorskip("psycopg")
    bound = getattr(index_source, "CONNECT_SECONDS", 5)
    silent = socket.create_server(("127.0.0.1", 0))
    held: list = []
    threading.Thread(target=lambda: held.append(silent.accept()[0]), daemon=True).start()  # accepted, never answered
    monkeypatch.setenv(index_cli.DSN_VARIABLE, f"host=127.0.0.1 port={silent.getsockname()[1]} dbname=x user=x")
    _written(tmp_path, delivery)
    got: list = []
    reading = threading.Thread(target=lambda: got.append(index_source.read(tmp_path)), daemon=True)
    started = time.monotonic()
    reading.start()
    reading.join(bound + 10)
    took = time.monotonic() - started
    try:
        assert not reading.is_alive(), f"the page still waits for the index after {took:.0f} s"
        assert got[0][index_source.LISTED]["from"] == "fallback" and took < bound + 5, (took, got)
    finally:
        for conn in held:
            conn.close()
        silent.close()
        reading.join(5)


# --------------------------------------------------------------- the index's connect timeout, a setting


def _silent():
    """A local socket that accepts and never answers, and the index's connection string to it."""
    import socket
    import threading

    silent = socket.create_server(("127.0.0.1", 0))
    held: list = []
    threading.Thread(target=lambda: held.append(silent.accept()[0]), daemon=True).start()
    return silent, held, f"host=127.0.0.1 port={silent.getsockname()[1]} dbname=x user=x connect_timeout=30"


def _closed(silent, held) -> None:
    for conn in held:
        conn.close()
    silent.close()


@pytest.mark.parametrize("given, refused", [(2, False), (30, False), (0, True), (2.5, True), ("5", True)])
def test_the_index_connect_timeout_is_a_setting_a_whole_number_of_seconds(tmp_path, given, refused):
    from onetrace_console.config import Config, ConfigError, load

    assert getattr(Config(), "index_connect_timeout_seconds", None) == 5, "the default is 5 seconds"
    path = tmp_path / "c.json"
    path.write_text(json.dumps({"index_connect_timeout_seconds": given}), encoding="utf-8")
    if refused:
        with pytest.raises(ConfigError, match="index_connect_timeout_seconds"):
            load(path)
    else:
        assert getattr(load(path), "index_connect_timeout_seconds", None) == given


def test_the_index_connect_timeout_comes_from_the_environment_too(monkeypatch):
    from onetrace_console.config import load_from_env

    monkeypatch.delenv("ONETRACE_CONSOLE_CONFIG", raising=False)
    monkeypatch.setenv("ONETRACE_CONSOLE_INDEX_CONNECT_TIMEOUT_SECONDS", "3")
    assert getattr(load_from_env(), "index_connect_timeout_seconds", None) == 3


@pytest.mark.parametrize("what", ["readiness", "index check"])
def test_the_setting_bounds_the_readiness_probe_and_the_index_command(tmp_path, delivery, monkeypatch, what):
    """Set to 2 (libpq's least), each gives up on an index host that never answers within it, where the connection
    string's own 30 would have held it, and 5 before the setting."""
    import threading
    import time

    from onetrace_console import serve

    pytest.importorskip("psycopg")
    silent, held, dsn = _silent()
    monkeypatch.setenv(index_cli.DSN_VARIABLE, dsn)
    monkeypatch.setattr(index_source, "CONNECT_SECONDS", 2, raising=False)
    store, _ = _written(tmp_path, delivery)
    got: list = []
    run = (
        (lambda: got.append(serve.readiness(store)))
        if what == "readiness"
        else (lambda: got.append(index_cli.main(["check"], tmp_path)))
    )
    worker = threading.Thread(target=run, daemon=True)
    started = time.monotonic()
    worker.start()
    worker.join(20)
    took = time.monotonic() - started
    try:
        assert not worker.is_alive(), f"{what} still waits for the index after {took:.0f} s"
        assert took < 4, f"{what} gave up after {took:.1f} s, not within the setting's 2"
    finally:
        _closed(silent, held)
        worker.join(5)


def test_a_started_console_s_readiness_probe_gives_up_on_the_index_within_its_setting(tmp_path, delivery):
    """The setting reaches a started console: its `/readyz` answers within it where the index host never answers."""
    import time

    from tests.test_folder_load import _Console, _free_port
    from tools import container_check

    pytest.importorskip("psycopg")
    silent, held, dsn = _silent()
    config = tmp_path / "c.json"
    port = _free_port()
    config.write_text(
        json.dumps({"store_root": str(tmp_path / "root"), "port": port, "index_connect_timeout_seconds": 2}),
        encoding="utf-8",
    )
    #: Sign-in is on by default: the store takes its device key first, as every store does before its first start.
    from onetrace_console.__main__ import main as cli

    (tmp_path / "root").mkdir()
    assert cli(["init-store", str(tmp_path / "root")]) == 0
    c = _Console(tmp_path, "serve", env={"ONETRACE_CONSOLE_CONFIG": str(config), index_cli.DSN_VARIABLE: dsn})
    try:
        c.until("onetrace-console serving on", timeout=120)
        started = time.monotonic()
        status, _headers, body = container_check.fetch(f"http://127.0.0.1:{port}", "/readyz", timeout=30)
        took = time.monotonic() - started
    finally:
        c.stop()
        _closed(silent, held)
    assert status == 503 and b"index" in body, (status, body)
    assert took < 4, f"/readyz waited {took:.1f} s for the index, not the setting's 2"
