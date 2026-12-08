"""The command `onetrace-console export-static`: the pages the local console serves for the
listed runs, as static files.

Its four checks, each a test here, against the current demo runs (nothing is exported for
hosting -- that export is made later, from the 0.2.0 demo runs):

1. **Byte-equal to the served pages,** apart from the link rewrite and the banner. Read from a real
   console over HTTP, serving the same store with only the listed runs. A sealed page is sealed
   again after the rewrite and the banner, so the check it prints for its reader still says
   "matches"; with both fingerprints zeroed, the pages are equal.
2. **No stray run:** a planted third run, and its comparison, appear in no file name and no file.
3. **The scans at 0:** the process-id scan over the exported folder; and the fence scan's
   mechanism, shown to fire on a planted test term (the real terms never come to this
   machine).
4. **No external requests:** no link, source or stylesheet URL to another host.
"""

from __future__ import annotations

import hashlib
import io
import json
import posixpath
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import urllib.request
from pathlib import Path

import pytest

from tests.test_checks import FIXED_RAN_AT, _require_installed
from tests.test_follow_up import GOOD, MISREAD, p12  # noqa: F401 - P12's runs, recorded closed, as Decide asks
from tests.test_stage_pages import DEMO, _stored

NOW = "2026-10-04T12:00:00+00:00"
BANNER = (
    "A static copy of pages from onetrace-console. You can browse it, but nothing on it changes any run or record. "
    "Install onetrace to record your own runs."
)
STRAY = Path(__file__).resolve().parent.parent / ".sdk-fixtures" / "exam" / "fixtures" / "dag-r37" / "run_P"
_SLOT = re.compile(r"<!--fingerprint-->[0-9a-f]{64}<!--/fingerprint-->")
_ATTR = re.compile(r'\b(href|src)="([^"]*)"')


@pytest.fixture
def source(tmp_path, monkeypatch):
    """A console's data folder holding the demo's two runs, compared, and a stray third run
    compared with day 1 -- the run the export must leave out."""
    _require_installed()
    from onetrace_console import serve
    from onetrace_console.compare import compare
    from onetrace_console.store import Store
    from tests.test_compare import _deliver

    monkeypatch.setattr(serve, "_now", lambda: NOW)
    root = tmp_path / "source"
    store = Store(root / "store")
    a, b = _stored(DEMO / "day-1", store), _stored(DEMO / "day-2", store)
    compare(a, b, store, ran_at=FIXED_RAN_AT)
    from onetrace_console.checks import run_and_record

    stray = run_and_record(_deliver(STRAY, store), store, ran_at=FIXED_RAN_AT)
    stray_cmp = compare(a, stray, store, ran_at=FIXED_RAN_AT)
    return root, store, (a, b), stray, stray_cmp


@pytest.fixture
def exported(source, tmp_path):
    from onetrace_console.export_static import export

    root, store, (a, b), stray, stray_cmp = source
    out = tmp_path / "out"
    files = export(root, [a.key, b.key], out)
    return out, files, source


def _served(source, tmp_path) -> dict[str, bytes]:
    """Every page a real local console serves for a copy of the source holding only the two
    listed runs and their comparison -- the stray run's record and its comparison removed by
    hand, not by the export's own code -- fetched over HTTP."""
    from http.server import ThreadingHTTPServer

    from onetrace_console.access_log import AccessLog
    from onetrace_console.config import Config
    from onetrace_console.serve import Handler, _local_config, _render_startup_pages
    from onetrace_console.store import Store

    root, _, (a, b), stray, stray_cmp = source
    served = tmp_path / "served"
    shutil.copytree(root, served)
    (served / "store" / "runs" / f"{stray.key}.json").unlink()
    (served / "store" / "comparisons" / f"{stray_cmp.key}.json").unlink()
    config = _local_config(Config())
    store = Store(served / "store")
    _render_startup_pages(store, served, config)
    Handler.store_root, Handler.store, Handler.config = served, store, config
    Handler.access_log = AccessLog(served / "access_log", max_segment_bytes=config.access_log_max_segment_bytes)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{httpd.server_address[1]}"
        rels = sorted(p.relative_to(served / "pages").as_posix() for p in (served / "pages").rglob("*.html"))
        got = {rel: urllib.request.urlopen(f"{base}/{rel}").read() for rel in rels}
        got["static/console.css"] = urllib.request.urlopen(f"{base}/static/console.css").read()
        for key in (a.key, b.key):
            got[f"runs/{key}/record.tar"] = urllib.request.urlopen(f"{base}/runs/{key}/record.tar").read()
        return got
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def _unbanner(page: str) -> str:
    banner = re.findall(r'<p data-export="banner"[^>]*>(.*?)</p>', page, re.S)
    assert banner == [BANNER], banner
    return re.sub(r'<p data-export="banner"[^>]*>.*?</p>', "", page, count=1, flags=re.S)


