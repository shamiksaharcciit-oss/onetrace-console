"""How a run was stopped: beside the finding card at the head of a run's unsealed page (`sealed.COMPARED`), for a run
that stopped at a step by its own rule (`overview.declined`). Each line is read from the run's record:

- the output the stopping step was fed, where one of its inputs is an earlier step's stored output whose bytes match
  the digest it records (as the stage page's "matches the stored output of <step>"): its fields, as stored;
- the decisions the stopping step cites, each verdict as recorded;
- that step's outcome class, and the reason it records;
- the declared steps left without a receipt.

A line the record doesn't hold isn't drawn. Its words are the record's: never "contained", never "nothing was paid".
Drawn as a timeline: each line after a round mark holding its icon, a line joining the marks down the column.
"""

from __future__ import annotations

from onetrace_console.viewer.graph import ICON_SIZE
from onetrace_console.viewer.graph import ICONS as PATH_ICONS
from onetrace_console.words import escape, named

TITLE = "How it was stopped"
FED = "What {step} was fed, from {source}:"
DECISION = "Decision at {step}:"
OUTCOME = "{step}:"
NOT_RUN = "Did not run:"
#: The fed output's fields, shown where it is a flat JSON object of this many fields or fewer.
FIELDS_CAP = 6

#: Each line's icon, drawn in a 16-unit square in the current colour, for the eye only: the line's words are beside it.
#: The outcome and the steps that didn't run take the step path's own (`viewer.graph.ICONS`).
ICONS = {
    "in": '<path d="M2.5 8h7M7 5l3 3-3 3M12.5 3v10" fill="none" stroke="currentColor" stroke-width="1.5" '
    'stroke-linecap="round" stroke-linejoin="round"/>',
    "gavel": '<path d="M6.2 3.4l3.4 3.4M4.4 5.2l3.4 3.4M5.3 4.3l3.4 3.4M7.4 7.6l5.1 5.1M2.5 13.5h5" fill="none" '
    'stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/>',
    "no-entry": PATH_ICONS["no-entry"],
    "empty": PATH_ICONS["empty"],
}
ICON_OF = {"fed": "in", "decision": "gavel", "outcome": "no-entry", "not-run": "empty"}


def _code(value: str) -> str:
    #: A record's word, within the viewer's cap (`words.named`).
    return f'<code data-words="record">{named(value)}</code>'


def _fed(run, store, gate: str) -> tuple[str, list[tuple[str, str]]] | None:
    """(the step whose stored output the stopping step was fed, its fields) or None."""
    from onetrace_console.bounded_json import TooDeep, load_json_bounded
    from onetrace_console.stage_pages import _artifact_path, _files, _read, _stage_name, _steps, _verified

    files = _files(run, store)
    upstream: dict[str, tuple[str, bytes]] = {}
    for step in _steps(run, store):
        receipt = step["receipt"]
        name = _stage_name(receipt)
        if name == gate:
            for item in receipt.get("inputs") or []:
                got = upstream.get(str(item.get("digest", ""))) if isinstance(item, dict) else None
                if got is None:
                    continue
                try:
                    value = load_json_bounded(got[1].decode("utf-8"), "a stored output", "show")
                except (UnicodeDecodeError, ValueError, TooDeep):
                    continue
                if (
                    isinstance(value, dict)
                    and 0 < len(value) <= FIELDS_CAP
                    and all(isinstance(v, (str, int, float)) and not isinstance(v, bool) for v in value.values())
                ):
                    return got[0], [(str(k), str(v)) for k, v in value.items()]
            return None
        for output in receipt.get("outputs") or []:
            if not isinstance(output, dict):
                continue
            digest = str(output.get("digest", ""))
            blob = _read(files, store, _artifact_path(step["file"], str(output.get("name", ""))))
            if _verified(blob, digest):
                upstream[digest] = (name, blob)  # type: ignore[assignment]  # a verified read holds its bytes
    return None


