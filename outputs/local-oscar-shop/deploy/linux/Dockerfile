# Adapted from Cookiecutter Django's production Django Dockerfile (BSD-3).
FROM python:3.11-slim-bookworm@sha256:ef56ae98435cc40d8a27020b0b32a9941515acd5840f0fba34858bb34dd362d1 AS python-build-stage
ARG APP_HOME=/app
WORKDIR ${APP_HOME}
COPY requirements.txt requirements-production.txt ./
RUN pip wheel --wheel-dir /wheels -r requirements-production.txt

FROM python:3.11-slim-bookworm@sha256:ef56ae98435cc40d8a27020b0b32a9941515acd5840f0fba34858bb34dd362d1 AS python-run-stage
ARG APP_HOME=/app
WORKDIR ${APP_HOME}
RUN addgroup --system django \
  && adduser --system --ingroup django --home /home/django django
RUN apt-get update && apt-get install --no-install-recommends -y \
  libpq5 gettext wait-for-it \
  && rm -rf /var/lib/apt/lists/*
COPY --from=python-build-stage /wheels /wheels
RUN pip install --no-cache-dir /wheels/* && rm -rf /wheels
COPY --chown=django:django . ${APP_HOME}
COPY --chown=django:django deploy/linux/entrypoint /entrypoint
COPY --chown=django:django deploy/linux/start /start
RUN sed -i 's/\r$//g' /entrypoint /start \
  && chmod +x /entrypoint /start \
  && mkdir -p /app/data/media \
  && chown -R django:django /app/data
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DJANGO_SETTINGS_MODULE=shop.settings_production STOREFRONT_DATA_DIR=/app/data
USER django
ENTRYPOINT ["/entrypoint"]
