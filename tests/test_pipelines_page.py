"""The pipelines table on a page of its own, `/pipelines.html`.

The Overview's "Pipelines · N" table repeated its pipeline cards. It moves, as it was, to its own page, linked from the
left menu after Runs; the Overview's pipeline-count tile opens the cards (`#pipeline-cards`), and each card states its
latest received time.
"""

from __future__ import annotations

import re
from dataclasses import replace

from onetrace_console.render import HOME, render_all
from tests.test_home_and_diff import GENERATED_AT, _fake_run, ten_runs  # noqa: F401
from tests.test_overview import _section, _text

PIPELINES_PAGE = "pipelines.html"
LATEST = "Latest received by this console"


def _two_pipelines(ten_runs):  # noqa: F811
    from onetrace_console.checks import CONTRADICTS

    store, made = ten_runs
    other = _fake_run(store, made[1], run_id="other-pipeline", verdict=CONTRADICTS)
    store.put_run(
        replace(
            other,
            declared_stages=("fetch", "answer"),
            stage_count=2,
            recorded_count=2,
            received_at="2027-01-01T00:00:00+00:00",
        )
    )
    return store


def test_the_overview_holds_no_pipelines_table(ten_runs, examined):  # noqa: F811
    store = _two_pipelines(ten_runs)
    home = render_all(store, generated_at=GENERATED_AT)[HOME]
    examined(1, "the Overview")
    assert 'data-section="pipelines"' not in home
    assert "Pipelines · " not in _text(home)


def test_every_pipeline_card_states_its_latest_received_time(ten_runs, examined):  # noqa: F811
    from onetrace_console.overview import pipelines
    from onetrace_console.words import time_html

    store = _two_pipelines(ten_runs)
    home = render_all(store, generated_at=GENERATED_AT)[HOME]
    found = pipelines(store)
    examined(len(found), "pipeline cards")
    for p in found:
        card = re.search(rf'<a class="pcard" data-pipeline-card="{p.label}".*?</a>', home, re.S)
        assert card, p.label
        latest = max(r.received_at for r in p.runs)
        line = re.search(r'<p data-line="latest">(.*?)</p>', card.group(0), re.S)
        assert line and LATEST in _text(line.group(1)), (p.label, card.group(0))
        assert time_html(latest) in line.group(1), (p.label, line.group(1))


def test_the_pipelines_page_lists_every_pipeline_with_the_table_s_columns(ten_runs, examined):  # noqa: F811
    from onetrace_console.overview import PIPELINE_RULE, pipelines
    from onetrace_console.records import LABEL, STATES

    store = _two_pipelines(ten_runs)
    pages = render_all(store, generated_at=GENERATED_AT)
    assert PIPELINES_PAGE in pages, sorted(pages)[:20]
    section = _section(pages[PIPELINES_PAGE], "pipelines")
    assert PIPELINE_RULE in _text(section)
    head = [_text(th) for th in re.findall(r"<th[^>]*>(.*?)</th>", section, re.S)]
    assert head == ["Pipeline", "Declared stages", "Runs", *(LABEL[s] for s in STATES), LATEST], head
    rows = re.findall(r'<tr data-pipeline="([^"]+)">', section)
    examined(len(rows), "pipeline rows")
    assert rows == [p.label for p in pipelines(store)] == ["P1", "P2"]


def test_the_left_menu_links_the_pipelines_page_after_runs():
    from onetrace_console.frame import nav

    drawn = nav(PIPELINES_PAGE, onedoor=False, foot="")
    hrefs = re.findall(r'<a [^>]*href="([^"]+)"', drawn)
    assert "/pipelines.html" in hrefs and hrefs.index("/pipelines.html") == hrefs.index("/runs") + 1, hrefs
    current = re.search(r'<a [^>]*aria-current="page"[^>]*>(.*?)</a>', drawn, re.S)
    assert current and _text(current.group(1)) == "Pipelines", drawn


def test_the_pipeline_count_tile_opens_the_cards(ten_runs):  # noqa: F811
    store = _two_pipelines(ten_runs)
    home = render_all(store, generated_at=GENERATED_AT)[HOME]
    tile = re.search(r'<a [^>]*data-card="pipelines"[^>]*>', home) or re.search(
        r'data-card="pipelines".*?href="([^"]+)"', home, re.S
    )
    assert tile and "#pipeline-cards" in tile.group(0), tile
    assert 'id="pipeline-cards"' in home


def test_a_console_serves_the_pipelines_page_framed(tmp_path):
    import urllib.request

    from tests.conftest import serving
    from tests.http_limits import limit

    with serving(tmp_path) as (base, _root):
        with urllib.request.urlopen(base + "/pipelines.html", timeout=limit(30)) as answer:
            page = answer.read().decode("utf-8")
    assert "<h1>Pipelines</h1>" in page and 'data-section="pipelines"' in page
    current = re.search(r'<a [^>]*aria-current="page"[^>]*>(.*?)</a>', page, re.S)
    assert current and _text(current.group(1)) == "Pipelines", page[:2000]
