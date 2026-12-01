"""`deploy/fly/kept/`: the hosted demo built from fixed inputs, with four kept explanations.

The Dockerfile builds with `--runs-from deploy/fly/kept --explanations deploy/fly/kept` where the
folder is there (deploy/fly/kept/README.md). Held here, each with a sabotage that the check names:

1. the folder holds the runs, the trust file, the two build records, the four records and their
   explanations, and its README; the new build record is the original's entries for `runs/` and
   `trust.json`, and nothing else;
2. a build with the kept inputs keeps exactly the four explanations, each on its comparison's page,
   labelled as the local console labels it, with its model, its claims and their cites, and no
   button; every other comparison's page says none is kept;
3. one changed byte in a kept run stops the build, naming the file; one in a kept record is refused
   with its reason and never shown;
4. the Dockerfile's build line takes the kept inputs where the folder is there, and is the line it
   was where it is not.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.test_explain_kept import read_only_problems
from tests.test_explain_panel import _panel, _text

REPO = Path(__file__).resolve().parent.parent
KEPT = REPO / "deploy" / "fly" / "kept"
MODEL = "anthropic:claude-sonnet-4-6"
#: Each kept record, and the comparison it explains (baseline, candidate), as kept/README.md lists them.
RECORDS = {
    "2026-11-10T16-03-48.768496Z": ("p1-02-baseline-set2", "p1-08-candidate-set2"),
    "2026-11-10T16-09-20.577045Z": ("p5-32-pump-baseline", "p5-33-pump-offset-changed"),
    "2026-11-10T16-13-49.428080Z": ("p8-42-invoice-tolerance-2pct", "p8-43-invoice-tolerance-5pct"),
    "2026-11-10T16-23-34.933404Z": ("p9-46-torque-baseline", "p9-47-torque-tool-firmware-changed"),
}


# ------------------------------------------------------------------ 1. the folder and its records


def test_the_folder_holds_the_kept_inputs(examined):
    names = sorted(p.name for p in KEPT.iterdir())
    explained = sorted(p.name for p in (KEPT / "explain").iterdir())
    examined(len(names) + len(explained), "entries in deploy/fly/kept and its explain/")
    assert names == ["BUILD_RECORD.json", "BUILD_RECORD.original.json", "README.md", "explain", "runs", "trust.json"]
    assert explained == sorted(
        [*RECORDS, *(f"{r}.explanation.json" for r in RECORDS), *(f"{r}.explanation.txt" for r in RECORDS)]
    )


def record_problems(new: dict, original: dict) -> list[str]:
    """Where the new build record is not the original's entries for runs/ and trust.json alone."""
    out = []
    if new.get("format") != original.get("format") or sorted(new.get("covers", [])) != ["runs", "trust.json"]:
        out.append(f"the new record's format or covers: {new.get('format')}, {new.get('covers')}")
    for path, digest in new.get("files", {}).items():
        if original["files"].get(path) != digest:
            out.append(f"{path}: {digest} where the original has {original['files'].get(path)}")
    kept = {p for p in original["files"] if p == "trust.json" or p.startswith("runs/")}
    out += [f"{p}: the original's entry is not in the new record" for p in sorted(kept - set(new.get("files", {})))]
    return out


def _records():
    def read(name):
        return json.loads((KEPT / name).read_text(encoding="utf-8"))

    return read("BUILD_RECORD.json"), read("BUILD_RECORD.original.json")


def test_the_new_build_record_is_the_originals_entries_for_the_runs_and_the_trust_file(examined):
    from onetrace_console import demo_store

    new, original = _records()
    examined(len(new["files"]), "entries of the new build record")
    assert record_problems(new, original) == []
    assert demo_store.check_build_record(KEPT) == []


@pytest.mark.parametrize("planted", ["a changed entry", "an added entry", "an entry left out", "the original changed"])
def test_sabotage_a_record_changed_is_named(planted, examined):
    new, original = _records()
    first = next(iter(new["files"]))
    if planted == "a changed entry":
        new["files"][first] = "sha256:" + "0" * 64
    elif planted == "an added entry":
        new["files"]["runs/planted.json"] = "sha256:" + "0" * 64
    elif planted == "an entry left out":
        del new["files"][first]
    else:
        original["files"][first] = "sha256:" + "0" * 64
    examined(1, "planted record")
    assert record_problems(new, original) != []


# ------------------------------------------------------------------ 2. a build with them


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """The demo built as the Dockerfile builds it where kept/ is there."""
    from onetrace_console.folder_load import build_public
    from onetrace_console.store import Store
    from tests.test_checks import _require_installed

    _require_installed()
    folder = tmp_path_factory.mktemp("kept-build") / "demo"
    build_public(folder, runs_from=KEPT, explanations=KEPT, site_links=SITE_LINKS)
    store = Store(folder / "store" / "store")
    runs = {r.key: r.run_id for r in store.runs()}
    pairs = {(runs[c.run_a], runs[c.run_b]): c for c in store.comparisons()}
    return folder, store, pairs


