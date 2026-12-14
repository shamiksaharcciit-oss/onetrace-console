"""Every chip on every page of both demos comes from the glossary's table (`chips.TABLE`): the verdicts, the comparison
marks, the answers on the evidence ladder and the verifier's own row words. Each chip names its row (`data-chip`), says
that row's word and nothing else, and carries its row's colour; what qualifies it (a stage, a baseline, a reason, a count)
is plain text beside it. A ladder row's answer is its state's word in the table. No page builds a chip of its own: a chip
outside the table is named, and no module but `chips` writes a chip's markup.

Each word a page drew before the table, and the chip it draws now: what the chip says, its colour, and what stands
beside it, in ink.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

from onetrace_console import chips

REPO = Path(__file__).resolve().parents[1]
_VOID = {"br", "img", "input", "meta", "link", "hr", "col", "source", "wbr", "area", "base", "embed", "param", "track"}


class _Chips(HTMLParser):
    """Each chip on a page, as (what, attributes, text): an element of class pill or chip, a graph's chip text, and a
    ladder row's answer (the first span of a rung or badge row's last cell)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[dict] = []
        self.found: list[tuple[str, dict, str]] = []

    def handle_starttag(self, tag, attrs):
        if tag in _VOID:
            return
        a = {k: v or "" for k, v in attrs}
        cls = a.get("class", "").split()
        what = ""
        if tag == "text" and "chip" in cls:
            what = "graph"
        elif tag not in ("rect", "svg") and ("pill" in cls or "chip" in cls):
            what = "chip"
        elif tag == "span" and len(self.stack) >= 2:
            td, tr = self.stack[-1], self.stack[-2]
            if (
                td["tag"] == "td"
                and tr["tag"] == "tr"
                and ("data-rung" in tr["a"] or "data-badge" in tr["a"])
                and "data-state" in tr["a"]
                and not td["spans"]
                and not "".join(td["text"]).strip()
            ):
                what = "rung"
                a = {**a, "row-state": tr["a"].get("data-state", ""), "row-cells": tr}
        if self.stack and tag == "span":
            self.stack[-1]["spans"] += 1
        self.stack.append({"tag": tag, "a": a, "what": what, "text": [], "spans": 0})

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i]["tag"] == tag:
                el = self.stack.pop(i)
                text = "".join(el["text"])
                if el["what"]:
                    self.found.append((el["what"], el["a"], " ".join(text.split())))
                if self.stack:
                    self.stack[-1]["text"].append(text)
                return

    def handle_data(self, data):
        if self.stack:
            self.stack[-1]["text"].append(data)


def chips_on(html: str) -> list[tuple[str, dict, str]]:
    p = _Chips()
    p.feed(html)
    return p.found


def outside(html: str) -> list[str]:
    """Each chip on the page that isn't one of the table's, as it reads."""
    out = []
    for what, a, text in chips_on(html):
        if what == "rung":
            want = chips.RUNG_WORD.get(a.get("row-state", ""))
            if text not in chips.TABLE or (want and text != want):
                out.append(f"ladder answer {text!r} ({a.get('row-state')})")
            continue
        if what == "graph":
            #: A graph's box draws its state's words in its own SVG, coloured by its box's tone: the words are the
            #: table's.
            if text not in chips.TABLE:
                out.append(f"graph {text!r}: not a word of the table")
            continue
        row = chips.BY_SLUG.get(a.get("data-chip", ""))
        if row is None:
            out.append(f"{what} {text!r}: names no row")
        elif text != row.word:
            out.append(f"{what} {text!r}: not its row's word {row.word!r}")
        elif what != "graph" and a.get("data-colour") != row.colour:
            out.append(f"{what} {text!r}: colour {a.get('data-colour')!r}, its row's is {row.colour!r}")
    return out


