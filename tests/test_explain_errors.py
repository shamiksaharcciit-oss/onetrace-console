"""Explain's errors, told apart (console 1.2.0.dev1): an HTTP reply is never "couldn't be reached".

onetrace-explain 0.3.4 says every failure to get an explanation on one line, exit 3, "the model couldn't be reached:"
before it, and for an HTTP reply its status alone ("HTTPError: 400"). The panel reads that status and says which it is,
with what to do: unreachable (network, name, time-out), the key refused (401, 403), the request rejected (400: low
credit a common cause), not found (404), busy or limited (429, 529), the provider's own error (5xx); and a reply with
nothing usable. The provider's own words for a 400 are in the reply's body, which 0.3.4 does not keep: a later
onetrace-explain gives them.

Each line below is recorded as 0.3.4 prints it, the 400 as a reader met it (Anthropic: "Your credit balance is too low to
access the Anthropic API", of which the command keeps the status).
"""

from __future__ import annotations

import pytest

from onetrace_console import explain

PREFIX = "onetrace-explain: the model couldn't be reached: https://api.anthropic.com/v1/messages: "
END = "; no explanation written"
RECORDED = {
    "rejected": PREFIX + "HTTPError: 400" + END,
    "key": PREFIX + "HTTPError: 401" + END,
    "forbidden": PREFIX + "HTTPError: 403" + END,
    "not-found": PREFIX + "HTTPError: 404" + END,
    "limited": PREFIX + "HTTPError: 429" + END,
    "overloaded": PREFIX + "HTTPError: 529" + END,
    "server": PREFIX + "HTTPError: 503" + END,
    "unreachable": PREFIX + "URLError: [Errno -3] Temporary failure in name resolution" + END,
    "timed-out": PREFIX + "URLError: timed out" + END,
    "refused": PREFIX + "URLError: [Errno 111] Connection refused" + END,
    "nothing": "onetrace-explain: the model couldn't be reached: https://api.anthropic.com/v1/messages: the reply has "
    "no message text" + END,
}
#: The class each recorded line is, and the words its message must hold.
WANT = {
    "rejected": ("rejected", "credit balance is too low", "billing page", "choose a model on this machine"),
    "key": ("key", "refused the key", "Set up Explain"),
    "forbidden": ("key", "refused the key"),
    "not-found": ("not-found", "no such model", "model's name"),
    "limited": ("busy", "Try again in a few minutes"),
    "overloaded": ("busy", "Try again in a few minutes"),
    "server": ("server", "an error of its own", "Try again later"),
    "unreachable": ("unreachable", "couldn't be reached", "network"),
    "timed-out": ("unreachable", "couldn't be reached"),
    "refused": ("unreachable", "couldn't be reached"),
    "nothing": ("nothing", "nothing usable"),
}


@pytest.mark.parametrize("name", sorted(RECORDED))
def test_each_failure_is_told_apart_with_what_to_do(name, examined):
    attempt = {"exit": "3", "stderr": RECORDED[name], "stdout": ""}
    kind, said = explain.error_class(RECORDED[name])
    shown = explain._attempt_line(attempt)
    examined(1, f"the {name} line")
    assert kind == WANT[name][0], (name, kind)
    for words in WANT[name][1:]:
        assert words in said and words.replace("'", "&#x27;") in shown, (name, words, shown)
    assert f'data-explain-error="{kind}"' in shown


@pytest.mark.parametrize("name", [n for n in RECORDED if "HTTPError" in RECORDED[n]])
def test_an_http_reply_is_never_said_to_be_unreachable(name, examined):
    shown = explain._attempt_line({"exit": "3", "stderr": RECORDED[name], "stdout": ""})
    examined(1, f"the {name} line")
    assert "couldn&#x27;t be reached" not in shown and "couldn't be reached" not in shown, shown
    assert "HTTPError: " + RECORDED[name].split("HTTPError: ")[1][:3] in shown, shown


def test_the_400_names_credit_as_a_common_cause_and_says_where_the_provider_s_words_come_from(examined):
    _kind, said = explain.error_class(RECORDED["rejected"])
    examined(1, "the 400")
    assert said.startswith("The provider refused the request")
    assert "The provider's own words come with a later onetrace-explain." in said
