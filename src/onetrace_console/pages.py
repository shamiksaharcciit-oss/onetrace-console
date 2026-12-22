"""The two pages, rendered by the viewer.

The Execution page is one run's detail, **reusing the viewer's rendering**. Nothing
in this module renders HTML. It materialises a stored run, reads its record, hands the
stored check report to `viewer.model.build_model`, and calls the viewer's own renderers.
If a sentence appears on a console page, the viewer put it there and some decision worded it.

That is the whole point of depending on the viewer package rather than copying it: there is
one renderer for the free file and the hosted console, so a reader who has seen one has
seen the other, and a decision about wording lands in both at once.

WHAT THE PAGES READ
-------------------
The **stored** report, never a fresh check. A page is a view of what was checked when the
run was received; re-checking on render would make the page a different claim every time it
was opened, and would be a check button that the reader did not press (the console has no
button the reader *could* press to check, and this would be worse).
"""

from __future__ import annotations

import re
import sys
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path

from onetrace_console import __version__, chips, more_of, run_href
from onetrace_console.bounded_json import load_json_bounded
from onetrace_console.checks import COULD_NOT_CHECK, REPEAT_COMMAND
from onetrace_console.preview import label
from onetrace_console.store import Store, StoredRun

#: The generator string the footer carries. The viewer's own default names the viewer; a
#: page produced here says so, because "which program wrote this file" is exactly the kind
#: of generation-time metadata the footer is for.
#: The one product name and version every footer gives.
GENERATOR = f"onetrace-console {__version__}"

ANSWER = "answer.html"
CASE = "case.html"
#: The run page's "Proof" view (`views`).
RUN_PROOF = "proof.html"
EXECUTIONS = "executions.html"
#: A run's authorization page, rendered by this console beside the two
#: viewer pages. See `onetrace_console.authorization`.
from onetrace_console.authorization import AUTHORIZATION  # noqa: E402


class PageError(RuntimeError):
    """A page cannot be rendered honestly. Never a blank page and never a guess."""


@dataclass(frozen=True, slots=True)
class RenderedExecution:
    """One run's pages, and the verdict the page was built from."""

    run: StoredRun
    pages: dict[str, str]
    verdict: str
    repeat_command: str


def _envelope(run: StoredRun, store: Store, *, required: bool = True) -> dict | None:
    """The stored check report, or None for a run the check runner has not reached.

    **Required on a detail page, optional in a list**, and the difference is not a
    convenience. A detail page claims to show one run's check, so rendering one with no
    report would be a page that looks checked; it refuses instead.

    A LIST must be able to hold a run nobody has checked yet, because "runs not checked" is
    one of the counts Home shows, and a list that refused to contain them would make that
    count unopenable. `build_model` takes `envelope=None` and the viewer renders its own
    fixed sentences of absence for it -- so the honest rendering already exists and is the
    viewer's, not a blank invented here.
    """
    if not run.check_report:
        if required:
            raise PageError(
                f"run {run.run_id} has no stored check report, so there is nothing for a "
                f"page to show. The check runner runs at ingest; a run without a report is "
                f"a run this console has not checked, and it says so rather than rendering "
                f"a page that looks checked."
            )
        return None
    return load_json_bounded(store.get(run.check_report).decode("utf-8"), "the check report")


def _checker(envelope: dict | None) -> str | None:
    """The check that ran, as "Ran as approved" names it where it has no plan row: the one the stored report names."""
    from onetrace_console.checks import checked_by

    return checked_by(envelope)


#: The verifier's options that name a file of the reader's: shown by the file's name alone.
EVIDENCE_OPTIONS = ("--trust", "--tsa-cert", "--tsa-root", "--decisions", "--permit-issuers", "--nested-run")


def shown_command(command: tuple[str, ...]) -> tuple[str, ...]:
    """`command` as a page shows it: each evidence option's file by its name alone, whichever
    system's separators the path was written with. Everything else as it ran."""
    import re

    out = list(command)
    for i, arg in enumerate(out[:-1]):
        if arg in EVIDENCE_OPTIONS:
            out[i + 1] = re.split(r"[\\/]", out[i + 1])[-1] or out[i + 1]
    return tuple(out)


def _model(run: StoredRun, store: Store, generated_at: str, folder: Path, *, require_report: bool = True):
    from onetrace_console import decision_limit
    from onetrace_console.checks import materialise
    from onetrace_console.viewer.model import build_model
    from onetrace_console.viewer.record import read_record

    materialise(run, store, folder)
    #: `own_check=True`: the stored report is this console's own run of the pinned verifier
    #: over the stored bundle, made at ingest by `checks.run_and_record` -- the only writer of
    #: a run's `check_report` (tests/test_own_check.py).
    from dataclasses import replace

    #: The run's own record offered for download where a page shortens its words.
    from onetrace_console.words import record_href

    envelope = _envelope(run, store, required=require_report)
    record = read_record(folder)
    model = replace(
        build_model(
            record,
            envelope,
            generated_at,
            own_check=True,
            checker=_checker(envelope),
            decision_export=decision_limit.export_rows(store, run.key),
        ),
        record_href=record_href(run),
    )
    #: "Repeat the check" names each evidence file by its name alone, as the receipt page's
    #: command does: the stored report keeps the command as it ran, with the path on this
    #: console's machine, which says nothing a reader can use and shows how the machine is laid out.
    model = replace(model, report_command=shown_command(model.report_command))
    #: The authorization rung: the run's `decisions:` rows where it declares a gated step or cites a
    #: decision, and this console's own plain words where it does neither.
    rung = authorization_rung(run, store, receipts=[s.data for s in record.receipts])
    model = replace(
        model,
        ladder=tuple(
            replace(r, state=rung[0], state_key=rung[1], evidence=rung[2]) if r.key == "authorized" else r
            for r in model.ladder
        ),
    )
    return _with_marks(model, run, store)


#: The authorization rung's states: (the rung's slug, its words' key) by the combined result of the
#: verifier's `decisions:` rows. Any FAIL is No; all PASS is Yes; otherwise couldn't check.
AUTHORIZED_STATES = {
    "PASS": ("yes", "rung.state.yes"),
    "FAIL": ("no", "rung.state.no"),
    "NOT-RUN": ("couldnt-check", "rung.state.couldnt_check"),
}


def declares_authorization(run: StoredRun, store: Store) -> bool:
    """The run declares a gated step in its manifest, or one of its receipts cites a decision."""
    from onetrace_console import onedoor_panel
    from onetrace_console.run_panels import manifest_of
    from onetrace_console.stage_pages import _steps

    if onedoor_panel.gated_stages(manifest_of(run, store)):
        return True
    return any(onedoor_panel.decisions(s["receipt"]) is not None for s in _steps(run, store))


def authorization_rung(run: StoredRun, store: Store, receipts: list[dict] | None = None) -> tuple:
    """(state, state key, evidence) of "Action authorized, effect confirmed". Where the run declares a
    gated step or cites a decision: the combined result of onetrace-verify's `decisions:` rows, worded
    as the verifier words them, each row that is not PASS named. Elsewhere: no records, in this
    console's words."""
    from onetrace_console import onedoor_panel
    from onetrace_console.viewer.model import Text
    from onetrace_console.words import NO_AUTHORIZATION

    if not declares_authorization(run, store):
        return "no-records", "rung.state.no_records", ((Text(NO_AUTHORIZATION),),)
    envelope = _envelope(run, store, required=False)
    rows = onedoor_panel.decision_rows(envelope)
    if receipts is not None:
        #: The export row onetrace-verify 0.11 can't check (non-ASCII decision rows): not checked, never a No; only for
        #: a check a verifier below 0.12 made.
        from onetrace_console import decision_limit
        from onetrace_console.checks import checked_by

        rows = decision_limit.reread_rows(
            rows, receipts, decision_limit.export_rows(store, run.key), checked_by(envelope)
        )
    if not rows:
        return ("couldnt-check", "rung.state.couldnt_check", ((Text(AUTHORIZED_NO_ROWS),),))
    results = [str(r.get("result", "")) for r in rows]
    combined = "FAIL" if "FAIL" in results else "PASS" if all(x == "PASS" for x in results) else "NOT-RUN"
    counts = ", ".join(f"{results.count(x)} {x}" for x in ("PASS", "FAIL", "NOT-RUN") if x in results)
    lines: list[tuple[Text, ...]] = [(Text(AUTHORIZED_ROWS), Text(counts, "check"))]
    #: Each row not PASS quoted whole, its result and its name in one quotation.
    for r in rows:
        if r.get("result") != "PASS":
            lines.append((Text(f"{r.get('result')} {r.get('name', '')}", "check"),))
    state, key = AUTHORIZED_STATES[combined]
    return state, key, tuple(lines)