@pytest.fixture(scope="module")
def capture_demo(tmp_path_factory):
    from tests.test_checks import _require_installed

    _require_installed()
    folder = tmp_path_factory.mktemp("capture-demo") / "demo"
    got = subprocess.run(
        [sys.executable, "-B", "-m", "onetrace_console", "demo", "--public", "--build", str(folder), "--captures"],
        capture_output=True,
        text=True,
        timeout=900,
        env={
            **{k: v for k, v in os.environ.items() if k != "ONETRACE_CONSOLE_CONFIG"},
            "PYTHONPATH": str(REPO / "src"),
        },
    )
    assert got.returncode == 0, got.stderr[-2000:]
    return folder


def _pages(folder: Path) -> list[Path]:
    pages = sorted((folder / "store" / "pages").rglob("*.html"))
    assert pages, folder
    return pages


@pytest.mark.parametrize("which", ["main", "capture"])
def test_every_chip_on_every_page_of_both_demos_is_one_of_the_table_s(which, shared_demo, capture_demo, examined):
    folder = shared_demo["folder"] if which == "main" else capture_demo
    bad: dict[str, list[str]] = {}
    seen = 0
    for page in _pages(folder):
        html = page.read_text(encoding="utf-8")
        seen += len(chips_on(html))
        stray = outside(html)
        if stray:
            bad[str(page.relative_to(folder))] = sorted(set(stray))[:6]
    examined(seen, f"chips on the {which} demo's pages")
    assert seen
    assert not bad, {k: bad[k] for k in sorted(bad)[:12]} | {"pages": len(bad)}


def test_sabotage_a_chip_of_a_page_s_own_is_named(shared_demo, examined):
    page = next(p for p in _pages(shared_demo["folder"]) if p.name == "home.html")
    html = page.read_text(encoding="utf-8")
    examined(1, "a page with a planted chip")
    assert outside(html) == []
    planted = html.replace("</h1>", '</h1><span class="pill ok">Looks fine</span>', 1)
    assert outside(planted) == ["chip 'Looks fine': names no row"]
    worded = html.replace("</h1>", '</h1><span class="pill" data-chip="yes" data-colour="held">Records agree</span>', 1)
    assert outside(worded) == ["chip 'Records agree': not its row's word 'Yes'"]


def test_no_module_but_chips_writes_a_chip_s_markup(examined):
    src = REPO / "src" / "onetrace_console"
    mark = re.compile(r'class=\\?"(?:[^"]*\s)?(?:pill|chip|call-chip)(?=[\s"\\])')
    #: The graph's boxes draw their state as SVG, a rect and its words: the one drawer outside `chips`, its words held
    #: to the table on every page by the test above.
    svg = re.compile(r'<(?:rect|text) class="chip"')
    found = []
    files = [p for p in src.rglob("*.py") if p.name != "chips.py"]
    for path in files:
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if mark.search(line) and not (path.name == "graph.py" and svg.search(line)):
                found.append(f"{path.relative_to(src)}:{n}")
    examined(len(files), "modules")
    assert found == []


def test_a_word_outside_the_table_cannot_be_drawn(examined):
    examined(1, "a word outside the table")
    with pytest.raises(KeyError):
        chips.pill("Looks fine")
    assert "Records agree" not in chips.pill("Yes")


def test_each_chip_icon_is_a_shipped_file_the_stylesheet_names_by_its_path(examined):
    """A chip's icon is drawn by the stylesheet from a file the console ships (`static/icons/chip-<icon>.svg`), the
    file the icon's drawing in `chips.ICONS` makes; no stylesheet rule names a data: URL, which an export refuses."""
    from onetrace_console.frame import stylesheet
    from onetrace_console.serve import STATIC_FILES

    sheet = stylesheet().decode("utf-8")
    examined(len(chips.ICONS), "chip icons")
    for icon in chips.ICONS:
        url = f"/static/icons/chip-{icon}.svg"
        assert STATIC_FILES[url].read_text(encoding="utf-8") == chips.icon_svg(icon), icon
        assert f"[data-icon={icon}]{{--chip-icon:url({url})}}" in sheet, icon
    assert "data:image" not in sheet


