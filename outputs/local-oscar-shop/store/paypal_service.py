"""PayPal/Oscar coordination. Network calls occur outside row transactions.

Stable request UUIDs handle ambiguous API timeouts. Database locks, unique
provider IDs and terminal-state checks handle replayed browser/webhook calls.
"""
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from oscar.apps.order.processing import EventHandler
from oscar.core.loading import get_model

from store.models import PayPalPayment, PayPalRefund, PayPalWebhook
from store.paypal_gateway import GatewayError, PayPalGateway, provider_invoice, validate_amount

SETTLED = {"paid", "partially_refunded", "refunded", "review"}
UNPAID = {"created", "creating", "approval_required", "capturing", "pending"}
RESERVED_REFUNDS = {"requested", "unknown", "pending", "completed", "review"}


def locked_payment(pk):
    payment = PayPalPayment.objects.select_for_update().get(pk=pk)
    payment.order = get_model("order", "Order").objects.select_for_update().get(pk=payment.order_id)
    return payment


def release_stock(payment):
    if not payment.stock_released:
        EventHandler().cancel_stock_allocations(payment.order)
        payment.stock_released = True


def cancel_order(payment):
    order = payment.order
    if order.status in {"Awaiting payment", "Payment review", "Pending", "Being processed"} and not order.shipping_events.exists():
        release_stock(payment)
        order.set_status("Cancelled")
        order.save()


def fail_safely(pk, message):
    PayPalPayment.objects.filter(pk=pk).update(last_error=message[:250], updated_at=timezone.now())


def claim_operation(payment, status):
    if payment.operation_started_at and payment.operation_started_at > timezone.now() - timedelta(minutes=2):
        raise GatewayError("A PayPal request is already running. Wait and check the payment status.")
    payment.status = status
    payment.operation_started_at = timezone.now()
    payment.last_error = ""
    payment.save()


def initiate(pk):
    with transaction.atomic():
        payment = locked_payment(pk)
        if payment.status in SETTLED or payment.status in {"cancelled", "expired", "failed"}:
            return payment
        if payment.provider_order_id:
            return payment
        if payment.created_at < timezone.now() - timedelta(hours=5):
            raise GatewayError("The create request is too old to retry safely. Contact the store owner.")
        if payment.expires_at <= timezone.now():
            raise GatewayError("This payment has expired. Cancel it and start a new checkout.")
        claim_operation(payment, "creating")
    try:
        result = PayPalGateway(payment.environment).create(payment)
        provider_id = result.get("id")
        links = [link.get("href", "") for link in result.get("links", []) if link.get("rel") in {"payer-action", "approve"}]
        url = links[0] if links else ""
        parsed = urlsplit(url)
        expected = "www.sandbox.paypal.com" if payment.environment == "sandbox" else "www.paypal.com"
        if not provider_id or not url or parsed.scheme != "https" or parsed.hostname != expected or parsed.username or parsed.password or parsed.port not in (None, 443):
            raise GatewayError("PayPal returned an invalid approval link. Contact the store owner.")
        with transaction.atomic():
            payment = locked_payment(pk)
            payment.provider_order_id = provider_id
            payment.approval_url = url
            payment.status = "approval_required"
            payment.operation_started_at = None
            payment.save()
        return payment
    except GatewayError as exc:
        fail_safely(pk, str(exc))
        # Keep creating and its lease: a timeout does not prove create failed.
        raise


def checked_capture(payment, data):
    try:
        units = data["purchase_units"]
        if data["id"] != payment.provider_order_id or len(units) != 1:
            raise ValueError()
        unit = units[0]
        amount = unit["amount"]
        if unit.get("custom_id") != str(payment.pk) or unit.get("invoice_id") != provider_invoice(payment):
            raise ValueError()
        if amount["currency_code"] != payment.order.currency or Decimal(amount["value"]) != payment.order.total_incl_tax:
            raise ValueError()
        if settings.PAYPAL_MERCHANT_ID and unit.get("payee", {}).get("merchant_id") != settings.PAYPAL_MERCHANT_ID:
            raise ValueError()
        captures = unit.get("payments", {}).get("captures", [])
        if not captures:
            return None
        if len(captures) != 1:
            raise ValueError()
        capture = captures[0]
        amount = capture["amount"]
        if not capture.get("id") or (payment.capture_id and capture["id"] != payment.capture_id):
            raise ValueError()
        if amount["currency_code"] != payment.order.currency or Decimal(amount["value"]) != payment.order.total_incl_tax:
            raise ValueError()
        return capture
    except (KeyError, TypeError, ValueError, InvalidOperation):
        raise GatewayError("PayPal amount, currency, merchant or order reference does not match. Manual review is required.")


