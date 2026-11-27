"""The Azure Blob backend (`storage_azure.AzureBlobBackend`) passes the storage conformance suite: on this machine
against a fake of Azure Blob Storage only (`tests/azure_blob_fake.py`, a transport the Azure SDK sends its requests
through), never against Azure; in CI against Azurite, where `ONETRACE_TEST_AZURE_CONNECTION` names it
(`.github/workflows/storage-check.yml`).

The concurrent writers are threads, and a write is cut off by the transport failing before the service has the whole
blob (`azure_blob_fake.Cuttable`, over the fake or the SDK's own transport)."""

from __future__ import annotations

import os
import uuid

import pytest

pytest.importorskip("azure.storage.blob")

from azure.storage.blob import ContainerClient  # noqa: E402

from onetrace_console import storage  # noqa: E402
from onetrace_console.storage_azure import AzureBlobBackend  # noqa: E402
from tests.azure_blob_fake import (  # noqa: E402
    ACCOUNT_URL,
    Cuttable,
    FakeBlobService,
    RequestsTransport,
    ServiceRequestError,
)
from tests.storage_conformance import Conformance  # noqa: E402

CONNECTION = os.environ.get("ONETRACE_TEST_AZURE_CONNECTION", "")
CONTAINER = "onetrace-store-test"


@pytest.fixture
def azure():
    """A container client, and the transport it sends through, which can cut a write off: to Azurite where a
    connection is named, else to the fake."""
    if CONNECTION:
        cut = Cuttable(RequestsTransport())
        client = ContainerClient.from_connection_string(CONNECTION, CONTAINER, transport=cut, retry_total=0)
        if not client.exists():
            client.create_container()
        yield client, cut
        return
    cut = Cuttable(FakeBlobService())
    client = ContainerClient(ACCOUNT_URL, CONTAINER, transport=cut, retry_total=0)
    client.create_container()
    yield client, cut


class TestAzureBlobBackend(Conformance):
    @pytest.fixture(autouse=True)
    def _client(self, azure):
        self.client, self.fake = azure

    def make(self) -> storage.Backend:
        #: A prefix of its own, so a test against a shared Azurite container reads nothing another left.
        return AzureBlobBackend(self.client, f"t-{uuid.uuid4().hex}/")

    def die_midway(self, backend, name, data):
        self.fake.cut = True
        try:
            with pytest.raises(ServiceRequestError):
                if backend.read(name) is None:
                    backend.create(name, data)
                else:
                    backend.replace(name, data)
        finally:
            self.fake.cut = False


def test_an_azure_store_s_names_are_its_blobs_under_its_prefix(azure):
    client, _ = azure
    b = AzureBlobBackend(client, "console/")
    b.create("runs/k.json", b"{}")
    assert client.download_blob("console/runs/k.json").readall() == b"{}"
    assert b.list("runs/") == ["runs/k.json"]
    assert AzureBlobBackend(client, "other/").list("") == []


def test_a_prefix_that_is_not_a_relative_folder_is_refused(azure, examined):
    client, _ = azure
    bads = ("/abs/", "no-slash", "a/../b/", "a//")
    examined(len(bads), "prefixes that are not relative folders")
    for bad in bads:
        with pytest.raises(storage.StorageError):
            AzureBlobBackend(client, bad)
