"""An answer made without reading the body reaches a client that sends its whole body before it reads.

The console answers a refusal, a 404 and a 501 from the headers alone and reads none of the body (a refusal costs
nothing). Then it ends its side (`shutdown(SHUT_WR)`) and reads and drops what the client still sends, until the
client's FIN, `Handler.LATE_BODY_BYTES` (1 MiB) or `Handler.LATE_BODY_SECONDS` (2 s), whichever comes first, and only
then closes: a client that writes its whole body before reading, as one on Windows does, gets the answer whole, where
closing at once reset the connection under it. Run here on Linux.

(a) a 512 KiB body written in full before reading: the answer, its status and body, and no reset;
(b) more than 1 MiB: the console's read stops at 1 MiB and the client is cut off;
(c) a client stalling mid-body is closed 2 s after the answer;
(d) `Expect: 100-continue` with no body sent: the refusal at once, no deadlock.
"""

from __future__ import annotations

import socket
import time

import pytest

from tests.http_limits import limit
from tests.test_refusal_arrives import console  # noqa: F401 - a fixture, by name

MIB = 1024 * 1024
#: Answers made from the headers alone: (method, path, the console's configuration).
EARLY = [
    ("POST", "/v1/runs", {"public": True}),  # a public console's refusal, 403
    ("POST", "/scim/v2/Users", {}),  # SCIM not set up: an unknown path, 404
    ("PUT", "/v1/runs", {}),  # a method the console doesn't serve, 501
    ("FOO", "/", {}),  # an unknown method: the standard server's own answer, send_error's 501
]
IDS = ["refusal 403", "unknown path 404", "PUT 501", "send_error 501"]


def _head(method: str, path: str, port: int, length: int, extra: str = "") -> bytes:
    return f"{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nContent-Length: {length}\r\n{extra}\r\n".encode()


def _read_to_end(s: socket.socket) -> tuple[bytes, str | None]:
    """Everything the console sends until its end: (the bytes, the error that ended it early, if any)."""
    got = b""
    try:
        while chunk := s.recv(65536):
            got += chunk
    except OSError as e:
        return got, type(e).__name__
    return got, None


