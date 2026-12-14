"""A run page's head, in the console only: who the run is, its chips, its times, the four
questions a reader asks first, and the tabs to the run's other pages.

Everything here is read from what the page already says or the store already holds: the run's id
and pipeline, the comparison its graph is marked from (and only that one,
naming its baseline), the record's own start time and format, the time this console received it,
and the page's own ladder rungs. Nothing is counted that the record does not hold, so a stage's
domain counts ("chunks", "vectors") never appear. The answer page draws the same head.
"""

from __future__ import annotations

import re
from contextvars import ContextVar

from onetrace_console import chips, tones, twins
from onetrace_console.store import Store, StoredRun

#: The viewer's one escape: HTML, and a record's words shown by its display rule (control and
#: direction characters drawn visibly), as every run page draws them.
from onetrace_console.viewer.page import escape

#: The four rungs the head shows first, in the ladder's own words, each as the ladder states it.
HEAD_RUNGS = ("records-agree", "approved", "signed", "anchored")
#: What the head reads from the record's contents, rather than says about the record, carries
#: `data-from="contents"`: a run's "What changed" view withholds it where the record does not
#: hold up (`views.split`). Of the four rungs, "Ran as approved" compares the paths the record
#: holds with its plan; whether the records agree, are signed and are anchored is said of the
#: record itself. The comparison and declined chips, and the count of declared stages, are read
#: from its contents too.
HEAD_FROM_CONTENTS = {"approved"}
FROM_CONTENTS = ' data-from="contents"'

#: The run being drawn's authorization facts (`authorization_list.Facts`), set while its pages are drawn
#: (`pages.render_execution`): where it names a gated step, the head's tabs end with its Authorization page.
AUTH_FACTS: ContextVar = ContextVar("onetrace_console_auth_facts", default=None)
#: The tabs: each a page this run already has, or a place on this page.
TAB_GRAPH, TAB_TABLE, TAB_IO, TAB_RECEIPT, TAB_COMPARE = ("Graph", "Table", "Inputs & outputs", "Receipt", "Compare")
#: The run's page as run A, the baseline: the pipeline's other runs as run B (`choose_pages`).
TAB_CHOOSE = "Choose as run A"
#: The run's comparisons, and "Choose a baseline", on its unsealed page.
TAB_COMPARISONS = "Comparisons of this run"
#: The compact head's fold: everything of the head under the title, closed, as the run screens draw it.
ABOUT = "About this run's record"
#: "Proof"'s title line, the run's name its eyebrow (`as_proof`).
PROOF_TITLE = "Verification & coverage"
#: The answer page's title line, the same.
ANSWER_TITLE = "Where this answer came from"
RUN_EYEBROW = "Run"

