"""The S3 backend (`storage.Backend`): a store's names as the keys of one bucket, under a prefix. The `[s3]` extra
installs boto3; nothing here is imported by the folder console.

- `create` is `PutObject` with `If-None-Match: *`: of two writers, S3 lets one write and tells the other 412, and the
  other then reads what is there to say whether it was the same bytes.
- `replace` with a version is `PutObject` with `If-Match: <ETag>`; with `ABSENT`, `If-None-Match: *`.
- `delete` with a version is `DeleteObject` with `If-Match`.
- A version is the object's ETag, as S3 gives it.

A `PutObject` is whole or not at all: S3 keeps an object only once all of its bytes have arrived. Access comes from the
platform's own identity (an AWS role) by boto3's own chain; this module never reads or writes a key.
"""

from __future__ import annotations

import time
from typing import Any

from onetrace_console import storage
from onetrace_console.storage import ABSENT, PAGE, Differs, Stale, StorageError

#: The codes S3 answers a conditional request with when its condition is not met, or another conditional write to the
#: same key is in flight.
_NOT_MET = {"PreconditionFailed", "412"}
_IN_FLIGHT = {"ConditionalRequestConflict", "409"}
_MISSING = {"NoSuchKey", "404", "NotFound"}


def _code(e: Exception) -> str:
    response = getattr(e, "response", None) or {}
    code = str((response.get("Error") or {}).get("Code") or "")
    status = str((response.get("ResponseMetadata") or {}).get("HTTPStatusCode") or "")
    return code if code else status


def _client_error() -> type[Exception]:
    from botocore.exceptions import ClientError

    return ClientError


class S3Backend:
    """A store kept in `bucket`, each name under `prefix` (ending in `/` where it is not empty)."""

    def __init__(
        self,
        bucket: str,
        prefix: str = "",
        *,
        client: Any = None,
        endpoint_url: str | None = None,
        region: str | None = None,
    ) -> None:
        if prefix and (not prefix.endswith("/") or storage.name_problem(prefix[:-1])):
            raise StorageError(f"not a prefix: {prefix!r}: a relative path ending in /")
        self.bucket, self.prefix = bucket, prefix
        if client is None:
            import boto3

            client = boto3.client("s3", endpoint_url=endpoint_url, region_name=region)
        self.client = client

    def _key(self, name: str) -> str:
        return self.prefix + storage._checked(name)

    def read(self, name: str) -> tuple[bytes, str] | None:
        try:
            got = self.client.get_object(Bucket=self.bucket, Key=self._key(name))
        except _client_error() as e:
            if _code(e) in _MISSING:
                return None
            raise
        return got["Body"].read(), str(got["ETag"])

    def has(self, name: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=self._key(name))
        except _client_error() as e:
            if _code(e) in _MISSING:
                return False
            raise
        return True

    def create(self, name: str, data: bytes) -> bool:
        key = self._key(name)
        for _ in range(50):
            try:
                self.client.put_object(Bucket=self.bucket, Key=key, Body=data, IfNoneMatch="*")
                return True
            except _client_error() as e:
                code = _code(e)
                if code not in _NOT_MET | _IN_FLIGHT:
                    raise
            held = self.read(name)
            if held is None:
                #: Another writer's create is in flight and not yet kept: ask again.
                time.sleep(0.05)
                continue
            if held[0] != data:
                raise Differs(f"{name} already holds other bytes ({len(held[0])}, not {len(data)})")
            return False
        raise StorageError(f"{name}: another writer's create stayed in flight")

    def replace(self, name: str, data: bytes, expect: str | None = None) -> str:
        extra: dict[str, str] = {}
        if expect == ABSENT:
            extra["IfNoneMatch"] = "*"
        elif expect is not None:
            extra["IfMatch"] = expect
        try:
            got = self.client.put_object(Bucket=self.bucket, Key=self._key(name), Body=data, **extra)
        except _client_error() as e:
            if expect is not None and _code(e) in _NOT_MET | _IN_FLIGHT:
                raise Stale(f"{name} changed since version {expect or 'absent'} was read") from None
            raise
        return str(got["ETag"])

    def delete(self, name: str, expect: str | None = None) -> None:
        key = self._key(name)
        if expect == ABSENT:
            if self.has(name):
                raise Stale(f"{name} changed since it was read as absent")
            return
        extra = {"IfMatch": expect} if expect is not None else {}
        try:
            self.client.delete_object(Bucket=self.bucket, Key=key, **extra)
        except _client_error() as e:
            if expect is not None and _code(e) in _NOT_MET | _MISSING:
                raise Stale(f"{name} changed since version {expect} was read") from None
            raise

    def list(self, prefix: str = "", after: str = "", limit: int = PAGE) -> list[str]:
        ask: dict[str, Any] = {"Bucket": self.bucket, "Prefix": self.prefix + prefix, "MaxKeys": max(1, limit)}
        if after:
            ask["StartAfter"] = self.prefix + after
        got = self.client.list_objects_v2(**ask)
        names = [str(o["Key"])[len(self.prefix) :] for o in got.get("Contents") or ()]
        return [n for n in names if storage.name_problem(n) is None][:limit]
