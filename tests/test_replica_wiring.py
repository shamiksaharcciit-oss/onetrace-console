"""How a console is set up as one of several replicas (`serve.coordination_for` and the helpers that take its
coordination): with `ONETRACE_CONSOLE_REPLICAS__DSN` unset, as on one console; set, with sessions, the sign-in rate
limit, OIDC flows and forwarding's claims kept in the replicas' database, and the concurrency of password hashes each
process's own; refused for the folder console and a public one; and a replica whose database can't be reached refuses
to start, without its connection string. Nothing here reaches a database; tests/test_replica_pg.py does."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from onetrace_console import serve
from onetrace_console.config import Config

REPO = Path(__file__).resolve().parent.parent


def test_with_no_replicas_named_the_console_is_one(monkeypatch):
    from onetrace_console.oidc_flow import FlowStore
    from onetrace_console.rate_limit import RateLimiter

    monkeypatch.delenv(serve.REPLICAS_DSN_VARIABLE, raising=False)
    assert serve.coordination_for(Config(), folder_mode=False) == (None, None)
    limiters = serve.signin_limiters(Config())
    assert all(isinstance(v, RateLimiter) for k, v in limiters.items() if k != "rate_limit_concurrent_hashes")
    assert isinstance(serve.flow_store_for(None), FlowStore)


def test_with_replicas_named_their_shared_state_is_the_database_s(monkeypatch, tmp_path, examined):
    pytest.importorskip("psycopg")
    from onetrace_console import replica_pg
    from onetrace_console.accounts import AccountStore
    from onetrace_console.rate_limit import ConcurrencyLimiter

    monkeypatch.setenv(serve.REPLICAS_DSN_VARIABLE, "host=/nonexistent-folder")
    coordination, refused = serve.coordination_for(Config(), folder_mode=False)
    assert refused is None and isinstance(coordination, replica_pg.Coordination)
    limiters = serve.signin_limiters(Config(), coordination)
    examined(len(limiters), "sign-in limiters")
    for name, limiter in limiters.items():
        want = ConcurrencyLimiter if name == "rate_limit_concurrent_hashes" else replica_pg.RateLimiter
        assert isinstance(limiter, want), name
    sessions = serve.session_store_for(Config(), AccountStore(tmp_path / "accounts"), coordination=coordination)
    assert isinstance(sessions, replica_pg.SessionStore)
    assert isinstance(serve.flow_store_for(coordination), replica_pg.FlowStore)


@pytest.mark.parametrize("folder_mode, public", [(True, False), (False, True)])
def test_replicas_are_refused_for_the_folder_console_and_a_public_one(monkeypatch, folder_mode, public):
    from dataclasses import replace

    monkeypatch.setenv(serve.REPLICAS_DSN_VARIABLE, "host=/nonexistent-folder")
    coordination, refused = serve.coordination_for(replace(Config(), public=public), folder_mode=folder_mode)
    assert coordination is None and refused is not None
    assert serve.REPLICAS_DSN_VARIABLE in refused[1]


def test_a_replica_whose_database_cannot_be_reached_refuses_to_start_without_its_connection_string(tmp_path):
    pytest.importorskip("psycopg")
    secret = "a-password-never-printed"
    env = {k: v for k, v in os.environ.items() if k not in ("ONETRACE_CONSOLE_CONFIG", serve.REPLICAS_DSN_VARIABLE)}
    env[serve.REPLICAS_DSN_VARIABLE] = f"host=/nonexistent-folder port=1 password={secret} connect_timeout=1"
    env["PYTHONPATH"] = str(REPO / "src")
    got = subprocess.run(
        [sys.executable, "-m", "onetrace_console", "serve"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert got.returncode == 1, got.stderr
    assert "refusing to start: the replicas' database could not be reached" in got.stderr
    assert secret not in got.stderr + got.stdout
