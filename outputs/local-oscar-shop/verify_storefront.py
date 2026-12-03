"""Read-only regression and persistence checks for the branded local store.

Requires the saved phase-one demo records. Never creates an order or resets data.
"""
import argparse
import json
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from verify_local import BASE_URL, ROOT, verify
from oscar.core.loading import get_model


def verify_storefront():
    checks, snapshot = verify()
    session = requests.Session()
    session.trust_env = False

    def check(condition, message):
        assert condition, message
        checks.append(message)

    def get(path):
        response = session.get(urljoin(BASE_URL, path), timeout=15)
        check(response.status_code == 200, "HTTP 200: " + path)
        return BeautifulSoup(response.text, "html.parser")

    home = get("/")
    check("DAYFORM" in home.title.get_text() and home.select_one(".home-hero"), "Root renders the branded database-backed homepage")
    Product = get_model("catalogue", "Product")
    featured = Product.objects.browsable().order_by("-priority", "id")[:4]
    cards = home.select(".store-product-grid .product_pod")
    check(len(cards) == len(featured), "Homepage featured-card count matches the public catalogue query")
    for product in featured:
        check(home.select_one(f'.store-product-grid a[href="{product.get_absolute_url()}"]') is not None, "Homepage links to actual product: " + product.title)
    for form in home.select(".store-product-grid form"):
        check(form.get("method", "").lower() == "post" and form.select_one('input[name="csrfmiddlewaretoken"]'), "Homepage buy action preserves POST and CSRF token")
    # Inspect only the new homepage's read-only navigation, not every Oscar route.
    links = sorted({a["href"].split("#")[0] for a in home.select("a[href]") if a["href"].startswith("/")})
    for path in links:
        if path:
            get(path)
    for node in home.select('link[rel="stylesheet"][href], script[src], img[src]'):
        asset = node.get("href") or node.get("src")
        check(not urlparse(asset).netloc, "Homepage asset served locally: " + asset)
        response = session.get(urljoin(BASE_URL, asset), timeout=15)
        check(response.status_code == 200 and len(response.content) > 0, "Homepage asset loads: " + asset)
    for query, product_id in (("Notebook", 1), ("Mug", 2), ("Tote", 3), ("Pen", 4)):
        result = get("/search/?q=" + query)
        product = Product.objects.get(pk=product_id)
        check(result.select_one(f'a[href="{product.get_absolute_url()}"]') is not None, "Search returns an actual result: " + query)

    order = get_model("order", "Order").objects.get(number="100003")
    line = order.lines.get()
    check(order.currency == "CNY" and str(order.total_incl_tax) == "118.00" and line.quantity == 2 and line.partner_sku == "DEMO-MUG", "Real SQLite order 100003 matches mobile checkout: 2 mugs, CNY 118")
    check(order.status == "Being processed" and line.status == "Being processed", "New order and line retain the status changed through the dashboard")
    check(order.sources.count() == 0 and order.payment_events.count() == 0, "Order 100003 has no payment source or payment event")
    stock = Product.objects.get(pk=2).stockrecords.get(partner_sku="DEMO-MUG")
    check(stock.num_in_stock == 100 and stock.num_allocated == 2, "Actual stock allocation reserves two mugs")
    check(any("100003" in p.read_text(encoding="utf-8", errors="replace") for p in (ROOT / "data/emails").glob("*.log")), "Order 100003 confirmation saved to a local email file")
    return checks, snapshot


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    checks, snapshot = verify_storefront()
    if args.compare:
        before = json.loads(args.compare.read_text(encoding="utf-8"))["snapshot"]
        assert before == snapshot, "Product/order/image data changed after restart"
        checks.append("Actual restart preserved every product, price, stock allocation, order, line and original-image checksum")
    args.snapshot.parent.mkdir(parents=True, exist_ok=True)
    args.snapshot.write_text(json.dumps({"checks": checks, "snapshot": snapshot}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"passed": len(checks), "report": str(args.snapshot)}, ensure_ascii=False))
