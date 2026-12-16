"""Screen B: one waiting growth request, shown to a person who holds the workflow's growth-approver role, who approves
or declines it there; every answer bound to a record of exactly what the page sent.

- The page is drawn from the presentation packet alone (`presentation`), by the template `screen_b_template`; the
  form carries the packet's digest.
- On an answer the packet is made again from the copy as it is now; a different digest (new events, a template
  changed by an upgrade) refuses, and nothing is decided (`STALE`).
- What the console keeps, under the workflow's folder: the packet, by its digest, always; the exact HTML bytes sent,
  by their digest, unless `growth.keep_presented_html` is false; and later a PNG of that HTML made by a renderer job
  apart from the answer (`render_later`), whose failure never blocks, delays or undoes an answer.
- The decision keeps 1.2's members with `shown` filled (`packet_digest`, `html_digest`, `record_digest`,
  `evidence_digest`) and `presented`, growth API 0.2's record; the audit entry names the packet's digest.

Everywhere: what was sent to the approver's session, never that it was seen, read or understood.
"""

from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path

from onetrace_console import presentation
from onetrace_console import screen_b_template as template

#: The template, by its id and the SHA-256 of its source as shipped, with the skin's block the page carries.
TEMPLATE = {
    "id": template.ID,
    "sha256": hashlib.sha256(Path(template.__file__).read_bytes() + template.BLOCK.encode("utf-8")).hexdigest(),
}
#: The refusal of an answer to a page drawn from another packet.
STALE = "This request changed since the page was drawn. Nothing was decided. Open it again to see it as it is now."
#: Where a workflow's presentations are kept, under its folder in the store root.
FOLDER = "presented"
#: The renderer's fixed viewport and scale (the image is the console's own evidence, made the same way each time).
VIEWPORT = {"width": 1280, "height": 1600}
SCALE = 1


def path_of(workflow: str, request_id: str) -> str:
    return f"/growth/{workflow}/requests/{request_id}"


def packet_now(copy, request_id: str, console_id: str) -> dict:
    """The packet for `request_id` as the copy holds it now."""
    anchor = copy.anchor()
    if anchor is None:
        raise presentation.Changed("the copy holds no events")
    return presentation.packet(
        workflow=copy.id,
        request_id=request_id,
        events=copy.events(),
        anchor=anchor,
        console_id=console_id,
        template=TEMPLATE,
    )


def draw(packet: dict, *, csrf: str, can_answer: bool, said: str = "") -> tuple[bytes, str]:
    """The page's bytes, and the packet's digest the form carries."""
    digest = presentation.packet_digest(packet)
    html = template.render(packet, csrf=csrf, can_answer=can_answer, said=said, digest=digest)
    return html.encode("utf-8"), digest


def _hex(digest: str) -> str:
    """A `sha-256=:<base64>:` digest as hex, for a file's name."""
    import base64

    return base64.b64decode(digest[len("sha-256=:") : -1]).hex()


def _folder(store_root: Path, workflow: str) -> Path:
    return Path(store_root) / "growth" / workflow / FOLDER


def _write(path: Path, data: bytes) -> None:
    from onetrace_console.store import _atomic_write

    if not path.exists():
        _atomic_write(path, data)


def _sent_key(session_id: str, packet_digest: str) -> str:
    return hashlib.sha256(f"{session_id}\n{packet_digest}".encode()).hexdigest()


def keep_sent(store_root: Path, workflow: str, packet: dict, html: bytes, *, session_id: str, keep_html: bool) -> str:
    """Keep the packet (always) and, with `keep_html`, the exact bytes sent, each by its digest; note, for this session,
    which bytes it was sent for this packet. The HTML's digest, or "" where it isn't kept."""
    folder = _folder(store_root, workflow)
    p_digest = presentation.packet_digest(packet)
    _write(folder / "packets" / f"{_hex(p_digest)}.json", presentation.canonical(packet))
    if not keep_html:
        return ""
    h_digest = presentation.digest(html)
    _write(folder / "html" / f"{_hex(h_digest)}.html", html)
    from onetrace_console.store import _atomic_write

    _atomic_write(
        folder / "sent" / f"{_sent_key(session_id, p_digest)}.json",
        json.dumps({"packet_digest": p_digest, "html_digest": h_digest}, sort_keys=True).encode("utf-8"),
    )
    return h_digest


