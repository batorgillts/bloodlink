#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p deploy/backups
backup="deploy/backups/bloodlink-$(date -u +%Y%m%dT%H%M%SZ)-$$.sql.gz"
docker compose --env-file .env.lightsail -f compose.lightsail.yaml exec -T db \
  pg_dump -U bloodlink -d bloodlink --no-owner --no-acl | gzip > "$backup"
gzip -t "$backup"
echo "Database backup: $backup (copy it off the instance before deleting AWS resources)."
