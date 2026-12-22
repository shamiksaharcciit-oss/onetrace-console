"""`neighbours.by_default`: the operator's own switch for neighbours by input's default.

True by default: a single-user console on this machine turns neighbours on by itself, as before (where its store no one
has chosen for, the extra installed). False: it never does, from the store's first start on, so the default model is
never fetched; the operator can still turn neighbours on at `/neighbours/setup`. Set in the configuration file, or by
`ONETRACE_CONSOLE_NEIGHBOURS__BY_DEFAULT=false`.

As in `tests/test_neighbours_default_scope.py`: `ONETRACE_NEIGHBOURS_BY_DEFAULT` unset, and the fetch replaced by a
recorder, so nothing is fetched.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.test_neighbours_default_scope import _config, _store, started  # noqa: F401 - `started`, a fixture

pytestmark = pytest.mark.skipif(
    not __import__("onetrace_console.neighbours", fromlist=["installed"]).installed(),
    reason="neighbours by input's packages are missing here",
)

ROOT = Path(__file__).resolve().parents[1]


def _with(by_default):
    return _config(neighbours={"by_default": by_default})


def _given(text: str) -> object:
    """The configuration's `neighbours` from a file holding `text`, or the refusal's words."""
    from onetrace_console.config import ConfigError, _from_mapping

    try:
        return _from_mapping({"neighbours": json.loads(text)}, source="console.json").neighbours
    except ConfigError as e:
        return str(e)
    except TypeError as e:
        return f"TypeError: {e}"


def test_it_is_true_by_default_and_the_shipped_defaults_say_so(examined):
    from onetrace_console.config import Config

    shipped = json.loads((ROOT / "config" / "default.json").read_text(encoding="utf-8"))
    examined(2, "the defaults: the code's and the shipped file's")
    assert getattr(Config(), "neighbours", None) == {"by_default": True}
    assert shipped.get("neighbours") == {"by_default": True}


def test_false_keeps_a_store_s_first_start_from_fetching(started, tmp_path, examined):  # noqa: F811
    from onetrace_console import serve
    from onetrace_console.neighbours import settings

    off, on = _store(tmp_path / "off"), _store(tmp_path / "on")
    try:
        serve._neighbours_by_default(off, tmp_path, _with(False))
        serve._neighbours_by_default(on, tmp_path, _with(True))
    except TypeError as e:
        started.append(f"TypeError: {e}")
    examined(2, "a first start with by_default false, and with true")
    assert started == [(on.root, settings.DEFAULT_CHOICE, settings.DEFAULT_WHO)]
    #: Nothing is chosen for it either: the operator's own Turn on at the setup page is still theirs to make.
    assert settings.chosen(off) is False


def test_its_variable_gives_it(examined):
    from onetrace_console import config_env
    from onetrace_console.config import Config

    try:
        got: object = config_env.overlay({"ONETRACE_CONSOLE_NEIGHBOURS__BY_DEFAULT": "false"}, Config())
    except ValueError as e:
        got = str(e)
    examined(1, "the variable")
    assert got == (
        {"neighbours": {"by_default": False}},
        [("neighbours.by_default", "ONETRACE_CONSOLE_NEIGHBOURS__BY_DEFAULT")],
    )


@pytest.mark.parametrize(
    "text, said",
    [
        ('{"by_default": "no"}', "console.json: neighbours.by_default must be true or false, got 'no'"),
        (
            '{"by_default": true, "model": "x"}',
            "console.json: unknown neighbours key(s) ['model']. Known keys: ['by_default'].",
        ),
        ('"off"', "console.json: neighbours must be an object with one key, by_default, got 'off'"),
    ],
)
def test_anything_but_true_or_false_is_refused(text, said, examined):
    examined(1, "a wrong neighbours setting")
    assert _given(text) == said


def test_false_and_true_are_read_from_a_file(examined):
    examined(2, "the two values")
    assert [_given('{"by_default": false}'), _given('{"by_default": true}')] == [
        {"by_default": False},
        {"by_default": True},
    ]
