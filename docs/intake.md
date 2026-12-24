# Sending runs to a deployed console

A pipeline delivers a finished run to a console with one HTTP request, `POST /v1/runs`. This is the whole
contract: what to send, with which credential, every answer the console can give and what to do with each, and two
examples that send a run folder made by `onetrace`. Each statement names the file and line it comes from, as of
this release; `tests/test_intake_contract.py` checks the answers below against the route.

## The request

- **Method and path:** `POST /v1/runs` (`src/onetrace_console/serve.py:2121-2280`).
- **Body:** a tar archive of the run folder (`src/onetrace_console/folder_load.py:80-114` builds it for a folder load):
  - every file of the run folder, each under its path relative to the folder, with `/` between parts and no
    leading `./` or `/`; regular files only, no links or devices (`src/onetrace_console/ingest.py:358-508`);
  - a `SHA256SUMS` file covering every other file, one `<sha256>  <path>` line each, in the format `sha256sum`
    writes. A run folder that holds one already is sent with it as it is, and the console checks it
    (`src/onetrace_console/ingest.py:546-568`);
  - the run's `MANIFEST.json` (`src/onetrace_console/ingest.py:600-627`).

  Send the files in the order of their paths, as the examples do: the archive's bytes are kept as the run's
  bundle, and the same run sent in another order is the same run with a differently ordered bundle.
- **Only a finished run:** a folder that still holds onetrace's `.lock` is still being recorded. The console's own
  folder load refuses to send one (`src/onetrace_console/folder_load.py:80-114`); a sender should too.
- **Content type:** send `Content-Type: application/x-tar`. The route does not read it: the body is read as an
  archive whatever the header says.
- **Size:** the body may hold at most `max_request_body` bytes, 64 MiB unless configured
  (`src/onetrace_console/config.py:288-288`). A larger body is refused before any of it is read (413, below). The
  archive's own limits (members, sizes) are checked as it is read, and a delivery over them is refused (422).
- **Time:** the whole body must arrive within `request_timeout_seconds`, 30 unless configured
  (`src/onetrace_console/config.py:303-303`), or the request is answered 408.

## The credential

- **An ingester's bearer token** in the `Authorization` header: `Authorization: Bearer <token>`
  (`src/onetrace_console/serve.py:1133-1137`). Nowhere else is read: not a query parameter, not a cookie, not the body.
- **It grants delivery and nothing else:** a token's role is `ingester` (`src/onetrace_console/roles.py:18-18`), which
  reaches `POST /v1/runs` and `POST /v1/decisions` (`src/onetrace_console/roles.py:168-168`) and no page, and includes
  no other role. A token on any other route is answered 403.
- **Made and revoked by an admin, on the machine that holds the store, never over the web:**
  - `onetrace-console token create <principal>`, or with teams, `onetrace-console token create <principal> --team
    <team>` (`src/onetrace_console/__main__.py:1064-1064`). The token is printed once
    (`src/onetrace_console/__main__.py:1078-1078`); the console keeps only its hash
    (`src/onetrace_console/ingester_tokens.py:80-81`).
  - `onetrace-console token revoke <id>` (`src/onetrace_console/__main__.py:1082-1084`). A revoked token is answered as an
    unknown one, 401 (`src/onetrace_console/ingester_tokens.py:165-166`).
- **Keep it out of everything else:** never put the token in a URL, in a run folder, in a `.sink` file or in a
  log. Pass it to the sender in an environment variable or a secret store, as the examples below do. The console
  writes no token to its own log.
- **With sign-in off, no credential is checked, so a delivery is taken only on a loopback listener:** where
  `sign_in.enabled` is false, the route takes a delivery only when the console listens on a loopback address, as the
  local console does. On any other address it is refused 403 before its body is read, with words naming the fix:
  turn sign-in on and deliver with an ingester token, or listen on 127.0.0.1 (`src/onetrace_console/serve.py:2084-2084`).
  The console also says at start that sign-in is off (`src/onetrace_console/serve.py:5094-5094`). A deployed console has
  sign-in on.
- **With teams,** a run is stored in the team its token is bound to; a token bound to no team is refused (403,
  below).

## Every answer

Each answer is one of four kinds, and a sender acts on the kind:

- **done:** the run is stored. Nothing more to do.
- **done before:** the run was already held. None of the delivery's files was stored; nothing more to do.
- **refused:** the delivery or the request is wrong, and sending the same bytes again gets the same answer. Do not
  retry; report it, with the answer's body.
- **try again later:** nothing was stored, and the same delivery may succeed later. Retry after the
  `Retry-After` header's seconds where it is given, else after a growing wait, a bounded number of times.

The route's answers:

