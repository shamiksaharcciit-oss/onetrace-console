"""Proof's breadcrumbs end with its title line, as screen 10 draws them (`run_head.as_proof`): "Runs / <pipeline> /
<run> / Verification & coverage"; "What changed" keeps its crumbs ending at the run."""

from __future__ import annotations

import html
import re

PZZ_67 = "pzz-67-invoice-agent-misread"


def _crumbs(page: str) -> str:
    m = re.search(r'<p class="crumbs">(.*?)</p>', page, re.S)
    assert m
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).split())


def test_proof_s_crumbs_end_with_its_title(shared_demo, examined):
    from onetrace_console import run_head
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    run = next(r for r in store.runs() if r.run_id == PZZ_67)
    pages = folder / "store" / "pages" / "runs" / run.key
    proof, case = (_crumbs((pages / v).read_text(encoding="utf-8")) for v in ("proof.html", "case.html"))
    examined(2, "views' crumbs")
    assert proof == f"{case} / {run_head.PROOF_TITLE}", (proof, case)
    assert case.endswith(PZZ_67)
