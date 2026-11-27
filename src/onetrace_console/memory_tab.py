"""A pipeline's Memory tab: `pipeline-p<N>-memory.html`, where the pipeline's runs record store state.

From the run index the pages are drawn with (`run_index.drawn_with`), never the store's records, as a step page's
lineage is drawn (`store_state._lineage`). For each store and key the pipeline's runs read or wrote, a table: one row
per read or write, in recorded time order (the step receipt's time, `run_index.recorded_at`), with its run and step,
whether it read, wrote or found nothing, the value's digest, the version where the store gave one, and the flags read
from the record (`memory_lineage.flags`). A run's rows are linked to its step's page. Equal digests in one table are
equal recorded values: the page says "equal digest", never "came from".

Above the tables: how many of the runs' inputs carry a recorded, declared trust class, with their store reads apart
(`memory_lineage.coverage`), and, per store, what it reports of its own ids and versions (`STORE_IDS`).
"""

from __future__ import annotations

from html import escape

TITLE = "Memory across its runs"
LEAD = (
    "Each store and key this pipeline's runs read or wrote, every read and write in the order its step was recorded. "
    "Rows with an equal digest hold equal recorded values: equality, not a cause."
)
#: How many rows one key's table shows; the most recent are kept, and the page says how many it leaves out.
ROWS = 200
NOT_INDEXED = "This console's run index holds no store reads or writes for these runs yet."
#: What 0.9.x's Recorder API records where a trust class isn't stated.
RECORDER_09 = (
    "Records made with onetrace 0.9.x's Recorder API record an unstated trust class as operator-authored, unmarked: "
    "such records can over-state trust."
)
#: What each store onetrace-auto 0.9.1 hooks reports of its own ids and versions, by the store's name as recorded.
STORE_IDS = (
    (
        "langgraph:InMemoryStore",
        "its id is the namespace and key, kept by digest in the key; its version is the item's updated_at, on a get",
    ),
    ("langgraph:", "its id is the namespace and key, or the thread, kept by digest in the key"),
    ("mem0:", "its id is the memory's id, kept by digest in the key; its version is updated_at, on a get"),
    ("letta:", "its id is a block's or an agent's, kept by digest in the key; a passage's version is its updated_at"),
    ("zep:", "its id is the thread's, kept by digest in the key; it reports no version"),
)
NO_IDS = "this store reports no id or version of its own here: the link is by equal digest alone"


def page_href(label: str) -> str:
    return f"pipeline-{label.lower()}-memory.html"


def _store_ids(store_name: str) -> str:
    return next((said for prefix, said in STORE_IDS if store_name.startswith(prefix)), NO_IDS)


def holds_state(pipeline, index: dict | None) -> bool:
    """Whether any of the pipeline's runs, as the index holds them, read or wrote a store."""
    if not index:
        return False
    keys = {r.key for r in pipeline.runs}
    return any(
        step.get("state_reads") or step.get("state_writes")
        for run in index.get("runs") or []
        if run.get("key") in keys
        for step in run.get("steps") or []
    )


def _rows(pipeline, index: dict) -> dict[tuple[str, str], list[tuple]]:
    """(store, key) -> each (recorded, run, step, side, entry), in recorded time order."""
    from onetrace_console import memory_lineage as ml

    keys = {r.key for r in pipeline.runs}
    out: dict[tuple[str, str], list[tuple]] = {}
    for run in index.get("runs") or []:
        if run.get("key") not in keys:
            continue
        for step in run.get("steps") or []:
            for side, member in (("read", "state_reads"), ("write", "state_writes")):
                for e in step.get(member) or []:
                    if isinstance(e, dict) and isinstance(e.get("store"), str):
                        out.setdefault((e["store"], ml._key(e)), []).append(
                            (e.get("recorded") or "", run, step, side, e)
                        )
    for rows in out.values():
        rows.sort(key=lambda r: (r[0] == "", r[0]))
    return out


def _said(side: str, e: dict) -> str:
    if side == "read":
        return "read, found nothing" if e.get("found") == "false" else "read"
    return "wrote"


