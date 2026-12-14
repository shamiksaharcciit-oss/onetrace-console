"""Choose two runs: links to the comparisons this console holds, and the request for the rest.

One page per pipeline lists its runs, newest first; each picks that run as run A, the baseline. Run
A's page lists the pipeline's other runs as run B. Where this console holds a comparison of the
pair (run A the baseline, run B the candidate), the row links to it. Where it holds none, the row
says "Not compared yet" and shows the request that makes it, `POST /compare` with both keys
filled in from the store's own values. On a local console the row also has a Compare button: its
script (`compare_script`) sends that same request, with the session's CSRF token, through the same
guards as any other, and opens the comparison the console answers with. No form posts, and no GET
route makes a comparison: a GET that wrote would be the opening a cross-site request needs. Without
the script the button stays hidden and the request stays shown. A public console makes no
comparison, so it lists only the pairs it holds, has no button, and says so.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from onetrace_console import chips
from onetrace_console.render import _document, _tag, run_named
from onetrace_console.store import Store, arrival_order
from onetrace_console.viewer.model import LIST_CAP
from onetrace_console.words import escape, generated_footer, hidden_header, scroll_region, time_html

if TYPE_CHECKING:
    from onetrace_console.compare import StoredComparison

#: How a pair not compared yet is compared: on the console's page, and in a static export (`compare_script.exported`).
HOW_LOCAL = (
    "A pair not compared yet has a Compare button, which sends this console the request shown beside it, "
    "with your session's CSRF token, and opens the comparison. The request can also be sent by hand, as the "
    "operator's guide shows."
)
HOW_EXPORTED = (
    "A pair not compared yet shows its Compare disabled: comparing needs a running console. The request "
    "that makes it is shown beside it, as the operator's guide gives it."
)


#: Run A's page: its title, its state words, and the fold that holds the requests.
PAIR_TITLE = "Compare with"
PAIR_LEAD = (
    "Pick the run to compare against run A. Runs already compared with it come first, then the rest, newest first."
)
COMPARED, NOT_COMPARED = "Compared", "Not compared yet"
BY_HAND = "Send the request by hand"
CHANGE_A = "Change run A"


def choose_href(label: str) -> str:
    """The page listing a pipeline's runs as run A."""
    return f"choose-{label.lower()}.html"


def pair_href(label: str, a_key: str) -> str:
    """Run A's page: the pipeline's other runs as run B."""
    return f"choose-{label.lower()}-{a_key}.html"


def b_anchor(b_key: str) -> str:
    """The id of run B's row on run A's page, which a link naming the pair opens at."""
    return f"b-{b_key}"


def compare_request(a_key: str, b_key: str) -> str:
    """The request that compares the pair, as text: run A the baseline, run B the candidate."""
    return f"POST /compare?a={a_key}&b={b_key}"


def _public() -> bool:
    from onetrace_console.frame import rendering_public

    return rendering_public()


def held_comparisons(store: Store) -> dict[tuple[str, str], StoredComparison]:
    """(run A, run B) -> the newest comparison this console holds of the pair, in that direction."""
    from onetrace_console.render import _newest_first

    out: dict[tuple[str, str], StoredComparison] = {}
    for c in sorted(store.comparisons(), key=_newest_first):
        out.setdefault((c.run_a, c.run_b), c)
    return out


def _run_link(store: Store, key: str) -> str:
    from onetrace_console import run_href
    from onetrace_console.benchmarks import badge

    return f'<a href="runs/{_tag(key)}/{run_href.page(store, key)}">{run_named(store, key)}</a>{badge(store, key)}'


