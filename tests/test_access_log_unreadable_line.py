"""The access log's chain check where a line can't be read: a line cut short, and a line another
writer wrote over, each answer False, naming the segment file and the line, never raise. Each reason says what it
found, so the check names a damaged log as a damaged log."""

from __future__ import annotations

import pytest

from onetrace_console.access_log import AccessLog


def _log(tmp_path, n: int = 4) -> AccessLog:
    log = AccessLog(tmp_path / "log", max_segment_bytes=10_000_000)
    for i in range(n):
        log.append(principal="anonymous", method="GET", path=f"/p{i}", status=200, now=f"2026-12-10T00:00:0{i}Z")
    return log


def _segment(tmp_path):
    [segment] = sorted((tmp_path / "log").glob("*.jsonl"))
    return segment


def test_a_line_cut_short_answers_false_naming_the_file_and_the_line(tmp_path, examined):
    log = _log(tmp_path)
    segment = _segment(tmp_path)
    lines = segment.read_bytes().split(b"\n")
    lines[2] = lines[2][: len(lines[2]) // 2]
    segment.write_bytes(b"\n".join(lines))
    ok, why = AccessLog(tmp_path / "log", max_segment_bytes=10_000_000).verify_chain()
    examined(1, "log with a cut line")
    assert ok is False
    assert f"{segment.name}: line 3" in why and "cannot be read" in why, why
    assert log is not None


def test_a_line_written_over_another_answers_false_naming_the_file_and_the_line(tmp_path, examined):
    _log(tmp_path)
    segment = _segment(tmp_path)
    data = segment.read_bytes()
    first, second = data.split(b"\n")[0], data.split(b"\n")[1]
    #: A second writer at the first's offset: its line laid over the start of the first, the first's tail left.
    over = second[: len(first) - 5]
    segment.write_bytes(over + data[len(over) :])
    ok, why = AccessLog(tmp_path / "log", max_segment_bytes=10_000_000).verify_chain()
    examined(1, "log with a line over another")
    assert ok is False
    assert f"{segment.name}: line 1" in why, why


@pytest.mark.parametrize("line", [b"[]", b'{"principal": "x"}', b"42"])
def test_a_line_that_is_json_but_not_an_entry_answers_false(tmp_path, line, examined):
    _log(tmp_path, 2)
    segment = _segment(tmp_path)
    segment.write_bytes(segment.read_bytes() + line + b"\n")
    ok, why = AccessLog(tmp_path / "log", max_segment_bytes=10_000_000).verify_chain()
    examined(1, "log with a foreign line")
    assert ok is False and f"{segment.name}: line 3" in why, why
