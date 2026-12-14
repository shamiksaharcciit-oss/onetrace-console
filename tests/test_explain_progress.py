"""The Explain panel while a press runs: its four steps follow the press, with the time so far and a working mark;
Explain is shown and not pressable, beside a Cancel that stops the command; and every way a press ends ends the panel's
wait, said in words: a press that could not start leaves the next one free, and a press a stopped console left behind
is said to have ended, never shown as being made for ever.

The model is a fake endpoint on 127.0.0.1 (`tests/test_explain_waits.py`): it answers once the test lets it.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time

import pytest

from tests.test_explain_panel import _text, pair  # noqa: F401  (pair: a fixture)
from tests.test_explain_setup import local  # noqa: F401  (a fixture)
from tests.test_explain_waits import _until, endpoint, held  # noqa: F401  (fixtures)


def _waiting(explain, store, key):
    return _until(lambda: (s := explain.state(store, key))["running"] and s["step"] == "waiting" and s)


def _buttons(panel: str) -> dict[str, str]:
    """Each of the panel's presses, by its words: its tag as drawn."""
    return {_text(m.group(2)): m.group(1) for m in re.finditer(r"(<button[^>]*>)(.*?)</button>", panel, re.S)}


def _marked(panel: str) -> list[str]:
    return re.findall(r'<li data-step="([a-z]+)" aria-current="step">', panel)


# ------------------------------------------------------------------ a press that can't start


def test_a_press_that_could_not_write_its_running_file_leaves_the_next_press_free(pair, monkeypatch, examined):
    """On Windows a file another reader holds open can't be replaced: the press that met it could not start, and the
    comparison's lock was left held, so every later press was refused as one "being made"."""
    from onetrace_console import explain

    store, comparison, _ = pair

    def refused(folder, s):
        raise PermissionError(13, "Access is denied")

    monkeypatch.setattr(explain, "_set_state", refused)
    with pytest.raises(PermissionError):
        explain.start(comparison, store)
    examined(1, "press after one that could not start")
    lock = explain._lock(comparison.key)
    assert lock.acquire(blocking=False), "the comparison's lock is still held: every later press is refused"
    lock.release()


# ------------------------------------------------------------------ a press a stopped console left


@pytest.mark.parametrize("left", ["by another process", "by a console before 1.2"])
def test_a_running_file_a_stopped_console_left_ends_and_is_said(pair, left, examined):
    from onetrace_console import explain

    store, comparison, _ = pair
    folder = explain.folder_of(store, comparison.key)
    folder.mkdir(parents=True, exist_ok=True)
    planted = {"kind": "explain", "started_at": explain._now(), "model": "m", "step": "preparing"}
    if left == "by another process":
        planted["pid"] = os.getpid() + 1
    explain._set_state(folder, planted)
    examined(1, "left running file")
    assert explain.state(store, comparison.key) == {"running": False}
    assert not (folder / explain.RUNNING_FILE).exists()
    assert explain.attempts(store, comparison.key)[-1]["note"] == explain.INTERRUPTED
    panel = explain.panel(comparison, store, public=False)
    assert 'data-flow="failed"' in panel and 'data-explain="running"' not in panel, panel
    assert explain.INTERRUPTED in _text(panel)


# ------------------------------------------------------------------ while it runs


@pytest.mark.parametrize(("stage", "step"), [("preparing", "prepare"), ("waiting", "send"), ("checking", "read")])
def test_the_marked_step_is_the_running_press_s_own(pair, stage, step, examined):
    from onetrace_console import explain

    store, comparison, _ = pair
    folder = explain.folder_of(store, comparison.key)
    folder.mkdir(parents=True, exist_ok=True)
    explain._set_state(
        folder,
        {"kind": "explain", "started_at": explain._now(), "model": "m", "step": stage, "pid": os.getpid()},
    )
    panel = explain.panel(comparison, store, public=False)
    (folder / explain.RUNNING_FILE).unlink()
    examined(1, "running panel")
    assert _marked(panel) == [step], panel


def test_while_a_press_runs_explain_is_not_pressable_and_cancel_is_offered(held, examined):
    from onetrace_console import explain

    store, comparison, gate = held
    explain.start(comparison, store, send=True)
    try:
        _waiting(explain, store, comparison.key)
        panel = explain.panel(comparison, store, public=False)
    finally:
        gate.set()
        explain.wait(comparison.key, 120)
    examined(1, "running panel")
    pressed = _buttons(panel)
    assert set(pressed) == {explain.EXPLAIN, explain.CANCEL}, pressed
    assert " disabled" in pressed[explain.EXPLAIN] and " disabled" not in pressed[explain.CANCEL], pressed
    running = re.search(r'<p data-explain="running">(.*?)</p>', panel, re.S)
    assert running and 'class="working"' in running.group(1), panel
    assert re.search(r"\(\d+ s so far\)", _text(running.group(1))), running.group(1)


def test_cancel_while_a_press_runs_stops_its_command_and_nothing_comes_of_it(held, examined):
    from onetrace_console import explain

    store, comparison, gate = held
    explain.start(comparison, store, send=True)
    _waiting(explain, store, comparison.key)
    explain.cancel(comparison, store)
    try:
        ended = explain.wait(comparison.key, 30)
    finally:
        gate.set()
        explain.wait(comparison.key, 120)
    examined(1, "cancelled press")
    assert ended, "Cancel did not stop the press: it ran until the model answered"
    assert explain.attempts(store, comparison.key)[-1]["note"] == explain.CANCELLED_RUNNING
    assert explain.explanations(store, comparison.key) == []
    panel = explain.panel(comparison, store, public=False)
    assert 'data-explain="running"' not in panel and explain.CANCELLED_RUNNING in _text(panel), panel


