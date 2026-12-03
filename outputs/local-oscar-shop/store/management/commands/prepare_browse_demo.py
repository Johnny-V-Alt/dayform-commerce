from django.core.management.base import BaseCommand
from django.db import transaction
from oscar.core.loading import get_model


class Command(BaseCommand):
    help = "Add meaningful demo subcategories without removing existing category assignments."

    @transaction.atomic
    def handle(self, *args, **options):
        Category = get_model("catalogue", "Category")
        Product = get_model("catalogue", "Product")
        ProductCategory = get_model("catalogue", "ProductCategory")
        root = Category.objects.get(slug="demo-products", depth=1)
        for slug, name, description, upcs in (
            ("for-the-desk", "For the desk", "Notebooks and small tools for a fresh thought.", ("DEMO-NOTE", "DEMO-PEN")),
            ("coffee-and-kitchen", "Coffee & kitchen", "A little company for the first coffee and the afternoon pause.", ("DEMO-MUG", "DEMO-MUG-COLOURS")),
            ("on-the-go", "On the go", "Everyday essentials for the way out and the way home.", ("DEMO-BAG",)),
        ):
            category = root.get_children().filter(slug=slug).first()
            if category is None:
                category = root.add_child(name=name, slug=slug, description=description, is_public=True)
            for product in Product.objects.browsable().filter(upc__in=upcs):
                ProductCategory.objects.get_or_create(product=product, category=category)
            self.stdout.write(f"{name}: {category.get_absolute_url()}")
