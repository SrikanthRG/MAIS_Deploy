#!/bin/sh
# frontend/entrypoint.sh (TUKE KPI Student PaaS / Coolify)
# External TLS is terminated by Coolify's Traefik proxy; Apache serves HTTP :80
# with hardened security headers and reverse-proxies /api/, /health/ready, and /openapi.json.
set -eu

exec httpd-foreground
