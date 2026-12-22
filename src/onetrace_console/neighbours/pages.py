"""What neighbours draw: the setup page that turns them on, a run's "Runs with near inputs", and the
nearness ladder on a comparison of two neighbours. A local console's only; with the extra absent or on
a public console, nothing here is ever called (`neighbours.exists`), and no page names the feature.

The setup page turns the feature on in two steps, with no script: choose the embedder, then confirm the
words that name it (`settings.confirmation`). Both are plain forms posted to the console itself, each
carrying the session's CSRF token where there is a session, as sign-out's form does.
"""

from __future__ import annotations

import re
from urllib.parse import quote

from onetrace_console import chips, install_from
from onetrace_console.words import escape, hidden_header

PATH = "neighbours/setup"
TITLE = "Neighbours by input"
INTRO = (
    "Neighbours suggest earlier runs of the same configuration whose kept inputs are near this run's, "
    "and, on a comparison of two of them, the step where they part in meaning. An embedding model reads "
    "the kept inputs and kept outputs to say how near they are, on this machine. It is on by default on "
    "a local console, and you can turn it off here."
)
WHAT_IS_READ = (
    "Only kept inputs, and the kept outputs of a run that keeps inputs, are embedded: never a "
    "digest, a setting or any part of a record. A run that kept nothing has no neighbours."
)
FETCH = (
    "A local model's files are fetched once from huggingface.co, at the pinned revision, when neighbours are turned "
    "on with it (by this console at its first start, or when you confirm): a GET with no token, which huggingface.co "
    "may hand on to its own file host, so a firewall allows both; each file checked by its sha256 before it is used, "
    "and a mismatch refused by the file's name. A read that waits 120 seconds with no data gives up; the whole "
    "download has no time limit. After the files are fetched, embedding makes no network calls."
)
ENDPOINT = (
    "Or name an OpenAI-compatible embedding endpoint of your own. Kept inputs and kept outputs are "
    "then sent to it; no key is sent, and what it does not say of itself is recorded as not observed."
)
RECORDED = "Each embedding batch is recorded as a onetrace run of its own, with a model-call record per text."
LABEL = "suggested by the embedding model neighbours runs; the comparison itself is exact"
LADDER_TITLE = "Nearness ladder: the embedder's view"
LADDER_LABEL = (
    "Per step, how near the two runs' kept inputs and kept outputs are, as the embedding model "
    "neighbours runs reads them. 1.00 by the record where the digests are equal: nothing is embedded "
    "there. The exact ladder, the short answer and every verdict are unchanged."
)
LADDER_COLUMNS = ("Step", "Input nearness", "Output nearness", "Drop", "Exact difference at this step")
LARGEST = "largest drop"
#: Where no rung's drop is above zero, said once under the ladder; and a negative drop said as such.
NO_DROP = "No step's outputs are further apart than its inputs."
NEARER = "outputs nearer by {n}"
NOT_KEPT = "not kept"
BY_RECORD = "1.00 by the record"
#: An embedder's number that rounds to 1.000 where the digests differ: never 1.000, which reads like
#: the record's equality.
NEAR_ONE = "≥ 0.9995, digests differ"
KEPT_NOTHING = "This run kept no input, so it has no neighbours."
NONE_NEAR = "No other run of this configuration kept the same inputs."
OFF = "Neighbours by input are off."
#: On by default (1.2): when the model is fetched, how large it is, and what happens without a network.
BY_DEFAULT = (
    "On by default on a console on this machine (one listening on 127.0.0.1): when it first starts, it fetches the "
    "default model, {model}, about {size} MB, once "
    "from huggingface.co, each file checked by its sha256; then kept inputs and kept outputs are embedded on this "
    "machine, and nothing is sent anywhere. Until the files are here, neighbours shows nothing. Without a network "
    "the fetch fails, this page says why, and it is tried again the next time the console starts; the rest of the "
    "console works as it does. Turn it off below, and it stays off. A console others reach turns it on only when its "
    "operator does."
)
NOT_FETCHED = "The default model could not be fetched: {why}. It is tried again the next time the console starts."