def rows(run, store) -> list[tuple[str, str]] | None:
    """[(kind, the line's HTML)] for a run stopped at a step by its own rule; None for any other run."""
    from onetrace_console.authorization import gated_rows
    from onetrace_console.overview import declined
    from onetrace_console.run_panels import manifest_of
    from onetrace_console.stage_pages import _steps

    stop = declined(run)
    if stop is None:
        return None
    gate = stop["stage"]
    out: list[tuple[str, str]] = []
    fed = _fed(run, store, gate)
    if fed is not None:
        source, fields = fed
        out.append(
            (
                "fed",
                escape(FED.format(step="@STEP@", source="@SRC@"))
                .replace("@STEP@", _code(gate))
                .replace("@SRC@", _code(source))
                + " "
                + " · ".join(f"{_code(k)} {_code(v)}" for k, v in fields),
            )
        )
    entry = next((e for e in gated_rows(manifest_of(run, store), _steps(run, store)) if e["step"] == gate), None)
    if entry is not None:
        verdicts = [
            str(d["ref"].get("verdict", "")) for d in entry["decisions"] or [] if isinstance(d.get("ref"), dict)
        ]
        if verdicts:
            out.append(
                (
                    "decision",
                    escape(DECISION.format(step="@STEP@")).replace("@STEP@", _code(gate))
                    + " "
                    + ", ".join(_code(v) for v in verdicts),
                )
            )
        if entry["outcome"]:
            out.append(
                (
                    "outcome",
                    escape(OUTCOME.format(step="@STEP@")).replace("@STEP@", _code(gate))
                    + f" {_code(entry['outcome'])}"
                    + (f": {_code(stop['reason'])}" if stop["reason"] else ""),
                )
            )
    if stop["left"]:
        out.append(("not-run", escape(NOT_RUN) + " " + ", ".join(_code(s) for s in stop["left"])))
    return out


def html(run, store) -> str:
    """The column, or "" for a run that wasn't stopped at a step by its own rule (or whose record holds no line)."""
    got = rows(run, store)
    if not got:
        return ""

    def mark(kind: str) -> str:
        icon = ICON_OF[kind]
        return (
            f'<span class="stop-mark" data-icon="{icon}"><svg viewBox="0 0 {ICON_SIZE} {ICON_SIZE}" width="{ICON_SIZE}" '
            f'height="{ICON_SIZE}" aria-hidden="true" focusable="false">{ICONS[icon]}</svg></span>'
        )

    items = "".join(
        f'<li data-stopped="{kind}">{mark(kind)}<span class="stop-text">{line}</span></li>' for kind, line in got
    )
    return (
        f'<aside class="stopped" data-section="stopped"><h2>{escape(TITLE)}</h2>'
        f'<ul class="plain stop-line">{items}</ul></aside>'
    )


#: The timeline, wherever the column is drawn (the run's page, its Proof page): each mark in one column, its line
#: beside it, and a line from under each mark down to the next.
CSS = """
:is(.cp,.shell .page) aside.stopped ul.stop-line{list-style:none;margin:0;padding:0}
:is(.cp,.shell .page) aside.stopped ul.stop-line>li{position:relative;display:grid;
  grid-template-columns:26px minmax(0,1fr);column-gap:10px;align-items:start;margin:0;padding:0 0 14px}
:is(.cp,.shell .page) aside.stopped ul.stop-line>li:last-child{padding-bottom:0}
:is(.cp,.shell .page) aside.stopped ul.stop-line>li:not(:last-child)::after{content:"";position:absolute;left:12px;
  top:27px;bottom:1px;width:2px;background:var(--line)}
:is(.cp,.shell .page) aside.stopped .stop-mark{box-sizing:border-box;display:flex;align-items:center;
  justify-content:center;width:26px;height:26px;border-radius:50%;border:1px solid var(--line-strong);
  background:var(--surface);color:var(--ink-muted)}
:is(.cp,.shell .page) aside.stopped .stop-mark svg{display:block}
:is(.cp,.shell .page) aside.stopped [data-stopped=fed] .stop-mark{border-color:var(--cc-ink);background:var(--cc-bg);
  color:var(--cc-ink)}
:is(.cp,.shell .page) aside.stopped :is([data-stopped=decision],[data-stopped=outcome]) .stop-mark{
  border-color:var(--accent);background:var(--neu-bg);color:var(--accent)}
:is(.cp,.shell .page) aside.stopped [data-stopped=not-run] .stop-mark{border-style:dashed}
:is(.cp,.shell .page) aside.stopped .stop-text{min-width:0;padding-top:4px}
"""
