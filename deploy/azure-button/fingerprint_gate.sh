#!/usr/bin/env bash
# The Deploy-to-Azure button's fingerprint gate: an image is taken only where its fingerprint is the release's.
#
# An image's fingerprint is the SHA-256 of its config's `rootfs.diff_ids`, joined by commas: the content of its layers,
# whatever registry holds it and however it was compressed. The release notes list each image's fingerprint; the
# template carries them. On the copy path (`az acr import` of the release's image by digest) and on the build path
# (the image built from the release's source at its tag), the image's config is read from the user's registry and
# its fingerprint compared with the release's. A mismatch stops the deployment, naming the image, before the console's
# app is made.
#
# usage: fingerprint_gate.sh <image name> <config json file> <expected fingerprint (64 hex)>
# exit 0 where they are equal; 1 naming the image and both fingerprints where they differ; 2 where the config holds
# no diff_ids or the arguments are wrong.
set -euo pipefail

if [ $# -ne 3 ]; then
  echo "usage: fingerprint_gate.sh <image name> <config json file> <expected fingerprint>" >&2
  exit 2
fi
name="$1"; config="$2"; want="$3"
if ! printf '%s' "$want" | grep -Eq '^[0-9a-f]{64}$'; then
  echo "refusing: the expected fingerprint for $name is not 64 hex characters" >&2
  exit 2
fi
ids="$(jq -r 'if (.rootfs.diff_ids | type) == "array" and (.rootfs.diff_ids | length) > 0 then .rootfs.diff_ids | join(",") else empty end' "$config")"
if [ -z "$ids" ]; then
  echo "refusing: $name's config holds no layers (rootfs.diff_ids): the deployment stops before the console is made" >&2
  exit 2
fi
got="$(printf '%s' "$ids" | sha256sum | cut -d' ' -f1)"
if [ "$got" != "$want" ]; then
  echo "refusing: $name's fingerprint is $got, not the release's $want: the deployment stops before the console is made" >&2
  exit 1
fi
echo "$name: fingerprint $got, the release's"
