"""The run's steps in order on its unsealed page (`sealed.COMPARED`), under the finding card: "Follow the execution".

Each declared step in the run's order, with its number, its name and its state against the run the page's pick
compares it with (`investigate.picked`), linked to its panel below (`step_panel`) where both runs hold it. Each state is read from
the comparison and the run's own record, never inferred:
- "Noise only": the step differs only in fields its pipeline marks noise (`noise._noise_only`);
- "First difference": where the first difference that matters is (`compare_view._noise_first`, the record's first
  where no field is marked);
- "Differs", "Same", "Couldn't check": the comparison's own verdict for the step, in the chip table's words ("changed
  after it" is "Differs", "same again" is "Same"); "Same" too for one it calls "same again" before the first
  difference that matters, noise set aside, as nothing but noise differs before it;
- "Stopped by policy": the step's own receipt records it refused, for a policy's or the plan's reason
  (`overview.refused_by_policy`); any other refusal is "Couldn't check", with the reason its receipt records beside;
- "Did not run": a declared step the run holds no receipt for.

Where the page holds no pick, there is no strip.
"""

from __future__ import annotations

from onetrace_console import chips
from onetrace_console.words import escape

TITLE = "Follow the execution"
NOTE = "Each step of this run in order, against {run}. Pick one to see what it recorded, below."
STEP = "Step {n}"
#: Above the mark where the first difference that matters is; its chip under it says "First difference".
FIRST_TAG = "First diff"
STATES = {
    "noise-only": ("Noise only", "neu"),
    "same": ("Same", "ok"),
    "first": ("First difference", "cc"),
    "changed": ("Differs", "cc"),
    "reconverged": ("Same", "ok"),
    "couldnt-check": ("Couldn't check", "neu"),
    "refused": ("Stopped by policy", "neu"),
    "refused-other": ("Couldn't check", "neu"),
    "not-run": ("Did not run", "neu"),
}
LEGEND = {
    "same": "Same as the baseline",
    "differs": "Differs",
    "stopped": "Stopped by its own rule",
    "quiet": "Noise only, or did not run",
}
#: Each state's icon in its mark (`viewer.graph.ICONS`, the graph's own), for the eye only: the words are beside it.
ICON_OF = {
    "noise-only": "page",
    "same": "tick",
    "first": "bolt",
    "changed": "bolt",
    "reconverged": "tick",
    "couldnt-check": "question",
    "refused": "no-entry",
    "refused-other": "question",
    "not-run": "empty",
}
_VERDICT = {"same": "same", "downstream": "changed", "reconverged": "reconverged", "COULD NOT CHECK": "couldnt-check"}


def _outcome(receipt: dict | None) -> str:
    oc = (receipt or {}).get("outcome")
    return str(oc.get("class", "")) if isinstance(oc, dict) else ""


def steps(run, store, comparison) -> list[tuple[str, str, str, str, str]]:
    """[(number, step name, state, its page or "", the reason a refusal records)] for `run`'s declared steps against
    `comparison`."""
    from onetrace_console import compare_view, noise
    from onetrace_console.overview import refused_by_policy
    from onetrace_console.render import read_diff

    got = read_diff(comparison, store)
    if got is None:
        return []
    f = compare_view.facts(got[0], got[1], comparison, store)
    marked = compare_view._noise_first(f, comparison, store)
    first = marked[2] if marked is not None else f.first
    fields = marked[1] if marked is not None else []
    held: dict[str, tuple[str, str, str]] = {}
    for i, s in enumerate(f.steps):
        if s.b is None:
            continue
        paths = [x.path for x in fields if x.step == s.stage]
        reason = ""
        if _outcome(s.b.get("receipt")) == "refused":
            state = "refused" if refused_by_policy(s.b.get("receipt")) else "refused-other"
            oc = s.b["receipt"].get("outcome")
            reason = str(oc.get("reason") or "") if state == "refused-other" else ""
        elif i == first:
            state = "first"
        elif (
            s.verdict in noise.DIFFERS
            and paths
            and noise._noise_only(s, comparison, store, paths, f.annotations.get(s.stage))
        ):
            state = "noise-only"
        else:
            state = _VERDICT.get(s.verdict, "changed")
            #: Before the first difference that matters, noise set aside, every step differs in noise alone: one the
            #: record calls "same again" after its first difference is the same as the baseline's.
            if state == "reconverged" and marked is not None and first is not None and i < first:
                state = "same"
        #: Each opens its panel below (`step_panel`), where the baseline holds the step too.
        held[s.stage] = (
            state,
            f"#step-panel-{escape(str(s.b.get('index', '')))}" if s.b.get("index") and s.a is not None else "",
            reason,
        )
    order = [d for d in run.declared_stages if not d.startswith("onetrace.")] or list(held)
    order += [s for s in held if s not in order]
    return [(str(n), name, *(held.get(name) or ("not-run", "", ""))) for n, name in enumerate(order, start=1)]


