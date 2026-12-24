"""The button's checks after a deployment (deploy/azure-button/RUN.md) read each resource the way the Azure CLI returns it.

A deployment's fields are under `properties`; a deployment script's are at the top level, and its log comes as a list
(`{"value": [{"log": ...}]}`). A deployment script read with `--query properties.…` or `--query log` reads nothing,
and an empty read can pass for a check. So:

1. RUN.md reads the template's hash first, the images step's `outputs`, and the jobs step's `value[0].log`.
2. The scripts it names are the template's.
3. No tracked text in the repository reads a deployment script by `properties.` or a bare `log`.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUN = ROOT / "deploy" / "azure-button" / "RUN.md"
TEXT = (".md", ".ps1", ".sh", ".txt", ".yml", ".yaml")
SCRIPT_READ = re.compile(r"az deployment-scripts (show-log|show)\b[^\n]*?--query\s+(\"[^\"]*\"|'[^']*'|\S+)")


def _reads(text: str) -> list[tuple[str, str]]:
    return [(verb, query.strip("\"'")) for verb, query in SCRIPT_READ.findall(text)]


def _wrong(text: str) -> list[tuple[str, str]]:
    return [(v, q) for v, q in _reads(text) if q.startswith("properties.") or (v == "show-log" and q == "log")]


def test_run_md_reads_the_hash_first_then_each_script_as_the_cli_returns_it(examined):
    assert RUN.is_file(), "no deploy/azure-button/RUN.md"
    text = RUN.read_text(encoding="utf-8")
    examined(len(_reads(text)), "deployment-script reads in RUN.md")
    assert _reads(text) == [("show", "outputs.fingerprints"), ("show-log", "value[0].log")]
    queries = re.findall(r"--query (\S+)", text)
    assert queries[0] == "properties.templateHash", queries
    assert "metadata._generator.templateHash" in text


def test_the_scripts_run_md_names_are_the_templates(examined):
    assert RUN.is_file(), "no deploy/azure-button/RUN.md"
    text = RUN.read_text(encoding="utf-8")
    names = re.findall(r"--name <name>(-[a-z-]+)", text)
    examined(len(names), "script names")
    assert names == ["-images", "-start-jobs"]
    button = (ROOT / "deploy" / "azure-button" / "main.bicep").read_text(encoding="utf-8")
    bicep = (ROOT / "deploy" / "bicep" / "main.bicep").read_text(encoding="utf-8")
    assert "name: '${name}-images'" in button and "name: '${name}-start-jobs'" in bicep


def test_no_tracked_text_reads_a_deployment_script_by_properties_or_a_bare_log(examined):
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    texts = [f for f in files if f.endswith(TEXT) and (ROOT / f).is_file()]
    examined(len(texts), "tracked text files")
    found = {f: _wrong((ROOT / f).read_text(encoding="utf-8", errors="replace")) for f in texts}
    assert {f: w for f, w in found.items() if w} == {}


def test_sabotage_each_wrong_read_is_named():
    for line, wrong in (
        (
            "az deployment-scripts show --name x-images --query properties.outputs -o json",
            ("show", "properties.outputs"),
        ),
        ("az deployment-scripts show-log --name x-start-jobs --query log -o tsv", ("show-log", "log")),
        ('az deployment-scripts show-log --name x --query "properties.log"', ("show-log", "properties.log")),
    ):
        assert _wrong(line) == [wrong], line
    assert _wrong("az deployment-scripts show --name x-images --query outputs -o json") == []
    assert _wrong("az deployment group show --name d --query properties.outputs.appUrl.value") == []
