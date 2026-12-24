#!/usr/bin/env bash
# The Deploy-to-Azure button's first step: before anything is made, the region must offer PostgreSQL Flexible's
# Burstable B1ms to this subscription. Otherwise the deployment stops here, naming the missing SKU and the region.
#
# Inputs: LOCATION, SKU (Standard_B1ms). Run by the template's first deployment script (Azure CLI).
set -euo pipefail

#: --only-show-errors: list-skus warns about pricing on stderr, which ARM would show as the step's first error, ahead
#: of the refusal.
offered="$(az postgres flexible-server list-skus --location "$LOCATION" -o json --only-show-errors \
  | jq --arg sku "$SKU" '[.. | objects | select(.name? == $sku)] | length')"
if [ "${offered:-0}" -eq 0 ]; then
  echo "refusing: PostgreSQL Flexible's $SKU is not offered to this subscription in $LOCATION: nothing was made. Choose another region." >&2
  exit 1
fi
echo "$SKU is offered in $LOCATION"