TURN_ON = "Turn them on"
ON_WITH = "Neighbours are on, with {who}."
#: Each local model's files together, in MB as fetched (model.onnx is most of it).
SIZE_MB = {"all-MiniLM-L6-v2": 90, "bge-small-en-v1.5": 133}
TURN_OFF = "Turn neighbours off"
CONFIRM = "Confirm and turn on"
CHOOSE = "Continue"
FETCHING = "Fetching {model}: {n} of {m} files checked"
FETCHING_NOTE = (
    "Each file is checked by its sha256 as it arrives. This page refreshes itself every {s} s until neighbours are on."
)
ALREADY = "Already fetching {model}; nothing new was started."


def _number(n) -> str:
    from onetrace_console.neighbours.nearness import BY_RECORD as RECORD

    if n is None:
        return f'<span data-nearness="not-kept">{escape(NOT_KEPT)}</span>'
    if n.how == RECORD:
        return f'<span data-nearness="record">{escape(BY_RECORD)}</span>'
    said = _three(n.value)
    if float(said) >= 1.0:
        #: The digests differ (an equal pair is the record's, above): said so, never as 1.000.
        return f'<span data-nearness="embedder" data-near-one>{escape(NEAR_ONE)}</span>'
    return f'<span data-nearness="embedder">{said}</span>'


def _three(x: float) -> str:
    """An embedder's number to three places, so one just short of 1 never reads as the record's 1.00;
    a value that rounds to zero is 0.000, never -0.000."""
    said = f"{x:.3f}"
    return "0.000" if said == "-0.000" else said


def _fp(digest: str) -> str:
    from onetrace_console.viewer.page import fingerprint_html

    return fingerprint_html(digest)


# ------------------------------------------------------------------------------ the run page


def run_section(run, store, *, up: str = "../../") -> str:
    """The run page's neighbours, under "What changed?": the count, each near input with its number and
    Compare; or why there are none. "" where the feature does not exist here, or is off."""
    from onetrace_console import neighbours

    if not neighbours.here():
        return ""
    from onetrace_console.neighbours.nearness import suggestions

    head = '<section data-section="neighbours" class="neighbours">'
    #: Off, the run's page is exactly the page drawn without the extra: nothing until a person turns
    #: neighbours on, at /neighbours/setup.
    got = suggestions(run, store)
    if got is None:
        return ""
    if got.kept_nothing:
        return (
            head
            + f'<h2>{escape(heading(0))}</h2><p data-neighbours="kept-nothing">{escape(KEPT_NOTHING)}</p></section>'
        )
    rows = "".join(_row(r, run, store, up) for r in got.rows)
    #: The Compare buttons' one script, once, where a row has a button (`compare_script`).
    from onetrace_console.compare_script import COMPARE_SCRIPT

    script = COMPARE_SCRIPT if "data-compare-post=" in rows else ""
    body = (
        f'<table class="timeline" data-neighbours="rows"><thead><tr><th>Run</th><th>Near input</th>'
        f"<th>Similarity</th>{hidden_header('Action')}</tr></thead><tbody>{rows}</tbody></table>"
        if got.rows
        else f'<p data-neighbours="none">{escape(NONE_NEAR)}</p>'
    )
    from onetrace_console.words import scroll_region

    return (
        head + f'<h2 data-neighbours="count">{escape(heading(got.runs))}</h2>'
        f'<p class="note" data-neighbours="group">Same configuration: {_fp(got.signature)}</p>'
        + (scroll_region(body, heading(got.runs), "neighbours") if got.rows else body)
        + script
        + "</section>"
    )


def heading(n: int) -> str:
    return f"Runs with near inputs (same configuration): {n}"


