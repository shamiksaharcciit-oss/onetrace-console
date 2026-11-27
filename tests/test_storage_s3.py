"""The S3 backend (`storage_s3.S3Backend`) passes the storage conformance suite: on this machine against moto, S3 in
process; in CI against SeaweedFS's S3 gateway, where `ONETRACE_TEST_S3_ENDPOINT` names it (`.github/workflows/storage-check.yml`).

Against moto, the concurrent writers are threads sharing one process, and a write is cut off by the transport failing
before S3 has the whole object. moto checks a request's condition and then writes without a lock, so two threads can
both pass one condition; S3 evaluates each request's condition and write as one. Here moto answers one request at a
time, as S3 keeps each request whole, so what moto shows is that the backend asks S3 for the right conditions and
reads its answers right (a backend that sent no condition lets every writer win even so). That S3 itself keeps them is
what the CI run against SeaweedFS is for."""

from __future__ import annotations

import os
import threading
import uuid

import pytest

pytest.importorskip("boto3")
pytest.importorskip("moto")

from botocore.exceptions import EndpointConnectionError  # noqa: E402

from onetrace_console import storage  # noqa: E402
from onetrace_console.storage_s3 import S3Backend  # noqa: E402
from tests.storage_conformance import Conformance  # noqa: E402

ENDPOINT = os.environ.get("ONETRACE_TEST_S3_ENDPOINT", "")
BUCKET = os.environ.get("ONETRACE_TEST_S3_BUCKET", "onetrace-store-test")


@pytest.fixture
def s3():
    """An S3 client with the test bucket: the S3 server's where an endpoint is named, else moto's, for this test alone."""
    import boto3

    if ENDPOINT:
        client = boto3.client("s3", endpoint_url=ENDPOINT, region_name="us-east-1")
        try:
            client.head_bucket(Bucket=BUCKET)
        except Exception:  # noqa: BLE001 - made the first time
            client.create_bucket(Bucket=BUCKET)
        yield client
        return
    from moto import mock_aws

    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        #: One request at a time: taken before each is sent, given back once its answer is read or its sending failed.
        one_at_a_time, mine = threading.Lock(), threading.local()

        def take(**kw):
            if not getattr(mine, "held", False):
                one_at_a_time.acquire()
                mine.held = True

        def give(**kw):
            if getattr(mine, "held", False):
                mine.held = False
                one_at_a_time.release()

        client.meta.events.register_first("before-send.s3", take)
        client.meta.events.register_last("after-call.s3", give)
        client.meta.events.register_last("after-call-error.s3", give)
        client.create_bucket(Bucket=BUCKET)
        yield client


class TestS3Backend(Conformance):
    @pytest.fixture(autouse=True)
    def _client(self, s3):
        self.client = s3

    def make(self) -> storage.Backend:
        #: A prefix of its own, so a test against a shared S3 server's bucket reads nothing another left.
        return S3Backend(BUCKET, f"t-{uuid.uuid4().hex}/", client=self.client)

    def die_midway(self, backend, name, data):
        def cut(**kwargs):
            raise EndpointConnectionError(endpoint_url="the connection was cut while the object was being sent")

        events = self.client.meta.events
        events.register_first("before-send.s3.PutObject", cut, unique_id="cut-midway")
        try:
            with pytest.raises(EndpointConnectionError):
                if backend.read(name) is None:
                    backend.create(name, data)
                else:
                    backend.replace(name, data)
        finally:
            events.unregister("before-send.s3.PutObject", unique_id="cut-midway")


def test_an_s3_store_s_names_are_its_keys_under_its_prefix(s3):
    b = S3Backend(BUCKET, "console/", client=s3)
    b.create("runs/k.json", b"{}")
    assert s3.get_object(Bucket=BUCKET, Key="console/runs/k.json")["Body"].read() == b"{}"
    assert b.list("runs/") == ["runs/k.json"]
    assert S3Backend(BUCKET, "other/", client=s3).list("") == []


def test_a_prefix_that_is_not_a_relative_folder_is_refused(s3, examined):
    bads = ("/abs/", "no-slash", "a/../b/", "a//")
    examined(len(bads), "prefixes that are not relative folders")
    for bad in bads:
        with pytest.raises(storage.StorageError):
            S3Backend(BUCKET, bad, client=s3)
