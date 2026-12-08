"""The trail: four steps on every page of a run, in this order -- locate the change, inspect the model, check the
record, decide. A bar of four numbered steps, not a wizard: every step is open from the start, none is marked done by a visit,
and the step the reader is on is shown as current. Its rules in the stylesheet aren't under the content block (`.cp`):
on a sealed page the trail sits outside it.

Each step's status is one short line, linked to the section that holds it, in words that page already says:

1. **Locate the change.** On a sealed page: "The run step by step" and "Comparisons of this run". On a page that
   isn't sealed, where the page names a held comparison (`what_changed.named`, the one "What changed?" names): "Compared with <run>:
   <its headline>", "1 of N comparisons" linking the rest; a comparison withheld (a side whose records couldn't be
   checked) says its integrity line and no headline, never "no recorded change". A run that contradicts its record
   has its steps on Proof, and says so.
2. **Inspect the model.** "Model calls recorded at <step>, <step>", each linking to its first call; or "This run
   records no model call".
3. **Check the record.** The integrity line's own words (`records.LABEL`), linking to it.
4. **Decide.** The way to the run's Decide page (`decisions`); on a page that isn't sealed, where the run has a decision
   record, first the last decision in force, as its Signed panel reads it (`signed.step_4`), linking to the panel.

A run whose record contradicts itself starts at step 3: its pages that count as step 1 mark step 3, whose line ends
"Start here".

Pages sealed before 1.0 carry no trail: they are never drawn again (`sealed`).
"""

from __future__ import annotations

from onetrace_console.words import escape

STEPS = ("Locate the change", "Inspect the model", "Check the record", "Decide")
#: Each step's short fixed line, in the mockup's words (screen 03), under its name and above its own status line, which
#: still says what the record holds: the fixed line says what the step is for, the status what this run's record says.
LINES = ("Where runs first differ", "What the call recorded", "What it can prove", "A signed decision")
#: Which pages count as each step, by file name: step 2's are the call pages, step 3's the record's.
STEP_3_PAGES = ("proof.html", "receipt.html", "authorization.html", "answer.html")
STEP_BY_STEP = "The run step by step"
COMPARISONS = "Comparisons of this run"
STEPS_ON_PROOF = "Steps are on Proof: this run contradicts its record"
NO_MODEL_CALL = "This run records no model call"
CALLS_AT = "Model calls recorded at "
COMPARED_WITH = "Compared with {run}: {headline}"
WITHHELD = "Compared with {run}: {said}; no verdict is shown"
ONE_OF = "1 of {n} comparisons"
ONE = "1 comparison"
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
    return [c for c in store.comparisons() if run.key in (c.run_a, c.run_b)]


def step_1(run, store, *, sealed: bool) -> str:
    """Step 1's line, as the trail draws it on a sealed page or on one that isn't."""
    from onetrace_console import records, what_changed
    from onetrace_console.render import short_headline
    from onetrace_console.sealed import COMPARED

    if records.state(run, store) == records.NO:
        return f'<a href="proof.html#withheld">{escape(STEPS_ON_PROOF)}</a>'
    base = (
        f'<a href="case.html#graph">{escape(STEP_BY_STEP)}</a> · '
        f'<a href="{COMPARED}#comparisons">{escape(COMPARISONS)}</a>'
    )
    if sealed:
        return base
    every = _of_run(run, store)
    #: The comparison the whole page names (`what_changed.named`): the one its header and "What changed?" name.
    comparison = what_changed.named(run, store)
    if comparison is None:
        return base
    other = store.get_run(comparison.run_a)
    name = escape(other.run_id if other is not None else comparison.run_a[:12])
    unchecked = records.unchecked_sides(comparison, store)
    if unchecked:
        said = records.LABEL[records.COULDNT]
        line = WITHHELD.format(run=name, said=escape(said))
    else:
        headline = short_headline(comparison, store)
        if not headline:
            return base
        line = COMPARED_WITH.format(run=name, headline=escape(headline))
    count = ONE if len(every) == 1 else ONE_OF.format(n=len(every))
    return (
        f'<a href="../../diff/{escape(comparison.key, quote=True)}.html">{line}</a> · '
        f'<a href="{COMPARED}#comparisons">{escape(count)}</a>'
    )


def step_2(run, store) -> str:
    calls = _calls(run, store)
    if not calls:
        return escape(NO_MODEL_CALL)
    return escape(CALLS_AT) + ", ".join(
        f'<a href="{escape(href, quote=True)}">step {escape(index)}</a>' for index, href in calls
    )


def step_3(run, store) -> str:
    from onetrace_console import records

    state = records.state(run, store)
    start = f" · {escape(START_HERE)}" if state == records.NO else ""
    return f'<a href="case.html#integrity">{escape(records.LABEL[state])}</a>{start}'


def step_4(run, store, *, sealed: bool) -> str:
    """Step 4's line: the way to the run's Decide page, after the decision in force where there is one."""
    from onetrace_console import signed

    return signed.step_4(run, store, sealed=sealed)


def html(run, store, page: str, *, sealed: bool) -> str:
    """The trail for one page of a run: `page` its file name, `sealed` whether that page is sealed."""
    from onetrace_console import records

    current = current_step(page)
    if current == 1 and records.state(run, store) == records.NO:
        current = 3
    lines = (
        step_1(run, store, sealed=sealed),
        step_2(run, store),
        step_3(run, store),
        step_4(run, store, sealed=sealed),
    )
    items = "".join(
        f'<li data-trail-step="{n}"{" aria-current=step" if n == current else ""}><span class="trail-num">{n}</span> '
        f'<span class="trail-txt"><span class="trail-name">{escape(name)}</span> '
        f'<span class="trail-line">{escape(fixed)}</span> <span class="trail-status">{line}</span>'
        "</span></li>"
        for n, (name, fixed, line) in enumerate(zip(STEPS, LINES, lines, strict=True), start=1)
    )
    return f'<nav class="trail" data-section="trail" aria-label="This run, in four steps"><ol>{items}</ol></nav>'


def insert(page: str, drawn: str) -> str:
    """`page` with the trail under its run head, or under its crumbs where it has none; as it was where it has
    neither (a page that names no run in its head)."""
    import re

    from onetrace_console.sealed import _element

    #: A compact head: the trail straight under its title block, before its "About this run's record".
    about = re.search(r'<section data-section="run-head".*?(<details class="about-record")', page, re.S)
    if about:
        return page[: about.start(1)] + drawn + page[about.start(1) :]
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
