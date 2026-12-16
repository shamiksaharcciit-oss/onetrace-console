"""The memory-poisoning flags of a run's lineage, as a file: `onetrace-console-memory-flags/1`.

The console's four write flags (`memory_lineage`), each with what it rests on, for the runs within N hops of one run
(upstream and downstream). `covers` lists every run the console judged: a run in it with no flag had no flag under these
rules, and that is all it means; a run not in it was not judged, as a run whose own verification wasn't run is not.
Each flag's `basis` holds positions, names and how a read equalled a write; never a stored value, a plain key or an
input's text. No verdict word about the memory itself is written anywhere in the file.

`document` is the whole rule, over an index and the sets it reads; `export` fills those from a store.
"""

from __future__ import annotations

from datetime import UTC, datetime

from onetrace_console import memory_lineage as ml

FORMAT = "onetrace-console-memory-flags/1"

#: The machine names, fixed, by the console's own words for each: the file's interface, which readers match on.
NAMES = {
    ml.WRITTEN_BY_UNHELD: "written_by_unheld",
    ml.INHERITED: "written_after_flagged_read",
    ml.AFTER_UNTRUSTED: "after_untrusted_input",
    ml.AFTER_UNKNOWN: "after_unknown_trust",
}
LINKS = {"digest": "equal digest", "version": "equal version"}
SAME_RUN = "same run"


def _at(step: dict) -> int:
    return int(step.get("index", 0) or 0)


def _steps(run: dict) -> list[dict]:
    return sorted(run.get("steps") or [], key=_at)


def flagged(index: dict, unheld: set[str], verdicts: dict[str, str]) -> list[dict]:
    """Every flagged write of the index, each `{"key", "step", "at", "write", "flag", "basis"}` (the run's key, the
    step's name and index, the write's position in that step's state_writes), by the rules `memory_lineage.flags`
    applies: the same flags on the same writes, each with what it rests on."""
    out: list[dict] = []

    def add(run, step, pos, label, basis):
        out.append(
            {
                "key": run["key"],
                "step": str(step.get("name", "")),
                "at": _at(step),
                "write": pos,
                "flag": NAMES[label],
                "basis": basis,
            }
        )

    for run in index.get("runs") or []:
        bad = unknown = None
        for step in _steps(run):
            for _name, cls, undeclared in step.get("input_trust") or []:
                if bad is None and cls == ml.UNTRUSTED and not undeclared:
                    bad = {"input_step": str(step.get("name", "")), "trust_class": ml.UNTRUSTED, "link": SAME_RUN}
                if unknown is None and (not cls or undeclared):
                    unknown = {
                        "input_step": str(step.get("name", "")),
                        "trust_class": cls or None,
                        "undeclared": bool(undeclared),
                        "link": SAME_RUN,
                    }
            for pos, _w in enumerate(step.get("state_writes") or []):
                if bad is not None:
                    add(run, step, pos, ml.AFTER_UNTRUSTED, dict(bad))
                if unknown is not None:
                    add(run, step, pos, ml.AFTER_UNKNOWN, dict(unknown))

    runs = index.get("runs") or []
    #: For each run whose own record holds and that read a flagged value: the first such read, and the write it equalled.
    inherits: dict[str, tuple[int, dict]] = {}
    changed = True
    while changed:
        changed = False
        sources = []
        for run in runs:
            for step in _steps(run):
                for pos, w in enumerate(step.get("state_writes") or []):
                    if run.get("key") in unheld:
                        sources.append((run, step, pos, w, ml.WRITTEN_BY_UNHELD))
                    elif run.get("key") in inherits and _at(step) >= inherits[run["key"]][0]:
                        sources.append((run, step, pos, w, ml.INHERITED))
        sources.sort(key=lambda s: (str(s[0].get("run_id", "")), _at(s[1]), s[2]))
        for rrun in runs:
            k = rrun.get("key")
            if k in unheld:
                continue
            for rstep in _steps(rrun):
                for rpos, read in enumerate(rstep.get("state_reads") or []):
                    hit = next(
                        ((src, how) for src in sources if src[0].get("key") != k and (how := ml.link(read, src[3]))),
                        None,
                    )
                    if hit is None:
                        continue
                    if k in inherits and _at(rstep) >= inherits[k][0]:
                        continue
                    (srun, sstep, spos, _sw, slabel), how = hit
                    inherits[k] = (
                        _at(rstep),
                        {
                            "read_step": str(rstep.get("name", "")),
                            "read": rpos,
                            "source": {
                                "run": str(srun.get("run_id", "")),
                                "chain_head": str(srun.get("chain_head", "")),
                                "step": str(sstep.get("name", "")),
                                "write": spos,
                                "flag": NAMES[slabel],
                            },
                            "link": LINKS[how],
                        },
                    )
                    changed = True
    for run in runs:
        k = run.get("key")
        for step in _steps(run):
            for pos, _w in enumerate(step.get("state_writes") or []):
                if k in unheld:
                    add(run, step, pos, ml.WRITTEN_BY_UNHELD, {"verdict": verdicts.get(k, ""), "link": SAME_RUN})
                elif k in inherits and _at(step) >= inherits[k][0]:
                    add(run, step, pos, ml.INHERITED, dict(inherits[k][1]))
    return out


