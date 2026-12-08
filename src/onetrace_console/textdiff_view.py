"""The text diff, read strictly and drawn as the SDK wrote it.

The input is what `onetrace diff A B --text --json` prints, `onetrace-textdiff/0.3`
(`docs/textdiff-format.md` and its schema, in the SDK's sdist). This module never diffs text
itself and never shows an output the SDK did not mark verified:

- **Read strictly** (`read_textdiff`): exactly the format and `text_form: "escaped"`; every key
  the schema allows and no other; every enum, decimal string and span checked; an output that is
  not verified must carry no hunks. Anything else is `TextDiffUnreadable` -- the page says it
  can't read this text diff, never a guess.
- **Escaped once** (`render_textdiff`): every display string is the SDK's own escaping, so it is
  HTML-escaped and nothing more (the format: "a renderer displays `text` as given, HTML-escaped
  if it is HTML, and never escapes it again"; `spans` index into `text` exactly as delivered).
  The reader refuses a display string that still holds a raw character of the SDK's escaped class,
  as the Diff page's SDK layer does.
- **Verified only**: an output's lines, notes and "verified" badge are drawn only where
  `verified` is `true`; otherwise only the SDK's own `reason`, word for word.

Where it comes from: each comparison's own stored run of `onetrace diff A B
--text --json --no-follow` (`compare.text_diff_raw`), and "Show more" its run at the console's one
larger limit; the corpus trace, for where the change started, is read in `corpus_trace`.
"""

from __future__ import annotations

import re
from html import escape as _html

from onetrace_console import chips
from onetrace_console.bounded_json import load_json_bounded

FORMAT = "onetrace-textdiff/0.3"
TEXT_FORM = "escaped"

_TOP = {
    "format",
    "text_form",
    "envelope",
    "exit",
    "shown",
    "reason",
    "first_line",
    "unknown_stages",
    "nodes",
    "corpus_traces",
}
_TOP_REQUIRED = {"format", "text_form", "envelope", "exit", "shown"}
_ENVELOPES = {"identical": "0", "diverged": "1", "not comparable": None, "refused": None, "could not check": None}
_NODE = {"node", "verdict", "settings", "inputs", "presence", "causes", "outputs"}
_NODE_REQUIRED = {"node", "verdict", "settings", "inputs", "outputs"}
_VERDICTS = {"FIRST DIFFERENCE", "downstream", "reconverged", "same", "COULD NOT CHECK"}
_OUTPUT = {"name", "media_type", "verified", "kind", "notes", "reason", "presence", "truncated", "hunks", "entries"}
_OUTPUT_REQUIRED = {"name", "media_type", "verified", "kind", "notes", "hunks"}
_KINDS = {"text", "chunk index", "hits", "binary", "not diffed", "not shown"}
_PRESENCE = {"only in the baseline", "only in the candidate"}
_HUNK = {"baseline", "candidate", "lines", "note"}
_RANGE = {"start", "lines"}
_LINE = {"op", "baseline", "candidate", "text", "spans"}
_OPS = {" ", "-", "+"}
_ENTRY = {"id", "doc", "position", "change", "note"}
_CHANGES = {"changed", "added", "removed", "entered", "left", "moved"}
_CAUSE = {"kind", "name", "baseline", "candidate", "status"}
_CAUSE_KINDS = {"input", "tool", "setting", "corpus link"}
_DECIMAL = re.compile(r"^(0|[1-9][0-9]*)$")


class TextDiffUnreadable(ValueError):
    """The text diff exists but is not one this console reads. Never drawn as a guess."""


def _fail(why: str):
    raise TextDiffUnreadable(why)


def _keys(obj, allowed: set, required: set, what: str) -> None:
    if not isinstance(obj, dict):
        _fail(f"{what} is not an object")
    if set(obj) - allowed:
        _fail(f"{what} carries fields this console has not been taught: {sorted(set(obj) - allowed)}")
    if required - set(obj):
        _fail(f"{what} is missing {sorted(required - set(obj))}")


