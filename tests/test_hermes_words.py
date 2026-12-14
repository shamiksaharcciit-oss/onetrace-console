"""Hermes Agent's approvals and waits for a person, in words, on the step's page (tests/fixtures/hermes).

An approval step (`hermes.approval`) says the choice in words, who Hermes says decided and where it asked, and links
the tool call it gated (the step of the same turn with the same `hermes.tool_call_id`). A wait (`hermes.human_input`)
says what kind of wait, where, and how it ended. A choice or an outcome the console doesn't know is shown as Hermes
recorded it, never guessed.
"""

from __future__ import annotations

import copy
from html import unescape

from tests.test_hermes_runs import _stored


def _page(store, run_name: str, n: int) -> str:
    from onetrace_console.pages import render_execution

    run = _stored(store, run_name)
    return unescape(render_execution(run, store, generated_at="2026-12-10T00:00:00+00:00").pages[f"stage-{n}.html"])


def test_a_denied_approval_says_not_allowed_and_links_the_tool_call_it_gated(store, examined):
    page = _page(store, "turn-refused", 2)
    examined(1, "the refused approval's page")
    assert 'data-section="approval"' in page
    assert "Not allowed (Hermes recorded: deny)" in page
    assert 'href="stage-3.html"' in page and "delete_file" in page and "call-9" in page


def test_an_approval_allowed_once_says_so(store, examined):
    page = _page(store, "turn-five-kinds", 2)
    examined(1, "the allowed approval's page")
    assert "Allowed once (Hermes recorded: once)" in page and 'href="stage-3.html"' in page


def test_a_wait_says_what_it_was_and_how_it_ended(store, examined):
    page = _page(store, "turn-five-kinds", 5)
    examined(1, "the wait's page")
    assert 'data-section="wait"' in page
    assert "Waited for a person" in page and "clarify" in page and "answered" in page


def test_a_choice_not_known_is_shown_as_recorded():
    from onetrace_console import hermes_steps

    receipt = {
        "stage": {"index": "2", "instance": "1", "name": "hermes.approval"},
        "assertions": {"constants": {"hermes.tool_call_id": "call-9"}, "hermes.choice": "maybe-later"},
    }
    said = hermes_steps.section(copy.deepcopy(receipt), [])
    assert "maybe-later" in said and "as Hermes recorded it" in said
    assert "Not allowed" not in said and "Allowed" not in said


def test_no_approval_page_says_refused(store, examined):
    """An approval's page names the outcome, not an actor: never "Refused", for any choice the fixtures hold."""
    #: The approval's own section: the page's words, not the record's values (a fixture's session id says "refused").
    sections = [
        p.split('data-section="approval"', 1)[1].split("</section>", 1)[0]
        for p in (_page(store, "turn-refused", 2), _page(store, "turn-five-kinds", 2))
    ]
    examined(len(sections), "approval sections")
    assert [s for s in sections if "Refused" in s or "refused" in s] == []
