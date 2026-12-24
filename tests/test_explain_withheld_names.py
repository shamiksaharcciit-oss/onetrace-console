"""An Explain claim never names a file under inputs/ that no receipt lists: before a claim's text is drawn, on the
comparison page or the run's AI reading card, each such name is replaced by the run page's own words for it
(`kept_inputs.WITHHELD_NAME`). The model read the runs as laid out, so its words can carry a name the run page never
shows (tests/test_kept_inputs.py: such files are counted, never named)."""

from __future__ import annotations

import json
import re

from tests.test_explain_panel import _diff, _panel, pair  # noqa: F401  (pair: a fixture)
from tests.test_kept_inputs import _stem, _stored, written  # noqa: F401  (written: a fixture)

STRAY = "inputs/draft-1/stray-notes.json"


def test_the_names_withheld_are_the_files_the_run_page_counts(written, store, examined):  # noqa: F811
    from onetrace_console import kept_inputs
    from onetrace_console.stage_pages import _files, _steps

    stem = _stem(written, "draft")
    (written / "inputs" / stem / "stray.json").write_bytes(b'"a stray secret"')
    (written / "inputs" / "elsewhere").mkdir()
    (written / "inputs" / "elsewhere" / "x.json").write_bytes(b'"another stray secret"')
    run = _stored(written, store)
    files, steps = _files(run, store), _steps(run, store)
    names = kept_inputs.unlisted_names(files, steps)
    examined(1, "a run with two unlisted files and one listed")
    assert (sorted(n.replace("\\", "/") for n in names), kept_inputs.unlisted_count(files, steps)) == (
        sorted([f"inputs/{stem}/stray.json", "inputs/elsewhere/x.json"]),
        2,
    )


def test_a_name_is_replaced_with_either_separator_and_nothing_else_is(examined):
    from onetrace_console import kept_inputs

    said = f"It read {STRAY} and {STRAY.replace('/', chr(92))}, then inputs/draft-1/question.json."
    examined(1, "a claim naming one unlisted file twice and a listed one once")
    assert kept_inputs.withhold_names(said, {STRAY}) == (
        f"It read {kept_inputs.WITHHELD_NAME} and {kept_inputs.WITHHELD_NAME}, then inputs/draft-1/question.json."
    )


def _explanation(store, comparison, config, tmp_path, text: str) -> None:
    """A model's reply holding `text`, through onetrace-explain itself (its post-check), as the panel tests make one."""
    from onetrace_console import explain
    from tests.test_explain_panel import _model

    reply = tmp_path / "reply.json"
    reply.write_text(
        json.dumps({"claims": [{"text": text, "kind": explain.KIND_ORDER[1], "cites": ["node/load#1"]}], "checks": []}),
        encoding="utf-8",
    )
    _model(config, f"fake:{reply}")
    explain.explain(comparison, store, send=True)


def test_a_claim_naming_an_unlisted_file_is_drawn_with_the_name_withheld(pair, monkeypatch, tmp_path, examined):  # noqa: F811
    from onetrace_console import ai_card, explain, kept_inputs

    store, comparison, config = pair
    monkeypatch.setattr(explain, "_unlisted_in", lambda comparison, store: {STRAY}, raising=False)
    #: onetrace-explain's post-check drops a claim quoting a value its cites don't hold, a path among them; a recorded
    #: explanation is taken as the command wrote it, and its claim's words made to name the file, as an explanation
    #: written otherwise (an older command, another post-check) could. The console's rule holds whatever wrote it.
    _explanation(store, comparison, config, tmp_path, "The `load#1` step reads the same on both sides.")
    recorded = explain.explanations

    def naming(store, key):
        return [
            {**e, "claims": [{**c, "text": f"The candidate read {STRAY} before it answered."} for c in e["claims"]]}
            for e in recorded(store, key)
        ]

    monkeypatch.setattr(explain, "explanations", naming)
    (e,) = explain.explanations(store, comparison.key)
    assert [c["text"] for c in e["claims"]] == [f"The candidate read {STRAY} before it answered."], "as written"
    panel = _panel(_diff(store, comparison))
    drawn = re.findall(r"<p data-claim-text>(.*?)</p>", panel, re.S)
    card = ai_card.reading(store, comparison, public=False)
    examined(2, "the comparison page's claim and the AI card's")
    assert (drawn, [c["text"] for c in card[0]["claims"]] if card else None) == (
        [f"The candidate read {kept_inputs.WITHHELD_NAME} before it answered."],
        [f"The candidate read {kept_inputs.WITHHELD_NAME} before it answered."],
    )
    assert STRAY not in panel
