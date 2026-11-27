"""Field-level matching's pages, drawn as asked (`field_values`; `docs/design/field_matching.md`): a pipeline's search
by a field, `/pipelines/<label>/fields`. Each reads one step's output across one pipeline's runs, through the store,
and writes nothing; a public console draws it from its build."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from onetrace_console import field_values as fv
from onetrace_console.words import escape

SEARCH_TITLE = "Search runs by a field · {label}"
SEARCH_LEAD = (
    "Find this pipeline's runs by one field of a step's output. Matching is exact, as JSON: a value read from an output "
    "whose bytes match the digest its receipt gives. Where an output isn't read, the run is listed as can't tell."
)
PATH_SAID = (
    "A path is keys joined by dots from the top of the output, such as pay_eur or items.0.id, and * for any index of a "
    "list, at most once."
)
CONDITIONS = {
    "equals": "equals a value",
    "differs": "differs from a run's value",
    "present": "is present",
    "absent": "is absent",
}
WHERE_LABEL, PATH_LABEL, CONDITION_LABEL, VALUE_LABEL, RUN_LABEL = (
    "Step and output",
    "Path",
    "Condition",
    "Value",
    "Run",
)
FIND = "Find runs"
MATCH, NO_MATCH, CANT = "Match", "Don't match", "Can't tell"
NOTHING = "The path names nothing in any read output of this step."
VALUE_READ_AS = "The value is read as JSON: {value}, {kind}."
#: What each view read: every one of the pipeline's runs, or past `MOST_RUNS` the newest, said with how many were not.
READ = "Runs read: {n} of this pipeline's {total}"
READ_OTHERS = "Other runs read: {n} of this pipeline's {total} others"
NOISE_SAID = "This path is marked noise for this pipeline; it is searched as any other."
REFUSED = "Not searched: {why}."
NO_STEP, NO_OUTPUT = "no such step", "no such output"
KINDS = {str: "a string", int: "a number", float: "a number", bool: "true or false", list: "a list", dict: "an object"}


def wheres(pipeline, store) -> list[tuple[str, str]]:
    """Every (step, output name) the pipeline's runs' receipts name, in the stage list's order, then by name."""
    from onetrace_console.render import _stage_of
    from onetrace_console.stage_pages import _steps

    found: dict[str, set] = {}
    for run in pipeline.runs[-fv.MOST_RUNS :]:
        try:
            steps = _steps(run, store)
        except Exception:  # noqa: BLE001 - a run that can't be read names nothing
            continue
        for s in steps:
            names = {str(o.get("name", "")) for o in s["receipt"].get("outputs") or [] if isinstance(o, dict)}
            found.setdefault(_stage_of(s["receipt"]), set()).update(names)
    order = {st: i for i, st in enumerate(pipeline.stages)}
    return [(st, n) for st in sorted(found, key=lambda x: (order.get(x, len(order)), x)) for n in sorted(found[st])]


def read_value(text: str) -> tuple[object, str]:
    """A value typed in the form: JSON where it parses as JSON, else the text as a string; and which it is."""
    from onetrace_console.bounded_json import TooDeep, load_json_bounded

    try:
        v = load_json_bounded(text, "the value searched for")
    except (ValueError, TooDeep):
        v = text
    return v, KINDS.get(type(v), "null") if v is not None else "null"


@dataclass
class Found:
    """One search's runs: those that match, those that don't, each with the places found; and those where it can't be
    told, each with why."""

    match: list = field(default_factory=list)
    no_match: list = field(default_factory=list)
    cant: list = field(default_factory=list)
    any_place: bool = False
    read: int = 0
    total: int = 0


def runs_read(said: str, n: int, total: int) -> str:
    """`said` (READ or READ_OTHERS) with its counts, and the older runs left unread where there are any."""
    left = total - n
    if not left:
        return said.format(n=n, total=total) + "."
    older = "1 older one was" if left == 1 else f"{left} older ones were"
    return said.format(n=n, total=total) + f", the newest; {older} not read."


def _held(run, store, stage: str, output: str) -> tuple[fv.Held | None, str]:
    held = fv.held_outputs(run, store, stage)
    if held is None:
        return None, NO_STEP
    h = next((h for h in held if h.name == output), None)
    if h is None:
        return None, NO_OUTPUT
    return h, "" if h.read else fv.WHY[h.state]


