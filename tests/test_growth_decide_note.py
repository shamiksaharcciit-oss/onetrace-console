"""`admin growth decide … yes --note <text>` is refused, saying why: a note goes only with no (a decline's reason).

Refused before the configuration or the store is read, so nothing is decided or audited.
"""

from __future__ import annotations


def test_yes_with_a_note_is_refused_saying_a_note_goes_only_with_no(capsys, examined):
    from onetrace_console import __main__

    code = __main__._admin_growth_decide(["wf", "req-1", "--as", "ana", "yes", "--note", "looks fine"])
    err = capsys.readouterr().err
    examined(1, "decide yes with a note")
    assert err == (
        "refusing: a note goes only with no, as the reason a request is declined; nothing was decided\n"
        "fix: answer yes without --note, or no with it\n"
    )
    assert code == 2
