"""Create a separate illustrative colour family without rewriting legacy SKUs."""
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from oscar.core.loading import get_model


class Command(BaseCommand):
    help = "Add the colour-variant demo once; preserve existing stock, prices and orders."

    @transaction.atomic
    def handle(self, *args, **options):
        Product = get_model("catalogue", "Product")
        Attribute = get_model("catalogue", "ProductAttribute")
        Stock = get_model("partner", "StockRecord")
        ProductCategory = get_model("catalogue", "ProductCategory")
        Image = get_model("catalogue", "ProductImage")
        legacy = Product.objects.get(upc="DEMO-MUG")
        image_root = Path(settings.BASE_DIR) / "static/store/images"
        choices = (
            ("Forest", "#244d3b", "59.00", 8, "ceramic-mug-studio.png"),
            ("Cream", "#e5d8be", "69.00", 3, "ceramic-mug-cream.png"),
            ("Terracotta", "#bd7153", "79.00", 0, "ceramic-mug-terracotta.png"),
        )
        for _, _, _, _, filename in choices:
            if not (image_root / filename).is_file():
                raise CommandError(f"Required demo image missing: {filename}")
        product_class = legacy.get_product_class()
        colour, _ = Attribute.objects.get_or_create(product_class=product_class, code="colour", defaults={"name": "Colour", "type": "text", "required": False})
        colour_hex, _ = Attribute.objects.get_or_create(product_class=product_class, code="colour_hex", defaults={"name": "Colour swatch (#RRGGBB)", "type": "text", "required": False})
        family, created = Product.objects.get_or_create(upc="DEMO-MUG-COLOURS", defaults={"title": "Everyday Ceramic Mug", "structure": Product.PARENT, "product_class": product_class, "description": legacy.description, "is_public": True, "priority": 1})
        if not family.is_parent:
            raise CommandError("DEMO-MUG-COLOURS already exists with an incompatible structure")
        for category in legacy.categories.all():
            ProductCategory.objects.get_or_create(product=family, category=category)
        for item in legacy.attribute_values.select_related("attribute"):
            if not family.attribute_values.filter(attribute=item.attribute).exists():
                item.attribute.save_value(family, item.value)
        if not family.images.exists():
            with (image_root / "ceramic-mug-studio.png").open("rb") as handle:
                image = Image(product=family, caption="Collection image — Forest shown; generated demo imagery", display_order=0)
                image.original.save("variant-mug-collection.png", File(handle), save=True)
        partner = legacy.stockrecords.first().partner
        for label, hex_value, price, quantity, filename in choices:
            sku = "DEMO-MUG-" + label.upper()
            child, _ = Product.objects.get_or_create(upc=sku, defaults={"title": "Everyday Ceramic Mug — " + label, "structure": Product.CHILD, "parent": family, "is_public": True})
            if child.parent_id != family.pk or not child.is_child:
                raise CommandError(f"Existing SKU belongs to another structure: {sku}")
            for attr, value in ((colour, label), (colour_hex, hex_value)):
                if not child.attribute_values.filter(attribute=attr).exists():
                    attr.save_value(child, value)
            Stock.objects.get_or_create(product=child, partner=partner, partner_sku=sku, defaults={"price_currency": "CNY", "price": price, "num_in_stock": quantity})
            if not child.images.exists():
                with (image_root / filename).open("rb") as handle:
                    image = Image(product=child, caption=f"{label} colour — generated demo image", display_order=0)
                    image.original.save(f"variant-mug-{label.lower()}.png", File(handle), save=True)
            child.full_clean()
            self.stdout.write(f"{label}: {child.get_absolute_url()} | SKU {sku}")
        family.full_clean()
        # Re-save to refresh the parent search entry after all children exist.
        family.save()
        self.stdout.write(self.style.SUCCESS(f"Variant family ready: {family.get_absolute_url()}"))
