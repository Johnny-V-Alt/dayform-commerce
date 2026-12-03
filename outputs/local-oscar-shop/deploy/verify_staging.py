"""Real browser HTTP/HTTPS checks; no payment mocks in the integration DB."""
import argparse
import json
import os
import sys
import requests
from bs4 import BeautifulSoup
from common import APP, write_json
from staging_common import STAGE, REPORTS, stage_environment

os.environ.update(stage_environment())
sys.path.insert(0, str(APP))
import django
django.setup()
from oscar.core.loading import get_model
from store.models import PayPalPayment, PayPalRefund, PayPalWebhook

BASE = "http://127.0.0.1:8003"
checks = []


def check(value, message):
    assert value, message
    checks.append(message)


def client():
    value = requests.Session()
    value.trust_env = False
    return value


def submit(session, url, data):
    response = session.get(url, timeout=15)
    response.raise_for_status()
    token = BeautifulSoup(response.content, "html.parser").select_one('[name="csrfmiddlewaretoken"]')
    assert token is not None, response.url
    return session.post(url, data={**data, "csrfmiddlewaretoken": token["value"]}, headers={"Referer": response.url}, timeout=15)


def projection():
    return {"orders": get_model("order", "Order").objects.count(), "payments": PayPalPayment.objects.count(),
            "refunds": PayPalRefund.objects.count(), "webhooks": PayPalWebhook.objects.count(),
            "stock": list(get_model("partner", "StockRecord").objects.order_by("partner_sku").values("partner_sku", "price_currency", "num_in_stock", "num_allocated"))}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--compare", action="store_true")
    args = parser.parse_args()
    before = projection()
    check(before["orders"] == before["payments"] == before["refunds"] == before["webhooks"] == 0, "Integration database contains no real or simulated transaction records")
    if args.compare:
        check(json.loads((REPORTS / "local.json").read_text())["business"] == before, "Full restart preserved integration data and exact inventory")
    session = client()
    for path in ("/", "/catalogue/", "/search/?q=Notebook", "/basket/", "/health/ready/"):
        response = session.get(BASE + path, timeout=15)
        check(response.status_code == 200, "HTTP 200 " + path)
    page = session.get(BASE + "/catalogue/", timeout=15)
    markup = BeautifulSoup(page.content, "html.parser")
    for tag, attr in [("link[href*=\"/static/\"]", "href"), ("img[src*=\"/media/\"]", "src")]:
        elements = markup.select(tag)
        check(bool(elements), "Page references " + attr + " assets")
        for element in elements:
            from urllib.parse import urljoin
            check(session.get(urljoin(BASE, element[attr]), timeout=15).status_code == 200, "Static/media asset loads")
    stock = get_model("partner", "StockRecord").objects.select_related("product").get(partner_sku="SANDBOX-NOTE")
    detail = session.get(BASE + stock.product.get_absolute_url(), timeout=15)
    token = BeautifulSoup(detail.content, "html.parser").select_one('[name="csrfmiddlewaretoken"]')["value"]
    basket = session.post(BASE + f"/basket/add/{stock.product_id}/", data={"quantity": 2, "csrfmiddlewaretoken": token}, headers={"Referer": detail.url}, timeout=15)
    check(basket.status_code == 200 and "SANDBOX-NOTE" in basket.text, "Actual USD SKU added to real basket")
    submit(session, BASE + "/checkout/", {"username": "staging-local@example.test", "options": "anonymous"})
    submit(session, BASE + "/checkout/shipping-address/", {"first_name": "Sandbox", "last_name": "Buyer", "line1": "1 Demo Street", "line4": "San Francisco", "state": "CA", "postcode": "94105", "country": "US"})
    review = submit(session, BASE + "/checkout/shipping-method/", {"method_code": "delivery-1"})
    soup = BeautifulSoup(review.content, "html.parser")
    check(review.status_code == 200 and "23.76" in review.text, "USD goods, delivery and illustrative tax total 23.76")
    check(soup.select_one('#place-order') is None, "No-payment test order button is hidden")
    check(soup.select_one('#paypal-checkout').has_attr("disabled"), "Unconfigured PayPal button is disabled")
    quote = soup.select_one('[name="quote_token"]')["value"]
    csrf = soup.select_one('[name="csrfmiddlewaretoken"]')["value"]
    for method in ("", "paypal"):
        result = session.post(BASE + "/checkout/preview/", data={"action": "place_order", "payment_method": method, "quote_token": quote, "csrfmiddlewaretoken": csrf}, headers={"Referer": review.url}, timeout=15)
        check(result.status_code == 200 and projection() == before, "Missing credentials or forged no-payment submit creates no order or stock allocation")
    check(session.post(BASE + f"/basket/add/{stock.product_id}/", data={"quantity": 1}, timeout=10).status_code == 403, "Missing CSRF is rejected")
    credentials = json.loads((STAGE / "admin-login.json").read_text())
    admin = client()
    login = submit(admin, BASE + "/dashboard/login/", {**credentials, "next": "/dashboard/"})
    check(login.status_code == 200 and "/login/" not in login.url, "Separate staging administrator can sign in")
    for path in ("/dashboard/orders/", "/dashboard/payments/paypal/", "/dashboard/fulfilment/", "/dashboard/notifications/"):
        check(admin.get(BASE + path, timeout=15).status_code == 200, "Staging management HTTP 200 " + path)
    tls = client(); tls.verify = str(STAGE / "tls/ca.pem")
    check(tls.get("https://localhost:8444/catalogue/", timeout=15).status_code == 200, "Optional local HTTPS verifies the staging CA")
    gate = client()
    check(gate.get("http://127.0.0.1:8203/health/callback/", timeout=10).status_code == 200, "Callback listener is ready")
    for path in ("/", "/dashboard/", "/catalogue/", "/.env"):
        check(gate.get("http://127.0.0.1:8203" + path, timeout=10).status_code == 404, "Callback listener blocks " + path)
    check(gate.get("http://127.0.0.1:8203/payments/paypal/webhook/", timeout=10).status_code == 405, "Callback requires POST")
    check(gate.post("http://127.0.0.1:8203/payments/paypal/webhook/", data="invalid-json", timeout=10).status_code == 400, "Malformed callback rejected before PayPal access")
    check(gate.post("http://127.0.0.1:8203/payments/paypal/webhook/", json={"id": "forged-event"}, timeout=10).status_code == 503, "Unverifiable callback is not acknowledged as successful")
    check(projection() == before, "Callback probes did not create payments, refunds or webhook records")
    name = "after-restart.json" if args.compare else "local.json"
    write_json(REPORTS / name, {"passed": len(checks), "checks": checks, "business": projection(), "remote_payment_verified": False})
    print(json.dumps({"passed": len(checks), "report": name}))


if __name__ == "__main__":
    main()