_CHIP = re.compile(
    r'\s*<(a|span) [^>]*?data-chip="([a-z-]+)" data-colour="([a-z]+)"(?: data-icon="[a-z-]+")?>([^<]*)</\1>(.*)', re.S
)


def _drawn(html: str) -> tuple[str, str, str]:
    """(the chip's word, its colour, the plain text beside it) of one chip as a page draws it. The chip is the table's
    row, whole; what follows it is plain text in ink (a `beside` or `at` span), never another chip."""
    from html import unescape

    m = _CHIP.match(html)
    assert m, html
    row = chips.BY_SLUG[m.group(2)]
    word = unescape(m.group(4))
    assert word == row.word and m.group(3) == row.colour, html
    rest = m.group(5)
    assert "data-chip" not in rest and "pill" not in rest, html
    assert all(c in ("beside", "at") for c in re.findall(r'<span class="([^"]*)"', rest)), html
    return word, m.group(3), " ".join(unescape(re.sub(r"<[^>]+>", " ", rest)).split())


def _comparison_chip(first: str | None) -> str:
    from types import SimpleNamespace

    from onetrace_console.run_head import comparison_chip

    nodes = [SimpleNamespace(mark="first", name=first)] if first else []
    return comparison_chip(SimpleNamespace(graph_source=("pzz-66", "", "../x/compared.html", True), graph_nodes=nodes))


def _model_call(words: str) -> str:
    from onetrace_console.model_call_pages import _chip

    return _chip(words, "history")


def _declined(policy: bool) -> str:
    from onetrace_console.run_head import declined_pill

    return declined_pill("join", "inputs never arrived: both roots refused", policy=policy)


#: Each word as a page said it before the table, how a page draws it now, and the chip it is: its word, its colour, and
#: the plain text beside it ("" where nothing stands beside it).
SAID_BEFORE = {
    "Changed after it": (lambda: chips.said("Changed after it"), ("Differs", "differs", "")),
    "Same again": (lambda: chips.said("Same again"), ("Same", "held", "")),
    "Diverged": (lambda: chips.said("Diverged"), ("Differs", "differs", "")),
    "Refused at X, a policy's or the plan's refusal": (
        lambda: _declined(True),
        ("Stopped by policy", "policy", "at join"),
    ),
    "Refused at X, any other refusal": (
        lambda: _declined(False),
        ("Couldn't check", "none", "at join inputs never arrived: both roots refused"),
    ),
    "SDK verdict identical": (lambda: chips.reference("identical"), ("Same", "held", "")),
    "SDK verdict diverged at X": (lambda: chips.reference("diverged", "at pay"), ("Differs", "differs", "at pay")),
    "SDK verdict refused": (lambda: chips.reference("refused"), ("Couldn't check", "none", "refused")),
    "No verdict recorded": (lambda: chips.said("No verdict recorded"), ("Not recorded", "none", "")),
    "No verdict recorded, a ladder answer": (
        lambda: chips.pill(chips.RUNG_WORD["no-verdict"]),
        ("Not recorded", "none", ""),
    ),
    "Changed vs baseline": (lambda: chips.said("Changed vs baseline"), ("Differs", "differs", "vs baseline")),
    "Different history": (lambda: _model_call("Different history"), ("Differs", "differs", "history")),
    "Same in both": (lambda: chips.said_or_label("Same in both"), ("Same", "held", "in both")),
    "Run head, a first difference": (
        lambda: _comparison_chip("propose_payment"),
        ("First difference", "differs", "vs pzz-66 · at propose_payment"),
    ),
    "Run head, no difference": (lambda: _comparison_chip(None), ("Same", "held", "vs pzz-66")),
    "Receipt, Records agree with no result": (
        lambda: chips.said("Couldn't check. The reason it gives · 3 of 4 checks"),
        ("Couldn't check", "none", "The reason it gives · 3 of 4 checks"),
    ),
}