def _row(r, run, store, up: str) -> str:
    from onetrace_console.what_changed import held
    from onetrace_console.words import run_named

    c = held(store, r.other.key, run.key) or held(store, run.key, r.other.key)
    if c is not None:
        act = f'<a href="{up}diff/{escape(c.key)}.html" data-neighbours="open">Compare</a>'
    else:
        act = (
            f'<button class="btn-secondary" data-busy="Comparing…" data-busy-wait="the comparison" type="button" hidden data-compare-post="/compare?a={escape(r.other.key)}&amp;b={escape(run.key)}">'
            f"Compare</button><span data-compare-said></span>"
        )
    return (
        f'<tr data-neighbour="{escape(r.other.key)}"><td><a href="{up}runs/{escape(r.other.key)}/case.html">'
        f"{run_named(store, r.other.key)}</a></td><td><code>{escape(r.step)}</code> · "
        f'<code>{escape(r.name)}</code></td><td class="value">{_number(r.near)}</td>'
        f'<td><span class="note">{escape(LABEL)}</span> {act}</td></tr>'
    )


# ------------------------------------------------------------------------------ the comparison page


def ladder_section(comparison, store) -> str:
    """The nearness ladder beside the exact one, in its own columns; "" where the two runs are not
    neighbours here."""
    from onetrace_console import neighbours

    if not neighbours.here():
        return ""
    from onetrace_console.neighbours.nearness import ladder, largest_drop

    rungs = ladder(comparison, store)
    if not rungs:
        return ""
    mark = largest_drop(rungs)
    head = "".join(f"<th>{escape(c)}</th>" for c in LADDER_COLUMNS)
    rows = []
    for i, r in enumerate(rungs):
        drop = (
            ""
            if r.drop is None
            else _three(r.drop)
            if r.drop >= 0 or _three(-r.drop) == "0.000"
            else NEARER.format(n=_three(-r.drop))
        )
        marked = i == mark
        named_in = f' <span class="note">least near: <code>{escape(r.input_name)}</code></span>' if r.input_name else ""
        named_out = (
            f' <span class="note">least near: <code>{escape(r.output_name)}</code></span>' if r.output_name else ""
        )
        facts = "; ".join(escape(f) for f in r.facts) if marked else ""
        rows.append(
            f'<tr data-rung="{escape(r.step)}"{" data-largest-drop" if marked else ""}>'
            f'<td><code>{escape(r.step)}</code></td><td class="value">{_number(r.inputs)}{named_in}</td>'
            f'<td class="value">{_number(r.outputs)}{named_out}</td>'
            f'<td class="value">{escape(drop)}'
            + (" " + chips.label(LARGEST, attrs=" data-largest") if marked else "")
            + f"</td><td data-facts>{facts}</td></tr>"
        )
    from onetrace_console.words import scroll_region

    table = (
        f'<table class="timeline" data-section="nearness-ladder"><thead><tr>{head}</tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table>"
    )
    #: No mark where nothing dropped, and the line that says so -- where some rung has both numbers;
    #: a ladder with nothing to compare says nothing of it.
    none = (
        f'<p class="note" data-nearness="no-drop">{escape(NO_DROP)}</p>'
        if mark is None and any(r.drop is not None for r in rungs)
        else ""
    )
    return (
        f'<section data-section="nearness" class="nearness"><h2>{escape(LADDER_TITLE)}</h2>'
        f'<p class="note">{escape(LADDER_LABEL)}</p>'
        + scroll_region(table, LADDER_TITLE, "nearness")
        + none
        + "</section>"
    )


# ------------------------------------------------------------------------------ the setup page


def _csrf(token: str | None) -> str:
    from onetrace_console.signin import CSRF_FIELD

    return f'<input type="hidden" name="{CSRF_FIELD}" value="{escape(token, quote=True)}">' if token else ""


def _model_line(m) -> str:
    return (
        f"<code>{escape(m.repo)}</code> at revision <code>{escape(m.revision)}</code>, {escape(m.pooling)} "
        f"pooling, L2-normalised; licence {escape(m.licence)}"
    )


#: The setup page's section for the setting as it is, which Turn off updates in place; and what it then says.
NOW = "neighbours-now"
TURNED_OFF = (
    "Neighbours are off. The embedder's files and the recorded embeddings stay, and say nothing until it is on again."
)


