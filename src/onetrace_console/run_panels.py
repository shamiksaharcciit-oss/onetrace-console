"""What onetrace 0.5 records about a run, on its page and its steps' pages: the gated steps and their
decisions (`onedoor_panel`), the span context (`trace_panel`), and steps and runs inside steps
(`nesting_view`); and what onetrace 0.7's zero-configuration recording holds about it (`auto_panel`). Each section is spliced into the viewer's run page before it is sealed, as the
console's other blocks are; a run that records none of these gets no new section.

The decisions, the span context and the nesting are read from the record's contents, so on a run
whose records contradict themselves they go to "Proof" with the steps (`views.RUN_READ_FROM`). The
verifier's own decision rows are a check, not the record's contents: they stay on "What changed".
"""

from __future__ import annotations

from onetrace_console import auto_panel, expectations, model_call, nesting_view, onedoor_panel, span_tree, trace_panel
from onetrace_console.bounded_json import load_json_bounded

#: The viewer's section the new ones are placed before, on every run page.
BEFORE = '<section data-section="reproduce"'


def manifest_of(run, store) -> dict:
    from onetrace_console.stage_pages import _files, _read

    raw = _read(_files(run, store), store, "MANIFEST.json")
    try:
        m = load_json_bounded(raw.decode("utf-8"), "MANIFEST.json") if raw else {}
    except (ValueError, UnicodeDecodeError, RecursionError):
        return {}
    return m if isinstance(m, dict) else {}


def held_runs(store, up: str = "../") -> dict[str, str]:
    """{run id: the href of its page from a run's page} for each run the console holds."""
    return {r.run_id: f"{up}{r.key}/case.html" for r in store.runs() if r.run_id}


def sections(run, store) -> str:
    """The run page's new sections, in order: gated steps and the verifier's decision rows; the span
    context; steps inside steps. Empty for a run with none of them."""
    from onetrace_console.frame import rendering_public, tracing_link
    from onetrace_console.home import _envelope
    from onetrace_console.stage_pages import _steps

    manifest, steps = manifest_of(run, store), _steps(run, store)
    gated = onedoor_panel.run_section(manifest, steps)
    rows = ""
    if gated:
        #: The decisions themselves, then the verifier's rows about them in a section of their own.
        rows = (
            f'<section data-section="onedoor-rows" class="onedoor"><h2>{onedoor_panel.ROWS_HEADING}</h2>'
            f"{onedoor_panel.rows_block(onedoor_panel.decision_rows(_envelope(run, store)))}</section>"
        )
    held = held_runs(store)
    #: A zero-configuration run's hooks, boundaries and gaps (onetrace-auto, format 0.4), read from the
    #: manifest and every receipt, the close receipt's too, with the verifier's `auto:` rows.
    from onetrace_console.stage_pages import _receipts

    auto = auto_panel.run_section(manifest, [r["receipt"] for r in _receipts(run, store)], _envelope(run, store))
    #: Each step's declared expectations, with the verifier's row for each (onetrace 0.7).
    expected = expectations.run_section([s["receipt"] for s in steps], _envelope(run, store))
    #: And those declared after the run, from a file the person names: apart, and labelled so.
    from onetrace_console import expectations_after

    expected += expectations_after.section(run, store, public=rendering_public())
    #: Each agent's run as a step (format 0.8): the tree its receipts state, with the verifier's row for each.
    from onetrace_console import agent_runs

    agents = agent_runs.run_section(steps, expectations.rows_of(_envelope(run, store)))
    return (
        auto
        + expected
        + agents
        + nesting_view.parent_section(manifest, held)
        + gated
        + rows
        + trace_panel.run_section(manifest, steps, tracing_link(), public=rendering_public())
        + span_tree.run_section(span_tree.for_run(run, store), [s["receipt"] for s in steps])
        + nesting_view.run_section(steps, held)
    )


def with_sections(case_html: str, run, store) -> str:
    """The case page with the new sections before the viewer's "What could be re-checked". Refused,
    as the console's other blocks are, when that section is not there."""
    added = sections(run, store)
    if not added:
        return case_html
    at = case_html.find(BEFORE)
    if at < 0:
        raise ValueError(
            "cannot place the run's decisions, span context or nesting: the case page "
            'has no "What could be re-checked" section'
        )
    return case_html[:at] + added + case_html[at:]


