import uuid
from datetime import timedelta
from decimal import Decimal
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.db.models import Sum
from django.test import Client, SimpleTestCase, override_settings
from django.utils import timezone
from oscar.core.loading import get_class, get_model
from oscar.apps.order.exceptions import InvalidOrderStatus, InvalidShippingEvent
from oscar.apps.order.processing import EventHandler as OscarEventHandler
from easypost.easypost_object import convert_to_easypost_object

from store import fulfilment_service as service
from store import paypal_service
from store import tests_paypal as payment_fixtures
from store.models import FulfilmentShipment, ShipmentUpdate, ReturnRequest, ReturnReceipt, ReturnReceiptLine, PayPalRefund
from store.fulfilment_tracking import EasyPostTracking, carrier_url, sync_tracking
from store.paypal_gateway import GatewayError
from store.tests import IsolatedStoreTestCase


@override_settings(**payment_fixtures.SANDBOX, EASYPOST_API_KEY="")
class FulfilmentTests(IsolatedStoreTestCase):
    address = payment_fixtures.PayPalTests.address
    start = payment_fixtures.PayPalTests.start
    review = payment_fixtures.PayPalTests.review
    pending = payment_fixtures.PayPalTests.pending
    started = payment_fixtures.PayPalTests.started
    details = payment_fixtures.PayPalTests.details
    paid = payment_fixtures.PayPalTests.paid
    refund_details = payment_fixtures.PayPalTests.refund_details

    @classmethod
    def setUpTestData(cls):
        payment_fixtures.PayPalTests.setUpTestData.__func__(cls)

    def ship(self, order, quantity=1, request_id=None, tracking=None, **kwargs):
        return service.dispatch(order.pk, request_id or uuid.uuid4(), {order.lines.get().pk: quantity}, "ups", tracking or "TEST-" + uuid.uuid4().hex[:12], self.admin, **kwargs)

    def claim(self, order, quantity=1):
        return service.request_return(order.pk, uuid.uuid4(), {order.lines.get().pk: quantity}, "The sample does not fit.")

    def approve(self, claim):
        return service.decide_return(claim.pk, "approve", "Use the agreed test return address. Do not post a real parcel.", self.admin)

    def receive(self, claim, quantity=1, restock=1, request_id=None):
        line = claim.order.lines.get()
        return service.receive_return(claim.pk, request_id or uuid.uuid4(), {line.pk: quantity}, {line.pk: restock}, "Inspected", self.admin)

    def guest_path(self, order):
        return f"/orders/{order.number}/fulfilment/{order.verification_hash()}/"

    def test_partial_and_complete_dispatch_use_native_quantity_events_and_stock_consumption(self):
        payment = self.paid()
        order = payment.order
        original = OscarEventHandler.consume_stock_allocations
        with patch.object(OscarEventHandler, "consume_stock_allocations", autospec=True, side_effect=original) as native:
            self.ship(order)
            native.assert_called_once()
        self.stock.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual((self.stock.num_in_stock, self.stock.num_allocated, order.status), (49, 1, "Partially shipped"))
        self.assertEqual(order.lines.get().status, "Partially shipped")
        self.ship(order)
        self.stock.refresh_from_db()
        order.refresh_from_db()
        self.assertEqual((self.stock.num_in_stock, self.stock.num_allocated, order.status), (48, 0, "Shipped"))
        self.assertEqual(order.lines.get().shipping_event_quantity(service.event_type("Dispatched")), 2)
        self.assertEqual(FulfilmentShipment.objects.count(), 2)

    def test_duplicate_dispatch_request_never_consumes_stock_twice(self):
        order = self.paid().order
        request_id = uuid.uuid4()
        one = self.ship(order, request_id=request_id, tracking="TEST-REPLAY")
        two = self.ship(order, request_id=request_id, tracking="TEST-REPLAY")
        self.assertEqual(one.pk, two.pk)
        self.stock.refresh_from_db()
        self.assertEqual((self.stock.num_in_stock, self.stock.num_allocated), (49, 1))
        with self.assertRaises(service.FulfilmentError):
            self.ship(order, quantity=2, request_id=request_id, tracking="TEST-REPLAY")

    def test_same_tracking_number_and_over_dispatch_are_rejected(self):
        order = self.paid().order
        self.ship(order, tracking="ONE-PARCEL")
        with self.assertRaises(service.FulfilmentError):
            self.ship(order, tracking="ONE-PARCEL")
        with self.assertRaises(service.FulfilmentError):
            self.ship(order, quantity=2)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.num_in_stock, 49)

    def test_unpaid_held_and_pending_refund_orders_cannot_dispatch(self):
        payment = self.started()
        with self.assertRaises(service.FulfilmentError):
            self.ship(payment.order)
        paypal_service.apply_order_result(payment.pk, self.details(payment))
        PayPalRefund.objects.create(payment=payment, amount=Decimal("79.90"), status="pending")
        with self.assertRaises(service.FulfilmentError):
            self.ship(payment.order)
        self.assertEqual(FulfilmentShipment.objects.count(), 0)

    def test_invalid_foreign_and_negative_quantities_do_not_change_stock(self):
        order = self.paid().order
        for quantities in ({9999999: 1}, {order.lines.get().pk: -1}, {order.lines.get().pk: 0}):
            with self.subTest(quantities=quantities), self.assertRaises(service.FulfilmentError):
                service.dispatch(order.pk, uuid.uuid4(), quantities, "ups", "TEST", self.admin)
        self.stock.refresh_from_db()
        self.assertEqual((self.stock.num_in_stock, self.stock.num_allocated), (50, 2))

    def test_delivery_updates_native_events_and_completes_only_when_all_parcels_arrive(self):
        order = self.paid().order
        one, two = self.ship(order), self.ship(order)
        request_id = uuid.uuid4()
        service.update_shipment(one.pk, request_id, "delivered", "Proof checked", self.admin)
        service.update_shipment(one.pk, request_id, "delivered", "Proof checked", self.admin)
        order.refresh_from_db()
        self.assertEqual(order.status, "Shipped")
        service.update_shipment(two.pk, uuid.uuid4(), "delivered", "Proof checked", self.admin)
        order.refresh_from_db()
        self.assertEqual(order.status, "Complete")
        self.assertEqual(order.lines.get().shipping_event_quantity(service.event_type("Delivered")), 2)
        with self.assertRaises(service.FulfilmentError):
            service.update_shipment(two.pk, uuid.uuid4(), "in_transit", "Old scan", self.admin)

    def test_delivery_exception_and_return_to_sender_do_not_restock_goods(self):
        order = self.paid().order
        parcel = self.ship(order)
        service.update_shipment(parcel.pk, uuid.uuid4(), "exception", "Address issue", self.admin)
        service.update_shipment(parcel.pk, uuid.uuid4(), "returned", "Carrier is returning parcel", self.admin)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.num_in_stock, 49)
        self.assertEqual(ReturnReceipt.objects.count(), 0)

    def test_native_dashboard_cannot_mark_shipped_or_create_events_without_stock_handling(self):
        order = self.paid().order
        handler = get_class("order.processing", "EventHandler")()
        with self.assertRaises(InvalidOrderStatus):
            handler.handle_order_status_change(order, "Complete")
        with self.assertRaises(InvalidShippingEvent):
            handler.handle_shipping_event(order, service.event_type("Dispatched"), [order.lines.get()], [1])
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.num_in_stock, 50)

    def test_native_cancel_cannot_bypass_physical_quantities_even_without_paypal(self):
        payment = self.paid()
        self.ship(payment.order)
        order_id = payment.order_id
        payment.delete()
        order = get_model("order", "Order").objects.get(pk=order_id)
        handler = get_class("order.processing", "EventHandler")()
        with self.assertRaisesMessage(InvalidOrderStatus, "dispatched physical quantities"):
            handler.handle_order_status_change(order, "Cancelled")
        self.stock.refresh_from_db()
        self.assertEqual((self.stock.num_in_stock, self.stock.num_allocated), (49, 1))

    def test_return_requires_shipment_and_reserves_quantities_across_multiple_requests(self):
        order = self.paid().order
        with self.assertRaises(service.FulfilmentError):
            self.claim(order)
        self.ship(order, quantity=2)
        one = self.claim(order)
        self.claim(order)
        with self.assertRaises(service.FulfilmentError):
            self.claim(order)
        service.decide_return(one.pk, "reject", "Not eligible", self.admin)
        self.assertEqual(service.line_overview(order)[0]["return_available"], 1)

    def test_return_request_replay_cannot_create_an_extra_case(self):
        order = self.paid().order
        self.ship(order)
        key = uuid.uuid4()
        args = (order.pk, key, {order.lines.get().pk: 1}, "Unwanted")
        first = service.request_return(*args)
        second = service.request_return(*args)
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(ReturnRequest.objects.count(), 1)

    def test_goods_cannot_be_received_before_approval_or_above_requested_quantity(self):
        order = self.paid().order
        self.ship(order, quantity=2)
        claim = self.claim(order)
        with self.assertRaises(service.FulfilmentError):
            self.receive(claim)
        self.approve(claim)
        for quantity, good in ((2, 1), (1, 2), (1, -1)):
            with self.subTest(quantity=quantity, good=good), self.assertRaises(service.FulfilmentError):
                self.receive(claim, quantity, good)
        self.assertEqual(ReturnReceipt.objects.count(), 0)

    def test_partial_receipts_restock_only_sellable_goods_and_preserve_inspection_audit(self):
        order = self.paid().order
        self.ship(order, quantity=2)
        claim = self.claim(order, quantity=2)
        self.approve(claim)
        self.receive(claim)
        claim.refresh_from_db()
        self.assertEqual(claim.status, "partially_received")
        self.receive(claim, restock=0)
        claim.refresh_from_db()
        self.stock.refresh_from_db()
        self.assertEqual((claim.status, self.stock.num_in_stock, self.stock.num_allocated), ("received", 49, 0))
        self.assertEqual(ReturnReceiptLine.objects.aggregate(total=Sum("quantity"))["total"], 2)
        self.assertEqual(order.lines.get().shipping_event_quantity(service.event_type("Return received")), 2)

    def test_duplicate_receipt_does_not_double_restock(self):
        order = self.paid().order
        self.ship(order)
        claim = self.claim(order)
        self.approve(claim)
        key = uuid.uuid4()
        one = self.receive(claim, request_id=key)
        two = self.receive(claim, request_id=key)
        self.assertEqual(one.pk, two.pk)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.num_in_stock, 50)
        self.assertEqual(ReturnReceipt.objects.count(), 1)

    def test_refund_value_uses_native_captured_prices_even_after_catalogue_price_changes(self):
        order = self.paid().order
        self.ship(order)
        claim = self.claim(order)
        self.approve(claim)
        self.stock.price = Decimal("999")
        self.stock.save()
        self.receive(claim)
        self.assertEqual(service.return_credit(claim)["limit"], Decimal("21.59"))

    def test_captured_rounding_cents_are_not_refunded_twice_across_return_cases(self):
        order = self.paid().order
        line = order.lines.get()
        line.prices.all().delete()
        line.prices.create(order=order, quantity=1, price_incl_tax=Decimal("21.58"), price_excl_tax=Decimal("19.99"))
        line.prices.create(order=order, quantity=1, price_incl_tax=Decimal("21.60"), price_excl_tax=Decimal("19.99"))
        self.ship(order, quantity=2)
        first, second = self.claim(order), self.claim(order)
        self.approve(first)
        self.approve(second)
        self.receive(first)
        self.receive(second)
        self.assertEqual((service.return_credit(first)["limit"], service.return_credit(second)["limit"]), (Decimal("21.58"), Decimal("21.60")))

    def test_return_refund_is_bound_to_case_receipt_and_existing_paypal_idempotency(self):
        payment = self.paid()
        self.ship(payment.order)
        claim = self.claim(payment.order)
        self.approve(claim)
        with self.assertRaises(GatewayError):
            paypal_service.request_refund(payment.pk, uuid.uuid4(), Decimal("1"), "Before receipt", self.admin, return_request_id=claim.pk)
        self.receive(claim)
        with self.assertRaises(GatewayError):
            paypal_service.request_refund(payment.pk, uuid.uuid4(), Decimal("21.60"), "Over limit", self.admin, return_request_id=claim.pk)
        gateway = Mock()
        gateway.refund.side_effect = lambda refund: self.refund_details(refund)
        key = uuid.uuid4()
        with patch("store.paypal_service.PayPalGateway", return_value=gateway):
            first = paypal_service.request_refund(payment.pk, key, Decimal("21.59"), "Inspected return", self.admin, return_request_id=claim.pk)
            second = paypal_service.request_refund(payment.pk, key, Decimal("21.59"), "Inspected return", self.admin, return_request_id=claim.pk)
        self.assertEqual(first.pk, second.pk)
        gateway.refund.assert_called_once()
        self.assertEqual(first.return_request_id, claim.pk)
        self.assertEqual(service.return_credit(claim)["available"], 0)
        self.assertEqual(payment.order.sources.get().amount_refunded, Decimal("21.59"))

    def test_pending_refund_reserves_rma_credit_and_does_not_trigger_stock_movements(self):
        payment = self.paid()
        self.ship(payment.order)
        claim = self.claim(payment.order)
        self.approve(claim)
        self.receive(claim, restock=0)
        gateway = Mock()
        gateway.refund.side_effect = lambda refund: self.refund_details(refund, "PENDING")
        with patch("store.paypal_service.PayPalGateway", return_value=gateway):
            paypal_service.request_refund(payment.pk, uuid.uuid4(), Decimal("21.59"), "Pending", self.admin, return_request_id=claim.pk)
        self.assertEqual(service.return_credit(claim)["available"], 0)
        self.stock.refresh_from_db()
        self.assertEqual(self.stock.num_in_stock, 49)

    def test_return_refund_form_accepts_the_exact_captured_credit_after_sqlite_aggregation(self):
        payment = self.paid()
        self.ship(payment.order, quantity=2)
        claim = self.claim(payment.order, quantity=2)
        self.approve(claim)
        self.receive(claim)
        self.receive(claim)
        available = service.return_credit(claim)["available"]
        self.assertEqual(str(available), "43.18")
        self.client.force_login(self.admin)
        gateway = Mock()
        gateway.refund.side_effect = lambda refund: self.refund_details(refund)
        with patch("store.paypal_service.PayPalGateway", return_value=gateway):
            response = self.client.post(f"/dashboard/fulfilment/returns/{claim.pk}/", {"action": "refund", "request_id": uuid.uuid4(), "amount": str(available), "reason": "Confirmed return"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(claim.refunds.get().amount, Decimal("43.18"))

    def test_full_refund_after_partial_dispatch_releases_only_unshipped_allocations(self):
        payment = self.paid()
        self.ship(payment.order)
        gateway = Mock()
        gateway.refund.side_effect = lambda refund: self.refund_details(refund)
        with patch("store.paypal_service.PayPalGateway", return_value=gateway):
            paypal_service.request_refund(payment.pk, uuid.uuid4(), payment.order.total_incl_tax, "Full refund", self.admin)
        payment.order.refresh_from_db()
        self.stock.refresh_from_db()
        self.assertEqual((payment.order.status, self.stock.num_in_stock, self.stock.num_allocated), ("Closed", 49, 0))
        self.assertEqual(service.line_overview(payment.order)[0]["cancelled"], 1)

    def test_close_partial_return_releases_unreceived_request_capacity(self):
        order = self.paid().order
        self.ship(order, quantity=2)
        claim = self.claim(order, quantity=2)
        self.approve(claim)
        self.receive(claim)
        service.decide_return(claim.pk, "close", "Customer will keep the other unit", self.admin)
        self.assertEqual(service.line_overview(order)[0]["return_available"], 1)
        self.claim(order)

    def test_customer_owner_hash_and_cross_order_permissions(self):
        order = self.paid().order
        private = self.guest_path(order)
        response = self.client.get(private)
        self.assertContains(response, "Tracking &amp; returns")
        self.assertEqual(response["Referrer-Policy"], "no-referrer")
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(self.client.get(f"/accounts/orders/{order.number}/fulfilment/").status_code, 404)
        self.assertEqual(self.client.get(f"/orders/{order.number}/fulfilment/forged/").status_code, 404)
        user = get_user_model().objects.create_user("different-buyer")
        self.client.force_login(user)
        self.assertEqual(self.client.get(f"/accounts/orders/{order.number}/fulfilment/").status_code, 404)

    def test_guest_can_request_cancel_and_track_own_return_but_cannot_approve(self):
        order = self.paid().order
        self.ship(order)
        path = self.guest_path(order)
        line = order.lines.get()
        response = self.client.post(path, {"action": "request_return", "request_id": uuid.uuid4(), f"qty_{line.pk}": 1, "reason": "Too large"})
        self.assertEqual(response.status_code, 302)
        claim = ReturnRequest.objects.get()
        self.assertEqual(self.client.post(path, {"action": "approve", "return_id": claim.pk}).status_code, 400)
        self.approve(claim)
        self.client.post(path, {"action": "tracking", "return_id": claim.pk, "tracking_number": "RETURN-TRACK"})
        claim.refresh_from_db()
        self.assertEqual(claim.return_tracking_number, "RETURN-TRACK")

    def test_cross_order_return_id_and_csrf_are_rejected(self):
        order = self.paid().order
        self.ship(order)
        claim = self.claim(order)
        another = self.paid().order
        self.assertEqual(self.client.post(self.guest_path(another), {"action": "cancel", "return_id": claim.pk}).status_code, 404)
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post(self.guest_path(order), {"action": "request_return", "request_id": uuid.uuid4(), "reason": "Test"}).status_code, 403)

    def test_shipping_and_receiving_require_separate_staff_permissions(self):
        order = self.paid().order
        path = f"/dashboard/fulfilment/orders/{order.number}/"
        self.assertEqual(self.client.get(path).status_code, 302)
        staff = get_user_model().objects.create_user("shipping-reader", is_staff=True)
        staff.user_permissions.add(Permission.objects.get(codename="view_fulfilmentshipment", content_type__app_label="store"))
        self.client.force_login(staff)
        self.assertEqual(self.client.get(path).status_code, 200)
        self.assertEqual(self.client.post(path, {"request_id": uuid.uuid4()}).status_code, 403)

    def test_admin_pages_packing_slip_and_customer_links_render(self):
        order = self.paid().order
        parcel = self.ship(order)
        claim = self.claim(order)
        self.client.force_login(self.admin)
        for path, text in (("/dashboard/fulfilment/", "Fulfilment"), (f"/dashboard/fulfilment/orders/{order.number}/", "Pick and dispatch"), (f"/dashboard/fulfilment/shipments/{parcel.pk}/", "Tracking history"), (f"/dashboard/fulfilment/shipments/{parcel.pk}/packing-slip/", "Packing slip"), (f"/dashboard/fulfilment/returns/{claim.pk}/", "Receive and inspect"), (f"/dashboard/orders/{order.number}/", "Parcels, tracking")):
            with self.subTest(path=path):
                self.assertContains(self.client.get(path), text)

    def test_reading_customer_page_does_not_create_events_or_change_inventory(self):
        order = self.paid().order
        kinds = get_model("order", "ShippingEventType").objects.count()
        self.client.get(self.guest_path(order))
        self.assertEqual(get_model("order", "ShippingEventType").objects.count(), kinds)
        self.stock.refresh_from_db()
        self.assertEqual((self.stock.num_in_stock, self.stock.num_allocated), (50, 2))

    def test_optional_easypost_mismatch_old_updates_and_missing_key_are_safe(self):
        order = self.paid().order
        parcel = self.ship(order, easypost_tracker_id="trk_fixture")
        with self.assertRaises(service.FulfilmentError):
            sync_tracking(parcel.pk)
        data = {"id": "trk_fixture", "tracking_code": parcel.tracking_number, "carrier": "UPS", "status": "in_transit", "updated_at": timezone.now().isoformat()}
        adapter = Mock()
        adapter.retrieve.return_value = data
        with patch("store.fulfilment_tracking.EasyPostTracking", return_value=adapter):
            sync_tracking(parcel.pk)
            sync_tracking(parcel.pk)
            self.assertEqual(parcel.updates.count(), 2)
            data["tracking_code"] = "ANOTHER-PARCEL"
            with self.assertRaises(service.FulfilmentError):
                sync_tracking(parcel.pk)
        parcel.refresh_from_db()
        self.assertEqual(parcel.status, "in_transit")


class TrackingContractTests(SimpleTestCase):
    @override_settings(EASYPOST_API_KEY="offline-test-key")
    def test_official_sdk_tracker_retrieve_and_object_serialization_are_reused(self):
        gateway = EasyPostTracking()
        original = convert_to_easypost_object({"object": "Tracker", "id": "trk_fixture", "status": "delivered", "tracking_code": "TEST"})
        gateway.client.tracker.retrieve = Mock(return_value=original)
        result = gateway.retrieve("trk_fixture")
        self.assertEqual(result["status"], "delivered")
        gateway.client.tracker.retrieve.assert_called_once_with("trk_fixture")

    def test_tracking_links_use_only_fixed_carrier_hosts_and_escape_tracking_input(self):
        link = carrier_url("ups", 'TEST"><script>alert(1)</script>')
        self.assertTrue(link.startswith("https://www.ups.com/track?"))
        self.assertNotIn("<script>", link)
        self.assertEqual(carrier_url("other", "https://attacker.example"), "")
