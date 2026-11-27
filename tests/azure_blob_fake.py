"""A fake of Azure Blob Storage, as a transport the Azure SDK sends its requests through (the Azure SDK's
`HttpTransport`): the SDK builds every request and reads every answer as it would from Azure, and this answers the calls
the store's backend makes (Put Blob, Get Blob, Get Blob Properties, Delete Blob, List Blobs), with Azure's conditions
(`If-Match`, `If-None-Match`), status codes and error codes.

It is a fake, not Azure: it answers one request at a time, as Azure evaluates a request's condition and its write as
one; it keeps blobs in memory; and it knows only the calls above. What it shows is that the backend asks Azure for the
right conditions and reads its answers right. That Azure itself keeps them is what the Azurite run in CI is for.
"""

from __future__ import annotations

import base64
import hashlib
import importlib
import threading
from email.utils import formatdate
from urllib.parse import parse_qs, unquote, urlsplit
from xml.sax.saxutils import escape

import requests
from azure.core import exceptions, pipeline, rest
from requests.structures import CaseInsensitiveDict

#: The SDK's own pieces this fake is built of: its transport and the responses its own requests transport makes.
ServiceRequestError = exceptions.ServiceRequestError
HttpTransport = pipeline.transport.HttpTransport
RequestsTransportResponse = pipeline.transport.RequestsTransportResponse
RequestsTransport = pipeline.transport.RequestsTransport
_is_rest = pipeline._tools.is_rest
_handle_non_stream_rest_response = pipeline._tools.handle_non_stream_rest_response
RestRequestsTransportResponse = importlib.import_module(
    f"{rest.__name__}._requests_basic"
).RestRequestsTransportResponse

ACCOUNT_URL = "https://fakeaccount.blob.example"


