"""File-database verification. External PayPal responses are MOCKED, not live.

Seed a NEW isolated copy, then run check in a separate Python process.
Never creates simulated captures or refunds in the normal shop database.
"""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys
import uuid
from datetime import timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("stage", choices=["seed", "check", "serve"])
parser.add_argument("--database", type=Path, required=True)
parser.add_argument("--report", type=Path, required=True)
args = parser.parse_args()
database = args.database.resolve()
if database == (ROOT / "data/db.sqlite3").resolve() or database.suffix != ".sqlite3":
    raise SystemExit("Use a separate .sqlite3 QA database, never the shop database.")
if args.stage == "seed":
    if database.exists():
        raise SystemExit("QA database already exists. Choose a new filename.")
    database.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(f"file:{(ROOT / 'data/db.sqlite3').as_posix()}?mode=ro", uri=True) as source, sqlite3.connect(database) as destination:
        source.backup(destination)
elif not database.exists():
    raise SystemExit("Seed the QA database first.")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "shop.settings")
from django.conf import settings
settings.DATABASES["default"]["NAME"] = database
settings.PAYPAL_ENVIRONMENT = "sandbox"
settings.PAYPAL_CLIENT_ID = "offline-qa-client"
settings.PAYPAL_CLIENT_SECRET = "offline-qa-secret"
settings.PAYPAL_MERCHANT_ID = "offline-qa-merchant"
settings.PAYPAL_WEBHOOK_ID = "offline-qa-webhook"
settings.STOREFRONT_CHECKOUT_MODE = "demo"
import django
django.setup()
from bs4 import BeautifulSoup
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client
from django.utils import timezone
from oscar.core.loading import get_model
from store.models import PayPalPayment, DeliveryService, TaxRule
from store.paypal_gateway import provider_invoice
from store.management.commands.run_payment_worker import sync_once


def projection(payment):
    payment.refresh_from_db()
    order = payment.order
    order.refresh_from_db()
    return {
        "payment": str(payment.pk), "status": payment.status, "provider_order": payment.provider_order_id,
        "capture": payment.capture_id, "order": order.number, "order_status": order.status,
        "currency": order.currency, "total": str(order.total_incl_tax),
        "lines": list(order.lines.values("partner_sku", "quantity")),
        "sources": [{"debited": str(source.amount_debited), "refunded": str(source.amount_refunded), "transactions": source.transactions.count()} for source in order.sources.all()],
        "events": order.payment_events.count(),
        "refunds": [{"id": str(refund.pk), "status": refund.status, "amount": str(refund.amount)} for refund in payment.refunds.order_by("created_at")],
        "stock": list(get_model("partner", "StockRecord").objects.order_by("pk").values("id", "num_in_stock", "num_allocated")),
    }


if args.stage == "serve":
    print("OFFLINE QA ONLY: provider responses in this database were simulated.")
    call_command("runserver", "127.0.0.1:8002", use_reloader=False)
    sys.exit(0)

checks = []
client = Client(enforce_csrf_checks=True)


def check(condition, message):
    assert condition, message
    checks.append(message)


def post(path, data):
    if "csrftoken" not in client.cookies:
        client.get("/dashboard/login/")
    return client.post(path, data, HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value)


