"""Coordination between console replicas, in PostgreSQL (section 3 of `docs/design/service.md`): what several console
processes serving one address must agree on, and nothing more. Postgres never holds evidence: the records, the audit
log's chain and its head stay in the store, as on one console.

- **Sessions** (`SessionStore`): a row a session, by the sha256 of its id; any replica reads it. Its CSRF token is
  worked out from the id, so the row never holds it.
- **The sign-in rate limit** (`RateLimiter`): each attempt let through is a row, counted across every replica under a
  lock on its key, in a transaction.
- **OIDC flows** (`FlowStore`): a flow begun on one replica can finish on another; taken once. Its state, nonce and
  PKCE verifier are worked out from the flow's id, so the row holds only where the flow returns to.
- **Ingest's at-most-once** (`claim_ingest`, `release_ingest`): a unique key a run, taken before the run is written;
  the replica that inserts it writes and records the delivery. A delivery taken back (its audit entry refused) lets its
  claim go, so the same delivery sent again is recorded.
- **The forwarding queue's claims** (`claim_forward`, `renew_forward`, `release_forward`): each queued item is claimed
  by one replica at a time, for a lease timed by the database's clock and renewed while its send runs. A trace can be
  sent more than once: where a send outlives its lease (a renewal not reaching the database) or a replica stops between
  sending and marking it sent, another replica sends it again once the lease lapses.
- **The audit log's appends** (`advisory_lock`): serialised by a Postgres advisory lock held around the file lock,
  a transaction's, so a proxy pooling by transaction holds it; a lock lost with its connection mid-append is said.
- **The replicas** (`Replicas`): each replica's row, refreshed every 10 seconds; what can't be shared refuses to start
  where another is live (`others_live`).

Every time here is the wall clock (`time.time()`), processes not sharing a monotonic clock, but for the forwarding
leases, which are the database's (`clock_timestamp()`), so a replica whose clock runs ahead takes no other's claim. The `[postgres]` extra
installs psycopg; nothing here is imported by the folder console, which is one process with no Postgres.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import socket
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace

from onetrace_console.bounded_json import load_json_bounded
from onetrace_console.sessions import CSRF_TOKEN_BYTES, SESSION_ID_BYTES, Session

SCHEMA = """
CREATE TABLE IF NOT EXISTS onetrace_replicas (
    replica text PRIMARY KEY, host text NOT NULL, started double precision NOT NULL, seen double precision NOT NULL
);
CREATE TABLE IF NOT EXISTS onetrace_sessions (
    id_sha256 text PRIMARY KEY, principal text NOT NULL, csrf_token text NOT NULL,
    created double precision NOT NULL, seen double precision NOT NULL, created_ns bigint NOT NULL,
    role text, display_name text NOT NULL, expires_at double precision, teams jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS onetrace_sessions_by_principal ON onetrace_sessions (principal);
CREATE TABLE IF NOT EXISTS onetrace_sign_in_attempts (
    limiter text NOT NULL, key text NOT NULL, at double precision NOT NULL
);
CREATE INDEX IF NOT EXISTS onetrace_sign_in_attempts_by_key ON onetrace_sign_in_attempts (limiter, key, at);
CREATE TABLE IF NOT EXISTS onetrace_sign_in_marks (
    limiter text NOT NULL, key text NOT NULL, mark text NOT NULL, PRIMARY KEY (limiter, key)
);
CREATE TABLE IF NOT EXISTS onetrace_oidc_flows (
    flow_id_sha256 text PRIMARY KEY, flow jsonb NOT NULL, started double precision NOT NULL
);
CREATE TABLE IF NOT EXISTS onetrace_ingests (
    run_key text PRIMARY KEY, replica text NOT NULL, at double precision NOT NULL
);
CREATE TABLE IF NOT EXISTS onetrace_forward_claims (
    destination text NOT NULL, run_key text NOT NULL, replica text NOT NULL, until double precision NOT NULL,
    PRIMARY KEY (destination, run_key)
);
"""

#: A replica is live where its row was refreshed in the last LIVE_SECONDS; each refreshes it every BEAT_SECONDS.
BEAT_SECONDS = 10.0
LIVE_SECONDS = 30.0
#: How long a forwarding claim holds: a send's timeout and more.
FORWARD_LEASE_SECONDS = 120.0
#: The advisory lock key of the audit log's appends: one per console, by the store it serves.
AUDIT_LOCK = "onetrace-console audit log"


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _derived(secret: str, what: str, size: int) -> str:
    """`size` bytes, base64url, that only the holder of `secret` can work out: HMAC-SHA-512 of `what` keyed by it. A row
    is keyed by the sha256 of the secret, never the secret, so nothing in the database gives these."""
    digest = hmac.new(secret.encode("utf-8"), what.encode("ascii"), hashlib.sha512).digest()[:size]
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _lock_key(text: str) -> int:
    """A text as a 64-bit advisory lock key."""
    return int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "big", signed=True)


class Coordination:
    """The coordination database by its connection string: a connection made for each step, so any thread may use it."""

    def __init__(self, dsn: str, replica: str | None = None) -> None:
        self.dsn = dsn
        self.replica = replica or f"{socket.gethostname()}-{secrets.token_hex(4)}"

    @contextmanager
    def connect(self) -> Iterator:
        from onetrace_console import pg_auth

        with pg_auth.connect("replicas", self.dsn) as conn:
            yield conn

    def ensure(self) -> None:
        with self.connect() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (_lock_key("onetrace-console schema"),))
            conn.execute(SCHEMA)
            #: Rows written by an earlier console held these in clear: the tokens are cleared (each is worked out from
            #: its session's id now), and a flow begun before is dropped (begun again by signing in again).
            conn.execute("UPDATE onetrace_sessions SET csrf_token = '' WHERE csrf_token <> ''")
            conn.execute("DELETE FROM onetrace_oidc_flows WHERE flow ? 'verifier'")


# ------------------------------------------------------------------------------------------------- sessions


def _csrf(session_id: str) -> str:
    return _derived(session_id, "csrf token", CSRF_TOKEN_BYTES)


class SessionStore:
    """`sessions.SessionStore`'s calls, its sessions kept as rows: a session made on one replica is accepted on every
    other. The row is keyed by the sha256 of the session id, so the database never holds one a cookie could replay; its
    CSRF token is worked out from the id (`_derived`), so the database never holds that either: the row's csrf_token
    column is kept empty."""

    def __init__(
        self,
        db: Coordination,
        *,
        idle_timeout_seconds: float,
        absolute_timeout_seconds: float,
        max_per_account: int | None = None,
        ended: Callable[[str], int | None] | None = None,
        wall: Callable[[], float] = time.time,
        on_ended: Callable[[str, int], None] | None = None,
        on_end: Callable[[Session, str], None] | None = None,
    ) -> None:
        self.db, self.idle_timeout_seconds, self.absolute_timeout_seconds = (
            db,
            idle_timeout_seconds,
            absolute_timeout_seconds,
        )
        self.max_per_account, self.ended, self.wall, self.on_ended, self.on_end = (
            max_per_account,
            ended,
            wall,
            on_ended,
            on_end,
        )

    @staticmethod
    def _session(session_id: str, row) -> Session:
        principal, _cleared, created, seen, created_ns, role, display, expires, teams = row
        return Session(
            session_id=session_id,
            username=principal,
            csrf_token=_csrf(session_id) if session_id else "",
            created_at=created,
            last_seen_at=seen,
            created_wall_ns=created_ns,
            role=role,
            display_name=display,
            expires_at=expires,
            teams=tuple(teams if isinstance(teams, list) else load_json_bounded(teams, "a session's teams")),
        )

    def _told(self, session: Session, how: str) -> None:
        if self.on_end is not None:
            self.on_end(session, how)

    def create(
        self,
        username: str,
        *,
        now: float | None = None,
        role: str | None = None,
        display_name: str = "",
        expires_at: float | None = None,
        teams: tuple[str, ...] = (),
    ) -> Session:
        """A fresh session id every time (never a renewed one), as on one console."""
        now = self.wall() if now is None else now
        session_id = secrets.token_urlsafe(SESSION_ID_BYTES)
        session = Session(
            session_id=session_id,
            username=username,
            csrf_token=_csrf(session_id),
            created_at=now,
            last_seen_at=now,
            created_wall_ns=time.time_ns(),
            role=role,
            display_name=display_name,
            expires_at=expires_at,
            teams=tuple(teams),
        )
        bounded: list[Session] = []
        with self.db.connect() as conn, conn.transaction():
            #: One sign-in of a principal at a time, across replicas, so the bound counts every session.
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (_lock_key(f"session {username}"),))
            conn.execute(
                "INSERT INTO onetrace_sessions VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    _sha256(session.session_id),
                    username,
                    "",
                    now,
                    now,
                    session.created_wall_ns,
                    role,
                    display_name,
                    expires_at,
                    json.dumps(list(teams)),
                ),
            )
            if self.max_per_account is not None:
                rows = conn.execute(
                    "SELECT id_sha256, principal, csrf_token, created, seen, created_ns, role, display_name,"
                    " expires_at, teams FROM onetrace_sessions WHERE principal = %s AND created > %s AND seen > %s"
                    " ORDER BY created, created_ns",
                    (username, now - self.absolute_timeout_seconds, now - self.idle_timeout_seconds),
                ).fetchall()
                for old in rows[: max(0, len(rows) - self.max_per_account)]:
                    conn.execute("DELETE FROM onetrace_sessions WHERE id_sha256 = %s", (old[0],))
                    bounded.append(self._session("", old[1:]))
        for old in bounded:
            self._told(old, "bound")
        return session

    def get(self, session_id: str, *, now: float | None = None) -> Session | None:
        """None where the id is unknown or its session has ended; an ended session's row is removed here."""
        now = self.wall() if now is None else now
        key = _sha256(session_id)
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT principal, csrf_token, created, seen, created_ns, role, display_name, expires_at, teams"
                " FROM onetrace_sessions WHERE id_sha256 = %s",
                (key,),
            ).fetchone()
            if row is None:
                return None
            session = self._session(session_id, row)
            how = None
            if now - session.created_at > self.absolute_timeout_seconds:
                how = "absolute"
            elif now - session.last_seen_at > self.idle_timeout_seconds:
                how = "idle"
            elif session.expires_at is not None and self.wall() >= session.expires_at:
                how = "token expiry"
            if how is not None:
                gone = conn.execute("DELETE FROM onetrace_sessions WHERE id_sha256 = %s", (key,)).rowcount
                conn.commit()
        if how is not None:
            if gone:
                self._told(session, how)
            return None
        ended = self.ended(session.username) if self.ended is not None else None
        if ended is not None and session.created_wall_ns <= ended:
            count = self.end_principal(session.username, made_by_ns=ended)
            if count and self.on_ended is not None:
                self.on_ended(session.username, count)
            return None
        with self.db.connect() as conn:
            touched = conn.execute("UPDATE onetrace_sessions SET seen = %s WHERE id_sha256 = %s", (now, key)).rowcount
        return replace(session, last_seen_at=now) if touched else None

    def invalidate(self, session_id: str) -> None:
        with self.db.connect() as conn:
            conn.execute("DELETE FROM onetrace_sessions WHERE id_sha256 = %s", (_sha256(session_id),))

    def end_principal(self, principal: str, *, made_by_ns: int | None = None) -> int:
        with self.db.connect() as conn:
            if made_by_ns is None:
                return conn.execute("DELETE FROM onetrace_sessions WHERE principal = %s", (principal,)).rowcount
            return conn.execute(
                "DELETE FROM onetrace_sessions WHERE principal = %s AND created_ns <= %s", (principal, made_by_ns)
            ).rowcount

    def sessions_of(self, principal: str) -> set[str]:
        """The sha256 of each live session's id: the ids themselves are never kept."""
        with self.db.connect() as conn:
            rows = conn.execute("SELECT id_sha256 FROM onetrace_sessions WHERE principal = %s", (principal,))
            return {r[0] for r in rows.fetchall()}

    def indexed(self) -> dict[str, set[str]]:
        with self.db.connect() as conn:
            out: dict[str, set[str]] = {}
            for principal, key in conn.execute("SELECT principal, id_sha256 FROM onetrace_sessions").fetchall():
                out.setdefault(principal, set()).add(key)
            return out


