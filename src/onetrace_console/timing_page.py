"""A run's tracing and timing: `runs/<key>/timing.html`, a page of the run's own, unsealed, linked from its receipt page.

Each step on one time line from the run's first recorded start, in the chain's order (the close receipt that ends a 0.4
chain is not a step): its offset and how long it took, from its receipt's own `time` and nothing else, and a link to its
step page; under it, the app's spans exactly as its step page shows them (`span_tree.step_section`). Times are the
recorder's own clock, as each receipt states it, and are compared with nothing here; a comparison states its own rule
for time where it uses one (`span_tree.TIMES_RULE`).
"""

from __future__ import annotations

from datetime import datetime

from onetrace_console.store import Store, StoredRun
from onetrace_console.words import escape

PAGE = "timing.html"
TITLE = "Tracing and timing"
LEAD = (
    "Each step's recorded time, from the receipts' own clock, on one time line from the run's first start; under "
    "each, the app's spans as its step page shows them. The times are the recorder's, compared with nothing here."
)
HEADING = "Steps on a time line"
NO_TIMES = "no recorded times"
BACKWARDS = "its recorded end is before its start, so it ends before it starts: no bar is drawn"
NONE_AT_ALL = "No step of this run records a start and an end, so there is no time line to draw."
RECORD = "Download <a href=\"{href}\" download>this run's record</a> to read each receipt's times yourself."

CSS = """
.cp[data-view=timing] ol.timing{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:minmax(0,1fr);
  gap:10px}
.cp[data-view=timing] ol.timing>li{display:block;background:var(--surface);border:1px solid var(--line);
  border-radius:var(--r-card);padding:10px 14px;min-width:0}
.cp[data-view=timing] .step-line{display:grid;grid-template-columns:minmax(0,1fr);gap:4px}
@media (min-width:768px){.cp[data-view=timing] .step-line{grid-template-columns:minmax(120px,220px) minmax(0,1fr)
  minmax(120px,170px);align-items:center;gap:12px}}
.cp[data-view=timing] .step-line a{overflow-wrap:anywhere;min-width:0}
.cp[data-view=timing] .bar{position:relative;display:block;height:12px;background:var(--surface-sunk);border-radius:3px}
.cp[data-view=timing] .bar i{position:absolute;top:0;bottom:0;min-width:2px;border-radius:3px;background:var(--accent)}
.cp[data-view=timing] .took{font-size:var(--fs-small);color:var(--ink-muted)}
@media (min-width:768px){.cp[data-view=timing] .took{text-align:right}}
.cp[data-view=timing] .axis{display:flex;justify-content:space-between;margin:6px 0 0;font-size:var(--fs-small);
  color:var(--ink-muted)}
"""


def _at(value) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        at = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return at if at.tzinfo is not None else None


def _ms(a: datetime, b: datetime) -> int:
    return round((b - a).total_seconds() * 1000)


def timing_body(steps: list[dict], *, spans_of) -> str:
    """The time line: `steps`, the chain's steps in order ({index, file, receipt}); `spans_of(step)`, the step page's
    span block for it. A step's times are one line, "N ms, from N ms", a time the record holds, as a size is."""
    from onetrace_console import page_cards, span_tree
    from onetrace_console.stage_pages import _stage_name, stage_page

    times = []
    for s in steps:
        t = s["receipt"].get("time") if isinstance(s.get("receipt"), dict) else None
        t = t if isinstance(t, dict) else {}
        times.append((_at(t.get("started")), _at(t.get("ended"))))
    starts = [a for a, b in times if a is not None and b is not None and b >= a]
    ends = [b for a, b in times if a is not None and b is not None and b >= a]
    if not starts:
        return f"<h2>{escape(HEADING)}</h2><p>{escape(NONE_AT_ALL)}</p>"
    zero, last = min(starts), max(ends)
    total = max(_ms(zero, last), 1)
    items = []
    for s, (a, b) in zip(steps, times):
        index, stage = str(s.get("index", "")), _stage_name(s["receipt"])
        link = f'<a href="{escape(stage_page(index), quote=True)}"><code>{escape(stage)}</code></a>'
        if a is None or b is None:
            said, bar = f'<span class="took">{escape(NO_TIMES)}</span>', ""
        elif b < a:
            said, bar = f'<span class="took">{escape(BACKWARDS)}</span>', ""
        else:
            took, at = _ms(a, b), _ms(zero, a)
            said = f'<span class="took">{took} ms, from {at} ms</span>'
            left, width = 100 * at / total, 100 * took / total
            bar = f'<span class="bar"><i style="left:{left:.2f}%;width:{width:.2f}%"></i></span>'
        items.append(
            f'<li id="time-{escape(index, quote=True)}" data-step>'
            f'<div class="step-line">{link}{bar or "<span></span>"}{said}</div>'
            + (page_cards.fold(escape(span_tree.HEADING), spans, kind="spans") if (spans := spans_of(s)) else "")
            + "</li>"
        )
    return (
        f'<h2>{escape(HEADING)}</h2><ol class="timing">{"".join(items)}</ol>'
        f'<p class="axis"><span>0 ms</span><span>{total} ms</span></p>'
    )


def render_timing(run: StoredRun, store: Store, *, generated_at: str) -> str:
    """The whole page, its frame empty for the server to fill as it does every unsealed page's."""
    from onetrace_console import span_tree
    from onetrace_console.receipt_page import _crumbs
    from onetrace_console.render import _document
    from onetrace_console.run_panels import manifest_of
    from onetrace_console.stage_pages import _files, _read, _steps
    from onetrace_console.trace_panel import trace_of, traceparent
    from onetrace_console.words import generated_footer, record_href

    steps = _steps(run, store)
    has_spans = bool(traceparent(manifest_of(run, store))) or any(trace_of(s["receipt"]) for s in steps)
    spans = span_tree.for_run(run, store) if has_spans else None
    files = _files(run, store)

    def spans_of(step: dict) -> str:
        return span_tree.step_section(spans, step["receipt"], step["file"], lambda path: _read(files, store, path))

    crumbs = _crumbs(run, store).replace("/ Receipt</p>", f"/ {escape(TITLE)}</p>")
    record = RECORD.replace("{href}", escape(record_href(run), quote=True))
    return _document(
        TITLE,
        f'<div class="cp" data-view="timing">{crumbs}<h1>{escape(TITLE)}</h1><p>{escape(LEAD)}</p>'
        f'<p data-section="record">{record}</p><section data-section="time-line">'
        f"{timing_body(steps, spans_of=spans_of)}</section>{generated_footer(generated_at)}</div>",
    )
