"""One console on a folder store: the Helm chart replaces its console with `strategy: Recreate`.

A folder store is one console's (`storage.backend=folder`, with `replicaCount=1` on a ReadWriteOnce claim). A rolling
update starts the new console before the old one stops, so for a while two consoles would hold one store root; Recreate
stops the old one first. A store the replicas share (s3, azure) keeps the rolling update.
"""

from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEPLOYMENT = REPO / "deploy" / "helm" / "onetrace-console" / "templates" / "deployment.yaml"

RECREATE = """  replicas: {{ .Values.replicaCount }}
  {{- if eq .Values.storage.backend "folder" }}
  # One console on a folder store: the old console stops before the new one starts, so two never hold the store root.
  strategy:
    type: Recreate
  {{- end }}
"""


def test_a_folder_store_s_deployment_is_recreated_never_rolled(examined):
    text = DEPLOYMENT.read_text(encoding="utf-8")
    examined(1, "the chart's deployment template")
    assert RECREATE in text
    assert text.count("strategy:") == 1


def test_the_runbook_says_so(examined):
    text = " ".join((REPO / "deploy" / "helm" / "README.md").read_text(encoding="utf-8").split())
    examined(1, "the Helm runbook")
    assert (
        "with `strategy: Recreate`, the old one stopped before the new one starts, so two never hold the store root"
        in text
    )
