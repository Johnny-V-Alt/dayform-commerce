"""Run the existing suite on PostgreSQL, using a dedicated test database."""
import json
import os
import sys
from urllib.parse import urlsplit, urlunsplit, quote
from common import APP, PYTHON, RUNTIME, EVIDENCE, environment, run

env = environment()
admin = json.loads((RUNTIME / "database-admin.json").read_text(encoding="utf-8"))
url = urlsplit(env["DATABASE_URL"])
env["DATABASE_URL"] = urlunsplit(url._replace(netloc=f"{admin['username']}:{quote(admin['password'])}@127.0.0.1:55433"))
env["DJANGO_SETTINGS_MODULE"] = "shop.settings_postgres_tests"
labels = sys.argv[1:] or ["store"]
log = "postgres-operations-tests.log" if labels == ["store.tests_operations"] else "postgres-tests.log"
run([PYTHON, "-X", "utf8", APP / "manage.py", "test", *labels, "--noinput", "-v", "1"], env=env, output=EVIDENCE / log)
print("PostgreSQL business and operations tests passed; see evidence/production/postgres-tests.log")
