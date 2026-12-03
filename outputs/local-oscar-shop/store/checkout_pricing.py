import hashlib
import json
from decimal import Decimal, ROUND_HALF_UP

from django.conf import settings
from oscar.apps.checkout.calculators import OrderTotalCalculator as OscarCalculator
from oscar.apps.offer.applicator import Applicator
from oscar.apps.partner.prices import FixedPrice
from oscar.core import prices

from store.models import TaxRule


class QuoteUnavailable(ValueError):
    pass


def money(value):
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def demo_mode():
    mode = settings.STOREFRONT_CHECKOUT_MODE
    if mode not in ("demo", "live"):
        raise QuoteUnavailable("Checkout mode is not configured.")
    return mode == "demo"


def region_code(address):
    return (address.state or "").strip().upper()


def tax_rule(address, currency, category):
    rules = TaxRule.objects.filter(active=True, is_demo=demo_mode(), country_id=address.country_id, currency=currency, category=category)
    rule = rules.filter(region=region_code(address)).first() or rules.filter(region="").first()
    if not rule:
        raise QuoteUnavailable("Tax cannot be calculated for this destination and item category. Change the address or contact the store.")
    return rule


def tax_category(product):
    value = next((item.value_as_text for item in product.get_attribute_values() if item.attribute.code == "tax_category"), "")
    return value.strip().lower() if value else "standard"


class OrderTotalCalculator(OscarCalculator):
    def calculate(self, basket, shipping_charge, surcharges=None, **kwargs):
        # Round each captured line once, matching Oscar's two-decimal order
        # columns, then add them. A sum rounded only at the end can differ.
        net = sum((money(line.line_price_excl_tax_incl_discounts) for line in basket.all_lines()), Decimal("0")) + money(shipping_charge.excl_tax)
        gross = None
        if basket.is_tax_known and shipping_charge.is_tax_known:
            gross = sum((money(line.line_price_incl_tax_incl_discounts) for line in basket.all_lines()), Decimal("0")) + money(shipping_charge.incl_tax)
        if surcharges is not None:
            net += money(surcharges.total.excl_tax)
            if gross is not None:
                gross += money(surcharges.total.incl_tax)
        return prices.Price(currency=basket.currency, excl_tax=net, incl_tax=gross)


def apply_item_taxes(basket, address, request):
    applied = {}
    for line in basket.all_lines():
        line.clear_discount()
        rule = tax_rule(address, basket.currency, tax_category(line.product))
        info = line.purchase_info
        if not info.price.exists or info.price.currency != basket.currency:
            raise QuoteUnavailable("An item no longer has a valid price. Return to your basket.")
        # Oscar's FixedPrice keeps the tax-exclusive catalogue price as its
        # offer basis. Tax is deferred until a validated destination exists.
        unit = line.stockrecord.price
        unit_tax = (unit * rule.rate / Decimal("100")).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        line._info = info._replace(price=FixedPrice(currency=basket.currency, excl_tax=unit, tax=unit_tax, tax_code=f"{'demo' if rule.is_demo else 'rule'}:{rule.pk}:{rule.rate}"))
        line._checkout_tax_applied = True
        applied[line.pk] = rule
    Applicator().apply(basket, request.user, request)
    return applied


def make_quote(submission, applied):
    basket = submission["basket"]
    address = submission["shipping_address"]
    shipping = submission["shipping_charge"]
    total = submission["order_total"]
    if not total or not total.is_tax_known:
        raise QuoteUnavailable("A complete tax and delivery quote is unavailable. Please review the delivery step.")
    rows = []
    goods_net = goods_gross = before_discounts = Decimal("0")
    for line in basket.all_lines():
        net = money(line.line_price_excl_tax_incl_discounts)
        gross = money(line.line_price_incl_tax_incl_discounts)
        goods_net += net
        goods_gross += gross
        before_discounts += money(line.line_price_excl_tax)
        rule = applied[line.pk]
        rows.append({"id": line.pk, "product_id": line.product_id, "stockrecord_id": line.stockrecord_id, "sku": line.stockrecord.partner_sku, "title": line.description, "quantity": line.quantity, "unit": str(line.unit_price_excl_tax), "net": str(net), "tax": str(gross - net), "gross": str(gross), "tax_rule_id": rule.pk, "tax_rate": str(rule.rate), "tax_rule": rule.name})
    address_values = {key: str(getattr(address, key, "") or "") for key in ("first_name", "last_name", "line1", "line2", "line3", "line4", "state", "postcode", "country_id", "phone_number")}
    snapshot = {"mode": "demo" if demo_mode() else "live", "basket_id": basket.pk, "currency": basket.currency, "address": address_values, "method_code": submission["shipping_method"].code, "method_name": submission["shipping_method"].name, "lines": rows, "goods_before_discounts": str(before_discounts), "discount": str(money(before_discounts - goods_net)), "goods_net": str(goods_net), "goods_tax": str(goods_gross - goods_net), "shipping_net": str(money(shipping.excl_tax)), "shipping_tax": str(money(shipping.tax)), "shipping_tax_code": shipping.tax_code, "total_tax": str(money(total.incl_tax - total.excl_tax)), "total": str(money(total.incl_tax))}
    fingerprint = hashlib.sha256(json.dumps(snapshot, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
    return {**snapshot, "fingerprint": fingerprint}
