"""The Helm chart mounts the audit log's heads where its example puts them.

The console refuses `audit.head_location` on the store's own volume, and in a folder that isn't there (`audit`): the
heads are a second, separate copy of the log's tail. The chart's example names `/audit-heads/heads.jsonl`; the chart
mounts a second volume claim there, `auditHeads.claimName`, where one is named, and never under `/data`.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CHART = REPO / "deploy" / "helm" / "onetrace-console"
DEPLOYMENT = CHART / "templates" / "deployment.yaml"

MOUNT = """            {{- if .Values.auditHeads.claimName }}
            - name: audit-heads
              mountPath: /audit-heads
            {{- end }}
"""
VOLUME = """        {{- if .Values.auditHeads.claimName }}
        - name: audit-heads
          persistentVolumeClaim:
            claimName: {{ .Values.auditHeads.claimName }}
        {{- end }}
"""


def test_the_chart_mounts_a_second_volume_for_the_heads_where_a_claim_is_named(examined):
    text = DEPLOYMENT.read_text(encoding="utf-8")
    examined(1, "the chart's deployment template")
    assert MOUNT in text and VOLUME in text


def test_the_example_puts_the_heads_under_that_mount_never_under_the_store(examined):
    values = (CHART / "values.yaml").read_text(encoding="utf-8")
    examples = re.findall(r"audit\.head_location: '\"([^\"]+)\"'", values)
    runbook = " ".join((REPO / "deploy" / "helm" / "README.md").read_text(encoding="utf-8").split())
    examined(len(examples), "the values file's examples of audit.head_location")
    assert examples == ["/audit-heads/heads.jsonl"]
    assert re.search(r"^auditHeads:\n  claimName: \"\"$", values, re.M)
    assert (
        "with a second volume claim for the heads as `auditHeads.claimName`, which the chart mounts at `/audit-heads`"
        in runbook
    )
    assert not any(e.startswith("/data") for e in examples)
