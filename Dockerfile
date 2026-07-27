FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=on \
    PIP_DEFAULT_TIMEOUT=100 \
    DJANGO_SETTINGS_MODULE=config.settings.prod

WORKDIR /app

# No apt, no compiler. `psycopg[binary]` ships a wheel with libpq statically
# linked, which is the entire point of the `[binary]` extra — every other
# dependency here is pure Python.
#
# There used to be a `build-essential libpq-dev` install here followed by
# `apt-get purge --auto-remove` with no package names, which removes nothing.
# So a C toolchain shipped in the final image and was pulled on every deploy:
# 825 MB, of which about 600 was a compiler nothing ever ran.

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# collectstatic needs prod settings for whitenoise's manifest storage, but prod
# refuses to boot without a real SECRET_KEY/DATABASE_URL by design (see
# config/settings/prod.py). These are build-scope only: never persisted to the
# image layers' environment, never used to serve traffic.
RUN SECRET_KEY=build-time-only DATABASE_URL=sqlite:////tmp/build.sqlite3 \
    python manage.py collectstatic --noinput

RUN useradd -m appuser && chown -R appuser /app
USER appuser

EXPOSE 8000

# Migrate then serve. One web container only — the live games keep their
# simulation in process memory (see CLAUDE.md), so this must not be replicated.
CMD ["sh", "-c", "python manage.py migrate --noinput && exec daphne -b 0.0.0.0 -p 8000 config.asgi:application"]