def html(run, store, comparison) -> str:
    """The strip, or "" where the page holds no pick or the comparison can't be read."""
    if comparison is None:
        return ""
    got = steps(run, store, comparison)
    if not got:
        return ""
    from onetrace_console.viewer.graph import ICON_SIZE, ICONS
    from onetrace_console.words import named

    def dot(state: str) -> str:
        icon = ICON_OF[state]
        return (
            f'<span class="step-dot" data-icon="{icon}"><svg viewBox="0 0 {ICON_SIZE} {ICON_SIZE}" width="{ICON_SIZE}" '
            f'height="{ICON_SIZE}" aria-hidden="true" focusable="false">{ICONS[icon]}</svg></span>'
        )

    other = store.get_run(comparison.run_a)
    items = "".join(
        f'<li data-step-state="{state}">'
        + (f'<a href="{href}">' if href else "")
        + (f'<span class="first-tag">{escape(FIRST_TAG)}</span>' if state == "first" else "")
        + dot(state)
        + f'<span class="step-n">{escape(STEP.format(n=n))}</span> '
        f'<code class="step-name">{named(name)}</code> '
        + chips.pill(STATES[state][0], tone=STATES[state][1])
        + chips.beside(reason, attrs=' data-words="record"')
        + ("</a>" if href else "")
        + "</li>"
        for n, name, state, href, reason in got
    )
    legend = "".join(f'<li data-legend="{k}">{escape(w)}</li>' for k, w in LEGEND.items())
    note = escape(NOTE.format(run=other.run_id if other is not None else comparison.run_a[:12]))
    return (
        f'<section class="run-strip" data-section="run-strip" id="run-strip"><h2>{escape(TITLE)}</h2>'
        f'<p class="note">{note}</p><ol class="run-steps">{items}</ol>'
        f'<ul class="run-legend" data-section="run-strip-legend">{legend}</ul></section>'
    )