| Code | When | Body | Kind | From |
| --- | --- | --- | --- | --- |
| `200` | The run is stored, or it was already held under its key with the same files (below). | JSON: `accepted` true, `stored` (`"new"`, or `"held"` for a run held already), `run_key`, `run_id`, `check_verdict`, `pages` | done, or done before | `src/onetrace_console/serve.py:2774-2774` |
| `400` | `Content-Length` is not a whole number, or is negative; on a local console, not exactly one `Host`, or more than one `Origin` or `Sec-Fetch-Site`. | text | refused | `src/onetrace_console/serve.py:2091-2091`, `src/onetrace_console/serve.py:2095-2095`, `src/onetrace_console/serve.py:917-917` |
| `401` | Sign-in is on and the request carries no token, or an unknown or revoked one. | text | refused | `src/onetrace_console/serve.py:1401-1401` |
| `403` | A credential that is not an ingester's (a browser session); a console with teams and a token bound to none (JSON, with `accepted` false); a public console, which refuses every delivery; with sign-in off, a console listening on an address that is not loopback; on a local console, a write that names another origin or site; a session cookie from another origin. | text, or JSON for teams | refused | `src/onetrace_console/serve.py:1365-1365`, `src/onetrace_console/serve.py:2678-2678`, `src/onetrace_console/serve.py:2064-2064`, `src/onetrace_console/serve.py:935-935`, `src/onetrace_console/serve.py:939-939`, `src/onetrace_console/serve.py:981-981`, `src/onetrace_console/serve.py:2084-2084` |
| `408` | The body did not arrive in full within `request_timeout_seconds`, or the connection closed before it had. | text | try again later | `src/onetrace_console/serve.py:2116-2116` |
| `409` | The console holds a run under this key and its files are not the delivery's, byte for byte (deliver a changed run under a new run id). Or it cannot read the held record, or the record names an object the store is missing (an admin must act on the store). A held record is never repaired. | JSON: `accepted` false, `rows`, `body` | refused | `src/onetrace_console/ingest.py:248-248`, `src/onetrace_console/ingest.py:999-999`, `src/onetrace_console/ingest.py:1006-1006` |
| `413` | The body's `Content-Length` is over `max_request_body`. | text | refused | `src/onetrace_console/serve.py:2103-2103` |
| `421` | A local console, and the request's `Host` is not its own loopback address. | text | refused | `src/onetrace_console/serve.py:927-927` |
| `422` | A damaged delivery: not a readable archive, a path outside the run, a link, over the archive's limits, a file not matching `SHA256SUMS` or not listed in it, no `MANIFEST.json`, a format the console does not store, or the verifier's refusal. | JSON: `accepted` false, `rows`, `body`, `from_verifier` (true where `body` is the verifier's own words) | refused | `src/onetrace_console/ingest.py:220-220` |
| `500` | An error the console did not expect. Its log holds the cause under the reference the body names. | text, with a reference | try again later, a few times; then report it with the reference | `src/onetrace_console/serve.py:4316-4316` |
| `503` | Another replica is writing this run now; the store's folder stayed in use by another process; or the audit record could not be written, and the run was taken back. | `Retry-After: 1` on each: JSON for the first two (`src/onetrace_console/serve.py:2724-2724`); text for the third (`src/onetrace_console/serve.py:1202-1202`) | try again later | `src/onetrace_console/ingest.py:1032-1032`, `src/onetrace_console/ingest.py:1066-1066`, `src/onetrace_console/serve.py:1202-1202` |

A run whose checks find it contradicted is still stored and answered 200, with its verdict in `check_verdict`: a
422 is for a damaged delivery, never for a verdict (`src/onetrace_console/ingest.py:206-215`).

Before any route, the HTTP server itself answers a request it cannot read: 400 for a malformed request line or
header, 414 for a request line too long, 431 for a header line too long or too many headers, and 505 for an HTTP
version it does not speak. Each is refused; fix the sender.

## Idempotence

A run is keyed by its run id and chain head, both read from its `MANIFEST.json`, and by its team where the console
has teams (`src/onetrace_console/ingest.py:987-991`). Sending a run whose key is held already, with the held run's files
byte for byte, is answered 200 and stores none of them (`src/onetrace_console/ingest.py:1010-1010`), so a sender may retry
any delivery without making a second copy. Both answers are 200; the answer's `stored` says which it was, `"new"`
for a run stored now and `"held"` for one held already (`src/onetrace_console/serve.py:2777-2777`). The held run is
checked again, as on its first delivery, and that check is recorded on it (`src/onetrace_console/serve.py:2738-2738`);
the answer's `check_verdict` is that check's.

The files are compared, not the archive: each path and the sha256 of its bytes, against the held record, which keeps
every file by that sha256. The same folder packed again, by any tool and in any order, is the same delivery. A
delivery under a held key whose files differ in any way (one file more, one file fewer, or one changed) is refused
409, with `accepted` false and `body` saying the run is held with other bytes
(`src/onetrace_console/ingest.py:248-248`). The held run is kept as it was. A changed run is delivered under a new run
id.

With replicas, two replicas given the same run at once store it once: one writes it, and the other answers it as
held (or 409 where its files differ), or 503 while the first is still writing (`src/onetrace_console/ingest.py:1030-1030`).

## TLS

The console expects to be reached over TLS. It either serves HTTPS itself, with `sign_in.tls_cert_path` and
`sign_in.tls_key_path` both set (`src/onetrace_console/config.py:57-57`), or listens on loopback behind a proxy that
terminates TLS (`src/onetrace_console/signin.py:61-62`). With sign-in on, a plain-HTTP listener on any other address
refuses to start, in words, with its fix (`src/onetrace_console/serve.py:4835-4845`). With sign-in off it starts
(`src/onetrace_console/signin.py:39-40`), over plain HTTP, with the warning above, and takes no delivery on an address
that is not loopback. The token is a bearer credential:
send it only over HTTPS, or to a loopback address.

## Examples

Both send one finished run folder to the console at `CONSOLE_URL`, with the token in `CONSOLE_TOKEN`, and exit 0
for done or done before. `tests/test_intake_contract.py` runs each against a console on loopback with a run folder
`onetrace` made.

### With curl

For a Linux shell with GNU `find`, `tar`, `sha256sum` and `curl`. It exits 75 for try again later and 1 for
refused.

```sh
#!/bin/sh
# send-run RUN_FOLDER: deliver one finished run folder to $CONSOLE_URL with the token in $CONSOLE_TOKEN.
set -eu
run=$1
if [ -e "$run/.lock" ]; then echo "$run is still being recorded" >&2; exit 1; fi
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R "$run" "$work/run"
cd "$work/run"
if [ ! -f SHA256SUMS ]; then
  find . -type f -printf '%P\n' | LC_ALL=C sort | xargs -d '\n' sha256sum -- > "$work/SHA256SUMS"
  mv "$work/SHA256SUMS" SHA256SUMS
fi
find . -type f -printf '%P\n' | LC_ALL=C sort | tar -cf "$work/run.tar" --no-recursion -T -
code=$(curl -sS -o "$work/answer" -w '%{http_code}' -X POST \
  -H "Authorization: Bearer $CONSOLE_TOKEN" -H 'Content-Type: application/x-tar' \
  --data-binary @"$work/run.tar" "$CONSOLE_URL/v1/runs")
cat "$work/answer"
case $code in
  200) exit 0 ;;
  408|500|503) exit 75 ;;
  *) exit 1 ;;
esac
```

### In Python

The standard library only. It retries an answer of the try-again-later kind, and returns the last answer.

```python
"""send_run.py RUN_FOLDER: deliver one finished run folder to CONSOLE_URL with the token in CONSOLE_TOKEN."""

import hashlib
import io
import json
import os
import sys
import tarfile
import time
import urllib.error
import urllib.request
from pathlib import Path, PurePosixPath

AGAIN = (408, 500, 503)


def delivery(folder: Path) -> bytes:
    """The run folder as one archive: every file, in path order, and a SHA256SUMS covering them."""
    if (folder / ".lock").exists():
        raise SystemExit(f"{folder} is still being recorded; send it once the run has finished")
    files = {}
    for path in sorted(folder.rglob("*"), key=lambda p: PurePosixPath(p.relative_to(folder).as_posix())):
        if path.is_symlink():
            raise SystemExit(f"{path} is a link, and a run folder holds files only")
        if path.is_file():
            files[path.relative_to(folder).as_posix()] = path.read_bytes()
    if "SHA256SUMS" not in files:
        sums = "".join(f"{hashlib.sha256(b).hexdigest()}  {p}\n" for p, b in sorted(files.items()))
        files["SHA256SUMS"] = sums.encode("utf-8")
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w") as tar:
        for name, blob in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(blob)
            tar.addfile(info, io.BytesIO(blob))
    return out.getvalue()


def send(folder, url: str, token: str, attempts: int = 5):
    """(status, answer): the answer is the JSON body where there is one, else its text."""
    body = delivery(Path(folder))
    for attempt in range(attempts):
        request = urllib.request.Request(
            url.rstrip("/") + "/v1/runs",
            data=body,
            method="POST",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/x-tar"},
        )
        try:
            with urllib.request.urlopen(request, timeout=300) as answer:
                return answer.status, json.loads(answer.read())
        except urllib.error.HTTPError as e:
            said = e.read().decode("utf-8", "replace")
            if e.code in AGAIN and attempt + 1 < attempts:
                time.sleep(int(e.headers.get("Retry-After") or 2**attempt))
                continue
            try:
                return e.code, json.loads(said)
            except ValueError:
                return e.code, said
    raise AssertionError("unreachable")


if __name__ == "__main__":
    status, answer = send(sys.argv[1], os.environ["CONSOLE_URL"], os.environ["CONSOLE_TOKEN"])
    print(status, json.dumps(answer) if isinstance(answer, dict) else answer)
    sys.exit(0 if status == 200 else 75 if status in AGAIN else 1)
```
