"""A pipeline's page, and the marks every view of a pipeline's runs draws.

A pipeline (`overview.pipelines`) is the runs that declare one stage list. Its page shows that
list as a chain, with under each stage how many of the pipeline's stored comparisons first differ
there, as each comparison's stored report reads (`overview.comparison_reading`); nothing is
compared for the page. Then its runs as tiles, oldest first: each run's "Records agree" as its own
page reads it (`records.state`), and its comparison as the Overview reads it
(`overview.vs_baseline`). Two filters, each its own page, hold exactly the runs the console's
counts hold: those whose records agree, and those that need attention. "Compare two runs" leads to
the pipeline's choice of two runs (`choose_pages`).

A mark is one run's "Records agree", told apart by shape as well as colour: a filled circle where
the records agree, a square with a cross where the run contradicts its record, a ring where it was
not checked, a diamond where it couldn't be checked, a dash where no verdict is recorded. Colour
follows the one rule (`tones.RUNG`); the words are always beside or behind it.
"""

from __future__ import annotations

from onetrace_console import chips, records, run_href, tones
from onetrace_console.render import _document, _tag
from onetrace_console.store import Store
from onetrace_console.words import escape, generated_footer, record_href, rest, scroll_region, shown_name, time_html

#: The page's views: every run, the runs whose records agree, the runs that need attention.
FILTERS = ("all", "agree", "attention")
FILTER_WORDS = {"all": "All", "agree": "Records agree", "attention": "Need attention"}

#: Each state's shape, drawn in a 14 by 14 box: `f` is filled, `s` stroked.
MARK_SHAPES = {
    records.YES: '<circle class="f" cx="7" cy="7" r="6"/>',
    records.NO: '<rect class="s" x="1.5" y="1.5" width="11" height="11"/>'
    '<path class="s" d="M4.5 4.5L9.5 9.5M9.5 4.5L4.5 9.5"/>',
    records.RULE_BROKEN: '<path class="s" d="M7 1.5L12.8 12H1.2Z"/><path class="s" d="M7 5.5V8.5"/>',
    records.NOT_CHECKED: '<circle class="s" cx="7" cy="7" r="5.2"/>',
    records.PARTLY_CHECKED: '<circle class="s" cx="7" cy="7" r="5.2"/><path class="s" d="M7 1.8V12.2"/>',
    records.COULDNT: '<path class="s" d="M7 1.5L12.5 7L7 12.5L1.5 7Z"/>',
    records.NO_VERDICT: '<path class="s" d="M2 7H12"/>',
}

#: The sentence over the legend: what a mark is.
LEGEND_LEAD = 'Each mark is one run\'s "Records agree", as its own page reads it:'
#: What a page says of a pipeline whose runs were never compared with each other.
NO_COMPARISON = "No comparison stored for this pipeline."
#: A run that no comparison holds as its candidate, but one holds as its baseline.
BASELINE_ONLY = "Baseline of a stored comparison"


def page_href(label: str, which: str = "all") -> str:
    """A pipeline's page, or one of its filters."""
    return f"pipeline-{label.lower()}.html" if which == "all" else f"pipeline-{label.lower()}-{which}.html"


def mark(state: str) -> str:
    """One run's mark, for sighted readers; its words are said beside it or by its group."""
    return (
        f'<svg class="mark" data-mark="{_tag(state)}" data-tone="{tones.tone(tones.RUNG, state)}" '
        f'viewBox="0 0 14 14" width="14" height="14" aria-hidden="true" focusable="false">'
        f"{MARK_SHAPES[state]}</svg>"
    )


def count_line(runs, store: Store) -> str:
    """The runs' states in one line: each state with runs, as a count of them all."""
    total = len(runs)
    return " · ".join(
        f"{len(rs)} of {total} {records.counted(s, rs, store)}"
        for s in records.STATES
        for rs in (records.runs_in(runs, store, s),)
        if rs
    )


def marks(runs, store: Store) -> str:
    """One mark per run, in the order given, as one image whose text is the count line."""
    return (
        f'<span class="marks" role="img" aria-label="{escape(count_line(runs, store))}">'
        + "".join(mark(records.state(r, store)) for r in runs)
        + "</span>"
    )


def legend() -> str:
    """What each mark stands for, once on a page that draws them."""
    items = "".join(f"<li>{mark(s)} {escape(records.LABEL[s])}</li>" for s in records.STATES)
    return f'<div data-section="legend"><p>{escape(LEGEND_LEAD)}</p><ul class="plain legend">{items}</ul></div>'


