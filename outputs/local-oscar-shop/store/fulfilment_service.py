"""Oscar-native parcel, stock and return coordination.

ShippingEvent/Quantity remain the quantity ledger. No second stock ledger is
introduced. OCA/rma informs the workflow only; no Odoo code is copied here.
"""
import hashlib
import json
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.db.models import F, Sum
from oscar.apps.order.processing import EventHandler as OscarEventHandler
from oscar.core.loading import get_model

from store.models import FulfilmentShipment, ShipmentUpdate, ReturnRequest, ReturnLine, ReturnReceipt, ReturnReceiptLine
from store.payment_processing import payment_allows_dispatch


class FulfilmentError(ValueError):
    pass


def event_type(name):
    return get_model("order", "ShippingEventType").objects.get_or_create(name=name)[0]


def locked_order(pk):
    Order = get_model("order", "Order")
    # Take SQLite's write reservation before reading quantities; PostgreSQL
    # additionally uses row locks. Every mutation of an order serializes here.
    Order.objects.filter(pk=pk).update(status=F("status"))
    return Order.objects.select_for_update().get(pk=pk)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def quantities_of(lines, name):
    kind = get_model("order", "ShippingEventType").objects.filter(name=name).first()
    return {line.pk: line.shipping_event_quantity(kind) if kind else 0 for line in lines}


def demo_order(order):
    payment = getattr(order, "paypal_payment", None)
    if payment:
        return payment.environment == "sandbox"
    return settings.STOREFRONT_CHECKOUT_MODE == "demo" and getattr(getattr(order, "checkout_record", None), "snapshot", {}).get("mode", "demo") == "demo"


def line_overview(order):
    lines = list(order.lines.select_related("stockrecord").order_by("pk"))
    shipped, returned, cancelled = (quantities_of(lines, name) for name in ("Dispatched", "Return received", "Fulfilment cancelled"))
    rows = []
    for line in lines:
        reserved = 0
        for claim in ReturnLine.objects.filter(line=line).select_related("request"):
            if claim.request.status in {"requested", "approved", "partially_received", "received"}:
                reserved += claim.quantity
            elif claim.request.status == "closed":
                reserved += ReturnReceiptLine.objects.filter(receipt__request=claim.request, line=line).aggregate(q=Sum("quantity"))["q"] or 0
        rows.append({"line": line, "shipped": shipped[line.pk], "returned": returned[line.pk], "cancelled": cancelled[line.pk], "to_ship": max(0, line.quantity - shipped[line.pk] - cancelled[line.pk]), "return_available": max(0, shipped[line.pk] - reserved)})
    return rows


def selected_lines(order, quantities):
    selected = {int(pk): int(qty) for pk, qty in quantities.items() if int(qty) != 0}
    if not selected or any(qty <= 0 for qty in selected.values()):
        raise FulfilmentError("Choose at least one positive item quantity.")
    # Lock order lines here; nullable stock joins cannot be locked by a
    # PostgreSQL FOR UPDATE. Stock records are locked separately below.
    lines = list(order.lines.select_for_update(of=("self",)).filter(pk__in=selected).select_related("stockrecord").order_by("pk"))
    if len(lines) != len(selected):
        raise FulfilmentError("An item does not belong to this order.")
    return lines, [selected[line.pk] for line in lines]


def lock_stock(lines):
    ids = sorted({line.stockrecord_id for line in lines if line.stockrecord_id})
    return {record.pk: record for record in get_model("partner", "StockRecord").objects.select_for_update().filter(pk__in=ids).order_by("pk")}


def update_order_status(order):
    if order.status in {"Cancelled", "Closed"}:
        return
    rows = line_overview(order)
    if not any(row["shipped"] for row in rows):
        return
    remaining = any(row["to_ship"] for row in rows)
    all_delivered = not order.fulfilment_shipments.exclude(status="delivered").exists()
    target = "Partially shipped" if remaining else ("Complete" if all_delivered else "Shipped")
    if order.status != target:
        OscarEventHandler().handle_order_status_change(order, target)
        order.save()
    for row in rows:
        line = row["line"]
        status = "Shipped" if row["shipped"] + row["cancelled"] == line.quantity else ("Partially shipped" if row["shipped"] else "Being processed")
        if line.status != status and status in line.available_statuses():
            line.set_status(status)


