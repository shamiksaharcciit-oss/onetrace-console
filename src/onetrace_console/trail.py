"""The trail: four steps on every page of a run, in this order -- locate the change, inspect the model, check the
record, decide. A bar of four numbered steps, not a wizard: every step is open from the start, none is marked done by a visit,
and the step the reader is on is shown as current. Its rules in the stylesheet aren't under the content block (`.cp`):
on a sealed page the trail sits outside it.

Each step is two lines: its name, and one short line, a link to the page or section that holds the rest:

1. **Locate the change.** Where the run is the candidate of a held comparison: how many, opening them on its Investigate page, or that the one the page names couldn't be checked. Otherwise "The run step by step". A page says
   what was held when it was drawn: a sealed page, never drawn again, keeps it when the run is compared later. A run that
   contradicts its record has its steps on Proof, and says so.
2. **Inspect the model.** The step whose model call is recorded, linking to it; how many, where several; or "This run
   records no model call".
3. **Check the record.** The integrity line's own words (`records.LABEL`), linking to it.
4. **Decide.** The way to the run's Decide page (`decisions`); on a page that isn't sealed, where the run has a decision
   in force, that decision, linking to its Signed panel (`signed.step_4`).

A run whose record contradicts itself starts at step 3: its pages that count as step 1 mark step 3, whose line ends
"Start here".

Pages sealed before 1.0 carry no trail, and those sealed before 1.1.1 one of three lines and more: they are never drawn
again (`sealed`), and the stylesheet keeps both.
"""

from __future__ import annotations

from onetrace_console.words import escape

STEPS = ("Locate the change", "Inspect the model", "Check the record", "Decide")
#: Which pages count as each step, by file name: step 2's are the call pages, step 3's the record's.
STEP_3_PAGES = ("proof.html", "receipt.html", "authorization.html", "answer.html")
STEP_BY_STEP = "The run step by step"
STEPS_ON_PROOF = "Its steps are on Proof"
NO_MODEL_CALL = "This run records no model call"
CALL_AT = "Model call at step {step}"
CALLS_AT = "Model calls at {n} steps"
ONE, MANY = "1 comparison", "{n} comparisons"
WITHHELD = "Compared: {said}"
DECIDE = "Decide what happens next"
#: A run whose record contradicts itself starts at step 3: its pages that count as step 1 mark step 3 instead.
START_HERE = "Start here"


def current_step(page: str) -> int:
    """The step a page of a run counts as: 2 for a model call's pages, 3 for the record's, 1 for the rest."""
    if page.startswith("call-"):
        return 2
    return 3 if page in STEP_3_PAGES else 1


def _calls(run, store) -> list[tuple[str, str]]:
    """(step index, its first call page) for each step whose record holds a model call, in the run's step order."""
    from onetrace_console import model_call as _mc
    from onetrace_console.model_call_pages import base_name
    from onetrace_console.stage_pages import _steps

    out = []
    for step in _steps(run, store):
        index = str(step.get("index", ""))
        names = [str(o.get("name", "")) for o in _mc.outputs(step.get("receipt") or {})]
        if index.isdigit() and names:
            out.append((index, f"{base_name(index, names[0])}.html"))
    return out


def _of_run(run, store) -> list:
    """The held comparisons the run is the candidate of, as its link reads them (`run_href`)."""
    return [c for c in store.comparisons() if c.run_b == run.key]


def step_1(run, store) -> str:
    """Step 1's line, the same on every page of the run drawn at one time."""
    from onetrace_console import records, what_changed
    from onetrace_console.sealed import COMPARED

    if records.state(run, store) == records.NO:
        return f'<a href="proof.html#withheld">{escape(STEPS_ON_PROOF)}</a>'
    every = _of_run(run, store)
    if not every:
        return f'<a href="case.html#graph">{escape(STEP_BY_STEP)}</a>'
    #: The comparison the whole page names (`what_changed.named`): where a side of it couldn't be checked, that is said.
    named = what_changed.named(run, store)
    if named is not None and records.unchecked_sides(named, store):
        said = WITHHELD.format(said=records.LABEL[records.COULDNT])
    else:
        said = ONE if len(every) == 1 else MANY.format(n=len(every))
    return f'<a href="{COMPARED}#comparisons">{escape(said)}</a>'