def _authorization_inputs(run: StoredRun, store: Store) -> dict:
    """What the Authorization page reads of a run: its manifest, its steps, and the verifier's
    `decisions:` rows from its stored check."""
    from onetrace_console import confirmations, onedoor_panel
    from onetrace_console.info_mark import rows_of
    from onetrace_console.run_panels import manifest_of
    from onetrace_console.stage_pages import _steps

    envelope = _envelope(run, store, required=False)
    steps = _steps(run, store)
    return {
        "manifest": manifest_of(run, store),
        "steps": steps,
        "rows": onedoor_panel.decision_rows(envelope),
        #: The recipient's confirmations (format 0.5's section J), with the verifier's own rows on them.
        "confirmations": confirmations.section(steps, rows_of(envelope)),
    }


GATED_STEPS_ID = "gated-steps"


def with_gated_steps_link(page: str) -> str:
    """`page` with the authorization rung's row ending in a link to the run's Gated steps section,
    where the page holds that section; unchanged elsewhere."""
    import re as _re

    if f'id="{GATED_STEPS_ID}"' not in page:
        return page
    row = _re.search(r'(<tr data-rung="authorized" data-state="[^"]*">.*?)(</td></tr>)', page, _re.S)
    if row is None:
        return page
    from onetrace_console.onedoor_panel import HEADING
    from onetrace_console.words import escape

    link = f' <a href="#{GATED_STEPS_ID}" data-link="gated-steps">{escape(HEADING)}</a>'
    return page[: row.end(1)] + link + page[row.end(1) :]


#: The rung's words where the run declares a gated step or cites a decision.
AUTHORIZED_ROWS = "onetrace-verify's decisions rows, as the Gated steps section lists them: "
AUTHORIZED_NO_ROWS = "The run declares a gated step or cites a decision, and its check holds no decision rows."


def _rung_of(model, key: str):
    """The model's ladder rung `key`: exactly one."""
    (rung,) = [r for r in model.ladder if r.key == key]
    return rung


def from_the_record(run: StoredRun, store: Store):
    """The order a page takes the comparisons of `run` in when it names one: read from the record, never from when a
    comparison was made (`ran_at`, to the second, and a tie to a key that hashes the runs' timestamps would let two
    builds of one store name different runs). By the runs' own recorded starts: the other run that started nearest
    before this one first, then those after it, nearest first, then those whose record gives no start; each tie to
    the other run's id, then to the comparison's key (two comparisons of the same two runs name the same run)."""
    from onetrace_console.overview import ran_at
    from onetrace_console.render import _held
    from onetrace_console.words import _instant

    mine = _instant(ran_at(run))
    starts: dict[str, tuple] = {}

    def start(key: str) -> tuple:
        if key not in starts:
            other = _held(store, key)
            starts[key] = (_instant(ran_at(other)), other.run_id) if other is not None else (None, key)
        return starts[key]

    def place(c) -> tuple:
        when, other_id = start(c.run_b if c.run_a == run.key else c.run_a)
        if mine is None or when is None:
            return (2, 0.0, other_id, c.key)
        gap = (mine - when).total_seconds()
        return (0, gap, other_id, c.key) if gap >= 0 else (1, -gap, other_id, c.key)

    return place


def latest_as_candidate(run: StoredRun, store: Store):
    """The stored comparison in which `run` is the candidate that its pages are marked from, chosen from the record
    (`from_the_record`): against the baseline that started nearest before it. A comparison in which the run is the
    baseline never counts. None where there is none."""
    mine = [c for c in store.comparisons() if c.run_b == run.key]
    return min(mine, key=from_the_record(run, store)) if mine else None


def _strict_diff_report(comparison, store: Store):
    """That comparison's `diff` report, through the viewer's strict reader (two_run_dag=True), or
    None where there is none or it does not pass."""
    from onetrace_console.compare import DIFF
    from onetrace_console.records import unchecked_sides
    from onetrace_console.store import create_exclusively
    from onetrace_console.viewer.verbs import TwoRun, TwoRunDag, read_report

    run = comparison.verb(DIFF)
    if run is None or run.note or not any(n == "diff.json" for n, _ in run.reports):
        return None
    #: A side that couldn't be checked: nothing the SDK's diff says of the pair is read.
    if unchecked_sides(comparison, store):
        return None
    with tempfile.TemporaryDirectory(prefix="onetrace-marks-") as tmp:
        folder = Path(tmp)
        try:
            for name, key in run.reports:
                (folder / name).parent.mkdir(parents=True, exist_ok=True)
                create_exclusively(folder / name, store.get(key), named=name)
            report = read_report(folder, two_run_dag=True)
        except Exception:  # noqa: BLE001 - said on the page as "could not be read"
            return None
    return report if isinstance(report, (TwoRun, TwoRunDag)) and report.verb == DIFF else None


#: A node's fact lines, from the record: its output files, or, for a stage retried after a failed
#: attempt, its attempts (the store's retry rule, `ingest.delivered_and_retries`).
NODE_OUTPUTS = ("{n} output file", "{n} output files")
NODE_ATTEMPTS = "{n} attempts"
#: A step with steps inside it (onetrace 0.5's `children`), on its box.
NODE_INSIDE = ("{n} step inside", "{n} steps inside")


def _with_node_facts(model):
    """Each graph node's lines on the run page: one fact taken from the record -- the step's
    output files, or "N attempts" for a stage retried after a failed attempt -- and its chip: the
    comparison's verdict where the page is marked from one, otherwise what the check found for
    the step, in the step table's own words. The boxes draw three lines, so a comparison's quoted
    setting keeps its place."""
    import re as _re
    from collections import Counter
    from html import unescape

    from onetrace_console.viewer.page import _line

    steps = {s.index: s for s in model.steps}
    #: The reason every step shares, said once above the step table and not in each row (`viewer.page._is_shared`).
    from onetrace_console.viewer.page import _is_shared

    every = bool(model.steps) and all(any(_is_shared(x) for x in s.check) for s in model.steps)
    order = sorted(model.graph_nodes, key=lambda n: n.index)
    failed: set[str] = set()
    retried: set[str] = set()
    for n in order:
        if n.name in failed:
            retried.add(n.name)
        if n.failed:
            failed.add(n.name)
    attempts = Counter(n.name for n in order)
    nodes = []
    for n in model.graph_nodes:
        step = steps.get(str(n.index))
        if step is None:
            nodes.append(n)
            continue
        if n.name in retried:
            fact = NODE_ATTEMPTS.format(n=attempts[n.name])
        else:
            count = len(step.outputs) + step.outputs_more
            fact = NODE_OUTPUTS[count != 1].format(n=count)
        #: The step's check as its row in the step table says it (`viewer.page._render_case`): every line, but the
        #: reason every step shares, which the table says once above it. A step that holds and has a row the check
        #: could not run says both, never the first alone.
        shown = [c for c in step.check if not (every and _is_shared(c))]
        check = " ".join(unescape(_re.sub(r"<[^>]+>", " ", " ".join(_line(c) for c in shown))).split())
        tags = (n.tags + (fact,)) if n.tags else ((fact, check) if check else (fact,))
        #: A step with steps inside it says how many, after the record's fact (a box's first line
        #: after its chip); its box opens its step's page, which lists them (onetrace 0.5's `children`).
        try:
            kids = load_json_bounded(step.raw, "a receipt", "show").get("children")
        except (ValueError, AttributeError, RecursionError):
            kids = None
        if isinstance(kids, list) and kids:
            at = tags.index(fact) + 1
            tags = (tags[:at] + (NODE_INSIDE[len(kids) != 1].format(n=len(kids)),) + tags[at:])[:3]
        nodes.append(replace(n, tags=tags))
    return replace(model, graph_nodes=tuple(nodes), graph_tag_lines=3)


