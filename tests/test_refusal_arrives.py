"""A refusal reaches the client, even one still sending the body the console did not want.

The console answers a refused request from its headers and reads none of its body. Closed at once, the connection was
reset by whatever arrived next, and a client on Windows then lost the answer it had not read yet (WinError 10053). So
the console ends its own side first, drops what still arrives, within a bound, and only then closes.

Here the client is always late: it reads the whole answer, up to the end of the console's side, and only then sends its
body, in two parts. A reset shows at the second part on every system.

1. Each refusal made before the body is read takes a late body with no reset.
2. The bound holds: the console closes on a client that says nothing more, and on one that never stops sending.
3. A body that was read, and a request with none, are closed at once, as before.
"""

from __future__ import annotations

import io
import socket
import threading
import time

import pytest

from tests.http_limits import limit

BODY = b"x" * 100


@pytest.fixture
def console(tmp_path, monkeypatch):
    """`start(host, **config)`: a console of the real server class and handler, in this process; its port."""
    from onetrace_console.config import Config
    from onetrace_console.public import StdoutAccessLog
    from onetrace_console.serve import ConsoleServer, Handler
    from onetrace_console.store import Store

    servers = []

    def start(host: str = "127.0.0.1", **config) -> int:
        signed_out = {**Config().sign_in, "enabled": False}
        for name, value in {
            "store_root": tmp_path,
            "store": Store(tmp_path / "store"),
            "config": Config(store_root=str(tmp_path), sign_in=signed_out, **config),
            "access_log": StdoutAccessLog(stream=io.StringIO()),
            "local_port": None,
        }.items():
            monkeypatch.setattr(Handler, name, value, raising=False)
        server = ConsoleServer((host, 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        servers.append((server, thread))
        return server.server_address[1]

    yield start
    for server, thread in servers:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _ask(port: int, length: int, path: str = "/v1/runs") -> tuple[socket.socket, bytes]:
    """POST the headers alone, then read the answer to the end of the console's side: (the open socket, the answer)."""
    s = socket.create_connection(("127.0.0.1", port), timeout=limit(30))
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    s.sendall(f"POST {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nContent-Length: {length}\r\n\r\n".encode("ascii"))
    answer = b""
    while chunk := s.recv(65536):
        answer += chunk
    return s, answer


def _send_late(s: socket.socket) -> None:
    """The body, in two parts with time between for a reset to come back: it raises where one did."""
    s.sendall(BODY[:50])
    time.sleep(0.2)
    s.sendall(BODY[50:])
    time.sleep(0.2)
    assert s.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR) == 0, "the console reset the connection"


REFUSALS = {
    "a write to a public console": ({"public": True}, "127.0.0.1", len(BODY), b" 403 "),
    "a body over the limit": ({"max_request_body": 10}, "127.0.0.1", len(BODY), b" 413 "),
    "a delivery with sign-in off, past loopback": ({}, "0.0.0.0", len(BODY), b" 403 "),
}


@pytest.mark.parametrize("name", REFUSALS)
def test_a_late_body_does_not_reset_a_refusal(console, monkeypatch, name, examined):
    from onetrace_console.serve import Handler

    #: Long enough that a slow machine's late client is still inside it: the console ends when the client does.
    monkeypatch.setattr(Handler, "LATE_BODY_SECONDS", 60.0, raising=False)
    config, host, length, status = REFUSALS[name]
    s, answer = _ask(console(host, **config), length)
    examined(1, "refusal")
    with s:
        assert status in answer.split(b"\r\n", 1)[0], answer[:200]
        _send_late(s)


def _closed_within(s: socket.socket, seconds: float) -> bool:
    """Whether the console has closed, so that sending to it fails, within `seconds`."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            s.sendall(b"x")
        except OSError:
            return True
        time.sleep(0.05)
    return False


def test_a_client_that_goes_quiet_is_closed_on(console, monkeypatch, examined):
    from onetrace_console.serve import Handler

    monkeypatch.setattr(Handler, "LATE_BODY_SECONDS", 0.2)
    s, _answer = _ask(console(public=True), len(BODY))
    examined(1, "quiet client")
    with s:
        time.sleep(0.6)
        assert _closed_within(s, limit(10))


def test_a_client_that_never_stops_is_closed_on_by_size(console, monkeypatch, examined, record_property):
    """The console drops at most `LATE_BODY_BYTES` of a late body, then closes. Counted where it reads them: at most
    the cap. And the client: what it can have sent when it sees the close is that, plus what the two systems hold
    unread in between, plus the one write in flight (measured on Linux: the cap, then a refused write within two 64 KiB
    writes; 1.2.0's Windows CI counted 106,299,392 bytes sent, which this test now tells apart: the console's count over
    the cap, or the client's over its systems' buffers). Held unread: the client's send buffer; at the console, its
    receive queue (its receive buffer) and, while its reading thread holds the socket, the kernel's queue of packets waiting for it, whose limit
    Linux sets from the receive and send buffers (TCP's add-to-queue rule: at most twice the one, plus the other, plus 64 KiB,
    across kernel versions). Each buffer is read when the dropping starts and when it ends, the larger kept: the kernel
    grows them while data flows. That sum is the bound on Windows alone. On Linux the bytes are read where they wait
    when the console stops reading: unread at the console's socket (FIONREAD) and unsent in the client's own send queue
    (TIOCOUTQ); the client's count is then at most the console's own count, those two, and the one write that may
    complete before the console's close. Every count is recorded (`measured`), and the run's summary prints it, so
    each CI log carries the bytes sent and the console's read count."""
    import socket
    import sys

    from onetrace_console.serve import Handler

    monkeypatch.setattr(Handler, "LATE_BODY_SECONDS", 600.0)
    dropped: list[int] = []
    buffered: list[int] = []
    held: list[int] = []
    waiting: dict[str, int] = {}
    client: list = []
    console_side: list = []
    #: The client's count so far, kept where the console's close can read it.
    so_far = [0]
    #: On Linux the client's count and the queues are read at the console's close itself (socketserver's
    #: `close_request`), in this order: the client's count, its send queue, then the console's receive queue. The console
    #: reads no more by then, so bytes only move from the client's queue on to the console's: each byte the count holds
    #: was read by the console, or is still in the client's queue, or has moved on to the console's, read after it.
    import socketserver

    real_close = socketserver.TCPServer.close_request

    def closing(server, request):
        if sys.platform == "linux" and client and console_side and request is console_side[0]:
            import fcntl
            import struct
            import termios

            def queued(sock, ioctl: int) -> int:
                return struct.unpack("i", fcntl.ioctl(sock.fileno(), ioctl, b"\0\0\0\0"))[0]

            waiting["sent at the close"] = so_far[0]
            waiting["in the client's send queue"] = queued(client[0], termios.TIOCOUTQ)
            waiting["at the console"] = queued(request, termios.FIONREAD)
        elif client and console_side and request is console_side[0]:
            #: Elsewhere the client's count is read at the console's close: what it sends after the close is the
            #: system's to refuse, not the console's to take (on Windows it was seen to go on for 100 MiB and more).
            waiting["sent at the close"] = so_far[0]
        return real_close(server, request)

    monkeypatch.setattr(socketserver.TCPServer, "close_request", closing)
    real = Handler._drop_late_body

    def counted(self):
        conn, n = self.connection, [0]
        buffered.append(conn.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF))
        held.append(conn.getsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF))

        class Counting:
            def __getattr__(self, name):
                return getattr(conn, name)

            def recv(self, size, *a):
                got = conn.recv(size, *a)
                n[0] += len(got)
                return got

        self.connection = Counting()
        try:
            return real(self)
        finally:
            self.connection = conn
            dropped.append(n[0])
            console_side.append(conn)
            buffered.append(conn.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF))
            held.append(conn.getsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF))

    monkeypatch.setattr(Handler, "_drop_late_body", counted)
    s, _answer = _ask(console(public=True), 10**9)
    client.append(s)
    examined(1, "endless client")
    sending = [s.getsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF)]
    sent, end = 0, time.monotonic() + limit(30)
    with s, pytest.raises(OSError):
        while time.monotonic() < end:
            s.sendall(b"x" * 65536)
            sent += 65536
            so_far[0] = sent
            sending.append(s.getsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF))
    record_property(
        "measured",
        f"bytes sent {sent}, read by the console {dropped}, waiting {waiting}, client send buffer "
        f"{(sending[0], max(sending))}, console receive buffer {buffered}, console send buffer {held}",
    )
    assert len(dropped) == 1 and 0 < dropped[0] <= Handler.LATE_BODY_BYTES, dropped
    if sys.platform == "linux":
        assert set(waiting) == {"sent at the close", "at the console", "in the client's send queue"}, waiting
        at_the_close = waiting["sent at the close"]
        held_back = waiting["at the console"] + waiting["in the client's send queue"]
        assert at_the_close <= dropped[0] + held_back + 65536, (at_the_close, sent, dropped, waiting)
        return
    receive, send = max(buffered), max(held)
    at_the_console = receive + 2 * receive + send + 65536
    assert set(waiting) == {"sent at the close"}, waiting
    at_the_close = waiting["sent at the close"]
    assert at_the_close <= Handler.LATE_BODY_BYTES + max(sending) + at_the_console + 65536, (
        at_the_close,
        sent,
        (sending[0], max(sending)),
        buffered,
        held,
    )


def test_the_bounds_are_small():
    from onetrace_console.serve import Handler

    assert 0 < Handler.LATE_BODY_SECONDS <= 2 and 0 < Handler.LATE_BODY_BYTES <= 1024 * 1024


@pytest.mark.parametrize(
    "request_", [b"GET /healthz HTTP/1.1\r\nHost: x\r\n\r\n", b"POST /v1/runs HTTP/1.1\r\nHost: x\r\n\r\n"]
)
def test_a_request_with_no_body_is_closed_at_once(console, monkeypatch, request_, examined):
    from onetrace_console.serve import Handler

    waited = []
    monkeypatch.setattr(Handler, "_drop_late_body", lambda self: waited.append(self.command), raising=False)
    port = console(public=True)
    with socket.create_connection(("127.0.0.1", port), timeout=limit(30)) as s:
        s.sendall(request_)
        while s.recv(65536):
            pass
    examined(1, "request with no body")
    assert waited == []
