"""An install line names the wheel the console came from, where pip recorded one, so that a console installed from a
private wheel never tells its user to fetch another build from PyPI (`install_from`). Installed from an index or from
source, the line is the one it always was."""

from __future__ import annotations

import json

import pytest

from onetrace_console import install_from

WHEEL = "file:///C:/Users/someone/Downloads/onetrace_console-1.1.1-py3-none-any.whl"


class _Dist:
    def __init__(self, said):
        self.said = said

    def read_text(self, name):
        assert name == "direct_url.json"
        return self.said


@pytest.fixture
def recorded(monkeypatch):
    from importlib import metadata

    def put(doc):
        said = None if doc is None else json.dumps(doc)
        monkeypatch.setattr(metadata, "distribution", lambda name: _Dist(said))

    return put


def test_a_console_installed_from_a_wheel_file_names_that_file(recorded, examined):
    recorded({"url": WHEEL, "archive_info": {"hashes": {"sha256": "0" * 64}}})
    examined(3, "install lines")
    assert install_from.line() == f'pip install "onetrace-console @ {WHEEL}"'
    assert install_from.line("otlp") == f'pip install "onetrace-console[otlp] @ {WHEEL}"'
    assert "pypi" not in install_from.line("neighbours").lower()


@pytest.mark.parametrize(
    "doc",
    [
        None,
        {"url": "file:///home/someone/onetrace-console", "dir_info": {"editable": True}},
        {"url": "https://files.example/onetrace_console-1.1.0-py3-none-any.whl", "archive_info": {}},
        {"url": "file:///tmp/onetrace_console-1.1.0.tar.gz", "archive_info": {}},
    ],
)
def test_from_an_index_or_from_source_the_line_is_as_it_was(recorded, doc, examined):
    recorded(doc)
    examined(2, "install lines")
    assert install_from.line() == "pip install onetrace-console"
    assert install_from.line("otlp") == 'pip install "onetrace-console[otlp]"'


def test_an_unreadable_record_reads_as_an_index_install(recorded, monkeypatch, examined):
    from importlib import metadata

    monkeypatch.setattr(metadata, "distribution", lambda name: _Dist("{not json"))
    examined(1, "install line")
    assert install_from.line() == "pip install onetrace-console"