_EXPLAIN = re.compile(r'<section data-section="explain"[^>]*>.*?</section>', re.S)


def _explain(page: str) -> str:
    found = _EXPLAIN.search(page)
    return found.group(0) if found else ""


def _without_explain(page: str) -> str:
    """The page less its explanation section, and each run of empty lines as one line break: a local
    console draws the section under the short answer and a file at the foot, and a view keeps the
    line breaks between the parts it leaves out, so where an empty line falls differs. Both pages
    are read alike."""
    return re.sub(r"\n{2,}", "\n", _EXPLAIN.sub("", page))


def _served_path(rel: str, value: str) -> str:
    """Where an exported relative link points, as the served page spelled it: from the site's
    root, the Overview as `/`."""
    target = posixpath.normpath(posixpath.join(posixpath.dirname(rel), value))
    return "/" if target == "home.html" else "/" + target


# ------------------------------------------------------------------ 1. byte-equal to served


def test_every_exported_page_is_the_served_page_less_the_rewrite_and_the_banner(exported, tmp_path, examined):
    out, files, source = exported
    served = _served(source, tmp_path)
    #: The Runs page is drawn as asked by a console, never ahead: the export writes it once, as runs.html. Settings is
    #: drawn as asked too: the export writes its own, saying an export offers none (`settings_page`). Follow-ups is drawn
    #: as asked as well: the export writes it once, from its own store (`followups_page`).
    assert {p for p in served if p.endswith(".html")} | {"runs.html", "settings.html", "followups.html"} == {
        p for p in files if p.endswith(".html")
    }, "a page served and not exported, or the reverse"
    examined(len(served), "served files compared with their exported copies")
    for rel, want in served.items():
        got = (out / rel).read_bytes()
        if rel.endswith(".tar"):
            assert got == want, rel
            continue
        if rel.endswith(".css"):
            #: The stylesheet's only change: its fonts, from the site's root to beside it.
            #: The stylesheet's own files (the fonts, and from 1.0.1 the sidebar's icons) made relative to it.
            assert got.decode() == want.decode().replace("url(/static/", "url("), rel
            continue
        page = _unbanner(got.decode("utf-8"))
        #: A file is not to be indexed (`search_engines`): its one `noindex`, and otherwise the page as served.
        from onetrace_console.search_engines import NOINDEX

        assert page.count(NOINDEX) == 1, rel
        page = page.replace(NOINDEX, "", 1)
        #: A local console serves its footer with a link to its setup page; a file has none.
        #: A local console serves its settings menu at the top right (console 0.6.1 item 13); a file has none.
        served_page = re.sub(
            r'<div class="settings" data-frame="settings">.*?</ul></div></div>',
            "",
            want.decode("utf-8"),
            count=1,
            flags=re.S,
        )
        #: What only a console can answer is left out of a file: the search box, the line that
        #: opens it, and the benchmark mark's press.
        from onetrace_console.export_static import without_run_tools

        served_page = without_run_tools(served_page)
        #: A console serves Jump to, the keys' list and Copy link (`jump_to`), with their script; a file has none.
        from onetrace_console.jump_to import SCRIPT as KEYS_SCRIPT

        served_page = re.sub(r'<div data-frame="keys">.*?</div>', "", served_page, flags=re.S).replace(KEYS_SCRIPT, "")
        served_page = re.sub(r'<div id="frame-keys" popover data-frame-keys>.*?</p></div>', "", served_page, flags=re.S)
        #: A run's page carries its record's pills in the top bar (`record_pills`, 1.0.1); a file has no top bar.
        served_page = re.sub(
            r'<p class="record-pills" data-frame="pills">.*?</p>', "", served_page, count=1, flags=re.S
        )
        #: The top bar's right holds only the pills, the row and the settings menu, all left out above.
        served_page = served_page.replace('<div class="top" data-frame="top"></div>', "")
        #: Compare, which asks a console, is shown disabled in a file (console 0.7.0).
        from onetrace_console.compare_script import exported as compare_exported

        served_page = compare_exported(served_page)
        for tool in ("data-search-box", 'data-what-changed="same-inputs"', "data-benchmark-post", "data-local-compare"):
            assert tool not in page, (rel, tool)
        #: The one part drawn otherwise: a comparison's explanation panel, its place only on a file
        #: (no button, no script), where the console serves its presses.
        page, served_page, mine = _without_explain(page), _without_explain(served_page), _explain(page)
        #: The run's Investigate page's AI reading card, drawn otherwise on a file: with no console to answer it, it says
        #: Explain is not set up and offers nothing (`ai_card`), where a local console links to Explain's page.
        card = re.search(r'<section class="ai-card" data-section="ai-card">.*?</section>', page, re.S)
        if card:
            assert not re.search(r"<(a|button|form)\b", card.group(0)), rel
        page, served_page = (
            re.sub(r'<section class="ai-card" data-section="ai-card">.*?</section>', "", p, flags=re.S)
            for p in (page, served_page)
        )
        if mine:
            assert "data-explain-post" not in mine and "<script" not in mine, rel
            assert 'data-explain="not-set-up"' in mine, rel
        exported_links = _ATTR.findall(page)
        served_links = _ATTR.findall(served_page)
        assert len(exported_links) == len(served_links), rel
        for (_kind, mine), (_, theirs) in zip(exported_links, served_links):
            #: The sidebar's Runs, drawn as asked by a console, is the export's runs.html.
            theirs = "/runs.html" if theirs == "/runs" else theirs
            if theirs.startswith("/"):
                assert not mine.startswith("/") and _served_path(rel, mine) == theirs, (rel, mine, theirs)
            else:
                assert mine == theirs, (rel, mine, theirs)
        #: One iterator, made once and shared by every substitution, so each takes the next link.
        restored = _ATTR.sub(lambda m, it=iter(served_links): f'{m.group(1)}="{next(it)[1]}"', page)  # noqa: B008
        restored = restored.replace('href="/runs.html"', 'href="/runs"')
        assert _SLOT.sub("<!--fp-->", restored) == _SLOT.sub("<!--fp-->", served_page), rel