# ------------------------------------------------------------------ in a browser

BROWSER = r"""
import json, sys, time
from playwright.sync_api import sync_playwright
url, flag = sys.argv[1], sys.argv[2]
seen, lines, explain_off, cancel_shown, pressable = [], [], [], [], 0
WATCH = '''() => { window.__pressable = 0; new MutationObserver(() => setTimeout(() => {
    const s = document.querySelector('section[data-section=explain]');
    const run = s && s.querySelector('[data-explain=running]');
    const ex = s && [...s.querySelectorAll('button[data-explain-post]')].find(
        b => b.getAttribute('data-explain-post').startsWith('/explain?c=')
             && !b.getAttribute('data-explain-post').includes('send=yes'));
    if (run && ex && !ex.disabled) window.__pressable += 1; }, 0)).observe(document.documentElement,
    {subtree: true, attributes: true, attributeFilter: ['disabled']}); }'''
with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page()
    page.goto(url)
    page.evaluate(WATCH)
    page.click("section[data-section=explain] button[data-explain-post^='/explain?c=']", timeout=20000)
    # Where the panel asks first (an address never sent to), Send.
    page.wait_for_timeout(1500)
    send = page.query_selector("section[data-section=explain] button[data-explain-post*='send=yes']")
    if send is not None and send.is_visible():
        send.click()
    end = time.monotonic() + 120
    while time.monotonic() < end:
        try:
            got = page.evaluate('''() => {
                const s = document.querySelector('section[data-section=explain]');
                const at = s && s.querySelector('ol[data-explain=flow] li[aria-current=step]');
                const run = s && s.querySelector('[data-explain=running]');
                const ex = s && [...s.querySelectorAll('button[data-explain-post]')].find(
                    b => b.getAttribute('data-explain-post').startsWith('/explain?c=')
                         && !b.getAttribute('data-explain-post').includes('send=yes'));
                const cancel = s && s.querySelector("button[data-explain-post^='/explain/cancel']");
                return {flow: s ? s.getAttribute('data-flow') : '', at: at ? at.getAttribute('data-step') : '',
                        line: run ? run.textContent : '', working: !!(run && run.querySelector('.working')),
                        off: ex ? ex.disabled : null, cancel: !!(cancel && !cancel.hidden)};
            }''')
        except Exception:
            time.sleep(0.2)
            continue
        if got["at"] and (not seen or seen[-1] != got["at"]):
            seen.append(got["at"])
        try:
            pressable = max(pressable, page.evaluate("window.__pressable || 0"))
        except Exception:
            pass
        if got["line"]:
            lines.append([got["line"], got["working"]])
            explain_off.append(got["off"])
            cancel_shown.append(got["cancel"])
            if "send" in seen:
                open(flag, "w").close()
        if got["flow"] == "done":
            break
        time.sleep(0.2)
    b.close()
print(json.dumps({"seen": seen, "lines": lines, "off": explain_off, "cancel": cancel_shown, "pressable": pressable}))
"""


@pytest.mark.browser
@pytest.mark.skipif(
    not os.environ.get("ONETRACE_BROWSER_PYTHON"),
    reason="ONETRACE_BROWSER_PYTHON names no Python with Playwright's Chromium (the gate sets it)",
)
def test_in_a_browser_the_steps_advance_as_the_press_does(held, local, tmp_path, examined):
    """Pressed in Chromium: the panel's steps move from Prepare to Send while the model is asked, its line counts the
    seconds beside a working mark with Explain not pressable and Cancel shown, and the page ends at Read."""
    from onetrace_console import explain

    base, _, store, comparison, _ = local
    _, _, gate = held
    flag = tmp_path / "saw-send"

    def answer_once_the_browser_saw_send():
        end = time.monotonic() + 150
        while time.monotonic() < end and not flag.exists():
            time.sleep(0.1)
        #: Past the 3 s after which the shared busy state gives a pressed button back: the panel must keep Explain off.
        time.sleep(4.5)
        gate.set()

    threading.Thread(target=answer_once_the_browser_saw_send, daemon=True).start()
    script = tmp_path / "press.py"
    script.write_text(BROWSER, encoding="utf-8")
    try:
        done = subprocess.run(
            [os.environ["ONETRACE_BROWSER_PYTHON"], str(script), f"{base}/diff/{comparison.key}.html", str(flag)],
            capture_output=True,
            text=True,
            timeout=300,
        )
    finally:
        gate.set()
        explain.wait(comparison.key, 120)
    assert done.returncode == 0, done.stderr[-2000:]
    got = json.loads(done.stdout)
    examined(len(got["lines"]), "looks while the press ran")
    #: Prepare can close between two looks (a quick stage); Send and Read are always seen, in order.
    assert [s for s in got["seen"] if s in ("send", "read")][:2] == ["send", "read"], got["seen"]
    assert got["seen"][0] in ("prepare", "send") and got["seen"][-1] == "read", got["seen"]
    counted = [int(m.group(1)) for line, _ in got["lines"] if (m := re.search(r"\((\d+) s so far\)", line))]
    assert counted and max(counted) > min(counted), got["lines"]
    #: Each look while the press ran, by its place: its line, and whether the mark, Explain off and Cancel were shown.
    wrong = [
        (i, line, working, off, cancel)
        for i, ((line, working), off, cancel) in enumerate(zip(got["lines"], got["off"], got["cancel"], strict=True))
        if not (working and off and cancel)
    ]
    assert wrong == [], (len(got["lines"]), wrong)
    #: Watched between looks too: never a moment, after a change to it, that Explain was pressable while the press ran.
    assert got["pressable"] == 0, got["pressable"]
