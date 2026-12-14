"""The head of a run's unsealed page (`sealed.COMPARED`), under its trail: the run's name, "Investigate this run",
and the run the page's pick (`what_changed.choose`) compares it with; then the lead pair, the picked comparison's
finding card and, beside it, how the run was stopped (`stopped`), where it was.

The card drawn in the pair is not drawn again in the list of the run's comparisons below it. Where the page holds no
pick, the head says no comparison and the pair holds the column alone, or nothing.
"""

from __future__ import annotations

from onetrace_console import run_href
from onetrace_console.words import escape, named, record_href, rest

TITLE = "Investigate this run"
COMPARED_WITH = "Compared with"


def picked(run, store):
    """The comparison the run's pages name (`what_changed.named`), as held, or None."""
    from onetrace_console import what_changed

    return what_changed.named(run, store)


def head(run, store, comparison) -> str:
    """The eyebrow, the title, and the run compared with."""
    from onetrace_console.viewer.model import NAME_CAP

    with_ = ""
    if comparison is not None:
        other = store.get_run(comparison.run_a)
        name = other.run_id if other is not None else comparison.run_a[:12]
        with_ = (
            f'<p class="investigate-with" data-investigate="with">{escape(COMPARED_WITH)} '
            f'<a href="../{escape(comparison.run_a, quote=True)}/{run_href.page(store, comparison.run_a)}">'
            f'<span class="mono" data-words="record">{named(name)}</span></a></p>'
        )
    return (
        f'<header class="investigate" data-section="investigate">'
        #: Within the viewer's cap, the rest said in the page's own words after it (`words.named`), not in capitals.
        f'<p class="eyebrow" data-investigate="run"><span class="mono" data-words="record">'
        f"{escape(run.run_id[:NAME_CAP])}</span>{rest(run.run_id, record_href(run))}</p>"
        f"<h1>{escape(TITLE)}</h1>{with_}</header>"
    )


def lead_pair(run, store, comparison) -> str:
    """The picked comparison's card, and how the run was stopped beside it; "" where neither is drawn."""
    from onetrace_console import finding_card, stopped

    card = finding_card.render(comparison, store, on_page=False, up="../../") if comparison is not None else ""
    beside = stopped.html(run, store)
    if not (card or beside):
        return ""
    one = "" if (card and beside) else ' data-lead="one"'
    return f'<div class="lead-pair" data-section="lead-pair"{one}>{card}{beside}</div>'


#: The pair's rules: two columns, the card's twice the other's; one column at phone and tablet widths.
CSS = """
.cp header.investigate{margin:4px 0 12px}
.cp header.investigate .eyebrow>span{text-transform:uppercase}
.cp header.investigate .eyebrow{margin:0;font-size:var(--fs-small);letter-spacing:.06em;color:var(--ink-muted)}
.cp header.investigate h1{margin:2px 0 4px}
.cp header.investigate .investigate-with{margin:0;color:var(--ink-muted)}
.cp div.lead-pair{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:0;background:var(--surface);
  border:1px solid var(--ink-faint);border-radius:var(--r-card);margin:10px 0 16px;overflow:hidden}
.cp div.lead-pair[data-lead=one]{grid-template-columns:minmax(0,1fr)}
.cp div.lead-pair>section.finding-card{margin:0;border:0;border-radius:0;padding:14px 16px}
.cp div.lead-pair>aside.stopped{padding:14px 16px;border-left:1px solid var(--line);background:var(--neu-bg);
  overflow-wrap:anywhere;font-size:var(--fs-small)}
.cp div.lead-pair>aside.stopped code{font-size:var(--fs-small)}
.cp div.lead-pair>aside.stopped h2{margin:0 0 8px;font-size:var(--fs-small);letter-spacing:.06em;
  text-transform:uppercase;color:var(--ink-muted)}
.cp div.lead-pair>aside.stopped li{margin:0 0 8px}
@media (max-width:900px){.cp div.lead-pair{grid-template-columns:minmax(0,1fr)}}
@media (max-width:900px){.cp div.lead-pair>aside.stopped{border-left:0;border-top:1px solid var(--line)}}
"""
