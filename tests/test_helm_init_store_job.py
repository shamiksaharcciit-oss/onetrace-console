"""The chart's init-store Job (`deploy/helm/onetrace-console/templates/init-store-job.yaml`): before the first install,
a one-off Job runs `onetrace-console init-store /data` with the replicas' own image, user and store, so the store's
device key is there before any replica starts. Helm runs it as a pre-install hook, once; it doesn't retry a refusal,
and an install onto a store that already holds a key turns it off by `initStore.enabled: false`. Read as text here,
as the deployment's template is; rendered in CI (`deploy-check.yml`)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

REPO = Path(__file__).resolve().parent.parent
CHART = REPO / "deploy" / "helm" / "onetrace-console"
JOB = CHART / "templates" / "init-store-job.yaml"
DEPLOYMENT = CHART / "templates" / "deployment.yaml"


def _text() -> str:
    return JOB.read_text(encoding="utf-8")


def test_the_job_is_a_pre_install_hook_run_once():
    text = _text()
    assert "kind: Job" in text
    assert '"helm.sh/hook": pre-install' in text
    assert '"helm.sh/hook-delete-policy": before-hook-creation' in text
    assert re.search(r"^\s+backoffLimit: 0$", text, re.M), "a refusal is final: no retry"
    assert re.search(r"^\s+restartPolicy: Never$", text, re.M)


def test_it_runs_init_store_against_the_replicas_store_root():
    text = _text()
    assert 'command: ["python", "-m", "onetrace_console", "init-store", "/data"]' in text
    assert "mountPath: /data" in text
    assert "claimName: {{ .Values.data.claimName }}" in text


def test_it_runs_the_replicas_image_by_digest_as_their_user_with_a_read_only_root():
    text, deployment = _text(), DEPLOYMENT.read_text(encoding="utf-8")
    image = '"{{ .Values.image.repository }}@{{ .Values.image.digest }}"'
    assert image in text and image in deployment
    for line in (
        "runAsNonRoot: true",
        "runAsUser: 10001",
        "runAsGroup: 10001",
        "fsGroup: 10001",
        "readOnlyRootFilesystem: true",
        "allowPrivilegeEscalation: false",
        'drop: ["ALL"]',
    ):
        assert line in text and line in deployment, line


def test_it_is_on_by_default_and_a_value_turns_it_off():
    values = yaml.safe_load((CHART / "values.yaml").read_text(encoding="utf-8"))
    assert values["initStore"] == {"enabled": True}
    text = _text()
    assert text.lstrip().startswith("{{- if .Values.initStore.enabled }}")
    assert text.rstrip().endswith("{{- end }}")


def test_it_holds_no_secret_and_reaches_no_database():
    text = _text()
    for word in ("secretKeyRef", "DSN", "dsnSecret", "tls"):
        assert word not in text, word


def test_it_names_none_of_the_chart_s_own_objects():
    """A pre-install hook runs before the chart's objects are made: a service account of the chart's would not be
    there yet. The volume claim is the operator's, made beforehand."""
    assert "serviceAccountName" not in _text()
