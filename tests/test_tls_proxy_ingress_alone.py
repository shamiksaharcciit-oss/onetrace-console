"""Behind Container Apps' ingress, the console trusts the ingress alone, never the environment's subnet.

Both Azure templates give `tls_proxy.trusted` from one input (Terraform `tls_proxy_trusted`, Bicep `tlsProxyTrusted`),
the same default in both: the range the ingress was observed reaching the app from. The environment's other workloads
are clients: one inside the subnet that writes a forged `X-Forwarded-For` reaches the console through the ingress,
which appends the client's own address; with the subnet untrusted, that address is the client the sign-in limit counts
and the request's log line names. A request through a trusted proxy is the address that proxy appended.

The live console here listens on loopback, so loopback stands for the ingress (`127.0.0.1/32`); the clients are the
addresses it appends.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from onetrace_console.rate_limit import RateLimiter
from onetrace_console.serve import Handler
from tests.test_signin_flow import signin_enabled  # noqa: F401
from tests.test_tls_proxy import _try, behind  # noqa: F401

REPO = Path(__file__).resolve().parent.parent
INGRESS = ["127.0.0.1/32"]


def _terraform_defaults() -> list:
    """Each default the Terraform gives `tls_proxy_trusted`: one, where the input is declared once."""
    text = (REPO / "deploy/terraform/azure/variables.tf").read_text(encoding="utf-8")
    blocks = re.findall(r'^variable "tls_proxy_trusted" \{\n(.*?)\n\}', text, re.M | re.S)
    return [ast.literal_eval(d) for b in blocks for d in re.findall(r"^\s*default\s*=\s*(\[.*\])\s*$", b, re.M)]


def _bicep_defaults() -> list:
    """Each default the Bicep gives `tlsProxyTrusted`: one, where the parameter is declared once."""
    text = (REPO / "deploy/bicep/main.bicep").read_text(encoding="utf-8")
    return [ast.literal_eval(d) for d in re.findall(r"^param tlsProxyTrusted array = (\[.*\])\s*$", text, re.M)]


def test_both_templates_default_the_trusted_input_to_the_same_ingress_range(examined):
    examined(2, "the trusted input's default in the Terraform and the Bicep")
    assert _terraform_defaults() == _bicep_defaults() == [["100.100.0.0/17"]]


@pytest.fixture
def logged(monkeypatch):
    """The client each request's log line names (`address_string`, the client as `_client` reads it)."""
    seen: list[tuple[str, str]] = []
    plain = Handler.log_message

    def record(self, fmt, *args):
        seen.append((self.requestline.split(" ")[0] if self.requestline else "", self.address_string()))
        return plain(self, fmt, *args)

    monkeypatch.setattr(Handler, "log_message", record)
    return seen


def test_a_client_inside_the_subnet_with_a_forged_header_is_keyed_and_logged_by_its_own_address(
    behind,  # noqa: F811
    logged,
    monkeypatch,
    examined,
):
    base = behind(INGRESS)
    monkeypatch.setattr(Handler, "rate_limit_per_client", RateLimiter(max_attempts=1, window_seconds=60))
    #: The client 10.0.4.7, in the environment's subnet, writes a different forged entry each time; the ingress appends
    #: its own address. Keyed by 10.0.4.7, the second attempt is over the limit.
    got = [_try(base, forged) for forged in ("6.6.6.6, 10.0.4.7", "7.7.7.7, 10.0.4.7")]
    examined(len(got), "sign-in attempts from one client in the subnet, each with another forged entry")
    assert got == [401, 429]
    assert [address for method, address in logged if method == "POST"] == ["10.0.4.7", "10.0.4.7"]


def test_a_request_through_a_trusted_proxy_is_keyed_by_the_address_the_proxy_appended(
    behind,  # noqa: F811
    logged,
    monkeypatch,
    examined,
):
    base = behind(INGRESS)
    monkeypatch.setattr(Handler, "rate_limit_per_client", RateLimiter(max_attempts=1, window_seconds=60))
    got = [_try(base, appended) for appended in ("203.0.113.9", "203.0.113.9", "198.51.100.4")]
    examined(len(got), "sign-in attempts through the proxy, two from one client and one from another")
    assert got == [401, 429, 401]
    assert [address for method, address in logged if method == "POST"] == ["203.0.113.9", "203.0.113.9", "198.51.100.4"]
