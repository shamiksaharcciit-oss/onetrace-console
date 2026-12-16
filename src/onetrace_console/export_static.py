"""`onetrace-console export-static`: the pages the local console serves for the listed runs, as
static files.

HOW IT RENDERS: AS THE CONSOLE DOES
-----------------------------------
A scratch data folder is made holding only the listed runs: their records, every stored object
(an object no listed run names is never drawn), and the comparisons whose two runs are both
listed. It is rendered by the console's own start-up render (`serve._render_startup_pages`) in
local mode, and each page is filled by the console's own `frame.fill`, exactly as `do_GET` serves
it: no session, so the footer reads "Local mode". The stylesheet is the one `/static/console.css`
serves, the fonts are the shipped files, and each run's `record.tar` is the delivery byte for
byte (`ingest.bundle`). Which key may decide is the source console's, read from the source store
and carried into the scratch store without its private key (`decisions.carry_trust`), so a run's
decision reads on its page as it is served. The scratch folder is removed afterwards.

WHAT CHANGES, AND NOTHING ELSE
------------------------------
- **The link rewrite:** every link, source and stylesheet URL written from the site's root
  (`/`, `/executions-all.html`, `/static/console.css`, `/runs/<key>/record.tar`, the fonts in the
  stylesheet) becomes relative to the file that holds it; `/` is the Overview, `home.html`.
- **The banner,** the first thing in every page's `<main>`: the page is a static copy. One fixed text on every
  export, whichever runs it holds, so it counts nothing and says nothing of how they are signed or anchored.
- **A comparison's explanation panel** is drawn as its place only, as a public console draws it:
  a file can press nothing, so it carries no button and no script, and no explanation.
- **The index's search box, "Other runs with the same inputs" and the benchmark mark's press** are
  left out (`without_run_tools`): a file has no console to ask. A marked run keeps its mark.
- **A sealed page is sealed again** after both, so the check it prints for its reader still says
  "matches" on the exported copy. Its fingerprint is therefore not the served page's, and
  `SEALS.txt` relates the two: for each sealed page, one line -- the page,
  the fingerprint the console serves it with, and the exported copy's.

Routes that write, sign in or ingest are left out by construction: only pages, the stylesheet,
the fonts and the records are written, and no served page carries a form. A comparison's
explanation panel is drawn as its place only, with no button and no script (`explain.no_presses`):
a file can press nothing.

THE CHECKS IT RUNS ON ITS OWN OUTPUT
------------------------------------
Before it returns, the export is scanned for project ids (the pattern below) and for requests to
another host. Either found, and the output folder it made is removed and the export refused. The
fence scan takes its terms from a file named on the command line; the real terms never come to
this machine, so here it runs only on a planted test term, in the tests.
"""

from __future__ import annotations

import hashlib
import posixpath
import re
import shutil
import tempfile
from pathlib import Path

#: The banner on every exported page. An export holds whichever stored runs were named, a reader's own among them, so
#: the text must hold for any: no count, and no claim on whose the runs are or how they are signed or anchored.
BANNER = (
    "A static copy of pages from onetrace-console. You can browse it, but nothing on it changes any run or record. "
    "Install onetrace to record your own runs."
)
#: Drawn with the skin's tokens, so the stylesheet the console serves is not changed for it.
_BANNER_HTML = (
    '<p data-export="banner" style="margin:0;padding:10px 36px;'
    "background:var(--cc-bg);color:var(--cc-ink);border-bottom:1px solid var(--line);"
    f'font-size:var(--fs-body)">{BANNER}</p>'
)

#: Four forms of a project id, and the other forms the project's own ids take. One more form, a
#: pair of words, is kept beside the tools and not shipped (`tools/internal_id_words.txt`).
#: `tests/test_no_internal_ids.py` holds the rendered pages to both.
INTERNAL_ID = re.compile(
    r"R-20"  # a decision id
    r"|\b29[a-z]{2}\b"  # a decision's short form
    r"|WO-"  # a work-order id
    r"|Addendum"
    r"|\bC0\d\d\b"  # a memo number
    #: Two parts, so this source names no record of that kind itself.
    r"|Bench"
    r" Record"
)

