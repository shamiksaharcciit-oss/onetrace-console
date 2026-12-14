"""Not observed, not recorded, and not run are three answers, each said only where it is true.

- **Not observed**: the record says the recorder could not see the value. The console says so only where the record
  does, with the record's reason beside it, as a chip of its own.
- **Not recorded**: the record holds nothing about it, and gives no reason.
- **Not run**: the verifier did not run a row.
"""

from __future__ import annotations

import re

import pytest

CHIP = 'data-chip="not-observed"'


def _text(html: str) -> str:
    from html import unescape

    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", html))).strip()


def test_it_is_a_chip_of_the_glossary_s_table_apart_from_not_run_and_not_recorded(examined):
    from onetrace_console import chips, glossary_page

    three = [chips.TABLE[w] for w in ("Not observed", "Not recorded", "Not run")]
    examined(len(three), "chips told apart")
    assert three[0] in chips.CHIPS
    for field in ("slug", "word", "icon", "meaning"):
        assert len({getattr(c, field) for c in three}) == 3, field
    assert 'data-chip="not-observed"' in glossary_page.body()


@pytest.mark.parametrize(
    ("said", "reason"),
    [("not observed", ""), ("not observed: git was not found", "git was not found")],
)
def test_the_record_s_words_are_the_chip_and_its_reason_beside_it(said, reason):
    from onetrace_console import chips

    html = chips.not_observed(said)
    assert CHIP in html and _text(html) == ("Not observed " + reason).strip()
    assert (not reason) or 'data-words="record"' in html


@pytest.mark.parametrize("said", ["", "not recorded", "observed", "declared, not observed", "not observedly", "abc123"])
def test_any_other_words_are_not_it(said):
    from onetrace_console import chips

    assert chips.not_observed(said) is None


def test_a_commit_the_recorder_could_not_read_is_the_chip_with_its_reason():
    from onetrace_console.code_line import _commit

    html = _commit("not observed: git was not found")
    assert CHIP in html and _text(html) == "Not observed git was not found"


def test_a_boundary_of_that_kind_is_the_chip_and_any_other_kind_its_own_words(examined):
    from onetrace_console.auto_panel import run_section

    bounds = [
        {"name": "hermes.tool_call", "kind": "not observed", "note": "tools another plugin calls"},
        {"name": "hermes.model_call", "kind": "sanitized payload", "note": "long strings are cut"},
    ]
    html = run_section({"boundaries": bounds}, [], None)
    #: A row each, in the recorder's table: the chip in its Status column, the record's note in its own.
    rows = re.findall(r"<tr data-auto-boundary>.*?</tr>", html, re.S)
    examined(len(rows), "boundaries")
    assert CHIP in rows[0] and "tools another plugin calls" in _text(rows[0])
    assert CHIP not in rows[1] and "sanitized payload" in rows[1]


def test_a_store_s_version_says_which_of_the_two_it_is(examined):
    """The format gives a version the store did not report as `not observed`; a member that is not there was not recorded."""
    from onetrace_console import memory_view, store_state

    entry = {"store": "s", "store_kind": "k", "key": "a"}
    step = {"index": "1", "name": "recall"}
    seen = memory_view._row(step, "read", {**entry, "version": "not observed"}, "x.html")
    absent = memory_view._row(step, "read", entry, "x.html")
    examined(4, "versions")
    assert CHIP in seen
    assert CHIP not in absent.rsplit("<td>", 1)[1] and "not recorded" in absent.rsplit("<td>", 1)[1]
    assert CHIP in store_state._version({"version": "not observed"})
    assert CHIP not in store_state._version({}) and "not recorded" in store_state._version({})


def test_a_value_with_no_digest_and_no_reason_was_not_recorded():
    from onetrace_console.memory_view import _value

    assert _value({}) == "not recorded"
    assert CHIP in _value({"digest_status": "not observed: the store gives no bytes"})


OBSERVED = {"status": "observed", "value": "12"}
UNSEEN = {"status": "not observed", "source": "the provider gives none"}


def test_token_counts_keep_the_record_s_word(examined):
    from onetrace_console import usage

    receipt = {
        "model_usage": [
            {"record": "a", "input_tokens": OBSERVED, "output_tokens": UNSEEN, "cost": UNSEEN},
            {"record": "b", "input_tokens": UNSEEN, "output_tokens": UNSEEN},
        ]
    }
    got = usage.entries(receipt)
    examined(len(got), "usage entries")
    assert got[0]["output_tokens"] == usage.NOT_OBSERVED == got[0]["cost"]
    assert got[0]["total_tokens"] is None and got[1]["cost"] is None
    (row,) = usage.totals({"m": got})
    assert row["input_tokens"].startswith("12 (")
    assert row["output_tokens"] == usage.NOT_OBSERVED
    assert row["total_tokens"] == usage.NOT_RECORDED
    (all_unseen,) = usage.totals({"m": got[:1]})
    assert (all_unseen["cost"], row["cost"]) == (usage.NOT_OBSERVED, "")
    table = usage.table([all_unseen], "usage")
    assert table.count(CHIP) == 2 and 'data-usage="no-cost"' in table
