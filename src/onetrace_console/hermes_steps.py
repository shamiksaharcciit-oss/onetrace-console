"""Hermes Agent's approvals and waits for a person, in words, on the step's page.

onetrace's Hermes plugin records an approval as a `hermes.approval` step (kind decision): the choice and who decided
are its assertions, as Hermes reports them; the surface it asked on and the tool call it gated are its constants. A
wait for a person is a `hermes.human_input` step: what kind of wait and where, as constants, and how it ended, as an
assertion. This module says each in words, and links an approval to the step of the same turn that carries the same
`hermes.tool_call_id`: the tool call it gated. A choice or outcome not listed here is shown as Hermes recorded it,
never guessed.
"""

from __future__ import annotations

from html import escape

APPROVAL_STAGE = "hermes.approval"
WAIT_STAGE = "hermes.human_input"
TOOL_STAGE = "hermes.tool_call"

#: Hermes' approval choices, as the outcome for the command, never as an actor's act: a "deny" may be a person's, a
#: timeout's, a model's or a deny list's, and the record says which only where Hermes does. Each is shown with Hermes'
#: own value beside it. Any other choice is shown as recorded.
CHOICES = {
    "deny": "Not allowed",
    "once": "Allowed once",
    "session": "Allowed for this session",
    "always": "Allowed always",
}
RECORDED = "{words} (Hermes recorded: {value})"
#: How a wait for a person ended, in words. Any other outcome is shown as recorded.
OUTCOMES = {"answered": "answered", "timeout": "timed out", "cancelled": "cancelled"}
AS_RECORDED = "{value}, as Hermes recorded it"
NOT_RECORDED = "not recorded"
APPROVAL_HEADING = "The approval"
WAIT_HEADING = "Waited for a person"
NON_CLAIM = (
    "As Hermes reported it to the recorder. The outcome is what happened to the command, not who chose it: a person, a "
    "timeout, a model or a deny list can each stop one. Who decided is Hermes' word for it (`decided_by`), not a "
    "person this record identifies."
)


def _stage_name(receipt: dict) -> str:
    stage = receipt.get("stage")
    name = stage.get("name") if isinstance(stage, dict) else None
    return name if isinstance(name, str) else ""


def _assertions(receipt: dict) -> dict:
    held = receipt.get("assertions")
    return held if isinstance(held, dict) else {}


def _constants(receipt: dict) -> dict:
    held = _assertions(receipt).get("constants")
    return held if isinstance(held, dict) else {}


def _value(held: dict, name: str):
    value = held.get(name)
    return value if isinstance(value, str) and value.strip() else None


def _in_words(value: str | None, words: dict) -> str:
    if value is None:
        return NOT_RECORDED
    return words.get(value) or AS_RECORDED.format(value=value)


def _choice(choice: str | None) -> str:
    """The approval's outcome: in words, with Hermes' own value beside it; as recorded where not listed."""
    if choice is None:
        return escape(NOT_RECORDED)
    if choice in CHOICES:
        return escape(RECORDED.format(words=CHOICES[choice], value=choice))
    return escape(AS_RECORDED.format(value=choice))


def _mono(text: str) -> str:
    return f'<span class="mono" data-words="record">{escape(text)}</span>'


def _gated(call_id: str | None, steps: list[dict]) -> str:
    """The tool call an approval gated: the step with the same call id, linked to its page."""
    from onetrace_console.stage_pages import stage_page

    if call_id is None:
        return f"<li>The tool call it gated: {escape(NOT_RECORDED)}</li>"
    for s in steps:
        receipt = s.get("receipt") if isinstance(s, dict) else None
        if not isinstance(receipt, dict) or _stage_name(receipt) != TOOL_STAGE:
            continue
        held = _constants(receipt)
        if _value(held, "hermes.tool_call_id") == call_id and str(s.get("index", "")).isdigit():
            tool = _value(held, "hermes.tool_name") or NOT_RECORDED
            return (
                f'<li>The tool call it gated: <a href="{escape(stage_page(str(s["index"])))}">{escape(TOOL_STAGE)}</a>, '
                f"{_mono(tool)}, call id {_mono(call_id)}</li>"
            )
    return f"<li>The tool call it gated: call id {_mono(call_id)}, not among this run's steps</li>"


def section(receipt: dict, steps: list[dict]) -> str:
    """The approval's or the wait's words, for a step of either kind; empty for any other step."""
    name, held, said = _stage_name(receipt), _constants(receipt), _assertions(receipt)
    if name == APPROVAL_STAGE:
        choice = _value(said, "hermes.choice")
        decided = _value(said, "hermes.decided_by")
        surface = _value(held, "hermes.surface")
        return (
            f'<section data-section="approval"><h2>{escape(APPROVAL_HEADING)}</h2><ul class="plain">'
            f"<li>Outcome: {_choice(choice)}</li>"
            f"<li>Decided by, in Hermes' word: {_mono(decided) if decided else escape(NOT_RECORDED)}</li>"
            f"<li>Asked on: {_mono(surface) if surface else escape(NOT_RECORDED)}</li>"
            + _gated(_value(held, "hermes.tool_call_id"), steps)
            + f'</ul><p class="note">{escape(NON_CLAIM)}</p></section>'
        )
    if name == WAIT_STAGE:
        kind = _value(held, "hermes.kind")
        platform = _value(held, "hermes.platform")
        return (
            f'<section data-section="wait"><h2>{escape(WAIT_HEADING)}</h2><ul class="plain">'
            f"<li>Kind of wait: {_mono(kind) if kind else escape(NOT_RECORDED)}</li>"
            f"<li>Where: {_mono(platform) if platform else escape(NOT_RECORDED)}</li>"
            f"<li>How it ended: {escape(_in_words(_value(said, 'hermes.outcome'), OUTCOMES))}</li>"
            "</ul></section>"
        )
    return ""