@transaction.atomic
def dispatch(order_id, request_id, quantities, carrier, tracking_number, user, easypost_tracker_id=""):
    order = locked_order(order_id)
    payload = {"order": order.pk, "quantities": quantities, "carrier": carrier, "tracking": tracking_number, "tracker": easypost_tracker_id}
    digest = fingerprint(payload)
    existing = FulfilmentShipment.objects.filter(pk=request_id).first()
    if existing:
        if existing.order_id != order.pk or existing.fingerprint != digest:
            raise FulfilmentError("This dispatch request ID was already used for different data.")
        return existing
    payment = getattr(order, "paypal_payment", None)
    if not payment_allows_dispatch(order) or (not payment and not demo_order(order)):
        raise FulfilmentError("Only a confirmed payment or a clearly identified local test order can be dispatched.")
    if order.status not in {"Pending", "Being processed", "Partially shipped"}:
        raise FulfilmentError("This order is not open for dispatch.")
    if carrier not in dict(FulfilmentShipment.CARRIERS) or not tracking_number.strip() or len(tracking_number) > 100:
        raise FulfilmentError("Choose a carrier and enter a valid tracking number.")
    if FulfilmentShipment.objects.filter(order=order, carrier=carrier, tracking_number=tracking_number).exists():
        raise FulfilmentError("This parcel tracking number has already been recorded for the order.")
    lines, quantities = selected_lines(order, quantities)
    rows = {row["line"].pk: row for row in line_overview(order)}
    if any(qty > rows[line.pk]["to_ship"] for line, qty in zip(lines, quantities)):
        raise FulfilmentError("Dispatch quantity exceeds the remaining unshipped quantity.")
    lock_stock(lines)
    handler = OscarEventHandler(user=user)
    if any(not line.stockrecord_id for line in lines) or not handler.are_stock_allocations_available(lines, quantities):
        raise FulfilmentError("The order no longer has sufficient stock allocations. Review its stock before dispatch.")
    kind = event_type("Dispatched")
    handler.validate_shipping_event(order, kind, lines, quantities)
    handler.consume_stock_allocations(order, lines, quantities)
    event = handler.handle_shipping_event(order, kind, lines, quantities, reference=tracking_number)
    parcel = FulfilmentShipment.objects.create(pk=request_id, order=order, event=event, carrier=carrier, tracking_number=tracking_number, fingerprint=digest, created_by=user, easypost_tracker_id=easypost_tracker_id)
    ShipmentUpdate.objects.create(shipment=parcel, status="dispatched", note="Parcel recorded and stock allocation consumed.", created_by=user)
    handler.create_note(order, f"Parcel {parcel.pk}: {parcel.get_carrier_display()} / {tracking_number}; dispatched quantities {payload['quantities']}.")
    update_order_status(order)
    from store.notifications import enqueue
    from store.fulfilment_tracking import carrier_url
    enqueue(order, "ORDER_DISPATCHED", f"parcel:{parcel.pk}:dispatched", carrier=parcel.get_carrier_display(), tracking_number=tracking_number, tracking_url=carrier_url(carrier, tracking_number), parcel_items=[{"title": line.title, "sku": line.partner_sku, "quantity": qty} for line, qty in zip(lines, quantities)])
    return parcel


TRANSITIONS = {
    "dispatched": {"in_transit", "out_for_delivery", "delivered", "exception", "returned"},
    "in_transit": {"out_for_delivery", "delivered", "exception", "returned"},
    "out_for_delivery": {"delivered", "exception", "returned"},
    "exception": {"in_transit", "out_for_delivery", "delivered", "returned"},
    "delivered": set(), "returned": set(),
}


@transaction.atomic
def update_shipment(pk, request_id, status, note, user=None, source="manual", provider_time=None):
    reference = FulfilmentShipment.objects.get(pk=pk)
    order = locked_order(reference.order_id)
    parcel = FulfilmentShipment.objects.select_for_update().get(pk=pk)
    existing = ShipmentUpdate.objects.filter(pk=request_id).first()
    if existing:
        if existing.shipment_id != parcel.pk or existing.status != status or existing.note != note:
            raise FulfilmentError("This tracking update ID was already used for different data.")
        return parcel
    if provider_time and parcel.provider_updated_at and provider_time <= parcel.provider_updated_at:
        return parcel
    if status == parcel.status:
        if provider_time:
            parcel.provider_updated_at = provider_time
            parcel.save(update_fields=["provider_updated_at"])
        return parcel
    if status not in TRANSITIONS.get(parcel.status, set()):
        raise FulfilmentError("This tracking update would reverse a completed or incompatible shipment state.")
    if status == "delivered":
        entries = list(parcel.event.line_quantities.select_related("line").order_by("line_id"))
        lines = [entry.line for entry in entries]
        quantities = [entry.quantity for entry in entries]
        handler = OscarEventHandler(user=user)
        if not handler.have_lines_passed_shipping_event(order, lines, quantities, event_type("Dispatched")):
            raise FulfilmentError("A parcel cannot be delivered before it is dispatched.")
        handler.handle_shipping_event(order, event_type("Delivered"), lines, quantities, reference=str(parcel.pk))
    parcel.status = status
    if provider_time:
        parcel.provider_updated_at = provider_time
    parcel.save()
    ShipmentUpdate.objects.create(pk=request_id, shipment=parcel, status=status, note=note, created_by=user, source=source)
    OscarEventHandler(user=user).create_note(order, f"Parcel {parcel.pk}: {parcel.get_status_display()} ({source}). {note}")
    update_order_status(order)
    return parcel


