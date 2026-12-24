"""A key file is never written where other users could read it, on a file system that refuses modes too.

An Azure Files share mounted over SMB refuses `chmod` (EPERM): the device key's write failed there, and the console
couldn't start. Now the key file is created with mode 0600, set to 0600 again while still empty, and where `chmod` is
refused the mode the file actually has decides: no access for group or other, and the key is written with one note
that the file system doesn't take modes; broader, and nothing is written, no file of it is left, and the refusal
names the mount options that make files come out private.

The file system is simulated: `os.open` makes the new file the mode such a mount gives it, and `os.chmod` is
refused as SMB refuses it. Those tests are tests/test_key_file_modes_behaviour.py, which the public export keeps;
this file holds the templates' part.
"""

from __future__ import annotations


def test_both_azure_templates_mount_the_data_and_audit_heads_shares_private_to_the_image_s_user():
    """Azure Files over SMB takes no chmod, so the mount gives the modes: files 0600, folders 0700, owned by the user
    the service image runs as. Every `data` volume (the device key) and every `audit-heads` volume (tamper evidence,
    which no other user may rewrite), in the app and in each job, in Terraform and in Bicep."""
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    uid = re.search(r"useradd [^\n]*--uid (\d+)", (root / "deploy/service/Dockerfile").read_text()).group(1)
    want = f"file_mode=0600,dir_mode=0700,uid={uid},gid={uid}"
    tf = (root / "deploy/terraform/azure/main.tf").read_text()
    bicep = (root / "deploy/bicep/main.bicep").read_text()
    for share in ("data", "audit-heads"):
        tf_vols = re.findall(rf'volume \{{\s*name\s*=\s*"{share}"(.*?)\n    \}}', tf, re.S)
        assert len(tf_vols) == 3, f"the Terraform: the app, the init-store job and the index job each mount {share}"
        for body in tf_vols:
            assert re.search(rf'mount_options\s*=\s*"{re.escape(want)}"', body), (share, body)
        bicep_vols = re.findall(rf"\{{[^{{}}]*name: '{share}'[^{{}}]*\}}", bicep)
        assert len(bicep_vols) == 3, f"the Bicep: the app, the init-store job and the index job each mount {share}"
        for body in bicep_vols:
            assert f"mountOptions: '{want}'" in body, (share, body)
    guide = (root / "deploy/terraform/azure/README.md").read_text(encoding="utf-8")
    assert want in guide and "SMB takes no `chmod`" in guide
