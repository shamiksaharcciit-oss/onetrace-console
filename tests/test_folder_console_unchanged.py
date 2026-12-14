"""The single-machine console stays as it is while the console becomes a service: a store folder, no database, the
static export and the public demo. Each round of console 1.0 runs these, and the service's own pieces (object storage,
the Postgres index, replicas) come as extras and settings that a folder console never needs.

- the package's required dependencies are the folder console's three; anything a service needs is an extra;
- serving, storing, loading a folder and exporting import no database driver and no cloud library;
- a store folder is laid out as it was: content-addressed objects, one record a run, and the run index beside them,
  with no database file anywhere in the demo's build.

The static export and the public demo themselves are held by their own tests (`test_export_static.py`,
`test_public_mode.py` and the `test_demo_*.py` files), which run in every round's gate."""

from __future__ import annotations

import re
import subprocess
import sys
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

#: The folder console's required dependencies, as console 0.9.x ships them.
#: Since 1.2: Explain's command (a command, never imported) and neighbours by input's in-process embedder, which reads
#: files and runs on this machine.
FOLDER_DEPENDENCIES = ["onetrace", "onetrace-verify", "pyjwt", "onetrace-explain", "onnxruntime", "tokenizers", "numpy"]

#: Libraries a service backend may bring in, and the folder console must never import.
SERVICE_LIBRARIES = (
    "sqlite3",
    "_sqlite3",
    "psycopg",
    "psycopg2",
    "psycopg_pool",
    "asyncpg",
    "sqlalchemy",
    "boto3",
    "botocore",
    "s3transfer",
    "aiobotocore",
    "azure",
    "google",
    "minio",
    "moto",
)

#: Every folder a store may hold beside its objects and runs (`store.Store`), as console 0.9.x writes them.
STORE_FOLDERS = {
    "objects",
    "runs",
    "comparisons",
    "drift",
    "references",
    "verdicts",
    "profiles",
    "linked_checks",
    "decision_exports",
    "moved",
    "noise",
    "benchmarks",
    "beside",
    "expectations-after",
    "x",
    "neighbours",
    "tokenizers",
}


def _name(requirement: str) -> str:
    return re.split(r"[\[<>=!~ ;]", requirement, maxsplit=1)[0].lower()


def test_the_required_dependencies_are_the_folder_console_s(examined):
    project = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    required = [_name(r) for r in project["dependencies"]]
    examined(len(required), "required dependencies")
    assert sorted(required) == sorted(FOLDER_DEPENDENCIES), required


