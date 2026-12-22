"""A governed workflow's requests and the answers to them (console 1.2; contract 0.1.3 and its errata of 12-13
December 2026, E1 and E4): the rules both stores judge alike, with no store of their own.

- **A request** is a propose (`approval.verdict` "propose") that carries `payload.request`; its id is the propose's
  `event_id`. A propose without `payload.request` (onedoor's observe and shadow tiers) is not a request.
- **Its state** is derived from the copy and the request's own record, never kept as a field that could disagree:
  `written` where an event in the copy answers it; else `not_written` where it was closed after a yes, `withdrawn`
  where it was closed while it waited; else `yes` or `no` from its decision; else `waiting`. `unknown` where the copy
  holds no such request.
- **An answer** is an event whose `approval.tier` is "confirm" and whose `payload.answers` names a request. It is
  taken only where that request's state is `yes` or `written` (E1: several answers to one request, in one call or
  across calls) and its `approval.ratifier` is, byte for byte, the whole `principal:console:<console id>:<pseudonym>`
  string recorded with the yes (E4).

A request's record, kept by each store: `{"decision": {...} | null, "closed": {...} | null, "reported": bool}`.
"""

from __future__ import annotations

import re

#: A request id as a path or a key may carry it: the propose's event id.
REQUEST_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")
FINAL = ("no", "withdrawn", "not_written")
#: The `why` a close carries: text, bounded.
MOST_WHY = 2000


def _approval(event) -> dict:
    a = event.get("approval") if isinstance(event, dict) else None
    return a if isinstance(a, dict) else {}


def _payload(event) -> dict:
    p = event.get("payload") if isinstance(event, dict) else None
    return p if isinstance(p, dict) else {}


def is_request(event) -> bool:
    """A propose that carries `payload.request`."""
    return _approval(event).get("verdict") == "propose" and isinstance(_payload(event).get("request"), str)


def answers(event) -> str | None:
    """The request a confirm-tier event answers, or None where it is no answer."""
    target = _payload(event).get("answers")
    if _approval(event).get("tier") == "confirm" and isinstance(target, str):
        return target
    return None


def requests_in(events: list) -> dict[str, dict]:
    """The requests a copy holds, by id: each propose that carries `payload.request`."""
    return {e["event_id"]: e for e in events if is_request(e) and isinstance(e.get("event_id"), str)}


def answered_in(events: list) -> set[str]:
    return {r for r in (answers(e) for e in events) if r is not None}


def state_of(request_id: str, events: list, record: dict | None) -> str:
    if request_id not in requests_in(events):
        return "unknown"
    if request_id in answered_in(events):
        return "written"
    record = record or {}
    decision, closed = record.get("decision"), record.get("closed")
    if closed:
        return "not_written" if decision and decision.get("yes") else "withdrawn"
    if decision:
        return "yes" if decision.get("yes") else "no"
    return "waiting"


def status(request_id: str, events: list, record: dict | None) -> dict:
    """The answer to `GET .../requests/<id>`: state, ratifier and order (set once decided yes), and `reported`; and,
    for a request answered on screen B, `presented` (growth API 0.2), in every state after the answer."""
    state = state_of(request_id, events, record)
    decision = (record or {}).get("decision") or {}
    yes = bool(decision.get("yes"))
    return {
        "state": state,
        "ratifier": decision.get("ratifier") if yes else None,
        "order": decision.get("order") if decision else None,
        "reported": bool((record or {}).get("reported")) if state in FINAL else False,
        **({"presented": dict(decision["presented"])} if isinstance(decision.get("presented"), dict) else {}),
    }


#: Step 3b's refusal (growth API 0.2).
PRESENTED_DIFFERS = "presented differs from the console's record"


def check_answers(held: list, new: list, records: dict[str, dict], refuse) -> None:
    """Step 3: each answer among `new`, in order, must answer a request the copy holds by then (held, or earlier in
    the same call), whose state is `yes` or `written`, with the ratifier recorded with its yes, byte for byte.
    `refuse(event, reason)` raises the store's refusal."""
    chain = list(held)
    for event in new:
        target = answers(event)
        if target is not None:
            if target not in requests_in(chain):
                refuse(event, f"it answers {target!r}, which is no request the copy holds")
            state = state_of(target, chain, records.get(target))
            if state not in ("yes", "written"):
                refuse(event, f"it answers {target!r}, whose state is {state}, not yes or written")
            decision = (records.get(target) or {}).get("decision") or {}
            if _approval(event).get("ratifier") != decision.get("ratifier"):
                refuse(event, f"its ratifier is not the one recorded with {target!r}'s yes")
            #: Step 3b (growth API 0.2): a `payload.presented` the writer copied must be the console's own record,
            #: member for member and byte for byte; an answer without one is taken as in 0.1.3.
            if "presented" in _payload(event) and _payload(event)["presented"] != decision.get("presented"):
                refuse(event, PRESENTED_DIFFERS)
        chain.append(event)
