#!/bin/sh
# check_image.sh IMAGE: inside the console's image, that SSL_CERT_FILE is set and names a file that is there and not
# empty, and psycopg's own libpq's version, printed as a record. Exit 0 where all hold; otherwise 1, saying which.
# psycopg-binary's libpq and OpenSSL find no system roots without SSL_CERT_FILE (deploy/service/Dockerfile).
set -eu
image=${1:?usage: check_image.sh IMAGE}
docker run --rm --entrypoint sh "$image" -c '
  if [ -z "${SSL_CERT_FILE:-}" ]; then echo "check_image: SSL_CERT_FILE is not set"; exit 1; fi
  if [ ! -s "$SSL_CERT_FILE" ]; then echo "check_image: $SSL_CERT_FILE is missing or empty"; exit 1; fi
  echo "check_image: SSL_CERT_FILE=$SSL_CERT_FILE, $(wc -c < "$SSL_CERT_FILE") bytes"
  python -c "import psycopg; print(\"check_image: psycopg\", psycopg.__version__, \"libpq\", psycopg.pq.version(), \"impl\", psycopg.pq.__impl__)"
'