# --------------------------------------------------------------------------------------------- the rate limit


class RateLimiter:
    """`rate_limit.RateLimiter`'s calls, counted across every replica: a rolling window per key, each attempt let
    through a row, under a lock on the key for the count and the insert."""

    def __init__(self, db: Coordination, name: str, *, max_attempts: int, window_seconds: float) -> None:
        self.db, self.name, self.max_attempts, self.window_seconds = db, name, max_attempts, window_seconds

    def _count(self, conn, key: str, now: float) -> int:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (_lock_key(f"limit {self.name} {key}"),))
        conn.execute(
            "DELETE FROM onetrace_sign_in_attempts WHERE limiter = %s AND key = %s AND at <= %s",
            (self.name, key, now - self.window_seconds),
        )
        return int(
            conn.execute(
                "SELECT count(*) FROM onetrace_sign_in_attempts WHERE limiter = %s AND key = %s", (self.name, key)
            ).fetchone()[0]
        )

    def check_and_record(self, key: str, *, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        with self.db.connect() as conn, conn.transaction():
            if self._count(conn, key, now) >= self.max_attempts:
                return False
            conn.execute("INSERT INTO onetrace_sign_in_attempts VALUES (%s, %s, %s)", (self.name, key, now))
            return True

    def allows(self, key: str, *, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        with self.db.connect() as conn, conn.transaction():
            return self._count(conn, key, now) < self.max_attempts

    def clear_once(self, key: str, mark: object) -> None:
        if mark is None:
            return
        with self.db.connect() as conn, conn.transaction():
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (_lock_key(f"limit {self.name} {key}"),))
            got = conn.execute(
                "SELECT mark FROM onetrace_sign_in_marks WHERE limiter = %s AND key = %s", (self.name, key)
            ).fetchone()
            if got is not None and got[0] == str(mark):
                return
            conn.execute(
                "INSERT INTO onetrace_sign_in_marks VALUES (%s, %s, %s) ON CONFLICT (limiter, key)"
                " DO UPDATE SET mark = EXCLUDED.mark",
                (self.name, key, str(mark)),
            )
            conn.execute("DELETE FROM onetrace_sign_in_attempts WHERE limiter = %s AND key = %s", (self.name, key))

    def reset(self, key: str) -> None:
        with self.db.connect() as conn:
            conn.execute("DELETE FROM onetrace_sign_in_attempts WHERE limiter = %s AND key = %s", (self.name, key))


# ------------------------------------------------------------------------------------------------- OIDC flows


def _flow(flow_id: str, next_path: str, started: float):
    """The flow its id gives: the state and nonce 32 bytes each, the verifier 48 (64 characters, as RFC 7636 allows)."""
    from onetrace_console import oidc_flow

    return oidc_flow.Flow(
        state=_derived(flow_id, "state", 32),
        nonce=_derived(flow_id, "nonce", 32),
        verifier=_derived(flow_id, "verifier", 48),
        next_path=next_path,
        started=started,
    )


class FlowStore:
    """`oidc_flow.FlowStore`'s calls, a flow a row: begun on one replica, finished on whichever the callback reaches,
    once. The row is keyed by the sha256 of the flow's id, and holds only the path the flow returns to and when it began:
    its state, nonce and verifier are worked out from the id (`_derived`), which only the browser holds."""

    def __init__(self, db: Coordination, *, clock: Callable[[], float] = time.time) -> None:
        self.db, self.clock = db, clock

    def start(self, next_path: str):
        from onetrace_console import oidc_flow

        flow_id = secrets.token_urlsafe(32)
        flow = _flow(flow_id, oidc_flow.safe_next(next_path), self.clock())
        held = {"next_path": flow.next_path}
        with self.db.connect() as conn:
            conn.execute("DELETE FROM onetrace_oidc_flows WHERE started < %s", (flow.started - oidc_flow.FLOW_SECONDS,))
            conn.execute(
                "INSERT INTO onetrace_oidc_flows VALUES (%s, %s, %s)",
                (_sha256(flow_id), json.dumps(held), flow.started),
            )
        return flow_id, flow

    def take(self, flow_id: str | None):
        """The flow, removed: finished once, on whichever replica asks first. None for an unknown id or one past ten
        minutes."""
        from onetrace_console import oidc_flow

        if not flow_id:
            return None
        with self.db.connect() as conn:
            row = conn.execute(
                "DELETE FROM onetrace_oidc_flows WHERE flow_id_sha256 = %s RETURNING flow, started", (_sha256(flow_id),)
            ).fetchone()
        if row is None or self.clock() - float(row[1]) > oidc_flow.FLOW_SECONDS:
            return None
        held = row[0] if isinstance(row[0], dict) else load_json_bounded(row[0], "an OIDC flow")
        return _flow(flow_id, held["next_path"], float(row[1]))


# --------------------------------------------------------------------------------- ingest, forwarding, the audit log


def claim_ingest(db: Coordination, run_key: str) -> bool:
    """True for the one replica that writes and records this run's delivery; False where another has claimed it."""
    with db.connect() as conn:
        return (
            conn.execute(
                "INSERT INTO onetrace_ingests VALUES (%s, %s, %s) ON CONFLICT (run_key) DO NOTHING RETURNING replica",
                (run_key, db.replica, time.time()),
            ).fetchone()
            is not None
        )


def release_ingest(db: Coordination, run_key: str) -> None:
    """Let a delivery's claim go: the run it claimed was taken back, so its next delivery is recorded as new."""
    with db.connect() as conn:
        conn.execute("DELETE FROM onetrace_ingests WHERE run_key = %s", (run_key,))


#: Now, by the database's clock, in seconds since the epoch: the one clock every replica's lease is read by.
_DB_NOW = "extract(epoch from clock_timestamp())"


def claim_forward(db: Coordination, destination: str, run_key: str) -> bool:
    """True where this replica holds the item's claim now: a new claim, its own, or one whose lease has lapsed, each
    lease timed by the database's clock."""
    with db.connect() as conn:
        got = conn.execute(
            "INSERT INTO onetrace_forward_claims VALUES (%s, %s, %s, " + _DB_NOW + " + %s)"
            " ON CONFLICT (destination, run_key) DO UPDATE"
            " SET replica = EXCLUDED.replica, until = EXCLUDED.until"
            " WHERE onetrace_forward_claims.until < "
            + _DB_NOW
            + " OR onetrace_forward_claims.replica = EXCLUDED.replica"
            " RETURNING replica",
            (destination, run_key, db.replica, FORWARD_LEASE_SECONDS),
        ).fetchone()
    return got is not None and got[0] == db.replica


def renew_forward(db: Coordination, destination: str, run_key: str) -> bool:
    """Its lease renewed, from now by the database's clock, while this replica's send of the item runs; False where it
    holds the claim no longer."""
    with db.connect() as conn:
        got = conn.execute(
            "UPDATE onetrace_forward_claims SET until = " + _DB_NOW + " + %s"
            " WHERE destination = %s AND run_key = %s AND replica = %s RETURNING replica",
            (FORWARD_LEASE_SECONDS, destination, run_key, db.replica),
        ).fetchone()
    return got is not None


def release_forward(db: Coordination, destination: str, run_key: str) -> None:
    """The item is done (sent or stopped): its claim goes. An item to try again keeps its claim's lease."""
    with db.connect() as conn:
        conn.execute(
            "DELETE FROM onetrace_forward_claims WHERE destination = %s AND run_key = %s AND replica = %s",
            (destination, run_key, db.replica),
        )


class LockLost(Exception):
    """The connection holding an advisory lock was lost before the block it guarded ended."""


@contextmanager
def advisory_lock(db: Coordination, name: str = AUDIT_LOCK, wait: float = 30.0) -> Iterator[None]:
    """A Postgres advisory lock held while the block runs, across every replica: waited for at most `wait` seconds.

    The lock is a transaction's (`pg_advisory_xact_lock`), taken in a transaction the block runs inside, and its wait is
    set for that transaction alone (`SET LOCAL`). A proxy pooling by transaction keeps one server connection for the
    whole of a transaction, so it holds there too, and the lock ends with the transaction, never left held. Where the
    connection is lost while the block runs, the lock may have gone with it before the block ended: the transaction
    then can't commit, and `LockLost` is raised once the block is done, for the caller to say."""
    with db.connect() as conn:
        conn.execute(f"SET LOCAL lock_timeout = '{int(wait * 1000)}ms'")
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (_lock_key(name),))
        yield
        try:
            conn.commit()
        except Exception as e:  # noqa: BLE001 - whatever ended the connection, the lock went with it
            raise LockLost(f"the connection holding {name!r} was lost ({type(e).__name__})") from e