def test_the_fonts_are_the_shipped_files(exported):
    from onetrace_console.serve import STATIC_FILES

    out, files, _ = exported
    for path, source in STATIC_FILES.items():
        assert (out / path.lstrip("/")).read_bytes() == source.read_bytes(), path


def test_a_sealed_page_s_printed_check_still_matches_on_the_exported_copy(exported, examined):
    """The page prints a one-liner for its reader; run on the exported file, it says "matches"."""
    from onetrace_console.viewer.slot import STANDALONE_CHECK

    out, files, _ = exported
    sealed = [p for p in files if p.endswith(".html") and _SLOT.search((out / p).read_text(encoding="utf-8"))]
    assert len(sealed) >= 4, sealed
    examined(len(sealed), "sealed pages checked as a reader would")
    for rel in sealed:
        command = STANDALONE_CHECK.format(file="PAGE")
        code = re.search(r'-c "(.*)" PAGE$', command).group(1)
        done = subprocess.run([sys.executable, "-c", code, str(out / rel)], capture_output=True, text=True, check=True)
        assert done.stdout.strip() == "matches", (rel, done.stdout)


def test_seals_txt_relates_each_sealed_page_s_exported_fingerprint_to_the_served_one(exported, tmp_path, examined):
    """The export writes SEALS.txt -- for each sealed page, one line: the page,
    the fingerprint the console serves it with, and the one it carries exported. Both read here
    from the pages themselves: the served one over HTTP, the exported one from the file."""
    out, files, source = exported
    served = _served(source, tmp_path)
    lines = (out / "SEALS.txt").read_text(encoding="utf-8").splitlines()
    header = [line for line in lines if line.startswith("#")]
    rows = [line.split() for line in lines if line and not line.startswith("#")]
    assert header, "SEALS.txt says what its columns are"
    sealed = sorted(p for p in files if p.endswith(".html") and _SLOT.search((out / p).read_text(encoding="utf-8")))
    assert [r[0] for r in rows] == sealed
    examined(len(rows), "sealed pages related to their served fingerprints")
    fp = re.compile(r"<!--fingerprint-->([0-9a-f]{64})<!--/fingerprint-->")
    for page, served_fp, exported_fp in rows:
        assert served_fp == fp.search(served[page].decode("utf-8")).group(1), page
        assert exported_fp == fp.search((out / page).read_text(encoding="utf-8")).group(1), page
        assert served_fp != exported_fp, page