def test_the_folder_console_imports_no_database_or_cloud_library(examined):
    probe = (
        "import sys\n"
        "import onetrace_console.__main__, onetrace_console.serve, onetrace_console.store\n"
        "import onetrace_console.folder_load, onetrace_console.export_static, onetrace_console.ingest\n"
        "import tempfile\n"
        "from onetrace_console.store import Store, StoredRun\n"
        "store = Store(tempfile.mkdtemp())\n"
        "store.put(b'x')\n"
        "store.put_run(StoredRun(key='a' * 64, run_id='r', chain_head='c', format='f', listing=(), received_at='now'))\n"
        "assert [r.key for r in store.runs()] == ['a' * 64]\n"
        f"bad = {SERVICE_LIBRARIES!r}\n"
        "print(sorted(m for m in sys.modules if m.split('.')[0] in bad))\n"
    )
    done = subprocess.run(
        [sys.executable, "-B", "-c", probe],
        cwd=REPO,
        env={"PYTHONPATH": str(REPO / "src"), "PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert done.returncode == 0, done.stderr
    examined(len(SERVICE_LIBRARIES), "libraries looked for")
    assert done.stdout.strip() == "[]", done.stdout


def test_a_store_folder_is_laid_out_as_the_folder_console_s(shared_demo, examined):
    root = Path(shared_demo["folder"]) / "store"
    assert {p.name for p in root.iterdir()} == {"pages", "run_index.json", "store"}
    store = root / "store"
    folders = {p.name for p in store.iterdir()}
    assert {"objects", "runs"} <= folders and folders <= STORE_FOLDERS, folders
    objects = [p for p in (store / "objects").rglob("*") if p.is_file()]
    for p in objects:
        assert re.fullmatch(r"[0-9a-f]{64}", p.name) and p.parent.name == p.name[:2], p
    runs = list((store / "runs").iterdir())
    assert runs and all(re.fullmatch(r"[0-9a-f]{64}\.json", p.name) for p in runs)
    databases = [p for p in Path(shared_demo["folder"]).rglob("*") if p.suffix in {".db", ".sqlite", ".sqlite3"}]
    assert databases == []
    examined(len(objects) + len(runs) + 1, "objects, run records and the folder")


def test_the_s3_extra_is_boto3_as_its_lock_pins_it(examined):
    """S3 comes as an extra, never a requirement, pinned with every hash in requirements-s3.lock."""
    project = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    extra = project["optional-dependencies"]["s3"]
    lock = (REPO / "requirements-s3.lock").read_text(encoding="utf-8")
    pins = re.findall(r"^([a-z0-9_.-]+==[^ ;\\]+)", lock, re.M)
    examined(len(pins), "pins in requirements-s3.lock")
    assert extra == ["boto3==1.43.125"]
    assert "boto3==1.43.125" in pins
    assert all(re.search(rf"^{re.escape(p)} \\\n(    --hash=sha256:[0-9a-f]{{64}}.*\n)+", lock, re.M) for p in pins), (
        pins
    )
    assert not any(d.split("==")[0].split("[")[0].lower() == "boto3" for d in project["dependencies"])


def test_the_azure_extra_is_blob_and_identity_as_its_lock_pins_them(examined):
    """Azure Blob and Entra ID sign-in come as an extra, never a requirement, pinned with every hash in
    requirements-azure.lock; each release pinned by hand cites PyPI's JSON its hashes were read from."""
    project = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    extra = project["optional-dependencies"]["azure"]
    lock = (REPO / "requirements-azure.lock").read_text(encoding="utf-8")
    pins = re.findall(r"^([a-z0-9_.-]+==[^ ;\\]+)", lock, re.M)
    examined(len(pins), "pins in requirements-azure.lock")
    assert extra == ["azure-storage-blob==12.31.1", "azure-identity==1.27.0"]
    assert {"azure-storage-blob==12.31.1", "azure-identity==1.27.0"} <= set(pins)
    for pin in ("azure-identity==1.27.0", "msal==1.39.0", "msal-extensions==1.3.1", "pyjwt==2.15.1"):
        name, version = pin.split("==")
        assert pin in pins and f"read from https://pypi.org/pypi/{name}/{version}/json; not yanked" in lock, pin
    assert "portalocker" in lock and not re.search(r"^(portalocker|pywin32)==", lock, re.M)
    assert not any(d.split("==")[0].split("[")[0].lower().startswith("azure") for d in project["dependencies"])


def test_the_postgres_extra_is_psycopg_as_its_lock_pins_it(examined):
    """The index's driver comes as an extra, never a requirement, pinned with every hash in requirements-postgres.lock."""
    project = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    extra = project["optional-dependencies"]["postgres"]
    lock = (REPO / "requirements-postgres.lock").read_text(encoding="utf-8")
    pins = re.findall(r"^([a-z0-9_.-]+==[^ ;\\]+)", lock, re.M)
    examined(len(pins), "pins in requirements-postgres.lock")
    assert extra == ["psycopg[binary]==3.3.8"]
    assert {"psycopg==3.3.8", "psycopg-binary==3.3.8"} <= set(pins)
    assert not any(d.split("==")[0].split("[")[0].lower().startswith("psycopg") for d in project["dependencies"])
