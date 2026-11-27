"""Memory lineage across runs, and the flags read from it: from the run index alone (`run_index`), never the store's
records, the way a step page's "Other runs that wrote what this step read" is drawn (`store_state._lineage`).

- **The link** between a write and a read is equality alone: the same store, the same key (by digest, or in plain where
  the record keeps it so: `run_index.key_match`) and an equal value digest, or an equal version of the same kind where
  the store gives one (`run_index.wrote`). The words stay "equal digest" and "equal version": never "came from".
- **Upstream of a run** (`upstream`): the earlier runs whose writes the run's reads equal; then theirs; up to `hops`.
  **Downstream** (`downstream`): the later runs whose reads equal the run's writes; then theirs; up to `hops`. "Earlier"
  and "later" are by the step receipts' recorded times (`run_index.recorded_at`). `hops` is 1 to 4 (`HOPS`), 2 where
  the reader has chosen none (`DEFAULT_HOPS`).
- **The flags**, from the record alone, never saying the memory was poisoned:
  - `WRITTEN_BY_UNHELD`, "written by a run that didn't hold up": each write by a run in `didnt_hold_up`, and each later
    read of an equal value, through any number of hops (a store read carries no trust class in format 0.5: its trust
    is its writer's);
  - `AFTER_UNTRUSTED`, "memory written after untrusted input (not proof the text was copied)": a write at or after a
    step of the same run that read an input recorded `externally-sourced`, its class not marked undeclared;
  - `AFTER_UNKNOWN`, "written after input of unknown trust", weaker: a write at or after a step whose input has no
    recorded class, or one its stage marks undeclared. Store reads never count as inputs.
- **Coverage** (`coverage`): how many of a set of runs' step inputs carry a recorded, declared trust class, and their
  store reads apart.
"""

from __future__ import annotations

from datetime import datetime

#: The hop setting's range, and its value where the reader has chosen none.
HOPS = (1, 2, 3, 4)
DEFAULT_HOPS = 2

WRITTEN_BY_UNHELD = "written by a run that didn't hold up"
READ_FROM_UNHELD = "read a value written by a run that didn't hold up"
AFTER_UNTRUSTED = "memory written after untrusted input (not proof the text was copied)"
AFTER_UNKNOWN = "written after input of unknown trust"
#: The trust class the format gives input from outside the operator's and the model's hands.
UNTRUSTED = "externally-sourced"


def _instant(value) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _key(e: dict) -> str:
    """A state entry's key as the index keeps it: its digest, else the key in plain."""
    return str(e.get("key_digest") or e.get("key") or "")


def _same_key(a: dict, b: dict) -> bool:
    from onetrace_console.run_index import key_match

    return a.get("store") == b.get("store") and key_match(a, b) is not None


def link(read: dict, write: dict) -> str | None:
    """How `read` equals `write`: "version" (an equal version of the same kind, not `not observed`), "digest" (an equal
    value digest), or None. The same store and key first, as `run_index.wrote` reads them."""
    if read.get("found") == "false" or not _same_key(read, write):
        return None
    v = read.get("version")
    if isinstance(v, str) and v != "not observed" and v == write.get("version"):
        if read.get("version_kind") in (None, write.get("version_kind")):
            return "version"
    if isinstance(read.get("digest"), str) and read["digest"] == write.get("digest"):
        return "digest"
    return None


def _entries(index: dict, side: str):
    """(run, step, entry) for each indexed state entry of `side` ("state_reads" or "state_writes")."""
    for run in index.get("runs") or []:
        for step in run.get("steps") or []:
            for e in step.get(side) or []:
                if isinstance(e, dict):
                    yield run, step, e


def _runs(index: dict) -> dict[str, dict]:
    return {r["key"]: r for r in index.get("runs") or [] if isinstance(r.get("key"), str)}


def _bounded(hops) -> int:
    return hops if hops in HOPS else DEFAULT_HOPS


def upstream(
    index: dict, run_key: str, hops: int = DEFAULT_HOPS, step: str | None = None
) -> list[list[tuple[dict, dict, dict, dict, str]]]:
    """The runs whose writes `run_key`'s reads equal, hop by hop: element `n` lists, for hop `n + 1`, each (reading run,
    read, writing run, write, how) whose write was recorded no later than the read. A run is listed once, at its
    nearest hop. `step`: the first hop from that step's reads alone (a step's page)."""
    writes = list(_entries(index, "state_writes"))
    runs = _runs(index)
    levels, seen, frontier = [], {run_key}, [run_key]
    listed: set[str] = {run_key}
    for _ in range(_bounded(hops)):
        found, nxt = [], []
        for key in frontier:
            for st in (runs.get(key) or {}).get("steps") or []:
                if step is not None and key == run_key and str(st.get("index")) != step:
                    continue
                for read in st.get("state_reads") or []:
                    at = _instant(read.get("recorded"))
                    for wrun, _wstep, w in writes:
                        if wrun.get("key") == key:
                            continue
                        how = link(read, w)
                        w_at = _instant(w.get("recorded"))
                        if how is None or (at is not None and w_at is not None and w_at > at):
                            continue
                        found.append((runs[key], read, wrun, w, how))
                        if wrun["key"] not in seen:
                            seen.add(wrun["key"])
                            nxt.append(wrun["key"])
        #: A run is listed once, at its nearest hop: one reached again further out is left out there.
        found = [f for f in found if f[2]["key"] not in listed]
        if not found:
            break
        levels.append(found)
        listed |= {f[2]["key"] for f in found}
        frontier = nxt
    return levels


