"""A run that broke a rule, with its record intact, is not a run whose record contradicts itself.

onetrace-verify's FAIL covers both: a file that differs from the record, and an expectation the run did not meet. Its
`--json` rows say which a row is about (`about`: `record` or `run`). Where every row that failed is about the run, the
run reads "Rule broken": the record is intact, and the rule is named.

The runs are recorded ones that each broke an expectation (`tests/format_05_expect`). The verifier installed here does
not write `about` yet, so these tests add it to the rows it prints, as its next release is to write it: `run` for an
expectation's row, `record` for every other.

1. Such a run reads the same on its page, in the lists, on the Overview and as an incident of its own kind.
2. A run whose record is broken too, or one with a row that does not say what it is about, reads as before.
3. Without the mark nothing changes: a run checked by an earlier verifier keeps its words.
4. It is amber, never the red of a record that does not hold.
5. The released console 1.1 (its own environment, named by ONETRACE_RELEASED_110_PYTHON), started over a store that holds
   such a run, says it can't read that one record and why, draws every other run, and leaves the store as it was.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from onetrace_console import held
from tests import rule_rows
from tests.test_format_03 import _tar

#: Held in this build, switched off and unreachable (`held.RULE_BROKEN`): these tests read a run that broke a rule, which reads as it did in 1.1. tests/test_held_features.py holds that.
pytestmark = pytest.mark.skipif(not held.RULE_BROKEN, reason="held in this build: held.RULE_BROKEN is off")

HERE = Path(__file__).resolve().parent / "format_05_expect"
AT = "2027-01-11T09:00:00+00:00"
SAID = 'The record is intact. The run broke 1 rule: "score.low".'


@pytest.fixture(autouse=True)
def _installed():
    from tests.test_checks import _require_installed

    _require_installed()


@pytest.fixture
def marked(monkeypatch):
    def mark(about=rule_rows.expected):
        rule_rows.mark(monkeypatch, about)

    return mark


def _stored(folder: Path, store):
    from onetrace_console.checks import run_and_record
    from onetrace_console.ingest import accept

    got = accept(_tar(folder), store)
    assert getattr(got, "run", None) is not None, getattr(got, "body", got)
    return run_and_record(got.run, store, ran_at=AT)


def _pages(run, store) -> dict[str, str]:
    from onetrace_console.pages import render_execution

    return dict(render_execution(run, store, generated_at=AT).pages)


def _text(html: str) -> str:
    from html import unescape

    return re.sub(
        r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(style|script).*?</\1>", "", html, flags=re.S)))
    )


def test_the_state_and_the_verdict_are_the_run_s_own(store, marked, examined):
    from onetrace_console import records
    from onetrace_console.checks import RULE_BROKEN, VERDICTS

    marked()
    run = _stored(HERE / "expect-record", store)
    examined(1, "run that broke a rule")
    assert run.check_verdict == RULE_BROKEN and RULE_BROKEN in VERDICTS
    assert records.state(run, store) == records.RULE_BROKEN
    assert store.get_run(run.key).check_verdict == RULE_BROKEN
    assert records.broken_rules(run, store) == ("score.low",)


def test_the_run_s_page_says_the_record_is_intact_and_names_the_rule(store, marked, examined):
    marked()
    pages = _pages(_stored(HERE / "expect-record", store), store)
    examined(len(pages), "pages")
    case = _text(pages["case.html"])
    assert SAID in case
    for name, page in pages.items():
        for wrong in ("Contradicts its record", "contradicts itself", "does not hold up", "Records agree: yes"):
            assert wrong not in _text(page), (name, wrong)


def test_it_raises_an_incident_of_its_own_kind_that_quotes_the_rule_s_row(store, marked, examined):
    from onetrace_console import incidents

    marked()
    run = _stored(HERE / "expect-record", store)
    raised = [i for i in incidents.derive(store) if i.subject == run.key]
    examined(len(raised), "incidents")
    assert [i.rule for i in raised] == ["I-RULE-BROKEN"]
    assert raised[0].quoted == "[FAIL   ] expect score.low -- 9 is outside [0, 5]"


def test_two_rules_are_both_named():
    from onetrace_console.records import broken_said

    assert broken_said(("a", "b")) == 'The record is intact. The run broke 2 rules: "a" and "b".'
    assert broken_said(("a", "b", "c")) == 'The record is intact. The run broke 3 rules: "a", "b" and "c".'


def _with_a_changed_output(tmp_path: Path) -> Path:
    folder = tmp_path / "changed"
    shutil.copytree(HERE / "expect-record", folder)
    artifact = next(p for p in sorted((folder / "artifacts").rglob("*")) if p.is_file())
    artifact.write_bytes(artifact.read_bytes() + b" ")
    return folder


def test_a_broken_record_is_never_a_broken_rule(store, marked, tmp_path, examined):
    from onetrace_console import incidents, records
    from onetrace_console.checks import CONTRADICTS

    marked()
    run = _stored(_with_a_changed_output(tmp_path), store)
    examined(1, "run whose output changed and that broke a rule")
    assert run.check_verdict == CONTRADICTS and records.state(run, store) == records.NO
    assert [i.rule for i in incidents.derive(store) if i.subject == run.key] == ["I-CONTRADICTS"]


@pytest.mark.parametrize(
    "about",
    [
        lambda name: None,
        lambda name: "run" if name.startswith("expect ") else None,
        lambda name: None if name.startswith("expect ") else "record",
        lambda name: "something else",
    ],
    ids=["no row says", "only the failed row says", "the failed row does not say", "a word not known"],
)
def test_a_row_that_does_not_say_what_it_is_about_changes_nothing(store, marked, about, examined):
    from onetrace_console import records
    from onetrace_console.checks import CONTRADICTS

    marked(about)
    run = _stored(HERE / "expect-record", store)
    examined(1, "run")
    assert run.check_verdict == CONTRADICTS and records.state(run, store) == records.NO


def test_its_word_and_its_flag_go_with_its_colour_wherever_it_is_drawn(examined):
    """Its amber is Differs' too, so the colour never says it alone: the chip and the pill carry the word and the icon,
    and a pipeline's mark has a shape no other state has."""
    from onetrace_console import chips, pipeline_pages, records

    drawn = (chips.chip(chips.BY_SLUG["rule-broken"]), chips.pill(records.CHIP_WORD[records.RULE_BROKEN], tone="cc"))
    examined(len(drawn) + 1, "ways it is drawn")
    for html in drawn:
        assert "Rule broken" in html and 'data-icon="flag"' in html, html
    shapes = pipeline_pages.MARK_SHAPES
    assert set(shapes) == set(records.STATES) and len(set(shapes.values())) == len(shapes)


