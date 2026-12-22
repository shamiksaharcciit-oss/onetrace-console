"""One rule for "on this machine", wherever the console asks it of a host: `localhost`, or a loopback address
(127.0.0.0/8, ::1, or ::1's IPv4-mapped form of a 127 address), as Explain and its setup page take it.

Every place that asks (a console's listening address, sign-in's plain-HTTP rule, Explain's model on this machine,
trace forwarding's plain-HTTP destination, a default turned on only for a console on this machine) asks this function,
so a console set to listen on `localhost` is the same as one on 127.0.0.1 everywhere.
"""

from __future__ import annotations

import ipaddress


def this_machine(host: str) -> bool:
    """Whether `host` (a name or an address, an IPv6 one with or without its brackets) is this machine's."""
    name = host.strip()
    if name.lower() == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(name.strip("[]"))
    except ValueError:
        return False
    return (getattr(ip, "ipv4_mapped", None) or ip).is_loopback
