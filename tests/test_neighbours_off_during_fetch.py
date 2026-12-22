"""Off while neighbours by input's default fetch runs: offered on the setup page, and it wins.

A console on this machine turns neighbours on by itself at its first start (`serve._neighbours_by_default`), fetching
the default model in the background. While that fetch runs, the setup page offers Turn off; and an Off written during
the fetch is the store's choice: when the fetch ends, nothing turns it on (`settings.turn_on` checks again, as it
writes, that no one chose since).

The fetch here is held at a gate (the model's files are never fetched), with `ONETRACE_NEIGHBOURS_BY_DEFAULT` unset.
"""

from __future__ import annotations

import json
import threading

import pytest

pytestmark = pytest.mark.skipif(
    not __import__("onetrace_console.neighbours", fromlist=["installed"]).installed(),
    reason="neighbours by input's packages are missing here",
)


@pytest.fixture
def held_fetch(monkeypatch, tmp_path):
    """A store whose default fetch has started and waits at a gate: (store, open the gate and wait for the end)."""
    from dataclasses import replace

    from onetrace_console import serve
    from onetrace_console.config import Config
    from onetrace_console.neighbours import embedder, fetching
    from onetrace_console.store import Store

    monkeypatch.delenv("ONETRACE_NEIGHBOURS_BY_DEFAULT", raising=False)
    started, gate = threading.Event(), threading.Event()
    calls = []

    def fetch(root, model, progress=None, **k):
        calls.append(model.name)
        if len(calls) == 1:  # the fetch itself; `turn_on`'s second look at the files passes at once
            started.set()
            assert gate.wait(30), "the test never opened the gate"

    monkeypatch.setattr(embedder, "fetch", fetch)
    store = Store(tmp_path / "store")
    config = replace(Config(), host=serve.LOCAL_HOST, public=False, sign_in={**Config().sign_in, "enabled": False})
    serve._neighbours_by_default(store, tmp_path, config)
    assert started.wait(30), "the default fetch did not start"

    def finish():
        gate.set()
        got = fetching.now(store)
        if got is not None and got.thread is not None:
            got.thread.join(30)

    yield store, finish
    gate.set()
    fetching.forget(store)


def test_the_setup_page_offers_turn_off_while_the_default_fetch_runs(held_fetch, examined):
    from onetrace_console.neighbours import pages

    store, finish = held_fetch
    page = pages.setup_page(store, csrf="t")
    finish()
    examined(1, "the setup page while the default model is fetched")
    assert 'action="/neighbours/off#neighbours-now"' in page
    assert pages.TURN_OFF in page


def test_an_off_during_the_default_fetch_wins(held_fetch, examined):
    from onetrace_console.neighbours import fetching, settings

    store, finish = held_fetch
    settings.turn_off(store)
    finish()
    examined(1, "an Off written while the default fetch ran")
    assert settings.read(store) is None
    assert json.loads(settings._path(store).read_text(encoding="utf-8"))["off"] is True
    assert fetching.now(store).refused == settings.OFF_DURING_FETCH
