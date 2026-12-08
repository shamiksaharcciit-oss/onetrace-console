"""The index's rows, derived from the store: what the Postgres index holds (section 2 of `docs/design/service.md`), from
the one derivation the folder console's run index uses (`run_index.build`), so the two can't drift; and every difference
between the rows an index holds and the rows the store gives, which `index check` reports.

The index is never evidence. Every row names the record it was derived from by that record's sha256, so a check can
compare row and record without trusting either; a page that states evidence reads the record.

This module needs no database: it gives rows as Python values, and the index's own module writes and reads them.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from onetrace_console.bounded_json import load_json_bounded

#: The schema version these rows are for (`index_meta.schema_version`, `index_schema/0001.sql`).
SCHEMA_VERSION = 1

#: Each table's key columns and its other columns, in the order the schema declares them. `arrivals` and
#: `index_meta` are the index's own bookkeeping, not derived from the store, and never compared.
TABLES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "runs": (
        ("run_key",),
        (
            "run_id",
            "chain_head",
            "team",
            "pipeline_label",
            "received_at",
            "arrival",
            "verdict",
            "records_agree",
            "word",
            "rerun",
            "record_sha256",
            "entry",
        ),
    ),
    "steps": (("run_key", "ordinal"), ("stage", "outcome", "outputs")),
    "comparisons": (("comparison_key",), ("run_a", "run_b", "first_difference", "unread", "document_sha256")),
    "teams": (("team", "run_key"), ()),
    "search_terms": (("run_key", "term"), ("value",)),
}

#: The Runs page's terms a run is found by from the index (`run_index.GRAMMAR`'s pipeline, agree, word, and the day it
#: arrived, which after and before compare).
TERMS = ("pipeline", "agree", "word", "day")


def _json(value) -> str:
    """A value as the index keeps a JSON column: sorted keys, no spaces, so equal values are equal text."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


@dataclass
class Rows:
    """Rows by table, each table's rows by their key."""

    tables: dict[str, dict[tuple, dict]] = field(default_factory=lambda: {t: {} for t in TABLES})

    def add(self, table: str, row: dict) -> None:
        keys, cols = TABLES[table]
        missing = [c for c in (*keys, *cols) if c not in row]
        if missing or set(row) - {*keys, *cols}:
            raise ValueError(f"a {table} row has {sorted(row)}, not {[*keys, *cols]}")
        self.tables[table][tuple(row[k] for k in keys)] = {c: row[c] for c in cols}

    def count(self) -> int:
        return sum(len(t) for t in self.tables.values())


def _record_sha256(store, folder: str, key: str) -> str:
    got = store.backend.read(f"{folder}/{key}.json")
    return hashlib.sha256(got[0]).hexdigest() if got is not None else ""


def derive(store) -> Rows:
    """The rows the store gives: every run and every held comparison, as `run_index.build` reads them."""
    from onetrace_console import run_index

    index = run_index.build(store)
    by_key = {r.key: r for r in store.runs()}
    out = Rows()
    for entry in index["runs"]:
        _add_run(out, entry, by_key.get(entry["key"]), store)
    for c in index["comparisons"]:
        out.add("comparisons", _comparison_row(c, store))
    return out


#: An entry's parts an arrival indexed alone could not write as a rebuild would, each needing other runs' records: the
#: page reading the entry says the index is not current for it, and the next `index rebuild` writes it whole.
NOT_CURRENT = "not_current"
#: Each such part, and why: the run's drift needs its pipeline's drift report, made from the records of the pipeline's
#: runs; its order, where it arrived in the same second as a run the index holds, can move that run's order too; its
#: pipeline's label, where it begins a pipeline in such a second, can move another pipeline's.
NOT_CURRENT_PARTS = {
    "drift": "its place in its pipeline's drift needs the pipeline's runs' records",
    "order": "a run arriving in the same second, earlier by name, moved its order",
    "pipeline_label": "a pipeline begun in the same second, earlier by name, moved its label",
    "verdict": "its verdict against its pipeline's benchmark, and its gated steps, need the pipeline's runs' records",
}


def _sort_key(entry: dict) -> tuple:
    """As `store.arrival_order`: when it arrived, then its run name, then its key."""
    from onetrace_console import run_index

    return ((entry.get(run_index.LIST) or {}).get("received", ""), entry.get("run_id") or "", entry["key"])


def arrival(store, run_key: str, indexed: list[dict]) -> tuple[Rows, dict[str, list[str]]]:
    """The rows of one run just written to the store, read from its own record and from `indexed`, the entries of the
    runs the index already holds; never from the whole store. Its order and its pipeline's label come from `indexed`;
    what can't be had that way is marked `NOT_CURRENT` in its entry (always its drift). Also each indexed run whose
    entry the arrival leaves not current, by key, with the parts: each run of the pipeline it joins, for its drift, and
    each run it arrived before, for its order. No rows where the store doesn't hold the run."""
    from onetrace_console import overview, run_index

    out: Rows = Rows()
    run = store.get_run(run_key)
    if run is None:
        return out, {}
    mine = (run.received_at, run.run_id or "", run.key)
    later = [e for e in indexed if _sort_key(e) > mine]
    order = len(indexed) - len(later)
    grouped = [run.declared_digest, list(run.declared_stages)]
    same = sorted((e for e in indexed if e.get("declared_list") == grouped), key=_sort_key)
    labels = {e.get("pipeline_label") for e in indexed if e.get("pipeline_label")}
    label = same[0]["pipeline_label"] if same else f"P{len(labels) + 1}"
    parts = ["drift"]
    others: dict[str, list[str]] = {e["key"]: ["order"] for e in later}
    #: Joining a pipeline changes its drift report, made from the records of all its runs (a pipeline of one run has
    #: none, and that run becomes its baseline): each run already in it has its place in the report marked.
    for e in same:
        others.setdefault(e["key"], []).append("drift")
    if not same and later:
        parts.append("pipeline_label")
        for e in later:
            others[e["key"]].append("pipeline_label")
    if later:
        parts.append("order")
    #: Its pipeline as far as the run alone gives it: the whole of it where the run begins it, else none known.
    known = (
        ()
        if same
        else (
            overview.Pipeline(label, run.declared_stages, (run,), max(0, run.stage_count - len(run.declared_stages))),
        )
    )
    with overview.alone(known) as asked:
        entry = run_index._run_entry(run, order, label, store)
    if asked["asked"] and same:
        parts.append("verdict")
    entry[NOT_CURRENT] = sorted(parts)
    _add_run(out, entry, run, store)
    return out, others


