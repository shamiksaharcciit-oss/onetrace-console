"""Where "What changed?" has no comparison held, it says once that the run is not compared, and names the run it would
be compared with as only that.

On the public demo's run that contradicts its record, the section began "Compared with p1-02-baseline-set2, the
nearest earlier benchmark", then said "Not compared": a reader takes both. Read on the public demo as built: p1-11, a
run whose record holds and whose comparison is not held (a run whose record contradicts itself now offers none at
all), and a run whose comparison is held beside it.
"""

from __future__ import annotations

import html
import re

from tests.test_run_page_order import _pages_of


def _section(page: str) -> str:
    found = re.search(r'<section data-section="what-changed".*?</section>', page, re.S)
    assert found, "no What changed? section"
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", found.group(0))).split())


def test_a_run_with_no_comparison_held_says_not_compared_once_and_names_the_run_it_would_use(shared_demo, examined):
    #: A run whose record holds: one whose record contradicts itself offers no comparison at all (the hard case's
    #: rule, tests/test_contradicting_run_page.py), so p1-14 is no longer this rule's run.
    said = _section(_pages_of(shared_demo, "p1-11-candidate-set5")["case.html"])
    examined(1, "section")
    assert "Compared with" not in said, said
    assert said.count("Not compared") + said.count("not compared") == 1, said
    #: As the card words it on the sealed page: one run and one reason, and when the page was sealed.
    assert (
        "Not compared when this page was sealed. Suggested: p1-02-baseline-set2, the nearest earlier run with the same "
        "inputs that is marked as a benchmark" in said
    ), said


def test_a_run_whose_comparison_is_held_still_says_compared_with(shared_demo, examined):
    said = _section(_pages_of(shared_demo, "p1-08-candidate-set2")["case.html"])
    examined(1, "section")
    assert said.startswith("What changed? Compared with p1-02-baseline-set2"), said
    assert "Not compared" not in said