HEAD_CSS = """
:is(.shell .page,.cp) [data-section=run-head] .plain{margin:0;font-size:var(--fs-body);color:var(--ink);max-width:80ch}
:is(.shell .page,.cp) [data-section=run-head] .plain-anchor{margin:0;font-size:var(--fs-small);color:var(--ink-muted);
  max-width:80ch}
:is(.shell .page,.cp) [data-section=run-head]{display:flex;flex-direction:column;gap:10px;margin:0 0 6px}
:is(.shell .page,.cp) [data-section=run-head] .crumbs{margin:0;font-size:var(--fs-small);color:var(--ink-muted)}
:is(.shell .page,.cp) [data-section=run-head] .title{display:flex;flex-wrap:wrap;align-items:center;gap:10px}
:is(.shell .page,.cp) [data-section=run-head] .chips{display:contents}
:is(.shell .page,.cp) [data-section=run-head] .run-title{margin:0;overflow-wrap:anywhere;
  font-size:var(--fs-h1);font-weight:600}
@media (max-width:599px){:is(.shell .page,.cp) [data-section=run-head] .run-title{font-size:20px;line-height:1.3;
  overflow-wrap:break-word}}
:is(.shell .page,.cp) [data-section=run-head] .pill{display:inline-block;font-size:var(--fs-small);
  font-weight:500;padding:3px 8px;border-radius:var(--r-pill);text-decoration:none}
:is(.shell .page,.cp) [data-section=run-head] .ok{background:var(--ok-bg);color:var(--ok-ink)}
:is(.shell .page,.cp) [data-section=run-head] .cc{background:var(--cc-bg);color:var(--cc-ink)}
:is(.shell .page,.cp) [data-section=run-head] .bad{background:var(--bad-bg);color:var(--bad-ink)}
:is(.shell .page,.cp) [data-section=run-head] .neu{background:var(--neu-bg);color:var(--neu-ink)}
:is(.shell .page,.cp) [data-section=run-head] .fd{background:var(--cc-ink);color:var(--page)}
:is(.shell .page,.cp) [data-section=run-head] .ca{background:transparent;color:var(--cc-ink);
  outline:1px solid var(--cc-ink);outline-offset:-1px}
:is(.shell .page,.cp) [data-section=run-head] .dec{background:transparent;color:var(--accent);
  outline:1px solid var(--accent);outline-offset:-1px}
:is(.shell .page,.cp) [data-section=run-head] .sub{margin:0;color:var(--ink-muted);overflow-wrap:anywhere}
:is(.shell .page,.cp) [data-section=run-head] p.eyebrow[data-eyebrow]{display:flex;align-items:center;gap:6px;margin:0;
  font-size:var(--fs-small);font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:var(--ink-muted);
  background:var(--page)}
:is(.shell .page,.cp) [data-section=run-head] p.eyebrow[data-eyebrow]::before{content:"";width:14px;height:14px;
  background:currentColor}
:is(.shell .page,.cp) [data-section=run-head] p.eyebrow[data-eyebrow=runs]::before{
  -webkit-mask:url(/static/icons/runs.svg) center/contain no-repeat;mask:url(/static/icons/runs.svg) center/contain no-repeat}
:is(.shell .page,.cp) [data-section=run-head] details.about-record{border:1px solid var(--line);
  border-radius:var(--r-card);background:var(--surface);padding:8px 14px}
:is(.shell .page,.cp) [data-section=run-head] details.about-record>summary{cursor:pointer;font-size:var(--fs-small);
  color:var(--ink-muted);background:var(--surface)}
:is(.shell .page,.cp) [data-section=run-head] details.about-record[open]{display:flex;flex-direction:column;gap:10px}
:is(.shell .page,.cp) [data-section=run-head] p.stages{margin:0;font-family:var(--font-mono);font-size:var(--fs-small);
  color:var(--ink-muted);background:var(--page);overflow-wrap:anywhere}
:is(.shell .page,.cp) :is([data-section=run-head] .seals,.seals[data-section=answers]){display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));
  margin:0;padding:0;list-style:none;border:1px solid var(--line);border-radius:var(--r-card);
  background:var(--surface)}
:is(.shell .page,.cp) :is([data-section=run-head] .seals,.seals[data-section=answers])>li{display:flex;flex-direction:column;gap:4px;
  padding:10px 14px;border-right:1px solid var(--line)}
:is(.shell .page,.cp) :is([data-section=run-head] .seals,.seals[data-section=answers])>li:last-child{border-right:none}
:is(.shell .page,.cp) :is([data-section=run-head] .seals,.seals[data-section=answers]) .q{font-size:var(--fs-small);color:var(--ink-muted)}
:is(.shell .page,.cp) [data-section=run-head] nav.tabs{display:flex;flex-wrap:wrap;gap:6px 24px;
  border-bottom:1px solid var(--line)}
:is(.shell .page,.cp) [data-section=run-head] nav.tabs a{padding:8px 2px;text-decoration:none;color:var(--ink-muted)}
:is(.shell .page,.cp) [data-section=run-head] nav.tabs a:hover{color:var(--ink)}
:is(.shell .page,.cp) [data-section=run-head]:has(>nav.trail[data-lines="2"]){border:0;border-radius:0;padding:0;gap:6px;
  background:var(--page)}
:is(.shell .page,.cp) [data-section=run-head]>nav.trail[data-lines="2"]{margin:0 0 14px}
:is(.shell .page,.cp) [data-section=run-head]:has(>nav.trail[data-lines="2"]) p.run-title{font-size:var(--fs-small);
  font-weight:600;color:var(--ink-muted)}
:is(.shell .page,.cp) [data-section=run-head] p.sealed-line{margin:0;font-size:var(--fs-small);color:var(--ink-muted);
  background:var(--page)}
.shell .page:has(p.sealed-line) p.as-at{margin:12px 0 4px;text-align:right;font-size:var(--fs-small);
  color:var(--ink-muted);background:var(--page)}
"""