if args.stage == "seed":
    stock = get_model("partner", "StockRecord").objects.get(partner_sku="DEMO-NOTE")
    stock.price_currency = "USD"
    stock.save()
    TaxRule.objects.update(currency="USD")
    DeliveryService.objects.update(currency="USD")
    baseline_allocation = stock.num_allocated or 0
    delivery = DeliveryService.objects.get(charges__code="demo-international-standard")

    def checkout():
        post(f"/basket/add/{stock.product_id}/", {"quantity": 1})
        if not client.session.get("_auth_user_id"):
            post("/checkout/", {"username": "paypal-qa@example.test", "options": "anonymous"})
        post("/checkout/shipping-address/", {"first_name": "Offline", "last_name": "QA", "line1": "1 Demo Street", "line4": "San Francisco", "state": "CA", "postcode": "94105", "country": "US"})
        post("/checkout/shipping-method/", {"method_code": f"delivery-{delivery.pk}"})
        response = client.get("/checkout/preview/")
        check(response.status_code == 200, "Checkout review renders against the isolated file database")
        token = BeautifulSoup(response.content, "html.parser").select_one('[name="quote_token"]')["value"]
        response = post("/checkout/preview/", {"action": "place_order", "payment_method": "paypal", "quote_token": token})
        check(response.status_code == 302 and response.url.startswith("/payments/paypal/"), "CSRF-protected PayPal submit creates a pending native Oscar order")
        return PayPalPayment.objects.latest("created_at")

    payment = checkout()
    path = f"/payments/paypal/{payment.pk}/"
    gateway = Mock()
    gateway.create.return_value = {"id": "OFFLINE-QA-ORDER", "links": [{"rel": "payer-action", "href": "https://www.sandbox.paypal.com/checkoutnow?token=OFFLINE-QA-ORDER"}]}
    with patch("store.paypal_service.PayPalGateway", return_value=gateway):
        response = post(path, {"action": "start"})
        check(response.status_code == 302 and response.url.startswith("https://www.sandbox.paypal.com/"), "Payment initiation accepts the expected PayPal sandbox approval origin")
        payment.refresh_from_db()
        unit = {"custom_id": str(payment.pk), "invoice_id": provider_invoice(payment), "payee": {"merchant_id": "offline-qa-merchant"}, "amount": {"currency_code": "USD", "value": str(payment.order.total_incl_tax)}}
        approved = {"id": payment.provider_order_id, "status": "APPROVED", "purchase_units": [unit]}
        completed = json.loads(json.dumps(approved))
        completed["status"] = "COMPLETED"
        completed["purchase_units"][0]["payments"] = {"captures": [{"id": "OFFLINE-QA-CAPTURE", "status": "COMPLETED", "amount": unit["amount"]}]}
        gateway.get_order.side_effect = [approved, completed]
        post(path, {"action": "capture"})
        post(path, {"action": "capture"})
        check(gateway.capture.call_count == 1, "Repeated confirmation makes only one mocked capture call")
        payment.refresh_from_db()
        check(payment.status == "paid" and payment.order.sources.get().transactions.count() == 1, "Confirmed capture persists one native debit and no duplicate transaction")
        response = client.get(path)
        check(response.status_code == 200 and b"Payment confirmed" in response.content, "Paid customer page renders with recorded totals")
        admin = get_user_model().objects.filter(is_superuser=True).first()
        client.force_login(admin)
        request_id = uuid.uuid4()
        gateway.refund.side_effect = lambda refund: {"id": "OFFLINE-QA-REFUND", "status": "COMPLETED", "invoice_id": str(refund.pk), "amount": {"currency_code": "USD", "value": str(refund.amount)}}
        admin_path = f"/dashboard/payments/paypal/{payment.pk}/"
        data = {"action": "refund", "request_id": request_id, "amount": "1.00", "reason": "Offline QA only"}
        post(admin_path, data)
        post(admin_path, data)
        check(gateway.refund.call_count == 1, "Repeated admin refund submission reuses the same request without a second mocked refund")
        check(client.get(admin_path).status_code == 200, "Authenticated payment and refund management page renders")
    # The copied admin has an existing CNY cart. Start a new guest session for
    # the USD expiry scenario rather than merging that unrelated basket.
    client = Client(enforce_csrf_checks=True)
    expired = checkout()
    PayPalPayment.objects.filter(pk=expired.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
    sync_once()
    expired.refresh_from_db()
    stock.refresh_from_db()
    check(expired.status == "expired" and expired.stock_released, "Recovery worker expires an unpaid order and releases its allocation")
    check(stock.num_allocated == baseline_allocation + 1, "Only the paid order continues to reserve its one unit")
    snapshot = projection(payment)
    check(snapshot["status"] == "partially_refunded" and snapshot["sources"][0]["refunded"] == "1.00", "Partial refund and native payment ledger agree")
    report = {"api_mode": "mocked SDK boundary; no PayPal network calls", "database": str(database), "checks": checks, "snapshot": snapshot}
else:
    report = json.loads(args.report.read_text(encoding="utf-8"))
    payment = PayPalPayment.objects.get(pk=report["snapshot"]["payment"])
    check(projection(payment) == report["snapshot"], "A fresh Python process reads the same file-database payment, refund, native ledger, order, SKU and stock")
    check(client.get(f"/payments/paypal/{payment.pk}/").status_code == 200, "The saved payment page renders after process restart")
    report["restart_checks"] = checks
args.report.parent.mkdir(parents=True, exist_ok=True)
args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"stage": args.stage, "passed": len(checks), "report": str(args.report), "payment": str(payment.pk), "api_mode": report["api_mode"]}))