_ROOTED = re.compile(r'\b(href|src)="(/(?!/)[^"]*)"')
_CSS_ROOTED = re.compile(r"url\((/(?!/)[^)]*)\)")
#: The opening of a page's `<main>`: the console's bare, the viewer's with its class and view.
_MAIN = re.compile(r"<main(?:\s[^>]*)?>")
_SLOT = re.compile(r"(<!--fingerprint-->)[0-9a-f]{64}(<!--/fingerprint-->)")
#: `drift`: the drift reports, each copied where every run it covers is listed; `x`, the
#: explanations (`explain.FOLDER`): never copied, and the panel drawn as its place only
#: (`explain.no_presses`).
#: `references`, `verdicts`, `profiles`: what onetrace's reference, verdict and profile wrote
#: (`verdicts`), each copied where every run it covers is listed.
_STORE_PARTS = {
    "objects",
    #: Each pipeline's noise fields (`noise`), copied where a listed run is of that pipeline: an export's comparisons
    #: set them aside as the console's do. The noise page itself is a console's, and its links are taken out.
    "noise",
    "runs",
    "comparisons",
    "drift",
    "x",
    "beside",
    "benchmarks",
    "references",
    "verdicts",
    "profiles",
    #: The cross-service link's pair checks (`service_link.keep_linked_checks`), kept for every linked pair a console
    #: holds: copied where both runs of the pair are listed, as a comparison is.
    "linked_checks",
    #: The checks a listed run held before it was checked again (`check_again`), copied for the listed runs.
    "checks-earlier",
}
_FINGERPRINT = re.compile(r"<!--fingerprint-->([0-9a-f]{64})<!--/fingerprint-->")
SEALS = "SEALS.txt"
_SEALS_HEAD = (
    "# Each sealed page of this export: its path, the fingerprint the console serves it "
    "with, and the fingerprint of this copy -- its links made relative, the export's banner "
    "added, and sealed again, so the check the page prints matches this copy.\n"
    "# page  served  exported\n"
)


class ExportError(RuntimeError):
    """The export cannot be made as asked. Nothing is left half-written."""


def shown(html: str) -> str:
    """A page as a reader sees it, text and attributes: less `<style>`, `<script>` and comments."""
    html = re.sub(r"<(style|script)\b.*?</\1>", " ", html, flags=re.S)
    return re.sub(r"<!--.*?-->", " ", html, flags=re.S)


def _relative(target: str, holder: str) -> str:
    """`target`, a path from the site's root, as a link from the file `holder`."""
    path = "home.html" if target == "/" else target.lstrip("/")
    return posixpath.relpath(path, posixpath.dirname(holder) or ".")


#: The export's own copy of the verifier's errors page, which an incident page's fix lines link to:
#: the published page is on another host, so the export carries the page the pinned SDK generates.
ERRORS_FILE = "errors.html"


def errors_page() -> bytes:
    """The errors page as the installed onetrace generates it (`onetrace.errors.render_page`, the
    page `python -m onetrace._errors_page` prints), each section under its code's id, its words
    escaped and kept as written."""
    from html import escape

    import onetrace
    from onetrace.errors import render_page

    from onetrace_console.frame import STYLESHEET

    head, *sections = re.split(r"(?m)^## ", render_page())
    parts = [f"<pre>{escape(head.strip())}</pre>"]
    for section in sections:
        code, _, body = section.partition("\n")
        parts.append(
            f'<section id="{escape(code.strip(), quote=True)}"><h2>{escape(code.strip())}</h2>'
            f"<pre>{escape(body.strip())}</pre></section>"
        )
    version = escape(getattr(onetrace, "__version__", ""))
    return (
        '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
        f'<title>onetrace errors</title>\n<link rel="stylesheet" href="{STYLESHEET}">\n</head>\n'
        f'<body><main><p class="note">The errors page as onetrace {version} generates it, kept with '
        "this export so its links stay in it.</p>" + "".join(parts) + "</main></body>\n</html>\n"
    ).encode("utf-8")