def search(pipeline, store, stage: str, output: str, path: str, condition: str, value=None, against=None) -> Found:
    """The pipeline's runs (the newest `MOST_RUNS`, oldest first) by `condition` on `path` in `stage`'s `output`.
    `against`: the run whose value "differs" compares with, read first by the caller."""
    runs = list(pipeline.runs)
    out = Found(read=len(runs[-fv.MOST_RUNS :]), total=len(runs))
    theirs = None
    if condition == "differs" and against is not None:
        h, _why = _held(against, store, stage, output)
        theirs = [v for _at, v in fv.places(h.value, path)] if h is not None and h.read else None
    for run in runs[-fv.MOST_RUNS :]:
        h, why = _held(run, store, stage, output)
        if h is None or not h.read:
            out.cant.append((run, why))
            continue
        found = fv.places(h.value, path)
        out.any_place = out.any_place or bool(found)
        values = [v for _at, v in found]
        if condition == "equals":
            hit = any(fv.same(v, value) for v in values)
        elif condition == "present":
            hit = bool(found)
        elif condition == "absent":
            hit = not found
        elif condition == "differs" and theirs is not None:
            hit = not fv.same(values, theirs)
        else:
            out.cant.append((run, why or "the run compared with can't be read"))
            continue
        (out.match if hit else out.no_match).append((run, found))
    return out


def _places_html(found) -> str:
    if not found:
        return '<span class="note">(none)</span>'
    return "; ".join(f"<code>{escape(fv.path_text(at))}</code> = {fv.value_html(v)}" for at, v in found)


def _run_link(store, run, stage: str, up: str) -> str:
    from onetrace_console.stage_pages import stage_page
    from onetrace_console.words import run_named

    s = fv.step_of(run, store, stage)
    page = stage_page(str(s["index"])) if s is not None else "case.html"
    return f'<a href="{up}runs/{escape(run.key)}/{escape(page)}">{run_named(store, run.key)}</a>'


def _list(title: str, key: str, rows: list[str]) -> str:
    items = "".join(f"<li>{r}</li>" for r in rows) or '<li class="note">none</li>'
    return f'<section data-field-list="{key}"><h2>{escape(title)}: {len(rows)}</h2><ul class="plain">{items}</ul></section>'