def test_every_page_carries_the_banner_once_in_the_work_order_s_words(exported, examined):
    out, files, _ = exported
    pages = [p for p in files if p.endswith(".html")]
    examined(len(pages), "pages read for the banner")
    for rel in pages:
        text = (out / rel).read_text(encoding="utf-8")
        assert re.findall(r'<p data-export="banner"[^>]*>(.*?)</p>', text, re.S) == [BANNER], rel


def test_no_link_is_absolute_and_every_relative_link_resolves_in_the_export(exported, examined):
    out, files, _ = exported
    examined(_every_link_resolves(out, files), "links read")


def _every_link_resolves(out, files) -> int:
    """No link in the export is absolute and every relative one resolves in it; how many links were read."""
    count = 0
    known = set(files)
    for rel in (p for p in files if p.endswith(".html")):
        for _, value in _ATTR.findall((out / rel).read_text(encoding="utf-8")):
            count += 1
            assert not value.startswith("/"), (rel, value)
            if value.startswith("#"):
                continue
            path, _, anchor = value.partition("#")
            target = posixpath.normpath(posixpath.join(posixpath.dirname(rel), path))
            #: Every link resolves, served and exported: the two that were dead on the served
            #: pages too -- "the report it came from" and "all incidents" -- are fixed in the
            #: console, so nothing is excused here. A link to a place on another page
            #: (`case.html#graph`, a run's head on its other pages) resolves to that page, and the
            #: place is there.
            assert target in known, (rel, value)
            if anchor:
                assert f'id="{anchor}"' in (out / target).read_text(encoding="utf-8"), (rel, value)
    css = (out / "static" / "console.css").read_text(encoding="utf-8")
    for value in re.findall(r"url\(([^)]*)\)", css):
        count += 1
        assert posixpath.normpath(posixpath.join("static", value)) in known, value
    return count


def test_the_file_list_names_every_file_with_its_hash(exported):
    out, files, _ = exported
    on_disk = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
    assert sorted(files) == on_disk
    for rel, digest in files.items():
        assert digest == hashlib.sha256((out / rel).read_bytes()).hexdigest(), rel


# ------------------------------------------------------------------ 2. no stray run


def test_no_stray_run_appears_in_any_file_name_or_file(exported, examined):
    out, files, (root, store, (a, b), stray, stray_cmp) = exported
    examined(len(files), "exported files read for the stray run")
    for rel in files:
        assert stray.key not in rel and stray_cmp.key not in rel, rel
        data = (out / rel).read_bytes()
        for needle in (stray.key, stray.key[:12], stray_cmp.key, stray.chain_head):
            assert needle.encode() not in data, (rel, needle)
        if rel.endswith(".tar"):
            with tarfile.open(fileobj=io.BytesIO(data)) as tar:
                manifest = json.loads(tar.extractfile("MANIFEST.json").read())
            assert manifest["run_id"] != stray.run_id, rel
    assert any(a.key in rel for rel in files) and any(b.key in rel for rel in files)


