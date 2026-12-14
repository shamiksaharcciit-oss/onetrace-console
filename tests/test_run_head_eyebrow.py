"""A run page's head as the run screens draw it (`run_head`): the pipeline over the title, the title the run alone,
and the run's declared stages under it.

1. On "What changed", the head's eyebrow is "Run" and when it ran, with the Runs icon; the title is the run's id and
   nothing after it; the pipeline is in the crumbs. ("Proof" has its own title line, the run's name its eyebrow: tests/test_compact_run_head.py.)
2. Under the title, the stages the run's receipts declare, in order, joined by arrows. They are read from the
   record's contents, so a run whose record does not hold up shows them on "Proof" and not on "What changed".
3. On the demo: p9-46 (records agree) reads "p9-46-torque-baseline" over
   "read_tool_log → torque_check → station_decision"; p7-41 (contradicts its record) reads its id, and
   its stages "fill_gaps → excursion_check → release" on "Proof" only.
"""

from __future__ import annotations

import html
import re

import pytest

P9_46 = "p9-46-torque-baseline"
P7_41 = "p7-41-cold-chain-decision-tampered"


def _text(part: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", part)).split())


@pytest.fixture(scope="module")
def heads(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    out = {}
    for run_id in (P9_46, P7_41):
        run = next(r for r in store.runs() if r.run_id == run_id)
        for view in ("case.html", "proof.html"):
            page = (folder / "store" / "pages" / "runs" / run.key / view).read_text(encoding="utf-8")
            head = re.search(r'<section data-section="run-head">.*?</section>', page, re.S)
            assert head, (run_id, view)
            out[(run_id, view)] = head.group(0)
    return out


def _eyebrow(head: str) -> tuple[str, str]:
    m = re.search(r'<p class="eyebrow" data-eyebrow="([^"]+)">(.*?)</p>', head, re.S)
    assert m, head[:400]
    return m.group(1), _text(m.group(2))


def _title(head: str) -> str:
    m = re.search(r'<h1 class="run-title">(.*?)</h1>', head, re.S)
    assert m, head[:400]
    return _text(m.group(1))


def _stages(head: str) -> str | None:
    m = re.search(r'<p class="stages" data-section="stages" data-from="contents">(.*?)</p>', head, re.S)
    return _text(m.group(1)) if m else None


def test_the_eyebrow_says_when_it_ran_and_the_title_is_the_run_alone(heads, examined):
    examined(len(heads) // 2, "run heads")
    for (run_id, view), head in heads.items():
        if view != "case.html":
            continue
        icon, brow = _eyebrow(head)
        assert icon == "runs" and re.fullmatch(r"Run · ran \d{4}-\d\d-\d\d \d\d:\d\d:\d\d UTC", brow), (run_id, brow)
        #: Its pipeline is in the crumbs.
        label = "P9" if run_id == P9_46 else "P7"
        assert re.search(
            rf"^Runs / {label} .*/ {re.escape(run_id)}$",
            _text(re.search(r'<p class="crumbs">(.*?)</p>', head).group(1)),
        )
        assert _title(head) == run_id, (run_id, view)
        assert head.index('class="eyebrow"') < head.index('class="run-title"')


def test_the_declared_stages_under_the_title(heads, examined):
    examined(2, "views of p9-46")
    for view in ("case.html", "proof.html"):
        head = heads[(P9_46, view)]
        assert _stages(head) == "read_tool_log → torque_check → station_decision", view
        assert head.index('class="run-title"') < head.index('data-section="stages"')


def test_a_record_that_does_not_hold_up_shows_its_stages_on_proof_only(heads, examined):
    examined(2, "views of p7-41")
    assert _stages(heads[(P7_41, "proof.html")]) == "fill_gaps → excursion_check → release"
    assert _stages(heads[(P7_41, "case.html")]) is None


def test_the_eyebrow_and_stages_are_styled_in_the_head(examined):
    from onetrace_console.run_head import HEAD_CSS

    examined(1, "stylesheet")
    assert ":is(.shell .page,.cp) [data-section=run-head] p.eyebrow[data-eyebrow]{" in HEAD_CSS
    assert ":is(.shell .page,.cp) [data-section=run-head] p.eyebrow[data-eyebrow=runs]::before{" in HEAD_CSS
    assert ":is(.shell .page,.cp) [data-section=run-head] p.stages{" in HEAD_CSS
