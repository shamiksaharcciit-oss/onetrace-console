"""The mockup map (docs/design/mockup_map.md): each mockup screen, the page that builds it, and how near it is.

The end-to-end mockups label each screen with the release that ships it. The map has one row per screen: its number,
its title, the release, the page address, the demo run it is checked on, and its status (matches, differs, or not
built). Every screen the mockups label "Ships in 1.0" is in it, marked for 1.0.1; each such row names a page the demo
draws or the console serves, and a run the demo holds; a screen that differs lists each difference under its own
heading. A screen moved to a later release changes the map in the same commit.

A screen the mockups draw with one step picked names its page with that step's panel as the address's fragment
(`#step-panel-N`, the panel `:target` opens): screen 05 is the run's unsealed page, recall_vendor picked.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

MAP = Path(__file__).resolve().parents[1] / "docs" / "design" / "mockup_map.md"

#: The public export leaves docs/design/ out; there this module skips.
pytestmark = pytest.mark.skipif(not MAP.is_file(), reason="the public export leaves docs/design/ out")

#: The screens the end-to-end mockups label "Ships in 1.0", by their own numbers; the two phone screens by name.
SHIPS_IN_10 = (
    "03", "05", "10", "17", "18", "22", "24", "25", "26", "28", "29", "30", "31", "33", "phone-run", "phone-memory",
)  # fmt: skip
STATUSES = ("matches", "differs", "not built")
#: A row: | screen | title | release | address | demo run | status |
_ROW = re.compile(
    r"^\| *([0-9]{2}|phone-[a-z]+|p-[a-z-]+) *\| *([^|]+?) *\| *([0-9.]+|later) *\| *([^|]*?) *\| *([^|]*?) *\| *([a-z ]+?) *\|$"
)


def _rows() -> dict[str, dict[str, str]]:
    rows = {}
    for line in MAP.read_text(encoding="utf-8").splitlines():
        m = _ROW.match(line)
        if m:
            screen, title, release, address, run, status = m.groups()
            assert screen not in rows, f"screen {screen} has two rows"
            rows[screen] = {"title": title, "release": release, "address": address.strip("`"), "run": run.strip("`"),
                            "status": status}  # fmt: skip
    return rows


def _differences(screen: str) -> list[str]:
    """The numbered lines under the screen's own heading (`### NN ·`), up to the next heading."""
    text = MAP.read_text(encoding="utf-8")
    m = re.search(rf"^### {re.escape(screen)} ·.*?$(.*?)(?=^#{{2,3}} |\Z)", text, re.M | re.S)
    return re.findall(r"^[0-9]+\. .+$", m.group(1), re.M) if m else []


def test_each_screen_the_mockups_ship_in_1_0_is_mapped_for_1_0_1(examined):
    rows = _rows()
    missing = [s for s in SHIPS_IN_10 if s not in rows]
    assert not missing, missing
    assert {s: rows[s]["release"] for s in SHIPS_IN_10 if rows[s]["release"] != "1.0.1"} == {}
    assert all(r["status"] in STATUSES for r in rows.values()), {s: r["status"] for s, r in rows.items()}
    examined(len(rows), "rows of the mockup map")


def test_a_screen_that_differs_lists_each_difference():
    rows = _rows()
    bare = [s for s, r in rows.items() if r["release"] == "1.0.1" and r["status"] == "differs" and not _differences(s)]
    assert not bare, bare


@pytest.fixture(scope="module")
def demo(shared_demo):
    from onetrace_console.store import Store

    folder = shared_demo["folder"]
    store = Store(folder / "store" / "store")
    return folder / "store" / "pages", {r.run_id: r.key for r in store.runs()}


def test_each_1_0_1_screen_names_a_page_the_demo_draws_and_a_run_it_holds(demo, examined):
    from onetrace_console import roles

    pages, keys = demo
    checked = 0
    for screen, row in _rows().items():
        if row["release"] != "1.0.1":
            continue
        assert row["run"] in keys or row["run"] == "none", (screen, row["run"])
        address = row["address"].replace("<key>", keys.get(row["run"], "")).split("#", 1)[0]
        drawn = (pages / address).is_file()
        #: A page drawn as asked (the noise fields, Settings) is one the console's route table answers.
        try:
            served = roles.required_role("GET", "/" + address, rel_for_get=address) is not None
        except roles.NoRouteTableEntry:
            served = False
        assert drawn or served, (screen, address)
        checked += 1
    examined(checked, "screens marked for 1.0.1, each on its page and demo run")


def test_a_screen_drawn_with_a_step_picked_names_that_step_s_panel(demo, examined):
    pages, keys = demo
    rows = _rows()
    assert rows["05"]["address"] == "runs/<key>/compared.html#step-panel-2", rows["05"]["address"]
    picked = {s: r for s, r in rows.items() if r["release"] == "1.0.1" and "#" in r["address"]}
    for screen, row in picked.items():
        address, fragment = row["address"].replace("<key>", keys[row["run"]]).split("#", 1)
        page = (pages / address).read_text(encoding="utf-8")
        m = re.search(
            rf'<section class="step-panel" data-section="step-panel" id="{re.escape(fragment)}"[^>]*>(.*?)</h2>',
            page,
            re.S,
        )
        assert m, (screen, fragment)
        if screen == "05":
            assert "<code" in m.group(1) and ">recall_vendor</code>" in m.group(1), m.group(1)[-300:]
    examined(len(picked), "screens drawn with a step picked")


#: A difference's outcome: BUILT (drawn as the mockup draws it, or as near as it says), RULE (a rule of the console keeps
#: it), or 1.1 (a later release's). Anything else, or an outcome that still says TO BUILD, is open.
_SETTLED = re.compile(r"^(BUILT|RULE|1\.1)\b")


def test_the_1_0_1_screens_hold_no_open_difference(examined):
    rows = _rows()
    screens = [s for s, r in rows.items() if r["release"] == "1.0.1"]
    open_ = []
    seen = 0
    for screen in screens:
        for line in _differences(screen):
            seen += 1
            outcome = line.split("Outcome:", 1)[1].strip() if "Outcome:" in line else ""
            if not _SETTLED.match(outcome) or "TO BUILD" in outcome:
                open_.append(f"{screen}: {line[:80]}")
    examined(seen, "differences on the 1.0.1 screens")
    assert not open_, open_