def test_a_key_not_stored_or_named_twice_is_refused(source, tmp_path):
    from onetrace_console.export_static import ExportError, export

    root, store, (a, b), stray, _ = source
    with pytest.raises(ExportError, match="no stored run"):
        export(root, [a.key, "0" * 64], tmp_path / "o1")
    with pytest.raises(ExportError, match="twice"):
        export(root, [a.key, a.key], tmp_path / "o2")
    assert not (tmp_path / "o1").exists() and not (tmp_path / "o2").exists()


def test_an_existing_output_folder_is_never_written_into(source, tmp_path):
    from onetrace_console.export_static import ExportError, export

    root, store, (a, b), stray, _ = source
    out = tmp_path / "out"
    out.mkdir()
    (out / "keep.txt").write_text("mine")
    with pytest.raises(ExportError, match="already exists"):
        export(root, [a.key, b.key], out)
    assert [p.name for p in out.iterdir()] == ["keep.txt"]


# ------------------------------------------------------------------ 3. the scans at 0


def test_the_process_id_scan_reads_0_over_the_export(exported, examined):
    from onetrace_console.export_static import internal_ids

    out, files, _ = exported
    examined(len(files), "exported files scanned for internal ids")
    assert internal_ids(out) == []


def test_the_process_id_scan_fires_on_a_planted_id(exported):
    from onetrace_console.export_static import internal_ids

    out, files, _ = exported
    page = out / "home.html"
    page.write_text(
        page.read_text(encoding="utf-8").replace("</main>", "<p>see R-2099-01-01zz</p></main>"), encoding="utf-8"
    )
    assert [hit.split(":", 1)[0] for hit in internal_ids(out)] == ["home.html"]


def test_the_fence_scan_s_mechanism_fires_on_a_planted_test_term(exported, tmp_path):
    """The real terms never come to this machine; the mechanism is shown here with a test
    term, planted in one page, and the clean export reads 0 for it."""
    from onetrace_console.export_static import fence_hits

    out, files, _ = exported
    terms = tmp_path / "planted_terms.txt"
    terms.write_text("# a comment line is not a term\nzebra-quartz-planted\n", encoding="utf-8")
    assert fence_hits(out, terms) == []
    page = out / "home.html"
    page.write_text(
        page.read_text(encoding="utf-8").replace("</main>", "<p>Zebra-Quartz-Planted</p></main>"), encoding="utf-8"
    )
    assert [h.split(":", 1)[0] for h in fence_hits(out, terms)] == ["home.html"]


def test_an_export_its_own_scans_find_anything_in_is_refused_and_removed(source, tmp_path, monkeypatch):
    """The export scans its output before it returns: an internal id or an external request
    found, and the folder it made is removed and the export refused."""
    import onetrace_console.export_static as ex

    root, store, (a, b), stray, _ = source
    for planted in ("<span>WO-C99</span>", '<img src="https://example.org/x.png">'):
        monkeypatch.setattr(ex, "_BANNER_HTML", ex._BANNER_HTML.replace("</p>", planted + "</p>"))
        out = tmp_path / f"out-{len(planted)}"
        with pytest.raises(ex.ExportError, match="findings in the export"):
            ex.export(root, [a.key, b.key], out)
        assert not out.exists(), planted
        monkeypatch.undo()
        from onetrace_console import serve

        monkeypatch.setattr(serve, "_now", lambda: NOW)


# ------------------------------------------------------------------ 4. no external requests


def test_no_page_or_stylesheet_requests_another_host(exported, examined):
    from onetrace_console.export_static import external_requests

    out, files, _ = exported
    examined(len(files), "exported files scanned for external requests")
    assert external_requests(out) == []


