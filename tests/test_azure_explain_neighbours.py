"""Explain and neighbours on Azure: Explain's key named from Key Vault, never held by the templates, and the guide's
two ways to turn neighbours on.

The templates take an optional Key Vault secret for Explain's model key, by its versionless id (Terraform) or URI
(Bicep), and nothing else of it: given, the app gets the secret as `ONETRACE_EXPLAIN_KEY` and
`ONETRACE_EXPLAIN_CONFIG=/data/explain/explain.toml`; not given, neither. State can hold a secret's value only where a
template makes the secret, so neither template makes one, passes a value, or takes it in a secure parameter, and no
output names it. That Explain reads "not set up" without explain.toml is tests/test_explain_not_set_up.py, which
the public export keeps.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TF_DIR = ROOT / "deploy/terraform/azure"
BICEP = ROOT / "deploy/bicep/main.bicep"
GUIDE = TF_DIR / "README.md"
CONFIG = "/data/explain/explain.toml"


def _tf() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(TF_DIR.glob("*.tf")))


def _blocks(text: str, head: str) -> list[str]:
    """Each brace-balanced block of `text` that starts at a line matching `head`."""
    out = []
    for m in re.finditer(head, text):
        depth, i = 0, text.index("{", m.start())
        for j in range(i, len(text)):
            depth += {"{": 1, "}": -1}.get(text[j], 0)
            if depth == 0:
                out.append(text[m.start() : j + 1])
                break
    return out


def test_terraform_wires_the_explain_secret_and_config_only_when_its_id_is_given():
    tf = _tf()
    variables = _blocks(tf, r'variable "explain_key_secret_id" \{')
    assert len(variables) == 1, "the Terraform takes the explain secret's id as one optional variable"
    variable = variables[0]
    assert re.search(r'default\s*=\s*""', variable), "not given, Explain stays not set up"
    when = r'for_each\s*=\s*var\.explain_key_secret_id\s*==\s*""\s*\?\s*\[\]\s*:'
    secrets = [b for b in _blocks(tf, r'dynamic "secret" \{') if '"explain-key"' in b]
    assert len(secrets) == 1 and re.search(when, secrets[0]), secrets
    assert re.search(r"key_vault_secret_id\s*=\s*secret\.value", secrets[0])
    envs = [b for b in _blocks(tf, r'dynamic "env" \{') if "ONETRACE_EXPLAIN" in b]
    assert len(envs) == 2 and all(re.search(when, b) for b in envs), envs
    assert any('name        = "ONETRACE_EXPLAIN_KEY"' in b and 'secret_name = "explain-key"' in b for b in envs)
    assert any('name  = "ONETRACE_EXPLAIN_CONFIG"' in b and f'value = "{CONFIG}"' in b for b in envs)
    unconditional = re.sub(
        r'dynamic "(?:env|secret)" \{.*?\n      \}\n|dynamic "secret" \{.*?\n  \}\n', "", tf, flags=re.S
    )
    assert "ONETRACE_EXPLAIN" not in unconditional and '"explain-key"' not in unconditional


def test_bicep_wires_the_explain_secret_and_config_only_when_its_uri_is_given():
    bicep = BICEP.read_text(encoding="utf-8")
    assert "param explainKeySecretUri string = ''" in bicep
    assert re.search(r"var explainSecrets = empty\(explainKeySecretUri\) \? \[\] : \[", bicep)
    assert re.search(r"var explainEnv = empty\(explainKeySecretUri\) \? \[\] : \[", bicep)
    assert "{ name: 'explain-key', keyVaultUrl: explainKeySecretUri, identity: identity.id }" in bicep
    assert "{ name: 'ONETRACE_EXPLAIN_KEY', secretRef: 'explain-key' }" in bicep
    assert f"{{ name: 'ONETRACE_EXPLAIN_CONFIG', value: '{CONFIG}' }}" in bicep
    apps = _blocks(bicep, r"resource app 'Microsoft\.App/containerApps@")
    assert len(apps) == 1, apps
    app = apps[0]
    assert re.search(r"secrets: concat\(\[.*?\], explainSecrets\)", app, re.S)
    assert re.search(r"env: concat\(\[.*?\], explainEnv\)", app, re.S)
    for name in ("ONETRACE_EXPLAIN_KEY", "ONETRACE_EXPLAIN_CONFIG", "'explain-key'"):
        assert bicep.count(name) == (2 if name == "'explain-key'" else 1), name


def test_neither_template_can_put_the_explain_key_s_value_in_state():
    """State holds a secret's value only where the template makes the secret. Neither makes one, passes a value, takes
    it in a secure parameter, or outputs anything of it."""
    tf = _tf()
    assert not re.search(r'resource\s+"azurerm_key_vault_secret"', tf)
    for block in _blocks(tf, r'dynamic "secret" \{'):
        assert not re.search(r"^\s*value\s*=", block, re.M), block
    outputs = _blocks(tf, r'output "[^"]+" \{')
    assert not [o for o in outputs if "explain" in o.lower()], "no output names the explain secret"
    bicep = BICEP.read_text(encoding="utf-8")
    assert "Microsoft.KeyVault/vaults/secrets" not in bicep
    secure = re.findall(r"@secure\(\)\s*\n(?:@[^\n]*\n)*param (\w+)", bicep)
    assert not [p for p in secure if "explain" in p.lower()], secure
    bicep_outputs = re.findall(r"^output .*$", bicep, re.M)
    assert not [o for o in bicep_outputs if "explain" in o.lower()], bicep_outputs
    #: Named by its versionless id or URI alone: no version, no value.
    assert "/secrets/<name>)" in tf or "versionless" in tf
    assert "versionless URI" in bicep


def test_the_azure_guide_gives_explain_s_setup_and_both_ways_to_neighbours():
    from onetrace_console.neighbours.embedder import DEFAULT, MODELS

    guide = GUIDE.read_text(encoding="utf-8")
    model = MODELS[DEFAULT]
    folder = f"neighbours/models/{model.repo.replace('/', '_')}@{model.revision}"
    assert folder in guide and model.repo in guide and model.revision in guide
    for path, sha in model.files.items():
        assert f"| `{path}` | `{sha}` |" in guide, path
    assert "az storage file upload-batch" in guide
    assert "the app needs no access to huggingface.co" in guide
    assert "An environment with restricted outbound traffic must use the\n  first way." in guide
    for step in (
        "explain/explain.toml",
        'key_env = "ONETRACE_EXPLAIN_KEY"',
        "--file <file holding the key>",
        "--file /dev/stdin",
        "explain_key_secret_id",
        "explainKeySecretUri",
        "A new revision",
        "Explain: on, <model> (<provider>)",
    ):
        assert step in guide, step
