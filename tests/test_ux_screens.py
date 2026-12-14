"""What a new user's first screens say, over the demo's own four runs.

The demo's runs (`tests/fixtures/demo-runs-rc2/`) are delivered to a real console, the two query
runs are compared, and every page it rendered is read as a reader sees it (`tools.visible_text`):

1. no incident for a check the pinned release does not ship; a run that declares links between its
   stages with no edge row in the verifier's report carries a one-line note, never an incident;
2. "Where it changed" reads the same latest comparison the graph reads, and names its first
   difference; it says there was no comparison only when there was none;
3. no page promises a later version ("until onetrace ...");
4. no page names internal or draft vocabulary: the Overview's authorization row says where the row
   is read, and a run that declares no gated step and cites no decision says plainly "No records";
5. no page renders a month by name; dates are ISO 8601 or plain numbers;
6. user-facing text names no internal process, place or person.
"""

from __future__ import annotations

import calendar
import hashlib
import json
import re
import urllib.request
from pathlib import Path

import pytest

from tests.conftest import make_tar, serving
from tests.http_limits import limit

RUNS = Path(__file__).resolve().parent / "fixtures" / "demo-runs-rc2"
NAMES = ("ingest-day1", "ingest-day2", "query-day1", "query-day2")
#: Every month by name, from the calendar module: Python reads it in the C locale unless a program
#: sets another, so these are the English names on every host. No month is written out here.
MONTHS = re.compile(r"\b(" + "|".join(calendar.month_name[1:]) + r")\b")
#: Words no page may show: internal vocabulary, process ids and places, and personal names.
#: An internal party's name, in two parts (`NOT_ON_A_PAGE`).
REVIEW_WORD = "co" + "re"
NOT_ON_A_PAGE = {
    "AADP": re.compile(r"\bAADP\b"),
    #: Except onetrace's own format names, which a record and the verifier write and a page shows as
    #: written: `onedoor-decision-ref/1` and `onedoor-issuer-trust/1` (onetrace 0.5.0).
    "onedoor": re.compile(r"onedoor(?!-(?:decision-ref|issuer-trust)/1)", re.I),
    "canary": re.compile(r"\bcanary\b", re.I),
    #: An internal party's name, put together from two parts so that this file names it only through `REVIEW_WORD`.
    REVIEW_WORD: re.compile(r"\bco" r"re\b"),
    "pod": re.compile(r"\bpod\b"),
    "a ruling id": re.compile(r"\bR-20\d\d-\d\d-\d\d"),
    "a work-order id": re.compile(r"\bWO-C\d"),
    "a version promise": re.compile(r"until onetrace", re.I),
}


