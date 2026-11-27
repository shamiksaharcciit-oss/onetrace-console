"""A model call's identity as its record has it (`model_call.state_of`, `named_model`), on P10's two records
(model-call-record/1.0) and P12's (1.1) in the demo.

1. A call page's title names the model as the record has it: observed, or declared and marked "declared, not
   observed"; "not recorded" only where the record names none. P10's hosted call read "Model call not recorded ·
   hosted", though its record declares a model.
2. The call page's Overview has a card, "Identity, as declared": the model, the engine, its version and the main
   settings, each with its state (observed, declared, not observed, not applicable, or not recorded).
3. A step's page folds each model-call record to one line -- the model, the kind, and how many fields are in each
   state -- with the full field table one click away; its counts are read from the same states as the card, and the
   test holds the two to each other for each record.
"""

from __future__ import annotations

import html
import re

import pytest

STATES = ("observed", "declared", "not observed", "not applicable", "not recorded")


def _text(markup: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


def _run_dir(shared_demo, run_id: str):
    runs = shared_demo["folder"] / "store" / "pages" / "runs"
    for case in runs.glob("*/case.html"):
        title = re.search(r"<title>(.*?)</title>", case.read_text(encoding="utf-8"), re.S)
        if title and title.group(1).strip().endswith(run_id):
            return case.parent
    raise AssertionError(run_id)


@pytest.fixture(scope="module")
def p10(shared_demo):
    return _run_dir(shared_demo, "pz-51-agent-baseline")


@pytest.fixture(scope="module")
def p12(shared_demo):
    return _run_dir(shared_demo, "pzz-66-invoice-agent-good")


def test_the_title_names_the_declared_model_and_marks_it(p10, examined):
    pages = sorted(p10.glob("call-*.html"))
    titles = {
        p.name: _text(re.search(r"<h1>(.*?)</h1>", p.read_text(encoding="utf-8"), re.S).group(1))
        for p in pages
        if re.fullmatch(r"call-[0-9]+(-[0-9]+)?\.html", p.name)
    }
    examined(len(titles), "P10's call pages")
    assert titles, sorted(p.name for p in pages)
    hosted = [t for t in titles.values() if "hosted" in t and "self-hosted" not in t]
    assert hosted, titles
    for t in hosted:
        assert "example-hosted-model" in t and "declared, not observed" in t and "not recorded" not in t, t


def _card(page: str, name: str = "") -> dict[str, str]:
    card = re.search(r'<section data-section="identity-declared"[^>]*>(.*?)</section>', page, re.S)
    assert card, f"no Identity, as declared card on {name}"
    assert "Identity, as declared" in _text(card.group(1))
    return dict(re.findall(r'<tr data-identity="([^"]+)" data-state="([^"]+)">', card.group(1)))


def test_the_overview_has_an_identity_card_with_each_field_s_state(p10, p12, examined):
    seen = 0
    for run in (p10, p12):
        for page in run.glob("call-*.html"):
            if not re.fullmatch(r"call-[0-9]+(-[0-9]+)?\.html", page.name):
                continue
            card = _card(page.read_text(encoding="utf-8"), page.name)
            assert {"model", "engine", "version"} <= set(card), card
            #: Its table in a named scroll region, as every wide table: nothing past the window's edge.
            assert 'data-scroll="identity-declared"' in page.read_text(encoding="utf-8"), page.name
            assert set(card.values()) <= set(STATES), card
            seen += 1
    examined(seen, "call Overview pages")
    assert seen >= 3


def test_each_record_is_folded_to_a_line_whose_counts_and_the_card_agree(p10, p12, examined):
    checked = 0
    for run in (p10, p12):
        for stage in run.glob("stage-*.html"):
            page = stage.read_text(encoding="utf-8")
            for name, summary, table in re.findall(
                r'<details data-model-call-fold="([^"]+)"><summary>(.*?)</summary>(.*?)</table>', page, re.S
            ):
                said = _text(summary)
                states = re.findall(r'<tr data-field="[^"]+" data-state="([^"]+)">', table)
                for state in ("observed", "declared", "not observed"):
                    n = sum(1 for s in states if _bucket(s) == state)
                    assert f"{n} {state}" in said, (name, state, n, said)
                #: The call page's card reads the same states as the folded table for the same fields.
                call = _call_page(run, stage.name, name)
                card = _card(call.read_text(encoding="utf-8"), call.name)
                rows = dict(re.findall(r'<tr data-field="([^"]+)" data-state="([^"]+)">', table))
                for field, state in card.items():
                    if field in _FIELDS and _FIELDS[field] in rows:
                        assert state == _bucket(rows[_FIELDS[field]]), (name, field, state, rows[_FIELDS[field]])
                checked += 1
    examined(checked, "model-call records folded")
    assert checked >= 3


_FIELDS = {"engine": "engine.name", "version": "engine.version"}


def _bucket(status: str) -> str:
    return "declared" if status.startswith("declared") else status


def _call_page(run, stage_page: str, name: str):
    index = re.fullmatch(r"stage-([0-9]+)\.html", stage_page).group(1)
    middle = name[len("model_call") : -len(".json")]
    page = run / (f"call-{index}" + (f"-{middle[1:]}" if middle else "") + ".html")
    assert page.is_file(), page
    return page
