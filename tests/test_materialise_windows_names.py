"""On Windows, laying a stored run out refuses a name Windows cannot hold (`checks.materialise`), as ingest's own Windows
check refuses it on delivery (`ingest._unholdable`); on Linux nothing changes.

A store written by a console on Linux can hold such names, since ingest asks Windows' rules only on Windows. Read on
Windows, laying that run out would write to a device or to a name Windows changes. So, on Windows:
1. each case (`NUL`, `con.txt`, `a:b.txt`, a trailing dot, a reserved character, an 8.3 short name) is refused, the
   refusal naming the path and the rule, before anything is written: the folder stays empty, and nothing crashes;
2. checking such a run says it can't be laid out here, naming the path, as any refusal to lay a run out is said;
and on Linux each case is laid out as before.
"""

from __future__ import annotations

import pytest

from tests.test_fourth_review_fixes import _with_note

CASES = ["notes/NUL", "notes/con.txt", "notes/a:b.txt", "notes/trailing.", "notes/a<b.txt", "notes/RECEIP~1.JSO"]


def _stored(files, store, name: str):
    from onetrace_console.ingest import Accepted, accept
    from tests.conftest import make_tar

    #: Delivered on this host (Linux), where ingest asks Windows' rules not at all: so the store holds the name.
    result = accept(make_tar(_with_note(files, name)), store)
    assert isinstance(result, Accepted), result
    return result.run


def _as_on_windows(monkeypatch):
    """This host taken for Windows where the check asks: `checks._on_windows`, and the `os` ingest's own Windows check
    reads (its name alone; the process's own paths stay this host's)."""
    import os
    from types import SimpleNamespace

    from onetrace_console import ingest

    monkeypatch.setattr("onetrace_console.checks._on_windows", lambda: True)
    monkeypatch.setattr(ingest, "os", SimpleNamespace(name="nt", path=os.path))


@pytest.mark.parametrize("name", CASES)
def test_on_windows_each_case_is_refused_before_anything_is_written(files, store, tmp_path, monkeypatch, name):
    from onetrace_console.checks import materialise
    from onetrace_console.store import StoreError

    run = _stored(files, store, name)
    _as_on_windows(monkeypatch)
    dest = tmp_path / "laid-out"
    with pytest.raises(StoreError) as e:
        materialise(run, store, dest)
    assert repr(name) in str(e.value)
    assert not dest.exists() or not any(dest.rglob("*")), "nothing written"


@pytest.mark.parametrize("name", CASES)
def test_on_linux_each_case_is_laid_out_as_before(files, store, tmp_path, name):
    from onetrace_console.checks import materialise

    run = _stored(files, store, name)
    folder = materialise(run, store, tmp_path / "laid-out")
    assert (folder / name).is_file()


def test_on_windows_checking_such_a_run_says_it_can_t_be_laid_out_naming_the_path(files, store, monkeypatch, examined):
    from onetrace_console.checks import COULD_NOT_CHECK, run_and_record

    run = _stored(files, store, "notes/NUL")
    _as_on_windows(monkeypatch)
    checked = run_and_record(run, store, ran_at="2026-11-26T00:00:00+00:00")
    examined(1, "a run checked")
    assert checked.check_verdict == COULD_NOT_CHECK
    assert "notes/NUL" in (checked.check_note or "") and "cannot be laid out on this host" in (checked.check_note or "")
