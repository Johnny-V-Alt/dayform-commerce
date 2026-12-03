"""Seed new sandbox goods through Oscar's original ORM and country setup."""
import json
from pathlib import Path
from decimal import Decimal
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sites.models import Site
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from oscar.core.loading import get_model
from store.models import DeliveryService, TaxRule


class Command(BaseCommand):
    def add_arguments(self, parser):
        parser.add_argument("--credentials", required=True)

    @transaction.atomic
    def handle(self, *args, **options):
        if not getattr(settings, "STOREFRONT_PAYPAL_STAGING", False) or get_model("order", "Order").objects.exists():
            raise CommandError("Seed only an empty PayPal staging instance.")
        call_command("prepare_checkout_demo", verbosity=0)
        TaxRule.objects.update(currency="USD")
        DeliveryService.objects.update(currency="USD")
        Charges = get_model("shipping", "OrderAndItemCharges")
        for row in Charges.objects.all():
            row.price_per_order = Decimal("3.00") if "express" not in row.code else Decimal("8.00")
            row.price_per_item = Decimal("0.50")
            row.free_shipping_threshold = Decimal("75.00")
            row.description = "USD sandbox test rates only; no real shipping is purchased."
            row.save()
        goods, _ = get_model("catalogue", "ProductClass").objects.get_or_create(name="Sandbox goods", defaults={"requires_shipping": True, "track_stock": True})
        partner, _ = get_model("partner", "Partner").objects.get_or_create(name="Sandbox supplier")
        Category = get_model("catalogue", "Category")
        category = Category.objects.filter(slug="sandbox-collection").first() or Category.add_root(name="Sandbox collection", slug="sandbox-collection")
        originals = [p for p in (settings.BASE_DIR / "data/media/images").rglob("*") if p.suffix.lower() in {".jpg", ".png", ".webp"}]
        for index, (sku, title, price) in enumerate((("SANDBOX-MUG", "Sandbox Ceramic Mug", "19.00"), ("SANDBOX-NOTE", "Sandbox Notebook", "9.00"))):
            Product = get_model("catalogue", "Product")
            product, _ = Product.objects.get_or_create(upc=sku, defaults={"title": title, "product_class": goods, "is_public": True, "description": "<p>PayPal sandbox example product. Test orders only.</p>"})
            get_model("catalogue", "ProductCategory").objects.get_or_create(product=product, category=category)
            get_model("partner", "StockRecord").objects.get_or_create(product=product, partner=partner, partner_sku=sku,
                defaults={"price_currency": "USD", "price": Decimal(price), "num_in_stock": 100, "num_allocated": 0})
            if originals and not product.images.exists():
                source = originals[index % len(originals)]
                image = get_model("catalogue", "ProductImage")(product=product, caption="Sandbox sample")
                image.original.save(source.name, ContentFile(source.read_bytes()), save=True)
        credentials = json.loads(Path(options["credentials"]).read_text())
        if not get_user_model().objects.filter(username=credentials["username"]).exists():
            get_user_model().objects.create_superuser(credentials["username"], "stageadmin@example.test", credentials["password"])
        Site.objects.update_or_create(pk=settings.SITE_ID, defaults={"domain": "127.0.0.1:8003", "name": "DAYFORM SANDBOX"})
        self.stdout.write("Created two USD sandbox products, native stock records, test rates and an isolated administrator.")