def search_body(store, pipeline, params: dict[str, str], *, public: bool) -> str:
    from onetrace_console import noise

    choices = wheres(pipeline, store)
    where = params.get("where", "")
    stage, _, output = where.rpartition("|")
    path = (params.get("path") or "").strip()
    condition = params.get("condition") or "equals"
    up = "../../"
    opts = "".join(
        f'<option value="{escape(f"{st}|{n}")}"{" selected" if (st, n) == (stage, output) else ""}>'
        f"{escape(st)} · {escape(n)}</option>"
        for st, n in choices
    )
    conds = "".join(
        f'<option value="{k}"{" selected" if k == condition else ""}>{escape(w)}</option>'
        for k, w in CONDITIONS.items()
    )
    runs_opts = "".join(
        f'<option value="{escape(r.key)}"{" selected" if r.key == params.get("run") else ""}>{escape(r.folder or r.run_id)}</option>'
        for r in pipeline.runs[-fv.MOST_RUNS :]
    )
    form = (
        f'<form method="get" action="fields" class="field-search" data-field-search>'
        f'<label class="field">{escape(WHERE_LABEL)} <select name="where">{opts}</select></label>'
        f'<label class="field">{escape(PATH_LABEL)} <input type="text" name="path" value="{escape(path)}" '
        f'autocomplete="off" spellcheck="false" placeholder="pay_eur"></label>'
        f'<label class="field">{escape(CONDITION_LABEL)} <select name="condition">{conds}</select></label>'
        f'<label class="field">{escape(VALUE_LABEL)} <input type="text" name="value" value="{escape(params.get("value", ""))}" '
        f'autocomplete="off" spellcheck="false"></label>'
        f'<label class="field">{escape(RUN_LABEL)} <select name="run">{runs_opts}</select></label>'
        f'<button class="btn-primary" type="submit" data-busy="Searching…">{escape(FIND)}</button></form>'
    )
    head = (
        f'<h1>{escape(SEARCH_TITLE.format(label=pipeline.label))}</h1><p class="lead">{escape(SEARCH_LEAD)}</p>'
        f'<p class="note">{escape(PATH_SAID)}</p>{form}'
    )
    if not where or not path:
        return head
    why = None
    if (stage, output) not in choices:
        why = "choose a step and an output from the list"
    elif condition not in CONDITIONS:
        why = "choose a condition from the list"
    else:
        why = noise.path_problem(path)
    if why:
        return head + f'<p class="said" role="alert" data-field-search="refused">{escape(REFUSED.format(why=why))}</p>'
    said = []
    value, against = None, None
    if condition == "equals":
        value, kind = read_value(params.get("value", ""))
        said.append(VALUE_READ_AS.format(value=json.dumps(value, ensure_ascii=False), kind=kind))
    if condition == "differs":
        against = next((r for r in pipeline.runs if r.key == params.get("run")), None)
        if against is None:
            return head + f'<p class="said" role="alert">{escape(REFUSED.format(why="choose a run from the list"))}</p>'
        h, w = _held(against, store, stage, output)
        if h is None or not h.read:
            return head + f'<p class="said" role="alert">{escape(REFUSED.format(why=f"that run is {w}"))}</p>'
    marked = [x for x in noise.read(store, pipeline.runs[0].declared_digest) if x.step == stage]
    if any(x.path == path for x in marked):
        said.append(NOISE_SAID)
    got = search(pipeline, store, stage, output, path, condition, value, against)
    if not got.any_place:
        said.append(NOTHING)
    said.append(runs_read(READ, got.read, got.total))
    notes = "".join(f'<p class="note" data-field-said>{escape(x)}</p>' for x in said)
    return (
        head
        + f"<section data-field-result>{notes}"
        + _list(MATCH, "match", [f"{_run_link(store, r, stage, up)} · {_places_html(f)}" for r, f in got.match])
        + _list(
            NO_MATCH, "no-match", [f"{_run_link(store, r, stage, up)} · {_places_html(f)}" for r, f in got.no_match]
        )
        + _list(CANT, "cant", [f"{_run_link(store, r, stage, up)} · {escape(w)}" for r, w in got.cant])
        + "</section>"
    )


def search_page(store, pipeline, params: dict[str, str], *, public: bool) -> str:
    from onetrace_console.render import _document

    return _document(
        SEARCH_TITLE.format(label=pipeline.label),
        f'<div class="cp" data-page="field-search">{search_body(store, pipeline, params, public=public)}</div>',
    )


# ------------------------------------------------------------------------------------------------- view 3

SAME_TITLE = "Runs with the same value here"
SAME_LEAD = (
    "The runs of this run's pipeline, by their value at one step's output and path, read from outputs whose bytes "
    "match the digest their receipt gives. Where an output isn't read, its digest is all that is compared: equal "
    "digests mean the whole output is the same."
)
SAME_VALUE, OTHER_VALUE, SAME_DIGEST = "The same value", "Another value", "The same output, by digest"
MINE_NOT_READ = "This run's output here isn't read ({why}), so only digests are compared."
THIS_RUN = "This run's value"
SAME_LINKS = "Runs with the same value here"
MOST_LINKS = 50
MORE_LINKS = "and {n} more paths"


@dataclass
class Same:
    """One run's value at one step, output and path, against its pipeline's other runs."""

    mine: fv.Held | None
    mine_why: str
    places: list
    same: list = field(default_factory=list)
    other: list = field(default_factory=list)
    by_digest: list = field(default_factory=list)
    cant: list = field(default_factory=list)
    read: int = 0
    total: int = 0


def same_value(run, store, pipeline, stage: str, output: str, path: str) -> Same:
    """The pipeline's other runs (the newest `MOST_RUNS`), split by their value at `path` against `run`'s."""
    mine, why = _held(run, store, stage, output)
    places = fv.places(mine.value, path) if mine is not None and mine.read else []
    others = [r for r in pipeline.runs if r.key != run.key]
    window = [r for r in pipeline.runs[-fv.MOST_RUNS :] if r.key != run.key]
    out = Same(mine, why, places, read=len(window), total=len(others))
    values = [v for _at, v in places]
    for other in window:
        h, w = _held(other, store, stage, output)
        if h is not None and h.read and mine is not None and mine.read:
            found = fv.places(h.value, path)
            (out.same if fv.same([v for _at, v in found], values) else out.other).append((other, found))
        elif h is not None and mine is not None and h.digest == mine.digest:
            out.by_digest.append((other, w or "read"))
        else:
            out.cant.append((other, w or (mine_why_word(why) if mine is not None else NO_STEP)))
    return out