_RUN_SEARCH = re.compile(r'<section data-section="(?:runs-search|run-search)"[^>]*>.*?</section>', re.S)
_SAME_INPUTS = re.compile(r'<p data-what-changed="same-inputs">.*?</p>', re.S)
_BENCHMARK = re.compile(r'<section data-section="benchmark".*?</section>', re.S)
_MARK_CONTROL = re.compile(
    r"<p>(?:<label hidden data-benchmark-note>.*?</label> )?"
    r'<button class="btn-secondary"(?: data-busy="[^"]*")? type="button" hidden data-benchmark-post=.*?</p>',
    re.S,
)
_EXPECTATIONS_AFTER = re.compile(r'<section data-section="expectations-after".*?</section>', re.S)
_EXPECTATIONS_CONTROL = re.compile(r"<p><label hidden data-expectations-after-field>.*?</p>", re.S)
_TOKENIZER_PICK = re.compile(r"<div data-tokenizer-pick>.*?</div>", re.S)


#: A local console's pipeline picker (console 0.6.1 item 4): it posts to the console, so a file has none; with the fold
#: that holds it under the pipeline's full record (`pipeline_pages.FOLDED`), so no empty fold is left.
_LOCAL_PICKER = re.compile(
    r'(?:<details class="record-part" data-part="local-compare"><summary>[^<]*</summary>'
    r'<section id="local-compare" data-section="local-compare"[^>]*>.*?</section></details>'
    r'|<section id="local-compare" data-section="local-compare"[^>]*>.*?</section>)\n?',
    re.S,
)
#: Investigate's way to another pair: the Runs page's picker, which a file has none of.
_ANOTHER_PAIR = re.compile(r'<p data-investigate="another">.*?</p>', re.S)
#: A comparison page's requests: Swap's ask for the reverse comparison, the checks' "Run on this page", and the runs
#: with near inputs and near outputs (a local console's feature). A held reverse comparison's Swap is a link, and stays.
_SWAP_ASK = re.compile(r'<form method="post" action="/compare" data-swap="ask"[^>]*>.*?</form>', re.S)
_RUN_HERE = re.compile(r' ?<form method="post" action="/compare/check" class="run-here"[^>]*>.*?</form>', re.S)
#: A pipeline's noise page is drawn as asked, by a console: the pipeline page's link to it and a comparison's "See the
#: list" are taken out of a file, the fields the comparison names kept.
#: A field's link to the runs with the same value there (`field_values`), drawn as asked by a console: a file keeps the
#: path, unlinked.
_FIELD_LINKS = re.compile(r'<a href="\.\./runs/[0-9a-f]{64}/same-value\?[^"]*" data-field-link>(.*?)</a>', re.S)
#: A step page's fold of links to the runs with the same value at each of an output's paths: drawn as asked by a
#: console, so a file has none.
_SAME_VALUE_FOLD = re.compile(r'<details data-fields="same-value">.*?</details>', re.S)
#: The trail's step 4, Decide (`trail`, `decisions`): its page is drawn as asked by a console, so a file keeps the
#: step's words, unlinked.
_DECIDE_LINK = re.compile(r'<a href="decide">([^<]*)</a>')
_NOISE_LINKS = re.compile(
    r' · <a href="pipelines/p[0-9]+/(?:noise|fields)" data-link="(?:noise|fields)">[^<]*</a>| <a href="\.\./pipelines/p[0-9]+/noise" data-noise="list">[^<]*</a>'
)
_NEAR_RUNS = re.compile(r'<section class="near-runs" data-section="near-(?:runs|outputs)"[^>]*>.*?</section>', re.S)


_NOISE_TAB = re.compile(r'<a href="[^"]*" data-pipeline-tab="Noise fields"(?: aria-current="page")?>Noise fields</a>')


