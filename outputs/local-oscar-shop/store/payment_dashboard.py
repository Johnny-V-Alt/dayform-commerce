"""Keep Oscar's dashboard while protecting captured PayPal checkout data."""
from django.contrib import messages
from oscar.apps.dashboard.orders.views import OrderDetailView as OscarOrderDetailView, ShippingAddressUpdateView as OscarShippingAddressUpdateView


class OrderDetailView(OscarOrderDetailView):
    def change_line_statuses(self, request, order, lines, quantities):
        if getattr(order, "paypal_payment", None) or order.fulfilment_shipments.exists():
            return self.reload_page(error="Use order fulfilment actions and PayPal payments for this order. Direct line status changes cannot bypass payment or stock handling.")
        return super().change_line_statuses(request, order, lines, quantities)


class ShippingAddressUpdateView(OscarShippingAddressUpdateView):
    def form_valid(self, form):
        order = self.object.order
        if getattr(order, "paypal_payment", None) or order.fulfilment_shipments.exists():
            message = "The PayPal shipping address is fixed by the confirmed checkout. Cancel/refund and create a new order to change it." if getattr(order, "paypal_payment", None) else "This order already has dispatched parcels. Keep its original shipping address for the fulfilment audit."
            messages.error(self.request, message)
            return self.form_invalid(form)
        return super().form_valid(form)
