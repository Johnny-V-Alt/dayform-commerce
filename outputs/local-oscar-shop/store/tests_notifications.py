from copy import deepcopy
from datetime import timedelta
from decimal import Decimal
from tempfile import TemporaryDirectory
from unittest.mock import patch
import uuid

from bs4 import BeautifulSoup
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.exceptions import ImproperlyConfigured
from django.core.mail import EmailMultiAlternatives, send_mail
from django.core.mail.backends.base import BaseEmailBackend
from django.db import transaction
from django.test import Client, override_settings
from django.utils import timezone
from oscar.apps.order.utils import OrderDispatcher as NativeOrderDispatcher
from oscar.core.loading import get_class, get_model
from post_office.backends import EmailBackend as NativeQueueBackend
from post_office.mail import send_queued
from post_office.models import Email, STATUS

from store import notifications, paypal_service, fulfilment_service
from store import tests_paypal as payment_fixtures, tests_fulfilment as parcel_fixtures
from store.email_backend import QueuedEmailBackend, ConfiguredSMTPBackend
from store.email_worker import delivery_lock, run_once
from store.models import OrderNotification, PayPalRefund
from store.tests import IsolatedStoreTestCase


class RecordingBackend(BaseEmailBackend):
    messages = []
    fail = False

    def send_messages(self, messages):
        if self.fail:
            raise OSError("Test SMTP unavailable")
        self.messages.extend(message.message().as_bytes() for message in messages)
        return len(messages)