SITE_LINKS = KEPT.parent / "site_links.txt"
#: The site's links to the P1 pair's comparison: console 0.4.0's name for it, then console 0.5.0's.
SITE_COMPARISONS = (
    "diff/b56e0b73e5e3324556fbdbcfc2a5561a1389322ba405c2184f2fdb620f8284da.html",
    "diff/85dc0852a57737a69d71b9e12c697b77e69ab92d30b5c358ca9f8fb7cfc7dd1b.html",
)


def link_problems(pages: Path, links: list[str]) -> list[str]:
    """Each listed path that opens no page, or a moved page whose target is not a real page."""
    import re

    from onetrace_console import site_links

    out = []
    for path in links:
        f = pages / site_links.page_of(path)
        if not f.is_file():
            out.append(f"{path}: no page")
            continue
        text = f.read_text(encoding="utf-8")
        moved = re.search(r'<meta http-equiv="refresh" content="0; url=([^"]+)">', text)
        if moved is None:
            continue
        if "noindex" not in text or f"{site_links.MOVED}: " not in text:
            out.append(f"{path}: a moved page without its noindex or its line")
        target = f.parent / moved.group(1)
        if not target.is_file() or 'http-equiv="refresh"' in target.read_text(encoding="utf-8"):
            out.append(f"{path}: moved to {moved.group(1)}, which is not a page")
    return out


def test_every_link_the_public_site_makes_into_the_demo_resolves(built, examined):
    """Built as the Dockerfile builds it, with the site's links: each listed path opens a page, or a page
    sending a reader on to a real one; the site's comparison link, named by an earlier SDK build, is sent
    to this build's page between the same two runs; each listed pipeline page is there."""
    from onetrace_console import site_links

    folder, store, pairs = built
    pages = folder / "store" / "pages"
    links = site_links.read(SITE_LINKS)
    examined(len(links), "site links")
    assert len(links) == 17 and links[0] == "/"
    assert link_problems(pages, links) == []
    for path in links:
        if path.startswith("/pipeline-p"):
            assert (pages / path.lstrip("/")).is_file(), path
    #: The site's two comparison links, console 0.4.0's name and console 0.5.0's for the same pair: each
    #: sends a reader straight to this build's page between the two runs, a real page, never another
    #: moved one. Under console 0.5.0 the second was the page itself.
    new = pairs[("p1-02-baseline-set2", "p1-08-candidate-set2")].key
    assert not (pages / f"diff/{new}.html").read_text(encoding="utf-8").count('http-equiv="refresh"')
    for old in SITE_COMPARISONS:
        assert f"/{old}" in links and old != f"diff/{new}.html", old
        assert f'url={new}.html"' in (pages / old).read_text(encoding="utf-8"), old
    dockerfile = (KEPT.parent / "Dockerfile").read_text(encoding="utf-8")
    assert "--site-links /app/deploy/fly/site_links.txt" in dockerfile


def test_the_moved_page_is_a_public_page_with_the_banner_once(built, examined):
    """Each page at one of the site's old comparison names, as a public console serves it (its frame
    filled): the banner once, by the container check's own rule, the console's stylesheet, noindex, the
    moved line and its link; no other moved page is there."""
    import re

    from onetrace_console import site_links
    from onetrace_console.frame import STYLESHEET, fill
    from tools import container_check

    folder, _store, pairs = built
    new = pairs[("p1-02-baseline-set2", "p1-08-candidate-set2")].key
    examined(len(SITE_COMPARISONS), "moved pages")
    for old in SITE_COMPARISONS:
        raw = (folder / "store" / "pages" / old).read_bytes()
        served = fill(raw, old, onedoor=False, user=None, public=True).decode("utf-8")
        assert served.count(container_check._BANNER_TAG) == 1 and container_check.BANNER in served, old
        assert f'href="{STYLESHEET}"' in served and '<nav class="frame" data-frame>' in served, old
        assert '<meta name="robots" content="noindex">' in served, old
        #: The name in code, which breaks where it must: at 390 it would otherwise run past the window.
        assert re.search(
            rf'<p data-moved>{site_links.MOVED}: <a href="{new}.html"><code>{new}.html</code></a></p>', served
        ), old
    moved = [
        p
        for p in (folder / "store" / "pages").rglob("*.html")
        if 'http-equiv="refresh"' in p.read_text(encoding="utf-8")
    ]
    assert sorted(p.relative_to(folder / "store" / "pages").as_posix() for p in moved) == sorted(SITE_COMPARISONS)


