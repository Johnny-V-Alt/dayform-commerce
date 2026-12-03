"""Read-only acceptance checks against this local demo and its real SQLite database.

Run once before restarting and again with --compare to verify persistence.
This script signs in but does not create/edit products or orders.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "shop.settings")
import django
django.setup()
from django.conf import settings
from oscar.core.loading import get_model

BASE_URL = "http://127.0.0.1:8001"


def verify():
    results = []
    session = requests.Session()
    session.trust_env = False

    def check(condition, message):
        if not condition:
            raise AssertionError(message)
        results.append(message)

    def get(path):
        response = session.get(urljoin(BASE_URL, path), timeout=15)
        check(response.status_code == 200, "HTTP 200: " + path)
        return response

    catalogue = get("/catalogue/")
    catalogue_page = catalogue
    visited = set()
    while "Acceptance Test Pen" not in catalogue_page.text:
        next_page = next((link.get("href") for link in BeautifulSoup(catalogue_page.text, "html.parser").select(".catalogue-pagination a") if link.get_text(strip=True) == "Next"), None)
        if not next_page or next_page in visited:
            break
        visited.add(next_page)
        catalogue_page = get(next_page)
    check("Acceptance Test Pen" in catalogue_page.text, "Dashboard-created product appears in the paginated catalogue")
    soup = BeautifulSoup(catalogue.text, "html.parser")
    for node in soup.select("link[rel=stylesheet][href], script[src], img[src]"):
        asset = node.get("href") or node.get("src")
        if asset.startswith(("/static/", "/media/")):
            get(asset)
    pen = get("/catalogue/acceptance-test-pen_4/")
    check("21.00" in pen.text and "25" in pen.text, "Edited price and stock appear on product detail page")
    search = BeautifulSoup(get("/search/?q=Notebook").text, "html.parser")
    check(search.select_one('a[href="/catalogue/everyday-notebook_1/"]') is not None, "Local product search returns an actual Notebook result link")
    check("Acceptance Test Pen" in get("/catalogue/category/demo-products_1/?q=Pen").text, "Category-scoped search includes the dashboard-created product")
    # An anonymous visitor must be redirected to the dashboard login.
    response = session.get(BASE_URL + "/dashboard/", timeout=15, allow_redirects=False)
    check(response.status_code == 302 and "login" in response.headers.get("Location", ""), "Dashboard requires authentication")
    credentials = json.loads((ROOT / "data/local-admin.json").read_text(encoding="utf-8"))
    login = get("/dashboard/login/?next=/dashboard/")
    form = BeautifulSoup(login.text, "html.parser")
    token = form.select_one('input[name="csrfmiddlewaretoken"]')["value"]
    response = session.post(BASE_URL + "/dashboard/login/?next=/dashboard/", data={
        "username": credentials["username"], "password": credentials["password"],
        "csrfmiddlewaretoken": token, "next": "/dashboard/",
    }, headers={"Referer": login.url}, timeout=15)
    check(response.status_code == 200 and "/dashboard/login/" not in response.url, "Local admin login succeeds with CSRF protection")
    check("Acceptance Test Pen" in get("/dashboard/catalogue/").text, "Product visible in management dashboard")
    order_response = get("/dashboard/orders/100002/")
    check("39.00" in order_response.text and "Being processed" in order_response.text, "Order total and edited status appear in dashboard")

    Product = get_model("catalogue", "Product")
    Order = get_model("order", "Order")
    pen_product = Product.objects.get(upc="DEMO-PEN")
    stock = pen_product.stockrecords.get(partner_sku="DEMO-PEN")
    check(str(stock.price) == "21.00" and stock.num_in_stock == 25, "SQLite contains edited product price and stock")
    order = Order.objects.get(number="100002")
    line = order.lines.get()
    check(str(order.total_incl_tax) == "39.00" and order.currency == "CNY" and line.quantity == 1 and line.partner_sku == "DEMO-NOTE", "SQLite order matches storefront confirmation")
    check(order.status == "Being processed" and line.status == "Being processed", "Dashboard status change persisted on order and line")
    check(order.sources.count() == 0 and order.payment_events.count() == 0, "Test order has no real payment source or payment event")
    check(any((settings.DATA_DIR / "emails").glob("*.log")), "Test confirmation email saved locally")
    snapshot = {"products": [], "orders": [], "media": []}
    for p in Product.objects.order_by("id"):
        snapshot["products"].append({
            "id": p.id, "upc": p.upc, "title": p.title, "public": p.is_public,
            "stock": list(p.stockrecords.order_by("id").values("partner_sku", "price_currency", "price", "num_in_stock", "num_allocated")),
        })
    for o in Order.objects.order_by("id"):
        snapshot["orders"].append({
            "number": o.number, "status": o.status, "currency": o.currency,
            "total": str(o.total_incl_tax),
            "lines": list(o.lines.order_by("id").values("partner_sku", "quantity", "status", "line_price_incl_tax")),
        })
    for image in get_model("catalogue", "ProductImage").objects.order_by("id"):
        source = Path(image.original.path)
        snapshot["media"].append({"name": image.original.name, "sha256": hashlib.sha256(source.read_bytes()).hexdigest()})
    return results, json.loads(json.dumps(snapshot, default=str))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    results, snapshot = verify()
    if args.compare:
        before = json.loads(args.compare.read_text(encoding="utf-8"))["snapshot"]
        assert before == snapshot, "Product/order/image data changed after restart"
        results.append("PASS: All product, stock, order, line and original-image data unchanged after actual restart")
    args.snapshot.parent.mkdir(parents=True, exist_ok=True)
    args.snapshot.write_text(json.dumps({"checks": results, "snapshot": snapshot}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"passed": len(results), "report": str(args.snapshot), "checks": results}, ensure_ascii=True, indent=2))
