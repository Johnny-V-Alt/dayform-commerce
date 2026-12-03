import json
import uuid
from copy import deepcopy
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import Mock, patch

from bs4 import BeautifulSoup
from django.contrib.auth import get_user_model
from django.test import Client, SimpleTestCase, override_settings
from django.utils import timezone
from oscar.apps.order.exceptions import InvalidOrderStatus, InvalidShippingEvent, InvalidPaymentEvent
from oscar.core.loading import get_class, get_model
from paypalserversdk.api_helper import APIHelper
from paypalserversdk.models.order import Order

from store.models import PayPalPayment, PayPalRefund, PayPalWebhook, TaxRule, DeliveryService
from store.paypal_gateway import GatewayError, PayPalGateway, configuration_error, provider_invoice, validate_amount, amount_value
from store import paypal_service as service
from store.management.commands.run_payment_worker import sync_once
from store.tests import IsolatedStoreTestCase
from store import tests_checkout as checkout_fixtures


SANDBOX = dict(PAYPAL_ENVIRONMENT="sandbox", PAYPAL_CLIENT_ID="test-client", PAYPAL_CLIENT_SECRET="test-secret", PAYPAL_MERCHANT_ID="test-merchant", PAYPAL_WEBHOOK_ID="test-webhook", PAYPAL_BASE_URL="http://127.0.0.1:8001", STOREFRONT_CHECKOUT_MODE="demo")