def _decimal(value, what: str, *, null: bool = False) -> None:
    if value is None and null:
        return
    if not (isinstance(value, str) and _DECIMAL.match(value)):
        _fail(f"{what} is not a decimal string: {value!r:.40}")


def _shown(value, what: str) -> None:
    """A display string: a string holding no character of the SDK's escaped class raw."""
    if not isinstance(value, str):
        _fail(f"{what} is not a string")
    from onetrace.escaping import escaped

    if escaped(value) != value.replace("\\", "\\\\"):
        _fail(f"{what} holds a character the SDK left unescaped")


def _strings(value, what: str) -> None:
    if not isinstance(value, list):
        _fail(f"{what} is not a list")
    for i, s in enumerate(value):
        _shown(s, f"{what}[{i}]")


def _line(line, what: str) -> None:
    _keys(line, _LINE, _LINE, what)
    if line["op"] not in _OPS:
        _fail(f"{what}'s op is {line['op']!r}")
    _decimal(line["baseline"], f"{what}'s baseline", null=line["op"] == "+")
    _decimal(line["candidate"], f"{what}'s candidate", null=line["op"] == "-")
    if line["op"] == "-" and line["candidate"] is not None or line["op"] == "+" and line["baseline"] is not None:
        _fail(f"{what} numbers a side it is not on")
    _shown(line["text"], f"{what}'s text")
    if not isinstance(line["spans"], list) or (line["op"] == " " and line["spans"]):
        _fail(f"{what}'s spans are not ones this console reads")
    end = -1
    for span in line["spans"]:
        if not (isinstance(span, list) and len(span) == 2):
            _fail(f"{what} has a span that is not [start, end]")
        _decimal(span[0], f"{what}'s span start")
        _decimal(span[1], f"{what}'s span end")
        a, b = int(span[0]), int(span[1])
        if not (end <= a < b <= len(line["text"])):
            _fail(f"{what} has a span outside its text or out of order: {span}")
        end = b


def _output(out, what: str) -> None:
    _keys(out, _OUTPUT, _OUTPUT_REQUIRED, what)
    if not (out["name"] is None or isinstance(out["name"], str)):
        _fail(f"{what}'s name is neither a string nor null")
    if out["name"] is not None:
        _shown(out["name"], f"{what}'s name")
    _shown(out["media_type"], f"{what}'s media type")
    if not isinstance(out["verified"], bool):
        _fail(f"{what}'s verified is not true or false")
    if out["kind"] not in _KINDS:
        _fail(f"{what}'s kind is {out['kind']!r}")
    _strings(out["notes"], f"{what}'s notes")
    if "presence" in out and out["presence"] not in _PRESENCE:
        _fail(f"{what}'s presence is {out['presence']!r}")
    if not isinstance(out["hunks"], list):
        _fail(f"{what}'s hunks are not a list")
    if not out["verified"]:
        #: The format: not verified, "with `reason` ..., and no hunks". Anything else is refused.
        if out["hunks"]:
            _fail(f"{what} is not verified and carries lines")
        if "reason" not in out:
            _fail(f"{what} is not verified and gives no reason")
    if "reason" in out:
        _shown(out["reason"], f"{what}'s reason")
    if "truncated" in out:
        _keys(out["truncated"], {"more_lines"}, {"more_lines"}, f"{what}'s truncated")
        _decimal(out["truncated"]["more_lines"], f"{what}'s more lines")
    for i, hunk in enumerate(out["hunks"]):
        _keys(hunk, _HUNK, _HUNK - {"note"}, f"{what}'s hunk {i}")
        for side in ("baseline", "candidate"):
            _keys(hunk[side], _RANGE, _RANGE, f"{what}'s hunk {i} {side}")
            _decimal(hunk[side]["start"], f"{what}'s hunk {i} {side} start")
            _decimal(hunk[side]["lines"], f"{what}'s hunk {i} {side} lines")
        if "note" in hunk:
            _shown(hunk["note"], f"{what}'s hunk {i} note")
        if not (isinstance(hunk["lines"], list) and hunk["lines"]):
            _fail(f"{what}'s hunk {i} has no lines")
        for j, line in enumerate(hunk["lines"]):
            _line(line, f"{what}'s hunk {i} line {j}")
    for i, entry in enumerate(out.get("entries", [])):
        #: Not drawn here (where the change started and the comparison on the graph read them); held to their shape all the same.
        _keys(entry, _ENTRY, {"change", "note"}, f"{what}'s entry {i}")
        if entry["change"] not in _CHANGES:
            _fail(f"{what}'s entry {i} change is {entry['change']!r}")
        _decimal(entry["note"], f"{what}'s entry {i} note")
        if int(entry["note"]) >= len(out["notes"]):
            _fail(f"{what}'s entry {i} names a note line that is not there")


