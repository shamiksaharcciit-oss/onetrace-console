"""Build the Deploy-to-Azure button's files: `deploy/azure-button/mainTemplate.json`, compiled from its `main.bicep`
(which holds `deploy/bicep/main.bicep` as a module) by the pinned Bicep, and `BUTTON.md`, the button's link at the
release's tag with the sha256 of `mainTemplate.json` and `createUiDefinition.json`.

usage: python tools/build_azure_button.py <bicep binary> [--check]
    --check: write nothing; exit 1 naming each file whose bytes differ from what this build gives.

A Bicep other than the pinned version is refused: the compile is the template, so its compiler is part of the release.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

REPO = Path(__file__).resolve().parents[1]
FOLDER = REPO / "deploy" / "azure-button"
BICEP_VERSION = "0.49.2"


def raw_url(source: str, tag: str, name: str) -> str:
    """The raw address of the button's `name` at `tag`, in the repository `source` (release.json's) names."""
    repository = source.removeprefix("https://github.com/").removesuffix(".git")
    return f"https://raw.githubusercontent.com/{repository}/{tag}/deploy/azure-button/{name}"


def compile_template(bicep: str) -> bytes:
    version = subprocess.run([bicep, "--version"], capture_output=True, text=True, check=True).stdout
    if f"Bicep CLI version {BICEP_VERSION} " not in version + " ":
        raise SystemExit(f"refusing: {bicep} is not Bicep {BICEP_VERSION} ({version.strip()})")
    out = subprocess.run(
        [bicep, "build", str(FOLDER / "main.bicep"), "--stdout"], capture_output=True, check=True
    ).stdout
    #: One form, whatever the compiler's line endings: the parsed template, written as the release keeps it.
    return (json.dumps(json.loads(out), indent=2, ensure_ascii=False) + "\n").encode("utf-8")


#: What the button builds about sign-in, and the first account's two commands (run 2, 17 Dec). The password is typed
#: at a prompt that doesn't echo, and piped to `admin create`, which reads it from standard input alone.
SIGN_IN_PART = """
## Sign-in

The console signs people in with its own accounts (local sign-in), and every session is a viewer. Entra ID sign-in
is set up by the Azure guide's own steps (an app registration); the button doesn't make one. The form's PostgreSQL
admin group is the database server's Entra administrator, not the console's sign-in. The form asks for the
PostgreSQL admin group's display name and the PostgreSQL admin group's object id.

## The first account

The deployment holds no account. Make the first one in a replica: open a shell in it,

    az containerapp exec --name <name>-app --resource-group <resource group> --command sh

then, at the replica's prompt,

    python -c "import getpass,sys; sys.stdout.write(getpass.getpass('password: ') + '\\n')" | onetrace-console admin create <account>

The password is typed at the prompt, never on a command line.
"""


def button(source: str, tag: str, template: bytes, ui: bytes) -> bytes:
    link = (
        "https://portal.azure.com/#create/Microsoft.Template/uri/"
        + quote(raw_url(source, tag, "mainTemplate.json"), safe="")
        + "/createUIDefinitionUri/"
        + quote(raw_url(source, tag, "createUiDefinition.json"), safe="")
    )
    return (
        f"[Deploy to Azure]({link})\n\n"
        f"The button deploys this release's template, at the tag {tag}:\n\n"
        f"- `mainTemplate.json`, sha256 `{hashlib.sha256(template).hexdigest()}`\n"
        f"- `createUiDefinition.json`, sha256 `{hashlib.sha256(ui).hexdigest()}`\n" + SIGN_IN_PART
    ).encode()


def built(bicep: str) -> dict[str, bytes]:
    release = json.loads((FOLDER / "release.json").read_text(encoding="utf-8"))
    template = compile_template(bicep)
    ui = (FOLDER / "createUiDefinition.json").read_bytes()
    return {
        "mainTemplate.json": template,
        "BUTTON.md": button(release["source"], f"v{release['version']}", template, ui),
    }


def main(argv: list[str]) -> int:
    if not argv or argv[0].startswith("-") or argv[1:] not in ([], ["--check"]):
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    files = built(argv[0])
    if argv[1:] == ["--check"]:
        differ = [n for n, data in files.items() if not (FOLDER / n).is_file() or (FOLDER / n).read_bytes() != data]
        for n in differ:
            print(f"deploy/azure-button/{n} differs from the build", file=sys.stderr)
        return 1 if differ else 0
    for n, data in files.items():
        (FOLDER / n).write_bytes(data)
        print(f"wrote deploy/azure-button/{n}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
