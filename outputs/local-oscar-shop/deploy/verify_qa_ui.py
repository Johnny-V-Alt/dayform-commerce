"""Inspect persisted QA records through the real, read-only Oscar dashboard."""
import json
import os
import sys
from common import APP, write_json
from staging_common import STAGE, REPORTS, stage_environment

metadata = json.loads((STAGE / "latest-qa.json").read_text())
os.environ.update(stage_environment(metadata["database"]))
os.environ["STAGING_READONLY_QA_UI"] = "1"
sys.path.insert(0, str(APP))
import django
django.setup()
import requests
from bs4 import BeautifulSoup
from django.conf import settings
from oscar.core.loading import get_model
from store.models import PayPalPayment, PayPalRefund

client = requests.Session(); client.trust_env = False
base = "http://127.0.0.1:8004"
checks = []
def check(value, message):
    assert value, message
    checks.append(message)
payment = PayPalPayment.objects.get()
order = payment.order
credentials = json.loads((STAGE / "admin-login.json").read_text())
login = client.get(base + "/dashboard/login/", timeout=10)
token = BeautifulSoup(login.content, "html.parser").select_one('[name="csrfmiddlewaretoken"]')["value"]
result = client.post(login.url, data={**credentials, "next": "/dashboard/", "csrfmiddlewaretoken": token}, headers={"Referer": login.url}, timeout=15)
check(result.status_code == 200 and "/login/" not in result.url, "QA administrator login works")
for path in (f"/dashboard/orders/{order.number}/", "/dashboard/payments/paypal/", f"/dashboard/payments/paypal/{payment.pk}/", "/dashboard/fulfilment/", "/dashboard/notifications/", f"/orders/{order.number}/fulfilment/{order.verification_hash()}/"):
    page = client.get(base + path, timeout=15)
    check(page.status_code == 200, "Read-only QA HTTP 200 " + path)
catalogue = client.get(base + "/catalogue/", timeout=10)
check("DAYFORM OFFLINE QA" in catalogue.text, "Offline QA is explicitly labelled")
check(not settings.PAYPAL_CLIENT_ID and not settings.PAYPAL_CLIENT_SECRET, "QA UI has no provider credentials")
for path in (f"/dashboard/payments/paypal/{payment.pk}/", "/payments/paypal/webhook/", f"/dashboard/fulfilment/orders/{order.number}/"):
    response = client.post(base + path, data={"action": "refund"}, timeout=10)
    check(response.status_code == 405 and "read-only" in response.text, "QA UI blocks mutations " + path)
check(get_model("order", "Order").objects.count() == 1 and PayPalPayment.objects.count() == 1 and PayPalRefund.objects.count() == 1, "QA inspection did not create or change transaction counts")
write_json(REPORTS / "qa-ui.json", {"passed": len(checks), "checks": checks, "remote_provider_disabled": True, "mutations_blocked": True})
print(json.dumps({"passed": len(checks), "url": base + "/dashboard/"}))
