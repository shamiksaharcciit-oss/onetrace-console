"""The Azure Blob backend (`storage.Backend`): a store's names as the blobs of one container, under a prefix. The
`[azure]` extra installs azure-storage-blob; nothing here is imported by the folder console.

- `create` is Put Blob with `If-None-Match: *`: of two writers, Azure lets one write and tells the other 409, and the
  other then reads what is there to say whether it was the same bytes.
- `replace` with a version is Put Blob with `If-Match: <ETag>`; with `ABSENT`, `If-None-Match: *`.
- `delete` with a version is Delete Blob with `If-Match`.
- A version is the blob's ETag, as Azure gives it.

A Put Blob is whole or not at all: Azure keeps a blob only once all of its bytes have arrived. Access comes from the
platform's own identity (a managed identity), as the credential the caller gives the container client; this module
never reads or writes a key.
"""

from __future__ import annotations

import time
from typing import Any

from azure.core import MatchConditions, exceptions

from onetrace_console import storage
from onetrace_console.storage import ABSENT, PAGE, Differs, Stale, StorageError


class AzureBlobBackend:
    """A store kept in one container (`container`, an azure-storage-blob `ContainerClient`), each name under `prefix`
    (ending in `/` where it is not empty)."""

    def __init__(self, container: Any, prefix: str = "") -> None:
        if prefix and (not prefix.endswith("/") or storage.name_problem(prefix[:-1])):
            raise StorageError(f"not a prefix: {prefix!r}: a relative path ending in /")
        self.container, self.prefix = container, prefix

    def _blob(self, name: str) -> str:
        return self.prefix + storage._checked(name)

    def read(self, name: str) -> tuple[bytes, str] | None:

        try:
            got = self.container.download_blob(self._blob(name))
        except exceptions.ResourceNotFoundError:
            return None
        return got.readall(), str(got.properties.etag)

    def has(self, name: str) -> bool:
        return bool(self.container.get_blob_client(self._blob(name)).exists())

    def create(self, name: str, data: bytes) -> bool:

        blob = self._blob(name)
        for _ in range(50):
            try:
                self.container.get_blob_client(blob).upload_blob(data, overwrite=False)
                return True
            except exceptions.ResourceExistsError:
                pass
            held = self.read(name)
            if held is None:
                #: The blob was there a moment ago and is not now: ask again.
                time.sleep(0.05)
                continue
            if held[0] != data:
                raise Differs(f"{name} already holds other bytes ({len(held[0])}, not {len(data)})")
            return False
        raise StorageError(f"{name}: another writer's create kept it changing")

    def replace(self, name: str, data: bytes, expect: str | None = None) -> str:

        client = self.container.get_blob_client(self._blob(name))
        try:
            if expect == ABSENT:
                got = client.upload_blob(data, overwrite=False)
            elif expect is not None:
                got = client.upload_blob(
                    data, overwrite=True, etag=expect, match_condition=MatchConditions.IfNotModified
                )
            else:
                got = client.upload_blob(data, overwrite=True)
        except (exceptions.ResourceExistsError, exceptions.ResourceModifiedError, exceptions.ResourceNotFoundError):
            if expect is None:
                raise
            raise Stale(f"{name} changed since version {expect or 'absent'} was read") from None
        #: The write's own answer: the version it made, never one read after it.
        return str(got["etag"])

    def delete(self, name: str, expect: str | None = None) -> None:

        blob = self._blob(name)
        if expect == ABSENT:
            if self.has(name):
                raise Stale(f"{name} changed since it was read as absent")
            return
        try:
            if expect is None:
                self.container.delete_blob(blob)
            else:
                self.container.delete_blob(blob, etag=expect, match_condition=MatchConditions.IfNotModified)
        except exceptions.ResourceNotFoundError:
            if expect is not None:
                raise Stale(f"{name} changed since version {expect} was read") from None
        except exceptions.ResourceModifiedError:
            raise Stale(f"{name} changed since version {expect} was read") from None

    def list(self, prefix: str = "", after: str = "", limit: int = PAGE) -> list[str]:
        """Azure lists a container's blobs in name order, with no start-after: the names up to `after` are passed
        over as they come."""
        out: list[str] = []
        for blob in self.container.list_blobs(name_starts_with=self.prefix + prefix):
            n = str(blob.name)[len(self.prefix) :]
            if n <= after or storage.name_problem(n):
                continue
            out.append(n)
            if len(out) >= limit:
                break
        return out