def setup_page(store, *, query: dict | None = None, said: str = "", csrf: str | None = None) -> str:
    """The setup page: what neighbours are and are not, the setting as it is, and the form that turns it on
    (or off). `query`: the embedder chosen, for the confirmation step."""
    from onetrace_console.neighbours import NON_CLAIMS, fetching, settings
    from onetrace_console.neighbours.embedder import ALTERNATE, DEFAULT, MODELS, Refused

    q = {k: (v[0] if isinstance(v, list) else v) for k, v in (query or {}).items()}
    setting = settings.read(store)
    fetch = fetching.now(store) if setting is None else None
    busy = fetch is not None and fetch.running
    parts = [
        f"<h1>{escape(TITLE)}</h1>",
        f"<p>{escape(INTRO)}</p>",
        f'<p data-neighbours="by-default">{escape(BY_DEFAULT.format(model=MODELS[DEFAULT].repo, size=SIZE_MB[DEFAULT]))}</p>',
        f"<p>{escape(WHAT_IS_READ)}</p>",
        f"<p>{escape(RECORDED)}</p>",
        '<section data-section="non-claims"><h2>What this is not</h2><ul>'
        + "".join(f"<li>{escape(c)}</li>" for c in NON_CLAIMS)
        + "</ul></section>",
    ]
    #: From here, the setting as it is: one section (`NOW`), which Turn off replaces in place.
    parts.append(f'<div id="{NOW}">')
    if said:
        parts.append(f'<p data-neighbours="said" data-status role="status" aria-live="polite">{escape(said)}</p>')
    if busy:
        parts.append(
            f'<section data-section="fetching"><h2>Turning on</h2><p data-neighbours="fetching" role="status">'
            f"{escape(FETCHING.format(model=fetch.model, n=fetch.checked, m=fetch.total))}</p>"  # type: ignore[union-attr]  # busy only while a fetch is under way
            f'<p class="note">{escape(FETCHING_NOTE.format(s=fetching.REFRESH_SECONDS))}</p>'
            #: The console's own turning on can be stopped: an Off now is the store's choice, and the fetch turns
            #: nothing on when it ends (`settings.turn_on`'s `unless_chosen`).
            + (
                f'<form method="post" action="/neighbours/off#{NOW}" data-in-place="{NOW}">{_csrf(csrf)}'
                f'<button class="btn-secondary" data-busy="Turning off…" type="submit">{escape(TURN_OFF)}</button></form>'
                if fetch.by_default  # type: ignore[union-attr]  # busy only while a fetch is under way
                else ""
            )
            + "</section>"
        )
    elif fetch is not None and fetch.refused:
        said_by_default = fetch.model == DEFAULT and not settings.chosen(store)
        parts.append(
            '<p data-neighbours="refused" role="alert">'
            + escape(NOT_FETCHED.format(why=fetch.refused) if said_by_default else "Not turned on: " + fetch.refused)
            + "</p>"
        )
    if setting is not None:
        e = setting["embedder"]
        who = (
            f"the endpoint {e['base_url']} (model {e['model']})"
            if e.get("kind") == "endpoint"
            else f"{MODELS[e['model']].repo} at revision {MODELS[e['model']].revision}"
        )
        parts.append(
            f'<section data-section="setting"><h2>Now</h2><p data-neighbours="on">'
            f'{escape(ON_WITH.format(who=who))}</p><p class="note">Confirmed: '
            f"<q>{escape(setting['confirmed'])}</q>, by {escape(setting['who'])}, {escape(setting['when'])}.</p>"
            f'<form method="post" action="/neighbours/off#{NOW}" data-in-place="{NOW}">{_csrf(csrf)}'
            f'<button class="btn-secondary" data-busy="Turning off…" type="submit">{escape(TURN_OFF)}</button></form></section>'
        )
        return "".join(parts) + "</div>"
    chosen = None
    if q.get("embedder"):
        try:
            chosen = settings.choose(q)
        except Refused as e:
            parts.append(f'<p data-neighbours="refused" role="alert">{escape(str(e))}</p>')
    if chosen is not None:
        words = settings.confirmation(chosen)
        hidden = "".join(
            f'<input type="hidden" name="{k}" value="{escape(str(q.get(k, "")), quote=True)}">'
            for k in ("embedder", "base_url", "model")
        )
        parts.append(
            f'<section data-section="confirm"><h2>Confirm</h2><p data-neighbours="confirmation">'
            f'{escape(words)}</p><form method="post" action="/neighbours/on">{_csrf(csrf)}{hidden}'
            f'<input type="hidden" name="confirmed" value="{escape(words, quote=True)}">'
            f'<button class="btn-primary" data-busy="Turning on…" data-busy-handover type="submit"{" disabled" if busy else ""}>{escape(CONFIRM)}</button> '
            f'<a href="/{PATH}">Back</a></form></section>'
        )
        return "".join(parts) + "</div>"
    if busy:
        return "".join(parts) + "</div>"
    d, a = MODELS[DEFAULT], MODELS[ALTERNATE]
    parts.append(
        f'<section data-section="choose"><h2>Turn neighbours on</h2><p data-neighbours="off">{escape(OFF)}</p>'
        f"<p>{escape(FETCH)}</p>"
        f'<form method="get" action="/{PATH}"><fieldset><legend>The embedder</legend>'
        f'<p><label><input type="radio" name="embedder" value="{DEFAULT}" checked> The default: {_model_line(d)}</label></p>'
        f'<p><label><input type="radio" name="embedder" value="{ALTERNATE}"> The alternate: {_model_line(a)}</label></p>'
        f'<p><label><input type="radio" name="embedder" value="endpoint"> {escape(ENDPOINT)}</label></p>'
        f'<p><label>Endpoint <input type="url" name="base_url" placeholder="http://127.0.0.1:8000/v1"></label> '
        f'<label>Model <input type="text" name="model" maxlength="200"></label></p></fieldset>'
        f'<button class="btn-primary" data-busy="Choosing…" type="submit">{escape(CHOOSE)}</button></form></section>'
    )
    return "".join(parts) + "</div>"


