"""Collect current status and completed acceptance evidence without secrets."""
import json
import os
import re
import sys
from datetime import datetime, timezone
import requests
from common import APP, RUNTIME, EVIDENCE, environment, write_json

os.environ.update(environment())
sys.path.insert(0, str(APP))
import django
django.setup()
from django.db import connection
from django.urls import get_resolver
from oscar.core.loading import get_model

def leaves(patterns):
    return sum(leaves(p.url_patterns) if hasattr(p, "url_patterns") else 1 for p in patterns)

def read(name):
    return json.loads((EVIDENCE / name).read_text(encoding="utf-8"))

tests = {}
for backend in ("sqlite", "postgres"):
    data = (EVIDENCE / f"{backend}-tests.log").read_bytes()
    text = data.decode("utf-16" if data.startswith(b"\xff\xfe") else "utf-8")
    result = re.search(r"Ran (\d+) tests in .*?\n\s*\nOK", text)
    assert result, backend
    tests[backend] = int(result.group(1))
with connection.cursor() as cursor:
    cursor.execute("SELECT rolsuper, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname=current_user")
    flags = cursor.fetchone()
assert flags == (False, False, False), "Application database role has excessive privileges"
client = requests.Session()
client.trust_env = False
client.verify = str(RUNTIME / "tls/ca.pem")
response = client.get("https://localhost:8443/health/ready/", timeout=10)
assert response.status_code == 200
search = client.get("https://localhost:8443/search/?q=Notebook", timeout=15)
assert search.status_code == 200 and "Notebook" in search.text
schedule = json.loads((RUNTIME / "backup-schedule.json").read_text())
services = json.loads((RUNTIME / "services.json").read_text())
assert schedule["healthy"] and "backup" in services["children"]
report = {"checked_at": datetime.now(timezone.utc).isoformat(), "scope": "local deployment and restore rehearsal",
          "tests_passed": tests, "original_sqlite_rows_preserved": read("original-preserved.json")["records"],
          "migration_records": read("migration.json")["records"], "restore_records": read("restore.json")["records"],
          "restore_media_exact_match": read("restore.json")["media_sha256_match"], "backup_media_files": read("backup.json")["media_files"],
          "restored_checkout": read("restored-runtime.json")["checkout_on_restored_database"],
          "main_rehearsal_order_count": get_model("order", "Order").objects.count(),
          "production_django_route_count": leaves(get_resolver().url_patterns),
          "application_database_role_is_not_superuser": True, "current_https_ready": True, "current_search_passed": True,
          "supervised_components": sorted(services["children"]), "daily_backup_healthy": schedule["healthy"],
          "next_backup_utc": schedule["next_run_at"], "reuse": {k: v for k, v in read("reuse.json").items() if k not in {"unchanged", "adapted"}},
          "unverified": ["Linux container build/start and restore", "public DNS and ACME", "host reboot recovery", "remote alerts", "offsite backup", "real payment/SMTP/carrier"]}
assert report["production_django_route_count"] == 195
assert report["restore_records"] == 639 and report["backup_media_files"] == 60
write_json(EVIDENCE / "final.json", report)
print(json.dumps(report, indent=2))
