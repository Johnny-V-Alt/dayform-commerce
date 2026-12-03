"""Deployment settings adapted from Cookiecutter Django (BSD-3-Clause).

Source/commit and original files: deploy/vendor/cookiecutter-django/SOURCE.json.
Existing Oscar apps, models and business settings are retained.
"""
import os
from pathlib import Path
from urllib.parse import urlsplit

import environ
from django.core.exceptions import ImproperlyConfigured
from .settings import *  # noqa: F403

env = environ.Env()
DEBUG = False
SECRET_KEY = env("DJANGO_SECRET_KEY")
if len(SECRET_KEY) < 50 or SECRET_KEY.startswith("django-insecure-"):
    raise ImproperlyConfigured("Use a production secret of at least 50 characters.")
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS")
if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS:
    raise ImproperlyConfigured("Set explicit production hosts.")
DATABASES = {"default": env.db("DATABASE_URL")}
if DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
    raise ImproperlyConfigured("Production requires PostgreSQL.")
DATABASES["default"].update(ATOMIC_REQUESTS=True, CONN_MAX_AGE=60, CONN_HEALTH_CHECKS=True)
CSRF_TRUSTED_ORIGINS = env.list("DJANGO_CSRF_TRUSTED_ORIGINS")
if not CSRF_TRUSTED_ORIGINS or any(urlsplit(origin).scheme != "https" for origin in CSRF_TRUSTED_ORIGINS):
    raise ImproperlyConfigured("Production CSRF origins must use HTTPS.")
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
SESSION_COOKIE_NAME = "__Secure-sessionid"
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_NAME = "__Secure-csrftoken"
SECURE_HSTS_SECONDS = env.int("DJANGO_SECURE_HSTS_SECONDS", default=3600)
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REDIRECT_EXEMPT = [r"^health/live/$", r"^health/ready/$"]
MIDDLEWARE = [MIDDLEWARE[0], "whitenoise.middleware.WhiteNoiseMiddleware", *MIDDLEWARE[1:]]
STATIC_ROOT = Path(env("DJANGO_STATIC_ROOT", default=str(DATA_DIR / "staticfiles")))
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
LOGGING = {
    "version": 1, "disable_existing_loggers": False,
    "formatters": {"production": {"format": "%(levelname)s %(asctime)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "production"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {"django.server": {"handlers": ["console"], "level": "WARNING", "propagate": False}},
}
PRODUCTION_REHEARSAL = env.bool("PRODUCTION_REHEARSAL", default=False)
if PRODUCTION_REHEARSAL:
    # The rehearsal cannot contact a payment provider, carrier or real mailbox.
    PAYPAL_CLIENT_ID = PAYPAL_CLIENT_SECRET = PAYPAL_WEBHOOK_ID = ""
    EASYPOST_API_KEY = ""
    STOREFRONT_CHECKOUT_MODE = "demo"
    STOREFRONT_EMAIL_MODE = "local"
    POST_OFFICE = {**POST_OFFICE, "BACKENDS": {"local": "django.core.mail.backends.filebased.EmailBackend"}}
    EMAIL_FILE_PATH = DATA_DIR / "emails"
    EMAIL_FILE_PATH.mkdir(exist_ok=True)
SENTRY_DSN = env("SENTRY_DSN", default="")
if SENTRY_DSN:
    import sentry_sdk
    from sentry_sdk.integrations.django import DjangoIntegration
    from sentry_sdk.integrations.logging import LoggingIntegration
    from store.operations import scrub_sentry
    sentry_sdk.init(dsn=SENTRY_DSN, integrations=[DjangoIntegration(), LoggingIntegration(level=20, event_level=40)],
                    environment=env("SENTRY_ENVIRONMENT", default="production"), send_default_pii=False,
                    include_local_variables=False, traces_sample_rate=0, before_send=scrub_sentry)
