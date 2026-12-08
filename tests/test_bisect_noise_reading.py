"""A pipeline's first run to leave the reference (screen 24), where the pipeline marks noise fields: both readings, as
the finding card gives both (`bisect_page.noise_html`), the one with the noise set aside leading.

1. First, said as its own reading: with the noise fields the pipeline marks set aside, the first run in recorded
   order whose stored comparison with the benchmark differs in a field that matters, and at which step
   (`compare_view._noise_first`, as the finding card reads it). On P12: pzz-67, at propose_payment. A run with no
   stored comparison with the benchmark is named as not compared, never read as the benchmark.
2. Beside it, onetrace's verdict, raw and unchanged, named as the verdict with the noise in it.
3. A pipeline that marks no noise field gets no second reading, and its answer is onetrace's verdict, unlabelled.
"""

from __future__ import annotations

import html
import re


def _text(part: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", part)).split())


def _section(page: str, name: str) -> str | None:
    from onetrace_console.sealed import _element

    m = re.search(rf'<(section|p|div)\b[^>]*\bdata-section="{name}"', page)
    return page[m.start() : _element(page, m.start(), m.group(1))] if m else None


def test_p12_gives_onetrace_s_reading_and_the_one_with_noise_set_aside(shared_demo, examined):
    from onetrace_console import bisect_page
    from onetrace_console.store import Store

    store = Store(shared_demo["folder"] / "store" / "store")
    keys = {r.run_id: r.key for r in store.runs()}
    page = (shared_demo["folder"] / "store" / "pages" / "bisect-p12.html").read_text(encoding="utf-8")
    answer, noise = _section(page, "bisect-answer"), _section(page, "bisect-noise")
    examined(2, "readings")
    assert answer is not None and noise is not None, "both readings"
    assert page.index('data-section="bisect-noise"') < page.index('data-section="bisect-answer"'), "noise aside leads"
    said = _text(noise)
    assert "above" not in said, said
    raw = _text(answer)
    assert raw.startswith(bisect_page.RAW_HEAD), raw
    assert "read_invoice" in raw, raw
    assert said.startswith(bisect_page.NOISE_HEAD), said
    assert re.search(
        r'data-left="' + keys["pzz-67-invoice-agent-misread"] + r'"[^>]*data-step="propose_payment"', noise
    )
    assert "pzz-67-invoice-agent-misread" in said and "propose_payment" in said and "pzz-66-invoice-agent-good" in said
    #: pzz-65 was recorded before the reference's run: listed apart, not read here (tests/test_bisect_before_reference.py).
    assert "pzz-65-invoice-agent-permit-other-amount" not in said, said


def test_a_pipeline_that_marks_no_noise_has_one_reading(shared_demo, examined):
    page = (shared_demo["folder"] / "store" / "pages" / "bisect-p1.html").read_text(encoding="utf-8")
    from onetrace_console import bisect_page

    examined(1, "page")
    assert 'data-section="bisect-noise"' not in page
    answer = _section(page, "bisect-answer")
    assert answer is not None and not _text(answer).startswith(bisect_page.RAW_HEAD)
