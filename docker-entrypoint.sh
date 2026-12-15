#!/bin/sh
set -e

# Bring the database up to date on every start, so updates apply themselves.
python manage.py migrate --noinput

exec gunicorn config.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers "${GUNICORN_WORKERS:-2}" \
    --threads "${GUNICORN_THREADS:-4}" \
    --timeout 60 \
    --forwarded-allow-ips "*" \
    --no-control-socket \
    --access-logfile - \
    "$@"
