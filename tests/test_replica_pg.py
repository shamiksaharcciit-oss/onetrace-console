"""Coordination between replicas in PostgreSQL (`replica_pg`), with three processes: a session made on one is accepted
on another; the rate limit counts across all three; an OIDC flow begun on one finishes on another, once; a run's
delivery is claimed by one; a queued trace is sent once; audit appends under the advisory lock are one chain; a replica
sees the others live; a forwarding lease is the database's clock's, and renewed while its send runs. Against the
PostgreSQL `tests/pg_cluster.py` names, skipped where none is named; the tests needing no database run everywhere."""

from __future__ import annotations

import multiprocessing
from contextlib import contextmanager, nullcontext

import pytest

pytest.importorskip("psycopg")

from onetrace_console import replica_pg  # noqa: E402
from tests import pg_cluster  # noqa: E402

_SPAWN = multiprocessing.get_context("spawn")


@pytest.fixture(scope="module")
def server():
    if pg_cluster.available() is not None:
        pytest.skip(str(pg_cluster.available()))
    with pg_cluster.cluster() as dsn:
        yield dsn


@pytest.fixture
def dsn(server):
    with pg_cluster.database(server) as d:
        replica_pg.Coordination(d).ensure()
        yield d


def _three(target, *args) -> list:
    """`target(n, start, results, *args)` in three processes at once; each one's result."""
    start, results = _SPAWN.Barrier(3), _SPAWN.Queue()
    procs = [_SPAWN.Process(target=target, args=(n, start, results, *args)) for n in range(3)]
    for p in procs:
        p.start()
    got = [results.get(timeout=300) for _ in procs]
    for p in procs:
        p.join(timeout=300)
    assert [p.exitcode for p in procs] == [0, 0, 0]
    return [v for _, v in sorted(got)]


def _sessions(db):
    return replica_pg.SessionStore(db, idle_timeout_seconds=600, absolute_timeout_seconds=3600)


def _accept_session(n, start, results, dsn, session_id):
    start.wait()
    got = _sessions(replica_pg.Coordination(dsn, f"r{n}")).get(session_id)
    results.put((n, None if got is None else (got.username, got.csrf_token)))


def test_a_session_made_on_one_replica_is_accepted_on_the_others(dsn, examined):
    made = _sessions(replica_pg.Coordination(dsn, "r-maker")).create("alice")
    got = _three(_accept_session, dsn, made.session_id)
    examined(len(got), "replicas")
    assert got == [("alice", made.csrf_token)] * 3
    with replica_pg.Coordination(dsn).connect() as conn:
        keys = [r[0] for r in conn.execute("SELECT id_sha256 FROM onetrace_sessions").fetchall()]
    assert made.session_id not in keys and len(keys) == 1
    _sessions(replica_pg.Coordination(dsn)).invalidate(made.session_id)
    assert _three(_accept_session, dsn, made.session_id) == [None] * 3


class _Recording:
    """A stand-in for `Coordination` that keeps every statement's parameters and answers nothing."""

    rowcount = 0

    def __init__(self, commit=None) -> None:
        self.given: list = []
        self.statements: list[str] = []
        self.commits = 0
        self.failing_commit = commit

    @contextmanager
    def connect(self):
        yield self

    def transaction(self):
        return nullcontext()

    def execute(self, sql, params=()):
        self.statements.append(sql)
        self.given += [str(p) for p in params]
        return self

    def commit(self):
        self.commits += 1
        if self.failing_commit is not None:
            raise self.failing_commit

    def fetchone(self):
        return None

    def fetchall(self):
        return []


def test_the_database_is_never_given_a_csrf_token_or_a_flow_s_state_nonce_or_verifier(examined):
    db = _Recording()
    session = _sessions(db).create("alice")
    _flow_id, flow = replica_pg.FlowStore(db).start("/runs")
    secrets = {"csrf token": session.csrf_token, "state": flow.state, "nonce": flow.nonce, "verifier": flow.verifier}
    examined(len(db.given), "parameters given to the database")
    assert all(secrets.values()) and len(set(secrets.values())) == 4
    assert [what for what, v in secrets.items() if any(v in given for given in db.given)] == []
    assert session.session_id not in db.given, "the id itself is never given, only its sha256"


