"""Read-only live checks for category, filter, ordering and pagination behavior."""
import argparse
import json
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from oscar.core.loading import get_model

from verify_variants import verify_variants
from verify_local import BASE_URL


def verify_catalogue():
    checks, snapshot = verify_variants()
    session = requests.Session()
    session.trust_env = False

    def check(condition, message):
        assert condition, message
        checks.append(message)

    def page(path, params=None):
        response = session.get(BASE_URL + path, params=params, timeout=15)
        check(response.status_code == 200, "HTTP 200: " + response.url)
        return BeautifulSoup(response.content, "html.parser")

    def ids(soup):
        return [int(node["data-product-id"]) for node in soup.select(".catalogue-product-grid [data-product-id]")]

    root = page("/catalogue/")
    check("5 results" in root.select_one("#catalogue-results-title").get_text(), "Catalogue counts five public groups, not eight SKU rows")
    check(ids(root) == [5, 1, 2, 3], "Featured page uses priority and stable product IDs")
    second = page("/catalogue/", {"page": 2})
    check(ids(second) == [4], "Second page shows the remaining Pen without duplicating children")
    ascending = page("/catalogue/", {"sort": "price-asc"})
    check(ids(ascending) == [4, 1, 2, 5], "Ascending prices are CNY 21, 39, 59 and 59")
    descending = page("/catalogue/", {"sort": "price-desc"})
    check(ids(descending) == [3, 2, 5, 1], "Descending prices use the actual displayed offer price")
    next_link = next(link["href"] for link in ascending.select(".catalogue-pagination a") if link.get_text(strip=True) == "Next")
    check("sort=price-asc" in next_link and "page=2" in next_link, "Pagination preserves sort state")
    Category = get_model("catalogue", "Category")
    for slug, expected in (("for-the-desk", [1, 4]), ("coffee-and-kitchen", [5, 2]), ("on-the-go", [3])):
        category = Category.objects.get(slug=slug)
        result = page(category.get_absolute_url())
        check(ids(result) == expected, "Actual category assignments: " + category.name)
    filtered = page("/catalogue/", {"colour": "Cream", "min_price": 60, "max_price": 75, "in_stock": "on"})
    check(ids(filtered) == [5] and filtered.select_one('a[href="/catalogue/everyday-ceramic-mug-cream_7/"]') is not None, "Combined filters target the actual Cream child")
    check("69.00" in filtered.select_one(".product-card-price").get_text(), "Filtered card shows matching SKU price, not unrelated parent minimum")
    for params in ({"colour": "Cream", "min_price": 70, "max_price": 90}, {"colour": "Terracotta", "in_stock": "on"}):
        result = page("/catalogue/", params)
        check(not ids(result) and result.select_one(".catalogue-empty") is not None, "Contradictory SKU/stock filters have a usable empty state")
    sold_out = page("/catalogue/", {"colour": "Terracotta"})
    check(ids(sold_out) == [5] and "79.00" in sold_out.select_one(".product-card-price").get_text() and sold_out.select_one(".product-status") is not None, "Including sold-out options shows the correct Terracotta price and status")
    search = page("/search/", {"q": "DEMO-MUG-CREAM"})
    check(ids(search) == [5] and search.select_one('a[href="/catalogue/everyday-ceramic-mug-cream_7/"]') is not None, "SKU search uses live catalogue records")
    invalid = page("/catalogue/", {"min_price": 100, "max_price": 10})
    check(invalid.select_one('.catalogue-form-errors[role="alert"]') is not None and not ids(invalid), "Invalid range is explained rather than silently applied")
    for asset in ("/static/store/css/catalogue.css", "/static/store/js/catalogue.js"):
        response = session.get(BASE_URL + asset, timeout=15)
        check(response.status_code == 200 and bool(response.content), "Catalogue asset loads: " + asset)
    snapshot["categories"] = list(Category.objects.order_by("id").values("id", "name", "slug", "path", "depth", "numchild", "is_public", "ancestors_are_public", "description"))
    snapshot["category_assignments"] = list(get_model("catalogue", "ProductCategory").objects.order_by("id").values("id", "product_id", "category_id"))
    return checks, snapshot


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    checks, snapshot = verify_catalogue()
    if args.compare:
        before = json.loads(args.compare.read_text(encoding="utf-8"))["snapshot"]
        assert before == snapshot, "Catalogue, category or business data changed after restart"
        checks.append("Actual restart preserved category tree, assignments, products, SKU prices, stock, orders and original image checksums")
    args.snapshot.parent.mkdir(parents=True, exist_ok=True)
    args.snapshot.write_text(json.dumps({"checks": checks, "snapshot": snapshot}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"passed": len(checks), "report": str(args.snapshot)}, ensure_ascii=False))
