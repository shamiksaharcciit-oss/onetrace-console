"""The button run kit's check 4 finds a successful local sign-in in the console's own log by a PowerShell `-like` pattern:
the pattern must match the request line the console really writes for one (run 2 on kit 4, 17 Dec: the form posts to
/signin, and the line read `"POST /signin HTTP/1.1" 303`; kit 5's `/signin/local` pattern could never match).

The kit's steps carry exactly `KIT_SIGNIN_LIKE` (checked when a kit is cut). Here a real local sign-in through a served
console writes its request line, and the pattern, read as `-like` reads it (`*` any text, case ignored), matches that
line and no other; the client address is the text before " - ".
"""

from __future__ import annotations

import fnmatch

from tests.test_signin_flow import _get_signin_form, _post, signin_enabled  # noqa: F401 - a fixture, requested by name

#: Block 3's pattern, word for word.
KIT_SIGNIN_LIKE = '* - "POST /signin HTTP/1.1" 303 *'


def _like(line: str, pattern: str) -> bool:
    """PowerShell's `-like`: `*` and `?` wildcards, case ignored."""
    return fnmatch.fnmatchcase(line.lower(), pattern.lower())


def test_the_kit_s_pattern_matches_the_console_s_line_for_a_successful_local_sign_in(
    signin_enabled,
    capfd,
    examined,  # noqa: F811
):
    base = signin_enabled
    csrf, form_token = _get_signin_form(base)
    capfd.readouterr()
    status, _body, _headers, _ = _post(
        base,
        "/signin",
        f"username=alice&password=correct+horse+battery+staple&csrf_token={form_token}".encode(),
        headers={"Cookie": f"onetrace_csrf={csrf}", "Content-Type": "application/x-www-form-urlencoded"},
    )
    lines = capfd.readouterr().err.splitlines()
    matched = [line for line in lines if _like(line, KIT_SIGNIN_LIKE)]
    examined(len(lines), "lines the sign-in wrote")
    assert status == 303
    assert [line.split(" - ", 1)[0] for line in matched] == ["127.0.0.1"]