def _checked_fixture() -> None:
    """The fixture is the demo's bytes, or the tests refuse to read it."""
    for line in (RUNS / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, _, rel = line.partition("  ")
        assert hashlib.sha256((RUNS / rel).read_bytes()).hexdigest() == digest, rel


def _post(url: str, data: bytes = b"") -> dict:
    req = urllib.request.Request(url, data=data, method="POST", headers={"Content-Type": "application/x-tar"})
    with urllib.request.urlopen(req, timeout=limit(300)) as r:
        return json.load(r)


def _deliver(base: str, name: str) -> str:
    folder = RUNS / name
    files = {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}
    files["SHA256SUMS"] = "".join(f"{hashlib.sha256(b).hexdigest()}  {n}\n" for n, b in sorted(files.items())).encode()
    got = _post(base + "/v1/runs", make_tar(files))
    assert got["accepted"] and got["run_id"] == name, got
    return got["run_key"]


def _text(html: str) -> str:
    from tools.visible_text import blocks

    return "\n".join(blocks(html))


#: A verifier output a page quotes as onetrace-verify wrote it (the receipt page's `data-section="verifier-output"`,
#: the viewer's raw layer `data-layer="3"`), and in it a row naming a model-call record's
#: `engine.settings.engine_core` by the verifier's own label, "engine core" (onetrace-verify 0.7.1).
_VERIFIER_OUTPUT = re.compile(
    r'(<pre\b[^>]*\b(?:data-section="verifier-output"|data-layer="3")[^>]*>)(.*?)(</pre>)', re.S
)
_ENGINE_CORE_ROW = re.compile(
    r"^(\[[A-Z-]+ *\] [^\n]*: record (?:'|&#x27;)[^\n]*?(?:'|&#x27;) engine) co" r"re( -- )", re.M
)


#: The same setting's field name, as the model-call record writes it and a step page shows it (the record's fields
#: and its JSON): `engine.settings.engine_core`, vLLM's setting, whole. Not the word the scan guards, though a reading
#: that splits words at "_" and "." finds it there, as the capture store's post-deploy check does; the check allows
#: the same field name by the same pattern. With it, the field's three members as a step page lists its paths
#: (`.source`, `.status`, `.value`), and no other.
ENGINE_CORE_FIELD = re.compile(
    r"(?<![A-Za-z0-9_.])engine\.settings\.engine_core(?:\.(?:source|status|value))?(?![A-Za-z0-9_]|\.[A-Za-z0-9_])"
)


#: The one distribution name holding the word that a page shows as a record lists it: a hooked library in a run's
#: `auto.hooks` (P15's runs, recorded by onetrace-auto, list LangChain's base library), passed over whole and only so.
HOOKED_LIBRARY = re.compile(r"\blangchain-co" r"re\b")


def scanned_text(html: str) -> str:
    """A page's text as the word scan reads it (`NOT_ON_A_PAGE`): `_text`, less exactly the verifier's own
    engine-setting label in a row of the verifier's output the page quotes as written, less that setting's field
    name whole (`ENGINE_CORE_FIELD`), and less the one hooked library's name that holds the word (`HOOKED_LIBRARY`).
    Nowhere else is the word passed over."""
    text = _text(_VERIFIER_OUTPUT.sub(lambda m: m[1] + _ENGINE_CORE_ROW.sub(r"\1\2", m[2]) + m[3], html))
    return HOOKED_LIBRARY.sub(" ", ENGINE_CORE_FIELD.sub(" ", text))


def split_words(text: str) -> list[str]:
    """`text`'s words as the capture store's post-deploy check splits them: at every character not a letter or a
    digit, "_" and "." among them."""
    return [w for w in re.split(r"[^A-Za-z0-9]+", text) if w]


def _section(html: str, name: str) -> str:
    """One `<section data-section="...">` of a page, as text. Sections do not nest on the case page."""
    found = re.search(rf'<section data-section="{name}">(.*?)</section>', html, re.S)
    assert found, f"no {name} section"
    return _text(found.group(1))


def _pages(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root / "pages").as_posix(): scanned_text(p.read_text(encoding="utf-8"))
        for p in sorted((root / "pages").rglob("*.html"))
    }


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    """(base URL, store root, {name: run key}, comparison key) after the four runs are delivered and
    the two query runs compared: once for the module, as every case that takes it only reads it."""
    _checked_fixture()
    with serving(tmp_path_factory.mktemp("ux-screens")) as (base, root):
        keys = {name: _deliver(base, name) for name in NAMES}
        cmp = _post(f"{base}/compare?a={keys['query-day1']}&b={keys['query-day2']}")["comparison_key"]
        yield base, root, keys, cmp


# ------------------------------------------------------------------ 1. no incident for an unshipped check


def test_the_four_demo_runs_raise_no_incidents(demo, examined):
    from onetrace_console.incidents import derive
    from onetrace_console.store import Store

    _base, root, keys, _cmp = demo
    store = Store(root / "store")
    incidents = derive(store)
    examined(len(keys), "demo runs whose incidents were raised")
    assert len(incidents) == 0, [(i.rule, i.quoted) for i in incidents]
    incidents_page = _text((root / "pages" / "incidents.html").read_text(encoding="utf-8"))
    assert incident_page_problems(incidents_page, len(keys)) == []
    assert "0 incidents raised from 0 of 4 runs." in incidents_page.splitlines()