@override_settings(**SANDBOX)
class PayPalTests(IsolatedStoreTestCase):
    address = checkout_fixtures.CheckoutTests.address
    start = checkout_fixtures.CheckoutTests.start
    review = checkout_fixtures.CheckoutTests.review

    @classmethod
    def setUpTestData(cls):
        checkout_fixtures.CheckoutTests.setUpTestData.__func__(cls)
        cls.stock.price_currency = "USD"
        cls.stock.save()
        TaxRule.objects.update(currency="USD")
        DeliveryService.objects.update(currency="USD")

    def pending(self):
        response = self.review()
        token = BeautifulSoup(response.content, "html.parser").select_one('[name="quote_token"]')["value"]
        response = self.client.post("/checkout/preview/", {"action": "place_order", "payment_method": "paypal", "quote_token": token})
        self.assertEqual(response.status_code, 302)
        payment = PayPalPayment.objects.latest("created_at")
        self.assertEqual(response.url, f"/payments/paypal/{payment.pk}/")
        return payment

    def started(self):
        payment = self.pending()
        payment.provider_order_id = "PAYPAL-" + payment.pk.hex[:12]
        payment.approval_url = "https://www.sandbox.paypal.com/checkoutnow?token=" + payment.provider_order_id
        payment.status = "approval_required"
        payment.save()
        return payment

    def details(self, payment, capture_status="COMPLETED", order_status="COMPLETED"):
        unit = {"custom_id": str(payment.pk), "invoice_id": provider_invoice(payment), "amount": {"value": str(payment.order.total_incl_tax), "currency_code": payment.order.currency}, "payee": {"merchant_id": "test-merchant"}}
        if capture_status:
            unit["payments"] = {"captures": [{"id": "CAPTURE-" + payment.pk.hex[:10], "status": capture_status, "amount": deepcopy(unit["amount"]), "final_capture": True}]}
        return {"id": payment.provider_order_id, "status": order_status, "purchase_units": [unit]}

    def paid(self):
        payment = self.started()
        return service.apply_order_result(payment.pk, self.details(payment))

    def refund_details(self, refund, status="COMPLETED"):
        return {"id": "REFUND-" + refund.pk.hex[:10], "status": status, "invoice_id": str(refund.pk), "amount": {"value": str(refund.amount), "currency_code": refund.payment.order.currency}}

    def test_pending_order_preserves_quote_sku_and_reserves_stock_without_recording_payment(self):
        payment = self.pending()
        order = payment.order
        self.assertEqual((order.status, order.total_incl_tax, order.currency), ("Awaiting payment", Decimal("79.90"), "USD"))
        self.assertEqual(order.checkout_record.snapshot["total"], "79.90")
        self.assertEqual(order.lines.get().partner_sku, "CHECKOUT-1")
        self.assertEqual((order.sources.count(), order.payment_events.count()), (0, 0))
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.num_allocated, 2)
        self.assertContains(self.client.get(f"/payments/paypal/{payment.pk}/"), "Complete your payment")
        self.assertRedirects(self.client.get("/checkout/thank-you/"), f"/payments/paypal/{payment.pk}/", fetch_redirect_response=False)

    @override_settings(PAYPAL_CLIENT_SECRET="")
    def test_missing_configuration_rejects_forged_paypal_submit_without_order_or_allocation(self):
        response = self.review()
        token = response.context["quote_token"]
        result = self.client.post("/checkout/preview/", {"action": "place_order", "payment_method": "paypal", "quote_token": token})
        self.assertContains(result, "not configured")
        self.assertEqual(PayPalPayment.objects.count(), 0)
        self.assertEqual(get_model("order", "Order").objects.count(), 0)

    def test_tampered_quote_and_browser_replay_cannot_create_duplicate_paypal_orders(self):
        self.review()
        self.client.post("/checkout/preview/", {"action": "place_order", "payment_method": "paypal", "quote_token": "tampered"})
        self.assertEqual(PayPalPayment.objects.count(), 0)
        response = self.client.get("/checkout/preview/")
        data = {"action": "place_order", "payment_method": "paypal", "quote_token": response.context["quote_token"]}
        self.client.post("/checkout/preview/", data)
        self.client.post("/checkout/preview/", data)
        self.assertEqual(PayPalPayment.objects.count(), 1)

    def test_initiate_reuses_provider_order_and_validates_approval_host(self):
        payment = self.pending()
        gateway = Mock()
        gateway.create.return_value = {"id": "PP-123", "links": [{"rel": "payer-action", "href": "https://www.sandbox.paypal.com/checkoutnow?token=PP-123"}]}
        with patch("store.paypal_service.PayPalGateway", return_value=gateway):
            first = service.initiate(payment.pk)
            second = service.initiate(payment.pk)
        self.assertEqual(first.provider_order_id, second.provider_order_id)
        gateway.create.assert_called_once()
        payment = self.pending()
        gateway.create.return_value["links"][0]["href"] = "https://attacker.example/pay"
        with patch("store.paypal_service.PayPalGateway", return_value=gateway), self.assertRaises(GatewayError):
            service.initiate(payment.pk)

    def test_ambiguous_create_retry_keeps_same_request_id(self):
        payment = self.pending()
        gateway = Mock()
        gateway.create.side_effect = GatewayError("timeout")
        with patch("store.paypal_service.PayPalGateway", return_value=gateway):
            with self.assertRaises(GatewayError):
                service.initiate(payment.pk)
            with self.assertRaises(GatewayError):
                service.initiate(payment.pk)
            self.assertEqual(gateway.create.call_count, 1)
            PayPalPayment.objects.filter(pk=payment.pk).update(operation_started_at=timezone.now() - timedelta(minutes=3))
            with self.assertRaises(GatewayError):
                service.initiate(payment.pk)
        self.assertEqual(gateway.create.call_args_list[0].args[0].create_request_id, gateway.create.call_args_list[1].args[0].create_request_id)

    def test_capture_success_creates_exactly_one_native_debit_and_line_payment_event(self):
        payment = self.started()
        gateway = Mock()
        gateway.get_order.side_effect = [self.details(payment, None, "APPROVED"), self.details(payment)]
        with patch("store.paypal_service.PayPalGateway", return_value=gateway):
            service.capture(payment.pk)
            service.capture(payment.pk)
        gateway.capture.assert_called_once()
        payment.refresh_from_db()
        payment.order.refresh_from_db()
        source = payment.order.sources.get()
        self.assertEqual((payment.status, payment.order.status), ("paid", "Pending"))
        self.assertEqual((source.amount_debited, source.currency), (Decimal("79.90"), "USD"))
        self.assertEqual(source.transactions.count(), 1)
        self.assertEqual(payment.order.payment_events.get().line_quantities.get().quantity, 2)

    def test_capture_timeout_recovers_existing_capture_without_second_charge(self):
        payment = self.started()
        gateway = Mock()
        gateway.get_order.return_value = self.details(payment, None, "APPROVED")
        gateway.capture.side_effect = GatewayError("timeout after remote capture")
        with patch("store.paypal_service.PayPalGateway", return_value=gateway):
            with self.assertRaises(GatewayError):
                service.capture(payment.pk)
            PayPalPayment.objects.filter(pk=payment.pk).update(operation_started_at=timezone.now() - timedelta(minutes=3))
            gateway.get_order.return_value = self.details(payment)
            result = service.capture(payment.pk)
        self.assertEqual(result.status, "paid")
        gateway.capture.assert_called_once()
        self.assertEqual(result.order.sources.get().transactions.count(), 1)

    def test_amount_currency_reference_merchant_and_capture_mismatch_never_mark_paid(self):
        payment = self.started()
        for key, value in (("amount", {"currency_code": "USD", "value": "0.01"}), ("amount", {"currency_code": "EUR", "value": "79.90"}), ("custom_id", str(uuid.uuid4())), ("invoice_id", "another-order"), ("payee", {"merchant_id": "another-merchant"})):
            with self.subTest(key=key, value=value):
                details = self.details(payment)
                details["purchase_units"][0][key] = value
                with self.assertRaises(GatewayError):
                    service.apply_order_result(payment.pk, details)
        details = self.details(payment)
        details["purchase_units"][0]["payments"]["captures"][0]["amount"]["value"] = "0.01"
        with self.assertRaises(GatewayError):
            service.apply_order_result(payment.pk, details)
        self.assertEqual(payment.order.sources.count(), 0)
        payment.refresh_from_db()
        self.assertIsNone(payment.paid_at)

    def test_pending_capture_keeps_stock_and_blocks_cancel_and_dispatch(self):
        payment = self.started()
        payment = service.apply_order_result(payment.pk, self.details(payment, "PENDING", "APPROVED"))
        self.assertEqual(payment.status, "pending")
        gateway = Mock()
        gateway.get_order.return_value = self.details(payment, "PENDING", "APPROVED")
        with patch("store.paypal_service.PayPalGateway", return_value=gateway), self.assertRaises(GatewayError):
            service.close_unpaid(payment.pk)
        handler = get_class("order.processing", "EventHandler")()
        with self.assertRaises(InvalidOrderStatus):
            handler.handle_order_status_change(payment.order, "Pending")
        with self.assertRaises(InvalidShippingEvent):
            handler.handle_shipping_event(payment.order, Mock(), [], [])
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.num_allocated, 2)

    def test_cancel_releases_stock_once_and_late_capture_is_held_for_review(self):
        payment = self.started()
        gateway = Mock()
        gateway.get_order.return_value = self.details(payment, None, "APPROVED")
        with patch("store.paypal_service.PayPalGateway", return_value=gateway):
            service.close_unpaid(payment.pk)
            service.close_unpaid(payment.pk)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.num_allocated, 0)
        result = service.apply_order_result(payment.pk, self.details(payment))
        self.assertEqual((result.status, result.order.status), ("review", "Payment review"))
        self.assertTrue(result.stock_released)
        self.assertEqual(result.order.sources.get().amount_debited, Decimal("79.90"))

    def test_declined_capture_cancels_order_and_releases_stock(self):
        payment = self.started()
        result = service.apply_order_result(payment.pk, self.details(payment, "DECLINED", "APPROVED"))
        self.assertEqual((result.status, result.order.status), ("failed", "Cancelled"))
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.num_allocated, 0)

    def test_unpaid_order_cannot_be_marked_paid_from_oscar_dashboard(self):
        payment = self.pending()
        with self.assertRaises(InvalidOrderStatus):
            get_class("order.processing", "EventHandler")().handle_order_status_change(payment.order, "Pending")
        with self.assertRaises(InvalidPaymentEvent):
            get_class("order.processing", "EventHandler")().handle_payment_event(payment.order, Mock(), Decimal("79.90"))
        payment = self.started()
        payment = service.apply_order_result(payment.pk, self.details(payment))
        get_class("order.processing", "EventHandler")().handle_order_status_change(payment.order, "Being processed")
        self.assertEqual(payment.order.status, "Being processed")

    def test_partial_refund_after_late_capture_does_not_unblock_dispatch(self):
        payment = self.started()
        gateway = Mock()
        gateway.get_order.return_value = self.details(payment, None, "APPROVED")
        with patch("store.paypal_service.PayPalGateway", return_value=gateway):
            service.close_unpaid(payment.pk)
        payment = service.apply_order_result(payment.pk, self.details(payment))
        refund = PayPalRefund.objects.create(payment=payment, amount=Decimal("1"))
        service.apply_refund_result(refund.pk, self.refund_details(refund))
        payment.refresh_from_db()
        self.assertEqual(payment.status, "review")
        with self.assertRaises(InvalidShippingEvent):
            get_class("order.processing", "EventHandler")().handle_shipping_event(payment.order, Mock(), [], [])

    def test_return_and_cancel_get_do_not_trust_query_claims_or_take_money(self):
        payment = self.started()
        path = f"/payments/paypal/{payment.pk}"
        self.assertEqual(self.client.get(path + "/return/?token=forged&status=COMPLETED").status_code, 400)
        self.assertEqual(self.client.get(path + "/return/?token=" + payment.provider_order_id).status_code, 302)
        self.client.get(path + "/cancel/")
        payment.refresh_from_db()
        self.assertEqual(payment.status, "approval_required")
        response = self.client.get(path + "/")
        self.assertEqual(response["Referrer-Policy"], "no-referrer")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertNotContains(response, "1 Demo Street")

    def test_bad_signature_is_rejected_before_any_payment_processing(self):
        gateway = Mock()
        gateway.verify_webhook.return_value = False
        with patch("store.paypal_views.PayPalGateway", return_value=gateway), patch("store.paypal_service.handle_webhook") as handler:
            response = self.client.post("/payments/paypal/webhook/", data=json.dumps({"id": "bad", "event_type": "PAYMENT.CAPTURE.COMPLETED"}), content_type="application/json")
        self.assertEqual(response.status_code, 400)
        handler.assert_not_called()
        self.assertEqual(PayPalWebhook.objects.count(), 0)

    def test_verified_approval_webhook_completes_payment_without_browser_session(self):
        payment = self.started()
        gateway = Mock()
        gateway.verify_webhook.return_value = True
        gateway.get_order.side_effect = [self.details(payment, None, "APPROVED"), self.details(payment)]
        event = {"id": "approved", "event_type": "CHECKOUT.ORDER.APPROVED", "resource": {"id": payment.provider_order_id}}
        with patch("store.paypal_views.PayPalGateway", return_value=gateway), patch("store.paypal_service.PayPalGateway", return_value=gateway):
            self.assertEqual(Client().post("/payments/paypal/webhook/", data=json.dumps(event), content_type="application/json").status_code, 200)
        payment.refresh_from_db()
        self.assertEqual(payment.status, "paid")
        self.assertIsNotNone(PayPalWebhook.objects.get().processed_at)

    def test_duplicate_and_out_of_order_webhooks_do_not_duplicate_or_regress_payment(self):
        payment = self.started()
        gateway = Mock()
        gateway.get_order.return_value = self.details(payment)
        event = {"id": "completed", "event_type": "PAYMENT.CAPTURE.COMPLETED", "resource": {"id": "cap", "supplementary_data": {"related_ids": {"order_id": payment.provider_order_id}}}}
        with patch("store.paypal_service.PayPalGateway", return_value=gateway):
            self.assertEqual(service.handle_webhook(event), "capture checked")
            self.assertEqual(service.handle_webhook(event), "duplicate")
            event.update(id="older-denied", event_type="PAYMENT.CAPTURE.DENIED")
            service.handle_webhook(event)
        payment.refresh_from_db()
        self.assertEqual(payment.status, "paid")
        self.assertEqual(payment.order.sources.get().transactions.count(), 1)

    def test_temporary_webhook_failure_is_not_acknowledged_and_can_be_retried(self):
        payment = self.started()
        gateway = Mock()
        gateway.verify_webhook.return_value = True
        gateway.get_order.side_effect = GatewayError("offline")
        event = {"id": "retry-event", "event_type": "PAYMENT.CAPTURE.COMPLETED", "resource": {"supplementary_data": {"related_ids": {"order_id": payment.provider_order_id}}}}
        with patch("store.paypal_views.PayPalGateway", return_value=gateway), patch("store.paypal_service.PayPalGateway", return_value=gateway):
            self.assertEqual(self.client.post("/payments/paypal/webhook/", data=json.dumps(event), content_type="application/json").status_code, 503)
            self.assertIsNone(PayPalWebhook.objects.get().processed_at)
            gateway.get_order.side_effect = None
            gateway.get_order.return_value = self.details(payment)
            self.assertEqual(self.client.post("/payments/paypal/webhook/", data=json.dumps(event), content_type="application/json").status_code, 200)
        self.assertEqual(payment.order.sources.count(), 1)

    def test_worker_recovers_closed_browser_and_expires_an_unstarted_order(self):
        payment = self.started()
        expired = self.pending()
        PayPalPayment.objects.filter(pk=expired.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
        gateway = Mock()
        gateway.get_order.side_effect = [self.details(payment, None, "APPROVED"), self.details(payment, None, "APPROVED"), self.details(payment)]
        with patch("store.paypal_service.PayPalGateway", return_value=gateway), patch("store.management.commands.run_payment_worker.PayPalGateway", return_value=gateway):
            checked, deferred = sync_once()
        self.assertEqual(deferred, 0)
        self.assertEqual(checked, 2)
        payment.refresh_from_db()
        expired.refresh_from_db()
        self.assertEqual((payment.status, expired.status), ("paid", "expired"))
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.num_allocated, 2)

    def test_full_refund_records_native_ledger_releases_unshipped_stock_and_is_idempotent(self):
        payment = self.paid()
        request_id = uuid.uuid4()
        gateway = Mock()
        gateway.refund.side_effect = lambda refund: self.refund_details(refund)
        with patch("store.paypal_service.PayPalGateway", return_value=gateway):
            refund = service.request_refund(payment.pk, request_id, Decimal("79.90"), "test refund", self.admin)
            service.request_refund(payment.pk, request_id, Decimal("79.90"), "test refund", self.admin)
        gateway.refund.assert_called_once()
        self.assertEqual(refund.status, "completed")
        payment.refresh_from_db()
        payment.order.refresh_from_db()
        self.assertEqual((payment.status, payment.order.status), ("refunded", "Cancelled"))
        source = payment.order.sources.get()
        self.assertEqual((source.amount_refunded, source.transactions.count()), (Decimal("79.90"), 2))
        self.assertEqual(payment.order.payment_events.count(), 2)
        self.stock.refresh_from_db()
        self.assertEqual((self.stock.num_in_stock, self.stock.num_allocated), (50, 0))

    def test_partial_and_pending_refunds_reserve_balance_without_premature_ledger_updates(self):
        payment = self.paid()
        gateway = Mock()
        gateway.refund.side_effect = lambda refund: self.refund_details(refund, "PENDING")
        with patch("store.paypal_service.PayPalGateway", return_value=gateway):
            refund = service.request_refund(payment.pk, uuid.uuid4(), Decimal("40"), "partial", self.admin)
            with self.assertRaises(GatewayError):
                service.request_refund(payment.pk, uuid.uuid4(), Decimal("40"), "excess", self.admin)
        self.assertEqual(payment.order.sources.get().amount_refunded, 0)
        service.apply_refund_result(refund.pk, self.refund_details(refund))
        payment.refresh_from_db()
        self.assertEqual(payment.status, "partially_refunded")
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.num_allocated, 2)

    def test_unknown_refund_retry_uses_same_request_and_event_cannot_double_record_it(self):
        payment = self.paid()
        request_id = uuid.uuid4()
        gateway = Mock()
        gateway.refund.side_effect = GatewayError("timeout")
        with patch("store.paypal_service.PayPalGateway", return_value=gateway):
            with self.assertRaises(GatewayError):
                service.request_refund(payment.pk, request_id, Decimal("5"), "retry", self.admin)
            PayPalRefund.objects.filter(pk=request_id).update(created_at=timezone.now() - timedelta(minutes=3))
            gateway.refund.side_effect = lambda refund: self.refund_details(refund, "PENDING")
            refund = service.request_refund(payment.pk, request_id, Decimal("5"), "retry", self.admin)
            gateway.get_refund.return_value = self.refund_details(refund)
            event = {"id": "refunded", "event_type": "PAYMENT.CAPTURE.REFUNDED", "resource": self.refund_details(refund)}
            service.handle_webhook(event)
            service.handle_webhook({**event, "id": "refunded-again"})
        self.assertEqual(gateway.refund.call_args_list[0].args[0].pk, gateway.refund.call_args_list[1].args[0].pk)
        self.assertEqual(payment.refunds.count(), 1)
        self.assertEqual(payment.order.sources.get().amount_refunded, Decimal("5"))
        self.assertEqual(payment.order.sources.get().transactions.count(), 2)

    def test_refund_mismatch_is_rejected_and_shipped_stock_is_not_automatically_restocked(self):
        payment = self.paid()
        refund = PayPalRefund.objects.create(payment=payment, amount=Decimal("5"))
        details = self.refund_details(refund)
        details["invoice_id"] = str(uuid.uuid4())
        with self.assertRaises(GatewayError):
            service.apply_refund_result(refund.pk, details)
        event_type = get_model("order", "ShippingEventType").objects.create(name="Shipped")
        payment.order.shipping_events.create(event_type=event_type)
        refund.amount = payment.order.total_incl_tax
        refund.save()
        service.apply_refund_result(refund.pk, self.refund_details(refund))
        payment.refresh_from_db()
        self.assertFalse(payment.stock_released)

    def test_refund_dashboard_requires_permission_and_csrf(self):
        payment = self.paid()
        path = f"/dashboard/payments/paypal/{payment.pk}/"
        self.assertEqual(self.client.get(path).status_code, 302)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(path), "Refund history")
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.admin)
        self.assertEqual(csrf_client.post(path, {"action": "refund", "request_id": uuid.uuid4(), "amount": "1"}).status_code, 403)
        staff = get_user_model().objects.create_user("limited-staff", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.post(path, {"action": "refund", "request_id": uuid.uuid4(), "amount": "1"}).status_code, 403)

    def test_native_dashboard_cannot_bypass_paypal_with_line_status_or_address_changes(self):
        payment = self.pending()
        self.client.force_login(self.admin)
        order = payment.order
        line = order.lines.get()
        response = self.client.post(f"/dashboard/orders/{order.number}/", {"line_action": "change_line_statuses", "selected_line": [line.pk], f"selected_line_qty_{line.pk}": line.quantity, "new_status": "Being processed"}, follow=True)
        self.assertContains(response, "Direct line status changes cannot bypass")
        line.refresh_from_db()
        self.assertEqual(line.status, "Pending")
        before = order.shipping_address.line1
        response = self.client.post(f"/dashboard/orders/{order.number}/shipping-address/", self.address(line1="Changed after quote"))
        self.assertEqual(response.status_code, 200)
        order.shipping_address.refresh_from_db()
        self.assertEqual(order.shipping_address.line1, before)
        self.assertContains(response, "The PayPal shipping address is fixed")


