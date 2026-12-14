"""A connection string that can't be read stops the console with one line of its own, naming the setting, never the
string.

psycopg's error for a string it can't read quotes it, whole for a malformed URI, and a connection string may hold a
password. On Azure, a Key Vault secret still holding a placeholder made each start crash with the driver's error and
a traceback. Now the console says which setting (`index.dsn` or `replicas.dsn`, with its variable) can't be read,
that its text isn't shown, and exits 1, before any database is reached. (The Azure guide's part is
tests/test_dsn_unreadable.py, which reads the guide.)
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


INDEX, REPLICAS = "ONETRACE_CONSOLE_INDEX__DSN", "ONETRACE_CONSOLE_REPLICAS__DSN"


UNREADABLE = [
    "postgresql://console@[db.example/onetrace?password=secret123",  # a malformed URI: the driver quotes all of it
    "host=db.example user=console password=secret123 sslmode",  # key=value, cut short
    "unset password=secret123",  # the placeholder the guide's first step sets, with a password beside it
]


def _start(tmp_path: Path, variable: str, dsn: str) -> subprocess.CompletedProcess:
    from onetrace_console.config import ENV_VAR
    from onetrace_console.device_cookie import create_key
    from onetrace_console.serve import ACCOUNTS_DIRNAME

    #: A store with its device key, so the start reaches its databases and nothing else stops it first.
    assert create_key(tmp_path / "store" / ACCOUNTS_DIRNAME) is True
    env = {k: v for k, v in os.environ.items() if k not in (ENV_VAR, INDEX, REPLICAS)}
    env["PYTHONPATH"] = str(REPO / "src")
    (tmp_path / "config.json").write_text(json.dumps({}), encoding="utf-8")
    env[ENV_VAR] = str(tmp_path / "config.json")
    env[variable] = dsn
    return subprocess.run(
        [sys.executable, "-m", "onetrace_console", "serve"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


@pytest.mark.parametrize("dsn", UNREADABLE, ids=["uri", "key-value", "placeholder"])
@pytest.mark.parametrize(("variable", "setting"), [(REPLICAS, "replicas.dsn"), (INDEX, "index.dsn")])
def test_an_unreadable_connection_string_stops_the_console_naming_the_setting_never_the_string(
    tmp_path, variable, setting, dsn
):
    got = _start(tmp_path, variable, dsn)
    said = got.stdout + got.stderr
    assert "secret123" not in said, said
    assert got.returncode == 1, said
    assert "Traceback" not in said, said
    refusals = [line for line in got.stderr.splitlines() if line.startswith("refusing to start: ")]
    assert len(refusals) == 1, got.stderr
    assert f"{setting} ({variable}) can't be read as a PostgreSQL connection string" in refusals[0], refusals