def test_every_table_of_states_holds_the_new_one(examined):
    from onetrace_console import chips, compare_view, home, pipeline_pages, records, tones, views

    tables = (records.LABEL, records.CHIP_WORD, records.COUNTED, home.RECORDS_TALLY, pipeline_pages.MARK_SHAPES)
    tables += (views.RUN_SAID, views.RUN_PLAIN, compare_view.RECORD_STATE, tones.RUNG)
    examined(len(tables), "tables")
    for state in records.STATES:
        assert all(state in t for t in tables), state
    assert set(records.CHIP.values()) <= {c.slug for c in chips.CHIPS}


def test_it_is_amber_and_a_broken_record_alone_is_red(store, marked, examined):
    from onetrace_console import chips, tones

    marked()
    page = _pages(_stored(HERE / "expect-record", store), store)["case.html"]
    line = re.search(r'<p data-section="integrity" data-tone="([a-z]+)"', page)
    examined(4, "tones")
    assert line and line.group(1) == "cc"
    tables = ((tones.RUNG, "rule-broken", "no"), (tones.ATTENTION, "rule-broken", "contradicts"))
    tables += ((tones.INCIDENT, "I-RULE-BROKEN", "I-CONTRADICTS"),)
    for table, rule, record in tables:
        assert (tones.tone(table, rule), tones.tone(table, record)) == ("cc", "bad")
    chip = {c.slug: c for c in chips.CHIPS}
    assert (chip["rule-broken"].colour, chip["rule-broken"].icon) == ("differs", "flag")
    assert chip["contradicts"].colour == "bad"


CONSOLE_110 = os.environ.get("ONETRACE_RELEASED_110_PYTHON", "")
#: Set by the release gate, which provides that environment: there the test fails without it, and never skips.
IN_GATE = bool(os.environ.get("ONETRACE_RELEASE_GATE"))
#: What console 1.1 does at start with a store, then its reading of one run by its key.
START_110 = """
import sys
from pathlib import Path
import onetrace_console
from onetrace_console import serve
from onetrace_console.config import Config
from onetrace_console.store import Store, StoreError

root, key = Path(sys.argv[1]), sys.argv[2]
store = Store(root / "store")
serve._render_startup_pages(store, root, Config())
print("version", onetrace_console.__version__)
print("runs", len(store.runs()))
print("unreadable", *store.unreadable_runs)
try:
    store.get_run(key)
except StoreError as e:
    print("refused", e)
"""


def _tree(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


@pytest.mark.skipif(
    not CONSOLE_110 and not IN_GATE, reason="ONETRACE_RELEASED_110_PYTHON names no released console 1.1.0"
)
def test_console_1_1_says_it_cannot_read_the_run_and_changes_nothing(tmp_path, marked, examined):
    from onetrace_console.store import Store

    assert Path(CONSOLE_110).is_file(), f"the released console 1.1.0's Python is not there: {CONSOLE_110!r}"
    marked()
    root = tmp_path / "root"
    store = Store(root / "store")
    broke, other = _stored(HERE / "expect-record", store), _stored(HERE / "accept" / "A67-expect-not-kept", store)
    before = _tree(root / "store")
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    done = subprocess.run(
        [CONSOLE_110, "-I", "-c", START_110, str(root), broke.key],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=600,
    )
    examined(2, "runs in a store console 1.1 starts over")
    assert done.returncode == 0 and "Traceback" not in done.stderr, done.stderr[-3000:]
    said = dict(line.split(" ", 1) for line in done.stdout.splitlines())
    why = "`check_verdict` is 'rule_broken', not one of ['holds', 'contradicts', 'could_not_check']"
    assert said["version"] == "1.1.0" and said["runs"] == "1", done.stdout
    assert why in said["unreadable"] and why in said["refused"], done.stdout
    pages = root / "pages"
    assert (pages / "runs" / other.key / "case.html").is_file(), "the other run's page was not drawn"
    listed = " ".join(_text(p.read_text(encoding="utf-8")) for p in sorted(pages.glob("*.html")))
    assert "rule_broken" in listed, "no list says which record could not be read, and why"
    assert _tree(root / "store") == before, "console 1.1 changed the store"
