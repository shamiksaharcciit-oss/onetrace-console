"""`onetrace-console memory flags <run> --hops N --json`: the memory-flags file for a stored run's lineage.

Read from the store and the run index the configuration names, as a public console reads them (nothing written): the
file `memory_flags.export` makes for that run, on standard output. Its usage, hops outside 1 to 4, and a run the
index doesn't hold are refused, exit 2, with nothing on standard output.

The store is the public demo's (P12: its later runs read a value a run that didn't hold up wrote).
"""

from __future__ import annotations

import json

import pytest

from onetrace_console.__main__ import main

USAGE = "usage: onetrace-console memory flags RUN --hops N --json"


@pytest.fixture
def configured(shared_demo, tmp_path, monkeypatch):
    """The configuration naming the demo's store root; the store and its run index as the console reads them."""
    from onetrace_console import memory_lineage, run_index
    from onetrace_console.store import Store

    root = shared_demo["folder"] / "store"
    config = tmp_path / "console.json"
    config.write_text(json.dumps({"store_root": str(root), "sign_in": {"enabled": False}}), encoding="utf-8")
    monkeypatch.setenv("ONETRACE_CONSOLE_CONFIG", str(config))
    store = Store(root / "store")
    index = run_index.read(root)
    assert index is not None
    unheld = memory_lineage.didnt_hold_up(store)
    #: The runs that didn't hold up and wrote to a store: their writes are flagged.
    wrote = sorted(
        r["key"]
        for r in index.get("runs") or []
        if r["key"] in unheld and any(s.get("state_writes") for s in r.get("steps") or [])
    )
    assert wrote, "the demo holds a run that didn't hold up and wrote to a store"
    return store, index, wrote


def test_the_file_is_the_export_of_the_run_s_lineage(configured, capsys, examined):
    from onetrace_console import run_index

    store, index, unheld = configured
    run = run_index.find_run(index, unheld[0])
    assert main(["memory", "flags", run["run_id"], "--hops", "2", "--json"]) == 0
    got = json.loads(capsys.readouterr().out)
    from onetrace_console import memory_flags

    want = memory_flags.export(store, index, run["key"], 2, made_at=got["made_at"])
    examined(len(got["flags"]), "flags in the file for a run that didn't hold up")
    assert got == want
    assert got["format"] == "onetrace-console-memory-flags/1" and got["hops"] == 2
    assert {"run": run["run_id"], "chain_head": run["chain_head"]} in got["covers"]
    assert any(f["flag"] == "written_by_unheld" and f["run"] == run["run_id"] for f in got["flags"])


@pytest.mark.parametrize(
    "argv",
    [["memory", "flags"], ["memory", "flags", "r", "--hops", "2"], ["memory", "flags", "r", "--depth", "2", "--json"]],
    ids=["no run", "no --json", "not --hops"],
)
def test_anything_else_is_the_usage(argv, capsys, examined):
    examined(1, " ".join(argv))
    assert main(argv) == 2
    got = capsys.readouterr()
    assert (got.out, got.err) == ("", USAGE + "\n")


@pytest.mark.parametrize("hops", ["0", "5"])
def test_hops_outside_one_to_four_are_refused(hops, capsys, examined):
    examined(1, f"--hops {hops}")
    assert main(["memory", "flags", "r", "--hops", hops, "--json"]) == 2
    got = capsys.readouterr()
    assert (got.out, got.err) == ("", f"refusing: --hops is one of [1, 2, 3, 4], not {hops}\n")


def test_a_run_the_index_doesn_t_hold_is_refused(configured, capsys, examined):
    examined(1, "a run id the index doesn't hold")
    assert main(["memory", "flags", "no-such-run", "--hops", "2", "--json"]) == 2
    got = capsys.readouterr()
    assert got.out == "" and got.err.startswith("refusing: ")
