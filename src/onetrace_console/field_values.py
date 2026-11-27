"""A field of a step's output, as the record holds it (`docs/design/field_matching.md`).

A step's output is read by its own path in the run, never by its digest alone, and is one of: read (the bytes are
there, hash to the receipt's digest and parse as JSON), not kept, kept with bytes that do not hash to the receipt's
digest, or not JSON. A field's value comes only from a read output. Where an output is not read, the receipt's digest is
all there is: equal digests mean the whole output is equal; different digests say nothing about one field.

A path is the noise fields' path (`noise.path_problem`): keys joined by dots, a list index as its number, and `*` for
any index of a list, at most once. Equality is exact: equal as JSON, of one type.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

READ, ABSENT, MISMATCH, NOT_JSON = "read", "not kept", "digest differs", "not JSON"
#: Why a value can't be read, in a page's words.
WHY = {
    ABSENT: "not kept",
    MISMATCH: "the kept bytes don't match the digest its receipt gives",
    NOT_JSON: "not JSON",
}
#: The most runs of a pipeline a view reads, the newest, and the longest value drawn whole.
MOST_RUNS = 1000
LONGEST_VALUE = 200


@dataclass(frozen=True)
class Held:
    """One output of one step of one run: its name, the receipt's digest, how it is held, and its value where read."""

    name: str
    digest: str
    state: str
    value: object = None

    @property
    def read(self) -> bool:
        return self.state == READ


def step_of(run, store, stage: str) -> dict | None:
    """The run's step whose stage is `stage` ({index, file, receipt}); None where it has none."""
    from onetrace_console.render import _stage_of
    from onetrace_console.stage_pages import _steps

    try:
        return next((s for s in _steps(run, store) if _stage_of(s["receipt"]) == stage), None)
    except Exception:  # noqa: BLE001 - a run that can't be read has no such step, as far as a page says
        return None


def held_outputs(run, store, stage: str) -> list[Held] | None:
    """Each output of the run's step `stage`, as held; None where the run has no such step."""
    from onetrace_console.bounded_json import TooDeep, load_json_bounded
    from onetrace_console.stage_pages import _artifact_path, _files, _read, _verified

    s = step_of(run, store, stage)
    if s is None:
        return None
    files = _files(run, store)
    out = []
    for o in s["receipt"].get("outputs") or []:
        if not isinstance(o, dict):
            continue
        name, digest = str(o.get("name", "")), str(o.get("digest", ""))
        blob = _read(files, store, _artifact_path(s["file"], name))
        if blob is None:
            out.append(Held(name, digest, ABSENT))
        elif not _verified(blob, digest):
            out.append(Held(name, digest, MISMATCH))
        else:
            try:
                out.append(Held(name, digest, READ, load_json_bounded(blob.decode("utf-8"), "a kept output", "show")))
            except (UnicodeDecodeError, ValueError, TooDeep):
                out.append(Held(name, digest, NOT_JSON))
    return out


def path_text(at: tuple) -> str:
    """A place as a path: keys and indexes joined by dots."""
    return ".".join(str(p) for p in at)


def places(value, path: str) -> list[tuple[tuple, object]]:
    """Every place `path` names in `value`, with the value there, in the value's order: one at most without `*`."""
    from onetrace_console.noise import ANY_INDEX

    parts = path.split(".")
    out: list[tuple[tuple, object]] = []

    def walk(v, i: int, at: tuple) -> None:
        if i == len(parts):
            out.append((at, v))
            return
        want = parts[i]
        if isinstance(v, dict):
            if want in v:
                walk(v[want], i + 1, (*at, want))
        elif isinstance(v, list):
            if want == ANY_INDEX:
                for n, x in enumerate(v):
                    walk(x, i + 1, (*at, n))
            elif want.isdigit() and int(want) < len(v):
                walk(v[int(want)], i + 1, (*at, int(want)))

    walk(value, 0, ())
    return out


def at_place(value, at: tuple):
    """(True, the value at a concrete place), or (False, None) where the place is not there."""
    v = value
    for p in at:
        if isinstance(v, dict) and isinstance(p, str) and p in v:
            v = v[p]
        elif isinstance(v, list) and isinstance(p, int) and p < len(v):
            v = v[p]
        else:
            return False, None
    return True, v


def same(a, b) -> bool:
    """Equal as JSON, of one type all the way down: `1` and `1.0`, `true` and `1`, `"1"` and `1` all differ."""
    return json.dumps(a, sort_keys=True, ensure_ascii=False) == json.dumps(b, sort_keys=True, ensure_ascii=False) and (
        type(a) is type(b)
    )


def value_html(v) -> str:
    """A value as a page draws it: JSON, in `<code>`; a time as every page draws one, the value as recorded in its
    `datetime`; a long one cut, its length and sha256 said."""
    from onetrace_console.words import _instant, escape, time_html

    if isinstance(v, str) and _instant(v) is not None:
        return time_html(v, attrs="data-field-time")
    from onetrace_console.viewer.page import _FINGERPRINT, fingerprint_html

    if isinstance(v, str) and _FINGERPRINT.fullmatch(v):
        #: A digest, short, its whole value one fold away, as every page draws one.
        return fingerprint_html(v)

    text = json.dumps(v, ensure_ascii=False, sort_keys=True)
    if len(text) <= LONGEST_VALUE:
        return f"<code>{escape(text)}</code>"
    d = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return (
        f'<code>{escape(text[: LONGEST_VALUE - 1])}…</code> <span class="note" data-field-cut title="sha256:{d}">'
        f"({len(text)} characters, sha256:{d[:12]}…)</span>"
    )
