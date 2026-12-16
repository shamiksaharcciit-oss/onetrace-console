"""One rule for "on this machine": `localhost`, or a loopback address, everywhere the console asks it of a host
named to it.

The host a console is told to listen on (and so the defaults kept for a console on this machine), sign-in's plain-HTTP
rule, Explain's model on this machine and its setup page, and trace forwarding's plain-HTTP destination each ask the
same function, so a console set to listen on `localhost` is the same as one on 127.0.0.1. (The address a server is
bound to, which it holds and never a name, is judged apart: tests/test_intake_contract.py.)
"""

from __future__ import annotations

import pytest

#: Each host, and whether it is this machine's.
HOSTS = {
    "127.0.0.1": True,
    "localhost": True,
    "LOCALHOST": True,
    "::1": True,
    "[::1]": True,
    "127.0.0.2": True,
    "::ffff:127.0.0.1": True,
    "10.0.0.1": False,
    "0.0.0.0": False,  # noqa: S104 - a host named, not bound
    "example.org": False,
    "localhost.example.org": False,
}


def _rules() -> dict:
    import importlib.util

    assert importlib.util.find_spec("onetrace_console.local_host") is not None, "the console has no one rule"
    from onetrace_console import explain, explain_setup, forwarding
    from onetrace_console.local_host import this_machine

    return {
        "the rule itself": this_machine,
        "Explain's setup page": explain_setup.local_listener,
        "trace forwarding": forwarding.loopback,
        "Explain's model": lambda h: explain.on_this_machine(
            f"http://{h if not (':' in h and not h.startswith('[')) else '[' + h + ']'}:8080/v1"
        ),
    }


@pytest.mark.parametrize("rule", ["the rule itself", "Explain's setup page", "trace forwarding", "Explain's model"])
def test_each_rule_says_the_same_of_each_host(rule, examined):
    ask = _rules()[rule]
    examined(len(HOSTS), f"hosts asked of {rule}")
    assert {h: ask(h) for h in HOSTS} == HOSTS


def test_sign_in_takes_plain_http_on_localhost_as_on_127_0_0_1(examined):
    from onetrace_console.config import Config
    from onetrace_console.signin import InsecureListenerError, refuse_if_insecure

    got = {}
    for host in ("127.0.0.1", "localhost", "127.0.0.2", "10.0.0.1"):
        try:
            refuse_if_insecure(Config(host=host, sign_in={**Config().sign_in, "enabled": True}))
            got[host] = "taken"
        except InsecureListenerError:
            got[host] = "refused"
    examined(len(got), "listeners with sign-in on and no TLS")
    assert got == {"127.0.0.1": "taken", "localhost": "taken", "127.0.0.2": "taken", "10.0.0.1": "refused"}


def test_a_console_on_localhost_gets_this_machine_s_neighbours_default(monkeypatch, tmp_path, examined):
    """`localhost` is this machine: a single-user console there turns neighbours on by default, as one on 127.0.0.1."""
    from dataclasses import replace

    from onetrace_console import serve
    from onetrace_console.config import Config
    from onetrace_console.neighbours import fetching, installed
    from onetrace_console.store import Store

    if not installed():
        pytest.skip("neighbours by input's packages are missing here")
    monkeypatch.delenv("ONETRACE_NEIGHBOURS_BY_DEFAULT", raising=False)
    started: list = []
    monkeypatch.setattr(fetching, "start", lambda store, chosen, **k: started.append(chosen))
    monkeypatch.setattr(fetching, "running", lambda store: False)
    config = replace(Config(), host="localhost", public=False, sign_in={**Config().sign_in, "enabled": False})
    serve._neighbours_by_default(Store(tmp_path / "store"), tmp_path, config)
    examined(1, "a console listening on localhost")
    assert len(started) == 1
