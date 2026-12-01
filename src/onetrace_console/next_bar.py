"""The Next bar on a run's unsealed page (`sealed.COMPARED`), under the step panel: where to look next, at the step
where the first difference that matters is (`step_panel`).

- Where a model call there diverges: "Next: see what the model recorded", the decode step and each run's token
  there, as recorded, and a link to the call's compare page (`model_call_pages`).
- Otherwise: "Next: see what the step recorded", and a link to the step's page.

None where the page holds no pick, or no difference matters. The page then ends with the record's own limit, the
viewer's sentence (`case.limit`).
"""

from __future__ import annotations

from onetrace_console.words import escape, named

MODEL_TITLE = "Next: see what the model recorded"
MODEL_LINE = "At decode step {n} the baseline has {a} and this run has {b}."
MODEL_GO = "Inspect model evidence"
STEP_TITLE = "Next: see what the step recorded"
STEP_LINE = "Its inputs and outputs are on its page, as recorded."
STEP_GO = "Open the step's page"


def _target(run, store, comparison) -> tuple[str, str, str, str] | None:
    """(title, line's HTML, link, link words), or None."""
    from onetrace_console import compare_view
    from onetrace_console import model_call as mc
    from onetrace_console.model_call_compare import _steps_by_name
    from onetrace_console.model_call_pages import base_name, pairs
    from onetrace_console.render import read_diff
    from onetrace_console.token_levels import _read

    got = read_diff(comparison, store)
    if got is None:
        return None
    f = compare_view.facts(got[0], got[1], comparison, store)
    marked = compare_view._noise_first(f, comparison, store)
    at = marked[2] if marked is not None else f.first
    if at is None:
        return None
    step = f.steps[at]
    b = step.b
    if b is None:
        return None
    index = str(b.get("index", ""))
    try:
        mine = next((s for s in _steps_by_name(run, store) if s["name"] == step.stage), None)
        for o in mc.outputs(mine["receipt"]) if mine is not None else []:
            name = str(o["name"])
            for p in pairs(run, store, step.stage, name, _read(mine, name)) if mine is not None else []:
                if p.comparison.key == comparison.key and p.token_at is not None and p.ta and p.tb:
                    line = escape(MODEL_LINE.format(n=p.token_at, a="@A@", b="@B@"))
                    line = line.replace("@A@", f'<code data-words="record">{named(str(p.ta[p.token_at]))}</code>')
                    line = line.replace("@B@", f'<code data-words="record">{named(str(p.tb[p.token_at]))}</code>')
                    return MODEL_TITLE, line, f"{base_name(index, name)}-compare.html", MODEL_GO
    except Exception:  # noqa: BLE001 - a call that can't be read points to the step's page instead
        pass
    if not index.isdigit():
        return None
    return STEP_TITLE, escape(STEP_LINE), f"stage-{index}.html", STEP_GO


def html(run, store, comparison) -> str:
    """The bar, or ""."""
    got = _target(run, store, comparison) if comparison is not None else None
    if got is None:
        return ""
    title, line, href, go = got
    return (
        f'<section class="next-bar" data-section="next-bar"><div><h2>{escape(title)}</h2>'
        f'<p class="next-line">{line}</p></div>'
        f'<a class="next-go" href="{escape(href, quote=True)}">{escape(go)}</a></section>'
    )


def limit() -> str:
    """The record's own limit, the viewer's sentence."""
    from onetrace_console.viewer.sentences import template

    return f'<p class="limit" data-section="limit">{escape(template("case.limit"))}</p>'


#: A dark bar across the page, in the navigation's colours; its link a filled button. On a phone the link drops under.
CSS = """
.cp section.next-bar{display:flex;align-items:center;justify-content:space-between;gap:12px 20px;flex-wrap:wrap;
  background:var(--nav-bg);color:var(--nav-on-ink);border:1px solid var(--nav-ink-faint);border-radius:var(--r-card);
  padding:14px 18px;margin:0 0 16px}
.cp section.next-bar h2{margin:0;font-size:var(--fs-body);color:var(--nav-on-ink);background:var(--nav-bg)}
.cp section.next-bar .next-line{margin:4px 0 0;font-size:var(--fs-small);color:var(--nav-ink);background:var(--nav-bg)}
.cp section.next-bar a.next-go{display:inline-block;padding:8px 14px;border-radius:var(--r-ctl);font-weight:600;
  text-decoration:none;background:var(--ok-bg);color:var(--ok-ink)}
.cp p.limit{font-size:var(--fs-small);color:var(--ink-muted);background:var(--page)}
"""