def _node(node, what: str) -> None:
    _keys(node, _NODE, _NODE_REQUIRED, what)
    _shown(node["node"], f"{what}'s id")
    if node["verdict"] not in _VERDICTS:
        _fail(f"{what}'s verdict is {node['verdict']!r}")
    _strings(node["settings"], f"{what}'s settings")
    _strings(node["inputs"], f"{what}'s inputs")
    if "presence" in node:
        _shown(node["presence"], f"{what}'s presence")
    for i, cause in enumerate(node.get("causes", [])):
        #: Not drawn here (the cause table is the Compare page's); held to its keys and enums.
        _keys(cause, _CAUSE, _CAUSE, f"{what}'s cause {i}")
        if cause["kind"] not in _CAUSE_KINDS or cause["status"] not in ("same", "changed"):
            _fail(f"{what}'s cause {i} is not one this console reads")
    if not isinstance(node["outputs"], list):
        _fail(f"{what}'s outputs are not a list")
    for i, out in enumerate(node["outputs"]):
        _output(out, f"{what}'s output {i}")


def read_textdiff(raw: str | bytes) -> dict:
    """`onetrace diff A B --text --json`'s document, read strictly, or `TextDiffUnreadable`."""
    try:
        doc = load_json_bounded(raw, "the text diff")
    except ValueError as e:
        raise TextDiffUnreadable(f"the text diff is not JSON this console reads: {e}") from None
    _keys(doc, _TOP, _TOP_REQUIRED, "the text diff")
    if doc["format"] != FORMAT:
        _fail(f"the text diff's format is {doc['format']!r}, not {FORMAT!r}")
    if doc["text_form"] != TEXT_FORM:
        _fail(f"the text diff's text form is {doc['text_form']!r}, not {TEXT_FORM!r}")
    if doc["envelope"] not in _ENVELOPES:
        _fail(f"the text diff's envelope is {doc['envelope']!r}")
    _decimal(doc["exit"], "the text diff's exit")
    expected_exit = _ENVELOPES[doc["envelope"]]
    if expected_exit is not None and doc["exit"] != expected_exit:
        _fail(f"the text diff's exit {doc['exit']} disagrees with its envelope {doc['envelope']!r}")
    if not isinstance(doc["shown"], bool):
        _fail("the text diff's shown is not true or false")
    if doc["shown"] and doc["envelope"] not in ("identical", "diverged"):
        _fail("the text diff shows text for runs it did not compare")
    if not doc["shown"]:
        if "reason" not in doc or doc.get("nodes"):
            _fail("the text diff shows nothing and gives no reason, or shows nothing with nodes")
    for key in ("reason", "first_line"):
        if key in doc:
            _shown(doc[key], f"the text diff's {key}")
    if "unknown_stages" in doc:
        _strings(doc["unknown_stages"], "the text diff's unknown stages")
    if not isinstance(doc.get("nodes", []), list):
        _fail("the text diff's nodes are not a list")
    for i, node in enumerate(doc.get("nodes", [])):
        _node(node, f"node {i}")
    if "corpus_traces" in doc and not (
        isinstance(doc["corpus_traces"], list) and all(isinstance(t, dict) for t in doc["corpus_traces"])
    ):
        _fail("the text diff's corpus traces are not a list of objects")
    return doc


# --------------------------------------------------------------------------------------- drawing

#: The word on the "verified" badge each output shown carries.
VERIFIED = "verified"