def name(pipeline) -> str | None:
    """The demo builder's name for the pipeline, on a public demo or the local demo's own build
    (`frame.rendering_demo_build`), and only where every one of its runs is the builder's own."""
    from onetrace_console.frame import rendering_demo_build, rendering_public

    if not (rendering_public() or rendering_demo_build()):
        return None
    from onetrace_console import demo_store

    return demo_store.name_of(r.run_id for r in pipeline.runs)


def named(pipeline) -> str:
    """The pipeline's label, and its builder's name where `name` gives one."""
    n = name(pipeline)
    return escape(pipeline.label) + (f" · <span data-name>{escape(n)}</span>" if n else "")


def chain(pipeline, counts: dict | None = None) -> str:
    """The declared stages as a chain of small boxes; with `counts`, each stage's number of
    first differences under it."""
    items = []
    #: A stage is marked by its place in the declared list: its name is shown shortened, and a
    #: list of long names written whole into each mark made the page megabytes.
    for i, s in enumerate(pipeline.stages):
        n = "" if counts is None else f'<span class="n">{counts[s]}</span>'
        attrs = "" if counts is None else f' data-stage="{i}" data-first-differences="{counts[s]}"'
        items.append(f'<li{attrs}><span class="stage">{escape(shown_name(s))}</span>{n}</li>')
    more = ""
    if pipeline.more:
        from onetrace_console.viewer.sentences import template

        more = f'<li class="more">{escape(template("list.more").format(n=str(pipeline.more)))}</li>'
    return f'<ol class="chain" data-section="stage-chain">{"".join(items)}{more}</ol>'


#: The Overview's heading over the pipeline cards.
CARDS_HEADING = "Each pipeline's runs"
#: A card's last line: the newest of its runs, as the pipelines table's last column names it.
LATEST_RECEIVED = "Latest received by this console:"


#: The line under a pipeline's card that opens its Memory tab, on each card whose pipeline has one. The Overview
#: mockup (screen 01) has no place for it, so it is one line on the card (map row 01).
MEMORY_LINK = "Memory across runs"


def memory_line(pipeline) -> str:
    """The card's line to its pipeline's Memory tab, where the console draws one (`memory_tab.holds_state`, the test
    the pages drawn use, so the Overview links every memory page drawn and no other); "" where it draws none."""
    from onetrace_console import memory_tab, run_index

    if not memory_tab.holds_state(pipeline, run_index.drawn_with()):
        return ""
    return f'<p data-line="memory"><a href="{_tag(memory_tab.page_href(pipeline.label))}">{escape(MEMORY_LINK)}</a></p>'


def card(pipeline, store: Store) -> str:
    """One pipeline on the Overview, the card one link to its page: its label (and its
    builder's name on a public demo), its declared stages, its run count, one mark per run in the
    order the console received them, and its states in one line. Under it, on a pipeline with a Memory tab, a line
    to that tab (`memory_line`), outside the card's own link."""
    n = len(pipeline.runs)
    mem = memory_line(pipeline)
    return (
        f'<div class="pcell{" mem" if mem else ""}">'
        f'<a class="pcard" data-pipeline-card="{_tag(pipeline.label)}" '
        f'href="{_tag(page_href(pipeline.label))}">'
        f"<h3>{named(pipeline)}</h3>{chain(pipeline)}"
        f'<p data-line="runs">{n} run{"" if n == 1 else "s"}</p>{marks(pipeline.runs, store)}'
        f'<p data-line="count">{escape(count_line(pipeline.runs, store))}</p>'
        f'<p data-line="latest">{escape(LATEST_RECEIVED)} {time_html(max(r.received_at for r in pipeline.runs))}</p></a>'
        f"{mem}</div>"
    )


def cards_section(store: Store) -> str:
    """The Overview's pipeline cards, in pipeline id order, with the legend once above them."""
    from onetrace_console.overview import pipelines

    found = pipelines(store)
    if not found:
        return ""
    return (
        f'<section data-section="pipeline-cards" id="pipeline-cards"><div class="head">'
        f"<h2>{escape(CARDS_HEADING)}</h2></div>{legend()}"
        f'<div class="pcards">{"".join(card(p, store) for p in found)}</div></section>'
    )