def _chip(tone: str, words: str, href: str = "", beside: str = "") -> str:
    """A chip of the glossary's table, a link where `href` is given, and what qualifies it beside it."""
    tag = "a" if href else "span"
    out = chips.said(words, tone=tone, tag=tag, href=href)
    return out + (f' <span class="beside">{escape(beside)}</span>' if beside else "")


def _time(value: str) -> str:
    from onetrace_console.words import short_time

    return f'<time datetime="{escape(value)}" title="{escape(value)}">{escape(short_time(value))}</time>'


def compared_with(model) -> tuple[str, str, bool] | None:
    """(the baseline's name, the comparison page's link, whether its report was read) for the
    comparison the page's graph is marked from; None where there is none."""
    if not model.graph_source:
        return None
    baseline, _at, href, readable = model.graph_source
    return baseline, href, readable


def comparison_chip(model) -> str:
    """The comparison chip: only where the run is a comparison's candidate, naming that
    comparison's baseline. "First difference at <stage>" only where the comparison found one;
    otherwise what it found, in the compare page's words."""
    source = compared_with(model)
    if source is None:
        return ""
    baseline, href, readable = source
    if not readable:
        return _chip(
            tones.tone(tones.DIFF, "COULD NOT CHECK"), "Couldn't check", href, f"the comparison with {baseline}"
        )
    first = [n for n in model.graph_nodes if n.mark == "first"]
    if first:
        from onetrace_console.viewer.model import name_shown

        stage = name_shown(first[0].name)
        return _chip(
            tones.tone(tones.DIFF, "FIRST DIFFERENCE"), "First difference", href, f"vs {baseline} · at {stage}"
        )
    return _chip(tones.tone(tones.DIFF, "same"), "Same", href, f"vs {baseline}")


def declined_chip(run, store) -> str:
    """The chip for the step the run stopped at by its own rule (`declined_pill`); nothing otherwise. From the run's
    stored reading, as the runs list and the Overview read it."""
    from onetrace_console.overview import declined, declined_by_policy

    found = declined(run)
    if found is None:
        return ""
    return declined_pill(found["stage"], found["reason"], policy=declined_by_policy(run, store, found["stage"]))


def declined_pill(stage: str, reason: str = "", *, policy: bool) -> str:
    """The step a run stopped at by its own rule: "Stopped by policy" where the refusal is a policy's or the plan's
    (`overview.refused_by_policy`), with "at <step>" beside the chip; any other refusal is "Couldn't check", with
    "at <step>" and the record's reason beside it."""
    from onetrace_console.viewer.model import name_shown
    from onetrace_console.viewer.sentences import template

    said = template("declined.chip").format(stage=name_shown(stage))
    at = f' <span class="beside" title="{escape(said, quote=True)}">at {escape(name_shown(stage))}</span>'
    if policy:
        return (
            chips.pill("Stopped by policy", tone=tones.tone(tones.STOPPED, "declined"), attrs=' data-declined="true"')
            + at
        )
    return (
        chips.pill("Couldn't check", tone=tones.tone(tones.STOPPED, "declined"), attrs=' data-declined="true"')
        + at
        + chips.beside(reason, attrs=' data-words="record"')
    )


def _rungs(model) -> str:
    from onetrace_console.viewer.page import _line
    from onetrace_console.viewer.sentences import template

    items = []
    for key in HEAD_RUNGS:
        found = [r for r in model.ladder if r.key == key]
        if not found:
            continue
        r = found[0]
        if r.state_key:
            said = _chip(tones.tone(tones.RUNG, r.state), template(r.state_key))
        else:
            said = " ".join(_line(e) for e in r.evidence)
        mark = FROM_CONTENTS if key in HEAD_FROM_CONTENTS else ""
        items.append(
            f'<li data-head-rung="{escape(key)}" data-state="{escape(r.state)}"{mark}>'
            f'<span class="q">{escape(template("rung." + key))}</span> <span>{said}</span></li>'
        )
    return f'<ul class="seals">{"".join(items)}</ul>'