def test_a_listed_link_the_build_cannot_place_stops_it_naming_the_link(built, tmp_path):
    """A listed comparison name no held comparison was named by, and a listed page the build draws
    nowhere: the build stops on each, naming the link and why; nothing is written for either."""
    from onetrace_console import site_links

    folder, store, _pairs = built
    pages = tmp_path / "pages"
    (pages / "diff").mkdir(parents=True)
    unknown = "/diff/" + "0" * 64 + ".html"
    with pytest.raises(site_links.Unplaced) as got:
        site_links.write_redirects(store, pages, [unknown])
    assert unknown in str(got.value) and "no comparison it holds was named so" in str(got.value)
    with pytest.raises(site_links.Unplaced) as got:
        site_links.write_redirects(store, pages, ["/pipeline-p99.html"])
    assert "/pipeline-p99.html" in str(got.value) and "draws no page there" in str(got.value)
    assert not any(pages.rglob("*.html"))


def test_a_build_with_a_link_it_cannot_place_is_refused(tmp_path, examined):
    """Through the build itself: a site links file naming a comparison no held one reproduces."""
    from onetrace_console.folder_load import LoadRefused, build_public

    links = tmp_path / "site_links.txt"
    links.write_text("/\n/diff/" + "0" * 64 + ".html\n", encoding="utf-8")
    examined(1, "build")
    with pytest.raises(LoadRefused) as got:
        build_public(tmp_path / "demo", runs_from=KEPT, site_links=links)
    assert str(links) in str(got.value) and "0" * 64 in str(got.value)


def test_sabotage_a_link_that_resolves_nowhere_and_a_moved_page_with_no_target_are_named(built, tmp_path):
    folder, _store, _pairs = built
    pages = folder / "store" / "pages"
    assert link_problems(pages, ["/diff/" + "0" * 64 + ".html"]) == ["/diff/" + "0" * 64 + ".html: no page"]
    from onetrace_console import site_links

    (tmp_path / "diff").mkdir()
    (tmp_path / "diff" / ("1" * 64 + ".html")).write_text(site_links.page("gone.html"), encoding="utf-8")
    assert link_problems(tmp_path, ["/diff/" + "1" * 64 + ".html"]) == [
        "/diff/" + "1" * 64 + ".html: moved to gone.html, which is not a page"
    ]


def _said(folder, run) -> tuple[str, str]:
    import html
    import re

    pages = folder / "store" / "pages" / "runs" / run.key
    both = (pages / "case.html").read_text(encoding="utf-8") + (pages / "proof.html").read_text(encoding="utf-8")
    return both, " ".join(html.unescape(re.sub(r"<[^>]+>", " ", both)).split())


def test_beside_the_kept_runs_the_build_records_only_the_runs_kept_lacks(built, examined):
    """The hosted demo shows the mockups' example runs: the build from the kept runs records, beside them, every run the
    demo's builder holds that they lack (P12 to P16, the `pzz-` runs), as a fresh build records it. The kept runs stay
    byte for byte; P10's agent pair keeps its records in model-call-record/1.0, so none of them is recorded again."""
    from onetrace_console import demo_store
    from onetrace_console.demo_store import COMPARISONS

    folder, store, pairs = built
    kept = sorted(p.name for p in (KEPT / "runs").iterdir() if p.is_dir() and p.name != "traces")
    added = sorted(s.folder for s in demo_store.runs() if s.folder not in kept)
    examined(len(kept) + len(added), "runs")
    assert added and all(a.startswith("pzz-") for a in added), added
    assert sorted(p.name for p in (folder / "runs").iterdir() if p.is_dir() and p.name != "traces") == sorted(
        kept + added
    )
    assert not any("-1-0" in r.run_id for r in store.runs())
    assert not any("-1-0" in a or "-1-0" in b for a, b in pairs)
    assert [p for p in COMPARISONS if p[0].startswith("pz-5")] == [
        ("pz-51-agent-baseline", "pz-53-agent-amount-changed")
    ]
    for name in kept:
        for f in (KEPT / "runs" / name).rglob("*"):
            if f.is_file():
                assert (folder / "runs" / name / f.relative_to(KEPT / "runs" / name)).read_bytes() == f.read_bytes(), f


def test_the_added_runs_decisions_sit_beside_the_kept_ones_under_an_issuer_of_their_own(built, examined):
    """The kept decisions stay as written, first in the export; the added runs' rows follow, the sidecar is over the
    whole export, and the readers trust both issuers, each with its one key. P12's runs read as a fresh build's:
    pzz-65 FAIL, pzz-66 PASS, pzz-67 Couldn't check, pzz-68 PASS."""
    import hashlib
    import json

    from onetrace_console import authorization_list
    from onetrace_console.demo_store.onedoor_demo import ADDED_ISSUER, ISSUER

    folder, store, _pairs = built
    runs = folder / "runs"
    kept_export = (KEPT / "runs" / "decisions.jsonl").read_bytes()
    export = (runs / "decisions.jsonl").read_bytes()
    assert export.startswith(kept_export) and len(export) > len(kept_export)
    assert (runs / "decisions.jsonl.sha256").read_text(encoding="utf-8").split()[0] == hashlib.sha256(
        export
    ).hexdigest()
    issuers = json.loads((runs / "permit-issuers.json").read_text(encoding="utf-8"))["issuers"]
    assert [e["issuer"] for e in issuers] == [ISSUER, ADDED_ISSUER]
    said = {}
    with store.reading():
        for r in store.runs():
            if r.run_id.startswith(("pzz-65", "pzz-66", "pzz-67", "pzz-68")):
                said[r.run_id[:6]] = authorization_list.facts(r, store).result
    examined(len(said), "P12's runs")
    assert said == {
        "pzz-65": authorization_list.FAIL,
        "pzz-66": authorization_list.PASS,
        "pzz-67": authorization_list.COULDNT,
        "pzz-68": authorization_list.PASS,
    }, said


