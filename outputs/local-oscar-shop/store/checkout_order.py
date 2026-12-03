from collections import Counter
from decimal import Decimal
from django.db import transaction
from oscar.apps.order.utils import OrderCreator as OscarOrderCreator
from store.checkout_pricing import money
from store.models import CheckoutRecord
from oscar.apps.order.utils import OrderDispatcher as OscarOrderDispatcher


class OrderDispatcher(OscarOrderDispatcher):
    def send_order_placed_email_for_user(self, order, extra_context, attachments=None):
        from store.notifications import enqueue
        return enqueue(order, "ORDER_PLACED", f"order:{order.pk}:placed")


class OrderCreator(OscarOrderCreator):
    def place_order(self, *args, checkout_snapshot=None, **kwargs):
        with transaction.atomic():
            order = super().place_order(*args, **kwargs)
            if checkout_snapshot:
                CheckoutRecord.objects.create(order=order, snapshot=checkout_snapshot, fingerprint=checkout_snapshot["fingerprint"])
            return order

    def create_line_models(self, order, basket_line, extra_line_fields=None):
        extra = dict(extra_line_fields or {})
        if hasattr(basket_line, "_checkout_tax_applied"):
            for target, source in (("line_price_excl_tax", "line_price_excl_tax_incl_discounts"), ("line_price_incl_tax", "line_price_incl_tax_incl_discounts"), ("line_price_before_discounts_excl_tax", "line_price_excl_tax"), ("line_price_before_discounts_incl_tax", "line_price_incl_tax")):
                extra[target] = money(getattr(basket_line, source))
        return super().create_line_models(order, basket_line, extra)

    def create_line_price_models(self, order, order_line, basket_line):
        if not hasattr(basket_line, "_checkout_tax_applied"):
            return super().create_line_price_models(order, order_line, basket_line)
        breakdown = basket_line.get_price_breakdown()
        if (sum((money(gross) * quantity for gross, net, quantity in breakdown), Decimal("0")) == order_line.line_price_incl_tax
                and sum((money(net) * quantity for gross, net, quantity in breakdown), Decimal("0")) == order_line.line_price_excl_tax):
            return super().create_line_price_models(order, order_line, basket_line)
        # Oscar's captured per-unit price columns have two decimals. Allocate
        # rounding cents across units only when its native breakdown would
        # otherwise disagree with the captured line total.
        quantity = order_line.quantity
        gross, gross_remainder = divmod(int(order_line.line_price_incl_tax * 100), quantity)
        net, net_remainder = divmod(int(order_line.line_price_excl_tax * 100), quantity)
        groups = Counter((Decimal(gross + (index < gross_remainder)) / 100, Decimal(net + (index < net_remainder)) / 100) for index in range(quantity))
        for (unit_gross, unit_net), count in groups.items():
            order_line.prices.create(order=order, quantity=count, price_incl_tax=unit_gross, price_excl_tax=unit_net, tax_code=basket_line.tax_code)
