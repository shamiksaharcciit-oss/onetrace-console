"""A row's other fields behind "More": a popover the browser opens by itself, with no script, so the table keeps to seven
columns and each row to two lines. A static export's pages carry no button: there it is a fold (`as_folds`)."""

from __future__ import annotations

import re

MORE = "More"


def popover(key: str, inner: str) -> str:
    """`inner` behind the button; `key` names the row on its page."""
    return (
        f'<button type="button" class="btn-secondary more-of" popovertarget="more-{key}">{MORE}</button>'
        f'<div id="more-{key}" popover class="more-of">{inner}</div>'
    )


def fold(inner: str) -> str:
    return f'<details class="more-of"><summary>{MORE}</summary><div class="more-of">{inner}</div></details>'


_POPOVER = re.compile(
    r'<button type="button" class="btn-secondary more-of" popovertarget="[\w-]+">[^<]*</button>'
    r'<div id="more-[\w-]+" popover class="more-of">(.*?)</dl></div>',
    re.S,
)


def as_folds(page: str) -> str:
    """`page` with each such popover as its fold, its words as they were. Each ends with its list of fields."""
    return _POPOVER.sub(lambda m: fold(m.group(1) + "</dl>"), page)
