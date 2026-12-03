"""Read a task-owned SQLite snapshot using native Django serializers."""
import os
from .settings import *  # noqa: F403
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": os.environ["SOURCE_SQLITE"]}}
