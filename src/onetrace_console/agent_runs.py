"""An agent's run as a step (format 0.8, onetrace 0.12): on the run's page, the tree of the steps whose receipts carry
`agent_run`, each under the executor or the agent run its record names as its parent, with the verifier's row for it,
and the agent's identity as its receipt states it (`identity_chip`).

Read from the record alone: each receipt's `agent_run` member, `{"step", "agent", "parent": {"executor" |
"agent_run": <node id>}}`. Nothing here decides whether a member holds: that is the verifier's `<receipt>: agent_run`
row (onetrace-verify 0.12), shown beside the step it is about, and its `step ids are unique` row above the tree. A
verifier that gives no such row (one before 0.12) leaves each step with no row, and the section says so. A member out
of form is drawn as its receipt states it, under no parent, its row naming the problem.
"""

from __future__ import annotations

from html import escape

from onetrace_console import chips, identity_chip

HEADING = "Agents' runs"
LEAD = "Each agent's run as its step's record states it, under the executor or the agent run that started it."
UNIQUE = "step ids are unique"
UNDER_EXECUTOR = "Under executor"
NO_PARENT = "Its record names no parent this run holds"
NO_ROW = "No row: the verifier that checked this run gives none for an agent's run (onetrace-verify 0.12 does)."
_TONE = {"PASS": "ok", "FAIL": "bad", "NOT-RUN": "cc"}


def _s(v) -> str:
    return v if isinstance(v, str) else ""


def members(steps: list[dict]) -> list[dict]:
    """Each step whose receipt carries an `agent_run` object, in chain order: {file, step, agent, kind, parent}."""
    out = []
    for s in steps:
        a = s.get("receipt", {}).get("agent_run") if isinstance(s.get("receipt"), dict) else None
        if not isinstance(a, dict):
            continue
        p = a.get("parent")
        kind, parent = next(iter(p.items())) if isinstance(p, dict) and len(p) == 1 else ("", "")
        out.append(
            {
                "file": _s(s.get("file")),
                "step": _s(a.get("step")),
                "agent": _s(a.get("agent")),
                "kind": _s(kind),
                "parent": _s(parent),
                #: The agent's identity as its receipt states it (`agent_identity`), or None.
                "identity": identity_chip.member(s.get("receipt")),
            }
        )
    return out


def _row(r: dict | None) -> str:
    if r is None:
        return f' <span class="reason" data-agent-row="none">— {escape(NO_ROW)}</span>'
    result = _s(r.get("result"))
    return (
        f' <span data-agent-row="{escape(result, quote=True)}">'
        + chips.verifier(result, tone=_TONE.get(result, "neu"))
        + f' <span class="reason">— <span data-words="check">{escape(_s(r.get("detail")))}</span></span></span>'
    )


def run_section(steps: list[dict], rows: list[dict]) -> str:
    """The section, or "" for a run where no receipt carries `agent_run`. `rows`: the verifier's rows in its order
    (`expectations.rows_of`)."""
    found = members(steps)
    if not found:
        return ""
    by_name = {_s(r.get("name")): r for r in rows if isinstance(r, dict)}
    runs_by_step = {m["step"]: m for m in found if m["step"]}
    children: dict[str, list[dict]] = {}
    roots: dict[str, list[dict]] = {}
    loose: list[dict] = []
    for m in found:
        if m["kind"] == "agent_run" and m["parent"] in runs_by_step and m["parent"] != m["step"]:
            children.setdefault(m["parent"], []).append(m)
        elif m["kind"] == "executor" and m["parent"]:
            roots.setdefault(m["parent"], []).append(m)
        else:
            loose.append(m)

    def node(m: dict, seen: frozenset) -> str:
        kids = "" if m["step"] in seen else "".join(node(k, seen | {m["step"]}) for k in children.get(m["step"], []))
        return (
            f'<li data-agent-run="{escape(m["step"], quote=True)}"><strong data-words="record">{escape(m["agent"])}</strong>'
            f' <code data-words="record">{escape(m["step"])}</code>'
            + _row(by_name.get(f"{m['file']}: agent_run"))
            #: Stated, always: no released verifier cross-checks it against onedoor's export, so none is passed.
            + (identity_chip.drawn(m["identity"]) if m["identity"] else "")
            + (f'<ul class="plain">{kids}</ul>' if kids else "")
            + "</li>"
        )

    parts = [f'<h2>{escape(HEADING)}</h2><p class="reported">{escape(LEAD)}</p>']
    unique = by_name.get(UNIQUE)
    if unique is not None:
        parts.append(f"<p data-agent-unique>{escape(UNIQUE)}:{_row(unique)}</p>")
    for executor, ms in roots.items():
        items = "".join(node(m, frozenset()) for m in ms)
        parts.append(
            f'<h3 data-agent-executor="{escape(executor, quote=True)}">{escape(UNDER_EXECUTOR)} '
            f'<code data-words="record">{escape(executor)}</code></h3><ul class="plain">{items}</ul>'
        )
    if loose:
        items = "".join(node(m, frozenset()) for m in loose)
        parts.append(f'<h3 data-agent-executor="">{escape(NO_PARENT)}</h3><ul class="plain">{items}</ul>')
    return f'<section data-section="agent-runs" class="agent-runs">{"".join(parts)}</section>'
