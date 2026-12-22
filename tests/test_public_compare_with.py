"""Compare with, on a public console (console 1.2, chooser B part 3).

A run of the baseline list not compared on the public console gets a plain "Compare with this run" form: the
visitor's Compare by run id (`visitor_compare`), which loads the comparison as a new page. No script: the public
console's content policy is the one it had before, with no `connect-src`. A static export shows the form disabled.
"""

from __future__ import annotations

import hashlib
import re

import pytest

#: sha256 of the public console's content policy as it was before the compare form came.
PUBLIC_POLICY = "209c64e2887950b3a17af7fb4c1ccc1727cfd580abc0467fccc14a8b60cedaff"
FORM = re.compile(r'<form method="post" action="/compare" data-visitor-compare-with>(.*?)</form>', re.S)


@pytest.fixture(scope="module")
def held(shared_demo):
    """The demo's store, and a run its list offers at least one run not compared yet."""
    from onetrace_console import baseline_picker
    from onetrace_console.store import Store

    store = Store(shared_demo["folder"] / "store" / "store")
    run = next(
        r
        for r in store.runs()
        if any(baseline_picker._held(store, x.run.key, r.key) is None for x in baseline_picker.suggestions(r, store)[0])
    )
    return store, run


def test_a_public_list_offers_a_plain_compare_form_the_visitor_compare_takes(held, examined):
    from onetrace_console import baseline_picker
    from onetrace_console.visitor_compare import read_pair, resolve

    store, run = held
    page = baseline_picker.section(run, store, public=True)
    forms = FORM.findall(page)
    examined(len(forms), "forms")
    assert forms and baseline_picker.NOT_HELD not in page and "<script" not in page
    for form in forms:
        fields = dict(re.findall(r'<input type="hidden" name="(a|b)" value="([^"]*)">', form))
        assert fields["b"] == run.run_id and baseline_picker.COMPARE_WITH in form
        body = f"a={fields['a']}&b={fields['b']}".encode("ascii")
        a, b = resolve(store, *read_pair("", body))
        assert b.key == run.key and a.key != run.key


def test_a_local_list_keeps_its_compare_buttons(held):
    from onetrace_console import baseline_picker

    store, run = held
    page = baseline_picker.section(run, store, public=False)
    assert "data-compare-post=" in page and not FORM.search(page)


def test_a_static_export_shows_the_form_disabled(held):
    from onetrace_console import baseline_picker
    from onetrace_console.compare_script import NEEDS_CONSOLE, exported

    store, run = held
    page = exported(baseline_picker.section(run, store, public=True))
    assert not FORM.search(page) and "<form" not in page
    assert f"disabled data-compare-needs-console>{baseline_picker.COMPARE_WITH}</button>" in page
    assert NEEDS_CONSOLE in page


def test_the_public_console_s_content_policy_is_unchanged():
    from onetrace_console.public import content_security_policy

    policy = content_security_policy(local=False)
    assert "connect-src" not in policy
    assert hashlib.sha256(policy.encode("utf-8")).hexdigest() == PUBLIC_POLICY
