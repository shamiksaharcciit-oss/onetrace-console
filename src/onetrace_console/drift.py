"""A pipeline's drift page: `onetrace drift` over the pipeline's stored runs, read as it reports.

The console runs the SDK's own command, `python -m onetrace drift RUN_1 ... RUN_n --against first`
(or `previous`) `--durations --out OUT`, over the pipeline's runs in the order this console
received them (`overview.pipelines`), and keeps what it wrote: `drift.json`
(`onetrace-drift/0.1`), `drift.txt` and its exit. The page shows one line per run with its verdict
against the run it was compared with, then one row per node with each comparison's verdict, as the
report gives them. The console computes no verdict of its own, and timing never colours one: the
command's own `slower:` lines are listed apart, under their own heading.

The runs are laid out as `run-1`, `run-2`, ... in a scratch folder the command runs in, so the
verifier's words name `run-4`, never a folder of this machine.

A drift report is kept under the store's `drift/`, keyed by the mode, the runs' bundle digests in
order and the SDK's build: the same runs read the same report, and a run added makes a new one.
A public console never runs the command; it reads what its build kept (`ensure_all`).

The page names the command and its exit, not when it ran: the record keeps `ran_at`, and two
consoles drawing the same runs with the same SDK draw the same page.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from onetrace_console import run_href
from onetrace_console.store import Store, StoreError

DRIFT_FORMAT = "onetrace-console/drift/0.1"
#: What the pipeline's noise marks make of each pair the report compares, kept beside the report (`noise_record`).
NOISE_FORMAT = "onetrace-console/drift-noise/0.1"
REPORT_FORMAT = "onetrace-drift/0.1"
AGAINST = ("first", "previous")
#: How each mode is said, as the command's own text report says it.
HOW = {"first": "each compared with the first", "previous": "each compared with the one before it"}
TIMEOUT = 300

#: The page's words.
NO_REPORT = "This console holds no drift report of these runs."
ONE_RUN = "One run: nothing to compare it with."
SLOWER_HEAD = "Slower than the run it was compared with"
TIMING_NOTE = "Timing is shown apart from the verdicts and never changes one."
NULL_CELL = "-"
#: A run's line where the pipeline marks noise and setting it aside changes the report's answer (screen 23).
NOISE_SAME = "Same, noise aside"
NOISE_AT = "Diverged at {step}, noise aside"
#: The space each cell of the runs table but a row's last keeps after its text, so the longest run
#: name never meets the next column.
GAP = ' style="padding-right:18px"'


def page_href(label: str, against: str = "first") -> str:
    """A pipeline's drift page, against the first run or each run's previous."""
    return f"drift-{label.lower()}.html" if against == "first" else f"drift-{label.lower()}-previous.html"


def _public() -> bool:
    from onetrace_console.frame import rendering_public

    return rendering_public()


def drift_key(store: Store, runs, against: str) -> str:
    from onetrace_console.compare import sdk_build_digest, sdk_distribution_version
    from onetrace_console.ingest import bundle
    from onetrace_console.store import digest

    parts = [against, *(digest(bundle(r, store)) for r in runs), sdk_distribution_version(), sdk_build_digest()]
    return hashlib.sha256(json.dumps(parts).encode("utf-8")).hexdigest()


def shown_command(n: int, against: str) -> str:
    runs = " ".join(f"RUN_{i}" for i in range(1, n + 1))
    return f"python -m onetrace drift {runs} --against {against} --durations --out OUT"


def run_drift(store: Store, runs, against: str, *, timeout: int = TIMEOUT) -> dict:
    """Run the command over `runs`, in that order, and keep what it wrote. Never a verdict of
    the console's own: a command that timed out is said as that."""
    from onetrace_console.checks import materialise
    from onetrace_console.child import utf8_env
    from onetrace_console.compare import sdk_build_digest, sdk_version

    key = drift_key(store, runs, against)
    record = {
        "format": DRIFT_FORMAT,
        "key": key,
        "against": against,
        "runs": [r.key for r in runs],
        "sdk_version": sdk_version(),
        "sdk_build_digest": sdk_build_digest(),
        "ran_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "command": shown_command(len(runs), against),
        "exit": "",
        "note": "",
        "report_key": "",
        "text_key": "",
        "stderr_key": "",
    }
    with tempfile.TemporaryDirectory(prefix="onetrace-drift-") as tmp:
        root = Path(tmp)
        names = [f"run-{i}" for i in range(1, len(runs) + 1)]
        for run, name in zip(runs, names):
            materialise(run, store, root / name)
        command = [
            sys.executable,
            "-m",
            "onetrace",
            "drift",
            *names,
            "--against",
            against,
            "--durations",
            "--quiet",
            "--out",
            "out",
        ]
        try:
            proc = subprocess.run(command, cwd=root, capture_output=True, timeout=timeout, env=utf8_env())
        except subprocess.TimeoutExpired:
            record["note"] = f"timed out after {timeout}s"
        else:
            record["exit"] = str(proc.returncode)
            record["stderr_key"] = store.put(proc.stderr)
            for name, field in (("drift.json", "report_key"), ("drift.txt", "text_key")):
                path = root / "out" / name
                if path.is_file():
                    record[field] = store.put(path.read_bytes())
    store.put_drift(key, record)
    return record