def test_no_row_holds_a_csrf_token_or_a_flow_s_secrets_and_both_are_given_back(dsn):
    made = _sessions(replica_pg.Coordination(dsn)).create("alice")
    flow_id, flow = replica_pg.FlowStore(replica_pg.Coordination(dsn)).start("/runs")
    with replica_pg.Coordination(dsn).connect() as conn:
        rows = [
            str(r) for t in ("onetrace_sessions", "onetrace_oidc_flows") for r in conn.execute(f"SELECT * FROM {t}")
        ]
    for secret in (made.csrf_token, flow.state, flow.nonce, flow.verifier):
        assert not [r for r in rows if secret in r]
    assert _sessions(replica_pg.Coordination(dsn)).get(made.session_id).csrf_token == made.csrf_token
    assert replica_pg.FlowStore(replica_pg.Coordination(dsn)).take(flow_id) == flow


def test_an_earlier_console_s_clear_rows_are_cleared_when_the_schema_is_ensured(dsn):
    with replica_pg.Coordination(dsn).connect() as conn:
        conn.execute(
            "INSERT INTO onetrace_sessions VALUES ('k', 'alice', 'clear-token', 0, 0, 0, NULL, '', NULL, '[]')"
        )
        conn.execute(
            "INSERT INTO onetrace_oidc_flows VALUES ('f', %s, 0)",
            ('{"state": "s", "nonce": "n", "verifier": "clear-verifier", "next_path": "/"}',),
        )
    replica_pg.Coordination(dsn).ensure()
    with replica_pg.Coordination(dsn).connect() as conn:
        assert conn.execute("SELECT csrf_token FROM onetrace_sessions").fetchall() == [("",)]
        assert conn.execute("SELECT count(*) FROM onetrace_oidc_flows").fetchone() == (0,)


def test_the_audit_lock_is_a_transaction_s_with_its_own_wait_and_never_unlocked_by_hand():
    db = _Recording()
    with replica_pg.advisory_lock(db, wait=2.5):
        held = list(db.statements)
    assert held == ["SET LOCAL lock_timeout = '2500ms'", "SELECT pg_advisory_xact_lock(%s)"], held
    assert db.statements == held and db.commits == 1, "released by its transaction's commit, not by an unlock"


def test_an_audit_lock_lost_while_an_entry_is_appended_is_said_and_the_entry_stays(tmp_path, capsys):
    from onetrace_console import audit
    from onetrace_console.audit import AuditLog

    lock_lost = getattr(audit, "LOCK_LOST", "the replicas' lock on the audit log was lost while an entry was appended")

    db = _Recording(commit=OSError("server closed the connection unexpectedly"))
    log = AuditLog(tmp_path / "audit_log", tmp_path / "heads", replica_lock=lambda: replica_pg.advisory_lock(db))
    entry = log.append("alice", "run.viewed", "run")
    assert entry["seq"] == 1 and log.head()["seq"] == 1
    err = capsys.readouterr().err
    assert lock_lost in err and "(LockLost)" in err and "onetrace-console audit verify" in err, err


def test_an_audit_lock_whose_connection_ends_mid_block_is_lost_not_released(dsn):
    #: A lock lost with its connection is said as lost, by an error of its own: without one, the block that held it
    #: would end as if the lock were released, and an append after it unguarded.
    lost = getattr(replica_pg, "LockLost", None)
    assert isinstance(lost, type) and issubclass(lost, Exception), "replica_pg names no LockLost error"
    with replica_pg.Coordination(dsn).connect() as other:
        other.autocommit = True
        with pytest.raises(lost):
            with replica_pg.advisory_lock(replica_pg.Coordination(dsn)):
                (pid,) = other.execute("SELECT pid FROM pg_locks WHERE locktype = 'advisory' AND granted").fetchone()
                assert other.execute("SELECT pg_terminate_backend(%s)", (pid,)).fetchone() == (True,)
        assert other.execute(
            "SELECT pg_try_advisory_xact_lock(%s)", (replica_pg._lock_key(replica_pg.AUDIT_LOCK),)
        ).fetchone() == (True,)


def _attempts(n, start, results, dsn):
    limiter = replica_pg.RateLimiter(
        replica_pg.Coordination(dsn, f"r{n}"), "per_client", max_attempts=5, window_seconds=600
    )
    start.wait()
    results.put((n, sum(limiter.check_and_record("203.0.113.9") for _ in range(4))))


