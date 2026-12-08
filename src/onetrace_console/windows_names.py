"""The names Windows cannot hold as files, said one way wherever a name is asked about.

Ingest asks on Windows, as a delivery arrives (`ingest._unholdable`); a stored run's paths are asked on Windows where
they become files (`checks.unholdable_here`: laying the run out, and the copy a decision is made in), never as its
record is read, which reads alike on every host; and a run's receipt page says, on any host, which of its names
Windows can't hold.
The rules are Windows' own, the same on every host this runs on: its device names (with or without an extension, any
case: `notes/NUL` was once written to the null device), its reserved characters and the control characters (a ':'
after a name's start among them, an alternate data stream), a trailing dot or space (which Windows drops), and the 8.3
short-name shape (which Windows may read as another file's name).
"""

from __future__ import annotations

import re
from pathlib import PurePosixPath

DEVICES = frozenset(
    {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {f"{d}{n}" for d in ("COM", "LPT") for n in "123456789¹²³"}
)
RESERVED = re.compile(r'[<>:"|?*\x00-\x1f]')
#: The 8.3 short-name shape: `~` and digits ending the name before its extension, as in `01-ZET~1.JSO` or `RECEIP~1`.
SHORT_NAME = re.compile(r"~[0-9]+(\.[^.]*)?$")
#: The receipt page's line for a run holding such names.
LINE = "This run holds {n} file names Windows can't hold, so a console on Windows can't lay it out"
#: The most names the line lists; the rest are counted.
LISTED = 20


def reason(name: str) -> str | None:
    """Why Windows cannot hold `name` as a file, or None if it can. `..` is a traversal, not a name: asked elsewhere."""
    for part in (p for p in PurePosixPath(name).parts if p != ".."):
        bad = RESERVED.search(part)
        if bad:
            return f"holds {bad.group(0)!r}, which is not allowed in a name on this host"
        if SHORT_NAME.search(part):
            return f"has the part {part!r} in the 8.3 short-name shape, which this host may read as another file's name"
        if part.endswith((".", " ")):
            return "has a part ending in a dot or a space, which this host drops"
        if part.split(".")[0].rstrip(" ").upper() in DEVICES:
            return f"names the device {part.split('.')[0]!r} on this host, not a file"
    return None


def unholdable(names) -> list[str]:
    """The names, of `names`, that Windows cannot hold, in their order."""
    return [n for n in names if reason(n) is not None]


def line_html(names: list[str]) -> str:
    """The receipt page's line: how many, then each name in the record's type, the rest counted. "" for none."""
    from onetrace_console.words import escape

    if not names:
        return ""
    shown = ", ".join(f'<code data-words="record">{escape(n)}</code>' for n in names[:LISTED])
    more = f", and {len(names) - LISTED} more" if len(names) > LISTED else ""
    return f'<p data-section="windows-names">{escape(LINE.format(n=len(names)))}: {shown}{more}.</p>'