def held(pipeline, store: Store) -> list:
    """The stored comparisons of two of the pipeline's runs."""
    keys = {r.key for r in pipeline.runs}
    return [c for c in store.comparisons() if c.run_a in keys and c.run_b in keys]


def stage_counts(pipeline, store: Store) -> tuple[dict, int, int, int]:
    """(stage -> first differences there, comparisons, found none, couldn't be read)."""
    from onetrace_console.overview import comparison_reading

    counts = {s: 0 for s in pipeline.stages}
    same = unread = 0
    comparisons = held(pipeline, store)
    for c in comparisons:
        state, stages, _ = comparison_reading(c, store)
        if state == "changed":
            for s in stages:
                if s in counts:
                    counts[s] += 1
        elif state == "same":
            same += 1
        else:
            unread += 1
    return counts, len(comparisons), same, unread


def run_line(run, store: Store) -> str:
    """The run's comparison in one line, as the Overview reads it; a run only ever a stored
    comparison's baseline says so."""
    from onetrace_console.overview import vs_baseline

    state, words = vs_baseline(run, store)
    if state == "not-compared" and any(c.run_a == run.key for c in store.comparisons()):
        return BASELINE_ONLY
    if state == "changed":
        from onetrace_console import noise
        from onetrace_console.pages import latest_as_candidate

        latest = latest_as_candidate(run, store)
        got = noise.moved(latest, store) if latest is not None else None
        if got is not None:
            _raw, paths, aside = got
            words += " " + NOISE_RUN.format(on=_on(paths), aside=aside or NOISE_RUN_NONE)
    return words


#: Where the pipeline's noise marks move a comparison's first difference, the card's last line (the
#: mockup's, screen 22) and each run's line in the runs table, from the stored comparisons and the pipeline's marks.
NOISE_CARD = "{who} first differ at {raw} on {on}. Noise aside, see each comparison."
NOISE_RUN = "· on {on} · noise aside: {aside}"
NOISE_RUN_NONE = "no difference"


def _on(paths: list[str]) -> str:
    if not paths:
        return "fields marked as noise"
    return ", ".join(paths) + (", a field marked as noise" if len(paths) == 1 else ", fields marked as noise")


def noise_card_line(pipeline, store: Store) -> str:
    """The first-differences card's line where noise moves its comparisons' first differences: "Both first differ at
    read_invoice on read_at, a field marked as noise. …"; "" where it moves none."""
    from onetrace_console import noise

    held_ = held(pipeline, store)
    moved = [m for m in (noise.moved(c, store) for c in held_) if m is not None]
    if not moved:
        return ""
    raws = sorted({m[0] for m in moved})
    paths = sorted({p for m in moved for p in m[1]})
    n, total = len(moved), len(held_)
    who = ("Both" if n == 2 else f"All {n}") if n == total and n > 1 else ("It" if total == 1 else f"{n} of {total}")
    return NOISE_CARD.format(who=who, raw=", ".join(raws), on=_on(paths))


def runs_of(pipeline, store: Store, which: str) -> list:
    """The pipeline's runs a filter holds, oldest first: the console's own counts' runs."""
    if which == "agree":
        return list(records.runs_in(pipeline.runs, store, records.YES))
    if which == "attention":
        from onetrace_console.overview import attention_kind

        return [r for r in pipeline.runs if attention_kind(r, store) is not None]
    return list(pipeline.runs)


#: The card over a pipeline's runs: where its stored comparisons first differ, a tile a declared step.
FIRST_HEAD = "Where comparisons first differ"
FIRST_LEAD = "Of this pipeline's {n} stored comparison{s}, as each stored report reads: under each step, how many first differ there."

#: The runs table's columns: the run's number, its name (oldest first), its "Records agree" as a chip, and its
#: comparison in one line, as the Overview reads it.
RUN_COLUMNS = ("#", "Run, oldest first", "Verdict", "Against its baseline")
STOPPED_AT = "stopped at {stage}"


def verdict_chip(run, store: Store) -> str:
    """A run's "Records agree" as its own page reads it (`records.said`), as a chip in its rung's tone, and where the
    run stopped at a step by its own rule, that step."""
    from onetrace_console.overview import declined

    state = records.state(run, store)
    words = records.said(run, store)
    stop = declined(run)
    if stop is not None:
        words += " · " + STOPPED_AT.format(stage=stop["stage"])
    head = records.CHIP_WORD[state]
    rest = words[len(records.LABEL[state]) :]
    return chips.said(head + rest, tone=tones.tone(tones.RUNG, state), attrs=f' data-verdict="{_tag(state)}"')