@pytest.mark.parametrize(("method", "path", "config"), EARLY, ids=IDS)
def test_a_client_writing_512_kib_before_reading_gets_the_answer_whole_with_no_reset(  # noqa: F811
    console, method, path, config, examined
):
    port = console(**config)
    with socket.create_connection(("127.0.0.1", port), timeout=limit(30)) as s:
        try:
            #: The whole body before reading anything, at a link's pace, not loopback's: 16 KiB every 5 ms.
            s.sendall(_head(method, path, port, MIB // 2))
            for _ in range(MIB // 2 // (16 * 1024)):
                s.sendall(b"x" * (16 * 1024))
                time.sleep(0.005)
            s.shutdown(socket.SHUT_WR)
        except OSError as e:
            got, error = b"", type(e).__name__
        else:
            got, error = _read_to_end(s)
    examined(1, f"a 512 KiB body before reading, {method} {path}")
    head, _, body = got.partition(b"\r\n\r\n")
    assert error is None, f"{method} {path}: the connection was reset ({error}) after {len(got)} bytes"
    assert head.startswith((b"HTTP/1.0 4", b"HTTP/1.0 5")), head[:80]
    length = [int(h.split(b":", 1)[1]) for h in head.split(b"\r\n") if h.lower().startswith(b"content-length:")]
    assert length and len(body) == length[0], (length, len(body))


def test_more_than_1_mib_is_cut_off_and_the_console_reads_no_more(  # noqa: F811
    console, monkeypatch, examined, record_property
):
    from onetrace_console.serve import Handler

    read: list[int] = []
    real = Handler._drop_late_body

    class Counting:
        """The connection, counting what `_drop_late_body` reads from it."""

        def __init__(self, conn):
            self._conn, self.n = conn, 0

        def recv(self, size):
            data = self._conn.recv(size)
            self.n += len(data)
            return data

        def __getattr__(self, name):
            return getattr(self._conn, name)

    def counted(self):
        conn, self.connection = self.connection, Counting(self.connection)
        try:
            real(self)
        finally:
            read.append(self.connection.n)
            self.connection = conn

    monkeypatch.setattr(Handler, "_drop_late_body", counted)
    #: W-SIZE on Windows (candidate 2's CI): when the console closes, measured at its close itself, beside when and
    #: how the client's sending ended; recorded, so the run's summary prints it on every platform.
    import socketserver

    closed: list[float] = []
    #: The client's count where the console closes (TEST_CHANGES 91, as 89 for test_refusal_arrives): off Linux the system
    #: can take the rest of the body after the close, so the client's final count is the system's, not the console's.
    so_far, at_close = [0], []
    real_close = socketserver.TCPServer.close_request

    def closing(server, request):
        closed.append(time.monotonic())
        at_close.append(so_far[0])
        return real_close(server, request)

    monkeypatch.setattr(socketserver.TCPServer, "close_request", closing)
    port = console(public=True)
    sent, ended = 0, "all sent"
    with socket.create_connection(("127.0.0.1", port), timeout=limit(30)) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 64 * 1024)
        start = time.monotonic()
        s.sendall(_head("POST", "/v1/runs", port, 64 * MIB))
        try:
            while sent < 64 * MIB:
                s.sendall(b"x" * 65536)
                sent += 65536
                so_far[0] = sent
        except OSError as e:
            ended = f"{type(e).__name__} errno {e.errno}"
        stopped = time.monotonic()
    deadline = time.monotonic() + 10
    while not read and time.monotonic() < deadline:
        time.sleep(0.05)
    record_property(
        "measured",
        f"bytes sent {sent} of {64 * MIB}, read by the console {read}, client stopped at {stopped - start:.3f}s "
        f"({ended}), console closed at {[round(t - start, 3) for t in closed]}s, sent at the close {at_close}",
    )
    examined(1, "a 64 MiB body to a refusal")
    assert read == [MIB], f"the console read {read} bytes after its answer"
    assert closed and at_close, "the console did not close the connection"
    assert at_close[0] < 64 * MIB, f"the client was not cut off: {at_close[0]} bytes sent when the console closed"


def test_a_client_stalling_mid_body_is_closed_2_s_after_the_answer(console, monkeypatch, examined):  # noqa: F811
    """The client sees the console's end (FIN) with the answer; the close comes when the drop ends, measured there."""
    from onetrace_console.serve import Handler

    took: list[float] = []
    real = Handler._drop_late_body

    def timed(self):
        started = time.monotonic()
        try:
            real(self)
        finally:
            took.append(time.monotonic() - started)

    monkeypatch.setattr(Handler, "_drop_late_body", timed)
    port = console(public=True)
    with socket.create_connection(("127.0.0.1", port), timeout=limit(60)) as s:
        s.sendall(_head("POST", "/v1/runs", port, MIB) + b"x" * 65536)
        first = s.recv(65536)
        deadline = time.monotonic() + 15
        while not took and time.monotonic() < deadline:
            time.sleep(0.05)
    examined(1, "a body stopped part way")
    assert first.startswith(b"HTTP/1.0 403"), first[:60]
    assert len(took) == 1 and 1.8 <= took[0] <= 3.0, f"closed after {took}"


def test_expect_100_continue_gets_the_refusal_at_once(console, examined):  # noqa: F811
    port = console(public=True)
    with socket.create_connection(("127.0.0.1", port), timeout=limit(30)) as s:
        s.settimeout(3)
        s.sendall(_head("POST", "/v1/runs", port, 4 * MIB, "Expect: 100-continue\r\n"))
        started = time.monotonic()
        try:
            first = s.recv(65536)
        except TimeoutError:
            first = b""
        waited = time.monotonic() - started
    examined(1, "Expect: 100-continue")
    assert first.startswith(b"HTTP/1.0 403"), f"no refusal within 3 s: {first[:60]!r}"
    assert waited < 1.0, waited
