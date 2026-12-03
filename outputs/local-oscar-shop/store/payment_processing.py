from oscar.apps.order.processing import EventHandler as OscarEventHandler
from oscar.apps.order.exceptions import InvalidOrderStatus, InvalidShippingEvent, InvalidPaymentEvent


def payment_allows_dispatch(order):
    payment = getattr(order, "paypal_payment", None)
    return not payment or (payment.status in {"paid", "partially_refunded"} and not payment.stock_released and order.status != "Payment review" and not payment.refunds.filter(status__in={"requested", "unknown", "pending", "review"}).exists())


class EventHandler(OscarEventHandler):
    def handle_payment_event(self, order, event_type, amount, lines=None, line_quantities=None, **kwargs):
        if getattr(order, "paypal_payment", None):
            raise InvalidPaymentEvent("Use PayPal payments to reconcile or refund this order; ledger events cannot move PayPal money.")
        return super().handle_payment_event(order, event_type, amount, lines, line_quantities, **kwargs)

    def handle_order_status_change(self, order, new_status, note_msg=None):
        if new_status == "Cancelled" and order.fulfilment_shipments.exists():
            raise InvalidOrderStatus("This order has dispatched physical quantities. Use Fulfilment & returns and the payment refund actions to close it.")
        if new_status in {"Partially shipped", "Shipped", "Complete", "Closed"}:
            raise InvalidOrderStatus("Use Fulfilment & returns to record parcels and physical quantities before changing shipping status.")
        if getattr(order, "paypal_payment", None):
            if not payment_allows_dispatch(order):
                raise InvalidOrderStatus("Manage this unpaid or held order from PayPal payments. It cannot enter fulfilment.")
            if new_status == "Cancelled":
                raise InvalidOrderStatus("Refund a paid PayPal order from PayPal payments before cancelling it.")
        return super().handle_order_status_change(order, new_status, note_msg)

    def handle_shipping_event(self, order, event_type, lines, line_quantities, **kwargs):
        if not payment_allows_dispatch(order):
            raise InvalidShippingEvent("Payment is not confirmed for dispatch.")
        raise InvalidShippingEvent("Use Fulfilment & returns so parcel quantities and stock movements are recorded together.")
