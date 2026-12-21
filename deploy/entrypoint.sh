#!/bin/sh
# Migrate, seed (idempotent upsert of the pinned dataset), then serve.
set -eu
echo "twiggy: applying migrations"
alembic upgrade head
echo "twiggy: seeding catalogue"
python -m twiggy_api.seed
echo "twiggy: starting api"
exec uvicorn twiggy_api.main:app --host 0.0.0.0 --port 8000 \
  --proxy-headers --forwarded-allow-ips='*' --timeout-keep-alive 75 --no-server-header
