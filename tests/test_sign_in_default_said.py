"""The comment on the configuration's `sign_in` field says the default the schema gives it.

A comment that says the opposite of the code misleads whoever sets a console up from the source.
"""

import re
from pathlib import Path

from onetrace_console import config

SOURCE = Path(config.__file__).read_text(encoding="utf-8")


def _comment_above(field_line: str) -> str:
    lines = SOURCE.splitlines()
    at = next(i for i, line in enumerate(lines) if line.strip().startswith(field_line))
    block = []
    for line in reversed(lines[:at]):
        if not line.strip().startswith("#:"):
            break
        block.append(line.strip()[2:].strip())
    return " ".join(reversed(block))


def test_the_sign_in_field_s_comment_says_its_default(examined):
    on = config._SIGN_IN_SCHEMA["enabled"][1]
    said = _comment_above("sign_in: dict")
    examined(1, "comments on the sign_in field")
    assert on is True
    assert said.startswith("On by default"), said
    assert not re.search(r"\b[Oo]ff by default\b", said), said