def mine_why_word(why: str) -> str:
    return f"this run's output is {why}; the digests differ" if why else "the digests differ"


def same_value_body(store, run, params: dict[str, str], *, public: bool) -> str:
    from onetrace_console import noise
    from onetrace_console.verdicts import pipeline_of
    from onetrace_console.words import run_named

    stage, output, path = params.get("step", ""), params.get("output", ""), (params.get("path") or "").strip()
    pipeline = pipeline_of(run, store)
    head = f'<h1>{escape(SAME_TITLE)}</h1><p class="lead">{escape(SAME_LEAD)}</p>'
    where = (
        f'<p data-same="where">{run_named(store, run.key)} · <code>{escape(stage)}</code> · '
        f"<code>{escape(output)}</code> · <code>{escape(path)}</code></p>"
    )
    why = noise.path_problem(path) if path else "a path names a field, such as pay_eur"
    if pipeline is None:
        why = why or "this run is in no pipeline here"
    if why:
        return head + where + f'<p class="said" role="alert">{escape(REFUSED.format(why=why))}</p>'
    got = same_value(run, store, pipeline, stage, output, path)
    said = []
    if got.mine is None:
        said.append(REFUSED.format(why=f"this run has {got.mine_why}"))
    elif not got.mine.read:
        said.append(MINE_NOT_READ.format(why=got.mine_why))
    elif not got.places:
        said.append(NOTHING.replace("any read output of this step", "this run's output"))
    if any(x.step == stage and x.path == path for x in noise.read(store, pipeline.runs[0].declared_digest)):
        said.append(NOISE_SAID)
    said.append(runs_read(READ_OTHERS, got.read, got.total))
    mine = (
        f'<p data-same="mine"><strong>{escape(THIS_RUN)}:</strong> {_places_html(got.places)}</p>'
        if got.mine is not None and got.mine.read
        else ""
    )
    up = "../../"
    notes = "".join(f'<p class="note" data-field-said>{escape(x)}</p>' for x in said)
    return (
        head
        + where
        + mine
        + notes
        + _list(SAME_VALUE, "same", [_run_link(store, r, stage, up) for r, _f in got.same])
        + _list(OTHER_VALUE, "other", [f"{_run_link(store, r, stage, up)} · {_places_html(f)}" for r, f in got.other])
        + _list(SAME_DIGEST, "by-digest", [f"{_run_link(store, r, stage, up)} · {escape(w)}" for r, w in got.by_digest])
        + _list(CANT, "cant", [f"{_run_link(store, r, stage, up)} · {escape(w)}" for r, w in got.cant])
    )


def same_value_page(store, run, params: dict[str, str], *, public: bool) -> str:
    from onetrace_console.render import _document

    return _document(
        SAME_TITLE,
        f'<div class="cp" data-page="same-value">{same_value_body(store, run, params, public=public)}</div>',
    )


def leaf_links(stage: str, output: str, value) -> str:
    """A step page's kept JSON output: each of its leaf paths, up to `MOST_LINKS`, linked to the runs with the same
    value there, in a fold; "" where it has none."""
    from urllib.parse import urlencode

    leaves: list[tuple] = []

    def walk(v, at: tuple) -> None:
        if isinstance(v, dict) and v:
            for k in v:
                walk(v[k], (*at, k))
        elif isinstance(v, list) and v:
            for i, x in enumerate(v):
                walk(x, (*at, i))
        elif at:
            leaves.append(at)

    walk(value, ())
    if not leaves:
        return ""
    items = "".join(
        f'<li><a href="same-value?{escape(urlencode([("step", stage), ("output", output), ("path", fv.path_text(at))]))}">'
        f"<code>{escape(fv.path_text(at))}</code></a></li>"
        for at in leaves[:MOST_LINKS]
    )
    more = len(leaves) - MOST_LINKS
    tail = f'<li class="note">{escape(MORE_LINKS.format(n=more))}</li>' if more > 0 else ""
    return (
        f'<details data-fields="same-value"><summary>{escape(SAME_LINKS)}</summary>'
        f'<ul class="plain field-leaves">{items}{tail}</ul></details>'
    )
