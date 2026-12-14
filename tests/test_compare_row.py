"""The Comparisons page's row to choose two runs (`compare_row`): above the list, each pipeline's own form with the same
fields and request as on its page, one shown at a time by the stylesheet alone, and the two-step pages one link away."""

from __future__ import annotations

import re

import pytest

from onetrace_console import compare_row
from onetrace_console.overview import pipelines
from tests.test_benchmarks import demo  # noqa: F401 - the fixture

PAIR = re.compile(r'<div class="pair" data-pair-of="(P\d+)" data-runs="\d+">(.*?)</div>', re.S)


def test_it_comes_before_the_list(demo, examined):  # noqa: F811
    folder, _store, _runs = demo
    page = (folder / "store" / "pages" / "comparisons.html").read_text(encoding="utf-8")
    examined(1, "the Comparisons page")
    assert 0 < page.index('data-section="choose"') < page.index('data-section="comparisons"')
    assert page.count('data-section="choose"') == 1


@pytest.mark.parametrize("public", [False, True])
def test_each_pipeline_has_its_own_page_s_form_and_its_browse_link(demo, public, examined):  # noqa: F811
    from onetrace_console import frame
    from onetrace_console.pipeline_pages import _local_picker, _picker

    _folder, store, _runs = demo
    with frame.rendering(onedoor=False, sign_in=False, public=public):
        page = compare_row.section(store)
        forms = {p.label: _picker(p) or _local_picker(p) for p in pipelines(store)}
    found = dict(PAIR.findall(page))
    examined(len(found), "pipelines")
    assert set(found) == set(forms)
    for p in pipelines(store):
        drawn = re.search(r"<form\b.*?</form>", found[p.label], re.S)
        assert (drawn.group(0) if drawn else "") in forms[p.label] and bool(drawn) == (len(p.runs) > 1), p.label
        assert f'href="choose-{p.label.lower()}.html">{compare_row.BROWSE}</a>' in found[p.label]
        assert compare_row.ONE_PIPELINE in found[p.label]
        assert f"option[value={p.label}]:checked) [data-pair-of={p.label}]{{display:block}}" in page
    #: The forms need no script; a local console's row carries one, for the picked run's list, and a public one's none.
    from onetrace_console.compare_with_script import COMPARE_WITH_SCRIPT

    assert "<script" not in page.replace(COMPARE_WITH_SCRIPT, "" if not public else COMPARE_WITH_SCRIPT)
    assert (COMPARE_WITH_SCRIPT in page) == (not public)


def test_an_export_presses_nothing_and_keeps_the_links(demo, examined):  # noqa: F811
    from onetrace_console.explain import _NO_PRESSES

    _folder, store, _runs = demo
    served = compare_row.section(store)
    token = _NO_PRESSES.set(True)
    try:
        page = compare_row.section(store)
    finally:
        _NO_PRESSES.reset(token)
    examined(1, "an exported row")
    assert "<form" not in page and "<select" not in page and 'href="choose-p1.html"' in page
    assert compare_row.as_links(served) == page


def test_a_stored_pair_is_one_line_its_key_apart_and_its_whole_name_the_cell_s_title(demo, examined):  # noqa: F811
    folder, store, _runs = demo
    page = (folder / "store" / "pages" / "comparisons.html").read_text(encoding="utf-8")
    examined(len(store.comparisons()), "stored pairs")
    for c in store.comparisons():
        row = re.search(rf'<tr data-key="{c.key}">(.*?)</tr>', page, re.S).group(1)
        assert f'<a href="diff/{c.key}.html" aria-label="Open the comparison">Open</a>' in row
        for key in (c.run_a, c.run_b):
            assert f'title="{store.get_run(key).run_id}"' in row and f'<span class="key"> · {key[:12]}</span>' in row
