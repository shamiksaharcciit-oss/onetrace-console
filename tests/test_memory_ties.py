"""Memory lineage where two recorded times are equal: a step that reads a value and writes it back, two steps inside one
tick of a coarse clock, and runs made one after another on such a clock.

Windows' clock moves on about every 15.6 ms, longer than a demo step takes, and a step's time is kept to the
millisecond everywhere. Within a run the steps' order decides, never the times. Between runs the recorded time decides,
and where two are equal nothing does: no link is drawn either way, and the order the runs arrived in is never read.
So the demo waits for the clock to move on after each run that keeps a memory, and its times stay the clock's own.
"""

from __future__ import annotations

import copy
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from onetrace_console import memory_lineage as ml

#: A tick of Windows' clock, in microseconds.
TICK = 15625
PZZ = ("pzz-65", "pzz-66", "pzz-67", "pzz-68")
EDGES = {("pzz-65", "pzz-66"), ("pzz-66", "pzz-67"), ("pzz-66", "pzz-68")}


def _entry(t: int) -> dict:
    return {"store": "s", "key": "k", "digest": "sha256:v", "recorded": f"2026-12-01T00:00:{t:02d}+00:00"}


def _run(key: str, *steps) -> dict:
    """A run of `steps`, each (index, "read" or "write" or "both", second)."""
    made = []
    for index, what, t in steps:
        made.append(
            {
                "index": index,
                "state_reads": [_entry(t)] if what in ("read", "both") else [],
                "state_writes": [_entry(t)] if what in ("write", "both") else [],
            }
        )
    return {"key": key, "steps": made}


@pytest.mark.parametrize("own_first", [True, False], ids=["own-run-listed-first", "own-run-listed-last"])
@pytest.mark.parametrize(
    "steps",
    [[(1, "both", 5)], [(1, "read", 5), (2, "write", 5)]],
    ids=["one-step-reads-and-writes", "two-steps-in-one-tick"],
)
def test_a_run_s_own_write_at_the_same_time_never_stands_for_its_read(steps, own_first, examined):
    runs = [_run("a", (1, "write", 1)), _run("b", *steps), _run("c", (1, "read", 9))]
    index = {"runs": runs[::-1] if own_first else runs}
    examined(1, "a read and an own write with one recorded time")
    assert ml.edges(index) == [("a", "b"), ("b", "c")]
    assert ml.reach(index, "c", 2) == {"b": 1, "a": 2}


def test_a_run_s_own_write_in_an_earlier_step_still_stands_for_its_read(examined):
    """The value was there from the run's own write, so an older run's equal write is no edge, at one time or not."""
    for t in (5, 6):
        index = {"runs": [_run("a", (1, "write", 1)), _run("b", (1, "write", 5), (2, "read", t))]}
        examined(1, "a read after an own write")
        assert ml.edges(index) == []


def _p12(shared_demo) -> tuple[dict, dict]:
    from onetrace_console import run_index

    index = run_index.read(Path(shared_demo["folder"]) / "store")
    assert index is not None
    runs = [copy.deepcopy(r) for r in index["runs"] if str(r.get("run_id"))[:6] in PZZ]
    assert len(runs) == len(PZZ)
    return {"runs": runs}, {r["key"]: r["run_id"][:6] for r in runs}


def _state(run: dict) -> list[dict]:
    return [e for s in run["steps"] for side in ("state_reads", "state_writes") for e in s.get(side) or []]