def render_choose(pipeline, store: Store, *, generated_at: str) -> str:
    """A pipeline's runs, newest first by arrival, each picking itself as run A: at most the
    console's list cap, then how many more; any run is offered as run A on its own page too."""
    runs = arrival_order(pipeline.runs, newest_first=True)
    n = len(runs)
    more = n - LIST_CAP
    runs = runs[:LIST_CAP]
    rows = "".join(
        f'<tr data-run="{_tag(r.key)}"><td>{_run_link(store, r.key)}</td>'
        f'<td class="mono">{time_html(r.received_at)}</td>'
        f'<td><a href="{_tag(pair_href(pipeline.label, r.key))}">Choose as run A</a></td></tr>'
        for r in runs
    )
    listing = scroll_region(
        '<table class="timeline" data-section="choose-a"><thead><tr>'
        "<th>Run</th><th>Arrived</th>" + hidden_header("Action") + "</tr>"
        f"</thead><tbody>{rows}</tbody></table>",
        "Runs to choose from, scrolls sideways",
        "choose-a",
    )
    if more > 0:
        from onetrace_console.viewer.sentences import template

        listing += f'<p data-section="more">{escape(template("list.more").format(n=str(more)))}</p>'
    body = [
        f'<p class="crumbs" data-section="crumbs"><a href="comparisons.html">Comparisons</a> / '
        f"{escape(pipeline.label)}</p>",
        f"<h1>Choose two runs · {escape(pipeline.label)}</h1>",
        f'<p data-section="what">{n} run{"" if n == 1 else "s"} of {escape(pipeline.label)}, newest '
        f"first by arrival, at most {LIST_CAP} of them. Choose run A, the baseline: its page lists "
        f"the other runs of {escape(pipeline.label)} as run B. Any run of {escape(pipeline.label)} "
        "can be chosen as run A from its own page.</p>",
        listing,
        generated_footer(generated_at),
    ]
    return _document(f"Choose two runs · {pipeline.label}", "\n".join(['<div class="cp">', *body, "</div>"]))


def render_pair(pipeline, a_run, store: Store, *, generated_at: str, held: dict | None = None) -> str:
    """Run A's page: each other run of the pipeline as run B, with the comparison of the two where
    this console holds one, and otherwise the request that makes it -- or, on a public console,
    only the pairs it holds."""
    from onetrace_console.pipeline_pages import named

    public = _public()
    held = held_comparisons(store) if held is None else held
    others = [r for r in arrival_order(pipeline.runs, newest_first=True) if r.key != a_run.key]
    compared = [r for r in others if (a_run.key, r.key) in held]
    #: Every pair this console holds, always, first; then the newest of the rest, at most the
    #: console's list cap, and how many more there are, in the viewer's words.
    rest = [] if public else [r for r in others if (a_run.key, r.key) not in held]
    shown = compared + rest[:LIST_CAP]
    more = len(rest) - LIST_CAP
    rows, asked = [], []
    for r in shown:
        c = held.get((a_run.key, r.key))
        if c is not None:
            cell = f'<a class="btn-secondary" href="diff/{_tag(c.key)}.html">Open the comparison</a>'
            state = "compared"
        else:
            request = compare_request(a_run.key, r.key)
            cell = (
                f'<button class="btn-secondary" data-busy="Comparing…" data-busy-wait="the comparison" type="button" hidden '
                f'data-compare-post="{_tag(request.split(" ", 1)[1])}">Compare</button> '
                f'<span data-compare-said role="status"></span>'
            )
            state = "not-compared"
            asked.append(
                f'<li data-request-of="{_tag(r.key)}">{run_named(store, r.key)}: '
                f'<code class="mono" data-command>{escape(request)}</code></li>'
            )
        rows.append(
            f'<tr data-run="{_tag(r.key)}" data-pair="{state}"><td><span id="{_tag(b_anchor(r.key))}"></span>'
            f"{_run_link(store, r.key)}</td>"
            f'<td class="value">{time_html(r.received_at)}</td>'
            f"<td>{chips.label(COMPARED if c is not None else NOT_COMPARED)}</td>"
            f"<td>{cell}</td></tr>"
        )
    label = escape(pipeline.label)
    if not others:
        listing = f'<p data-section="none">No other run of {label} is stored.</p>'
    elif not shown:
        listing = (
            f'<p data-section="none">None of the other runs of {label} has been compared with this one as run A.</p>'
        )
    else:
        listing = scroll_region(
            '<table class="timeline" data-section="choose-b"><thead><tr>'
            "<th>Run B, the candidate</th><th>Arrived</th><th>State</th>" + hidden_header("Action") + "</tr>"
            f"</thead><tbody>{''.join(rows)}</tbody></table>",
            "Runs to compare with run A, scrolls sideways",
            "choose-b",
        )
        if more > 0:
            from onetrace_console.viewer.sentences import template

            listing += f'<p data-section="more">{escape(template("list.more").format(n=str(more)))}</p>'

    if public:
        from onetrace_console.pipeline_pages import page_href

        #: The pairs already compared, and where two others are compared on request: the pipeline's own page.
        how = (
            f'<p data-section="how">This page lists the pairs already compared: {len(compared)} of the {len(others)} '
            f"other runs of {label} {'has' if len(compared) == 1 else 'have'} a comparison with this run as run A. "
            f'To compare two others, use <a href="{escape(page_href(pipeline.label))}#visitor-compare">{label}\'s page</a>.</p>'
        )
    else:
        #: The requests, one fold under the list: what a Compare button sends, for a person who sends it by hand.
        how = (
            f'<details class="record-part" data-section="by-hand"><summary>{BY_HAND}</summary>'
            f'<p data-section="how">{HOW_LOCAL}</p><ul class="plain">{"".join(asked)}</ul></details>'
            if asked
            else ""
        )
    body = [
        f'<p class="crumbs" data-section="crumbs"><a href="comparisons.html">Comparisons</a> / '
        f'<a href="{_tag(choose_href(pipeline.label))}">{named(pipeline)}</a> / {PAIR_TITLE}</p>',
        f"<h1>{PAIR_TITLE}</h1>",
        f'<p data-section="subtitle">{PAIR_LEAD}</p>',
        f'<section data-section="run-a" class="run-a"><div><p class="eyebrow">Run A, the baseline</p>'
        f"<p>{_run_link(store, a_run.key)}</p></div>"
        f'<a class="btn-secondary" href="{_tag(choose_href(pipeline.label))}">{CHANGE_A}</a></section>',
        how if public else "",
        listing,
        "" if public else how,
        f'<p class="note" data-section="listed">{len(others)} other run{"" if len(others) == 1 else "s"} of {label}; '
        f"at most {LIST_CAP} not compared yet are listed.</p>",
        generated_footer(generated_at),
    ]
    if not public and any('data-pair="not-compared"' in row for row in rows):
        from onetrace_console.compare_script import COMPARE_SCRIPT

        body.append(COMPARE_SCRIPT)
    from onetrace_console.viewer.page import NAME_CAP

    #: The run's id capped in the title, as every page caps a record word.
    return _document(f"{PAIR_TITLE} · {str(a_run.run_id)[:NAME_CAP]}", "\n".join(['<div class="cp">', *body, "</div>"]))