def _row(i: int, run, store: Store) -> str:
    from onetrace_console.benchmarks import badge
    from onetrace_console.viewer.model import NAME_CAP

    return (
        f'<tr data-run="{_tag(run.key)}" data-state="{_tag(records.state(run, store))}">'
        f'<td class="n">{i}</td>'
        f'<td><a href="runs/{_tag(run.key)}/{run_href.page(store, run.key)}"><span class="mono" data-words="record">'
        f"{escape(run.run_id[:NAME_CAP])}</span></a>"
        + rest(run.run_id, record_href(run))
        + badge(store, run.key)
        + f'</td><td data-line="state">{verdict_chip(run, store)}</td>'
        f'<td data-line="vs">{escape(run_line(run, store))}</td></tr>'
    )


def _runs_table(rows: list, store: Store) -> str:
    head = "".join(f'<th scope="col">{escape(c)}</th>' for c in RUN_COLUMNS)
    return scroll_region(
        f'<table class="board runs-list" data-section="runs"><thead><tr>{head}</tr></thead>'
        f"<tbody>{''.join(_row(i, r, store) for i, r in rows)}</tbody></table>",
        "This pipeline's runs",
        "pipeline-runs",
    )


#: The runs table's look: the run's name in mono, not underlined until pointed at.
CSS = """
.cp section.first-differ{margin:16px 0;padding:16px;border:1px solid var(--line);border-radius:var(--r-card);
  background:var(--surface);color:var(--ink)}
.cp section.first-differ h2{margin:0 0 4px;font-size:var(--fs-body)}
.cp section.first-differ p.sub{margin:0 0 12px;font-size:var(--fs-small);color:var(--ink-muted);background:var(--surface)}
.cp section.first-differ ol.chain{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px;
  margin:0;padding:0;list-style:none}
.cp section.first-differ ol.chain>li{display:flex;flex-direction:column;gap:4px;margin:0;padding:10px 12px;
  border:1px solid var(--line);border-radius:var(--r-ctl);background:var(--surface-sunk);color:var(--ink)}
.cp section.first-differ ol.chain .stage{font-family:var(--font-mono);font-size:var(--fs-small);border:0;padding:0}
.cp section.first-differ ol.chain .n{font-weight:700;font-size:var(--fs-body)}
.cp table.runs-list td>a{text-decoration:none}
.cp table.runs-list td>a:hover{text-decoration:underline}
"""


def _picker(pipeline) -> str:
    """On a public console's pipeline page: Compare's picker of two of its runs (`visitor_compare`)."""
    from onetrace_console.frame import rendering_public

    if not rendering_public():
        return ""
    from onetrace_console.visitor_compare import picker

    return picker(pipeline)


#: A local console's picker (console 0.6.1 item 4): its heading, labels and button.
LOCAL_PICKER_HEAD = "Compare two runs"
#: What screen 22 doesn't draw, kept whole under "The pipeline's full record" (`full_record.fold`): the row of links to
#: the pipeline's other pages, and "Compare two runs", a public console's form or a local console's.
FOLDED = ("compare", "visitor-compare", "local-compare")
#: The row of links' summary: it has no heading of its own.
LINKS_HEAD = "This pipeline's other pages"
LOCAL_PICKER_WORDS = (
    "Choose a baseline and a candidate from this pipeline's runs, oldest first as this console "
    "received them. Compare makes the comparison, or opens it where this console holds it."
)
LOCAL_PICKER_BUTTON = "Compare"


def _local_picker(pipeline) -> str:
    """On a local console's pipeline page: two dropdowns of its runs, by name and arrival time, posting
    `POST /compare` with the run keys and the session's CSRF token (filled as the page is served,
    `CSRF_SLOT`), through the same guards as the Compare buttons; no GET makes a comparison. Not on a
    public console (which has its own picker) nor on a static export, whose pages press nothing; and
    not for a pipeline over the list cap, whose two-step pages stay."""
    from onetrace_console.explain import _NO_PRESSES
    from onetrace_console.frame import rendering_public
    from onetrace_console.store import arrival_order

    if rendering_public() or _NO_PRESSES.get():
        return ""
    runs = arrival_order(pipeline.runs, newest_first=False)
    return local_picker_of([(r.key, r.run_id, str(r.received_at)) for r in runs])


