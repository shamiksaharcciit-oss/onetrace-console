"""How the console signs in to PostgreSQL, for the index (`ONETRACE_CONSOLE_INDEX__DSN`) and the replicas'
coordination (`ONETRACE_CONSOLE_REPLICAS__DSN`): each connection's `auth` setting (`index.auth`, `replicas.auth`).

- **"password"** (the default): the connection string's own password, as always.
- **"entra":** a Microsoft Entra ID token, as Azure Database for PostgreSQL takes with password sign-in off. The
  connection string holds no password. The console asks the platform's managed identity (`AZURE_CLIENT_ID` names it;
  a workload identity where `AZURE_FEDERATED_TOKEN_FILE` is set) for a token for `SCOPE`, through azure-identity (the
  `[azure]` extra), and gives it as the password of each new connection. It reuses a token until `REFRESH_SECONDS`
  before it expires, then fetches another. No other credential is taken: a secret, a certificate or a user's
  password in the environment is refused at start, as is a password in the connection string.

No token and no connection string's password is ever logged, written or shown: the start line names the identity's
client id and the scope (`start`). Every connection the console makes goes through `connect`.
"""

from __future__ import annotations

import os
import threading
import time

#: The two settings' values.
METHODS = ("password", "entra")
#: The scope of a token for Azure Database for PostgreSQL.
SCOPE = "https://ossrdbms-aad.database.windows.net/.default"
#: A token is fetched again this many seconds before it expires.
REFRESH_SECONDS = 300
#: The connections, by their setting's name, and the variable each one's connection string is read from.
VARIABLES = {"index": "ONETRACE_CONSOLE_INDEX__DSN", "replicas": "ONETRACE_CONSOLE_REPLICAS__DSN"}
#: Other credentials azure-identity would take from the environment: refused with "entra".
OTHER_CREDENTIALS = ("AZURE_CLIENT_SECRET", "AZURE_CLIENT_CERTIFICATE_PATH", "AZURE_USERNAME", "AZURE_PASSWORD")

#: The clock tokens expire by (replaced in the tests).
CLOCK = time.time

_methods: dict[str, str] = {"index": "password", "replicas": "password"}
_lock = threading.Lock()
_source: _TokenSource | None = None


class EntraRefused(RuntimeError):
    """Signing in with Entra ID can't be done as set: said at start, naming the setting, and the console doesn't
    start."""


class DsnUnreadable(EntraRefused):
    """A connection string that can't be read as one. Said where `EntraRefused` is, in one line, naming the setting
    and never the string: the driver's own error quotes it, and it may hold a password."""


def readable(which: str, dsn: str) -> None:
    """`DsnUnreadable`, naming `which`'s setting, where `dsn` can't be read as a PostgreSQL connection string."""
    import psycopg
    from psycopg.conninfo import conninfo_to_dict

    try:
        conninfo_to_dict(dsn)
    except psycopg.ProgrammingError:
        raise DsnUnreadable(
            f"{which}.dsn ({VARIABLES[which]}) can't be read as a PostgreSQL connection string; its text isn't shown, "
            f"as it may hold a password"
        ) from None


def _credential(client_id: str, environ):
    """The platform's identity named by `client_id`: a workload identity where its token file is named, else a
    managed identity. Raises EntraRefused where azure-identity isn't installed."""
    try:
        from azure import identity  # type: ignore[import-not-found,import-untyped,unused-ignore]
    except ImportError:
        raise EntraRefused(
            "signing in to PostgreSQL with Entra ID needs azure-identity, which the [azure] extra installs: "
            "install onetrace-console[azure] from requirements-azure.lock"
        ) from None
    if environ.get("AZURE_FEDERATED_TOKEN_FILE"):
        return identity.WorkloadIdentityCredential(client_id=client_id)
    return identity.ManagedIdentityCredential(client_id=client_id)


#: How the credential is made (replaced in the tests by a fake).
CREDENTIAL = _credential


