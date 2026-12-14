"""The Overview's worklist: the runs needing attention, each once, by its first reason (`overview.needs_attention`), as one
table under a row of filters, so the page opens on what to look at first.

The order is the page's own, stated in its fold (`overview.ATTENTION_RULE`). The filters are links to the page's own
anchors, read by the stylesheet (`:target`): no script, no field, nothing sent, and each has an address to share. Each reason keeps its words
(`overview.ATTENTION_WORDS`) and its chip; the last reasons, which no check found wrong, share one filter. At most `SHOWN`
runs are listed here, the first `FIRST` of them until a filter is chosen, and every one on the list the heading's link
opens.
"""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING

from onetrace_console import chips, run_href, tones
from onetrace_console.overview import ATTENTION_KINDS
from onetrace_console.words import escape, record_href, rest, scroll_region, short_time

if TYPE_CHECKING:
    from onetrace_console.store import Store

SHOWN = 50
#: How many the page opens with, every reason together; a filter shows each of its runs.
FIRST = 10
HEAD = "Runs needing attention"
NONE = "No run needs attention by this rule."
ORDER = "How they are ordered"
ALL, OTHER, OTHER_WORDS = "all", "other", "Other reasons"
#: The reasons that share the last filter: what a run did, none of them a record that isn't settled.
OTHERS = ("last-attempt-failed", "stopped-at-a-step", "changed")
COLUMNS = ("Run", "Pipeline", "First reason", "Signed", "Open")
INVESTIGATE, RECORD = "Investigate", "Open the record"
BY_REASON = "Runs by first reason"


def group(kind: str) -> str:
    return OTHER if kind in OTHERS else kind


def _anchor(value: str) -> str:
    """A filter's anchor on the page; the section's own for every run."""
    return "needs-attention" if value == ALL else f"attention-{value}"


def _filters(listed) -> str:
    from onetrace_console.overview import ATTENTION_KINDS, ATTENTION_WORDS

    counted = Counter(group(k) for k, _ in listed)
    offered = [(ALL, "All", len(listed))]
    offered += [(k, ATTENTION_WORDS[k], counted[k]) for k in ATTENTION_KINDS if k not in OTHERS and counted[k]]
    offered += [(OTHER, OTHER_WORDS, counted[OTHER])] if counted[OTHER] else []
    anchors = "".join(f'<span id="{_anchor(value)}" class="worklist-at"></span>' for value, _w, _n in offered[1:])
    links = "".join(
        f'<a href="#{_anchor(value)}" data-filter="{value}">{escape(words)} · {n}</a>' for value, words, n in offered
    )
    return f'{anchors}<nav class="worklist-filter" data-worklist="filter" aria-label="{BY_REASON}">{links}</nav>'


def _row(kind: str, run, pipeline, store: Store) -> str:
    from onetrace_console.benchmarks import badge
    from onetrace_console.overview import ATTENTION_WORDS
    from onetrace_console.pages import run_answers, rung_chip
    from onetrace_console.pipeline_pages import named, page_href
    from onetrace_console.viewer.model import NAME_CAP

    page = run_href.page(store, run.key)
    href = f"runs/{escape(run.key, quote=True)}/{page}"
    of = f'<a href="{page_href(pipeline.label)}">{named(pipeline)}</a>' if pipeline is not None else ""
    return (
        f'<tr data-attention="{kind}" data-group="{group(kind)}"><td><a href="{href}">'
        f'<span class="mono" data-words="record">{escape(run.run_id[:NAME_CAP])}</span></a>'
        f"{rest(run.run_id, record_href(run))}{badge(store, run.key)}"
        f'<span class="note">received <time datetime="{escape(run.received_at)}" title="{escape(run.received_at)}">'
        f"{escape(short_time(run.received_at))}</time></span></td>"
        f"<td>{of}</td><td>{chips.said(ATTENTION_WORDS[kind], tone=tones.tone(tones.ATTENTION, kind))}</td>"
        f"<td>{rung_chip(run_answers(run, store)['signed'])}</td>"
        f'<td><a href="{href}">{INVESTIGATE if page == run_href.INVESTIGATE else RECORD}</a></td></tr>'
    )