class FakeBlobService(HttpTransport):
    def __init__(self) -> None:
        self.blobs: dict[str, dict[str, tuple[bytes, str]]] = {}
        self._one_at_a_time = threading.Lock()
        self._writes = 0

    # The transport's own life: nothing to open or close.
    def __enter__(self):
        return self

    def __exit__(self, *args) -> None:
        return None

    def open(self) -> None:
        return None

    def close(self) -> None:
        return None

    def send(self, request, **kwargs):
        with self._one_at_a_time:
            status, headers, body = self._answer(request)
        r = requests.Response()
        r.status_code, r.url, r.reason = status, request.url, str(status)
        r.headers = CaseInsensitiveDict(
            {"x-ms-request-id": "fake", "x-ms-version": "2025-01-05", "Content-Length": str(len(body)), **headers}
        )
        r._content, r._content_consumed = body, True
        if _is_rest(request):
            #: As the SDK's own requests transport answers a request built by its generated code.
            rest = RestRequestsTransportResponse(request=request, internal_response=r, block_size=4096)
            if not kwargs.get("stream"):
                _handle_non_stream_rest_response(rest)
            return rest
        return RequestsTransportResponse(request, r)

    # --------------------------------------------------------------------------------------------- the calls

    def _etag(self) -> str:
        self._writes += 1
        return '"0x' + hashlib.sha256(str(self._writes).encode()).hexdigest()[:16].upper() + '"'

    @staticmethod
    def _error(status: int, code: str):
        body = f'<?xml version="1.0" encoding="utf-8"?><Error><Code>{code}</Code><Message>{code}</Message></Error>'
        return status, {"x-ms-error-code": code, "Content-Type": "application/xml"}, body.encode()

    def _answer(self, request):
        url = urlsplit(request.url)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        container, _, name = url.path.lstrip("/").partition("/")
        name = unquote(name)
        method = request.method
        held = self.blobs.setdefault(container, {})
        if method == "PUT" and not name and query.get("restype") == "container":
            return 201, {"ETag": self._etag(), "Last-Modified": formatdate(usegmt=True)}, b""
        if method == "GET" and not name and query.get("comp") == "list":
            return self._list(held, query)
        if not name:
            return self._error(400, "UnsupportedQueryParameter")
        now = held.get(name)
        if_match, if_none = request.headers.get("If-Match"), request.headers.get("If-None-Match")
        if if_none == "*" and now is not None and method == "PUT":
            return self._error(409, "BlobAlreadyExists")
        if if_match is not None and (now is None or if_match not in ("*", now[1])):
            return self._error(
                412 if now is not None else 404, "ConditionNotMet" if now is not None else "BlobNotFound"
            )
        if method == "PUT":
            if request.headers.get("x-ms-blob-type") != "BlockBlob" or "comp" in query:
                return self._error(400, "UnsupportedHeader")
            sent = getattr(request, "content", None) if _is_rest(request) else request.body
            data = sent if isinstance(sent, bytes) else bytes(sent or b"")
            etag = self._etag()
            held[name] = (data, etag)
            md5 = base64.b64encode(hashlib.md5(data, usedforsecurity=False).digest()).decode()
            return 201, {"ETag": etag, "Last-Modified": formatdate(usegmt=True), "Content-MD5": md5}, b""
        if now is None:
            return self._error(404, "BlobNotFound")
        data, etag = now
        props = {
            "ETag": etag,
            "Last-Modified": formatdate(usegmt=True),
            "x-ms-blob-type": "BlockBlob",
            "Content-Type": "application/octet-stream",
        }
        if method == "HEAD":
            return 200, {**props, "Content-Length": str(len(data))}, b""
        if method == "DELETE":
            del held[name]
            return 202, {}, b""
        if method == "GET":
            asked = request.headers.get("x-ms-range") or request.headers.get("Range")
            if asked and data:
                start, _, end = asked.removeprefix("bytes=").partition("-")
                lo, hi = int(start), min(int(end) if end else len(data) - 1, len(data) - 1)
                part = data[lo : hi + 1]
                return 206, {**props, "Content-Range": f"bytes {lo}-{hi}/{len(data)}"}, part
            return 200, props, data
        return self._error(405, "UnsupportedHttpVerb")

    def _list(self, held, query):
        prefix = query.get("prefix", "")
        names = sorted(n for n in held if n.startswith(prefix))
        marker = query.get("marker", "")
        if marker:
            names = [n for n in names if n > marker]
        most = int(query.get("maxresults", "5000"))
        page, rest = names[:most], names[most:]
        blobs = "".join(
            f"<Blob><Name>{escape(n)}</Name><Properties><Content-Length>{len(held[n][0])}</Content-Length>"
            f"<Etag>{escape(held[n][1])}</Etag><BlobType>BlockBlob</BlobType></Properties></Blob>"
            for n in page
        )
        nxt = escape(page[-1]) if rest else ""
        body = (
            f'<?xml version="1.0" encoding="utf-8"?><EnumerationResults ServiceEndpoint="{ACCOUNT_URL}/">'
            f"<Prefix>{escape(prefix)}</Prefix><MaxResults>{most}</MaxResults><Blobs>{blobs}</Blobs>"
            f"<NextMarker>{nxt}</NextMarker></EnumerationResults>"
        )
        return 200, {"Content-Type": "application/xml"}, body.encode()


class Cuttable(HttpTransport):
    """A transport that sends through `inner` (the fake, or the SDK's own to Azurite), and, while `cut` is set, fails
    every Put Blob part way through sending, before the service has the whole blob."""

    def __init__(self, inner) -> None:
        self.inner, self.cut = inner, False

    def __enter__(self):
        self.inner.__enter__()
        return self

    def __exit__(self, *args) -> None:
        self.inner.__exit__(*args)

    def open(self) -> None:
        self.inner.open()

    def close(self) -> None:
        self.inner.close()

    def send(self, request, **kwargs):
        if self.cut and request.method == "PUT" and "comp" not in parse_qs(urlsplit(request.url).query):
            raise ServiceRequestError("the connection was cut while the blob was being sent")
        return self.inner.send(request, **kwargs)
