"""The client's address behind a trusted proxy, where the client itself is inside the trusted range.

`rate_limit.client_address` walks `X-Forwarded-For` from the right to the first entry that isn't trusted; where every
entry is trusted, the leftmost. A client inside the trusted subnet (on Container Apps, a workload in the
environment's own subnet) is trusted by its address: its own entry, appended by the proxy, is the only one, so it is
read as itself, never as the proxy that reached the console. A client outside the range is read as itself, whatever
it wrote to the left of the proxy's entry.
"""

from __future__ import annotations

import pytest

TRUSTED = ["10.0.0.0/16", "100.100.0.0/17"]
PROXY = "100.100.0.15"


@pytest.mark.parametrize(
    ("forwarded", "client"),
    [
        (["10.0.4.7"], "10.0.4.7"),
        (["10.0.4.7:50123"], "10.0.4.7"),
        (["10.0.4.7, 100.100.0.20"], "10.0.4.7"),
    ],
    ids=["its own entry", "its own entry with a port", "through a second trusted hop"],
)
def test_a_client_inside_the_trusted_subnet_is_read_as_itself_not_as_the_proxy(forwarded, client, examined):
    from onetrace_console.rate_limit import client_address

    examined(1, f"X-Forwarded-For {forwarded} from {PROXY}")
    assert client_address(PROXY, forwarded, TRUSTED) == client


def test_a_client_outside_the_range_is_read_as_itself_whatever_it_wrote_to_the_left(examined):
    from onetrace_console.rate_limit import client_address

    examined(1, "a forged entry to the left of the proxy's")
    assert client_address(PROXY, ["6.6.6.6, 203.0.113.9"], TRUSTED) == "203.0.113.9"


def test_a_peer_outside_the_range_is_the_client_whatever_the_header_says(examined):
    from onetrace_console.rate_limit import client_address

    examined(1, "a header from an untrusted peer")
    assert client_address("203.0.113.9", ["10.0.4.7"], TRUSTED) == "203.0.113.9"