def incident_page_problems(page: str, runs: int) -> list[str]:
    """The Incidents page, where the Overview's incident count is kept: every rule it builds is a row of the one card
    the rules that raised nothing share, reading "0 of" the runs stored, and no rule has a card of its own."""
    from onetrace_console.incident_pages import QUIET_HEAD
    from onetrace_console.incidents import SHOWN_RULES

    lines = page.splitlines()
    out = []
    for rule in SHOWN_RULES:
        if not any(line.startswith(f"{rule.id} · ") and line.endswith(f" 0 of {runs}") for line in lines):
            out.append(f"{rule.id}: not 0 of {runs}")
    if lines.count(QUIET_HEAD) != 1 or any(re.match(rf"I-[A-Z-]+ — \d+ runs? of {runs}$", line) for line in lines):
        out.append("a rule that raised something")
    return out


def test_sabotage_an_incident_on_the_incidents_page_is_named(demo):
    _base, root, keys, _cmp = demo
    page = _text((root / "pages" / "incidents.html").read_text(encoding="utf-8"))
    row = next(line for line in page.splitlines() if line.startswith("I-CONTRADICTS · "))
    raised = page.replace(
        row, f"I-CONTRADICTS — 1 run of {len(keys)}\n" + row.replace(f" 0 of {len(keys)}", f" 1 of {len(keys)}"), 1
    )
    assert raised != page
    assert incident_page_problems(raised, len(keys)) == [
        "I-CONTRADICTS: not 0 of 4",
        "a rule that raised something",
    ]


def test_a_run_declaring_links_with_no_edge_row_carries_a_note_not_an_incident(store, examined):
    """A verifier report with no edge row, for a run whose manifest declares edges."""
    from onetrace_console.checks import TOPOLOGY_NO_EDGE_ROWS, topology_note

    examined(2, "reports read for their edge rows")
    without = "[PASS   ] receipts/01-a.json: chain link\n\n1 pass, 0 fail, 0 not-run  ->  PASS\n"
    with_rows = (
        "[PASS   ] receipts/01-a.json: chain link\n"
        "[PASS   ] edges equal the edges derived from the receipts\n\n"
        "2 pass, 0 fail, 0 not-run  ->  PASS\n"
    )
    assert topology_note(declares_edges=True, output=without) == TOPOLOGY_NO_EDGE_ROWS
    assert topology_note(declares_edges=True, output=with_rows) == ""
    assert topology_note(declares_edges=False, output=without) == ""
    assert "incident" not in TOPOLOGY_NO_EDGE_ROWS.lower() and len(TOPOLOGY_NO_EDGE_ROWS) < 160


def test_a_topology_note_raises_no_incident(demo, examined):
    """Even a stored run that carries the note raises no incident from it: a note is not an event."""
    from dataclasses import replace

    from onetrace_console.checks import TOPOLOGY_NO_EDGE_ROWS
    from onetrace_console.incidents import _could_not_check
    from onetrace_console.store import Store

    _base, root, keys, _cmp = demo
    store = Store(root / "store")
    run = replace(store.get_run(keys["query-day2"]), topology_note=TOPOLOGY_NO_EDGE_ROWS)
    examined(1, "run with a topology note")
    assert [i for i in _could_not_check(run, store) if i.field_path == "topology_note"] == []


# ------------------------------------------------------------------ 2. "Where it changed" agrees with the graph


def test_where_it_changed_names_the_first_difference_the_graph_marks(demo, examined):
    _base, root, keys, _cmp = demo
    #: The run's sealed What changed page is fixed when the run is stored; the comparison made after it is drawn on the
    #: run's unsealed page (`sealed`).
    html = (root / "pages" / "runs" / keys["query-day2"] / "compared.html").read_text(encoding="utf-8")
    examined(1, "the compared run's unsealed page")
    section = _section(html, "changed")
    assert "These verdicts come from the latest comparison" in _text(html)
    assert "No comparison with another run was made" not in section, section
    assert "retrieve" in section, section


def test_with_no_comparison_both_the_section_and_the_graph_say_so(demo, examined):
    _base, root, keys, _cmp = demo
    #: query-day1 is the comparison's baseline, never its candidate: no comparison of it as the
    #: candidate exists, so neither part of its page may claim one.
    html = (root / "pages" / "runs" / keys["query-day1"] / "case.html").read_text(encoding="utf-8")
    examined(1, "the uncompared run's page")
    section = _section(html, "changed")
    assert "No comparison with another run was made" in section, section
    assert "These verdicts come from the latest comparison" not in _text(html)