def _marked(text: str, spans: list, mark: str) -> str:
    """`text` HTML-escaped once, with each span's characters in a `<mark>` (spans index `text`
    exactly as delivered)."""
    out, at = [], 0
    for start, end in ((int(a), int(b)) for a, b in spans):
        out.append(_html(text[at:start]))
        out.append(f'<mark class="{mark}">{_html(text[start:end])}</mark>')
        at = end
    out.append(_html(text[at:]))
    return "".join(out)


def _counts(out: dict) -> str:
    """How many lines the shown hunks remove and add, counted from their own `op` fields."""
    ops = [line["op"] for hunk in out["hunks"] for line in hunk["lines"]]
    removed, added = ops.count("-"), ops.count("+")
    said = f"{removed} {'line' if removed == 1 else 'lines'} removed · {added} added"
    if "truncated" in out:
        said += ", in the lines shown"
    return f"<p data-counts>{_html(said)}</p>"


#: The SDK's settings line, indented under its "settings: N changed": `  name: old -> new`.
_SETTING = re.compile(r"\s*(?P<name>[^\s:]+): (?P<old>.*) -> (?P<new>.*)")
_HEXISH = re.compile(r"(?:sha256:)?[0-9a-f]{8,}…?")


def _is_fingerprint(line: str) -> bool:
    """A settings line naming a recorded fingerprint (a digest), not a setting a reader can read."""
    m = _SETTING.fullmatch(line)
    return m is not None and (
        m["name"].endswith("digest")
        or (_HEXISH.fullmatch(m["old"]) is not None and _HEXISH.fullmatch(m["new"]) is not None)
    )


def _settings_line(text: str) -> str:
    """A settings line, its `old -> new` shown with an arrow, the setting by its short name with its
    whole path in its tooltip; a line not of that shape, the SDK's words as written."""
    m = _SETTING.fullmatch(text)
    if not m or "." not in m["name"]:
        return _html(text).replace(" -&gt; ", " → ")
    short = m["name"].rsplit(".", 1)[-1]
    return (
        f'<span class="mono" data-setting-path="{_html(m["name"])}" title="{_html(m["name"])}">'
        f"{_html(short)}</span>: {_html(m['old'])} → {_html(m['new'])}"
    )


#: A recorded fingerprint's row, shown where its count is: what it fingerprints, by the field's
#: name, and that it differs; its two values stay under Details.
FINGERPRINT_WORDS = {"config_digest": "configuration fingerprint", "manifest_digest": "code fingerprint"}
FINGERPRINT_DIFFERS = "differs, both values under Details"


def _fingerprint_row(text: str) -> str:
    m = _SETTING.fullmatch(text)
    path = m["name"] if m else text
    words = FINGERPRINT_WORDS.get(path.rsplit(".", 1)[-1], "recorded fingerprint")
    return (
        f'<p data-settings data-fingerprint><span class="mono" data-setting-path="{_html(path)}" '
        f'title="{_html(path)}">{_html(words)}</span>: {_html(FINGERPRINT_DIFFERS)}</p>'
    )


def _settings(lines: list[str]) -> str:
    """A stage's settings lines: one row for each setting its "settings: N changed" counts -- each
    readable one with its values, each recorded fingerprint by what it fingerprints -- then the
    fingerprints' values under a small Details of their own."""
    plain = "".join(
        f"<p data-settings>{_settings_line(s)}</p>" if not _is_fingerprint(s) else _fingerprint_row(s) for s in lines
    )
    prints = [s for s in lines if _is_fingerprint(s)]
    if prints:
        plain += (
            "<details data-settings-details><summary>Details</summary>"
            + "".join(f"<p data-settings>{_settings_line(s)}</p>" for s in prints)
            + "</details>"
        )
    return plain


