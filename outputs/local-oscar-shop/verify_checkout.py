"""Read-only live verification of checkout configuration and actual order 100006."""
import argparse
import hashlib
import json
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from oscar.core.loading import get_model

from verify_cart import verify_cart
from verify_local import ROOT, BASE_URL
from store.models import DeliveryService, TaxRule, CheckoutRecord


def verify_checkout():
    checks, snapshot = verify_cart()

    def check(condition, message):
        assert condition, message
        checks.append(message)

    session = requests.Session()
    session.trust_env = False
    credentials = json.loads((ROOT / "data/local-admin.json").read_text(encoding="utf-8"))
    login = session.get(BASE_URL + "/dashboard/login/?next=/dashboard/checkout/", timeout=15)
    token = BeautifulSoup(login.content, "html.parser").select_one('[name="csrfmiddlewaretoken"]')["value"]
    response = session.post(login.url, data={"username": credentials["username"], "password": credentials["password"], "csrfmiddlewaretoken": token, "next": "/dashboard/checkout/"}, headers={"Referer": login.url}, timeout=15)
    check(response.status_code == 200 and response.url.endswith("/dashboard/checkout/") and "Delivery services" in response.text, "Authenticated delivery and tax dashboard is available")
    check("Manage destinations" in response.text and "TEST ONLY" in response.text, "Dashboard exposes country settings and identifies demo rates")
    for path in ("/dashboard/checkout/countries/", "/dashboard/checkout/delivery/1/", "/dashboard/checkout/tax/7/", "/dashboard/orders/100006/"):
        response = session.get(BASE_URL + path, timeout=15)
        check(response.status_code == 200, "HTTP 200: " + path)
    response = session.get(BASE_URL + "/checkout/shipping-address/", timeout=15)
    page = BeautifulSoup(response.content, "html.parser")
    check(response.status_code == 200 and page.select_one(".checkout-address-form") is not None, "New international address form is connected to the existing basket")
    check(len(page.select('#id_state option')) > 50 and page.select_one('#id_country option[value="CA"]') is None, "US region choices load; disabled Canada is not offered")
    for path in ("/static/store/css/checkout.css", "/static/store/js/checkout.js"):
        response = session.get(BASE_URL + path, timeout=15)
        check(response.status_code == 200 and bool(response.content), "Checkout asset loads: " + path)
    order = get_model("order", "Order").objects.get(number="100006")
    line = order.lines.get()
    check(str(order.total_incl_tax) == "76.68" and str(order.total_excl_tax) == "71.00" and order.currency == "CNY", "Actual order 100006 captures total CNY 76.68 and net CNY 71.00")
    check(str(order.shipping_excl_tax) == "32.00" and str(order.shipping_incl_tax) == "34.56", "Actual order captures net delivery 32.00 and delivery tax 2.56")
    check(line.partner_sku == "DEMO-NOTE" and line.quantity == 1 and str(line.line_price_excl_tax) == "39.00" and str(line.line_price_incl_tax) == "42.12", "Actual order captures Notebook SKU, quantity and item tax 3.12")
    check(line.line_price_incl_tax + order.shipping_incl_tax == order.total_incl_tax, "Captured lines plus delivery exactly equal the order total")
    check(order.shipping_address.country_id == "US" and order.shipping_address.state == "CA" and order.shipping_address.postcode == "94105", "Actual international destination is stored with the order")
    check(order.sources.count() == 0 and order.payment_events.count() == 0, "Actual checkout test has no real payment source or payment event")
    record = order.checkout_record
    raw_snapshot = {key: value for key, value in record.snapshot.items() if key != "fingerprint"}
    digest = hashlib.sha256(json.dumps(raw_snapshot, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
    check(record.fingerprint == digest == record.snapshot["fingerprint"], "Calculation snapshot fingerprint agrees with its captured data")
    check(record.snapshot["mode"] == "demo" and record.snapshot["total_tax"] == "5.68", "Snapshot explicitly identifies test mode and total tax 5.68")
    check(any("100006" in path.read_text(encoding="utf-8", errors="replace") for path in (ROOT / "data/emails").glob("*.log")), "Order 100006 confirmation email is saved locally")
    check(DeliveryService.objects.count() == 3 and TaxRule.objects.count() == 10, "Three delivery services and ten tax rules remain configured")
    check(set(get_model("address", "Country").objects.filter(is_shipping_country=True).values_list("pk", flat=True)) == {"US", "GB", "CN"}, "Only the three configured demo destination countries are enabled")
    check(str(DeliveryService.objects.get(pk=1).charges.price_per_order) == "30.00", "Browser-edited delivery rate was restored to CNY 30 per order")
    snapshot["checkout_services"] = []
    for service in DeliveryService.objects.order_by("id"):
        method = service.method
        snapshot["checkout_services"].append({"id": service.pk, "charges_id": service.charges_id, "weight_method_id": service.weight_method_id, "currency": service.currency, "active": service.active, "is_demo": service.is_demo, "days": [service.minimum_days, service.maximum_days], "excluded_regions": service.excluded_regions, "method": {"id": method.pk, "code": method.code, "name": method.name, "countries": list(method.countries.order_by("pk").values_list("pk", flat=True)), "per_order": str(getattr(method, "price_per_order", "")), "per_item": str(getattr(method, "price_per_item", "")), "free_threshold": str(getattr(method, "free_shipping_threshold", ""))}})
    snapshot["tax_rules"] = list(TaxRule.objects.order_by("id").values())
    snapshot["checkout_records"] = list(CheckoutRecord.objects.order_by("id").values())
    snapshot["destination_flags"] = list(get_model("address", "Country").objects.order_by("pk").values("iso_3166_1_a2", "is_shipping_country"))
    return checks, json.loads(json.dumps(snapshot, default=str))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    checks, snapshot = verify_checkout()
    if args.compare:
        before = json.loads(args.compare.read_text(encoding="utf-8"))["snapshot"]
        assert before == snapshot, "Checkout or business data changed after restart"
        checks.append("Actual restart preserved delivery rules, tax rules, country flags, calculation snapshot, actual order, basket and all original catalogue/order/image data")
    args.snapshot.parent.mkdir(parents=True, exist_ok=True)
    args.snapshot.write_text(json.dumps({"checks": checks, "snapshot": snapshot}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"passed": len(checks), "report": str(args.snapshot)}, ensure_ascii=False))
