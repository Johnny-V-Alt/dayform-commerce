"""Read-only live product-detail checks, including content persistence."""
import argparse
import json
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from oscar.core.loading import get_model

from verify_storefront import verify_storefront
from verify_local import BASE_URL


def verify_detail():
    checks, snapshot = verify_storefront()
    session = requests.Session()
    session.trust_env = False

    def check(condition, message):
        assert condition, message
        checks.append(message)

    Product = get_model("catalogue", "Product")
    mug = Product.objects.get(upc="DEMO-MUG")
    response = session.get(urljoin(BASE_URL, mug.get_absolute_url()), timeout=15)
    check(response.status_code == 200, "Updated product detail returns HTTP 200")
    soup = BeautifulSoup(response.text, "html.parser")
    check(soup.select_one('.pdp-breadcrumb a[href="/"]') is not None, "Product breadcrumb links to actual brand homepage")
    check(soup.select_one("#product-title").get_text(strip=True) == mug.title, "Detail title comes from the database")
    check("59.00" in soup.select_one(".pdp-price").get_text() and "CNY" in soup.select_one(".pdp-price").get_text(), "Actual Mug price remains CNY 59")
    check("98" in soup.select_one(".pdp-stock").get_text(), "Availability reflects the existing stock allocation")
    check("Glazed ceramic with a satin finish" in soup.select_one(".pdp-specifications").get_text(), "Materials edited through the dashboard appear on the storefront")
    check("350 ml" in soup.select_one(".pdp-specifications").get_text(), "Dimensions and capacity read from optional product attributes")
    check("manufacturer" in soup.select_one(".pdp-accordions").get_text(), "Editable care content is available in a native disclosure")
    check("Generated demonstration imagery" in soup.select_one(".pdp-image-note").get_text(), "Illustrative image disclosure is shown")
    check(len(soup.select("[data-gallery-thumb]")) == mug.images.count() == 2, "Both database product images appear in the gallery")
    check(".webp" in soup.select_one("[data-gallery-main]")["src"], "Gallery uses the transparent-image-compatible WebP thumbnail pipeline")
    form = soup.select_one("#add_to_basket_form")
    check(form["method"] == "post" and form["action"] == f"/basket/add/{mug.pk}/", "Detail form targets Oscar's real basket endpoint")
    check(form.select_one('input[name="quantity"][type="number"][min="1"]') is not None and form.select_one('input[name="csrfmiddlewaretoken"]') is not None, "Quantity control keeps minimum and CSRF protection")
    for node in soup.select('link[rel="stylesheet"][href], script[src], .pdp-gallery img[src], [data-gallery-thumb][href]'):
        asset = node.get("src") or node.get("href")
        result = session.get(urljoin(BASE_URL, asset), timeout=15)
        check(result.status_code == 200 and len(result.content) > 0, "Detail asset loads: " + asset)
    pen = session.get(BASE_URL + "/catalogue/acceptance-test-pen_4/", timeout=15)
    check(pen.status_code == 200 and "Product image coming soon" in pen.text, "A product without photographs has a usable detail-page fallback")
    snapshot["product_detail"] = []
    for product in Product.objects.order_by("id"):
        snapshot["product_detail"].append({
            "id": product.pk,
            "description": product.description,
            "attributes": list(product.attribute_values.order_by("attribute__code").values("attribute__code", "attribute__name", "value_text")),
            "images": list(product.images.order_by("display_order", "id").values("original", "caption", "display_order")),
        })
    return checks, snapshot


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    checks, snapshot = verify_detail()
    if args.compare:
        before = json.loads(args.compare.read_text(encoding="utf-8"))["snapshot"]
        assert before == snapshot, "Product, order, image or editable detail content changed after restart"
        checks.append("Actual restart preserved product descriptions, attributes, image order/captions/files, prices, stock and existing orders")
    args.snapshot.parent.mkdir(parents=True, exist_ok=True)
    args.snapshot.write_text(json.dumps({"checks": checks, "snapshot": snapshot}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"passed": len(checks), "report": str(args.snapshot)}, ensure_ascii=False))
