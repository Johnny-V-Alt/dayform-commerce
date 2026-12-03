"""Real HTTPS + CSRF checkout and persistence acceptance against PostgreSQL."""
import argparse
import hashlib
import json
import os
import sys
import time
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from common import APP, RUNTIME, EVIDENCE, environment, write_json

if os.environ.get("DAYFORM_LINUX_LAB_VERIFY") == "1":
    from linux_lab import verification_environment
    os.environ.update(verification_environment())
    EVIDENCE = APP / "evidence/linux"
else:
    os.environ.update(environment(os.environ.get("REHEARSAL_ACCEPTANCE_DATABASE")))
sys.path.insert(0, str(APP))
import django
django.setup()
from django.conf import settings
from oscar.core.loading import get_model

BASE = os.environ.get("DAYFORM_VERIFICATION_BASE", "https://localhost:8443")
checks = []


def check(condition, message):
    assert condition, message
    checks.append(message)


def session():
    value = requests.Session()
    value.trust_env = False
    value.verify = os.environ.get("DAYFORM_VERIFICATION_CA", str(RUNTIME / "tls/ca.pem"))
    return value


def post(client, path, data):
    url = urljoin(BASE, path)
    page = client.get(url, timeout=15)
    page.raise_for_status()
    token = BeautifulSoup(page.content, "html.parser").select_one('[name="csrfmiddlewaretoken"]')
    assert token is not None, "No CSRF form: " + page.url
    response = client.post(url, data={**data, "csrfmiddlewaretoken": token["value"]}, headers={"Referer": page.url}, timeout=20)
    response.raise_for_status()
    return response


def shopping(label="shopping"):
    Stock = get_model("partner", "StockRecord")
    Order = get_model("order", "Order")
    stock = Stock.objects.select_related("product").get(partner_sku="DEMO-NOTE")
    before = stock.num_allocated or 0
    client = session()
    detail = client.get(BASE + stock.product.get_absolute_url(), timeout=15)
    check(detail.status_code == 200, "HTTPS product detail")
    token = BeautifulSoup(detail.content, "html.parser").select_one('[name="csrfmiddlewaretoken"]')["value"]
    cart = client.post(BASE + f"/basket/add/{stock.product_id}/", data={"quantity": 1, "csrfmiddlewaretoken": token}, headers={"Referer": detail.url}, timeout=15)
    check(cart.status_code == 200 and "Notebook" in cart.text, "HTTPS cart added actual SKU")
    post(client, "/checkout/", {"username": f"{label}@example.test", "options": "anonymous"})
    address = {"first_name": "Rehearsal", "last_name": "Buyer", "line1": "1 Demo Street", "line4": "San Francisco", "state": "CA", "postcode": "94105", "country": "US"}
    post(client, "/checkout/shipping-address/", address)
    preview = post(client, "/checkout/shipping-method/", {"method_code": "delivery-1"})
    page = BeautifulSoup(preview.content, "html.parser")
    quote = page.select_one('[name="quote_token"]')
    check(quote is not None, "International address, delivery and final quote")
    csrf = page.select_one('[name="csrfmiddlewaretoken"]')["value"]
    result = client.post(BASE + "/checkout/preview/", data={"action": "place_order", "quote_token": quote["value"], "csrfmiddlewaretoken": csrf}, headers={"Referer": preview.url}, timeout=25)
    check(result.status_code == 200 and "/thank-you/" in result.url, "HTTPS test order completed")
    order = Order.objects.filter(guest_email=f"{label}@example.test").latest("id")
    line = order.lines.get()
    stock.refresh_from_db()
    check(line.partner_sku == stock.partner_sku and line.quantity == 1 and stock.num_allocated == before + 1, "Order SKU and inventory allocation agree")
    check(order.checkout_record.snapshot["mode"] == "demo" and order.sources.count() == 0, "Rehearsal order is test-only without real payment")
    snap = {"number": order.number, "id": order.pk, "sku": line.partner_sku, "quantity": line.quantity,
            "total": str(order.total_incl_tax), "allocated": stock.num_allocated, "stock_id": stock.pk,
            "order_count": Order.objects.count(), "snapshot": order.checkout_record.snapshot}
    write_json(EVIDENCE / f"{label}.json", {"checks": checks, "snapshot": snap})
    return snap