def local_picker_of(runs: list[tuple[str, str, str]], chosen: tuple[str, str] = ("", ""), *, before: str = "") -> str:
    """A local console's picker of two runs of one pipeline, each (key, run id, received), oldest first: the last two
    chosen unless `chosen` names two keys it offers. `before`: drawn above the form, in its section. "" where there are
    fewer than two runs, or more than the list cap."""
    from onetrace_console.frame import CSRF_SLOT
    from onetrace_console.viewer.model import LIST_CAP, NAME_CAP

    if len(runs) < 2 or len(runs) > LIST_CAP:
        return ""
    keys = [k for k, _r, _w in runs]
    at = (
        (keys.index(chosen[0]), keys.index(chosen[1]))
        if chosen[0] in keys and chosen[1] in keys
        else (len(runs) - 2, len(runs) - 1)
    )

    def select(name: str, label: str, chosen: int) -> str:
        options = "".join(
            f'<option value="{_tag(key)}"{" selected" if i == chosen else ""}>'
            f"{escape(run_id[:NAME_CAP])} · {escape(received.replace('T', ' '))}</option>"
            for i, (key, run_id, received) in enumerate(runs)
        )
        #: One field: the label's words above its own select (`compare-field`).
        return (
            f'<label class="compare-field"><span class="compare-label">{escape(label)}</span>'
            f'<select name="{name}" required>{options}</select></label>'
        )

    return (
        f'<section id="local-compare" data-section="local-compare" class="visitor-compare">'
        f"<h2>{escape(LOCAL_PICKER_HEAD)}</h2><p>{escape(LOCAL_PICKER_WORDS)}</p>{before}"
        f'<form method="post" action="/compare" data-local-compare>{CSRF_SLOT}'
        f"{select('a', 'Baseline (run A)', at[0])}{select('b', 'Candidate (run B)', at[1])}"
        f'<button class="btn-primary" data-busy="Comparing…" data-busy-wait="the comparison" type="submit">{escape(LOCAL_PICKER_BUTTON)}</button></form></section>'
    )


def _memory_link(pipeline) -> str:
    """ " · Memory across its runs", where its runs read or wrote a store, as the index the pages are drawn with
    holds them (`memory_tab`)."""
    from onetrace_console import memory_tab, run_index

    if not memory_tab.holds_state(pipeline, run_index.drawn_with()):
        return ""
    return (
        f' · <a href="{_tag(memory_tab.page_href(pipeline.label))}" data-link="memory">{escape(memory_tab.TITLE)}</a>'
    )


#: A pipeline's tabs, each a link to its existing address: its runs, its memory where its runs hold store state, its
#: drift, the first run to leave its reference, and its noise fields.
TABS = ("Runs", "Memory", "Drift", "First to leave the reference", "Noise fields")
#: Over the title of a pipeline's page.
EYEBROW = "Pipeline"
SUBTITLE = "{n} run{s} declaring these steps, oldest first as this console received them."


def tabs(pipeline, current: str, *, up: str = "") -> str:
    """The pipeline's tabs, `current` marked as the page the reader is on; `up` is the way from the page to the site's
    root."""
    from onetrace_console import bisect_page, drift, memory_tab, run_index

    hrefs = {
        "Runs": page_href(pipeline.label),
        "Memory": memory_tab.page_href(pipeline.label)
        if memory_tab.holds_state(pipeline, run_index.drawn_with())
        else "",
        "Drift": drift.page_href(pipeline.label),
        "First to leave the reference": bisect_page.page_href(pipeline.label),
        "Noise fields": f"pipelines/{pipeline.label.lower()}/noise",
    }
    links = "".join(
        f'<a href="{up}{_tag(hrefs[name])}" data-pipeline-tab="{escape(name)}"'
        + (' aria-current="page"' if name == current else "")
        + f">{escape(name)}</a>"
        for name in TABS
        if hrefs[name]
    )
    return f'<nav class="pipeline-tabs" data-section="pipeline-tabs" aria-label="This pipeline">{links}</nav>'


