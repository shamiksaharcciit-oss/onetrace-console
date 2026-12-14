"""1.1's known issue: a run whose check didn't finish when it arrived had "This run has not been checked" on its own
page, but its Authorization page said "No authorization records for this run", even for a run with gated steps. That
page was drawn without reading the record, so it can say nothing about what the record holds. It now says the record
was not checked (or could not be read), and how to have it checked; never "No authorization records".
"""

from __future__ import annotations

from html import unescape

import pytest

from tests.conftest import demo_copy


@pytest.fixture
def stored(shared_demo, tmp_path):
    from onetrace_console.store import Store

    folder = demo_copy(shared_demo, tmp_path / "demo")
    return Store(folder / "store" / "store"), tmp_path / "root"


def _drawn_unchecked(store, root, monkeypatch, run):
    from onetrace_console import pages, serve

    def refused(*a, **k):
        raise pages.PageError("this run has no check report")

    monkeypatch.setattr(pages, "render_execution", refused)
    serve._render_run_pages_one(run, store, root)
    return (root / "pages" / "runs" / run.key / pages.AUTHORIZATION).read_text(encoding="utf-8")


def test_the_authorization_page_of_a_run_not_checked_says_so_never_no_records(stored, monkeypatch, examined):
    from onetrace_console import authorization

    store, root = stored
    #: A run whose record declares gated steps: the 1.1 page denied them.
    run = next(r for r in store.runs() if r.run_id.startswith("pzz-67"))
    page = _drawn_unchecked(store, root, monkeypatch, run)
    said = unescape(page)
    examined(1, "Authorization page of a run not checked")
    assert authorization.HEADING not in said, "says the run has no authorization records, unread"
    assert 'data-state="not-read"' in page
    assert authorization.NOT_CHECKED_HEADING in said and authorization.NOT_CHECKED_LINE in said


def test_a_run_drawn_from_its_record_still_lists_its_gated_steps(stored, examined):
    """The pages drawn from a checked record are as before: gated steps listed, else "No records"."""
    from onetrace_console import authorization
    from onetrace_console.pages import AUTHORIZATION, render_execution

    store, _ = stored
    run = next(r for r in store.runs() if r.run_id.startswith("pzz-67"))
    page = render_execution(run, store, generated_at="2026-12-10T00:00:00+00:00").pages[AUTHORIZATION]
    examined(1, "Authorization page drawn from the record")
    assert 'data-state="gated"' in page and 'data-state="not-read"' not in page
    assert authorization.NOT_CHECKED_HEADING not in unescape(page)