def drift_record(store: Store, pipeline, against: str, *, compute: bool) -> dict | None:
    """The kept report of these runs in this mode, made now if `compute` and none is kept."""
    if len(pipeline.runs) < 2:
        return None
    key = drift_key(store, pipeline.runs, against)
    held = store.get_drift(key)
    if held is not None or not compute:
        return held
    return run_drift(store, pipeline.runs, against)


def noise_key(key: str) -> str:
    """The key of the noise record kept beside the drift report kept under `key`."""
    return hashlib.sha256(f"noise:{key}".encode()).hexdigest()


def make_noise(store: Store, pipeline, record: dict, rep: dict) -> dict:
    """Where the pipeline's noise marks move each pair's first difference, and keep it.

    Each pair the report says differs is diffed by the SDK, as a comparison is (`compare(keep=False)`: the diff verb
    alone, nothing added to the comparisons), and read as a stored comparison reads it (`noise.moved`). A pair is
    named under `moved` by its candidate's index only where noise moves its first difference: `raw`, the report's
    first difference; `fields`, the noise under which it differs there; `at`, the first difference that matters, or
    None where every difference is noise. A pair that can't be diffed is left out, so its line reads as the report's.
    """
    from onetrace_console import noise
    from onetrace_console.compare import DIFF, ComparisonError, compare

    out = {"format": NOISE_FORMAT, "key": record["key"], "runs": list(record["runs"]), "moved": {}}
    runs = list(pipeline.runs)
    if [r.key for r in runs] == list(record["runs"]) and noise.read(store, runs[0].declared_digest):
        for c in rep["comparisons"]:
            if not c.get("first_difference"):
                continue
            try:
                a, b = runs[int(c["baseline"]) - 1], runs[int(c["candidate"]) - 1]
                moved = noise.moved(compare(a, b, store, verbs=(DIFF,), text_diff=False, keep=False), store)
            except (ComparisonError, StoreError, ValueError, IndexError, OSError):
                continue
            if moved is not None:
                raw, fields, at = moved
                out["moved"][c["candidate"]] = {"raw": raw, "fields": list(fields), "at": at}
    store.put_drift(noise_key(record["key"]), out)
    return out


def noise_record(store: Store, pipeline, record: dict, rep: dict, *, compute: bool) -> dict | None:
    """The kept noise record beside `record`, made now if `compute` and none is kept."""
    held = store.get_drift(noise_key(record["key"]))
    if held is not None or not compute:
        return held
    return make_noise(store, pipeline, record, rep)


def noise_line(c: dict, moved: dict) -> tuple[str, str]:
    """(the answer with the noise set aside, what the report said and the noise it differs on) for a moved pair."""
    fields = moved["fields"]
    lead = NOISE_SAME if moved["at"] is None else NOISE_AT.format(step=moved["at"])
    said = _line(c)
    if fields:
        said += f" · on {', '.join(fields)}, {'a field' if len(fields) == 1 else 'fields'} marked as noise"
    return lead, said


def report_of(record: dict, store: Store) -> dict | None:
    """drift.json as the command wrote it, read strictly; None where it wrote none."""
    from onetrace_console.bounded_json import load_json_bounded

    if not record.get("report_key"):
        return None
    rep = load_json_bounded(store.get(record["report_key"]).decode("utf-8"), "drift.json")
    if not isinstance(rep, dict) or rep.get("format") != REPORT_FORMAT:
        raise StoreError(f"drift.json is not {REPORT_FORMAT}")
    return rep


def ensure_all(store: Store, *, stop=None) -> None:
    """Every pipeline's two reports, made where none is kept: what a public demo's build keeps. `stop`: an event looked
    at between records, never during one, so each is kept whole or not begun (`startup_progress.Stopped`); None, as
    everywhere but the demo's build, looks at nothing."""
    from onetrace_console.overview import pipelines
    from onetrace_console.startup_progress import stop_here

    for p in pipelines(store):
        for against in AGAINST:
            stop_here(stop)
            record = drift_record(store, p, against, compute=True)
            if record is None:
                continue
            rep = report_of(record, store)
            if rep is not None:
                stop_here(stop)
                noise_record(store, p, record, rep, compute=True)