def _top_bar(page: str) -> str:
    from onetrace_console.jump_to import SCRIPT, overlay

    m = re.search(
        r'<div class="top" data-frame="top">(?:<p class="record-pills" data-frame="pills">.*?</p>)?'
        r'<div data-frame="keys">.*?</div>' + re.escape(SCRIPT) + "</div>",
        page,
        flags=re.S,
    )
    if m is None:
        return page
    return (page[: m.start()] + page[m.end() :]).replace(overlay(), "", 1)


_CHECK_AGAIN = re.compile(r'<form method="post" action="/check-again" data-section="check-again">.*?</form>', re.S)


def without_run_tools(page: str) -> str:
    """A page less what only a console can answer: the index's search box, "Other runs with the
    same inputs" (which opens it), the benchmark mark's press -- a marked run keeps its mark,
    read-only; an unmarked run's page loses the empty section -- the expectations file's press, alike,
    a model step's tokenizer picker, the pipeline page's picker, Investigate's way to another pair, and a comparison's
    requests: Swap's ask (a held reverse comparison's link stays), Run on this page, and the runs with near inputs."""
    from onetrace_console.benchmark_script import BENCHMARK_SCRIPT
    from onetrace_console.compare_row import as_links
    from onetrace_console.more_of import as_folds

    page = as_folds(as_links(page))
    page = _ANOTHER_PAIR.sub("", _LOCAL_PICKER.sub("", _SAME_INPUTS.sub("", _RUN_SEARCH.sub("", page))))
    #: A run's sealed page's top bar goes, pills, Copy link, the keys' button and sheet, and Jump to, as an export's
    #: unsealed pages are drawn without it (`frame.fill`, keys=False): a file has no top bar.
    page = _top_bar(page)
    page = _NOISE_LINKS.sub("", _NEAR_RUNS.sub("", _RUN_HERE.sub("", _SWAP_ASK.sub("", page))))
    page = _SAME_VALUE_FOLD.sub("", _FIELD_LINKS.sub(r"\1", page))
    page = _DECIDE_LINK.sub(r"\1", page)
    #: A run checked again asks a console: the press goes, the checks listed stay, read-only (`check_again`).
    page = _CHECK_AGAIN.sub("", page)
    #: A pipeline's Noise fields tab opens a page a console draws as asked (`pipeline_pages.tabs`).
    page = _NOISE_TAB.sub("", page)

    def mark(m) -> str:
        sec = m.group(0)
        if "data-benchmark-mark" not in sec:
            return ""
        return _MARK_CONTROL.sub("", sec.replace(BENCHMARK_SCRIPT, ""))

    def expectations(m) -> str:
        #: A run checked against a file keeps what was kept, read-only; one never checked loses the
        #: section with its press.
        from onetrace_console.expectations_script import EXPECTATIONS_SCRIPT

        sec = m.group(0)
        if 'data-expectations-after="rows"' not in sec:
            return ""
        return _EXPECTATIONS_CONTROL.sub("", sec.replace(EXPECTATIONS_SCRIPT, ""))

    #: A model step's tokenizer picker: a local console's press, gone from an export; and with the presses gone, the
    #: busy state's script (`busy_script`).
    from onetrace_console.busy_script import unless_needed

    return unless_needed(_TOKENIZER_PICK.sub("", _EXPECTATIONS_AFTER.sub(expectations, _BENCHMARK.sub(mark, page))))


def _page(served: bytes, rel: str) -> bytes:
    """A served page as exported: links relative, the banner, and sealed again if it was sealed.
    A link to the published errors page goes to the export's own copy of it, at the same section."""
    from onetrace_console.incident_pages import ERRORS_PAGE

    page = without_run_tools(served.decode("utf-8"))
    page = page.replace(f'href="{ERRORS_PAGE}#', f'href="/{ERRORS_FILE}#')
    page = _ROOTED.sub(lambda m: f'{m.group(1)}="{_relative(m.group(2), rel)}"', page)
    opened = _MAIN.findall(page)
    if len(opened) != 1:
        raise ExportError(f"{rel}: a page must open exactly one <main> to carry the banner")
    page = _MAIN.sub(lambda m: m.group(0) + _BANNER_HTML, page, count=1)
    #: An export's pages are not to be indexed either, wherever they are put (`search_engines`).
    from onetrace_console.search_engines import with_noindex

    page = with_noindex(page)
    if _SLOT.search(page):
        from onetrace_console.viewer.fingerprint import seal
        from onetrace_console.viewer.slot import ZEROS

        page = seal(_SLOT.sub(lambda m: m.group(1) + ZEROS + m.group(2), page))
    return page.encode("utf-8")