def _add_run(out: Rows, entry: dict, run, store) -> None:
    """One run's rows from its index entry: its row, steps, team and terms."""
    from onetrace_console import run_index

    listed = entry.get(run_index.LIST) or {}
    team = run.team if run is not None else ""
    received = run.received_at if run is not None else ""
    out.add(
        "runs",
        {
            "run_key": entry["key"],
            "run_id": entry["run_id"],
            "chain_head": entry["chain_head"],
            "team": team,
            "pipeline_label": entry["pipeline_label"],
            "received_at": received,
            "arrival": entry["order"],
            "verdict": entry["verdict"],
            "records_agree": str(listed.get("records-agree", "")),
            "word": str(listed.get("word", "")),
            "rerun": _json(listed.get("rerun")),
            "record_sha256": _record_sha256(store, "runs", entry["key"]),
            "entry": _json(entry),
        },
    )
    for ordinal, step in enumerate(entry["steps"]):
        out.add(
            "steps",
            {
                "run_key": entry["key"],
                "ordinal": ordinal,
                "stage": step["name"],
                "outcome": step["outcome"],
                "outputs": _json(step["outputs"]),
            },
        )
    if team:
        out.add("teams", {"team": team, "run_key": entry["key"]})
    #: In TERMS's order: the pipeline's label (never the stored record's own pipeline field), whether the records
    #: agree, the word, and the day it arrived.
    values = (
        entry["pipeline_label"],
        str(listed.get("records-agree", "")),
        str(listed.get("word", "")),
        received[:10],
    )
    for term, value in zip(TERMS, values, strict=True):
        out.add("search_terms", {"run_key": entry["key"], "term": term, "value": value})


def _comparison_row(c: dict, store) -> dict:
    first = c.get("first_diff")
    return {
        "comparison_key": c["key"],
        "run_a": c["a"],
        "run_b": c["b"],
        "first_difference": _json(first) if first is not None else "",
        "unread": bool(c.get("unread")),
        "document_sha256": _record_sha256(store, "comparisons", c["key"]),
    }


def comparison(store, key: str) -> Rows:
    """The one row a held comparison gives, as `derive` gives it, read from that comparison alone; no row where the
    store doesn't hold it. Indexing a comparison as it is made needs nothing else: no run's row names a comparison."""
    from onetrace_console import run_index

    out = Rows()
    held = store.get_comparison(key)
    if held is not None:
        out.add("comparisons", _comparison_row(run_index.comparison_entry(held, store), store))
    return out


def differences(store_rows: Rows, index_rows: Rows) -> list[str]:
    """Every difference between the rows the store gives and the rows an index holds, each as a line: a row with no
    record, a record with no row, a row whose record sha256 or derived columns differ from what the record gives.
    None where they agree."""
    out = []
    for table, (keys, _) in TABLES.items():
        want, have = store_rows.tables[table], index_rows.tables[table]
        for key in sorted(have.keys() - want.keys(), key=repr):
            out.append(f"{table} {_named(keys, key)}: a row with no record")
        for key in sorted(want.keys() - have.keys(), key=repr):
            out.append(f"{table} {_named(keys, key)}: a record with no row")
        for key in sorted(want.keys() & have.keys(), key=repr):
            for col, value in want[key].items():
                if have[key].get(col) != value:
                    out.append(
                        f"{table} {_named(keys, key)}: {col} is {_short(have[key].get(col))} in the index, "
                        f"{_short(value)} from the record"
                    )
    return out


def _named(keys: tuple[str, ...], key: tuple) -> str:
    return ", ".join(f"{k} {v}" for k, v in zip(keys, key))


def _short(value) -> str:
    text = repr(value)
    return text if len(text) <= 80 else text[:77] + "..."


def as_run_index(rows: Rows) -> dict:
    """The run index document (`run_index.build`'s) the rows hold, so a page drawn from the index (`run_index.drawing`)
    reads what it reads from the store's own run index: each run's entry in its order of arrival, each comparison by
    its key."""
    from onetrace_console import run_index

    runs = sorted(rows.tables["runs"].values(), key=lambda r: r["arrival"])
    comparisons = []
    for (key,), c in sorted(rows.tables["comparisons"].items()):
        first = (
            load_json_bounded(c["first_difference"], "a comparison's first difference")
            if c["first_difference"]
            else None
        )
        comparisons.append(
            {
                "key": key,
                "a": c["run_a"],
                "b": c["run_b"],
                **({"first_diff": first} if first is not None else {"unread": True}),
            }
        )
    return {
        "format": run_index.FORMAT,
        run_index.LINEAGE: "state_writes",
        run_index.USAGE: "model_usage",
        run_index.LIST: "runs_list",
        "runs": [load_json_bounded(r["entry"], "a run's entry") for r in runs],
        "comparisons": comparisons,
    }