@override_settings(**SANDBOX)
class GatewayContractTests(SimpleTestCase):
    def test_official_sdk_create_payload_and_request_id_roundtrip(self):
        payment = SimpleNamespace(pk=uuid.uuid4(), id=uuid.uuid4(), order=SimpleNamespace(number="100", total_incl_tax=Decimal("79.90"), currency="USD", shipping_address=None), create_request_id=uuid.uuid4())
        gateway = PayPalGateway()
        gateway.client = Mock()
        gateway.client.orders.create_order.return_value = SimpleNamespace(body=Order.from_dictionary({"id": "ORDER-123", "status": "PAYER_ACTION_REQUIRED"}))
        self.assertEqual(gateway.create(payment)["id"], "ORDER-123")
        options = gateway.client.orders.create_order.call_args.args[0]
        body = json.loads(APIHelper.json_serialize(options["body"]))
        self.assertEqual(options["paypal_request_id"], str(payment.create_request_id))
        self.assertEqual(body["purchase_units"][0]["amount"], {"currency_code": "USD", "value": "79.90"})
        self.assertIn("/return/", body["payment_source"]["paypal"]["experience_context"]["return_url"])

    def test_webhook_uses_official_verification_endpoint_and_sdk_oauth(self):
        gateway = PayPalGateway()
        gateway.client = Mock()
        gateway.client.oauth_2.fetch_token.return_value = SimpleNamespace(access_token="test-token")
        headers = {name: "test" for name in ("PAYPAL-AUTH-ALGO", "PAYPAL-CERT-URL", "PAYPAL-TRANSMISSION-ID", "PAYPAL-TRANSMISSION-SIG", "PAYPAL-TRANSMISSION-TIME")}
        response = Mock()
        response.json.return_value = {"verification_status": "SUCCESS"}
        with patch("store.paypal_gateway.requests.post", return_value=response) as post:
            self.assertTrue(gateway.verify_webhook(headers, {"id": "event"}))
        args = post.call_args
        self.assertEqual(args.args[0], "https://api-m.sandbox.paypal.com/v1/notifications/verify-webhook-signature")
        self.assertEqual(args.kwargs["json"]["webhook_id"], "test-webhook")
        self.assertFalse(args.kwargs["allow_redirects"])
        self.assertFalse(gateway.verify_webhook({}, {}))

    def test_live_environment_is_blocked_with_demo_rates_and_currency_validation_is_explicit(self):
        with override_settings(PAYPAL_ENVIRONMENT="live"):
            self.assertIn("Live PayPal requires", configuration_error())
        for amount, currency in (("0", "USD"), ("-1", "USD"), ("NaN", "USD"), ("10", "XXX"), ("1.50", "JPY")):
            with self.subTest(amount=amount, currency=currency), self.assertRaises(GatewayError):
                validate_amount(amount, currency)
        validate_amount("1.00", "JPY")

    def test_zero_decimal_currencies_serialize_without_decimal_point(self):
        self.assertEqual(amount_value(Decimal("100.00"), "JPY"), "100")
        self.assertEqual(amount_value(Decimal("1"), "USD"), "1.00")
        with self.assertRaises(GatewayError):
            amount_value(Decimal("1.001"), "USD")