def render(pipeline, store, *, generated_at: str, unheld: set[str] | None = None) -> str:
    """The pipeline's Memory tab. `unheld`: the runs that didn't hold up, read from `store` where not given."""
    from onetrace_console import memory_lineage as ml
    from onetrace_console import run_index
    from onetrace_console.pipeline_pages import _tag, named, with_tabs
    from onetrace_console.pipeline_pages import page_href as pipeline_href
    from onetrace_console.render import _document
    from onetrace_console.stage_pages import stage_page
    from onetrace_console.store_state import fingerprint_html
    from onetrace_console.words import generated_footer, scroll_region, time_html

    index = run_index.drawn_with()
    head = (
        f'<p class="crumbs" data-section="crumbs"><a href="home.html">Overview</a> / '
        f'<a href="{_tag(pipeline_href(pipeline.label))}">{escape(pipeline.label)}</a> / {escape(TITLE)}</p>'
        f'<h1>{named(pipeline)} · {escape(TITLE)}</h1><p data-section="what">{escape(LEAD)}</p>'
    )
    if index is None or index.get(run_index.LINEAGE) != "state_writes":
        body = head + f'<p data-memory-tab="not-indexed">{escape(NOT_INDEXED)}</p>' + generated_footer(generated_at)
        return with_tabs(
            _document(f"{pipeline.label} · {TITLE}", f'<div class="cp" data-view="memory-tab">{body}</div>'),
            pipeline,
            "Memory",
        )
    cov = ml.coverage(index, [r.key for r in pipeline.runs])
    found = ml.flags(index, ml.didnt_hold_up(store) if unheld is None else unheld)
    coverage = (
        f'<section data-section="memory-coverage"><h2>Trust classes</h2>'
        f'<p data-coverage="inputs">Inputs with a recorded trust class: {cov["classified"]} of {cov["inputs"]}'
        + (f" ({cov['unknown']} of unknown trust: none recorded, or marked undeclared)" if cov["unknown"] else "")
        + "."
        + "</p>"
        f'<p data-coverage="store-reads">Store reads: {cov["store_reads"]}. A store read carries no trust class in the '
        "record's format; its trust is its writer's, by lineage.</p>"
        f'<p class="nonclaim" data-coverage="recorder-09">{escape(RECORDER_09)}</p></section>'
    )
    tables = []
    stores_seen: dict[str, None] = {}
    for (store_name, key), rows in sorted(_rows(pipeline, index).items()):
        stores_seen[store_name] = None
        shown = rows[-ROWS:]
        trs = []
        for at, run, step, side, e in shown:
            flags = sorted(found.get((run["key"], str(step.get("index", "")), side, f"{store_name} {key}"), ()))
            href = f"runs/{run['key']}/{stage_page(str(step.get('index', '')))}"
            value = (
                fingerprint_html(str(e["digest"]), words="record")
                if isinstance(e.get("digest"), str)
                else '<span data-words="record">no digest recorded</span>'
            )
            #: A version that is a time (a store's updated_at) in `<time>`, as every time a page shows.
            version = time_html(str(e.get("version", "not observed")))
            trs.append(
                f'<tr data-memory-row="{escape(side, quote=True)}" data-run="{escape(run["key"], quote=True)}">'
                f"<td>{time_html(at) if at else 'not recorded'}</td>"
                f'<td><a href="{escape(href, quote=True)}"><span class="mono">{escape(str(run.get("run_id", "")))}'
                f"</span></a>, step {escape(str(step.get('index', '')))}</td>"
                f"<td>{escape(_said(side, e))}</td><td>{value}</td><td>{version}</td>"
                f"<td>{'<br>'.join(f'<span data-flag>{escape(f)}</span>' for f in flags)}</td></tr>"
            )
        left = len(rows) - len(shown)
        tables.append(
            f'<section data-memory-key="{escape(store_name + " " + key, quote=True)}"><h3>'
            f'<span class="mono">{escape(store_name)}</span>, key {fingerprint_html(key, words="record")}</h3>'
            + scroll_region(
                '<table class="board" data-section="memory-key"><thead><tr><th>Recorded</th><th>Run and step</th>'
                "<th>Read or wrote</th><th>Value</th><th>Version</th><th>Flags</th></tr></thead>"
                f"<tbody>{''.join(trs)}</tbody></table>",
                f"{store_name}, every read and write",
                "memory-key",
            )
            + (f'<p data-memory-left="{left}">The {left} earliest not shown.</p>' if left else "")
            + "</section>"
        )
    ids = "".join(
        f'<li data-store-ids="{escape(s, quote=True)}"><span class="mono">{escape(s)}</span>: {escape(_store_ids(s))}'
        "</li>"
        for s in stores_seen
    )
    body = (
        head
        + coverage
        + f'<section data-section="memory-stores"><h2>Each store\'s own ids and versions</h2><ul>{ids}</ul></section>'
        + f'<section data-section="memory-keys"><h2>Each store and key</h2>{"".join(tables)}</section>'
        + generated_footer(generated_at)
    )
    return with_tabs(
        _document(f"{pipeline.label} · {TITLE}", f'<div class="cp" data-view="memory-tab">{body}</div>'),
        pipeline,
        "Memory",
    )