def with_tabs(page: str, pipeline, current: str, *, up: str = "") -> str:
    """`page` with the pipeline's tabs right under its crumbs, or first in its view where it has none."""
    import re

    drawn = tabs(pipeline, current, up=up)
    m = re.search(r'<p class="crumbs" data-section="crumbs">.*?</p>', page, re.S)
    if m:
        return page[: m.end()] + drawn + page[m.end() :]
    m = re.search(r'<div class="cp"[^>]*>', page)
    return page[: m.end()] + drawn + page[m.end() :] if m else page


def render_pipeline(pipeline, store: Store, *, generated_at: str, which: str = "all") -> str:
    """The pipeline's page, or one of its filters."""
    from onetrace_console import fingerprint_change, page_head
    from onetrace_console.bisect_page import TITLE as BISECT
    from onetrace_console.bisect_page import page_href as bisect_href
    from onetrace_console.choose_pages import choose_href
    from onetrace_console.drift import page_href as drift_href

    counts, n_held, same, unread = stage_counts(pipeline, store)
    if n_held:
        said = (
            FIRST_LEAD.format(n=n_held, s="" if n_held == 1 else "s")
            + (f" {same} found no difference." if same else "")
            + (f" {unread} couldn't be read." if unread else "")
        )
    else:
        said = NO_COMPARISON
    number = {r.key: i for i, r in enumerate(pipeline.runs, start=1)}
    shown = runs_of(pipeline, store, which)
    filters = " · ".join(
        (
            f'<a href="{_tag(page_href(pipeline.label, f))}" aria-current="page">{FILTER_WORDS[f]}</a>'
            if f == which
            else f'<a href="{_tag(page_href(pipeline.label, f))}">{FILTER_WORDS[f]}</a>'
        )
        for f in FILTERS
    )
    n = len(pipeline.runs)
    body = [
        f'<p class="crumbs" data-section="crumbs"><a href="pipelines.html">Pipelines</a> / {named(pipeline)}</p>',
        page_head.eyebrow(EYEBROW, "Pipelines"),
        f"<h1>{named(pipeline)}</h1>",
        f'<p class="sub" data-section="what">{escape(SUBTITLE.format(n=n, s="" if n == 1 else "s"))}</p>',
        f'<p data-section="compare"><a href="{_tag(choose_href(pipeline.label))}" '
        'data-link="compare">Compare two runs</a> · '
        f'<a href="{_tag(drift_href(pipeline.label))}" data-link="drift">Drift across its runs</a> · '
        f'<a href="{_tag(bisect_href(pipeline.label))}" data-link="bisect">{escape(BISECT)}</a> · '
        f'<a href="pipelines/{_tag(pipeline.label.lower())}/noise" data-link="noise">Noise fields</a> · '
        f'<a href="pipelines/{_tag(pipeline.label.lower())}/fields" data-link="fields">Search runs by a field</a>'
        + _memory_link(pipeline)
        + "</p>",
        f'<section class="first-differ" data-section="first-differ"><h2>{escape(FIRST_HEAD)}</h2>'
        f'<p class="sub" data-section="first-differences">{escape(said)}</p>{chain(pipeline, counts)}'
        + (
            f'<p class="note" data-section="first-differ-noise">{escape(line)}</p>'
            if (line := noise_card_line(pipeline, store))
            else ""
        )
        + "</section>",
        #: Where the model identity its runs' model-call records state changed, run to run (`fingerprint_change`).
        fingerprint_change.section(pipeline.runs, store, lambda r: f"runs/{_tag(r.key)}/{run_href.page(store, r.key)}"),
        _picker(pipeline),
        _local_picker(pipeline),
        f'<p data-section="filters">Show: {filters}</p>',
        f'<p data-section="shown">{len(shown)} of {n} run{"" if n == 1 else "s"} shown.</p>',
        _runs_table([(number[r.key], r) for r in shown], store),
        #: Tokens and cost per model across the pipeline's runs, through the run index (`usage`).
        usage_section([r.key for r in pipeline.runs]),
        page_head.truth(),
        generated_footer(generated_at),
    ]
    from onetrace_console import full_record

    folded = full_record.fold(
        "\n".join(body),
        names=FOLDED,
        head=full_record.PIPELINE_HEAD,
        before=(r'<p class="note" data-section="truth"', r"<footer>"),
        summaries={"compare": LINKS_HEAD},
    )
    return with_tabs(_document(f"Pipeline · {pipeline.label}", f'<div class="cp">\n{folded}\n</div>'), pipeline, "Runs")


# --------------------------------------------------------------- the public demo's way in

