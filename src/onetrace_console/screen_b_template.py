"""Screen B's template, `screen-b/1`: the page drawn from a presentation packet (`presentation`), and from nothing else.

This file is the template's source as shipped: the packet's `template.sha256` is the SHA-256 of its bytes and of the skin's block
it carries (`screen_b.TEMPLATE`), so a change to the page or its colours changes every packet drawn with it. It reads only its arguments: the
packet; the session's CSRF token; whether the person may answer; and a line to say. Every string from the packet is
escaped: evidence is untrusted text that `govern()` wrote. The page is whole in itself: styles inline, no script,
nothing fetched (the response's Content-Security-Policy allows nothing else).
"""

from __future__ import annotations

from html import escape

from onetrace_console.viewer.skin_tokens import BLOCK

ID = "screen-b/1"
TITLE = "Growth request"
#: What the page is, everywhere it is said: what was sent, never that it was seen, read or understood.
SENT = "This page is what the console sent to this session for this request."
ANSWER_HEAD = "Your answer"
APPROVE = "Approve"
DECLINE = "Decline"
NOTE = "Note (with Decline only)"
NO_ANSWER = "Only a person holding the growth-approver role for this workflow can answer."
#: The page's own styles, every colour from the skin's block (`viewer.skin_tokens.BLOCK`), which the page carries.
STYLE = (
    "body{font:15px/1.5 var(--font-sans);margin:2rem auto;max-width:48rem;padding:0 1rem;color:var(--ink);"
    "background:var(--page)}h1{font-size:1.4rem}h2{font-size:1.1rem;margin-top:1.6rem}"
    "table{border-collapse:collapse;width:100%}th,td{text-align:left;vertical-align:top;padding:.3rem .5rem;"
    "border-bottom:1px solid var(--line)}th{width:12rem;font-weight:600}td{white-space:pre-wrap;word-break:break-word}"
    ".mono{font-family:var(--font-mono);font-size:13px}"
    ".said{padding:.6rem;border:1px solid var(--bad-ink);color:var(--bad-ink);background:var(--bad-bg)}"
    "form{margin-top:1rem}textarea{width:100%;min-height:4rem}button{margin-right:.6rem;padding:.4rem 1rem}"
    ".btn-primary{background:var(--accent);color:var(--accent-ink);border:1px solid var(--accent)}"
    ".btn-secondary{background:var(--surface);color:var(--ink);border:1px solid var(--line-strong)}"
    ".sent{color:var(--ink-muted);font-size:13px;margin-top:2rem}"
)


def _rows(pairs) -> str:
    return "".join(f"<tr><th>{escape(str(k))}</th><td>{escape(str(v))}</td></tr>" for k, v in pairs)


def _value(v) -> str:
    return "" if v is None else str(v)


def render(packet: dict, *, csrf: str, can_answer: bool, said: str, digest: str) -> str:
    """The whole page for `packet` (its `digest` carried by the form)."""
    got_evidence, got_spawn = packet.get("evidence"), packet.get("spawn")
    evidence: dict = got_evidence if isinstance(got_evidence, dict) else {}
    spawn: dict = got_spawn if isinstance(got_spawn, dict) else {}
    anchor = packet.get("anchor") or {}
    head = _rows(
        [
            ("Workflow", _value(packet.get("workflow"))),
            ("Request", _value(packet.get("request_id"))),
            ("Asks for", _value(packet.get("request"))),
            ("Grounds", _value(packet.get("request_grounds"))),
        ]
    )
    parts = [
        f"<h1>{escape(TITLE)} {escape(_value(packet.get('request_id')))}</h1>",
        f'<p class="said" data-screen-b="said">{escape(said)}</p>' if said else "",
        f'<table data-screen-b="request">{head}</table>',
        "<h2>Evidence</h2>",
        f'<table data-screen-b="evidence">{_rows(sorted(evidence.items()))}</table>',
    ]
    if spawn:
        parts += ["<h2>What it would add</h2>", f'<table data-screen-b="spawn">{_rows(spawn.items())}</table>']
    parts.append(
        f'<p class="mono" data-screen-b="anchor">The copy at {escape(_value(anchor.get("events")))} events, chain '
        f"{escape(_value(anchor.get('chain')))}.</p>"
    )
    if can_answer:
        parts.append(
            f'<h2>{escape(ANSWER_HEAD)}</h2><form method="post" action="/growth/answer" data-screen-b="answer">'
            f'<input type="hidden" name="csrf_token" value="{escape(csrf, quote=True)}">'
            f'<input type="hidden" name="workflow" value="{escape(_value(packet.get("workflow")), quote=True)}">'
            f'<input type="hidden" name="request_id" value="{escape(_value(packet.get("request_id")), quote=True)}">'
            f'<input type="hidden" name="packet_digest" value="{escape(digest, quote=True)}">'
            f'<label>{escape(NOTE)}<textarea name="note" maxlength="2000"></textarea></label>'
            f'<p><button class="btn-primary" type="submit" name="choice" value="yes" data-busy="Approving…">{escape(APPROVE)}</button>'
            f'<button class="btn-secondary" type="submit" name="choice" value="no" data-busy="Declining…">{escape(DECLINE)}</button></p></form>'
        )
    else:
        parts.append(f'<p data-screen-b="no-answer">{escape(NO_ANSWER)}</p>')
    parts.append(f'<p class="sent" data-screen-b="sent">{escape(SENT)} Packet {escape(digest)}.</p>')
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f"<title>{escape(TITLE)} {escape(_value(packet.get('request_id')))}</title>"
        f'<meta name="viewport" content="width=device-width, initial-scale=1"><style>{BLOCK}{STYLE}</style></head>'
        f'<body><main data-view="screen-b">{"".join(parts)}</main></body></html>'
    )
