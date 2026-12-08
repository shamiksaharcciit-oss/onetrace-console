"""The Overview's counts say what they count: the same words never stand for two different numbers.

The Need attention tile counts each run once, under the first reason it needs attention, in the stated order; the
evidence rungs count every run on each question. So "a declared stage missing" can be 1 on the tile and 4 on rung 3,
and both are right, only if the tile says it counts by first reason. And rung 3's runs that stopped with the declared
steps after them not reached are fewer than the runs the tile lists as stopped at a step (a run declined at its last
declared step has nothing left unreached): the rung names its count for what it is. On the demo's Overview:
1. the tile's line says it counts each run once, by its first reason, and its parts add up to its count;
2. the states "Records agree" counts first (contradicts, couldn't check, not checked, no verdict) are the same
   runs on the rung and on the tile, a preview run's couldn't-check aside (the tile leaves those out, and says so);
3. no words, read alike, stand beside two different numbers across the tiles and the rungs;
4. sabotage: an Overview with the tile's parts unqualified and the rung's "stopped at a step" is named.
"""

from __future__ import annotations

import html
import re

import pytest

from onetrace_console.overview import FIRST_REASON

#: Words that say the same thing in two places, read as one.
ALIKE = {
    "missing a declared stage": "a declared stage missing",
    "contradict their record": "contradicts itself",
}


def _text(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", fragment))


def _norm(words: str) -> str:
    w = re.sub(r"\s*\(.*?\)\s*", " ", words).strip().lower()
    return ALIKE.get(w, w)


def _tile_line(page: str) -> str:
    return re.search(r'<p[^>]*data-line="kinds"[^>]*>(.*?)</p>', page, re.S).group(1)


def _tile_parts(page: str) -> dict[str, int]:
    """The Need attention tile's parts, by kind: {"contradicts": 6, ...}."""
    return {k: int(n) for k, n in re.findall(r'<span data-kind="([^"]+)">[^<]*?: (\d+)</span>', _tile_line(page))}


def _rung(page: str, rung: str) -> str:
    return re.search(rf'<tr data-rung="{rung}">.*?</tr>', page, re.S).group(0)


def counted(page: str) -> dict[str, set[int]]:
    """Every count the tiles and the rungs say, by its words read alike: the numbers each stands beside. The tile's
    parts are keyed apart where its line says it counts by first reason."""
    said: dict[str, set[int]] = {}
    line = _tile_line(page)
    apart = FIRST_REASON in _text(line)
    for words, n in re.findall(r"<span data-kind=\"[^\"]+\">([^<]*?): (\d+)</span>", line):
        key = ("by first reason: " if apart else "") + _norm(html.unescape(words))
        said.setdefault(key, set()).add(int(n))
    for rung in ("records-agree", "nothing-missing"):
        cells = re.findall(r"<td>(.*?)</td>", _rung(page, rung), re.S)[1]
        for part in _text(cells).split(" · ")[1:]:
            m = re.match(r"(\d+) (.+)", part.strip())
            if m:
                said.setdefault(_norm(m.group(2)), set()).add(int(m.group(1)))
    return said


def two_numbers(page: str) -> dict[str, set[int]]:
    return {w: ns for w, ns in counted(page).items() if len(ns) > 1}


@pytest.fixture(scope="module")
def home(shared_demo):
    return (shared_demo["folder"] / "store" / "pages" / "home.html").read_text(encoding="utf-8")


def test_the_attention_tile_counts_each_run_once_by_its_first_reason(home, examined):
    parts = _tile_parts(home)
    examined(len(parts), "the Need attention tile's parts")
    assert FIRST_REASON in _text(_tile_line(home)), _text(_tile_line(home))
    total = int(re.search(r"(\d+) of \d+ runs? need attention", _text(home)).group(1))
    assert sum(parts.values()) == total, (parts, total)


def test_the_states_records_agree_counts_first_are_the_same_runs_on_the_rung_and_the_tile(home, examined):
    parts = _tile_parts(home)
    rung = _text(re.findall(r"<td>(.*?)</td>", _rung(home, "records-agree"), re.S)[1])
    on_rung = {_norm(m.group(2)): int(m.group(1)) for m in re.finditer(r"(\d+) ([^·]+)", rung)}
    preview = int(m.group(1)) if (m := re.search(r'data-preview-runs="(\d+)"', home)) else 0
    pairs = (
        ("contradicts", "contradicts itself"),
        ("couldnt-check", "couldn't check"),
        ("not-checked", "not checked"),
        ("no-verdict", "no verdict recorded"),
    )
    examined(len(pairs), "states counted on rung 1 and on the tile")
    for kind, words in pairs:
        aside = preview if kind == "couldnt-check" else 0
        assert parts.get(kind, 0) == on_rung.get(words, 0) - aside, (kind, parts, on_rung, preview)


def test_no_words_stand_beside_two_numbers(home, examined):
    said = counted(home)
    examined(len(said), "counts on the Overview's tiles and rungs, by their words")
    assert two_numbers(home) == {}


def test_sabotage_unqualified_parts_and_the_rung_s_old_words_are_named(home, examined):
    planted = re.sub(r'<span data-line="first-reason">.*?</span> ?', "", home)
    planted = re.sub(
        r'(<tr data-rung="nothing-missing">.*?)</td></tr>',
        r'\1 · <a href="x">99 stopped at a step</a></td></tr>',
        planted,
        count=1,
        flags=re.S,
    )
    examined(1, "an Overview planted with the old wording")
    named = two_numbers(planted)
    assert "stopped at a step" in named or "a declared stage missing" in named, named
