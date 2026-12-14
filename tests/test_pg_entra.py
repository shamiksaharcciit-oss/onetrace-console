"""Signing in to PostgreSQL with a Microsoft Entra ID token (`index.auth`, `replicas.auth`: "password" by default, or
"entra"). With "entra" the connection string holds no password: the console asks the platform's managed identity
(`AZURE_CLIENT_ID`) for a token for Azure Database for PostgreSQL and gives it as the password of each new
connection, reusing it until five minutes before it expires. Held here against a fake credential and a fake
`psycopg.connect`: no Azure account is reached.
"""

from __future__ import annotations

import ast
import contextlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from onetrace_console.config import Config, ConfigError, load


class _Module:
    """`onetrace_console.pg_auth`, imported when first used, so each test meets its absence on its own."""

    def __getattr__(self, name):
        from onetrace_console import pg_auth

        return getattr(pg_auth, name)

    def __setattr__(self, name, value):
        from onetrace_console import pg_auth

        setattr(pg_auth, name, value)


pg_auth = _Module()

SRC = Path(__file__).resolve().parent.parent / "src" / "onetrace_console"
TOKEN = "eyJ0eXAi.TOKEN-THAT-MUST-NEVER-BE-SHOWN"
CLIENT = "11111111-2222-3333-4444-555555555555"
DSN = "host=pg.example.org dbname=onetrace user=onetraceconsole-console sslmode=verify-full"


@pytest.fixture(autouse=True)
def _signed_in_by_password_after():
    """Every test here leaves both connections signing in by password, as the rest of the suite expects."""
    yield
    from onetrace_console import pg_auth as module

    module.use(Config())


class FakeCredential:
    """A managed identity's credential: each token valid `lifetime` seconds from the clock's now."""

    def __init__(self, clock, lifetime: int = 3600, fail: Exception | None = None):
        self.clock, self.lifetime, self.fail, self.asked = clock, lifetime, fail, []

    def get_token(self, *scopes):
        self.asked.append(scopes)
        if self.fail is not None:
            raise self.fail
        return SimpleNamespace(token=f"{TOKEN}-{len(self.asked)}", expires_on=int(self.clock()) + self.lifetime)


@pytest.fixture
def entra(monkeypatch):
    """`index` and `replicas` both "entra", a fake credential, a clock the test moves, and a fake psycopg.connect
    recording each connection's keyword arguments."""
    now = [1_800_000_000.0]
    credential = FakeCredential(lambda: now[0])
    made = []
    monkeypatch.setenv("AZURE_CLIENT_ID", CLIENT)
    for name in ("AZURE_CLIENT_SECRET", "AZURE_CLIENT_CERTIFICATE_PATH", "AZURE_USERNAME", "AZURE_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ONETRACE_CONSOLE_INDEX__DSN", DSN)
    monkeypatch.setenv("ONETRACE_CONSOLE_REPLICAS__DSN", DSN)
    monkeypatch.setattr(pg_auth, "CREDENTIAL", lambda client_id, environ: (made.append(client_id), credential)[1])
    monkeypatch.setattr(pg_auth, "CLOCK", lambda: now[0])
    connected: list[dict] = []
    psycopg = pytest.importorskip("psycopg")
    monkeypatch.setattr(
        psycopg, "connect", lambda dsn, **kw: connected.append({"dsn": dsn, **kw}) or contextlib.nullcontext()
    )
    pg_auth.use(Config(index={"auth": "entra"}, replicas={"auth": "entra"}))
    yield SimpleNamespace(now=now, credential=credential, connected=connected, made=made)
    pg_auth.use(Config())


def test_by_default_both_connections_sign_in_by_password_as_before(monkeypatch, examined):
    psycopg = pytest.importorskip("psycopg")
    connected: list[dict] = []
    monkeypatch.setattr(
        psycopg, "connect", lambda dsn, **kw: connected.append({"dsn": dsn, **kw}) or contextlib.nullcontext()
    )
    assert Config().index == {"auth": "password"} and Config().replicas == {"auth": "password", "enabled": False}
    pg_auth.use(Config())
    pg_auth.connect("index", "postgresql://u:pw@h/db", connect_timeout=5)
    examined(1, "a connection by password")
    assert connected == [{"dsn": "postgresql://u:pw@h/db", "connect_timeout": 5}]
    assert pg_auth.start(Config(), {"ONETRACE_CONSOLE_INDEX__DSN": "postgresql://u:pw@h/db"}) == []


def test_every_connection_the_console_makes_goes_through_the_one_sign_in(examined):
    found = []
    for p in sorted(SRC.glob("*.py")):
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "connect"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "psycopg"
            ):
                found.append(f"{p.name}:{node.lineno}")
    examined(len(found), "psycopg.connect calls")
    assert found and all(f.startswith("pg_auth.py:") for f in found), found


def test_with_entra_the_token_is_each_new_connection_s_password(entra, examined):
    from onetrace_console import index_source, replica_pg

    index_source._connect()
    with replica_pg.Coordination(DSN, replica="r1").connect():
        pass
    examined(len(entra.connected), "connections")
    assert [c["password"] for c in entra.connected] == [f"{TOKEN}-1", f"{TOKEN}-1"]
    assert all(c["dsn"] == DSN for c in entra.connected)
    assert entra.credential.asked == [(pg_auth.SCOPE,)]
    assert pg_auth.SCOPE == "https://ossrdbms-aad.database.windows.net/.default"
    assert entra.made == [CLIENT]