#: The Runs page as exported: every run on one page, its filters shown disabled (`runs_page`).
RUNS_FILE = "runs.html"


def _runs_page(work: Path, store=None) -> bytes:
    """The Runs page drawn from the index the export's own render wrote, every run on one page, filled as a local
    console serves it, its sidebar's link to itself made the file's."""
    from onetrace_console import run_index, runs_page
    from onetrace_console.frame import fill

    html = runs_page.page(run_index.read(work), {}, public=False, exported=True)
    served = fill(html.encode("utf-8"), "runs", onedoor=False, user=None, keys=False, store=store)
    return served.replace(b'href="/runs"', b'href="/runs.html"')


def _scratch(source: Path, keys: list[str], into: Path):
    """A data folder holding only the listed runs, and the comparisons between them."""
    from onetrace_console.store import Store

    store_dir = source / "store"
    if not store_dir.is_dir():
        raise ExportError(f"no store at {store_dir}")
    #: What Decide and Flag keep in the store beside the runs: the decision records, a folder per run
    #: (`decisions.FOLDER`), copied for the listed runs only, so each goes with its run as a fetched record carries it;
    #: the key they are signed with (`decisions.KEY_FILE`), never copied: which key may decide is read from the source
    #: store, as the console serving it reads it, and carried into the scratch store (`decisions.carry_trust`) as its
    #: kind, label and id only, so a run's page reads its decision as that console does; Decide's own scratch folder
    #: (`decisions.MAKING`), never
    #: copied; and the follow-ups (`follow_up.FOLDER`), a console's record kept apart from the run, which never travels
    #: with it, so the export's Follow-ups page lists no flag.
    from onetrace_console import decisions, expectations_after, follow_up, token_upload
    from onetrace_console.store import Store as _Store

    #: And three a console keeps beside its runs: a moved run's old key (`Store.MOVED`), the redirect from its old
    #: addresses, which a static export has no server for, never copied; the tokenizers picked on a model step's page
    #: (`token_upload.FOLDER`), copied whole into the folder the export draws from, so a listed run's tokens read as
    #: served (only pages are exported, never a tokenizer's files); and a run's check against a file named after it ran
    #: (`expectations_after.FOLDER`), copied for the listed runs only.
    known = _STORE_PARTS | {
        decisions.FOLDER,
        decisions.KEY_FILE,
        decisions.MAKING,
        follow_up.FOLDER,
        _Store.MOVED,
        token_upload.FOLDER,
        expectations_after.FOLDER,
    }
    other = sorted(p.name for p in store_dir.iterdir() if p.name not in known)
    if other:
        raise ExportError(f"the store holds what this export does not know how to filter: {other}")
    source_store = Store(store_dir)
    for key in keys:
        if source_store.get_run(key) is None:
            raise ExportError(f"no stored run {key}")
    shutil.copytree(store_dir / "objects", into / "store" / "objects")
    (into / "store" / "runs").mkdir(parents=True)
    for key in keys:
        shutil.copy2(store_dir / "runs" / f"{key}.json", into / "store" / "runs" / f"{key}.json")
        #: What was kept beside a listed run (`beside`): its objects are in `objects/` already.
        kept = store_dir / "beside" / f"{key}.json"
        if kept.is_file():
            (into / "store" / "beside").mkdir(exist_ok=True)
            shutil.copy2(kept, into / "store" / "beside" / kept.name)
        #: A listed run's benchmark mark (`benchmarks`), shown read-only in the export.
        mark = store_dir / "benchmarks" / f"{key}.json"
        if mark.is_file():
            (into / "store" / "benchmarks").mkdir(exist_ok=True)
            shutil.copy2(mark, into / "store" / "benchmarks" / mark.name)
        #: A listed run's decision records, which its record.tar carries as `decisions/<n>.json` (`ingest.bundle`).
        made = store_dir / decisions.FOLDER / key
        if made.is_dir():
            shutil.copytree(made, into / "store" / decisions.FOLDER / key)
        #: A listed run's check against expectations declared after it ran.
        after = store_dir / expectations_after.FOLDER / f"{key}.json"
        if after.is_file():
            (into / "store" / expectations_after.FOLDER).mkdir(exist_ok=True)
            shutil.copy2(after, into / "store" / expectations_after.FOLDER / after.name)
        #: A listed run's earlier checks, kept when it was checked again (`check_again`).
        earlier_checks = store_dir / "checks-earlier" / f"{key}.json"
        if earlier_checks.is_file():
            (into / "store" / "checks-earlier").mkdir(exist_ok=True)
            shutil.copy2(earlier_checks, into / "store" / "checks-earlier" / earlier_checks.name)
    if (store_dir / token_upload.FOLDER).is_dir():
        shutil.copytree(store_dir / token_upload.FOLDER, into / "store" / token_upload.FOLDER, symlinks=False)
    listed = set(keys)
    digests = {source_store.get_run(k).declared_digest for k in keys}  # type: ignore[union-attr]  # each is held, above
    for p in sorted((store_dir / "noise").glob("*.json")) if (store_dir / "noise").is_dir() else ():
        if p.stem in digests:
            (into / "store" / "noise").mkdir(exist_ok=True)
            shutil.copy2(p, into / "store" / "noise" / p.name)
    for comparison in source_store.comparisons():
        if comparison.run_a in listed and comparison.run_b in listed:
            target = into / "store" / "comparisons"
            target.mkdir(exist_ok=True)
            shutil.copy2(store_dir / "comparisons" / f"{comparison.key}.json", target / f"{comparison.key}.json")
    #: The drift reports this console holds over listed runs only: a page reads the report this
    #: console made, rather than one the export would make again.
    for p in sorted((store_dir / "drift").glob("*.json")) if (store_dir / "drift").is_dir() else ():
        record = source_store.get_drift(p.stem)
        if record is not None and set(record.get("runs") or ()) <= listed and record.get("runs"):
            target = into / "store" / "drift"
            target.mkdir(exist_ok=True)
            shutil.copy2(p, target / p.name)
    #: The references and profiles over listed runs only, and the verdicts of listed runs against them.
    copied = set()
    for kind in ("references", "profiles", "verdicts"):
        for p in sorted((store_dir / kind).glob("*.json")) if (store_dir / kind).is_dir() else ():
            record = source_store.get_kept(kind, p.stem)
            if record is None:
                continue
            covers = set(record.get("runs") or ()) if kind != "verdicts" else {record.get("run")}
            if not covers or not covers <= listed:
                continue
            if kind == "verdicts" and record.get("reference_key") not in copied:
                continue
            target = into / "store" / kind
            target.mkdir(exist_ok=True)
            shutil.copy2(p, target / p.name)
            copied.add(p.stem)
    #: A linked pair's check, quoted on both its runs' pages: where both are listed.
    linked = store_dir / "linked_checks"
    for p in sorted(linked.glob("*.json")) if linked.is_dir() else ():
        record = source_store.get_kept("linked_checks", p.stem)
        if record is not None and {record.get("caller"), record.get("callee")} <= listed:
            target = into / "store" / "linked_checks"
            target.mkdir(exist_ok=True)
            shutil.copy2(p, target / p.name)
    scratch = Store(into / "store")
    #: The scratch folder is not the demo's own build and holds no key file, so its own reading would trust no key:
    #: it takes the source console's, settled here from the source store (its own key, or the demo key on the demo's
    #: own build, or none).
    decisions.carry_trust(scratch, decisions.signing_key(source_store))
    return scratch


