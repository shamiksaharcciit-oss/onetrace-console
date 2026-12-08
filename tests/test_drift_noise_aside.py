"""Drift sets the pipeline's noise aside, as its comparisons do (screen 23, Over time).

On the demo's P12, `onetrace drift` reports every run "diverged, first difference read_invoice": the step where
the runs differ only on `read_at`, a field P12 marks as noise. With the noise set aside:
- against run 1 (pzz-65, which permits another amount), each run first differs at recall_vendor;
- against the run before, pzz-66 differs at recall_vendor, and pzz-67 and pzz-68 at propose_payment.
Each run's line leads with that, and still names the report's own first difference under it, so the command's verdict
is never hidden. A pipeline that marks no noise reads as the report gives it.

Counted from the run the reference was made from (pzz-66), pzz-68 would read "Same, noise aside" and pzz-67
"Diverged at propose_payment": that is which runs Drift counts from, F2's rule, held by F2's test.
"""

from __future__ import annotations

import html
import re

NOISE_SAME = "Same, noise aside"
NOISE_AT = "Diverged at {step}, noise aside"


def _text(fragment: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def _page(shared_demo, label: str) -> str:
    return (shared_demo["folder"] / "store" / "pages" / f"drift-{label}.html").read_text(encoding="utf-8")


def _lines(page: str) -> dict[str, str]:
    """Each run's line in the runs table, by the run's id."""
    rows = re.findall(r'<tr data-run="[^"]+">.*?>(pzz-\d+[\w-]*)</a></td><td[^>]*data-line>(.*?)</td></tr>', page, re.S)
    return {run: _text(line) for run, line in rows}


def test_p12_s_drift_leads_each_run_with_the_noise_aside_answer(shared_demo, examined):
    lines = _lines(_page(shared_demo, "p12"))
    examined(len(lines), "runs compared on P12's drift page")
    want = {
        "pzz-66-invoice-agent-good": NOISE_AT.format(step="recall_vendor"),
        "pzz-67-invoice-agent-misread": NOISE_AT.format(step="recall_vendor"),
        "pzz-68-invoice-agent-fingerprint-changed": NOISE_AT.format(step="recall_vendor"),
    }
    _leads(lines, want)


def _leads(lines: dict[str, str], want: dict[str, str]) -> None:
    for run, lead in want.items():
        line = lines[run]
        assert line.startswith(lead), (run, line)
        #: The report's own verdict stays, named under the answer.
        assert ": diverged, first difference read_invoice" in line, (run, line)
        assert "read_at, a field marked as noise" in line, (run, line)


def test_drift_against_the_run_before_sets_noise_aside_too(shared_demo, examined):
    lines = _lines(_page(shared_demo, "p12-previous"))
    examined(len(lines), "runs compared on P12's drift page, each against the one before")
    _leads(
        lines,
        {
            "pzz-66-invoice-agent-good": NOISE_AT.format(step="recall_vendor"),
            "pzz-67-invoice-agent-misread": NOISE_AT.format(step="propose_payment"),
            "pzz-68-invoice-agent-fingerprint-changed": NOISE_AT.format(step="propose_payment"),
        },
    )


def test_a_pipeline_that_marks_no_noise_reads_as_the_report_gives_it(shared_demo, examined):
    from onetrace_console import noise
    from onetrace_console.overview import pipelines
    from onetrace_console.store import Store

    store = Store(shared_demo["folder"] / "store" / "store")
    quiet = [p for p in pipelines(store) if len(p.runs) > 1 and not noise.read(store, p.runs[0].declared_digest)]
    examined(len(quiet), "pipelines of two runs or more that mark no noise")
    assert quiet
    for p in quiet:
        assert "noise aside" not in _page(shared_demo, p.label.lower()), p.label


def test_a_pair_that_differs_only_in_noise_reads_same_and_keeps_the_report_s_words():
    from onetrace_console.drift import noise_line

    c = {"baseline": "1", "candidate": "2", "envelope": "diverged", "first_difference": ["read_invoice"]}
    lead, said = noise_line(c, {"raw": "read_invoice", "fields": ["read_at"], "at": None})
    assert lead == NOISE_SAME
    assert said == "against 1: diverged, first difference read_invoice · on read_at, a field marked as noise"
    lead, said = noise_line(c, {"raw": "read_invoice", "fields": ["read_at", "seq"], "at": "pay"})
    assert lead == NOISE_AT.format(step="pay") and said.endswith("on read_at, seq, fields marked as noise")
