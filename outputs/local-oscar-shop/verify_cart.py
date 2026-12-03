"""Read-only live checks for the preserved local-admin demonstration basket.

Run before a server restart, then again with --compare. The expected demonstration
is Forest x2 and Cream x1; this script never changes a basket or places an order.
"""
import argparse
import json
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from django.contrib.auth import get_user_model
from oscar.core.loading import get_model

from verify_catalogue import verify_catalogue
from verify_local import BASE_URL, ROOT


def verify_cart():
    checks, snapshot = verify_catalogue()
    session = requests.Session()
    session.trust_env = False

    def check(condition, message):
        assert condition, message
        checks.append(message)

    credentials = json.loads((ROOT / "data/local-admin.json").read_text(encoding="utf-8"))
    login = session.get(BASE_URL + "/dashboard/login/?next=/basket/", timeout=15)
    token = BeautifulSoup(login.content, "html.parser").select_one('[name="csrfmiddlewaretoken"]')["value"]
    response = session.post(login.url, data={"username": credentials["username"], "password": credentials["password"], "csrfmiddlewaretoken": token, "next": "/basket/"}, headers={"Referer": login.url}, timeout=15)
    check(response.status_code == 200 and response.url.endswith("/basket/"), "Authenticated basket returns HTTP 200")
    soup = BeautifulSoup(response.content, "html.parser")
    check(soup.select_one("h1").get_text(strip=True) == "Your basket.", "Custom cart template is active")
    user = get_user_model().objects.get(username=credentials["username"])
    basket = get_model("basket", "Basket").objects.get(owner=user, status="Open")
    expected = {"DEMO-MUG-FOREST": (2, "59.00", "118.00", "Forest"), "DEMO-MUG-CREAM": (1, "69.00", "69.00", "Cream")}
    lines = list(basket.lines.select_related("product", "stockrecord").order_by("id"))
    check({line.stockrecord.partner_sku for line in lines} == set(expected), "Persisted basket contains exactly the Forest and Cream SKU lines")
    for line in lines:
        sku = line.stockrecord.partner_sku
        quantity, price, subtotal, label = expected[sku]
        row = soup.select_one(f'.cart-line[data-line-id="{line.pk}"]')
        check(row is not None and sku in row.select_one(".cart-sku").get_text() and label in row.select_one(".cart-option").get_text(), sku + " option and SKU agree with the saved line")
        check(line.quantity == quantity and row["data-saved-quantity"] == str(quantity) and row.select_one('[data-cart-quantity]')["value"] == str(quantity), sku + " saved quantity agrees between SQLite and the form")
        check(str(line.stockrecord.price) == price and price in row.select_one(".cart-line-prices").get_text() and subtotal in row.select_one(".cart-line-subtotal").get_text(), sku + " actual unit price and subtotal are rendered")
        image = session.get(urljoin(BASE_URL, row.select_one("img")["src"]), timeout=15)
        check(image.status_code == 200 and bool(image.content), sku + " cart thumbnail loads")
    check("187.00" in soup.select_one(".cart-order-summary").get_text(), "Order summary is CNY 187 for Forest x2 and Cream x1")
    check(soup.select_one('.cart-checkout[disabled]') is None and soup.select_one('.cart-checkout')["form"] == "basket_formset", "Checkout is enabled and submits the quantity form first")
    check(soup.select_one('#basket_formset [name="csrfmiddlewaretoken"]') is not None, "Cart updates retain CSRF protection")
    check(soup.select_one(".cart-error-summary") is None and not soup.select(".cart-line-issue"), "Saved demonstration has no stock, price or input errors")
    for asset in ("/static/store/css/cart.css", "/static/store/js/cart.js"):
        result = session.get(BASE_URL + asset, timeout=15)
        check(result.status_code == 200 and bool(result.content), "Cart asset loads: " + asset)
    snapshot["cart"] = {"id": basket.pk, "owner_id": user.pk, "status": basket.status, "lines": [{"id": line.pk, "product_id": line.product_id, "stockrecord_id": line.stockrecord_id, "sku": line.stockrecord.partner_sku, "quantity": line.quantity, "currency": line.price_currency, "price": str(line.stockrecord.price)} for line in lines]}
    return checks, snapshot


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    checks, snapshot = verify_cart()
    if args.compare:
        before = json.loads(args.compare.read_text(encoding="utf-8"))["snapshot"]
        assert before == snapshot, "Cart or existing business data changed after restart"
        checks.append("Actual restart preserved basket IDs, SKU choices, quantities and all previous product, stock, order, category and original-image data")
    args.snapshot.parent.mkdir(parents=True, exist_ok=True)
    args.snapshot.write_text(json.dumps({"checks": checks, "snapshot": snapshot}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"passed": len(checks), "report": str(args.snapshot)}, ensure_ascii=False))