def links_section(pipelines: list[tuple[str, int]]) -> str:
    """One link per pipeline, (its label, how many runs), to its two-step pages; "" for none."""
    if not pipelines:
        return ""
    links = " · ".join(
        f'<a href="{_tag(choose_href(label))}">{escape(label)}, {n} run{"" if n == 1 else "s"}</a>'
        for label, n in pipelines
    )
    return (
        f'<section data-section="choose"><h2>Choose two runs</h2><p>From the runs of one '
        f"pipeline: {links}.</p></section>"
    )


def choose_links(store: Store) -> str:
    """The Comparisons page's way in where its row (`compare_row`) can't be pressed: one link per pipeline."""
    from onetrace_console.overview import pipelines

    return links_section([(p.label, len(p.runs)) for p in pipelines(store)])


CSS = """
.cp section.run-a{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px 16px}
.cp section.run-a p{margin:0;font-size:var(--fs-body);overflow-wrap:anywhere}
.cp section.run-a p.eyebrow{font-size:var(--fs-small);font-weight:600;letter-spacing:.06em;text-transform:uppercase;
  color:var(--ink-muted)}
.cp table:is([data-section=choose-a],[data-section=choose-b]) :is(td,td .mono,td time){font-size:var(--fs-small)}
.cp table:is([data-section=choose-a],[data-section=choose-b]) td{vertical-align:middle}
.cp table:is([data-section=choose-a],[data-section=choose-b]) td.value{font-family:var(--font-sans);white-space:nowrap}
.cp .scroll-frame:has(:is([data-section=choose-a],[data-section=choose-b])){background:var(--surface);border:1px solid var(--line);
  border-radius:var(--r-card);padding:10px 14px;margin:14px 0}
.cp [data-section=by-hand] code{overflow-wrap:anywhere}
.cp [data-section=by-hand] li{margin:6px 0;font-size:var(--fs-small)}
"""