def test_p10_s_reference_is_its_kept_baseline_and_the_kept_pair_gets_its_verdict(built, examined):
    """The kept runs were recorded again in console 0.8.0, P10's agent runs with their model-call records in
    model-call-record/1.0, so their records are checked and each gets its verdict, against the reference made
    from P10's own kept baseline, its benchmark."""
    from onetrace_console import model_call, records, verdicts

    folder, store, _pairs = built
    runs = {r.run_id: r for r in store.runs()}
    kept = [runs["pz-51-agent-baseline"], runs["pz-53-agent-amount-changed"]]
    examined(len(kept), "kept P10 runs")
    assert {records.state(r, store) for r in kept} == {records.YES}
    ref = verdicts.reference_record(verdicts.pipeline_of(kept[0], store), store, compute=False)
    assert ref["reference"]["made_from"]["run_ids"][0] == "pz-51-agent-baseline"
    for r in kept:
        both, _words = _said(folder, r)
        assert verdicts.word_of(r, store) is not None and "data-verdict-lines" in both, r.run_id
        assert 'data-section="draft-records"' not in both and model_call.draft_formats(r, store) == [], r.run_id


def record_link_problems(folder: Path, run_key: str) -> list[str]:
    """Where the run's page does not link each model-call record under "What came out" to a section
    that is on the step's page, or links any other output."""
    import html

    from onetrace_console import model_call

    pages = folder / "store" / "pages" / "runs" / run_key
    case = (pages / "case.html").read_text(encoding="utf-8")
    links = re.findall(
        r'<q data-words="record">([^<]*)</q> · <span class="value" data-words="value">'
        r'[^<]*</span> bytes(?: · <a href="([^"]*)" data-output-link>([^<]*)</a>)?',
        case,
    )
    out = [] if links else ["the run's page lists no outputs"]
    for name, href, words in links:
        if not model_call.NAME.fullmatch(name):
            out += [f"{name}: linked to {href}"] if href else []
            continue
        if not href or html.unescape(words) != model_call.RUN_RECORD_LINK:
            out.append(f"{name}: not linked")
            continue
        page, _, fragment = href.partition("#")
        target = pages / page
        if not re.fullmatch(r"stage-[0-9]+\.html", page) or not target.is_file():
            out.append(f"{name}: {href} opens no step page")
        elif fragment != model_call.anchor(name) or f'id="{fragment}" data-model-call=' not in target.read_text(
            encoding="utf-8"
        ):
            out.append(f"{name}: {href} is no section of its record")
    #: The page lists a step's outputs twice, in its card and in its receipt: each problem once.
    return list(dict.fromkeys(out))


def test_the_run_page_links_each_model_call_record_to_its_section_on_the_step_page(built, examined):
    """On P10's kept run (its records in 1.0), each of the step's two records under "What came out" links to its section on
    the step's page, and that section is there; the step's other output is not linked."""
    folder, store, _pairs = built
    run = {r.run_id: r for r in store.runs()}["pz-53-agent-amount-changed"]
    case = (folder / "store" / "pages" / "runs" / run.key / "case.html").read_text(encoding="utf-8")
    hrefs = re.findall(r'<a href="([^"]*)" data-output-link>', case)
    examined(len(hrefs), "record links on pz-53's run page")
    assert sorted(set(hrefs)) == [
        "stage-1.html#model-call-model_call-2-json",
        "stage-1.html#model-call-model_call-json",
    ]
    assert record_link_problems(folder, run.key) == []


def test_sabotage_a_record_link_to_no_section_and_an_unlinked_record_are_named(built, tmp_path, examined):
    folder, store, _pairs = built
    run = {r.run_id: r for r in store.runs()}["pz-53-agent-amount-changed"]
    pages = tmp_path / "store" / "pages" / "runs" / run.key
    shutil.copytree(folder / "store" / "pages" / "runs" / run.key, pages)
    case = (pages / "case.html").read_text(encoding="utf-8")
    examined(2, "sabotaged record links")
    (pages / "case.html").write_text(
        case.replace("#model-call-model_call-2-json", "#model-call-model_call-9-json"), encoding="utf-8"
    )
    assert record_link_problems(tmp_path, run.key) == [
        "model_call.2.json: stage-1.html#model-call-model_call-9-json is no section of its record"
    ]
    unlinked = re.sub(r' · <a href="stage-1\.html#model-call-model_call-json" data-output-link>[^<]*</a>', "", case)
    (pages / "case.html").write_text(unlinked, encoding="utf-8")
    assert record_link_problems(tmp_path, run.key) == ["model_call.json: not linked"]


