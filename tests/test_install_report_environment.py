"""pip's install report is kept without its `environment` block, the rest as pip wrote it.

That block records the build host (its kernel's release and version, its platform), so with it two builds of one
commit on two hosts made two images. (The images' file modes and the build recipe are
tests/test_image_digest_inputs.py's, which reads the Dockerfiles and the guide.)
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


SAMPLE = {
    "version": "1",
    "pip_version": "25.0.1",
    "install": [
        {
            "download_info": {
                "url": "https://files.pythonhosted.org/packages/aa/bb/onetrace-0.11.0-py3-none-any.whl",
                "archive_info": {"hashes": {"sha256": "0" * 64}},
            },
            "is_direct": False,
            "requested": True,
            "metadata": {"name": "onetrace", "version": "0.11.0"},
        }
    ],
    "environment": {
        "implementation_name": "cpython",
        "os_name": "posix",
        "platform_release": "5.15.167.4-microsoft-standard-WSL2",
        "platform_version": "#1 SMP Tue Nov 5 00:21:55 UTC 2024",
        "sys_platform": "linux",
    },
}


def _install_pinned():
    spec = importlib.util.spec_from_file_location("_install_pinned_under_test", ROOT / "tools" / "install_pinned.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_install_report_is_written_without_its_environment_block_and_the_rest_kept(tmp_path):
    report = tmp_path / "onetrace-console-install-report.json"
    report.write_text(json.dumps(SAMPLE, indent=2), encoding="utf-8")
    strip = getattr(_install_pinned(), "without_environment", None)
    assert strip is not None, "tools/install_pinned.py drops the report's environment block after pip writes it"
    strip(report)
    got = json.loads(report.read_text(encoding="utf-8"))
    assert "environment" not in got
    assert got == {k: v for k, v in SAMPLE.items() if k != "environment"}
    assert "WSL2" not in report.read_text(encoding="utf-8")