# ------------------------------------------------------------------------------------------------- the replicas


class Replicas(threading.Thread):
    """This replica's row, refreshed every BEAT_SECONDS until stopped, and removed then."""

    def __init__(self, db: Coordination) -> None:
        super().__init__(name="onetrace-replica", daemon=True)
        self.db = db
        self.stopping = threading.Event()
        self.started_at = time.time()
        self.beat()

    def beat(self) -> None:
        now = time.time()
        with self.db.connect() as conn:
            conn.execute(
                "INSERT INTO onetrace_replicas VALUES (%s, %s, %s, %s) ON CONFLICT (replica) DO UPDATE SET seen = %s",
                (self.db.replica, socket.gethostname(), self.started_at, now, now),
            )

    def run(self) -> None:
        while not self.stopping.wait(BEAT_SECONDS):
            try:
                self.beat()
            except Exception:  # noqa: BLE001 - a missed beat is the next one's to make
                pass

    def stop(self) -> None:
        self.stopping.set()
        with self.db.connect() as conn:
            conn.execute("DELETE FROM onetrace_replicas WHERE replica = %s", (self.db.replica,))


def others_live(db: Coordination, *, now: float | None = None) -> list[str]:
    """The other replicas seen in the last LIVE_SECONDS, by id."""
    now = time.time() if now is None else now
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT replica FROM onetrace_replicas WHERE replica <> %s AND seen > %s ORDER BY replica",
            (db.replica, now - LIVE_SECONDS),
        ).fetchall()
    return [r[0] for r in rows]


def standby_refusal(coordination) -> tuple[str, str] | None:
    """At start: (problem, fix) where the shared database is a standby (`pg_is_in_recovery()`), which can't take the
    instances' writes; None where it is the primary, or can't be reached now (the readiness probe says that)."""
    import psycopg

    from onetrace_console import pg_auth

    try:
        with pg_auth.connect("replicas", coordination.dsn) as conn:
            row = conn.execute("SELECT pg_is_in_recovery()").fetchone()
    except psycopg.OperationalError:
        return None
    if not row or not row[0]:
        return None
    from onetrace_console.serve import REPLICAS_DSN_VARIABLE

    return (
        f"{REPLICAS_DSN_VARIABLE} names a standby (pg_is_in_recovery() is true): the console's instances write to the "
        "database they share, which a standby refuses",
        f"set {REPLICAS_DSN_VARIABLE} to the shared primary database, read-write",
    )