def _page(folder: Path, comparison) -> str:
    return (folder / "store" / "pages" / "diff" / f"{comparison.key}.html").read_text(encoding="utf-8")


def kept_problems(folder, store, pairs) -> list[str]:
    """Where the build did not keep exactly the four, each on its comparison's page as the command
    wrote it, in 0.3.2's layout: the heading once, the AI line with its model, one card per claim
    with its badge, its text and a chip for each cite, no button."""
    from onetrace_console import explain

    out = []
    record = explain.kept_record(store) or {}
    got = {k["record"]: k["comparison"] for k in record.get("kept", [])}
    want = {r: pairs[pair].key for r, pair in RECORDS.items() if pair in pairs}
    if got != want or record.get("refused"):
        out.append(f"kept {got}, refused {record.get('refused')}")
    for rid, pair in RECORDS.items():
        if pair not in pairs:
            out.append(f"{pair}: no such comparison in the build")
            continue
        panel = _panel(_page(folder, pairs[pair]))
        said = _text(panel)
        e = json.loads((KEPT / "explain" / f"{rid}.explanation.json").read_text(encoding="utf-8"))
        if said.count(explain.TITLE) != 1 or f"{explain.AI_LINE} · model {MODEL}" not in said or e["model"] != MODEL:
            out.append(f"{rid}: its heading, its AI line or its model is not on its page")
        cards = re.findall(
            r'<div class="card claim" data-claim="([^"]*)">'
            r'<span class="badge" data-kind="[^"]*">([^<]*)</span>'
            r'<p data-claim-text>(.*?)</p><ul class="chips"[^>]*>(.*?)</ul></div>',
            panel,
            re.S,
        )
        if len(cards) != len(e["claims"]):
            out.append(f"{rid}: {len(cards)} cards, {len(e['claims'])} claims made")
        for claim in e["claims"]:
            #: A backtick pair is drawn as inline code (console 0.6.1 item 10): its text, without the marks.
            words = re.sub(r"`([^`\n]+)`", r"\1", claim["text"])
            mine = [
                c for c in cards if " ".join(_text(re.sub(r"</?code>", "", c[2])).split()) == " ".join(words.split())
            ]
            if not mine:
                out.append(f"{rid}: a claim is not on its page: {claim['text'][:60]!r}")
                continue
            kind, badge, _, chips = mine[0]
            if (kind, badge) != (claim["kind"], explain.KIND_WORDS[claim["kind"]]):
                out.append(f"{rid}: a claim's badge reads {badge!r}")
            if re.findall(r'data-cite="([^"]*)"', chips) != claim["cites"]:
                out.append(f"{rid}: a claim's chips are not its cites")
        out += [f"{rid}: {p}" for p in read_only_problems(panel)]
    return out


def test_the_build_keeps_the_four_explanations_each_on_its_page_read_only(built, examined):
    folder, store, pairs = built
    examined(len(RECORDS), "kept explanations")
    assert kept_problems(folder, store, pairs) == []


def test_sabotage_an_explanation_shown_on_another_page_is_named(built, examined):
    folder, store, pairs = built
    p1, p5 = RECORDS["2026-11-10T16-03-48.768496Z"], RECORDS["2026-11-10T16-09-20.577045Z"]
    swapped = {**pairs, p1: pairs[p5], p5: pairs[p1]}
    examined(1, "planted pairing")
    assert kept_problems(folder, store, swapped) != []


def kept_checks_problems(pages: dict) -> list[str]:
    """Each kept explanation's checks on its page: each command once, in the order first asked, as
    text under "This demo runs none of them.", with no button; and no timings, nor a placeholder
    for them (the build kept none)."""
    from onetrace_console import explain

    out = []
    for rid, panel in pages.items():
        e = json.loads((KEPT / "explain" / f"{rid}.explanation.json").read_text(encoding="utf-8"))
        e["_text"] = (KEPT / "explain" / f"{rid}.explanation.txt").read_text(encoding="utf-8")
        want = list(dict.fromkeys(explain.check_lines(e)))
        rows = re.findall(r'<li data-check="\d+">(.*?)</li>', panel, re.S)
        got = [_text(r) for r in rows]
        if got != want:
            out.append(f"{rid}: checks {got}")
        if any("<button" in r for r in rows) or explain.KEPT_CHECKS not in _text(panel):
            out.append(f"{rid}: a check is offered, or the line saying none is run is missing")
        if 'data-explain="steps"' in panel or re.search(r"\bunknown\b", _text(panel), re.I):
            out.append(f"{rid}: timings, or a placeholder for them")
    return out


