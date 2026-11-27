"""`onetrace-console index rebuild | check` refuse, with what to do, where no index is named; the connection string is
read from its variable alone and never printed. Their work against a PostgreSQL is in tests/test_index_pg.py."""

from __future__ import annotations

from onetrace_console import index_cli
from onetrace_console.__main__ import main


def test_no_index_named_is_refused_with_its_fix(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv(index_cli.DSN_VARIABLE, raising=False)
    monkeypatch.delenv("ONETRACE_CONSOLE_CONFIG", raising=False)
    monkeypatch.chdir(tmp_path)
    for verb in ("rebuild", "check"):
        assert main(["index", verb]) == 2
        err = capsys.readouterr().err
        assert "refusing: no index is named." in err and index_cli.DSN_VARIABLE in err


def test_anything_but_rebuild_or_check_is_the_usage(capsys):
    assert main(["index", "drop"]) == 2
    assert index_cli.USAGE in capsys.readouterr().err


def test_an_index_that_cannot_be_reached_is_said_without_its_connection_string(tmp_path, monkeypatch, capsys):
    import pytest

    pytest.importorskip("psycopg")
    secret = "a-password-never-printed"
    monkeypatch.setenv(
        index_cli.DSN_VARIABLE, f"host=/nonexistent-folder port=1 user=u password={secret} connect_timeout=1"
    )
    monkeypatch.delenv("ONETRACE_CONSOLE_CONFIG", raising=False)
    monkeypatch.chdir(tmp_path)
    assert main(["index", "check"]) == 2
    got = capsys.readouterr()
    assert "the index could not be reached" in got.err
    assert secret not in got.err + got.out