# ------------------------------------------------------------------ 3-6. what every page says


def test_the_receipt_shows_the_verifiers_edge_rows_not_a_version_promise(demo, examined):
    _base, root, keys, _cmp = demo
    receipt = _text((root / "pages" / "runs" / keys["query-day2"] / "receipt.html").read_text(encoding="utf-8"))
    examined(1, "receipt page")
    graph = next(b for b in receipt.splitlines() if b.startswith("THE GRAPH") or "nodes ·" in b)
    assert "until onetrace" not in graph and "edges equal the edges derived from the receipts" in graph, graph


def _authors() -> list[str]:
    """The people the package names as its authors, read from its own metadata, not written here."""
    import tomllib

    meta = tomllib.loads((Path(__file__).resolve().parent.parent / "pyproject.toml").read_text(encoding="utf-8"))
    return [a["name"] for a in meta["project"].get("authors", []) if a.get("name")]


def test_no_page_names_a_person(demo, examined):
    _base, root, _keys, _cmp = demo
    pages = _pages(root)
    names = [part for name in _authors() for part in name.split() if len(part) > 2]
    assert names, "the package names no author, so this test would check nothing"
    examined(len(pages), "pages read as a reader sees them")
    hits = {n: [w for w in names if re.search(rf"\b{re.escape(w)}\b", t)] for n, t in pages.items()}
    assert not {n: h for n, h in hits.items() if h}, "a person named on a page"


def _less_this_python(text: str, python: str) -> str:
    """`text` with the path of the Python the console runs from read as `<python>`: a local console's
    install line names it, and it is the host's path, not words the console writes. It is passed over as written
    and as the scan reads it (`tools.visible_text.normalise`), where a run of hex digits in it reads `<hex>`."""
    from tools.visible_text import normalise

    if not python:
        return text
    return text.replace(python, "<python>").replace(normalise(python), "<python>")


@pytest.mark.parametrize("what", sorted(NOT_ON_A_PAGE))
def test_no_page_shows_it(demo, examined, what):
    import sys

    _base, root, _keys, _cmp = demo
    pages = _pages(root)
    examined(len(pages), "pages read as a reader sees them")
    hits = {name: NOT_ON_A_PAGE[what].findall(_less_this_python(text, sys.executable)) for name, text in pages.items()}
    assert not {n: h for n, h in hits.items() if h}, f"{what} on a page"


def test_sabotage_only_this_python_s_own_path_is_passed_over(examined):
    #: A word the scan keeps off pages, in a planted path and beside it.
    word, scan = "AADP", NOT_ON_A_PAGE["AADP"]
    python = f"/opt/{word}/venvs/x/bin/python"
    examined(3, "texts read")
    said = f"install it into the Python this console runs from: {python} -m pip install x"
    assert not scan.findall(_less_this_python(said, python))
    assert scan.findall(_less_this_python(f"{said} (the {word} build)", python))
    assert scan.findall(_less_this_python(said, "/usr/bin/python3"))


def test_a_python_path_the_scan_reads_with_a_marker_is_still_passed_over(examined):
    """A page is read with each run of 8 or more hex digits as `<hex>` (`tools/visible_text.py`); a Python whose
    path holds such a run is still this Python, and is passed over as the scan reads it, and nothing beside it is."""
    word, scan = "AADP", NOT_ON_A_PAGE["AADP"]
    python = f"/opt/{word}/run-0123abcd/venv/bin/python"
    examined(2, "pages read")
    page = f"<main><p>Install it into the Python this console runs from:</p><pre><code>{python} -m pip install x</code></pre>"
    assert not scan.findall(_less_this_python(scanned_text(page + "</main>"), python))
    assert scan.findall(_less_this_python(scanned_text(f"{page}<p>the {word} build</p></main>"), python))


def month_problems(pages: dict[str, str]) -> dict[str, list[str]]:
    """{page: the month names it shows}, for each page that shows one."""
    return {n: MONTHS.findall(t) for n, t in pages.items() if MONTHS.search(t)}