def _kept_pages(folder, pairs) -> dict[str, str]:
    return {rid: _panel(_page(folder, pairs[pair])) for rid, pair in RECORDS.items()}


def test_each_kept_explanation_s_commands_are_merged_and_shown_as_text_with_no_timings(built, examined):
    folder, _, pairs = built
    pages = _kept_pages(folder, pairs)
    examined(len(pages), "kept explanations' checks")
    assert sum(
        len(re.findall(r"^  onetrace ", (KEPT / "explain" / f"{r}.explanation.txt").read_text(encoding="utf-8"), re.M))
        for r in RECORDS
    ) > sum(len(re.findall(r'<li data-check="', p)) for p in pages.values())
    assert kept_checks_problems(pages) == []


def test_sabotage_a_kept_explanation_drawn_unmerged_is_named(built, monkeypatch, examined):
    from onetrace_console import explain
    from onetrace_console.render import render_diff

    folder, store, pairs = built
    monkeypatch.setattr(explain, "merged_checks", lambda e: list(enumerate(explain.check_lines(e))))
    pages = {
        rid: _panel(render_diff(pairs[pair], store, generated_at="2026-01-01T00:00:00+00:00", public=True))
        for rid, pair in RECORDS.items()
    }
    examined(len(pages), "kept explanations drawn unmerged")
    #: The kept explanations that name a command more than once: P5's, since the explanations were made again.
    assert sorted(p.split(":")[0] for p in kept_checks_problems(pages)) == ["2026-11-10T16-09-20.577045Z"]


def test_the_build_s_copy_of_each_kept_file_is_byte_identical_to_deploy_fly_kept(built, examined):
    """What the build keeps is the folder's own bytes: each file of each record, and its explanation
    and text, under its comparison's folder in the build's store."""
    from onetrace_console import explain

    folder, store, pairs = built
    compared = 0
    for rid, pair in RECORDS.items():
        into = explain.folder_of(store, pairs[pair].key) / explain.REPORT / "explain"
        for p in sorted((KEPT / "explain").rglob("*")):
            rel = p.relative_to(KEPT / "explain")
            if p.is_file() and rel.parts[0].startswith(rid):
                assert (into / rel).read_bytes() == p.read_bytes(), rel
                compared += 1
    examined(compared, "kept files compared")
    assert compared > len(RECORDS) * 3


# ------------------------------------------------------------------ the explanation's place on the page

#: Where each part begins on a comparison page: the short answer, the "Step by step" tab (diff's own sections, "What
#: changed between the two runs" to the line that repeats diff), the explanation beside the tabs, and the page's
#: limit line, after them.
_PLACES = {
    "short": '<section data-section="short-answer"',
    "steps": 'data-tab-panel="steps"',
    "explain": '<section data-section="explain"',
    "limit": 'data-section="limit"',
}


def order_problems(page: str, kept: bool) -> list[str]:
    """With an explanation shown (kept, or on a local console): the short answer, then the tabs with
    the explanation beside them, before the rest of the page; with none kept on a public console, the
    explanation's one line at the foot, after the page's limit line."""
    at = {k: page.find(v) for k, v in _PLACES.items()}
    if any(v < 0 for v in at.values()):
        return [f"a part is not on the page: {sorted(k for k, v in at.items() if v < 0)}"]
    want = ["short", "steps", "explain", "limit"] if kept else ["short", "steps", "limit", "explain"]
    got = sorted(at, key=at.get)
    return [] if got == want else [f"order {got}"]


def _foot(page: str) -> str:
    """The page with its explanation section moved back to the foot, where 0.3.1 drew it: the end of
    the page's own content."""
    found = re.search(r'<section data-section="explain"[^>]*>.*?</section>', page, re.S).group(0)
    rest = page.replace(found, "", 1)
    at = rest.rindex("</main>")
    return rest[:at] + found + rest[at:]


@pytest.fixture(scope="module")
def local_p1(tmp_path_factory):
    """A local console's store of the kept runs, with the four explanations kept beside their
    comparisons as a press keeps one: P1's page as the local console draws it."""
    from onetrace_console import demo_store, explain
    from onetrace_console.config import Config
    from onetrace_console.store import Store
    from tests.test_checks import _require_installed

    _require_installed()
    root = tmp_path_factory.mktemp("local-kept")
    store = Store(root / "store")
    with demo_store.allowing_examples(KEPT):
        demo_store.deliver(KEPT, store, Config(store_root=str(root), trust_file=str(KEPT / demo_store.TRUST_NAME)))
    record = explain.keep(KEPT, store)
    runs = {r.key: r.run_id for r in store.runs()}
    pairs = {(runs[c.run_a], runs[c.run_b]): c for c in store.comparisons()}
    assert len(record["kept"]) == len(RECORDS)
    return store, pairs[RECORDS["2026-11-10T16-03-48.768496Z"]]