def document(store, **kw) -> str:
    """The setup page as a whole document, its frame empty for the server to fill as every page's is."""
    from onetrace_console.neighbours import fetching, settings
    from onetrace_console.render import _document

    html = _document(TITLE, f'<div class="cp setup">{setup_page(store, **kw)}</div>')
    if settings.read(store) is None and fetching.running(store):
        #: The page refreshes itself while the fetch runs: a <meta> refresh, no script.
        html = html.replace("</head>", f'<meta http-equiv="refresh" content="{fetching.REFRESH_SECONDS}"></head>', 1)
    return html


MISSING = (
    "Neighbours by input isn't installed: it comes with the console's neighbours extra, which the Python this console "
    "runs from doesn't have."
)
MISSING_PLATFORMS = (
    "The extra has no build for Intel macOS, for Alpine and other musl Linux, or for Linux older than glibc 2.28: there "
    "the console runs without neighbours by input."
)
MISSING_PYTHON = "This console runs from:"
MISSING_INSTALL = "Install the console with the extra into that Python, then start it again:"


#: Where Windows' shells need the Python quoted, each takes its own line (PowerShell runs a quoted program
#: only after `&`), each labelled.
IN_CMD = "In Command Prompt:"
IN_POWERSHELL = "In PowerShell:"


#: What the neighbours page installs again, from where the console came (`install_from`); the Set up Explain page
#: names its own (`explain_setup.KEYRING_EXTRA`).
EXTRA = install_from.requirement()
#: The console with its neighbours extra, as the missing page installs it.
NEIGHBOURS = install_from.requirement("neighbours")


def install_line(package: str = EXTRA) -> str:
    """The command that installs `package` (the extra) into the Python this console runs from, that Python
    quoted as this machine's shell takes it: Windows' Command Prompt (`subprocess.list2cmdline`, double
    quotes where needed), or a POSIX shell (`shlex.quote`)."""
    import shlex
    import subprocess
    import sys

    from onetrace_console.explain import _on_windows

    quote = (lambda p: subprocess.list2cmdline([p])) if _on_windows() else shlex.quote
    return f"{quote(sys.executable) if sys.executable else 'python'} -m pip install {package}"


