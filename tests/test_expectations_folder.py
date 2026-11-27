"""An expectations file declared after the run is read from one folder alone, the one `expectations_folder` names: a
file outside it is refused, and the refusal names the setting; a link inside it that leads outside is refused; with no
folder named, every file is refused, saying to name one."""

from __future__ import annotations

import os
import shutil

import pytest

from onetrace_console import expectations_after
from onetrace_console.expectations_after import SETTING, ExpectationsError, read_file
from tests.test_expectations_after import FILE


@pytest.fixture
def folder(tmp_path):
    inside = tmp_path / "expectations"
    inside.mkdir()
    shutil.copy(FILE, inside / FILE.name)
    return inside


def test_a_file_in_the_folder_is_read(folder):
    data, doc = read_file(str(folder / FILE.name), str(folder))
    assert doc["format"] == expectations_after.FILE_FORMAT and data == FILE.read_bytes()


def test_a_file_outside_the_folder_is_refused_naming_the_setting(folder, tmp_path, examined):
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    shutil.copy(FILE, outside / FILE.name)
    examined(2, "files outside the folder: beside it, and above it")
    for named in (outside / FILE.name, FILE):
        with pytest.raises(ExpectationsError, match=f"outside the folder {SETTING} names"):
            read_file(str(named), str(folder))


@pytest.mark.skipif(not hasattr(os, "symlink") or os.name == "nt", reason="a link made as this user")
def test_a_link_in_the_folder_that_leads_outside_is_refused(folder, tmp_path):
    outside = tmp_path / "secret.json"
    shutil.copy(FILE, outside)
    (folder / "link.json").symlink_to(outside)
    with pytest.raises(ExpectationsError, match="outside the folder"):
        read_file(str(folder / "link.json"), str(folder))


def test_with_no_folder_named_every_file_is_refused_saying_to_name_one(folder):
    with pytest.raises(ExpectationsError, match=f"set {SETTING}"):
        read_file(str(folder / FILE.name), "")


def test_the_setting_is_a_configuration_key_read_from_the_file_s_folder(tmp_path):
    import json

    from onetrace_console.config import Config, load

    assert Config().expectations_folder == ""
    f = tmp_path / "console.json"
    f.write_text(json.dumps({"expectations_folder": "expectations"}), encoding="utf-8")
    assert load(f).expectations_folder == str(tmp_path / "expectations")
