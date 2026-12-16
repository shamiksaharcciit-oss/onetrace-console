"""Screen B's presentation packet, `onetrace-console-presentation/1`: the one object screen B is drawn from.

It holds the request as the copy holds it, and nothing of a time, a session or a person, so the same request in the
same copy under the same template always gives the same packet:

- `format`; `console_version` and `console_id`, the running console's;
- `workflow` and `request_id` (the propose's `event_id`);
- `request`, `request_grounds` and `evidence`, the propose's `payload` members, verbatim;
- `spawn`, for a `grow` request: the propose's `specialises`, `strategy`, `exam`, `draft`, `grounds` and `drafted_by`,
  where present, verbatim;
- `anchor`: the copy's `events` and `chain` when the page is drawn;
- `template`: the page's template `id` and the `sha256` of its source as shipped (`screen_b`).

Its bytes are RFC 8785 canonical JSON (`canonical`); `digest` is the SHA-256 of them, written `sha-256=:<base64>:`,
the form onetrace's `approval_presented` uses. What this records is what was sent to an approver's session, never
that it was seen, read or understood.
"""

from __future__ import annotations

import base64
import hashlib
import json

FORMAT = "onetrace-console-presentation/1"
#: The members of a `grow` request's propose that the packet carries as `spawn`, where present.
SPAWN = ("specialises", "strategy", "exam", "draft", "grounds", "drafted_by")


class Changed(Exception):
    """The request isn't one a packet can be made of now (gone, or no request): said, nothing decided."""


def canonical(value) -> bytes:
    """`value`'s RFC 8785 (JCS) bytes, for the packet's own types: objects, arrays, strings, integers, booleans and
    null. Members sorted by their names' UTF-16 code units; strings as JSON writes them with every non-ASCII character
    itself (RFC 8785 escapes only what JSON must); UTF-8. A float is refused: the packet holds none."""
    return _jcs(value).encode("utf-8")


def _jcs(value) -> str:
    if value is None or isinstance(value, bool):
        return json.dumps(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, list):
        return "[" + ",".join(_jcs(v) for v in value) + "]"
    if isinstance(value, dict):
        if not all(isinstance(k, str) for k in value):
            raise TypeError("a packet's member names are strings")
        names = sorted(value, key=lambda k: k.encode("utf-16-be"))
        return "{" + ",".join(f"{json.dumps(k, ensure_ascii=False)}:{_jcs(value[k])}" for k in names) + "}"
    raise TypeError(f"a packet holds no {type(value).__name__}")


def digest(data: bytes) -> str:
    """`sha-256=:<standard base64 of the 32 bytes>:`."""
    return "sha-256=:" + base64.b64encode(hashlib.sha256(data).digest()).decode("ascii") + ":"


def evidence_digest(evidence) -> str:
    """The SHA-256 of the evidence object's canonical JSON: the decision's `evidence_digest`, as in console 1.2."""
    return "sha256:" + hashlib.sha256(canonical(evidence)).hexdigest()


def _propose(events: list[dict], request_id: str) -> dict:
    from onetrace_console.growth_requests import requests_in

    found = requests_in(events).get(request_id)
    if found is None:
        raise Changed(f"no request {request_id!r} is held")
    return found


def packet(
    *, workflow: str, request_id: str, events: list[dict], anchor: dict, console_id: str, template: dict
) -> dict:
    """The packet for `request_id` in a copy holding `events` at `anchor`, drawn with `template` (`id`, `sha256`)."""
    from onetrace_console import __version__

    payload = _propose(events, request_id).get("payload") or {}
    out = {
        "format": FORMAT,
        "console_version": __version__,
        "console_id": console_id,
        "workflow": workflow,
        "request_id": request_id,
        "request": payload.get("request"),
        "request_grounds": payload.get("request_grounds"),
        "evidence": payload.get("evidence"),
        "anchor": {"events": anchor["events"], "chain": anchor["chain"]},
        "template": {"id": template["id"], "sha256": template["sha256"]},
    }
    spawn = {k: payload[k] for k in SPAWN if k in payload}
    if str(payload.get("request", "")).startswith("grow:") and spawn:
        out["spawn"] = spawn
    return out


def packet_digest(p: dict) -> str:
    return digest(canonical(p))