def test_the_rate_limit_counts_across_three_replicas(dsn, examined):
    got = _three(_attempts, dsn)
    examined(len(got), "replicas")
    assert sum(got) == 5, got


def _take_flow(n, start, results, dsn, flow_id):
    start.wait()
    got = replica_pg.FlowStore(replica_pg.Coordination(dsn, f"r{n}")).take(flow_id)
    results.put((n, None if got is None else got.state))


def test_an_oidc_flow_begun_on_one_replica_finishes_on_another_once(dsn):
    flow_id, flow = replica_pg.FlowStore(replica_pg.Coordination(dsn, "r-begin")).start("/runs")
    got = _three(_take_flow, dsn, flow_id)
    assert sorted(got, key=str) == sorted([flow.state, None, None], key=str)


def _claim_ingest(n, start, results, dsn):
    start.wait()
    results.put((n, replica_pg.claim_ingest(replica_pg.Coordination(dsn, f"r{n}"), "a" * 64)))


def test_a_run_s_delivery_is_claimed_by_one_replica(dsn):
    assert sorted(_three(_claim_ingest, dsn)) == [False, False, True]


def test_a_claim_let_go_is_taken_again(dsn):
    db = replica_pg.Coordination(dsn, "r1")
    assert replica_pg.claim_ingest(db, "b" * 64) and not replica_pg.claim_ingest(db, "b" * 64)
    replica_pg.release_ingest(db, "b" * 64)
    assert replica_pg.claim_ingest(replica_pg.Coordination(dsn, "r2"), "b" * 64)


def _deliver_claimed(n, start, results, dsn, root, data):
    from onetrace_console.ingest import Accepted, accept
    from onetrace_console.store import Store

    db = replica_pg.Coordination(dsn, f"r{n}")
    start.wait()
    got = accept(data, Store(root), claim=lambda k: replica_pg.claim_ingest(db, k))
    results.put((n, got.created if isinstance(got, Accepted) else got.status))


def test_one_delivery_to_three_replicas_at_once_is_written_by_the_one_holding_its_claim(dsn, tmp_path, delivery):
    from onetrace_console.store import Store

    root = str(tmp_path / "store")
    Store(root)
    got = sorted(_three(_deliver_claimed, dsn, root, delivery), key=str)
    assert sum(1 for g in got if g is True) == 1, got
    assert all(g is True or g is False or g == 503 for g in got), got


def _forward(n, start, results, dsn, root):
    from pathlib import Path

    from onetrace_console import forwarding as F
    from onetrace_console.store import Store

    db = replica_pg.Coordination(dsn, f"r{n}")
    start.wait()
    results.put(
        (
            n,
            F.run_once(
                root,
                Store(Path(root) / "store"),
                claim=lambda d, k: replica_pg.claim_forward(db, d, k),
                release=lambda d, k: replica_pg.release_forward(db, d, k),
            ),
        )
    )


def test_a_queued_trace_is_sent_once_by_three_replicas(dsn, tmp_path, delivery):
    from onetrace_console import forwarding as F
    from onetrace_console.ingest import accept
    from onetrace_console.store import Store
    from tests.otlp_receiver import Receiver

    run = accept(delivery, Store(tmp_path / "store")).run
    with Receiver([200, 200, 200]) as r:
        F._write(tmp_path, [F.destination({"id": "0123456789abcdef", "name": "receiver", "endpoint": r.endpoint})])
        F.enqueue(tmp_path, run.key, "records agree")
        got = _three(_forward, dsn, str(tmp_path))
        assert sorted(x for g in got for x in g) == ["sent"], got
        assert len(r.traces()) == 1
    with replica_pg.Coordination(dsn).connect() as conn:
        assert conn.execute("SELECT count(*) FROM onetrace_forward_claims").fetchone()[0] == 0


def _append(n, start, results, dsn, root, heads):
    from pathlib import Path

    from onetrace_console.audit import AuditLog

    db = replica_pg.Coordination(dsn, f"r{n}")
    log = AuditLog(root, Path(heads), replica_lock=lambda: replica_pg.advisory_lock(db))
    start.wait()
    for i in range(20):
        log.append(f"replica-{n}", "test.appended", f"item-{i}", {"i": i})
    results.put((n, True))


