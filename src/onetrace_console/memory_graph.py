"""A run's memory across runs, hop by hop: upstream (the earlier runs that wrote what it read) and downstream (the
later runs that read what it wrote), by equal digest or equal version (`memory_lineage`), on the run's memory page
and, from one step, on that step's page.

Four views are drawn into the page, one per hop setting, 1 to 4: the view for the default (2) shows, and a link to
another view's anchor shows that one instead, by CSS alone. The setting is kept in the browser only, never in the store:
`HOPS_SCRIPT` remembers the reader's last choice and opens the page on it. Each run listed links to its step's page,
with the flags its entry carries (`memory_lineage.flags`), each a chip as the step panel draws it. The words stay "equal digest" and "equal version".
"""

from __future__ import annotations

from html import escape

#: Where the browser keeps the reader's hop setting.
HOPS_KEY = "onetrace-console-hops"
HOPS_SCRIPT = (
    "<script>(function(){var k='onetrace-console-hops';try{document.querySelectorAll('a[data-hops]').forEach("
    "function(a){a.addEventListener('click',function(){localStorage.setItem(k,a.getAttribute('data-hops'))})});"
    "var v=localStorage.getItem(k);if(v&&v!=='2'&&!location.hash&&document.getElementById('hops-'+v))"
    "location.replace('#hops-'+v)}catch(e){}})();</script>"
)
STYLE = (
    '<style>[data-hops-view]{display:none}[data-hops-view="2"]{display:block}'
    "[data-memory-graph]:has([data-hops-view]:target) [data-hops-view]{display:none}"
    "[data-memory-graph] [data-hops-view]:target{display:block}</style>"
)
HEADING = "Across runs, hop by hop"
LEAD = (
    "Upstream: the earlier runs that wrote, with an equal digest or version, what this read. Downstream: the later "
    "runs that read what this wrote. Equality of recorded values, not a cause."
)
NONE = "No recorded run, as far as this reaches."


def _item(run: dict, entry: dict, how: str, side: str, flags: set[str]) -> str:
    from onetrace_console.stage_pages import stage_page

    step = entry.get("_step", "")
    href = f"../{run['key']}/{stage_page(str(step))}" if step else f"../{run['key']}/memory.html"
    said = "wrote" if side == "write" else "read"
    from onetrace_console.step_panel import _chips

    #: Each flag a short chip in its tone, its whole words kept as the chip's title, as the step panel draws them.
    marks = _chips(flags)
    return (
        f'<li data-graph-run="{escape(run["key"], quote=True)}"><a href="{escape(href, quote=True)}">'
        f'<span class="mono" data-words="record">{escape(str(run.get("run_id", "")))}</span></a>'
        f'{", step " + escape(str(step)) if step else ""}: {said} <span class="mono">{escape(str(entry.get("store", "")))}'
        f"</span>, an equal {escape(how)}{marks}</li>"
    )


def _steps_of(index: dict) -> dict[int, str]:
    """id(entry) -> its step's index, for every indexed state entry."""
    out = {}
    for run in index.get("runs") or []:
        for st in run.get("steps") or []:
            for member in ("state_reads", "state_writes"):
                for e in st.get(member) or []:
                    out[id(e)] = str(st.get("index", ""))
    return out


def _view(index: dict, run_key: str, hops: int, step: str | None, found: dict, where: dict) -> str:
    from onetrace_console import memory_lineage as ml

    parts = []
    for name, levels, other_side in (
        ("Upstream", ml.upstream(index, run_key, hops, step), "write"),
        ("Downstream", ml.downstream(index, run_key, hops, step), "read"),
    ):
        cols = []
        for n, level in enumerate(levels, start=1):
            seen, items = set(), []
            for _mine, _entry, other, theirs, how in level:
                at = where.get(id(theirs), "")
                key = (other["key"], at, id(theirs))
                if key in seen:
                    continue
                seen.add(key)
                flags = found.get((other["key"], at, other_side, f"{theirs.get('store')} {ml._key(theirs)}"), set())
                items.append(_item(other, {**theirs, "_step": at}, how, other_side, flags))
            cols.append(f'<li data-hop="{n}"><h4>Hop {n}</h4><ul>{"".join(items)}</ul></li>')
        body = f'<ol data-graph-side="{name.lower()}">{"".join(cols)}</ol>' if cols else f"<p>{escape(NONE)}</p>"
        parts.append(f'<div data-graph="{name.lower()}"><h3>{name}</h3>{body}</div>')
    return "".join(parts)


def render(index: dict | None, run_key: str, found: dict, *, step: str | None = None) -> str:
    """The section, or "" where the index holds no store state for these runs. `found`: `memory_lineage.flags`."""
    from onetrace_console import memory_lineage as ml
    from onetrace_console import run_index

    if not index or index.get(run_index.LINEAGE) != "state_writes":
        return ""
    where = _steps_of(index)
    control = " · ".join(
        f'<a href="#hops-{h}" data-hops="{h}">{h} hop{"" if h == 1 else "s"}</a>'
        + (" (default)" if h == ml.DEFAULT_HOPS else "")
        for h in ml.HOPS
    )
    views = "".join(
        f'<div id="hops-{h}" data-hops-view="{h}"><p data-hops-shown>Showing {h} hop{"" if h == 1 else "s"}.</p>'
        f"{_view(index, run_key, h, step, found, where)}</div>"
        for h in ml.HOPS
    )
    return (
        f'<section data-section="memory-graph" data-memory-graph>{STYLE}<h2>{escape(HEADING)}</h2>'
        f"<p>{escape(LEAD)}</p><p data-hops-control>How far: {control}</p>{views}{HOPS_SCRIPT}</section>"
    )
