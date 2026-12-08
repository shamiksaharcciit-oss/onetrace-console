"""A run's page names one run it is compared with (the hard-case screen's rule, for every run): the header's chip, the
graph's line, "What changed?" and the trail's first step name the same run, the one the page's comparison compares
(`what_changed.named`): the stored comparison the page is marked from where it draws one, the rules' pick otherwise.
The rules' own pick, where it differs and isn't held, stays offered beneath as a comparison to make.

1. On every run's sealed page, as a public console draws it (the shared demo) and as a local one does: the header's
   chip ("vs <run>" beside it) names the same run as "What changed?".
2. p9-48: both name p9-46-torque-baseline, the run its stored comparison compares.
"""

from __future__ import annotations

import html
import re

import pytest

P9_48, P9_46 = "p9-48-torque-one-bolt-low", "p9-46-torque-baseline"


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    return folder, store, {r.run_id: r for r in store.runs()}


def _names(page: str) -> tuple[str | None, str | None]:
    """(the run the header's chip names, the run "What changed?" names) on a run's page."""
    #: The chip's word is the table's; the run it compares with is beside it ("vs <run>", "the comparison with <run>").
    chip = re.search(r'<span class="beside">(?:vs|the comparison with) ([^ <]+)', page)
    section = re.search(r'<section data-section="what-changed".*?</section>', page, re.S)
    said = (
        re.search(r'data-what-changed="(?:rule|named)"[^>]*>Compared with ([^ ,<]+)', section.group(0))
        if section
        else None
    )
    return (html.unescape(chip.group(1)) if chip else None, html.unescape(said.group(1)) if said else None)


def test_every_run_s_page_names_one_run_as_a_public_console_draws_it(demo, examined):
    folder, _store, runs = demo
    checked = 0
    for name, run in runs.items():
        page = (folder / "store" / "pages" / "runs" / run.key / "case.html").read_text(encoding="utf-8")
        chip, said = _names(page)
        if chip is None:
            continue
        assert said == chip, (name, chip, said)
        checked += 1
    examined(checked, "runs' pages with a compared-with chip")
    assert checked >= 10


def test_as_a_local_console_draws_it_too(demo, examined):
    from onetrace_console import what_changed

    folder, store, runs = demo
    checked = 0
    for name, run in runs.items():
        page = (folder / "store" / "pages" / "runs" / run.key / "case.html").read_text(encoding="utf-8")
        chip, _said = _names(page)
        if chip is None:
            continue
        section = what_changed.section(run, store, public=False)
        said = re.search(r'data-what-changed="(?:rule|named)"[^>]*>Compared with ([^ ,<]+)', section)
        assert said and html.unescape(said.group(1)) == chip, (name, chip, section[:300])
        checked += 1
    examined(checked, "local sections")
    assert checked >= 10


def test_p9_48_names_p9_46_the_run_its_comparison_compares(demo, examined):
    from onetrace_console import what_changed

    folder, store, runs = demo
    run = runs[P9_48]
    page = (folder / "store" / "pages" / "runs" / run.key / "case.html").read_text(encoding="utf-8")
    examined(1, "p9-48's page")
    assert _names(page) == (P9_46, P9_46)
    named = what_changed.named(run, store, public=True)
    assert named is not None and store.get_run(named.run_a).run_id == P9_46