def section(store: Store, before: str = "") -> str:
    """The worklist. `before`: a line about the stored runs to say above the table. Never blank: a store the rule finds
    nothing in says so."""
    from onetrace_console.overview import ATTENTION_RULE, FIRST_REASON, needs_attention, pipelines

    listed, total = needs_attention(store), len(store.runs())
    unit = "run" if total == 1 else "runs"
    heading = f"<h2>{HEAD} · {len(listed)} of {total} {unit}</h2>"
    order = (
        f'<p data-worklist="rule">{escape(FIRST_REASON)}</p>'
        f'<details class="worklist-order"><summary>{ORDER}</summary><p>{escape(ATTENTION_RULE)}</p></details>{before}'
    )
    if not listed:
        return f'<section data-section="needs-attention" id="needs-attention"><div class="head">{heading}</div>{order}<p>{NONE}</p></section>'
    of = {r.key: p for p in pipelines(store) for r in p.runs}
    rows = "".join(_row(kind, run, of.get(run.key), store) for kind, run in listed[:SHOWN])
    head = "".join(f'<th scope="col">{c}</th>' for c in COLUMNS)
    more = (
        f'<p data-worklist="more">The first {SHOWN} of {len(listed)} are listed here.</p>'
        if len(listed) > SHOWN
        else ""
    )
    return (
        f'<section data-section="needs-attention" id="needs-attention"><div class="head">{heading}'
        f'<p><a href="executions-needs-attention.html">All {len(listed)} of them</a></p></div>{order}{_filters(listed)}'
        + scroll_region(
            f'<table class="board worklist"><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>',
            "The runs needing attention",
            "worklist",
        )
        + f"{more}</section>"
    )


def _shown(value: str) -> str:
    at, chosen = f".cp #{_anchor(value)}:target", f"nav.worklist-filter a[data-filter={value}]"
    return (
        f"{at}~.scroll-frame table.worklist tbody tr:not([data-group={value}]){{display:none}}\n"
        f"{at}~.scroll-frame table.worklist tbody tr[data-group={value}]:nth-child(n){{display:table-row}}\n"
        f"{at}~{chosen}{{{_ON}}}\n"
        f"{at}~nav.worklist-filter a[data-filter={ALL}]{{{_OFF}}}"
    )


_ON = "background:var(--accent);border-color:var(--accent);color:var(--accent-ink)"
_OFF = "background:var(--surface);border-color:var(--line-node);color:var(--ink)"

CSS = (
    """
.cp nav.worklist-filter{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0 12px;padding:0;background:var(--surface)}
.cp nav.worklist-filter a{border:1px solid var(--line-node);border-radius:var(--r-ctl);padding:5px 11px;
  font-size:var(--fs-small);background:var(--surface);color:var(--ink);text-decoration:none}
.cp nav.worklist-filter a[data-filter=all]{"""
    + _ON
    + """}
.cp nav.worklist-filter a:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.cp .worklist-at{scroll-margin-top:150px}
.cp details.worklist-order>summary{font-size:var(--fs-small);color:var(--ink-muted)}
.cp [data-section=needs-attention] .scroll-label{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
.cp [data-section=needs-attention] .head p{font-size:var(--fs-small)}
.cp details.worklist-order>p{margin:4px 0 0;font-size:var(--fs-small);color:var(--ink-muted)}
.cp table.worklist td{vertical-align:top}
@media (min-width:1024px){.cp table.worklist :is(th,td){padding:8px 10px}
.cp table.worklist :is(td:nth-child(3),td:nth-child(4),.pill){white-space:nowrap}
.cp table.worklist td:first-child>.note,.cp table.worklist td:first-child>.note :is(time,.rel){display:inline;white-space:nowrap}
.cp table.worklist td:first-child>.note::before{content:"";display:block}}
.cp table.worklist :is(th,td):first-child{width:37%}
.cp table.worklist td:nth-child(2){font-size:var(--fs-small)}
.cp table.worklist td:first-child .mono{font-size:var(--fs-small)}
.cp table.worklist td:nth-child(-n+2) a:not(:hover,:focus-visible){text-decoration:none}
.cp table.worklist td:first-child>.note{display:block;font-size:var(--fs-small);color:var(--ink-muted)}
.cp table.worklist :is(th,td):last-child{white-space:nowrap}
"""
    + f".cp table.worklist tbody tr:nth-child(n+{FIRST + 1}){{display:none}}\n"
    #: A filter for each group the attention reasons fall into, in their order: a reason added there has its own.
    + "\n".join(_shown(v) for v in dict.fromkeys(group(k) for k in ATTENTION_KINDS))
    + "\n"
)