def _local_page(store, comparison) -> str:
    from onetrace_console.render import render_diff

    return render_diff(comparison, store, generated_at="2026-01-01T00:00:00+00:00", public=False)


def test_the_explanation_is_directly_under_the_short_answer(built, local_p1, explain_installed, examined):
    """P1 kept on the public build and P1 on a local console with its explanation: right under the
    short answer. P8 43->44, none kept, public: its one line in the same place, beside the tabs, as the comparison
    page draws Explain on every pair (`compare_view.explain_aside`)."""
    folder, _, pairs = built
    p1 = _page(folder, pairs[("p1-02-baseline-set2", "p1-08-candidate-set2")])
    p8 = _page(folder, pairs[("p8-43-invoice-tolerance-5pct", "p8-44-invoice-quantity-changed")])
    local = _local_page(*local_p1)
    examined(3, "comparison pages: P1 kept, P8 43->44 none kept, the local P1")
    assert "<article data-explanation=" in local and 'data-explain="buttons"' in local
    assert {
        "public P1": order_problems(p1, True),
        "public P8 43->44": order_problems(p8, True),
        "local P1": order_problems(local, True),
    } == {"public P1": [], "public P8 43->44": [], "local P1": []}


def test_no_page_of_the_kept_build_nor_the_local_p1_shows_an_escape(built, local_p1, explain_installed, examined):
    from tests.test_no_escape_shown import pages_problems

    folder, _, _ = built
    root = folder / "store" / "pages"
    pages = {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8") for p in sorted(root.rglob("*.html"))}
    pages["local P1"] = _local_page(*local_p1)
    examined(len(pages), "pages: the kept build's, and the local P1")
    assert pages_problems(pages) == []


def test_sabotage_the_explanation_back_at_the_foot_is_named(built, local_p1, explain_installed, examined):
    folder, _, pairs = built
    p1 = _page(folder, pairs[("p1-02-baseline-set2", "p1-08-candidate-set2")])
    local = _local_page(*local_p1)
    examined(2, "pages with the section moved back to the foot")
    assert order_problems(_foot(p1), True) == ["order ['short', 'steps', 'limit', 'explain']"]
    assert order_problems(_foot(local), True) == ["order ['short', 'steps', 'limit', 'explain']"]


#: How onetrace-verify 0.6 words a model-call record in the earlier draft format: not checked.
DRAFT_RECORD = "model-call-record/0.1-draft: not implemented"


def _holds_draft_records(run, store) -> bool:
    """The run's own check names a model-call record in the draft format, which it does not check."""
    from onetrace_console.info_mark import rows_of
    from onetrace_console.pages import _envelope

    return any(DRAFT_RECORD in str(r.get("detail", "")) for r in rows_of(_envelope(run, store, required=False)))


def _draft_pairs(store, pairs) -> dict:
    runs = {r.key: r for r in store.runs()}
    return {
        pair: c
        for pair, c in pairs.items()
        if _holds_draft_records(runs[c.run_a], store) or _holds_draft_records(runs[c.run_b], store)
    }


def test_every_other_comparisons_page_says_none_is_kept(built, examined):
    """Every comparison with no kept explanation says so, but a pair whose runs hold draft model-call
    records (held below, until the kept runs are recorded again in model-call-record/1.0), or whose runs' records
    could not be checked, as P15's (recorded at build): such a page shows no verdict and no panel, as a fresh build
    draws it."""
    from onetrace_console import explain, records

    folder, store, pairs = built
    drafts = _draft_pairs(store, pairs)
    runs = {r.key: r for r in store.runs()}
    unchecked = {
        pair
        for pair, c in pairs.items()
        if records.COULDNT in (records.state(runs[c.run_a], store), records.state(runs[c.run_b], store))
    }
    assert all(p[0].startswith("pzz-") for p in unchecked), unchecked
    others = [
        c for pair, c in pairs.items() if pair not in RECORDS.values() and pair not in drafts and pair not in unchecked
    ]
    examined(len(others), "comparisons with none kept")
    assert others
    for c in others:
        assert explain.KEPT_NONE in _text(_panel(_page(folder, c))), c.key


def test_no_kept_run_holds_draft_records_now(built, examined):
    """Recorded again in console 0.8.0, no kept run holds a model-call record in the draft format, so no
    comparison reads as could not be checked for it; P10's agent pair among them."""
    folder, store, pairs = built
    examined(len(pairs), "comparisons")
    assert _draft_pairs(store, pairs) == {}
    page = _page(folder, pairs[("pz-51-agent-baseline", "pz-53-agent-amount-changed")])
    assert "couldn't be checked" not in _text(page)


# ------------------------------------------------------------------ 3. a changed byte


def _changed(path: Path) -> None:
    data = bytearray(path.read_bytes())
    i = data.index(b'"') + 1
    data[i] = ord("X") if data[i] != ord("X") else ord("Y")
    path.write_bytes(bytes(data))


def test_a_changed_byte_in_a_kept_run_stops_the_build_naming_the_file(tmp_path, examined):
    from onetrace_console.folder_load import LoadRefused, build_public

    copy = tmp_path / "kept"
    shutil.copytree(KEPT, copy)
    victim = sorted((copy / "runs").rglob("MANIFEST.json"))[0]
    _changed(victim)
    examined(1, "kept run with one byte changed")
    with pytest.raises(LoadRefused, match=re.escape(f"{victim.relative_to(copy).as_posix()} was changed")):
        build_public(tmp_path / "demo", runs_from=copy, explanations=copy)


def test_a_changed_byte_in_a_kept_record_is_refused_with_its_reason(built, tmp_path, examined):
    from onetrace_console import explain
    from onetrace_console.store import Store

    folder, _store, pairs = built
    copy = tmp_path / "kept"
    shutil.copytree(KEPT / "explain", copy / "explain")
    rid = "2026-11-10T16-13-49.428080Z"
    _changed(copy / "explain" / rid / "receipts" / "02-model.json")
    store_copy = tmp_path / "store"
    shutil.copytree(folder / "store" / "store", store_copy)
    #: The copy without what the build kept, so this keeping starts where the build's did.
    shutil.rmtree(store_copy / explain.FOLDER)
    record = explain.keep(copy, Store(store_copy))
    examined(1, "kept record with one byte changed")
    reasons = {r["file"]: r["reason"] for r in record["refused"]}
    assert reasons.get(f"explain/{rid}.explanation.json", "").startswith(explain.NOT_VERIFIED), reasons
    assert rid not in {k["record"] for k in record["kept"]} and len(record["kept"]) == len(RECORDS) - 1


# ------------------------------------------------------------------ 4. the Dockerfile's build line


def _build_line(dockerfile: str) -> str:
    """The Dockerfile's RUN that builds the demo, up to the first `&&` after it: since round fb's part 4 it first
    reads the store its argument names (`ONETRACE_DEMO_STORE`)."""
    run = re.search(
        r'^RUN (if \[ (?:-d deploy/fly/kept|"\$ONETRACE_DEMO_STORE" = captures) \].*?fi'
        r"|python -m onetrace_console demo --public --build \S+)",
        dockerfile,
        re.M | re.S,
    )
    return run.group(1).replace("\\\n", " ") if run else ""


def _argv(dockerfile: str, tmp_path: Path, with_kept: bool, store: str = "demo") -> list[str]:
    """What the build line runs, in a folder like /app with or without deploy/fly/kept: the console
    stood in for by a printer of its arguments; `store`, the build argument (the image's default, demo)."""
    app = tmp_path / ("with" if with_kept else "without")
    (app / "deploy" / "fly" / ("kept" if with_kept else "")).mkdir(parents=True, exist_ok=True)
    line = _build_line(dockerfile).replace("python -m onetrace_console", "printf '%s\\n'")
    env = {**os.environ, "ONETRACE_DEMO_STORE": store}
    done = subprocess.run(["sh", "-c", line], cwd=app, capture_output=True, text=True, timeout=30, env=env)
    assert done.returncode == 0, done.stderr
    return done.stdout.split()


AS_BEFORE = ["demo", "--public", "--build", "/srv/onetrace-demo"]
#: With the kept inputs, the public site's links too (`site_links`): the build they go into is the kept one.
WITH_KEPT = AS_BEFORE + [
    "--runs-from",
    "/app/deploy/fly/kept",
    "--explanations",
    "/app/deploy/fly/kept",
    "--site-links",
    "/app/deploy/fly/site_links.txt",
]
needs_sh = pytest.mark.skipif(
    os.name == "nt" or shutil.which("sh") is None,
    reason="the image's build line is a POSIX shell's; this host has none",
)


@needs_sh
def test_the_build_line_takes_the_kept_inputs_where_they_are_and_builds_as_before_where_not(tmp_path, examined):
    dockerfile = (REPO / "deploy" / "fly" / "Dockerfile").read_text(encoding="utf-8")
    examined(2, "build lines run")
    assert _argv(dockerfile, tmp_path, with_kept=True) == WITH_KEPT
    assert _argv(dockerfile, tmp_path, with_kept=False) == AS_BEFORE
    #: The capture store's app (round fb, part 4): its own runs, never the kept ones.
    assert _argv(dockerfile, tmp_path, with_kept=True, store="captures") == AS_BEFORE + ["--captures"]
    assert "COPY deploy/fly/ ./deploy/fly/" in dockerfile


@needs_sh
def test_sabotage_a_build_line_without_the_kept_inputs_is_named(tmp_path, examined):
    before = (
        "RUN python -m onetrace_console demo --public --build /srv/onetrace-demo \\\n    && chown -R root:root /app\n"
    )
    examined(1, "planted build line")
    assert _argv(before, tmp_path, with_kept=True) != WITH_KEPT
