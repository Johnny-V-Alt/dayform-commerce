"""Add explicit testing configurations without overwriting existing business data."""
from decimal import Decimal
import pycountry
from django.core.management.base import BaseCommand
from django.db import transaction
from oscar.core.loading import get_model
from store.models import DeliveryService, TaxRule


class Command(BaseCommand):
    help = "Add test-only delivery and tax rules. Does not replace existing rules, products or orders."

    @transaction.atomic
    def handle(self, *args, **options):
        Country = get_model("address", "Country")
        # Oscar's populate command expects an empty table; this store already
        # has countries, so preserve those rows and add only missing ones.
        for item in pycountry.countries:
            code = item.alpha_2
            Country.objects.get_or_create(pk=code, defaults={"iso_3166_1_a3": item.alpha_3, "iso_3166_1_numeric": item.numeric, "name": item.name, "printable_name": item.name, "is_shipping_country": code in ("US", "GB", "CN")})
        Charges = get_model("shipping", "OrderAndItemCharges")
        for code, label, countries, order, item, threshold, minimum, maximum in (
            ("demo-international-standard", "Standard delivery (test rate)", ["US", "GB"], "30", "2", "300", 7, 12),
            ("demo-international-express", "Express delivery (test rate)", ["US", "GB"], "65", "3", None, 3, 5),
            ("demo-cn-standard", "Standard delivery (test rate, CN)", ["CN"], "12", "1", "200", 3, 6),
        ):
            method, created = Charges.objects.get_or_create(code=code, defaults={"name": label, "description": "Illustrative delivery days and CNY charges for local tests. No parcel is dispatched.", "price_per_order": Decimal(order), "price_per_item": Decimal(item), "free_shipping_threshold": Decimal(threshold) if threshold else None})
            if created:
                method.countries.set(Country.objects.filter(pk__in=countries))
            DeliveryService.objects.get_or_create(charges=method, defaults={"minimum_days": minimum, "maximum_days": maximum, "excluded_regions": ["US-AK", "US-HI"], "is_demo": True})
        for country, region, rate in (("CN", "", "5"), ("GB", "", "10"), ("US", "", "5"), ("US", "CA", "8"), ("US", "NY", "7")):
            for category in ("standard", "shipping"):
                TaxRule.objects.get_or_create(country_id=country, region=region, category=category, currency="CNY", is_demo=True, defaults={"name": f"TEST ONLY: {country} {region or 'default'} {category}", "rate": Decimal(rate)})
        self.stdout.write("Added missing test-only rules. All rates are illustrative; no real payment or shipping is connected.")