def run_head(
    run: StoredRun,
    store: Store,
    model,
    *,
    stage_page: str = "",
    receipt: str = "",
    page: str = "",
    title_tag: str = "h1",
    rungs: bool = True,
    up: str = "../../",
) -> str:
    """The head, as HTML. `stage_page` and `receipt` are the run's sibling pages, where it has them."""
    from onetrace_console.overview import pipelines, ran_at
    from onetrace_console.pipeline_pages import named as named_pipeline
    from onetrace_console.sealed import COMPARED

    mine = next((p for p in pipelines(store) for r in p.runs if r.key == run.key), None)
    label = mine.label if mine is not None else ""
    #: Beside the title, the record's own state as the top bar's pill says it (`record_pills.record_chip`): whether
    #: the record holds together, not a verdict on the run. It is read from the check, not the record's contents, so
    #: it stays on a red run's page. No other one-word verdict is drawn there.
    from onetrace_console.record_pills import record_chip

    record = record_chip(run, store, kind="chip")
    heads = comparison_chip(model) + declined_chip(run, store)
    heads = f'<span class="chips"{FROM_CONTENTS}>{heads}</span>' if heads else ""
    ran = ran_at(run)
    count = f"{run.delivered_stages} of {run.stage_count} declared stages" + (
        f"; {run.retries} retr{'y' if run.retries == 1 else 'ies'} recorded" if run.retries else ""
    )
    from onetrace_console import closing

    #: Whether the run closed and how it ended, in the words of onetrace-verify's own row: read from
    #: the record's contents, with the count.
    ending = f'<span data-ending="{closing.state(run.ending)}">{closing.html(run.ending)}</span>'
    #: A run a later process recovered reads so, beside the check's own row on its close (`closing.recovered`).
    from onetrace_console import service_link

    receipts, _, rows = service_link.context(run, store)
    ending = closing.recovered(receipts, rows) or ending
    sub = [
        f'recorded in the format <span class="mono">{escape(run.format)}</span>' if run.format else "",
        f"ran {_time(ran)}" if ran else "the record gives no time it ran",
        f"received by this console {_time(run.received_at)}",
        _checked(run, store),
    ]
    source = compared_with(model)
    #: `page`: the run page's file, where the head is on another of the run's pages.
    tabs = [(TAB_GRAPH, f"{page}#graph"), (TAB_TABLE, f"{page}#timeline")]
    tabs += [(TAB_IO, stage_page)] if stage_page else []
    tabs += [(TAB_RECEIPT, receipt)] if receipt else []
    #: Every run with a gated step: its Authorization page, with the count, whether its record holds up or not.
    auth = AUTH_FACTS.get()
    if auth is not None and auth.gated:
        from onetrace_console.authorization_list import TAB, gated_words

        tabs += [(f"{TAB} · {gated_words(auth.gated)}", "authorization.html")]
    #: The run's memory, where any of its steps read or wrote a store (`memory_view`).
    from onetrace_console import memory_view
    from onetrace_console.stage_pages import _receipts

    if memory_view.holds_state([r["receipt"] for r in _receipts(run, store)]):
        tabs += [(memory_view.TAB, memory_view.PAGE)]
    tabs += [(TAB_COMPARE, source[1])] if source else []
    #: The runs to compare this one with, and its comparisons, on its page that is drawn anew.
    tabs += [(TAB_COMPARISONS, f"{COMPARED}#comparisons")]
    if label:
        from onetrace_console.choose_pages import pair_href

        tabs += [(TAB_CHOOSE, f"{up}{pair_href(label, run.key)}")]
    #: The run's id as the viewer quotes a record word: capped, with what was left out said and
    #: the whole record offered, as the viewer's own header did.
    from onetrace_console.viewer.page import _RECORD_HREF, _named, _rest

    token = _RECORD_HREF.set(getattr(model, "record_href", None))
    try:
        rest = _rest(run.run_id)
    finally:
        _RECORD_HREF.reset(token)
    crumbs = (
        f'<p class="crumbs"><a href="{up}executions-all.html">Runs</a>'
        #: The pipeline as its own page's title names it (`pipeline_pages.named`).
        + (f" / {named_pipeline(mine)}" if mine is not None else "")
        + f' / <span class="mono" data-words="record">{_named(run.run_id)}</span></p>'
    )
    from onetrace_console.words import shown_name

    #: Over the title, that this is a run and when it ran; its pipeline is in the crumbs.
    brow = f'<p class="eyebrow" data-eyebrow="runs">{RUN_EYEBROW}{f" · ran {_time(ran)}" if ran else ""}</p>'
    #: The stages the run's receipts declare, in order: read from the record's contents.
    stages = (
        f'<p class="stages" data-section="stages"{FROM_CONTENTS}>'
        + escape(" → ".join(shown_name(s) for s in run.declared_stages))
        + "</p>"
        if run.declared_stages
        else ""
    )
    return (
        f'<section data-section="run-head">{crumbs}{brow}'
        f'<div class="title"><{title_tag} class="run-title"><span class="mono" data-words="record">'
        f"{_named(run.run_id)}</span></{title_tag}>{rest}{record}</div>{stages}"
        #: The rest of the head, whole, in one closed fold. The trail goes before the title, under the crumbs
        #: (`trail.insert`), as on every other page of a run.
        f'<details class="about-record" data-section="about-record"><summary>{escape(ABOUT)}</summary>'
        + (f'<div class="title">{heads}</div>' if heads else "")
        + f'<p class="sub"><span{FROM_CONTENTS}>{count} · {ending} · </span>{" · ".join(s for s in sub if s)}</p>'
        #: Another folder carrying the same run and chain head: each is read on its own, and
        #: the page says which folder this is and how the other's files compare.
        + "".join(f'<p class="sub" data-twin="true">{escape(t)}</p>' for t in twins.sentences(run, store))
        #: Format 0.5's run agent, as the record holds it (`step_kinds`); nothing for an earlier format.
        + _run_agent_line(run, store)
        #: Format 0.5's stores' revisions at open (`store_state`), only where the first receipt holds them.
        + _state_at_open_line(run, store)
        #: Format 0.5's re-run parts (`code_line`): what a re-run took, and from which run.
        + _rerun_label_line(run, store)
        + _check_lines(run, store)
        + _rerun_parts_line(run, store)
        #: Without its four answers on the authorization page, which must never read as a
        #: pass: "Ran as approved: Yes" there would read as the action approved.
        + (_rungs(model) if rungs else "")
        + '<nav class="tabs" aria-label="This run\'s pages">'
        + " ".join(f'<a href="{escape(h)}">{escape(t)}</a>' for t, h in tabs)
        + "</nav></details></section>"
    )


