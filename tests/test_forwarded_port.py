"""A proxy that writes the client's port beside its address in `X-Forwarded-For`, as Azure Application Gateway always does
and an AWS Application Load Balancer can: the client is the address, so each visitor is counted as themselves.

1. The forms read: `address`, `address:port`, `[address]` and `[address]:port`. Any other leaves the peer's, as before.
2. Nothing more is trusted than without a port: only a trusted peer's header is read, the rightmost entry that is not a
   trusted proxy is the client, and a trusted proxy written with a port is still one.
3. Over real HTTP, behind a small proxy that adds a port: one visitor's wrong passwords don't lock another out.
"""

from __future__ import annotations

import http.client
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from onetrace_console.config import Config
from onetrace_console.rate_limit import RateLimiter, client_address
from onetrace_console.serve import Handler
from tests.http_limits import limit
from tests.test_signin_flow import _cookie_value, signin_enabled  # noqa: F401 - the fixture

TRUSTED = ["127.0.0.1", "10.0.0.0/8", "2001:db8:aaaa::/48"]


@pytest.mark.parametrize(
    "entry, want",
    [
        ("198.51.100.1", "198.51.100.1"),
        ("198.51.100.1:51234", "198.51.100.1"),
        ("2001:db8::5", "2001:db8::5"),
        ("[2001:db8::5]", "2001:db8::5"),
        ("[2001:db8::5]:51234", "2001:db8::5"),
        ("[2001:DB8:0::5]:443", "2001:db8::5"),
    ],
)
def test_an_address_is_read_with_its_port_or_without(entry, want, examined):
    examined(1, entry)
    assert client_address("127.0.0.1", [entry], TRUSTED) == want


@pytest.mark.parametrize(
    "entry",
    [
        "198.51.100.1:",
        "198.51.100.1:port",
        "198.51.100.1:99999",
        "198.51.100.1:-1",
        "198.51.100.1:١٢",
        "198.51.100.1:80:80",
        ":51234",
        "[198.51.100.1]:80",
        "[2001:db8::5",
        "2001:db8::5]:80",
        "[2001:db8::5]80",
        "[2001:db8::5]:",
        "[]:80",
        "visitor.example:443",
        "unknown",
    ],
)
def test_any_other_form_leaves_the_peer_s(entry, examined):
    examined(1, repr(entry))
    assert client_address("127.0.0.1", ["6.6.6.6:1, " + entry], TRUSTED) == "127.0.0.1"


@pytest.mark.parametrize(
    "peer, forwarded, want",
    [
        #: An untrusted peer's header is not read.
        ("203.0.113.9", ["198.51.100.1:51234"], "203.0.113.9"),
        #: What the client wrote itself is to the left of what the proxy appended.
        ("127.0.0.1", ["6.6.6.6:1, 198.51.100.1:51234"], "198.51.100.1"),
        ("127.0.0.1", ["6.6.6.6:1", "198.51.100.1:51234"], "198.51.100.1"),
        #: A trusted proxy written with a port is passed over, as it is without one.
        ("127.0.0.1", ["6.6.6.6, 198.51.100.1:51234, 10.1.2.3:443"], "198.51.100.1"),
        ("127.0.0.1", ["198.51.100.1, [2001:db8:aaaa::7]:443"], "198.51.100.1"),
        #: Only trusted proxies: the leftmost.
        ("127.0.0.1", ["10.1.2.3:51234, 10.1.2.4:443"], "10.1.2.3"),
    ],
)
def test_a_port_makes_nothing_more_trusted(peer, forwarded, want, examined):
    examined(1, f"peer {peer}, X-Forwarded-For {forwarded}")
    assert client_address(peer, forwarded, TRUSTED) == want


class _AddsPort(BaseHTTPRequestHandler):
    """A proxy on 127.0.0.1 that appends `address:port` of its own peer, and passes the answer back as it came."""

    to = ("127.0.0.1", 0)

    def _pass(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        sent = {k: v for k, v in self.headers.items() if k.lower() not in ("x-forwarded-for", "connection")}
        before = self.headers.get_all("X-Forwarded-For") or []
        sent["X-Forwarded-For"] = ", ".join([*before, "{}:{}".format(*self.client_address[:2])])
        c = http.client.HTTPConnection(*self.to, timeout=limit(10))
        c.request(self.command, self.path, body or None, sent)
        r = c.getresponse()
        answer = r.read()
        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() not in ("content-length", "connection", "transfer-encoding", "date", "server"):
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(answer)))
        self.end_headers()
        self.wfile.write(answer)
        c.close()

    do_GET = do_POST = _pass

    def log_message(self, *args):
        pass


@pytest.fixture
def behind(signin_enabled, monkeypatch):  # noqa: F811
    host, port = signin_enabled.removeprefix("http://").split(":")
    monkeypatch.setattr(_AddsPort, "to", (host, int(port)))
    monkeypatch.setattr(Handler, "config", Config(sign_in={"enabled": True, "trusted_proxies": ["127.0.0.1"]}))
    monkeypatch.setattr(Handler, "rate_limit_per_client", RateLimiter(max_attempts=20, window_seconds=60))
    proxy = ThreadingHTTPServer(("127.0.0.1", 0), _AddsPort)
    t = threading.Thread(target=proxy.serve_forever, daemon=True)
    t.start()
    try:
        yield proxy.server_address[1]
    finally:
        proxy.shutdown()
        proxy.server_close()
        t.join(limit(10))


def _sign_in(port: int, visitor: str, name: str, password: str) -> int:
    """One sign-in through the proxy, from the loopback address `visitor`: its status."""

    def ask(method, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=limit(10), source_address=(visitor, 0))
        c.request(method, "/signin", body, headers or {})
        r = c.getresponse()
        r.read()
        c.close()
        return r

    token = _cookie_value(ask("GET").headers.get("Set-Cookie"), "onetrace_csrf")
    sent = f"username={name}&password={password}&csrf_token={token}"
    kind = {"Cookie": f"onetrace_csrf={token}", "Content-Type": "application/x-www-form-urlencoded"}
    return ask("POST", sent, kind).status


def test_one_visitor_s_wrong_passwords_leave_another_free(behind, examined):
    got = [_sign_in(behind, "127.0.0.2", f"nobody{i}", "wrong") for i in range(21)]
    examined(len(got) + 1, "sign-ins through a proxy that writes a port")
    assert got == [401] * 20 + [429]
    assert _sign_in(behind, "127.0.0.3", "alice", "correct+horse+battery+staple") == 303