@pytest.mark.parametrize("before", list(SAID_BEFORE))
def test_each_word_drawn_before_is_its_chip_with_what_qualifies_it_beside(before, examined):
    draw, want = SAID_BEFORE[before]
    examined(1, f"the chip for {before!r}")
    assert _drawn(draw()) == want


def test_a_comparison_s_marks_on_a_step_are_same_differs_first_difference_and_noise_only(examined):
    """The marks a comparison draws on a step, on the comparison's page, the graph and the run's strip, are the four
    marks only: "Changed after it" is Differs and "Same again" is Same."""
    from onetrace_console import compare_view, render, run_strip

    marks = {chips.BY_SLUG[s].word for s in chips.MARK_ORDER}
    examined(3, "tables of a step's marks")
    assert marks == {"Same", "Differs", "First difference", "Noise only"}
    for table in (compare_view.MARKS, render._RESULT_WORDS):
        assert table["downstream"] == "Differs" and table["reconverged"] == "Same"
        #: A step a comparison could not check: "Couldn't check" in the graph and the strip, "Couldn't compare this step"
        #: on the comparison's own rows, where it is never counted as the same.
        assert set(table.values()) - {"Couldn't check", "Couldn't compare this step"} <= marks
    assert run_strip.STATES["changed"][0] == "Differs" and run_strip.STATES["reconverged"][0] == "Same"


def test_a_refusal_is_stopped_by_policy_only_where_its_record_is_a_policy_s_or_the_plan_s(examined):
    """A refused step whose receipt cites a decision, or whose reason is the plan check's, is "Stopped by policy"; any
    other refusal, a step declining by its own reason, is "Couldn't check" with that reason beside."""
    from onetrace_console import overview, run_strip

    def refused(reason: str, **more) -> dict:
        return {"stage": {"name": "pay"}, "outcome": {"class": "refused", "reason": reason}, **more}

    decided = refused("over the approver's limit", authorization={"decisions": [{"ref": {"decision": "deny"}}]})
    planned = refused("the path 'a' -> 'pay' is not in the approved plan (declared_edges); the stage did not run")
    own = refused("inputs never arrived: both roots refused")
    examined(3, "refused receipts")
    assert overview.refused_by_policy(decided) and overview.refused_by_policy(planned)
    assert not overview.refused_by_policy(own)
    assert run_strip.STATES["refused"][0] == "Stopped by policy"
    assert run_strip.STATES["refused-other"][0] == "Couldn't check"


def test_a_receipt_s_records_agree_with_no_result_is_the_label_a_grey_chip_and_the_reason(shared_demo, examined):
    """On the receipt page, "Records agree" with no result reads as the rung's label, a grey Couldn't check chip, then
    the reason as plain text, with no full stop between the chip and the reason."""
    pages = [p for p in _pages(shared_demo["folder"]) if p.name == "receipt.html"]
    seen = 0
    for page in pages:
        line = re.search(r'<p data-section="pills">(.*?)</p>', page.read_text(encoding="utf-8"), re.S).group(1)
        agree = line.split(' · <span class="plain-label">', 1)[0]
        if 'data-chip="couldnt-check"' not in agree:
            continue
        seen += 1
        label, chip = agree.split("</span> ", 1)
        assert label == '<span class="plain-label">Records agree:'
        word, colour, said = _drawn(chip)
        assert (word, colour) == ("Couldn't check", "none")
        assert said and not said.startswith(".")
    examined(seen, "receipt pages whose Records agree could not be checked")
    assert seen


def test_the_settings_page_s_unused_tone_table_is_gone(examined):
    from onetrace_console import settings_page

    examined(1, "the settings page's module")
    assert not hasattr(settings_page, "STATE_TONE")
