"""The Helm chart (`deploy/helm/onetrace-console`), read here and rendered in CI (`deploy-check.yml`): its files parse;
it refuses an image named by tag and runs without a shared store root, a TLS Secret or the index's Secret; it runs as
the image's user with a read-only root; and every variable it gives the console is one the console's own settings
reader takes (`config_env`), with the chart's own values. Its Secrets are named, never their values."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

from onetrace_console import config_env  # noqa: E402
from onetrace_console.config import Config, _from_mapping  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
CHART = REPO / "deploy" / "helm" / "onetrace-console"
DEPLOYMENT = CHART / "templates" / "deployment.yaml"


def _values() -> dict:
    return yaml.safe_load((CHART / "values.yaml").read_text(encoding="utf-8"))


def _variables(values: dict, settings: dict) -> dict[str, str]:
    """The variables the deployment's template gives the console, as it names them (its `range`s, below)."""
    out = {f"ONETRACE_CONSOLE_STORAGE__{k.upper()}": str(v) for k, v in values["storage"].items()}
    out["ONETRACE_CONSOLE_HOST"] = "0.0.0.0"
    out["ONETRACE_CONSOLE_SIGN_IN__TLS_CERT_PATH"] = "/etc/onetrace-console/tls/tls.crt"
    out["ONETRACE_CONSOLE_SIGN_IN__TLS_KEY_PATH"] = "/etc/onetrace-console/tls/tls.key"
    import json

    if values["tlsProxy"]["trusted"]:
        out["ONETRACE_CONSOLE_TLS_PROXY__TRUSTED"] = json.dumps(values["tlsProxy"]["trusted"])

    for path, value in settings.items():
        out["ONETRACE_CONSOLE_" + path.upper().replace(".", "__")] = (
            value if isinstance(value, str) else json.dumps(value)
        )
    return out


def test_the_chart_s_files_parse(examined):
    files = [CHART / "Chart.yaml", CHART / "values.yaml"]
    examined(len(files), "chart files")
    chart = yaml.safe_load(files[0].read_text(encoding="utf-8"))
    assert chart["apiVersion"] == "v2" and chart["name"] == "onetrace-console"
    assert isinstance(_values(), dict)
    assert {p.name for p in (CHART / "templates").iterdir()} == {
        "deployment.yaml",
        "init-store-job.yaml",
        "service.yaml",
        "serviceaccount.yaml",
    }


def test_the_template_refuses_what_a_replica_can_t_run_without(examined):
    text = DEPLOYMENT.read_text(encoding="utf-8")
    fails = re.findall(r'\{\{- fail "([^"]+)" \}\}', text)
    examined(len(fails), "refusals")
    for said in ("image.digest", "data.claimName", "tls.secretName", "index.dsnSecret.name", "replicas.dsnSecret.name"):
        assert any(f.startswith(said) for f in fails), said
    assert 'regexMatch "^sha256:[0-9a-f]{64}$" .Values.image.digest' in text
    assert '"{{ .Values.image.repository }}@{{ .Values.image.digest }}"' in text


def test_the_pods_run_as_the_image_s_user_with_a_read_only_root_and_its_probes():
    text = DEPLOYMENT.read_text(encoding="utf-8")
    for line in (
        "runAsUser: 10001",
        "runAsNonRoot: true",
        "readOnlyRootFilesystem: true",
        "allowPrivilegeEscalation: false",
    ):
        assert line in text, line
    assert "path: /healthz" in text and "path: /readyz" in text


def test_secrets_are_named_never_valued(examined):
    text = DEPLOYMENT.read_text(encoding="utf-8")
    refs = re.findall(r"- name: (ONETRACE_CONSOLE_\w+DSN)\n\s+valueFrom:\n\s+secretKeyRef:", text)
    examined(len(refs), "variables from Secrets")
    assert refs == ["ONETRACE_CONSOLE_INDEX__DSN", "ONETRACE_CONSOLE_REPLICAS__DSN"]
    values = _values()
    assert set(values["index"]["dsnSecret"]) == {"name", "key"} and set(values["replicas"]["dsnSecret"]) == {
        "name",
        "key",
    }


def test_every_variable_the_chart_gives_is_one_the_console_takes_with_its_values(tmp_path, examined):
    values = _values()
    assert set(values["storage"]) == set(Config().storage)
    filled = {**values, "storage": {**values["storage"], "bucket": "onetrace-store"}}
    settings = {"sign_in.session_idle_timeout_seconds": 600, "forwarding.console_url": "https://onetrace.example.org"}
    variables = _variables(filled, settings)
    examined(len(variables), "variables")
    over, used = config_env.overlay(variables, Config())
    assert sorted(name for _, name in used) == sorted(variables)
    for f in ("tls.crt", "tls.key"):
        (tmp_path / f).write_text("x", encoding="utf-8")
    over["sign_in"]["tls_cert_path"], over["sign_in"]["tls_key_path"] = (
        str(tmp_path / "tls.crt"),
        str(tmp_path / "tls.key"),
    )
    config = _from_mapping(config_env.merged({}, over), source="the chart's variables")
    assert config.storage["backend"] == "s3" and config.storage["bucket"] == "onetrace-store"
    assert config.sign_in["session_idle_timeout_seconds"] == 600 and config.host == "0.0.0.0"


def test_the_tls_proxy_is_a_value_empty_by_default_and_given_as_the_console_s_setting(examined):
    values = _values()
    assert values["tlsProxy"] == {"trusted": []}
    template = DEPLOYMENT.read_text(encoding="utf-8")
    assert (
        "{{- if .Values.tlsProxy.trusted }}\n            - name: ONETRACE_CONSOLE_TLS_PROXY__TRUSTED\n"
        "              value: {{ .Values.tlsProxy.trusted | toJson | quote }}\n            {{- end }}" in template
    )
    filled = {
        **values,
        "storage": {**values["storage"], "bucket": "onetrace-store"},
        "tlsProxy": {"trusted": ["10.42.0.0/16"]},
    }
    variables = _variables(filled, {"sign_in.public_url": "https://onetrace.example.org"})
    examined(1, "a chart behind a proxy")
    over, _ = config_env.overlay(variables, Config())
    config = _from_mapping(config_env.merged({}, over), source="the chart's variables")
    assert config.tls_proxy == {"trusted": ["10.42.0.0/16"]}
