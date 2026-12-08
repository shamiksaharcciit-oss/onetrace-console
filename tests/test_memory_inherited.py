"""An inherited flag is its own, and only the writes after the flagged read carry it.

A run whose own record fails wears "didn't hold up" (`WRITTEN_BY_UNHELD`). A run that only read a value it wrote, and
whose own record holds, inherits a flag: its writes at or after the step of that read are `INHERITED`, never
`WRITTEN_BY_UNHELD`, and a write it made before that read carries nothing. A later read of an inherited write is
`READ_FROM_INHERITED`, so the flag goes on through any number of runs, each by step order. The pages draw an inherited
flag with its own chip and words: the step panel's chip, the graph's write and legend, and the flags card on the
Memory tab. So the pipeline's benchmark, whose record holds, never reads "didn't hold up" on the memory pages.
"""

from __future__ import annotations

from tests.test_memory_lineage import index  # noqa: F401  (the demo's run index, shared)


def _planted() -> dict:
    """r0 didn't hold up and writes v0. r1 writes "before" at step 1, reads v0 at step 2 and writes v1 at step 3. r2
    reads v1 and writes v2 at its one step. Each a minute after the last."""

    def entry(k, v, at):
        return {"store": "kv", "key_digest": k, "digest": v, "recorded": at}

    def step(i, at, reads=(), writes=()):
        return {
            "index": str(i),
            "name": f"s{i}",
            "input_trust": [["in", "operator-authored", False]],
            "state_reads": [entry(k, v, at) for k, v in reads],
            "state_writes": [entry(k, v, at) for k, v in writes],
        }

    t = "2026-01-01T00:0{}:00Z".format
    return {
        "runs": [
            {"key": "r0", "run_id": "run-0", "steps": [step(1, t(0), writes=[("k0", "v0")])]},
            {
                "key": "r1",
                "run_id": "run-1",
                "steps": [
                    step(1, t(1), writes=[("kb", "before")]),
                    step(2, t(2), reads=[("k0", "v0")]),
                    step(3, t(3), writes=[("k1", "v1")]),
                ],
            },
            {"key": "r2", "run_id": "run-2", "steps": [step(1, t(4), reads=[("k1", "v1")], writes=[("k2", "v2")])]},
        ]
    }


def test_an_inherited_flag_is_its_own_and_only_after_the_flagged_read(examined):
    from onetrace_console import memory_lineage as ml

    found = ml.flags(_planted(), unheld={"r0"})
    examined(len(found), "flagged entries")
    assert found[("r0", "1", "write", "kv k0")] == {ml.WRITTEN_BY_UNHELD}
    assert found[("r1", "2", "read", "kv k0")] == {ml.READ_FROM_UNHELD}
    #: The flag rule's bug: a write made before the flagged read was flagged too.
    assert ("r1", "1", "write", "kv kb") not in found, found.get(("r1", "1", "write", "kv kb"))
    assert found[("r1", "3", "write", "kv k1")] == {ml.INHERITED}
    assert found[("r2", "1", "read", "kv k1")] == {ml.READ_FROM_INHERITED}
    assert found[("r2", "1", "write", "kv k2")] == {ml.INHERITED}
    #: Only a run in `unheld` ever wears its words.
    assert {k for (k, _s, _side, _e), f in found.items() if ml.WRITTEN_BY_UNHELD in f} == {"r0"}
    assert "didn't hold up" not in ml.INHERITED and "didn't hold up" not in ml.READ_FROM_INHERITED


def test_the_demo_s_benchmark_never_wears_didn_t_hold_up(index, examined):  # noqa: F811
    from onetrace_console import memory_lineage as ml

    idx, store = index
    unheld = ml.didnt_hold_up(store)
    found = ml.flags(idx, unheld)
    ids = {r["key"]: r["run_id"] for r in idx["runs"]}
    worn = {ids[k] for (k, _s, _side, _e), f in found.items() if ml.WRITTEN_BY_UNHELD in f}
    inherited = {ids[k] for (k, _s, side, _e), f in found.items() if side == "write" and ml.INHERITED in f}
    examined(len(found), "flagged entries")
    assert worn == {ids[k] for k in unheld if k in ids and ids[k] in worn}, worn
    assert all(k in unheld for (k, _s, _side, _e), f in found.items() if ml.WRITTEN_BY_UNHELD in f)
    #: P12: the run broken on purpose wrote the vendor's note; the benchmark, pzz-66, read it and holds.
    assert "pzz-65-invoice-agent-permit-other-amount" in worn
    assert "pzz-66-invoice-agent-good" not in worn
    assert "pzz-66-invoice-agent-good" in inherited | {
        ids[k] for (k, _s, side, _e), f in found.items() if side == "read" and ml.READ_FROM_UNHELD in f
    }


def _rows(index: dict) -> list[tuple]:
    rows = []
    for run in index["runs"]:
        for step in run["steps"]:
            for side, entries in (("read", step["state_reads"]), ("write", step["state_writes"])):
                rows += [(e["recorded"], run, step, side, e) for e in entries]
    return sorted(rows, key=lambda r: r[0])


def test_the_graph_draws_an_inherited_write_apart_from_a_run_that_didn_t_hold_up(examined):
    import re

    from onetrace_console import memory_graph_svg as g
    from onetrace_console import memory_lineage as ml

    idx = _planted()
    found = ml.flags(idx, unheld={"r0"})
    drawn = g.figure("kv", "k", _rows(idx), found, index=idx, unheld={"r0"})
    writes = {
        run: cls for cls, run in re.findall(r'<rect class="([^"]+)"[^>]*data-node="write" data-run="(r\d)"', drawn)
    }
    examined(len(writes), "runs' writes drawn")
    assert "unheld" in writes["r0"].split()
    for run in ("r1", "r2"):
        assert "inherited" in writes[run].split() and "unheld" not in writes[run].split(), (run, writes[run])
    legend = dict(re.findall(r'<li data-legend="([a-z]+)">([^<]+)</li>', drawn))
    assert legend["inherited"] == g.LEGEND["inherited"] and legend["inherited"] != legend["unheld"]
    #: Its own look, in the skin's tokens: outlined, not filled as "didn't hold up" is.
    assert ".cp svg.lineage rect.write.inherited{" in g.CSS
    assert "[data-legend=inherited]::before{" in g.CSS


def test_the_step_panel_and_the_flags_card_give_it_its_own_chip_and_words(examined):
    from onetrace_console import memory_lineage as ml
    from onetrace_console import memory_tab
    from onetrace_console import step_panel as sp

    examined(2, "flags")
    for flag in (ml.INHERITED, ml.READ_FROM_INHERITED):
        chip = sp.FLAG_CHIPS[flag]
        assert chip and "didn't hold up" not in chip, flag
        assert sp._FLAG_TONES.get(chip) != "bad", chip
    keys = {k: (t, w) for k, t, w in memory_tab.FLAGS_KEY}
    assert "inherited" in keys and "didn't hold up" not in keys["inherited"][0]
    card = memory_tab._flags_key({("r1", "3", "write", "kv k1"): {ml.INHERITED}})
    assert 'data-flag-key="inherited"' in card