def titled(page: str, run_id: str, title_line: str) -> str:
    """The head of a run's page that has a title of its own, "Proof"'s or the answer's: the run's name as the eyebrow and
    `title_line` as the title; its crumbs end with it."""
    import re

    from onetrace_console.viewer.page import _named

    brow = re.compile(r'(<section data-section="run-head">.*?<p class="eyebrow" data-eyebrow="runs">)(.*?)(</p>)', re.S)
    page, n = brow.subn(
        lambda m: m.group(1) + f'<span class="mono" data-words="record">{_named(run_id)}</span>' + m.group(3),
        page,
        count=1,
    )
    title = re.compile(r'(<h1 class="run-title">).*?(</h1>)', re.S)
    page, k = title.subn(lambda m: m.group(1) + escape(title_line) + m.group(2), page, count=1)
    if (n, k) != (1, 1):
        raise RuntimeError("the run's head does not carry one eyebrow and one title")
    #: Its crumbs end with its title line, after the run.
    crumbs = re.compile(r'(<section data-section="run-head"><p class="crumbs">.*?)(</p>)', re.S)
    page, c = crumbs.subn(lambda m: m.group(1) + f" / {escape(title_line)}" + m.group(2), page, count=1)
    if c != 1:
        raise RuntimeError("the run's head carries no crumbs")
    return page