class _TokenSource:
    """One identity's tokens for `SCOPE`, each reused until `REFRESH_SECONDS` before it expires."""

    def __init__(self, client_id: str, credential) -> None:
        self.client_id, self.credential = client_id, credential
        self._token: str | None = None
        self._expires = 0.0
        self._lock = threading.Lock()

    def token(self) -> str:
        with self._lock:
            if self._token is None or self._expires - CLOCK() <= REFRESH_SECONDS:
                got = self.credential.get_token(SCOPE)
                self._token, self._expires = got.token, float(got.expires_on)
            return self._token


def use(config) -> None:
    """Take each connection's `auth` from `config`, at start; tokens are fetched afresh."""
    global _source
    with _lock:
        _methods.update(index=config.index["auth"], replicas=config.replicas["auth"])
        _source = None


def _token_source(environ) -> _TokenSource:
    """The identity's tokens: made once, from `AZURE_CLIENT_ID`, refusing every other credential."""
    global _source
    with _lock:
        if _source is None:
            client_id = environ.get("AZURE_CLIENT_ID", "")
            if not client_id:
                raise EntraRefused("AZURE_CLIENT_ID is not set: it names the managed identity whose token signs in")
            other = [name for name in OTHER_CREDENTIALS if environ.get(name)]
            if other:
                raise EntraRefused(
                    f"{', '.join(other)} is set: Entra ID sign-in to PostgreSQL takes the platform's managed or "
                    f"workload identity alone; unset it"
                )
            _source = _TokenSource(client_id, CREDENTIAL(client_id, environ))
        return _source


def connect(which: str, dsn: str, **kwargs):
    """A connection to the database `dsn` names, for `which` ("index" or "replicas"): with "entra", the token as its
    password."""
    import psycopg

    readable(which, dsn)
    if _methods.get(which) != "entra":
        return psycopg.connect(dsn, **kwargs)
    return psycopg.connect(dsn, password=_token_source(os.environ).token(), **kwargs)


def _has_password(dsn: str) -> bool:
    try:
        from psycopg.conninfo import conninfo_to_dict
    except ImportError:
        return "password" in dsn.lower() or ("@" in dsn and ":" in dsn.split("@", 1)[0].split("//", 1)[-1])
    try:
        return bool(conninfo_to_dict(dsn).get("password"))
    except Exception:  # noqa: BLE001  # a string psycopg can't read: it fails at the first connection, saying so
        return False


def start(config, environ=None) -> list[str]:
    """At start: for each connection with "entra" and a connection string, refuse a password in it, make the
    identity's credential and fetch one token, so a console that can't sign in says why before serving. The lines to
    say, one per such connection; EntraRefused, naming the setting, where it can't. First, for each connection string
    set, whatever its sign-in: DsnUnreadable where it can't be read."""
    environ = os.environ if environ is None else environ
    use(config)
    said = []
    for which, variable in VARIABLES.items():
        if environ.get(variable):
            readable(which, environ[variable])
    for which, variable in VARIABLES.items():
        if getattr(config, which)["auth"] != "entra" or not environ.get(variable):
            continue
        if _has_password(environ[variable]):
            raise EntraRefused(
                f"{which}.auth is entra and {variable} holds a password: with Entra ID the connection string names "
                f"host, dbname, user and sslmode=verify-full, and no password"
            )
        try:
            source = _token_source(environ)
        except EntraRefused as e:
            raise EntraRefused(f"{which}.auth is entra and {e}") from None
        try:
            source.token()
        except Exception as e:  # noqa: BLE001  # any failure of the identity is said, by its kind and words
            raise EntraRefused(
                f"{which}.auth is entra and the managed identity {source.client_id} gave no token for {SCOPE}: "
                f"{type(e).__name__}: {e}"
            ) from None
        said.append(
            f"{which}: signs in to PostgreSQL with an Entra ID token from the managed identity {source.client_id}, "
            f"scope {SCOPE}"
        )
    return said