#: What PowerShell takes as a bare word in a command's name: anything else, the Python is quoted there.
_POWERSHELL_BARE = re.compile(r"[A-Za-z0-9_.:\\/-]+")
#: What is special inside PowerShell's double quotes (a variable, its escape, a double quote, its
#: typographic double quotes), and its single quotes, straight and typographic. The typographic ones by
#: their numbers: they are read in a path, never written on a page.
_POWERSHELL_EXPANDS = '$`"' + "".join(map(chr, (0x201C, 0x201D, 0x201E)))
_POWERSHELL_SINGLE = "'" + "".join(map(chr, (0x2018, 0x2019, 0x201A, 0x201B)))


def powershell_quoted(path: str) -> str:
    """`path` as PowerShell takes it, by its own rules: as given where it is a bare word; in double quotes
    where nothing in it is special inside them; else in single quotes, each single quote doubled."""
    if _POWERSHELL_BARE.fullmatch(path):
        return path
    if not any(c in path for c in _POWERSHELL_EXPANDS):
        return f'"{path}"'
    return "'" + "".join(c * 2 if c in _POWERSHELL_SINGLE else c for c in path) + "'"


def install_lines(package: str = EXTRA) -> list[tuple[str, str]]:
    """The install line as the page gives it, each with its label: one line, unlabelled, where the Python
    needs quoting in neither of Windows' shells (both run it) or off Windows; on Windows where either quotes
    it, a line for Command Prompt (`install_line`) and one for PowerShell, led by `& `, the Python quoted by
    PowerShell's own rules (`powershell_quoted`)."""
    import sys

    from onetrace_console.explain import _on_windows

    line = install_line(package)
    if (
        _on_windows()
        and sys.executable
        and (not line.startswith(sys.executable + " ") or not _POWERSHELL_BARE.fullmatch(sys.executable))
    ):
        return [(IN_CMD, line), (IN_POWERSHELL, f"& {powershell_quoted(sys.executable)} -m pip install {package}")]
    return [("", line)]


def missing_page() -> str:
    """The setup page where the extra is not installed, on a local console: said plainly, with the Python
    the console runs from (`sys.executable`) and the install line. Nothing is offered to turn on."""
    import sys

    from onetrace_console.render import _document
    from onetrace_console.words import verbatim  # a path as the operating system gives it, escaped once

    body = (
        f"<h1>{escape(TITLE)}</h1><p>{escape(INTRO)}</p>"
        f'<section data-section="extra-missing"><h2>Not installed</h2>'
        f'<p data-neighbours="extra-missing">{escape(MISSING)}</p>'
        f'<p data-neighbours="extra-platforms">{escape(MISSING_PLATFORMS)}</p>'
        f'<p>{escape(MISSING_PYTHON)} <code data-neighbours="python">{verbatim(sys.executable or "(not known)")}</code></p>'
        f"<p>{escape(MISSING_INSTALL)}</p>"
        f'<pre><code data-neighbours="install">{verbatim(f"pip install {NEIGHBOURS}")}</code></pre>'
        + _install_named(verbatim, NEIGHBOURS)
        + "</section>"
    )
    return _document(TITLE, f'<div class="cp setup">{body}</div>')


def _install_named(verbatim, package: str = EXTRA) -> str:
    """The install line with the Python named: one line, or on Windows where it is quoted, a labelled line
    for each shell."""
    lines = install_lines(package)
    if len(lines) == 1:
        return f'<p class="note">With that Python named: <code>{verbatim(lines[0][1])}</code></p>'
    return '<p class="note">With that Python named:</p>' + "".join(
        f'<p class="note" data-shell="{shell}">{escape(label)} <code>{verbatim(line)}</code></p>'
        for shell, (label, line) in zip(("cmd", "powershell"), lines)
    )


def setup_href(**query) -> str:
    return f"/{PATH}" + ("?" + "&".join(f"{k}={quote(str(v))}" for k, v in query.items()) if query else "")
