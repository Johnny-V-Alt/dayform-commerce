"""Read-only snapshot of original SQLite; compare to the migrated source."""
import json
import sqlite3
import requests
from common import APP, RUNTIME, EVIDENCE, environment, manage, write_json
from backup_restore import canonical

snapshot = RUNTIME / "original-after.sqlite3"
with sqlite3.connect(f"file:{(APP / 'data/db.sqlite3').as_posix()}?mode=ro", uri=True) as source, sqlite3.connect(snapshot) as target:
    source.backup(target)
env = {**environment(), "DJANGO_SETTINGS_MODULE": "shop.settings_snapshot", "SOURCE_SQLITE": str(snapshot)}
exported = RUNTIME / "original-after.json"
manage("export_business", "--output", exported, env=env, output=EVIDENCE / "original-export.log")
assert canonical(exported) == canonical(RUNTIME / "source.json"), "Original business data changed during rehearsal"
client = requests.Session()
client.trust_env = False
statuses = {}
for path in ("/", "/catalogue/", "/basket/", "/dashboard/", "/health/live/", "/health/ready/"):
    response = client.get("http://127.0.0.1:8001" + path, timeout=15)
    assert response.status_code == 200, path
    statuses[path] = response.status_code
write_json(EVIDENCE / "original-preserved.json", {"all_persisted_business_rows_match_initial_snapshot": True, "records": len(canonical(exported)),
                                                "http_statuses": statuses})
print(json.dumps({"original_rows_unchanged": True, "records": len(canonical(exported)), "http_checks": len(statuses)}))