def _with_marks(model, run: StoredRun, store: Store):
    """The run page's graph marked from `latest_as_candidate`. Each node
    carries the verdict in the compare page's words and the SDK's own annotations, every first
    difference marked; the line above the graph names the comparison. With no comparison the
    model is returned untouched, so the page is the page it always was."""
    from onetrace_console.render import _RESULT_WORDS
    from onetrace_console.viewer.verbs import TwoRunDag

    comparison = latest_as_candidate(run, store)
    if comparison is None:
        return model
    try:
        baseline = store.get_run(comparison.run_a)
    except Exception:  # noqa: BLE001 - named by its key instead
        baseline = None
    name = baseline.run_id if baseline is not None else comparison.run_a[:12]
    href = f"../../diff/{comparison.key}.html"
    report = _strict_diff_report(comparison, store)
    from onetrace_console.viewer.model import _framed

    if report is None:
        from onetrace_console.records import UNCHECKED_MARKS, unchecked_sides
        from onetrace_console.viewer.model import VerbSaid, line

        unchecked = unchecked_sides(comparison, store)
        #: The console's own words where a side couldn't be checked, never set as the verb's.
        changed = (
            _framed("comparison.could_not_check", "reason", "the comparison's report could not be read")
            if not unchecked
            else VerbSaid(
                line(
                    "comparison.could_not_check",
                    reason=(UNCHECKED_MARKS.format(name=unchecked[0][1].run_id, role=unchecked[0][0]), "page"),
                )
            )
        )
        return replace(model, graph_source=(name, comparison.ran_at, href, False), changed=(changed,))
    #: A graph-shaped report names each node by its id; a linear one by its position, which is
    #: the step's emission index in the candidate.
    by = {r.node: r for r in report.ladder} if isinstance(report, TwoRunDag) else {r.index: r for r in report.ladder}
    nodes = []
    for node in model.graph_nodes:
        row = by.get(node.node_id if isinstance(report, TwoRunDag) else str(node.index))
        if row is None:
            nodes.append(node)
            continue
        notes = tuple(getattr(row, "annotations", ()) or ())
        nodes.append(
            replace(
                node,
                tags=(_RESULT_WORDS.get(row.verdict, row.verdict),),
                quoted=notes,
                mark="first" if row.verdict == "FIRST DIFFERENCE" else "",
            )
        )
    #: "Where it changed" reads the comparison the graph reads, so the two cannot disagree.
    return replace(
        model,
        graph_nodes=tuple(nodes),
        changed=_changed_from(report),
        graph_source=(name, comparison.ran_at, href, True),
    )


def _changed_from(report) -> tuple:
    """What "Where it changed" says from the comparison the graph reads, in the viewer's own table
    sentences. The viewer words a linear report itself; a graph-shaped one (`TwoRunDag`) it does
    not, so it is said here the same way: "It changed — here is the step where.", with each
    first-difference node quoted from the report."""
    from onetrace_console.viewer.model import Detail, Text, VerbSaid, _framed, changed_said, line
    from onetrace_console.viewer.verbs import TwoRunDag

    if not isinstance(report, TwoRunDag):
        return changed_said(report)
    if report.envelope == "identical":
        return (VerbSaid(line("diff.pass")),)
    if report.envelope == "diverged" and report.first_difference_frontier:
        return (
            VerbSaid(
                line("localize.located"),
                tuple(Detail("field.where", Text(node, "check")) for node in report.first_difference_frontier),
            ),
        )
    frames = {
        "not comparable": "comparison.not_comparable",
        "refused": "comparison.refused",
        "could not check": "comparison.could_not_check",
    }
    return (_framed(frames.get(report.envelope, "comparison.could_not_check"), "reason", report.reason),)


def topology_note_block(case_html: str, run: StoredRun) -> str:
    """The run's one-line topology note, inside the viewer's "What was checked and what was not"
    section, where a check that did not happen belongs. Nothing where there is no note."""
    if not run.topology_note:
        return case_html
    from onetrace_console.words import escape

    section = re.search(r'<section data-section="checked"><h2>[^<]*</h2>', case_html)
    if section is None:
        raise ValueError(
            'cannot show the run\'s topology note: the case page has no "What was checked" section to place it in'
        )
    note = f'<p data-section="topology-note">{escape(run.topology_note)}</p>'
    return case_html[: section.end()] + note + case_html[section.end() :]


def refusal(e: Exception, *, log: bool = True) -> tuple[str, bool]:
    """(what a page says, whether it is the viewer's own refusal). A refusal the viewer made is
    its own words; anything else is named by its type, never as the viewer's, with the traceback in the operator's log where `log` -- once, on the run's own
    page, not again on every list that holds it."""
    from onetrace_console.viewer.record import RecordError

    if isinstance(e, RecordError):
        return str(e), True
    if log:
        import traceback

        traceback.print_exception(e, file=sys.stderr)
    return f"{type(e).__name__}: {e}", False


def _memory_page(run: StoredRun, store: Store, generated_at: str, label) -> dict[str, str]:
    """{memory.html: page} where the run's record holds store reads or writes; {} otherwise (`memory_view`)."""
    from onetrace_console import memory_view

    page = memory_view.render_memory(run, store, generated_at=generated_at, links=memory_view.links(run, store))
    return {memory_view.PAGE: label(page, [run])} if page is not None else {}


#: The run's comparisons on its unsealed page: a card each, newest first (`finding_card`).
COMPARISONS_HEADING = "Comparisons of this run"
NO_COMPARISON = "No stored comparison of this run"


#: Where the comparison the page picks is drawn at its head (`investigate.lead_pair`), its place in the list says so.
PICKED_ABOVE = "Its card heads this page."


def _comparisons_of(run: StoredRun, store: Store, picked=None) -> str:
    from onetrace_console import finding_card
    from onetrace_console.render import _newest_first
    from onetrace_console.words import escape, named

    #: Newest first, as the Comparisons list orders them; the picked one's card is drawn once, at the page's head.
    every = sorted((c for c in store.comparisons() if run.key in (c.run_a, c.run_b)), key=_newest_first)
    cards = "".join(
        (
            f'<p data-section="picked-above"><a href="../../diff/{escape(c.key, quote=True)}.html">'
            f"{escape(finding_card.COMPARED_WITH)} "
            f'<span class="mono" data-words="record">{named(_run_name(c.run_a, store))}</span></a>. '
            f'<a href="#lead-pair">{escape(PICKED_ABOVE)}</a></p>'
        )
        if picked is not None and c.key == picked.key
        else finding_card.render(c, store, on_page=False, up="../../")
        for c in every
    )
    return (
        f'<section id="comparisons" data-section="comparisons"><h2>{escape(COMPARISONS_HEADING)}</h2>'
        + (cards or f'<p data-section="none">{escape(NO_COMPARISON)}</p>')
        + "</section>"
    )


def _baseline_picker(run: StoredRun, store: Store) -> str:
    """The run's baseline picker (`baseline_picker`), on its unsealed page only."""
    from onetrace_console import baseline_picker
    from onetrace_console.frame import rendering_public

    return baseline_picker.section(run, store, public=rendering_public())


def _run_name(key: str, store: Store) -> str:
    other = store.get_run(key)
    return other.run_id if other is not None else key[:12]


