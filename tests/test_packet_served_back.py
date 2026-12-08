"""A run's kept approval packet is served back with its record, so a fetched copy reads the packet row as the original.

onetrace 0.11 keeps the approval packet a decision reached (`authorization/<receipt stem>/approval-<n>.json`) beside a
step that keeps its inputs, and onetrace-verify reads it: the row "decisions: approval presented, the kept packet" is
PASS where the packet's digest is the one the decision recorded, and NOT-RUN where no packet is there.

1. A run recorded here keeps one packet and one input; the verifier reads its packet row PASS.
2. Delivered to a console and fetched back as `GET /runs/<key>/record.tar`, on a local console and on a public one, the
   copy holds the packet byte for byte, its `SHA256SUMS` line is the original's, and the verifier reads the copy's
   packet row PASS, as on the original. The public copy leaves out the kept input text, as it does for every run.
3. A record served without the packet is caught: its copy reads the row NOT-RUN.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from tests.test_checks import _require_installed
from tests.test_kept_inputs import _members, _record

ROW = "decisions: approval presented, the kept packet"
PACKET = "authorization/02-pay/approval-1.json"
#: An approval packet in onedoor's form: every value a string.
PACKET_BODY = {
    "action": "pay",
    "amount_eur": "1200.00",
    "format": "onedoor-approval-packet/1",
    "payee": "ACME Supplies",
}


def _emit(folder: Path) -> Path:
    """A run the SDK writes: `pay` keeps its `request` input, and cites one decision with the packet its approval
    reached, as onedoor gives both."""
    import onetrace as ot
    from onetrace.approval_packet import packet_digest
    from onetrace.emit import Instrument

    from onetrace_console.demo_store.onedoor_demo import Issuer

    issuer = Issuer()
    raw = json.dumps(PACKET_BODY, sort_keys=True, separators=(",", ":")).encode("utf-8")
    presented = {
        "packet_digest": packet_digest(PACKET_BODY),
        "packet_format": "onedoor-approval-packet/1",
        "basis": "presented",
        "renderer": "onedoor-demo/1.0.0",
    }

    @ot.stage("pay", instrument=Instrument("payer", "policy", "1.0.0", {"x": "1"}), keep_inputs=["request"])
    def pay(request):
        ot.current_stage().decision(
            issuer.decide("packet-run/pay/1", "permit"), approval_presented=presented, packet=raw
        )
        return "paid"

    @ot.run(str(folder), stages=["pay"])
    def pipeline(request):
        return pay(request)

    pipeline("pay ACME Supplies 1200.00")
    return folder


def _packet_rows(folder: Path) -> list[tuple[str, str]]:
    """The verifier's packet rows on a run folder: (result, detail) each."""
    from onetrace_console.compare import utf8_env

    done = subprocess.run(
        [sys.executable, "-m", "onetrace_verify.cli", "--json", "MANIFEST.json"],
        cwd=folder,
        capture_output=True,
        text=True,
        env=utf8_env(),
    )
    return [(r["result"], r["detail"]) for r in json.loads(done.stdout)["rows"] if r["name"] == ROW]


def _laid_out(members: dict[str, bytes], folder: Path) -> Path:
    for name, blob in members.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(blob)
    return folder


def _sums_line(sums: bytes, name: str) -> list[str]:
    return [line for line in sums.decode("utf-8").splitlines() if line.endswith("  " + name)]


@pytest.fixture
def written(tmp_path):
    _require_installed()
    return _emit(tmp_path / "run")


def test_the_original_keeps_its_packet_and_reads_the_packet_row_pass(written, examined):
    rows = _packet_rows(written)
    examined(len(rows), "packet rows on the original")
    assert (written / PACKET).is_file() and [r for r, _ in rows] == ["PASS"], rows


@pytest.mark.parametrize("public", [False, True], ids=["local", "public"])
def test_a_fetched_copy_holds_the_packet_and_reads_the_packet_row_as_the_original(
    server, written, monkeypatch, tmp_path, public, examined
):
    from tests.test_stage_pages import _delivery

    members = _members(_record(server, written, monkeypatch, public=public))
    copy = _laid_out(members, tmp_path / "fetched")
    rows = _packet_rows(copy)
    examined(len(rows), "packet rows on the fetched copy")
    assert members.get(PACKET) == (written / PACKET).read_bytes(), sorted(members)
    sent = _members(_delivery(written))
    assert _sums_line(members["SHA256SUMS"], PACKET) == _sums_line(sent["SHA256SUMS"], PACKET) != []
    assert rows == _packet_rows(written) and [r for r, _ in rows] == ["PASS"], rows
    #: The kept input text goes with a local console's record and is left out of a public one's, as for every run.
    assert any(n.startswith("inputs/") for n in members) is not public, sorted(members)


def test_sabotage_a_record_served_without_its_packet_reads_not_run(server, written, monkeypatch, tmp_path, examined):
    import io
    import tarfile

    import onetrace_console.ingest as ingest

    real = ingest.bundle

    def without_packet(run, store, **kw):
        with tarfile.open(fileobj=io.BytesIO(real(run, store, **kw))) as tar:
            kept = {m.name: tar.extractfile(m).read() for m in tar.getmembers() if m.name != PACKET}
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as tar:
            for name, blob in kept.items():
                info = tarfile.TarInfo(name)
                info.size = len(blob)
                tar.addfile(info, io.BytesIO(blob))
        return buf.getvalue()

    monkeypatch.setattr(ingest, "bundle", without_packet)
    members = _members(_record(server, written, monkeypatch, public=False))
    rows = _packet_rows(_laid_out(members, tmp_path / "fetched"))
    examined(len(rows), "packet rows on a copy served without its packet")
    assert PACKET not in members and [r for r, _ in rows] == ["NOT-RUN"], rows