def payment_event(order, name, amount, reference, include_lines=True):
    event_type, _ = get_model("order", "PaymentEventType").objects.get_or_create(name=name)
    lines = list(order.lines.all()) if include_lines else []
    EventHandler().create_payment_event(order, event_type, amount, lines, [line.quantity for line in lines], reference=reference)


def apply_order_result(pk, data):
    with transaction.atomic():
        payment = locked_payment(pk)
        capture = checked_capture(payment, data)
        if not capture:
            return payment
        status = capture.get("status")
        if status == "COMPLETED":
            if payment.paid_at:
                return payment
            payment.capture_id = capture["id"]
            source_type, _ = get_model("payment", "SourceType").objects.get_or_create(name=f"PayPal ({payment.environment})")
            source = get_model("payment", "Source").objects.create(order=payment.order, source_type=source_type, currency=payment.order.currency, reference=payment.capture_id, amount_allocated=payment.order.total_incl_tax)
            source.debit(payment.order.total_incl_tax, reference=payment.capture_id, status="COMPLETED")
            payment_event(payment.order, "Paid", payment.order.total_incl_tax, payment.capture_id)
            payment.paid_at = timezone.now()
            if payment.stock_released or payment.order.status != "Awaiting payment":
                # A late capture after cancellation is money received, but not
                # permission to ship goods whose allocation has been released.
                payment.status = "review"
                payment.last_error = "Payment received after cancellation or an unexpected order change. Review/refund before fulfilment."
                payment.order.status = "Payment review"
                payment.order.save()
            else:
                payment.status = "paid"
                payment.order.set_status("Pending")
                payment.order.save()
                payment.last_error = ""
        elif not payment.paid_at and payment.status not in {"cancelled", "expired", "failed"}:
            if status == "PENDING":
                payment.capture_id = capture["id"]
                payment.status = "pending"
                payment.last_error = "PayPal is reviewing this payment. Do not place another order or dispatch it yet."
            elif status in {"DECLINED", "DENIED", "FAILED"}:
                payment.status = "failed"
                payment.last_error = "PayPal declined this payment. No successful payment was confirmed."
                cancel_order(payment)
        payment.operation_started_at = None
        payment.save()
        if payment.paid_at:
            from store.notifications import enqueue
            enqueue(payment.order, "PAYMENT_RECEIVED", f"payment:{payment.pk}:received", amount=str(payment.order.total_incl_tax), review=payment.status == "review")
        return payment


def capture(pk):
    with transaction.atomic():
        payment = locked_payment(pk)
        if payment.status in SETTLED:
            return payment
        if payment.status in {"cancelled", "expired", "failed"}:
            raise GatewayError("This order is closed. Start a new checkout.")
        if not payment.provider_order_id:
            raise GatewayError("Start PayPal approval first.")
        if payment.expires_at <= timezone.now() and payment.status == "approval_required":
            raise GatewayError("The payment window expired. Check its status before starting a new order.")
        if payment.status == "pending":
            return payment
        claim_operation(payment, "capturing")
    gateway = PayPalGateway(payment.environment)
    try:
        # Recover completed captures before retrying an ambiguous request.
        details = gateway.get_order(payment.provider_order_id)
        found = checked_capture(payment, details)
        if found:
            return apply_order_result(pk, details)
        if details.get("status") != "APPROVED":
            PayPalPayment.objects.filter(pk=pk, status="capturing").update(status="approval_required", operation_started_at=None)
            raise GatewayError("Approve this order on PayPal before confirming payment.")
        if payment.operation_started_at and payment.created_at < timezone.now() - timedelta(hours=5):
            raise GatewayError("This capture request is too old to retry safely. Check payment status or contact the store owner.")
        result = gateway.capture(payment)
        # GET is the canonical representation: capture responses can be minimal.
        return apply_order_result(pk, gateway.get_order(payment.provider_order_id))
    except GatewayError as exc:
        fail_safely(pk, str(exc))
        raise