def sent_html(store_root: Path, workflow: str, *, session_id: str, packet_digest: str) -> str:
    """The digest of the HTML this session was last sent for this packet, or "" where none is kept."""
    path = _folder(store_root, workflow) / "sent" / f"{_sent_key(session_id, packet_digest)}.json"
    from onetrace_console.bounded_json import load_json_bounded

    try:
        got = load_json_bounded(path.read_text(encoding="utf-8"), "a screen B sending")
    except (OSError, ValueError, RecursionError):
        return ""
    if not isinstance(got, dict):
        return ""
    return str(got.get("html_digest", "")) if got.get("packet_digest") == packet_digest else ""


def answer(
    copy,
    store_root: Path,
    request_id: str,
    *,
    packet_digest: str,
    yes: bool,
    note: str,
    ratifier: str,
    actor: str,
    console_id: str,
    session_id: str,
) -> dict:
    """The person's answer to the page drawn from `packet_digest`: `presentation.Changed` (`STALE`) where the packet
    made now differs, nothing decided; otherwise the copy's own decision, `shown` filled and `presented` kept."""
    from onetrace_console import __version__

    now = packet_now(copy, request_id, console_id)
    if presentation.packet_digest(now) != packet_digest:
        raise presentation.Changed(STALE)
    html_digest = sent_html(store_root, copy.id, session_id=session_id, packet_digest=packet_digest)
    presented = {
        "packet_format": presentation.FORMAT,
        "packet_digest": packet_digest,
        "basis": "presented",
        "renderer": f"onetrace-console/{__version__}",
        **({"html_digest": html_digest} if html_digest else {}),
    }
    shown = {
        "packet_digest": packet_digest,
        **({"html_digest": html_digest} if html_digest else {}),
        "record_digest": now["anchor"]["chain"],
        "evidence_digest": presentation.evidence_digest(now.get("evidence")),
    }
    return copy.decide(
        request_id,
        ratifier=ratifier,
        yes=yes,
        shown=shown,
        actor=actor,
        note=note,
        presented=presented,
        audit_extra={"packet_digest": packet_digest},
    )


# ------------------------------------------------------------------------------------------ the renderer job

NOT_INSTALLED = "renderer not installed"


def image_state(store_root: Path, workflow: str, html_digest: str) -> str:
    """The image's state: "rendered", "not rendered: <reason>", or "" where the job hasn't run."""
    path = _folder(store_root, workflow) / "png" / f"{_hex(html_digest)}.json"
    from onetrace_console.bounded_json import load_json_bounded

    try:
        got = load_json_bounded(path.read_text(encoding="utf-8"), "a screen B image's state")
    except (OSError, ValueError, RecursionError):
        return ""
    return str(got.get("state", "")) if isinstance(got, dict) else ""


def _render(html_file: Path) -> tuple[bytes, str]:
    """A PNG of the kept HTML file, with no network, at the fixed viewport and scale, and the renderer's name and
    version. `RuntimeError` naming why where it can't be made."""
    try:
        from playwright.sync_api import sync_playwright  # type: ignore[import-not-found]  # the browser extra's
    except ImportError as e:
        raise RuntimeError(NOT_INSTALLED) from e
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page(viewport=VIEWPORT, device_scale_factor=SCALE, java_script_enabled=False)
            page.route(
                "**/*", lambda route: route.abort() if not route.request.url.startswith("file:") else route.continue_()
            )
            page.goto(html_file.resolve().as_uri())
            return page.screenshot(full_page=True), f"chromium/{browser.version}"
        finally:
            browser.close()


def render_now(store_root: Path, workflow: str, html_digest: str, render=None) -> str:
    """Make the image of a kept HTML file, and keep it with its state; the state. Never raises: a failure is the state
    `not rendered: <reason>`."""
    from onetrace_console.store import _atomic_write

    folder = _folder(store_root, workflow)
    html_file = folder / "html" / f"{_hex(html_digest)}.html"
    try:
        png, renderer = (render or _render)(html_file)
        p_digest = presentation.digest(png)
        _write(folder / "png" / f"{_hex(p_digest)}.png", png)
        state = {"state": "rendered", "png_digest": p_digest, "renderer": renderer, "as": "as the console renders it"}
    except Exception as e:  # noqa: BLE001 - said as the image's state; the answer is never touched
        state = {"state": f"not rendered: {str(e) or type(e).__name__}"}
    try:
        _atomic_write(folder / "png" / f"{_hex(html_digest)}.json", json.dumps(state, sort_keys=True).encode("utf-8"))
    except OSError:
        pass
    return str(state["state"])


def render_later(store_root: Path, workflow: str, html_digest: str, render=None) -> threading.Thread | None:
    """The renderer job, started after the answer is recorded, apart from the request that answered."""
    if not html_digest:
        return None
    job = threading.Thread(
        target=render_now, args=(store_root, workflow, html_digest, render), name="screen-b-render", daemon=True
    )
    job.start()
    return job