def step_2(run, store) -> str:
    calls = _calls(run, store)
    if not calls:
        return escape(NO_MODEL_CALL)
    steps = list(dict.fromkeys(index for index, _href in calls))
    said = CALL_AT.format(step=steps[0]) if len(steps) == 1 else CALLS_AT.format(n=len(steps))
    return f'<a href="{escape(calls[0][1], quote=True)}">{escape(said)}</a>'


def step_3(run, store) -> str:
    from onetrace_console import records

    state = records.state(run, store)
    start = f" · {escape(START_HERE)}" if state == records.NO else ""
    return f'<a href="case.html#integrity">{escape(records.LABEL[state])}</a>{start}'


def step_4(run, store, *, sealed: bool) -> str:
    """Step 4's line: the way to the run's Decide page, after the decision in force where there is one."""
    from onetrace_console import signed

    return signed.step_4(run, store, sealed=sealed)


def _name(name: str, line: str) -> str:
    """A step's name; "Decide" itself the way to the Decide page where its line leads to a decision made."""
    from onetrace_console import decisions

    go = f'<a href="{decisions.PAGE}">'
    return f"{go}{escape(name)}</a>" if name == STEPS[3] and go not in line else escape(name)


def html(run, store, page: str, *, sealed: bool) -> str:
    """The trail for one page of a run: `page` its file name, `sealed` whether that page is sealed."""
    from onetrace_console import records

    current = current_step(page)
    if current == 1 and records.state(run, store) == records.NO:
        current = 3
    lines = (
        step_1(run, store),
        step_2(run, store),
        step_3(run, store),
        step_4(run, store, sealed=sealed),
    )
    items = "".join(
        f'<li data-trail-step="{n}"{" aria-current=step" if n == current else ""}><span class="trail-num">{n}</span> '
        f'<span class="trail-txt"><span class="trail-name">{_name(name, line)}</span> '
        f'<span class="trail-status">{line}</span>'
        "</span></li>"
        for n, (name, line) in enumerate(zip(STEPS, lines, strict=True), start=1)
    )
    return (
        '<nav class="trail" data-section="trail" data-lines="2" aria-label="This run, in four steps">'
        f"<ol>{items}</ol></nav>"
    )


def insert(page: str, drawn: str) -> str:
    """`page` with the trail under its crumbs, its run head's or its own; as it was where it has
    neither (a page that names no run in its head)."""
    import re

    from onetrace_console.sealed import _element

    #: A run's head: the trail straight under its crumbs, before its title.
    head = re.search(r'<section data-section="run-head"[^>]*><p class="crumbs">.*?</p>', page, re.S)
    if head:
        return page[: head.end()] + drawn + page[head.end() :]
    for pattern, tag in (
        (r'<section data-section="run-head"', "section"),
        (r'<p class="crumbs" data-section="crumbs"', "p"),
    ):
        m = re.search(pattern, page)
        if m:
            end = _element(page, m.start(), tag)
            return page[:end] + drawn + page[end:]
    return page


#: The sections the trail and the finding card link to, each given an `id` equal to its `data-section` where the page
#: has no element with that id yet: markup only, no word or value changes.
LINKED = (
    "graph",
    "integrity",
    "withheld",
    "checked",
    "compare-first",
    "first-difference",
    "first-kind",
    "noise",
    "pills",
)


def with_ids(page: str) -> str:
    """`page` with an anchor named for each `LINKED` section it draws and has no id for, just before the section, as
    the run page's graph has one (`id="graph"` beside its section): the section's own tag is left as it is."""
    import re

    for name in LINKED:
        if f'id="{name}"' in page:
            continue
        m = re.search(rf'<\w+\b[^>]*\sdata-section="{name}"[\s>]', page)
        if m:
            page = page[: m.start()] + f'<a id="{name}" data-anchor=""></a>' + page[m.start() :]
    return page


def with_ids_insert(page: str, drawn: str) -> str:
    """A sealed page's trail and ids, drawn before it is sealed."""
    return with_ids(insert(page, drawn))
