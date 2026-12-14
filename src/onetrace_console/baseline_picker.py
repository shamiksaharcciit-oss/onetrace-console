"""A run's baseline picker: on its unsealed page (`sealed.COMPARED`), runs to compare it with, each saying why.

In a fixed order: the pipeline's benchmark (the run a person marked, the most recently marked where there are
several, as `verdicts.chosen` takes it); then runs with the same recorded inputs at the first step, by fingerprint
(`what_changed.first_inputs`); then, where neighbours by input are on, runs with near inputs, as the embedding model
suggests (`neighbours.nearness`); then the nearest earlier runs of the pipeline. Each run once, never the run itself.
A run whose records don't agree (`records.state`, anything but "yes") is never offered: how many were left out is said.
Each suggestion opens its comparison where one is held; on a local console, a press makes it, the suggestion as run A.
"""

from __future__ import annotations

from dataclasses import dataclass

from onetrace_console.store import StoredRun
from onetrace_console.words import escape

HEADING = "Choose a baseline"
ORDER_NOTE = (
    "The order is fixed: the pipeline's benchmark, then runs with the same recorded inputs, then earlier runs. "
    "It is not a ranking by quality."
)
#: Said only where neighbours by input are on (a local console): a public console names no such feature.
ORDER_NOTE_NEAR = (
    "The order is fixed: the pipeline's benchmark, then runs with the same recorded inputs, then runs with near "
    "inputs, then earlier runs. It is not a ranking by quality."
)
WHY = {
    "benchmark": "The pipeline's benchmark: the run a person marked",
    "same-inputs": "The same recorded inputs at its first step, by fingerprint",
    "near-inputs": "Near inputs at step {step} ({name}), as the embedding model neighbours runs suggests; "
    "the comparison itself is exact",
    "earlier": "An earlier run of this pipeline",
}
#: The most earlier runs suggested, nearest first.
EARLIER_MOST = 5
LEFT_WORDS = "runs not offered: their records don't agree"
NONE = "No run is offered as a baseline for this run here."
OPEN = "Open the comparison"
COMPARE = "Compare with this run"
NOT_HELD = "not compared on this console"
#: On a public console, a run of the list not compared there: a plain form, the visitor's Compare by run id
#: (`visitor_compare`), which loads the comparison as a new page; no script, so its content policy is unchanged.
COMPARE_WITH = "Compare with this run"

CSS = """
.cp [data-section=baseline-picker] ol{list-style:none;margin:8px 0 0;padding:0;display:grid;
  grid-template-columns:minmax(0,1fr);gap:8px}
.cp [data-section=baseline-picker] li{display:block;border:1px solid var(--line);border-radius:var(--r-ctl);
  padding:8px 12px;min-width:0;overflow-wrap:anywhere}
.cp [data-section=baseline-picker] .why{display:block;font-size:var(--fs-small);color:var(--ink-muted)}
"""


@dataclass
class Suggestion:
    run: StoredRun
    kind: str
    reason: str
    at: str = ""


def _holds(run, store) -> bool:
    from onetrace_console.records import state

    try:
        return state(run, store) == "yes"
    except Exception:  # noqa: BLE001 - a run whose state can't be read is not offered
        return False


def _held(store, a_key: str, b_key: str):
    from onetrace_console.what_changed import held

    return held(store, a_key, b_key)


def _neighbours_on(store) -> bool:
    try:
        from onetrace_console import neighbours

        return bool(neighbours.active(store))
    except Exception:  # noqa: BLE001 - neighbours that can't be read are off
        return False


def _near(run, store) -> list[tuple]:
    """(other run, step, name) with near inputs, nearest first, where neighbours by input are on; [] where off."""
    try:
        from onetrace_console import neighbours
        from onetrace_console.neighbours import nearness

        if not neighbours.active(store):
            return []
        found = nearness.suggestions(run, store)
    except Exception:  # noqa: BLE001 - neighbours that can't be read suggest nothing
        return []
    return [(r.other, r.step, r.name) for r in (found.rows if found is not None else [])]


