"""A pipeline's first run to leave the reference (screen 24), where the pipeline marks noise fields: both readings, as
the finding card gives both (`bisect_page.noise_html`).

1. onetrace's verdict, raw, as before: the page's answer is unchanged.
2. Beside it, said as its own reading: with the noise fields the pipeline marks set aside, the first run in recorded
   order whose stored comparison with the benchmark differs in a field that matters, and at which step
   (`compare_view._noise_first`, as the finding card reads it). On P12: pzz-67, at propose_payment. A run with no
   stored comparison with the benchmark is named as not compared, never read as the benchmark.
3. A pipeline that marks no noise field gets no second reading.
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
    assert page.index('data-section="bisect-answer"') < page.index('data-section="bisect-noise"')
    said = _text(noise)
    assert said.startswith(bisect_page.NOISE_HEAD), said
    assert re.search(
        r'data-left="' + keys["pzz-67-invoice-agent-misread"] + r'"[^>]*data-step="propose_payment"', noise
    )
    assert "pzz-67-invoice-agent-misread" in said and "propose_payment" in said and "pzz-66-invoice-agent-good" in said
    assert "pzz-65-invoice-agent-permit-other-amount" in _text(_section(noise, "bisect-noise-gaps") or ""), said


def test_a_pipeline_that_marks_no_noise_has_one_reading(shared_demo, examined):
    page = (shared_demo["folder"] / "store" / "pages" / "bisect-p1.html").read_text(encoding="utf-8")
    examined(1, "page")
    assert 'data-section="bisect-noise"' not in page