#: The way in's words.
WAY_IN_HEAD = "Start with a pipeline whose records agree"
CAUGHT_HEAD = "Then see what onetrace catches"
CAUGHT_LEAD = (
    "These runs were broken on purpose when this demo was built. Each shows what was done "
    "to it, and what its own page reads from its record."
)
#: Below the heading: the planted runs whose every reading is the clean one.
NOT_FLAGGED_HEAD = "Also planted, and not flagged by any check:"
#: The planted runs' tables' columns.
PLANTED_COLUMNS = ("Run", "What was done to it", "What its page reads")
ALL_PIPELINES = "See all pipelines"
#: The way in's section on a run a check flags with nothing planted (`demo_store.NOT_PLANTED`).
NOT_PLANTED_HEAD = "Flagged, and not planted"
#: The way in's line on Compare (`visitor_compare`): what it does, and its limits.
COMPARE_HEAD = "Compare two runs yourself"
COMPARE_LEAD = (
    "Each pipeline's page can compare two of its runs on this demo's server: the SDK's "
    "verbs on the two runs as recorded, as the demo compared its own pairs when it was "
    "built. No model, no network and no explanation; a pair compared before opens at once. "
    "At most {per_minute} new comparisons a minute for everyone, one at a time from each "
    "visitor; over that the page says busy, and nothing is queued. Your choice of pair is "
    "logged with the time it took; nothing else you send is read or kept."
)


def first_pipeline(store: Store):
    """The pipeline with the most runs whose every run's records agree (`records.state`), the
    lower id first on a tie; None where no pipeline's runs all agree."""
    from onetrace_console.overview import pipelines

    clean = [p for p in pipelines(store) if all(records.state(r, store) == records.YES for r in p.runs)]
    return max(clean, key=lambda p: (len(p.runs), -int(p.label[1:])), default=None)


def flagged(run, store: Store) -> bool:
    """At least one of a planted run's readings is not the clean one: its records do not agree,
    its signer reads other than Yes, or it needs attention."""
    from onetrace_console.overview import attention_kind
    from onetrace_console.pages import run_answers

    return (
        records.state(run, store) != records.YES
        or run_answers(run, store)["signed"] != "yes"
        or attention_kind(run, store) is not None
    )


def _caught(run, line: str, signing: bool, store: Store) -> str:
    """One planted run, a row of three cells: its link; the builder's line; one badge, the run's
    "Records agree" state with its mark and words, and, where the plant is about signing, the
    signing result as its own page reads it (`pages.run_answers`, in the runs list's words)."""
    from onetrace_console.pages import run_answers
    from onetrace_console.viewer.model import NAME_CAP
    from onetrace_console.viewer.sentences import template

    state = records.state(run, store)
    signed = run_answers(run, store)["signed"]
    sign = (
        f' · <span data-signed="{_tag(signed)}">Signed by a known recorder: '
        f"{escape(template('rung.state.' + signed.replace('-', '_')))}</span>"
        if signing
        else ""
    )
    return (
        f'<tr data-planted="{_tag(run.key)}"><td><a href="runs/{_tag(run.key)}/{run_href.page(store, run.key)}">'
        f'<span class="mono" data-words="record">{escape(run.run_id[:NAME_CAP])}</span></a>'
        f"{rest(run.run_id, record_href(run))}</td><td>{escape(line)}</td>"
        f'<td><span data-reading="{_tag(state)}">{mark(state)} {escape(records.said(run, store))}</span>'
        f"{sign}</td></tr>"
    )


#: The Overview's line naming the run to open for a run's Authorization page (`demo_store.AUTHORIZATION_EXAMPLE`).
AUTHORIZATION_EXAMPLE_LINE = "A run's Authorization page, with a gated step and the decision it cites:"


def _authorization_example(by_id: dict) -> str:
    """The line naming the demo's run whose Authorization page shows a gated step; none where the store lacks it."""
    from onetrace_console import demo_store

    run = by_id.get(demo_store.AUTHORIZATION_EXAMPLE)
    if run is None:
        return ""
    return (
        f'<p data-section="authorization-example">{escape(AUTHORIZATION_EXAMPLE_LINE)} '
        f'<a href="runs/{escape(run.key)}/authorization.html"><span class="mono" data-words="record">'
        f"{escape(run.run_id)}</span></a></p>"
    )


