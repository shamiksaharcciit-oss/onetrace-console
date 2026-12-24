"""An agent's identity, as its step's receipt states it (`agent_identity`, the `entra-agent-id` profile), drawn beside
the agent tree on the run's page.

A receipt's identity is always **stated**: the agent never reads its own token, so what it writes is what its
configuration says. **Verified** comes only from a cross-check against onedoor's decision export, where onedoor
validated the token on the resource side: it agrees (Identity verified), contradicts (a FAIL, naming both identities)
or could not check (stated). No released verifier makes that cross-check yet, so the page passes no result and every
identity it draws reads "Identity stated"; `state` and `drawn` take a result for when one exists.

Drawn from the member as the record states it: its tenant, the agent (its object id), its app id and the blueprint it
was made from, which is for audit only. A person the agent acted for (`on_behalf_of`) is never named here: "acting
for a user" stands in for them. A profile this console doesn't read is said so, with none of its fields.
"""

from __future__ import annotations

from html import escape

from onetrace_console import chips

PROFILE = "entra-agent-id"
STATED = "Identity stated"
VERIFIED = "Identity verified"
UNREAD = "in a profile this console doesn't read: {profile}"
FOR_AUDIT = "(for audit only)"
FOR_A_USER = "acting for a user"
#: Closes each identity element, so a page's reader finds where one ends.
END = "<!-- identity -->"


def _s(v) -> str:
    return v if isinstance(v, str) else ""


def member(receipt: object) -> dict | None:
    """The receipt's `agent_identity` object, or None."""
    m = receipt.get("agent_identity") if isinstance(receipt, dict) else None
    return m if isinstance(m, dict) else None


def state(m: dict, cross: dict | None = None) -> str:
    """ "stated", "verified" or "fail". Only a cross-check's result moves it from stated: never the member's own words."""
    result = _s((cross or {}).get("result"))
    if _s(m.get("profile")) != PROFILE:
        return "stated"
    return {"agrees": "verified", "contradicts": "fail"}.get(result, "stated")


def _fields(m: dict) -> str:
    found = m.get("more")
    more: dict = found if isinstance(found, dict) else {}
    parts = [
        f'tenant <code data-words="record">{escape(_s(m.get("tenant")))}</code>',
        f'agent <code data-words="record">{escape(_s(m.get("subject")))}</code>',
    ]
    if _s(more.get("azp")):
        parts.append(f'app <code data-words="record">{escape(_s(more.get("azp")))}</code>')
    if _s(more.get("xms_par_app_azp")):
        parts.append(
            f'blueprint <code data-words="record">{escape(_s(more.get("xms_par_app_azp")))}</code> {FOR_AUDIT}'
        )
    if m.get("on_behalf_of"):
        parts.append(FOR_A_USER)
    return " · ".join(parts)


def drawn(m: dict, cross: dict | None = None) -> str:
    """The identity element: its words, and what the record states beside them."""
    s = state(m, cross)
    if _s(m.get("profile")) != PROFILE:
        said = chips.label(STATED) + chips.beside(UNREAD.format(profile=_s(m.get("profile")) or "none"))
    elif s == "fail":
        said = (
            chips.verifier("FAIL")
            + f' <span class="beside">{_fields(m)}</span>'
            + chips.beside(f"identity stated {_s(m.get('subject'))}, onedoor's {_s((cross or {}).get('subject'))}")
        )
    else:
        said = chips.label(VERIFIED if s == "verified" else STATED) + f' <span class="beside">{_fields(m)}</span>'
    return f' <span data-identity="{s}">{said}</span>{END}'
