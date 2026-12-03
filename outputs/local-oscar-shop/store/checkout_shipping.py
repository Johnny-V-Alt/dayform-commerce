from decimal import Decimal

from oscar.apps.shipping.methods import Base, NoShippingRequired
from oscar.apps.shipping.repository import Repository as OscarRepository
from oscar.core import prices

from store.checkout_pricing import QuoteUnavailable, demo_mode, money, region_code, tax_rule
from store.models import DeliveryService


class AddressPending(Base):
    code = "address-pending"
    name = "Calculated after address"

    def calculate(self, basket):
        return prices.Price(currency=basket.currency, excl_tax=Decimal("0"))


class ConfiguredDelivery(Base):
    def __init__(self, service, address):
        self.service = service
        self.address = address
        self.method = service.method
        self.code = f"delivery-{service.pk}"
        self.name = self.method.name
        self.description = self.method.description
        self.minimum_days = service.minimum_days
        self.maximum_days = service.maximum_days

    def calculate(self, basket):
        if self.service.weight_method_id:
            if not self.method.bands.exists() or self.method.bands.filter(upper_limit__lte=0).exists():
                raise QuoteUnavailable("A delivery weight band is missing. This service cannot be quoted.")
            for line in basket.all_lines():
                if not line.product.is_shipping_required:
                    continue
                value = next((item.value_as_text for item in line.product.get_attribute_values() if item.attribute.code == "weight"), None)
                if value is None or Decimal(value) <= 0:
                    raise QuoteUnavailable("A product weight is missing. Choose another delivery service.")
        class NetBasket:
            def __getattr__(self, name):
                return getattr(basket, name)

            @property
            def total_incl_tax(self):
                return basket.total_excl_tax

        # Oscar's reusable threshold compares total_incl_tax. Our published
        # threshold basis is discounted goods before destination tax.
        charge = self.method.calculate(NetBasket() if self.service.charges_id else basket)
        net = money(charge.excl_tax)
        rule = tax_rule(self.address, basket.currency, "shipping")
        return prices.Price(currency=basket.currency, excl_tax=net, tax=money(net * rule.rate / Decimal("100")), tax_code=f"{'demo' if rule.is_demo else 'rule'}:{rule.pk}:{rule.rate}")


class Repository(OscarRepository):
    def get_available_shipping_methods(self, basket, shipping_addr=None, **kwargs):
        if not shipping_addr or not shipping_addr.country.is_shipping_country:
            return []
        methods = []
        region = f"{shipping_addr.country_id}-{region_code(shipping_addr)}"
        services = DeliveryService.objects.filter(active=True, is_demo=demo_mode(), currency=basket.currency).select_related("charges", "weight_method").prefetch_related("charges__countries", "weight_method__countries")
        for service in services:
            if not service.method.countries.filter(pk=shipping_addr.country_id).exists() or region in service.excluded_regions:
                continue
            method = ConfiguredDelivery(service, shipping_addr)
            try:
                method.calculate(basket)
            except (QuoteUnavailable, ValueError, ArithmeticError):
                continue
            methods.append(method)
        return methods

    def get_default_shipping_method(self, basket, **kwargs):
        if not basket.is_shipping_required():
            return NoShippingRequired()
        # A cart without a validated destination must not advertise free
        # shipping. The cart template renders an explicit pending message.
        return AddressPending()
