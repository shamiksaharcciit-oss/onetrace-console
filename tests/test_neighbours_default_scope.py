"""Where neighbours by input's default turns it on by itself, and where it never does.

On by default only for a single-user console on this machine: listening on a loopback address, public off, sign-in
off and no trusted proxy configured, and its store no one has chosen for. A console with sign-in on, or behind a
trusted proxy, is reached by others, whatever its listen address: it never fetches or embeds by itself, and turns it
on only when its operator does. A static export (`export-static`) draws a copy of a store's pages and never starts the
fetch.

These tests run with `ONETRACE_NEIGHBOURS_BY_DEFAULT` unset, as a person's console has it (the suite's conftest keeps
it at 0 elsewhere, so that no test console fetches); the fetch itself is replaced by a recorder, so nothing is fetched.
"""

from __future__ import annotations

import pytest

from tests.test_export_static import source  # noqa: F401  (a fixture, requested by name)

pytestmark = pytest.mark.skipif(
    not __import__("onetrace_console.neighbours", fromlist=["installed"]).installed(),
    reason="neighbours by input's packages are missing here",
)


@pytest.fixture
def started(monkeypatch):
    """`ONETRACE_NEIGHBOURS_BY_DEFAULT` unset, and every start of the fetch recorded, not run."""
    from onetrace_console.neighbours import fetching

    monkeypatch.delenv("ONETRACE_NEIGHBOURS_BY_DEFAULT", raising=False)
    calls: list = []
    monkeypatch.setattr(fetching, "start", lambda store, chosen, **k: calls.append((store.root, chosen, k.get("who"))))
    monkeypatch.setattr(fetching, "running", lambda store: False)
    return calls


def _config(**changes):
    from dataclasses import replace

    from onetrace_console.config import Config
    from onetrace_console.serve import LOCAL_HOST

    return replace(
        Config(), host=LOCAL_HOST, public=False, **{"sign_in": {**Config().sign_in, "enabled": False}, **changes}
    )


def _store(tmp_path):
    from onetrace_console.store import Store

    return Store(tmp_path / "store")


def test_a_single_user_console_on_this_machine_starts_the_default_fetch(started, tmp_path, examined):
    from onetrace_console import serve
    from onetrace_console.neighbours import settings

    store = _store(tmp_path)
    serve._neighbours_by_default(store, tmp_path, _config())
    examined(1, "a loopback console, sign-in off, no trusted proxy")
    assert started == [(store.root, settings.DEFAULT_CHOICE, settings.DEFAULT_WHO)]


#: Each console others reach, on a loopback address all the same: none starts the fetch by itself.
REACHED_BY_OTHERS = {
    "sign-in on": lambda c: {"sign_in": {**c.sign_in, "enabled": True}},
    "a trusted proxy in front of it": lambda c: {"tls_proxy": {"trusted": ["10.0.0.0/16"]}},
    "sign-in on, behind a trusted proxy": lambda c: {
        "sign_in": {**c.sign_in, "enabled": True},
        "tls_proxy": {"trusted": ["10.0.0.0/16"]},
    },
}


@pytest.mark.parametrize("what", sorted(REACHED_BY_OTHERS))
def test_a_console_others_reach_never_starts_the_fetch_by_itself(what, started, tmp_path, examined):
    from onetrace_console import serve

    store = _store(tmp_path)
    serve._neighbours_by_default(store, tmp_path, _config(**REACHED_BY_OTHERS[what](_config())))
    examined(1, what)
    assert started == []


def test_a_static_export_never_starts_the_fetch(source, started, tmp_path, examined):  # noqa: F811
    from onetrace_console import export_static

    root, _store_, (a, b), _stray, _cmp = source
    export_static.export(root, [a.key, b.key], tmp_path / "out")
    examined(1, "a static export of two runs, the default left unset")
    assert started == []