def test_the_token_is_reused_until_five_minutes_before_it_expires_then_fetched_again(entra, examined):
    pg_auth.connect("index", DSN)
    entra.now[0] += 3600 - 301
    pg_auth.connect("index", DSN)
    entra.now[0] += 2
    pg_auth.connect("replicas", DSN)
    pg_auth.connect("index", DSN)
    examined(len(entra.connected), "connections")
    assert [c["password"] for c in entra.connected] == [f"{TOKEN}-1", f"{TOKEN}-1", f"{TOKEN}-2", f"{TOKEN}-2"]


def test_at_start_it_says_the_identity_and_the_scope_and_never_the_token(entra, capsys, examined):
    said = pg_auth.start(Config(index={"auth": "entra"}, replicas={"auth": "entra"}))
    examined(len(said), "lines said")
    assert said == [
        f"index: signs in to PostgreSQL with an Entra ID token from the managed identity {CLIENT}, scope {pg_auth.SCOPE}",
        f"replicas: signs in to PostgreSQL with an Entra ID token from the managed identity {CLIENT}, "
        f"scope {pg_auth.SCOPE}",
    ]
    out = capsys.readouterr()
    assert TOKEN not in "\n".join(said) + out.out + out.err


@pytest.mark.parametrize(
    "which, variable, dsn",
    [
        ("index", "ONETRACE_CONSOLE_INDEX__DSN", "postgresql://console:hunter2@pg.example.org/onetrace"),
        ("replicas", "ONETRACE_CONSOLE_REPLICAS__DSN", DSN + " password=hunter2"),
    ],
)
def test_with_entra_a_password_in_the_connection_string_is_refused_at_start(entra, which, variable, dsn, examined):
    environ = {"AZURE_CLIENT_ID": CLIENT, "ONETRACE_CONSOLE_INDEX__DSN": DSN, "ONETRACE_CONSOLE_REPLICAS__DSN": DSN}
    environ[variable] = dsn
    examined(1, f"{variable} with a password")
    with pytest.raises(pg_auth.EntraRefused, match=rf"{which}\.auth is entra and {variable} holds a password") as e:
        pg_auth.start(Config(index={"auth": "entra"}, replicas={"auth": "entra"}), environ)
    assert "hunter2" not in str(e.value)


def test_an_identity_that_gives_no_token_fails_at_start_with_its_reason(entra, examined):
    entra.credential.fail = RuntimeError("ManagedIdentityCredential: no managed identity endpoint found")
    examined(1, "an unavailable identity")
    with pytest.raises(pg_auth.EntraRefused) as e:
        pg_auth.start(Config(index={"auth": "entra"}))
    said = str(e.value)
    assert "index.auth is entra" in said and CLIENT in said and "no managed identity endpoint found" in said


@pytest.mark.parametrize(
    "environ, why",
    [
        ({}, "AZURE_CLIENT_ID"),
        ({"AZURE_CLIENT_ID": CLIENT, "AZURE_CLIENT_SECRET": "s"}, "AZURE_CLIENT_SECRET"),
        ({"AZURE_CLIENT_ID": CLIENT, "AZURE_USERNAME": "someone"}, "AZURE_USERNAME"),
    ],
)
def test_entra_takes_a_managed_or_workload_identity_and_no_other_credential(monkeypatch, environ, why, examined):
    monkeypatch.setattr(pg_auth, "CLOCK", lambda: 0.0)
    examined(1, f"environment {sorted(environ)}")
    with pytest.raises(pg_auth.EntraRefused, match=why):
        pg_auth.start(Config(replicas={"auth": "entra"}), {**environ, "ONETRACE_CONSOLE_REPLICAS__DSN": DSN})


def test_without_the_azure_extra_entra_is_refused_naming_it(monkeypatch, examined):
    monkeypatch.setitem(sys.modules, "azure.identity", None)
    examined(1, "azure-identity missing")
    with pytest.raises(pg_auth.EntraRefused, match=r"\[azure\] extra"):
        pg_auth.start(Config(index={"auth": "entra"}), {"AZURE_CLIENT_ID": CLIENT, "ONETRACE_CONSOLE_INDEX__DSN": DSN})


def test_a_workload_identity_s_token_file_chooses_the_workload_credential(monkeypatch, examined):
    made = []
    fake = SimpleNamespace(
        ManagedIdentityCredential=lambda **kw: made.append(("managed", kw)),
        WorkloadIdentityCredential=lambda **kw: made.append(("workload", kw)),
    )
    monkeypatch.setitem(sys.modules, "azure.identity", fake)
    pg_auth._credential(CLIENT, {})
    pg_auth._credential(CLIENT, {"AZURE_FEDERATED_TOKEN_FILE": "/var/run/token"})
    examined(len(made), "credentials made")
    assert made == [("managed", {"client_id": CLIENT}), ("workload", {"client_id": CLIENT})]


@pytest.mark.parametrize("value", [{"auth": "kerberos"}, {"auth": "entra", "other": 1}, "entra"])
def test_an_auth_setting_that_is_not_password_or_entra_is_refused(tmp_path, value, examined):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"index": value}), encoding="utf-8")
    examined(1, f"index {value!r}")
    with pytest.raises(ConfigError, match=r"index(\.auth)? must be|unknown index key"):
        load(p)


def test_the_setting_comes_from_the_environment_as_the_deploys_give_it(monkeypatch, examined):
    from onetrace_console.config import load_from_env

    monkeypatch.delenv("ONETRACE_CONSOLE_CONFIG", raising=False)
    monkeypatch.setenv("ONETRACE_CONSOLE_INDEX__AUTH", "entra")
    monkeypatch.setenv("ONETRACE_CONSOLE_REPLICAS__AUTH", "entra")
    examined(1, "the two variables")
    config = load_from_env()
    assert config.index == {"auth": "entra"} and config.replicas == {"auth": "entra", "enabled": False}