def reconcile(pk):
    payment = PayPalPayment.objects.select_related("order").get(pk=pk)
    if not payment.provider_order_id:
        return payment
    details = PayPalGateway(payment.environment).get_order(payment.provider_order_id)
    result = apply_order_result(pk, details)
    if not result.paid_at and not checked_capture(result, details):
        with transaction.atomic():
            result = locked_payment(pk)
            if result.status == "capturing" and (not result.operation_started_at or result.operation_started_at < timezone.now() - timedelta(minutes=2)):
                result.status = "approval_required"
                result.operation_started_at = None
                result.save()
    return result


def close_unpaid(pk, expired=False):
    payment = PayPalPayment.objects.select_related("order").get(pk=pk)
    # Query first: never release stock merely because the browser cancelled.
    if payment.provider_order_id:
        reconcile(pk)
    with transaction.atomic():
        payment = locked_payment(pk)
        if payment.status in {"cancelled", "expired", "failed"}:
            return payment
        if payment.paid_at or payment.status in {"pending", "capturing"}:
            raise GatewayError("Payment may already be processing. Check its status; cancellation cannot release its stock yet.")
        if payment.status == "creating" and payment.operation_started_at and payment.operation_started_at > timezone.now() - timedelta(minutes=2):
            raise GatewayError("A PayPal request is still running. Wait before cancelling.")
        payment.status = "expired" if expired else "cancelled"
        cancel_order(payment)
        payment.operation_started_at = None
        payment.save()
        return payment


def request_refund(pk, request_id, amount, reason, user, return_request_id=None):
    amount = Decimal(amount)
    with transaction.atomic():
        payment = locked_payment(pk)
        validate_amount(amount, payment.order.currency)
        existing = PayPalRefund.objects.filter(pk=request_id).first()
        if existing:
            if existing.payment_id != payment.pk or existing.amount != amount or (return_request_id and str(existing.return_request_id) != str(return_request_id)):
                raise GatewayError("This refund request ID belongs to a different request.")
            if existing.status in {"completed", "failed", "pending", "review"}:
                return existing
            if existing.created_at > timezone.now() - timedelta(minutes=2):
                raise GatewayError("This refund request is still running. Wait and check its status.")
            refund = existing
        else:
            if not payment.paid_at or not payment.capture_id:
                raise GatewayError("Only confirmed captures can be refunded.")
            reserved = (payment.refunds.filter(status__in=RESERVED_REFUNDS).aggregate(value=Sum("amount"))["value"] or Decimal("0")).quantize(Decimal("0.01"))
            if not amount.is_finite() or amount <= 0 or amount != amount.quantize(Decimal("0.01")) or amount > payment.order.total_incl_tax - reserved:
                raise GatewayError("Refund amount exceeds the available balance or is invalid.")
            if return_request_id:
                from store.models import ReturnRequest
                from store.fulfilment_service import return_credit
                claim = ReturnRequest.objects.select_for_update().filter(pk=return_request_id, order=payment.order).first()
                if not claim or claim.status not in {"partially_received", "received", "closed"} or amount > return_credit(claim)["available"]:
                    raise GatewayError("Return refund exceeds the inspected goods value, or goods have not been received.")
            refund = PayPalRefund.objects.create(pk=request_id, payment=payment, amount=amount, reason=reason, requested_by=user, return_request_id=return_request_id)
        if refund.created_at < timezone.now() - timedelta(days=30):
            raise GatewayError("This refund request is too old to retry safely. Reconcile it with PayPal first.")
    try:
        gateway = PayPalGateway(payment.environment)
        result = gateway.get_refund(refund.provider_refund_id) if refund.provider_refund_id else gateway.refund(refund)
        return apply_refund_result(refund.pk, result)
    except GatewayError as exc:
        PayPalRefund.objects.filter(pk=refund.pk).exclude(status="completed").update(status="unknown", last_error=str(exc)[:250])
        raise