def downstream(
    index: dict, run_key: str, hops: int = DEFAULT_HOPS, step: str | None = None
) -> list[list[tuple[dict, dict, dict, dict, str]]]:
    """The runs whose reads equal `run_key`'s writes, hop by hop: element `n` lists, for hop `n + 1`, each (writing run,
    write, reading run, read, how) whose read was recorded no earlier than the write. A run is listed once. `step`: the
    first hop from that step's writes alone."""
    reads = list(_entries(index, "state_reads"))
    runs = _runs(index)
    levels, seen, frontier = [], {run_key}, [run_key]
    listed: set[str] = {run_key}
    for _ in range(_bounded(hops)):
        found, nxt = [], []
        for key in frontier:
            for st in (runs.get(key) or {}).get("steps") or []:
                if step is not None and key == run_key and str(st.get("index")) != step:
                    continue
                for w in st.get("state_writes") or []:
                    at = _instant(w.get("recorded"))
                    for rrun, _rstep, read in reads:
                        if rrun.get("key") == key:
                            continue
                        how = link(read, w)
                        r_at = _instant(read.get("recorded"))
                        if how is None or (at is not None and r_at is not None and r_at < at):
                            continue
                        found.append((runs[key], w, rrun, read, how))
                        if rrun["key"] not in seen:
                            seen.add(rrun["key"])
                            nxt.append(rrun["key"])
        #: A run is listed once, at its nearest hop: one reached again further out is left out there.
        found = [f for f in found if f[2]["key"] not in listed]
        if not found:
            break
        levels.append(found)
        listed |= {f[2]["key"] for f in found}
        frontier = nxt
    return levels


def didnt_hold_up(store) -> set[str]:
    """The keys of the runs that didn't hold up: each run that contradicts its record (or failed its check), stopped by
    a refusal at a step's own rule, or is the subject of an incident."""
    from onetrace_console import incidents, records
    from onetrace_console.overview import declined

    out = set()
    for run in store.runs():
        if records.state(run, store) == records.NO or declined(run) is not None:
            out.add(run.key)
    out |= {i.subject for i in incidents.derive(store) if i.subject_kind == "run"}
    return out


def _untrusted(trust: list) -> tuple[bool, bool]:
    """(an input recorded externally-sourced and declared, an input of unknown trust) among a step's inputs."""
    known_bad = any(cls == UNTRUSTED and not undeclared for _name, cls, undeclared in trust)
    unknown = any(not cls or undeclared for _name, cls, undeclared in trust)
    return known_bad, unknown


def flags(index: dict, unheld: set[str]) -> dict[tuple[str, str, str, str], set[str]]:
    """Each flagged state entry, by (run key, step index, "read" or "write", store and key), with its flags.

    A write by a run in `unheld` is `WRITTEN_BY_UNHELD`; a read that equals a flagged write is `READ_FROM_UNHELD`, and
    the reading run's own later writes then carry `WRITTEN_BY_UNHELD` too, run by run, until nothing new is flagged. A
    write at or after a step of its run that read untrusted input is `AFTER_UNTRUSTED`; after input of unknown trust,
    `AFTER_UNKNOWN`."""
    out: dict[tuple[str, str, str, str], set[str]] = {}

    def mark(run, step, side, e, flag):
        out.setdefault((run["key"], str(step.get("index", "")), side, f"{e.get('store')} {_key(e)}"), set()).add(flag)

    for run in index.get("runs") or []:
        seen_bad = seen_unknown = False
        for step in sorted(run.get("steps") or [], key=lambda s: int(s.get("index", 0) or 0)):
            bad, unknown = _untrusted(step.get("input_trust") or [])
            seen_bad, seen_unknown = seen_bad or bad, seen_unknown or unknown
            for w in step.get("state_writes") or []:
                if seen_bad:
                    mark(run, step, "write", w, AFTER_UNTRUSTED)
                if seen_unknown:
                    mark(run, step, "write", w, AFTER_UNKNOWN)
    tainted, changed = set(unheld), True
    while changed:
        changed = False
        flagged_writes = [(r, s, w) for r, s, w in _entries(index, "state_writes") if r.get("key") in tainted]
        for r, s, w in flagged_writes:
            mark(r, s, "write", w, WRITTEN_BY_UNHELD)
        for rrun, rstep, read in _entries(index, "state_reads"):
            if any(link(read, w) for _r, _s, w in flagged_writes if _r.get("key") != rrun.get("key")):
                mark(rrun, rstep, "read", read, READ_FROM_UNHELD)
                if rrun["key"] not in tainted:
                    tainted.add(rrun["key"])
                    changed = True
    return out


#: `flags_for`'s last answer, by the index's and the store's identity: one drawing reads it for every run's page.
_FLAGS: dict[tuple[int, int], dict] = {}


def flags_for(index: dict, store) -> dict[tuple[str, str, str, str], set[str]]:
    """`flags(index, didnt_hold_up(store))`, worked out once for an index and a store and kept for the next page."""
    key = (id(index), id(store))
    if key not in _FLAGS:
        _FLAGS.clear()
        _FLAGS[key] = flags(index, didnt_hold_up(store))
    return _FLAGS[key]


def coverage(index: dict, run_keys) -> dict[str, int]:
    """For the runs `run_keys`: their step inputs (`inputs`), those with a recorded, declared trust class
    (`classified`), those of unknown trust (no class, or marked undeclared: `unknown`), and their store reads, counted
    apart (`store_reads`): a store read carries no trust class in format 0.5."""
    keys = set(run_keys)
    inputs = classified = reads = 0
    for run in index.get("runs") or []:
        if run.get("key") not in keys:
            continue
        for step in run.get("steps") or []:
            for _name, cls, undeclared in step.get("input_trust") or []:
                inputs += 1
                classified += bool(cls) and not undeclared
            reads += len(step.get("state_reads") or [])
    return {"inputs": inputs, "classified": classified, "unknown": inputs - classified, "store_reads": reads}
