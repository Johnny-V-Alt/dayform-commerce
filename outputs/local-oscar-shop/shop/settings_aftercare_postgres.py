"""Isolated local PostgreSQL demo, not production deployment settings."""
import environ
from .settings_handover import *  # noqa: F403
DATABASES = {'default': environ.Env().db('AFTERCARE_DATABASE_URL')}
if DATABASES['default']['ENGINE'] != 'django.db.backends.postgresql':
    raise ValueError('AFTERCARE_DATABASE_URL must select PostgreSQL.')
DATABASES['default'].update(ATOMIC_REQUESTS=True, CONN_MAX_AGE=0)
