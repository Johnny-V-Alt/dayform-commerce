"""Isolated backend regression tests; HTTP/TLS is exercised separately live."""
from .settings_production import *

SECURE_SSL_REDIRECT = False
SESSION_COOKIE_NAME = "sessionid"
CSRF_COOKIE_NAME = "csrftoken"
STORAGES["staticfiles"] = {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}
DATABASES["default"]["TEST"] = {"NAME": "test_dayform_production"}