def _render_output(out: dict, members: list | None = None) -> str:
    name = _html(out["name"]) if out["name"] is not None else ""
    head = f'<p class="output-head"><code>{name}</code> <span class="value">{_html(out["media_type"])}</span>'
    if out.get("presence"):
        head += f" · {_html(out['presence'])}"
    if out["verified"] is not True:
        #: Never an unverified output's lines, notes or badge: the SDK's reason, word for word.
        return (
            f'<div data-output data-verified="false">{head}</p>'
            f"<p data-not-shown>{_html(out.get('reason', ''))}</p></div>"
        )
    #: Shown only when both sides' bytes match their receipts, so each side is said verified.
    marks = " ".join(
        chips.label(side.capitalize() + ":")
        + " "
        + chips.pill("Verified", tone="ok", attrs=f' data-badge="verified" data-side="{side}"')
        for side in ("baseline", "candidate")
    )
    parts = [f'<div data-output data-verified="true">{head} {marks}</p>', _counts(out)]
    if out["notes"]:
        parts.append("<pre data-notes>" + "\n".join(_html(n) for n in out["notes"]) + "</pre>")
    for hunk in out["hunks"]:
        lines = []
        for line in hunk["lines"]:
            mark = {"-": "del", "+": "ins"}.get(line["op"], "")
            numbers = "".join(
                f'<span class="ln" data-side="{side}">{_html(line[side] or "")}</span>'
                for side in ("baseline", "candidate")
            )
            lines.append(
                f'<span data-op="{_html(line["op"])}">{numbers}{_html(line["op"])} '
                f"{_marked(line['text'], line['spans'], mark)}</span>"
            )
        note = f"<p data-hunk-note>{_html(hunk['note'])}</p>" if "note" in hunk else ""
        parts.append(f"{note}<pre data-hunk>" + "\n".join(lines) + "</pre>")
    if "truncated" in out:
        #: The SDK's own words for a cut output (`… n more lines`, the plain form's).
        parts.append(f"<p data-truncated>… {_html(out['truncated']['more_lines'])} more lines</p>")
    if members is not None:
        #: Both sides read as JSON: its members that differ, by path (`json_diff`).
        from onetrace_console.json_diff import render

        parts.append(render(members))
    parts.append("</div>")
    return "".join(parts)


#: A kept input's line diff: the lines of context around each change, as the SDK's unified
#: diff keeps for outputs, and the most lines drawn, as its default for an output.
KEPT_CONTEXT = 3
KEPT_MAX_LINES = 200
#: What a kept input's line diff says it is, where an output says its media type.
KEPT_KIND = "kept input text"


def kept_anchor(node: str, name: str) -> str:
    """The id of a node's kept input's line diff, which the comparison's summary links to."""
    return "input-" + re.sub(r"[^A-Za-z0-9_.-]+", "-", f"{node}-{name}")


def _kept_hunks(a: str, b: str) -> tuple[list[dict], int]:
    """The two kept texts' line diff, in the shape of the SDK's output hunks (`op`, each side's
    line number, the text), and how many lines past the cap were left out. Each text is split on
    its own line breaks; nothing in a line is changed."""
    import difflib

    x, y = a.splitlines(), b.splitlines()
    hunks, drawn, more = [], 0, 0
    for group in difflib.SequenceMatcher(None, x, y, autojunk=False).get_grouped_opcodes(KEPT_CONTEXT):
        lines: list[dict] = []
        for tag, i1, i2, j1, j2 in group:
            rows: list[tuple[str, str | None, str | None, str]]
            if tag == "equal":
                rows = [(" ", str(i1 + k + 1), str(j1 + k + 1), x[i1 + k]) for k in range(i2 - i1)]
            else:
                rows = [("-", str(k + 1), None, x[k]) for k in range(i1, i2)] + [
                    ("+", None, str(k + 1), y[k]) for k in range(j1, j2)
                ]
            for op, base, cand, text in rows:
                if drawn >= KEPT_MAX_LINES:
                    more += 1
                    continue
                drawn += 1
                lines.append({"op": op, "baseline": base, "candidate": cand, "text": text, "spans": []})
        if lines:
            hunks.append({"lines": lines})
    return hunks, more


def _render_kept(node: str, name: str, a: str, b: str) -> str:
    """A kept input's two texts as a line diff, drawn as an output's lines are: each side's text
    read only where it matches its recorded digest, so each side is said verified."""
    hunks, more = _kept_hunks(a, b)
    out = {"name": name, "media_type": KEPT_KIND, "verified": True, "notes": [], "hunks": hunks}
    if more:
        out["truncated"] = {"more_lines": str(more)}
    return f'<div data-kept-diff id="{_html(kept_anchor(node, name))}">{_render_output(out)}</div>'


