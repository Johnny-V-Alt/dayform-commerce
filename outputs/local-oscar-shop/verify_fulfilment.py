"""Real file-database workflow checks. QA PayPal responses are explicitly mocked.

demo: a new LOCAL TEST order in the ordinary database, no captured money.
seed: a new isolated DB copy with mocked PayPal success/refund responses.
check: fresh-process comparison of the saved workflow projection.
"""
import argparse
from collections import Counter
from contextlib import ExitStack
import json
import os
from pathlib import Path
import sqlite3
import uuid
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("stage", choices=["demo", "seed", "check"])
parser.add_argument("--database", type=Path)
parser.add_argument("--report", type=Path, required=True)
parser.add_argument("--configured-database", action="store_true", help="Restricted PostgreSQL offline staging QA only.")
parser.add_argument("--sku", default="DEMO-NOTE")
args = parser.parse_args()
normal_db = (ROOT / "data/db.sqlite3").resolve()
database = args.database.resolve() if args.database else normal_db
if args.configured_database:
    import re
    from urllib.parse import urlsplit
    name = urlsplit(os.environ.get("DATABASE_URL", "")).path.lstrip("/")
    if (os.environ.get("STAGING_OFFLINE_QA") != "1" or args.stage == "demo"
            or os.environ.get("DJANGO_SETTINGS_MODULE") != "shop.settings_paypal_staging"
            or not re.fullmatch(r"dayform_stage_qa_[a-f0-9]{8}", name)):
        raise SystemExit("Configured database must be a dedicated offline PostgreSQL QA instance.")
    database = Path(name)
elif args.stage == "seed":
    if database == normal_db or database.exists():
        raise SystemExit("Seed requires a NEW isolated QA database filename.")
    with sqlite3.connect(f"file:{normal_db.as_posix()}?mode=ro", uri=True) as source, sqlite3.connect(database) as target:
        source.backup(target)
elif args.stage == "demo" and args.report.exists():
    raise SystemExit("This demo already has a report. Use check to inspect it instead of creating another order.")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "shop.settings")
from django.conf import settings
if not args.configured_database:
    settings.DATABASES["default"]["NAME"] = database
if args.stage == "seed":
    settings.PAYPAL_ENVIRONMENT = "sandbox"
    settings.PAYPAL_CLIENT_ID, settings.PAYPAL_CLIENT_SECRET = "offline-qa", "offline-qa"
    settings.PAYPAL_MERCHANT_ID, settings.PAYPAL_WEBHOOK_ID = "offline-merchant", "offline-webhook"
settings.STOREFRONT_CHECKOUT_MODE = "demo"
import django
django.setup()
from bs4 import BeautifulSoup
from django.contrib.auth import get_user_model
from django.test import Client
from django.utils import timezone
from oscar.core.loading import get_model
from oscar.apps.order.processing import EventHandler as OscarEventHandler
from store import fulfilment_service as service
from store.models import PayPalPayment, DeliveryService, FulfilmentShipment, ReturnRequest
from store import paypal_service
from store.paypal_gateway import provider_invoice

checks, native_calls = [], Counter()


def check(condition, message):
    assert condition, message
    checks.append(message)


def projection(order_id):
    order = get_model("order", "Order").objects.get(pk=order_id)
    return {
        "order_id": order.pk, "number": order.number, "status": order.status, "total": str(order.total_incl_tax), "currency": order.currency,
        "parcels": [{"id": str(p.pk), "tracking": p.tracking_number, "status": p.status, "items": list(p.event.line_quantities.values("line_id", "quantity")), "updates": p.updates.count()} for p in order.fulfilment_shipments.order_by("created_at")],
        "returns": [{"id": str(r.pk), "status": r.status, "received": [{"sku": x.line.partner_sku, "received": x.quantity, "restocked": x.restock_quantity, "value": str(x.refund_limit)} for receipt in r.receipts.order_by("created_at") for x in receipt.lines.select_related("line")], "refunds": [{"id": str(refund.pk), "status": refund.status, "amount": str(refund.amount)} for refund in r.refunds.order_by("created_at")]} for r in order.return_requests.order_by("created_at")],
        "stock": list(get_model("partner", "StockRecord").objects.order_by("pk").values("pk", "num_in_stock", "num_allocated")),
    }


