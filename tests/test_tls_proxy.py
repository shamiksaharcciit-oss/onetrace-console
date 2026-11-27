"""A console behind a TLS-terminating load balancer: `tls_proxy.trusted` (CIDR ranges, empty by default). With sign-in
on, a console that would listen on plain HTTP beyond loopback refuses to start, unless `tls_proxy.trusted` names the
proxy's ranges. Then it starts, saying so once; a request from any other address is refused with 403 before its body
is read; a request from a trusted address is served only if it says `X-Forwarded-Proto: https`; the client's address
is the rightmost `X-Forwarded-For` entry that isn't trusted; cookies stay `Secure`, HSTS is sent, and redirects go to
`sign_in.public_url`, whatever `Host` says. Without it, nothing changes.
"""

from __future__ import annotations

import http.client
import json
import socket
from urllib.parse import urlsplit

import pytest

from onetrace_console import signin
from onetrace_console.config import Config, ConfigError, load
from onetrace_console.rate_limit import RateLimiter
from onetrace_console.serve import Handler
from onetrace_console.signin import InsecureListenerError, refuse_if_insecure
from tests.http_limits import limit
from tests.test_signin_flow import _cookie_value, signin_enabled  # noqa: F401

ORIGIN = "https://console.example.org"
HTTPS = {"X-Forwarded-Proto": "https"}


def _behind(trusted: list[str], **sign_in) -> Config:
    return Config(
        host="0.0.0.0",  # noqa: S104
        sign_in={"enabled": True, "public_url": ORIGIN, **sign_in},
        tls_proxy={"trusted": trusted},
    )


# ------------------------------------------------------------------------------------------------ at start


def test_without_tls_proxy_a_plain_listener_beyond_loopback_is_refused_as_before(examined):
    examined(1, "the default")
    assert Config().tls_proxy == {"trusted": []}
    with pytest.raises(InsecureListenerError, match="not loopback"):
        refuse_if_insecure(Config(host="0.0.0.0", sign_in={"enabled": True}))  # noqa: S104
    assert signin.listener_said(Config(host="0.0.0.0")) is None  # noqa: S104


def test_with_tls_proxy_the_console_starts_and_says_where_tls_ends(examined):
    config = _behind(["10.0.0.0/16", "10.1.0.0/16"])
    examined(1, "a console behind a trusted proxy")
    refuse_if_insecure(config)
    assert signin.listener_said(config) == "TLS ends at a trusted proxy: 10.0.0.0/16, 10.1.0.0/16"


@pytest.mark.parametrize(
    "tls_proxy, sign_in, why",
    [
        ({"trusted": "10.0.0.0/16"}, {}, "list of CIDR ranges"),
        ({"trusted": ["not-a-range"]}, {}, "list of CIDR ranges"),
        ({"trusted": [7]}, {}, "list of CIDR ranges"),
        ({"trusted": ["0.0.0.0/0"]}, {}, "every address"),
        ({"trusted": ["::/0"]}, {}, "every address"),
        ({"trusted": ["10.0.0.0/16"], "other": 1}, {}, "unknown tls_proxy key"),
        ({"trusted": ["10.0.0.0/16"]}, {"enabled": True}, "sign_in.public_url"),
        ({"trusted": ["10.0.0.0/16"]}, {"enabled": True, "public_url": "http://console.example.org"}, "https"),
    ],
)
def test_a_tls_proxy_that_is_not_ranges_trusts_everyone_or_has_no_https_origin_is_refused(
    tmp_path, tls_proxy, sign_in, why, examined
):
    p = tmp_path / "config.json"
    p.write_text(json.dumps({"tls_proxy": tls_proxy, "sign_in": sign_in}), encoding="utf-8")
    examined(1, f"tls_proxy {tls_proxy!r}, sign_in {sign_in!r}")
    with pytest.raises(ConfigError, match=why):
        load(p)


# ---------------------------------------------------------------------------------------- each request


@pytest.fixture
def behind(signin_enabled, monkeypatch):  # noqa: F811
    """The live sign-in console, its configuration swapped for one behind a proxy at `trusted`."""

    def use(trusted: list[str], **sign_in) -> str:
        monkeypatch.setattr(Handler, "config", _behind(trusted, **sign_in))
        return signin_enabled

    return use


def _ask(base: str, method: str, path: str, headers: dict | None = None, body: bytes | None = None):
    split = urlsplit(base)
    conn = http.client.HTTPConnection(split.hostname, split.port, timeout=limit(10))
    try:
        conn.request(method, path, body=body, headers=headers or {})
        resp = conn.getresponse()
        return resp.status, resp.read(), resp.headers
    finally:
        conn.close()