def _compared_page(run: StoredRun, store: Store, generated_at: str, *drawn: str) -> str:
    """The run's unsealed page (`sealed.COMPARED`): what its sealed pages fixed at sealing, as drawn now."""
    from onetrace_console import sealed
    from onetrace_console.render import _document
    from onetrace_console.stage_pages import _crumbs
    from onetrace_console.words import escape, generated_footer

    #: As the receipt's crumbs name the run (`stage_pages._crumbs`), its record offered where the name is shortened.
    crumbs = _crumbs(run, store).replace("/ Inputs &amp; outputs</p>", f"/ {escape(sealed.COMPARED_TITLE)}</p>")
    from onetrace_console.viewer.model import NAME_CAP
    from onetrace_console.words import named, record_href

    #: A run id the crumbs shorten is named whole in its record, offered for download (`words.named`).
    whole = (
        f'<p data-section="run-named">{named(run.run_id, record_href(run))}</p>' if len(run.run_id) > NAME_CAP else ""
    )
    from onetrace_console import ai_card, check_again, full_record, investigate, next_bar, run_strip, step_panel
    from onetrace_console.frame import rendering_public

    #: Under the trail: the run, what it is compared with, the picked comparison's card and how the run was stopped.
    picked = investigate.picked(run, store)
    body = (
        '<div class="cp" data-view="compared">'
        + crumbs
        + whole
        + investigate.head(run, store, picked)
        + investigate.lead_pair(run, store, picked).replace(
            'class="lead-pair" data-section="lead-pair"', 'class="lead-pair" id="lead-pair" data-section="lead-pair"', 1
        )
        + run_strip.html(run, store, picked)
        + step_panel.html(run, store, picked)
        #: The AI reading card, apart from the record: whether Explain is set up, and on a local console its way.
        + ai_card.html(store, public=rendering_public(), comparison=picked)
        + next_bar.html(run, store, picked)
        #: Under the Next bar, what the screen doesn't draw, kept whole in one fold (`full_record`).
        + full_record.compared(
            sealed.compared_body(*drawn),
            _baseline_picker(run, store)
            + _comparisons_of(run, store, picked)
            #: The run's checks: the newest, every earlier one kept, and on a local console the press (`check_again`).
            + check_again.section(run, store, public=rendering_public()),
        )
    )

    #: The title names the run within the cap the page's own words keep (`words.named`).
    title = f"{sealed.COMPARED_TITLE} · {run.run_id[:NAME_CAP]}"
    return _document(title, body + next_bar.limit() + generated_footer(generated_at) + "</div>")