def test_no_page_renders_a_month_by_name(demo, examined):
    _base, root, _keys, _cmp = demo
    pages = _pages(root)
    examined(len(pages), "pages read as a reader sees them")
    assert not month_problems(pages)


def test_sabotage_a_month_planted_in_a_rendered_page_is_named(demo, examined):
    """One month name, taken from the calendar module, planted in one real rendered page."""
    _base, root, _keys, _cmp = demo
    pages = _pages(root)
    name = sorted(pages)[0]
    month = calendar.month_name[10]
    planted = {**pages, name: pages[name] + " Generated on 3 " + month + "."}
    examined(1, "planted month")
    assert month_problems(planted) == {name: [month]}


def test_the_authorization_row_says_where_it_is_read_and_no_records_where_none_is_declared(demo, examined):
    _base, root, keys, _cmp = demo
    home = _text((root / "pages" / "home.html").read_text(encoding="utf-8"))
    case = _text((root / "pages" / "runs" / keys["query-day2"] / "case.html").read_text(encoding="utf-8"))
    examined(2, "pages with the authorization row")
    from onetrace_console.words import AUTHORIZED_OVERVIEW

    for text in (home, case):
        assert "Action authorized, effect confirmed" in text
    assert AUTHORIZED_OVERVIEW in home and "does not record authorization" not in home
    assert "No records · This console does not record authorization." in case


# ------------------------------------------------------------------ the polish round: no raw values

SNAKE = re.compile(r"\b[a-z]+_[a-z_]+\b")


