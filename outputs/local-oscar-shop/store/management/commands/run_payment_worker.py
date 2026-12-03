"""Development worker: recover payments/refunds and expire unpaid orders.

Production should run this as a supervised service with PostgreSQL, alongside
the public HTTPS webhook. This command does not depend on a browser session.
"""
import time
from django.core.management.base import BaseCommand
from django.db import close_old_connections, OperationalError
from django.utils import timezone
from store.models import PayPalPayment, PayPalRefund
from store import paypal_service as service
from store.paypal_gateway import GatewayError, PayPalGateway


def sync_once():
    checked, deferred = 0, 0
    for payment in PayPalPayment.objects.filter(status__in=service.UNPAID).order_by("created_at")[:100]:
        try:
            if payment.provider_order_id:
                details = PayPalGateway(payment.environment).get_order(payment.provider_order_id)
                payment = service.apply_order_result(payment.pk, details)
                if payment.status in service.UNPAID and details.get("status") == "APPROVED" and payment.expires_at > timezone.now():
                    service.capture(payment.pk)
            if payment.status in service.UNPAID and payment.expires_at <= timezone.now():
                service.close_unpaid(payment.pk, expired=True)
            checked += 1
        except (GatewayError, OperationalError):
            deferred += 1
    for refund in PayPalRefund.objects.select_related("payment").filter(status__in={"pending", "unknown", "requested"}).order_by("created_at")[:100]:
        try:
            if refund.provider_refund_id:
                data = PayPalGateway(refund.payment.environment).get_refund(refund.provider_refund_id)
                service.apply_refund_result(refund.pk, data)
            else:
                service.request_refund(refund.payment_id, refund.pk, refund.amount, refund.reason, refund.requested_by)
            checked += 1
        except (GatewayError, OperationalError):
            deferred += 1
    return checked, deferred


class Command(BaseCommand):
    help = "Poll authoritative PayPal state and expire unpaid orders (local recovery worker)."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")
        parser.add_argument("--interval", type=int, default=30)

    def handle(self, *args, **options):
        interval = max(10, options["interval"])
        try:
            while True:
                close_old_connections()
                checked, deferred = sync_once()
                from store.operations import heartbeat
                heartbeat("paypal", deferred == 0)
                if checked or deferred or options["once"]:
                    self.stdout.write(f"PayPal recovery: checked={checked}, deferred={deferred}")
                    self.stdout.flush()
                if options["once"]:
                    return
                time.sleep(interval)
        except KeyboardInterrupt:
            self.stdout.write("PayPal recovery worker stopped.")
