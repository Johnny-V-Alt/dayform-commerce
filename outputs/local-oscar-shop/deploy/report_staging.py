"""Final local acceptance summary; never claims remote PayPal verification."""
from datetime import datetime, timezone
import json
import os
import re
import sys
import psutil
import requests
from common import APP, write_json
from staging_common import STAGE, REPORTS, stage_environment
from staging_runtime import PORTS

os.environ.update(stage_environment())
sys.path.insert(0, str(APP))
import django
django.setup()
from django.db import connection
from oscar.core.loading import get_model
from store.models import PayPalPayment, PayPalRefund, PayPalWebhook

tests = {}
for backend in ("sqlite", "postgres"):
    data = (REPORTS / f"{backend}-tests.log").read_bytes()
    text = data.decode("utf-16" if data.startswith(b"\xff\xfe") else "utf-8")
    match = re.search(r"Ran (\d+) tests in .*?\n\s*\nOK", text)
    assert match, backend
    tests[backend] = int(match.group(1))
services = json.loads((STAGE / "services.json").read_text())
assert len(services["children"]) == 8 and all(psutil.pid_exists(pid) for pid in services["children"].values())
listeners = [item for item in psutil.net_connections(kind="inet") if item.status == "LISTEN" and item.laddr.port in PORTS]
assert {item.laddr.port for item in listeners} == set(PORTS)
assert all(item.laddr.ip in {"127.0.0.1", "::1"} for item in listeners)
with connection.cursor() as cursor:
    cursor.execute("SELECT rolsuper, rolcreatedb, rolcreaterole FROM pg_roles WHERE rolname=current_user")
    assert cursor.fetchone() == (False, False, False)
counts = {"orders": get_model("order", "Order").objects.count(), "payments": PayPalPayment.objects.count(),
          "refunds": PayPalRefund.objects.count(), "webhooks": PayPalWebhook.objects.count()}
assert not any(counts.values())
stock = list(get_model("partner", "StockRecord").objects.values("partner_sku", "price_currency", "num_in_stock", "num_allocated"))
assert len(stock) == 2 and all(row["price_currency"] == "USD" and row["num_in_stock"] == 100 and not row["num_allocated"] for row in stock)
client = requests.Session(); client.trust_env = False
assert client.get("http://127.0.0.1:8003/health/ready/", timeout=10).status_code == 200
qa = client.get("http://127.0.0.1:8004/catalogue/", timeout=10)
assert "OFFLINE QA (read-only)" in qa.text and "Simulated payment responses" in qa.text
def report(file):
    return json.loads((REPORTS / file).read_text(encoding="utf-8"))
workflow = report("qa-workflow.json")
summary = {"checked_at": datetime.now(timezone.utc).isoformat(), "scope": "local PayPal integration and offline QA",
           "tests_passed": tests, "http_checks": report("after-restart.json")["passed"], "qa_ui_checks": report("qa-ui.json")["passed"],
           "workflow_checks": len(workflow["checks"]), "fresh_process_checks": len(workflow["restart_checks"]),
           "native_oscar_methods_exercised": len(workflow["native_oscar_calls"]), "native_oscar_calls": sum(workflow["native_oscar_calls"].values()),
           "local_notifications_sent": report("qa-email.json")["sent_to_local_files"], "integration_transaction_counts": counts,
           "integration_stock": stock, "qa_order": workflow["snapshot"]["number"], "all_listeners_loopback_only": True,
           "supervised_components": sorted(services["children"]), "web_database_role_is_not_superuser": True,
           "remote_paypal_verified": False, "public_tunnel_started": False, "remote_blocker": "User deferred sandbox credentials; local acceptance only",
           "upstream_reuse": {"existing_primary_components": 7, "new_official_tools": 1, "new_copied_upstream_functional_source_files": 0}}
write_json(REPORTS / "final.json", summary)
print(json.dumps(summary, indent=2))