def document(
    index: dict,
    run_key: str,
    hops: int,
    unheld: set[str],
    judged: set[str],
    verdicts: dict[str, str],
    console_version: str,
    made_at: str,
    checked_up_to: tuple[int, int],
) -> dict:
    """The file for `run_key`'s lineage to `hops` (1 to 4): the judged runs within it (`covers`) and their flags."""
    if hops not in ml.HOPS:
        raise ValueError(f"hops is one of {list(ml.HOPS)}, not {hops!r}")
    by_key = {r["key"]: r for r in index.get("runs") or []}
    near = {run_key, *ml.reach(index, run_key, hops)}
    covered = sorted((by_key[k] for k in near if k in by_key and k in judged), key=lambda r: str(r.get("run_id", "")))
    keys = {r["key"] for r in covered}
    flags = [f for f in flagged(index, unheld, verdicts) if f["key"] in keys]
    flags.sort(key=lambda f: (str(by_key[f["key"]].get("run_id", "")), f["at"], f["write"], f["flag"]))
    return {
        "format": FORMAT,
        "console_version": console_version,
        "checked_up_to": list(checked_up_to),
        "made_at": made_at,
        "hops": hops,
        "covers": [{"run": str(r.get("run_id", "")), "chain_head": str(r.get("chain_head", ""))} for r in covered],
        "flags": [
            {
                "flag": f["flag"],
                "label": next(label for label, name in NAMES.items() if name == f["flag"]),
                "run": str(by_key[f["key"]].get("run_id", "")),
                "chain_head": str(by_key[f["key"]].get("chain_head", "")),
                "step": f["step"],
                "write": f["write"],
                "basis": f["basis"],
            }
            for f in flags
        ],
    }


#: Where the Memory tab's download of one run's file is written, beside the pages: at the lineage's default hops.
FOLDER = "memory-flags"


def href(run_key: str) -> str:
    return f"{FOLDER}/{run_key}.json"


def prepared(store) -> tuple[set[str], set[str], dict[str, str]]:
    """What every run's file reads of the store, read once: the runs that didn't hold up
    (`memory_lineage.didnt_hold_up`), the runs whose own verification was run (any state but not checked and no
    verdict), and each run's verdict as the console shows it."""
    from onetrace_console import records

    states = {run.key: records.state(run, store) for run in store.runs()}
    judged = {k for k, s in states.items() if s not in (records.NOT_CHECKED, records.NO_VERDICT)}
    verdicts = {k: records.LABEL.get(s, s) for k, s in states.items()}
    return ml.didnt_hold_up(store), judged, verdicts


def export(store, index: dict, run_key: str, hops: int, made_at: str | None = None, read=None) -> dict:
    """`document` for a store (`prepared`, or `read` where the caller read it once for many runs)."""
    from onetrace_console import __version__
    from onetrace_console.viewer.record import CHECKED_UP_TO

    unheld, judged, verdicts = read if read is not None else prepared(store)
    stamp = made_at or datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    return document(
        index, run_key, hops, unheld, judged, verdicts, __version__, stamp, (CHECKED_UP_TO[0], CHECKED_UP_TO[1])
    )


def text(doc: dict) -> str:
    """The file's bytes as the CLI writes them: JSON, UTF-8, indented, ending in a newline."""
    import json

    return json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
