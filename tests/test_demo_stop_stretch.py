"""Stopping the public demo's build in its longest stretch: the drift reports (`drift.ensure_all`) and the verdicts
(`verdicts.ensure_all`), about 15 s of work between "comparing pairs" and "drawing pages", now looked at for a stop
between records.

1. With no stop (the default, and every caller but the demo's build), the two loops keep the same records as before.
2. A stop partway through each loop, then an ordinary run to the end, keeps the same records as one uninterrupted run:
   each record is kept whole or not begun. (A kept record's `ran_at`, the time it was made, differs between any two
   runs and is set aside; every other byte is compared.)
3. A `demo --public` stopped inside the stretch exits, its temporary folder removed, within `BOUND_SECONDS`.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
#: How long a stop in the stretch may take to end the demo: a record at most about 0.2 s, the folder's removal
#: about a second; the rest is margin for a loaded machine.
BOUND_SECONDS = 10.0


@pytest.fixture(scope="module")
def delivered(tmp_path_factory):
    """The demo's runs built and delivered into a store, with no drift report and no verdict kept yet."""
    from tests.test_checks import _require_installed

    _require_installed()
    from onetrace_console import demo_store
    from onetrace_console.config import Config
    from onetrace_console.store import Store

    folder = tmp_path_factory.mktemp("stretch") / "demo"
    demo_store.build(folder)
    config = Config(
        public=True,
        store_root=str(folder / "store"),
        trust_file=str(folder / demo_store.TRUST_NAME),
        sign_in={**Config().sign_in, "enabled": False},
    )
    store = Store(folder / "store" / "store")
    from onetrace_console.benchmarks import mark_build

    with demo_store.allowing_examples(folder), store.reading():
        loaded = demo_store.deliver(folder, store, config)
        #: Each pipeline's benchmark marked, as the build marks it before its verdicts (`folder_load.mark_demo`), at
        #: one fixed time, so every copy holds the same marks.
        mark_build(store, [r.name for r in loaded.runs], "2026-12-11T00:00:00+00:00")
    return folder


def _copy(delivered: Path, where: Path):
    from onetrace_console.store import Store

    shutil.copytree(delivered / "store", where)
    return Store(where / "store")


def _state(base: Path) -> dict[str, str]:
    """Each stored file by its path: its sha256, a kept record's with `ran_at` (when it was made) set aside."""
    out = {}
    for p in sorted(base.rglob("*")):
        if not p.is_file():
            continue
        data = p.read_bytes()
        rel = p.relative_to(base).as_posix()
        if p.suffix == ".json":
            doc = json.loads(data)
            if isinstance(doc, dict) and "ran_at" in doc:
                doc.pop("ran_at")
                data = json.dumps(doc, sort_keys=True).encode("utf-8")
        out[rel] = hashlib.sha256(data).hexdigest()
    return out


def _all(store, **stop) -> None:
    from onetrace_console import drift, verdicts

    with store.reading():
        drift.ensure_all(store, **stop)
        verdicts.ensure_all(store, **stop)


def test_with_no_stop_the_loops_keep_the_same_records(delivered, tmp_path, examined):
    plain, none, unset = (_copy(delivered, tmp_path / n) for n in ("plain", "none", "unset"))
    _all(plain)
    _all(none, stop=None)
    _all(unset, stop=threading.Event())
    states = [_state(tmp_path / n) for n in ("plain", "none", "unset")]
    examined(len(states[0]), "files kept")
    assert states[0] == states[1] == states[2]


def test_a_stop_partway_then_an_ordinary_run_keeps_what_one_uninterrupted_run_keeps(
    delivered, tmp_path, monkeypatch, examined
):
    from onetrace_console import drift, verdicts
    from onetrace_console.startup_progress import Stopped

    whole = _copy(delivered, tmp_path / "whole")
    _all(whole)
    broken = _copy(delivered, tmp_path / "broken")
    for module, name, after in ((drift, "drift_record", 7), (verdicts, "verdict_record", 11)):
        stop, made = threading.Event(), [0]
        real = getattr(module, name)

        def counted(*a, _real=real, _stop=stop, _made=made, _after=after, **k):
            out = _real(*a, **k)
            _made[0] += 1
            if _made[0] == _after:
                _stop.set()
            return out

        monkeypatch.setattr(module, name, counted)
        with broken.reading(), pytest.raises(Stopped):
            module.ensure_all(broken, stop=stop)
        assert made[0] == after, (name, made[0])
        monkeypatch.setattr(module, name, real)
    partway = _state(tmp_path / "broken")
    assert any("/verdicts/" in f"/{k}" for k in _state(tmp_path / "whole")), "the run to compare with keeps verdicts"
    assert len(partway) < len(_state(tmp_path / "whole")), "the stops came partway, with records still to make"
    _all(broken)
    examined(len(partway), "files kept before the run to the end")
    assert _state(tmp_path / "broken") == _state(tmp_path / "whole")


@pytest.mark.skipif(os.name == "nt", reason="SIGTERM can't be caught on Windows; the Windows batch checks Ctrl+C")
def test_a_demo_stopped_in_the_stretch_exits_with_its_folder_removed_within_the_bound(tmp_path, examined):
    from tests.test_folder_load import _free_port

    temp = tmp_path / "tmp"
    temp.mkdir()
    env = {**os.environ, "TMPDIR": str(temp), "PYTHONPATH": str(REPO / "src"), "PYTHONUTF8": "1"}
    env.pop("ONETRACE_CONSOLE_CONFIG", None)
    proc = subprocess.Popen(
        [sys.executable, "-B", "-m", "onetrace_console", "demo", "--public", "--port", str(_free_port())],
        env=env,
        cwd=tmp_path,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        #: The stretch has begun when the first drift report is kept: the drift reports, then the verdicts.
        deadline = time.monotonic() + 180
        while not list(temp.glob("onetrace-console-public-demo-*/demo/store/store/drift/*.json")):
            assert proc.poll() is None, proc.stdout.read()  # type: ignore[union-attr]
            assert time.monotonic() < deadline, "no drift report was kept within 180 s"
            time.sleep(0.02)
        time.sleep(1.0)
        sent = time.monotonic()
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=60)
        took = time.monotonic() - sent
    finally:
        if proc.poll() is None:
            proc.kill()
    examined(1, "stop in the stretch")
    assert [p.name for p in temp.iterdir() if p.name.startswith("onetrace-console-public-demo-")] == []
    assert took <= BOUND_SECONDS, f"took {took:.1f} s"