def _reader_text(html: str) -> str:
    """What a reader reads as the page's own words: outside code spans, `<pre>` blocks, quoted record
    or verifier words (`data-words`) and the deeper disclosure layers, where values are shown as they are."""
    from html.parser import HTMLParser

    class Reader(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.stack, self.out = [], []

        def handle_starttag(self, tag, attrs):
            if tag not in ("meta", "br", "img", "link", "input", "hr"):
                self.stack.append((tag, dict(attrs)))
            self.out.append(" ")

        def handle_endtag(self, tag):
            while self.stack:
                if self.stack.pop()[0] == tag:
                    break
            self.out.append(" ")

        def handle_data(self, data):
            if any(
                t in ("style", "script", "code", "pre") or "data-words" in a or a.get("data-layer") in ("3", "4")
                for t, a in self.stack
            ):
                return
            self.out.append(data)

    r = Reader()
    r.feed(html)
    return re.sub(r"\s+", " ", "".join(r.out))


def _recorded_stage_names() -> set[str]:
    names = set()
    for run in NAMES:
        manifest = json.loads((RUNS / run / "MANIFEST.json").read_text(encoding="utf-8"))
        for entry in manifest["chain"]:
            receipt = json.loads((RUNS / run / entry["file"]).read_text(encoding="utf-8"))
            names.add(receipt["stage"]["name"])
    return names


def test_no_page_shows_a_raw_internal_value(demo, examined):
    """No enum, key or snake_case value in a page's own words: those are shown in plain words. The
    run's own stage names are the record's, and stay as recorded."""
    _base, root, _keys, _cmp = demo
    stages = _recorded_stage_names()
    pages = sorted((root / "pages").rglob("*.html"))
    examined(len(pages), "pages read as a reader reads them")
    hits = {}
    for page in pages:
        found = sorted({w for w in SNAKE.findall(_reader_text(page.read_text(encoding="utf-8"))) if w not in stages})
        if found:
            hits[page.relative_to(root / "pages").as_posix()] = found
    assert not hits, hits


def test_each_not_checked_reason_is_said_once(demo, examined):
    """In "What was checked and what was not", a reason every step shares is said once for the run,
    and only reasons that differ are listed per step."""
    _base, root, keys, _cmp = demo
    #: "What was checked and what was not" is on the run page's "Proof" view.
    html = (root / "pages" / "runs" / keys["query-day2"] / "proof.html").read_text(encoding="utf-8")
    #: As drawn, or, where every checked row holds, in the "Does not" panel (`verification_panels`).
    found = re.search(r"<h3>(?:Not checked|Does not)</h3><ul class=\"plain\">(.*?)</ul>", html, re.S)
    assert found, "no Not checked list"
    items = re.findall(r"<li[^>]*>(.*?)</li>", found.group(1), re.S)
    reasons = [_text(i).split(" — ", 1)[-1] for i in items]
    examined(len(items), "Not checked items")
    assert len(reasons) == len(set(reasons)), reasons
    assert any(_text(i).startswith("Every step — ") for i in items), items
    assert "so none of these steps can be shown to be the record that was made" in _text(found.group(1))


def test_every_step_is_named_by_its_recorded_name_first(demo, examined):
    """Each stage is shown by the name it was recorded under; where the console adds friendlier
    words, they follow the name, never stand in its place, so every step's line reads alike."""
    from onetrace_console.viewer.sentences import STEP_WORDS

    _base, root, keys, _cmp = demo
    html = (root / "pages" / "runs" / keys["query-day2"] / "proof.html").read_text(encoding="utf-8")
    section = _section(html, "checked")
    labels = re.findall(r"step \d+ of \d+ · ([^—\n]+?) —", section)
    recorded = [
        json.loads((RUNS / "query-day2" / e["file"]).read_text(encoding="utf-8"))["stage"]["name"]
        for e in json.loads((RUNS / "query-day2" / "MANIFEST.json").read_text(encoding="utf-8"))["chain"]
    ]
    examined(len(labels), "step labels")
    assert labels, section[:500]
    for label in labels:
        name = label.split(" (", 1)[0]
        assert name in recorded, (label, recorded)
        if name in STEP_WORDS:
            assert label == f"{name} ({STEP_WORDS[name]})", label
    assert any(n in STEP_WORDS for n in recorded), "the demo run has no stage with friendlier words"


SHORT_TIME = re.compile(r"\b\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} UTC\b")
ISO_TIME = re.compile(r"\b\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")


def test_times_are_short_where_space_is_tight_and_whole_in_tables(demo, examined):
    """Every page says a time one way, YYYY-MM-DD HH:MM:SS UTC, the whole value in its <time>: the
    needs-attention list and the receipt alike. No month by name, anywhere (checked for every page
    above)."""
    _base, root, keys, _cmp = demo
    from html import unescape

    #: Read from the HTML with only the tags taken out: the visible-text tool stands every time in
    #: for `<time>`, which is right for comparing pages and wrong for reading a time's form.
    def plain(html):
        return unescape(re.sub(r"<[^>]+>", " ", html))

    home = (root / "pages" / "home.html").read_text(encoding="utf-8")
    attention = plain(re.search(r'<section data-section="needs-attention"[^>]*>(.*?)</section>', home, re.S).group(1))
    receipt = plain((root / "pages" / "runs" / keys["query-day1"] / "receipt.html").read_text(encoding="utf-8"))
    examined(2, "pages with times")
    assert SHORT_TIME.search(attention) and not ISO_TIME.search(attention), attention
    assert SHORT_TIME.search(receipt) and not ISO_TIME.search(receipt), receipt[:400]


def test_a_short_time_is_the_same_instant_in_utc(examined):
    from onetrace_console.words import short_time

    examined(4, "times")
    assert short_time("2026-10-09T00:07:26+00:00") == "2026-10-09 00:07:26 UTC"
    assert short_time("2026-10-09T02:07:26.917+02:00") == "2026-10-09 00:07:26 UTC"
    assert short_time("2026-10-08T16:03:42.917Z") == "2026-10-08 16:03:42 UTC"
    assert short_time("not a time") == "not a time", "a value that is not a time is shown as it is"


def test_the_run_page_banner_says_its_time_in_the_short_form(demo, examined):
    """The green banner is a headline: its time reads YYYY-MM-DD HH:MM:SS UTC, as every page says a
    time, the full value kept in the <time> element."""
    _base, root, keys, _cmp = demo
    html = (root / "pages" / "runs" / keys["query-day1"] / "case.html").read_text(encoding="utf-8")
    banner = re.search(r"checked on (<time [^>]*>[^<]*</time>)", html)
    examined(1, "run page banner")
    assert banner, "the banner's time is not a <time> element"
    when = re.search(r'datetime="([^"]+)"[^>]*>([^<]*)</time>', banner.group(1))
    assert ISO_TIME.match(when.group(1)) and SHORT_TIME.fullmatch(when.group(2)), banner.group(1)


# ------------------------------------------------------------- onetrace-verify's own row, as written
#: A page's verifier output, quoted as onetrace-verify wrote it (`<pre data-section="verifier-output">`), holds the
#: verifier's own row label for a model-call record's `engine.settings.engine_core`: "engine core". The scan passes
#: over exactly those words, in exactly such a row, inside the verifier's output; anywhere else the word fails.
SAMPLE_ROW = "[PASS   ] receipts/01-call.json: record &#x27;model_call.json&#x27; engine core -- in the calling process"


def _verifier_output(rows: str) -> str:
    return f'<main><pre class="term" data-section="verifier-output">{rows}\n</pre></main>'


def test_the_verifier_s_own_engine_core_row_passes(examined):
    from tests.test_ux_screens import scanned_text

    examined(2, "quoted verifier rows: the receipt page's and the viewer's raw layer")
    assert not NOT_ON_A_PAGE[REVIEW_WORD].search(scanned_text(_verifier_output(SAMPLE_ROW)))
    assert not NOT_ON_A_PAGE[REVIEW_WORD].search(scanned_text(f'<main><pre data-layer="3">{SAMPLE_ROW}\n</pre></main>'))


def test_sabotage_the_word_in_the_console_s_own_text_still_fails(examined):
    from tests.test_ux_screens import scanned_text

    examined(2, "planted words")
    page = _verifier_output(SAMPLE_ROW).replace("</main>", "<p>The engine core of this console.</p></main>")
    assert NOT_ON_A_PAGE[REVIEW_WORD].search(scanned_text(page))
    assert NOT_ON_A_PAGE[REVIEW_WORD].search(scanned_text("<main><p>engine core -- in the calling process</p></main>"))


def test_sabotage_the_word_in_a_row_that_is_not_the_verifier_s_still_fails(examined):
    from tests.test_ux_screens import scanned_text

    examined(2, "planted rows")
    other_pre = f'<main><pre class="term" data-section="console-output">{SAMPLE_ROW}\n</pre></main>'
    other_row = _verifier_output("[PASS   ] receipts/01-call.json: the co" + "re of the record")
    assert NOT_ON_A_PAGE[REVIEW_WORD].search(scanned_text(other_pre))
    assert NOT_ON_A_PAGE[REVIEW_WORD].search(scanned_text(other_row))


# ------------------------------------------------------------- the record's field name for the setting, as written
#: A step page shows a model-call record's fields by name, and quotes the record's JSON: both hold
#: `engine.settings.engine_core` as the record writes it.
FIELD_PAGE = (
    "<main><table><tr><td>engine.settings.engine_core</td><td>observed</td><td>in the calling process</td></tr></table>"
    '<pre data-section="record">{"engine.settings.engine_core": {"status": "observed"}}</pre></main>'
)


def test_the_record_s_field_name_for_the_engine_setting_passes(examined):
    examined(2, "places the field name is shown: the record's fields and its JSON")
    text = scanned_text(FIELD_PAGE)
    assert "engine.settings.engine_core" not in text and "in the calling process" in text
    assert not NOT_ON_A_PAGE[REVIEW_WORD].search(text)
    assert REVIEW_WORD not in split_words(text)
    #: Read with the words split at "_" and ".", the field name holds the word: the allowance is what passes it.
    assert REVIEW_WORD in split_words(_text(FIELD_PAGE))


@pytest.mark.parametrize(
    "planted",
    [
        f"The engine {REVIEW_WORD} of this console.",
        f"engine_{REVIEW_WORD}",
        f"settings.engine_{REVIEW_WORD}",
        f"engine.settings.engine_{REVIEW_WORD}_kept",
        f"x.engine.settings.engine_{REVIEW_WORD}",
        f"engine.settings.engine_{REVIEW_WORD}.mode",
    ],
)
def test_sabotage_the_word_beside_the_field_name_or_in_another_still_fails(planted, examined):
    examined(1, "planted text")
    text = scanned_text(FIELD_PAGE.replace("</main>", f"<p>{planted}</p></main>"))
    assert REVIEW_WORD in split_words(text), planted