def render_execution(run: StoredRun, store: Store, *, generated_at: str) -> RenderedExecution:
    """One run's detail pages: the answer and the case, sealed as the viewer seals them."""
    from onetrace_console import authorization_list
    from onetrace_console.authorization import authorization_link, render_authorization
    from onetrace_console.run_head import AUTH_FACTS
    from onetrace_console.viewer import fingerprint
    from onetrace_console.viewer.page import render_answer, render_case

    try:
        auth = authorization_list.facts(run, store)
    except Exception:  # noqa: BLE001 - a record that can't be read has no tab here; its page says why
        auth = None

    def drawn(folder: Path) -> dict[str, str]:
        token = AUTH_FACTS.set(auth)
        try:
            return _drawn(folder)
        finally:
            AUTH_FACTS.reset(token)

    def _drawn(folder: Path) -> dict[str, str]:
        model = _model(run, store, generated_at, folder)
        #: In the console's frame a graph node opens its stage page,
        #: a sibling file; the free file keeps the viewer's in-page `#step-N`.
        from onetrace_console.chain_page import PAGE as CHAIN
        from onetrace_console.chain_page import render_chain
        from onetrace_console.frame import _RENDERING
        from onetrace_console.receipt_page import RECEIPT, receipt_link, render_receipt
        from onetrace_console.stage_pages import render_stage_pages, stage_page
        from onetrace_console.timing_page import PAGE as TIMING
        from onetrace_console.timing_page import render_timing

        if _RENDERING.get() is not None:
            model = replace(
                model,
                graph_nodes=tuple(
                    replace(n, href=stage_page(n.href[len("#step-") :])) if n.href.startswith("#step-") else n
                    for n in model.graph_nodes
                ),
                #: A line wraps at four boxes a row, as the comparison's does, read row by row.
                graph_wrap=4,
            )
            model = _with_node_facts(model)
            #: Each model-call record among a step's outputs links to its section on the step's page.
            from onetrace_console import model_call
            from onetrace_console.stage_pages import _steps

            paged = {s["index"] for s in _steps(run, store) if s["index"].isdigit()}
            model = replace(model, steps=model_call.linked_steps(model.steps, paged))
        #: Labelled BEFORE sealing, so the fingerprint covers the label. Sealing first and
        #: splicing after would leave a page whose own seal did not describe it.
        from onetrace_console.incident_pages import incidents_block
        from onetrace_console.incidents import derive

        every = derive(store)
        raised = tuple(i for i in every if i.subject == run.key)

        #: Labelled and given its incidents BEFORE sealing, so the fingerprint covers both --
        #: and the case page its link to the authorization page, for the same reason. The
        #: console's frame is filled last before the seal, for the same reason again.
        from onetrace_console.frame import fill_sealed, sealed_framing

        with sealed_framing():
            answer = render_answer(model, ANSWER, sibling=CASE)
            case = render_case(model, CASE, sibling=ANSWER)
        #: The run's head, in place of the viewer's header, before the seal so the fingerprint
        #: covers it.
        #: Format 0.5's kinds and agents: each step's line in the table of steps (`step_kinds`).
        from onetrace_console import step_kinds
        from onetrace_console.run_head import run_head, with_head

        k_steps, k_rows, k_agent, _ = step_kinds.context(run, store)
        case = step_kinds.with_step_lines(case, k_steps, k_rows, k_agent)
        first = next((s.index for s in model.steps if s.index.isdigit()), "")
        case = with_head(
            case, run_head(run, store, model, receipt=RECEIPT, stage_page=stage_page(first) if first else "")
        )
        #: F5: the answer page and the authorization page carry the same head, their tabs to the
        #: run page's views; the authorization page keeps its own heading, so its run is the
        #: head's title line, not a second h1.
        answer = with_head(
            answer,
            run_head(run, store, model, receipt=RECEIPT, page=CASE, stage_page=stage_page(first) if first else ""),
            anchors=False,
        )
        authorization_head = run_head(
            run,
            store,
            model,
            receipt=RECEIPT,
            page=CASE,
            stage_page=stage_page(first) if first else "",
            title_tag="p",
            rungs=False,
        )
        #: The run page as its two views, split before the seal so each view's fingerprint covers
        #: that view: "What changed" at the page's address, "Proof" its sibling.
        from onetrace_console import views

        #: onetrace 0.5's records, where the run holds them: gated steps and their decisions, the
        #: span context, steps inside steps (`run_panels`), before the seal like every block here.
        from onetrace_console.run_panels import with_sections

        whole = receipt_link(
            authorization_link(
                incidents_block(
                    topology_note_block(with_sections(label(case, [run]), run, store), run),
                    raised,
                    len(every),
                    store,
                    up="../../",
                )
            )
        )
        #: A mark beside each count of checks, its note read from the verifier's own rows.
        from onetrace_console import info_mark
        from onetrace_console.home import _envelope as _stored
        from onetrace_console.run_panels import manifest_of

        chain = [e.get("file", "") for e in manifest_of(run, store).get("chain") or [] if isinstance(e, dict)]
        whole = info_mark.splice(whole, info_mark.rows_of(_stored(run, store)), chain)
        #: Steps inside steps in the table of steps: each child under its calling step, each nested
        #: run a row of its own (`nesting_ladder`); a run with neither is left as it is.
        from onetrace_console.nesting_ladder import run_ladder
        from onetrace_console.run_panels import held_runs
        from onetrace_console.stage_pages import _steps

        whole = run_ladder(whole, _steps(run, store), held_runs(store))
        #: "What changed?": the comparison a stated rule picks for this run (`what_changed`).
        from onetrace_console import what_changed
        from onetrace_console.frame import rendering_public
        from onetrace_console.run_panels import BEFORE

        at = whole.find(BEFORE)
        if at >= 0:
            #: Then the run's verdict against its pipeline's reference (`verdicts`), the run's
            #: benchmark mark (`benchmarks`), onetrace's variation profile where it was recorded
            #: again on the same configuration, and the index's search box, asked from this run.
            from onetrace_console import benchmarks, search_page, verdicts

            box = (
                f'<section data-section="run-search" class="run-search">'
                f"{search_page.box(up='../../', run_key=run.key)}</section>"
            )
            #: Neighbours by input under it (`neighbours`), where the extra is installed on a local
            #: console; "" anywhere else.
            #: Beside it, the run's configuration against its pipeline's reference run (`config_compare`).
            #: The cross-service link: who called this run (`service_link`), on the case view.
            #: Each with onetrace-verify's own lines on what its members do not show (`verifier_notes`).
            from onetrace_console import config_compare, service_link, usage, verifier_notes
            from onetrace_console.model_call import draft_line
            from onetrace_console.neighbours.pages import run_section

            notes = verifier_notes.of_run(run, store)
            whole = (
                whole[:at]
                + verifier_notes.within(service_link.called_by(run, store), notes, "link")
                + verifier_notes.within(_code_section(run, store), notes, "code")
                + verifier_notes.recovery_section(notes, _recovered(run, store))
                + verifier_notes.within(usage.run_section(run, store), notes, "usage")
                + draft_line(run, store)
                + config_compare.section(run, store)
                + run_section(run, store)
                + verdicts.section(run, store)
                + benchmarks.mark_section(run, store, public=rendering_public())
                + verdicts.profile_section(run, store)
                + box
                + whole[at:]
            )
        #: "What changed?" at the top, under the run's head and its tabs, above the case; the rest in its order.
        heads = views._marked(whole, 'data-section="run-head"')
        if heads:
            end = heads[0][1]
            whole = whole[:end] + what_changed.section(run, store, public=rendering_public()) + whole[end:]
        #: The authorization rung links to the Gated steps section it reads, on the same view.
        whole = with_gated_steps_link(whole)
        said, state = views.run_said(run, store)
        #: The run's tabs: its two views, then its Authorization page, with the count of its gated steps where it has
        #: any: one tab, the run's head adding none of its own.
        tab_words = views.AUTHORIZATION + (
            f" · {authorization_list.gated_words(auth.gated)}" if auth is not None and auth.gated else ""
        )
        more = ((tab_words, AUTHORIZATION),)
        what, proof = views.split(whole, "run", CASE, views.RUN_PROOF, said, state, more=more)
        #: A page with the views' tabs has the Authorization tab there: the run's own tabs do not repeat it.
        what, proof = (authorization_list.without_head_tab(v) for v in (what, proof))
        #: The run's head and its verdict first, what the run raised under them.
        from onetrace_console.incident_pages import under_verdict

        what, proof = under_verdict(what), under_verdict(proof)
        #: One plain line at the top of the run's head, by its state; the format terms stay below it.
        not_anchored = _rung_of(model, "anchored").state == "not-anchored"
        what, proof = (views.with_plain_line(v, state, not_anchored=not_anchored) for v in (what, proof))
        #: Proof opens on four questions, each answered from the run's own answers, and how it was stopped.
        from onetrace_console import proof_questions

        proof = proof_questions.with_questions(proof, run, store)
        #: What was checked and what was not, as screen 10 draws it: Supports and Does not, from the page's own rows.
        from onetrace_console import verification_panels

        proof = verification_panels.with_panels(proof)
        #: What each model call's record leaves out, after the four questions (`capture_limits`).
        from onetrace_console import capture_limits

        proof = capture_limits.with_panel(proof, run, store)
        #: "The decisions, as checked" leads to the run's Authorization page; the Policy line counts its gated steps.
        if auth is not None:
            what, proof = (
                authorization_list.with_decisions_link(
                    authorization_list.with_policy_line(v, auth, href=AUTHORIZATION), href=AUTHORIZATION
                )
                for v in (what, proof)
            )
        #: The compact head: each view's row of views in its "About this run's record"; "Proof" titled as its own.
        from onetrace_console.run_head import ANSWER_TITLE, PROOF_TITLE, fold_views, titled

        what, proof = fold_views(what), titled(fold_views(proof), run.run_id, PROOF_TITLE)
        answer = titled(answer, run.run_id, ANSWER_TITLE)
        #: A record that does not hold up: on "What changed", the red finding card and the evidence table.
        from onetrace_console import red_card

        what = red_card.with_card(what, proof, state, raised)
        #: The sections no run screen draws, kept whole in one closed fold after what the screen draws.
        from onetrace_console import full_record, record_layout
        from onetrace_console.viewer.model import missing_stages
        from onetrace_console.viewer.record import read_record

        red = state == "no"
        left_out = missing_stages(read_record(folder))
        now = full_record.fold(what)
        what = (
            full_record.fold(what, full_record.FOLDED + full_record.RED_FOLDED)
            if red
            else record_layout.arrange(full_record.fold(what, full_record.FOLDED + record_layout.FOLDED), left_out)
        )
        whole_proof = full_record.fold(proof)
        #: "Proof" holds the record's contents where the record does not hold up: laid out as the record page is, and
        #: folding the same. It draws no stage as having no step there: a record that fails its check establishes neither.
        proof = record_layout.arrange(
            full_record.fold(proof, full_record.FOLDED + record_layout.FOLDED), () if red else left_out
        )
        #: The answer and authorization pages' tabs into the run page, at the view that holds them.
        answer = views.retarget(answer, what, proof, CASE, views.RUN_PROOF)
        authorization_head = authorization_list.without_head_tab(
            views.retarget(authorization_head, what, proof, CASE, views.RUN_PROOF)
        )
        from onetrace_console import sealed, trail

        answer_now = incidents_block(label(answer, [run]), raised, len(every), store, up="../../")
        proof_now, whole_now = _check_names(proof, views.RUN_PROOF), _check_names(whole_proof, views.RUN_PROOF)
        return {
            ANSWER: fingerprint.seal(
                fill_sealed(
                    sealed.as_at(
                        trail.with_ids_insert(answer_now, trail.html(run, store, ANSWER, sealed=True)), generated_at
                    ),
                    f"runs/{run.key}/{ANSWER}",
                    sealed_at=generated_at,
                    store=store,
                )
            ),
            CASE: fingerprint.seal(
                fill_sealed(
                    sealed.as_at(
                        trail.with_ids_insert(what, trail.html(run, store, CASE, sealed=True)), generated_at, once=red
                    ),
                    f"runs/{run.key}/{CASE}",
                    sealed_at=generated_at,
                    store=store,
                )
            ),
            views.RUN_PROOF: fingerprint.seal(
                fill_sealed(
                    sealed.as_at(
                        trail.with_ids_insert(proof_now, trail.html(run, store, views.RUN_PROOF, sealed=True)),
                        generated_at,
                    ),
                    f"runs/{run.key}/{views.RUN_PROOF}",
                    sealed_at=generated_at,
                    store=store,
                )
            ),
            AUTHORIZATION: render_authorization(
                run,
                generated_at=generated_at,
                case=CASE,
                head=authorization_head
                + views.tabs_row(((views.WHAT, CASE), (views.PROOF, views.RUN_PROOF), *more), tab_words)
                #: A record that does not hold up: the same lines its other views carry, then what it says.
                + (
                    authorization_list.does_not_hold_up(said, state, views.RUN_ROWS_FROM[state])
                    if state in views.RUN_ROWS_FROM
                    else ""
                ),
                **_authorization_inputs(run, store),
            ),
            #: What the sealed pages fixed at sealing, as it is now: the run's unsealed page (`sealed`).
            sealed.COMPARED: label(
                _compared_page(run, store, generated_at, now, whole_now, answer_now),
                [run],
            ),
            #: The run receipt, labelled like the run's other pages.
            RECEIPT: label(
                render_receipt(
                    run,
                    store,
                    generated_at=generated_at,
                    anchored=_rung_of(model, "anchored"),
                    signed=_rung_of(model, "signed"),
                    agree=_rung_of(model, "records-agree"),
                ),
                [run],
            ),
            #: The run's receipt chain, receipt by receipt (`chain_page`), linked from its receipt page.
            CHAIN: label(render_chain(run, store, generated_at=generated_at), [run]),
            #: The run's steps on a time line, with their spans (`timing_page`), linked from its receipt page.
            TIMING: label(render_timing(run, store, generated_at=generated_at), [run]),
            #: The run's memory, where its record holds store reads or writes (`memory_view`).
            **_memory_page(run, store, generated_at, label),
            #: Labelled like the run's other pages: every page that shows a preview run says so.
            **{
                name: label(page, [run])
                for name, page in render_stage_pages(
                    run, store, generated_at=generated_at, anchored=model.anchor_badge, signed=_rung_of(model, "signed")
                ).items()
            },
        }

    gone = store.missing(run)
    if gone:
        #: A run the store is missing an object of is not drawn from what is
        #: left: its pages say what is missing, as could not check.
        from onetrace_console.store import MISSING_OBJECT
        from onetrace_console.unreadable import render_incomplete_run

        page = render_incomplete_run(run, MISSING_OBJECT.format(objects=", ".join(gone)), generated_at=generated_at)
        return RenderedExecution(
            run=run,
            pages={
                ANSWER: page,
                CASE: page,
                RUN_PROOF: page,
                AUTHORIZATION: render_authorization(run, generated_at=generated_at, case=CASE, not_read="unreadable"),
            },
            #: Could not check, whatever verdict the passed run carries -- a
            #: caller holding a raw StoredRun, not the store's reading, gets the same.
            verdict=COULD_NOT_CHECK,
            repeat_command=REPEAT_COMMAND,
        )
    with tempfile.TemporaryDirectory(prefix="onetrace-page-") as tmp:
        try:
            pages = drawn(Path(tmp) / "run")
        except PageError:
            raise
        except Exception as e:  # noqa: BLE001 - stated on the run's page, and logged
            #: The viewer refused the record, or drawing it failed in
            #: a way nobody foresaw -- anywhere from the model to the seal: a MemoryError
            #: was once found in `render_answer`. Both pages say so, and
            #: one run never takes the others down with it. The authorization page is the same
            #: as any run's.
            from onetrace_console.unreadable import render_unreadable_run

            reason, from_viewer = refusal(e)
            page = render_unreadable_run(run, reason, generated_at=generated_at, from_viewer=from_viewer)
            pages = {
                ANSWER: page,
                CASE: page,
                RUN_PROOF: page,
                AUTHORIZATION: render_authorization(run, generated_at=generated_at, case=CASE, not_read="unreadable"),
            }
    #: The trail on the run's pages that aren't sealed (its sealed ones carry theirs from sealing: `trail`).
    from onetrace_console import sealed, trail
    from onetrace_console.sealed import RUN_PAGES

    pages = {
        name: page
        if name in RUN_PAGES
        else trail.with_ids(trail.insert(page, trail.html(run, store, name, sealed=False)))
        for name, page in pages.items()
    }
    #: The run's page opens with its signed decision, straight under the trail, where it has one (`signed`).
    if sealed.COMPARED in pages:
        from onetrace_console import signed

        pages[sealed.COMPARED] = signed.with_panel(pages[sealed.COMPARED], run, store)
    return RenderedExecution(run=run, pages=pages, verdict=run.check_verdict, repeat_command=REPEAT_COMMAND)


