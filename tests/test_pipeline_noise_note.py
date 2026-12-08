"""A pipeline whose comparisons first differ only on a field marked as noise says so on its page.

On the demo's P12, both stored comparisons first differ at read_invoice on `read_at`, a field the pipeline marks as
noise; with the noise set aside, each first differs at propose_payment. The page's "Where comparisons first differ"
card ends with the mockup's line (screen 22), and each run's line in the runs table names the noise and where the
first difference that matters is. A pipeline that marks no noise says nothing of it.
"""

from __future__ import annotations

import html
import re


def _text(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def _page(shared_demo, label: str) -> str:
    return (shared_demo["folder"] / "store" / "pages" / f"pipeline-{label}.html").read_text(encoding="utf-8")


def test_p12_s_card_says_both_first_differ_on_a_noise_field(shared_demo, examined):
    page = _page(shared_demo, "p12")
    card = re.search(r'<section class="first-differ" data-section="first-differ">.*?</section>', page, re.S)
    assert card
    said = _text(card.group(0))
    examined(1, "pipeline cards")
    assert (
        "Both first differ at read_invoice on read_at, a field marked as noise. Noise aside, see each comparison."
        in said
    ), said


def test_p12_s_runs_table_names_the_noise_and_the_first_difference_that_matters(shared_demo, examined):
    page = _page(shared_demo, "p12")
    rows = dict(
        re.findall(
            r'<tr data-run="[^"]+"[^>]*>.*?(pzz-6[5-8][\w-]*)<.*?<td[^>]*data-line="vs">(.*?)</td></tr>', page, re.S
        )
    )
    examined(len(rows), "runs")
    for run in ("pzz-67-invoice-agent-misread", "pzz-68-invoice-agent-fingerprint-changed"):
        line = _text(rows[run])
        assert "read_invoice" in line and "on read_at, a field marked as noise" in line, (run, line)
        assert "noise aside: propose_payment" in line, (run, line)


def test_a_pipeline_that_marks_no_noise_says_nothing_of_it(shared_demo, examined):
    from onetrace_console import noise
    from onetrace_console.overview import pipelines
    from onetrace_console.store import Store

    store = Store(shared_demo["folder"] / "store" / "store")
    quiet = [p for p in pipelines(store) if not noise.read(store, p.runs[0].declared_digest)]
    examined(len(quiet), "pipelines that mark no noise")
    assert quiet
    for p in quiet:
        assert "marked as noise" not in _page(shared_demo, p.label.lower()), p.label