def fold_views(page: str) -> str:
    """The row of the page's views (`views.tabs_row`), drawn after the run's head, moved into its "About this run's
    record", last; a page without either as it is."""
    import re

    from onetrace_console.sealed import _element

    m = re.search(r'<section data-section="run-head">', page)
    v = re.search(r'<nav data-section="views"[^>]*>.*?</nav>', page, re.S)
    if m is None or v is None:
        return page
    end = _element(page, m.start(), "section")
    if v.start() < end:
        return page
    row = v.group(0)
    page = page[: v.start()] + page[v.end() :]
    close = "</details></section>"
    at = page.rfind(close, m.start(), end)
    if at < 0:
        raise RuntimeError("the run head carries no About this run's record to fold its views into")
    return page[:at] + row + page[at:]


def _checked(run: StoredRun, store: Store) -> str:
    """Who checked the run, and when, as its stored report says; "" where no check is stored."""
    from onetrace_console.checks import EARLIER_VERIFIER, checked_by
    from onetrace_console.home import _envelope

    report = _envelope(run, store)
    if not isinstance(report, dict):
        return ""
    at = f" {_time(report['ran_at'])}" if isinstance(report.get("ran_at"), str) else ""
    made_by = checked_by(report)
    if made_by is None:
        return f'<span data-checked-by="not-recorded">checked{at}, {escape(EARLIER_VERIFIER)}</span>'
    return f'<span data-checked-by="{escape(made_by, quote=True)}">checked by {escape(made_by)}{at}</span>'


def _run_agent_line(run: StoredRun, store: Store) -> str:
    from onetrace_console import step_kinds
    from onetrace_console.home import _envelope
    from onetrace_console.info_mark import rows_of
    from onetrace_console.stage_pages import _receipts

    line = step_kinds.head_line([r["receipt"] for r in _receipts(run, store)], rows_of(_envelope(run, store)))
    return line.replace('data-section="run-agent"', f'data-section="run-agent"{FROM_CONTENTS}', 1) if line else ""


def _state_at_open_line(run: StoredRun, store: Store) -> str:
    from onetrace_console import store_state
    from onetrace_console.home import _envelope
    from onetrace_console.info_mark import rows_of
    from onetrace_console.stage_pages import _receipts

    line = store_state.head_line([r["receipt"] for r in _receipts(run, store)], rows_of(_envelope(run, store)))
    return (
        line.replace('data-section="state-at-open"', f'data-section="state-at-open"{FROM_CONTENTS}', 1) if line else ""
    )


def _check_lines(run: StoredRun, store: Store) -> str:
    """A check's own run: what it ran, predicted and got; a run a stored check names: what came back (`check_results`)."""
    from onetrace_console import check_results

    return check_results.check_line(run, store, "../../") + check_results.checked_line(run, store, "../../")


def _rerun_label_line(run: StoredRun, store: Store) -> str:
    from onetrace_console import rerun_label, service_link

    line = rerun_label.head_line(rerun_label.of_run(run), service_link.held_runs(store), store, "../../")
    return line.replace('data-section="rerun-label"', f'data-section="rerun-label"{FROM_CONTENTS}', 1) if line else ""


def _rerun_parts_line(run: StoredRun, store: Store) -> str:
    from onetrace_console import code_line, service_link

    receipts, _, rows = service_link.context(run, store)
    line = code_line.parts_line(receipts, rows, service_link.held_runs(store), store, "../../")
    return line.replace('data-section="rerun-parts"', f'data-section="rerun-parts"{FROM_CONTENTS}', 1) if line else ""


_TOP = re.compile(r'<header class="top">.*?</header>', re.S)


def with_head(page: str, head: str, anchors: bool = True) -> str:
    """`page` with the viewer's header replaced by the head, and the graph and the step table
    given the ids the tabs link to. Exactly one of each, or the page is refused: a splice that
    found nothing would leave a page that says less than it should, silently."""
    if len(_TOP.findall(page)) != 1:
        raise RuntimeError("the run page does not carry exactly one header")
    page = _TOP.sub(lambda _m: head, page, count=1)
    if not anchors:
        return page
    #: Each tab's target is an empty anchor just before its section: the section's own tag stays
    #: as the viewer draws it.
    for section in ("graph", "timeline"):
        old = f'<section data-section="{section}">'
        if page.count(old) != 1:
            raise RuntimeError(f"the run page does not carry exactly one {section} section")
        page = page.replace(old, f'<span id="{section}"></span>{old}')
    return page