def _check_names(page: str, name: str) -> str:
    """A view's "Check it yourself" command, naming that view's own file."""
    from onetrace_console.viewer.page import _code
    from onetrace_console.viewer.slot import STANDALONE_CHECK

    return page.replace(_code(STANDALONE_CHECK.format(file=CASE)), _code(STANDALONE_CHECK.format(file=name)))


def _list_row(run: StoredRun, store: Store, folder: Path):
    """What a list shows of one run: the viewer's `list_row`, never its full model, or
    (why not, whether the viewer said so) where it refused the record. Read from the
    run's record where its check kept the row: a list then reads no receipt."""
    from onetrace_console.checks import materialise
    from onetrace_console.viewer.model import ListRow, list_row
    from onetrace_console.viewer.record import read_record
    from onetrace_console.words import record_href

    kept = _kept_row(run.list_row)
    if kept is not None:
        if "refused" in kept:
            return kept["refused"], kept["from_viewer"]
        return ListRow(run_id=run.run_id, record_href=record_href(run), **kept)
    materialise(run, store, folder)
    return replace(list_row(read_record(folder)), record_href=record_href(run))


def _kept_row(text: str) -> dict | None:
    """A list row the run's check kept, or None where there is none or it is not one."""
    if not text:
        return None
    try:
        kept = load_json_bounded(text, "the kept report row")
    except ValueError:
        return None
    if not isinstance(kept, dict):
        return None
    if set(kept) == {"refused", "from_viewer"}:
        ok = isinstance(kept["refused"], str) and isinstance(kept["from_viewer"], bool)
    else:
        ok = (
            set(kept) == {"case_ran", "case_for", "step_count", "case_for_more"}
            and isinstance(kept["case_ran"], str)
            and isinstance(kept["case_for"], str)
            and all(
                isinstance(kept[k], int) and not isinstance(kept[k], bool) and kept[k] >= 0
                for k in ("step_count", "case_for_more")
            )
        )
    return kept if ok else None


#: Fixed wording for the console's Runs page only: it is exactly the list of
#: the stored runs, so the free file's "It is not a view of a store, and nothing is summarised
#: across runs" is untrue in the console. The free viewer file keeps its own sentence.
RUNS_STORED = (
    "Runs stored: {n} of {n}, and this page lists every one of them. Nothing is summarised across runs on this page."
)
#: Fixed wording for every other list a count opens: in the console each is drawn from the
#: store, so "not a view of a store" is untrue there too. The free file keeps its own. One form
#: each for none, one and several runs; the last sentence follows every one.
RUNS_IN_LIST = {
    0: "Runs in this list: none of the {T} stored.",
    1: "Runs in this list: 1 of {T} stored, and this page lists it.",
    2: "Runs in this list: {n} of {T} stored, and this page lists all {n}.",
}
SUMMARISED = " Nothing is summarised across runs on this page."


def runs_in_list(n: int, total: int) -> str:
    """The sentence a filtered list of `n` of the `total` stored runs carries."""
    return RUNS_IN_LIST[min(n, 2)].format(n=n, T=total) + SUMMARISED


#: The console's own words for its runs lists: the free file's "The runs this page was given"
#: suits a file someone hands over, not a console's list of what it stores; and the column says
#: "When it ran", not the bare "ran".
LIST_TITLE_ALL = "Every run stored here"
LIST_TITLE_FILTERED = "The runs in this list"
LIST_RAN = "When it ran"


def _plain_list_words(page: str, every_stored: bool) -> str:
    from onetrace_console.viewer.page import escape as viewer_escape
    from onetrace_console.viewer.sentences import template

    title = LIST_TITLE_ALL if every_stored else LIST_TITLE_FILTERED
    given = viewer_escape(template("title.executions"))
    for old, new in (
        (f"<title>{given}</title>", f"<title>{title}</title>"),
        (f"<h1>{given}</h1>", f"<h1>{title}</h1>"),
        (f"<th>{viewer_escape(template('field.ran'))}</th>", f"<th>{LIST_RAN}</th>"),
    ):
        if page.count(old) != 1:
            raise RuntimeError(f"the runs list does not carry {old!r} exactly once")
        page = page.replace(old, new)
    return page


#: The runs list's columns (F1): the run, its pipeline, its two times, how far it got, and the three
#: answers the store holds per run, each as the run's own page says it.
def verdict_pill(run, store) -> str:
    """Beside a listed run, its verdict against its pipeline's reference, in the SDK's word; "" where
    none is held. On a local console the verdict is made where none is kept (`verdicts`)."""
    from onetrace_console import verdicts
    from onetrace_console.frame import rendering_public
    from onetrace_console.words import escape

    try:
        verdicts.verdict_record(run, store, compute=not rendering_public())
    except Exception:  # noqa: BLE001 - a verdict that cannot be made is not shown here; the run's page says why
        return ""
    if (
        verdicts.unchecked(run, store)
        and verdicts.pipeline_of(run, store) is not None
        and verdicts.reference_record(verdicts.pipeline_of(run, store), store, compute=False) is not None
    ):
        return (
            " "
            + chips.pill("Not checked", tone="neu", attrs=' data-verdict-word="unchecked"')
            + f' <span class="note">{escape(verdicts.UNCHECKED)}</span>'
        )
    got = verdicts.word_of(run, store)
    if got is None:
        return ""
    word, at = got
    #: Each verdict with the seal of the reference it was read against.
    seal = verdicts.seal_of(run, store)
    return (
        " "
        + chips.reference(word, at, attrs=f' data-verdict-word="{escape(word)}"', tone="neu")
        + (f" {verdicts.against_html(seal)}" if seal else "")
    )


