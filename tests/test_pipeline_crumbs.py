"""Breadcrumbs as the screens draw them: a pipeline's pages under "Pipelines", the pipeline by its label and its
builder's name (`pipeline_pages.named`); a run's pages under "Runs", its pipeline by that same name.

1. A pipeline's page, its first run to leave the reference, its Memory tab, its noise fields and its drift: the
   crumbs open with "Pipelines", linked to the Pipelines page, then the pipeline as its page's title names it, then
   the page where it is one of the pipeline's own.
2. A run's page: "Runs", the pipeline by the same name, then the run.
3. The run's unsealed page, its step pages and its receipts: "Runs", the pipeline by that name, the run (linked to its
   case), then the page.
"""

from __future__ import annotations

import html
import re

import pytest

PZZ_67 = "pzz-67-invoice-agent-misread"


def _crumbs(page: str) -> tuple[str, str]:
    m = re.search(r'<p class="crumbs"(?: data-section="crumbs")?>(.*?)</p>', page, re.S)
    assert m, page[:300]
    first = re.search(r'<a href="([^"]+)">', m.group(1))
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).split()), first.group(1) if first else ""


def _title(pages) -> str:
    """The pipeline as its own page's title names it."""
    page = (pages / "pipeline-p12.html").read_text(encoding="utf-8")
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", re.search(r"<h1>(.*?)</h1>", page, re.S).group(1))).split())


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.overview import pipelines
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    p12 = next(p for p in pipelines(store) if p.label == "P12")
    return folder / "store" / "pages", store, p12


def test_a_pipeline_s_pages_open_with_pipelines_then_the_pipeline_by_name(demo, examined):
    from onetrace_console import bisect_page, memory_tab

    pages, _store, _p12 = demo
    name = _title(pages)
    assert name == "P12 · invoice agent", name
    want = {
        "pipeline-p12.html": f"Pipelines / {name}",
        "bisect-p12.html": f"Pipelines / {name} / {bisect_page.TITLE}",
        "pipeline-p12-memory.html": f"Pipelines / {name} / {memory_tab.TITLE}",
        "drift-p12.html": f"Pipelines / {name} / Drift",
    }
    examined(len(want), "pipeline pages")
    for rel, crumbs in want.items():
        said, href = _crumbs((pages / rel).read_text(encoding="utf-8"))
        assert said == crumbs, (rel, said)
        assert href == "pipelines.html", (rel, href)


def test_a_run_s_page_names_its_pipeline_the_same_way(demo, examined):
    pages, store, _p12 = demo
    name = _title(pages)
    run = next(r for r in store.runs() if r.run_id == PZZ_67)
    examined(1, "run page")
    said, _href = _crumbs((pages / "runs" / run.key / "case.html").read_text(encoding="utf-8"))
    assert said == f"Runs / {name} / {PZZ_67}", said


def test_a_run_s_unsealed_step_and_receipt_pages_name_its_pipeline_the_same_way(demo, examined):
    from onetrace_console import sealed, stage_pages

    pages, store, _p12 = demo
    name = _title(pages)
    run = next(r for r in store.runs() if r.run_id == PZZ_67)
    folder = pages / "runs" / run.key
    want = {
        "compared.html": f"Runs / {name} / {PZZ_67} / {sealed.COMPARED_TITLE}",
        "stage-2.html": f"Runs / {name} / {PZZ_67} / {stage_pages.CRUMB}",
        "receipt.html": f"Runs / {name} / {PZZ_67} / Receipt",
    }
    examined(len(want), "run pages")
    for rel, crumbs in want.items():
        said, _href = _crumbs((folder / rel).read_text(encoding="utf-8"))
        assert said == crumbs, (rel, said)