def _rounded_down(index: dict, phase: int) -> dict:
    """The index with each recorded time as a clock of `TICK` microseconds gives it, its ticks `phase` in."""
    out = copy.deepcopy(index)
    zero = datetime(2026, 1, 1, tzinfo=UTC)
    for run in out["runs"]:
        for e in _state(run):
            us = (datetime.fromisoformat(e["recorded"]) - zero) // timedelta(microseconds=1)
            e["recorded"] = (zero + timedelta(microseconds=(us - phase) // TICK * TICK + phase)).isoformat()
    return out


def _links(index: dict, names: dict) -> dict[str, set[tuple[str, str]]]:
    """Each pair of runs the lineage links, each way it is read, by the runs' names."""
    return {
        "edges": {(names[a], names[b]) for a, b in ml.edges(index)},
        "upstream": {(names[f[2]["key"]], names[k]) for k in names for lv in ml.upstream(index, k, 1) for f in lv},
        "downstream": {(names[k], names[f[2]["key"]]) for k in names for lv in ml.downstream(index, k, 1) for f in lv},
        "later": {(names[k], names[r["key"]]) for k in names for r in ml.later_readers(index, k)},
    }


@pytest.mark.parametrize("close", [False, True], ids=["the-demo-s-own-times", "1-ms-from-each-to-the-next"])
def test_a_coarse_clock_never_adds_a_link_the_demo_s_own_times_don_t_have(shared_demo, close, examined):
    """The demo's recorded times rounded down to 15.6 ms steps, at every phase; and the same with the runs closer
    together than any clock tells apart, 1 ms from each entry to the next."""
    base, names = _p12(shared_demo)
    if close:
        entries = sorted((e for r in base["runs"] for e in _state(r)), key=lambda e: e["recorded"])
        for n, e in enumerate(entries):
            e["recorded"] = (datetime(2026, 12, 1, tzinfo=UTC) + timedelta(milliseconds=n)).isoformat()
    real, phases = _links(base, names), range(0, TICK, 125)
    assert real["edges"] == EDGES
    examined(len(phases), "phases of a 15.6 ms clock")
    for phase in phases:
        got = _links(_rounded_down(base, phase), names)
        assert not {part: got[part] - real[part] for part in real if got[part] - real[part]}, phase


def _on_a_coarse_clock(index: dict, names: dict, phase: int, *, waited: bool) -> dict:
    """The demo's runs as a clock of `TICK` microseconds gives them, `phase` into a tick: each keeps its own steps'
    spacing, and starts once the clock has moved on from the end of the one before it, as the demo waits for; or, where
    not `waited`, the moment that one ended."""
    out = copy.deepcopy(index)
    zero, now = datetime(2026, 12, 1, tzinfo=UTC), phase
    for run in sorted(out["runs"], key=lambda r: names[r["key"]]):
        entries = _state(run)
        times = [datetime.fromisoformat(e["recorded"]) for e in entries]
        at = [now + (t - min(times)) // timedelta(microseconds=1) for t in times]
        for e, t in zip(entries, at, strict=True):
            e["recorded"] = (zero + timedelta(microseconds=t // TICK * TICK)).isoformat()
        now = (max(at) // TICK + 1) * TICK if waited else max(at)
    return out


def test_with_the_demo_s_wait_a_coarse_clock_gives_the_real_links_at_every_phase(shared_demo, examined):
    """Each run's first time in a later tick than the last of the run before it. Without the wait, links are lost."""
    base, names = _p12(shared_demo)
    real, phases = _links(base, names), range(0, TICK, 125)
    examined(len(phases), "phases of a 15.6 ms clock")
    wrong = [p for p in phases if _links(_on_a_coarse_clock(base, names, p, waited=True), names) != real]
    assert not wrong, (len(wrong), wrong[:3])
    lost = [p for p in phases if _links(_on_a_coarse_clock(base, names, p, waited=False), names) != real]
    assert len(lost) == len(phases), "without the wait, a run's first read has the time of the last run's write"


def test_each_demo_run_inside_one_tick_of_its_own_loses_no_link(shared_demo, examined):
    """Every time of a run the same, the runs a second apart: only the times within a run are tied."""
    base, names = _p12(shared_demo)
    real = _links(base, names)
    for run in base["runs"]:
        for e in _state(run):
            e["recorded"] = f"2026-12-01T00:00:{int(names[run['key']][-2:]) - 60:02d}+00:00"
    examined(len(base["runs"]), "runs, each inside one tick")
    assert _links(base, names) == real


def _keys(levels) -> list[list[str]]:
    return [[f[2]["key"] for f in level] for level in levels]


@pytest.mark.parametrize("turned", [False, True], ids=["writer-listed-first", "reader-listed-first"])
def test_at_one_time_two_runs_are_not_linked_either_way(turned, examined):
    """Whichever arrived first: the index lists runs in the order they arrived, and says so (`order`)."""
    runs = [_run("a", (1, "both", 5)), _run("b", (1, "both", 5))]
    index = {"runs": [{**r, "order": n} for n, r in enumerate(runs[::-1] if turned else runs)]}
    examined(2, "runs that each read and wrote one value at one time")
    assert ml.edges(index) == []
    for k in "ab":
        assert ml.reach(index, k, 4) == {} and ml.later_readers(index, k) == []
        assert ml.upstream(index, k, 4) == [] and ml.downstream(index, k, 4) == []


def test_a_tied_write_leaves_the_nearest_unknown_so_an_older_write_is_no_edge(examined):
    """`c` wrote at the time `b` read. If before it, `b` followed `c`; if after, `a`. Neither is drawn as the one it
    followed; `a`, which wrote before both, is still listed among the runs that wrote an equal value earlier."""
    index = {"runs": [_run("a", (1, "write", 1)), _run("b", (1, "read", 5)), _run("c", (1, "write", 5))]}
    examined(1, "a tied write beside an older one")
    assert ml.edges(index) == []
    assert _keys(ml.upstream(index, "b", 1)) == [["a"]]


def test_two_runs_writes_at_one_time_before_a_read_leave_the_nearest_unknown(examined):
    index = {"runs": [_run("a", (1, "write", 1)), _run("c", (1, "write", 1)), _run("b", (1, "read", 5))]}
    examined(1, "two writes at one time")
    assert ml.edges(index) == []
    assert _keys(ml.upstream(index, "b", 1)) == [["a", "c"]]


def test_a_run_that_arrived_first_but_wrote_after_the_read_is_no_link(examined):
    runs = [_run("early", (1, "write", 7)), _run("a", (1, "write", 1)), _run("b", (1, "read", 5))]
    index = {"runs": [{**r, "order": n} for n, r in enumerate(runs)]}
    examined(1, "a run that arrived first and wrote last")
    assert ml.edges(index) == [("a", "b")]
    assert _keys(ml.upstream(index, "b", 1)) == [["a"]]
    assert ml.downstream(index, "early", 1) == []


class _Coarse:
    """The `time` module as the demo's builder reads it, its clock moving on every `TICK` microseconds; each reading
    and each sleep takes the time it says."""

    def __init__(self, phase: int):
        self.us = 1_800_000_000_000_000 + phase

    def time(self) -> float:
        self.us += 20
        return self.us // TICK * TICK / 1e6

    def sleep(self, seconds: float) -> None:
        self.us += int(seconds * 1e6)


@pytest.mark.parametrize("phase", [0, 4000, 9000, 15000])
def test_the_demo_waits_for_the_clock_between_the_runs_that_keep_a_memory(tmp_path, monkeypatch, phase, examined):
    """With each run 3 ms long on a 15.6 ms clock, each run of P12 starts at a later time than the one before it ended."""
    from onetrace_console import demo_store

    clock = _Coarse(phase)
    monkeypatch.setattr(demo_store, "time", clock, raising=False)
    made = []

    def record(spec, run_dir, issuer=None):
        started = clock.time()
        clock.us += 3000
        made.append((int(started * 1000), int(clock.time() * 1000)))

    monkeypatch.setattr(demo_store, "_record", record)
    monkeypatch.setattr(demo_store, "_after", lambda spec, run_dir: None)
    monkeypatch.setattr(demo_store.keys, "sign", lambda run_dir, seed: None)
    specs = [s for s in demo_store.runs() if s.pipeline == "p12"]
    assert len(specs) >= 2
    demo_store._record_specs(tmp_path, specs, None)
    examined(len(made) - 1, "runs after another that keeps the memory")
    assert all(after[0] > before[1] for before, after in zip(made, made[1:])), made


def test_a_clock_that_stands_still_never_holds_the_demo_up(monkeypatch):
    from onetrace_console import demo_store

    class Still:
        slept = 0.0

        def time(self):
            return 1_800_000_000.0

        def sleep(self, seconds):
            self.slept += seconds

    still = Still()
    monkeypatch.setattr(demo_store, "time", still, raising=False)
    demo_store._let_the_clock_move_on()
    assert 0.1 <= still.slept <= 2.0