def post(client, path, data):
    csrf_cookie = settings.CSRF_COOKIE_NAME
    if csrf_cookie not in client.cookies:
        client.get(path if client.session.get("_auth_user_id") else "/dashboard/login/")
    return client.post(path, data, HTTP_X_CSRFTOKEN=client.cookies[csrf_cookie].value)


if args.stage == "check":
    report = json.loads(args.report.read_text(encoding="utf-8"))
    check(projection(report["snapshot"]["order_id"]) == report["snapshot"], "Fresh-process read preserves order, parcels, events, returns, restock and refund records")
    order = get_model("order", "Order").objects.get(pk=report["snapshot"]["order_id"])
    path = f"/orders/{order.number}/fulfilment/{order.verification_hash()}/"
    check(Client().get(path).status_code == 200, "Customer tracking and return page renders after restart")
    report["restart_checks"] = checks
else:
    guest, staff = Client(enforce_csrf_checks=True), Client(enforce_csrf_checks=True)
    admin = get_user_model().objects.filter(is_superuser=True, is_active=True).first()
    staff.force_login(admin)
    stock = get_model("partner", "StockRecord").objects.get(partner_sku=args.sku)
    original_stock = (stock.num_in_stock, stock.num_allocated)
    delivery = DeliveryService.objects.get(charges__code="demo-international-standard")
    with ExitStack() as stack:
        names = ["are_stock_allocations_available", "validate_shipping_event", "consume_stock_allocations", "handle_shipping_event", "create_shipping_event", "have_lines_passed_shipping_event", "calculate_payment_event_subtotal", "cancel_stock_allocations", "handle_order_status_change", "create_note"]
        for name in names:
            original = getattr(OscarEventHandler, name)
            def traced(self, *a, _name=name, _method=original, **kw):
                native_calls[_name] += 1
                return _method(self, *a, **kw)
            stack.enter_context(patch.object(OscarEventHandler, name, traced))
        post(guest, f"/basket/add/{stock.product_id}/", {"quantity": 2})
        post(guest, "/checkout/", {"username": "fulfilment-demo@example.test", "options": "anonymous"})
        post(guest, "/checkout/shipping-address/", {"first_name": "Fulfilment", "last_name": "Demo", "line1": "1 Demo Street", "line4": "San Francisco", "state": "CA", "postcode": "94105", "country": "US"})
        post(guest, "/checkout/shipping-method/", {"method_code": f"delivery-{delivery.pk}"})
        review = guest.get("/checkout/preview/")
        token = BeautifulSoup(review.content, "html.parser").select_one('[name="quote_token"]')["value"]
        data = {"action": "place_order", "quote_token": token}
        if args.stage == "seed":
            data["payment_method"] = "paypal"
        response = post(guest, "/checkout/preview/", data)
        check(response.status_code == 302, "Checkout saves a native Oscar order from the captured quote")
        order = get_model("order", "Order").objects.latest("date_placed")
        if args.stage == "seed":
            payment = order.paypal_payment
            payment.provider_order_id = "OFFLINE-FULFILMENT-ORDER"
            payment.status = "approval_required"
            payment.save()
            unit = {"custom_id": str(payment.pk), "invoice_id": provider_invoice(payment), "amount": {"currency_code": order.currency, "value": str(order.total_incl_tax)}, "payee": {"merchant_id": "offline-merchant"}}
            unit["payments"] = {"captures": [{"id": "OFFLINE-FULFILMENT-CAPTURE", "status": "COMPLETED", "amount": unit["amount"]}]}
            paypal_service.apply_order_result(payment.pk, {"id": payment.provider_order_id, "status": "COMPLETED", "purchase_units": [unit]})
            check(order.sources.count() == 1, "Isolated QA capture fixture creates a real native ledger entry; external result is mocked")
        else:
            check(not hasattr(order, "paypal_payment") and order.sources.count() == 0, "Ordinary database demonstration has no PayPal capture or simulated paid status")
        line = order.lines.get()
        order_path = f"/dashboard/fulfilment/orders/{order.number}/"
        parcels = []
        for index in (1, 2):
            data = {"request_id": uuid.uuid4(), "carrier": "other", "tracking_number": f"DEMO-{order.number}-{index}", f"qty_{line.pk}": 1}
            response = post(staff, order_path, data)
            check(response.status_code == 302, f"Parcel {index} dispatch form saves one unit with CSRF checks")
            parcels.append(order.fulfilment_shipments.latest("created_at"))
            post(staff, order_path, data)
        stock.refresh_from_db()
        check(stock.num_in_stock == original_stock[0] - 2 and stock.num_allocated == original_stock[1], "Two parcels consume two units and repeated form submissions do not consume extra stock")
        for parcel in parcels:
            response = post(staff, f"/dashboard/fulfilment/shipments/{parcel.pk}/", {"action": "update", "request_id": uuid.uuid4(), "status": "delivered", "note": "Local test delivery confirmation"})
            check(response.status_code == 302, "Parcel delivery form records its native delivered event")
        order.refresh_from_db()
        check(order.status == "Complete", "Order completes after all recorded parcels are delivered")
        customer_path = f"/orders/{order.number}/fulfilment/{order.verification_hash()}/"
        check(guest.get(customer_path).status_code == 200, "Private guest order page exposes the parcel history")
        return_id = uuid.uuid4()
        response = post(guest, customer_path, {"action": "request_return", "request_id": return_id, f"qty_{line.pk}": 2, "reason": "Local workflow demonstration: return both samples"})
        check(response.status_code == 302, "Guest submits a two-unit return request through the customer form")
        claim = ReturnRequest.objects.get(pk=return_id)
        return_path = f"/dashboard/fulfilment/returns/{claim.pk}/"
        check(post(staff, return_path, {"action": "approve", "note": "LOCAL TEST ONLY. Do not post a real parcel."}).status_code == 302, "Staff approves with explicit return instructions")
        check(post(guest, customer_path, {"action": "tracking", "return_id": claim.pk, "tracking_number": "DEMO-RETURN"}).status_code == 302, "Customer records return tracking without receiving or refunding goods")
        for index in (1, 2):
            data = {"action": "receive", "request_id": uuid.uuid4(), f"qty_{line.pk}": 1, f"restock_{line.pk}": 1, "note": "Local test inspection: sellable"}
            check(post(staff, return_path, data).status_code == 302, f"Receipt {index} records physical receipt and sellable restock")
            post(staff, return_path, data)
        stock.refresh_from_db()
        check((stock.num_in_stock, stock.num_allocated) == original_stock, "Sellable returns restore the original physical/allocated stock exactly once")
        claim.refresh_from_db()
        check(claim.status == "received", "Return reaches received only after both units are inspected")
        if args.stage == "seed":
            gateway = Mock()
            gateway.refund.side_effect = lambda refund: {"id": "OFFLINE-FULFILMENT-REFUND", "status": "COMPLETED", "invoice_id": str(refund.pk), "amount": {"currency_code": order.currency, "value": str(refund.amount)}}
            stack.enter_context(patch("store.paypal_service.PayPalGateway", return_value=gateway))
            refund_data = {"action": "refund", "request_id": uuid.uuid4(), "amount": str(service.return_credit(claim)["available"]), "reason": "Inspected QA return"}
            check(post(staff, return_path, refund_data).status_code == 302, "Return refund form links a mocked provider refund to the actual RMA and native ledger")
            post(staff, return_path, refund_data)
            check(gateway.refund.call_count == 1 and claim.refunds.get().status == "completed", "Duplicate RMA refund submission makes one mocked refund call and one ledger refund")
        check(post(staff, return_path, {"action": "close", "note": "Local demonstration complete"}).status_code == 302, "Inspected return case can be closed with an audit reason")
        check(staff.get(f"/dashboard/fulfilment/shipments/{parcels[0].pk}/packing-slip/").status_code == 200, "Packing slip renders from the native parcel line quantities")
    report = {"mode": "local no-payment demonstration" if args.stage == "demo" else "isolated QA; PayPal responses mocked, no external API calls", "database": str(database), "checks": checks, "native_oscar_calls": dict(sorted(native_calls.items())), "customer_url": "http://127.0.0.1:8001" + customer_path, "snapshot": projection(order.pk)}
args.report.parent.mkdir(parents=True, exist_ok=True)
args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"stage": args.stage, "passed": len(checks), "order": order.number, "report": str(args.report), "native_methods_exercised": len(report.get("native_oscar_calls", {}))}))
