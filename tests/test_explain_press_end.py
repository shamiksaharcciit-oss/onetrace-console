"""A press of Explain is said to have ended only once its end's work is done: the comparison's page drawn again, and
its audit entry appended (`explain.start`'s `done`). Then `explain.wait` returns, and the panel's script, polling
`/explain/state`, hears that the press has ended and reloads the page, which by then is the new one.

Once said the other way round, `wait` returned, and a test's teardown ran, while the page was still being drawn: the
drawing thread raised (a store object gone from under it), and a panel could reload the old page.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.request

from tests.http_limits import limit
from tests.test_explain_one_press import _press, console  # noqa: F401  (console)
from tests.test_explain_panel import _fake, pair  # noqa: F401  (pair)


def _slow_redraw(monkeypatch, store, comparison, seconds: float = 0.5):
    """The comparison's page drawn again slowly at the press's end (`done`, once the press's running file is gone);
    raising, in the press's own thread, where the press was already said to have ended. Its exceptions recorded."""
    from onetrace_console import explain, serve

    real, raised, now = serve._render_diff_page, [], {"drawing": 0}
    began, ended = threading.Event(), threading.Event()
    running = explain.folder_of(store, comparison.key) / explain.RUNNING_FILE

    def slow(*args, **kwargs):
        if running.exists():
            return real(*args, **kwargs)
        now["drawing"] += 1
        began.set()
        try:
            time.sleep(seconds)
            t = explain._THREADS.get(comparison.key)
            if t is not None and t.finished.is_set():
                raise RuntimeError("the comparison's page was drawn again after its press was said to have ended")
            return real(*args, **kwargs)
        finally:
            now["drawing"] -= 1
            ended.set()

    hook = threading.excepthook

    def record(args):
        raised.append(args.exc_value)
        hook(args)

    monkeypatch.setattr(threading, "excepthook", record)
    monkeypatch.setattr(serve, "_render_diff_page", slow)
    return began, ended, raised, now


def test_the_press_is_said_to_have_ended_only_after_its_page_is_drawn_again(console, monkeypatch, examined):
    from onetrace_console import explain

    base, store, comparison, config = console
    _fake(config, "mixed.json")
    began, ended, raised, now = _slow_redraw(monkeypatch, store, comparison)
    status, _said = _press(base, f"/explain?c={comparison.key}")
    assert status == 202
    assert explain.wait(comparison.key, timeout=limit(120))
    examined(1, "a press and its end")
    ended.wait(timeout=limit(10))
    deadline = time.monotonic() + limit(10)
    while now["drawing"] and time.monotonic() < deadline:
        time.sleep(0.05)
    if raised:
        raise raised[0]
    assert began.is_set() and ended.is_set() and not now["drawing"], "the page is drawn again before the press ends"


def test_the_panel_hears_the_press_ended_only_once_its_page_is_drawn_again(console, monkeypatch, examined):
    from onetrace_console import explain

    base, store, comparison, config = console
    _fake(config, "mixed.json")
    began, ended, raised, _now = _slow_redraw(monkeypatch, store, comparison)
    status, _said = _press(base, f"/explain?c={comparison.key}")
    assert status == 202 and began.wait(timeout=limit(120)), "the page drawn again at the press's end"
    with urllib.request.urlopen(base + f"/explain/state?c={comparison.key}", timeout=limit(30)) as r:
        said = json.loads(r.read())
    examined(1, "the panel's poll during the drawing")
    assert said == {"running": False} and ended.is_set(), (said, "the poll answered while the page was being drawn")
    assert explain.wait(comparison.key, timeout=limit(30))


def _get(base: str, path: str) -> tuple[int, dict | None, float]:
    t0 = time.monotonic()
    with urllib.request.urlopen(base + path, timeout=limit(30)) as r:
        body = r.read()
        status = r.status
    try:
        said = json.loads(body)
    except ValueError:
        said = None
    return status, said, time.monotonic() - t0


def test_a_poll_held_for_the_end_holds_only_itself_and_at_its_bound_says_still_finishing(
    console, monkeypatch, examined
):
    """The poll waits for the press's end (`explain.SETTLE_SECONDS`) on its own request's thread: every other page is
    served meanwhile. Past the bound it answers a named state, the press still finishing, and the panel goes on
    polling; never an error, and never "ended" while the page is still being drawn."""
    from onetrace_console import explain

    base, store, comparison, config = console
    _fake(config, "mixed.json")
    monkeypatch.setattr(explain, "SETTLE_SECONDS", 1.0)
    began, ended, _raised, _now = _slow_redraw(monkeypatch, store, comparison, seconds=3.0)
    status, _said = _press(base, f"/explain?c={comparison.key}")
    assert status == 202 and began.wait(timeout=limit(120))
    held: dict = {}
    poll = threading.Thread(target=lambda: held.update(got=_get(base, f"/explain/state?c={comparison.key}")))
    poll.start()
    time.sleep(0.2)
    other = _get(base, "/healthz")
    poll.join(timeout=limit(30))
    examined(2, "a held poll and a page asked beside it")
    assert other[0] == 200 and other[2] < 0.5 and "got" in held and poll.is_alive() is False, (other, held)
    code, said, took = held["got"]
    assert code == 200 and not ended.is_set(), (code, said)
    assert said["running"] is True and said["step"] == "finishing" and said["words"] == explain.FINISHING_LINE, said
    assert 0.9 <= took < 2.5, took
    assert explain.wait(comparison.key, timeout=limit(30)) and ended.wait(timeout=limit(10))


def test_a_press_that_raises_is_shown_failed_with_its_reason_not_left_in_its_thread(console, monkeypatch, examined):
    """A press stopped by an error of its own, outside what it catches (an object truly missing, say): kept as a
    failed attempt with the error's type and words, so the panel shows that press failed and why; and nothing is
    raised in the press's thread."""
    from onetrace_console import explain
    from onetrace_console import store as store_module

    base, store, comparison, config = console
    _fake(config, "mixed.json")
    raised: list = []
    hook = threading.excepthook

    def record(args):
        raised.append(args.exc_value)
        hook(args)

    def missing(*args, **kwargs):
        raise store_module.StoreError("no object 3cc2d8f6")

    monkeypatch.setattr(threading, "excepthook", record)
    monkeypatch.setattr(explain, "_press", missing)
    status, _said = _press(base, f"/explain?c={comparison.key}")
    assert status == 202 and explain.wait(comparison.key, timeout=limit(30))
    time.sleep(0.2)
    examined(1, "a press stopped by its own error")
    assert not raised, raised
    where, _info = explain.flow(store, comparison.key)
    latest = [a for a in explain.attempts(store, comparison.key) if a["kind"] != "packet"][-1]
    assert where == explain.S_FAILED and latest["exit"] == "", (where, latest)
    assert "StoreError: no object 3cc2d8f6" in latest.get("note", ""), latest
