"""Proof's "Capture limits" panel, as screen 10 draws it (`capture_limits`): what each model call's record does not
hold, from its own not-recorded rows.

1. On a run with a model call (pzz-67): one panel, after Proof's four questions; for each call, its name and its
   capture level as the call's page says it, then each of its rows the record leaves out (the seed, the prefill
   logits' fingerprint) as "Not recorded", and that no replay of the sampler is recorded.
2. On a run with no model call (p7-41): no panel.
3. Nothing in it is a value the record does not state, and it says no cause.
"""

from __future__ import annotations

import html
import re

import pytest

PZZ_67 = "pzz-67-invoice-agent-misread"
P7_41 = "p7-41-cold-chain-decision-tampered"


def _text(part: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", part)).split())


@pytest.fixture(scope="module")
def proofs(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    out = {}
    for run_id in (PZZ_67, P7_41):
        run = next(r for r in store.runs() if r.run_id == run_id)
        out[run_id] = (folder / "store" / "pages" / "runs" / run.key / "proof.html").read_text(encoding="utf-8")
    return out


def test_a_run_with_a_model_call_says_what_its_record_leaves_out(proofs, examined):
    from onetrace_console import capture_limits as cl

    page = proofs[PZZ_67]
    panels = re.findall(r'<aside class="capture-limits" data-section="capture-limits">.*?</aside>', page, re.S)
    examined(len(panels), "panels")
    assert len(panels) == 1
    said = _text(panels[0])
    assert said.startswith(cl.TITLE)
    assert "Capture level L2-hosted" in said, said
    assert f"{cl.SEED} · {cl.NOT_RECORDED}" in said and cl.REPLAY[:1].upper() + cl.REPLAY[1:] in said, said
    assert page.index('data-section="questions"') < page.index('data-section="capture-limits"')
    assert not re.search(r"\b(why|because|caused?)\b", said, re.I)


def test_a_run_with_no_model_call_has_no_panel(proofs, examined):
    examined(1, "Proof without a model call")
    assert 'data-section="capture-limits"' not in proofs[P7_41]
