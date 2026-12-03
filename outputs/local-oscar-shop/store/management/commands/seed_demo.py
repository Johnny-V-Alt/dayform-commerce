"""Idempotent local demo data; never resets an existing user's products/orders."""
import io
import json
import secrets
import shutil
from decimal import Decimal
from pathlib import Path

import oscar
import pycountry
from PIL import Image, ImageDraw
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.sites.models import Site
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from oscar.core.loading import get_model


class Command(BaseCommand):
    help = "Create demo products and a local administrator without replacing existing data."

    @transaction.atomic
    def handle(self, *args, **options):
        Country = get_model("address", "Country")
        for code in ("CN", "GB", "US"):
            country = pycountry.countries.get(alpha_2=code)
            Country.objects.get_or_create(iso_3166_1_a2=code, defaults={
                "iso_3166_1_a3": country.alpha_3,
                "iso_3166_1_numeric": country.numeric,
                "printable_name": country.name, "name": country.name,
                "is_shipping_country": True,
            })
        Site.objects.update_or_create(pk=settings.SITE_ID, defaults={
            "domain": "127.0.0.1:8001", "name": "Local Oscar Shop",
        })
        User = get_user_model()
        admin, created = User.objects.get_or_create(username="localadmin", defaults={
            "email": "admin@example.test", "is_staff": True, "is_superuser": True,
        })
        if created:
            password = "Local-" + secrets.token_urlsafe(12)
            admin.set_password(password)
            admin.save()
            (settings.DATA_DIR / "local-admin.json").write_text(json.dumps({
                "username": admin.username, "email": admin.email, "password": password,
            }, indent=2), encoding="utf-8")
        ProductClass = get_model("catalogue", "ProductClass")
        Category = get_model("catalogue", "Category")
        Product = get_model("catalogue", "Product")
        ProductCategory = get_model("catalogue", "ProductCategory")
        ProductImage = get_model("catalogue", "ProductImage")
        Partner = get_model("partner", "Partner")
        StockRecord = get_model("partner", "StockRecord")
        product_class, _ = ProductClass.objects.get_or_create(name="Standard product", defaults={
            "slug": "standard-product", "requires_shipping": True, "track_stock": True,
        })
        category = Category.objects.filter(slug="demo-products").first()
        if not category:
            category = Category.add_root(name="Demo products", slug="demo-products")
        partner, _ = Partner.objects.get_or_create(code="local-demo", defaults={"name": "Local Demo Supplier"})
        for sku, title, price, color, label in [
            ("DEMO-NOTE", "Everyday Notebook", "39.00", "#2f5168", "NOTEBOOK"),
            ("DEMO-MUG", "Ceramic Coffee Mug", "59.00", "#9b643c", "COFFEE MUG"),
            ("DEMO-BAG", "Canvas Tote Bag", "129.00", "#47694d", "TOTE BAG"),
        ]:
            product, product_created = Product.objects.get_or_create(upc=sku, defaults={
                "title": title, "product_class": product_class,
                "description": "<p>Sample product for local development. No real payment is collected.</p>",
                "is_public": True,
            })
            if product_created:
                ProductCategory.objects.create(product=product, category=category)
                StockRecord.objects.create(product=product, partner=partner, partner_sku=sku,
                                           price_currency="CNY", price=Decimal(price), num_in_stock=100)
                image = Image.new("RGB", (600, 600), "#f4f5f6")
                draw = ImageDraw.Draw(image)
                draw.rounded_rectangle((100, 60, 500, 540), radius=18, fill=color)
                draw.text((300, 275), label, anchor="mm", fill="white", font_size=30)
                draw.text((300, 320), "OSCAR DEMO", anchor="mm", fill="white", font_size=18)
                image_bytes = io.BytesIO()
                image.save(image_bytes, format="PNG")
                ProductImage.objects.create(product=product, caption=title,
                    original=ContentFile(image_bytes.getvalue(), name=sku.lower() + ".png"))
        # The default templates expect this fallback to be present in media storage.
        fallback = Path(settings.MEDIA_ROOT) / "image_not_found.jpg"
        fallback.parent.mkdir(parents=True, exist_ok=True)
        if not fallback.exists():
            shutil.copyfile(Path(oscar.__file__).parent / "static/oscar/img/image_not_found.jpg", fallback)
        self.stdout.write(self.style.SUCCESS("Demo data ready. Existing products and orders were preserved."))
        self.stdout.write("Local admin credentials: data/local-admin.json")