def test_audit_appends_from_three_replicas_under_the_advisory_lock_are_one_chain(dsn, tmp_path, examined):
    from onetrace_console import audit_verify
    from onetrace_console.audit import AuditLog

    _three(_append, dsn, str(tmp_path / "audit_log"), str(tmp_path / "heads"))
    entries = AuditLog(tmp_path / "audit_log", tmp_path / "heads").entries()
    examined(len(entries), "entries")
    assert [e["seq"] for e in entries] == list(range(1, 61))
    rows = audit_verify.verify(tmp_path / "audit_log")
    assert not [r for r in rows if r[0] == "FAIL"], rows


def test_a_replica_sees_the_others_live_and_not_itself(dsn):
    a, b = replica_pg.Coordination(dsn, "r-a"), replica_pg.Coordination(dsn, "r-b")
    ra, rb = replica_pg.Replicas(a), replica_pg.Replicas(b)
    assert replica_pg.others_live(a) == ["r-b"] and replica_pg.others_live(b) == ["r-a"]
    rb.stop()
    assert replica_pg.others_live(a) == []
    ra.stop()


def test_an_audit_append_whose_advisory_lock_another_holds_past_the_wait_is_the_log_unavailable(dsn, tmp_path):
    from pathlib import Path

    from onetrace_console.audit import AuditLog, AuditUnavailable

    db = replica_pg.Coordination(dsn, "r1")
    log = AuditLog(tmp_path / "log", Path(tmp_path / "heads.jsonl"), lock_wait=1.0)
    log.replica_lock = lambda *a: replica_pg.advisory_lock(db, wait=1.0)
    with replica_pg.advisory_lock(replica_pg.Coordination(dsn, "r2"), wait=1.0):
        try:
            log.append("r1", "test.appended", "item", {})
            said = "appended"
        except AuditUnavailable:
            said = "unavailable"
        except Exception as e:  # noqa: BLE001 - before the fix the lock's own error came out as itself
            said = type(e).__name__
    assert said == "unavailable", said
    assert log.entries() == []


def test_a_replica_whose_clock_runs_ahead_takes_no_claim_another_holds(dsn, monkeypatch):
    import time

    a, b = replica_pg.Coordination(dsn, "ra"), replica_pg.Coordination(dsn, "rb")
    assert replica_pg.claim_forward(a, "dest", "c" * 64)
    real = time.time
    monkeypatch.setattr(replica_pg.time, "time", lambda: real() + replica_pg.FORWARD_LEASE_SECONDS + 1)
    assert not replica_pg.claim_forward(b, "dest", "c" * 64), "b's clock is ahead; a's lease is the database's"


def test_a_lease_renewed_while_its_send_runs_is_not_taken(dsn):
    a, b = replica_pg.Coordination(dsn, "ra"), replica_pg.Coordination(dsn, "rb")
    assert replica_pg.claim_forward(a, "dest", "d" * 64)
    with a.connect() as conn:
        conn.execute("UPDATE onetrace_forward_claims SET until = extract(epoch from clock_timestamp()) - 1")
    assert replica_pg.renew_forward(a, "dest", "d" * 64)
    assert not replica_pg.claim_forward(b, "dest", "d" * 64)
    assert not replica_pg.renew_forward(b, "dest", "d" * 64), "only the holder renews"


def test_a_send_s_lease_is_renewed_while_it_runs_and_not_after(tmp_path, delivery, monkeypatch, examined):
    import time

    from onetrace_console import forwarding as F
    from onetrace_console.ingest import accept
    from onetrace_console.store import Store

    store = Store(tmp_path / "store")
    run = accept(delivery, store).run
    F._write(
        tmp_path, [F.destination({"id": "0123456789abcdef", "name": "d", "endpoint": "http://127.0.0.1:9/v1/traces"})]
    )
    F.enqueue(tmp_path, run.key, "records agree")
    monkeypatch.setattr(F, "RENEW_EVERY", 0.05)
    monkeypatch.setattr(F, "attempt", lambda *a, **k: time.sleep(0.4) or "sent")
    renewed: list[tuple[str, str]] = []
    F.run_once(
        tmp_path, store, claim=lambda d, k: True, release=lambda d, k: None, renew=lambda d, k: renewed.append((d, k))
    )
    examined(len(renewed), "renewals during one send")
    assert len(renewed) >= 3 and set(renewed) == {("0123456789abcdef", run.key)}
    after = len(renewed)
    time.sleep(0.2)
    assert len(renewed) == after, "no renewal once the send is over"
