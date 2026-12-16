#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
dc=(docker compose --env-file .env.lightsail -f compose.lightsail.yaml)
"${dc[@]}" config --quiet
# Build sequentially to reduce peak memory on the 2 GB instance.
"${dc[@]}" build backend
"${dc[@]}" build web
"${dc[@]}" up -d --wait db
"${dc[@]}" run --rm backend python manage.py migrate --noinput
"${dc[@]}" run --rm backend python manage.py collectstatic --noinput
"${dc[@]}" run --rm backend python manage.py check --deploy --fail-level ERROR
"${dc[@]}" up -d --wait
"${dc[@]}" ps
echo "Services started. Verify HTTPS and /api/health/ using your public hostname."