def suggestions(run, store) -> tuple[list[Suggestion], int]:
    """The suggestions in their fixed order, and how many runs considered were left out as their records don't
    agree."""
    from onetrace_console.benchmarks import marks
    from onetrace_console.overview import declared_list
    from onetrace_console.store import arrival_order
    from onetrace_console.what_changed import _receipts, first_inputs

    mine = declared_list(run)
    same = [r for r in arrival_order(store.runs(), newest_first=False) if declared_list(r) == mine]
    keys = [r.key for r in same]
    earlier = same[: keys.index(run.key)][::-1] if run.key in keys else []
    marked = marks(store)
    benches = sorted(((str(marked[r.key].get("when", "")), r) for r in same if r.key in marked), key=lambda wr: wr[0])
    my_in = first_inputs(_receipts(run, store))
    out: list[Suggestion] = []
    if benches:
        when, bench = benches[-1]
        out.append(Suggestion(bench, "benchmark", WHY["benchmark"], when))
    if my_in:
        out += [
            Suggestion(r, "same-inputs", WHY["same-inputs"])
            for r in reversed(same)
            if r.key != run.key and first_inputs(_receipts(r, store)) == my_in
        ]
    out += [
        Suggestion(r, "near-inputs", WHY["near-inputs"].format(step=step, name=name))
        for r, step, name in _near(run, store)
    ]
    out += [Suggestion(r, "earlier", WHY["earlier"], str(getattr(r, "received_at", "") or "")) for r in earlier]
    seen, kept, left = {run.key}, [], set()
    earlier_kept = 0
    for s in out:
        if s.run.key in seen:
            continue
        seen.add(s.run.key)
        if not _holds(s.run, store):
            left.add(s.run.key)
            continue
        if s.kind == "earlier":
            if earlier_kept >= EARLIER_MOST:
                continue
            earlier_kept += 1
        kept.append(s)
    return kept, len(left)


def section(run, store, *, public: bool, up: str = "../../") -> str:
    """The picker as the run's unsealed page draws it."""
    from onetrace_console.service_link import link_to
    from onetrace_console.words import time_html

    found, left = suggestions(run, store)
    note = ORDER_NOTE_NEAR if not public and _neighbours_on(store) else ORDER_NOTE
    items, pressed = [], False
    for s in found:
        held = _held(store, s.run.key, run.key)
        if held is not None:
            action = f'<a href="{escape(up)}diff/{escape(held.key)}.html" data-picker="open">{escape(OPEN)}</a>'
        elif public:
            action = (
                '<form method="post" action="/compare" data-visitor-compare-with>'
                f'<input type="hidden" name="a" value="{escape(s.run.run_id)}">'
                f'<input type="hidden" name="b" value="{escape(run.run_id)}">'
                '<button class="btn-secondary" data-busy="Comparing…" data-busy-wait="the comparison" type="submit">'
                f"{escape(COMPARE_WITH)}</button></form>"
            )
        else:
            pressed = True
            action = (
                '<button class="btn-secondary" data-busy="Comparing…" data-busy-wait="the comparison" type="button" '
                f'hidden data-compare-post="/compare?a={escape(s.run.key)}&amp;b={escape(run.key)}">'
                f"{escape(COMPARE)}</button><span data-compare-said></span>"
            )
        when = f", {time_html(s.at)}" if s.at else ""
        name = link_to(s.run.run_id, {s.run.run_id: [s.run.key]}, up)
        items.append(f'<li data-kind="{s.kind}">{name} {action}<span class="why">{escape(s.reason)}{when}</span></li>')
    from onetrace_console.compare_script import COMPARE_SCRIPT

    listed = f"<ol>{''.join(items)}</ol>" if items else f"<p>{escape(NONE)}</p>"
    said = f'<p data-picker="left-out">{left} {escape(LEFT_WORDS)}.</p>' if left else ""
    return (
        f'<section data-section="baseline-picker" id="choose-baseline"><h2>{escape(HEADING)}</h2><p>{escape(note)}</p>'
        f"{listed}{said}{COMPARE_SCRIPT if pressed else ''}</section>"
    )