def _line(c: dict | None) -> str:
    """A run's line, from the report's comparison of it: never a word of the console's own."""
    if c is None:
        return "the baseline"
    what = f"against {c['baseline']}: {c['envelope']}"
    if c.get("first_difference"):
        what += f", first difference {', '.join(c['first_difference'])}"
    elif c.get("reason"):
        what += f" — {c['reason']}"
    return what


def render_drift(
    pipeline,
    store: Store,
    *,
    generated_at: str,
    against: str = "first",
    held: dict | None = None,
    compute: bool | None = None,
) -> str:
    """The drift page of `pipeline` in mode `against`. `compute`: run the command where no report
    is kept; by default a local console does and a public one never does."""
    from onetrace_console.choose_pages import b_anchor, held_comparisons, pair_href
    from onetrace_console.pipeline_pages import named
    from onetrace_console.pipeline_pages import page_href as pipeline_href
    from onetrace_console.render import _document, _tag
    from onetrace_console.words import escape, generated_footer, scroll_region, verbatim

    compute = (not _public()) if compute is None else (compute and not _public())
    label = pipeline.label
    toggle = (
        '<p data-section="toggle">Each run against: '
        + " · ".join(
            (
                f'<a href="{_tag(page_href(label, a))}" aria-current="page">{w}</a>'
                if a == against
                else f'<a href="{_tag(page_href(label, a))}">{w}</a>'
            )
            for a, w in (("first", "the first run"), ("previous", "the run before it"))
        )
        + "</p>"
    )
    body = [
        '<p class="crumbs" data-section="crumbs"><a href="pipelines.html">Pipelines</a> / '
        f'<a href="{_tag(pipeline_href(label))}">{named(pipeline)}</a> / Drift</p>',
        f"<h1>Drift · {named(pipeline)}</h1>",
        f'<p data-section="what">{len(pipeline.runs)} runs, oldest first as this console received '
        f"them, {escape(HOW[against])}, as <code>onetrace drift</code> reports it. This console "
        "computes no verdict of its own.</p>",
        toggle,
    ]
    record = rep = None
    try:
        record = drift_record(store, pipeline, against, compute=compute)
        rep = report_of(record, store) if record is not None else None
    except (StoreError, ValueError, UnicodeDecodeError) as e:
        record, rep = None, None
        body.append(f'<p data-section="drift-unreadable">{escape(str(e))}</p>')
    if len(pipeline.runs) < 2:
        body.append(f'<p data-section="drift-none">{escape(ONE_RUN)}</p>')
    elif record is None:
        body.append(f'<p data-section="drift-none">{escape(NO_REPORT)}</p>')
    else:
        body.append(
            f'<p data-section="drift-command">Command: <code>{verbatim(record["command"])}</code>'
            + (f", exit <span data-exit>{escape(record['exit'])}</span>" if record["exit"] else "")
            + (f" ({escape(record['note'])})" if record["note"] else "")
            + ".</p>"
        )
    if rep is not None:
        held = held_comparisons(store) if held is None else held
        runs = list(pipeline.runs)
        by_index = {str(i): r for i, r in enumerate(runs, start=1)}
        by_cand = {c["candidate"]: c for c in rep["comparisons"]}

        def pair_link(c: dict, text: str) -> str:
            a, b = by_index.get(c["baseline"]), by_index.get(c["candidate"])
            if a is None or b is None:
                return escape(text)
            found = held.get((a.key, b.key))
            href = f"diff/{found.key}.html" if found is not None else f"{pair_href(label, a.key)}#{b_anchor(b.key)}"
            return f'<a href="{_tag(href)}">{escape(text)}</a>'

        from onetrace_console import fingerprint_change
        from onetrace_console.finding_card import TAG as FINDING_TAG

        #: The runs where the model identity their model-call records state changed, marked with the day
        #: (`fingerprint_change`).
        changed = fingerprint_change.changed_on(runs, store)
        try:
            kept_noise = noise_record(store, pipeline, record, rep, compute=compute)  # type: ignore[arg-type]  # a record is read wherever rep is
        except (StoreError, ValueError, UnicodeDecodeError):
            kept_noise = None
        moved = (kept_noise or {}).get("moved") or {}

        def said(c: dict | None) -> str:
            """A run's line: the report's, led by the answer with the noise set aside where that changes it."""
            if c is None:
                return escape(_line(c))
            if c["candidate"] not in moved:
                return pair_link(c, _line(c))
            lead, raw = noise_line(c, moved[c["candidate"]])
            return f"<strong data-noise-aside>{escape(lead)}</strong><br>" + pair_link(c, raw)

        rows = []
        for r in rep["runs"]:
            run = by_index.get(r["index"])
            c = by_cand.get(r["index"])
            name = (
                f'<a href="runs/{_tag(run.key)}/{run_href.page(store, run.key)}" class="mono">{escape(run.run_id)}</a>'
                if run is not None
                else escape(str(r.get("run_id") or ""))
            )
            rows.append(
                f'<tr data-run="{_tag(r["index"])}"><td{GAP}>{escape(r["index"])}</td><td{GAP}>{name}</td>'
                f"<td data-line>{said(c)}"
                + (fingerprint_change.mark(changed[run.key]) if run is not None and run.key in changed else "")
                + "</td></tr>"
            )
        #: The finding leads, in a card: the newest run the report gives a first difference for, in its row's words.
        left = [(by_index[i], c) for i, c in by_cand.items() if i in by_index and c.get("first_difference")]
        if left:
            newest, c = left[-1]
            #: Above the command, which is the line before.
            body.insert(
                -1,
                f'<section class="page-finding" data-section="finding"><p class="finding-tag">{escape(FINDING_TAG)}</p>'
                f'<p><a href="runs/{_tag(newest.key)}/{run_href.page(store, newest.key)}" class="mono">'
                f"{escape(newest.run_id)}</a></p><p>{said(c)}</p></section>",
            )
        body.append(
            scroll_region(
                f'<table data-section="drift-runs"><thead><tr><th{GAP}>#</th><th{GAP}>Run</th>'
                "<th>Against the run it was compared with</th></tr></thead>"
                f"<tbody>{''.join(rows)}</tbody></table>",
                "Each run's verdict",
                "drift-runs",
            )
        )
        comps = rep["comparisons"]
        #: One row per node, its verdicts a list that wraps: each item names its pair and gives the
        #: report's verdict for it, so a pipeline of many runs is never wider than the page.
        nrows = []
        for n in rep["nodes"]:
            cells = "".join(
                f'<li data-cell="{_tag(c["candidate"])}"><span data-pair>{escape(c["candidate"])} vs '
                f"{escape(c['baseline'])}</span> <span data-verdict>"
                f"{pair_link(c, v if v is not None else NULL_CELL)}</span></li>"
                for c, v in zip(comps, n["verdicts"])
            )
            nrows.append(
                f'<tr data-node="{_tag(n["node"])}"><td class="mono">{escape(n["node"])}</td>'
                f'<td><ul class="plain" data-section="drift-cells" style="display:flex;flex-wrap:wrap;'
                f'gap:4px 18px;margin:0;padding:0">{cells}</ul></td></tr>'
            )
        body.append("<h2>Each node, in each comparison</h2>")
        body.append(
            scroll_region(
                '<table data-section="drift-nodes"><thead><tr><th>Node</th>'
                "<th>Its verdict in each comparison</th></tr>"
                f"</thead><tbody>{''.join(nrows)}</tbody></table>",
                "Each node's verdicts",
                "drift-nodes",
            )
        )
        text = store.get(record["text_key"]).decode("utf-8", "replace") if record.get("text_key") else ""  # type: ignore[index,union-attr]  # a record is read wherever this page draws its nodes
        #: The command's own lines for a slower time, each beginning `slower: `; its legend after
        #: them ("slower means ...") is its own line, shown as written.
        slower = [ln for ln in text.splitlines() if ln.startswith("slower: ")]
        legend = [ln for ln in text.splitlines() if ln.startswith("slower means ")]
        if slower:
            body.append(
                f'<section data-section="drift-slower"><h2>{escape(SLOWER_HEAD)}</h2>'
                f"<p>{escape(TIMING_NOTE)}</p>"
                + "".join(f'<p data-slower class="mono">{escape(ln)}</p>' for ln in slower)
                + "".join(f'<p class="mono">{escape(ln)}</p>' for ln in legend)
                + "</section>"
            )
    body.append(generated_footer(generated_at))
    title = f"Drift · {label}" + (" · against the run before" if against == "previous" else "")
    from onetrace_console.pipeline_pages import with_tabs

    return with_tabs(_document(title, "\n".join(['<div class="cp">', *body, "</div>"])), pipeline, "Drift")