def _paired(lines: list[str], pairs, href) -> list[tuple[str, list[str]]]:
    """The node's input lines, each as (its row, the SDK lines it stands for): where a nested run's input is removed on
    run A's side and its place's input added on run B's (`nesting_view.pair_nested`), the two are one row, the SDK's
    two lines folded under it; every other line as it was."""
    from onetrace_console import nesting_view as nv

    out: list[tuple[str, list[str]]] = [("", [s]) for s in lines]
    many = len(pairs) > 1
    for n, (ia, _ha, ib, _hb) in enumerate(pairs, 1):
        at_a = next((i for i, s in enumerate(lines) if s.startswith(f"input run:{ia} ") and " removed" in s), None)
        at_b = next((i for i, s in enumerate(lines) if s.startswith(f"input run:{ib} ") and " added" in s), None)
        if at_a is None or at_b is None:
            continue
        target = href(ia, ib)
        said = _html(nv.NESTED_PAIR_AT.format(n=n) if many else nv.NESTED_PAIR)
        link = f' · <a href="{_html(target)}" data-nested-compare>{_html(nv.NESTED_COMPARE)}</a>' if target else ""
        out[at_a] = (f"<p data-input data-nested-pair>{said}{link}</p>", [lines[at_a], lines[at_b]])
        out[at_b] = ("", [])
    return out


def render_textdiff(doc: dict, pairs: dict | None = None, href=None) -> str:
    """The text diff as the SDK wrote it: a strict reading's result, escaped once, verified only. `pairs`: each step's
    nested-run inputs paired by place (`nesting_view.pairs_at`), each pair one row (`_paired`) linked by `href`."""
    if not doc["shown"]:
        return f'<div data-textdiff="not-shown"><p>{_html(doc["reason"])}</p></div>'
    parts = ['<div data-textdiff="shown">']
    if "first_line" in doc:
        parts.append(f"<p data-first-line>{_html(doc['first_line'])}</p>")
    #: Each stage's diff folded, only the first difference open, so the page is as long as the
    #: change a reader came for; every other stage one click away, its lines as capped as before.
    for node in doc.get("nodes", []):
        from onetrace_console.render import _RESULT_WORDS

        verdict = _RESULT_WORDS.get(node["verdict"], node["verdict"])
        opened = " open" if node["verdict"] == "FIRST DIFFERENCE" else ""
        parts.append(
            f'<details data-node-fold="{_html(node["node"])}"{opened}><summary>'
            f"<h3>{_html(node['node'])} · {_html(verdict)}</h3></summary>"
            f'<article data-node="{_html(node["node"])}">'
        )
        if node.get("presence"):
            parts.append(f"<p>{_html(node['presence'])}</p>")
        parts.append(_settings(node["settings"]))
        from onetrace_console.kept_inputs import KEPT_DIFFS

        kept = {k[0]: k for k in node.get(KEPT_DIFFS) or ()}
        for row, sdk in _paired(node["inputs"], (pairs or {}).get(node["node"], []), href or (lambda a, b: "")):
            if row:
                from onetrace_console.nesting_view import NESTED_LINES

                folded = "".join(f"<p data-input>{_html(s)}</p>" for s in sdk)
                parts.append(
                    f"{row}<details data-nested-lines><summary>{_html(NESTED_LINES)}</summary>{folded}</details>"
                )
                continue
            for s in sdk:
                parts.append(f"<p data-input>{_html(s)}</p>")
                if s in kept:
                    parts.append(_render_kept(node["node"], *kept[s][1:]))
        from onetrace_console.kept_inputs import JSON_DIFFS

        members = node.get(JSON_DIFFS) or {}
        parts.extend(
            _render_output(out, members.get(out["name"]) if out["verified"] is True else None)
            for out in node["outputs"]
        )
        parts.append("</article></details>")
    parts.append("</div>")
    return "".join(parts)