def test_a_request_from_outside_the_trusted_ranges_is_refused_before_its_body_is_read(behind, examined):
    base = behind(["10.0.0.0/8"])  # the test's own address, 127.0.0.1, is outside it
    split = urlsplit(base)
    examined(1, "a POST promising a body it never sends")
    with socket.create_connection((split.hostname, split.port), timeout=limit(10)) as s:
        s.sendall(
            b"POST /signin HTTP/1.1\r\nHost: console.example.org\r\nX-Forwarded-Proto: https\r\n"
            b"Content-Type: application/x-www-form-urlencoded\r\nContent-Length: 100000\r\n\r\n"
        )
        answer = s.recv(4096)
    assert answer.startswith(b"HTTP/1.0 403") or answer.startswith(b"HTTP/1.1 403"), answer[:80]
    status, _, _ = _ask(base, "GET", "/signin", HTTPS)
    assert status == 403


@pytest.mark.parametrize("proto, want", [(None, 403), ("http", 403), ("https, http", 403), ("https", 200)])
def test_a_trusted_address_is_served_only_when_it_says_https(behind, proto, want, examined):
    base = behind(["127.0.0.1/32"])
    examined(1, f"X-Forwarded-Proto {proto!r}")
    status, _, _ = _ask(base, "GET", "/signin", {} if proto is None else {"X-Forwarded-Proto": proto})
    assert status == want


def test_the_probes_answer_the_platform_without_the_header(behind, examined):
    base = behind(["10.0.0.0/8"])
    examined(2, "probes from loopback")
    assert _ask(base, "GET", "/healthz")[0] == 200
    assert _ask(base, "POST", "/healthz", body=b"")[0] == 403


def _try(base: str, forwarded: str) -> int:
    status, body, headers = _ask(base, "GET", "/signin", HTTPS)
    assert status == 200, body
    csrf = _cookie_value(headers.get_all("Set-Cookie"), "onetrace_csrf")
    status, _, _ = _ask(
        base,
        "POST",
        "/signin",
        {
            **HTTPS,
            "X-Forwarded-For": forwarded,
            "Cookie": f"onetrace_csrf={csrf}",
            "Origin": ORIGIN,
            "Content-Type": "application/x-www-form-urlencoded",
        },
        f"username=alice&password=wrong+wrong+wrong&csrf_token={csrf}".encode(),
    )
    return status


@pytest.mark.parametrize(
    "forwarded, want",
    [
        #: A forged leftmost entry is passed over: the same client, counted once over.
        (["6.6.6.6, 198.51.100.1", "7.7.7.7, 198.51.100.1"], [401, 429]),
        #: Two clients behind the same forged entry, counted apart.
        (["6.6.6.6, 198.51.100.1", "6.6.6.6, 198.51.100.2"], [401, 401]),
    ],
)
def test_the_client_is_the_rightmost_untrusted_forwarded_address(behind, monkeypatch, forwarded, want, examined):
    base = behind(["127.0.0.1/32"])
    monkeypatch.setattr(Handler, "rate_limit_per_client", RateLimiter(max_attempts=1, window_seconds=60))
    got = [_try(base, f) for f in forwarded]
    examined(len(got), "sign-in attempts")
    assert got == want


def test_cookies_stay_secure_hsts_is_sent_and_redirects_go_to_the_configured_origin(behind, examined):
    base = behind(["127.0.0.1/32"])
    status, _, headers = _ask(base, "GET", "/signin", HTTPS)
    assert status == 200
    cookies = headers.get_all("Set-Cookie")
    examined(len(cookies), "cookies set")
    assert cookies and all("Secure" in c for c in cookies), cookies
    assert headers["Strict-Transport-Security"] == "max-age=31536000"
    status, _, headers = _ask(base, "GET", "/", {**HTTPS, "Host": "attacker.example"})
    assert status in (302, 303)
    assert headers["Location"] == f"{ORIGIN}/signin"
    assert headers["Strict-Transport-Security"] == "max-age=31536000"


def test_without_tls_proxy_no_hsts_and_redirects_stay_relative(signin_enabled, examined):  # noqa: F811
    examined(1, "a console with no proxy configured")
    status, _, headers = _ask(signin_enabled, "GET", "/", {"Host": "attacker.example"})
    assert status in (302, 303) and headers["Location"] == "/signin"
    assert "Strict-Transport-Security" not in headers