def export(source: Path, keys: list[str], out: Path) -> dict[str, str]:
    """Export the listed runs' pages from the console data folder `source` into the new folder
    `out`. Returns {path in `out`: sha256} for every file written."""
    from onetrace_console.config import Config
    from onetrace_console.frame import STYLESHEET, fill, stylesheet
    from onetrace_console.ingest import bundle
    from onetrace_console.serve import PAGES_DIRNAME, STATIC_FILES, _local_config, _render_startup_pages

    source, out = Path(source), Path(out)
    if not keys:
        raise ExportError("no runs named")
    for key in keys:
        if not re.fullmatch(r"[0-9a-f]{64}", key):
            raise ExportError(f"not a run key: {key!r}")
    if len(set(keys)) != len(keys):
        raise ExportError("a run is named twice")
    if out.exists():
        raise ExportError(f"{out} already exists; the export writes only into a new folder")
    work = Path(tempfile.mkdtemp(prefix="export-static-"))
    made = False
    try:
        store = _scratch(source, keys, work)
        from onetrace_console.explain import no_presses

        with no_presses():
            #: The stored checks as they are: the source console's own, with its trust file (never checked again here,
            #: with none, which read every signed run as signed by a key not trusted).
            #: And no fetch: neighbours by input's default never starts for a copy (`fetch=False`).
            _render_startup_pages(store, work, _local_config(Config()), recheck=False, fetch=False)
        #: One reading for every page's fill: the sidebar's counts are derived once (`frame.counts`), not per page.
        with store.reading():
            files: dict[str, bytes] = {}
            seals: list[str] = []
            pages = work / PAGES_DIRNAME
            for path in sorted(pages.rglob("*")):
                if not path.is_file():
                    continue
                rel = path.relative_to(pages).as_posix()
                from onetrace_console import memory_flags

                if rel.startswith(memory_flags.FOLDER + "/") and rel.endswith(".json"):
                    #: A run's memory-flags file, the Memory tab's download: data, not a page, copied as drawn.
                    files[rel] = path.read_bytes()
                    continue
                #: Local mode serves every rendered page (`do_GET`, with no role enforced), so each
                #: is exported as served.
                #: With the export's own store, so the sidebar's counts are its runs' (`frame.counts`), as served.
                served = fill(path.read_bytes(), rel, onedoor=False, user=None, keys=False, store=store)
                if rel.startswith("bisect-") and rel.endswith(".html"):
                    #: The first-run-to-leave page's window form asks a console; an export has none.
                    from onetrace_console.bisect_page import exported

                    served = exported(served.decode("utf-8")).encode("utf-8")
                #: The Runs page is drawn as asked by a console: the export writes it once, unfiltered, as runs.html.
                served = served.replace(b'href="/runs"', b'href="/runs.html"')
                #: Compare asks a console too: shown disabled, and no script that reads the session's token.
                from onetrace_console.compare_script import exported as compare_exported

                served = compare_exported(served.decode("utf-8")).encode("utf-8")
                files[rel] = _page(served, rel)
                was = _FINGERPRINT.search(served.decode("utf-8"))
                if was:
                    now = _FINGERPRINT.search(files[rel].decode("utf-8")).group(1)  # type: ignore[union-attr]  # the page keeps the fingerprint it was served with
                    seals.append(f"{rel}  {was.group(1)}  {now}\n")
            files[RUNS_FILE] = _page(_runs_page(work, store), RUNS_FILE)
            #: The menu's Settings item: an export is files, so its page says none is offered (`settings_page`).
            from onetrace_console import settings_page

            settings_rel = settings_page.PATH.lstrip("/")
            settings_served = fill(
                settings_page.render(None, export=True).encode("utf-8"),
                settings_rel,
                onedoor=False,
                user=None,
                keys=False,
                store=store,
            )
            files[settings_rel] = _page(settings_served.replace(b'href="/runs"', b'href="/runs.html"'), settings_rel)
            #: The menu's Follow-ups item: drawn as asked by a console, so the export writes it once, from its own store.
            from onetrace_console import followups_page

            followups_served = fill(
                followups_page.render(store).encode("utf-8"),
                followups_page.PAGE,
                onedoor=False,
                user=None,
                keys=False,
                store=store,
            )
            files[followups_page.PAGE] = _page(
                followups_served.replace(b'href="/runs"', b'href="/runs.html"'), followups_page.PAGE
            )
        if any(f"{ERRORS_FILE}#".encode() in data for data in files.values()):
            files[ERRORS_FILE] = _page(errors_page(), ERRORS_FILE)
        css = STYLESHEET.lstrip("/")
        files[css] = _CSS_ROOTED.sub(
            lambda m: f"url({_relative(m.group(1), css)})", stylesheet().decode("utf-8")
        ).encode("utf-8")
        for url, shipped in STATIC_FILES.items():
            files[url.lstrip("/")] = shipped.read_bytes()
        for key in keys:
            files[f"runs/{key}/record.tar"] = bundle(store.get_run(key), store)
        files[SEALS] = (_SEALS_HEAD + "".join(seals)).encode("utf-8")
        out.mkdir(parents=True)
        made = True
        for rel, data in files.items():
            (out / rel).parent.mkdir(parents=True, exist_ok=True)
            (out / rel).write_bytes(data)
        found = internal_ids(out) + external_requests(out)
        if found:
            raise ExportError(f"{len(found)} findings in the export:\n" + "\n".join(found[:20]))
        return {rel: hashlib.sha256(data).hexdigest() for rel, data in sorted(files.items())}
    except BaseException:
        if made:
            shutil.rmtree(out)
        raise
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _texts(folder: Path, suffixes: tuple[str, ...]):
    for path in sorted(Path(folder).rglob("*")):
        if path.is_file() and path.suffix in suffixes:
            yield path.relative_to(folder).as_posix(), path.read_text(encoding="utf-8")