def step_blocks(
    manifest: dict,
    receipt: dict,
    run_has_spans: bool,
    held: dict[str, str],
    receipt_file: str = "",
    read_file=None,
    same_files=None,
    spans=None,
    searched=None,
    kinds=None,
) -> str:
    """One step's page: its decisions, its span ids (or "ran outside any span", where the run has a
    span context) and the app's spans joined to it (`spans`: the run's trace file read, `span_tree`),
    its children and nested runs, and its model-call records (`read_file(path)`: the run's stored
    bytes at a path, or None; `same_files(value)`: the other runs whose records name the same model
    files; `searched`: the inputs a decoded word is searched for in, `token_text`)."""
    from onetrace_console.frame import tracing_link
    from onetrace_console.words import escape

    name = nesting_view._name(receipt)
    out = onedoor_panel.step_block(name, receipt, name in onedoor_panel.gated_stages(manifest))
    if out:
        out = f'<section data-section="onedoor" class="onedoor">{out}</section>'
    t = trace_panel.trace_of(receipt)
    if t is not None:
        link = trace_panel.link(tracing_link(), t["trace_id"], t["span_id"])
        out += (
            f'<section data-section="span-context" class="span-context"><p class="reported">'
            f'{escape(trace_panel.SPAN_LEAD)}</p><ul class="plain">'
            + trace_panel._id("trace id", t["trace_id"], link)
            + trace_panel._id("span id", t["span_id"], "")
            + "</ul></section>"
        )
    elif run_has_spans:
        out += (
            f'<section data-section="span-context" class="span-context"><p>This step '
            f"{escape(trace_panel.OUTSIDE)}.</p></section>"
        )
    if read_file is not None:
        out += span_tree.step_section(spans, receipt, receipt_file, read_file)
    nest = nesting_view.run_section([{"receipt": receipt}], held)
    calls = (
        model_call.step_section(receipt, receipt_file, read_file, same_files, searched) if read_file is not None else ""
    )
    #: Format 0.5's kind, agent and tool-call record (`step_kinds`): `kinds` is (rows, run agent, node pages, run key,
    #: (runs held by id, store)).
    from onetrace_console import step_kinds

    #: Each section carries onetrace-verify's own lines on what its members do not show (`verifier_notes`), from the
    #: run's stored check: `kinds[5]`.
    from onetrace_console.verifier_notes import within

    notes = kinds[5] if kinds is not None and len(kinds) > 5 else {}
    kind = (
        within(step_kinds.step_section(receipt, receipt_file, *kinds[:3]), notes, "kinds") if kinds is not None else ""
    )
    #: Hermes Agent's approvals and waits, in words (`hermes_steps`): `kinds[6]` is the run's steps, for the tool call
    #: an approval gated.
    from onetrace_console import hermes_steps

    if kinds is not None:
        kind += hermes_steps.section(receipt, kinds[6] if len(kinds) > 6 else [])
    #: Format 0.5's messages between agents (`agent_messages`): what the step sent and took in.
    from onetrace_console import agent_messages

    if kinds is not None:
        kind += within(
            agent_messages.step_section(receipt, receipt_file, kinds[0], kinds[2], read_file), notes, "messages"
        )
    #: The step's effect label (`effect_label`): read, write or unknown, and its basis, as recorded.
    from onetrace_console import effect_label

    if kinds is not None:
        kind += effect_label.step_section(receipt, receipt_file, kinds[0])
    #: Format 0.5's store state (`store_state`): what the step read from and wrote to a store.
    from onetrace_console import store_state

    if kinds is not None:
        #: The verifier's list goes inside the section, folded once with nothing beside it (`store_state._non_claims`).
        kind += store_state.step_section(receipt, receipt_file, kinds[0], read_file, kinds[3], notes)
    #: Format 0.5's calls to other services (`service_link`): `kinds[4]` is (the runs held by id, the store).
    from onetrace_console import service_link

    if kinds is not None:
        kind += within(service_link.calls_section(receipt, kinds[0], kinds[4][0], kinds[3], kinds[4][1]), notes, "link")
    #: Format 0.5's tokens and cost (`usage`): each model-call record's, as recorded.
    from onetrace_console import usage

    if kinds is not None:
        kind += within(usage.step_section(receipt, receipt_file, kinds[0], read_file), notes, "usage")
    return kind + out + nest + calls