def apply_refund_result(pk, data):
    with transaction.atomic():
        reference = PayPalRefund.objects.get(pk=pk)
        payment = locked_payment(reference.payment_id)
        refund = PayPalRefund.objects.select_for_update().get(pk=pk)
        if refund.status == "completed":
            return refund
        try:
            value = data["amount"]
            if not data.get("id") or value["currency_code"] != payment.order.currency or Decimal(value["value"]) != refund.amount:
                raise ValueError()
            if refund.provider_refund_id and refund.provider_refund_id != data["id"]:
                raise ValueError()
            # The local refund is created with this invoice ID. This also binds
            # webhook-refetched refunds to the correct local request.
            if data.get("invoice_id") != str(refund.pk):
                raise ValueError()
        except (KeyError, TypeError, ValueError, InvalidOperation):
            raise GatewayError("PayPal refund details do not match this request. Manual review is required.")
        refund.provider_refund_id = data["id"]
        status = data.get("status")
        if status == "COMPLETED":
            source = payment.order.sources.select_for_update().get(reference=payment.capture_id)
            if source.amount_refunded + refund.amount > source.amount_debited:
                raise GatewayError("Refund would exceed the captured amount.")
            source.refund(refund.amount, reference=refund.provider_refund_id, status="COMPLETED")
            payment_event(payment.order, "Refunded", refund.amount, refund.provider_refund_id, include_lines=False)
            refund.status = "completed"
            refund.last_error = ""
            payment.status = "refunded" if source.amount_refunded == source.amount_debited else ("review" if payment.stock_released or payment.order.status == "Payment review" else "partially_refunded")
            if payment.status == "refunded":
                from store.fulfilment_service import close_remaining_after_refund
                if not close_remaining_after_refund(payment):
                    cancel_order(payment)
            payment.save()
        elif status in {"FAILED", "CANCELLED"}:
            refund.status = "failed"
            refund.last_error = "PayPal did not complete this refund."
        elif status == "PENDING":
            refund.status = "pending"
        else:
            refund.status = "review"
            refund.last_error = "Unknown PayPal refund status; reconcile before creating another refund."
        refund.save()
        if refund.status == "completed":
            from store.notifications import enqueue
            enqueue(payment.order, "REFUND_COMPLETED", f"refund:{refund.pk}:completed", amount=str(refund.amount), refund_reference=refund.provider_refund_id)
        return refund


def handle_webhook(event):
    event_id, kind = event.get("id"), event.get("event_type")
    resource = event.get("resource", {})
    if not isinstance(event_id, str) or not event_id or len(event_id) > 100 or not isinstance(kind, str) or len(kind) > 100 or not isinstance(resource, dict):
        raise GatewayError("Invalid PayPal event.")
    record, _ = PayPalWebhook.objects.get_or_create(event_id=event_id, defaults={"event_type": kind, "resource_id": str(resource.get("id", ""))[:100]})
    if record.processed_at:
        return "duplicate"
    outcome = "ignored"
    provider_order = resource.get("supplementary_data", {}).get("related_ids", {}).get("order_id")
    if kind == "CHECKOUT.ORDER.APPROVED":
        provider_order = resource.get("id")
    payment = PayPalPayment.objects.filter(provider_order_id=provider_order).first() if provider_order else None
    if not payment and resource.get("id"):
        payment = PayPalPayment.objects.filter(capture_id=resource["id"]).first()
    if payment and kind == "CHECKOUT.ORDER.APPROVED":
        if payment.status not in SETTLED | {"cancelled", "expired", "failed"}:
            capture(payment.pk)
        outcome = "approval checked"
    elif payment and kind in {"PAYMENT.CAPTURE.COMPLETED", "PAYMENT.CAPTURE.PENDING", "PAYMENT.CAPTURE.DENIED", "PAYMENT.CAPTURE.REVERSED"}:
        result = reconcile(payment.pk)
        if kind == "PAYMENT.CAPTURE.REVERSED" and result.paid_at:
            PayPalPayment.objects.filter(pk=payment.pk).update(status="review", last_error="PayPal reported a reversed capture. Review before fulfilment.")
        outcome = "capture checked"
    elif kind in {"PAYMENT.CAPTURE.REFUNDED", "PAYMENT.REFUND.PENDING", "PAYMENT.REFUND.FAILED"}:
        refund = PayPalRefund.objects.select_related("payment").filter(provider_refund_id=resource.get("id")).first()
        if not refund and resource.get("invoice_id"):
            try:
                refund = PayPalRefund.objects.select_related("payment").filter(pk=resource["invoice_id"]).first()
            except (ValueError, TypeError, ValidationError):
                pass
        if refund:
            data = PayPalGateway(refund.payment.environment).get_refund(resource["id"])
            apply_refund_result(refund.pk, data)
            outcome = "refund checked"
        else:
            # A refund issued directly in PayPal is deliberately surfaced for
            # reconciliation, rather than guessed from a partial event body.
            capture_id = resource.get("supplementary_data", {}).get("related_ids", {}).get("capture_id")
            if capture_id:
                PayPalPayment.objects.filter(capture_id=capture_id).update(status="review", last_error="An external PayPal refund requires reconciliation in the store.")
                outcome = "external refund review"
    record.processed_at = timezone.now()
    record.outcome = outcome
    record.save()
    return outcome