def _planted_table(group: str, label: str, rows: str) -> str:
    """The planted runs of one group, a table of the three columns; on a narrow screen its rows
    stack, each cell under its column's header (`words.scroll_region`)."""
    from onetrace_console.words import scroll_region

    head = "".join(f'<th scope="col">{escape(c)}</th>' for c in PLANTED_COLUMNS)
    return scroll_region(
        f'<table class="board" data-group="{group}"><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>',
        label,
        f"planted-{group}",
    )


def _not_planted(run, line: str, store: Store) -> str:
    """One run a check flags with nothing planted: its link, and the builder's line on why the flag is real."""
    from onetrace_console.viewer.model import NAME_CAP

    return (
        f'<p data-not-planted="{_tag(run.key)}"><a href="runs/{_tag(run.key)}/{run_href.page(store, run.key)}">'
        f'<span class="mono" data-words="record">{escape(run.run_id[:NAME_CAP])}</span></a>'
        f"{rest(run.run_id, record_href(run))}: {escape(line)}</p>"
    )


def way_in(store: Store) -> str:
    """The public demo's Overview, after every section any console draws: the pipeline whose every run's records agree,
    then every run the demo builder broke on purpose, then a link to all pipelines. Nothing on a local
    console, nor on a public one whose runs are not the builder's."""
    from onetrace_console.frame import rendering_public

    if not rendering_public():
        return ""
    from onetrace_console import demo_store

    by_id = {r.run_id: r for r in store.runs()}
    specs = [s for s in demo_store.runs() if demo_store.planted(s)]
    if any((s.run_id or s.folder) not in by_id for s in specs):
        return ""
    out = []
    first = first_pipeline(store)
    if first is not None:
        n = len(first.runs)
        out.append(
            f'<section data-section="way-in" data-pipeline="{_tag(first.label)}">'
            f"<h2>{escape(WAY_IN_HEAD)}</h2><h3>{named(first)}</h3>{chain(first)}"
            f"{marks(first.runs, store)}"
            f'<p data-line="count">{escape(count_line(first.runs, store))}</p>'
            f'<p><a href="{_tag(page_href(first.label))}">See its {n} run{"" if n == 1 else "s"}</a></p>'
            "</section>"
        )
    rows = [(by_id[s.run_id or s.folder], demo_store.PLANTED[s.folder], demo_store.about_signing(s)) for s in specs]
    caught = "".join(_caught(r, line, sg, store) for r, line, sg in rows if flagged(r, store))
    quiet = "".join(_caught(r, line, sg, store) for r, line, sg in rows if not flagged(r, store))
    out.append(
        f'<section data-section="planted"><h2>{escape(CAUGHT_HEAD)}</h2>'
        f"<p>{escape(CAUGHT_LEAD)}</p>{_planted_table('caught', 'The planted runs a check flags', caught)}"
        + (
            f'<div data-section="not-flagged"><p>{escape(NOT_FLAGGED_HEAD)}</p>'
            f"{_planted_table('not-flagged', 'The planted runs no check flags', quiet)}</div>"
            if quiet
            else ""
        )
        + _authorization_example(by_id)
        + "</section>"
    )
    real = [
        (by_id[s.run_id or s.folder], demo_store.NOT_PLANTED[s.folder])
        for s in demo_store.runs()
        if s.folder in demo_store.NOT_PLANTED and (s.run_id or s.folder) in by_id
    ]
    if real:
        out.append(
            f'<section data-section="not-planted"><h2>{escape(NOT_PLANTED_HEAD)}</h2>'
            + "".join(_not_planted(r, line, store) for r, line in real)
            + "</section>"
        )
    from onetrace_console.visitor_compare import PER_MINUTE

    to = (
        f' <a href="{_tag(page_href(first.label))}#visitor-compare">Compare two runs of {escape(first.label)}</a>'
        if first is not None
        else ""
    )
    out.append(
        f'<section data-section="visitor-compare-lead"><h2>{escape(COMPARE_HEAD)}</h2>'
        f"<p>{escape(COMPARE_LEAD.format(per_minute=PER_MINUTE))}{to}</p></section>"
    )
    out.append(f'<p data-section="all-pipelines"><a href="#pipeline-cards">{escape(ALL_PIPELINES)}</a></p>')
    return "".join(out)


def usage_section(keys: list[str]) -> str:
    """The pipeline's tokens and cost across its runs (`usage.pipeline_section`)."""
    from onetrace_console import usage

    return usage.pipeline_section(keys)
