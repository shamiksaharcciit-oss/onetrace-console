"""The `storage` setting: the store folder by default, an S3 bucket or an Azure Blob container where it names one
(`storage.from_settings`, read by `serve`), from the file or the environment; refused where it names no backend, a
backend without what it needs, or a prefix that isn't a folder's."""

from __future__ import annotations

import json

import pytest

from onetrace_console import serve, storage
from onetrace_console.config import Config, ConfigError, load


def _load(tmp_path, data):
    f = tmp_path / "console.json"
    f.write_text(json.dumps(data), encoding="utf-8")
    return load(f)


def test_by_default_the_store_is_its_folder(tmp_path):
    assert Config().storage["backend"] == "folder"
    assert serve._backend(tmp_path, Config()) is None
    assert isinstance(storage.from_settings(Config().storage, tmp_path), storage.FolderBackend)


@pytest.mark.parametrize(
    "given, said",
    [
        ({"backend": "nfs"}, "storage.backend is 'nfs'"),
        ({"backend": "s3"}, "storage.backend s3 needs storage.bucket"),
        ({"backend": "azure", "account_url": "https://a.blob.example"}, "needs storage.container"),
        ({"backend": "s3", "bucket": "b", "prefix": "no-slash"}, "storage.prefix must end in /"),
        ({"bucket": 5}, "storage.bucket must be a string"),
        ({"key": "x"}, "unknown storage key"),
    ],
)
def test_a_storage_setting_that_can_t_be_one_is_refused(tmp_path, given, said, examined):
    examined(1, "storage setting")
    with pytest.raises(ConfigError, match=said):
        _load(tmp_path, {"storage": given})


def test_an_s3_bucket_is_the_store_s_backend_and_keeps_its_runs(tmp_path, delivery):
    pytest.importorskip("moto")
    import boto3
    from moto import mock_aws

    from onetrace_console.ingest import accept
    from onetrace_console.storage_s3 import S3Backend
    from onetrace_console.store import Store

    config = _load(tmp_path, {"storage": {"backend": "s3", "bucket": "onetrace-store-test", "prefix": "console/"}})
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="onetrace-store-test")
        backend = serve._backend(tmp_path, config)
        assert isinstance(backend, S3Backend) and backend.prefix == "console/"
        run = accept(delivery, Store(tmp_path / "store", backend=backend)).run
        assert [r.key for r in Store(tmp_path / "elsewhere", backend=serve._backend(tmp_path, config)).runs()] == [
            run.key
        ]
    assert not (tmp_path / "store" / "runs").exists()


def test_the_storage_setting_comes_from_the_environment_too(monkeypatch):
    import os

    from onetrace_console import config_env
    from onetrace_console.config import load_from_env

    for name in list(os.environ):
        if name.startswith(config_env.PREFIX):
            monkeypatch.delenv(name)
    monkeypatch.setenv("ONETRACE_CONSOLE_STORAGE__BACKEND", "s3")
    monkeypatch.setenv("ONETRACE_CONSOLE_STORAGE__BUCKET", "onetrace-store")
    got = load_from_env().storage
    assert (got["backend"], got["bucket"], got["prefix"]) == ("s3", "onetrace-store", "")


def test_azure_without_its_identity_library_is_said(tmp_path, monkeypatch):
    pytest.importorskip("azure.storage.blob")
    import builtins

    real = builtins.__import__

    def without_identity(name, *args, **kwargs):
        if name == "azure.identity":
            raise ImportError("no azure.identity here")
        return real(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", without_identity)
    settings = {**Config().storage, "backend": "azure", "account_url": "https://a.blob.example", "container": "c"}
    with pytest.raises(storage.StorageError, match="needs azure-identity"):
        storage.from_settings(settings, tmp_path)