def internal_ids(folder: Path) -> list[str]:
    """The project-id scan over every exported page and stylesheet, as a reader sees them."""
    return [
        f"{rel}: …{shown(text)[max(0, m.start() - 50) : m.end() + 30]}…"
        for rel, text in _texts(folder, (".html", ".css"))
        for m in INTERNAL_ID.finditer(shown(text))
    ]


_REQUEST = re.compile(
    r'\b(?:href|src|action|poster|data)\s*=\s*"([^"]*)"'
    r"|\bsrcset\s*=\s*\"([^\"]*)\""
    r"|url\(\s*['\"]?([^)'\"]*)"
    r"|@import\s+['\"]([^'\"]*)"
)
#: A URL that names a host or a scheme: a request away from the exported folder.
_AWAY = re.compile(r"^\s*(?://|[a-zA-Z][a-zA-Z0-9+.-]*:)")


def external_requests(folder: Path) -> list[str]:
    """Every link, source, stylesheet URL or import in an exported page or stylesheet that names
    another host or a scheme -- none may (item 10: no fonts or scripts from other hosts)."""
    hits = []
    for rel, text in _texts(folder, (".html", ".css")):
        for m in _REQUEST.finditer(text):
            values = (
                [u.strip().split(" ")[0] for u in m.group(2).split(",")]
                if m.group(2)
                else [m.group(1) or m.group(3) or m.group(4) or ""]
            )
            hits += [f"{rel}: {v}" for v in values if _AWAY.match(v)]
    return hits


def fence_hits(folder: Path, terms_file: Path) -> list[str]:
    """The fence scan's mechanism: each term in `terms_file` (one a line; `#` lines and blank lines
    are not terms), case-insensitive, in every exported file's bytes -- a record's tar included.
    Returns `<file>: term <n>`, never the term itself, so a report can carry the count."""
    terms = [
        t.strip().lower()
        for t in Path(terms_file).read_text(encoding="utf-8").splitlines()
        if t.strip() and not t.lstrip().startswith("#")
    ]
    if not terms:
        raise ExportError(f"{terms_file} holds no terms")
    hits = []
    for path in sorted(Path(folder).rglob("*")):
        if path.is_file():
            text = path.read_bytes().decode("utf-8", errors="replace").lower()
            rel = path.relative_to(folder).as_posix()
            hits += [f"{rel}: term {n}" for n, term in enumerate(terms, 1) if term in text]
    return hits