#: Format 0.5's kinds and agents (`step_kinds`): a column after "Closed", drawn on a list where some run records a
#: kind or an agent. A list where none does has no such column: on it, every cell would read the same.
KINDS_COLUMN = "Kinds"
#: Seven at most; every other field is under the row's "More" (`more_of`), in these words.
RUN_COLUMNS = ("Run", "Pipeline", "When it ran", "How far it got", "Records agree", "Against the reference", "More")
MORE_FIELDS = {
    "received": "Received by this console",
    "closed": "Closed",
    "kinds": KINDS_COLUMN,
    "signed": "Signed by a known recorder",
    "anchored": "Committed by a known time",
    "approved": "Ran as approved",
    "changed": "What changed",
}
#: The runs a list holds on one page; the rest are on its further pages (`render.list_pages`).
LIST_PAGE = 50
#: Each reading the store keeps, as the run page's rung state (`data-state`).
_SIGNED_STATE = {
    "yes": "yes",
    "untrusted": "signed-untrusted",
    "failed": "no",
    "unsigned": "unsigned",
    "couldnt-check": "couldnt-check",
    "unreadable": "couldnt-check",
    "not-installed": "not-checked",
    "": "not-checked",
}
_ANCHORED_STATE = {
    "yes": "yes",
    "couldnt-check": "couldnt-check",
    "failed": "no",
    "not-anchored": "not-anchored",
    "": "not-checked",
}
#: "Ran as approved": the run page's states, and "Couldn't check" wherever the plan can't be
#: decided -- the verifier has no plan row, or the run doesn't verify, so its rows aren't read.
_APPROVED_STATE = {
    "approved": "yes",
    "departed": "no",
    "edges-mismatch": "no",
    "no-plan": "not-declared",
    "not-a-graph-run": "not-a-graph-run",
    "cant-check": "couldnt-check",
    "no-paths": "couldnt-check",
    "does-not-verify": "couldnt-check",
    "couldnt-check": "couldnt-check",
    "not-checked": "not-checked",
    "": "not-checked",
}


def run_answers(run: StoredRun, store: Store) -> dict[str, str]:
    """{rung: state} for the three answers the store holds per run, each by the rule the Overview
    counts it by, so a row, the Overview and the run's own page cannot disagree; and "Ran as
    approved", as the run's own page reads it, recorded when the run is checked."""
    from onetrace_console import records

    return {
        "records-agree": records.state(run, store),
        "signed": _SIGNED_STATE.get(run.signed, "not-checked"),
        "anchored": _ANCHORED_STATE.get(run.anchored, "not-checked"),
        "approved": _APPROVED_STATE.get(run.approved, "couldnt-check"),
    }


def _short_line(run: StoredRun, store: Store) -> str:
    """The run's "What changed" line for the runs list: the short answer against the run the stated rule picks; "" where
    that comparison is not held (the run's page says why)."""
    import re as _re

    from onetrace_console.what_changed import NOT_COMPARED, runs_line
    from onetrace_console.words import escape

    said = runs_line(run, store)
    return "" if said == NOT_COMPARED else _re.sub(r"`([^`]+)`", r"<code>\1</code>", escape(said))


def rung_chip(state: str) -> str:
    """One of a run's answers as the runs list shows it: the rung state's words in its tone, `data-state` its state."""
    from onetrace_console import tones
    from onetrace_console.viewer.sentences import template

    word = chips.RUNG_WORD.get(state) or template("rung.state." + state.replace("-", "_"))
    return chips.pill(word, tone=tones.tone(tones.RUNG, state), attrs=f' data-state="{state}"')


def runs_table(runs: list[StoredRun], store: Store) -> str:
    """The runs list's table: one row per run, in the order given, each linked to its page."""
    from onetrace_console import closing, step_kinds
    from onetrace_console.benchmarks import badge
    from onetrace_console.overview import pipelines, ran_at
    from onetrace_console.run_head import declined_chip
    from onetrace_console.viewer.page import _named
    from onetrace_console.viewer.page import escape as viewer_escape
    from onetrace_console.words import record_href, rest, scroll_region, time_html

    label = {r.key: p.label for p in pipelines(store) for r in p.runs}

    chip = rung_chip

    #: Format 0.5's kinds and agents (`step_kinds`): said where some run of the list records one.
    kinds = any(step_kinds.records_any(run.kinds) for run in runs)
    rows = []
    for run in runs:
        answers, ran, verdict = run_answers(run, store), ran_at(run), verdict_pill(run, store)
        got = f"{run.delivered_stages} of {run.stage_count} declared stages" + (
            f"; {run.retries} retr{'y' if run.retries == 1 else 'ies'} recorded" if run.retries else ""
        )
        #: The verdict's chip in its column; the reference's seal, or why there is no verdict, under "More".
        chip_said, against = verdict.strip(), ""
        for opening in (" <span data-verdict-seal=", ' <span class="note">'):
            chip_said, found, after = chip_said.partition(opening)
            against += (found + after).strip()
        fields = {
            "received": f'<dd class="value">{time_html(run.received_at)}</dd>',
            #: Whether it closed and how it ended, as the run's head says it (`closing`).
            "closed": f'<dd data-answer="closed" data-ending="{closing.state(run.ending)}">{closing.html(run.ending)}</dd>',
            "kinds": f'<dd data-answer="kinds">{step_kinds.cell(run.kinds)}</dd>' if kinds else "",
            **{k: f'<dd data-answer="{k}">{chip(answers[k])}</dd>' for k in ("signed", "anchored", "approved")},
            "changed": f'<dd data-answer="what-changed" data-what-changed-of="{run.key}">{line}</dd>'
            if (line := _short_line(run, store))
            else "",
        }
        more = "".join(f"<dt>{MORE_FIELDS[k]}</dt>{v}" for k, v in fields.items() if v)
        more += f"<dt>{RUN_COLUMNS[5]}</dt><dd>{against}</dd>" if against else ""
        rows.append(
            #: The run id capped as every page caps a record word: its whole is in its record.
            f'<tr data-run="{_named(run.run_id)}" data-key="{run.key}">'
            #: The id capped inside its link; after it, what was left out and the record offered.
            f'<td><a href="runs/{run.key}/{run_href.page(store, run.key)}"><span class="mono" data-words="record">'
            f"{_named(run.run_id)}</span></a>{rest(run.run_id, record_href(run))}{badge(store, run.key)}</td>"
            f"<td>{viewer_escape(label.get(run.key, ''))}</td>"
            f'<td class="value">{time_html(ran) if ran else "not recorded"}</td>'
            f'<td data-answer="how-far">{viewer_escape(got)}{(" " + stopped) if (stopped := declined_chip(run, store)) else ""}</td>'
            f'<td data-answer="records-agree">{chip(answers["records-agree"])}</td>'
            f'<td data-answer="verdict" data-verdict-of="{run.key}">{chip_said}</td>'
            f'<td data-answer="more">'
            #: A fold, not a button: a drawn page carries none.
            + more_of.fold(f'<p class="mono">{_named(run.run_id)}</p><dl class="more">{more}</dl>')
            + "</td></tr>"
        )
    head = "".join(f"<th>{c}</th>" for c in RUN_COLUMNS)
    table = scroll_region(
        f'<table class="timeline" data-section="runs-table"><thead><tr>{head}</tr>'
        f"</thead><tbody>{''.join(rows)}</tbody></table>",
        "The runs",
        "runs",
    )
    from onetrace_console import verdicts

    return table + verdicts.seals_note(verdicts.seal_of(run, store) for run in runs)


_VIEWER_RUNS = re.compile(
    r'(<section data-section="executions"><h2>[^<]*</h2>.*?)<table class="timeline">.*?</table>', re.S
)


def _with_runs_table(page: str, runs: list[StoredRun], store: Store, links: str = "") -> str:
    """`page` with the viewer's table of runs replaced by the console's, its section and sentences
    kept, and `links` to the list's other pages under it; refused if the viewer's table isn't there exactly once."""
    if len(_VIEWER_RUNS.findall(page)) != 1:
        raise RuntimeError("the runs list does not carry the viewer's table exactly once")
    from onetrace_console.words import RELATIVE_TIME_SCRIPT

    page = _VIEWER_RUNS.sub(lambda m: m.group(1) + runs_table(runs, store) + links, page, count=1)
    return page.replace("</main>", RELATIVE_TIME_SCRIPT + "</main>", 1) if runs else page


NO_RUNS = "No run is listed here."
#: On the list of every run stored: the Runs page, which lists them with filters, a page at a time.
RUNS_PAGE_LINE = (
    '<p data-section="runs-page-link">To narrow these runs by pipeline, records, verdict or time, a page at a time, '
    'open <a href="/runs">Runs</a>.</p>'
)


def _without_runs_table(page: str) -> str:
    if len(_VIEWER_RUNS.findall(page)) != 1:
        raise RuntimeError("the runs list does not carry the viewer's table exactly once")
    return _VIEWER_RUNS.sub(
        lambda m: m.group(1) + f'<p class="zero" data-section="no-runs">{NO_RUNS}</p>', page, count=1
    )


