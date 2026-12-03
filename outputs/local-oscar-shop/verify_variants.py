"""Read-only acceptance checks for the preserved variant demo and order 100004."""
import argparse
import json
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from oscar.core.loading import get_model

from verify_product_detail import verify_detail
from verify_local import BASE_URL, ROOT


def verify_variants():
    checks, snapshot = verify_detail()
    session = requests.Session()
    session.trust_env = False

    def check(condition, message):
        assert condition, message
        checks.append(message)

    Product = get_model("catalogue", "Product")
    family = Product.objects.get(upc="DEMO-MUG-COLOURS")
    response = session.get(urljoin(BASE_URL, family.get_absolute_url()), timeout=15)
    check(response.status_code == 200, "Variant collection returns HTTP 200")
    parent_page = BeautifulSoup(response.content, "html.parser")
    check(len(parent_page.select(".pdp-variant-option")) == 3, "Three public colour options are available")
    check(parent_page.select_one("#add_to_basket_form") is None and "Select an option first" in response.text, "Parent collection requires an explicit SKU selection")
    check("From" in parent_page.select_one(".pdp-price").get_text() and "59.00" in parent_page.select_one(".pdp-price").get_text(), "Collection shows its actual lowest purchasable price")
    snapshot["variants"] = []
    expected = {"Forest": ("59.00", 8, 1), "Cream": ("69.00", 3, 2), "Terracotta": ("79.00", 0, 0)}
    for label, (price, total, allocated) in expected.items():
        child = Product.objects.get(upc="DEMO-MUG-" + label.upper())
        stock = child.stockrecords.get(partner_sku=child.upc)
        check(child.is_child and child.parent_id == family.pk and not child.product_class_id, label + " is a real Oscar child product")
        check(str(stock.price) == price and stock.price_currency == "CNY" and stock.num_in_stock == total and (stock.num_allocated or 0) == allocated, label + " has the expected independent price and stock allocation")
        response = session.get(urljoin(BASE_URL, child.get_absolute_url()), timeout=15)
        check(response.status_code == 200, "HTTP 200: " + child.get_absolute_url())
        soup = BeautifulSoup(response.content, "html.parser")
        check(label in soup.select_one('.pdp-variant-option[aria-current="page"]').get_text(), label + " selection is reflected in the accessible current option")
        check(price in soup.select_one(".pdp-price").get_text() and child.upc in soup.select_one(".pdp-sku").get_text(), label + " page price and SKU agree with its stock record")
        check(label in soup.select_one("[data-gallery-main]")["alt"], label + " uses its own matching product image")
        form = soup.select_one("#add_to_basket_form")
        if total > allocated:
            check(form is not None and form["action"] == f"/basket/add/{family.pk}/" and form.select_one('[name="child_id"]')["value"] == str(child.pk), label + " submits the selected child through its actual parent form")
        else:
            check(form is None and soup.select_one(".pdp-unavailable button[disabled]") is not None, label + " cannot be purchased while out of stock")
        for node in soup.select('.pdp-gallery img[src]'):
            result = session.get(urljoin(BASE_URL, node["src"]), timeout=15)
            check(result.status_code == 200 and bool(result.content), label + " product image loads")
        snapshot["variants"].append({"id": child.pk, "parent_id": child.parent_id, "structure": child.structure, "upc": child.upc, "public": child.is_public, "sku": stock.partner_sku})
    order = get_model("order", "Order").objects.get(number="100004")
    check(str(order.total_incl_tax) == "197.00" and order.currency == "CNY" and order.lines.count() == 2, "Actual order 100004 has two variant lines and totals CNY 197")
    for label, quantity, total in (("Forest", 1, "59.00"), ("Cream", 2, "138.00")):
        child = Product.objects.get(upc="DEMO-MUG-" + label.upper())
        line = order.lines.get(product=child)
        check(line.partner_sku == child.upc and line.quantity == quantity and str(line.line_price_incl_tax) == total and line.stockrecord.product_id == child.pk, label + " order line retains the chosen product, SKU, stock record, quantity and captured price")
    check(order.sources.count() == 0 and order.payment_events.count() == 0, "Variant order has no real payment source or payment event")
    check(any("100004" in path.read_text(encoding="utf-8", errors="replace") for path in (ROOT / "data/emails").glob("*.log")), "Variant confirmation email saved locally")
    snapshot["family"] = {"id": family.pk, "structure": family.structure, "upc": family.upc, "public": family.is_public}
    return checks, snapshot


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    checks, snapshot = verify_variants()
    if args.compare:
        before = json.loads(args.compare.read_text(encoding="utf-8"))["snapshot"]
        assert before == snapshot, "Variant, order, stock or image content changed after restart"
        checks.append("Actual restart preserved variant relationships, selection data, captured order prices, stock allocation and original images")
    args.snapshot.parent.mkdir(parents=True, exist_ok=True)
    args.snapshot.write_text(json.dumps({"checks": checks, "snapshot": snapshot}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"passed": len(checks), "report": str(args.snapshot)}, ensure_ascii=False))
