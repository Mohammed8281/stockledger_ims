#!/bin/sh
set -e

if [ "${USE_SQLITE:-false}" != "true" ]; then
  echo "Waiting for PostgreSQL at ${POSTGRES_HOST:-db}:${POSTGRES_PORT:-5432}..."
  python - <<'EOF'
import os, socket, time

host = os.getenv("POSTGRES_HOST", "db")
port = int(os.getenv("POSTGRES_PORT", "5432"))

for attempt in range(60):
    try:
        with socket.create_connection((host, port), timeout=2):
            print("PostgreSQL is ready!")
            break
    except OSError:
        time.sleep(1)
else:
    raise SystemExit("Timed out waiting for PostgreSQL.")
EOF
fi

python manage.py migrate --noinput
python manage.py collectstatic --noinput --clear || true

if [ "${SEED_DEMO:-true}" = "true" ]; then
  python manage.py seed_demo || true
fi

exec "$@"
