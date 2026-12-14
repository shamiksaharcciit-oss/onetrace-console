"""The Comparisons page's first control: one row to choose two runs, Pipeline, Run A (the baseline), Run B (the candidate)
and Compare, above the list.

Each pipeline has the form its own page has, with the same fields and the same request: a local console's by run key with the
session's CSRF token, a public console's by run id (`pipeline_pages.local_picker_of`, `visitor_compare.picker_of`). A pair
already compared opens at once, as the request always did. The pipeline chosen shows its form by the stylesheet alone: no
script; a browser without `:has()` shows every form, each under its pipeline's name. "Browse runs" opens the two-step pages,
the way in for a pipeline with more runs than a list holds. A static export presses nothing, and keeps the links alone.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from onetrace_console.words import escape

if TYPE_CHECKING:
    from onetrace_console.store import Store

HEAD = "Choose two runs"
ONE_PIPELINE = "Both runs are from one pipeline. A pair already compared opens at once."
BROWSE = "Browse runs"
ONE_RUN = "This pipeline has one run, so there is no pair to compare yet."
TOO_MANY = "This pipeline has more runs than fit here."


def _form(pipeline) -> str:
    """The pipeline's own picker's form (`_picker`, `_local_picker`), as it is there; "" where it draws none."""
    from onetrace_console.pipeline_pages import _local_picker, _picker

    found = re.search(r"<form\b.*?</form>", _picker(pipeline) or _local_picker(pipeline), re.S)
    return found.group(0) if found else ""


def section(store: Store) -> str:
    """The row; the links alone (`choose_pages.choose_links`) where no page may press anything; "" for an empty store."""
    from onetrace_console.choose_pages import choose_href, choose_links
    from onetrace_console.explain import _NO_PRESSES
    from onetrace_console.overview import pipelines
    from onetrace_console.pipeline_pages import name

    every = pipelines(store)
    if not every or _NO_PRESSES.get():
        return choose_links(store)
    #: The first pipeline with a pair to compare is chosen.
    chosen = next((p.label for p in every if len(p.runs) > 1), every[0].label)

    def said(p) -> str:
        n = name(p)
        return escape(p.label + (f" · {n}" if n else ""))

    options = "".join(
        f'<option value="{escape(p.label)}"{" selected" if p.label == chosen else ""}>{said(p)}</option>' for p in every
    )
    parts = "".join(
        f'<div class="pair" data-pair-of="{escape(p.label)}" data-runs="{len(p.runs)}"><p class="pair-name">{said(p)}</p>'
        + (_form(p) or f'<p class="note">{ONE_RUN if len(p.runs) < 2 else TOO_MANY}</p>')
        + f'<p class="note" data-choose="one-pipeline">{ONE_PIPELINE} '
        f'<a href="{escape(choose_href(p.label))}">{BROWSE}</a></p></div>'
        for p in every
    )
    shown = "".join(
        f".cp .compare-row:has(option[value={p.label}]:checked) [data-pair-of={p.label}]{{display:block}}"
        for p in every
    )
    from onetrace_console.choose_pages import _public
    from onetrace_console.compare_with_script import COMPARE_WITH_SCRIPT

    #: Run B picked, its list of runs to compare it with, each with its reason, opens under the row (`compare_with_script`):
    #: a local console's only. The forms themselves need no script; a public console's row carries none.
    listed = "" if _public() else f"<div data-compare-with-row-list hidden></div>{COMPARE_WITH_SCRIPT}"
    return (
        f'<section data-section="choose" class="compare-row"><h2>{HEAD}</h2><div class="row">'
        '<label class="compare-field pipeline"><span class="compare-label">Pipeline</span>'
        f'<select data-choose-pipeline autocomplete="off">{options}</select></label>{parts}</div>'
        f"<style>@supports selector(:has(*)){{.cp .compare-row .pair{{display:none}}{shown}}}</style>"
        f"{listed}</section>"
    )


_ROW = re.compile(r'<section data-section="choose" class="compare-row">.*?</section>', re.S)
_OF = re.compile(r'data-pair-of="([^"]+)" data-runs="(\d+)"')


def as_links(page: str) -> str:
    """`page` with the row as its links alone, for a static export, whose pages press nothing: what
    `choose_pages.choose_links` draws, from the row's own pipelines and counts."""
    from onetrace_console.choose_pages import links_section

    return _ROW.sub(lambda m: links_section([(label, int(n)) for label, n in _OF.findall(m.group(0))]), page)


CSS = """
.cp .compare-row .row{display:flex;flex-wrap:wrap;align-items:flex-start;gap:8px 12px;margin:8px 0 6px}
.cp .compare-row .compare-field.pipeline{flex:0 1 11rem}
.cp .compare-row select{font-size:var(--fs-small)}
.cp .compare-row .pair{flex:1 1 34rem;min-width:0}
.cp .compare-row .pair form{min-width:0;margin:0 0 8px}
.cp .compare-row .pair .compare-field{flex:1 1 9rem}
.cp .compare-row .pair-name{flex:0 0 100%;margin:0;font-weight:600}
@supports selector(:has(*)){.cp .compare-row .pair-name{display:none}}
.cp .compare-row .compare-label{font-size:var(--fs-small);color:var(--ink-muted)}
.cp:has(>.compare-row)>:is(p[data-list-not-sealed],p[data-section=what]){margin:0;font-size:var(--fs-small);color:var(--ink-muted)}
.cp .compare-row .note{margin:0;font-size:var(--fs-small);color:var(--ink-muted)}
@media (min-width:1024px){.cp .compare-row .row,.cp .compare-row .pair form{flex-wrap:nowrap}
.cp .compare-row .pair .compare-field{max-width:none}
.cp table[data-section=comparisons]{table-layout:fixed}
.cp table[data-section=comparisons] :is(th,td,td .mono,td time,td a){font-size:var(--fs-small)}
.cp table[data-section=comparisons] :is(th,td){padding:8px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.cp table[data-section=comparisons] :is(th,td):first-child{width:17%}
.cp table[data-section=comparisons] :is(th,td):last-child{width:6%}}
.cp table[data-section=comparisons] td:first-child{font-family:var(--font-sans)}
.cp table[data-section=comparisons] td .mono .key{font-size:12px;color:var(--ink-muted)}
"""
