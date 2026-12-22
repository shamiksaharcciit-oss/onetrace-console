"""The Deploy to Azure button's page and form say what the button builds about sign-in, and how its first account is made
(run 2, 17 Dec: the console showed its own sign-in form, and nothing said how to get a first account).

1. The page (BUTTON.md, built by tools/build_azure_button.py) has a "Sign-in" part: local accounts, every session a
   viewer, Entra ID sign-in by the Azure guide's own steps (an app registration); the form's admin group is the
   database server's Entra administrator.
2. The page gives the first account's two commands word for word, in order: a shell in a replica, then `admin create`
   reading the password from a prompt that doesn't echo; the password is typed at the prompt, never on a command line.
3. The form's two admin-group fields name the database: "PostgreSQL admin group's display name" and "…object id".
4. The images step's log names each image's fingerprint, one line each.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.test_azure_button import needs_bash

FOLDER = Path(__file__).resolve().parent.parent / "deploy" / "azure-button"
SHELL = "az containerapp exec --name <name>-app --resource-group <resource group> --command sh"
CREATE = (
    "python -c \"import getpass,sys; sys.stdout.write(getpass.getpass('password: ') + '\\n')\" "
    "| onetrace-console admin create <account>"
)
TYPED = "The password is typed at the prompt, never on a command line."
SIGN_IN = (
    "The console signs people in with its own accounts (local sign-in), and every session is a viewer. Entra ID "
    "sign-in is set up by the Azure guide's own steps (an app registration); the button doesn't make one. The form's "
    "PostgreSQL admin group is the database server's Entra administrator, not the console's sign-in."
)
LABELS = ["PostgreSQL admin group's display name", "PostgreSQL admin group's object id"]


def _page() -> str:
    return " ".join((FOLDER / "BUTTON.md").read_text(encoding="utf-8").split())


def test_the_page_says_how_sign_in_works(examined):
    page = _page()
    examined(1, "the button's page")
    assert ["## Sign-in" in page, SIGN_IN in page] == [True, True]


def test_the_page_gives_the_first_account_s_two_commands_in_order(examined):
    page = _page()
    at = [page.find("## The first account"), page.find(SHELL), page.find(CREATE), page.find(TYPED)]
    examined(len(at), "the first account's parts")
    assert [a >= 0 for a in at] == [True] * 4, at
    assert at == sorted(at)


def test_the_form_names_the_admin_group_as_the_database_s(examined):
    ui = json.loads((FOLDER / "createUiDefinition.json").read_text(encoding="utf-8"))
    labels = [
        e["label"]
        for step in ui["parameters"]["steps"] + [{"elements": ui["parameters"].get("basics", [])}]
        for e in step.get("elements", [])
        if e.get("name") in ("adminGroupName", "adminGroupObjectId")
    ]
    examined(len(labels), "the admin group's fields")
    assert labels == LABELS
    assert [label in _page() for label in LABELS] == [True, True]


@needs_bash
@pytest.mark.parametrize("mode", ["copy", "build"])
def test_the_images_step_s_log_names_each_image_s_fingerprint(mode, tmp_path, examined):
    from tests.test_azure_button import FIXTURE_FINGERPRINT, _images

    got, _out, _registry = _images(tmp_path, mode, FIXTURE_FINGERPRINT)
    digest = "sha256:" + ("e" * 64 if mode == "copy" else "c" * 64)
    examined(2, f"the images' fingerprint lines, {mode} path")
    assert (got.returncode, got.stdout.splitlines()) == (
        0,
        [
            f"onetrace-console: fingerprint {FIXTURE_FINGERPRINT} equals the release's (reg.azurecr.io/console@{digest})",
            f"onetrace-console-db-role: fingerprint {FIXTURE_FINGERPRINT} equals the release's "
            f"(reg.azurecr.io/dbrole@{digest})",
        ],
    )
