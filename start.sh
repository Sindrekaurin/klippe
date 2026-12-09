#!/bin/sh
# Startskript for Railway. Kjører ved hver utrulling før webserveren starter.
set -e

python manage.py migrate --noinput
python manage.py ensure_admin
python manage.py collectstatic --noinput

# Sett SEED_DEMO=1 første gang for å legge inn demosalongen. Fjern variabelen etterpå,
# siden seed_demo tilbakestiller tilbud og arbeidstider hver gang den kjører.
if [ "$SEED_DEMO" = "1" ]; then
  python manage.py seed_demo
fi

exec gunicorn config.wsgi --bind 0.0.0.0:${PORT:-8000} --workers ${WEB_CONCURRENCY:-2} --access-logfile -