@transaction.atomic
def request_return(order_id, request_id, quantities, reason, user=None):
    order = locked_order(order_id)
    digest = fingerprint({"order": order.pk, "quantities": quantities, "reason": reason})
    existing = ReturnRequest.objects.filter(pk=request_id).first()
    if existing:
        if existing.order_id != order.pk or existing.fingerprint != digest:
            raise FulfilmentError("This return request ID was already used for different data.")
        return existing
    if not reason.strip() or len(reason) > 500:
        raise FulfilmentError("Explain why you are returning the items.")
    lines, quantities = selected_lines(order, quantities)
    available = {row["line"].pk: row["return_available"] for row in line_overview(order)}
    if any(qty > available[line.pk] for line, qty in zip(lines, quantities)):
        raise FulfilmentError("Return quantity exceeds shipped items not already covered by a return request.")
    claim = ReturnRequest.objects.create(pk=request_id, order=order, reason=reason, fingerprint=digest, created_by=user if user and user.is_authenticated else None)
    for line, quantity in zip(lines, quantities):
        ReturnLine.objects.create(request=claim, line=line, quantity=quantity)
    OscarEventHandler(user=user if user and user.is_authenticated else None).create_note(order, f"Return {claim.pk} requested for {dict(zip([line.pk for line in lines], quantities))}.")
    from store.notifications import enqueue
    enqueue(order, "RETURN_REQUESTED", f"return:{claim.pk}:requested", return_id=str(claim.pk), reason=reason)
    return claim


@transaction.atomic
def decide_return(pk, action, note, user=None, tracking_number=""):
    ref = ReturnRequest.objects.get(pk=pk)
    order = locked_order(ref.order_id)
    claim = ReturnRequest.objects.select_for_update().get(pk=pk)
    target = {"approve": "approved", "reject": "rejected", "cancel": "cancelled", "close": "closed"}.get(action)
    if action == "tracking":
        if claim.status not in {"approved", "partially_received"}:
            raise FulfilmentError("Return tracking can be recorded only for an approved return.")
        claim.return_tracking_number = tracking_number
    else:
        if target == claim.status:
            return claim
        allowed = {"approve": {"requested"}, "reject": {"requested"}, "cancel": {"requested"}, "close": {"approved", "partially_received", "received"}}
        if claim.status not in allowed.get(action, set()):
            raise FulfilmentError("This return action is not available in the current state.")
        if action in {"reject", "close"} and not note.strip():
            raise FulfilmentError("Enter a reason for rejecting or closing this return.")
        claim.status, claim.decision_note = target, note
    claim.save()
    OscarEventHandler(user=user if user and user.is_authenticated else None).create_note(order, f"Return {claim.pk}: {action}. {note}")
    if action in {"approve", "reject"}:
        from store.notifications import enqueue
        enqueue(order, "RETURN_APPROVED" if action == "approve" else "RETURN_REJECTED", f"return:{claim.pk}:{action}", return_id=str(claim.pk), instructions=note)
    return claim


def received_rows(claim):
    rows = []
    for entry in claim.lines.select_related("line").order_by("line_id"):
        actual = ReturnReceiptLine.objects.filter(receipt__request=claim, line=entry.line).aggregate(received=Sum("quantity"), restocked=Sum("restock_quantity"))
        rows.append({"entry": entry, "line": entry.line, "received": actual["received"] or 0, "restocked": actual["restocked"] or 0, "remaining": entry.quantity - (actual["received"] or 0)})
    return rows


