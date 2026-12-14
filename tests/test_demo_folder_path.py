"""1.1's known issue: on Windows with long paths off, the demo started from a folder whose path is over about 100
characters failed partway, Windows refusing a path over 259 characters below it. The demo now measures before it
builds anything: started there from a folder too long for its deepest file, it refuses at once, saying the folder's
length, the most it may be, and the two ways out (a shorter folder, or long paths on). The most is derived from the
deepest path the demo writes, measured here on a built demo, so it stays true as the demo changes.
"""

from __future__ import annotations

import os

import pytest

from onetrace_console import folder_load as fl


def _deepest(folder) -> int:
    """The longest path below `folder`, in characters, as Windows counts it (one separator a level): each file's, and
    each folder's with a temporary file an atomic write makes in it (`.tmp-` and 8 characters: `storage.OWN_PREFIX`)."""
    files = [len(os.path.relpath(os.path.join(d, f), folder)) for d, _, fs in os.walk(folder) for f in fs]
    temps = [len(os.path.relpath(d, folder)) + 1 + len(".tmp-") + 8 for d, _, _ in os.walk(folder) if d != str(folder)]
    return max(files + temps)


def test_the_deepest_path_the_demo_writes_is_within_what_the_limit_allows(shared_demo, tmp_path, examined):
    """The demo folder as built (its store, pages included), with the temporary file an atomic write makes: within
    `DEMO_DEEPEST`, which the limit is derived from."""
    from tests.conftest import demo_copy

    deepest = _deepest(demo_copy(shared_demo, tmp_path / "demo"))
    examined(1, "built demo folder")
    assert deepest <= fl.DEMO_DEEPEST, (deepest, fl.DEMO_DEEPEST)
    assert fl.demo_folder_limit() + 1 + len(fl.own_demo_folder()) + 1 + fl.DEMO_DEEPEST <= fl.WINDOWS_PATH


@pytest.mark.parametrize("long_paths", [False, True])
def test_on_windows_a_folder_too_long_is_refused_before_anything_is_built(tmp_path, monkeypatch, long_paths, examined):
    from onetrace_console import demo_store, explain

    built = []
    monkeypatch.setattr(demo_store, "build", lambda target: built.append(target))
    monkeypatch.setattr(explain, "_on_windows", lambda: True)
    monkeypatch.setattr(explain, "long_paths", lambda: long_paths)
    limit = fl.demo_folder_limit()
    deep = tmp_path / ("d" * max(1, limit - len(str(tmp_path))))
    examined(1, "start")
    assert len(str(deep)) > limit
    if long_paths:
        fl.demo_folder(deep)
        assert built == [deep / fl.own_demo_folder()]
        return
    with pytest.raises(fl.LoadRefused) as refused:
        fl.demo_folder(deep)
    assert built == [], "the demo was built before the folder's length was looked at"
    said = str(refused.value)
    assert f"{len(str(deep))} characters" in said and f"at most {limit}" in said
    assert "long paths" in said


def test_off_windows_or_short_enough_nothing_is_refused(tmp_path, monkeypatch, examined):
    from onetrace_console import demo_store, explain

    built = []
    monkeypatch.setattr(demo_store, "build", lambda target: built.append(target))
    monkeypatch.setattr(explain, "_on_windows", lambda: False)
    fl.demo_folder(tmp_path / ("e" * 200))
    monkeypatch.setattr(explain, "_on_windows", lambda: True)
    monkeypatch.setattr(explain, "long_paths", lambda: False)
    fl.demo_folder(tmp_path / "short")
    examined(2, "starts")
    assert len(built) == 2
