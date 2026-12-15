#!/bin/sh
# frontend/entrypoint.sh
# Auto-provisions a self-signed TLS certificate on first startup (if none mounted)
# and launches Apache httpd 2.4 with TLS + hardened headers.
set -eu

export FRONTEND_HTTPS_PORT="${FRONTEND_HTTPS_PORT:-18443}"

SSL_DIR="/usr/local/apache2/conf/ssl"
CERT_FILE="$SSL_DIR/server.crt"
KEY_FILE="$SSL_DIR/server.key"

mkdir -p "$SSL_DIR"

if [ ! -f "$CERT_FILE" ] || [ ! -f "$KEY_FILE" ]; then
  echo "[frontend-entrypoint] Generating self-signed TLS certificate for localhost (SAN: localhost, 127.0.0.1)..."
  openssl req -x509 -nodes -newkey rsa:2048 -days 365 \
    -keyout "$KEY_FILE" \
    -out "$CERT_FILE" \
    -subj "/C=SK/ST=Kosice/L=Kosice/O=TUKE MAIS Evaluation/OU=Security/CN=localhost" \
    -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" >/dev/null 2>&1
  chmod 600 "$KEY_FILE"
  chmod 644 "$CERT_FILE"
fi

exec httpd-foreground