@override_settings(**payment_fixtures.SANDBOX)
class NotificationTests(IsolatedStoreTestCase):
    address = payment_fixtures.PayPalTests.address
    start = payment_fixtures.PayPalTests.start
    review = payment_fixtures.PayPalTests.review
    pending = payment_fixtures.PayPalTests.pending
    started = payment_fixtures.PayPalTests.started
    details = payment_fixtures.PayPalTests.details
    paid = payment_fixtures.PayPalTests.paid
    refund_details = payment_fixtures.PayPalTests.refund_details
    ship = parcel_fixtures.FulfilmentTests.ship
    claim = parcel_fixtures.FulfilmentTests.claim
    approve = parcel_fixtures.FulfilmentTests.approve
    receive = parcel_fixtures.FulfilmentTests.receive

    @classmethod
    def setUpTestData(cls):
        payment_fixtures.PayPalTests.setUpTestData.__func__(cls)

    def setUp(self):
        temporary = TemporaryDirectory(prefix="dayform-email-tests-")
        self.addCleanup(temporary.cleanup)
        config = deepcopy(settings.POST_OFFICE)
        config["BACKENDS"] = {"local": "store.tests_notifications.RecordingBackend"}
        override = override_settings(DATA_DIR=temporary.name, POST_OFFICE=config, STOREFRONT_EMAIL_MODE="local", EMAIL_BACKEND="store.email_backend.QueuedEmailBackend")
        override.enable()
        self.addCleanup(override.disable)
        RecordingBackend.messages, RecordingBackend.fail = [], False

    def rendered(self, payment=None):
        payment = payment or self.pending()
        notice = payment.order.email_notifications.get(code="ORDER_PLACED")
        self.assertTrue(notifications.render_one(notice.pk))
        notice.refresh_from_db()
        return notice

    def test_native_checkout_dispatcher_is_extended_and_demo_checkout_enqueues_confirmation(self):
        response = self.review()
        token = BeautifulSoup(response.content, "html.parser").select_one('[name="quote_token"]')["value"]
        self.client.post("/checkout/preview/", {"action": "place_order", "payment_method": "demo", "quote_token": token})
        order = get_model("order", "Order").objects.latest("id")
        self.assertEqual(order.email_notifications.get().code, "ORDER_PLACED")
        self.assertTrue(issubclass(get_class("order.utils", "OrderDispatcher"), NativeOrderDispatcher))
        self.assertEqual(len(RecordingBackend.messages), 0)

    def test_unpaid_order_only_has_confirmation_and_never_a_payment_receipt(self):
        notice = self.rendered()
        self.assertEqual(OrderNotification.objects.count(), 1)
        self.assertIn("Payment has not been confirmed", notice.email.message)
        self.assertIn("[LOCAL TEST]", notice.email.subject)
        self.assertIn("/fulfilment/", notice.email.html_message)

    def test_confirmed_capture_notifies_once_and_uses_captured_amount(self):
        payment = self.paid()
        paypal_service.apply_order_result(payment.pk, self.details(payment))
        notice = payment.order.email_notifications.get(code="PAYMENT_RECEIVED")
        self.assertEqual(notice.payload["amount"], "79.90")
        self.assertEqual(payment.order.email_notifications.count(), 2)

    def test_partial_parcel_notification_contains_only_that_parcels_quantity(self):
        order = self.paid().order
        key = uuid.uuid4()
        parcel = self.ship(order, request_id=key, tracking="PARTIAL")
        self.ship(order, request_id=key, tracking="PARTIAL")
        notice = OrderNotification.objects.get(event_key=f"parcel:{parcel.pk}:dispatched")
        self.assertEqual(notice.payload["parcel_items"][0]["quantity"], 1)
        self.assertEqual(notice.payload["order_status"], "Partially shipped")
        notifications.render_one(notice.pk)
        self.assertEqual(Email.objects.count(), 1)

    def test_return_request_approval_receipt_and_rejection_are_distinct_events(self):
        order = self.paid().order
        self.ship(order, quantity=2)
        claim = self.claim(order)
        self.approve(claim)
        receipt = self.receive(claim, quantity=1, restock=0)
        self.assertEqual(OrderNotification.objects.get(event_key=f"receipt:{receipt.pk}:received").payload["received_items"][0]["restocked"], 0)
        other = self.claim(order)
        fulfilment_service.decide_return(other.pk, "reject", "Outside our agreed policy", self.admin)
        self.assertTrue(OrderNotification.objects.filter(code="RETURN_APPROVED").exists())
        self.assertEqual(OrderNotification.objects.get(code="RETURN_REJECTED").payload["instructions"], "Outside our agreed policy")

    def test_pending_refund_does_not_notify_until_remote_result_is_confirmed(self):
        payment = self.paid()
        refund = PayPalRefund.objects.create(payment=payment, amount=Decimal("10.00"))
        paypal_service.apply_refund_result(refund.pk, self.refund_details(refund, "PENDING"))
        self.assertFalse(OrderNotification.objects.filter(code="REFUND_COMPLETED").exists())
        paypal_service.apply_refund_result(refund.pk, self.refund_details(refund))
        paypal_service.apply_refund_result(refund.pk, self.refund_details(refund))
        self.assertEqual(OrderNotification.objects.get(code="REFUND_COMPLETED").payload["amount"], "10.00")

    def test_rollback_removes_notification_and_physical_stock_movement_together(self):
        order = self.paid().order
        count = OrderNotification.objects.count()
        with self.assertRaises(RuntimeError):
            with transaction.atomic():
                self.ship(order)
                raise RuntimeError("Rollback business action")
        self.assertEqual(OrderNotification.objects.count(), count)
        self.stock.refresh_from_db()
        self.assertEqual((self.stock.num_in_stock, self.stock.num_allocated), (50, 2))

    def test_original_oscar_renderer_and_original_post_office_backend_are_called(self):
        native = NativeQueueBackend.send_messages
        original = NativeOrderDispatcher.dispatch_order_messages
        with patch.object(NativeQueueBackend, "send_messages", autospec=True, side_effect=native) as queue, patch.object(NativeOrderDispatcher, "dispatch_order_messages", autospec=True, side_effect=original) as dispatch:
            notice = self.rendered()
            queue.assert_called_once()
            dispatch.assert_called_once()
        self.assertEqual(notice.order.communication_events.count(), 1)

    def test_database_email_template_override_is_respected(self):
        payment = self.pending()
        get_model("communication", "CommunicationEventType").objects.create(code="ORDER_PLACED", name="Custom", email_subject_template="Custom order {{ order.number }}", email_body_template="Custom content", email_body_html_template="<p>Custom</p>")
        notice = self.rendered(payment)
        self.assertEqual(notice.email.message, "Custom content")
        self.assertTrue(notice.email.subject.startswith("Custom order"))

    def test_render_failure_is_logged_and_retry_creates_one_queue_row(self):
        payment = self.pending()
        kind = get_model("communication", "CommunicationEventType").objects.create(code="ORDER_PLACED", name="Broken", email_subject_template="{% invalidtag %}")
        notice = payment.order.email_notifications.get()
        self.assertFalse(notifications.render_one(notice.pk))
        notice.refresh_from_db()
        self.assertEqual((notice.state, notice.attempts, Email.objects.count()), ("error", 1, 0))
        kind.email_subject_template = None
        kind.save()
        OrderNotification.objects.filter(pk=notice.pk).update(next_attempt_at=None)
        self.assertEqual(notifications.queue_pending(), 1)
        self.assertFalse(notifications.render_one(notice.pk))
        self.assertEqual(Email.objects.count(), 1)

    def test_missing_customer_email_is_skipped_without_affecting_the_order(self):
        order = self.pending().order
        order.guest_email = ""
        notice = notifications.enqueue(order, "RETURN_REQUESTED", "missing-recipient")
        self.assertEqual(notice.state, "skipped")
        self.assertFalse(notifications.render_one(notice.pk))
        self.assertEqual(order.status, "Awaiting payment")

    def test_recipient_and_test_transport_are_frozen_before_configuration_changes(self):
        payment = self.pending()
        notice = payment.order.email_notifications.get()
        original_recipient = notice.recipient
        payment.order.guest_email = "changed@example.test"
        payment.order.save()
        with override_settings(STOREFRONT_EMAIL_MODE="smtp"):
            notifications.render_one(notice.pk)
        notice.refresh_from_db()
        self.assertEqual((notice.email.to, notice.email.backend_alias), ([original_recipient], "local"))

    def test_registered_customer_email_changes_do_not_redirect_an_existing_notice(self):
        payment = self.pending()
        notice = payment.order.email_notifications.get()
        customer = get_user_model().objects.create_user(username="changed-owner", email="new@example.test")
        payment.order.user = customer
        payment.order.save()
        notifications.render_one(notice.pk)
        notice.refresh_from_db()
        self.assertEqual(notice.email.to, [notice.recipient])
        self.assertNotEqual(notice.email.to, [customer.email])

    def test_smtp_failure_uses_original_retry_schedule_and_keeps_one_message_id(self):
        notice = self.rendered()
        message_id = notice.email.message_id
        RecordingBackend.fail = True
        self.assertEqual(send_queued(processes=1), (0, 0, 1))
        notice.email.refresh_from_db()
        self.assertEqual((notice.email.status, notice.email.number_of_retries), (STATUS.requeued, 1))
        self.assertGreater(notice.email.scheduled_time, timezone.now())
        RecordingBackend.fail = False
        Email.objects.filter(pk=notice.email_id).update(scheduled_time=None)
        self.assertEqual(send_queued(processes=1), (1, 0, 0))
        notice.email.refresh_from_db()
        self.assertEqual((notice.email.message_id, notice.email.status), (message_id, STATUS.sent))
        self.assertEqual(notice.email.logs.count(), 2)
        self.assertEqual(send_queued(processes=1), (0, 0, 0))
        self.assertEqual(len(RecordingBackend.messages), 1)

    def test_manual_retry_only_requeues_failed_records_and_cannot_resend_success(self):
        notice = self.rendered()
        self.client.force_login(self.admin)
        path = f"/dashboard/notifications/{notice.pk}/"
        Email.objects.filter(pk=notice.email_id).update(status=STATUS.failed)
        self.assertEqual(self.client.post(path, {"action": "retry"}).status_code, 302)
        self.assertEqual(send_queued(processes=1), (1, 0, 0))
        self.client.post(path, {"action": "retry"})
        self.assertEqual(send_queued(processes=1), (0, 0, 0))
        self.assertEqual(Email.objects.count(), 1)

    def test_native_retry_limit_stops_automatic_delivery_and_retains_error_log(self):
        notice = self.rendered()
        config = deepcopy(settings.POST_OFFICE)
        config["MAX_RETRIES"] = 1
        RecordingBackend.fail = True
        with override_settings(POST_OFFICE=config):
            self.assertEqual(send_queued(processes=1), (0, 0, 1))
            Email.objects.filter(pk=notice.email_id).update(scheduled_time=None)
            self.assertEqual(send_queued(processes=1), (0, 1, 0))
            self.assertEqual(send_queued(processes=1), (0, 0, 0))
        notice.email.refresh_from_db()
        self.assertEqual((notice.email.status, notice.email.logs.count()), (STATUS.failed, 2))

    def test_cleaning_up_native_email_logs_does_not_recreate_a_sent_notification(self):
        notice = self.rendered()
        notice.email.delete()
        notice.refresh_from_db()
        self.assertFalse(notifications.render_one(notice.pk))
        self.assertEqual(notice.delivery_status, "Archived queue record")

    def test_customer_content_is_escaped_and_never_interpreted_as_a_second_template(self):
        order = self.paid().order
        self.ship(order)
        reason = '<script>alert(1)</script> {{ missing }} {% include "oscar/communication/emails/base.txt" %}'
        claim = fulfilment_service.request_return(order.pk, uuid.uuid4(), {order.lines.get().pk: 1}, reason)
        notice = OrderNotification.objects.get(event_key=f"return:{claim.pk}:requested")
        notifications.render_one(notice.pk)
        notice.refresh_from_db()
        self.assertIn("{{ missing }}", notice.email.message)
        self.assertIn("{% include", notice.email.message)
        self.assertIn("&lt;script&gt;", notice.email.html_message)
        self.assertNotIn("<script>", notice.email.html_message)

    def test_standard_django_mail_and_attachments_reuse_the_native_queue(self):
        message = EmailMultiAlternatives("Account {{ literal }}", "Body {{ literal }}", "demo@example.test", ["account@example.test"])
        message.attach_alternative("<p>Body {{ literal }}</p>", "text/html")
        message.attach("sample.txt", "Attachment", "text/plain")
        QueuedEmailBackend().send_messages([message])
        email = Email.objects.get()
        self.assertEqual((email.subject, email.message, email.backend_alias), ("Account {{ literal }}", "Body {{ literal }}", "local"))
        self.assertEqual(email.attachments.count(), 1)
        self.assertEqual(len(RecordingBackend.messages), 0)

    def test_dashboard_requires_staff_permissions_and_csrf_for_retry(self):
        notice = self.rendered()
        path = f"/dashboard/notifications/{notice.pk}/"
        self.assertEqual(self.client.get(path).status_code, 302)
        staff = get_user_model().objects.create_user(username="email-reader", is_staff=True)
        self.client.force_login(staff)
        self.assertEqual(self.client.get(path).status_code, 403)
        staff.user_permissions.add(Permission.objects.get(codename="view_ordernotification", content_type__app_label="store"))
        self.client.force_login(staff)
        self.assertContains(self.client.get(path), "Delivery history")
        self.assertEqual(self.client.post(path, {"action": "retry"}).status_code, 403)
        csrf = Client(enforce_csrf_checks=True)
        csrf.force_login(self.admin)
        self.assertEqual(csrf.post(path, {"action": "retry"}).status_code, 403)

    def test_two_overlapping_workers_cannot_enter_the_same_delivery_lock(self):
        with delivery_lock() as first:
            self.assertTrue(first)
            with delivery_lock() as second:
                self.assertFalse(second)
            with patch("store.email_worker.queue_pending") as queue:
                self.assertTrue(run_once()["busy"])
                queue.assert_not_called()
        with delivery_lock() as later:
            self.assertTrue(later)

    def test_external_smtp_requires_explicit_valid_configuration(self):
        with self.assertRaises(ImproperlyConfigured):
            ConfiguredSMTPBackend()
        with override_settings(STOREFRONT_EMAIL_MODE="smtp", STOREFRONT_EMAIL_BASE_URL="https://store.example.com", DEFAULT_FROM_EMAIL="Shop <orders@example.com>", EMAIL_HOST="smtp.example.com", EMAIL_HOST_USER="user", EMAIL_HOST_PASSWORD="not-a-real-secret", EMAIL_USE_TLS=True, EMAIL_USE_SSL=True):
            with self.assertRaises(ImproperlyConfigured):
                ConfiguredSMTPBackend()
