"""A stored record reads the same on every host; only writing its paths as files refuses a name Windows can't hold.

A store a console wrote on Linux can hold a path such as `notes/NUL`, which on Windows names the null device. Reading
the record never opens a listed path as a file: a listed file's bytes are read by its object key (`objects/<sha256>`),
and the path is only a name. So the record parses to the same run on Windows as on Linux, and the run's pages draw.
Where the paths become files, on Windows the run is refused, naming the path, before anything is written: laying the run
out for a check (`checks.materialise`), and the copy of the run a decision is made in (`decisions.plan`, before
`decisions.prepare` unpacks it). On Linux nothing changes.

Each case fakes the host where the code under test asks for it: the store's and ingest's `os.name`, and
`checks._on_windows`. No such name is ever created on this disk.
"""

from __future__ import annotations

import os
from dataclasses import replace

import pytest

from tests.test_fourth_review_fixes import _with_note
from tests.test_materialise_windows_names import CASES

#: A device name and a name holding a reserved character, as a Linux console can store them.
HELD = ("notes/NUL", "notes/a<b.txt")


class _HostOs:
    """The `os` module, with `name` taken for another host's; everything else this host's own."""

    def __init__(self, name: str) -> None:
        self.name = name

    def __getattr__(self, attr):
        return getattr(os, attr)


def _as_on(host: str, monkeypatch) -> None:
    from onetrace_console import checks, ingest
    from onetrace_console import store as store_module

    name = "nt" if host == "windows" else "posix"
    monkeypatch.setattr(store_module, "os", _HostOs(name))
    monkeypatch.setattr(ingest, "os", _HostOs(name))
    monkeypatch.setattr(checks, "_on_windows", lambda: host == "windows")


def _stored(files, store, names) -> str:
    """The key of a stored run holding each of `names`: delivered with plain names in their place, then renamed in the
    store through its own writer, as a store a console wrote on Linux holds them."""
    from onetrace_console.ingest import Accepted, accept
    from tests.conftest import make_tar

    plain = {f"notes/plain-{i}.txt": n for i, n in enumerate(names)}
    delivery = files
    for i, p in enumerate(plain):
        delivery = _with_note(delivery, p, f"note {i}\n".encode())
    result = accept(make_tar(delivery), store)
    assert isinstance(result, Accepted), result
    run = replace(result.run, listing=tuple((plain.get(p, p), k) for p, k in result.run.listing))
    store.put_run(run)
    return run.key


def test_a_record_parses_the_same_on_windows_as_on_linux(files, store, monkeypatch, examined):
    from onetrace_console.store import StoredRun

    key = _stored(files, store, HELD)
    raw = (store.root / "runs" / f"{key}.json").read_text(encoding="utf-8")
    got = {}
    for host in ("linux", "windows"):
        _as_on(host, monkeypatch)
        got[host] = (StoredRun.from_json(raw), store.get_run(key))
    examined(len(got), "hosts the record was parsed on")
    assert got["windows"] == got["linux"]
    parsed, read = got["windows"]
    assert parsed == read and parsed.listing == got["linux"][0].listing
    assert set(HELD) <= {p for p, _k in parsed.listing}


@pytest.mark.parametrize("name", CASES)
def test_on_windows_the_run_reads_and_laying_it_out_refuses_naming_the_path(
    files, store, tmp_path, monkeypatch, name, examined
):
    from onetrace_console.checks import materialise
    from onetrace_console.store import StoreError

    key = _stored(files, store, (name,))
    _as_on("windows", monkeypatch)
    run = store.get_run(key)
    examined(1, f"a run holding {name}, read as on Windows")
    assert name in {p for p, _k in run.listing}
    dest = tmp_path / "laid-out"
    with pytest.raises(StoreError) as e:
        materialise(run, store, dest)
    assert repr(name) in str(e.value)
    assert not dest.exists() or not any(dest.rglob("*")), "nothing written"


def test_on_windows_checking_the_read_run_says_it_can_t_be_laid_out_naming_the_path(
    files, store, monkeypatch, examined
):
    from onetrace_console.checks import COULD_NOT_CHECK, run_and_record

    key = _stored(files, store, ("notes/NUL",))
    _as_on("windows", monkeypatch)
    checked = run_and_record(store.get_run(key), store, ran_at="2026-12-05T00:00:00+00:00")
    examined(1, "a run read and checked as on Windows")
    assert checked.check_verdict == COULD_NOT_CHECK
    assert "notes/NUL" in (checked.check_note or "") and "cannot be laid out on this host" in (checked.check_note or "")


@pytest.mark.parametrize("host", ["linux", "windows"])
def test_a_decision_on_such_a_run_is_refused_on_windows_naming_the_path_before_anything_is_unpacked(
    files, store, monkeypatch, host, examined
):
    from onetrace_console import decisions

    key = _stored(files, store, ("notes/NUL",))
    _as_on(host, monkeypatch)
    run = store.get_run(key)
    said = decisions.plan(run, store, {"choice": decisions.CLOSE_OUT})
    examined(1, f"a decision planned as on {host}")
    if host == "windows":
        assert "'notes/NUL'" in said and "can't be laid out on this host" in said, said
        with pytest.raises(decisions.Refused, match="notes/NUL"):
            decisions.prepare(store, run, decisions.CLOSE_OUT, decided_by="a tester")
        making = store.root / decisions.MAKING
        assert not making.exists() or not any(making.rglob("*")), "nothing unpacked"
    else:
        assert "notes/NUL" not in said, said