@pytest.mark.parametrize(
    "planted",
    [
        '<link rel="stylesheet" href="https://fonts.example/x.css">',
        '<script src="//cdn.example/x.js"></script>',
        '<img src="http://example.org/x.png">',
        "<style>@import url(https://example.org/x.css);</style>",
        '<img srcset="https://example.org/x.png 2x">',
    ],
)
def test_the_external_request_scan_fires_on_each_kind(exported, planted):
    from onetrace_console.export_static import external_requests

    out, files, _ = exported
    page = out / "home.html"
    page.write_text(page.read_text(encoding="utf-8").replace("</main>", planted + "</main>"), encoding="utf-8")
    assert [h.split(":", 1)[0] for h in external_requests(out)] == ["home.html"]


# ------------------------------------------------------------------ the command


def test_the_command_exports_and_prints_the_file_list(source, tmp_path, monkeypatch, capsys):
    from onetrace_console.__main__ import main

    root, store, (a, b), stray, _ = source
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"store_root": root.as_posix()}), encoding="utf-8")
    monkeypatch.setenv("ONETRACE_CONSOLE_CONFIG", str(config))
    out = tmp_path / "cmd_out"
    assert main(["export-static", "--runs", a.key, b.key, "--out", str(out)]) == 0
    printed = capsys.readouterr().out.splitlines()
    listed = dict(reversed(line.split("  ", 1)) for line in printed if "  " in line)
    assert listed and set(listed) == {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
    assert any(line.startswith("project ids: 0") for line in printed)
    assert any(line.startswith("external requests: 0") for line in printed)


def test_the_runs_page_is_exported_once_every_run_on_it_its_filters_named_with_no_control(exported, examined):
    """The Runs page asks a console for each filter and page: a file holds it unfiltered, every run on one page, its
    filters named with no form and no control, and the sidebar's Runs links it from every page."""
    import re

    out, files, _source = exported
    page = (out / "runs.html").read_text(encoding="utf-8")
    keys = set(re.findall(r'<tr data-run="[^"]*" data-key="([0-9a-f]{64})"', page))
    listed = {p.split("/")[1] for p in files if p.startswith("runs/") and p.endswith("/record.tar")}
    examined(len(listed), "runs on the exported Runs page")
    assert keys == listed
    assert "<form" not in page and "data-needs-console" in page and "Needs a running console." in page
    assert not re.search(r"<(input|select|textarea)\b", page) and "Filters: Pipeline, Records agree" in page
    assert 'href="runs.html" aria-current="page"' in page or 'aria-current="page" href="runs.html"' in page
    home = (out / "home.html").read_text(encoding="utf-8")
    assert 'href="runs.html"' in home and 'href="/runs' not in home


# ------------------------------------------------------------------ 5. what Decide and Flag keep in the store


STRAY_P12 = "pzz-68-invoice-agent-fingerprint-changed"


@pytest.fixture
def decided(p12, tmp_path):  # noqa: F811 - the fixture imported above
    """A console's data folder holding P12's runs with what Decide and Flag keep beside them: the store's own signing
    key, a decision on a listed run and on the stray, Decide's scratch folder, and a flag on a listed run and on the
    stray. Listed: the good run and the misread one, compared; the stray is compared with the good run."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from onetrace_console import decisions, follow_up
    from onetrace_console.compare import compare
    from onetrace_console.store import Store

    held_store, held = p12
    root = tmp_path / "source"
    shutil.copytree(held_store.root, root / "store")
    store = Store(root / "store")
    a, b, stray = (store.get_run(held[name].key) for name in (GOOD, MISREAD, STRAY_P12))
    stray_cmp = compare(a, stray, store, ran_at=FIXED_RAN_AT)
    pem = Ed25519PrivateKey.generate().private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    (store.root / decisions.KEY_FILE).write_bytes(pem)
    made = {run.key: decisions.decide(store, run, decisions.CLOSE_OUT, decided_by="ana") for run in (b, stray)}
    (store.root / f".{decisions.FOLDER}-making" / "left-over").mkdir(parents=True, exist_ok=True)
    titles = {run.key: f"Flagged {name} for a look" for run, name in ((b, "listed"), (stray, "stray"))}
    for run in (b, stray):
        follow_up.add(store, run, {"title": titles[run.key], "priority": "high", "note": "a finding"}, by="ana")
    return (root, store, (a, b), stray, stray_cmp), made, titles, pem


def test_a_store_with_decisions_and_flags_exports_the_listed_runs_decisions_only(decided, tmp_path, examined):
    """Decide keeps decision records per run (`decisions/<key>/<n>.json`) and its scratch folder in the store; Flag
    keeps follow-ups (`follow-ups/<key>.json`) apart from the run. The export is made, the listed run's decision goes
    with it in its record, the stray's decision and flag nowhere, no flag at all, and every link still resolves."""
    from onetrace_console import decisions, signed
    from onetrace_console.export_static import export

    (root, store, (a, b), stray, stray_cmp), made, titles, pem = decided
    out = tmp_path / "out"
    files = export(root, [a.key, b.key], out)
    with tarfile.open(fileobj=io.BytesIO((out / "runs" / b.key / "record.tar").read_bytes())) as tar:
        carried = {m.name: tar.extractfile(m).read() for m in tar.getmembers() if m.name.startswith("decisions/")}
    assert carried == {f"{decisions.FOLDER}/{made[b.key].n}.json": made[b.key].raw}, "the listed run's decision"
    with tarfile.open(fileobj=io.BytesIO((out / "runs" / a.key / "record.tar").read_bytes())) as tar:
        assert not [m.name for m in tar.getmembers() if m.name.startswith("decisions/")]
    #: Read on the run's page as the console reads it: in force, signed with the key the console trusts.
    page = (out / "runs" / b.key / signed.PAGE).read_text(encoding="utf-8")
    assert f'data-section="{signed.SECTION}" data-state="{signed.IN_FORCE_STATE}"' in page
    examined(len(files), "exported files read for the stray's decision and every flag")
    for rel in files:
        for part in (decisions.FOLDER, "follow-ups", decisions.KEY_FILE):
            assert part not in rel, rel
        data = (out / rel).read_bytes()
        for needle in (stray.key, stray.key[:12], stray_cmp.key, stray.chain_head, *titles.values()):
            assert needle.encode() not in data, (rel, needle)
        assert made[stray.key].raw not in data and b"PRIVATE KEY" not in data and pem not in data, rel
    followups = (out / "followups.html").read_text(encoding="utf-8")
    assert 'data-section="flags-none"' in followups and 'data-section="flags"' not in followups
    examined(_every_link_resolves(out, files), "links read")


# ------------------------------------------------------------------ 6. the banner holds for any runs


#: The banner an export carried through 1.0.1, whatever runs it held.
OLD_BANNER = (
    "Demo: two runs of a sample pipeline, signed and anchored with test keys. Install onetrace to record your own."
)
#: What a fixed text can't say of any runs a reader may export: how many, whose, or how they are signed or anchored.
_COUNT = re.compile(
    r"\d+|\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen"
    r"|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million"
    r"|dozen)s?\b",
    re.I,
)
_CLAIMS = ("demo", "sample", "pipeline", "pipelines", "signed", "unsigned", "signature", "signatures")
_CLAIMS += ("anchored", "unanchored", "key", "keys")
_CLAIM = re.compile(rf"\b(?:{'|'.join(_CLAIMS)})\b", re.I)
#: Two runs of one pipeline, the second unsigned, and one of another.
THREE = ("p1-01-baseline-set1", "p1-17-baseline-set2-unsigned", "p4-29-reply-30-days")


def _claims(banner: str) -> list[str]:
    """Each count and each claim on the runs in a banner's words, in lower case."""
    return [m.group(0).lower() for rule in (_COUNT, _CLAIM) for m in rule.finditer(banner)]


def _banners(out: Path) -> dict[str, list[str]]:
    """Every HTML page under `out`, with the words of each banner on it."""
    return {
        p.relative_to(out).as_posix(): re.findall(
            r'<p data-export="banner"[^>]*>(.*?)</p>', p.read_text(encoding="utf-8"), re.S
        )
        for p in sorted(out.rglob("*.html"))
    }


@pytest.fixture(scope="module")
def three_runs(tmp_path_factory):
    """A console's data folder holding the runs `THREE` names, none anchored, and their keys."""
    from onetrace_console import demo_store
    from onetrace_console.config import Config
    from onetrace_console.folder_load import deliver_one
    from onetrace_console.store import Store

    _require_installed()
    root = tmp_path_factory.mktemp("three-runs")
    demo_store._record_specs(root, [s for s in demo_store.runs() if s.folder in THREE], None)
    config = Config(sign_in={**Config().sign_in, "enabled": False})
    store = Store(root / "source" / "store")
    held = []
    for folder in THREE:
        got = deliver_one(root / demo_store.RUNS_DIRNAME / folder, store, config)
        assert got.run is not None, got.refused
        held.append(got.run.key)
    return root / "source", held


def test_the_banner_holds_for_three_runs_of_two_pipelines_one_unsigned_none_anchored(three_runs, tmp_path, examined):
    from onetrace_console.export_static import export

    source, keys = three_runs
    out = tmp_path / "out"
    export(source, keys, out)
    #: What the export holds, read from its own Runs page: the case the old words were false for.
    page = (out / "runs.html").read_text(encoding="utf-8")
    rows = re.findall(
        r'<tr data-run="[^"]*" data-key="([0-9a-f]{64})">.*?</td><td[^>]*><a href="pipeline-[^"]*">([^<]+)</a></td>',
        page,
        re.S,
    )
    answers = {
        of: re.findall(rf'<dd data-answer="{of}"><[^>]* data-state="([^"]*)"', page) for of in ("signed", "anchored")
    }
    assert sorted(key for key, _ in rows) == sorted(keys) and len(rows) == 3
    assert len({pipeline for _, pipeline in rows}) == 2, rows
    #: Two signed, with a key this console is given no trust file for, and one unsigned.
    assert sorted(answers["signed"]) == ["signed-untrusted", "signed-untrusted", "unsigned"]
    assert answers["anchored"] == ["not-anchored"] * 3
    banners = _banners(out)
    examined(len(banners), "exported pages read for the banner's claims")
    assert len(banners) > len(keys)
    claimed = {rel: said for rel, found in banners.items() if (said := _claims(" ".join(found)))}
    assert claimed == {}, f"{len(claimed)} of {len(banners)} pages: {next(iter(claimed.values()))}"
    assert {rel: found for rel, found in banners.items() if found != [BANNER]} == {}


def test_sabotage_the_old_banner_planted_in_an_export_is_caught_on_every_page(
    three_runs, tmp_path, monkeypatch, examined
):
    import onetrace_console.export_static as ex

    source, keys = three_runs
    planted = re.sub(r">[^<]*</p>$", f">{OLD_BANNER}</p>", ex._BANNER_HTML)
    monkeypatch.setattr(ex, "_BANNER_HTML", planted)
    out = tmp_path / "out"
    ex.export(source, keys, out)
    banners = _banners(out)
    examined(len(banners), "exported pages with the old banner planted")
    assert banners
    for rel, found in banners.items():
        assert found == [OLD_BANNER], rel
        assert _claims(found[0]) == ["two", "demo", "sample", "pipeline", "signed", "anchored", "keys"], rel


def test_sabotage_each_claim_alone_is_caught(examined):
    planted = [*_CLAIMS, "3", "66", "two", "sixteen"]
    examined(len(planted), "words planted in the banner, one at a time")
    assert _claims(BANNER) == []
    for word in planted:
        for written in (word, word.capitalize(), word.upper()):
            assert _claims(f"{BANNER} It is {written}.") == [word], written


def test_the_command_s_usage_and_seals_txt_do_not_call_it_a_demo_s_banner(exported, examined):
    from onetrace_console.__main__ import USAGE

    out, _files, _ = exported
    start = USAGE.index("onetrace-console export-static")
    entry = USAGE[start:].split("\n  onetrace-console ", 1)[0]
    head = "".join(
        line for line in (out / "SEALS.txt").read_text(encoding="utf-8").splitlines(True) if line.startswith("#")
    )
    examined(2, "the command's usage and the heading of SEALS.txt")
    for text in (entry, head):
        assert "banner" in text and not re.search(r"\bdemo\b", text, re.I), text
