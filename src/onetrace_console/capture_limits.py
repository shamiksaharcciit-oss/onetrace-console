"""Proof's "Capture limits" panel, as screen 10 draws it: for each model call of the run, what its record does not
hold, read from the record's own rows as the call's page reads them (`model_call_pages`).

Each call: its name and capture level (`steps.level`), then each row the record leaves out (its seed, its prefill
logits' fingerprint) as not recorded, and that no replay of the sampler is recorded. Nothing is filled in and no cause
is said. A run with no model call has no panel. Drawn before the seal.
"""

from __future__ import annotations

import re

from onetrace_console.words import escape

TITLE = "Capture limits"
LEVEL = "Capture level"
SEED = "Seed (sampling.seed)"
PREFILL = "Prefill (a prefill-logits fingerprint)"
NOT_RECORDED = "Not recorded"
#: As the call's page says it (`model_call_pages.overview`'s Replay tile).
REPLAY = "no replay of the sampler is recorded"

CSS = """
.shell .page aside.capture-limits{margin:0 0 16px;padding:14px 16px;border:1px solid var(--nav-ink-faint);
  border-radius:var(--r-card);background:var(--nav-bg);color:var(--nav-ink)}
.shell .page aside.capture-limits h2{margin:0 0 6px;font-size:var(--fs-body);color:var(--nav-on-ink);
  background:var(--nav-bg)}
.shell .page aside.capture-limits p{margin:6px 0 0;color:var(--nav-ink);background:var(--nav-bg)}
.shell .page aside.capture-limits ul{margin:4px 0 0;padding-left:18px;color:var(--nav-ink);background:var(--nav-bg)}
"""


def _calls(run, store) -> list[tuple[str, dict]]:
    from onetrace_console.config_compare import _records, steps_of

    out = []
    for step in steps_of(run, store):
        for name, record in _records(step).items():
            if isinstance(record, dict):
                out.append((name, record))
    return out


def html(run, store) -> str:
    """The panel, or "" for a run with no model call whose record can be read."""
    from onetrace_console.model_call import NOT_RECORDED_STATE, state_of
    from onetrace_console.model_call_pages import _fingerprint, value

    parts = []
    for name, record in _calls(run, store):
        level = value(record, "steps.level")
        missing = []
        if state_of(record, "sampling.seed") == NOT_RECORDED_STATE:
            missing.append(SEED)
        if _fingerprint(record, "prefill-logits") is None:
            missing.append(PREFILL)
        rows = "".join(f"<li>{escape(m)} · {escape(NOT_RECORDED)}</li>" for m in missing)
        parts.append(
            f'<p data-call="{escape(name, quote=True)}"><span class="mono">{escape(name)}</span>'
            + (f" · {escape(LEVEL)} {escape(level)}" if level else "")
            + f"</p><ul>{rows}<li>{escape(REPLAY[:1].upper() + REPLAY[1:])}</li></ul>"
        )
    if not parts:
        return ""
    return (
        f'<aside class="capture-limits" data-section="capture-limits"><h2>{escape(TITLE)}</h2>{"".join(parts)}</aside>'
    )


def with_panel(proof: str, run, store) -> str:
    """`proof`, a run's Proof, with the panel after its four questions; as it is without either."""
    from onetrace_console.sealed import _element

    m = re.search(r'<section [^>]*data-section="questions"', proof)
    if m is None:
        return proof
    panel = html(run, store)
    if not panel:
        return proof
    end = _element(proof, m.start(), "section")
    return proof[:end] + panel + proof[end:]
