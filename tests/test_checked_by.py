"""Each check names the verifier that made it, never the one installed when its page is drawn.

1. A new check keeps onetrace-verify's name and version in its stored report, read from the installed package as it ran.
2. The run's page says it, with when, at the top: from the report, not from what is installed.
3. A report stored by console 1.1 or earlier holds no version, and the page says that in its own words.
4. The check of two linked runs keeps and says it too.
5. The released console 1.1.0 (ONETRACE_RELEASED_110_PYTHON) reads a report that holds it as it reads its own.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from html import unescape
from importlib.metadata import version
from pathlib import Path

import pytest

from tests.test_format_03 import _tar

HERE = Path(__file__).resolve().parent
RUN = HERE / "format_05_expect" / "accept" / "A67-expect-not-kept"
AT = "2027-01-11T09:00:00+00:00"
EARLIER = "verifier version not recorded (checked by console 1.1 or earlier)"


@pytest.fixture(autouse=True)
def _installed():
    from tests.test_checks import _require_installed

    _require_installed()


def _stored(store, folder: Path = RUN):
    from onetrace_console.checks import run_and_record
    from onetrace_console.ingest import accept

    return run_and_record(accept(_tar(folder), store).run, store, ran_at=AT)


def _report(run, store) -> dict:
    return json.loads(store.get(run.check_report))


def _with_report(run, store, change):
    """The run with its stored report changed, as another console, or another verifier, would have stored it."""
    from dataclasses import replace

    report = _report(run, store)
    change(report)
    store.put_run(replace(run, check_report=store.put(json.dumps(report).encode("utf-8"))))
    return store.get_run(run.key)


def _head(run, store) -> str:
    from onetrace_console.pages import render_execution

    page = dict(render_execution(run, store, generated_at=AT).pages)["case.html"]
    m = re.search(r'<section data-section="run-head">.*?</section>', page, re.S)
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", m.group(0))))


def test_a_new_check_keeps_the_verifier_that_made_it(store, examined):
    report = _report(_stored(store), store)
    examined(1, "stored report")
    assert report["verifier"] == {"name": "onetrace-verify", "version": version("onetrace-verify")}


def test_the_run_s_page_names_the_report_s_verifier_not_today_s(store, examined):
    run = _stored(store)
    assert f"checked by onetrace-verify {version('onetrace-verify')}" in _head(run, store)
    other = _with_report(run, store, lambda r: r["verifier"].update(version="0.99.0"))
    head = _head(other, store)
    examined(2, "reports, each naming its verifier")
    assert "checked by onetrace-verify 0.99.0" in head and version("onetrace-verify") not in head


def test_a_report_from_console_1_1_or_earlier_says_its_version_was_not_recorded(store, examined):
    run = _with_report(_stored(store), store, lambda r: r.pop("verifier"))
    head = _head(run, store)
    examined(1, "report with no version")
    assert EARLIER in head and version("onetrace-verify") not in head


@pytest.mark.parametrize(
    "held",
    [None, "onetrace-verify 0.11.0", {"name": "onetrace-verify"}, {"version": "0.11.0"}, {"name": 1, "version": 2}],
)
def test_a_verifier_that_is_not_named_in_full_is_not_named(held):
    from onetrace_console.checks import checked_by

    assert checked_by({"verifier": held}) is None


def test_the_plan_s_answer_names_the_report_s_verifier(store, monkeypatch, examined):
    from onetrace_console import pages

    seen = []
    real = pages._checker
    monkeypatch.setattr(pages, "_checker", lambda envelope: seen.append(real(envelope)) or seen[-1])
    run = _with_report(_stored(store), store, lambda r: r["verifier"].update(version="0.99.0"))
    _head(run, store)
    earlier = _with_report(run, store, lambda r: r.pop("verifier"))
    _head(earlier, store)
    examined(len(seen), "readings of who checked")
    assert "onetrace-verify 0.99.0" in seen and None in seen and len(set(seen)) == 2


def test_the_check_of_two_linked_runs_names_its_verifier(tmp_path, examined):
    from onetrace_console import service_link
    from tests.test_service_link import _drawn, _section
    from tests.test_service_link import _store as linked_store

    links = HERE / "format_05_link"
    store, keys = linked_store(tmp_path, {n: links / n for n in ("link-desk", "link-billing")})
    examined(service_link.keep_linked_checks(store), "linked pairs checked")
    said = f"onetrace-verify {version('onetrace-verify')}, given both runs' folders"
    assert said in unescape(_section(_drawn(store, keys["link-billing"])["case.html"], "called-by"))
    key = service_link._pair_key(store, keys["link-desk"], keys["link-billing"])
    record = store.get_kept(service_link.KEPT_KIND, key)
    assert record["verifier"] == {"name": "onetrace-verify", "version": version("onetrace-verify")}
    store.put_kept(service_link.KEPT_KIND, key, {k: v for k, v in record.items() if k != "verifier"})
    section = unescape(_section(_drawn(store, keys["link-billing"])["case.html"], "called-by"))
    assert EARLIER in section and said not in section


CONSOLE_110 = os.environ.get("ONETRACE_RELEASED_110_PYTHON", "")
IN_GATE = bool(os.environ.get("ONETRACE_RELEASE_GATE"))
READ_110 = """
import sys
from pathlib import Path
import onetrace_console
from onetrace_console import records, serve
from onetrace_console.config import Config
from onetrace_console.store import Store
root = Path(sys.argv[1])
store = Store(root / "store")
serve._render_startup_pages(store, root, Config())
(run,) = store.runs()
print(onetrace_console.__version__, run.check_verdict, records.state(run, store), len(store.unreadable_runs))
"""


@pytest.mark.skipif(
    not CONSOLE_110 and not IN_GATE, reason="ONETRACE_RELEASED_110_PYTHON names no released console 1.1.0"
)
def test_console_1_1_reads_a_report_that_names_its_verifier(tmp_path, examined):
    from onetrace_console import records
    from onetrace_console.store import Store

    assert Path(CONSOLE_110).is_file(), f"the released console 1.1.0's Python is not there: {CONSOLE_110!r}"
    store = Store(tmp_path / "root" / "store")
    run = _stored(store)
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    args = [CONSOLE_110, "-I", "-c", READ_110, str(tmp_path / "root")]
    done = subprocess.run(args, env=env, cwd=tmp_path, capture_output=True, text=True, timeout=600)
    examined(1, "report read by console 1.1")
    assert done.returncode == 0 and "Traceback" not in done.stderr, done.stderr[-2000:]
    assert done.stdout.split() == ["1.1.0", run.check_verdict, records.state(run, store), "0"]
    assert (tmp_path / "root" / "pages" / "runs" / run.key / "case.html").is_file()