@transaction.atomic
def receive_return(pk, request_id, quantities, restock, note, user):
    ref = ReturnRequest.objects.get(pk=pk)
    order = locked_order(ref.order_id)
    claim = ReturnRequest.objects.select_for_update().get(pk=pk)
    digest = fingerprint({"claim": str(pk), "quantities": quantities, "restock": restock, "note": note})
    existing = ReturnReceipt.objects.filter(pk=request_id).first()
    if existing:
        if existing.request_id != claim.pk or existing.fingerprint != digest:
            raise FulfilmentError("This inspection request ID was already used for different data.")
        return existing
    if claim.status not in {"approved", "partially_received"}:
        raise FulfilmentError("Approve the return before receiving goods.")
    lines, quantities = selected_lines(order, quantities)
    remaining = {row["line"].pk: row["remaining"] for row in received_rows(claim)}
    if any(line.pk not in remaining or qty > remaining[line.pk] for line, qty in zip(lines, quantities)):
        raise FulfilmentError("Received quantity exceeds the remaining approved return quantity.")
    good = {int(key): int(value) for key, value in restock.items()}
    if any(key not in {line.pk for line in lines} and value != 0 for key, value in good.items()):
        raise FulfilmentError("Restock quantities must refer to received items.")
    if any(good.get(line.pk, 0) < 0 or good.get(line.pk, 0) > qty for line, qty in zip(lines, quantities)):
        raise FulfilmentError("Sellable restock quantity must be between zero and the received quantity.")
    stocks = lock_stock(lines)
    handler = OscarEventHandler(user=user)
    returned_kind = event_type("Return received")
    previous = [line.shipping_event_quantity(returned_kind) for line in lines]
    if not handler.have_lines_passed_shipping_event(order, lines, [old + qty for old, qty in zip(previous, quantities)], event_type("Dispatched")):
        raise FulfilmentError("You cannot receive more goods than were physically dispatched.")
    valuation = get_model("order", "PaymentEventType").objects.get_or_create(name="Return valuation")[0]
    credits = []
    for line, old, qty in zip(lines, previous, quantities):
        # Native captured LinePrice breakdown handles tax, discounts and penny
        # allocation. No live catalogue price is used to value returned goods.
        before = handler.calculate_payment_event_subtotal(valuation, [line], [old]) if old else Decimal("0")
        after = handler.calculate_payment_event_subtotal(valuation, [line], [old + qty])
        credits.append(after - before)
    event = handler.handle_shipping_event(order, returned_kind, lines, quantities, reference=str(claim.pk))
    receipt = ReturnReceipt.objects.create(pk=request_id, request=claim, event=event, fingerprint=digest, note=note, created_by=user)
    for line, qty, credit in zip(lines, quantities, credits):
        count = good.get(line.pk, 0)
        record = stocks.get(line.stockrecord_id)
        if count and not record:
            raise FulfilmentError("The original stock record is missing; inspect without restocking and resolve it manually.")
        if count and record.can_track_allocations:
            record.pre_save_signal()
            record.__class__.objects.filter(pk=record.pk).update(num_in_stock=F("num_in_stock") + count)
            record.refresh_from_db()
            record.post_save_signal()
        ReturnReceiptLine.objects.create(receipt=receipt, line=line, quantity=qty, restock_quantity=count, refund_limit=credit)
    claim.status = "received" if all(row["remaining"] == 0 for row in received_rows(claim)) else "partially_received"
    claim.save()
    handler.create_note(order, f"Return {claim.pk}: inspected receipt {receipt.pk}; sellable quantities {good}. {note}")
    from store.notifications import enqueue
    enqueue(order, "RETURN_RECEIVED", f"receipt:{receipt.pk}:received", return_id=str(claim.pk), received_items=[{"title": line.title, "sku": line.partner_sku, "quantity": qty, "restocked": good.get(line.pk, 0)} for line, qty in zip(lines, quantities)])
    return receipt


def return_credit(claim):
    from store.paypal_service import RESERVED_REFUNDS
    # SQLite decimal SUM may return additional binary-conversion digits.
    # Restore the ledger's two-decimal precision before forms/API comparisons.
    limit = (ReturnReceiptLine.objects.filter(receipt__request=claim).aggregate(value=Sum("refund_limit"))["value"] or Decimal("0")).quantize(Decimal("0.01"))
    reserved = (claim.refunds.filter(status__in=RESERVED_REFUNDS).aggregate(value=Sum("amount"))["value"] or Decimal("0")).quantize(Decimal("0.01"))
    return {"limit": limit, "reserved": reserved, "available": max(Decimal("0"), limit - reserved)}


def close_remaining_after_refund(payment):
    """Called with the payment/order transaction locked, after a FULL refund."""
    order = payment.order
    if not order.fulfilment_shipments.exists():
        return False  # Legacy/demonstration behaviour stays with PayPal service.
    rows = line_overview(order)
    outstanding = [row for row in rows if row["to_ship"]]
    if outstanding:
        lines = [row["line"] for row in outstanding]
        quantities = [row["to_ship"] for row in outstanding]
        lock_stock(lines)
        handler = OscarEventHandler()
        handler.cancel_stock_allocations(order, lines, quantities)
        handler.handle_shipping_event(order, event_type("Fulfilment cancelled"), lines, quantities, reference="Full PayPal refund")
        payment.stock_released = True
        OscarEventHandler().handle_order_status_change(order, "Closed")
        order.save()
    return True
