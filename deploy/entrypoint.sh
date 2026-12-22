#!/bin/sh
# Migrate, seed (idempotent upsert of the pinned dataset), then serve.
set -eu
echo "twiggy: boot $(date -u +%FT%TZ) python=$(python -c 'import platform;print(platform.python_version())')"
python - <<'PY'
import os, urllib.parse
u = urllib.parse.urlsplit(os.environ.get("DATABASE_URL", ""))
print(f"twiggy: env APP_ENV={os.environ.get('APP_ENV')} db_host={u.hostname} db_port={u.port} "
      f"db_name={u.path.lstrip('/')} query={u.query}")
PY
echo "twiggy: checking database reachability"
python - <<'PY'
import os, socket, sys, time, urllib.parse
u = urllib.parse.urlsplit(os.environ["DATABASE_URL"])
for attempt in range(1, 13):
    try:
        socket.create_connection((u.hostname, u.port or 5432), timeout=5).close()
        print(f"twiggy: database TCP reachable (attempt {attempt})")
        break
    except OSError as exc:
        print(f"twiggy: database not reachable yet ({exc}); retrying", flush=True)
        time.sleep(5)
else:
    sys.exit("twiggy: database unreachable after 60s")
PY
echo "twiggy: applying migrations"
alembic upgrade head
echo "twiggy: seeding catalogue"
python -m twiggy_api.seed
echo "twiggy: starting api"
exec uvicorn twiggy_api.main:app --host 0.0.0.0 --port 8000 \
  --proxy-headers --forwarded-allow-ips='10.0.0.0/8,172.16.0.0/12,192.168.0.0/16' --timeout-keep-alive 75 --no-server-header