def _runs_stored(page: str, given: int, of: int, sentence: str, section: str) -> str:
    """A list page with the viewer's corpus sentence replaced by the console's fixed one."""
    from onetrace_console.viewer.page import escape as viewer_escape
    from onetrace_console.viewer.sentences import template

    said = (
        template("executions.one").format(total=of)
        if given == 1
        else template("executions.corpus").format(n=given, total=of)
    )
    old = f"<p>{viewer_escape(said)}</p>"
    if page.count(old) != 1:
        raise RuntimeError(
            "the viewer's corpus sentence is not on the list exactly once, so the console's cannot replace it"
        )
    return page.replace(old, f'<p data-section="{section}">{viewer_escape(sentence)}</p>')


#: One page of a list of several: which of its runs are here.
PART = "This page lists runs {first} to {last} of {n}."


def _part_said(sentence: str, part: tuple[int, int, int] | None, stored: int) -> str:
    """The list's fixed sentence; for one page of several, which runs it lists, never that it lists every one. `stored`:
    the runs stored, for the list of all of them."""
    if part is None:
        return sentence
    said = PART.format(first=part[0], last=part[1], n=part[2])
    return f"Runs stored: {stored}. {said}" if stored else f"{sentence} {said}"


def locked_section() -> str:
    """The run folders a folder load or the watcher listed as locked (`run_lock.LISTED`): each with its
    words, and, where its `.lock` is empty, a local console's "Load as not closed" while a folder is
    watched. A public console only lists them. Nothing when none is listed."""
    from onetrace_console import run_lock, watch
    from onetrace_console.frame import rendering_public
    from onetrace_console.words import escape

    if not run_lock.LISTED:
        return ""
    press = not rendering_public() and watch.CURRENT is not None
    from urllib.parse import quote

    from onetrace_console.run_lock_script import LOAD_NOT_CLOSED_SCRIPT

    items = []
    for name, (_path, kind) in sorted(run_lock.LISTED.items()):
        control = (
            f' <button class="btn-secondary" data-busy="Loading…" type="button" hidden data-load-not-closed="{run_lock.ROUTE}?folder='
            f'{escape(quote(name, safe=""))}">{escape(run_lock.PRESS)}</button>'
            f"<span data-load-not-closed-said></span>"
            if press and kind == "empty"
            else ""
        )
        items.append(
            f'<li data-locked="{escape(kind)}"><code>{escape(name)}</code> '
            f"{escape(run_lock.LISTED_WORDS[kind])}{control}</li>"
        )
    script = LOAD_NOT_CLOSED_SCRIPT if press and "data-load-not-closed=" in "".join(items) else ""
    return (
        f'<section data-section="locked-runs"><h2>{escape(run_lock.HEADING)}</h2>'
        f'<ul class="plain">{"".join(items)}</ul>{script}</section>'
    )


def render_executions(
    runs: list[StoredRun],
    store: Store,
    *,
    generated_at: str,
    of: int | None = None,
    file_name: str = EXECUTIONS,
    rows: dict | None = None,
    every_stored: bool = False,
    filtered: bool = False,
    part: tuple[int, int, int] | None = None,
    links: str = "",
) -> str:
    """The list of stored runs. Rows are addressed by the directory they came from.

    `of` is the size of the set these runs were chosen from (a count carries its
    denominator): the runs stored, for a list a Home tally opens. None means the list
    is every run it was given.

    Unlinked: the runs are inside the store, addressed by content, and there is no
    directory on the reader's disk to point at. `hrefs=None` is the viewer's own answer for
    a caller with nowhere honest to link to, and taking it is better than inventing a URL
    for a page that does not exist yet.

    A row is the run's record only -- its id, when it ran, what it was for, its steps -- so no
    check report is read for it: a run nobody has checked is listed like any other. `rows`,
    where given, holds each run's row by key across the lists of one render, so each run is
    read once however many lists hold it. `every_stored` says the list is every
    stored run, the Runs page, which says so in the fixed words; `filtered` says it
    is a list of some of them, which says so in its own fixed words. `part`: (the first run's place, the last's, how many
    the whole list holds) where this is one page of several, which it says, with `links` to the others.
    """
    from onetrace_console.unreadable import unshowable_runs_block
    from onetrace_console.viewer.page import render_executions as viewer_render_executions

    rows = {} if rows is None else rows
    shown, refused = [], []
    with tempfile.TemporaryDirectory(prefix="onetrace-list-") as tmp:
        for i, run in enumerate(runs):
            if run.key not in rows:
                try:
                    rows[run.key] = _list_row(run, store, Path(tmp) / f"run-{i}")
                except Exception as e:  # noqa: BLE001 - named below the list, and logged
                    rows[run.key] = refusal(e, log=False)
            row = rows[run.key]
            if isinstance(row, tuple):
                #: Named below the list with the viewer's reason, never dropped from it
                #: The count keeps it in its denominator.
                refused.append((run, *row))
            else:
                shown.append(row)
        from onetrace_console.frame import fill_sealed, sealed_framing

        with sealed_framing():
            page = viewer_render_executions(
                shown, generated_at, GENERATOR, file_name, hrefs=None, of=len(runs) if of is None else of
            )
        total = len(runs) if of is None else of
        if every_stored:
            page = _runs_stored(
                page, len(shown), total, _part_said(RUNS_STORED.format(n=len(runs)), part, total), "runs-stored"
            )
            #: The watched folder, as on the Overview: on the list of every run only.
            from onetrace_console.render import watched_section

            watched = watched_section()
            if watched and "</header>" in page:
                page = page.replace("</header>", "</header>" + watched, 1)
            #: The run folders listed as locked (`run_lock`), with a local console's press.
            locked = locked_section()
            if locked and "</header>" in page:
                page = page.replace("</header>", "</header>" + locked, 1)
            #: The Runs page (`runs_page`), which lists these runs with filters, a page at a time.
            if "</header>" in page:
                page = page.replace("</header>", f"</header>{RUNS_PAGE_LINE}", 1)
            #: The index's search box, on the Runs page (`search_page`).
            from onetrace_console.search_page import box

            if "</header>" in page:
                page = page.replace("</header>", f'</header><section data-section="runs-search">{box()}</section>', 1)
            #: The monitoring view's link, on a local console only, where the page is drawn (`verdicts`).
            from onetrace_console.frame import rendering_public

            if not rendering_public() and "</header>" in page:
                from onetrace_console.verdicts import MONITOR, MONITOR_TITLE

                page = page.replace(
                    "</header>",
                    f'</header><p data-section="monitor-link"><a href="{MONITOR}">{MONITOR_TITLE}</a></p>',
                    1,
                )
        elif filtered:
            page = _runs_stored(
                page,
                len(shown),
                total,
                _part_said(runs_in_list(part[2] if part else len(runs), total), part, 0),
                "runs-in-list",
            )
    page = _plain_list_words(page, every_stored)
    #: F1: the console's own table of the runs it listed, those the viewer refused said below as
    #: before.
    if shown:
        listed = [r for r in runs if not isinstance(rows.get(r.key), tuple)]
        page = _with_runs_table(page, listed, store, links)
    else:
        #: A list with no run in it (a count at zero): no empty table, one grey line, its sentence
        #: kept -- the Overview's zeros, folded the same way.
        page = _without_runs_table(page)
    #: Not sealed: a runs list changes as runs and comparisons are stored, so it says so in place of a fingerprint
    #: (`sealed.unsealed_list`). Each run's own pages are sealed.
    from onetrace_console import sealed

    return sealed.unsealed_list(fill_sealed(label(unshowable_runs_block(page, refused), runs), file_name, sealed=False))


def _code_section(run, store) -> str:
    """The case page's "Code" (`code_line`): the code version the record holds, and the verifier's rows on it."""
    from onetrace_console import code_line, service_link

    receipts, _, rows = service_link.context(run, store)
    return code_line.section(receipts, rows)


def _recovered(run, store) -> bool:
    """Whether a later process recovered the run (`closing.recovered`)."""
    from onetrace_console import closing, service_link

    receipts, _, rows = service_link.context(run, store)
    return bool(closing.recovered(receipts, rows))