def read_checks():
    client = session()
    for path in ("/", "/catalogue/", "/health/live/", "/health/ready/"):
        response = client.get(BASE + path, timeout=15)
        check(response.status_code == 200, "Verified local-CA HTTPS: " + path)
    redirect = client.get("http://localhost:" + ("8005" if os.environ.get("DAYFORM_LINUX_LAB_VERIFY") == "1" else "8080") + "/catalogue/", allow_redirects=False, timeout=10)
    check(redirect.status_code in (301, 302, 307, 308) and redirect.headers["Location"].startswith(BASE), "HTTP redirects to HTTPS")
    page = client.get(BASE + "/catalogue/", timeout=15)
    markup = BeautifulSoup(page.content, "html.parser")
    assets = [node["href"] for node in markup.select('link[href*="/static/"]')]
    assets += [node["src"] for node in markup.select('img[src*="/media/"]')]
    check(any("/static/" in url for url in assets) and any("/media/" in url for url in assets), "Static and product images are referenced")
    for url in assets:
        response = client.get(urljoin(BASE, url), timeout=15)
        check(response.status_code == 200 and bool(response.content), "Asset served: " + url)
    for path in ("/media/private/label.pdf", "/media/../rehearsal.env", "/.env", "/does-not-exist/"):
        response = client.get(BASE + path, timeout=15)
        check(response.status_code == 404 and "Traceback" not in response.text and "Django Version:" not in response.text, "Private/missing path returns plain 404: " + path)
    no_csrf = client.post(BASE + "/basket/add/1/", data={"quantity": 1}, timeout=15)
    check(no_csrf.status_code == 403, "HTTPS rejects unsafe form without CSRF")
    credentials = json.loads((APP / "data/local-admin.json").read_text(encoding="utf-8"))
    result = post(client, "/dashboard/login/", {**credentials, "next": "/dashboard/"})
    check(result.status_code == 200 and "/login/" not in result.url, "Existing administrator login works")
    for path in ("/dashboard/catalogue/", "/dashboard/orders/", "/dashboard/fulfilment/", "/dashboard/notifications/"):
        check(client.get(BASE + path, timeout=15).status_code == 200, "Authenticated management: " + path)
    cookies = client.cookies
    check(any(c.name == "__Secure-sessionid" and c.secure for c in cookies), "Session uses Secure cookie")
    check("max-age=3600" in page.headers.get("Strict-Transport-Security", ""), "HSTS header present")
    return checks


def persistence():
    before = json.loads((EVIDENCE / "shopping.json").read_text(encoding="utf-8"))["snapshot"]
    order = get_model("order", "Order").objects.get(pk=before["id"])
    stock = get_model("partner", "StockRecord").objects.get(pk=before["stock_id"])
    check(order.number == before["number"] and str(order.total_incl_tax) == before["total"], "Restart preserved actual order and total")
    check(order.lines.get().partner_sku == before["sku"] and stock.num_allocated == before["allocated"], "Restart preserved SKU and stock allocation")
    check(order.checkout_record.snapshot == before["snapshot"], "Restart preserved international quote snapshot")
    return before


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["shop", "read", "persistence"])
    args = parser.parse_args()
    read_checks()
    if args.action == "shop":
        shopping()
    elif args.action == "persistence":
        persistence()
    write_json(EVIDENCE / f"https-{args.action}.json", {"checks": checks, "passed": len(checks)})
    print(json.dumps({"passed": len(checks), "action": args.action}))
