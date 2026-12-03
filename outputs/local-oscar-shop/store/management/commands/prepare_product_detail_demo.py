"""Add optional dashboard-editable product content and an illustrative mug gallery."""
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from oscar.core.loading import get_model


class Command(BaseCommand):
    help = "Prepare the existing DEMO-MUG for product-detail acceptance; preserve prices, stock and orders."

    def add_arguments(self, parser):
        parser.add_argument("--image", type=Path)
        parser.add_argument("--lifestyle", type=Path)

    @transaction.atomic
    def handle(self, *args, **options):
        Product = get_model("catalogue", "Product")
        Attribute = get_model("catalogue", "ProductAttribute")
        Image = get_model("catalogue", "ProductImage")
        try:
            product = Product.objects.get(upc="DEMO-MUG")
        except Product.DoesNotExist as exc:
            raise CommandError("Existing DEMO-MUG not found; no products were created.") from exc
        # Attributes are optional and appear in Oscar's existing product editor.
        for code, name, value in (
            ("product_summary", "Short description", "A quiet companion for the first coffee and the afternoon pause. A simple ceramic shape, with room to wrap your hands around."),
            ("materials", "Materials", "Glazed ceramic. Illustrative demo specification."),
            ("dimensions", "Dimensions & capacity", "Approx. 9 cm wide × 10 cm high · 350 ml. Illustrative demo specification."),
            ("care_instructions", "Care & use", "Demo care guidance: hand-wash gently with mild detergent. For a real product, replace this text with the manufacturer's verified care instructions."),
            ("image_note", "Image disclosure", "Generated demonstration imagery and illustrative specifications. Lifestyle props are not included."),
        ):
            attribute, _ = Attribute.objects.get_or_create(product_class=product.get_product_class(), code=code, defaults={"name": name, "type": Attribute.TEXT, "required": False})
            if not product.attribute_values.filter(attribute=attribute).exists():
                attribute.save_value(product, value)

        original_description = "<p>Sample product for local development. No real payment is collected.</p>"
        if product.description == original_description:
            product.description = "<p>For slow mornings, new ideas and a pause in the middle of a busy day. A familiar everyday object, given a little room to breathe.</p><p>This is a sample product for the DAYFORM store preview. Its images and specifications are illustrative. Test orders do not collect payment or trigger physical delivery.</p>"
            product.save()

        for option, filename, caption, order in (
            ("image", "dayform-mug-studio.png", "Forest-green ceramic mug — generated demo image", 0),
            ("lifestyle", "dayform-mug-lifestyle.png", "Everyday setting — illustrative scene, props not included", 1),
        ):
            source = options[option]
            if not source:
                continue
            if not source.is_file():
                raise CommandError(f"Image does not exist: {source}")
            if product.images.filter(caption=caption).exists():
                continue
            # Reuse the original seeded image row only for the main image.
            # Its old media file remains on disk and in the pre-change backup.
            image = product.images.order_by("display_order", "id").first() if order == 0 else None
            if image is None:
                image = Image(product=product)
            image.caption, image.display_order = caption, order
            with source.open("rb") as handle:
                image.original.save(filename, File(handle), save=True)
        self.stdout.write(self.style.SUCCESS(f"Product detail demo ready: {product.get_absolute_url()}"))
        self.stdout.write("Optional text and images can be edited in the existing product dashboard. Prices, stock and orders were preserved.")