#: A row of steps, each a round mark holding its state's icon, its number, its name and its state, a line joining each
#: mark to the next in the colour of the step it leaves; one column down the page on a phone. The mark says the state
#: with its words beside it, never colour alone.
CSS = """
.cp section.run-strip{background:var(--surface);border:1px solid var(--line);border-radius:var(--r-card);
  padding:14px 16px;margin:0 0 16px}
.cp section.run-strip .note{margin:2px 0 12px;font-size:var(--fs-small);color:var(--ink-muted);background:var(--surface)}
.cp ol.run-steps{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr);gap:12px;list-style:none;
  margin:0;padding:0}
.cp ol.run-steps>li{position:relative;display:flex;flex-direction:column;align-items:center;gap:4px;text-align:center;
  min-width:0;overflow-wrap:anywhere}
.cp ol.run-steps>li>a{display:flex;flex-direction:column;align-items:center;gap:4px;text-decoration:none;color:var(--ink);
  background:var(--surface)}
.cp ol.run-steps .step-dot{box-sizing:border-box;display:flex;align-items:center;justify-content:center;flex:none;
  width:30px;height:30px;border-radius:50%;border:2px solid var(--line-strong);background:var(--surface);
  color:var(--ink-muted)}
.cp ol.run-steps .step-dot svg{display:block}
.cp ol.run-steps:has(.first-tag){padding-top:20px}
.cp ol.run-steps .first-tag{position:absolute;top:-20px;left:50%;transform:translateX(-50%);padding:1px 6px;
  border:1px solid var(--cc-ink);border-radius:var(--r-pill);font-size:var(--fs-small);font-weight:600;letter-spacing:.06em;
  text-transform:uppercase;white-space:nowrap;color:var(--cc-ink);background:var(--cc-bg)}
.cp ol.run-steps [data-step-state=same] .step-dot,.cp ol.run-steps [data-step-state=reconverged] .step-dot{
  border-color:var(--ok-ink);background:var(--ok-bg);color:var(--ok-ink)}
.cp ol.run-steps [data-step-state=changed] .step-dot{border-color:var(--cc-ink);background:var(--cc-bg);
  color:var(--cc-ink)}
.cp ol.run-steps [data-step-state=first] .step-dot{border-color:var(--cc-ink);background:var(--cc-ink);
  color:var(--surface);box-shadow:0 0 0 2px var(--surface),0 0 0 4px var(--ink)}
.cp ol.run-steps [data-step-state=refused] .step-dot{border-color:var(--accent);background:var(--neu-bg);
  color:var(--accent)}
.cp ol.run-steps [data-step-state=noise-only] .step-dot,.cp ol.run-steps [data-step-state=not-run] .step-dot{
  border-style:dashed}
.cp ol.run-steps>li:not(:last-child)::after{content:"";position:absolute;top:14px;left:calc(50% + 15px);
  width:calc(100% - 18px);height:2px;background:var(--line)}
.cp ol.run-steps>li:is([data-step-state=same],[data-step-state=reconverged],[data-step-state=noise-only])::after{background:var(--ok-ink)}
.cp ol.run-steps>li:is([data-step-state=first],[data-step-state=changed])::after{background:var(--cc-ink)}
svg.graph .state-icon{color:var(--ink-muted)}
svg.graph .state-icon[data-icon=tick]{color:var(--ok-ink)}
svg.graph .state-icon[data-icon=bolt]{color:var(--cc-ink)}
svg.graph .state-icon[data-icon=no-entry]{color:var(--accent)}
.cp ol.run-steps .step-n{font-size:var(--fs-small);letter-spacing:.06em;text-transform:uppercase;
  color:var(--ink-muted);background:var(--surface)}
.cp ol.run-steps [data-step-state=not-run] .step-name{color:var(--ink-muted);background:var(--surface)}
.cp ul.run-legend{display:flex;flex-wrap:wrap;gap:6px 16px;list-style:none;margin:12px 0 0;padding:0;
  font-size:var(--fs-small);color:var(--ink-muted);background:var(--surface)}
.cp ul.run-legend>li::before{content:"";display:inline-block;width:10px;height:10px;margin-right:6px;
  border-radius:50%;border:2px solid var(--line-strong);vertical-align:-1px}
.cp ul.run-legend>[data-legend=same]::before{border-color:var(--ok-ink);background:var(--ok-bg)}
.cp ul.run-legend>[data-legend=differs]::before{border-color:var(--cc-ink);background:var(--cc-bg)}
.cp ul.run-legend>[data-legend=stopped]::before{border-color:var(--accent);background:var(--neu-bg)}
.cp ul.run-legend>[data-legend=quiet]::before{border-style:dashed}
@media (max-width:600px){
.cp ol.run-steps{grid-auto-flow:row;grid-template-columns:minmax(0,1fr);gap:0}
.cp ol.run-steps>li{display:block;position:relative;text-align:left;padding:0 0 14px}
.cp ol.run-steps>li>a,.cp ol.run-steps>li:not(:has(>a)){display:grid;grid-template-columns:30px minmax(0,1fr);
  column-gap:12px;row-gap:2px;align-items:start;justify-items:start}
.cp ol.run-steps .step-dot{grid-row:1 / span 3}
.cp ol.run-steps:has(.first-tag){padding-top:0}
.cp ol.run-steps .first-tag{position:static;transform:none;justify-self:start;margin:0 0 2px}
.cp ol.run-steps>li :is(.first-tag,.step-n,.step-name,.pill){grid-column:2}
.cp ol.run-steps>li:not(:last-child)::after{top:32px;left:14px;bottom:2px;width:2px;height:auto}
}
"""
